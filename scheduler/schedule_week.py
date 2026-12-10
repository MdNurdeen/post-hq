#!/usr/bin/env python3
"""
Post HQ weekly scheduler. Runs on your Mac.

Opens its own Chrome window and schedules a week of videos using each site's
own scheduler: YouTube Studio, Meta Business Suite (Instagram) and TikTok Studio.
After that the platforms post by themselves, so the Mac can be off.

  python3 scheduler/schedule_week.py setup              sign in to the three sites once
  python3 scheduler/schedule_week.py new                make next week's folder + schedule.csv
  python3 scheduler/schedule_week.py check  WEEK        check the schedule, change nothing
  python3 scheduler/schedule_week.py run    WEEK        schedule everything
        --practice   fill everything in but don't press Schedule
        --only youtube,instagram,tiktok
        --no-help    don't pause for help; mark a stuck post as failed and carry on

WEEK is a folder in weeks/ (e.g. weeks/2026-12-14) holding schedule.csv and the videos.

Order (Noor, Dec 9 2026): ONE PLATFORM AT A TIME — all videos to Meta
(Instagram/Facebook) first, then all to YouTube, then all to TikTok.
No switching screens per video.

Confirmation is MANDATORY (Dec 9 2026 first live run: YouTube/TikTok were
marked "scheduled" without ever being confirmed, and were not scheduled).
Contract for sites.py: youtube()/instagram()/tiktok() must return a
confirmation ONLY after actually seeing the platform confirm it — a
scheduled-list entry, a success dialog, or equivalent. Return the post
link (str), True, or {"confirmed": True, "link": ...}. If confirmation
cannot be seen, raise StepFailed/SkipPost or return None/False; this
script then marks the item "unverified", never "scheduled", and moves on.
The confirm step in sites.py/bot.py must NOT be an optional/skippable step.
"""
from __future__ import annotations

import argparse
import csv
import getpass
import json
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "fetch"))

SETTINGS = json.loads((HERE / "settings.json").read_text())
TZ = ZoneInfo(SETTINGS.get("timezone", "America/Halifax"))
PLATFORMS = ["instagram", "youtube", "tiktok"]  # Meta first, then YouTube, then TikTok
JOB_TIMEOUT = 480  # seconds per video+platform; a stuck upload must fail, not hang the run
LABEL = {"youtube": "YouTube", "instagram": "Instagram", "tiktok": "TikTok"}
COLUMNS = ["id", "date", "video", "thumbnail", "slug", "title", "youtube_title",
           "description", "caption", "first_comment", "linked_id", "linked_slug",
           "youtube", "instagram", "tiktok",
           "youtube_status", "instagram_status", "tiktok_status", "note"]
LOCAL = HERE / ".local.json"          # your dashboard password, kept only on this Mac
PROFILE = HERE / "browser-profile"    # the scheduler's own Chrome profile (your sign-ins)


@dataclass
class Post:
    row: dict
    video: Path
    thumbnail: Path | None
    title: str
    description: str
    caption: str
    times: dict
    first_comment: str = ""
    linked_id: str = ""


# ---------------- schedule file ----------------

def sheet_file(week: Path):
    for name in ("library.csv", "schedule.csv"):
        if (week / name).exists():
            return week / name
    return week / "schedule.csv"


def read_rows(week: Path):
    f = sheet_file(week)
    if not f.exists():
        sys.exit(f"No library.csv or schedule.csv in {week}")
    with open(f, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        for c in COLUMNS:
            r[c] = (r.get(c) or "").strip()
    return rows


def write_rows(week: Path, rows):
    tmp = week / "schedule.tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(sheet_file(week))


def parse_when(date_s, time_s):
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %I:%M %p", "%Y-%m-%d %I:%M%p", "%Y-%m-%d %I%p", "%Y-%m-%d %I %p"):
        try:
            return datetime.strptime(f"{date_s} {time_s.upper()}", fmt).replace(tzinfo=TZ)
        except ValueError:
            continue
    raise ValueError(f"can't read date/time '{date_s} {time_s}' (use 2026-12-14 and 9:00 AM or 09:00)")


def apply_post_hq_edits(rows):
    """Post HQ Week edits live in schedule.json online; they win over the sheet."""
    import urllib.request
    try:
        url = "https://mdnurdeen.github.io/post-hq/schedule.json?t=" + str(int(time.time()))
        data = json.loads(urllib.request.urlopen(url, timeout=15).read())
    except Exception as e:
        print(f"Could not read Post HQ master schedule ({e}); using the sheet as-is.")
        return rows
    by_id = {v.get("id"): v for v in data.get("videos", [])}
    for r in rows:
        v = by_id.get(r.get("id"))
        if not v:
            continue
        if v.get("caption"):
            r["caption"] = v["caption"].replace("\n", "\\n")
            r["description"] = r["caption"]
        if v.get("first_comment"):
            r["first_comment"] = v["first_comment"]
        if v.get("youtube_title"):
            r["youtube_title"] = v["youtube_title"]
        for plat in PLATFORMS:
            t = (v.get("platforms") or {}).get(plat, {}).get("time")
            if t:
                dt = datetime.fromisoformat(t).astimezone(TZ)
                r["date"] = dt.date().isoformat()
                r[plat] = dt.strftime("%-I:%M %p")
    return rows


def row_hash(r, plat):
    import hashlib
    parts = [r.get("id",""), r.get("video",""), r.get("date",""), r.get(plat,""),
             r.get("caption",""), r.get("youtube_title",""), r.get("description","")]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def applied_path(week):
    return week / "applied.json"


def load_applied(week):
    f = applied_path(week)
    return json.loads(f.read_text()) if f.exists() else {}


def save_applied(week, applied):
    applied_path(week).write_text(json.dumps(applied, indent=2))


def load_posts(week: Path, rows):
    posts, problems = [], []
    now = datetime.now(TZ)
    for n, r in enumerate(rows, start=2):
        if not r["video"]:
            continue
        where = f"row {n} ({r['title'] or r['video']})"
        video = (week / r["video"]).expanduser()
        thumb = (week / r["thumbnail"]).expanduser() if r["thumbnail"] else None
        if not video.exists():
            problems.append(f"{where}: video file not found: {r['video']}")
        if thumb and not thumb.exists():
            problems.append(f"{where}: thumbnail not found: {r['thumbnail']}")
        if not r["title"]:
            problems.append(f"{where}: title is empty")
        elif len(r["title"]) > 100:
            problems.append(f"{where}: title is over 100 characters (YouTube's limit)")
        times = {}
        for p in PLATFORMS:
            if not r[p]:
                continue
            try:
                t = parse_when(r["date"], r[p])
            except ValueError as e:
                problems.append(f"{where}: {LABEL[p]}: {e}")
                continue
            ahead = t - now
            if r[f"{p}_status"] not in ("scheduled",):
                if ahead < timedelta(minutes=20):
                    problems.append(f"{where}: {LABEL[p]} time {t:%b %-d %-I:%M %p} is less than 20 minutes away or past")
                if p == "tiktok" and ahead > timedelta(days=10):
                    problems.append(f"{where}: TikTok only schedules up to 10 days ahead")
                if p == "tiktok" and t.minute % 5:
                    problems.append(f"{where}: TikTok times must be on 5-minute steps (e.g. 6:00, 6:05)")
                if p == "instagram" and ahead > timedelta(days=29):
                    problems.append(f"{where}: Meta only schedules up to 29 days ahead")
            times[p] = t
        if not times:
            problems.append(f"{where}: no platform has a time")
        posts.append(Post(r, video, thumb, r["youtube_title"] or r["title"],
                          r["description"].replace("\\n", "\n"),
                          r["caption"].replace("\\n", "\n"), times,
                          r["first_comment"], r["linked_id"]))
    return posts, problems


# ---------------- Post HQ sync ----------------

def dashboard_password():
    if LOCAL.exists():
        pw = json.loads(LOCAL.read_text()).get("dashboard_password")
        if pw:
            return pw
    pw = getpass.getpass("Post HQ password (saved on this Mac for next time): ")
    LOCAL.write_text(json.dumps({"dashboard_password": pw}))
    LOCAL.chmod(0o600)
    return pw


def sync_to_post_hq(posts):
    from lockbox import lock, unlock
    brand = SETTINGS.get("brand", "People Tells")
    items = []
    for post in posts:
        plats = {}
        for p, t in post.times.items():
            st = post.row.get(f"{p}_status", "")
            plats[p] = {"time": t.isoformat(), "scheduler": st or "not run"}
        items.append({"brand": brand, "title": post.title, "video": post.video.name, "platforms": plats})
    try:
        pw = dashboard_password()
        git = ["git", "-C", str(ROOT)]
        subprocess.run(git + ["pull", "-q", "--rebase"], check=False)
        path = ROOT / "data" / "schedule.enc"
        keep = []
        if path.exists():
            old = unlock(path.read_text(), pw).get("items", [])
            # keep other brands and anything outside this week's titles
            titles = {i["title"] for i in items}
            keep = [i for i in old if i.get("brand") != brand or i.get("title") not in titles]
        path.write_text(lock({"items": keep + items}, pw))
        # Week tab truth: only what this script actually scheduled
        vids = []
        for post in posts:
            plats = {}
            for plat, t in post.times.items():
                st = post.row.get(f"{plat}_status", "")
                plats[plat] = {"time": t.isoformat(),
                               "status": "scheduled" if st == "scheduled"
                               else "failed" if st.startswith(("failed", "unverified"))
                               else (st or "not run"),
                               "post_id": None, "url": None}
            vids.append({"id": post.row.get("id"), "slug": post.row.get("slug"),
                         "title": post.row.get("title"), "youtube_title": post.row.get("youtube_title"),
                         "caption": post.caption, "first_comment": post.first_comment,
                         "linked_id": post.linked_id, "file": post.video.name,
                         "platforms": plats})
        (ROOT / "schedule.json").write_text(json.dumps(
            {"week_start": posts[0].row.get("date") if posts else None,
             "timezone": str(TZ), "videos": vids}, indent=2))
        subprocess.run(git + ["add", "data/schedule.enc", "schedule.json"], check=True)
        subprocess.run(git + ["commit", "-qm", f"schedule: {brand}"], check=False)
        r = subprocess.run(git + ["push", "-q"], capture_output=True, text=True)
        if r.returncode:
            print(f"\nCouldn't send the schedule to Post HQ (git push failed):\n{r.stderr.strip()[:300]}")
        else:
            print("\nSent this week's schedule to Post HQ. Tap Refresh on your phone to see it.")
    except Exception as e:
        print(f"\nCouldn't send the schedule to Post HQ: {e}")


# ---------------- browser ----------------

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CDP_PORT = 9333


def _clear_profile_locks():
    # A Chrome left open on this profile (e.g. from the sign-in step) would block the launch.
    subprocess.run(["pkill", "-f", f"user-data-dir={PROFILE}"], capture_output=True)
    time.sleep(1.5)
    for lock in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        try:
            (PROFILE / lock).unlink()
        except OSError:
            pass


def open_browser(pw):
    """Start your real Chrome on the scheduler's profile exactly as the sign-in step did
    (so the saved sign-ins work), then attach to it to do the clicking."""
    PROFILE.mkdir(exist_ok=True)
    _clear_profile_locks()
    if Path(CHROME).exists():
        proc = subprocess.Popen([CHROME, f"--user-data-dir={PROFILE}", f"--remote-debugging-port={CDP_PORT}",
                                 "--no-first-run", "--no-default-browser-check", "--start-maximized",
                                 "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        last = None
        for _ in range(60):
            try:
                browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}")
                ctx = browser.contexts[0] if browser.contexts else browser.new_context()
                ctx._phq = (browser, proc)
                return ctx
            except Exception as e:
                last = e
                time.sleep(0.5)
        proc.terminate()
        print(f"Couldn't connect to Chrome: {str(last).splitlines()[0] if last else 'unknown'}")
    print("Using the built-in browser instead (you may need to sign in there).")
    return pw.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE / "builtin"), headless=False, viewport=None,
        args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
        ignore_default_args=["--enable-automation"], locale="en-US", timezone_id=str(TZ))


def close_browser(ctx):
    attached = getattr(ctx, "_phq", None)
    if attached:
        browser, proc = attached
        try:
            browser.close()
        except Exception:
            pass
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
    else:
        ctx.close()


# ---------------- commands ----------------


def cmd_setup(_):
    """Open a plain Chrome (not remote-controlled) on the scheduler's own profile, so
    Google, Meta and TikTok accept the sign-in. Later runs reuse these sign-ins."""
    PROFILE.mkdir(exist_ok=True)
    urls = ["https://studio.youtube.com", "https://business.facebook.com/latest/home",
            "https://www.tiktok.com/tiktokstudio"]
    if Path(CHROME).exists():
        proc = subprocess.Popen([CHROME, f"--user-data-dir={PROFILE}", "--no-first-run",
                                 "--no-default-browser-check", *urls],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("\nA separate Chrome window opened with YouTube Studio, Meta Business Suite and TikTok.")
        print("Sign in to each one there (YouTube: the People Tells account). This is saved for next time.")
        input("When all three are signed in, press Enter here to close that window: ")
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        print("Saved. You can close this window.")
        return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = open_browser(pw)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(urls[0])
        for url in urls[1:]:
            ctx.new_page().goto(url)
        print("\nSign in to YouTube Studio, Meta Business Suite and TikTok in the window that opened.")
        input("When all three are signed in, press Enter here to close it: ")
        close_browser(ctx)


def cmd_new(_):
    today = datetime.now(TZ).date()
    monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
    week = ROOT / "weeks" / monday.isoformat()
    week.mkdir(parents=True, exist_ok=True)
    f = week / "schedule.csv"
    if f.exists():
        sys.exit(f"{f} already exists")
    rows = []
    for d in range(7):
        day = monday + timedelta(days=d)
        rows.append({"date": day.isoformat(), "video": "", "thumbnail": "", "title": "", "description": "",
                     "caption": "", "youtube": "9:00 AM", "instagram": "12:00 PM", "tiktok": "6:00 PM"})
    write_rows(week, rows)
    print(f"Made {f}. Put the videos in that folder and fill in each row.")


def cmd_check(a):
    week = Path(a.week).expanduser().resolve()
    posts, problems = load_posts(week, read_rows(week))
    for post in posts:
        line = ", ".join(f"{LABEL[p]} {t:%a %b %-d %-I:%M %p}" for p, t in post.times.items())
        print(f"  {post.title[:50]:<50} {line}")
    if problems:
        print("\nFix these first:")
        for pr in problems:
            print("  - " + pr)
        return False
    print(f"\nAll good: {len(posts)} videos.")
    return True


def cmd_run(a):
    import sites
    from bot import Bot, SkipPost, StepFailed
    from playwright.sync_api import sync_playwright

    week = Path(a.week).expanduser().resolve()
    rows = apply_post_hq_edits(read_rows(week))
    posts, problems = load_posts(week, rows)
    only = [p.strip() for p in (a.only or ",".join(PLATFORMS)).split(",") if p.strip()]
    if problems:
        print("Fix these first (or run 'check'):")
        for pr in problems:
            print("  - " + pr)
        sys.exit(1)

    applied = load_applied(week)
    jobs, changed = [], []
    # Platform-first: every video to Meta, then every video to YouTube,
    # then every video to TikTok (Noor, Dec 9 2026).
    for p in PLATFORMS:
        if p not in only:
            continue
        for post in posts:
            if p not in post.times:
                continue
            key = f"{post.row.get('id') or post.title}:{p}"
            if post.row[f"{p}_status"] == "scheduled":
                if applied.get(key) and applied[key] != row_hash(post.row, p):
                    changed.append((post, p))
                continue  # already scheduled: never re-upload (no duplicates)
            if applied.get(key) == row_hash(post.row, p):
                # Confirmed scheduled in a previous run but the sheet write
                # was lost: trust applied state, repair the sheet, skip.
                post.row[f"{p}_status"] = "scheduled"
                continue
            jobs.append((post, p))
    if not a.practice:
        write_rows(week, rows)
    for post, p in changed:
        print(f"CHANGED since scheduling: {post.row.get('id')} {post.title} on {LABEL[p]} "
              f"— edit that scheduled post by hand; not re-uploading (no duplicates).")
    if not jobs:
        print("Nothing left to schedule in this week.")
        sync_to_post_hq(posts)
        return
    print(f"{len(jobs)} things to schedule{' (PRACTICE: nothing will be scheduled)' if a.practice else ''}.")
    shots = week / "screenshots"
    log_f = open(week / "run-log.txt", "a", encoding="utf-8")

    def log(msg):
        print(msg)
        log_f.write(msg + "\n")
        log_f.flush()

    log(f"\n=== run {datetime.now(TZ):%Y-%m-%d %H:%M} {'practice' if a.practice else ''} ===")
    with sync_playwright() as pw:
        ctx = open_browser(pw)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(15000)
        bot = Bot(page, shots, practice=a.practice, ask_for_help=not a.no_help, log=log)
        current_platform = None
        for post, p in jobs:
            if p != current_platform:
                current_platform = p
                log(f"\n===== {LABEL[p]}: scheduling all remaining videos here first =====")
            when = post.times[p]
            log(f"\n> {LABEL[p]}: {post.title}  ({when:%a %b %-d %-I:%M %p})")
            key = f"{p}_status"

            def _timeout(signum, frame):
                raise TimeoutError(f"no finish within {a.job_timeout}s (upload/check wait too long)")

            old_handler = signal.signal(signal.SIGALRM, _timeout)
            signal.alarm(a.job_timeout)
            try:
                # Duplicate guard hook: if sites.py can look before uploading
                # (e.g. YouTube Studio drafts/scheduled with the same title),
                # it returns "scheduled" or "draft" here. Not implemented in
                # the current sites.py, so this is a no-op until it is.
                existing = None
                checker = getattr(sites, f"{p}_existing", None)
                if checker is not None and not a.practice:
                    existing = checker(bot, post)
                if existing == "scheduled":
                    post.row[key] = "scheduled"
                    applied[f"{post.row.get('id') or post.title}:{p}"] = row_hash(post.row, p)
                    save_applied(week, applied)
                    log("    already scheduled on the platform (found before upload); marked scheduled, not re-uploaded")
                else:
                    if existing == "draft":
                        log("    WARNING: a draft with this title already exists on the platform; uploading fresh anyway may duplicate it")
                    if p == "youtube":
                        result = sites.youtube(bot, post, when, SETTINGS["youtube_channel_id"])
                    elif p == "instagram":
                        result = sites.instagram(bot, post, when, SETTINGS["meta"])
                    else:
                        result = sites.tiktok(bot, post, when)
                    # Mandatory confirmation: only a truthy confirmation
                    # (link / True / {"confirmed": True}) counts as scheduled.
                    link = result.get("link") if isinstance(result, dict) else result
                    confirmed = bool(result.get("confirmed")) if isinstance(result, dict) else bool(result)
                    if a.practice:
                        log("    practice OK (nothing scheduled, sheet untouched)")
                    elif confirmed:
                        post.row[key] = "scheduled"
                        applied[f"{post.row.get('id') or post.title}:{p}"] = row_hash(post.row, p)
                        save_applied(week, applied)
                        if isinstance(link, str) and link:
                            post.row["note"] = (post.row["note"] + f" {LABEL[p]}: {link}").strip()
                        log("    scheduled (platform confirmation seen)")
                    else:
                        post.row[key] = "unverified: no platform confirmation seen"
                        log("    NOT SCHEDULED (unverified): the platform never confirmed it. "
                            "Sheet left not-scheduled so a rerun retries only this one.")
            except SkipPost as e:
                post.row[key] = f"failed: skipped at '{e}'"
                log(f"    skipped: {e}")
            except (StepFailed, Exception) as e:
                post.row[key] = f"failed: {str(e).splitlines()[0][:100]}"
                try:
                    bot.shot("failed")
                except Exception:
                    pass
                log(f"    FAILED: {e}")
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)
            if not a.practice:
                write_rows(week, rows)  # sheet always shows the latest truth
            bot.pause(2, 5)
        close_browser(ctx)

    if bot.helped:
        log("\nSteps you had to do by hand (tell Claude, so they can be fixed):")
        for h in sorted(set(bot.helped)):
            log("  - " + h)
    done = sum(1 for post, p in jobs if post.row[f"{p}_status"] == "scheduled")
    failed = [(post, p) for post, p in jobs
              if post.row[f"{p}_status"].startswith(("failed", "unverified"))]
    log(f"\nScheduled {done} of {len(jobs)} (confirmed only)."
        + (f" {len(failed)} NOT scheduled:" if failed else ""))
    for post, p in failed:
        log(f"  - {LABEL[p]}: {post.title} -> {post.row[f'{p}_status']}")
    if failed and not a.practice:
        log("Rerun the same command to retry only the not-scheduled ones; "
            "confirmed ones are skipped.")
    if not a.practice:
        sync_to_post_hq(posts)


def cmd_mark(a):
    """Seed/correct one status by hand from verified reality, e.g.
    mark WEEK PT-2026-001 instagram scheduled
    Writes the same sheet + applied.json the run reads, so a rerun skips it.
    'not' clears it back to not-scheduled so a rerun retries it."""
    week = Path(a.week).expanduser().resolve()
    rows = read_rows(week)
    applied = load_applied(week)
    for r in rows:
        if r.get("id") == a.id or r.get("slug") == a.id:
            key = f"{r.get('id') or r.get('title')}:{a.platform}"
            if a.status == "scheduled":
                r[f"{a.platform}_status"] = "scheduled"
                applied[key] = row_hash(r, a.platform)
            else:
                r[f"{a.platform}_status"] = ""
                applied.pop(key, None)
            write_rows(week, rows)
            save_applied(week, applied)
            print(f"{r.get('id')} {r.get('title')}: {LABEL[a.platform]} = "
                  f"{'scheduled (rerun will skip)' if a.status == 'scheduled' else 'not scheduled (rerun will do it)'}")
            return
    sys.exit(f"No row with id/slug {a.id} in {week}")


def main():
    ap = argparse.ArgumentParser(description="Schedule a week of videos on YouTube, Instagram and TikTok.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    sub.add_parser("new")
    c = sub.add_parser("check"); c.add_argument("week")
    r = sub.add_parser("run"); r.add_argument("week")
    r.add_argument("--practice", action="store_true")
    r.add_argument("--only")
    r.add_argument("--no-help", action="store_true")
    r.add_argument("--job-timeout", type=int, default=JOB_TIMEOUT,
                   help="seconds allowed per video+platform before it fails and the run moves on")
    m = sub.add_parser("mark", help="set one video+platform status in the sheet/state by hand")
    m.add_argument("week"); m.add_argument("id"); m.add_argument("platform")
    m.add_argument("status", choices=["scheduled", "not"])
    a = ap.parse_args()
    {"setup": cmd_setup, "new": cmd_new, "check": cmd_check, "run": cmd_run,
     "mark": cmd_mark}[a.cmd](a)


if __name__ == "__main__":
    main()

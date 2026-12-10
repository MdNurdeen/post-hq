#!/usr/bin/env python3
"""
Collects posts, views, likes and comments from YouTube, Instagram, Facebook and TikTok,
merges them with the week's schedule (sent by the Mac), and writes
data/dashboard.enc, a password-locked file the phone app reads.

Runs in GitHub Actions (hourly + when you tap Refresh). Secrets come from the
repo's Actions secrets. Nothing here posts anything; it only reads.

  python fetch/fetch_stats.py            # real data
  python fetch/fetch_stats.py --demo     # sample data, to preview the app
"""
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lockbox import lock, unlock  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CFG = json.loads((ROOT / "config.json").read_text())
# Account identifiers are private: they come from Actions secrets, not this
# public repo. config.json in the repo is only a blank template.
for _b in CFG.get("brands", []):
    if os.environ.get("BRAND_NAME"): _b["name"] = os.environ["BRAND_NAME"]
    _b.setdefault("youtube", {})["channel_id"] = os.environ.get("YT_CHANNEL_ID") or _b["youtube"].get("channel_id", "")
    _b.setdefault("instagram", {})["ig_user_id"] = os.environ.get("IG_USER_ID") or _b["instagram"].get("ig_user_id", "")
    _b["instagram"]["username"] = os.environ.get("IG_USERNAME") or _b["instagram"].get("username", "")
    _b.setdefault("facebook", {})["page_id"] = os.environ.get("FB_PAGE_ID") or _b["facebook"].get("page_id", "")
SECRETS = json.loads(os.environ.get("SECRETS_JSON") or "{}")
TIMEOUT = 30
NOW = datetime.now(timezone.utc)
warnings = []


def secret(name):
    return (SECRETS.get(name) or os.environ.get(name) or "").strip()


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s):
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    if re.match(r".*[+-]\d{4}$", s):
        s = s[:-2] + ":" + s[-2:]
    return datetime.fromisoformat(s).astimezone(timezone.utc)


def set_secret(name, value):
    """Save a renewed token back into the repo's secrets (needs GH_SECRETS_TOKEN)."""
    token = secret("GH_SECRETS_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return False
    r = subprocess.run(["gh", "secret", "set", name, "--repo", repo, "--body", value],
                       env={**os.environ, "GH_TOKEN": token}, capture_output=True, text=True)
    if r.returncode != 0:
        warnings.append(f"Couldn't save renewed {name}: {r.stderr.strip()[:150]}")
        return False
    return True


# ---------------- YouTube ----------------

def youtube(cfg):
    key, cid = secret(cfg.get("api_key_secret", "YT_API_KEY")), cfg.get("channel_id", "").strip()
    if not key or not cid:
        return {"ok": False, "error": "Not set up yet (needs YouTube API key and channel ID)."}
    base = "https://www.googleapis.com/youtube/v3"

    def get(path, **params):
        r = requests.get(f"{base}/{path}", params={**params, "key": key}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"YouTube {path}: {r.status_code} {r.text[:200]}")
        return r.json()

    ch = get("channels", part="snippet,statistics,contentDetails", id=cid)["items"]
    if not ch:
        return {"ok": False, "error": "Channel ID not found."}
    ch = ch[0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [i["contentDetails"]["videoId"]
           for i in get("playlistItems", part="contentDetails", playlistId=uploads, maxResults=30).get("items", [])]
    posts = []
    if ids:
        for v in get("videos", part="snippet,statistics", id=",".join(ids)).get("items", []):
            s, st = v["snippet"], v.get("statistics", {})
            posts.append({
                "id": v["id"], "title": s["title"], "text": s.get("description", "")[:300],
                "url": f"https://youtu.be/{v['id']}",
                "thumb": (s.get("thumbnails", {}).get("medium") or s.get("thumbnails", {}).get("default") or {}).get("url", ""),
                "published_at": s["publishedAt"],
                "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)), "shares": None,
            })
    comments = []
    try:
        titles = {p["id"]: p["title"] for p in posts}
        for t in get("commentThreads", part="snippet,replies", allThreadsRelatedToChannelId=cid,
                     maxResults=50, order="time").get("items", []):
            c = t["snippet"]["topLevelComment"]["snippet"]
            vid = t["snippet"].get("videoId", "")
            mine = (c.get("authorChannelId") or {}).get("value") == cid
            thread = sorted(({"author": r["snippet"].get("authorDisplayName", ""),
                              "text": r["snippet"].get("textOriginal", ""),
                              "at": r["snippet"].get("publishedAt"),
                              "mine": (r["snippet"].get("authorChannelId") or {}).get("value") == cid}
                             for r in (t.get("replies") or {}).get("comments", [])), key=lambda r: r["at"] or "")
            answered = any(r["mine"] for r in thread)      # we answered at least once
            comments.append({"post_id": vid, "post_title": titles.get(vid, ""), "author": c.get("authorDisplayName", ""),
                             "text": c.get("textOriginal", ""), "at": c.get("publishedAt"), "likes": c.get("likeCount", 0),
                             "url": f"https://www.youtube.com/watch?v={vid}&lc={t['id']}",
                             "replied": answered, "mine": mine, "thread": thread, "id": t["id"]})
    except Exception as e:  # comments disabled, etc.
        warnings.append(f"YouTube comments: {e}")
    st = ch.get("statistics", {})
    return {"ok": True, "account": {"name": ch["snippet"]["title"], "followers": int(st.get("subscriberCount", 0)),
                                    "total_views": int(st.get("viewCount", 0)), "posts": int(st.get("videoCount", 0)),
                                    "url": f"https://www.youtube.com/channel/{cid}"},
            "posts": posts, "comments": comments}


# ---------------- Instagram ----------------

def instagram(cfg, meta):
    name = cfg.get("token_secret", "")
    token = secret(name)
    if not token:
        return {"ok": False, "error": "Not set up yet (needs Instagram token)."}
    base = "https://graph.instagram.com"
    ver = cfg.get("api_version", "v21.0")

    # Two kinds of token work:
    #  - Instagram Login token (starts "IG"): graph.instagram.com, lasts 60 days, renewed weekly here.
    #  - Facebook / Meta Business token (starts "EAA"): graph.facebook.com via the linked Page.
    facebook = token.startswith("EAA")
    if facebook:
        base = "https://graph.facebook.com"
    # Long-lived tokens last 60 days; renew weekly and save back to secrets.
    last = meta.get(f"ig_refreshed_{name}")
    if not facebook and (not last or NOW - parse_time(last) > timedelta(days=7)):
        r = requests.get(f"{base}/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=TIMEOUT)
        if r.ok and r.json().get("access_token"):
            new = r.json()["access_token"]
            if set_secret(name, new):
                token = new
                meta[f"ig_refreshed_{name}"] = iso(NOW)
                meta[f"ig_expires_{name}"] = iso(NOW + timedelta(seconds=int(r.json().get("expires_in", 5184000))))
            else:
                warnings.append("Instagram token renewed but not saved: add GH_SECRETS_TOKEN (see README).")
        else:
            warnings.append(f"Instagram token renewal failed: {r.text[:150]}")

    def get(path, **params):
        r = requests.get(f"{base}/{ver}/{path}", params={**params, "access_token": token}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"Instagram {path}: {r.status_code} {r.text[:200]}")
        return r.json()

    if facebook:
        ig_id = cfg.get("ig_user_id", "")
        if not ig_id:
            pages = get("me/accounts", fields="name,instagram_business_account{id,username}").get("data", [])
            linked = [p["instagram_business_account"] for p in pages if p.get("instagram_business_account")]
            want = cfg.get("username", "").lstrip("@").lower()
            pick = [x for x in linked if want and x.get("username", "").lower() == want] or linked
            if not pick:
                return {"ok": False, "error": "This token sees no Instagram account linked to a Facebook Page."}
            ig_id = pick[0]["id"]
        me = get(ig_id, fields="username,followers_count,media_count")
        media_path = f"{ig_id}/media"
    else:
        me = get("me", fields="user_id,username,followers_count,media_count")
        media_path = "me/media"
    media = get(media_path, limit=30, fields="id,caption,media_type,media_product_type,permalink,timestamp,"
                                              "like_count,comments_count,thumbnail_url,media_url").get("data", [])
    posts, comments = [], []
    for i, m in enumerate(media):
        cap = m.get("caption", "") or ""
        views = None
        if i < 15:
            for metric in ("views", "plays", "reach"):
                try:
                    ins = get(f"{m['id']}/insights", metric=metric).get("data", [])
                    if ins:
                        views = ins[0]["values"][0]["value"]
                        break
                except Exception:
                    continue
        posts.append({
            "id": m["id"], "title": cap.split("\n")[0][:120] or "(no caption)", "text": cap[:300],
            "url": m.get("permalink", ""), "thumb": m.get("thumbnail_url") or m.get("media_url", ""),
            "published_at": m.get("timestamp"), "views": views,
            "likes": m.get("like_count"), "comments": m.get("comments_count", 0), "shares": None,
        })
        if i < 12 and m.get("comments_count"):
            try:
                own = (me.get("username") or "").lower()
                for c in get(f"{m['id']}/comments", fields="id,text,username,timestamp,like_count,replies{username,text,timestamp}", limit=25).get("data", []):
                    reps = sorted((c.get("replies") or {}).get("data", []), key=lambda r: r.get("timestamp") or "")
                    thread = [{"author": r.get("username", ""), "text": r.get("text", ""), "at": r.get("timestamp"),
                               "mine": (r.get("username") or "").lower() == own} for r in reps]
                    comments.append({"post_id": m["id"], "post_title": posts[-1]["title"], "author": c.get("username", ""),
                                     "text": c.get("text", ""), "at": c.get("timestamp"), "likes": c.get("like_count", 0),
                                     "url": m.get("permalink", ""),
                                     "replied": any(r["mine"] for r in thread), "id": c.get("id"),
                                     "mine": (c.get("username") or "").lower() == own, "thread": thread})
            except Exception as e:
                warnings.append(f"Instagram comments: {e}")
    comments.sort(key=lambda c: c["at"] or "", reverse=True)
    exp = meta.get(f"ig_expires_{name}")
    return {"ok": True, "account": {"name": "@" + me.get("username", ""), "followers": me.get("followers_count"),
                                    "posts": me.get("media_count"), "url": f"https://instagram.com/{me.get('username', '')}",
                                    "token_expires": exp},
            "posts": posts, "comments": comments[:40]}



# ---------------- Facebook ----------------

def facebook(cfg):
    """Facebook Page, read-only via a Page access token.

    Mirrors instagram()'s output shape ({ok, account, posts, comments}) so
    the app needs no special casing. Views come from post insights when
    Meta allows them and stay None (shown as –) when it doesn't.
    """
    name = cfg.get("token_secret", "FB_PAGE_TOKEN_PEOPLE_TELLS")
    token = secret(name)
    page_id = str(cfg.get("page_id", "")).strip()
    if not token or not page_id:
        return {"ok": False, "error": "Not set up yet (needs Facebook Page token)."}
    base = "https://graph.facebook.com"
    ver = cfg.get("api_version", "v21.0")

    def get(path, tok=None, **params):
        r = requests.get(f"{base}/{ver}/{path}",
                         params={**params, "access_token": tok or token}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"Facebook {path}: {r.status_code} {r.text[:200]}")
        return r.json()

    # The stored token is a system-user (user-type) token. /posts rejects
    # user tokens ("User Access Token Is Not Supported", subcode 2069032),
    # so exchange it for the Page access token first and use that below.
    try:
        page = get(page_id, fields="access_token,name,fan_count,followers_count,link")
    except Exception as e:
        return {"ok": False, "error": f"Facebook Page token exchange failed: {e}"}
    page_token = page.get("access_token")
    if not page_token:
        return {"ok": False, "error": "Facebook Page token exchange failed: "
                                      "no access_token in Page response "
                                      "(system user may lack Page access)."}
    token = page_token
    raw = get(f"{page_id}/published_posts", limit=30,
              fields="id,message,created_time,permalink_url,full_picture,shares,"
                     "reactions.summary(true).limit(0),comments.summary(true).limit(0)").get("data", [])
    posts, comments = [], []
    for i, m in enumerate(raw):
        msg = m.get("message", "") or ""
        views = None
        if i < 15:
            for metric in ("post_video_views", "post_impressions_unique", "post_impressions"):
                try:
                    ins = get(f"{m['id']}/insights", metric=metric).get("data", [])
                    if ins and ins[0].get("values"):
                        views = ins[0]["values"][0].get("value")
                        break
                except Exception:
                    continue
        likes = ((m.get("reactions") or {}).get("summary") or {}).get("total_count")
        ncomments = ((m.get("comments") or {}).get("summary") or {}).get("total_count", 0)
        posts.append({
            "id": m["id"], "title": msg.split("\n")[0][:120] or "(no caption)", "text": msg[:300],
            "url": m.get("permalink_url", ""), "thumb": m.get("full_picture", ""),
            "published_at": m.get("created_time"), "views": views,
            "likes": likes, "comments": ncomments,
            "shares": (m.get("shares") or {}).get("count"),
        })
        if i < 12 and ncomments:
            try:
                for c in get(f"{m['id']}/comments",
                             fields="id,message,from{id,name},created_time,like_count,"
                                    "comments.limit(25){id,message,from{id,name},created_time}",
                             limit=25).get("data", []):
                    author = c.get("from") or {}
                    reps = sorted(((c.get("comments") or {}).get("data", [])),
                                  key=lambda r: r.get("created_time") or "")
                    thread = [{"author": (r.get("from") or {}).get("name", ""),
                               "text": r.get("message", ""), "at": r.get("created_time"),
                               "mine": str((r.get("from") or {}).get("id", "")) == page_id} for r in reps]
                    comments.append({"post_id": m["id"], "post_title": posts[-1]["title"],
                                     "author": author.get("name", ""), "text": c.get("message", ""),
                                     "at": c.get("created_time"), "likes": c.get("like_count", 0),
                                     "url": m.get("permalink_url", ""),
                                     "replied": any(r["mine"] for r in thread), "id": c.get("id"),
                                     "mine": str(author.get("id", "")) == page_id, "thread": thread})
            except Exception as e:
                warnings.append(f"Facebook comments: {e}")
    comments.sort(key=lambda c: c["at"] or "", reverse=True)
    followers = page.get("followers_count")
    if followers is None:
        followers = page.get("fan_count")
    return {"ok": True, "account": {"name": page.get("name", ""), "followers": followers,
                                    "posts": None, "url": page.get("link") or f"https://www.facebook.com/{page_id}"},
            "posts": posts, "comments": comments[:40]}

# ---------------- TikTok ----------------

def tiktok(cfg):
    if not cfg.get("enabled"):
        return {"ok": False, "error": "Waiting on TikTok's app review."}
    ck, cs = secret(cfg["client_key_secret"]), secret(cfg["client_secret_secret"])
    rname = cfg["refresh_token_secret"]
    rt = secret(rname)
    if not (ck and cs and rt):
        return {"ok": False, "error": "Not set up yet (needs TikTok keys)."}
    r = requests.post("https://open.tiktokapis.com/v2/oauth/token/",
                      data={"client_key": ck, "client_secret": cs, "grant_type": "refresh_token", "refresh_token": rt},
                      headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=TIMEOUT)
    tok = r.json()
    if "access_token" not in tok:
        return {"ok": False, "error": f"TikTok login expired, reconnect: {str(tok)[:150]}"}
    if tok.get("refresh_token") and tok["refresh_token"] != rt:
        set_secret(rname, tok["refresh_token"])
    h = {"Authorization": f"Bearer {tok['access_token']}"}
    u = requests.get("https://open.tiktokapis.com/v2/user/info/",
                     params={"fields": "display_name,username,follower_count,likes_count,video_count"},
                     headers=h, timeout=TIMEOUT).json().get("data", {}).get("user", {})
    fields = "id,title,video_description,create_time,cover_image_url,share_url,view_count,like_count,comment_count,share_count"
    vids = requests.post("https://open.tiktokapis.com/v2/video/list/", params={"fields": fields},
                         json={"max_count": 20}, headers={**h, "Content-Type": "application/json"},
                         timeout=TIMEOUT).json().get("data", {}).get("videos", [])
    posts = [{
        "id": v["id"], "title": (v.get("title") or v.get("video_description") or "")[:120] or "(no caption)",
        "text": (v.get("video_description") or "")[:300], "url": v.get("share_url", ""),
        "thumb": v.get("cover_image_url", ""), "published_at": iso(datetime.fromtimestamp(v["create_time"], timezone.utc)),
        "views": v.get("view_count"), "likes": v.get("like_count"), "comments": v.get("comment_count"),
        "shares": v.get("share_count"),
    } for v in vids]
    return {"ok": True, "account": {"name": "@" + (u.get("username") or u.get("display_name", "")),
                                    "followers": u.get("follower_count"), "total_likes": u.get("likes_count"),
                                    "posts": u.get("video_count"), "url": f"https://www.tiktok.com/@{u.get('username', '')}"},
            "posts": posts, "comments": [], "note": "TikTok doesn't share comment text, only counts."}


# ---------------- schedule merge ----------------

def norm(s):
    s = unicodedata.normalize("NFKD", s or "").lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def merge_schedule(items, platforms):
    out = []
    for it in items:
        row = {"title": it.get("title", ""), "video": it.get("video", ""), "platforms": {}}
        for p, slot in (it.get("platforms") or {}).items():
            when = parse_time(slot.get("time"))
            pdata = platforms.get(p, {})
            match = None
            key = norm(it.get("title"))[:40]
            for post in pdata.get("posts", []):
                hay = norm(post.get("title", "") + " " + post.get("text", ""))
                pt = parse_time(post.get("published_at"))
                if (key and key in hay) or (when and pt and abs((pt - when).total_seconds()) < 20 * 60):
                    match = post
                    break
            sched = slot.get("scheduler", "")
            if match:
                status = "posted"
            elif sched.startswith("failed"):
                status = "failed"
            elif when and when > NOW:
                status = "upcoming"
            elif when and NOW - when < timedelta(minutes=45):
                status = "posting"
            elif not pdata.get("ok"):
                status = "unknown"
            else:
                status = "missing"
            row["platforms"][p] = {
                "time": iso(when) if when else None, "status": status, "scheduler": sched,
                "url": match["url"] if match else "",
                "stats": {k: match.get(k) for k in ("views", "likes", "comments", "shares")} if match else None,
            }
        out.append(row)
    out.sort(key=lambda r: min([v["time"] or "9" for v in r["platforms"].values()] or ["9"]))
    return out


# ---------------- demo ----------------

def demo_data():
    import random
    random.seed(7)
    titles = ["Leo Finds the Lost Wallet", "The Neighbour Who Never Waved", "Leo's First Day at the Bakery",
              "Why Leo Kept the Old Key", "The Bus Driver's Secret", "Leo Says Sorry", "The Letter Under the Door",
              "Leo and the Stray Cat", "A Promise on the Bridge", "Leo Meets His Hero"]
    local = timezone(timedelta(hours=-4))
    def at(day, hour):
        d = NOW.astimezone(local).replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=day)
        return iso(d)
    plat = {}
    for p, mult in (("youtube", 3.0), ("instagram", 1.6), ("tiktok", 2.2)):
        posts = []
        for k, t in enumerate(titles[:6]):
            v = int(random.randint(800, 9000) * mult / (k + 1) ** 0.4)
            posts.append({"id": f"{p}{k}", "title": t, "text": t, "url": "#", "thumb": "",
                          "published_at": at(-k, 9 if p == "youtube" else 12 if p == "instagram" else 18),
                          "views": v, "likes": int(v * random.uniform(.04, .09)),
                          "comments": random.randint(3, 60), "shares": random.randint(2, 80) if p == "tiktok" else None})
        plat[p] = {"ok": True, "posts": posts,
                   "account": {"name": b["name"] if p == "youtube" else "@" + (b.get("instagram", {}).get("username") or "account"),
                               "followers": {"youtube": 1840, "instagram": 3120, "tiktok": 5410}[p],
                               "posts": len(posts), "url": "#"}}
    plat["youtube"]["comments"] = [
        {"post_id": "youtube0", "post_title": titles[0], "author": "@maria.k", "text": "I did not expect that ending 😭 Leo deserves better", "at": at(0, 8), "likes": 24, "url": "#"},
        {"post_id": "youtube1", "post_title": titles[1], "author": "@dev_r", "text": "Part 2 when??", "at": at(-1, 20), "likes": 11, "url": "#"},
        {"post_id": "youtube0", "post_title": titles[0], "author": "@sam", "text": "The animation keeps getting better", "at": at(-1, 15), "likes": 6, "url": "#"}]
    plat["instagram"]["comments"] = [
        {"post_id": "instagram0", "post_title": titles[0], "author": "nadia.writes", "text": "This made my morning ❤️", "at": at(0, 7), "likes": 9, "url": "#"},
        {"post_id": "instagram2", "post_title": titles[2], "author": "torontofoodie", "text": "Which bakery is this based on?", "at": at(-2, 14), "likes": 3, "url": "#"}]
    plat["tiktok"]["comments"] = []
    plat["tiktok"]["note"] = "TikTok doesn't share comment text, only counts."
    # 6 already posted (days -5..0), 4 upcoming (days 1..4)
    sched = []
    for k, t in enumerate(titles):
        d = k - 5
        sched.append({"title": t, "platforms": {
            "youtube": {"time": at(d, 9), "scheduler": "scheduled"},
            "instagram": {"time": at(d, 12), "scheduler": "failed: couldn't find the Schedule button" if k == 7 else "scheduled"},
            "tiktok": {"time": at(d, 18), "scheduler": "scheduled"}}})
    # make demo posts line up with the schedule
    for p, hour in (("youtube", 9), ("instagram", 12), ("tiktok", 18)):
        for k, post in enumerate(plat[p]["posts"]):
            post["title"] = post["text"] = titles[5 - k]
            post["published_at"] = at(-k, hour)
    plat["tiktok"]["posts"] = [x for x in plat["tiktok"]["posts"] if x["published_at"] <= iso(NOW)]
    plat["youtube"]["posts"] = [x for x in plat["youtube"]["posts"] if x["published_at"] <= iso(NOW)]
    plat["instagram"]["posts"] = [x for x in plat["instagram"]["posts"] if x["published_at"] <= iso(NOW)]
    return plat, sched


# ---------------- main ----------------

def main():
    demo = "--demo" in sys.argv
    password = secret("DASHBOARD_PASSWORD") or (os.environ.get("DEMO_PASSWORD") if demo else "")
    if not password:
        print("DASHBOARD_PASSWORD secret not set yet, so keeping the sample data. See README.")
        return
    meta_path = DATA / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    brands_out = []
    for b in CFG["brands"]:
        if demo:
            plats, items = demo_data()
        else:
            plats = {}
            for p, fn in (("youtube", lambda: youtube(b.get("youtube", {}))),
                          ("instagram", lambda: instagram(b.get("instagram", {}), meta)),
                          ("facebook", lambda: facebook(b.get("facebook", {}))),
                          ("tiktok", lambda: tiktok(b.get("tiktok", {})))):
                try:
                    plats[p] = fn()
                except Exception as e:
                    plats[p] = {"ok": False, "error": str(e)[:300]}
                    print(f"{p} failed: {e}", file=sys.stderr)
            items = []
            sp = DATA / "schedule.enc"
            if sp.exists():
                try:
                    items = [i for i in unlock(sp.read_text(), password).get("items", [])
                             if i.get("brand", b["name"]) == b["name"]]
                except Exception as e:
                    warnings.append(f"Couldn't read schedule from the Mac: {e}")
        brands_out.append({"name": b["name"], "platforms": plats, "schedule": merge_schedule(items, plats)})
        for p, d in plats.items():
            print(f"{p}: {'ok, ' + str(len(d.get('posts', []))) + ' posts' if d.get('ok') else d.get('error')}")

    out = {"generated_at": iso(NOW), "timezone": CFG.get("timezone", "America/Halifax"),
           "brands": brands_out, "warnings": warnings, "demo": demo}
    DATA.mkdir(exist_ok=True)
    (DATA / "dashboard.enc").write_text(lock(out, password))
    if not demo:
        meta_path.write_text(json.dumps(meta, indent=1))
    print("wrote data/dashboard.enc")


if __name__ == "__main__":
    main()

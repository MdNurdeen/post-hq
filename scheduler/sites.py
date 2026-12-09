"""
The three schedulers, done the way a person would in the browser.

Each function fills everything in, checks it, then clicks the site's own
Schedule button (or stops there in practice mode). When a site has changed
and a step can't be found, Bot.step pauses and asks you to do that one click.
Returns the post's link when the site shows one.
"""
import re
import time
from datetime import datetime

from bot import Bot, StepFailed


def _wait_text(page, pattern, timeout):
    page.get_by_text(re.compile(pattern, re.I)).first.wait_for(timeout=timeout)


# ======================= YouTube Studio =======================

def youtube(bot: Bot, post, when: datetime, channel_id: str):
    p = bot.page
    bot.label = "youtube"
    p.goto(f"https://studio.youtube.com/channel/{channel_id}", wait_until="domcontentloaded")
    bot.pause(2, 3)
    # Safety: only ever upload to the right channel.
    bot.check("Make sure YouTube Studio is on the People Tells channel",
              lambda: channel_id in p.url,
              hint="Switch YouTube Studio to the People Tells Official channel (top-right picture > Switch account).")
    if channel_id not in p.url:
        raise StepFailed("YouTube Studio isn't on the People Tells channel")

    def open_upload():
        icon = p.locator("#upload-icon").filter(visible=True)
        if icon.count():
            icon.first.click()
            return
        bot.visible(p.get_by_role("button", name="Create", exact=True)).click()
        bot.pause()
        bot.visible(p.locator("#text-item-0"), p.get_by_text("Upload videos", exact=True)).click()
    bot.step("Open Upload videos", open_upload)

    bot.step("Choose the video file",
             lambda: p.locator('input[type="file"]').first.set_input_files(str(post.video)),
             hint=f"Drag in: {post.video}")
    bot.step("Wait for the details form",
             lambda: p.locator("#title-textarea").first.wait_for(timeout=60000))

    bot.step("Type the title",
             lambda: bot.type_into(p.locator("#title-textarea #textbox").first, post.title))
    if post.description:
        bot.step("Type the description",
                 lambda: bot.type_into(p.locator("#description-textarea #textbox").first, post.description))
    if post.thumbnail:
        bot.step("Add the thumbnail",
                 lambda: p.locator('input[type="file"][accept*="image"]').first.set_input_files(str(post.thumbnail)),
                 optional=True)

    bot.step("Choose 'No, it's not made for kids'",
             lambda: bot.visible(p.locator('[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]'),
                                 p.get_by_role("radio", name=re.compile("not made for kids", re.I))).click())

    for i in range(3):
        bot.step(f"Click Next ({i + 1} of 3)", lambda: p.locator("#next-button").first.click())
        bot.pause(1, 2)

    bot.step("Open the Schedule section",
             lambda: bot.visible(p.locator("#second-container-expand-button"),
                                 p.get_by_text(re.compile(r"^\s*Schedule\s*$"))).click())
    date_txt = when.strftime("%b %-d, %Y")            # Dec 14, 2026
    time_txt = when.strftime("%-I:%M %p")             # 9:00 AM

    def set_date():
        p.locator("#datepicker-trigger").first.click()
        bot.pause()
        box = bot.visible(p.locator("ytcp-date-picker tp-yt-paper-input input"),
                          p.locator("ytcp-date-picker input"))
        box.fill(date_txt)
        box.press("Enter")
    bot.step(f"Set the date to {date_txt}", set_date)

    def set_time():
        box = bot.visible(p.locator("#time-of-day-container input"),
                          p.locator("ytcp-datetime-picker #time-of-day-trigger input"),
                          p.locator("ytcp-datetime-picker input").last)
        box.click()
        box.fill(time_txt)
        box.press("Enter")
    bot.step(f"Set the time to {time_txt}", set_time)

    def squash(t):
        return re.sub(r"[^0-9apm:]", "", (t or "").lower())   # drops odd spaces like 9:00\u202fAM

    def youtube_schedule_ok():
        if date_txt not in p.locator("#datepicker-trigger").first.inner_text():
            return False
        vals = [squash(i.input_value()) for i in p.locator("ytcp-datetime-picker input, #time-of-day-container input").all()]
        return squash(time_txt) in vals
    bot.check(f"Check date is {date_txt} and time is {time_txt}", youtube_schedule_ok,
              hint=f"Make sure the schedule says {date_txt}, {time_txt}.")

    link = ""
    try:
        link = p.locator('a[href*="youtu.be/"], a[href*="youtube.com/shorts/"]').first.get_attribute("href", timeout=3000) or ""
    except Exception:
        pass

    # Closing the browser mid-upload would cancel it, so wait for the upload to finish.
    bot.log("    waiting for the upload to finish...")
    bot.step("Wait for the upload to finish",
             lambda: _wait_text(p, r"Upload complete|Checks complete|Processing|No issues found", 45 * 60 * 1000))

    if bot.final_click("Schedule", lambda: p.locator("#done-button").first.click()):
        bot.step("Confirm YouTube scheduled it",
                 lambda: _wait_text(p, r"scheduled|Video published", 60000), optional=True)
        bot.shot("done")
    return link


# ======================= Meta Business Suite (Instagram) =======================

def instagram(bot: Bot, post, when: datetime, meta):
    p = bot.page
    bot.label = "instagram"
    url = (f"https://business.facebook.com/latest/reels_composer?asset_id={meta['page_id']}"
           f"&business_id={meta['business_id']}")
    p.goto(url, wait_until="domcontentloaded")
    bot.pause(3, 4)

    ig = meta.get("instagram_username", "")

    if not meta.get("also_facebook", False):
        def instagram_only():
            bot.visible(p.get_by_text(re.compile(r"People Tells and people_tells|and " + ig, re.I)),
                        p.get_by_role("combobox", name=re.compile("Post to", re.I)), timeout=8000).click()
            bot.pause()
            fb = p.get_by_role("checkbox", name=re.compile(r"^" + re.escape(meta.get("page_name", "People Tells")) + r"$", re.I)).filter(visible=True)
            if not fb.count():
                fb = p.get_by_role("checkbox").filter(visible=True).filter(has_not_text=ig)
            if fb.count() and fb.first.is_checked():
                fb.first.click()
            p.keyboard.press("Escape")
        bot.step(f"Set 'Post to' to Instagram @{ig} only", instagram_only,
                 hint=f"Open 'Post to' and untick the Facebook Page, keep @{ig}. (Or leave both if you want Facebook too.)")

    def add_video():
        with p.expect_file_chooser(timeout=15000) as fc:
            bot.visible(p.get_by_role("button", name=re.compile(r"^Add Video$", re.I)),
                        p.get_by_text("Add Video", exact=True)).click()
            bot.pause(0.6, 1.0)
            up = p.get_by_text(re.compile(r"Upload from (computer|desktop)", re.I)).filter(visible=True)
            if up.count():
                up.first.click()
        fc.value.set_files(str(post.video))
    bot.step("Add the video", add_video, hint=f"Click 'Add Video' and choose: {post.video}")
    bot.step("Wait for the video to load",
             lambda: p.get_by_role("button", name=re.compile(r"^Next$")).filter(visible=True).first.wait_for(timeout=10 * 60 * 1000),
             optional=True)
    bot.pause(3, 5)

    caption = post.caption or post.title
    bot.step("Type the caption",
             lambda: bot.type_into(bot.visible(p.locator('[contenteditable="true"][role="textbox"]'),
                                               p.locator('[contenteditable="true"]')), caption))

    def on_share_step():
        return (p.get_by_role("radio", name=re.compile("Schedule", re.I)).filter(visible=True).count()
                or p.get_by_text(re.compile(r"Scheduling options|Schedule for later", re.I)).filter(visible=True).count())

    def go_to_share():
        for _ in range(4):
            if on_share_step():
                return
            nxt = p.get_by_role("button", name=re.compile(r"^Next$")).filter(visible=True).last
            deadline = time.time() + 10 * 60          # Next stays grey until Meta has processed the video
            while not nxt.is_enabled():
                if time.time() > deadline:
                    raise StepFailed("Next never became clickable")
                time.sleep(2)
            nxt.click()
            bot.pause(3, 4)
        if not on_share_step():
            raise StepFailed("didn't reach the Share step")
    bot.step("Click Next until the Share step (with scheduling)", go_to_share,
             hint="Click Next until you see the scheduling options.")

    bot.dump_html("meta-share-step")

    def choose_schedule():
        sec = p.locator("div").filter(has_text="Scheduling options").filter(
            has=p.get_by_text("Share now", exact=True)).last
        sec.get_by_text("Schedule", exact=True).first.click()
        bot.pause(1, 2)
        p.locator('input[placeholder*="mm/dd/yyyy" i]').filter(visible=True).first.wait_for(timeout=8000)
    bot.step("Choose 'Schedule' under Scheduling options", choose_schedule)
    bot.dump_html("meta-scheduling")

    date_slash = when.strftime("%m/%d/%Y")
    date_long = when.strftime("%b %-d, %Y")
    hh, mm, ap = when.strftime("%I"), when.strftime("%M"), when.strftime("%p")

    def date_boxes():
        return p.locator('input[placeholder*="mm/dd/yyyy" i]').filter(visible=True).all()

    def set_dates():
        boxes = date_boxes()
        if not boxes:
            raise StepFailed("no date boxes")
        for box in boxes:                      # one for Facebook, one for Instagram
            box.focus()
            p.keyboard.press("ControlOrMeta+A")
            p.keyboard.type(date_slash, delay=40)
            p.keyboard.press("Tab")            # Tab (not Enter/Escape) closes the calendar and keeps the date
            bot.pause(0.5, 1)
        bad = [b.input_value() for b in date_boxes() if b.input_value() != date_long]
        if bad:
            raise StepFailed(f"date shows {bad[0]}")
    bot.step(f"Set the date to {date_long} (Facebook and Instagram)", set_dates,
             hint=f"Set both dates to {date_long}.")

    want_h, want_m, want_pm = str(int(hh)), int(mm), 1 if ap == "PM" else 0

    def spins(label):
        return p.locator(f'input[role="spinbutton"][aria-label="{label}"]').filter(visible=True).all()

    def times_ok():
        hs, ms, ps = spins("hours"), spins("minutes"), spins("meridiem")
        return (hs and all(x.get_attribute("aria-valuenow") == want_h for x in hs)
                and all(int(x.get_attribute("aria-valuenow") or -1) == want_m for x in ms)
                and all(int(x.get_attribute("aria-valuenow") or -1) == want_pm for x in ps))

    def set_times():
        hs, ms, ps = spins("hours"), spins("minutes"), spins("meridiem")
        if not hs:
            raise StepFailed("no time boxes")
        for i in range(len(hs)):               # Facebook row, then Instagram row
            for box, text in ((hs[i], hh), (ms[i] if i < len(ms) else None, mm),
                              (ps[i] if i < len(ps) else None, ap[0])):
                if box is None:
                    continue
                box.focus()
                p.keyboard.type(text, delay=80)
                bot.pause(0.2, 0.4)
        p.keyboard.press("Tab")
        bot.pause(0.5, 1)
        if not times_ok():
            raise StepFailed("time didn't take")
    bot.step(f"Set the time to {when:%-I:%M %p} (Facebook and Instagram)", set_times,
             hint=f"Set both times to {when:%-I:%M %p}.")

    bot.check(f"Check both rows show {date_long} {when:%-I:%M %p}",
              lambda: all(b.input_value() == date_long for b in date_boxes()) and times_ok(),
              hint=f"Make sure Facebook AND Instagram both say {date_long} at {when:%-I:%M %p}.")

    if bot.final_click("Schedule", lambda: p.get_by_role("button", name=re.compile(r"^Schedule$")).filter(visible=True).last.click()):
        bot.step("Confirm Meta scheduled it",
                 lambda: _wait_text(p, r"scheduled|Your reel", 120000), optional=True)
        bot.shot("done")
    return ""


# ======================= TikTok Studio =======================

def tiktok(bot: Bot, post, when: datetime):
    p = bot.page
    bot.label = "tiktok"
    p.goto("https://www.tiktok.com/tiktokstudio/upload?from=webapp", wait_until="domcontentloaded")
    bot.pause(3, 4)

    def choose():
        inp = p.locator('input[type="file"]')
        if inp.count():
            inp.first.set_input_files(str(post.video))
            return
        with p.expect_file_chooser(timeout=15000) as fc:
            bot.visible(p.get_by_role("button", name=re.compile("Select video", re.I))).click()
        fc.value.set_files(str(post.video))
    bot.step("Choose the video file", choose, hint=f"Click 'Select video' and choose: {post.video}")
    bot.step("Wait for the upload",
             lambda: _wait_text(p, r"Uploaded", 20 * 60 * 1000))

    def dismiss_popups():
        for name in ("Got it", "Allow", "Not now", "OK"):
            btn = p.get_by_role("button", name=name, exact=True).filter(visible=True)
            if btn.count():
                btn.first.click()
                bot.pause(0.4, 0.8)

    caption = post.caption or post.title

    def type_caption():
        dismiss_popups()
        box = bot.visible(p.locator(".public-DraftEditor-content"), p.locator('[contenteditable="true"]'))
        bot.type_into(box, caption)
        p.keyboard.press("Escape")          # close any hashtag suggestion list
        if caption.split()[0].lower() not in box.inner_text().lower():
            raise StepFailed("caption didn't take")
    bot.step("Type the caption", type_caption)

    date_re = re.compile(r"^[A-Z][a-z]{2} \d{1,2}, \d{4}$")     # Dec 8, 2026
    time_re = re.compile(r"^\d{2}:\d{2}$")                       # 18:40
    want_date, want_time = when.strftime("%b %-d, %Y"), when.strftime("%H:%M")

    def date_field():
        return bot.visible(p.get_by_text(date_re), timeout=6000)

    def time_field():
        return bot.visible(p.get_by_text(time_re), timeout=6000)

    def choose_schedule():
        dismiss_popups()
        p.get_by_text("When to post", exact=True).first.scroll_into_view_if_needed()
        p.get_by_text("Schedule", exact=True).filter(visible=True).first.click()
        bot.pause(1, 2)
        dismiss_popups()
        date_field()                         # appears once Schedule is chosen
    bot.step("Choose 'Schedule' under 'When to post'", choose_schedule)
    bot.dump_html("tiktok-when-to-post")

    def below(field, loc):
        """Visible matches that sit in the popup under a field."""
        fb = field.bounding_box()
        out = []
        for el in loc.filter(visible=True).all():
            bb = el.bounding_box()
            if bb and fb and bb["y"] > fb["y"] + fb["height"] - 2 and abs(bb["x"] - fb["x"]) < 700:
                out.append((el, bb))
        return out

    def set_date():
        f = date_field()
        if f.inner_text().strip() == want_date:
            return
        f.click()
        bot.pause(0.6, 1)
        bot.dump_html("tiktok-date-picker")
        for _ in range(3):                    # move to the right month if needed
            header = p.get_by_text(re.compile(when.strftime("%B") + r"|" + when.strftime("%b") + r"\b")).filter(visible=True)
            if header.count():
                break
            arrows = below(f, p.locator('[class*="arrow" i], [class*="next" i], [aria-label*="next" i]'))
            if not arrows:
                break
            max(arrows, key=lambda t: t[1]["x"])[0].click()
            bot.pause(0.4, 0.7)
        days = below(f, p.get_by_text(str(when.day), exact=True))
        if not days:
            raise StepFailed("day not found in the calendar")
        days[0][0].click()
        bot.pause(0.6, 1)
        if date_field().inner_text().strip() != want_date:
            raise StepFailed(f"date shows {date_field().inner_text().strip()}")
    bot.step(f"Set the date to {want_date}", set_date, hint=f"Pick {want_date}.")

    def set_time():
        f = time_field()
        if f.inner_text().strip() == want_time:
            return
        f.click()
        bot.pause(0.6, 1)
        bot.dump_html("tiktok-time-picker")
        hrs = below(f, p.get_by_text(when.strftime("%H"), exact=True))
        if not hrs:
            raise StepFailed("hour not found")
        hrs.sort(key=lambda t: t[1]["x"])
        hrs[0][0].scroll_into_view_if_needed()
        hrs[0][0].click()
        bot.pause(0.4, 0.7)
        mins = below(f, p.get_by_text(when.strftime("%M"), exact=True))
        mins.sort(key=lambda t: t[1]["x"])
        if not mins:
            raise StepFailed("minute not found")
        mins[-1][0].scroll_into_view_if_needed()
        mins[-1][0].click()                   # minutes are the right-hand column
        bot.pause(0.4, 0.7)
        p.keyboard.press("Escape")
        if time_field().inner_text().strip() != want_time:
            raise StepFailed(f"time shows {time_field().inner_text().strip()}")
    bot.step(f"Set the time to {when:%-I:%M %p} ({want_time})", set_time,
             hint=f"Pick {want_time}.")

    bot.check(f"Check TikTok shows {want_date} {want_time}",
              lambda: date_field().inner_text().strip() == want_date
              and time_field().inner_text().strip() == want_time
              and not p.get_by_text(re.compile("at least 15 minutes", re.I)).filter(visible=True).count(),
              hint=f"Make sure it says {want_date} at {want_time} with no red warning.")

    def click_schedule():
        bot.visible(p.locator('[data-e2e="post_video_button"]'),
                    p.get_by_role("button", name=re.compile(r"^Schedule$"))).click()
    if bot.final_click("Schedule", click_schedule):
        bot.step("Confirm TikTok scheduled it",
                 lambda: _wait_text(p, r"scheduled|Manage your posts", 60000), optional=True)
        bot.shot("done")
    return ""

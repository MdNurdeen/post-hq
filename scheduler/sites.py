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

    bot.step("Choose 'Schedule'",
             lambda: bot.visible(p.get_by_role("radio", name=re.compile(r"^Schedule", re.I)),
                                 p.get_by_role("switch", name=re.compile("Schedule|Set date and time", re.I)),
                                 p.get_by_text(re.compile(r"^Schedule$"))).click())

    date_txt = when.strftime("%m/%d/%Y")
    hh, mm, ap = when.strftime("%-I"), when.strftime("%M"), when.strftime("%p")

    def set_date():
        box = bot.visible(p.locator('input[placeholder*="mm/dd/yyyy" i]'),
                          p.get_by_role("textbox", name=re.compile("date", re.I)))
        box.click()
        box.fill(date_txt)
        box.press("Enter")
    bot.step(f"Set the date to {when:%b %-d, %Y}", set_date)

    def set_time():
        h = bot.visible(p.get_by_role("spinbutton", name=re.compile("hour", re.I)),
                        p.locator('input[aria-label*="hour" i]'))
        h.fill(hh)
        p.locator('[aria-label*="minute" i]').filter(visible=True).first.fill(mm)
        mer = p.locator('[aria-label*="meridiem" i], [aria-label*="AM/PM" i]').filter(visible=True)
        if mer.count():
            mer.first.fill(ap)
    bot.step(f"Set the time to {when:%-I:%M %p}", set_time,
             hint=f"Set the time to {when:%-I:%M %p}.")

    bot.check(f"Check the schedule shows {when:%b %-d, %-I:%M %p}",
              lambda: date_txt in (p.locator('input[placeholder*="mm/dd/yyyy" i]').first.input_value() or ""),
              hint=f"Make sure it says {when:%b %-d, %Y} at {when:%-I:%M %p}.")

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

    caption = post.caption or post.title

    def type_caption():
        box = bot.visible(p.locator(".public-DraftEditor-content"), p.locator('[contenteditable="true"]'))
        bot.type_into(box, caption)
        p.keyboard.press("Escape")          # close any hashtag suggestion list
    bot.step("Type the caption", type_caption)

    for name in ("Got it", "Allow", "Not now"):
        b = p.get_by_role("button", name=name).filter(visible=True)
        if b.count():
            b.first.click()

    bot.step("Choose 'Schedule' under 'When to post'",
             lambda: bot.visible(p.get_by_role("radio", name=re.compile(r"^Schedule", re.I)),
                                 p.get_by_text(re.compile(r"^Schedule$"))).click())
    bot.pause(1, 2)
    for name in ("Allow", "Got it", "Confirm"):
        b = p.get_by_role("button", name=name).filter(visible=True)
        if b.count():
            b.first.click()

    want_date, want_time = when.strftime("%Y-%m-%d"), when.strftime("%H:%M")

    def find_input(pattern):
        for inp in p.locator("input").filter(visible=True).all():
            try:
                if re.match(pattern, inp.input_value() or ""):
                    return inp
            except Exception:
                pass
        raise StepFailed("no such input")

    def set_time():
        box = find_input(r"^\d{2}:\d{2}$")
        box.click()
        bot.pause()
        hours = p.get_by_text(when.strftime("%H"), exact=True).filter(visible=True)
        hours.first.click()
        bot.pause(0.3, 0.6)
        mins = p.get_by_text(when.strftime("%M"), exact=True).filter(visible=True)
        mins.last.click()
        p.keyboard.press("Escape")
    bot.step(f"Set the time to {want_time}", set_time, hint=f"Pick {when:%-I:%M %p} ({want_time}).")

    def set_date():
        box = find_input(r"^\d{4}-\d{2}-\d{2}$")
        box.click()
        bot.pause()
        if box.input_value() != want_date:
            cur = datetime.strptime(box.input_value(), "%Y-%m-%d")
            if (when.year, when.month) != (cur.year, cur.month):
                nxt = p.locator('[class*="arrow"]').filter(visible=True).last
                nxt.click()
                bot.pause(0.3, 0.6)
            p.get_by_text(str(when.day), exact=True).filter(visible=True).first.click()
    bot.step(f"Set the date to {when:%b %-d}", set_date, hint=f"Pick {when:%b %-d}.")

    bot.check(f"Check TikTok shows {want_date} {want_time}",
              lambda: find_input(r"^\d{4}-\d{2}-\d{2}$").input_value() == want_date
              and find_input(r"^\d{2}:\d{2}$").input_value() == want_time,
              hint=f"Make sure it says {want_date} at {want_time}.")

    def click_schedule():
        bot.visible(p.locator('[data-e2e="post_video_button"]'),
                    p.get_by_role("button", name=re.compile(r"^Schedule$"))).click()
    if bot.final_click("Schedule", click_schedule):
        bot.step("Confirm TikTok scheduled it",
                 lambda: _wait_text(p, r"scheduled|Manage your posts", 60000), optional=True)
        bot.shot("done")
    return ""

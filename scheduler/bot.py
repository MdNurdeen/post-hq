"""Shared browser helpers: human pace, screenshots, and the pause-and-ask fallback."""
import random
import re
import sys
import time
from pathlib import Path


class StepFailed(Exception):
    pass


class SkipPost(Exception):
    pass


def beep():
    sys.stdout.write("\a")
    sys.stdout.flush()


class Bot:
    def __init__(self, page, shots_dir: Path, practice=False, ask_for_help=True, log=print):
        self.page = page
        self.shots = shots_dir
        self.shots.mkdir(parents=True, exist_ok=True)
        self.practice = practice
        self.ask_for_help = ask_for_help
        self.log = log
        self.helped = []          # steps a person had to do by hand (so they can be fixed later)
        self.label = ""

    # ---------- pace ----------
    def pause(self, a=0.6, b=1.6):
        time.sleep(random.uniform(a, b))

    def type_into(self, locator, text, clear=True):
        locator.click()
        self.pause(0.2, 0.5)
        if clear:
            self.page.keyboard.press("ControlOrMeta+A")
            self.page.keyboard.press("Backspace")
            self.pause(0.2, 0.4)
        for line_no, line in enumerate(text.split("\n")):
            if line_no:
                self.page.keyboard.press("Shift+Enter")
            if line:
                self.page.keyboard.type(line, delay=random.randint(18, 45))
        self.pause()

    def visible(self, *locators, timeout=8000):
        """First of several possible locators that becomes visible."""
        deadline = time.time() + timeout / 1000
        while time.time() < deadline:
            for loc in locators:
                try:
                    cand = loc.filter(visible=True).first
                    if cand.count() and cand.is_visible():
                        return cand
                except Exception:
                    continue
            time.sleep(0.25)
        raise StepFailed("couldn't find it on the page")

    def dump_html(self, name):
        """Save the page's HTML next to the screenshots, so steps can be fixed when a site changes."""
        try:
            (self.shots / f"{name}.html").write_text(self.page.content(), encoding="utf-8")
        except Exception:
            pass

    def shot(self, name):
        safe = re.sub(r"[^A-Za-z0-9_-]+", "-", f"{self.label}-{name}")[:80]
        path = self.shots / f"{time.strftime('%H%M%S')}-{safe}.png"
        try:
            self.page.screenshot(path=str(path))
        except Exception:
            pass
        return path

    # ---------- steps ----------
    def step(self, desc, fn, optional=False, hint=""):
        """Run one step. If it fails: optional -> skip; otherwise ask the person, or fail the post."""
        try:
            fn()
            self.pause(0.3, 0.9)
            return True
        except SkipPost:
            raise
        except Exception as e:
            if optional:
                self.log(f"    (skipped optional step: {desc})")
                return False
            shot = self.shot("stuck")
            if not self.ask_for_help:
                raise StepFailed(f"{desc}: {str(e).splitlines()[0][:120]}")
            beep()
            print(f"\n    >>> I couldn't: {desc}")
            if hint:
                print(f"        {hint}")
            print(f"        Screenshot: {shot}")
            ans = input("        Do it yourself in the browser window, then press Enter "
                        "(or type s and Enter to skip this post): ").strip().lower()
            if ans == "s":
                raise SkipPost(desc)
            # Often the fix was something else (like signing in), so try the step again first.
            # (Not for clicks like Next, which you may already have done.)
            if desc.startswith(("Click", "Choose '", "Confirm")):
                self.helped.append(desc)
                return True
            try:
                fn()
                self.log(f"    ok, did it after your help: {desc}")
                return True
            except SkipPost:
                raise
            except Exception:
                pass
            self.helped.append(desc)
            return True

    def check(self, desc, ok_fn, hint=""):
        """Verify something before the final click; ask the person if it doesn't look right."""
        try:
            if ok_fn():
                return
        except Exception:
            pass
        self.step(desc, lambda: (_ for _ in ()).throw(StepFailed("check failed")), hint=hint)

    def final_click(self, desc, fn):
        """The Schedule button. In practice mode, stop and let the person look instead."""
        self.shot("before-final")
        if self.practice:
            beep()
            input(f"\n    PRACTICE: everything is filled in. Look it over in the browser.\n"
                  f"    I did NOT click '{desc}'. Press Enter to discard and move on: ")
            return False
        self.step(desc, fn)
        return True

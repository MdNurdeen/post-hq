#!/usr/bin/env python3
"""
Run on the Mac after the weekly scheduling run. Sends the week's schedule
(password-locked) to the GitHub repo so the phone app shows "next up" and
can flag anything that didn't go live.

  python3 tools/push_schedule.py week.json

week.json:
{
  "brand": "Example Brand",
  "items": [
    {"title": "Example title",
     "platforms": {
        "youtube":   {"time": "2026-12-14T09:00:00-04:00", "scheduler": "scheduled"},
        "instagram": {"time": "2026-12-14T12:00:00-04:00", "scheduler": "scheduled"},
        "tiktok":    {"time": "2026-12-14T18:00:00-04:00", "scheduler": "failed: couldn't find date picker"}}}
  ]
}
Items for the same brand replace that brand's old week; other brands are kept.
Needs DASHBOARD_PASSWORD in the environment (or it asks).
"""
import getpass
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fetch"))
from lockbox import lock, unlock  # noqa: E402


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    week = json.loads(Path(sys.argv[1]).read_text())
    pw = os.environ.get("DASHBOARD_PASSWORD") or getpass.getpass("Dashboard password: ")
    brand = week.get("brand") or sys.exit("week.json must include a brand.")
    subprocess.run(["git", "-C", str(ROOT), "pull", "--rebase", "-q"], check=False)
    path = ROOT / "data" / "schedule.enc"
    items = []
    if path.exists():
        items = [i for i in unlock(path.read_text(), pw).get("items", []) if i.get("brand") != brand]
    for i in week["items"]:
        i["brand"] = brand
        items.append(i)
    path.parent.mkdir(exist_ok=True)
    path.write_text(lock({"items": items}, pw))
    subprocess.run(["git", "-C", str(ROOT), "add", "data/schedule.enc"], check=True)
    subprocess.run(["git", "-C", str(ROOT), "commit", "-qm", f"schedule: {brand}"], check=False)
    subprocess.run(["git", "-C", str(ROOT), "push", "-q"], check=True)
    print(f"Sent {len(week['items'])} scheduled videos for {brand}.")


if __name__ == "__main__":
    main()

#!/bin/bash
# Double-click once: installs what the scheduler needs, then opens the sign-in window.
cd "$(dirname "$0")"
python3 -m pip install --user -q playwright cryptography requests || exit 1
if [ ! -d "/Applications/Google Chrome.app" ]; then python3 -m playwright install chromium; fi
python3 scheduler/schedule_week.py setup
read -p "Press Enter to close"

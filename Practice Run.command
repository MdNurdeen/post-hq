#!/bin/bash
# Double-click: fills everything in on each site but never presses Schedule.
cd "$(dirname "$0")"
WEEK=$(ls -d weeks/*/ 2>/dev/null | sort | tail -1)
if [ -z "$WEEK" ]; then echo "No week folder yet. Run: python3 scheduler/schedule_week.py new"; read -p "Press Enter to close"; exit 1; fi
python3 scheduler/schedule_week.py run "$WEEK" --practice
read -p "Press Enter to close"

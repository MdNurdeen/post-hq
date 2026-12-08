#!/bin/bash
# Double-click: practice only Instagram (Meta) and TikTok. Fills everything in, never presses Schedule.
cd "$(dirname "$0")"
WEEK=$(ls -d weeks/*/ 2>/dev/null | sort | tail -1)
python3 scheduler/schedule_week.py run "$WEEK" --practice --only instagram,tiktok
read -p "Press Enter to close"

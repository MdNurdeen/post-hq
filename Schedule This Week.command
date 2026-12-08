#!/bin/bash
# Double-click to schedule the newest week in weeks/. Add --practice by running "Practice Run.command" instead.
cd "$(dirname "$0")"
WEEK=$(ls -d weeks/*/ 2>/dev/null | sort | tail -1)
if [ -z "$WEEK" ]; then echo "No week folder yet. Run: python3 scheduler/schedule_week.py new"; read -p "Press Enter to close"; exit 1; fi
echo "Scheduling $WEEK"
python3 scheduler/schedule_week.py check "$WEEK" && python3 scheduler/schedule_week.py run "$WEEK"
read -p "Press Enter to close"

# Prompt to give Claude for a week's videos

Copy-paste this to Claude when asking for the week's batch:

---

Deliver this week's videos as one folder named with next Monday's
date (for example `2026-12-14`). Inside the folder put:

1. Every finished video as an `.mp4`, named by its short slug
   (for example `new-wardrobe.mp4`). Clean master, no watermark.
2. One file named `schedule.csv` with one row per video and these
   columns exactly:
   `date,video,thumbnail,slug,title,youtube_title,description,caption,first_comment,linked_slug,youtube,instagram,tiktok,youtube_status,instagram_status,tiktok_status,note`

Fill every row completely: date (YYYY-MM-DD), video file name, slug,
title, YouTube title, description, caption with hashtags, first
comment, linked_slug (slug of the related video, or blank), and the
time for youtube / instagram / tiktok (for example `7:00 AM`).
Leave the three status columns and note blank. Do not assign PT IDs;
Post HQ assigns those on import. In description and caption, write
`\n` where a new line should go.

If you are running on my Mac, write the folder directly into
`~/Desktop/post-hq/weeks/`. If you are on the web, give me the folder
as one zip download containing the MP4s and schedule.csv.

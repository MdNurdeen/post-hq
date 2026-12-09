# Post HQ master schedule — `schedule.json`

Post HQ holds **one** master schedule: `schedule.json` in this repo.
Videos are **not** pre-scheduled inside YouTube, Instagram or TikTok.
The posting script reads this file, posts each video at its scheduled
time, and writes the result back into the same file. Editing a video in
the Post HQ **Week** tab (caption, first comment, date/time per platform)
saves straight into this file, so a change in Post HQ is the change
everywhere.

## Format

```json
{
  "version": 1,
  "timezone": "America/Halifax",
  "updated_at": "2026-12-09T17:55:00-04:00",
  "videos": [
    {
      "id": "PT-2026-001",
      "slug": "new-wardrobe",
      "title": "New Wardrobe",
      "youtube_title": "The Makeover: Turning Him Into Her Ex",
      "caption": "She bought Leo a whole new wardrobe…",
      "first_comment": "A whole new wardrobe — all in her ex's size. Coincidence?",
      "file": "peopletells-batch5-new-wardrobe.mp4",
      "thumbnail": "data:image/jpeg;base64,…",
      "platforms": {
        "instagram": { "time": "2026-12-09T19:00:00-04:00", "status": "scheduled", "post_id": null, "url": null },
        "youtube":   { "time": "2026-12-09T19:00:00-04:00", "status": "scheduled", "post_id": null, "url": null },
        "tiktok":    { "time": "2026-12-09T19:00:00-04:00", "status": "scheduled", "post_id": null, "url": null }
      }
    }
  ]
}
```

## Fields

- `id` — stable private ID for the video (`PT-YYYY-NNN`, sequential).
  Never reuse or renumber an ID. Post HQ shows it in Week, Stories and
  Comments so the same video can be tracked across tabs and platforms.
- `slug` — short name, matches the caption/video file naming.
- `title` — the one common title used everywhere in Post HQ.
- `youtube_title` — title to use on YouTube (may differ from `title`).
- `caption` — caption/description text (Instagram/Facebook wording;
  reuse for TikTok/YouTube description unless the script formats its own).
- `first_comment` — post immediately after publishing; pin where the
  platform allows.
- `file` — video file name the posting script should look for.
- `thumbnail` — small JPEG data URI for the Week card (display only).
- `platforms.<platform>.time` — ISO 8601 with offset, in `timezone`.
  Each platform can have its own time.
- `platforms.<platform>.status` — one of:
  - `scheduled` — waiting for its time; the script should post it.
  - `posted` — live. `post_id` and `url` must be filled in.
  - `failed` — the script tried and could not post; Post HQ flags it.
- `platforms.<platform>.post_id` / `.url` — platform post ID and public
  URL once posted, otherwise `null`.

## Contract for the posting script

1. Read `schedule.json` fresh before each run (Noor may have edited it
   in Post HQ minutes earlier — never cache an old copy).
2. For every platform entry with `status: "scheduled"` whose `time` has
   arrived, post the video (`file`, `caption`, `youtube_title` on
   YouTube), then post `first_comment` and pin it where possible.
3. Immediately write back: `status: "posted"`, `post_id`, `url`, and
   update the top-level `updated_at`. If posting fails, write
   `status: "failed"` instead of leaving it `scheduled`.
4. Never change `id`, and never delete entries — posted entries are the
   record Post HQ uses to match views/comments back to the video.
5. New videos get the next sequential ID (`PT-2026-008`, …).

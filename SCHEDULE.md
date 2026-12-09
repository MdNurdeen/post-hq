# Post HQ master schedule — `schedule.json`

Post HQ holds **one** master schedule: `schedule.json` in this repo
(online on GitHub — it does not live only on the laptop).

## How posting works (Noor, Dec 9, 2026)

Videos are **pre-scheduled inside the platforms**: YouTube, Meta
Business Suite (Instagram/Facebook) and TikTok. The scheduling script
runs on Noor's laptop **once before the week starts** (e.g. Monday),
schedules the whole week on every platform, and then the laptop can
stay off — the platforms publish at the scheduled times by themselves.
The script does **not** run at 7 AM / 7 PM for each post; that would
be live posting and would need the laptop awake every time.

Editing in Post HQ (caption, first comment, date/time per platform)
saves straight into this master file from any device. The platforms do
not change yet at that moment. To apply an edit, Noor runs the
scheduling script once on the laptop; it compares the master file
against what it already scheduled on each platform and updates only
the changed posts (move time, edit caption, or delete + re-schedule
where a platform cannot edit a scheduled post). Then the laptop can
go off again.

Until the script takes over (planned next week), Muse's 7 AM / 7 PM
posting jobs read this same master file before posting, so Post HQ
edits already take effect.

Note: first comments and pins cannot be pre-scheduled on the
platforms. They still need a step after each post goes live (comment
sweep / Muse / Noor in the app).

## Weekly intake — the whole process

1. **Make the videos.** Claude builds the week's videos. Noor drops
   them in the week folder on his laptop:
   `/Users/noor/Desktop/post-hq/weeks/<week>/` with a `schedule.csv`
   (existing system, verified Dec 9, 2026: Practice Run.command reads
   the newest `weeks/*/` folder; the CSV names the video file, title,
   description, caption and per-platform times). Videos stay on the
   laptop, never on GitHub (the repo is public and videos are large;
   only `schedule.json` text goes online).
   Each video is an `.mp4` plus a same-name `.txt` sidecar with its
   title, YouTube title, caption and first comment, and the file name
   carries its slot, e.g. `2026-12-14_0700_new-wardrobe.mp4` +
   `2026-12-14_0700_new-wardrobe.txt`. (If a slot is missing from the
   name, the script assigns the next free 7 AM / 7 PM slot in order.)
2. **Run the script once** in the terminal. It scans the folder,
   creates/updates the master entries in `schedule.json` (next
   sequential `PT-…` IDs, never renumbering), and pushes the master
   file to GitHub so the week appears in Post HQ.
3. **The script schedules natively, platform by platform:** Meta
   Business Suite first (Instagram/Facebook), then YouTube, then
   TikTok — every video at its master time with its caption/title.
   After each platform it writes `native_id` + `applied` back into
   `schedule.json`, so a re-run never duplicates a scheduled post and
   a mid-run failure resumes only the missing pieces.
4. **Laptop off.** Platforms publish by themselves all week. Post HQ
   shows the week, then views/comments as posts go live; first
   comments/pins are added after each post is live.
5. **Mid-week edit:** change caption/time in Post HQ (saves to the
   master file online), then run the script once on the laptop — it
   updates only the changed scheduled posts. Laptop off again.

## Format

```json
{
  "version": 1,
  "timezone": "America/Halifax",
  "updated_at": "2026-12-09T18:40:00-04:00",
  "videos": [
    {
      "id": "PT-2026-008",
      "slug": "she-begged-him-to-open-up",
      "title": "She Begged Him to Open Up",
      "youtube_title": "Punished for Opening Up: She Begged Him to Talk",
      "caption": "She begged Leo to open up. Then he did.…",
      "first_comment": "She begged him to open up, then used it against him — seen that one?",
      "file": "peopletells-batch5-she-begged-him-to-open-up.mp4",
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
  platform allows. Cannot be pre-scheduled.
- `file` — video file name the scheduling script should look for.
- `thumbnail` — small JPEG data URI for the Week card (display only).
- `platforms.<platform>.time` — ISO 8601 with offset, in `timezone`.
  Each platform can have its own time.
- `platforms.<platform>.status` — one of:
  - `scheduled` — in the master plan; the script pre-schedules it on
    the platform (or already has — see `native_id`).
  - `posted` — live. `post_id` and `url` must be filled in.
  - `failed` — the script could not schedule/post it; Post HQ flags it.
- `platforms.<platform>.post_id` / `.url` — platform post ID and public
  URL once posted, otherwise `null`.
- `platforms.<platform>.native_id` — ID of the pre-scheduled post
  inside the platform, written by the script after scheduling, so a
  later run can find and update that exact scheduled post.
- `platforms.<platform>.applied` — what the script last applied on the
  platform: `{ "time": …, "caption_hash": … }`. On a re-run, the
  script compares the master entry against `applied` and only touches
  platform posts that actually changed.

## Contract for the scheduling script (laptop, once a week + after edits)

1. Read `schedule.json` fresh from GitHub before each run (Noor may
   have edited it in Post HQ minutes earlier — never cache an old copy).
2. For every platform entry with `status: "scheduled"`:
   - No `native_id` yet → pre-schedule it on the platform at `time`
     with `caption` / `youtube_title`, then write back `native_id`
     and `applied`.
   - `native_id` exists but master `time`/`caption` differ from
     `applied` → update that scheduled post on the platform (or
     delete + re-schedule where editing is not offered), then update
     `applied`.
   - Unchanged → leave it alone.
3. Write results back into `schedule.json` in the repo and update the
   top-level `updated_at`. If scheduling fails on a platform, write
   `status: "failed"` for that platform instead of leaving it silent.
4. Never change `id`, and never delete entries — posted entries are the
   record Post HQ uses to match views/comments back to the video.
5. New videos get the next sequential ID.

## Library section (Noor, Dec 9, 2026)

Post HQ gets a **Library** section (not "dump"): Noor adds a video,
it gets the next sequential ID, and one sheet row holds everything
for that ID — video, title, caption, first comment, per-platform
times, status, and `linked_id` (another video's ID to link/tag, e.g.
YouTube related video or part 2 → part 1). The sheet is this master
schedule; Week edits update the same row. The scheduling script reads
the whole row by ID and schedules from it. On a re-run it changes
only rows/fields that differ from `applied` (e.g. only Wednesday if
only Wednesday was edited) and does not touch unchanged posts.
Video files themselves live in private storage (laptop week folder
today; private cloud storage if the laptop is to be removed) — never
in the public GitHub repo. The sheet holds the video reference.

## Claude handoff format

Claude delivers one week folder: the `.mp4` files plus one sheet
(`schedule.csv`, template: `library-sheet-template.csv` in this repo)
with one row per video — date, video file name, slug, title,
YouTube title, description, caption, first comment, `linked_slug`,
and per-platform times. Claude does not assign PT IDs; the importer/
script assigns the next sequential ID per row and converts
`linked_slug` to `linked_id`, so IDs never collide. On the laptop,
Claude writes the folder straight into `post-hq/weeks/<monday>/`;
from Claude on the web, download the folder as a zip and unzip it
there (or upload it into the Library once cloud storage exists).

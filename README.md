# Post HQ

Your private phone dashboard for your channels: what posted today, what's next, views, likes, comments, and a Refresh button.

- **Phone app**: `index.html`, hosted free on GitHub Pages.
- **Numbers**: `fetch/fetch_stats.py`, run free by GitHub Actions every hour and when you tap Refresh. It only *reads* from YouTube, Instagram, Facebook and TikTok.
- **Schedule**: the Mac's weekly scheduler sends the week's plan with `tools/push_schedule.py`.
- **Privacy**: the repo is public (free Pages), so all data files are locked with your dashboard password. Logins and keys live in GitHub's private Actions secrets, never in the page.

## Setup

### 1. Turn on the page
Repo → Settings → Pages → Source: **Deploy from a branch**, branch `main`, folder `/ (root)`. The link is `https://<you>.github.io/post-hq/`.

### 2. Add secrets
Repo → Settings → Secrets and variables → Actions → New repository secret.

| Secret | What |
|---|---|
| `DASHBOARD_PASSWORD` | The password you'll type on your phone. |
| `YT_API_KEY` | Google Cloud → APIs & Services → enable **YouTube Data API v3** → Credentials → Create **API key**. |
| `IG_TOKEN_PEOPLE_TELLS` | Instagram long-lived token (Meta app, *Instagram API with Instagram Login*, scope `instagram_business_basic`). Business or Creator account. |
| `FB_PAGE_TOKEN_PEOPLE_TELLS` | Facebook Page access token (Meta app, scopes `pages_show_list`, `pages_read_engagement`). Account IDs are private Actions secrets (`BRAND_NAME`, `YT_CHANNEL_ID`, `IG_USER_ID`, `IG_USERNAME`, `FB_PAGE_ID`), never committed to this public repo. |
| `GH_SECRETS_TOKEN` | Lets the job renew the Instagram token by itself every week. Fine-grained GitHub token, this repo only, permission **Secrets: Read and write**. |

Add the account identifiers as Actions secrets (see above). `config.json` in this repo is a blank template only.

### 3. First run
Repo → Actions → **refresh** → Run workflow. After about a minute, open the page and enter your password.

### 4. Refresh button on your phone
In the app, Settings → paste a fine-grained GitHub token (this repo only; **Actions: Read and write**, **Contents: Read**). It stays on your phone only.

### 5. Add to home screen
Safari → Share → Add to Home Screen.

## TikTok (after TikTok's review)
Create an app at developers.tiktok.com with **Login Kit** and the **Display API** (scopes `user.info.basic`, `user.info.stats`, `video.list`) and submit it for review. Once approved, add secrets `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REFRESH_PEOPLE_TELLS`, and set `"enabled": true` under `tiktok` in `config.json`. TikTok gives views, likes, comment and share counts, but not comment text.

## More channels
Add another block to `brands` in `config.json` (its own channel ID and secret names). A picker appears at the top of the app.

## Preview with sample data
```
DEMO_PASSWORD=demo python3 fetch/fetch_stats.py --demo
python3 -m http.server 8000   # open http://localhost:8000, password: demo
```

## Weekly scheduler (runs on the Mac)

Schedules a week of videos using each site's own scheduler (YouTube Studio, Meta Business Suite for Instagram, TikTok Studio), in its own Chrome window at a human pace. Once scheduled, the platforms post by themselves, so the Mac can be off. Afterwards it sends the week to Post HQ, so the phone app shows "next up" and flags anything that failed.

1. **Once:** double-click `Install Scheduler.command`, then sign in to YouTube (your channel account), Meta Business Suite and TikTok in the window that opens.
2. **Each week:** `python3 scheduler/schedule_week.py new` makes `weeks/<next Monday>/schedule.csv`. Put the videos in that folder and fill one row per video:

| column | what |
|---|---|
| date | `2026-12-14` |
| video / thumbnail | file names in the week folder |
| title / description | YouTube (description can use `\n` for new lines) |
| caption | Instagram and TikTok (falls back to the title) |
| youtube / instagram / tiktok | time like `9:00 AM`; blank = skip that platform |
| *_status, note | filled in by the scheduler |

3. **First time:** double-click `Practice Run.command`. It fills everything in on each site but never presses Schedule (YouTube keeps a private draft you can delete).
4. **For real:** double-click `Schedule This Week.command`. Re-running only retries what isn't `scheduled` yet.

If a site changed and a step can't be found, the scheduler pauses, beeps and asks you to do that one click in the window, then carries on (or type `s` to skip that post). Those steps are listed at the end of the run so they can be fixed. Screenshots and a log go into the week folder.

Limits: TikTok schedules up to 10 days ahead on 5-minute steps; Meta up to 29 days; everything at least 20 minutes ahead.

# Post HQ

Your phone dashboard for People Tells (and later your other channels): what posted today, what's next, views, likes, comments, and a Refresh button.

- **Phone app**: `index.html`, hosted free on GitHub Pages.
- **Numbers**: `fetch/fetch_stats.py`, run free by GitHub Actions every hour and when you tap Refresh. It only *reads* from YouTube, Instagram and TikTok.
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
| `GH_SECRETS_TOKEN` | Lets the job renew the Instagram token by itself every week. Fine-grained GitHub token, this repo only, permission **Secrets: Read and write**. |

Then put the People Tells **YouTube channel ID** (starts with `UC`, from YouTube Studio → Settings → Channel → Advanced) into `config.json` → `youtube.channel_id`.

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

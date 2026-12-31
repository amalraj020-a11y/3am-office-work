# 3.45 work

Daily automated **9:16 YouTube Shorts** workflow for **AI tools & launches + coding/dev tips**, scheduled for **03:45 AM** and **03:45 PM IST** (staggered 15 minutes after the existing `03:30 / 15:30 IST` workflow in this repo).

## How to install into `amalraj020-a11y/3am-office-work`

1. Unzip `3.45-work-pack.zip` into the root of your repository so you have:
   - `.github/workflows/daily_upload.yml`
   - `3.45-work/config/style_blueprint.json`
   - `3.45-work/config/topics_queue.json`
   - `3.45-work/scripts/generate_script.py`
   - `3.45-work/scripts/render_short.py`
   - `3.45-work/scripts/upload_youtube.py`
   - `3.45-work/state/youtube-345-slots.json`
2. Commit and push to `main`.
3. No new secrets needed — it reuses your existing `GROQ_API_KEY`, `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, and `YOUTUBE_REFRESH_TOKEN` secrets.
4. Go to **Actions → 3.45 work - daily AI tools & dev tips Shorts → Run workflow** and test with `action: test` first (renders without uploading), then let the cron handle `03:45 AM` and `03:45 PM IST` daily.

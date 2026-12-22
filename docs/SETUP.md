# What only you can provide (the pipeline reports each of these as a blocker until done)

## 1. Create the repo and push
```
gh repo create amalraj020-a11y/amala-cinematic-studio --public --source . --push
```
Keep it **public** (free Actions minutes). Nothing secret is committed.

## 2a. YouTube (3:00 AM and 3:00 PM IST)
Reuse the three secrets you already have in `automated-YT-operations`: `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` (add them to this repo too). `studio-youtube.yml` runs at 02:30 and 14:30 IST and uploads the Short as *private* with `publishAt` set to exactly 03:00 / 15:00 IST, so YouTube itself makes it public on the second even if GitHub is late. One video per slot needs one approved episode per slot; only Episode 01 exists today, so it takes the first slot and later runs report nothing to post.

## 2b. Instagram publishing (official API)
Simplest path (no Facebook Page needed): Meta app -> Use cases -> "Manage messaging & content on Instagram" -> API setup with Instagram business login -> Generate access tokens -> add the Instagram account. Store the token (starts with `IGAA`) as `IG_ACCESS_TOKEN` and the account ID shown beside it as `IG_USER_ID`; the code then uses graph.instagram.com automatically. The token lasts 60 days.

Older Facebook Login path:
1. Convert the Instagram account to **Professional** (Business or Creator).
2. Create a Meta developer app, add the **Instagram** product, give your account a role (admin/tester) and request `instagram_content_publish` (+ `instagram_basic`, `pages_show_list`/`pages_read_engagement` if using Facebook Login).
3. Generate a **long-lived user access token** and note the numeric **IG user id**.
4. Add GitHub secrets: `IG_USER_ID`, `IG_ACCESS_TOKEN`. Tokens expire (~60 days): set a calendar reminder to refresh, or add the refresh call to a monthly workflow.
Without these, `studio-publish` finishes with `NOT PUBLISHED - blocked: Missing GitHub secrets ...`, exit code 3, and the sheet row says so.

## 3. Google Sheet tracker
Create an OAuth client (Desktop) in the Amala Google project, authorize once with scope `https://www.googleapis.com/auth/spreadsheets` and store: `GOOGLE_SHEET_ID` (`1X0Zkn0JHzXhLUq7aCFdsAopoOephhvAdCT2Y1SgCb3w` if you want the existing workbook), `GOOGLE_SHEETS_CLIENT_ID`, `GOOGLE_SHEETS_CLIENT_SECRET`, `GOOGLE_SHEETS_REFRESH_TOKEN`. Until then rows accumulate in `state/cinematic-video-log.csv` and are pushed when the secrets exist.

## 4. Approve the episode
Watch the production render (Release `ep01-full-stack-history`), then set `"approved_for_publish": true` in `episodes/ep01-full-stack-history/episode.json`. Scheduled runs never render-for-publish or post an unapproved episode.

## 5. First cloud run
Actions -> **Studio - render episode (cloud)** -> Run workflow, `quality=production`, `force=true` (test only; it will not publish). Then **Studio - publish Reel** with `now=true` once secrets exist.

## 2c. Automatic episodes
Add repo secret `GROQ_API_KEY`. Run "Studio - generate next episode" once with Run workflow to test. Add topics to `config/topic_queue.json` when the queue (20) runs low; the generator fails loudly when it is empty.

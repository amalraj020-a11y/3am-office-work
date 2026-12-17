# Services, limits, costs

| Service | Used for | Cost | Limits / notes (checked Dec 2026 against Meta and AWS docs) |
|---|---|---|---|
| GitHub Actions, standard runners, **public repo** | prepare / render shards / publish | **Free** (public repos) | 6 h per job, 20 concurrent jobs on the free plan. Keep the studio repo public or watch private-repo minutes. |
| GitHub Releases | final MP4 storage | Free | 2 GB per file; a Reel is ~20-40 MB. |
| Blender `bpy` (pip), FFmpeg, Piper, faster-whisper | production | Free / open source | Piper voice licences are per voice - confirm before monetising. |
| Instagram Graph API (Content Publishing) | Reels | Free | Professional (Business/Creator) account, Meta app with `instagram_content_publish`; Reel 3 s - 15 min, MP4, max 300 MB, cover JPEG <= 8 MB; 50-100 API posts per rolling 24 h (docs list both values); 400 containers per 24 h; containers expire after 24 h. Long-lived tokens last ~60 days and must be refreshed. Apps used only by your own account can stay in development mode with you as admin/tester, otherwise Meta App Review is required. |
| Google Sheets API | tracker tab | Free | Needs an OAuth refresh token with the `spreadsheets` scope (see SETUP). |
| **AWS** | **not enabled** | - | Not needed. AWS free tier for accounts created since 15 Jul 2025 is credit-based ($100 + up to $100), the 12-month EC2 allowance no longer exists for new accounts, and an old account gets no credits at all. If ever needed: create a $1 budget alert first, use Lambda/S3 only (no always-on EC2, no NAT gateway), and ask before enabling. The existing `9am-office-work/cloud/aws` Lambda dispatcher is the only AWS piece already in your estate. |

## Render time budget (production profile)
**4K (2160x3840)**, 8 animated fps on threes to 30 fps, 14 Cycles samples + OIDN denoise, CPU. (`render.fallback_1080p` exists if 4K proves too slow.)

**Measured** in this 2-core workspace: one 4K frame took **3 m 55 s** (includes start-up). Standard public-repo runners have 4 cores, so expect ~2 min/frame. ~800 frames / 32 shards of 25 => ~50 min per shard, 20 at once => **about 2-3 h wall time and ~27 runner-hours** per episode: free on a public repo. If slower, lower `render.production.samples` or use `fallback_1080p`. Note Instagram re-encodes uploads to at most 1080 px wide; YouTube keeps the 4K.

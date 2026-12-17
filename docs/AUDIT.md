# Phase 1 - Audit of existing Amala infrastructure (read-only, 17 Dec 2026)

Nothing in these repositories was modified. No secret values were read; only secret *names* referenced by workflows are listed.

| Repo (owner amalraj020-a11y) | What it is | Relevance |
|---|---|---|
| `Amala` | Profile README + images (+ a 3.8 KB zip named `Amala`). **No workflows, no code.** | The brief calls this "the Amala GitHub infrastructure"; the real automation lives in the repos below. |
| `9am-office-work` | OpenClaw-based "Amala cloud office". `amala-cloud-office.yml` (manual dispatch; 9 AM / 9 PM slots are dispatched externally) runs Ollama (qwen3:4b, gemma3:1b) + OpenClaw on `ubuntu-latest`, emails reports through Gmail SMTP. `nightly-openclaw-manager.yml` (cron `30 19 * * *` = 01:00 IST) builds `management/amala-openclaw-control.xlsx`. `cloud/aws/template.yaml` is a zero-cost Lambda that *dispatches* the GitHub workflow (EventBridge -> Lambda -> `workflow_dispatch`). | The AM/PM workflows. **Not touched.** The Lambda-dispatcher pattern is the fallback if GitHub cron proves too late-prone. |
| `automated-YT-operations` | YouTube Shorts pipeline: `hourly-youtube.yml` (cron `17 */2 * * *`), Groq (qwen) scripts, MoneyPrinterTurbo + Pillow cartoons, official YouTube Data API upload, **Excel + Google Drive export**, `sheet_sync.py` (key-upsert into Google Sheet `1X0Zkn0JHzXhLUq7aCFdsAopoOephhvAdCT2Y1SgCb3w`, tab `Operations Events`). Contains the **Code Quest** pilot (Pixel and Byte, Pillow-drawn, Episode 1 "What is Full-Stack Development?", 35 s, private review only). | Source of the tracking pattern, the owner-approval-before-public-release rule, and the free-tools-only philosophy. |
| `10am/11am/12am/2am-office-work` | Sibling office-slot repos (same pattern as 9am). | Out of scope. |

## Existing secret names (values never printed)
`AMALA_GMAIL_ADDRESS`, `AMALA_GMAIL_APP_PASSWORD`, `GROQ_API_KEY`, `YOUTUBE_CLIENT_ID/SECRET/REFRESH_TOKEN`, `GOOGLE_DRIVE_CLIENT_ID/SECRET/REFRESH_TOKEN`, `GOOGLE_DRIVE_FOLDER_ID`.

## Findings that shape the design
1. **No Instagram integration exists anywhere.** Needs a Meta app, an Instagram Professional account and a long-lived token (see SETUP.md).
2. **Google Sheets write access is not connected.** The Drive token only has `drive.file`, which cannot edit a sheet it did not create; `automated-YT-operations/README.md` itself says Sheets sync is "not connected". A token with the Sheets scope is required.
3. **Two things could be "the existing Excel sheet":** (a) the Google Sheet above (live, tab-based, key-upsert) and (b) `reports/latest/amala-operations.xlsx`, which is re-uploaded to Drive as a *new file per run*. The studio uses (a) and adds one tab, `Cinematic Video Log`, rather than creating a spreadsheet. Change `config/studio.json -> tracking` if you meant (b).
4. **GitHub cron is best-effort.** The existing pipelines already accept this. Publishing uses a two-stage design (render hours early, publish job waits for 15:00 IST) so a delayed cron only matters if it slips past a 90-minute cap, in which case the post is refused rather than published stale.
5. **Existing automation uses public repos** - free, unlimited Actions minutes on standard runners, which is what makes cloud 3D rendering affordable.
6. `Amala/Amala` zip and the `Amala` repo name differ from the `amala` clone URL only by letter case; no action needed.

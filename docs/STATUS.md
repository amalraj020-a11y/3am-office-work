# Status - what is verified and what is not (17 Dec 2026)

## Verified here (executed, not assumed)
* Blender 5.3 `bpy` installs from pip and renders headless with Cycles on CPU (also the route used in Actions).
* All 8 scenes of Episode 01 render; full 99.9 s episode assembled at 1080x1920, 30 fps, H.264/AAC from **preview-quality** frames (270x480 upscaled, 3 samples).
* Voice -> timeline -> lip-sync envelope -> ASS captions (dialogue, era labels, closing line, title card) -> original music/SFX mix with ducking and beat-snapped effects -> ffmpeg grade -> cover -> QA gates.
* QA correctly **refuses** this preview (placeholder voice, non-production render).
* 10 unit tests pass: episode content vs the brief (all required lines present, ten history beats, no BC claim), timeline/caption bounds, stage ledger + retry, Instagram flow with a fake Graph API (blocked without credentials, blocked on QA failure, publishes once, reconciles instead of duplicating, refuses stale slot), tracker never writes "published" on its own.
* Workflow YAML parses.

## NOT verified (needs credentials, network or a first cloud run)
* **Voices:** verified with real Piper speech in this workspace (models fetched from the sherpa-onnx GitHub release because huggingface.co is blocked here; CI uses `piper.download_voices`).
* **YouTube upload** is tested only against a fake API (same OAuth secrets as your existing YouTube pipeline).
* **Cloud render wall time.** One 4K production frame measured at 3 m 55 s on 2 cores here; the 4-core runner figure is an extrapolation until the first cloud run.
* **Whisper transcript gate**, GitHub Actions workflows (never executed), GitHub Releases storage step.
* **Instagram publishing** against the real API: code follows Meta's documented resumable Reels flow but has only been tested against a fake. Needs `IG_USER_ID` / `IG_ACCESS_TOKEN`.
* **Google Sheet sync**: written to the existing key-upsert pattern, untested without a Sheets-scope token.
* Push to GitHub: this session's GitHub access to `amalraj020-a11y` is read-only, so nothing has been pushed.

## Not built
* **Type A cinematic project showcases (trailer style)** - architecture leaves room (new `type` in episode.json + a Remotion/Blender trailer renderer) but none of it is implemented.
* **Automatic topic research / script generation** for episodes 02+ (needs an LLM step with human or second-model fact review; the Groq key already exists in your YouTube repo). Only Episode 01 exists, so the daily schedule will publish it once, then report "nothing approved and unpublished".
* Character quality is stylised primitives (clean, consistent, cheap to render) - not a hand-modelled, rigged, motion-captured production character. Upgrading to modelled assets means replacing `rig.py` with an imported `.blend`; the rest of the pipeline is unaffected.
* Trending-music research does not run live; see MUSIC_POLICY.md.

## v4 - automatic daily episodes
- `studio-generate.yml` runs 06:00 and 18:00 IST: picks the next topic from `config/topic_queue.json` (20 queued), writes the script with Groq, runs an independent fact-check pass, commits the episode and starts the 4K render.
- Auto-approval only when the fact-check returns `pass` with zero issues. Otherwise `approved_for_publish=false` and `review_notes.issues` lists why - nothing publishes until you edit it to true.
- 06:00 episode is released by YouTube at 15:00 IST, the 18:00 one at 03:00 IST. Instagram posts the oldest unposted episode at 15:00.
- Needs secret GROQ_API_KEY (same one as your YouTube repo).
- NOT verified: generator never run against the live Groq API (no key here); only tested with a fake LLM (14 tests pass) and a rendered still of a generic episode. Workflows never executed on GitHub.
- Cost: two 4K episodes/day = roughly 50+ runner-hours/day. Free on a public repo, but if you hit limits switch `quality` to `fallback_1080p` (about half).
- Quality caveat: generated episodes reuse the same 6 scene types (cold open, portal, era cards, stack tower, ending). Facts are LLM-written + LLM-checked, not human-verified.

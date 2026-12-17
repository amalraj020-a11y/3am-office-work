# Architecture

```
GitHub Actions (cron 01:30 IST)                           GitHub Actions (cron 14:30 IST)
┌────────────────────────────────────────────────┐       ┌───────────────────────────────────────┐
│ prepare  research/music report                 │       │ publish  fetch release video          │
│          TTS (Piper) -> timeline.json          │       │          QA gate re-check             │
│          lip-sync envelopes, ASS subtitles     │       │          wait until 15:00 IST         │
│          procedural music+SFX mix, licence log │       │          Instagram Graph API (Reels)  │
│          shard plan (<=40 frames each)         │       │          reconcile-then-post (no dupes)│
│ render   N parallel jobs, Blender Cycles (CPU) │       │          tracker row + state commit    │
│ finish   ffmpeg: clips, grade, captions, mux   │       └───────────────────────────────────────┘
│          QA gates (+ Whisper transcript check) │
│          GitHub Release = storage (free)       │
│          tracker row + state commit            │
└────────────────────────────────────────────────┘
```
Nothing depends on Raj's computer. Storage is GitHub Releases (free, 2 GB/file); S3 is optional and **not enabled**.

## Modules (`studio/`)
| Dir | Role |
|---|---|
| `research/` | music/licensing report (advisory, never mixes trending songs) |
| `voice/` | Piper -> eSpeak -> placeholder; one fixed filter chain per character (identical voice every episode); RMS -> mouth-open envelope; timeline |
| `anim/` | `rig.py` the two original characters (single definition = identical look); `sets.py` rooms, eras, stack, choreography; `render_scene.py` Blender shard renderer |
| `audio/` | `synth.py` original music cues + SFX with fixed BPM, beat-snapped effects; `mix.py` ducking mix + licence log |
| `compose/` | `subtitles.py` ASS (dialogue, era labels, closing line, end card); `assemble.py` ffmpeg grade + mux |
| `qa/` | hard publish gates; optional Whisper transcript gate |
| `publish/` | official Instagram Graph API publisher |
| `tracking/` | Google Sheet tab upsert + durable local queue/CSV |
| `episodes/<id>/episode.json` | script, storyboard, scene/set mapping, facts, caption, hashtags |

## Technology choices (evaluated)
| Tool | Decision | Why |
|---|---|---|
| Blender (`bpy` 5.3 pip module, Cycles CPU) | **Used** | Real 3D, free, runs headless in Actions with no apt install. Eevee needs a GPU/GL; software GL took ~100 s per frame here, so Cycles CPU it is. Measured ~1 s/frame at 270x480 / 3 samples in this workspace. |
| Remotion | Not used | Needs Chromium + Node and Remotion's company licence terms for commercial use; its job (typography/graphics) is covered by ASS captions + 3D text in Blender. Revisit for Type A trailers. |
| FFmpeg | **Used** | encode, grade, vignette/grain, captions (libass), mux |
| Piper TTS | **Used (CI)** | MIT engine, offline, no API cost. Voice model licences are per-voice: confirm the two chosen voices' cards before monetising. |
| eSpeak NG | Fallback | robotic; QA allows it, you will probably not want it |
| Whisper (faster-whisper tiny.en) | **Used as a QA gate** | proves the audio says what the captions say |
| AI video generators (Runway, Pika, Luma, Kling, Sora...) | **Not integrated** | paid or credit-limited, per-clip licences, cannot hold two characters identical across episodes. Revisit only after pricing/licence review. |

## Character consistency
Both characters are code, not generated images. Proportions, colours, materials and voice filter chains live in `rig.py` / `episode.json["voices"]`; every episode imports the same builders, so drift is impossible by construction.

## Idempotency / failure handling
* `state/<episode>.json` stage ledger; completed stages are skipped; each stage retries 3x with backoff.
* Render shards retry 3x inside the job; `assemble` refuses an incomplete frame set.
* Publishing: Graph container is saved before upload; state is latched `publishing` before the irreversible `media_publish`; **every** run first lists recent media and matches the `[episode-id]` marker in the caption, so a crash between post and state-commit cannot cause a second post (unit-tested).
* A failed or blocked publish is recorded as `NOT PUBLISHED - ...` in the sheet; the tracker has no code path that writes "PUBLISHED" except after a successful API response.
* Temp cleanup: frames/clips/lines are deleted at the end of the finish job; artifacts expire in 2-3 days.

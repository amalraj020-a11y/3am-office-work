# QUICK BYTES - daily faceless tech Reels

A second, faster series next to CODE THROUGH TIME, in the style of short AI/tech-tips creators: a hook in the
first 2 seconds, exactly 3 numbered tips, word-by-word captions, a mascot and a follow call. 25-40 s, 1080x1920.

* **Script:** `studio/quickbytes/generate.py` takes the next topic from `config/quickbytes_topics.json`, writes it
  with Groq (free tier, same `GROQ_API_KEY`) and has a second model fact-check every claim. Auto-approved only on a
  clean `pass`; otherwise `approved_for_publish=false` with the issues listed.
* **Video:** `studio/quickbytes/render.py` - original mascot "Bit", keycaps / code / text cards, kinetic captions,
  Piper narrator, procedural music and SFX. No Blender, no stock footage, no third-party music. About 30 s of
  render time per Reel locally, a few minutes on a GitHub runner.
* **QA gates:** size, codec, length 15-90 s, audio present and not silent, real voice, all audio cleared, cover.
* **Posting:** official Instagram Graph API (`studio/publish/instagram.py`), owner approval + QA + duplicate latch,
  and a one-Reel-per-day latch (`state/instagram-daily.json`).

## Schedule (`.github/workflows/quickbytes-daily.yml`)
| IST | What |
|---|---|
| 13:00 | write + render today's Reel, store it as a GitHub Release |
| 18:30, 19:30, 21:00 | post at 19:00 IST (later triggers are retries; only one post a day) |

Posting is **off** until the repository variable `QUICKBYTES_AUTOPOST` is `true` and the Instagram secrets exist.
Schedules only run from the default branch, so nothing runs until this branch is merged.

## Try it
```
python -m studio.quickbytes.pipeline render qb001-vscode-shortcuts     # out/qb001-vscode-shortcuts/final.mp4
python -m studio.quickbytes.pipeline generate                          # needs GROQ_API_KEY
```

## Tamil conversation format (Priya and Arun)
After the first sample was judged "AI-looking", QUICK BYTES got a second format (`studio/quickbytes/convo.py`):
a real-looking VS Code window that performs each shortcut as it is spoken, two presenters with live voice
waveforms, and Tamil captions that keep English key names in English. Script in
`shorts/<id>/conversation.json` (hook chosen with the youtube-agent-skill `hookscore.py`).

Voices: `studio/voice/omnivoice_tts.py` (k2-fsa/OmniVoice, voice design "female/male, young adult", then voice
cloning so each presenter keeps the same voice). Runs on a free GitHub CPU runner via
`.github/workflows/quickbytes-voice-sample.yml` (review branch only, never posts).

### Licences - owner decision needed before commercial use
* **OmniVoice model weights: CC-BY-NC** (non-commercial). The code is Apache-2.0. Commercial-OK Tamil
  alternative: `ai4bharat/indic-parler-tts` (Apache-2.0, gated: needs a Hugging Face token after accepting its terms).
* **Duix-Avatar: non-commercial** unless you register with Duix and get written permission, and it needs an
  NVIDIA GPU PC (RTX 4070 recommended, ~100 GB disk, Docker). It cannot run on free GitHub runners.

## Daily Tamil Reels (chosen Dec 22: AI4Bharat voices)
* Script: `python -m studio.quickbytes.pipeline generate-tamil` (Groq, Priya/Arun, 8-12 lines, Tamil speech with English
  words spelled in Tamil script, captions keep English key names, English gloss for the fact-checker, a screen per line:
  code / terminal / card / follow).
* Voices: `studio/voice/indicparler_tts.py` (ai4bharat/indic-parler-tts, Apache-2.0). Priya = named Tamil speaker
  "Jaya"; Arun = described male voice (Tamil has no named male speaker, so his voice may vary a little between lines).
  Needs the `HF_TOKEN` secret after accepting the model's terms on Hugging Face.
* QA blocks posting any Reel whose voice model is not cleared for commercial use (OmniVoice samples cannot post).

## 3bharth video (Tamil, Priya + Arun) - live schedule

| IST | what happens |
|---|---|
| 23:00 and 11:00 | write a Tamil script (Groq, fact-checked), voice it (AI4Bharat Jaya + Harish), render, QA, GitHub Release, upload to YouTube as private |
| 03:30 and 15:30 | YouTube makes the next video public (`publishAt`), one per slot; Instagram posts the same slot once IG secrets exist |

3:30 keeps it clear of the CODE THROUGH TIME Shorts at 3:00 / 15:00. Slots live in `config/studio.json` (`3bharth_slots_ist`).
To move an already-scheduled video onto new slot times: dispatch `quickbytes-daily.yml` with `action=reschedule` and the short id. This needs a YouTube refresh token with the `youtube.force-ssl` scope; the current token has upload scope only, so for now move it in YouTube Studio (Content, the video, Visibility, Schedule).

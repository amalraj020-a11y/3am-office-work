# Amala Cinematic Studio

Autonomous IT-video studio for Amala/Multimax. Renders **3D animated educational episodes** (Blender), assembles, captions, scores, quality-gates and publishes them as YouTube Shorts (public at 03:00 and 15:00 IST) and Instagram Reels (15:00 IST) from GitHub Actions - no personal computer needed.

First deliverable: **Episode 01 - How Was Full Stack Development Born?** (series *CODE THROUGH TIME*, two original recurring characters: the young Indian developer and the blue-and-white robot companion).

```
python -m pip install -r requirements.txt bpy==5.3.1 piper-tts
python -m studio.pipeline run ep01-full-stack-history --quality preview   # local low-res render, never publishes
python -m pytest tests -q
```
Second series: **QUICK BYTES** daily 30-second tech-tip Reels, see [QUICKBYTES](docs/QUICKBYTES.md).

Docs: [AUDIT](docs/AUDIT.md) · [ARCHITECTURE](docs/ARCHITECTURE.md) · [SERVICES & COSTS](docs/SERVICES_AND_COSTS.md) · [MUSIC POLICY](docs/MUSIC_POLICY.md) · [SETUP (what you must provide)](docs/SETUP.md)

## Hard rules enforced in code
* QA gate blocks publishing for: wrong resolution/aspect, missing audio/captions, silent audio, placeholder voice, non-production render, uncleared audio, missing cover, (CI) transcript not matching the script.
* Sheet/state never says "published" unless the Graph API returned a media id; publish is idempotent.
* Only original, procedurally generated audio is mixed automatically.
* Episodes need `approved_for_publish: true` (owner approval, same rule as the YouTube pipeline).

## Adding episodes
Copy `episodes/ep01-.../episode.json`, change the story, map scenes to existing sets in `studio/anim/sets.py` (`bedroom, bathroom, desk, portal, history, stack`). New topics that need new environments need a new set function - the characters, voices, subtitles, audio, QA, publishing and tracking are fully reusable. Type A "movie-trailer" showcases are not built yet (see report).

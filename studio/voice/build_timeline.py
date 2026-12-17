"""Stage `voice`: synthesize every line, lay lines on a global timeline, write timeline.json + voice.wav."""
from __future__ import annotations
import json
import numpy as np
from ..core import work_dir, load_episode, log, run
from . import tts

LEAD_IN = 0.5      # silence before a scene's first line is added through gap_before
TAIL = 0.7         # breathing room after the last line of a scene


def build(ep_id: str) -> dict:
    ep = load_episode(ep_id)
    wd = work_dir(ep_id)
    (wd / "lines").mkdir(exist_ok=True)
    t0, scenes, providers = 0.0, [], set()
    mix = []  # (start_seconds, samples)
    for sc in ep["scenes"]:
        cursor, lines = 0.0, []
        for ln in sc["lines"]:
            wav = wd / "lines" / f"{ln['id']}.wav"
            prov = tts.synth_line(ln["text"], ep["voices"][ln["who"]], wav)
            providers.add(prov)
            d = tts.duration(wav)
            start = cursor + ln.get("gap_before", 0.3)
            lines.append({**ln, "start": round(start, 3), "end": round(start + d, 3), "wav": str(wav), "provider": prov,
                          "env": tts.envelope(wav, ln["text"], prov)})
            mix.append((t0 + start, tts.read_wav(wav)))
            cursor = start + d
        dur = max(sc["min_seconds"], cursor + TAIL)
        scenes.append({"id": sc["id"], "set": sc["set"], "title": sc["title"], "start": round(t0, 3), "duration": round(dur, 3),
                       "music": sc.get("music"), "generic": sc.get("generic", False), "sfx": sc.get("sfx", []), "lines": lines})
        t0 += dur
    total = t0
    buf = np.zeros(int((total + 1) * tts.SR), dtype=np.float32)
    for s, x in mix:
        i = int(s * tts.SR)
        buf[i:i + len(x)] += x[: len(buf) - i]
    import wave
    with wave.open(str(wd / "voice.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(tts.SR)
        w.writeframes((np.clip(buf, -1, 1) * 32767).astype(np.int16).tobytes())
    tl = {"episode": ep_id, "total_seconds": round(total, 3), "voice_providers": sorted(providers), "scenes": scenes}
    (wd / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False))
    log(ep_id, "voice", f"timeline {total:.1f}s providers={sorted(providers)}")
    return tl

"""Optional CI gate: transcribe final audio with faster-whisper and compare with the expected dialogue.
Catches TTS failures / wrong audio. Needs `pip install faster-whisper` and a downloadable model (CI only)."""
from __future__ import annotations
import json, re
from ..core import work_dir, load_episode, run, log


def _words(s):
    return re.findall(r"[a-z0-9']+", s.lower())


def check(ep_id: str, threshold: float = 0.75) -> dict:
    from faster_whisper import WhisperModel  # type: ignore
    wd = work_dir(ep_id)
    tl = json.loads((wd / "timeline.json").read_text())
    expected = [w for sc in tl["scenes"] for ln in sc["lines"] for w in _words(ln["text"])]
    model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
    # decode with ffmpeg ourselves: faster-whisper's bundled PyAV can mismatch its own version in CI
    import numpy as np, subprocess
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wd / "voice.wav"), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    segs, _ = model.transcribe(audio, language="en")
    heard = _words(" ".join(s.text for s in segs))
    hs = set(heard)
    score = sum(1 for w in expected if w in hs) / max(1, len(expected))
    res = {"match": round(score, 3), "ok": score >= threshold, "expected_words": len(expected), "heard_words": len(heard)}
    (wd / "transcript-check.json").write_text(json.dumps(res))
    log(ep_id, "transcript", str(res))
    return res

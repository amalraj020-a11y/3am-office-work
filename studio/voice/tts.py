"""Dialogue voices. Provider order: Piper (offline, open-source) -> eSpeak NG -> placeholder.
The placeholder is silent-timing only and is BLOCKED from publishing by qa.validate."""
from __future__ import annotations
import json, os, shutil, struct, subprocess, wave
from pathlib import Path
import numpy as np
from ..core import run, log

SR = 22050


def _piper(text: str, voice: str, out: Path) -> bool:
    model_dir = Path(os.environ.get("PIPER_VOICES", Path.home() / ".piper-voices"))
    model = model_dir / f"{voice}.onnx"
    if not model.exists():
        return False
    try:
        from piper import PiperVoice  # type: ignore
        v = PiperVoice.load(str(model))
        with wave.open(str(out), "wb") as w:
            v.synthesize_wav(text, w)
        return True
    except Exception as e:  # noqa: BLE001
        log("-", "voice", f"piper failed: {e}", level="error")
        return False


def _espeak(text: str, voice: str, out: Path) -> bool:
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if not exe:
        return False
    run([exe, "-v", voice, "-s", "150", "-w", str(out), text])
    return True


def _placeholder(text: str, out: Path) -> None:
    n = max(1, len(text.split()))
    dur = 0.34 * n + 0.3
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"\x00\x00" * int(SR * dur))


def synth_line(text: str, spec: dict, out: Path) -> str:
    raw = out.with_suffix(".raw.wav")
    provider = "piper" if _piper(text, spec["piper_voice"], raw) else "espeak" if _espeak(text, spec["espeak"], raw) else None
    if provider is None:
        _placeholder(text, raw)
        provider = "placeholder"
    p, t = spec.get("pitch", 1.0), spec.get("tempo", 1.0)
    # one fixed filter chain per character = identical voice every episode
    af = f"aresample={SR},asetrate={int(SR*p)},aresample={SR},atempo={t/p:.4f},loudnorm=I=-16:TP=-1.5:LRA=7" if provider != "placeholder" else "anull"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", af, "-ar", str(SR), "-ac", "1", str(out)])
    raw.unlink(missing_ok=True)
    return provider


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return data


def envelope(wav: Path, text: str, provider: str, fps: int = 30) -> list[float]:
    """Mouth-open value 0..1 per frame, from audio RMS (real) or a syllable pattern (placeholder)."""
    x = read_wav(wav)
    n = int(len(x) / SR * fps) + 1
    if provider == "placeholder":
        syl = max(2, len(text.split()) * 2)
        return [round(0.15 + 0.85 * abs(np.sin(i / n * syl * np.pi)), 3) for i in range(n)]
    hop = SR // fps
    rms = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2) + 1e-9) for i in range(n)])
    rms = rms / (np.percentile(rms, 95) + 1e-9)
    return [round(float(min(1.0, v)), 3) for v in np.convolve(rms, [0.25, 0.5, 0.25], mode="same")]


def duration(wav: Path) -> float:
    with wave.open(str(wav)) as w:
        return w.getnframes() / w.getframerate()

"""Original, procedurally generated music beds and SFX. Everything here is created by this code
(no samples, no third-party recordings), so it is cleared for use by construction. Each cue has a
fixed BPM so effects and transitions can be snapped to the beat grid."""
from __future__ import annotations
import numpy as np

SR = 44100
CUES = {  # name: (bpm, root_midi, scale, pattern, character)
    "alarm_bed":     (124, 69, [0, 2, 4, 7, 9], "arp",   "bright"),
    "brush_groove":  (108, 60, [0, 3, 5, 7, 10], "bounce", "funk"),
    "portal_surge":  (140, 52, [0, 2, 3, 7, 8], "rise",  "dark"),
    "history_pulse": (100, 57, [0, 2, 3, 5, 7, 8, 10], "pulse", "warm"),
    "stack_build":   (112, 62, [0, 2, 4, 5, 7, 9, 11], "build", "bright"),
    "outro_lift":    (116, 65, [0, 2, 4, 7, 9], "lift",  "bright"),
}


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n, a=0.005, r=0.1):
    t = np.arange(n) / SR
    e = np.minimum(t / a, 1.0) * np.exp(-t / r)
    return e


def tone(freq, dur, kind="saw", a=0.005, r=0.12):
    n = int(dur * SR)
    t = np.arange(n) / SR
    if kind == "saw":
        x = 2 * ((t * freq) % 1.0) - 1
    elif kind == "sq":
        x = np.sign(np.sin(2 * np.pi * freq * t))
    else:
        x = np.sin(2 * np.pi * freq * t)
    return (x * env(n, a, r)).astype(np.float32)


def lowpass(x, k=0.2):
    y = np.zeros_like(x)
    acc = 0.0
    for i in range(len(x)):  # small buffers only
        acc += k * (x[i] - acc)
        y[i] = acc
    return y


def music(name: str, seconds: float, seed: int = 7) -> np.ndarray:
    bpm, root, scale, pattern, _ = CUES[name]
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    out = np.zeros(int((seconds + 1) * SR), dtype=np.float32)
    step = beat / 2
    n_steps = int(seconds / step) + 2
    for i in range(n_steps):
        t0 = i * step
        deg = scale[(i * 3 + (i // 8)) % len(scale)]
        octv = 12 if pattern in ("arp", "lift") and i % 4 == 2 else 0
        f = mtof(root + deg + octv)
        if pattern in ("arp", "lift", "build"):
            note = tone(f, step * 1.6, "sq", r=0.12) * 0.12
        elif pattern == "bounce":
            note = tone(f / 2 if i % 2 == 0 else f, step, "saw", r=0.07) * 0.14
        elif pattern == "pulse":
            note = tone(f / 2, step * 1.8, "sine", r=0.3) * 0.25 + (tone(f, step * 1.8, "saw", r=0.05) * 0.06 if i % 2 else 0)
        else:  # rise
            note = tone(f * (1 + i / n_steps), step * 1.2, "saw", r=0.15) * (0.05 + 0.15 * i / n_steps)
        j = int(t0 * SR)
        out[j:j + len(note)] += note[: len(out) - j]
        if i % 2 == 0:  # kick on every beat
            k = np.arange(int(0.18 * SR)) / SR
            kick = np.sin(2 * np.pi * (110 * np.exp(-k * 18) + 38) * k) * np.exp(-k * 14) * 0.5
            out[j:j + len(kick)] += kick[: len(out) - j].astype(np.float32)
        if i % 2 == 1 and pattern != "rise":  # hat
            h = (rng.standard_normal(int(0.04 * SR)) * np.exp(-np.arange(int(0.04 * SR)) / SR * 90) * 0.05).astype(np.float32)
            out[j:j + len(h)] += h[: len(out) - j]
    fade = int(0.4 * SR)
    L = int(seconds * SR)
    out = out[:L]
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out


def sfx(name: str) -> np.ndarray:
    rng = np.random.default_rng(3)
    def noise(d): return rng.standard_normal(int(d * SR)).astype(np.float32)
    if name == "alarm":
        x = np.concatenate([tone(880, 0.12, "sq", r=0.2), np.zeros(int(0.06 * SR), np.float32)] * 4) * 0.25
        return np.tile(x, 3)
    if name == "whoosh":
        n = noise(0.7); e = np.sin(np.linspace(0, np.pi, len(n))) ** 2
        return lowpass(n * e, 0.12) * 1.4
    if name == "pop":
        t = np.arange(int(0.12 * SR)) / SR
        return (np.sin(2 * np.pi * (900 - 5000 * t) * t) * np.exp(-t * 35) * 0.6).astype(np.float32)
    if name == "typing":
        out = np.zeros(int(1.6 * SR), np.float32)
        for k in range(14):
            j = int((k * 0.11 + rng.random() * 0.03) * SR); c = noise(0.02) * np.exp(-np.arange(int(0.02 * SR)) / SR * 300) * 0.3
            out[j:j + len(c)] += c[: len(out) - j]
        return out
    if name == "riser":
        d = 2.5; t = np.arange(int(d * SR)) / SR
        return (np.sin(2 * np.pi * (200 + 900 * (t / d) ** 2) * t) * (t / d) * 0.25 + lowpass(noise(d), 0.3) * (t / d) * 0.4).astype(np.float32)
    if name == "chime":
        return sum(tone(f, 1.0, "sine", r=0.4) * a for f, a in [(1047, 0.3), (1568, 0.2), (2093, 0.12)])
    if name == "charge":
        d = 2.0; t = np.arange(int(d * SR)) / SR
        return (np.sin(2 * np.pi * (120 + 700 * (t / d)) * t) * (t / d) * 0.3).astype(np.float32)
    if name == "portal":
        d = 2.8; t = np.arange(int(d * SR)) / SR
        sw = np.sin(2 * np.pi * (80 + 40 * np.sin(t * 6)) * t) * 0.3 + lowpass(noise(d), 0.05) * 0.6
        return (sw * np.minimum(t / 0.3, 1) * np.exp(-np.maximum(t - 1.8, 0) * 3)).astype(np.float32)
    if name == "hit":
        t = np.arange(int(1.2 * SR)) / SR
        return (np.sin(2 * np.pi * 55 * t) * np.exp(-t * 4) * 0.8 + lowpass(noise(1.2), 0.1) * np.exp(-t * 6) * 0.5).astype(np.float32)
    raise KeyError(name)


def snap(t: float, bpm: float, offset: float = 0.0) -> float:
    b = 60.0 / bpm
    return offset + round((t - offset) / b) * b

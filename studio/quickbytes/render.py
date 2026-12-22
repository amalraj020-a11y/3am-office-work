"""QUICK BYTES renderer: a fast, faceless 30-50 s vertical explainer Reel (hook -> 3 numbered tips -> follow CTA).

Everything on screen and in the soundtrack is made by this code: the mascot "Bit" (an original chibi robot drawn with
Pillow), kinetic word-by-word captions, keycap / code / text visuals, procedural music and SFX (studio/audio/synth.py),
and an open-source Piper narrator. No Blender, no third-party footage or music, so one Reel renders in a few minutes on
a free GitHub runner.

    python -m studio.quickbytes.render qb001-vscode-shortcuts          # -> out/<id>/final.mp4 + cover.jpg + reports
"""
from __future__ import annotations
import json, math, os, re, subprocess, sys, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..core import ROOT, work_dir, log, now_ist, run
from ..voice import tts
from ..audio import synth

W, H, FPS = 1080, 1920, 30
NARRATOR = {"label": "Narrator", "piper_voice": "en_US-ryan-medium", "espeak": "en-us+m3", "pitch": 1.0, "tempo": 1.12}
YELLOW, WHITE, INK = (255, 210, 63), (255, 255, 255), (12, 14, 28)
ACCENT, ACCENT2 = (88, 196, 255), (186, 104, 255)
FONT_DIRS = ["/usr/share/fonts/opentype/inter", "/usr/share/fonts/truetype/inter", "/usr/share/fonts/truetype/dejavu"]


def short_dir(sid: str) -> Path:
    return ROOT / "shorts" / sid


def load_short(sid: str) -> dict:
    return json.loads((short_dir(sid) / "short.json").read_text())


# ---------------------------------------------------------------- fonts
_fc: dict = {}


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    key = (weight, size)
    if key not in _fc:
        names = {"black": ["InterDisplay-Black.otf", "Inter-Black.otf", "DejaVuSans-Bold.ttf"],
                 "bold": ["Inter-ExtraBold.otf", "Inter-Bold.otf", "DejaVuSans-Bold.ttf"],
                 "semi": ["Inter-SemiBold.otf", "DejaVuSans.ttf"],
                 "mono": ["DejaVuSansMono-Bold.ttf"]}[weight]
        for n in names:
            for d in FONT_DIRS:
                p = Path(d) / n
                if p.exists():
                    _fc[key] = ImageFont.truetype(str(p), size)
                    break
            if key in _fc:
                break
        else:
            _fc[key] = ImageFont.load_default(size)
    return _fc[key]


# ---------------------------------------------------------------- script -> spoken segments
def segments(s: dict) -> list[dict]:
    segs = [{"kind": "hook", "say": s["hook"]["say"], "screen": s["hook"]["screen"]}]
    for i, b in enumerate(s["beats"]):
        segs.append({"kind": "beat", "n": i + 1, "say": b["say"], "title": b["title"], "visual": b["visual"]})
    segs.append({"kind": "cta", "say": s["cta"]["say"], "screen": s["cta"]["screen"], "note": s["cta"].get("note", "")})
    return segs


def voice(sid: str, segs: list[dict]) -> dict:
    """Synthesize each segment, build the timeline (segment + word timings) and the mouth envelope."""
    wd = work_dir(sid)
    lines = wd / "lines"; lines.mkdir(exist_ok=True)
    t, chunks, env, providers = 0.45, [], [], set()
    gaps = {"hook": 0.25, "beat": 0.45, "cta": 0.45}
    voice = np.zeros(0, np.float32)
    for i, sg in enumerate(segs):
        t += gaps[sg["kind"]] if i else 0
        f = lines / f"{i:02d}.wav"
        prov = tts.synth_line(sg["say"], NARRATOR, f)
        providers.add(prov)
        x = tts.read_wav(f)
        d = len(x) / tts.SR
        start = int(t * tts.SR)
        if len(voice) < start + len(x):
            voice = np.concatenate([voice, np.zeros(start + len(x) - len(voice), np.float32)])
        voice[start:start + len(x)] += x
        sg.update(start=round(t, 3), end=round(t + d, 3))
        sg["words"] = word_times(sg["say"], t, d, x)
        t += d
    total = round(t + 1.6, 3)
    voice = np.concatenate([voice, np.zeros(int(total * tts.SR) - len(voice), np.float32)])
    with wave.open(str(wd / "voice.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(tts.SR)
        w.writeframes((np.clip(voice, -1, 1) * 32767).astype(np.int16).tobytes())
    hop = tts.SR // FPS
    rms = np.array([np.sqrt(np.mean(voice[i * hop:(i + 1) * hop] ** 2) + 1e-9) for i in range(int(total * FPS) + 1)])
    mouth = np.clip(rms / (np.percentile(rms[rms > 1e-3], 90) if (rms > 1e-3).any() else 1), 0, 1)
    tl = {"total_seconds": total, "segments": segs, "voice_providers": sorted(providers)}
    (wd / "timeline.json").write_text(json.dumps(tl, indent=2))
    np.save(wd / "mouth.npy", mouth)
    return tl


def word_times(text: str, t0: float, dur: float, x: np.ndarray) -> list[dict]:
    """Word timings from the audio itself: find the voiced span, then spread words by syllable weight inside it."""
    hop = tts.SR // 100
    rms = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x), hop)]) if len(x) else np.zeros(1)
    voiced = np.where(rms > rms.max() * 0.08)[0] if rms.max() > 0 else np.array([0])
    a = voiced[0] / 100 if len(voiced) else 0.0
    b = (voiced[-1] + 1) / 100 if len(voiced) else dur
    words = text.split()
    wts = [max(1.0, sum(ch in "aeiouyAEIOUY" for ch in w) + 0.35 * len(w) / 4 + (0.6 if w[-1] in ".,!?" else 0)) for w in words]
    tot = sum(wts); out, c = [], t0 + a
    for w, k in zip(words, wts):
        d = (b - a) * k / tot
        out.append({"w": w, "s": round(c, 3), "e": round(c + d, 3)})
        c += d
    return out


def caption_chunks(segs: list[dict], max_words: int = 3) -> list[dict]:
    out = []
    for sg in segs:
        cur = []
        for wd in sg["words"]:
            cur.append(wd)
            if len(cur) >= max_words or wd["w"][-1] in ".,!?":
                out.append({"words": cur, "s": cur[0]["s"], "e": cur[-1]["e"]}); cur = []
        if cur:
            out.append({"words": cur, "s": cur[0]["s"], "e": cur[-1]["e"]})
    for i in range(len(out) - 1):  # hold each chunk until the next one starts (no flicker)
        out[i]["e"] = max(out[i]["e"], min(out[i + 1]["s"], out[i]["e"] + 0.5))
    return out


# ---------------------------------------------------------------- audio
def mix(sid: str, tl: dict) -> dict:
    wd = work_dir(sid)
    SR = synth.SR
    total = tl["total_seconds"]; N = int(total * SR)
    v = tts.read_wav(wd / "voice.wav")
    v = np.interp(np.arange(int(len(v) * SR / tts.SR)) / SR, np.arange(len(v)) / tts.SR, v).astype(np.float32)
    voice = np.zeros(N, np.float32); voice[:min(N, len(v))] = v[:N]
    music = synth.music("stack_build", total)[:N]
    music = np.pad(music, (0, N - len(music)))
    fx = np.zeros(N, np.float32); items = []

    def put(name, t):
        x = synth.sfx(name) * (0.55 if name in ("whoosh", "riser") else 0.8)
        j = int(t * SR); fx[j:j + len(x)] += x[:max(0, N - j)]
        items.append({"kind": "sfx", "name": name, "t": round(t, 2), "source": "procedurally generated (studio/audio/synth.py)", "licence": "Original work", "cleared": True})

    put("hit", 0.05)
    for sg in tl["segments"][1:]:
        put("whoosh", max(0, sg["start"] - 0.35))
        if sg["kind"] == "beat":
            put("pop", sg["start"] + 0.55)
        if sg["kind"] == "cta":
            put("chime", sg["start"] + 0.2)
    hop = SR // 50
    rms = np.array([np.sqrt(np.mean(voice[i:i + hop] ** 2)) for i in range(0, N, hop)])
    duck = np.interp(np.arange(N) / hop, np.arange(len(rms)), np.convolve(np.minimum(rms * 12, 1), np.ones(12) / 12, "same"))
    out = voice + music * (0.42 - 0.3 * duck) + fx * 0.6
    out = np.tanh(out * (0.92 / max(np.abs(out).max(), 0.92))) * 0.97
    with wave.open(str(wd / "audio.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((out * 32767).astype(np.int16).tobytes())
    items.insert(0, {"kind": "music", "name": "stack_build", "source": "procedurally generated (studio/audio/synth.py)", "licence": "Original work, owner: Amala/Multimax", "cleared": True})
    rep = {"short": sid, "generated": now_ist().isoformat(timespec="seconds"), "voice_providers": tl["voice_providers"], "items": items,
           "trending_audio_policy": "No commercial or trending songs are mixed in (docs/MUSIC_POLICY.md)."}
    (wd / "audio-licence-log.json").write_text(json.dumps(rep, indent=2))
    return rep


# ---------------------------------------------------------------- drawing helpers
def ease_out(x):
    x = min(1.0, max(0.0, x)); return 1 - (1 - x) ** 3


def ease_back(x):
    x = min(1.0, max(0.0, x)); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def text_img(txt: str, f: ImageFont.FreeTypeFont, fill, stroke=10, stroke_fill=INK) -> Image.Image:
    l, t, r, b = f.getbbox(txt, stroke_width=stroke)
    im = Image.new("RGBA", (r - l + 4, b - t + 4), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((2 - l, 2 - t), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return im


def wrap(txt: str, f, width: int) -> list[str]:
    out, cur = [], ""
    for w in txt.split():
        nxt = (cur + " " + w).strip()
        if f.getlength(nxt) <= width or not cur:
            cur = nxt
        else:
            out.append(cur); cur = w
    return out + [cur] if cur else out


def paste_center(base: Image.Image, im: Image.Image, cx: int, cy: int, scale=1.0, alpha=1.0):
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BICUBIC)
    if alpha < 1.0:
        im = im.copy(); im.putalpha(im.getchannel("A").point(lambda a: int(a * alpha)))
    base.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


def background() -> Image.Image:
    y = np.linspace(0, 1, H)[:, None]; x = np.linspace(0, 1, W)[None, :]
    top, bot = np.array([10, 14, 38]), np.array([44, 14, 78])
    g = top[None, None, :] * (1 - y[..., None]) + bot[None, None, :] * y[..., None]
    g = g + 30 * np.exp(-(((x - 0.15) ** 2) / 0.05 + ((y - 0.2) ** 2) / 0.03))[..., None] * np.array([0.3, 0.8, 1.0])
    g = g + 34 * np.exp(-(((x - 0.9) ** 2) / 0.06 + ((y - 0.78) ** 2) / 0.04))[..., None] * np.array([0.8, 0.3, 1.0])
    im = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(grid)
    for gx in range(0, W, 90):
        d.line([(gx, 0), (gx, H)], fill=(255, 255, 255, 14), width=2)
    for gy in range(0, H, 90):
        d.line([(0, gy), (W, gy)], fill=(255, 255, 255, 14), width=2)
    im.alpha_composite(grid)
    return im


def shimmer() -> Image.Image:
    band = Image.new("RGBA", (700, H), (0, 0, 0, 0))
    ImageDraw.Draw(band).polygon([(420, 0), (520, 0), (180, H), (80, H)], fill=(255, 255, 255, 16))
    return band.filter(ImageFilter.GaussianBlur(30))


def mascot_sprites(size=340) -> dict:
    """Bit: an original chibi robot. Sprites per (mouth level 0-4, eyes open/closed), drawn at 2x and downsampled."""
    S = size * 2
    out = {}
    for blink in (0, 1):
        for m in range(5):
            im = Image.new("RGBA", (S, int(S * 1.25)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
            cx = S // 2
            # glow
            glow = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(glow).ellipse([cx - 300, 120, cx + 300, 760], fill=(88, 196, 255, 90))
            im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(60)))
            # antenna
            d.line([(cx, 120), (cx, 40)], fill=(220, 228, 255), width=14); d.ellipse([cx - 26, 8, cx + 26, 60], fill=YELLOW)
            # body
            d.rounded_rectangle([cx - 170, 520, cx + 170, 800], 70, fill=(232, 238, 255), outline=INK, width=10)
            d.rounded_rectangle([cx - 90, 590, cx + 90, 700], 30, fill=(60, 120, 230), outline=INK, width=8)
            d.ellipse([cx - 22, 623, cx + 22, 667], fill=YELLOW)
            # head (big chibi head)
            d.rounded_rectangle([cx - 270, 110, cx + 270, 560], 150, fill=(245, 248, 255), outline=INK, width=12)
            d.rounded_rectangle([cx - 215, 185, cx + 215, 485], 110, fill=(22, 30, 64))
            # ears
            for sx in (-1, 1):
                d.rounded_rectangle([cx + sx * 270 - 30, 270, cx + sx * 270 + 30, 400], 25, fill=(60, 120, 230), outline=INK, width=8)
            # eyes
            for sx in (-1, 1):
                ex = cx + sx * 95
                if blink:
                    d.rounded_rectangle([ex - 55, 300, ex + 55, 318], 9, fill=ACCENT)
                else:
                    d.ellipse([ex - 58, 240, ex + 58, 360], fill=ACCENT)
                    d.ellipse([ex - 22 + sx * 8, 262, ex + 18 + sx * 8, 302], fill=WHITE)
            # cheeks
            for sx in (-1, 1):
                d.ellipse([cx + sx * 160 - 30, 380, cx + sx * 160 + 30, 412], fill=(255, 120, 170, 170))
            # mouth
            mh = [6, 18, 32, 46, 60][m]
            d.rounded_rectangle([cx - 52, 410 - mh // 3, cx + 52, 410 + mh], 18 if mh > 10 else 4, fill=ACCENT if m else ACCENT)
            out[(m, blink)] = im.resize((size, int(size * 1.25)), Image.LANCZOS)
    return out


def keycap(label: str, scale=1.0) -> Image.Image:
    f = font("bold", int(84 * scale))
    tw = int(f.getlength(label)); w = max(int(190 * scale), tw + int(90 * scale)); h = int(190 * scale)
    im = Image.new("RGBA", (w + 20, h + 40), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([10, 30, w + 10, h + 30], int(34 * scale), fill=(20, 24, 50))
    d.rounded_rectangle([10, 8, w + 10, h + 8], int(34 * scale), fill=(250, 250, 255), outline=INK, width=6)
    d.rounded_rectangle([26, 20, w - 6, h - 10], int(26 * scale), fill=(236, 240, 252))
    l, t, r, b = f.getbbox(label)
    d.text((10 + (w - (r - l)) / 2 - l, 8 + (h - (b - t)) / 2 - t - 6 * scale), label, font=f, fill=INK)
    return im


def pill(txt: str, f, fg, bg, pad=(34, 16)) -> Image.Image:
    l, t, r, b = f.getbbox(txt)
    im = Image.new("RGBA", (r - l + pad[0] * 2, b - t + pad[1] * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], im.height // 2, fill=bg)
    d.text((pad[0] - l, pad[1] - t), txt, font=f, fill=fg)
    return im


def card(w: int, h: int) -> Image.Image:
    im = Image.new("RGBA", (w + 60, h + 60), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([30, 30, w + 30, h + 30], 56, fill=(255, 255, 255, 22), outline=(255, 255, 255, 60), width=3)
    return im


# ---------------------------------------------------------------- frame composer
class Composer:
    def __init__(self, s: dict, tl: dict, mouth: np.ndarray):
        self.s, self.tl, self.mouth = s, tl, mouth
        self.bg = background()
        self.shine = shimmer()
        self.sprites = mascot_sprites()
        self.chunks = caption_chunks(tl["segments"])
        self.brand = pill("MULTIMAX  \u2022  QUICK BYTES", font("bold", 40), INK, YELLOW)
        self.cache: dict = {}
        self.blinks = set(int(x) for x in np.arange(2.3, tl["total_seconds"], 3.1) * FPS)

    def seg_at(self, t):
        cur = self.tl["segments"][0]
        for sg in self.tl["segments"]:
            if t >= sg["start"] - 0.35:
                cur = sg
        return cur

    def cached(self, key, fn):
        if key not in self.cache:
            self.cache[key] = fn()
        return self.cache[key]

    def frame(self, i: int) -> Image.Image:
        t = i / FPS
        im = self.bg.copy()
        # slow parallax shimmer bar
        im.alpha_composite(self.shine, (int((t * 160) % (W + 1400)) - 700, 0))
        paste_center(im, self.brand, W // 2, 150)
        sg = self.seg_at(t)
        local = t - (sg["start"] - 0.35)
        {"hook": self.hook, "beat": self.beat, "cta": self.cta}[sg["kind"]](im, sg, local, t)
        self.captions(im, t)
        self.bit(im, i, t, sg)
        # progress bar
        p = min(1.0, t / self.tl["total_seconds"])
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([60, 1840, W - 60, 1852], 6, fill=(255, 255, 255, 40))
        d.rounded_rectangle([60, 1840, 60 + int((W - 120) * p), 1852], 6, fill=YELLOW)
        return im

    def hook(self, im, sg, local, t):
        lines = self.cached(("hook",), lambda: [text_img(l, font("black", 112), YELLOW if re.search(r"\b[A-Z]{3,}\b", l) else WHITE, 12)
                                               for i, l in enumerate(wrap(sg["screen"], font("black", 112), 900))])
        y0 = 560 - (len(lines) - 1) * 70
        for k, li in enumerate(lines):
            a = ease_back((local - 0.1 - 0.12 * k) / 0.4)
            shake = (math.sin(t * 40) * 4 if 0.1 < local < 0.45 else 0)
            paste_center(im, li, W // 2 + shake, y0 + k * 140, scale=0.6 + 0.4 * a, alpha=min(1, max(0, a)))

    def beat(self, im, sg, local, t):
        n = sg["n"]
        a = ease_back(local / 0.45)
        badge = self.cached(("badge", n), lambda: self._badge(n))
        paste_center(im, badge, W // 2, 380, scale=max(0.01, a))
        title = self.cached(("title", n), lambda: text_img(sg["title"], font("black", 86), WHITE, 10))
        paste_center(im, title, W // 2 + int((1 - ease_out((local - 0.15) / 0.4)) * 400), 560, alpha=min(1, max(0, (local - 0.15) / 0.3)))
        v = sg["visual"]
        if v["kind"] == "keys":
            caps = self.cached(("caps", n), lambda: [keycap(k) for k in v["keys"]])
            plus = self.cached(("plus",), lambda: text_img("+", font("black", 110), YELLOW, 8))
            total_w = sum(c.width for c in caps) + (len(caps) - 1) * 120
            x = W / 2 - total_w / 2
            for k, c in enumerate(caps):
                ap = ease_back((local - 0.55 - 0.18 * k) / 0.35)
                press = 10 if (local > 1.1 and int((local - 1.1) * 2.2) % 2 == 0 and local < 4) else 0
                paste_center(im, c, x + c.width / 2, 800 + press, scale=max(0.01, 0.5 + 0.5 * ap), alpha=min(1, max(0, ap)))
                x += c.width
                if k < len(caps) - 1:
                    paste_center(im, plus, x + 60, 800, alpha=min(1, max(0, ap)))
                    x += 120
            note = self.cached(("note", n), lambda: pill(v.get("note", ""), font("semi", 46), WHITE, (88, 196, 255, 70)))
            paste_center(im, note, W // 2, 1000, alpha=min(1, max(0, (local - 1.0) / 0.3)))
        elif v["kind"] == "code":
            box = self.cached(("code", n), lambda: self._code(v["lines"]))
            paste_center(im, box, W // 2, 860, scale=0.8 + 0.2 * ease_out((local - 0.5) / 0.4), alpha=min(1, max(0, (local - 0.5) / 0.3)))
        else:
            box = self.cached(("txt", n), lambda: self._textcard(v.get("text", "")))
            paste_center(im, box, W // 2, 860, alpha=min(1, max(0, (local - 0.5) / 0.3)))

    def cta(self, im, sg, local, t):
        a = ease_back(local / 0.5)
        big = self.cached(("cta",), lambda: [text_img(l, font("black", 100), YELLOW if k == 0 else WHITE, 12)
                                             for k, l in enumerate(wrap(sg["screen"], font("black", 100), 880))])
        for k, li in enumerate(big):
            paste_center(im, li, W // 2, 520 + k * 125, scale=max(0.01, 0.7 + 0.3 * a), alpha=min(1, max(0, a)))
        if sg.get("note"):
            note = self.cached(("ctanote",), lambda: pill(sg["note"], font("semi", 46), WHITE, (186, 104, 255, 90)))
            paste_center(im, note, W // 2, 880, alpha=min(1, max(0, (local - 0.6) / 0.3)))
        btn = self.cached(("follow",), lambda: pill("+  FOLLOW", font("black", 64), INK, YELLOW, (60, 26)))
        pulse = 1 + 0.05 * math.sin(t * 7)
        paste_center(im, btn, W // 2, 1040, scale=pulse, alpha=min(1, max(0, (local - 1.2) / 0.3)))

    def captions(self, im, t):
        ch = next((c for c in self.chunks if c["s"] - 0.05 <= t < c["e"]), None)
        if not ch:
            return
        f = font("black", 88)
        widths = [f.getlength(w["w"].upper()) for w in ch["words"]]
        gap = 30
        x = W / 2 - (sum(widths) + gap * (len(widths) - 1)) / 2
        pop = ease_back((t - ch["s"] + 0.05) / 0.18)
        for w, wdt in zip(ch["words"], widths):
            word = w["w"].upper()
            on = w["s"] <= t < w["e"] + 0.05
            img = self.cached(("cap", word, on), lambda: text_img(word, f, YELLOW if on else WHITE, 11))
            paste_center(im, img, x + wdt / 2, 1250, scale=max(0.01, (0.85 + 0.15 * pop) * (1.08 if on else 1.0)))
            x += wdt + gap

    def bit(self, im, i, t, sg):
        m = self.mouth[min(i, len(self.mouth) - 1)]
        level = 0 if m < 0.08 else min(4, 1 + int(m * 4))
        blink = 1 if any(0 <= i - b < 4 for b in self.blinks) else 0
        spr = self.sprites[(level, blink)]
        bob = math.sin(t * 2 * math.pi * 112 / 60 / 2) * 10
        tilt = math.sin(t * 1.3) * 3
        s2 = spr.rotate(tilt, resample=Image.BICUBIC, expand=False)
        paste_center(im, s2, W // 2, 1600 + bob)

    def _badge(self, n):
        im = Image.new("RGBA", (220, 220), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.ellipse([10, 10, 210, 210], fill=YELLOW, outline=INK, width=8)
        f = font("black", 130); l, t, r, b = f.getbbox(str(n))
        d.text((110 - (r - l) / 2 - l, 110 - (b - t) / 2 - t), str(n), font=f, fill=INK)
        return im

    def _code(self, lines):
        f = font("mono", 50); w = 920; h = 120 + 72 * len(lines)
        im = card(w, h); d = ImageDraw.Draw(im)
        for k, c in enumerate([(255, 95, 87), (255, 189, 46), (39, 201, 63)]):
            d.ellipse([80 + k * 50, 70, 108 + k * 50, 98], fill=c)
        for k, ln in enumerate(lines):
            d.text((80, 140 + k * 72), ln, font=f, fill=(200, 230, 255))
        return im

    def _textcard(self, txt):
        f = font("bold", 64); ls = wrap(txt, f, 820); h = 100 + 84 * len(ls)
        im = card(920, h); d = ImageDraw.Draw(im)
        for k, ln in enumerate(ls):
            d.text((90, 80 + k * 84), ln, font=f, fill=WHITE)
        return im


# ---------------------------------------------------------------- render
def render(sid: str) -> Path:
    s = load_short(sid)
    wd = work_dir(sid)
    log(sid, "quickbytes", "voice")
    tl = voice(sid, segments(s))
    mix(sid, tl)
    mouth = np.load(wd / "mouth.npy")
    comp = Composer(s, tl, mouth)
    n = int(tl["total_seconds"] * FPS)
    final = wd / "final.mp4"
    log(sid, "quickbytes", f"rendering {n} frames")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-i", str(wd / "audio.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", "-shortest", str(final)],
                         stdin=subprocess.PIPE)
    cover_at = int((tl["segments"][0]["start"] + 1.2) * FPS)
    for i in range(n):
        fr = comp.frame(i).convert("RGB")
        if i == cover_at:
            fr.save(wd / "cover.jpg", quality=92)
        p.stdin.write(fr.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg encode failed")
    (wd / "RENDER_QUALITY").write_text("production")
    qa(sid, tl)
    log(sid, "quickbytes", "final.mp4 done", seconds=tl["total_seconds"])
    return final


def qa(sid: str, tl: dict) -> dict:
    """Same hard gates as the cinematic series, sized for 1080x1920 QUICK BYTES Reels (15-90 s)."""
    from ..core import probe
    wd = work_dir(sid); final = wd / "final.mp4"; g = {}; res = {}
    g["mp4_exists"] = final.is_file() and final.stat().st_size > 50_000
    if g["mp4_exists"]:
        pr = probe(final); v = next(x for x in pr["streams"] if x["codec_type"] == "video"); dur = float(pr["format"]["duration"])
        g["resolution_1080x1920"] = (v["width"], v["height"]) == (W, H)
        g["h264"] = v["codec_name"] == "h264"
        g["audio_present"] = any(x["codec_type"] == "audio" for x in pr["streams"])
        g["duration_15_to_90s"] = 15 <= dur <= 90
        vol = run(["ffmpeg", "-i", str(final), "-af", "volumedetect", "-vn", "-f", "null", "-"]).stderr
        mean = [float(l.split("mean_volume:")[1].split()[0]) for l in vol.splitlines() if "mean_volume" in l]
        g["audio_not_silent"] = bool(mean) and mean[0] > -50
        res.update(duration=round(dur, 2), size_mb=round(final.stat().st_size / 1e6, 2), mean_volume_db=mean[0] if mean else None)
    g["real_voice_not_placeholder"] = "placeholder" not in tl["voice_providers"]
    lic = json.loads((wd / "audio-licence-log.json").read_text())
    g["all_audio_cleared"] = all(i["cleared"] for i in lic["items"])
    g["cover_exists"] = (wd / "cover.jpg").is_file()
    res.update(gates=g, publishable=all(g.values()), failed=[k for k, v in g.items() if not v])
    (wd / "quality-report.json").write_text(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    print(render(sys.argv[1]))

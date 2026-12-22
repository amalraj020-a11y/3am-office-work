"""QUICK BYTES conversation Reels: two presenters (Priya and Arun) talk in Tamil over a real-looking screen demo.

Why this look: the first sample (robot mascot + kinetic text) read as "AI-made". This format follows what works
for Tamil tech creators: a real editor on screen doing exactly what the voices describe, two named presenters
with live voice waveforms, and Tamil captions with the English key names kept in English.

Voices come from OmniVoice (studio/voice/omnivoice_tts.py, run on a GitHub CPU runner). Everything visual and the
music/SFX are drawn by this code. No stock footage, no third-party music.

    python -m studio.quickbytes.convo shorts/<id>/conversation.json VOICES_DIR   -> out/<id>/final.mp4
"""
from __future__ import annotations
import json, math, subprocess, sys, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..core import ROOT, work_dir, log, now_ist, run
from ..audio import synth
from .render import ease_out, ease_back, paste_center, font as latin_font, background, shimmer

W, H, FPS = 1080, 1920, 30
YELLOW, WHITE, INK = (255, 210, 63), (255, 255, 255), (12, 14, 28)
TAMIL_FONT = ROOT / "studio" / "assets" / "fonts" / "NotoSansTamil-Variable.ttf"
_tf: dict = {}


def tamil_font(size: int, weight: str = "Bold") -> ImageFont.FreeTypeFont:
    if (size, weight) not in _tf:
        f = ImageFont.truetype(str(TAMIL_FONT), size, layout_engine=ImageFont.Layout.RAQM)
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
        _tf[(size, weight)] = f
    return _tf[(size, weight)]


def is_tamil(ch: str) -> bool:
    return "\u0b80" <= ch <= "\u0bff"


def runs(text: str):
    """Split text into (is_tamil, chunk) runs so Tamil uses Noto Sans Tamil and everything else uses Inter."""
    out, cur, mode = [], "", None
    for ch in text:
        m = is_tamil(ch) if not ch.isspace() and ch not in ",.!?-" else mode
        if mode is None:
            mode = m
        if m != mode:
            out.append((mode, cur)); cur, mode = "", m
        cur += ch
    if cur:
        out.append((bool(mode), cur))
    return out


def mixed_width(text: str, size: int) -> float:
    return sum((tamil_font(size) if t else latin_font("bold", size)).getlength(c) for t, c in runs(text))


def draw_mixed(d: ImageDraw.ImageDraw, xy, text: str, size: int, fill, stroke=0, stroke_fill=INK):
    x, y = xy
    for t, c in runs(text):
        f = tamil_font(size) if t else latin_font("bold", size)
        dy = 0 if t else int(size * 0.12)
        d.text((x, y + dy), c, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        x += f.getlength(c)


def wrap_words(words: list[str], size: int, width: int) -> list[list[int]]:
    lines, cur, cw = [], [], 0.0
    sp = mixed_width(" ", size)
    for i, w in enumerate(words):
        ww = mixed_width(w, size)
        if cur and cw + sp + ww > width:
            lines.append(cur); cur, cw = [], 0.0
        cw += (sp if cur else 0) + ww; cur.append(i)
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- audio + timeline
def load_wav(path: Path, sr_out: int) -> np.ndarray:
    with wave.open(str(path)) as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype=np.int16 if sw == 2 else np.int32).astype(np.float32)
    x /= 32768.0 if sw == 2 else 2 ** 31
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    if sr != sr_out:
        x = np.interp(np.arange(int(len(x) * sr_out / sr)) / sr_out, np.arange(len(x)) / sr, x).astype(np.float32)
    return x


def build_audio(conv: dict, vdir: Path, wd: Path) -> dict:
    SR = synth.SR
    t, segs, voice = 0.35, [], np.zeros(0, np.float32)
    for i, ln in enumerate(conv["lines"]):
        x = load_wav(vdir / f"line_{i:02d}.wav", SR)
        x = x / (np.abs(x).max() + 1e-6) * 0.85
        gap = 0.18 if i else 0
        t += gap
        s = int(t * SR)
        if len(voice) < s + len(x):
            voice = np.concatenate([voice, np.zeros(s + len(x) - len(voice), np.float32)])
        voice[s:s + len(x)] += x
        d = len(x) / SR
        segs.append({**ln, "i": i, "start": round(t, 3), "end": round(t + d, 3), "words": word_times(ln["caption"], t, d, x, SR)})
        t += d
    total = round(t + 1.4, 3)
    N = int(total * SR)
    voice = np.pad(voice, (0, max(0, N - len(voice))))[:N]
    music = synth.music("brush_groove", total)[:N]; music = np.pad(music, (0, N - len(music)))
    fx = np.zeros(N, np.float32); items = []

    def put(name, tt, g=0.6):
        x = synth.sfx(name) * g; j = int(tt * SR); fx[j:j + len(x)] += x[:max(0, N - j)]
        items.append({"kind": "sfx", "name": name, "t": round(tt, 2), "source": "procedurally generated (studio/audio/synth.py)", "licence": "Original work", "cleared": True})

    put("whoosh", 0.0, 0.5)
    for sg in segs:
        if sg["demo"] in ("quickopen", "ctrld", "moveline"):
            put("pop", sg["start"] + 0.5, 0.5)
        if sg["demo"] == "follow":
            put("chime", sg["start"] + 0.3, 0.5)
    hop = SR // 50
    rms = np.array([np.sqrt(np.mean(voice[i:i + hop] ** 2)) for i in range(0, N, hop)])
    duck = np.interp(np.arange(N) / hop, np.arange(len(rms)), np.convolve(np.minimum(rms * 10, 1), np.ones(12) / 12, "same"))
    out = voice + music * (0.30 - 0.22 * duck) + fx * 0.55
    out = np.tanh(out * (0.92 / max(np.abs(out).max(), 0.92))) * 0.97
    with wave.open(str(wd / "audio.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((out * 32767).astype(np.int16).tobytes())
    hopv = SR // FPS
    level = np.array([np.sqrt(np.mean(voice[i * hopv:(i + 1) * hopv] ** 2) + 1e-9) for i in range(int(total * FPS) + 1)])
    level = np.clip(level / (np.percentile(level[level > 1e-3], 90) if (level > 1e-3).any() else 1), 0, 1)
    vrep = json.loads((vdir / "voices.json").read_text()) if (vdir / "voices.json").exists() else {}
    items.insert(0, {"kind": "music", "name": "brush_groove", "source": "procedurally generated (synth.py)", "licence": "Original work", "cleared": True})
    model = vrep.get("model", "unknown")
    commercial_ok = model in ("ai4bharat/indic-parler-tts", "ai4bharat/IndicF5")
    items.insert(0, {"kind": "voice", "name": "Priya and Arun (generated speech)", "source": model,
                     "licence": ("MIT (commercial use allowed); voices copied only from people who agreed" if model == "ai4bharat/IndicF5" else "Apache-2.0 (commercial use allowed)") if commercial_ok else "Model licence does not allow commercial use (e.g. OmniVoice CC-BY-NC)",
                     "cleared": commercial_ok})
    (wd / "audio-licence-log.json").write_text(json.dumps({"short": conv["id"], "generated": now_ist().isoformat(timespec="seconds"), "items": items}, indent=2, ensure_ascii=False))
    tl = {"total_seconds": total, "segments": segs, "voice_providers": [model]}
    (wd / "timeline.json").write_text(json.dumps(tl, indent=2, ensure_ascii=False))
    return {"tl": tl, "level": level}


def word_times(text, t0, dur, x, SR):
    hop = SR // 100
    rms = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x), hop)]) if len(x) else np.zeros(1)
    v = np.where(rms > rms.max() * 0.08)[0] if rms.max() > 0 else np.array([0])
    a, b = (v[0] / 100, (v[-1] + 1) / 100) if len(v) else (0.0, dur)
    words = text.split()
    wts = [max(1.0, len(w) / 3 + (0.8 if w[-1] in ".,!?" else 0)) for w in words]
    tot, c, out = sum(wts), t0 + a, []
    for w, k in zip(words, wts):
        d = (b - a) * k / tot; out.append({"w": w, "s": round(c, 3), "e": round(c + d, 3)}); c += d
    return out


# ---------------------------------------------------------------- the editor (screen demo)
MONO = lambda s: latin_font("mono", s)  # noqa: E731
SYN = {"kw": (198, 120, 221), "str": (152, 195, 121), "fn": (97, 175, 239), "id": (224, 108, 117), "txt": (171, 178, 191), "num": (209, 154, 102), "cm": (92, 99, 112)}
CODE = [
    [("import ", "kw"), ("{ fetchUser } ", "txt"), ("from ", "kw"), ('"./api.js"', "str"), (";", "txt")],
    [],
    [("const ", "kw"), ("userName", "id"), (" = ", "txt"), ('"Priya"', "str"), (";", "txt")],
    [("console", "txt"), (".", "txt"), ("log", "fn"), ('("Hi " + ', "str"), ("userName", "id"), (");", "txt")],
    [],
    [("function ", "kw"), ("greet", "fn"), ("(", "txt"), ("userName", "id"), (") {", "txt")],
    [("  return ", "kw"), ("`Welcome, ${", "str"), ("userName", "id"), ("}!`", "str"), (";", "txt")],
    [("}", "txt")],
    [("const ", "kw"), ("total", "id"), (" = ", "txt"), ("3", "num"), (";", "txt")],
    [("export default ", "kw"), ("greet", "fn"), ("(", "txt"), ("userName", "id"), (");", "txt")],
]
FILES = ["api.js", "app.js", "apply.css", "auth.js", "billing.js", "cart.js", "checkout.js", "config.json", "db.js", "footer.css",
         "header.js", "helpers.js", "index.html", "login.js", "main.css", "orders.js", "package.json", "profile.js", "README.md",
         "routes.js", "search.js", "server.js", "settings.js", "styles.css", "users.js", "utils.js"]
EX = (40, 170, 1040, 1040)  # editor window box


class Editor:
    def __init__(self):
        self.base = self._chrome()
        self.f = MONO(29); self.lh = 50

    def _chrome(self):
        x0, y0, x1, y1 = EX
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle([x0 + 8, y0 + 18, x1 + 8, y1 + 24], 26, fill=(0, 0, 0, 150))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([x0, y0, x1, y1], 22, fill=(30, 33, 39))
        d.rounded_rectangle([x0, y0, x1, y0 + 56], 22, fill=(37, 40, 47)); d.rectangle([x0, y0 + 34, x1, y0 + 56], fill=(37, 40, 47))
        for k, c in enumerate([(255, 95, 87), (255, 189, 46), (39, 201, 63)]):
            d.ellipse([x0 + 24 + k * 34, y0 + 18, x0 + 46 + k * 34, y0 + 40], fill=c)
        d.text(((x0 + x1) / 2 - 90, y0 + 14), "my-project", font=latin_font("semi", 26), fill=(150, 156, 168))
        d.rectangle([x0, y0 + 56, x0 + 250, y1 - 40], fill=(26, 28, 33))  # sidebar
        d.text((x0 + 22, y0 + 74), "EXPLORER", font=latin_font("bold", 22), fill=(140, 146, 158))
        d.rectangle([x0, y1 - 40, x1, y1], fill=(0, 122, 204)); d.rounded_rectangle([x0, y1 - 40, x1, y1], 22, fill=(0, 122, 204)); d.rectangle([x0, y1 - 40, x1, y1 - 20], fill=(0, 122, 204))
        d.text((x0 + 24, y1 - 34), "main   Ln 3, Col 7   UTF-8   JavaScript", font=latin_font("semi", 22), fill=WHITE)
        return im

    def sidebar(self, im, scroll=0.0, sel=None):
        x0, y0, x1, y1 = EX
        layer = Image.new("RGBA", (250, y1 - 40 - (y0 + 110)), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
        f = latin_font("semi", 26)
        for k, name in enumerate(FILES * 3):
            yy = k * 40 - scroll
            if -40 < yy < layer.height:
                if sel is not None and k == sel:
                    d.rectangle([0, yy, 250, yy + 38], fill=(55, 60, 75))
                d.text((26, yy + 6), name, font=f, fill=(200, 205, 214) if name != "app.js" else (255, 220, 120))
        im.alpha_composite(layer, (x0, y0 + 110))

    def tab(self, im, name):
        x0, y0, x1, y1 = EX
        d = ImageDraw.Draw(im)
        d.rectangle([x0 + 250, y0 + 56, x1, y0 + 110], fill=(33, 37, 43))
        if name:
            d.rectangle([x0 + 250, y0 + 56, x0 + 480, y0 + 110], fill=(40, 44, 52)); d.line([(x0 + 250, y0 + 108), (x0 + 480, y0 + 108)], fill=(0, 122, 204), width=3)
            d.text((x0 + 276, y0 + 70), name, font=latin_font("semi", 26), fill=(230, 232, 238))

    def code(self, im, lines, sel_boxes=(), cursor_line=None, offset_y=None, replaced=None, typed=0):
        """lines: list of token lists. sel_boxes: (line, char_start, char_len) to highlight. offset_y: {line: pixel offset}."""
        x0, y0, x1, y1 = EX
        cx, cy = x0 + 318, y0 + 140
        d = ImageDraw.Draw(im)
        cw = self.f.getlength("M")
        if cursor_line is not None:
            yy = cy + cursor_line * self.lh + (offset_y or {}).get(cursor_line, 0)
            d.rectangle([x0 + 252, yy - 6, x1 - 2, yy + self.lh - 10], fill=(44, 49, 60))
        for (ln, c0, n) in sel_boxes:
            yy = cy + ln * self.lh
            d.rounded_rectangle([cx + c0 * cw - 2, yy - 4, cx + (c0 + n) * cw + 2, yy + 42], 6, fill=(38, 79, 120), outline=(90, 150, 220), width=2)
        for i, toks in enumerate(lines):
            yy = cy + i * self.lh + (offset_y or {}).get(i, 0)
            d.text((x0 + 268, yy), f"{i + 1:>2}", font=MONO(28), fill=(90, 96, 110))
            x = cx
            for s, kind in toks:
                if replaced and s == "userName":
                    s = replaced[:max(1, typed)] if typed < len(replaced) else replaced
                d.text((x, yy), s, font=self.f, fill=SYN[kind]); x += self.f.getlength(s)


KW = {"def", "return", "import", "from", "const", "let", "var", "function", "if", "else", "for", "in", "while", "class",
      "export", "default", "SELECT", "FROM", "WHERE", "GROUP", "BY", "ORDER", "print", "async", "await", "True", "False", "None"}


def colorize(line: str):
    """Tiny tokenizer for on-screen code: keywords, strings, numbers, comments, everything else."""
    import re
    out = []
    for tok in re.findall(r'\s+|"[^"]*"|\'[^\']*\'|#.*|//.*|\w+|.', line):
        kind = "kw" if tok in KW else "str" if tok[:1] in "\"'" else "cm" if tok.startswith(("#", "//")) else "num" if tok.isdigit() else "txt"
        out.append((tok, kind))
    return out


def occurrences(lines):
    out = []
    for i, toks in enumerate(lines):
        c = 0
        for s, _ in toks:
            if s == "userName":
                out.append((i, c, len(s)))
            c += len(s)
    return out


def keybadge(keys: list[str]) -> Image.Image:
    f = latin_font("black", 58)
    parts = []
    for k in keys:
        tw = f.getlength(k); w = int(max(110, tw + 60)); h = 104
        im = Image.new("RGBA", (w + 8, h + 18), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle([4, 14, w + 4, h + 14], 22, fill=(18, 20, 40))
        d.rounded_rectangle([4, 2, w + 4, h + 2], 22, fill=(250, 250, 255), outline=INK, width=4)
        d.text((4 + (w - tw) / 2, 18), k, font=f, fill=INK)
        parts.append(im)
    plus = latin_font("black", 64)
    W2 = sum(p.width for p in parts) + 70 * (len(parts) - 1)
    out = Image.new("RGBA", (W2, 125), (0, 0, 0, 0)); x = 0
    for i, p in enumerate(parts):
        out.alpha_composite(p, (x, 0)); x += p.width
        if i < len(parts) - 1:
            ImageDraw.Draw(out).text((x + 18, 12), "+", font=plus, fill=YELLOW, stroke_width=6, stroke_fill=INK); x += 70
    return out


# ---------------------------------------------------------------- presenters
def presenter_disc(name: str, color, size=230) -> Image.Image:
    S = size * 2
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    c = np.array(color)
    for r in range(S // 2, 0, -2):
        k = r / (S / 2)
        col = tuple(int(v) for v in (c * (0.55 + 0.45 * (1 - k)) + np.array([30, 30, 50]) * k * 0.3))
        d.ellipse([S / 2 - r, S / 2 - r, S / 2 + r, S / 2 + r], fill=col + (255,))
    f = latin_font("black", int(S * 0.42)); l, t, r_, b = f.getbbox(name[0])
    d.text((S / 2 - (r_ - l) / 2 - l, S / 2 - (b - t) / 2 - t), name[0], font=f, fill=WHITE)
    return im.resize((size, size), Image.LANCZOS)


class Convo:
    def __init__(self, conv, tl, level):
        self.conv, self.tl, self.level = conv, tl, level
        self.bg = background(); self.shine = shimmer(); self.ed = Editor()
        self.disc = {k: presenter_disc(s["name"], s["color"]) for k, s in conv["speakers"].items()}
        self.cache = {}
        self.order = list(conv["speakers"])

    def c(self, key, fn):
        if key not in self.cache:
            self.cache[key] = fn()
        return self.cache[key]

    def seg_at(self, t):
        cur = self.tl["segments"][0]
        for sg in self.tl["segments"]:
            if t >= sg["start"] - 0.12:
                cur = sg
        return cur

    def frame(self, i):
        t = i / FPS
        im = self.bg.copy()
        im.alpha_composite(self.shine, (int((t * 120) % (W + 1400)) - 700, 0))
        sg = self.seg_at(t); lt = t - sg["start"]
        im.alpha_composite(self.ed.base)
        self.demo(im, sg, lt, t)
        self.presenters(im, i, t, sg)
        self.caption(im, t, sg)
        brand = self.c("brand", lambda: self._pill("MULTIMAX  \u2022  " + self.conv.get("series", "QUICK BYTES").upper(), 30))
        paste_center(im, brand, W // 2, 110)
        d = ImageDraw.Draw(im); p = min(1, t / self.tl["total_seconds"])
        d.rounded_rectangle([60, 1872, W - 60, 1882], 5, fill=(255, 255, 255, 40)); d.rounded_rectangle([60, 1872, 60 + int((W - 120) * p), 1882], 5, fill=YELLOW)
        return im

    def _pill(self, txt, size):
        f = latin_font("bold", size); l, t_, r, b = f.getbbox(txt)
        im = Image.new("RGBA", (r - l + 56, b - t_ + 26), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], im.height // 2, fill=YELLOW); d.text((28 - l, 13 - t_), txt, font=f, fill=INK)
        return im

    # ---- screen demo per line
    def demo(self, im, sg, lt, t):
        if sg.get("screen"):
            return self.screen(im, sg["screen"], lt, t)
        ed, kind = self.ed, sg["demo"]
        segs = self.tl["segments"]
        done = {s["demo"] for s in segs if s["end"] < t}
        base_lines = [list(l) for l in CODE]
        renamed = "ctrld" in done
        moved = "moveline" in done
        lines = base_lines
        if moved:
            lines = base_lines[:5] + [base_lines[8]] + base_lines[5:8] + base_lines[9:]
        tabname = "app.js" if (kind not in ("title", "scroll") or "quickopen" in done) else "welcome.md"
        ed.sidebar(im, scroll=(lt * 260 % 700) if kind == "scroll" else 0, sel=(1 if tabname == "app.js" else None))
        ed.tab(im, tabname)
        if tabname == "app.js":
            if kind == "ctrld":
                occ = occurrences(lines); step = 0.55
                n = min(len(occ), 1 + int(max(0, lt - 0.6) / step))
                typing_at = 0.6 + step * len(occ) + 0.4
                typed = int(max(0, lt - typing_at) * 14)
                ed.code(im, lines, sel_boxes=occ[:n] if typed == 0 else (), replaced="customerName" if typed else None, typed=typed)
                self.badge(im, ["Ctrl", "D"], lt)
            elif kind == "cursorline":
                ed.code(im, lines, cursor_line=8, replaced="customerName" if renamed else None, typed=99)
            elif kind == "moveline":
                prog = ease_out((lt - 0.8) / 0.9)
                lh = ed.lh
                off = {8: -3 * lh * prog, 5: lh * prog, 6: lh * prog, 7: lh * prog}
                ed.code(im, lines, cursor_line=8, offset_y=off, replaced="customerName", typed=99)
                self.badge(im, ["Alt", "\u2191"], lt)
            elif kind == "manyuses":
                ed.code(im, lines, sel_boxes=[(l, c, n) for (l, c, n) in occurrences(lines)] if int(lt * 2) % 2 == 0 else ())
            else:
                ed.code(im, lines, replaced="customerName" if renamed else None, typed=99)
        else:
            d = ImageDraw.Draw(im); x0, y0, _, _ = EX
            d.text((x0 + 330, y0 + 160), "# Welcome", font=MONO(40), fill=(97, 175, 239))
            d.text((x0 + 330, y0 + 230), "Open a file to start.", font=MONO(32), fill=(140, 146, 158))
        if kind == "quickopen":
            self.quickopen(im, lt)
            self.badge(im, ["Ctrl", "P"], lt)
        if kind == "title":
            self.title_card(im, lt)
        if kind == "mac":
            self.mac_card(im, lt if sg["who"] == "arun" else lt + 1.5)
        if kind == "follow":
            self.follow_card(im, lt, t)


    # ---- generic screens used by the daily generator (any topic)
    def screen(self, im, sc, lt, t):
        kind = sc.get("kind")
        if kind == "code":
            ed = self.ed
            ed.sidebar(im, sel=None)
            ed.tab(im, sc.get("file", "main.py"))
            lines = sc.get("lines", [])[:14]
            shown = min(len(lines), 1 + int(lt * 6))
            toks = [colorize(l) for l in lines[:shown]]
            hl = sc.get("highlight", [])
            boxes = [(i, len(lines[i]) - len(lines[i].lstrip()), len(lines[i].strip())) for i in hl if i < shown]
            ed.code(im, toks, sel_boxes=boxes)
        elif kind == "terminal":
            self.terminal(im, sc.get("lines", []), lt)
        else:
            im.alpha_composite(self.c("dim", lambda: Image.new("RGBA", (W, H), (8, 10, 22, 0))))
        if sc.get("keys"):
            self.badge(im, sc["keys"], lt)
        if kind == "card" or sc.get("text"):
            card = self.c(("card", sc.get("text", "")), lambda: self._card(sc.get("text", "")))
            a = ease_back(lt / 0.45)
            paste_center(im, card, W // 2, 600, scale=max(0.01, 0.8 + 0.2 * a), alpha=min(1, max(0, a)))
        if kind == "follow":
            self.follow_card(im, lt, t)

    def terminal(self, im, lines, lt):
        x0, y0, x1, y1 = EX
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([x0, y0 + 56, x1, y1], 22, fill=(16, 18, 22)); d.rectangle([x0, y0 + 56, x1, y0 + 80], fill=(16, 18, 22))
        d.text((x0 + 30, y0 + 70), "TERMINAL", font=latin_font("bold", 22), fill=(140, 146, 158))
        f = MONO(40); y = y0 + 130; chars = int(lt * 22)
        for ln in lines[:12]:
            is_cmd = ln.startswith("$")
            txt = ln if not is_cmd else ln[:max(0, min(len(ln), chars))]
            d.text((x0 + 30, y), txt, font=f, fill=(152, 195, 121) if is_cmd else (200, 205, 214))
            if is_cmd and chars < len(ln):
                if int(lt * 3) % 2:
                    d.rectangle([x0 + 30 + f.getlength(txt), y, x0 + 46 + f.getlength(txt), y + 34], fill=WHITE)
                break
            chars -= len(ln) if is_cmd else 0
            y += 64

    def _card(self, text):
        size = 60; words = text.split(); lines = wrap_words(words, size, 820)
        h = 80 + 92 * len(lines)
        im = Image.new("RGBA", (900, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, 899, h - 1], 36, fill=(12, 14, 28, 240), outline=YELLOW, width=5)
        sp = mixed_width(" ", size)
        for r, idxs in enumerate(lines):
            ln = " ".join(words[j] for j in idxs); w = mixed_width(ln, size)
            draw_mixed(d, ((900 - w) / 2, 40 + r * 92), ln, size, WHITE if r else YELLOW)
        return im

    def badge(self, im, keys, lt):
        b = self.c(("badge",) + tuple(keys), lambda: keybadge(keys))
        a = ease_back((lt - 0.3) / 0.35)
        if a > 0:
            press = 6 if 0.9 < lt < 1.3 else 0
            paste_center(im, b, EX[2] - b.width / 2 - 30, EX[3] - 120 + press, scale=max(0.01, 0.6 + 0.4 * a), alpha=min(1, a))

    def quickopen(self, im, lt):
        x0, y0, x1, _ = EX
        if lt < 0.4:
            return
        a = min(1, (lt - 0.4) / 0.15)
        layer = Image.new("RGBA", (620, 300), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
        d.rounded_rectangle([0, 0, 619, 299], 14, fill=(37, 40, 47, 250), outline=(0, 122, 204), width=2)
        typed = "app"[:max(0, min(3, int((lt - 0.7) * 5)))]
        d.rounded_rectangle([16, 14, 603, 70], 8, fill=(30, 33, 39), outline=(70, 76, 90), width=2)
        d.text((30, 24), typed + ("|" if int(lt * 3) % 2 else ""), font=MONO(32), fill=WHITE)
        res = [f for f in FILES if f.startswith(typed)] if typed else FILES[:4]
        for k, name in enumerate(res[:4]):
            yy = 86 + k * 50
            if k == 0 and typed == "app":
                d.rectangle([2, yy - 4, 617, yy + 44], fill=(4, 57, 94))
            d.text((30, yy + 4), name, font=latin_font("semi", 28), fill=WHITE)
            d.text((330, yy + 8), "src/", font=latin_font("semi", 22), fill=(140, 146, 158))
        if lt > 2.6:
            return
        paste_center(im, layer, (x0 + 250 + x1) / 2, y0 + 270, alpha=a)

    def title_card(self, im, lt):
        a = ease_back(lt / 0.5)
        card = self.c("title", lambda: self._title())
        paste_center(im, card, W // 2, 560, scale=max(0.01, 0.8 + 0.2 * a), alpha=min(1, max(0, a)))

    def _title(self):
        im = Image.new("RGBA", (960, 470), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, 959, 469], 40, fill=(12, 14, 28, 235), outline=YELLOW, width=5)
        for k, ln in enumerate(["முதல் இன்டர்ன்ஷிப்புக்கு", "முன்னாடி யாருமே", "சொல்லித்தராத"]):
            w = mixed_width(ln, 64); draw_mixed(d, ((960 - w) / 2, 40 + k * 88), ln, 64, WHITE)
        ln = "3 VS Code SHORTCUTS"; f = latin_font("black", 74); w = f.getlength(ln)
        d.text(((960 - w) / 2, 330), ln, font=f, fill=YELLOW)
        return im

    def mac_card(self, im, lt):
        a = ease_back(lt / 0.45)
        card = self.c("mac", self._mac)
        paste_center(im, card, W // 2, 600, scale=max(0.01, 0.8 + 0.2 * a), alpha=min(1, max(0, a)))

    def _mac(self):
        im = Image.new("RGBA", (900, 470), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, 899, 469], 36, fill=(12, 14, 28, 240), outline=(186, 104, 255), width=5)
        f, fb = latin_font("semi", 40), latin_font("black", 56)
        d.text((80, 40), "Windows / Linux", font=f, fill=(170, 176, 190)); d.text((600, 40), "Mac", font=f, fill=(170, 176, 190))
        for k, (a, b) in enumerate([("Ctrl", "Cmd \u2318"), ("Alt", "Option \u2325")]):
            y = 140 + k * 140
            d.text((80, y), a, font=fb, fill=WHITE); d.text((400, y), "\u2192", font=fb, fill=YELLOW); d.text((600, y), b, font=fb, fill=WHITE)
        return im

    def follow_card(self, im, lt, t):
        a = ease_back(lt / 0.5)
        card = self.c("follow", self._follow)
        paste_center(im, card, W // 2, 600, scale=max(0.01, (0.8 + 0.2 * a) * (1 + 0.03 * math.sin(t * 6))), alpha=min(1, max(0, a)))

    def _follow(self):
        im = Image.new("RGBA", (860, 380), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, 859, 379], 40, fill=(12, 14, 28, 240), outline=YELLOW, width=5)
        ln = "தினமும் ஒரு டெக் டிரிக்"; w = mixed_width(ln, 54); draw_mixed(d, ((860 - w) / 2, 55), ln, 54, WHITE)
        d.rounded_rectangle([230, 200, 630, 320], 60, fill=YELLOW)
        f = latin_font("black", 64); w = f.getlength("+ FOLLOW"); d.text(((860 - w) / 2, 218), "+ FOLLOW", font=f, fill=INK)
        return im

    def presenters(self, im, i, t, sg):
        lvl = self.level[min(i, len(self.level) - 1)]
        for k, key in enumerate(self.order):
            spk = self.conv["speakers"][key]
            cx = 280 if k == 0 else 800
            active = sg["who"] == key and sg["start"] - 0.1 <= t <= sg["end"] + 0.1
            sc = 1.0 if active else 0.82
            if active:
                glow = Image.new("RGBA", (420, 420), (0, 0, 0, 0))
                ImageDraw.Draw(glow).ellipse([60, 60, 360, 360], fill=tuple(spk["color"]) + (int(120 + 100 * lvl),))
                paste_center(im, glow.filter(ImageFilter.GaussianBlur(28)), cx, 1250)
            disc = self.disc[key]
            paste_center(im, disc, cx, 1250 + (-6 * lvl if active else 0), scale=sc, alpha=1.0 if active else 0.55)
            d = ImageDraw.Draw(im)
            nm = spk["name"]; f = latin_font("bold", 40); w = f.getlength(nm)
            d.rounded_rectangle([cx - w / 2 - 24, 1378, cx + w / 2 + 24, 1436], 29, fill=tuple(spk["color"]) + (255 if active else 120,))
            d.text((cx - w / 2, 1384), nm, font=f, fill=INK)
            if active:  # live waveform from the real voice level
                for b in range(9):
                    hgt = 10 + 60 * lvl * (0.5 + 0.5 * math.sin(t * 22 + b * 1.7)) * (1 - abs(b - 4) / 6)
                    x = cx - 4 * 22 + b * 22
                    d.rounded_rectangle([x - 6, 1475 - hgt, x + 6, 1475 + hgt], 6, fill=tuple(spk["color"]))

    def caption(self, im, t, sg):
        if not (sg["start"] - 0.12 <= t <= sg["end"] + 0.35):
            return
        words = [w["w"] for w in sg["words"]]
        size = 56
        lines = self.c(("cap", sg["i"]), lambda: wrap_words(words, size, 900))
        pages = [lines[k:k + 2] for k in range(0, len(lines), 2)]   # never more than 2 caption lines on screen
        cur = 0
        for pi, pg in enumerate(pages):
            if any(sg["words"][j]["s"] <= t for ln in pg for j in ln):
                cur = pi
        page = pages[cur]
        color = tuple(self.conv["speakers"][sg["who"]]["color"])
        top, lh = 1580, 82
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([60, top - 22, W - 60, top - 22 + lh * len(page) + 44], 34, fill=(10, 12, 26, 215), outline=color + (255,), width=4)
        sp = mixed_width(" ", size)
        for r, idxs in enumerate(page):
            lw = sum(mixed_width(words[j], size) for j in idxs) + sp * (len(idxs) - 1)
            x = W / 2 - lw / 2; y = top + r * lh
            for j in idxs:
                w = sg["words"][j]
                on = w["s"] <= t < w["e"] + 0.05
                draw_mixed(d, (x, y), w["w"], size, YELLOW if on else (WHITE if t >= w["s"] else (150, 156, 170)), stroke=4)
                x += mixed_width(w["w"], size) + sp


def render(conv_path: str, vdir: str) -> Path:
    conv = json.loads(Path(conv_path).read_text())
    sid = conv["id"]; wd = work_dir(sid)
    a = build_audio(conv, Path(vdir), wd)
    tl, level = a["tl"], a["level"]
    comp = Convo(conv, tl, level)
    n = int(tl["total_seconds"] * FPS)
    final = wd / "final.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-i", str(wd / "audio.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", "-shortest", str(final)], stdin=subprocess.PIPE)
    cover_at = int(1.2 * FPS)
    for i in range(n):
        fr = comp.frame(i).convert("RGB")
        if i == cover_at:
            fr.save(wd / "cover.jpg", quality=92)
        p.stdin.write(fr.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg encode failed")
    log(sid, "quickbytes", "conversation Reel rendered", seconds=tl["total_seconds"])
    return final


if __name__ == "__main__":
    print(render(sys.argv[1], sys.argv[2]))

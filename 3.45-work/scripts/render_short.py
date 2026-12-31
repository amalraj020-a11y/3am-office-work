import argparse
import asyncio
import json
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = [
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype/liberation",
    "/usr/share/fonts/truetype/inter",
]


def load_font(name: str, size: int):
    for d in FONT_DIRS:
        p = Path(d) / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


async def synth_voice(text: str, out_mp3: Path):
    import edge_tts
    comm = edge_tts.Communicate(text, voice="en-US-AndrewNeural", rate="+6%")
    await comm.save(str(out_mp3))


def audio_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    ).strip()
    return max(2.5, float(out))


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font, max_w: int):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_beat_frame(beat: dict, badge: str, caption: str, style: dict, out_png: Path):
    w, h = style["format"]["width"], style["format"]["height"]
    pal = style["palette"]
    is_dark = beat.get("theme") == "dark"
    bg = pal["dark_bg"] if is_dark else pal["light_bg"]
    card = pal["dark_card"] if is_dark else pal["light_card"]
    fg = pal["dark_text"] if is_dark else pal["light_text"]
    accent = pal["accent"]

    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    f_badge = load_font("DejaVuSans-Bold.ttf", 30)
    f_head = load_font("DejaVuSans-Bold.ttf", 78)
    f_accent = load_font("LiberationSerif-BoldItalic.ttf", 84)
    f_mono = load_font("DejaVuSansMono.ttf", 34)
    f_cap = load_font("DejaVuSans-Bold.ttf", 52)

    # Top pill badge
    pill_text = f"●  {badge} · {beat.get('label', '')}"
    pb = draw.textbbox((0, 0), pill_text, font=f_badge)
    pw, ph = pb[2] + 56, pb[3] + 28
    px, py = (w - pw) // 2, 160
    draw.rounded_rectangle([px, py, px + pw, py + ph], radius=ph // 2,
                           fill=pal["pill_bg"] if not is_dark else "#2B1E45")
    draw.text((px + 28, py + 12), pill_text, fill=accent, font=f_badge)

    # Main rounded card
    cx0, cy0, cx1, cy1 = 80, 320, w - 80, 1180
    draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=48, fill=card,
                           outline="#2E2448" if is_dark else "#E6E0D8", width=3)

    # Headline
    y = cy0 + 110
    for line in wrap_lines(draw, beat.get("headline", ""), f_head, cx1 - cx0 - 120):
        lw = draw.textbbox((0, 0), line, font=f_head)[2]
        draw.text(((w - lw) // 2, y), line, fill=fg, font=f_head)
        y += 96

    # Italic serif accent word
    acc = beat.get("accent", "")
    if acc:
        aw = draw.textbbox((0, 0), acc, font=f_accent)[2]
        draw.text(((w - aw) // 2, y + 18), acc, fill=accent, font=f_accent)
        y += 120

    # Optional monospace snippet
    code = (beat.get("code") or "").strip()
    if code:
        draw.rounded_rectangle([cx0 + 60, y + 40, cx1 - 60, y + 170], radius=20,
                               fill="#0B0812" if is_dark else "#18181B")
        draw.text((cx0 + 96, y + 84), code[:38], fill="#F8FAFC", font=f_mono)

    # Centered caption pill (1-3 word style)
    if caption:
        cb = draw.textbbox((0, 0), caption, font=f_cap)
        cw = min(cb[2] + 64, w - 120)
        ch = cb[3] + 36
        cx, cy = (w - cw) // 2, 1360
        draw.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=28,
                               fill="#FFFFFF" if is_dark else "#18181B")
        tw = draw.textbbox((0, 0), caption, font=f_cap)[2]
        draw.text(((w - tw) // 2, cy + 16), caption,
                  fill="#18181B" if is_dark else "#FFFFFF", font=f_cap)

    img.save(out_png)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", required=True)
    parser.add_argument("--style", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    style = json.loads(Path(args.style).read_text(encoding="utf-8"))
    beats = script.get("beats", [])
    badge = script.get("badge", "AI & DEV")
    fps = style["format"]["fps"]

    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        seg_files = []
        for i, beat in enumerate(beats):
            voice_txt = beat.get("voice") or beat.get("headline", "")
            mp3 = tdir / f"b{i}.mp3"
            asyncio.run(synth_voice(voice_txt, mp3))
            dur = audio_duration(mp3)

            words = voice_txt.split()
            chunks = [" ".join(words[j:j + 3]) for j in range(0, len(words), 3)] or [""]
            chunk_dur = dur / len(chunks)
            concat_imgs = tdir / f"b{i}_imgs.txt"
            lines = []
            for k, ch in enumerate(chunks):
                png = tdir / f"b{i}_c{k}.png"
                draw_beat_frame(beat, badge, ch, style, png)
                lines.append(f"file '{png}'\nduration {chunk_dur:.3f}")
            lines.append(f"file '{tdir / f'b{i}_c{len(chunks)-1}.png'}'")
            concat_imgs.write_text("\n".join(lines), encoding="utf-8")

            seg = tdir / f"seg_{i}.mp4"
            subprocess.run([
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", str(concat_imgs),
                "-i", str(mp3),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-c:a", "aac", "-b:a", "192k", "-shortest",
                str(seg),
            ], check=True)
            seg_files.append(seg)

        concat_all = tdir / "all.txt"
        concat_all.write_text("\n".join(f"file '{s}'" for s in seg_files), encoding="utf-8")
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_all),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:a", "aac", "-b:a", "192k",
            str(args.out),
        ], check=True)
        print(f"Rendered: {args.out}")


if __name__ == "__main__":
    main()

"""Stage `assemble`: frames -> scene clips -> graded, captioned, scored final MP4 (1080x1920, 30 fps, H.264/AAC)."""
from __future__ import annotations
import json, shutil
from pathlib import Path
from ..core import work_dir, config, log, run

GRADE = "eq=contrast=1.07:saturation=1.14:gamma=0.98,vignette=PI/5.5,format=yuv420p"


def build(ep_id: str, quality: str = "production") -> Path:
    cfg = config()
    wd = work_dir(ep_id)
    tl = json.loads((wd / "timeline.json").read_text())
    q = cfg["render"][quality]
    W, H, FPS = cfg["video"]["width"], cfg["video"]["height"], cfg["video"]["fps"]
    clips = wd / "clips"
    clips.mkdir(exist_ok=True)
    listing = []
    for sc in tl["scenes"]:
        n = int(round(sc["duration"] * q["anim_fps"]))
        have = sorted((wd / "frames").glob(f"{sc['id']}_*.png"))
        if len(have) < n:
            raise RuntimeError(f"{sc['id']}: {len(have)}/{n} frames rendered - refusing to assemble an incomplete video")
        out = clips / f"{sc['id']}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(q["anim_fps"]), "-i", str(wd / "frames" / f"{sc['id']}_%05d.png"),
             "-frames:v", str(int(round(sc["duration"] * FPS))), "-vf", f"scale={W}:{H}:flags=lanczos,fps={FPS}", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(out)])
        listing.append(f"file '{out}'")
    (wd / "clips.txt").write_text("\n".join(listing))
    video_raw = wd / "video_raw.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(wd / "clips.txt"), "-c", "copy", str(video_raw)])
    final = wd / "final.mp4"
    ass = str(wd / "subtitles.ass").replace(":", r"\:")
    vf = f"{GRADE.replace(',format=yuv420p', '')},subtitles={ass},format=yuv420p"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_raw), "-i", str(wd / "audio.wav"), "-vf", vf, "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-crf", "18" if quality == "production" else "23", "-preset", "medium" if quality == "production" else "veryfast",
         "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", "-shortest", str(final)])
    # cover image from the title-card moment
    last = tl["scenes"][-1]
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{last['start'] + 5.8:.2f}", "-i", str(final), "-frames:v", "1", "-q:v", "2", str(wd / "cover.jpg")])
    log(ep_id, "assemble", f"final.mp4 built from {quality} frames")
    return final

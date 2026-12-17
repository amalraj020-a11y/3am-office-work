"""Stage `qa`: hard gates. publish() refuses to run unless every gate passes."""
from __future__ import annotations
import json
from pathlib import Path
from ..core import work_dir, config, probe, log, run


def check(ep_id: str, strict: bool = True) -> dict:
    cfg, wd = config()["video"], work_dir(ep_id)
    final = wd / "final.mp4"
    res, gates = {}, {}
    gates["mp4_exists"] = final.is_file() and final.stat().st_size > 50_000
    if gates["mp4_exists"]:
        p = probe(final)
        v = next(s for s in p["streams"] if s["codec_type"] == "video")
        a = [s for s in p["streams"] if s["codec_type"] == "audio"]
        dur = float(p["format"]["duration"])
        gates["resolution_matches_config"] = (v["width"], v["height"]) == (cfg["width"], cfg["height"])
        gates["aspect_9_16"] = abs(v["width"] / v["height"] - 9 / 16) < 0.002
        gates["h264"] = v["codec_name"] == "h264"
        gates["audio_present"] = bool(a)
        gates["duration_ok"] = cfg["min_seconds"] <= dur <= cfg["max_seconds"]
        # audio must not be silent
        vol = run(["ffmpeg", "-i", str(final), "-af", "volumedetect", "-vn", "-f", "null", "-"]).stderr
        mean = [float(l.split("mean_volume:")[1].split()[0]) for l in vol.splitlines() if "mean_volume" in l]
        gates["audio_not_silent"] = bool(mean) and mean[0] > -50
        res.update(duration=round(dur, 2), size_mb=round(final.stat().st_size / 1e6, 2), mean_volume_db=mean[0] if mean else None)
    gates["subtitles_exist"] = (wd / "subtitles.ass").is_file() and "Dialogue:" in (wd / "subtitles.ass").read_text()
    tl = json.loads((wd / "timeline.json").read_text()) if (wd / "timeline.json").exists() else {}
    gates["real_voice_not_placeholder"] = bool(tl) and "placeholder" not in tl.get("voice_providers", ["placeholder"])
    lic = json.loads((wd / "audio-licence-log.json").read_text()) if (wd / "audio-licence-log.json").exists() else {"items": []}
    gates["all_audio_cleared"] = bool(lic["items"]) and all(i["cleared"] for i in lic["items"])
    gates["render_is_production_quality"] = (wd / "RENDER_QUALITY").read_text().strip() == "production" if (wd / "RENDER_QUALITY").exists() else False
    gates["cover_exists"] = (wd / "cover.jpg").is_file()
    res.update(gates=gates, publishable=all(gates.values()), failed=[k for k, v in gates.items() if not v])
    (wd / "quality-report.json").write_text(json.dumps(res, indent=2))
    log(ep_id, "qa", f"publishable={res['publishable']} failed={res['failed']}")
    return res

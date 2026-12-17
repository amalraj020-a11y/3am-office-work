"""Render one scene (or a frame range of it) to PNG frames with Blender Cycles on CPU.
Usage: python -m studio.anim.render_scene --timeline T.json --scene s01 --quality preview --out DIR [--start N --end M]"""
from __future__ import annotations
import argparse, json, math, sys
from pathlib import Path
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from studio.anim import sets  # noqa: E402
from studio.core import config  # noqa: E402


def cam_eval(keys, t):
    if t <= keys[0][0]:
        return keys[0][1], keys[0][2]
    for a, b in zip(keys, keys[1:]):
        if a[0] <= t <= b[0]:
            k = sets.ss((t - a[0]) / max(1e-6, b[0] - a[0]))
            return sets.vlerp(a[1], b[1], k), sets.vlerp(a[2], b[2], k)
    return keys[-1][1], keys[-1][2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--scene", required=True)
    ap.add_argument("--quality", default="preview")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=-1)
    ap.add_argument("--still", type=float, default=None, help="render a single frame at this scene time")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else None)
    q = config()["render"][a.quality]
    tl = json.loads(Path(a.timeline).read_text())
    sd = next(s for s in tl["scenes"] if s["id"] == a.scene)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = q["samples"]
    sc.cycles.use_denoising = q["denoise"]
    sc.cycles.max_bounces = 4
    sc.cycles.use_adaptive_sampling = True
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = q["width"], q["height"], 100
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Punchy"
    except Exception:  # noqa: BLE001
        pass
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens, cam_d.sensor_fit, cam_d.sensor_width = 32, "VERTICAL", 36
    cam_d.sensor_height = 36 * 16 / 9 * 0.62
    cam = bpy.data.objects.new("cam", cam_d)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam

    c = sets.Ctx(sd, q["anim_fps"])
    if sd["set"] == "desk":
        sets.setup_desk(c, night=(sd["id"] != "s08"))
        anim = sets.DESK[sd["id"]]
    else:
        setup, anim = sets.SCENES[sd["set"]]
        setup(c)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    n = int(round(sd["duration"] * q["anim_fps"]))
    if a.still is not None:
        frames = [int(a.still * q["anim_fps"])]
    else:
        frames = range(a.start, n if a.end < 0 else min(n, a.end))
    for f in frames:
        t = f / q["anim_fps"]
        keys = anim(c, t)
        cam_d.lens = c.lens
        pos, tgt = cam_eval(keys, t)
        cam.location = pos
        cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = str(out / f"{a.scene}_{f:05d}.png")
        bpy.ops.render.render(write_still=True)
    print(json.dumps({"scene": a.scene, "frames": len(list(frames)), "fps": q["anim_fps"]}))


if __name__ == "__main__":
    main()

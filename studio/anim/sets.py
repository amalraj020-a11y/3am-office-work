"""Sets, props and per-scene choreography for Episode 01 (Blender / bpy)."""
from __future__ import annotations
import math
import bpy
from mathutils import Vector
from .rig import Dev, Bot, mat, prim, pivot, WHITE, BLUE, CYAN, SKIN


def ss(x):  # smoothstep 0..1
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def lerp(a, b, k):
    return a + (b - a) * k


def vlerp(a, b, k):
    return tuple(lerp(a[i], b[i], k) for i in range(3))


class Ctx:
    def __init__(self, scene_def, fps):
        self.sd, self.fps, self.o = scene_def, fps, {}
        self.dur = scene_def["duration"]
        self.lights = {}
        self.lens = 28

    def mouth_value(self, who, t):
        for ln in self.sd["lines"]:
            if ln["who"] == who and ln["start"] <= t <= ln["end"]:
                i = int((t - ln["start"]) * 30)
                return ln["env"][min(i, len(ln["env"]) - 1)]
        return 0.0

    def talking(self, who, t):
        return self.mouth_value(who, t) > 0.05


def world(color, strength=1.0):
    w = bpy.data.worlds.new("W") if not bpy.context.scene.world else bpy.context.scene.world
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*color, 1)
    bg.inputs[1].default_value = strength


def light(name, kind, loc, color, energy, size=2.0, rot=None, target=None):
    d = bpy.data.lights.new(name, kind)
    d.color = color
    d.energy = energy
    if kind == "AREA":
        d.size = size
    if kind == "POINT":
        d.shadow_soft_size = 0.3
    o = bpy.data.objects.new(name, d)
    bpy.context.collection.objects.link(o)
    o.location = loc
    if rot:
        o.rotation_euler = rot
    if target is not None:
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def text3d(body, loc, size=0.5, material=None, extrude=0.02, align="CENTER"):
    bpy.ops.object.text_add()
    o = bpy.context.object
    o.data.body = body
    o.data.size = size
    o.data.extrude = extrude
    o.data.align_x = align
    o.rotation_euler = (math.pi / 2, 0, 0)
    o.location = loc
    if material:
        o.data.materials.append(material)
    return o


def emissive(name, color, strength=5.0):
    return mat(name, color, 0.4, emit=color, strength=strength)


def room_shell(wall=(0.78, 0.62, 0.52), floor=(0.35, 0.22, 0.14), w=7.0):
    wm, fm = mat("wall", wall, 0.9), mat("floor", floor, 0.6)
    prim("plane", "floor", (0, 0, 0), (w, w, 1), fm)
    prim("plane", "backwall", (0, 3.2, 2.2), (w, 2.2, 1), wm, rot=(math.pi / 2, 0, 0))
    prim("plane", "leftwall", (-3.4, 0, 2.2), (w, 2.2, 1), wm, rot=(math.pi / 2, 0, math.pi / 2))


def window(loc, lit=True):
    frame = mat("frame", (0.9, 0.9, 0.88), 0.5)
    pane = emissive("pane", (1.0, 0.92, 0.7), 12.0) if lit else emissive("pane_n", (0.1, 0.15, 0.4), 2.0)
    prim("cube", "win_frame", (loc[0], loc[1] + 0.02, loc[2]), (0.95, 0.04, 1.25), frame)
    prim("cube", "win_pane", (loc[0], loc[1] - 0.01, loc[2]), (0.85, 0.02, 1.15), pane)
    prim("cube", "win_bar_v", (loc[0], loc[1] - 0.03, loc[2]), (0.025, 0.02, 1.15), frame)
    prim("cube", "win_bar_h", (loc[0], loc[1] - 0.03, loc[2]), (0.85, 0.02, 0.025), frame)


# ---------------------------------------------------------------- SCENE 1: bedroom
def setup_bedroom(c):
    world((0.9, 0.75, 0.6), 0.5)
    room_shell()
    window((0.0, 3.17, 2.4))
    light("sun", "SUN", (0, -2, 6), (1.0, 0.82, 0.55), 5.0, rot=(math.radians(55), 0, math.radians(200)))
    light("bounce", "AREA", (0, 0, 3.4), (1.0, 0.9, 0.8), 160, size=4)
    light("key", "AREA", (-1.5, -3.2, 2.8), (1.0, 0.85, 0.7), 140, size=2.5, target=(0, 0, 0.7))
    sheet, blanket, wood = mat("sheet", (0.92, 0.92, 0.95), 0.9), mat("blanket", (0.1, 0.45, 0.55), 0.9), mat("wood", (0.4, 0.25, 0.14), 0.5)
    prim("cube", "bedbase", (0, 0.7, 0.3), (1.0, 1.35, 0.3), wood)
    prim("cube", "mattress", (0, 0.7, 0.68), (0.95, 1.3, 0.14), sheet)
    prim("cube", "pillow", (0, 1.65, 0.88), (0.5, 0.28, 0.1), sheet)
    prim("cube", "headboard", (0, 2.05, 1.0), (1.05, 0.06, 0.55), wood)
    c.o["blanket"] = prim("cube", "blanket", (0, -0.3, 0.97), (0.93, 0.3, 0.13), blanket)
    prim("cube", "nightstand", (1.65, 1.5, 0.35), (0.35, 0.35, 0.35), wood)
    c.o["phone"] = prim("cube", "phone", (1.65, 1.45, 0.76), (0.12, 0.2, 0.02), emissive("phone", (0.3, 0.9, 1.0), 6))
    for i, col in enumerate([(1, 0.3, 0.4), (0.4, 0.8, 1), (1, 0.8, 0.2)]):
        prim("cube", f"poster{i}", (-3.38, 0.6 + 1.2 * i, 2.4), (0.02, 0.4, 0.55), emissive(f"poster{i}", col, 0.8))
    c.o["notes"] = [prim("sphere", f"note{i}", (1.65, 1.45, 1.0), (0.05, 0.05, 0.05), emissive("note", (1, 0.85, 0.3), 7)) for i in range(5)]
    c.o["dust"] = [prim("sphere", f"dust{i}", (0.4 * i - 0.8, 1.8 - 0.3 * i, 1.5 + 0.2 * (i % 3)), (0.018,) * 3, emissive("dust", (1, 0.95, 0.8), 6)) for i in range(10)]
    c.o["dev"] = Dev()


def anim_bedroom(c, t):
    d = c.o["dev"]
    wake = ss((t - 3.7) / 1.0)                    # sits/stands up at ~3.7-4.7 s
    hop = ss((t - 4.9) / 0.7)
    d.pose_lying(t) if wake < 1 else d.pose_stand(t, 0)
    if wake < 1:
        d.root.rotation_euler = (lerp(math.radians(-90), 0, wake), 0, 0)
        d.root.location = (lerp(0, -1.6, hop), lerp(-0.2, 0.2, wake), lerp(lerp(1.02, 0.84, wake), 0.0, hop) + (0.2 * math.sin(wake * math.pi)))
        d.hips.location = (0, 0, 0.88)
        if wake > 0:
            d.arms[0].rotation_euler = (math.radians(-170) * math.sin(wake * 1.6), 0, 0.3)
            d.arms[1].rotation_euler = (math.radians(-170) * math.sin(wake * 1.6), 0, -0.3)
    else:
        d.root.rotation_euler = (0, 0, 0)
        d.root.location = (-1.6, lerp(0.2, -0.5, hop), 0.0)
        d.pose_stand(t, c.mouth_value("dev", t))
        s = ss((t - 5.4) / 0.5)
        d.arms[0].rotation_euler = (math.radians(-165) * s, 0, 0.2)
        d.arms[1].rotation_euler = (math.radians(-165) * s, 0, -0.2)
    d.set_mouth(c.mouth_value("dev", t))
    d.blink(1.0 if t < 3.2 else 0.0 if t > 3.7 else 0.5)
    ring = (t % 0.28) < 0.14 and t < 4.1
    c.o["phone"].location = (1.65 + (0.012 if ring else -0.012), 1.45, 0.76)
    for i, n in enumerate(c.o["notes"]):
        k = ((t * 0.9 + i * 0.2) % 1.0) if t < 4.2 else 1.0
        n.location = (1.65 + 0.35 * math.sin(k * 6 + i), 1.45 + 0.1 * i - 0.3, 0.9 + 1.6 * k)
        n.scale = [0.05 * (1 - k) * (1 if t < 4.2 else 0)] * 3
    for i, p in enumerate(c.o["dust"]):
        p.location.z += 0.0005 * math.sin(t + i)
    c.lights_sun = t
    # camera: slow reveal across window to the bed, then pull to follow wake-up
    return [(0, (-2.9, -2.2, 2.6), (0.0, 2.4, 2.0)), (3.0, (-1.8, -3.2, 1.9), (0.0, 1.2, 0.9)),
            (4.4, (-0.8, -3.6, 1.5), (0.0, 0.9, 0.9)), (c.dur, (-0.6, -4.4, 1.6), (-1.0, 0.0, 1.2))]


# ---------------------------------------------------------------- SCENE 2: bathroom
def setup_bathroom(c):
    world((0.7, 0.8, 0.85), 0.7)
    room_shell((0.72, 0.85, 0.88), (0.8, 0.82, 0.85), 8)
    light("key", "AREA", (1.2, -3.2, 3.0), (1.0, 0.97, 0.9), 220, size=3, target=(0, 0, 1.2))
    light("fill", "AREA", (-3, -1, 2.2), (0.7, 0.85, 1.0), 90, size=3, target=(0, 0, 1.2))
    tile, glass = mat("counter", (0.9, 0.9, 0.92), 0.2), mat("mirror", (0.85, 0.9, 0.95), 0.02, 0.9)
    prim("cube", "counter", (0, 2.5, 0.5), (1.5, 0.35, 0.5), tile)
    prim("cube", "basin", (0, 2.45, 1.02), (0.45, 0.28, 0.04), mat("basin", (0.7, 0.8, 0.9), 0.2))
    prim("cyl", "tap", (0, 2.7, 1.25), (0.025, 0.025, 0.18), mat("chrome", (0.9, 0.9, 0.9), 0.1, 1.0))
    prim("cube", "mirror", (0, 3.1, 2.4), (1.0, 0.03, 0.85), glass)
    prim("cube", "mirrorframe", (0, 3.12, 2.4), (1.08, 0.02, 0.93), mat("mframe", (0.2, 0.2, 0.22), 0.4))
    c.o["brush"] = prim("cyl", "toothbrush", (0, 0, 0), (0.014, 0.014, 0.13), mat("brush", (0.2, 0.7, 1.0), 0.4))
    c.o["foam"] = prim("sphere", "foam", (0, 0, 0), (0.001,) * 3, mat("foam", (1, 1, 1), 0.3))
    c.o["bubbles"] = [prim("sphere", f"bub{i}", (0, 0, 0), (0.001,) * 3, mat("bub", (0.85, 0.95, 1), 0.05)) for i in range(6)]
    c.o["dev"] = Dev()


def anim_bathroom(c, t):
    d = c.o["dev"]
    walk = ss(t / 1.5)
    x = lerp(-2.4, 0.0, walk)
    d.root.rotation_euler = (0, 0, 0)
    d.root.location = (x, 1.75, 0)
    d.pose_stand(t, 0)
    sw = math.sin(t * 9) * (1 - walk) * 0.7
    d.legs[0].rotation_euler = (sw, 0, 0)
    d.legs[1].rotation_euler = (-sw, 0, 0)
    d.hips.location = (0, 0, 0.88 + 0.03 * abs(math.sin(t * 9)) * (1 - walk))
    d.root.rotation_euler = (0, 0, lerp(math.radians(-70), 0, walk) * 0)
    brushing = walk > 0.95 and t < 3.6
    k = ss((t - 1.5) / 2.0) if t < 3.6 else 0.0
    if brushing:
        s = math.sin(t * 16) * 0.14
        d.arms[1].rotation_euler = (math.radians(-95) + s, math.radians(10), math.radians(-25))
        # glued to hand
        c.o["brush"].parent = d.arms[1]
        c.o["brush"].location = (0.0, -0.06, -0.55)
        c.o["brush"].rotation_euler = (math.radians(-80), 0, 0)
    else:
        c.o["brush"].parent = d.arms[1]
        c.o["brush"].location = (0, -0.06, -0.55)
        c.o["brush"].rotation_euler = (math.radians(-80), 0, 0)
    fs = 0.001 + 0.2 * k
    c.o["foam"].parent = d.head
    c.o["foam"].location = (0, -0.26, 0.14)
    c.o["foam"].scale = (fs * 1.2, fs * 0.8, fs) if t < 3.6 else (0.001,) * 3
    pop = ss((t - 3.6) / 0.25) * (1 - ss((t - 4.4) / 0.3))
    for i, b in enumerate(c.o["bubbles"]):
        b.location = (x + 0.3 * math.sin(i * 2.1) * pop, 1.2 - 0.3 * pop, 1.9 + 0.35 * i * pop + 0.2 * pop)
        b.scale = [0.06 * pop] * 3
    d.set_mouth(c.mouth_value("dev", t))
    d.blink(blink_for(t))
    lookx = ss((t - 3.7) / 0.4)
    d.head.rotation_euler = (0.04, 0, math.radians(-25) * (1 - lookx) * (1 if walk > 0.9 else 0))
    return [(0, (-1.0, -3.6, 1.7), (-0.8, 1.8, 1.3)), (2.0, (0.9, -2.6, 1.7), (0.0, 1.9, 1.5)), (c.dur, (0.35, -1.5, 1.8), (0.0, 1.9, 1.6))]


def blink_for(t):
    from .rig import blink_amount
    return blink_amount(t)


# ---------------------------------------------------------------- SCENES 3/4/8: desk
def setup_desk(c, night=True):
    world((0.03, 0.05, 0.12) if night else (0.5, 0.6, 0.8), 0.4 if night else 0.8)
    room_shell((0.18, 0.2, 0.32) if night else (0.7, 0.72, 0.8), (0.12, 0.1, 0.1), 8)
    wood = mat("deskwood", (0.35, 0.22, 0.13), 0.4)
    prim("cube", "desk", (0, 0.9, 0.75), (1.5, 0.6, 0.04), wood)
    for s in (-1, 1):
        prim("cube", f"deskleg{s}", (1.4 * s, 0.9, 0.38), (0.05, 0.55, 0.38), wood)
    prim("cube", "lapbase", (0, 0.85, 0.81), (0.42, 0.28, 0.015), mat("lap", (0.6, 0.62, 0.68), 0.3, 0.8))
    scr = emissive("screen", (0.2, 0.7, 1.0), 3.0)
    c.o["screen"] = prim("cube", "lapscreen", (0, 0.62, 1.04), (0.42, 0.012, 0.27), scr, rot=(math.radians(-8), 0, 0))
    prim("cube", "lapback", (0, 0.6, 1.04), (0.43, 0.012, 0.28), mat("lapcase", (0.55, 0.57, 0.62), 0.3, 0.8), rot=(math.radians(-8), 0, 0))
    for i in range(6):
        prim("cube", f"code{i}", (-0.22 + 0.1 * (i % 3), 0.635, 1.15 - 0.05 * i), (0.1 + 0.06 * ((i * 7) % 4), 0.004, 0.012), emissive(f"code{i}", ((0.9, 0.5, 0.2), (0.4, 0.9, 0.5), (0.8, 0.5, 1.0))[i % 3], 7), rot=(math.radians(-8), 0, 0))
    prim("cyl", "chair_seat", (0, 1.65, 0.45), (0.35, 0.35, 0.05), mat("chair", (0.1, 0.1, 0.12), 0.6))
    prim("cube", "chair_back", (0, 2.0, 0.95), (0.33, 0.04, 0.4), mat("chair", (0.1, 0.1, 0.12), 0.6))
    window((2.4, 3.17, 2.4), lit=not night)
    light("laptop_glow", "POINT", (0, 0.95, 1.25), (0.3, 0.7, 1.0), 120 if night else 40)
    light("key", "AREA", (-2.6, -2.5, 2.6), (0.55, 0.65, 1.0) if night else (1, 0.95, 0.9), 220, size=3, target=(0, 1.5, 1.3))
    light("rim", "AREA", (2.4, 3.0, 2.4), (1.0, 0.5, 0.3), 160, size=2, target=(0, 1.5, 1.3))
    c.lens = 23
    light("warm_fill", "AREA", (2.2, -2.6, 1.8), (1.0, 0.72, 0.5), 110, size=2.5, target=(0.5, 1.4, 1.3))
    c.o["dev"] = Dev()
    c.o["syms"] = [text3d(s, (0, 1.4, 2.0), 0.28, emissive(f"sym{i}", (0.5, 0.85, 1.0), 6)) for i, s in enumerate(["{ }", "</>", "?", "DB", "API"])]
    bot = Bot()
    c.o["bot"] = bot
    c.o["flash"] = prim("sphere", "flash", (0.9, 0.9, 1.15), (0.001,) * 3, emissive("flash", (0.7, 0.9, 1.0), 14))
    c.o["ring"] = prim("torus", "arrive_ring", (0.9, 0.9, 1.2), (0.001,) * 3, emissive("ring", (0.5, 0.8, 1.0), 10), minor=0.05, rot=(math.pi / 2, 0, 0))


def seat_dev(c, t, talk, typing):
    d = c.o["dev"]
    d.root.location = (0, 1.65, 0.0)
    d.root.rotation_euler = (0, 0, math.radians(0))
    d.pose_sit(t, talk, typing)
    d.hips.location = (0, 0, 0.58)
    d.set_mouth(talk)
    d.blink(blink_for(t))


def anim_desk3(c, t):
    seat_dev(c, t, c.mouth_value("dev", t), typing=t < 2.0)
    for i, s in enumerate(c.o["syms"]):
        k = ss((t - 2.0 - 0.25 * i) / 0.8)
        a = t * 0.9 + i * 1.26
        s.location = (0.8 * math.sin(a), 1.65 + 0.5 * math.cos(a), 2.2 + 0.2 * math.sin(a * 2))
        s.scale = [max(0.001, k)] * 3
    c.o["bot"].root.location = (50, 50, 0)
    for k in ("flash", "ring"):
        c.o[k].scale = (0.001,) * 3
    z = ss(t / c.dur)
    return [(0, (-2.8, -1.8, 1.7), (0.0, 1.4, 1.2)), (c.dur, (-0.7, 0.4, 1.55), (0.0, 1.65, 1.5))]


def anim_desk4(c, t):
    seat_dev(c, t, c.mouth_value("dev", t), typing=False)
    bot = c.o["bot"]
    appear = ss((t - 0.5) / 0.6)
    bot.root.location = (1.15, 0.95, 0.35)
    bot.root.scale = [max(0.001, appear * (1 + 0.15 * math.sin(appear * 3.14)))] * 3
    bot.root.rotation_euler = (0, 0, math.radians(18))
    bot.pose_float(t, c.mouth_value("bot", t), excite=0.4 * ss(t - 8.5))
    bot.set_mouth(c.mouth_value("bot", t))
    bot.blink(blink_for(t, ) if False else 0)
    f = ss((t - 0.4) / 0.25) * (1 - ss((t - 0.65) / 0.35))
    c.o["flash"].location = (1.15, 0.95, 1.2)
    c.o["flash"].scale = [1.1 * f + 0.001] * 3
    c.o["ring"].location = (1.15, 0.95, 1.2)
    c.o["ring"].scale = [0.2 + 1.6 * ss((t - 0.4) / 0.9)] * 3 if t < 1.4 else (0.001,) * 3
    for s in c.o["syms"]:
        s.scale = [0.001] * 3
    d = c.o["dev"]
    d.head.rotation_euler = (0.05, 0, math.radians(-28) * ss((t - 0.7) / 0.4))
    cam = [(0, (-0.6, -0.9, 1.7), (0.3, 1.5, 1.3)), (4.5, (0.9, -1.2, 1.6), (0.7, 1.3, 1.3)), (c.dur, (-0.2, -1.4, 1.55), (0.7, 1.3, 1.3))]
    return cam


def anim_desk8(c, t):
    c.o["bot"].root.scale = [1.0] * 3
    d = c.o["dev"]
    up = ss((t - 0.6) / 0.5)
    d.root.rotation_euler = (0, 0, 0)
    d.root.location = (-0.2, lerp(1.65, 0.1, up), 0.0)
    d.pose_stand(t, c.mouth_value("dev", t))
    cheer = ss((t - 1.1) / 0.4)
    for i, a in enumerate(d.arms):
        a.rotation_euler = (math.radians(-160) * cheer * (0.75 + 0.25 * math.sin(t * 10 + i)), 0, (0.25 if i else -0.25))
    d.hips.location = (0, 0, 0.88 + 0.12 * abs(math.sin(t * 6)) * cheer)
    d.set_mouth(c.mouth_value("dev", t))
    d.blink(blink_for(t))
    bot = c.o["bot"]
    bot.root.location = (1.05, 0.0, 0.2)
    bot.root.rotation_euler = (0, 0, math.radians(25))
    bot.pose_float(t, c.mouth_value("bot", t), excite=0.8)
    bot.set_mouth(c.mouth_value("bot", t))
    for k in ("flash", "ring"):
        c.o[k].scale = (0.001,) * 3
    for i, s in enumerate(c.o["syms"]):
        k = ss((t - 2.0 - 0.15 * i) / 0.5)
        a = t * 1.2 + i * 1.26
        s.location = (0.9 * math.sin(a) + 0.2, 0.6 + 0.4 * math.cos(a), 2.6 + 0.2 * math.sin(a * 2))
        s.scale = [max(0.001, 0.8 * k)] * 3
    return [(0, (-0.5, -3.4, 1.4), (0.5, 0.4, 1.2)), (5.0, (0.1, -4.2, 1.7), (0.5, 0.4, 1.5)), (c.dur, (0.3, -5.2, 1.9), (0.5, 0.4, 1.7))]


# ---------------------------------------------------------------- SCENE 5: portal
def setup_portal(c):
    world((0.01, 0.01, 0.04), 0.3)
    mat_floor = mat("pfloor", (0.03, 0.03, 0.06), 0.15, 0.4)
    prim("plane", "floor", (0, 0, 0), (9, 9, 1), mat_floor)
    c.o["rings"] = []
    for i, col in enumerate([(0.3, 0.7, 1.0), (0.6, 0.3, 1.0), (0.2, 1.0, 0.9), (1.0, 0.5, 0.9)]):
        c.o["rings"].append(prim("torus", f"pring{i}", (0, 2.2, 1.4), (0.001,) * 3, emissive(f"pr{i}", col, 3.5), minor=0.07 + 0.01 * i, rot=(math.pi / 2, 0, 0)))
    c.o["core"] = prim("sphere", "portal_core", (0, 2.1, 1.4), (0.001,) * 3, emissive("pcore", (0.9, 0.95, 1.0), 5))
    c.o["sparks"] = [prim("sphere", f"spark{i}", (0, 2.2, 1.4), (0.025,) * 3, emissive("spark", (0.7, 0.9, 1.0), 5)) for i in range(18)]
    light("pl", "POINT", (0, 1.5, 1.4), (0.5, 0.7, 1.0), 150)
    light("key", "AREA", (-2, -3, 3), (0.6, 0.7, 1.0), 150, size=3, target=(0, 0.5, 1.0))
    c.o["dev"], c.o["bot"] = Dev(), Bot()
    c.lens = 22
    c.o["flash"] = prim("sphere", "flashp", (0, -1.0, 1.4), (0.001,) * 3, emissive("fp", (1, 1, 1), 8))


def anim_portal(c, t):
    d, b = c.o["dev"], c.o["bot"]
    open_k = ss((t - 1.8) / 1.2)
    for i, r in enumerate(c.o["rings"]):
        r.scale = [max(0.001, (0.5 + 0.35 * i) * open_k * (1 + 0.04 * math.sin(t * 6 + i)))] * 3
        r.rotation_euler = (math.pi / 2, t * (1.5 + i) * (1 if i % 2 else -1), 0)
    c.o["core"].scale = [0.35 * open_k * (1 + 0.1 * math.sin(t * 9))] * 3
    for i, s in enumerate(c.o["sparks"]):
        a = t * (2 + i * 0.1) + i
        s.location = (1.2 * open_k * math.cos(a), 2.2 - 0.3 * open_k, 1.4 + 1.2 * open_k * math.sin(a))
    suck = ss((t - 4.2) / 1.2)
    target = Vector((0, 2.1, 1.4))
    d.root.location = vlerp((-0.8, -0.3, 0.0), (0, 2.0, 1.0), suck)
    d.root.scale = [max(0.001, 1 - 0.99 * suck)] * 3
    d.root.rotation_euler = (0, 0, lerp(0, 7, suck))
    b.root.location = vlerp((0.8, -0.3, 0.2), (0, 2.0, 1.2), suck)
    b.root.scale = [max(0.001, 1 - 0.99 * suck)] * 3
    b.root.rotation_euler = (0, 0, lerp(0, -7, suck))
    d.pose_stand(t, c.mouth_value("dev", t))
    wow = ss((t - 3.2) / 0.3)
    for a in d.arms:
        a.rotation_euler = (math.radians(-60) * wow, 0, 0.5 * wow)
    b.pose_float(t, c.mouth_value("bot", t), excite=1.0 if t > 0.3 else 0.2)
    b.charge_core(ss(t / 2.0) * (1 - suck))
    d.set_mouth(c.mouth_value("dev", t))
    b.set_mouth(c.mouth_value("bot", t))
    d.blink(0)
    f = ss((t - 5.0) / 0.4)
    c.o["flash"].location = (0, 1.6, 1.4)
    c.o["flash"].scale = [6 * f + 0.001] * 3
    return [(0, (-2.2, -4.0, 1.6), (0, 0.8, 1.2)), (2.5, (-0.6, -3.2, 1.5), (0, 1.5, 1.4)), (c.dur, (0, -0.2, 1.4), (0, 2.2, 1.4))]


# ---------------------------------------------------------------- SCENE 6: history
ERA_X = 9.0
ERA_THEME = [  # sky colour, key colour
    ((0.12, 0.09, 0.05), (1.0, 0.75, 0.45)), ((0.1, 0.12, 0.1), (0.7, 1.0, 0.7)), ((0.08, 0.1, 0.16), (0.7, 0.8, 1.0)),
    ((0.04, 0.08, 0.18), (0.5, 0.8, 1.0)), ((0.1, 0.06, 0.16), (1.0, 0.7, 0.9)), ((0.06, 0.1, 0.14), (0.6, 0.95, 0.9)),
    ((0.05, 0.1, 0.12), (0.4, 1.0, 0.85)), ((0.08, 0.08, 0.18), (0.8, 0.7, 1.0)), ((0.12, 0.07, 0.12), (1.0, 0.6, 0.8)), ((0.03, 0.05, 0.14), (0.4, 0.7, 1.0))]


def era_props(i, x, c):
    grey, glow = mat("grey", (0.45, 0.47, 0.5), 0.5, 0.6), emissive(f"eg{i}", ERA_THEME[i][1], 5)
    dark = mat("dk", (0.08, 0.08, 0.1), 0.4)
    icon = c.sd["lines"][i]["icon"]
    prim("plane", f"efloor{i}", (x, 1.5, 0), (4.5, 4.5, 1), mat("efloor", (0.04, 0.045, 0.06), 0.15, 0.5))
    if icon == "card":
        lab = c.sd["lines"][i]["label"]
        prim("cube", f"card{i}", (x, 2.7, 1.5), (1.6, 0.08, 1.0), mat(f"cardm{i}", ERA_THEME[i][1], 0.3, emit=ERA_THEME[i][1], strength=1.2))
        for k, part in enumerate(lab.replace(" - ", "\n").split("\n")[:2]):
            text3d(part, (x, 2.58, 1.75 - 0.5 * k), 0.32 if k == 0 else 0.26, mat("dkc", (0.02, 0.02, 0.03), 0.4))
        prim("torus", f"cardring{i}", (x, 2.7, 1.5), (1.9, 1.9, 1.0), glow, minor=0.015, rot=(math.pi / 2, 0, 0))
    elif icon == "eniac":
        for k in range(5):
            prim("cube", f"cab{k}", (x - 2 + k * 1.0, 3.0, 1.1), (0.45, 0.35, 1.1), grey)
            for j in range(5):
                prim("sphere", f"led{k}{j}", (x - 2 + k * 1.0, 2.64, 0.4 + j * 0.4), (0.04,) * 3, emissive(f"led{(k+j)%2}", ((1, .4, .1), (1, .9, .3))[(k + j) % 2], 9))
    elif icon == "mainframe":
        prim("cube", "mf", (x, 3.0, 1.2), (1.1, 0.5, 1.2), grey)
        for k in range(3):
            prim("cyl", f"tape{k}", (x - 0.6 + 0.6 * k, 2.48, 1.9), (0.2, 0.02, 0.2), glow, rot=(math.pi / 2, 0, 0))
            prim("cube", f"term{k}", (x - 1.8 + 1.8 * k, 1.6, 0.5), (0.22, 0.2, 0.18), dark)
            prim("cube", f"tscr{k}", (x - 1.8 + 1.8 * k, 1.38, 0.55), (0.18, 0.01, 0.13), glow)
    elif icon == "clientserver":
        prim("cube", "pc", (x - 1.5, 1.5, 0.7), (0.5, 0.05, 0.4), glow)
        prim("cube", "pcb", (x - 1.5, 1.6, 0.4), (0.1, 0.1, 0.4), dark)
        prim("cube", "srv", (x + 1.5, 2.2, 1.0), (0.45, 0.4, 1.0), grey)
        for k in range(4):
            prim("cube", f"srvled{k}", (x + 1.5, 1.79, 0.5 + 0.4 * k), (0.35, 0.01, 0.05), glow)
        c.o.setdefault("pk", []).append(prim("sphere", "packet", (x, 1.8, 1.0), (0.08,) * 3, emissive("pk", (1, 1, 1), 14)))
    elif icon == "web":
        prim("sphere", "globe", (x, 2.5, 1.5), (0.9,) * 3, mat("globe", (0.1, 0.3, 0.7), 0.3, 0.3))
        for k in range(12):
            a = k * 0.52
            prim("sphere", f"node{k}", (x + 1.5 * math.cos(a), 2.5 + 0.2 * math.sin(k), 1.5 + 1.2 * math.sin(a * 1.3)), (0.07,) * 3, glow)
        prim("torus", "orbit", (x, 2.5, 1.5), (1.5, 1.5, 1.5), glow, minor=0.01, rot=(math.radians(70), 0, 0))
    elif icon == "trio":
        for k, (name, col) in enumerate([("HTML", (1.0, 0.45, 0.15)), ("CSS", (0.2, 0.55, 1.0)), ("JS", (1.0, 0.85, 0.15))]):
            prim("cube", f"slab{k}", (x - 1.4 + 1.4 * k, 2.6, 1.3 + 0.3 * (k % 2)), (0.55, 0.08, 0.8), mat(f"slab{k}", col, 0.3, emit=col, strength=1.2))
            text3d(name, (x - 1.4 + 1.4 * k, 2.5, 1.25 + 0.3 * (k % 2)), 0.32, mat("dk2", (0.02, 0.02, 0.03), 0.4))
    elif icon == "server":
        for k in range(4):
            prim("cube", f"rack{k}", (x, 2.8, 0.4 + 0.5 * k), (0.9, 0.35, 0.2), grey)
            prim("cube", f"rled{k}", (x - 0.6, 2.44, 0.4 + 0.5 * k), (0.05, 0.01, 0.05), glow)
        c.o.setdefault("gears", []).append(prim("torus", "gear", (x + 1.7, 2.4, 1.6), (0.6, 0.6, 0.6), glow, minor=0.12, rot=(math.pi / 2, 0, 0)))
    elif icon == "database":
        for k in range(3):
            prim("cyl", f"db{k}", (x, 2.6, 0.4 + 0.55 * k), (0.8, 0.8, 0.22), mat(f"db{k}", (0.1, 0.5, 0.45), 0.3, 0.4))
            prim("torus", f"dbr{k}", (x, 2.6, 0.62 + 0.55 * k), (0.8, 0.8, 0.8), glow, minor=0.02)
    elif icon == "ajax":
        prim("cube", "browser", (x - 1.2, 2.3, 1.3), (0.7, 0.05, 0.9), mat("win", (0.9, 0.9, 0.95), 0.3))
        prim("cube", "bscr", (x - 1.2, 2.25, 1.3), (0.62, 0.01, 0.78), glow)
        prim("cube", "srv2", (x + 1.4, 2.5, 1.0), (0.4, 0.4, 0.9), grey)
        for k in range(3):
            c.o.setdefault("pk", []).append(prim("sphere", f"ajp{k}", (x, 2.3, 1.3), (0.07,) * 3, emissive(f"ajp{k}", (1, 1, 1), 12)))
    elif icon == "fullstack":
        prim("cube", "front", (x - 1.0, 2.5, 1.4), (0.8, 0.12, 1.0), mat("front", (1.0, 0.55, 0.75), 0.3, emit=(1.0, 0.4, 0.7), strength=1.5))
        prim("cube", "back", (x + 1.0, 2.5, 1.4), (0.8, 0.12, 1.0), mat("back", (0.4, 0.7, 1.0), 0.3, emit=(0.3, 0.6, 1.0), strength=1.5))
        text3d("FRONT", (x - 1.0, 2.36, 1.4), 0.26, mat("dk3", (0.02, 0.02, 0.03), 0.4))
        text3d("BACK", (x + 1.0, 2.36, 1.4), 0.26, mat("dk3", (0.02, 0.02, 0.03), 0.4))
        prim("cyl", "bridge", (x, 2.5, 1.4), (0.07, 0.07, 1.0), glow, rot=(0, math.pi / 2, 0))
    elif icon == "cloudai":
        w = mat("cloud", (0.95, 0.97, 1.0), 0.6)
        for k, (dx, dz, s) in enumerate([(-0.7, 0, 0.55), (0, 0.25, 0.7), (0.7, 0, 0.55), (0.1, -0.1, 0.6)]):
            prim("sphere", f"cl{k}", (x + dx, 2.7, 2.1 + dz), (s,) * 3, w)
        c.o.setdefault("brain", []).append(prim("sphere", "ai", (x, 2.2, 0.9), (0.45,) * 3, emissive("ai", (0.6, 0.4, 1.0), 6)))
        prim("torus", "airing", (x, 2.2, 0.9), (0.7, 0.7, 0.7), glow, minor=0.02, rot=(math.radians(70), 0, 0))


def setup_history(c):
    world((0.05, 0.06, 0.1), 0.35)
    c.o["pk"], c.o["gears"], c.o["brain"] = [], [], []
    for i in range(10):
        era_props(i, i * ERA_X, c)
    c.o["keys"] = [light(f"key{i}", "POINT", (i * ERA_X, -0.5, 3.0), ERA_THEME[i][1], 500) for i in range(10)]
    c.o["fills"] = [light(f"fill{i}", "AREA", (i * ERA_X, -3.0, 2.5), (1, 1, 1), 120, size=4, target=(i * ERA_X, 0.5, 1.0)) for i in range(10)]
    c.o["dev"], c.o["bot"] = Dev(), Bot()
    c.lens = 26


def anim_history(c, t):
    lines = c.sd["lines"]
    cur = 0
    for i, ln in enumerate(lines):
        if t >= ln["start"] - 0.25:
            cur = i
    # camera rail position eases to the current era
    prev = max(0, cur - 1)
    tl = lines[cur]["start"] - 0.25
    k = ss((t - tl) / 0.7) if cur > 0 else 1.0
    cx = lerp(prev * ERA_X, cur * ERA_X, k)
    wob = 0.15 * math.sin(t * 0.7)
    d, b = c.o["dev"], c.o["bot"]
    d.root.location = (cx - 1.45 + 0.1 * math.sin(t), -0.6, 0.0)
    d.root.rotation_euler = (0, 0, math.radians(-20))
    d.pose_stand(t, 0)
    awe = 0.5 + 0.5 * math.sin(t * 2)
    d.arms[1].rotation_euler = (math.radians(-100), 0, math.radians(-20))
    d.head.rotation_euler = (-0.1, 0, math.radians(25))
    d.set_mouth(0)
    d.blink(blink_for(t))
    b.root.location = (cx + 1.45, -0.5, 0.3)
    b.root.rotation_euler = (0, 0, math.radians(-22))
    b.pose_float(t, c.mouth_value("bot", t), excite=0.2)
    b.set_mouth(c.mouth_value("bot", t))
    for i in range(10):
        c.o["keys"][i].data.energy = 500 * (1.0 if abs(i - (prev + (cur - prev) * k)) < 1.2 else 0.0)
        c.o["fills"][i].data.energy = 120 * (1.0 if abs(i - (prev + (cur - prev) * k)) < 1.2 else 0.0)
    for j, p in enumerate(c.o["pk"]):
        x = p.location.x
        base = round(x / ERA_X) * ERA_X
        ph = (t * 0.8 + j * 0.33) % 1.0
        p.location = (base - 1.3 + 2.8 * ph, p.location.y, p.location.z)
    for g in c.o["gears"]:
        g.rotation_euler = (math.pi / 2, t * 1.5, 0)
    for br in c.o["brain"]:
        br.scale = [0.45 * (1 + 0.08 * math.sin(t * 5))] * 3
    return [(0, (cx, -5.2, 1.9 + wob), (cx, 1.8, 1.45)), (c.dur, (cx, -5.2, 1.9 + wob), (cx, 1.8, 1.45))]


# ---------------------------------------------------------------- SCENE 7: stack
STACK_Z = [0.9, 1.9, 2.9, 3.9, 4.9, 5.9]


def setup_stack(c):
    world((0.02, 0.03, 0.08), 0.3)
    prim("plane", "floor", (0, 0, 0), (7, 7, 1), mat("sfloor", (0.02, 0.025, 0.05), 0.12, 0.5))
    cols = [(1.0, 0.6, 0.85), (0.5, 0.8, 1.0), (1.0, 0.8, 0.3), (0.5, 1.0, 0.7), (0.4, 0.9, 0.9), (0.8, 0.7, 1.0)]
    grey, nodes = mat("sg", (0.4, 0.42, 0.48), 0.4, 0.6), []
    for i, z in enumerate(STACK_Z):
        col = cols[i]
        g = pivot(f"node{i}", (0, 2.2, z))
        gl = emissive(f"nc{i}", col, 4)
        if c.sd.get("generic"):
            prim("cube", "gn", (0, 0, 0), (0.3, 0.3, 0.3), gl, g)
            prim("torus", "gr", (0, 0, 0), (0.45, 0.45, 0.45), gl, g, minor=0.015, rot=(math.radians(60), 0, 0))
        elif i == 0:  # phone UI
            prim("cube", "ph", (0, 0, 0), (0.42, 0.03, 0.34), mat("phb", (0.05, 0.05, 0.07), 0.3), g)
            prim("cube", "phs", (0, -0.03, 0), (0.37, 0.01, 0.29), gl, g)
        elif i == 1:  # frontend framework: orbiting rings (original mark)
            prim("sphere", "fc", (0, 0, 0), (0.1,) * 3, gl, g)
            for k in range(3):
                prim("torus", f"fr{k}", (0, 0, 0), (0.4, 0.4, 0.4), gl, g, minor=0.015, rot=(math.radians(60 * k), 0, math.radians(30 * k)))
        elif i == 2:  # auth: padlock
            prim("cube", "lock", (0, 0, -0.08), (0.28, 0.1, 0.22), gl, g)
            prim("torus", "shackle", (0, 0, 0.14), (0.14, 0.14, 0.14), grey, g, minor=0.035, rot=(math.pi / 2, 0, 0))
        elif i == 3:  # backend: server rack
            for k in range(3):
                prim("cube", f"srv{k}", (0, 0, -0.2 + 0.2 * k), (0.4, 0.15, 0.08), grey, g)
                prim("cube", f"sl{k}", (-0.3, -0.16, -0.2 + 0.2 * k), (0.03, 0.005, 0.03), gl, g)
        elif i == 4:  # database
            for k in range(3):
                prim("cyl", f"db{k}", (0, 0, -0.2 + 0.2 * k), (0.34, 0.34, 0.08), gl, g)
        else:  # cloud
            for dx, dz, s in [(-0.28, 0, 0.2), (0, 0.1, 0.28), (0.28, 0, 0.2), (0.0, -0.05, 0.22)]:
                prim("sphere", "cl", (dx, 0, dz), (s,) * 3, mat("cl", (0.95, 0.97, 1), 0.6), g)
        nodes.append(g)
        light(f"nl{i}", "POINT", (0, 1.2, z), col, 90)
    c.o["nodes"] = nodes
    c.o["packet"] = prim("sphere", "pkt", (0, 2.2, 0.9), (0.001,) * 3, emissive("pkt", (1, 1, 1), 18))
    c.o["links"] = [prim("cyl", f"lnk{i}", (0, 2.2, (STACK_Z[i] + STACK_Z[i + 1]) / 2), (0.012, 0.012, 0.001), emissive("lnk", (0.7, 0.9, 1.0), 6)) for i in range(5)]
    c.o["labels"] = [text3d(ln["label"], (0.85, 1.95, STACK_Z[i]), 0.3, emissive(f"lb{i}", cols[i], 3), align="LEFT") for i, ln in enumerate(c.sd["lines"])]
    light("key", "AREA", (-2, -3, 3.5), (0.8, 0.85, 1.0), 260, size=4, target=(0, 1.5, 3.0))
    c.o["dev"], c.o["bot"] = Dev(), Bot()


def anim_stack(c, t):
    lines = c.sd["lines"]
    for i, g in enumerate(c.o["nodes"]):
        k = ss((t - (lines[i]["start"] - 0.1)) / 0.5)
        g.scale = [max(0.001, 1.7 * k * (1 + 0.06 * math.sin(t * 3 + i)))] * 3
        g.rotation_euler = (0, 0, math.sin(t * 0.8 + i) * 0.25)
        c.o["labels"][i].scale = [max(0.001, k)] * 3
        if i < 5:
            k2 = ss((t - lines[i + 1]["start"]) / 0.4)
            L = (STACK_Z[i + 1] - STACK_Z[i]) * k2
            c.o["links"][i].scale = (0.012, 0.012, max(0.001, L / 2))
            c.o["links"][i].location = (0, 2.2, STACK_Z[i] + L / 2)
    # a request packet climbs the stack, a response comes back down
    total = lines[-1]["end"] - lines[0]["start"]
    ph = ((t - lines[0]["start"]) / max(1.0, total)) * 2.0
    if ph < 0 or ph > 2:
        c.o["packet"].scale = (0.001,) * 3
    else:
        up = ph if ph <= 1 else 2 - ph
        c.o["packet"].location = (0, 2.0, lerp(STACK_Z[0], STACK_Z[-1], ss(up)))
        c.o["packet"].scale = (0.09,) * 3
    d, b = c.o["dev"], c.o["bot"]
    d.root.location = (-1.75, -0.6, 0.0)
    d.root.rotation_euler = (0, 0, math.radians(-15))
    d.pose_stand(t, 0)
    d.arms[1].rotation_euler = (math.radians(-110), 0, math.radians(-15))
    d.set_mouth(0)
    d.blink(blink_for(t))
    b.root.location = (-0.95, -1.0, 0.45)
    b.root.rotation_euler = (0, 0, math.radians(-10))
    b.pose_float(t, c.mouth_value("bot", t), excite=0.3)
    b.set_mouth(c.mouth_value("bot", t))
    h = 3.0 + 1.4 * ss(t / c.dur)
    return [(0, (0.0, -6.0, 2.2), (0.6, 2.0, 2.4)), (c.dur, (0.4, -7.2, 3.5), (0.6, 2.0, 3.4))]


SCENES = {
    "bedroom": (setup_bedroom, anim_bedroom),
    "bathroom": (setup_bathroom, anim_bathroom),
    "portal": (setup_portal, anim_portal),
    "history": (setup_history, anim_history),
    "stack": (setup_stack, anim_stack),
}
DESK = {"s03": anim_desk3, "s04": anim_desk4, "s08": anim_desk8}

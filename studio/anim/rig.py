"""ORIGINAL characters built from primitives in Blender (bpy). One definition = identical look every episode.
Dev  : young Indian developer (brown skin, black hair, teal tee, dark jeans, white sneakers).
Bot  : 'Nimbus', blue-and-white floating robot with a screen face, glowing eyes and a Chrono Core."""
from __future__ import annotations
import math
import bpy

SKIN = (0.45, 0.25, 0.13)
HAIR = (0.015, 0.012, 0.012)
TEE = (0.05, 0.50, 0.55)
JEANS = (0.06, 0.10, 0.22)
WHITE = (0.92, 0.94, 0.97)
BLUE = (0.08, 0.35, 0.95)
CYAN = (0.2, 0.85, 1.0)


def mat(name, color, rough=0.5, metallic=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def prim(kind, name, loc=(0, 0, 0), scale=(1, 1, 1), material=None, parent=None, rot=(0, 0, 0), **kw):
    ops = bpy.ops.mesh
    if kind == "sphere":
        ops.primitive_uv_sphere_add(radius=1, segments=32, ring_count=16)
    elif kind == "cyl":
        ops.primitive_cylinder_add(radius=1, depth=2, vertices=32)
    elif kind == "cube":
        ops.primitive_cube_add(size=2)
    elif kind == "torus":
        ops.primitive_torus_add(major_radius=1, minor_radius=kw.get("minor", 0.1), major_segments=48, minor_segments=12)
    elif kind == "plane":
        ops.primitive_plane_add(size=2)
    elif kind == "cone":
        ops.primitive_cone_add(radius1=1, depth=2, vertices=32)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    o.rotation_euler = rot
    if kind in ("sphere", "cyl", "torus", "cone"):
        bpy.ops.object.shade_smooth()
    if material:
        o.data.materials.append(material)
    if parent is not None:
        o.parent = parent
    o.location = loc
    return o


def pivot(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    if parent is not None:
        e.parent = parent
    e.location = loc
    return e


class Dev:
    def __init__(self, tag="dev"):
        t = tag
        skin, hair, tee, jeans = mat("skin", SKIN, 0.55), mat("hair", HAIR, 0.4), mat("tee", TEE, 0.8), mat("jeans", JEANS, 0.85)
        white, dark = mat("sneaker", WHITE, 0.5), mat("dark", (0.02, 0.02, 0.025), 0.3)
        mouthm = mat("mouth", (0.25, 0.02, 0.03), 0.6)
        self.root = pivot(f"{t}_root")
        self.hips = pivot(f"{t}_hips", (0, 0, 0.88), self.root)
        prim("sphere", f"{t}_torso", (0, 0, 0.32), (0.30, 0.20, 0.38), tee, self.hips)
        self.head = pivot(f"{t}_head", (0, 0, 0.66), self.hips)
        prim("cyl", f"{t}_neck", (0, 0, 0.64), (0.07, 0.07, 0.07), skin, self.hips)
        prim("sphere", f"{t}_skull", (0, 0, 0.30), (0.29, 0.27, 0.31), skin, self.head)
        prim("sphere", f"{t}_hair", (0, 0.035, 0.45), (0.31, 0.285, 0.24), hair, self.head)
        prim("sphere", f"{t}_fringe", (0, -0.14, 0.50), (0.25, 0.10, 0.08), hair, self.head)
        prim("sphere", f"{t}_nose", (0, -0.265, 0.27), (0.04, 0.04, 0.045), mat("skin2", (0.40, 0.22, 0.11), 0.6), self.head)
        self.eyes = []
        for s in (-1, 1):
            prim("sphere", f"{t}_eyew{s}", (0.105 * s, -0.235, 0.34), (0.065, 0.035, 0.075), mat("eyew", (0.95, 0.95, 0.95), 0.2), self.head)
            e = prim("sphere", f"{t}_pupil{s}", (0.105 * s, -0.262, 0.34), (0.035, 0.018, 0.045), dark, self.head)
            self.eyes.append(e)
            prim("cube", f"{t}_brow{s}", (0.105 * s, -0.245, 0.43), (0.075, 0.012, 0.014), hair, self.head)
        self.lids = [prim("sphere", f"{t}_lid{s}", (0.105 * s, -0.238, 0.34), (0.068, 0.036, 0.001), skin, self.head) for s in (-1, 1)]
        self.mouth = prim("sphere", f"{t}_mouth", (0, -0.252, 0.16), (0.075, 0.02, 0.012), mouthm, self.head)
        self.arms = []
        for s in (-1, 1):
            a = pivot(f"{t}_arm{s}", (0.34 * s, 0, 0.58), self.hips)
            prim("cyl", f"{t}_upper{s}", (0, 0, -0.14), (0.075, 0.075, 0.14), tee, a)
            prim("cyl", f"{t}_fore{s}", (0, 0, -0.36), (0.058, 0.058, 0.11), skin, a)
            prim("sphere", f"{t}_hand{s}", (0, 0, -0.50), (0.065, 0.06, 0.07), skin, a)
            self.arms.append(a)
        self.legs = []
        for s in (-1, 1):
            l = pivot(f"{t}_leg{s}", (0.12 * s, 0, 0.0), self.hips)
            prim("cyl", f"{t}_thigh{s}", (0, 0, -0.38), (0.095, 0.095, 0.38), jeans, l)
            prim("cube", f"{t}_shoe{s}", (0, -0.05, -0.81), (0.10, 0.17, 0.065), white, l)
            self.legs.append(l)
        self.all = [self.root]

    def set_mouth(self, v):
        self.mouth.scale = (0.075, 0.02, 0.012 + 0.055 * v)

    def blink(self, closed):
        for l in self.lids:
            l.scale[2] = 0.001 + 0.078 * closed

    def pose_stand(self, t, talk=0.0):
        self.hips.location = (0, 0, 0.88 + 0.006 * math.sin(t * 2.2))
        self.hips.rotation_euler = (0, 0, 0)
        self.head.rotation_euler = (0.04 * math.sin(t * 1.3), 0, 0.05 * math.sin(t * 0.9) + 0.06 * talk * math.sin(t * 7))
        for i, a in enumerate(self.arms):
            a.rotation_euler = (0.05 * math.sin(t * 1.8 + i), 0, (0.08 + 0.02 * math.sin(t * 2)) * (-1 if i == 0 else 1))
        for l in self.legs:
            l.rotation_euler = (0, 0, 0)

    def pose_lying(self, t, breath=True):
        """Asleep on his back: root rotated to horizontal."""
        self.root.rotation_euler = (math.radians(-90), 0, 0)
        self.hips.location = (0, 0, 0.88 + (0.012 * math.sin(t * 1.8) if breath else 0))
        self.head.rotation_euler = (0, 0, 0.1)
        for i, a in enumerate(self.arms):
            a.rotation_euler = (0, 0, (0.15 if i else -0.15))
        for l in self.legs:
            l.rotation_euler = (0, 0, 0)

    def pose_sit(self, t, talk=0.0, typing=False):
        self.hips.location = (0, 0, 0.52)
        self.hips.rotation_euler = (0, 0, 0)
        self.head.rotation_euler = (0.05 + 0.03 * math.sin(t * 1.1), 0, 0.04 * math.sin(t * 0.8))
        for i, a in enumerate(self.arms):
            k = 0.9 + (0.08 * math.sin(t * 14 + i * 2) if typing else 0.0)
            a.rotation_euler = (-k - 0.5 if True else 0, 0, 0)
        for l in self.legs:
            l.rotation_euler = (-1.5, 0, 0)


class Bot:
    def __init__(self, tag="bot"):
        t = tag
        white, blue = mat("bot_white", WHITE, 0.15, 0.1), mat("bot_blue", BLUE, 0.25, 0.3)
        screen = mat("bot_screen", (0.01, 0.02, 0.06), 0.05)
        glow = mat("bot_glow", CYAN, 0.3, emit=CYAN, strength=9.0)
        amber = mat("bot_core", (1.0, 0.6, 0.1), 0.3, emit=(1.0, 0.55, 0.05), strength=6.0)
        self.root = pivot(f"{t}_root")
        self.body = pivot(f"{t}_body", (0, 0, 0.55), self.root)
        prim("sphere", f"{t}_belly", (0, 0, 0.0), (0.30, 0.27, 0.36), white, self.body)
        prim("torus", f"{t}_belt", (0, 0, 0.02), (0.31, 0.28, 0.28), blue, self.body, minor=0.05)
        self.core = prim("sphere", f"{t}_core", (0, -0.265, 0.12), (0.075, 0.03, 0.075), amber, self.body)
        self.head = pivot(f"{t}_head", (0, 0, 0.52), self.body)
        prim("sphere", f"{t}_dome", (0, 0, 0.1), (0.36, 0.31, 0.30), white, self.head)
        prim("sphere", f"{t}_screen", (0, -0.21, 0.10), (0.29, 0.13, 0.22), screen, self.head)
        self.eyes = [prim("sphere", f"{t}_eye{s}", (0.105 * s, -0.335, 0.14), (0.052, 0.02, 0.075), glow, self.head) for s in (-1, 1)]
        self.mouth = prim("sphere", f"{t}_mouth", (0, -0.338, 0.03), (0.07, 0.018, 0.012), glow, self.head)
        for s in (-1, 1):
            prim("cyl", f"{t}_ear{s}", (0.37 * s, 0, 0.10), (0.07, 0.07, 0.04), blue, self.head, rot=(0, math.radians(90), 0))
        prim("cyl", f"{t}_ant", (0, 0, 0.45), (0.012, 0.012, 0.09), white, self.head)
        self.bulb = prim("sphere", f"{t}_bulb", (0, 0, 0.56), (0.04, 0.04, 0.04), glow, self.head)
        self.arms = []
        for s in (-1, 1):
            a = pivot(f"{t}_arm{s}", (0.31 * s, 0, 0.10), self.body)
            prim("sphere", f"{t}_arm_seg{s}", (0.04 * s, 0, -0.10), (0.07, 0.07, 0.15), white, a)
            prim("sphere", f"{t}_hand{s}", (0.05 * s, 0, -0.26), (0.075, 0.07, 0.075), blue, a)
            self.arms.append(a)
        self.glow_disc = prim("cyl", f"{t}_hover", (0, 0, 0.02), (0.25, 0.25, 0.005), glow, self.root)
        self.root.location = (0, 0, 0)

    def set_mouth(self, v):
        self.mouth.scale = (0.07, 0.018, 0.012 + 0.05 * v)

    def blink(self, closed):
        for e in self.eyes:
            e.scale[2] = 0.075 * (1 - 0.92 * closed)

    def pose_float(self, t, talk=0.0, excite=0.0):
        self.body.location = (0, 0, 0.55 + 0.045 * math.sin(t * 2.4) + 0.05 * excite * abs(math.sin(t * 7)))
        self.body.rotation_euler = (0, 0.05 * math.sin(t * 1.5), 0)
        self.head.rotation_euler = (0.05 * math.sin(t * 1.9), 0.05 * talk * math.sin(t * 6), 0.1 * math.sin(t * 1.1))
        for i, a in enumerate(self.arms):
            a.rotation_euler = (0.25 * math.sin(t * 2.4 + i * 2) + 0.9 * excite * math.sin(t * 9 + i), 0, (0.35 if i else -0.35) + 0.3 * excite)
        self.bulb.scale = [0.04 * (1 + 0.25 * math.sin(t * 6))] * 3
        self.glow_disc.scale = (0.25 + 0.02 * math.sin(t * 2.4), 0.25 + 0.02 * math.sin(t * 2.4), 0.005)

    def charge_core(self, k):
        self.core.scale = [0.075 * (1 + 2.0 * k)] * 3
        self.core.scale[1] = 0.03 * (1 + 2.0 * k)


def blink_amount(t, seed=0.0):
    ph = (t + seed) % 3.6
    return max(0.0, 1 - abs(ph - 3.45) / 0.07) if ph > 3.38 else 0.0

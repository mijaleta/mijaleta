"""Render the contribution calendar as a 3D skyline with Blender (bpy, Cycles).

usage: python render.py DATA.json OUTDIR [--frames 48] [--samples 24] [--only 0,24] [--percent 100]
writes OUTDIR/f_###.png and OUTDIR/projections.json (screen positions for the overlay pass)
"""
import argparse
import datetime as dt
import json
import math
import os

import bpy  # must come first: it puts bmesh and bpy_extras on the path
import bmesh
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

W_PX, H_PX = 1120, 440
EMERALD = (0.0, 1.0, 0.40)
AMBER = (1.0, 0.40, 0.02)
CELL, HALF = 0.34, 0.13           # grid pitch and half bar width
HMIN, HMAX, FLAT = 0.2, 3.3, 0.045
PLINTH = 0.2

ap = argparse.ArgumentParser()
ap.add_argument("data")
ap.add_argument("out")
ap.add_argument("--frames", type=int, default=48)
ap.add_argument("--samples", type=int, default=24)
ap.add_argument("--only", default="")
ap.add_argument("--percent", type=int, default=100,
                help="scale the render; previews the 3D scene only — post.py's HUD "
                     "is sized for the full 1120px canvas and will overlap below 100")
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)
data = json.load(open(args.data))
days = data["days"]

# ------------------------------------------------------------------ layout
d_first = dt.date.fromisoformat(days[0]["date"])
row = lambda d: (d.weekday() + 1) % 7                  # GitHub rows: Sunday = 0
sunday0 = d_first - dt.timedelta(days=row(d_first))
cells = []
for d in days:
    date = dt.date.fromisoformat(d["date"])
    cells.append(((date - sunday0).days // 7, row(date), d))
weeks = max(c[0] for c in cells) + 1
cmax = max(1, max(d["count"] for d in days))
xs = lambda w: (w - (weeks - 1) / 2) * CELL
ys = lambda r: (3 - r) * CELL                          # Sunday at the back, Saturday at the front
height = lambda c: FLAT if c == 0 else HMIN + HMAX * math.log1p(c) / math.log1p(cmax)
# Shade by quartiles of this calendar's own active days. GitHub's levels squash almost
# everything into the lightest band when one day is a big outlier.
active = sorted(d["count"] for d in days if d["count"]) or [1]
q1, q2, q3 = (active[min(len(active) - 1, int(p * len(active)))] for p in (0.25, 0.5, 0.75))
shade = lambda c: 0 if c == 0 else 1 if c <= q1 else 2 if c <= q2 else 3 if c <= q3 else 4
peak_date, today = data["peak"]["date"], data["today"]

# ------------------------------------------------------------------ scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection


def material(name, base, rough=0.35, metal=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*base, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


mats = [material("tile", (0.028, 0.034, 0.046), 0.28, 0.55)]                       # 0: no contributions
for k in range(1, 5):                                                               # 1-4: bodies by level
    t = (k - 1) / 3
    mats.append(material(f"body{k}", lerp((0.006, 0.028, 0.02), (0.012, 0.15, 0.075), t), 0.3,
                         emit=EMERALD, strength=0.015 + 0.09 * t))
for k in range(1, 5):                                                               # 5-8: glowing roofs
    mats.append(material(f"roof{k}", (0, 0, 0), emit=EMERALD, strength=0.9 + 1.0 * k))
mats.append(material("peak_body", (0.42, 0.14, 0.01), 0.3, emit=AMBER, strength=0.35))   # 9
PEAK_ROOF = material("peak_roof", (0, 0, 0), emit=AMBER, strength=5.0)                    # 10
mats.append(PEAK_ROOF)


def add_box(bm, cx, cy, z0, z1, hx, hy, body, roof):
    v = [bm.verts.new((cx + sx * hx, cy + sy * hy, z)) for z in (z0, z1)
         for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for i, f in enumerate(((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))):
        bm.faces.new([v[j] for j in f]).material_index = roof if i == 1 else body


bm = bmesh.new()
boxes = {}
for w, r, d in cells:
    c, lv = d["count"], shade(d["count"])
    h = height(c)
    if c == 0:
        body = roof = 0
    elif d["date"] == peak_date:
        body, roof = 9, 10
    else:
        body, roof = lv, lv + 4
    add_box(bm, xs(w), ys(r), 0.0, h, HALF, HALF, body, roof)
    boxes[d["date"]] = (xs(w), ys(r), h)
me = bpy.data.meshes.new("skyline")
bm.to_mesh(me)
bm.free()
sky = bpy.data.objects.new("skyline", me)
col.objects.link(sky)
for m in mats:
    me.materials.append(m)
bev = sky.modifiers.new("bevel", "BEVEL")
bev.width, bev.segments, bev.limit_method = 0.014, 2, "ANGLE"

# plinth, trim and floor
x0, x1 = xs(0) - CELL * 0.9, xs(weeks - 1) + CELL * 0.9
y0, y1 = ys(6) - CELL * 0.9, ys(0) + CELL * 0.9


def slab(name, cx, cy, cz, sx, sy, sz, m, bevel=0.0):
    b = bmesh.new()
    bmesh.ops.create_cube(b, size=1.0)
    for v in b.verts:
        v.co = Vector((cx + v.co.x * sx, cy + v.co.y * sy, cz + v.co.z * sz))
    mesh = bpy.data.meshes.new(name)
    b.to_mesh(mesh)
    b.free()
    o = bpy.data.objects.new(name, mesh)
    col.objects.link(o)
    mesh.materials.append(m)
    if bevel:
        mod = o.modifiers.new("b", "BEVEL")
        mod.width, mod.segments = bevel, 3
    return o


M_PLINTH = material("plinth", (0.02, 0.024, 0.032), 0.22, 0.85)
M_TRIM = material("trim", (0, 0, 0), emit=EMERALD, strength=1.6)
M_FLOOR = material("floor", (0.022, 0.026, 0.034), 0.2, 0.92)
slab("plinth", (x0 + x1) / 2, (y0 + y1) / 2, -PLINTH / 2, x1 - x0, y1 - y0, PLINTH, M_PLINTH, bevel=0.03)
slab("trim", (x0 + x1) / 2, y0 - 0.004, -0.035, x1 - x0 - 0.12, 0.012, 0.012, M_TRIM)
slab("floor", 0, 1900, -PLINTH - 0.01, 4000, 4000, 0.02, M_FLOOR)

# a few drifting sparks above the city, as in the hero
rng = __import__("random").Random(7)
M_SPARK = [material(f"spark{i}", (0, 0, 0), emit=c, strength=6) for i, c in enumerate((EMERALD, AMBER))]
spark_mesh = bpy.data.meshes.new("spark")
sb = bmesh.new()
bmesh.ops.create_uvsphere(sb, u_segments=8, v_segments=4, radius=0.03)
sb.to_mesh(spark_mesh)
sb.free()
sparks = []
for i in range(18):
    o = bpy.data.objects.new("spark", spark_mesh.copy())
    o.data.materials.append(M_SPARK[i % 3 == 0])
    col.objects.link(o)
    base = Vector((rng.uniform(x0, x1), rng.uniform(-1.0, 4.5), rng.uniform(1.4, 4.4)))
    sparks.append((o, base, rng.uniform(0, 6.283), rng.choice((1, 1, 2)), rng.uniform(0.08, 0.2)))


# ------------------------------------------------------------------ lights, world, camera
def area(name, loc, target, energy, color, sx, sy=None, glossy=True):
    l = bpy.data.lights.new(name, "AREA")
    l.energy, l.color, l.shape, l.size, l.size_y = energy, color, "RECTANGLE", sx, sy or sx
    o = bpy.data.objects.new(name, l)
    col.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    o.visible_camera, o.visible_glossy = False, glossy
    return o


C = (0, 0, 0.6)
area("key", (-7, -10, 9), C, 2600, (1.0, 0.97, 0.94), 6)
area("rim_g", (-13, 5, 2.6), C, 1800, EMERALD, 4, glossy=False)
area("rim_a", (13, 5, 3.0), C, 1900, AMBER, 4, glossy=False)
area("top", (0, 0.5, 7), C, 900, (0.65, 0.78, 1.0), 20, 3, glossy=False)
scan = area("scan", (0, 0, 3.2), (0, 0, 0), 0, (0.72, 1.0, 0.9), 0.3, 4.0, glossy=False)

world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
nt = world.node_tree
tc, sep, ramp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeValToRGB")
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], ramp.inputs[0])
el = ramp.color_ramp.elements
el[0].position, el[0].color = 0.0, (0.034, 0.056, 0.095, 1)
el[1].position, el[1].color = 0.34, (0.0025, 0.003, 0.006, 1)
e = el.new(0.09)
e.color = (0.010, 0.016, 0.030, 1)
nt.links.new(ramp.outputs[0], nt.nodes["Background"].inputs[0])

cam_d = bpy.data.cameras.new("cam")
cam_d.lens, cam_d.sensor_width = 26, 36
cam = bpy.data.objects.new("cam", cam_d)
col.objects.link(cam)
scene.camera = cam
CAM = Vector((0.0, -14.8, 5.9))
TGT = Vector((0.0, 0.5, 0.05))

# ------------------------------------------------------------------ render settings
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device, cy.samples = "CPU", args.samples
cy.use_adaptive_sampling, cy.adaptive_threshold = True, 0.03
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 4, 2, 3
cy.transmission_bounces = cy.volume_bounces = 0
cy.caustics_reflective = cy.caustics_refractive = False
cy.sample_clamp_indirect = 6.0
cy.seed, cy.use_animated_seed = 3, False
scene.render.use_persistent_data = True
scene.render.threads_mode = "AUTO"
scene.render.resolution_x, scene.render.resolution_y = W_PX, H_PX
scene.render.resolution_percentage = args.percent
# --percent scales the written PNGs, so every screen-space number below, and the size
# post.py reads back, must be in those same pixels or the overlay pass lands elsewhere.
W_OUT, H_OUT = W_PX * args.percent // 100, H_PX * args.percent // 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"

peak_bsdf = PEAK_ROOF.node_tree.nodes["Principled BSDF"]


def setup(i):
    t = i / args.frames
    a = 2 * math.pi * t
    cam.location = CAM + Vector((0.75 * math.sin(a), 0, 0.08 * math.cos(a)))
    cam.rotation_euler = (TGT + Vector((0.3 * math.sin(a), 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scan.location.x = (x0 - 1.0) + (x1 - x0 + 2.0) * t
    scan.data.energy = 520 * math.sin(math.pi * t) ** 0.6
    peak_bsdf.inputs["Emission Strength"].default_value = 5.0 + 1.6 * math.sin(2 * a)
    for o, p, ph, k, amp in sparks:
        o.location = (p.x + 0.5 * amp * math.sin(k * a + ph * 1.7), p.y, p.z + amp * math.sin(k * a + ph))
    bpy.context.view_layer.update()


def screen(p):
    v = world_to_camera_view(scene, cam, Vector(p))
    return [round(v.x * W_OUT, 2), round((1 - v.y) * H_OUT, 2)]


def bbox(date):
    cx, cy_, h = boxes[date]
    pts = [screen((cx + sx * HALF, cy_ + sy * HALF, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, h)]
    return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]


months = []
for w, r, d in cells:
    date = dt.date.fromisoformat(d["date"])
    if date.day == 1:
        months.append((w, date.strftime("%b")))

frames = [int(s) for s in args.only.split(",")] if args.only else list(range(args.frames))
proj = {"size": [W_OUT, H_OUT], "frames": {}}
for i in frames:
    setup(i)
    proj["frames"][i] = {
        "peak": bbox(peak_date),
        "today": bbox(today),
        "months": [[name, *screen((xs(w) + CELL * 1.5, y0, -PLINTH))] for w, name in months],
    }
    scene.render.filepath = os.path.join(args.out, f"f_{i:03d}.png")
    bpy.ops.render.render(write_still=True)
    print("DONE", i, flush=True)
json.dump(proj, open(os.path.join(args.out, "projections.json"), "w"))

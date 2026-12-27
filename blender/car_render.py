"""Review renders of game/assets/car.glb.
Blender -b -P blender/car_render.py -- <outdir> [view,view,...] [glb] [studio]"""
import bpy, sys, os, math
from mathutils import Vector, Matrix

args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
views = args[1].split(",") if len(args) > 1 else ["f34", "r34", "side", "front", "rear", "top"]
glb = args[2] if len(args) > 2 else os.path.join(ROOT, "game", "assets", "car.glb")
env = args[3] if len(args) > 3 else "forest"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
sc = bpy.context.scene

sc.render.engine = "CYCLES"
pr = bpy.context.preferences.addons["cycles"].preferences
pr.compute_device_type = "METAL"
pr.get_devices()
for d in pr.devices:
    d.use = True
sc.cycles.device = "GPU"
sc.cycles.samples = 40
sc.cycles.use_denoising = True
sc.cycles.transparent_max_bounces = 16
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"

w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
nt = w.node_tree
bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
tex = nt.nodes.new("ShaderNodeTexEnvironment")
base = bpy.utils.resource_path("LOCAL") + "/datafiles/studiolights/world/"
tex.image = bpy.data.images.load(base + env + ".exr")
nt.links.new(tex.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.2

if os.environ.get("CULL", "1") == "1":   # the game draws front faces only
    for mt in bpy.data.materials:
        if not mt.use_nodes:
            continue
        t = mt.node_tree
        outn = next((n for n in t.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if not outn or not outn.inputs["Surface"].links:
            continue
        src = outn.inputs["Surface"].links[0].from_socket
        geo, tr, mix = t.nodes.new("ShaderNodeNewGeometry"), t.nodes.new("ShaderNodeBsdfTransparent"), t.nodes.new("ShaderNodeMixShader")
        t.links.new(geo.outputs["Backfacing"], mix.inputs[0])
        t.links.new(src, mix.inputs[1])
        t.links.new(tr.outputs[0], mix.inputs[2])
        t.links.new(mix.outputs[0], outn.inputs["Surface"])

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 2.2
sun.data.color = (1.0, 0.86, 0.66)
sun.data.angle = 0.05
sun.rotation_euler = (math.radians(58), 0, math.radians(38))
sc.collection.objects.link(sun)

me = bpy.data.meshes.new("g")
me.from_pydata([(-30, -30, -0.001), (30, -30, -0.001), (30, 30, -0.001), (-30, 30, -0.001)], [], [(0, 1, 2, 3)])
gm = bpy.data.materials.new("g")
gm.use_nodes = True
b = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
b.inputs["Base Color"].default_value = (0.16, 0.15, 0.14, 1)
b.inputs["Roughness"].default_value = 0.85
me.materials.append(gm)
sc.collection.objects.link(bpy.data.objects.new("g", me))

if os.environ.get("ZEBRA"):              # mirror-finish paint under striped light shows kinks and dents
    for mt in bpy.data.materials:
        if mt.name.split(".")[0] != "car_paint" or not mt.use_nodes:
            continue
        t = mt.node_tree
        outn = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
        tc, sx, mm, em = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeSeparateXYZ"), t.nodes.new("ShaderNodeMath"), t.nodes.new("ShaderNodeEmission")
        t.links.new(tc.outputs["Reflection"], sx.inputs[0])
        mm.operation = "SINE"
        sc_ = t.nodes.new("ShaderNodeMath")
        sc_.operation = "MULTIPLY"
        sc_.inputs[1].default_value = 28
        t.links.new(sx.outputs["Z"], sc_.inputs[0])
        t.links.new(sc_.outputs[0], mm.inputs[0])
        gt = t.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0
        t.links.new(mm.outputs[0], gt.inputs[0])
        t.links.new(gt.outputs[0], em.inputs["Color"])
        t.links.new(em.outputs[0], outn.inputs["Surface"])

cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
sc.collection.objects.link(cam)
sc.camera = cam


def V(s, x, z):
    return Vector((x, -s, z))


# name: (camera (s,x,z), target (s,x,z), focal or ('o', scale), res)
VIEWS = {
    "f34": ((5.3, 3.9, 1.65), (0.15, 0, 0.62), 70, (1200, 720)),
    "r34": ((-5.5, 3.7, 1.75), (-0.15, 0, 0.65), 70, (1200, 720)),
    "f34r": ((5.3, -3.9, 1.65), (0.15, 0, 0.62), 70, (1200, 720)),
    "side": ((0, 30, 0.72), (0, 0, 0.72), ("o", 4.9), (1400, 520)),
    "front": ((30, 0, 0.74), (0, 0, 0.74), ("o", 2.25), (800, 620)),
    "rear": ((-30, 0, 0.74), (0, 0, 0.74), ("o", 2.25), (800, 620)),
    "top": ((0.001, 0, 30), (0, 0, 0), ("o", 4.9), (1200, 600)),
    "chase": ((-6.6, 0.0, 2.35), (0, 0, 0.8), 45, (1200, 675)),
    "head": ((4.2, 1.7, 0.95), (2.0, 0.45, 0.62), 90, (900, 600)),
    "tail": ((-4.3, 1.9, 1.15), (-2.1, 0.45, 0.78), 90, (900, 600)),
    "wheel": ((2.2, 2.7, 0.55), (1.325, 0.8, 0.33), 90, (700, 600)),
    "int": ((-0.55, 0.20, 1.20), (0.55, 0.20, 0.90), 20, (1200, 700)),
    "intd": ((-0.28, 0.375, 1.19), (0.55, 0.33, 0.93), 22, (1200, 700)),
    "intl": ((-0.2, 0.37, 1.20), (0.05, 1.4, 0.80), 17, (1200, 700)),
    "intr": ((-0.2, 0.37, 1.20), (0.05, -1.4, 0.75), 17, (1200, 700)),
    "r34ref": ((-6.0, -3.3, 1.55), (-1.0, 0, 0.68), 70, (1200, 720)),
    "rside": ((-0.9, 30, 0.75), (-0.9, 0, 0.75), ("o", 3.0), (1200, 720)),
    "into": ((0.1, 2.6, 1.9), (-0.3, 0, 0.7), 45, (1200, 720)),
    "low": ((5.8, 2.6, 0.45), (0.2, 0, 0.62), 70, (1200, 640)),
    "ph1": ((4.3, 2.75, 1.62), (0.45, 0.1, 0.55), 40, (1200, 900)),
    "ph2": ((0.1, 5.3, 1.55), (-0.1, 0, 0.62), 36, (1200, 900)),
    "ph3": ((-5.0, 0.02, 1.55), (-1.5, 0, 0.78), 40, (1200, 900)),
    "ph6": ((-0.7, -4.4, 1.75), (-0.4, 0, 0.66), 34, (1200, 900)),
    "ph8": ((-5.4, 2.8, 2.35), (-0.5, 0, 0.55), 38, (1200, 900)),
}
# "photo": the camera of a fitted photograph, from the JSON in CAMJSON (position, rotation, focal px, centre)
def photo_cam():
    import json
    c = json.load(open(os.environ["CAMJSON"]))
    conv = lambda v: Vector((v[0], -v[2], v[1]))          # (left, up, forward) -> Blender
    r, d, f = (conv(row) for row in c["M"])
    W, H = c.get("W", 1542), c.get("H", 2047)
    cam.location = conv(c["C"])
    cam.rotation_euler = Matrix((r, -d, -f)).transposed().to_euler()
    cam.data.type, cam.data.sensor_fit, cam.data.sensor_width = "PERSP", "AUTO", 36
    cam.data.lens = c["f"] * 36 / max(W, H)
    cam.data.shift_x = -(c["cx"] - W / 2) / max(W, H)
    cam.data.shift_y = (c["cy"] - H / 2) / max(W, H)
    return W, H


for v in views:
    door = bpy.data.objects.get("door_FL")
    name = v
    if v.endswith("_open"):
        name = v[:-5]
        door.rotation_mode = "XYZ"
        door.rotation_euler = (0, 0, math.radians(-58))
    elif door:
        door.rotation_mode = "XYZ"
        door.rotation_euler = (0, 0, 0)
    cam.data.shift_x = cam.data.shift_y = 0
    if name == "photo":
        sc.render.resolution_x, sc.render.resolution_y = photo_cam()
        sc.render.image_settings.file_format = "JPEG"
        sc.render.filepath = os.path.join(out, v + ".jpg")
        bpy.ops.render.render(write_still=True)
        print("RENDERED", v)
        continue
    pos, tgt, lens, res = VIEWS[name]
    p, t = V(*pos), V(*tgt)
    cam.location = p
    d = t - p
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    if name == "top":
        cam.rotation_euler = (0, 0, math.pi / 2)
    if isinstance(lens, tuple):
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = lens[1]
    else:
        cam.data.type = "PERSP"
        cam.data.lens = lens
    cam.data.clip_start = 0.05
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 90
    sc.render.filepath = os.path.join(out, v + ".jpg")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", v)

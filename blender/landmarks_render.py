"""preview renders: Blender -b -P blender/landmarks_render.py -- <parts,comma> <views.json> [outdir]
views.json = [{"name":..,"cam":[x,n,h_above_ground],"at":[x,n,h_above_ground],"fov":75,"res":[w,h]}]"""
import sys, os, json, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy
import numpy as np
from mathutils import Vector
import lib
import landmarks

argv = sys.argv[sys.argv.index('--') + 1:]
parts, views = argv[0].split(','), json.load(open(argv[1]))
outdir = argv[2] if len(argv) > 2 else '/tmp'
lib.reset_scene()
objs = landmarks.build(parts)
lib.preview_materials()
if os.environ.get("CULL"):
    for mm in bpy.data.materials:
        mm.use_backface_culling = True


def ortho_ground(x0, n0, size=450, step=3.0, tile=None):
    i, j = int((x0 + 900) // 450), int((n0 + 900) // 450)
    nn = int(size / step) + 1
    V, F, UV = [], [], []
    for r in range(nn):
        for c in range(nn):
            x, n = x0 + c * step, n0 + r * step
            V.append((x, n, lib.ground(x, n) - 0.03))
    for r in range(nn - 1):
        for c in range(nn - 1):
            a = r * nn + c
            F.append((a, a + 1, a + nn + 1, a + nn))
    me = bpy.data.meshes.new('g')
    me.from_pydata(V, [], F)
    uv = me.uv_layers.new(name='UVMap')
    for p in me.polygons:
        for li in p.loop_indices:
            v = V[me.loops[li].vertex_index]
            uv.data[li].uv = ((v[0] - x0) / size, (v[1] - n0) / size)
    m = bpy.data.materials.new('orto%d%d' % (i, j))
    m.use_nodes = True
    bs = m.node_tree.nodes['Principled BSDF']
    bs.inputs['Roughness'].default_value = 0.95
    t = m.node_tree.nodes.new('ShaderNodeTexImage')
    t.image = bpy.data.images.load(os.path.join(lib.ROOT, 'data/raw/orto_%d%d.jpg' % (i, j)))
    t.extension = 'EXTEND'
    m.node_tree.links.new(t.outputs[0], bs.inputs['Base Color'])
    me.materials.append(m)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new('g', me))


for i in (1, 2):
    for j in (1, 2, 3):
        ortho_ground(-900 + 450 * i, -900 + 450 * j)
lib.sun_sky(azimuth=250, elevation=24, strength=3.6)
for v in views:
    c, a = v['cam'], v['at']
    cam = (c[0], c[1], lib.ground(c[0], c[1]) + c[2])
    at = (a[0], a[1], lib.ground(a[0], a[1]) + a[2])
    if 'sun' in v:
        o = bpy.data.objects['sun']
        az, el = map(math.radians, v['sun'])
        o.rotation_euler = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el),
                                   math.sin(el))).to_track_quat('Z', 'Y').to_euler()
    lib.render(os.path.join(outdir, v['name'] + '.jpg'), cam, at, v.get('fov', 70), tuple(v.get('res', (800, 600))),
               v.get('samples', 16))

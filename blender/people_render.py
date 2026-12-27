"""Verification renders of the exported GLBs (re-imports them, so it also checks the export).
blender -b -P blender/people_render.py -- <name> turn|anim [clip,clip] ; sheets: people_sheet.py
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.environ.get('PEOPLE_TMP', os.path.join(ROOT, 'data/build/people/render'))

args = sys.argv[sys.argv.index('--') + 1:]
name, mode = args[0], args[1]
bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, 'game/assets/people', name + '.glb'))
scene = bpy.context.scene
scene.render.fps = 30
rig = next(o for o in scene.objects if o.type == 'ARMATURE')
meshes = {o.name: o for o in scene.objects if o.type == 'MESH' and o.parent}
lod0 = meshes[name]
lod1 = meshes[name + '_lod1']
for o in scene.objects:
    if o.type == 'MESH' and o not in (lod0, lod1):
        o.hide_render = True
info = json.load(open(os.path.join(ROOT, 'data/build/people', name + '.json')))
H = info['height']

scene.render.engine = 'BLENDER_EEVEE'
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'None'
w = bpy.data.worlds.new('w')
scene.world = w
w.use_nodes = True
bg = w.node_tree.nodes['Background']
bg.inputs['Color'].default_value = (.42, .52, .68, 1)
bg.inputs['Strength'].default_value = .75


def sun(direction, strength, color):
    l = bpy.data.lights.new('s', 'SUN')
    l.energy = strength
    l.color = color
    l.angle = .05
    o = bpy.data.objects.new('s', l)
    scene.collection.objects.link(o)
    o.rotation_euler = V(direction).normalized().to_track_quat('Z', 'Y').to_euler()


sun((.8, -.7, .65), 3.4, (1, .88, .72))
sun((-.9, -.4, .35), 1.0, (.75, .82, 1))
sun((-.2, 1, .5), 2.0, (1, .8, .6))

me = bpy.data.meshes.new('floor')
me.from_pydata([(-6, -6, 0), (6, -6, 0), (6, 6, 0), (-6, 6, 0)], [], [(0, 1, 2, 3)])
mat = bpy.data.materials.new('floor')
mat.use_nodes = True
nt = mat.node_tree
ck = nt.nodes.new('ShaderNodeTexChecker')
ck.inputs['Scale'].default_value = 4
ck.inputs['Color1'].default_value = (.12, .12, .11, 1)
ck.inputs['Color2'].default_value = (.17, .17, .15, 1)
tc = nt.nodes.new('ShaderNodeTexCoord')
nt.links.new(tc.outputs['Object'], ck.inputs['Vector'])
nt.links.new(ck.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
me.materials.append(mat)
floor = bpy.data.objects.new('floor', me)
scene.collection.objects.link(floor)

cam = bpy.data.cameras.new('c')
co = bpy.data.objects.new('c', cam)
scene.collection.objects.link(co)
scene.camera = co


def shoot(path, azim, target, dist, lens, res, elev=4):
    a, e = math.radians(azim), math.radians(elev)
    # azim 0 = from the front (-Y), 90 = from the character's left (+X)
    d = V((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    co.location = V(target) + d * dist
    co.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    cam.lens = lens
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


actions = {}
ad = rig.animation_data
for t in ad.nla_tracks:
    t.mute = True
    st = t.strips[0]
    actions[t.name] = (st.action, st.action_slot)


def pose(clip, frame):
    act, slot = actions[clip]
    ad.action = act
    ad.action_slot = slot
    scene.frame_set(int(math.floor(frame)), subframe=frame % 1)


os.makedirs(TMP, exist_ok=True)
lod1.hide_render = True
print('CLIPS', sorted(actions))
if mode == 'turn':
    pose('idle', 0)
    for i, az in enumerate((0, 90, 180, 35)):
        shoot(f'{TMP}/{name}_turn{i}.png', az, (0, 0, H * .5), 5.2, 85, (480, 960))
    head = rig.matrix_world @ rig.pose.bones['head'].head
    head = head + V((0, 0, .075))
    for i, az in enumerate((0, 35, 90, 180)):
        shoot(f'{TMP}/{name}_face{i}.png', az, head, 1.25, 85, (480, 480), elev=2)
    lod0.hide_render = True
    lod1.hide_render = False
    shoot(f'{TMP}/{name}_lod.png', 20, (0, 0, H * .5), 5.2, 85, (480, 960))
else:
    clips = args[2].split(',') if len(args) > 2 else sorted(actions)
    nframes = 8
    for clip in clips:
        act = actions[clip][0]
        f0, f1 = act.frame_range
        loop = info['clips'][clip]['loop']
        for i in range(nframes):
            fr = f0 + (f1 - f0) * i / (nframes if loop else nframes - 1)
            pose(clip, fr)
            seat = clip in ('sit_bench',) or clip.startswith('drive') or clip.endswith('_car')
            off = V((.38, 0, 0)) if clip.endswith('_car') else V((0, 0, 0))
            for j, az in enumerate((90, 20)):
                shoot(f'{TMP}/{name}_{clip}_{j}_{i}.png', az, V((0, 0, H * .47)) + off, 5.6, 85, (270, 380), elev=8)

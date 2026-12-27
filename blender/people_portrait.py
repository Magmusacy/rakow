"""Portret do oceny twarzy: blender -b -P blender/people_portrait.py -- OUT.jpg imie [imie...]  (przód i trzy czwarte każdej osoby)"""
import math
import os
import sys

import bpy
from mathutils import Vector as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out, names = sys.argv[sys.argv.index('--') + 1], sys.argv[sys.argv.index('--') + 2:]
bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene
for i, n in enumerate(names):
    for j, (turn, zoom) in enumerate(((0, 1), (38, 1), (15, 0))):
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, 'game/assets/people', n + '.glb'))
        new = set(scene.objects) - before
        rig = next(o for o in new if o.type == 'ARMATURE')
        act = next((a for a in bpy.data.actions if a.name.split('|')[-1].startswith('idle')), None)
        if act:
            rig.animation_data_create().action = act
            if hasattr(rig.animation_data, 'action_suitable_slots') and rig.animation_data.action_suitable_slots:
                rig.animation_data.action_slot = rig.animation_data.action_suitable_slots[0]
        for o in new:
            if o.type == 'MESH' and not (o.parent and o.name.split('.')[0] == n):
                o.hide_render = True
        s = 1 if zoom else .27
        rig.rotation_mode = 'XYZ'
        rig.scale = (s, s, s)
        rig.location = (i * 1.7 + j * .52, 0, -1.53 if zoom else -.22)
        rig.rotation_euler = (rig.rotation_euler.x * 0, 0, math.radians(turn))
scene.frame_set(1)
scene.render.engine = 'BLENDER_EEVEE'
w = bpy.data.worlds.new('w'); scene.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (.45, .52, .62, 1)
for d, e, c in (((-.5, -1, .7), 3.2, (1, .93, .82)), ((1, -.4, .3), .8, (.7, .8, 1))):
    l = bpy.data.lights.new('s', 'SUN'); l.energy = e; l.color = c
    o = bpy.data.objects.new('s', l); scene.collection.objects.link(o)
    o.rotation_euler = V(d).to_track_quat('Z', 'Y').to_euler()
cam = bpy.data.cameras.new('c'); cam.type = 'ORTHO'; cam.ortho_scale = 1.7 * len(names)
co = bpy.data.objects.new('c', cam); scene.collection.objects.link(co); scene.camera = co
co.location = (.52 + (len(names) - 1) * .85, -5, .07); co.rotation_euler = (math.pi / 2, 0, 0)
scene.render.resolution_x, scene.render.resolution_y = min(2000, 1100 * len(names)), min(2000, 1100 * len(names)) * 38 // (100 * len(names))
scene.render.image_settings.file_format = 'JPEG'
scene.render.filepath = out
bpy.ops.render.render(write_still=True)

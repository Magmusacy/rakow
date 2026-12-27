"""Raków 3D landmarks -> game/assets/landmarks.glb, data/build/colliders_landmarks.json
    Blender -b -P blender/landmarks.py                       # export everything
    Blender -b -P blender/landmarks.py -- church rynek       # build only these (no export)
"""
import sys, os, json, time, importlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy
import lib
import landmarks_util as U

PARTS = ['church', 'rynek', 'houses', 'bridges', 'civic']


def build(parts):
    U.COL.clear()
    U.RAMPS.clear()
    objs = []
    for p in parts:
        t = time.time()
        try:
            m = importlib.import_module('landmarks_' + p)
        except ModuleNotFoundError as e:
            if e.name != 'landmarks_' + p:
                raise
            print('missing part', p)
            continue
        o = m.build()
        objs += o
        print(p, 'tris', {x.name: tris(x) for x in o}, '%.1fs' % (time.time() - t))
    return objs


GROUPS = {'lm_church': ['lm_church', 'lm_church_yard', 'lm_church_houses'],
          'lm_rynek': ['lm_rynek_fountain', 'lm_rynek_pergola', 'lm_rynek_furniture', 'lm_rynek_sculpt'],
          'lm_front_nw': ['lm_front_w', 'lm_front_n', 'lm_wojtostwo'],
          'lm_front_se': ['lm_front_s', 'lm_front_e'],
          'lm_civic': ['lm_civic_urzad'],
          'lm_far': ['lm_civic_school', 'lm_civic_shrines']}
# rarely used materials folded into a similar one to save draw calls
ALIAS = {'roof_tile_old': 'roof_tile', 'plaster_worn': 'plaster'}


def merge(objs):
    by = {o.name: o for o in objs}
    for o in objs:
        for i, m in enumerate(o.data.materials):
            if m.name in ALIAS:
                o.data.materials[i] = lib.material(ALIAS[m.name])
    for name, members in GROUPS.items():
        sel = [by.pop(m) for m in members if m in by]
        if not sel:
            continue
        if len(sel) > 1:
            bpy.ops.object.select_all(action='DESELECT')
            for o in sel:
                o.select_set(True)
            bpy.context.view_layer.objects.active = sel[0]
            bpy.ops.object.join()
        sel[0].name = sel[0].data.name = name
        dedupe(sel[0])
        by[name] = sel[0]
    for o in by.values():
        dedupe(o)
    return list(by.values())


def dedupe(o):
    mats = [m.name for m in o.data.materials]
    uniq = sorted(set(mats))
    if len(uniq) == len(mats):
        return
    idx = [uniq.index(mats[p.material_index]) for p in o.data.polygons]
    o.data.materials.clear()
    for n in uniq:
        o.data.materials.append(lib.material(n))
    o.data.polygons.foreach_set('material_index', idx)
    o.data.update()


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


if __name__ == '__main__':
    lib.reset_scene()
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    objs = build(argv or PARTS)
    if not argv:
        objs = merge(objs)
        for o in objs:
            print(o.name, tris(o), [m.name for m in o.data.materials])
    print('TOTAL tris', sum(tris(o) for o in objs), 'draws', sum(len(o.data.materials) for o in objs))
    if not argv:
        path = os.path.join(lib.ROOT, 'game/assets/landmarks.glb')
        lib.export_glb(path, objs)
        import landmarks_pack
        landmarks_pack.pack(path)
        json.dump(U.COL, open(os.path.join(lib.ROOT, 'data/build/colliders_landmarks.json'), 'w'),
                  separators=(',', ':'))
        json.dump(U.RAMPS, open(os.path.join(lib.ROOT, 'data/build/ramps_landmarks.json'), 'w'),
                  separators=(',', ':'))
        print('ramps', len(U.RAMPS))
        print('glb MB', os.path.getsize(path) / 1e6, 'colliders', len(U.COL))

"""Build the village people: MPFB2 (CC0) characters -> game-ready rigged, animated GLBs.

Run (isolated Blender profile with the MPFB extension and asset packs):
  BLENDER_USER_RESOURCES=data/raw/blender_user \
  /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/people.py -- player [more names]
Setup of that profile: blender/people_setup.sh
Renders: blender/people_render.py + blender/people_sheet.py (sheets in docs/ref/render_people_*.jpg).
"""
import glob
import json
import math
import os
import struct
import subprocess
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector as V, Quaternion as Q, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import people_anim as A  # noqa: E402
import people_clips as C  # noqa: E402
import people_extras as E  # noqa: E402

from bl_ext.user_default.mpfb.services.humanservice import HumanService  # noqa: E402
from bl_ext.user_default.mpfb.services.targetservice import TargetService  # noqa: E402
from bl_ext.user_default.mpfb.services.locationservice import LocationService  # noqa: E402

DATA = os.path.join(ROOT, 'data/raw/blender_user/extensions/.user/user_default/mpfb/data')
MOCAP = os.path.join(ROOT, 'data/raw/mocap_cmu')
OUT = os.path.join(ROOT, 'game/assets/people')
WORK = os.path.join(ROOT, 'data/build/people')

SPECS = json.load(open(os.path.join(HERE, 'people_specs.json')))


def clear():
    bpy.ops.wm.read_homefile(use_empty=True)


def asset(path):
    return os.path.join(DATA, path)


def mh_textures(mhmat):
    out = {}
    base = os.path.dirname(mhmat)
    for line in open(mhmat, encoding='utf-8', errors='ignore'):
        p = line.split()
        if len(p) >= 2 and p[0] in ('diffuseTexture', 'normalmapTexture'):
            path = os.path.normpath(os.path.join(base, p[-1]))
            if os.path.exists(path):
                out['diffuse' if p[0] == 'diffuseTexture' else 'normal'] = path
    return out


def mhclo_material(mhclo):
    for line in open(mhclo, encoding='utf-8', errors='ignore'):
        p = line.split()
        if len(p) >= 2 and p[0] == 'material':
            return os.path.normpath(os.path.join(os.path.dirname(mhclo), p[1]))
    found = sorted(glob.glob(os.path.join(os.path.dirname(mhclo), '*.mhmat')))
    return found[0] if found else None


# ---------------------------------------------------------------- textures
def pixels(img):
    w, h = img.size
    a = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)


def load_tex(path, size, data=False):
    img = bpy.data.images.load(path)
    if data:
        img.colorspace_settings.name = 'Non-Color'
    w, h = img.size
    if max(w, h) > size:
        k = size / max(w, h)
        img.scale(max(1, int(w * k)), max(1, int(h * k)))
    a = pixels(img)
    bpy.data.images.remove(img)
    return a


def make_image(name, a, data=False):
    h, w = a.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    if data:
        img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(np.ascontiguousarray(a, dtype=np.float32).ravel())
    img.pack()
    return img


def lum(a):
    return a[..., 0] * .299 + a[..., 1] * .587 + a[..., 2] * .114


def recolor(a, color, mask=None, keep_detail=1.0, flatten_logo=False):
    """replace hue/value by `color` (sRGB 0..1), keeping the fabric's light/dark detail"""
    if mask is None:
        mask = np.ones(a.shape[:2], bool)
    rgb = a[..., :3]
    lm = lum(rgb)
    sel = mask & (lm > .01) & (a[..., 3] > .5)
    med = float(np.median(lm[sel])) if sel.any() else .5
    if flatten_logo and sel.any():
        medc = np.median(rgb[sel], axis=0)
        dist = np.abs(rgb - medc).sum(axis=2)
        logo = mask & (dist > .22) & (lm > med * .75)
        for _ in range(6):
            logo = logo | (np.roll(logo, 1, 0) | np.roll(logo, -1, 0) | np.roll(logo, 1, 1) | np.roll(logo, -1, 1)) & mask
        lm = np.where(logo, med, lm)
    ratio = np.clip(lm / max(med, .02), .35, 2.2)
    ratio = 1 + (ratio - 1) * keep_detail
    new = np.clip(np.array(color, np.float32)[None, None, :] * ratio[..., None], 0, 1)
    out = a.copy()
    out[..., :3] = np.where(mask[..., None], new, rgb)
    return out


def raster_mask(tris, w, h, grow=3):
    m = np.zeros((h, w), bool)
    for t in tris:
        p = np.array(t, np.float32) * (w, h)
        x0, y0 = np.floor(p.min(0)).astype(int) - 1
        x1, y1 = np.ceil(p.max(0)).astype(int) + 1
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, w - 1), min(y1, h - 1)
        if x1 <= x0 or y1 <= y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5)
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        inside = (l1 >= -.01) & (l2 >= -.01) & (1 - l1 - l2 >= -.01)
        m[y0:y1 + 1, x0:x1 + 1] |= inside
    for _ in range(grow):
        m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return m


def islands(ob):
    """connected components -> list of (centroid z, max z, uv triangles, polygon indices)"""
    me = ob.data
    parent = list(range(len(me.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        if a != b:
            parent[a] = b
    comp = {}
    uv = me.uv_layers.active.data
    for p in me.polygons:
        c = comp.setdefault(find(p.vertices[0]), dict(z=[], uv=[], polys=[]))
        c['z'] += [me.vertices[i].co.z for i in p.vertices]
        pts = [tuple(uv[i].uv) for i in p.loop_indices]
        c['uv'] += [(pts[0], pts[i], pts[i + 1]) for i in range(1, len(pts) - 1)]
        c['polys'].append(p.index)
    return [(float(np.mean(c['z'])), max(c['z']), min(c['z']), c['uv']) for c in comp.values()]


def region_mask(ob, w, h, region, height):
    tris = []
    for zc, zmax, zmin, uv in islands(ob):
        upper = zc > height * .62
        if (region == 'upper' and upper) or (region == 'lower' and not upper):
            tris += uv
    return raster_mask(tris, w, h)


def stubble(a, body, amount):
    """short beard shadow painted on the jaw, chin and upper lip"""
    lo, hi = E._head_info(body)
    h = hi.z - lo.z
    cy = (lo.y + hi.y) / 2
    me = body.data
    uv = me.uv_layers.active.data
    idx = body.vertex_groups['head'].index
    inhead = [any(e.group == idx and e.weight > .4 for e in v.groups) for v in me.vertices]
    mask = np.zeros(a.shape[:2], np.float32)
    H_, W_ = mask.shape
    weight = np.zeros(len(me.vertices))
    mouth_z = lo.z + h * .26
    for v in me.vertices:
        if inhead[v.index]:
            front = min(1.0, max(0.0, (cy + .03 - v.co.y) / .05))
            below = min(1.0, max(0.0, (mouth_z + .02 - v.co.z) / .02))
            lips = math.exp(-((v.co.z - mouth_z) / .008) ** 2) * (abs(v.co.x) < .028) * (v.co.y < cy - .07)
            weight[v.index] = max(0.0, front * below - lips)
    for p in me.polygons:
        w = float(np.mean([weight[i] for i in p.vertices]))
        if w < .05:
            continue
        pts = [tuple(uv[i].uv) for i in p.loop_indices]
        m = raster_mask([(pts[0], pts[i], pts[i + 1]) for i in range(1, len(pts) - 1)], W_, H_, grow=0)
        mask[m] = np.maximum(mask[m], w)
    for _ in range(10):
        mask = (mask * 2 + np.roll(mask, 3, 0) + np.roll(mask, -3, 0) + np.roll(mask, 3, 1) + np.roll(mask, -3, 1)) / 6
    rng = np.random.default_rng(5)
    grain = .55 + .9 * (rng.random(mask.shape) > .55)
    k = (mask * amount * grain)[..., None].astype(np.float32)
    out = a.copy()
    out[..., :3] = a[..., :3] * (1 - k) + a[..., :3] * np.array((.45, .42, .42), np.float32) * k
    return out


def head_paint(a, body, weight_of, tint):
    """multiply the skin by `tint` where weight_of(vertex, head box) > 0 (soft, blurred in texture space)"""
    lo, hi = E._head_info(body)
    me = body.data
    uv = me.uv_layers.active.data
    idx = body.vertex_groups['head'].index
    w = np.zeros(len(me.vertices))
    for v in me.vertices:
        if any(e.group == idx and e.weight > .4 for e in v.groups):
            w[v.index] = weight_of(v.co, lo, hi)
    H_, W_ = a.shape[:2]
    mask = np.zeros((H_, W_), np.float32)
    for p in me.polygons:
        m_ = float(np.mean([w[i] for i in p.vertices]))
        if m_ < .03:
            continue
        pts = [tuple(uv[i].uv) for i in p.loop_indices]
        m = raster_mask([(pts[0], pts[i], pts[i + 1]) for i in range(1, len(pts) - 1)], W_, H_, grow=0)
        mask[m] = np.maximum(mask[m], m_)
    step = max(1, W_ // 340)
    for _ in range(14):
        mask = (mask * 2 + np.roll(mask, step, 0) + np.roll(mask, -step, 0) + np.roll(mask, step, 1) + np.roll(mask, -step, 1)) / 6
    out = a.copy()
    out[..., :3] = np.clip(a[..., :3] * (1 + mask[..., None] * (np.array(tint, np.float32) - 1)), 0, 1)
    return out


def value_noise(shape, cell, rng):
    h, w = shape
    g = rng.standard_normal((h // cell + 2, w // cell + 2)).astype(np.float32)
    y = np.arange(h, dtype=np.float32) / cell
    x = np.arange(w, dtype=np.float32) / cell
    yi, xi = y.astype(int), x.astype(int)
    fy, fx = (y - yi)[:, None], (x - xi)[None, :]
    top = g[yi][:, xi] * (1 - fx) + g[yi][:, xi + 1] * fx
    bot = g[yi + 1][:, xi] * (1 - fx) + g[yi + 1][:, xi + 1] * fx
    return top * (1 - fy) + bot * fy


def skin_detail(a, body, seed):
    """uneven colour (mottling, warmer cheeks and nose) so the skin does not read as painted plastic"""
    rng = np.random.default_rng(seed)
    h, w = a.shape[:2]
    big = value_noise((h, w), max(4, w // 40), rng)
    small = value_noise((h, w), max(2, w // 200), rng)
    out = a.copy()
    out[..., 0] *= 1 + .022 * big + .02 * small
    out[..., 1] *= 1 - .006 * big + .022 * small
    out[..., 2] *= 1 - .012 * big + .022 * small
    out[..., :3] = np.clip(out[..., :3], 0, 1)

    def flush(co, lo, hi):
        d = (hi.z - lo.z)
        z = (co.z - lo.z) / d
        front = co.y < (lo.y + hi.y) / 2 - .03
        nose = math.exp(-((z - .40) / .07) ** 2 - (co.x / .022) ** 2)
        cheek = math.exp(-((z - .37) / .09) ** 2 - ((abs(co.x) - .045) / .02) ** 2)
        return (nose + cheek * .85) if front else 0.0

    return head_paint(out, body, flush, (1.04, .9, .88))


def skin_normal(a, seed):
    """pores and fine creases taken from the colour texture plus noise"""
    rng = np.random.default_rng(seed)
    h, w = a.shape[:2]
    lm = lum(a[..., :3])
    blur = lm.copy()
    for _ in range(3):
        blur = (blur + np.roll(blur, 1, 0) + np.roll(blur, -1, 0) + np.roll(blur, 1, 1) + np.roll(blur, -1, 1)) / 5
    height = (lm - blur) * 3.0 + value_noise((h, w), 3, rng) * .10
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * .5
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * .5
    n = np.stack((-dx, -dy, np.ones_like(dx)), axis=2)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    out = np.ones((h, w, 4), np.float32)
    out[..., :3] = n * .5 + .5
    return out


def catchlight(a):
    """a small window reflection on each iris (UV position of the pupils in the MakeHuman eye texture)"""
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    a = a.copy()
    a[..., :3] *= .9
    for cx, cy in ((.707, .704), (.291, .290)):
        for dx, dy, r, k in ((.022, .024, .0125, .95), (-.018, -.02, .006, .45)):
            d = np.hypot(xx / w - cx - dx, yy / h - cy - dy)
            m = (np.clip((r - d) / (r * .45), 0, 1) * k)[..., None].astype(np.float32)
            a[..., :3] = a[..., :3] * (1 - m) + m
    return a


def srgb_to_linear(c):
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def lod_vertex_colors(lod, textures):
    """LOD1: colours baked into vertices, three materials only (cloth, hair, skin), so it is cheap to draw"""
    me = lod.data
    uv = me.uv_layers.active.data
    names = [m.name for m in me.materials]
    cols = np.ones((len(me.loops), 4), np.float32)
    kind, drop = [], []
    coarse = {n: block_mean(textures[n]) for n in names if not n.endswith(('_skin', '_eyes', '_hair'))}
    # decimation swallows the eyeballs, so darken the skin around them instead
    eyes = [me.vertices[i].co.copy() for p in me.polygons if names[p.material_index].endswith('_eyes') for i in p.vertices]
    centres = [sum(side, V()) / len(side) for side in ([c for c in eyes if c.x > 0], [c for c in eyes if c.x < 0]) if side]
    for p in me.polygons:
        nm = names[p.material_index]
        tex = coarse.get(nm, textures[nm])
        h, w = tex.shape[:2]
        pts = np.array([tuple(uv[i].uv) for i in p.loop_indices], np.float32)
        mid = pts.mean(0)
        inner = np.concatenate([pts * .7 + mid * .3, mid[None, :], (pts + np.roll(pts, 1, 0)) * .25 + mid * .5])
        ix = np.clip((inner[:, 0] % 1.0 * w).astype(int), 0, w - 1)
        iy = np.clip((inner[:, 1] % 1.0 * h).astype(int), 0, h - 1)
        sm = tex[iy, ix]
        k = 'hair' if nm.endswith('_hair') else 'skin' if nm.endswith(('_skin', '_eyes')) else 'cloth'
        if k == 'hair':
            op = sm[:, 3] > .32
            if op.mean() < .35:
                drop.append(p.index)
                kind.append(k)
                continue
            col = sm[op][:, :3].mean(0)
        else:
            col = sm[:, :3].mean(0)
        if nm.endswith('_eyes'):
            col = np.array((.30, .22, .19), np.float32)
        for j, li in enumerate(p.loop_indices):
            c = col
            if k != 'hair' and not nm.endswith('_eyes'):
                q = pts[j] * .8 + mid * .2
                c = (col + tex[min(h - 1, int(q[1] % 1.0 * h)), min(w - 1, int(q[0] % 1.0 * w)), :3]) / 2
            if k == 'skin' and centres:
                d = min((me.vertices[me.loops[li].vertex_index].co - e).length for e in centres)
                c = c * (.55 + .45 * min(1.0, max(0.0, (d - .012) / .016)))
            cols[li, :3] = srgb_to_linear(c)
        kind.append(k)
    attr = me.color_attributes.new('Color', 'FLOAT_COLOR', 'CORNER')
    attr.data.foreach_set('color', cols.ravel())
    me.color_attributes.active_color = attr
    me.materials.clear()
    order = ['cloth', 'hair', 'skin']
    for k in order:
        m = material(lod.name[:-5] + '_lod' + k, rough=.85 if k != 'skin' else .6, spec=.2)
        nt = m.node_tree
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        vc = nt.nodes.new('ShaderNodeVertexColor')
        vc.layer_name = 'Color'
        nt.links.new(vc.outputs['Color'], bsdf.inputs['Base Color'])
        m.use_backface_culling = False
        me.materials.append(m)
    for p in me.polygons:
        p.material_index = order.index(kind[p.index])
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in drop], context='FACES')
    bm.to_mesh(me)
    bm.free()


def tuck_under(low, top):
    """pull the waistband inwards where the shirt covers it, so it cannot show through"""
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([v.co.copy() for v in top.data.vertices], [list(p.vertices) for p in top.data.polygons])
    normals = [v.normal.copy() for v in low.data.vertices]
    for v, n in zip(low.data.vertices, normals):
        hit = tree.find_nearest(v.co, .045)
        if hit[0] is not None and hit[3] < .045 and tree.ray_cast(v.co - n * .03, n, .09)[0] is not None:
            over = (v.co - hit[0]).dot(hit[1])
            v.co = v.co - n * max(0.0, over + .012)


def block_mean(a, size=48):
    """coarse, background-free version of a texture: the average fabric colour around each point"""
    h, w = a.shape[:2]
    k = max(1, min(h, w) // size)
    h2, w2 = h // k, w // k
    b = a[:h2 * k, :w2 * k].reshape(h2, k, w2, k, 4)
    weight = (lum(b[..., :3]) > .02).astype(np.float32)[..., None] * b[..., 3:4]
    tot = weight.sum((1, 3))
    col = (b[..., :3] * weight).sum((1, 3)) / np.maximum(tot, 1e-5)
    out = np.ones((h2, w2, 4), np.float32)
    out[..., :3] = col
    return out


def soften_shoulders(ob):
    """wider weight falloff around the shoulder so sleeves do not fold into a corner when arms hang"""
    names = {g.index: g.name for g in ob.vertex_groups}
    want = ('upperarm_', 'clavicle_', 'spine_03')
    me = ob.data
    W = [{names[e.group]: e.weight for e in v.groups} for v in me.vertices]
    region = [any(k.startswith(('upperarm_', 'clavicle_')) and w > .03 for k, w in d.items()) for d in W]
    nb = [[] for _ in me.vertices]
    for e in me.edges:
        a, b = e.vertices
        nb[a].append(b)
        nb[b].append(a)
    for _ in range(14):
        new = []
        for i, d in enumerate(W):
            if not region[i] or not nb[i]:
                new.append(d)
                continue
            own = sum(w for k, w in d.items() if k.startswith(want))
            acc = {}
            for j in nb[i]:
                for k, w in W[j].items():
                    if k.startswith(want):
                        acc[k] = acc.get(k, 0) + w
            tot = sum(acc.values())
            if tot <= 0:
                new.append(d)
                continue
            nd = dict(d)
            for k in set(list(acc) + [k for k in d if k.startswith(want)]):
                nd[k] = .5 * d.get(k, 0) + .5 * acc.get(k, 0) / tot * own
            new.append(nd)
        W = new
    for i, d in enumerate(W):
        if region[i]:
            for k, w in d.items():
                if k.startswith(want):
                    g = ob.vertex_groups.get(k) or ob.vertex_groups.new(name=k)
                    g.add([i], w, 'REPLACE')


def shoulder_corrective(obs, rig, iterations=25):
    """The assets are modelled in an A-pose; with the arms hanging the shoulder cap would stick out as a
    corner. Smooth it in the arms-down pose and carry the change back into the rest mesh."""
    R = A.Rig(rig)
    f = C.Clips(R, {}, MOCAP).stand()
    D, _ = R.solve(f)
    M = {}
    for b in R.head:
        M[b] = Matrix.Translation(R.lastP[b]) @ D[b].to_matrix().to_4x4() @ Matrix.Translation(-R.head[b])
    for ob in obs:
        me = ob.data
        names = {g.index: g.name for g in ob.vertex_groups}
        mats, pos, amount = [], [], []
        for v in me.vertices:
            acc = Matrix(((0,) * 4,) * 4)
            tot, sh = 0.0, 0.0
            for e in v.groups:
                n = names.get(e.group)
                if n in M and e.weight > 0:
                    acc += M[n] * e.weight
                    tot += e.weight
                    if n.startswith(('upperarm_', 'clavicle_')):
                        sh += e.weight
            m = acc * (1.0 / tot) if tot > 0 else Matrix.Identity(4)
            mats.append(m)
            p = m @ v.co
            pos.append(p)
            s_l = R.lastP['upperarm_l']
            high = min(1.0, max(0.0, (p.z - (s_l.z - .11)) / .06))
            amount.append(min(1.0, sh * 2.5) * high)
        nb = [[] for _ in me.vertices]
        for e in me.edges:
            a, b = e.vertices
            nb[a].append(b)
            nb[b].append(a)
        start = [p.copy() for p in pos]
        for it in range(iterations):
            k = .55 if it % 2 == 0 else -.35  # Taubin: smooths without shrinking much
            pos = [p if amount[i] <= 0 or not nb[i] else
                   p.lerp(sum((pos[j] for j in nb[i]), V()) / len(nb[i]), k * amount[i])
                   for i, p in enumerate(pos)]
        for i, v in enumerate(me.vertices):
            if amount[i] > 0 and (pos[i] - start[i]).length > 1e-5:
                v.co = mats[i].inverted_safe() @ pos[i]


def hide_covered(body, clothes):
    """delete skin that is fully covered by garments: no poke-through in motion and fewer triangles"""
    from mathutils.bvhtree import BVHTree
    trees = [BVHTree.FromPolygons([v.co.copy() for v in o.data.vertices], [list(p.vertices) for p in o.data.polygons])
             for o in clothes]
    names = {g.index: g.name for g in body.vertex_groups}
    me = body.data
    normals = [v.normal.copy() for v in me.vertices]
    cov = []
    for v in me.vertices:
        w = sum(e.weight for e in v.groups
                if names.get(e.group, '').startswith(('spine', 'pelvis', 'clavicle', 'upperarm', 'lowerarm', 'thigh', 'calf')))
        n = normals[v.index]
        hit = False
        if w > .5:
            for t in trees:
                # start slightly inside the skin so garments the skin already pokes through count too
                if t.ray_cast(v.co - n * .015, n, .065)[0] is not None:
                    hit = True
                    break
        cov.append(hit)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    # skin under a garment that survives (next to openings) is tucked inwards so it cannot poke through
    raw = list(cov)
    for i, v in enumerate(me.vertices):
        if raw[i]:
            v.co = v.co - normals[i] * .011
    bm.free()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    for _ in range(3):  # erode so nothing disappears next to a hem, sleeve or neckline
        cov = [c and all(cov[e.other_vert(bm.verts[i]).index] for e in bm.verts[i].link_edges)
               for i, c in enumerate(cov)]
    doomed = [f for f in bm.faces if all(cov[v.index] for v in f.verts)]
    bmesh.ops.delete(bm, geom=doomed, context='FACES')
    bm.to_mesh(me)
    bm.free()


# ---------------------------------------------------------------- materials
def material(name, color=None, normal=None, rough=.8, alpha=False, spec=.35, base=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = 0
    bsdf.inputs['Specular IOR Level'].default_value = spec
    if base:
        bsdf.inputs['Base Color'].default_value = base
    if color is not None:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = color
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        if alpha:
            nt.links.new(tex.outputs['Alpha'], bsdf.inputs['Alpha'])
    if normal is not None:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = normal
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(tex.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    m.use_backface_culling = name.endswith(('_skin', '_eyes'))
    return m


def set_material(ob, m):
    ob.data.materials.clear()
    ob.data.materials.append(m)
    for p in ob.data.polygons:
        p.material_index = 0


# ---------------------------------------------------------------- build
def tri_count(ob):
    ob.data.calc_loop_triangles()
    return len(ob.data.loop_triangles)


def activate(ob):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def bake_modifiers(ob):
    activate(ob)
    if ob.data.shape_keys:
        bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
    for m in list(ob.modifiers):
        if m.type != 'ARMATURE':
            bpy.ops.object.modifier_apply(modifier=m.name)


def decimate(ob, target, protect=None):
    n = tri_count(ob)
    if n <= target * 1.05:
        return
    activate(ob)
    mod = ob.modifiers.new('dec', 'DECIMATE')
    mod.ratio = target / n
    mod.use_collapse_triangulate = True
    mod.use_symmetry = False
    if protect:
        mod.vertex_group = protect
        mod.invert_vertex_group = True
        mod.vertex_group_factor = 3.0
    bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=0)
    bpy.ops.object.modifier_apply(modifier=mod.name)


def build(name):
    spec = SPECS[name]
    clear()
    player = name == 'player'
    d = TargetService.get_default_macro_info_dict()
    d.update(spec['macro'])
    d['race'] = dict(caucasian=1.0, asian=0.0, african=0.0)
    body = HumanService.create_human(macro_detail_dict=d)
    # rysy charakterystyczne: {'nose/nose-scale-horiz-incr': waga} z zestawu MPFB
    for t, w in spec.get('targets', {}).items():
        TargetService.load_target(body, os.path.join(LocationService.get_mpfb_data('targets'), t + '.target.gz'), weight=w)
    rig = HumanService.add_builtin_rig(body, 'game_engine')

    items = {}

    def add(key, folder, kind, asset_name=None):
        an = asset_name or os.path.basename(folder)
        f = asset('%s/%s.mhclo' % (folder, an))
        o = HumanService.add_mhclo_asset(f, body, asset_type=kind, subdiv_levels=0, material_type='NONE')
        items[key] = (o, f)
        return o

    add('eyes', 'eyes/low-poly', 'Eyes')
    add('brows', 'eyebrows/' + spec['brows'], 'Eyebrows')
    add('lashes', 'eyelashes/eyelashes01', 'Eyelashes')
    if spec.get('hair'):
        add('hair', 'hair/' + spec['hair']['asset'], 'Hair')
    for i, c in enumerate(spec['clothes']):
        add('cl%d' % i, 'clothes/' + c['asset'], 'Clothes')

    meshes = [body] + [o for o, _ in items.values()]
    for o in meshes:
        bake_modifiers(o)

    # ---- size: feet on the ground, requested height
    def zrange():
        zs = [v.co.z for o in meshes for v in o.data.vertices]
        return min(zs), max(zs)

    sole, _ = zrange()
    bz = [v.co.z for v in body.data.vertices]
    skin_top = max(bz)
    s = spec['height'] / (skin_top - sole)
    T = Matrix.Scale(s, 4) @ Matrix.Translation((0, 0, -sole))
    for o in meshes + [rig]:
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
    for o in meshes:
        o.data.transform(T)
    rig.data.transform(T)
    for o in meshes:
        o.parent = rig
    height = spec['height']

    hide_covered(body, [o for k, (o, _) in items.items() if k.startswith('cl')])
    tags = {c['tag']: items['cl%d' % i][0] for i, c in enumerate(spec['clothes'])}
    for low in ('trousers', 'shorts', 'skirt'):
        if low in tags and 'top' in tags:
            tuck_under(tags[low], tags['top'])
    if 'trousers' in tags:
        for k in ('shoes', 'sneakers'):
            if k in tags:  # socks and shoe collars stay inside the trouser leg
                tuck_under(tags[k], tags['trousers'])
    soften_shoulders(body)
    for key, (o, _) in items.items():
        if key.startswith('cl'):
            soften_shoulders(o)
    shoulder_corrective([body] + [o for k, (o, _) in items.items() if k.startswith('cl')], rig)

    # ---- textures + materials
    tsize = 2048 if player else 1024
    csize = 1024 if player else 768
    textures = {}
    skin = mh_textures(asset('skins/%s/%s.mhmat' % (spec['skin'], spec['skin'])))
    seed = sum(map(ord, name))
    a = load_tex(skin['diffuse'], tsize)
    a = skin_detail(a, body, seed)
    if spec.get('tan'):
        a[..., :3] *= np.array((1.0, 1 - .07 * spec['tan'], 1 - .15 * spec['tan']), np.float32)
    if spec.get('flush'):  # rumiane policzki i czubek nosa
        def red(co, lo, hi):
            z = lo.z + (hi.z - lo.z) * .40
            c = math.exp(-((abs(co.x) - .038) / .017) ** 2 - ((co.z - z) / .019) ** 2) * (co.y < (lo.y + hi.y) / 2)
            n = math.exp(-(co.x / .013) ** 2 - ((co.z - z) / .012) ** 2) * (co.y < lo.y + .02)
            return min(1, c + n)
        k = spec['flush']
        a = head_paint(a, body, red, (1 + .08 * k, 1 - .30 * k, 1 - .27 * k))
    if spec.get('stubble'):
        a = stubble(a, body, spec['stubble'])
    a[..., 3] = 1
    half = a[::2, ::2]
    textures[name + '_skin'] = a
    set_material(body, material(name + '_skin', make_image(name + '_skin', a),
                                make_image(name + '_skin_n', skin_normal(half, seed), data=True), rough=.52, spec=.42))

    def tex_material(key, ob, mhclo, tag, size, rough, alpha=False, recolors=(), normal=True, spec_=.3, mh=None):
        mh = mh or mhclo_material(mhclo)
        tx = mh_textures(mh)
        a = load_tex(tx['diffuse'], size)
        if tag == 'brows':
            a[..., 3] = np.clip(a[..., 3] * 1.8, 0, 1)
        for rc in recolors:
            region = rc.get('region')
            mask = region_mask(ob, a.shape[1], a.shape[0], region, height) if region else None
            if rc.get('cut'):
                uv, me = ob.data.uv_layers.active.data, ob.data
                tris = []
                for p in me.polygons:
                    if (p.center.z > rc['cut'][0] * height) == (rc['cut'][1] == 'above'):
                        pts = [tuple(uv[i].uv) for i in p.loop_indices]
                        tris += [(pts[0], pts[i], pts[i + 1]) for i in range(1, len(pts) - 1)]
                mask = raster_mask(tris, a.shape[1], a.shape[0])
            if rc.get('pattern'):
                a = E.pattern(a, rc['pattern'], rc['color'], rc.get('color2'), mask)
            else:
                a = recolor(a, rc['color'], mask, rc.get('detail', 1.0), rc.get('logo', False))
        nm = None
        if normal and 'normal' in tx:
            nm = make_image(name + '_' + tag + '_n', load_tex(tx['normal'], size if player else 384 if size > 512 else 256, data=True), data=True)
        if not alpha:
            a[..., 3] = 1
        if tag == 'eyes':
            a = catchlight(a)
        textures[name + '_' + tag] = a
        set_material(ob, material(name + '_' + tag, make_image(name + '_' + tag, a), nm, rough, alpha, spec_))

    eo, ef = items['eyes']
    tex_material('eyes', eo, ef, 'eyes', 256, .18, mh=asset('eyes/materials/%s.mhmat' % spec['eyes']), normal=False, spec_=.5)
    hair_col = spec.get('hair', {}).get('color') or spec.get('brow_color')
    for key, tag in (('brows', 'brows'), ('lashes', 'lashes')):
        o, f = items[key]
        rc = [dict(color=spec.get('brow_color', hair_col), detail=.6)] if key == 'brows' else []
        tex_material(key, o, f, tag, 512, .8, alpha=True, recolors=rc, normal=False, spec_=.1)
    if 'hair' in items:
        o, f = items['hair']
        rc = [dict(color=hair_col, detail=.9)] if hair_col else []
        tex_material('hair', o, f, 'hair', 1024 if player else 512, spec['hair'].get('rough', .55), alpha=True, recolors=rc, normal=False,
                     spec_=.25)
    for i, c in enumerate(spec['clothes']):
        o, f = items['cl%d' % i]
        mh = asset(c['material']) if c.get('material') else None
        tex_material('cl%d' % i, o, f, c['tag'], c.get('size', csize), c.get('rough', .86),
                     alpha=c.get('alpha', False), recolors=c.get('recolor', ()), normal=c.get('normal', True),
                     spec_=c.get('spec', .2), mh=mh)

    # ---- own extras (headscarf, bag)
    extras = []
    if spec.get('headscarf'):
        extras.append(E.headscarf(name, body, rig, items.get('hair', (None,))[0], spec['headscarf'], material, make_image))
    if spec.get('moustache'):
        extras.append(E.moustache(name, body, rig, spec['moustache'], material, make_image))
    if spec.get('bag'):
        extras.append(E.bag(name, rig, spec['bag'], material, make_image))
    if 'hair' in items and spec.get('hair', {}).get('clip'):
        E.clip_hair_under_hat(items['hair'][0], items['cl%d' % spec['hair']['clip']][0])
    meshes += extras

    # ---- polygon budget
    if not player:
        budgets = spec.get('budget', {})
        decimate(body, budgets.get('body', 7200))
        for key, (o, _) in items.items():
            if key.startswith('cl'):
                i = int(key[2:])
                decimate(o, spec['clothes'][i].get('tris', 2400))
            elif key == 'hair':
                decimate(o, budgets.get('hair', 2200))
            elif key == 'brows':
                decimate(o, 120)
            elif key == 'lashes':
                decimate(o, 200)

    # ---- join
    bones = {b.name for b in rig.data.bones}
    for o in meshes:
        if o.data.uv_layers:
            o.data.uv_layers.active.name = 'UVMap'
            for l in [l for l in o.data.uv_layers if l.name != 'UVMap']:
                o.data.uv_layers.remove(l)
        for attr in list(o.data.color_attributes):
            o.data.color_attributes.remove(attr)
        for g in list(o.vertex_groups):
            if g.name not in bones:
                o.vertex_groups.remove(g)
        for m in list(o.modifiers):
            o.modifiers.remove(m)
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    body.name = body.data.name = name
    rig.name = name + '_rig'
    mod = body.modifiers.new('Armature', 'ARMATURE')
    mod.object = rig
    body.parent = rig
    activate(body)
    bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
    bpy.ops.object.shade_smooth()

    # extras made their own images
    for m in body.data.materials:
        if m.name not in textures:
            img = next(n.image for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and not n.image.name.endswith('_n'))
            textures[m.name] = pixels(img)

    # ---- LOD1
    lod = body.copy()
    lod.data = body.data.copy()
    lod.name = lod.data.name = name + '_lod1'
    bpy.context.collection.objects.link(lod)
    drop = {i for i, m in enumerate(lod.data.materials) if m.name.endswith(('_brows', '_lashes'))}
    bm = bmesh.new()
    bm.from_mesh(lod.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in drop], context='FACES')
    bm.to_mesh(lod.data)
    bm.free()
    lod_vertex_colors(lod, textures)
    decimate(lod, 3000)

    # ---- animation
    meta_clips = animate(name, spec, rig)

    # ---- export
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    glb = os.path.join(OUT, name + '.glb')
    export(glb, spec)
    patch_glb(glb)
    subprocess.run(['node', os.path.join(HERE, 'people_pack.mjs'), glb], check=True, cwd=ROOT)
    info = dict(file=name + '.glb', height=round(height, 3), lod0=name, lod1=name + '_lod1',
                triangles=tri_count(body), trianglesLod1=tri_count(lod), bytes=os.path.getsize(glb),
                eyeHeight=round(height - .115, 3), clips=meta_clips)
    if player:
        info['steeringWheel'] = dict(
            note='hand targets of drive_* clips, three.js character space (x left, y up, z forward)',
            center=[0, C.WHEEL['center'][2], C.WHEEL['center'][1]], radius=C.WHEEL['radius'],
            tiltDeg=C.WHEEL['tilt_deg'], hipHeight=.5)
    else:
        info.update(role=spec['role'])
        if spec.get('bag'):
            info['bag'] = True
        if spec.get('special'):  # postacie z misji: poza tłumem (crowd.js)
            info['special'] = True
    json.dump(info, open(os.path.join(WORK, name + '.json'), 'w'), indent=1)
    print('BUILT', name, info['triangles'], info['trianglesLod1'], info['bytes'])


def animate(name, spec, rig):
    R = A.Rig(rig)
    clips = C.Clips(R, spec.get('style', {}), MOCAP)
    names = C.PLAYER_CLIPS if name == 'player' else C.PED_CLIPS
    rig.animation_data_create()
    for pb in rig.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    meta = {}
    for clip in names:
        frames, info = clips.build(clip)
        loop = info['loop']
        # long, slow pedestrian loops are keyed at 15 fps to keep the files small
        step = 2 if name != 'player' and clip in ('idle', 'talk', 'sit_bench') else 1
        length = len(frames)
        frames = frames[::step]
        quats, locs, prev = {}, [], {}
        for f in frames:
            D, pel = R.solve(f)
            basis, loc = R.basis(D, pel)
            locs.append(loc)
            for b, q in basis.items():
                if b in prev and prev[b].dot(q) < 0:
                    q.negate()
                prev[b] = q
                quats.setdefault(b, []).append(q.copy())
        if loop:  # close the loop: repeat the first frame
            locs.append(locs[0])
            for b, qs in quats.items():
                q0 = qs[0].copy()
                if qs[-1].dot(q0) < 0:
                    q0.negate()
                qs.append(q0)
        n = len(locs)
        act = bpy.data.actions.new(clip)
        slot = act.slots.new(id_type='OBJECT', name=rig.name)
        layer = act.layers.new('base')
        strip = layer.strips.new(type='KEYFRAME')
        bag = strip.channelbag(slot, ensure=True)

        times = [i * step for i in range(n)]
        if loop:
            times[-1] = length

        def curve(path, index, values, const):
            fc = bag.fcurves.new(path, index=index)
            idx = [0, len(values) - 1] if const else range(len(values))
            co = []
            for i in idx:
                co += [float(times[i]), values[i]]
            fc.keyframe_points.add(len(co) // 2)
            fc.keyframe_points.foreach_set('co', co)
            for k in fc.keyframe_points:
                k.interpolation = 'LINEAR'
            fc.update()

        for b, qs in quats.items():
            if b == 'Root':
                continue
            const = all(max(abs(q[i] - qs[0][i]) for i in range(4)) < 2e-4 for q in qs)
            for i in range(4):
                curve('pose.bones["%s"].rotation_quaternion' % b, i, [q[i] for q in qs], const)
        for i in range(3):
            curve('pose.bones["pelvis"].location', i, [p[i] for p in locs], False)
        tr = rig.animation_data.nla_tracks.new()
        tr.name = clip
        st = tr.strips.new(clip, 0, act)
        st.name = clip
        tr.mute = False
        m = dict(duration=round(times[-1] / A.FPS, 4), loop=loop, speed=info.get('speed', 0))
        for k, v in info.items():
            if k not in m:
                m[k] = [round(x, 3) for x in v] if isinstance(v, list) and k == 'contacts' else v
        meta[clip] = m
    rig.animation_data.action = None
    return meta


def export(path, spec):
    bpy.context.scene.render.fps = A.FPS
    bpy.ops.export_scene.gltf(
        filepath=path, export_format='GLB', export_yup=True, export_apply=False,
        export_image_format='WEBP', export_image_quality=spec.get('quality', 80),
        export_animations=True, export_animation_mode='NLA_TRACKS', export_force_sampling=False,
        export_skins=True, export_morph=False, export_texcoords=True, export_normals=True,
        export_tangents=False, export_extras=False, export_cameras=False, export_lights=False,
        export_def_bones=False, export_influence_nb=4)


def patch_glb(path):
    """alpha modes the Blender exporter cannot express reliably"""
    data = open(path, 'rb').read()
    n = struct.unpack_from('<I', data, 12)[0]
    j = json.loads(data[20:20 + n])
    rest = data[20 + n:]
    for m in j.get('materials', []):
        nm = m.get('name', '')
        m.pop('extensions', None)
        if nm.endswith('_hair'):
            m.update(alphaMode='MASK', alphaCutoff=.32, doubleSided=True)
        elif nm.endswith(('_brows', '_lashes')):
            m.update(alphaMode='BLEND', doubleSided=True)
            m.pop('alphaCutoff', None)
        elif m.get('alphaMode') == 'BLEND':
            m.update(alphaMode='MASK', alphaCutoff=.4, doubleSided=True)
    j.pop('extensionsUsed', None) if False else None
    used = json.dumps(j.get('materials', []))
    if 'extensionsUsed' in j:
        j['extensionsUsed'] = [e for e in j['extensionsUsed'] if not e.startswith('KHR_materials_') or e in used]
        if not j['extensionsUsed']:
            del j['extensionsUsed']
    js = json.dumps(j, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + len(rest)) + struct.pack('<II', len(js), 0x4E4F534A) + js + rest
    open(path, 'wb').write(out)


def manifest():
    chars = []
    for name in SPECS:
        p = os.path.join(WORK, name + '.json')
        if os.path.exists(p):
            chars.append(json.load(open(p)))
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(
        fps=30, forward='+Z', units='m',
        notes='Clips are in place. speed = m/s at playback rate 1 (scale timeScale by actualSpeed/speed). '
              'contacts = foot strike times in seconds (left first). lod0/lod1 = node names in the same file; '
              'show only one of them.',
        characters={c['file'][:-4]: c for c in chars}), open(os.path.join(OUT, 'manifest.json'), 'w'), indent=1)


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else list(SPECS)
    for nm in args:
        build(nm)
    manifest()

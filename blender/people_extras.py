"""Own geometry/texture helpers for the village people (headscarf, shopping bag, fabric patterns)."""
import math

import bpy
import bmesh
import numpy as np
from mathutils import Vector as V, Matrix
from mathutils.bvhtree import BVHTree

import people_anim as A
import people_clips as C


def pattern(a, kind, color, color2, mask):
    h, w = a.shape[:2]
    if mask is None:
        mask = np.ones((h, w), bool)
    rng = np.random.default_rng(11)
    lm = a[..., 0] * .299 + a[..., 1] * .587 + a[..., 2] * .114
    sel = mask & (lm > .01) & (a[..., 3] > .5)
    med = float(np.median(lm[sel])) if sel.any() else .5
    shade = np.clip(lm / max(med, .02), .5, 1.6)
    shade = 1 + (shade - 1) * .45
    col = np.empty((h, w, 3), np.float32)
    col[:] = color
    if kind == 'floral':
        yy, xx = np.mgrid[0:h, 0:w]
        cell = max(12, w // 28)
        for gy in range(0, h, cell):
            for gx in range(0, w, cell):
                cx, cy = gx + rng.uniform(.2, .8) * cell, gy + rng.uniform(.2, .8) * cell
                r = cell * rng.uniform(.2, .34)
                x0, x1 = max(0, int(cx - r - 1)), min(w, int(cx + r + 2))
                y0, y1 = max(0, int(cy - r - 1)), min(h, int(cy + r + 2))
                if x1 <= x0 or y1 <= y0:
                    continue
                dx, dy = xx[y0:y1, x0:x1] - cx, yy[y0:y1, x0:x1] - cy
                d = np.hypot(dx, dy)
                petal = d < r * (.72 + .28 * np.cos(5 * np.arctan2(dy, dx) + rng.uniform(0, 6)))
                col[y0:y1, x0:x1][petal] = color2
                col[y0:y1, x0:x1][d < r * .25] = (color2[0] * .9, color2[1] * .55, color2[2] * .2)
    else:  # tweed
        noise = rng.uniform(0, 1, (h // 2 + 1, w // 2 + 1))
        noise = np.kron(noise, np.ones((2, 2)))[:h, :w]
        col = np.where(noise[..., None] > .62, np.array(color2, np.float32), col).astype(np.float32)
    weave = 1 + .05 * rng.standard_normal((h, w)).astype(np.float32)
    out = a.copy()
    out[..., :3] = np.where(mask[..., None], np.clip(col * (shade * weave)[..., None], 0, 1), a[..., :3])
    return out


def _head_info(body):
    idx = body.vertex_groups['head'].index
    pts = [v.co for v in body.data.vertices if any(e.group == idx and e.weight > .6 for e in v.groups)]
    lo = V([min(p[i] for p in pts) for i in range(3)])
    hi = V([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def _bvh(ob):
    return BVHTree.FromPolygons([v.co.copy() for v in ob.data.vertices],
                                [list(p.vertices) for p in ob.data.polygons])


def clip_hair_under_hat(hair, hat):
    """pull hair vertices that stick out of the hat back inside it"""
    tree = _bvh(hat)
    zs = [v.co.z for v in hat.data.vertices]
    ys = [v.co.y for v in hat.data.vertices]
    c = V((0, sum(ys) / len(ys), min(zs) - .02))
    brim = min(zs)
    for v in hair.data.vertices:
        if v.co.z < brim + .025:
            continue
        d = v.co - c
        L = d.length
        d.normalize()
        hit = tree.ray_cast(c, d, .4)
        if hit[0] is not None and L > hit[3] - .006:
            v.co = c + d * max(.05, hit[3] - .006)


def _finish(ob, rig, weights):
    bpy.context.collection.objects.link(ob)
    for bone, lst in weights.items():
        g = ob.vertex_groups.new(name=bone)
        for i, w in lst:
            g.add([i], w, 'REPLACE')
    ob.parent = rig
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def headscarf(name, body, rig, hair, cfg, material, make_image):
    lo, hi = _head_info(body)
    c = (lo + hi) / 2
    rx_, ry_, rz_ = (hi.x - lo.x) / 2, (hi.y - lo.y) / 2, (hi.z - lo.z) / 2
    c = V((0, c.y + ry_ * .10, c.z + rz_ * .02))
    tree = _bvh(body)
    brow_z = c.z + rz_ * .36
    NU, NV = 48, 30
    rad_ = np.zeros((NV + 1, NU))
    dirs = []
    for j in range(NV + 1):
        el = -math.pi * .40 + (math.pi * .90) * j / NV
        row = []
        for i in range(NU):
            az = 2 * math.pi * i / NU  # 0 = front (-Y)
            d = V((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
            row.append(d)
            far, o, travelled = 0.0, c.copy(), 0.0
            for _ in range(6):
                hit = tree.ray_cast(o, d, .25)
                if hit[0] is None:
                    break
                travelled += hit[3] + 1e-4
                if travelled < max(rx_, ry_) * 1.35:
                    far = travelled
                o = hit[0] + d * 1e-4
            rad_[j, i] = far
        dirs.append(row)
    ref = np.where(rad_ > 0, rad_, rx_)
    sm = ref.copy()
    for _ in range(5):
        sm = (sm * 2 + np.roll(sm, 1, 1) + np.roll(sm, -1, 1) +
              np.vstack([sm[:1], sm[:-1]]) + np.vstack([sm[1:], sm[-1:]])) / 6
        sm = np.maximum(sm, ref - .004)
    sm += .010
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new('UVMap')
    grid, neck = [], []
    for j in range(NV + 1):
        row = []
        for i in range(NU):
            d = dirs[j][i]
            fold = .0025 * math.sin(i * 1.9 + j * .7) * (1 - j / NV)
            p = c + d * (float(sm[j, i]) + fold)
            row.append(bm.verts.new(p))
        grid.append(row)
    for j in range(NV):
        for i in range(NU):
            q = [grid[j][i], grid[j][(i + 1) % NU], grid[j + 1][(i + 1) % NU], grid[j + 1][i]]
            m = sum((v.co for v in q), V()) / 4
            front = m.y < c.y - ry_ * .12
            chin_z = c.z - rz_ * 1.0
            half = (brow_z + .022 - chin_z) / 2
            if front and (m.x / (rx_ * .93)) ** 2 + ((m.z - chin_z - half) / half) ** 2 < 1:
                continue
            f = bm.faces.new(q)
            for k, l in enumerate(f.loops):
                ii = i + (1 if k in (1, 2) else 0)
                jj = j + (1 if k in (2, 3) else 0)
                l[uvl].uv = (ii / NU * 2.0, jj / NV)
    # round off the stair steps of the face opening
    chin_z = c.z - rz_ * 1.0
    half = (brow_z + .022 - chin_z) / 2
    for v in bm.verts:
        if v.is_boundary and v.co.y < c.y - ry_ * .1 and v.co.z < brow_z + .05:
            u, w = v.co.x / (rx_ * .93), (v.co.z - chin_z - half) / half
            k = math.hypot(u, w)
            if .7 < k < 1.35:
                v.co.x = u / k * rx_ * .93
                v.co.z = chin_z + half + w / k * half
    top = bm.verts.new(c + V((0, 0, float(sm[NV].mean()) + .004)))
    for i in range(NU):
        f = bm.faces.new([grid[NV][i], grid[NV][(i + 1) % NU], top])
        for l, uv in zip(f.loops, ((i / NU * 2, 1), ((i + 1) / NU * 2, 1), ((i + .5) / NU * 2, 1.05))):
            l[uvl].uv = uv

    def tri(pts):
        vs = [bm.verts.new(p) for p in pts]
        f = bm.faces.new(vs)
        for l, uv in zip(f.loops, ((0, .0), (.4, .0), (.2, .35))):
            l[uvl].uv = uv
        return vs

    def surface(d, extra=.0):
        hit = tree.ray_cast(c + d.normalized() * .4, -d.normalized(), .4)
        return (hit[0] if hit[0] is not None else c + d.normalized() * rx_) + d.normalized() * extra

    # knot under the chin with two short ends lying on the neck
    chin = surface(V((0, -.55, -.83)), .012)
    knot = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=.015)
    for v in knot['verts']:
        v.co = V((v.co.x * 1.1, v.co.y * .45, v.co.z * .6)) + chin
    for s in (-1, 1):
        a = chin + V((s * .006, -.004, -.008))
        tri([a, a + V((s * .055, .006, -.075)), a + V((s * .012, -.004, -.095))])
    # the triangular tail over the nape and shoulders
    nl = c + V((-rx_ * .85, ry_ * .55, -rz_ * .55))
    nr = c + V((rx_ * .85, ry_ * .55, -rz_ * .55))
    tip = V((0, c.y + ry_ * 1.12, c.z - rz_ * 1.55))
    mid = V((0, c.y + ry_ * 1.12, c.z - rz_ * .6))
    for t in ([nl, tip, mid], [mid, tip, nr], [nl, mid, V((0, c.y + ry_ * .9, c.z))],
              [mid, nr, V((0, c.y + ry_ * .9, c.z))]):
        tri(t)
    me = bpy.data.meshes.new(name + '_scarf')
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name + '_scarf', me)
    base = np.ones((512, 512, 4), np.float32) * .6
    base[..., 3] = 1
    tex = pattern(base, cfg['pattern'], cfg['color'], cfg['color2'], None)
    m = material(name + '_scarf', make_image(name + '_scarf', tex), rough=.85, spec=.2)
    m.use_backface_culling = False
    me.materials.append(m)
    head_w, neck_w = [], []
    for v in me.vertices:
        t = min(1.0, max(0.0, (v.co.z - (c.z - rz_ * 1.5)) / (rz_ * .8)))
        head_w.append((v.index, t))
        neck_w.append((v.index, 1 - t))
    return _finish(ob, rig, dict(head=head_w, neck_01=neck_w))


def moustache(name, body, rig, cfg, material, make_image):
    """bushy moustache: tapered strands rooted under the nose, combed outwards and drooping at the ends.
    cfg: color, width (half, m), length (m), droop, strands"""
    rng = np.random.default_rng(11)
    lo, hi = _head_info(body)
    front = [v.co for v in body.data.vertices if abs(v.co.x) < .012 and lo.z + (hi.z - lo.z) * .2 < v.co.z < lo.z + (hi.z - lo.z) * .6]
    nose = min(front, key=lambda c: c.y)
    tree = _bvh(body)
    half, length, droop = cfg.get('width', .034), cfg.get('length', .020), cfg.get('droop', .6)

    def skin(x, z):
        hit = tree.ray_cast(V((x, nose.y - .06, z)), V((0, 1, 0)), .2)
        return hit[0] if hit[0] is not None else V((x, nose.y + .02, z))
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new('UVMap')
    n = cfg.get('strands', 230)
    for i in range(n):
        u = (i + rng.random()) / n * 2 - 1
        side, a = math.copysign(1, u), abs(u)
        root = skin(u * half * .86, nose.z - .0125 - .0045 * rng.random() - .0035 * a)
        L = length * (.75 + .45 * a) * rng.uniform(.8, 1.12)
        out = .22 + .95 * a + rng.normal(0, .10)
        pts, p = [], root + V((0, -.001 - .0025 * rng.random(), 0))
        SEG = 4
        for k in range(SEG + 1):
            t = k / SEG
            pts.append(p.copy())
            d = V((side * out * (1 - .35 * t * droop), -.55 * (1 - 1.5 * t), -(.55 + droop * t * (.5 + a)))).normalized()
            p = p + d * (L / SEG)
            on = skin(p.x, p.z)
            p.y = min(p.y, on.y - .0035 * math.sin(math.pi * min(1, .25 + t * .8)) - .0012)
        shade = rng.random()
        rings = []
        for k, q in enumerate(pts):
            r = .00125 * (1 - .78 * (k / SEG) ** 1.6)
            tan = (pts[min(k + 1, SEG)] - pts[max(k - 1, 0)]).normalized()
            b = tan.cross(V((0, 1, 0))).normalized()
            c = tan.cross(b)
            rings.append([bm.verts.new(q + (b * math.cos(g) + c * math.sin(g)) * r) for g in (0, 2.094, 4.189)])
        for k in range(SEG):
            for g in range(3):
                f = bm.faces.new([rings[k][g], rings[k][(g + 1) % 3], rings[k + 1][(g + 1) % 3], rings[k + 1][g]])
                for l, v in zip(f.loops, (k, k, k + 1, k + 1)):
                    l[uvl].uv = (shade, v / SEG)
    bm.normal_update()
    me = bpy.data.meshes.new(name + '_moustache')
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name + '_moustache', me)
    tex = np.ones((64, 64, 4), np.float32)
    tone = (.72 + .5 * rng.random(64))[None, :, None] * np.linspace(.8, 1.12, 64)[:, None, None]
    tex[..., :3] = np.clip(np.array(cfg['color'], np.float32)[None, None, :] * tone, 0, 1)
    m = material(name + '_moustache', make_image(name + '_moustache', tex), rough=.72, spec=.2)
    m.use_backface_culling = False
    me.materials.append(m)
    return _finish(ob, rig, dict(head=[(v.index, 1.0) for v in me.vertices]))


def bag(name, rig, cfg, material, make_image):
    """canvas shopping bag hanging from the right hand"""
    R = A.Rig(rig)
    spec_clips = C.Clips(R, dict(bag=True, stoop=.2), '')
    D, pel = R.solve(spec_clips.idle_frame(0.0))
    hand = R.lastP['hand_r']
    grip = R.lastP['middle_01_r'] + V((0, 0, -.035))
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new('UVMap')

    def quad(pts, u0=0, u1=1):
        f = bm.faces.new([bm.verts.new(p) for p in pts])
        for l, uv in zip(f.loops, ((u0, 0), (u1, 0), (u1, 1), (u0, 1))):
            l[uvl].uv = uv

    top_z, bot_z = grip.z - .11, grip.z - .11 - .28
    cx, cy = grip.x - .035, grip.y

    def ring(t):
        z = bot_z + (top_z - bot_z) * t
        belly = 1 + .25 * math.sin(math.pi * min(1, t * 1.2))
        wx = .045 * belly * (1 - .55 * t * t)
        wy = .135 + .012 * t
        pts = []
        for k in range(16):
            a = 2 * math.pi * k / 16
            ca, sa = math.cos(a), math.sin(a)
            pts.append(V((cx + wx * math.copysign(abs(ca) ** .6, ca), cy + wy * math.copysign(abs(sa) ** .6, sa), z)))
        return pts

    rings = [ring(i / 6) for i in range(7)]
    for i in range(6):
        for k in range(16):
            quad([rings[i][k], rings[i][(k + 1) % 16], rings[i + 1][(k + 1) % 16], rings[i + 1][k]], k / 8, (k + 1) / 8)
    f = bm.faces.new([bm.verts.new(p) for p in rings[0][::-1]])
    for side in (-1, 1):  # two strap handles meeting in the fist
        x = cx + side * .022
        path = [V((x, cy - .075, top_z - .01)), V((x, cy - .06, top_z + .06)), V((grip.x + side * .008, cy - .02, grip.z)),
                V((grip.x + side * .008, cy + .02, grip.z)), V((x, cy + .06, top_z + .06)), V((x, cy + .075, top_z - .01))]
        for a, b in zip(path, path[1:]):
            d = (b - a).normalized()
            u = d.cross(V((1, 0, 0))).normalized() * .006
            w = d.cross(u).normalized() * .006
            corners = [u, w, -u, -w]
            for k in range(4):
                quad([a + corners[k], a + corners[(k + 1) % 4], b + corners[(k + 1) % 4], b + corners[k]])
    inv = D['hand_r'].conjugated()
    rest = R.head['hand_r']
    for v in bm.verts:
        v.co = rest + inv @ (v.co - hand)
    me = bpy.data.meshes.new(name + '_bag')
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name + '_bag', me)
    base = np.ones((256, 256, 4), np.float32) * .6
    base[..., 3] = 1
    col = cfg['color']
    tex = pattern(base, 'tweed', col, [c * 1.22 for c in col], None)
    m = material(name + '_bag', make_image(name + '_bag', tex), rough=.9, spec=.15)
    m.use_backface_culling = False
    me.materials.append(m)
    return _finish(ob, rig, dict(hand_r=[(v.index, 1.0) for v in me.vertices]))

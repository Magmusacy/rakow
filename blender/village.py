"""Village buildings -> game/assets/village_<i>_<j>.glb (300 m tiles), game/world/village.json,
data/build/colliders_village.json. Input: data/build/village_plan.json (tools/village_data.py).

    .venv/bin/python blender/village.py          (pure Python + numpy; no bpy needed, so lib.py is not imported:
                                                  its window helper costs ~270 triangles, far over this budget)
GLB: KHR_mesh_quantization (int16 positions in cm, int8 normals, u8 colours), float UVs in metres,
one primitive per material per tile. Coordinates (x, h, -n).
"""
import json, math, os, random, struct, sys, zlib
import numpy as np
import shapely
from shapely.geometry import Point, Polygon

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
TILE = 300.0
RICH_C, RICH_R = (40.0, 60.0), 330.0
# fold rarely used library materials into close relatives: fewer draw calls per tile
ALIAS = {'plaster_cracked': 'plaster', 'plaster_worn': 'plaster', 'wood_painted': 'wood_planks', 'wood_clean': 'wood_planks', 'stone_blocks': 'concrete'}

_hb = P('game/world/height.bin')
if os.path.exists(_hb) and os.path.getsize(_hb) == 1801 * 1801 * 2:
    GRID = np.fromfile(_hb, '<u2').reshape(1801, 1801).astype(np.float32)[::-1] / 1000 - 10
else:
    GRID = np.load(P('data/build/dtm.npy'))[::-1]


def ground(x, n):
    fx, fy = min(max(x + 900, 0), 1799.99), min(max(n + 900, 0), 1799.99)
    j, i = int(fx), int(fy)
    tx, ty = fx - j, fy - i
    return float((GRID[i, j] * (1 - tx) + GRID[i, j + 1] * tx) * (1 - ty) + (GRID[i + 1, j] * (1 - tx) + GRID[i + 1, j + 1] * tx) * ty)


def lin(c):
    if isinstance(c, str):
        c = tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


# textured "tint" materials are shown as albedo ~= vertex * 0.68 (texture mean 0.577 * 1.18); compensate
_tint = {k for k, v in json.load(open(P('game/assets/tex/materials.json'))).items() if v.get('tint')}


def col(mat, c, k=1.0):
    g = (1.3 if mat in _tint else 1.0) * k
    return tuple(min(1.0, v * g) for v in lin(c))


def vnoise(x, y, z):
    return 0.6 * math.sin(x * 0.83 + 2.1 * math.sin(y * 0.57 + z)) * math.cos(y * 0.71 - z * 1.3) + 0.4 * math.sin((x + y) * 2.3 + z * 3.1)


WHITE = (0.9, 0.9, 0.88)


class Mesh:
    def __init__(self):
        self.m = {}          # mat -> [pos, nrm, uv, col, idx, lookup]
        self.tris = 0

    def face(self, pts, mat, cols, uv=None):
        """planar convex polygon, CCW seen from the visible side; pts in (x, n, h)"""
        mat = ALIAS.get(mat, mat)
        nx = ny = nz = 0.0
        for k in range(len(pts)):          # Newell
            a, b = pts[k], pts[(k + 1) % len(pts)]
            nx += (a[1] - b[1]) * (a[2] + b[2])
            ny += (a[2] - b[2]) * (a[0] + b[0])
            nz += (a[0] - b[0]) * (a[1] + b[1])
        L = math.sqrt(nx * nx + ny * ny + nz * nz)
        if L < 2e-6:
            return
        nx, ny, nz = nx / L, ny / L, nz / L
        if isinstance(cols[0], float):
            cols = [cols] * len(pts)
        if uv is None:
            if abs(nz) > 0.999:
                uv = [(p[0], p[1]) for p in pts]
            else:
                h = math.hypot(nx, ny)
                ux, uy = -ny / h, nx / h
                wx, wy, wz = -nz * uy, nz * ux, nx * uy - ny * ux
                uv = [(p[0] * ux + p[1] * uy, p[0] * wx + p[1] * wy + p[2] * wz) for p in pts]
        d = self.m.get(mat)
        if d is None:
            d = self.m[mat] = [[], [], [], [], [], {}]
        ids = []
        nb = (int(round(nx * 127)), int(round(nz * 127)), int(round(-ny * 127)))
        for p, c, t in zip(pts, cols, uv):
            key = (int(round(p[0] * 100)), int(round(p[2] * 100)), int(round(-p[1] * 100)), nb,
                   min(255, int(c[0] * 255 + .5)), min(255, int(c[1] * 255 + .5)), min(255, int(c[2] * 255 + .5)), round(t[0], 2), round(t[1], 2))
            i = d[5].get(key)
            if i is None:
                i = d[5][key] = len(d[0])
                d[0].append(key[:3])
                d[1].append(nb)
                d[2].append(key[7:9])
                d[3].append(key[4:7])
            ids.append(i)
        for k in range(1, len(ids) - 1):
            if ids[0] != ids[k] != ids[k + 1] != ids[0]:
                d[4] += (ids[0], ids[k], ids[k + 1])
                self.tris += 1

    def box(self, o, ax, ay, az, mat, c, skip=()):
        """box from corner o spanned by edge vectors (right-handed: ax x ay . az > 0 is fixed up)"""
        cr = (ax[1] * ay[2] - ax[2] * ay[1], ax[2] * ay[0] - ax[0] * ay[2], ax[0] * ay[1] - ax[1] * ay[0])
        if cr[0] * az[0] + cr[1] * az[1] + cr[2] * az[2] < 0:
            o, ax = (o[0] + ax[0], o[1] + ax[1], o[2] + ax[2]), (-ax[0], -ax[1], -ax[2])

        def p(i, j, k):
            return (o[0] + ax[0] * i + ay[0] * j + az[0] * k, o[1] + ax[1] * i + ay[1] * j + az[1] * k, o[2] + ax[2] * i + ay[2] * j + az[2] * k)
        F = {'-z': ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)), '+z': ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)),
             '-y': ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), '+x': ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)),
             '+y': ((1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)), '-x': ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1))}
        for k, q in F.items():
            if k not in skip:
                self.face([p(*v) for v in q], mat, c)


class Frame:
    """wall-local: u along a->b, d outward (right hand side of a->b), z absolute"""
    def __init__(self, a, b):
        self.a = a
        self.L = math.dist(a, b)
        self.U = ((b[0] - a[0]) / self.L, (b[1] - a[1]) / self.L)
        self.N = (self.U[1], -self.U[0])

    def __call__(self, u, z, d=0.0):
        return (self.a[0] + self.U[0] * u + self.N[0] * d, self.a[1] + self.U[1] * u + self.N[1] * d, z)

    def quad(self, M, u0, u1, z0, z1, d, mat, c, uv=True):
        M.face((self(u0, z0, d), self(u1, z0, d), self(u1, z1, d), self(u0, z1, d)), mat, c,
               [(u0, z0), (u1, z0), (u1, z1), (u0, z1)] if uv else None)

    def box(self, M, u0, u1, z0, z1, d0, d1, mat, c, skip=('+y',)):
        """skip '+y' = the face against the wall (d0)"""
        o = self(u0, z0, d1)
        M.box(o, (self.U[0] * (u1 - u0), self.U[1] * (u1 - u0), 0), (-self.N[0] * (d1 - d0), -self.N[1] * (d1 - d0), 0),
              (0, 0, z1 - z0), mat, c, skip)


# ------------------------------------------------------------------ roof maths
def local(r, x, n):
    c, s = math.cos(r['ang']), math.sin(r['ang'])
    dx, dn = x - r['cx'], n - r['cn']
    return dx * c + dn * s, -dx * s + dn * c


def world(r, u, v):
    c, s = math.cos(r['ang']), math.sin(r['ang'])
    return r['cx'] + c * u - s * v, r['cn'] + s * u + c * v


def shape_f(model, r, u, v):
    a, b = u / r['hu'], v / r['hv']
    if model == 'flat':
        return 0.0
    if model == 'gable_u':
        return max(0.0, 1 - abs(b))
    if model == 'gable_v':
        return max(0.0, 1 - abs(a))
    if model == 'hip':
        return max(0.0, min(1 - abs(b), (r['hu'] - abs(u)) / r['hv']))
    ax, sg = (b if model[-1] == 'v' else a), (1 if model[-2] == '+' else -1)
    return min(1.0, max(0.0, (sg * ax + 1) / 2))


def roof_h(rects, x, n):
    best, near = None, None
    for r in rects:
        u, v = local(r, x, n)
        out = max(abs(u) - r['hu'], abs(v) - r['hv'])
        h = r['e'] + r['r'] * shape_f(r['model'], r, min(max(u, -r['hu']), r['hu']), min(max(v, -r['hv']), r['hv']))
        if out <= 0.02:
            best = h if best is None else max(best, h)
        if near is None or out < near[0]:
            near = (out, h)
    return best if best is not None else near[1]


def rdp(pts, tol):
    if len(pts) < 3:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    dmax, k = 0.0, 0
    for i in range(1, len(pts) - 1):
        t = (pts[i][0] - x0) / (x1 - x0)
        d = abs(pts[i][1] - (y0 + (y1 - y0) * t))
        if d > dmax:
            dmax, k = d, i
    if dmax <= tol:
        return [pts[0], pts[-1]]
    return rdp(pts[:k + 1], tol)[:-1] + rdp(pts[k:], tol)


def interp(prof, u):
    if u <= prof[0][0]:
        return prof[0][1]
    for (a, za), (b, zb) in zip(prof, prof[1:]):
        if u <= b:
            return za + (zb - za) * (u - a) / max(b - a, 1e-6)
    return prof[-1][1]


def in_poly(ring, x, n):
    c = False
    j = len(ring) - 1
    for i in range(len(ring)):
        (ax, ay), (bx, by) = ring[i], ring[j]
        if (ay > n) != (by > n) and x < (bx - ax) * (n - ay) / (by - ay) + ax:
            c = not c
        j = i
    return c


# ------------------------------------------------------------------ openings
def opening(M, F, o, B, near):
    u0, u1, z0, z1, t = o['u'], o['u'] + o['w'], o['z'], o['z'] + o['h'], o['t']
    rng = B['rng']
    wm, wc = B['wall_mat'], B['wall_rgb']
    d = 0.14 if t != 'gate' else 0.1
    rc = tuple(v * 0.78 for v in wc)
    if near and t == 'window' and B['kind'] in ('old', 'reno', 'town') and B['reveal_white']:
        wm, rc = 'plaster', col('plaster', '#e4e0d4')
    M.face((F(u0, z0), F(u1, z0), F(u1, z0, -d), F(u0, z0, -d)), wm, rc)
    M.face((F(u0, z1, -d), F(u1, z1, -d), F(u1, z1), F(u0, z1)), wm, rc)
    M.face((F(u0, z0), F(u0, z0, -d), F(u0, z1, -d), F(u0, z1)), wm, rc)
    M.face((F(u1, z0, -d), F(u1, z0), F(u1, z1), F(u1, z1, -d)), wm, rc)
    fc = col('paint', B['frame'])
    if t == 'gate':
        mat = o.get('mat', 'wood_planks')
        c = col(mat, o['c'])
        F.quad(M, u0, u1, z0, z1, -d, mat, c)
        dark = tuple(v * 0.55 for v in c)
        if near:
            F.quad(M, (u0 + u1) / 2 - 0.015, (u0 + u1) / 2 + 0.015, z0, z1, -d + 0.006, 'metal', col('metal', '#1c1a18'))
            if mat == 'metal':
                z = z0 + 0.3
                while z < z1 - 0.2:
                    F.quad(M, u0 + 0.04, u1 - 0.04, z, z + 0.03, -d + 0.004, mat, dark)
                    z += 0.34
            else:
                for z in (z0 + 0.35, z1 - 0.45):
                    F.box(M, u0 + 0.08, u1 - 0.08, z, z + 0.11, -d, -d + 0.035, mat, dark)
        return
    if t == 'door':
        lm = 'wood_clean'
        c = col(lm, o['c'])
        F.quad(M, u0, u1, z0, z1, -d, lm, c)
        fw = 0.07
        for a, b, p, q in ((u0, u0 + fw, z0, z1), (u1 - fw, u1, z0, z1), (u0 + fw, u1 - fw, z1 - fw, z1)):
            F.quad(M, a, b, p, q, -d + 0.03, 'paint', fc)
        if near:
            for a, b in ((z0 + 0.18, z0 + 0.85), (z0 + 1.05, z1 - 0.22)):
                F.box(M, u0 + 0.2, u1 - 0.2, a, b, -d, -d + 0.02, lm, tuple(v * 1.15 for v in c))
            F.box(M, u1 - 0.24, u1 - 0.12, z0 + 1.0, z0 + 1.035, -d + 0.02, -d + 0.07, 'metal', col('metal', '#b8a86a'))
            if o['h'] > 2.2:
                F.quad(M, u0 + fw, u1 - fw, z1 - 0.34, z1 - fw, -d + 0.008, 'glass', col('glass', '#27313a'))
        return
    fw = 0.075
    gm, gc = ('glass_lit', col('glass_lit', '#e8b060')) if o.get('lit') else ('glass', col('glass', '#27313a'))
    F.quad(M, u0 + fw, u1 - fw, z0 + fw, z1 - fw, -d + 0.01, gm, gc)
    for a, b, p, q in ((u0, u0 + fw, z0, z1), (u1 - fw, u1, z0, z1), (u0 + fw, u1 - fw, z0, z0 + fw), (u0 + fw, u1 - fw, z1 - fw, z1)):
        F.quad(M, a, b, p, q, -d + 0.04, 'paint', fc)
    for i in range(1, o.get('mull', 1) + 1):
        x = u0 + (u1 - u0) * i / (o.get('mull', 1) + 1)
        F.quad(M, x - 0.03, x + 0.03, z0 + fw, z1 - fw, -d + 0.035, 'paint', fc)
    if o.get('transom') and near:
        zz = z1 - (z1 - z0) * 0.3
        F.quad(M, u0 + fw, u1 - fw, zz - 0.025, zz + 0.025, -d + 0.037, 'paint', fc)
    cur = o.get('curtain')
    if near and cur:
        iu0, iu1, iz0, iz1 = u0 + fw, u1 - fw, z0 + fw, z1 - fw
        cc = col('paint', rng.choice(['#d8d5ca', '#cfc9b8', '#e2e0d8', '#c8b89a']))
        dc = -d + 0.02
        def fold(a, b, p, q, k):
            M.face((F(a, p, dc), F(b, p, dc), F(b, q, dc), F(a, q, dc)), 'paint', tuple(v * k for v in cc))
        if cur == 'lace':       # half curtain in narrow vertical folds, plus a pelmet strip
            zl = iz0 + (iz1 - iz0) * rng.uniform(0.34, 0.6)
            nf = max(4, int((iu1 - iu0) / 0.14))
            w = (iu1 - iu0) / nf
            for i in range(nf):
                fold(iu0 + w * i, iu0 + w * (i + 1), iz0 + 0.02 * (i % 2), zl, (0.95, 0.74)[i % 2])
            fold(iu0, iu1, iz1 - 0.14, iz1, 1.0)
        elif cur == 'side':
            w = (iu1 - iu0) * 0.09
            for i, k in enumerate((1.0, 0.72, 0.9)):
                fold(iu0 + w * i, iu0 + w * (i + 1), iz0 + 0.02 * i, iz1, k)
                fold(iu1 - w * (i + 1), iu1 - w * i, iz0 + 0.02 * i, iz1, k)
        else:                   # roller shutter / blind with slats
            zz = iz1 - (iz1 - iz0) * rng.uniform(0.18, 0.45)
            z = iz1
            i = 0
            while z - 0.07 > zz:
                fold(iu0, iu1, z - 0.07, z, (0.85, 0.68)[i % 2])
                z -= 0.07
                i += 1
    if o.get('sill', True):
        sc = col('paint', B['sill'])
        F.box(M, u0 - 0.05, u1 + 0.05, z0 - 0.04, z0 + 0.012, -d + 0.03, 0.06 if near else 0.04, 'paint', sc, ('+y', '-z') if not near else ('+y',))
    if near and not o.get('surround') and B['lintel'] and o['h'] > 0.8:
        F.box(M, u0 - 0.09, u1 + 0.09, z1, z1 + 0.13, 0.0, 0.028, 'paint', col('paint', B['lintel']))
    if o.get('surround'):
        s, bw = col('paint', o['surround']), 0.12
        F.quad(M, u0 - bw, u0, z0 - 0.04, z1 + bw, 0.012, 'paint', s)
        F.quad(M, u1, u1 + bw, z0 - 0.04, z1 + bw, 0.012, 'paint', s)
        F.quad(M, u0, u1, z1, z1 + bw, 0.012, 'paint', s)
    if o.get('shutter'):
        s = col('wood_painted', o['shutter'])
        for a, b in ((u0 - 0.42, u0 - 0.03), (u1 + 0.03, u1 + 0.42)):
            F.box(M, a, b, z0, z1, 0.0, 0.035, 'wood_painted', s)


# ------------------------------------------------------------------ walls
def wall(M, F, B, prof, z0, ops, hidden):
    """prof = [(u, top)], ops = openings, hidden = [(u0,u1,h)] neighbour contact"""
    L = F.L
    base = B['base']
    us = {0.0, L} | {u for u, _ in prof}
    for o in ops:
        us |= {o['u'], o['u'] + o['w']}
    for a, b, _ in hidden:
        us |= {min(max(a, 0), L), min(max(b, 0), L)}
    us = sorted(us)
    fine = [us[0]]
    for a, b in zip(us, us[1:]):
        if b - a < 0.012:
            continue
        k = max(1, int(math.ceil((b - a) / (1.5 if B['near'] else 5))))
        fine += [a + (b - a) * (i + 1) / k for i in range(k)]
    mat, wc = B['wall_mat'], B['wall_rgb']
    pm, pc = B['plinth_mat'], B['plinth_rgb']
    plinth = base + B['plinth_h'] if B['plinth_h'] > 0 else -1e9
    eave = B['eave']

    def tint(u, z, c):
        p = F(u, z)
        k = 1 + 0.1 * vnoise(p[0] * 0.55, p[1] * 0.55, z * 0.8) + 0.07 * vnoise(p[0] * 2.1 + 5, p[1] * 2.1, z * 1.7)
        t = min(1.0, max(0.0, 1 - (z - base) / (1.0 + 0.45 * vnoise(p[0] * 1.3, p[1] * 1.3, 0))))
        spl = 0.22 if z < base + 0.4 else 0.0                                   # rain splash at the foot
        e = max(0.0, 1 - abs(eave - z) / 0.55) * (0.12 + 0.12 * max(0.0, vnoise(p[0] * 3.1, p[1] * 3.1, 1))) if z <= eave + 0.1 else 0.0
        g = k * (1 - 0.28 * t - spl) * (1 - e)
        return (min(1, c[0] * g), min(1, c[1] * g * (1 - 0.02 * t)), min(1, c[2] * g * (1 - 0.05 * t)))

    for a, b in zip(fine, fine[1:]):
        um = (a + b) / 2
        t0, t1 = interp(prof, a + 0.004), interp(prof, b - 0.004)
        bot = min(z0, min(t0, t1) - 0.05)          # full height even where a neighbour touches: skipping left holes
        holes = sorted((o['z'], o['z'] + o['h']) for o in ops if o['u'] - 1e-6 < um < o['u'] + o['w'] + 1e-6)
        cuts = {bot}
        for z in ((plinth, base + 0.35, base + 1.15, eave - 0.5) if B['near'] else (plinth, base + 1.15, eave - 0.5)):
            if bot + 0.05 < z < min(t0, t1) - 0.05:
                cuts.add(z)
        for p, q in holes:
            cuts.add(max(p, bot))
            cuts.add(q)
        cuts = sorted(c for c in cuts if c < min(t0, t1) - 0.02)
        for k, p in enumerate(cuts):
            last = k == len(cuts) - 1
            q0, q1 = (t0, t1) if last else (cuts[k + 1], cuts[k + 1])
            mid = (p + min(q0, q1)) / 2
            if any(h0 - 1e-4 < mid < h1 + 1e-4 for h0, h1 in holes):
                continue
            isp = mid < plinth
            m, c = (pm, pc) if isp else (mat, wc)
            pts = [(a, p), (b, p), (b, q1), (a, q0)]
            M.face([F(u, z) for u, z in pts], m, [tint(u, z, c) for u, z in pts], pts)
    for o in ops:
        opening(M, F, o, B, B['near'])


def free_intervals(L, blocked, margin):
    iv = [(margin, L - margin)]
    for a, b in blocked:
        nxt = []
        for p, q in iv:
            if b <= p or a >= q:
                nxt.append((p, q))
                continue
            if a - p > 0.5:
                nxt.append((p, a - 0.2))
            if q - b > 0.5:
                nxt.append((b + 0.2, q))
        iv = nxt
    return iv


def layout(F, k, prof, hidden, b, B):
    """openings for ring edge k"""
    rng, kind = B['rng'], b['kind']
    base = B['base']
    street = b['street'][k]
    front = k == b['front']
    ops = []
    L = F.L
    if L < 1.6:
        return ops

    def fits(u, w, z, h, margin=0.18):
        if u < 0.25 or u + w > L - 0.25:
            return False
        if min(interp(prof, u - 0.05), interp(prof, u + w / 2), interp(prof, u + w + 0.05)) < z + h + margin:
            return False
        for a, c, hn in hidden:
            if u < c + 0.15 and u + w > a - 0.15 and z < hn + 0.1:
                return False
        for o in ops:
            if u < o['u'] + o['w'] + 0.3 and u + w > o['u'] - 0.3 and z < o['z'] + o['h'] + 0.2 and z + h > o['z'] - 0.2:
                return False
        if ground(*F(u + w / 2, 0, 0.2)[:2]) > z - 0.01:     # gates sit 3 cm above ground
            return False
        return True

    eave = B['eave']
    wallh = eave - base
    lit = lambda: rng.random() < 0.025

    if kind in ('old', 'reno', 'kostka', 'new', 'town', 'shop', 'public'):
        W = {'old': (0.9, 1.15), 'reno': (1.15, 1.2), 'kostka': (1.5, 1.4), 'new': (1.25, 1.3), 'town': (0.95, 1.5), 'shop': (1.3, 1.3), 'public': (1.4, 1.6)}[kind]
        floors = max(1, int((wallh + 0.35) / 2.75))
        floors = min(floors, 4)
        sill0 = 0.95 if kind != 'kostka' else 1.05
        storey = 2.75
        if b['style'].get('floors'):
            floors = b['style']['floors']
            storey = max(2.3, (wallh - 0.15) / floors)
        W = (W[0] * B['wk'], W[1] * B['hk'])
        gar = b['style'].get('garage_front') and front
        if gar:
            w, h = min(3.0, L * 0.4), 2.15
            u = 0.5
            z = ground(*F(u + w / 2, 0, 0.2)[:2]) + 0.03
            if fits(u, w, z, h, 0.05):
                ops.append({'t': 'gate', 'u': u, 'z': z, 'w': w, 'h': h, 'c': '#6b4128', 'mat': 'wood_planks'})
        if front and not b['style'].get('nodoor'):
            dw, dh = 1.0, min(2.15, wallh - 0.15)
            if kind == 'town':
                dw, dh = 1.15, min(2.4, wallh - 0.2)
            for t in ((b['style']['door_t'],) if b['style'].get('door_t') else (0.8, 0.9, 0.7) if gar else (rng.choice([0.5, 0.3, 0.7, 0.18, 0.82]), 0.5, 0.2, 0.8)):
                u = L * t - dw / 2
                z = base + 0.02 if street < 4 else base + B['door_lift']
                z = max(z, ground(*F(u + dw / 2, 0, 0.3)[:2]) + 0.04)
                if dh > 1.7 and fits(u, dw, z, dh, 0.08):
                    ops.append({'t': 'door', 'u': u, 'z': z, 'w': dw, 'h': dh, 'c': B['door']})
                    break
        if kind == 'shop' and front and L > 4:
            u = 0.6
            while u + 2.0 < L - 0.5:
                if fits(u, 2.0, base + 0.45, min(2.0, wallh - 0.6)):
                    ops.append({'t': 'window', 'u': u, 'z': base + 0.45, 'w': 2.0, 'h': min(2.0, wallh - 0.6), 'mull': 1, 'sill': False})
                u += 2.7
        spacing = {'old': 2.5, 'reno': 2.8, 'kostka': 3.0, 'new': 3.0, 'town': 2.1, 'shop': 3.2, 'public': 2.5}[kind]
        side = not front and street > 14
        if side and kind != 'public':
            spacing *= 1.35
        n = max(0, int((L - 0.6) / spacing))
        if n == 0 and L > W[0] + 0.8:
            n = 1
        for fl in range(floors):
            h = min(W[1], wallh - sill0 - 0.25 - fl * storey) if fl == floors - 1 else min(W[1], storey - 1.0)
            if h < 0.65:
                continue
            for i in range(n):
                w = W[0]
                if kind == 'kostka' and rng.random() < 0.35:
                    w = 0.9
                if rng.random() < (0.22 if side else 0.04):
                    continue
                u = (i + 0.5) * L / n - w / 2
                z = base + sill0 + fl * storey
                if fl and B['upper'] != 1:
                    u, w = u + w * (1 - B['upper']) / 2, w * B['upper']
                if not fits(u, w, z, h):
                    continue
                o = {'t': 'window', 'u': u, 'z': z, 'w': w, 'h': h, 'mull': 2 if w > 1.45 else (B['mull'] if w > 0.7 else 0),
                     'curtain': rng.choice(['lace', 'lace', 'lace', 'side', 'side', 'blind', None]), 'transom': B['transom'], 'lit': lit()}
                if B['surround'] and kind in ('old', 'town', 'reno') and (front or street < 10):
                    o['surround'] = B['surround']
                if B['shutter'] and fl == 0 and n <= 3 and front:
                    o['shutter'] = B['shutter']
                ops.append(o)
        # attic window in a gable
        top = max(z for _, z in prof)
        if top - eave > 1.7 and L > 3.5 and not front:
            um = max(prof, key=lambda q: q[1])[0]
            um = min(max(um, L * 0.3), L * 0.7)
            z = max(eave + 0.25, base + storey * floors + 0.5)
            w, h = 0.75, 0.85
            if fits(um - w / 2, w, z, h, 0.15):
                ops.append({'t': 'window', 'u': um - w / 2, 'z': z, 'w': w, 'h': h, 'mull': 1, 'curtain': None})
    elif kind == 'hall':
        if front or (street < 30 and L > 14):
            n = max(1, int(L / 9))
            for i in range(n):
                w, h = min(3.6, L - 1), min(3.2, wallh - 0.3)
                u = (i + 0.5) * L / n - w / 2
                z = ground(*F(u + w / 2, 0, 0.2)[:2]) + 0.03
                if h > 2 and fits(u, w, z, h, 0.05):
                    ops.append({'t': 'gate', 'u': u, 'z': z, 'w': w, 'h': h, 'c': '#6f7478' if i % 3 else '#3f5a78', 'mat': 'metal'})
            if L > 8 and fits(1.0, 1.0, ground(*F(1.5, 0, 0.3)[:2]) + 0.05, 2.1, 0.1):
                ops.append({'t': 'door', 'u': 1.0, 'z': ground(*F(1.5, 0, 0.3)[:2]) + 0.05, 'w': 1.0, 'h': 2.1, 'c': '#8a8a86'})
        if L > 7:          # high strip windows
            n = int((L - 1) / 3.2)
            for i in range(n):
                u, z = 0.5 + (i + 0.5) * (L - 1) / n - 0.8, min(eave - 1.1, base + 3.5)
                if fits(u, 1.6, z, 0.75, 0.1):
                    ops.append({'t': 'window', 'u': u, 'z': z, 'w': 1.6, 'h': 0.75, 'mull': 2, 'sill': False})
    elif kind == 'garage':
        if front and L > 2.6:
            n = max(1, min(3, int((L - 0.4) / 3.1)))
            for i in range(n):
                w, h = min(2.5, L - 0.5), min(2.25, wallh - 0.15)
                u = (i + 0.5) * L / n - w / 2
                z = ground(*F(u + w / 2, 0, 0.2)[:2]) + 0.03
                if h > 1.6 and fits(u, w, z, h, 0.05):
                    ops.append({'t': 'gate', 'u': u, 'z': z, 'w': w, 'h': h, 'c': B['gate'], 'mat': B['gate_mat']})
        elif rng.random() < 0.3 and fits(L / 2 - 0.35, 0.7, base + 1.2, 0.6):
            ops.append({'t': 'window', 'u': L / 2 - 0.35, 'z': base + 1.2, 'w': 0.7, 'h': 0.6, 'mull': 1, 'sill': False})
    else:       # barn / shed
        if front:
            if kind == 'barn' and L > 4.5:
                w, h = rng.uniform(2.6, 3.4), min(3.0, wallh - 0.15)
            else:
                w, h = rng.uniform(0.9, 1.4), min(2.0, wallh - 0.1)
            u = L * rng.choice([0.5, 0.35, 0.65]) - w / 2
            z = ground(*F(u + w / 2, 0, 0.2)[:2]) + 0.03
            if h > 1.5 and fits(u, w, z, h, 0.03):
                ops.append({'t': 'gate', 'u': u, 'z': z, 'w': w, 'h': h, 'c': B['gate'], 'mat': B['gate_mat']})
        n = int(L / (4.0 if kind == 'barn' else 5.0))
        for i in range(n):
            if rng.random() < 0.45:
                w = rng.choice([0.55, 0.7, 0.9])
                u = (i + 0.5) * L / n - w / 2
                z = base + min(1.4, wallh - 0.8)
                if fits(u, w, z, 0.5):
                    ops.append({'t': 'window', 'u': u, 'z': z, 'w': w, 'h': 0.5, 'mull': 1, 'sill': kind == 'barn'})
        if street < 8 and L > 5 and not any(o['t'] == 'window' for o in ops):
            for t in (0.22, 0.5, 0.78):
                u, z = L * t - 0.4, base + min(1.5, wallh - 0.9)
                if fits(u, 0.8, z, 0.65):
                    ops.append({'t': 'window', 'u': u, 'z': z, 'w': 0.8, 'h': 0.65, 'mull': 1})
        top = max(z for _, z in prof)
        if kind == 'barn' and top - eave > 1.5 and not front and L > 4:
            um = min(max(max(prof, key=lambda q: q[1])[0], L * 0.3), L * 0.7)
            if fits(um - 0.45, 0.9, eave + 0.15, 0.9, 0.1):
                ops.append({'t': 'gate', 'u': um - 0.45, 'z': eave + 0.15, 'w': 0.9, 'h': 0.9, 'c': B['gate'], 'mat': 'wood_planks'})
    return ops


# ------------------------------------------------------------------ roofs
def roof_planes(r, o):
    """o = overhang per side [u-, u+, v-, v+]; -> list of polygons [(u,v,h)] CCW seen from above"""
    hu, hv, e, rr, m = r['hu'], r['hv'], r['e'], r['r'], r['model']
    a0, a1, b0, b1 = -hu - o[0], hu + o[1], -hv - o[2], hv + o[3]
    if m == 'flat':
        return [[(a0, b0, e + 0.04), (a1, b0, e + 0.04), (a1, b1, e + 0.04), (a0, b1, e + 0.04)]]
    if m == 'gable_u':
        k = rr / hv
        return [[(a0, b0, e - o[2] * k), (a1, b0, e - o[2] * k), (a1, 0, e + rr), (a0, 0, e + rr)],
                [(a1, b1, e - o[3] * k), (a0, b1, e - o[3] * k), (a0, 0, e + rr), (a1, 0, e + rr)]]
    if m == 'gable_v':
        k = rr / hu
        return [[(a1, b0, e - o[1] * k), (a1, b1, e - o[1] * k), (0, b1, e + rr), (0, b0, e + rr)],
                [(a0, b1, e - o[0] * k), (a0, b0, e - o[0] * k), (0, b0, e + rr), (0, b1, e + rr)]]
    if m == 'hip':
        ov = max(o)
        a, b = hu + ov, hv + ov
        ru = max(0.0, hu - hv)
        rise = rr * min(1.0, hu / hv)
        z = e - ov * rr / hv
        R0, R1 = (-ru, 0, e + rise), (ru, 0, e + rise)
        P0, P1, P2, P3 = (-a, -b, z), (a, -b, z), (a, b, z), (-a, b, z)
        if ru < 0.05:
            return [[P0, P1, R0], [P1, P2, R0], [P2, P3, R0], [P3, P0, R0]]
        return [[P0, P1, R1, R0], [P1, P2, R1], [P2, P3, R0, R1], [P3, P0, R0]]
    # shed
    ax = m[-1]
    sg = 1 if m[-2] == '+' else -1
    H = hv if ax == 'v' else hu

    def z(u, v):
        return e + rr * (sg * (v if ax == 'v' else u) / H + 1) / 2
    q = [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]
    # rotate so that the first edge is the eave (low side)
    start = {('v', 1): 0, ('v', -1): 2, ('u', 1): 3, ('u', -1): 1}[(ax, sg)]
    q = q[start:] + q[:start]
    return [[(u, v, z(u, v)) for u, v in q]]


def sides_over(b, B, r, others):
    ov = B['over']
    o = []
    for du, dv in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        blocked = 0
        for t in (-0.6, 0.0, 0.6):
            x, n = world(r, du * (r['hu'] + 0.45) + (t * r['hu'] if dv else 0), dv * (r['hv'] + 0.45) + (t * r['hv'] if du else 0))
            if in_poly(b['ring'], x, n) or others(x, n):
                blocked += 1
        o.append(0.02 if blocked else ov)
    return o


def lin_z(pts):
    """(a, b, c) with z = a*x + b*y + c for a planar polygon"""
    (x0, y0, z0), (x1, y1, z1) = pts[0], pts[1]
    for x2, y2, z2 in pts[2:]:
        den = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(den) > 1e-4:
            a = ((z1 - z0) * (y2 - y0) - (z2 - z0) * (y1 - y0)) / den
            b = ((x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)) / den
            return a, b, z0 - a * x0 - b * y0
    return 0.0, 0.0, z0


def halfplane(a, b, c, bounds):
    """the part of the (grown) bounding box where a*x + b*y + c > 0"""
    x0, y0, x1, y1 = bounds
    q = [(x0 - 2, y0 - 2), (x1 + 2, y0 - 2), (x1 + 2, y1 + 2), (x0 - 2, y1 + 2)]
    out = []
    for i in range(4):
        p, n = q[i], q[(i + 1) % 4]
        dp, dn = a * p[0] + b * p[1] + c, a * n[0] + b * n[1] + c
        if dp > 0:
            out.append(p)
        if (dp > 0) != (dn > 0):
            t = dp / (dp - dn)
            out.append((p[0] + (n[0] - p[0]) * t, p[1] + (n[1] - p[1]) * t))
    return Polygon(out) if len(out) >= 3 else None


def polygons(g):
    """just the areal parts of a geometry, made valid"""
    if g.geom_type not in ('Polygon', 'MultiPolygon'):
        g = shapely.union_all([p for p in getattr(g, 'geoms', []) if p.geom_type in ('Polygon', 'MultiPolygon')] or [Polygon()])
    return g if g.is_valid else polygons(shapely.make_valid(g))


def visible_part(b, B, r, pts):
    """plan region of one roof plane that is not buried under (or sticking out of) a higher roof of the same building"""
    full = Polygon([p[:2] for p in pts])
    reg = full
    i = next(k for k, q in enumerate(b['rects']) if q is r)
    za = lin_z(pts)
    ring = Polygon(b['ring']).buffer(0)
    for j, q in enumerate(b['rects']):
        if q is r:
            continue
        hu, hv = q['hu'], q['hv']
        foot = Polygon([world(q, u, v) for u, v in ((-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv))])
        grown = Polygon([world(q, u, v) for u, v in ((-hu - .5, -hv - .5), (hu + .5, -hv - .5), (hu + .5, hv + .5), (-hu - .5, hv + .5))])
        area = foot.union(grown.difference(ring))
        for pl in roof_planes(q, [0.5] * 4):
            qp = [(*world(q, u, v), z + 0.07 + B['lift']) for u, v, z in pl]
            I = full.intersection(Polygon([p[:2] for p in qp])).intersection(area)
            if I.area < 0.02:
                continue
            a, c_, d = lin_z(qp)
            H = halfplane(a - za[0], c_ - za[1], d - za[2] - (0.02 if j > i else -0.02), I.bounds)
            if H is not None and H.is_valid:
                reg = reg.difference(I.intersection(H))
    return full, reg, za


def roof(M, b, B, r, others, cover):
    near = B['near']
    o = sides_over(b, B, r, others)
    planes = roof_planes(r, o)
    mat = b['roof_mat']
    rc = col(mat, b['roof_col'])
    edge = col('metal', B['fascia'])
    th = 0.11 if mat != 'roof_corrugated' else 0.06
    lift = 0.07 + B['lift']
    ridge_h = max(p[2] for pl in planes for p in pl)
    clipped = False
    for pl in planes:
        pts = [(*world(r, u, v), z + lift) for u, v, z in pl]
        # uv: u along the eave edge, v up the slope
        p0, p1 = pts[0], pts[1]
        ex, ey = p1[0] - p0[0], p1[1] - p0[1]
        el = math.hypot(ex, ey) or 1
        ex, ey = ex / el, ey / el
        hi = max(p[2] for p in pts)
        lo = min(p[2] for p in pts)

        def attr(p):
            du, dn = p[0] - p0[0], p[1] - p0[1]
            k = 1 + 0.1 * vnoise(p[0] * 0.5, p[1] * 0.5, p[2]) - 0.07 * (p[2] - p0[2] < 0.3)
            return tuple(min(1, v * k) for v in rc), (du * ex + dn * ey, math.hypot(abs(-du * ey + dn * ex), p[2] - p0[2]))
        if len(b['rects']) > 1:
            full, reg, za = visible_part(b, B, r, pts)
        else:
            full = reg = None
        if reg is None or reg.area > full.area - 0.02:
            polys = [pts]
        else:
            clipped = True
            polys = []
            # drop slivers: they would be left as free-floating trim across a wall
            reg = polygons(shapely.set_precision(polygons(reg), 0.005))
            opened = polygons(reg.buffer(-0.22, join_style='mitre').buffer(0.22, join_style='mitre'))
            try:
                reg = polygons(opened.intersection(reg))
            except shapely.errors.GEOSException:
                reg = opened
            for g in getattr(reg, 'geoms', [reg]):
                if g.geom_type != 'Polygon' or g.area < 0.12:
                    continue
                for t in shapely.constrained_delaunay_triangles(g).geoms:
                    q = list(t.exterior.coords)[:3]
                    if (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]) < 0:
                        q = q[::-1]
                    polys.append([(x, y, za[0] * x + za[1] * y + za[2]) for x, y in q])
        sm, sc = B['soffit']
        cover += [Polygon([p[:2] for p in poly]) for poly in polys]
        for poly in polys:
            at_ = [attr(p) for p in poly]
            M.face(poly, mat, [c for c, _ in at_], [t for _, t in at_])
            drop = 0.05 if r['model'] == 'flat' else th
            M.face([(x, n, z - drop) for x, n, z in poly][::-1], sm, sc)
        # fascia boards, only where the plane's own edge is still there
        for i in range(len(pts)):
            j = (i + 1) % len(pts)
            # skip edges lying on the ridge
            if r['model'] in ('gable_u', 'gable_v', 'hip') and pts[i][2] > hi - 0.02 and pts[j][2] > hi - 0.02 and hi - lo > 0.1:
                continue
            if r['model'] == 'hip' and abs(pts[i][2] - pts[j][2]) > 0.05:
                continue
            dz = th if r['model'] != 'flat' else 0.18
            segs = [(pts[i], pts[j])]
            if clipped:
                n = max(1, int(math.dist(pts[i], pts[j]) / 0.4))
                at3 = lambda t: tuple(pts[i][k] + (pts[j][k] - pts[i][k]) * t for k in range(3))
                keep = [reg.distance(Point(*at3((k + 0.5) / n)[:2])) < 0.02 for k in range(n)]
                segs, k = [], 0
                while k < n:
                    if keep[k]:
                        m0 = k
                        while k < n and keep[k]:
                            k += 1
                        segs.append((at3(m0 / n), at3(k / n)))
                    k += 1
            for P, Q in segs:
                M.face(((P[0], P[1], P[2] - dz), (Q[0], Q[1], Q[2] - dz), Q, P), 'metal', edge)

    def hidden(x, y, z):
        return any(q is not r and abs(local(q, x, y)[0]) <= q['hu'] + 0.02 and abs(local(q, x, y)[1]) <= q['hv'] + 0.02
                   and roof_h([q], x, y) + 0.07 + B['lift'] > z + 0.06 for q in b['rects'])
    # ridge cap
    m = r['model']
    if m in ('gable_u', 'gable_v', 'hip') and r['r'] > 0.3:
        if m == 'gable_v':
            a, c = (0, -r['hv'] - o[2]), (0, r['hv'] + o[3])
        elif m == 'gable_u':
            a, c = (-r['hu'] - o[0], 0), (r['hu'] + o[1], 0)
        else:
            ru = max(0.0, r['hu'] - r['hv'])
            a, c = (-ru, 0), (ru, 0)
        A, C = (*world(r, *a), ridge_h + lift), (*world(r, *c), ridge_h + lift)
        L = math.dist(A[:2], C[:2])
        n = max(1, int(L / 0.4))
        seen = [k for k in range(n) if not hidden(A[0] + (C[0] - A[0]) * (k + 0.5) / n, A[1] + (C[1] - A[1]) * (k + 0.5) / n, A[2])]
        if seen:
            A, C = (tuple(A[i] + (C[i] - A[i]) * t for i in range(3)) for t in (seen[0] / n, (seen[-1] + 1) / n))
            L = math.dist(A[:2], C[:2])
        if seen and L > 0.3:
            px, py = -(C[1] - A[1]) / L * 0.13, (C[0] - A[0]) / L * 0.13
            cc = tuple(v * 0.8 for v in rc)
            top = lambda p: (p[0], p[1], p[2] + 0.07)
            M.face(((A[0] - px, A[1] - py, A[2] - 0.03), (C[0] - px, C[1] - py, C[2] - 0.03), top(C), top(A)), 'metal', col('metal', b['roof_col'], 0.85))
            M.face(((C[0] + px, C[1] + py, C[2] - 0.03), (A[0] + px, A[1] + py, A[2] - 0.03), top(A), top(C)), 'metal', col('metal', b['roof_col'], 0.85))
    # gutters + downpipe
    if near and B['gutter'] and m in ('gable_u', 'gable_v', 'hip', 'shed_+v', 'shed_-v'):
        gc = col('metal', B['gutter'])
        sides = {'gable_u': (-1, 1), 'gable_v': (-1, 1), 'hip': (-1, 1), 'shed_+v': (-1,), 'shed_-v': (1,)}[m]
        rq, o4 = r, o
        if m == 'gable_v':          # same roof described with u/v swapped
            rq = dict(r, ang=r['ang'] + math.pi / 2, hu=r['hv'], hv=r['hu'])
            o4 = [o[2], o[3], o[1], o[0]]
        first = True
        for s in sides:
            ovs = o4[2] if s < 0 else o4[3]
            if ovs < 0.1 or clipped:
                continue
            k = rq['r'] / rq['hv'] if not m.startswith('shed') else rq['r'] / (2 * rq['hv'])
            z = rq['e'] - ovs * k + lift - th
            v0, v1 = s * (rq['hv'] + ovs - 0.02), s * (rq['hv'] + ovs + 0.11)
            a, c = -rq['hu'] - o4[0], rq['hu'] + o4[1]
            A0, A1, B1, B0 = world(rq, a, v0), world(rq, c, v0), world(rq, c, v1), world(rq, a, v1)
            if s > 0:
                A0, A1, B1, B0 = A1, A0, B0, B1
            # outer face, seen from outside, and bottom seen from below
            M.face([(*B0, z - 0.1), (*B1, z - 0.1), (*B1, z + 0.02), (*B0, z + 0.02)], 'metal', gc)
            M.face([(*A0, z - 0.06), (*A1, z - 0.06), (*B1, z - 0.1), (*B0, z - 0.1)][::-1], 'metal', gc)
            if first:
                first = False
                u = rq['hu'] - 0.18
                wx, wn = world(rq, u, s * (rq['hv'] + 0.07))
                if not in_poly(b['ring'], wx, wn) and not others(wx, wn):
                    g = ground(wx, wn)
                    M.box((wx - 0.05, wn - 0.05, g + 0.15), (0.1, 0, 0), (0, 0.1, 0), (0, 0, z - 0.1 - g - 0.15), 'metal', gc, ('-z', '+z'))
                    ex, ey = world(rq, u, s * (rq['hv'] + ovs + 0.03))
                    L = math.dist((wx, wn), (ex, ey))
                    if L > 0.15:            # swan neck from the gutter back to the wall
                        px, py = -(ey - wn) / L * 0.045, (ex - wx) / L * 0.045
                        for sg in (1, -1):
                            M.face(((wx + sg * px, wn + sg * py, z - 0.3), (ex + sg * px, ey + sg * py, z - 0.1), (ex + sg * px, ey + sg * py, z - 0.02), (wx + sg * px, wn + sg * py, z - 0.2))[::sg], 'metal', gc)
    # solar panels
    if b['pv'] and r is b['rects'][0] and m != 'flat' and not clipped:
        best = max(planes[:2], key=lambda pl: -world(r, 0, sum(p[1] for p in pl) / len(pl))[1])    # the south-most plane
        if len(best) == 4:
            p0, p1, p2, p3 = [(*world(r, u, v), z + lift + 0.07) for u, v, z in best]
            def at(s, t):
                a = [p0[i] + (p1[i] - p0[i]) * s for i in range(3)]
                c = [p3[i] + (p2[i] - p3[i]) * s for i in range(3)]
                return tuple(a[i] + (c[i] - a[i]) * t for i in range(3))
            nx = max(1, int(math.dist(p0, p1) * 0.7 / 1.05))
            for i in range(nx):
                for j in range(2):
                    s0, s1 = 0.15 + 0.7 * i / nx, 0.15 + 0.7 * (i + 0.92) / nx
                    t0, t1 = 0.14 + 0.36 * j, 0.14 + 0.36 * j + 0.33
                    M.face((at(s0, t0), at(s1, t0), at(s1, t1), at(s0, t1)), 'metal', col('metal', '#141a2c'))
    return o


def chimney(M, x, n, h0, h1, ang, w, d, mat, c, near):
    ca, sa = math.cos(ang), math.sin(ang)

    def bx(z0, z1, w, d, mat, c, skip=('-z',)):
        M.box((x - ca * w / 2 + sa * d / 2, n - sa * w / 2 - ca * d / 2, z0), (ca * w, sa * w, 0), (-sa * d, ca * d, 0), (0, 0, z1 - z0), mat, c, skip)
    bx(h0, h1, w, d, mat, c, ('-z', '+z'))
    bx(h1, h1 + 0.09, w + 0.1, d + 0.1, 'concrete', col('concrete', '#8d8982'), ())
    if near:
        bx(h1 + 0.09, h1 + 0.2, w * 0.45, d * 0.45, 'metal', col('metal', '#2c2a28'))


def dish(M, F, u, z, rad, d=0.22):
    pts = []
    for i in range(8):
        a = i / 8 * 2 * math.pi
        pts.append(F(u + math.cos(a) * rad, z + math.sin(a) * rad, d + 0.06 * math.sin(a)))
    M.face(pts, 'paint', col('paint', '#d8d8d4'))
    M.face(pts[::-1], 'metal', col('metal', '#8a8c8c'))
    F.box(M, u - 0.02, u + 0.02, z - 0.02, z + 0.02, 0, d, 'metal', col('metal', '#555555'))


def balcony(M, F, u0, u1, z, B):
    c = col('concrete', '#b4afa4')
    F.box(M, u0, u1, z - 0.16, z, 0.0, 1.0, 'concrete', c)
    rail = col('metal', B['rail'])
    F.box(M, u0, u1, z + 0.98, z + 1.04, 0.94, 1.0, 'metal', rail, ())
    for a in (u0, u1 - 0.05):
        F.box(M, a, a + 0.05, z + 0.98, z + 1.04, 0.0, 0.95, 'metal', rail, ())
    if B['rail_solid']:
        F.quad(M, u0 + 0.06, u1 - 0.06, z + 0.12, z + 0.82, 0.985, 'paint', col('paint', B['wallc']))
        M.face((F(u1 - 0.06, z + 0.12, 0.975), F(u0 + 0.06, z + 0.12, 0.975), F(u0 + 0.06, z + 0.82, 0.975), F(u1 - 0.06, z + 0.82, 0.975)), 'paint', col('paint', B['wallc']))
    for a, sg in ((u0, -1), (u1, 1)):      # side rails: posts or panel, seen from along the street
        for k in range(1, 5):
            d = 0.95 * k / 4.3
            pts = [F(a, z, d - 0.02), F(a, z, d + 0.02), F(a, z + 0.98, d + 0.02), F(a, z + 0.98, d - 0.02)]
            M.face(pts, 'metal', rail)
            M.face(pts[::-1], 'metal', rail)
    n = int((u1 - u0) / 0.2) if not B['rail_solid'] else 3
    for i in range(n + 1):
        u = u0 + (u1 - u0 - 0.04) * i / max(n, 1)
        F.quad(M, u, u + 0.04, z, z + 0.98, 0.97, 'metal', rail)
        M.face((F(u + 0.04, z, 0.965), F(u, z, 0.965), F(u, z + 0.98, 0.965), F(u + 0.04, z + 0.98, 0.965)), 'metal', rail)


def porch(M, F, o, B, b, gz):
    """small open porch: two posts and a pitched canopy roof"""
    u0, u1, z = o['u'] - 0.45, o['u'] + o['w'] + 0.45, o['z'] + o['h'] + 0.25
    wood = col('wood_planks', '#6b4a38') if B['rng'].random() < 0.6 else col('paint', '#e8e6df')
    pm = 'wood_planks' if wood[0] < 0.5 else 'paint'
    for u in (u0 + 0.06, u1 - 0.14):
        F.box(M, u, u + 0.08, gz - 0.1, z, 1.25, 1.33, pm, wood, ())
    F.box(M, u0, u1, z, z + 0.1, 0.02, 1.38, pm, wood, ())
    rc = col(b['roof_mat'], b['roof_col'])
    a, c, e, f = F(u0 - 0.12, z + 0.1, 1.55), F(u1 + 0.12, z + 0.1, 1.55), F(u1 + 0.12, z + 0.55, 0.01), F(u0 - 0.12, z + 0.55, 0.01)
    M.face((a, c, e, f), b['roof_mat'], rc)
    M.face((f, e, c, a), 'wood_planks', wood)
    M.face((F(u0 - 0.12, z + 0.1, 0.01), a, f), 'paint', col('paint', B['wallc']))
    M.face((c, F(u1 + 0.12, z + 0.1, 0.01), e), 'paint', col('paint', B['wallc']))


def dormer(M, b, B, r, s, u):
    """small gabled dormer on slope s (+-1 along v) at position u"""
    k = r['r'] / r['hv']
    vf = s * r['hv'] * 0.72
    zf = r['e'] + r['r'] * (1 - abs(vf) / r['hv']) + 0.05
    w, h = 1.25, 0.9
    ztop = zf + h
    vb = s * max(0.1, r['hv'] * (1 - (ztop + 0.42 - r['e']) / max(r['r'], 0.1)))
    a, c = world(r, u - w / 2, vf), world(r, u + w / 2, vf)
    if s > 0:
        a, c = c, a
    F = Frame(a, c)
    mat, wc = B['wall_mat'], B['wall_rgb']
    prof = [(0, ztop), (w / 2, ztop + 0.38), (w, ztop)]
    ops = [{'t': 'window', 'u': 0.22, 'z': zf + 0.18, 'w': w - 0.44, 'h': 0.8, 'mull': 1, 'sill': True}]
    D = dict(B, base=zf - 5, plinth_h=0, eave=ztop, near=B['near'])
    wall(M, F, D, prof, zf - 0.02, ops, [])
    # cheeks
    for side, ux in ((-1, u - w / 2), (1, u + w / 2)):
        p0 = (*world(r, ux, vf), zf - 0.03)
        p1 = (*world(r, ux, vf), ztop)
        p2 = (*world(r, ux, vb), ztop)
        pts = [p0, p1, p2]
        if (side * s) < 0:
            pts = pts[::-1]
        M.face(pts, 'metal', col('metal', b['roof_col'], 0.9))        # flashed cheeks blend with the roof
    rc = col(b['roof_mat'], b['roof_col'])
    front = vf + s * 0.18
    for side in (-1, 1):
        e0 = (*world(r, u + side * (w / 2 + 0.12), front), ztop + 0.02)
        e1 = (*world(r, u + side * (w / 2 + 0.12), vb), ztop + 0.02)
        r0 = (*world(r, u, front), ztop + 0.47)
        r1 = (*world(r, u, vb * 0.8), ztop + 0.47)
        pts = [e0, e1, r1, r0]
        if (side * s) > 0:
            pts = pts[::-1]
        M.face(pts, b['roof_mat'], rc)
        M.face(pts[::-1], 'paint', col('paint', B['fascia']))


def steps_walls(M, b, B, r):
    """where a roof edge runs over the inside of the footprint above another roof, close the gap with a wall"""
    rest = [q for q in b['rects'] if q is not r]
    if not rest:
        return
    hu, hv = r['hu'], r['hv']
    mat, wc = B['wall_mat'], B['wall_rgb']
    for (u0, v0), (u1, v1), (nu, nv) in (((-hu, -hv), (hu, -hv), (0, -1)), ((hu, -hv), (hu, hv), (1, 0)), ((hu, hv), (-hu, hv), (0, 1)), ((-hu, hv), (-hu, -hv), (-1, 0))):
        k = max(1, int(math.ceil(math.dist((u0, v0), (u1, v1)) / 0.5)))
        col_ = []
        for i in range(k + 1):
            t = i / k
            u, v = u0 + (u1 - u0) * t, v0 + (v1 - v0) * t
            out = world(r, u + nu * 0.08, v + nv * 0.08)
            top = r['e'] + r['r'] * shape_f(r['model'], r, u, v) + B['lift'] + 0.03
            low = None
            if in_poly(b['ring'], *out):
                inside = [q for q in rest if all(abs(c) <= h + 0.02 for c, h in zip(local(q, *out), (q['hu'], q['hv'])))]
                if inside:
                    low = max(q['e'] + q['r'] * shape_f(q['model'], q, *local(q, *out)) for q in inside)
            col_.append((world(r, u, v), top, low))
        for (p0, t0, l0), (p1, t1, l1) in zip(col_, col_[1:]):
            if l0 is None or l1 is None or (t0 - l0 < 0.12 and t1 - l1 < 0.12):
                continue
            a0, a1 = min(l0, t0) - 0.1, min(l1, t1) - 0.1
            M.face(((*p0, a0), (*p1, a1), (*p1, t1), (*p0, t0)), mat, wc)


def cap_gaps(M, b, B, cover):
    """footprint that ended up under no roof plane (outside the fitted rectangles, or clipped slivers) gets a lid
    at the height the walls reach, so the house cannot be looked into"""
    ring = polygons(shapely.set_precision(Polygon(b['ring']).buffer(0), 0.01))
    under = shapely.union_all([shapely.set_precision(c, 0.01) for c in cover if c.is_valid])
    rest = polygons(ring.difference(under, grid_size=0.01))
    mat = b['roof_mat']
    rc = col(mat, b['roof_col'], 0.95)
    for g in getattr(rest, 'geoms', [rest]):
        if g.geom_type != 'Polygon' or g.area < 0.03:
            continue
        g = shapely.segmentize(g.buffer(0.07, join_style='mitre'), 1.5)    # tuck under the neighbouring roof edges
        for t in shapely.constrained_delaunay_triangles(g).geoms:
            q = list(t.exterior.coords)[:3]
            if (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]) < 0:
                q = q[::-1]
            M.face([(x, n, roof_h(b['rects'], x, n) + 0.045 + B['lift']) for x, n in q], mat, rc)
        STATS['caps'] += 1


def roof_hit(T, x, n):
    """height of the highest roof triangle under/over plan point (x, n), None if the point is off the roof"""
    best = None
    for a, b, c in T:
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-6:
            continue
        l1 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (n - c[1])) / den
        l2 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (n - c[1])) / den
        if l1 >= -1e-4 and l2 >= -1e-4 and l1 + l2 <= 1.0001:
            z = l1 * a[2] + l2 * b[2] + (1 - l1 - l2) * c[2]
            best = z if best is None else max(best, z)
    return best


def roof_tris(b, B, others):
    """the top surfaces of this building's roofs, as triangles"""
    T = []
    for r in b['rects']:
        o = sides_over(b, B, r, others)
        for pl in roof_planes(r, o):
            pts = [(*world(r, u, v), z + 0.07 + B['lift']) for u, v, z in pl]
            T += [(pts[0], pts[i], pts[i + 1]) for i in range(1, len(pts) - 1)]
    return T


STATS = {'chim': 0, 'chim_moved': 0, 'chim_dropped': 0, 'dish': 0, 'dish_dropped': 0, 'dormer': 0, 'dormer_dropped': 0, 'caps': 0}


# ------------------------------------------------------------------ one building
def build(M, b, others):
    rng = random.Random(b['seed'])
    st = b['style']
    kind = b['kind']
    rects = b['rects']
    near = math.hypot(b['cx'] - RICH_C[0], b['cn'] - RICH_C[1]) < RICH_R
    r0 = rects[0]
    res = kind in ('old', 'reno', 'kostka', 'new', 'town')
    eave = r0['e']
    door_lift = {'old': 0.15, 'reno': 0.3, 'kostka': rng.uniform(0.5, 1.1), 'new': rng.uniform(0.25, 0.6), 'town': 0.18}.get(kind, 0.1)
    base = b['gmed'] + (rng.uniform(0.05, 0.25) if kind != 'kostka' else 0.3)
    base = min(base, eave - 2.1)
    mat = st['mat']
    wallc = st['wall']
    plinth_h = {'old': 0.55, 'reno': 0.55, 'kostka': 0.9, 'new': 0.5, 'town': 0.6, 'shop': 0.3, 'public': 0.7}.get(kind, 0.0)
    if mat in ('brick_red', 'wood_planks'):
        plinth_h = 0
    pm = 'plaster' if rng.random() < 0.7 or kind != 'kostka' else 'stone_blocks'
    B = {'rng': rng, 'kind': kind, 'near': near, 'base': base, 'eave': eave, 'wall_mat': mat, 'wallc': wallc,
         'wall_rgb': col(mat, wallc) if mat not in ('brick_red', 'limestone') else lin(wallc),
         'plinth_mat': pm if res or kind in ('shop', 'public') else 'concrete',
         'plinth_rgb': col('plaster', st['plinth']), 'plinth_h': plinth_h, 'frame': st['frame'], 'door': st['door'], 'gutter': st['gutter'] if (res or kind in ('shop', 'public') or rng.random() < 0.35) else None,
         'fascia': st['fascia'], 'sill': rng.choice(['#b9b6ae', '#b9b6ae', '#6b4128', '#e8e6df']), 'door_lift': door_lift,
         'reveal_white': rng.random() < 0.5,
         'lintel': rng.choice([None, '#ecebe6', '#a8a49a', '#8a6250']) if kind in ('old', 'reno', 'town', 'barn', 'kostka') else None,
         'surround': rng.choice([None, None, '#ecebe6', '#8a6250', '#b9b4aa']) if res else None,
         'shutter': rng.choice(['#5a3a24', '#3f5a3f', '#6f2a2e']) if kind == 'old' and rng.random() < 0.12 else None,
         'gate': rng.choice(['#85745f', '#63584c', '#7a5a42', '#55483c', '#6e3b30', '#8a8a86']), 'gate_mat': rng.choice(['wood_planks', 'wood_planks', 'metal']),
         'rail': rng.choice(['#2c2a28', '#5b3a2c', '#7a352c', '#8c8e90']), 'rail_solid': rng.random() < 0.3,
         'over': {'old': 0.3, 'reno': 0.4, 'kostka': 0.45, 'new': 0.55, 'town': 0.3, 'shop': 0.3, 'public': 0.45}.get(kind, 0.22),
         'soffit': rng.choice([('wood_clean', col('wood_clean', '#8a5a3a')), ('paint', col('paint', '#d8d4ca')), ('wood_planks', col('wood_planks', '#6b5a4a'))]),
         'lift': (b['seed'] % 7) * 0.004,
         # one window "family" per house
         'wk': rng.choice([0.82, 0.92, 1.0, 1.0, 1.12, 1.3]), 'hk': rng.choice([0.85, 0.95, 1.0, 1.08, 1.15]),
         'mull': rng.choice([0, 1, 1, 1, 2]), 'transom': rng.random() < (0.7 if kind in ('old', 'town') else 0.2), 'upper': rng.choice([1, 1, 1, 0.75, 1.2])}
    for key in ('wk', 'hk'):
        if b['style'].get(key):
            B[key] = b['style'][key]
    if b['style'].get('plinth_h'):
        B['plinth_h'], B['plinth_mat'] = b['style']['plinth_h'], 'plaster'
    if b['style'].get('surround'):
        B['surround'] = b['style']['surround']
    ring = b['ring']
    n = len(ring)
    z0 = min(b['gmin'] - 0.8, base - 0.8)
    top_all = max(r['e'] + r['r'] for r in rects)
    fronts = []
    for k in range(n):
        a, c = ring[k], ring[(k + 1) % n]
        if math.dist(a, c) < 0.15:
            continue
        F = Frame(a, c)
        L = F.L
        ns = max(2, int(L / 0.2) + 1)
        samp = []
        for i in range(ns):
            u = L * i / (ns - 1)
            uu = min(max(u, 0.04), L - 0.04)
            p = F(uu, 0, -0.07)
            samp.append((u, roof_h(rects, p[0], p[1]) + 0.04 + B['lift']))
        prof = rdp(samp, 0.035)
        hidden = [(q[0], q[1], q[2]) for q in b['adj'][k]]
        ops = layout(F, k, prof, hidden, b, B)
        D_ = B
        if b['style'].get('south_block') and F(0, 0, 1)[1] - F(0, 0, 0)[1] < -0.6:      # bare blockwork gable (photo)
            D_ = dict(B, wall_mat='concrete', wall_rgb=col('concrete', '#bab7b0'), plinth_h=0)
        wall(M, F, D_, prof, z0, ops, hidden)
        covered = [(q[0], q[1]) for q in hidden]
        fronts.append((k, F, prof, ops, covered))
    cover = []
    for r in rects:
        roof(M, b, B, r, others, cover)
        steps_walls(M, b, B, r)
    cap_gaps(M, b, B, cover)
    T = roof_tris(b, B, others)
    # chimneys
    ch = list(b['chim'])
    if not ch and res and r0['model'] != 'flat':
        for i in range(rng.choice([1, 1, 2])):
            u = r0['hu'] * (rng.uniform(-0.6, -0.15) if i == 0 else rng.uniform(0.2, 0.65))
            v = r0['hv'] * rng.uniform(-0.25, 0.25)
            x, y = world(r0, u, v)
            ch.append([x, y, r0['e'] + r0['r'] * shape_f(r0['model'], r0, u, v) + rng.uniform(0.55, 0.9)])
    cm, cc = rng.choice([('brick_red', (0.85, 0.82, 0.8)), ('brick_red', (0.7, 0.66, 0.64)), ('plaster_worn', col('plaster_worn', '#c9c2b2')), ('plaster', col('plaster', '#8d5a4a'))])
    ca, sa = math.cos(r0['ang']), math.sin(r0['ang'])
    for x, y, h in ch:
        w, d = rng.choice([0.42, 0.55, 0.7]), 0.42
        for k, t in enumerate((0.0, 0.3, 0.6)):          # pull towards the main ridge if it hangs off the roof
            px, py = x + (r0['cx'] - x) * t, y + (r0['cn'] - y) * t
            hits = [roof_hit(T, px + ca * i * w / 2 - sa * j * d / 2, py + sa * i * w / 2 + ca * j * d / 2) for i in (-1, 1) for j in (-1, 1)]
            if None not in hits and in_poly(ring, px, py) and max(hits) - min(hits) < 1.2:
                lo, hi = min(hits), max(hits)
                top = min(max(h, hi + 0.4), hi + 1.3)
                chimney(M, px, py, lo - 0.2, top, r0['ang'], w, d, cm, cc, near)
                STATS['chim'] += 1
                STATS['chim_moved'] += k > 0
                break
        else:
            STATS['chim_dropped'] += 1
    # dormers
    if kind in ('new', 'town', 'reno') and r0['model'] == 'gable_u' and r0['hv'] > 3.2 and r0['r'] > 2.7 and r0['hu'] > 4 and rng.random() < (0.22 if kind == 'new' else 0.12):
        s = 1 if world(r0, 0, 1)[1] < r0['cn'] else -1
        for t in ([-0.45, 0.45] if r0['hu'] > 6 else [0.0]):
            # keep only dormers whose foot and back both lie on the visible roof of the main body
            u = r0['hu'] * t
            ok = True
            for du in (-0.7, 0.7):
                for v in (s * r0['hv'] * 0.72, s * r0['hv'] * 0.3):
                    z = roof_hit(T, *world(r0, u + du, v))
                    own = r0['e'] + r0['r'] * (1 - abs(v) / r0['hv']) + 0.07 + B['lift']
                    ok &= z is not None and abs(z - own) < 0.06
            if ok:
                dormer(M, b, B, r0, s, u)
                STATS['dormer'] += 1
            else:
                STATS['dormer_dropped'] += 1
    # entrance steps, canopy, balconies, dishes
    dished = False
    for k, F, prof, ops, covered in fronts:
        for o in ops:
            if o['t'] != 'door':
                continue
            gz = ground(*F(o['u'] + o['w'] / 2, 0, 0.6)[:2])
            rise = o['z'] - gz
            if rise > 0.1 and b['street'][k] > 1.2:
                m = max(1, int(round(rise / 0.17)))
                cs = col('concrete', '#a8a39a')
                for i in range(m):
                    F.box(M, o['u'] - 0.25, o['u'] + o['w'] + 0.25, gz - 0.3, o['z'] - rise * i / m, 0.0 if i == 0 else 0.3 * i, 0.3 * (i + 1) + 0.25 if i == 0 else 0.3 * i + 0.55, 'concrete', cs, ('+y', '-z'))
            if not b['style'].get('plain') and kind in ('old', 'reno', 'new') and b['street'][k] > 4.5 and rng.random() < 0.22 and o['z'] + o['h'] + 0.75 < interp(prof, o['u'] + o['w'] / 2):
                porch(M, F, o, B, b, gz)
            elif not b['style'].get('plain') and kind in ('old', 'reno', 'new', 'kostka', 'shop', 'town') and rng.random() < 0.6 and o['z'] + o['h'] + 0.35 < interp(prof, o['u'] + o['w'] / 2):
                z = o['z'] + o['h'] + 0.18
                F.box(M, o['u'] - 0.35, o['u'] + o['w'] + 0.35, z, z + 0.09, 0.0, 0.75, 'metal', col('metal', b['roof_col']), ('+y',))
        if kind in ('kostka', 'new', 'town') and k == b['front'] and eave - base > 4.6 and F.L > 5 and rng.random() < (0.8 if kind == 'kostka' else 0.4):
            up = [o for o in ops if o['t'] == 'window' and o['z'] > base + 3]
            if up:
                o = rng.choice(up)
                u0, u1 = max(0.3, o['u'] - 0.6), min(F.L - 0.3, o['u'] + o['w'] + 0.6)
                o['z'], o['h'] = o['z'], o['h']
                balcony(M, F, u0, u1, o['z'] - 0.12, B)
        if res and not dished and rng.random() < 0.14 and F.L > 4:
            u = F.L * rng.choice([0.08, 0.92])
            z = min(eave - 0.5, base + rng.uniform(2.2, 4.5))
            if not any(a - 0.3 < u < c + 0.3 for a, c in covered) and not any(o['u'] - 0.4 < u < o['u'] + o['w'] + 0.4 for o in ops):
                rad = rng.uniform(0.28, 0.4)
                dished = True
                if min(interp(prof, u - rad), interp(prof, u + rad)) > z + rad + 0.1 and z - rad > ground(*F(u, 0, 0.1)[:2]) + 0.3:
                    dish(M, F, u, z, rad)
                    STATS['dish'] += 1
                else:
                    STATS['dish_dropped'] += 1
        if kind == 'shop' and k == b['front'] and F.L > 4 and not covered:
            z = min(eave - 0.15, base + 3.0)
            if z - 0.55 > base + 2.3:
                F.box(M, 0.4, F.L - 0.4, z - 0.55, z, 0.0, 0.07, 'paint', col('paint', rng.choice(['#2f6b3f', '#1f4f8a', '#b0353c', '#d9b044'])))
    return {'t': 'poly', 'p': [[round(x, 2), round(y, 2)] for x, y in ring], 'h0': round(z0, 2), 'h1': round(top_all, 2)}


# ------------------------------------------------------------------ yard stock (positions read off the orthophoto)
STOCK = [((-309, -9), (-296, -15), 2), ((-308.5, -12.5), (-296, -18.5), 2), ((-294, -17), (-278, -26), 2), ((-290, -67), (-274, -75), 3),
         ((-270, -42), (-249, -57), 2), ((-327, -3), (-319, -8), 1)]


def yard(M):
    rng = random.Random(1413)
    cols = []
    for (a, b_, rows) in STOCK:
        L = math.dist(a, b_)
        ux, uy = (b_[0] - a[0]) / L, (b_[1] - a[1]) / L
        for i in range(int(L / 1.7)):
            for j in range(rows):
                if rng.random() < 0.22:
                    continue
                x = a[0] + ux * (i * 1.7 + rng.uniform(-0.2, 0.2)) - uy * j * 1.6
                y = a[1] + uy * (i * 1.7 + rng.uniform(-0.2, 0.2)) + ux * j * 1.6
                g = ground(x, y)
                w, d = 1.2, 1.0
                kind = rng.choice(['block', 'block', 'paver', 'brick', 'pallet', 'ring'])
                n = rng.randint(1, 3)
                h = g

                def bx(z0, z1, w, d, mat, c):
                    M.box((x - ux * w / 2 + uy * d / 2, y - uy * w / 2 - ux * d / 2, z0), (ux * w, uy * w, 0), (-uy * d, ux * d, 0), (0, 0, z1 - z0), mat, c, ('-z',))
                if kind == 'ring':
                    r = rng.uniform(0.45, 0.65)
                    ring = [(x + r * math.cos(k / 10 * 6.2832), y + r * math.sin(k / 10 * 6.2832)) for k in range(10)]
                    for k in range(10):
                        p, q = ring[k], ring[(k + 1) % 10]
                        M.face(((*p, g), (*q, g), (*q, g + 0.6 * n), (*p, g + 0.6 * n)), 'concrete', col('concrete', '#b4b1a8'))
                    M.face([(*p, g + 0.6 * n) for p in ring], 'concrete', col('concrete', '#8f8c84'))
                    h = g + 0.6 * n
                elif kind == 'pallet':
                    for _ in range(n * 3):
                        bx(h, h + 0.11, w, d, 'wood_planks', col('wood_planks', '#b09068'))
                        h += 0.16
                else:
                    mat, c = {'block': ('concrete', col('concrete', '#c4c2bc')), 'paver': ('concrete', col('concrete', '#8d8a86')), 'brick': ('brick_red', (0.9, 0.85, 0.82))}[kind]
                    for _ in range(n):
                        bx(h, h + 0.12, w, d, 'wood_planks', col('wood_planks', '#a5855f'))
                        bx(h + 0.12, h + 0.62, w - 0.08, d - 0.08, mat, c)
                        h += 0.64
                cols.append({'t': 'cyl', 'c': [round(x, 2), round(y, 2)], 'r': 0.65, 'h0': round(g - 0.3, 2), 'h1': round(h, 2)})
    return cols


# ------------------------------------------------------------------ GLB
def write_glb(path, name, M, origin):
    ox, on = origin
    bins = bytearray()
    views, accs, prims, mats = [], [], [], []

    def add(arr, ctype, typ, stride=None, target=34962, norm=False, minmax=False, count=None):
        while len(bins) % 4:
            bins.append(0)
        data = arr.tobytes()
        v = {'buffer': 0, 'byteOffset': len(bins), 'byteLength': len(data), 'target': target}
        if stride:
            v['byteStride'] = stride
        bins.extend(data)
        views.append(v)
        a = {'bufferView': len(views) - 1, 'componentType': ctype, 'count': count or len(arr), 'type': typ}
        if norm:
            a['normalized'] = True
        if minmax:
            a['min'] = [int(q) for q in arr[:, :3].min(0)]
            a['max'] = [int(q) for q in arr[:, :3].max(0)]
        accs.append(a)
        return len(accs) - 1
    nodes, meshes = [], []
    for mat in sorted(M.m):
        pos, nrm, uv, cl, idx, _ = M.m[mat]
        if not idx:
            continue
        pos = np.array(pos, np.int64)
        pos[:, 0] -= int(round(ox * 100))
        pos[:, 2] += int(round(on * 100))
        assert np.abs(pos).max() < 32760, (name, mat)
        p4 = np.zeros((len(pos), 4), np.int16)
        p4[:, :3] = pos
        n4 = np.zeros((len(pos), 4), np.int8)
        n4[:, :3] = nrm
        c4 = np.full((len(pos), 4), 255, np.uint8)
        c4[:, :3] = cl
        uva = np.array(uv, np.float32)
        uva -= np.floor(uva.min(0) / 60) * 60       # keep numbers small (60 = multiple of every texture size used)
        attrs = {'POSITION': add(p4, 5122, 'VEC3', 8, minmax=True, count=len(p4)), 'NORMAL': add(n4, 5120, 'VEC3', 4, norm=True, count=len(n4)),
                 'TEXCOORD_0': add(uva.astype(np.float32), 5126, 'VEC2'), 'COLOR_0': add(c4, 5121, 'VEC4', norm=True)}
        ia = np.array(idx, np.uint32)
        short = len(pos) < 65535
        ind = add(ia.astype(np.uint16) if short else ia, 5123 if short else 5125, 'SCALAR', target=34963)
        mats.append({'name': mat, 'pbrMetallicRoughness': {'baseColorFactor': [1, 1, 1, 1], 'metallicFactor': 0, 'roughnessFactor': 0.8}})
        meshes.append({'name': f'{name}_{mat}', 'primitives': [{'attributes': attrs, 'indices': ind, 'material': len(mats) - 1}]})
        nodes.append({'name': f'{name}_{mat}', 'mesh': len(meshes) - 1, 'translation': [ox, 0, -on], 'scale': [0.01, 0.01, 0.01]})
    while len(bins) % 4:
        bins.append(0)
    js = {'asset': {'version': '2.0', 'generator': 'rakow village.py'}, 'extensionsUsed': ['KHR_mesh_quantization'],
          'extensionsRequired': ['KHR_mesh_quantization'], 'scene': 0, 'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes,
          'meshes': meshes, 'materials': mats, 'accessors': accs, 'bufferViews': views, 'buffers': [{'byteLength': len(bins)}]}
    j = json.dumps(js, separators=(',', ':')).encode()
    j += b' ' * (-len(j) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(bins)))
        f.write(struct.pack('<II', len(j), 0x4E4F534A) + j)
        f.write(struct.pack('<II', len(bins), 0x004E4942) + bytes(bins))
    return os.path.getsize(path)


def check(M, b):
    """rays from above over the footprint: the first surface hit must face up and sit at roof level"""
    tris = []
    for d in M.m.values():
        pos = np.array(d[0], float) if d[0] else np.zeros((0, 3))
        for i in range(0, len(d[4]), 3):
            q = pos[d[4][i:i + 3]] / 100.0                 # (x, h, -n)
            tris.append([(v[0], -v[2], v[1]) for v in q])
    T = np.array(tris)
    xs, ys = [p[0] for p in b['ring']], [p[1] for p in b['ring']]
    bad = tot = down = 0
    A, B_, C = T[:, 0], T[:, 1], T[:, 2]
    den = (B_[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B_[:, 0]) * (A[:, 1] - C[:, 1])
    ok = np.abs(den) > 1e-6
    A, B_, C, den = A[ok], B_[ok], C[ok], den[ok]
    for x in np.arange(min(xs) + 0.21, max(xs), max(0.5, (max(xs) - min(xs)) / 14)):
        for y in np.arange(min(ys) + 0.23, max(ys), max(0.5, (max(ys) - min(ys)) / 14)):
            if not all(in_poly(b['ring'], x + dx, y + dy) for dx, dy in ((0.25, 0), (-0.25, 0), (0, 0.25), (0, -0.25))):
                continue
            l1 = ((B_[:, 1] - C[:, 1]) * (x - C[:, 0]) + (C[:, 0] - B_[:, 0]) * (y - C[:, 1])) / den
            l2 = ((C[:, 1] - A[:, 1]) * (x - C[:, 0]) + (A[:, 0] - C[:, 0]) * (y - C[:, 1])) / den
            hit = (l1 >= -1e-4) & (l2 >= -1e-4) & (l1 + l2 <= 1.0001)
            tot += 1
            if not hit.any():
                bad += 1
                continue
            z = l1[hit] * A[hit, 2] + l2[hit] * B_[hit, 2] + (1 - l1[hit] - l2[hit]) * C[hit, 2]
            k = int(np.argmax(z))
            down += den[hit][k] < 0                      # clockwise in plan = back face from above
            bad += z[k] < roof_h(b['rects'], x, y) - 0.25
    return tot, bad, int(down)


def main():
    verify = '--check' in sys.argv
    plan = json.load(open(P('data/build/village_plan.json')))['b']
    # houses described in data/facades/*.json are built by blender/facades.py
    sys.path.insert(0, P('tools'))
    import facades_common
    n0 = len(plan)
    plan, auto = facades_common.village_keep(plan)
    if n0 != len(plan):
        print(f'surveyed: {n0 - len(plan)} generated buildings left out' + (f' (not named in "replaces", but covered: {", ".join(auto)})' if auto else ''))
    # anything another agent claimed after the plan was made
    grid = {}
    for b in plan:
        xs, ys = [p[0] for p in b['ring']], [p[1] for p in b['ring']]
        for i in range(int(min(xs) // 20), int(max(xs) // 20) + 1):
            for j in range(int(min(ys) // 20), int(max(ys) // 20) + 1):
                grid.setdefault((i, j), []).append(b)

    def others_of(me):
        return lambda x, n: any(o is not me and in_poly(o['ring'], x, n) for o in grid.get((int(x // 20), int(n // 20)), ()))
    tiles = {}
    for b in plan:
        tiles.setdefault((min(5, max(0, int((b['cx'] + 900) // TILE))), min(5, max(0, int((b['cn'] + 900) // TILE)))), []).append(b)
    colliders, names, total, size = [], [], 0, 0
    stats = [0, 0, 0, []]
    for (i, j), blds in sorted(tiles.items()):
        M = Mesh()
        for b in blds:
            colliders.append(build(M, b, others_of(b)))
            if verify:
                S = Mesh()
                keep = dict(STATS)
                build(S, b, others_of(b))
                STATS.update(keep)
                tot, bad, down = check(S, b)
                stats[0] += tot
                stats[1] += bad
                stats[2] += down
                if tot and (bad > 0.02 * tot or down > 0.02 * tot):
                    stats[3].append((b['id'], b['cx'], b['cn'], b['kind'], tot, bad, down))
        if i == 2 and j in (2, 2):
            colliders += yard(M)
        name = f'village_{i}_{j}'
        s = write_glb(P('game/assets', name + '.glb'), name, M, (-900 + TILE * (i + 0.5), -900 + TILE * (j + 0.5)))
        names.append(name + '.glb')
        total += M.tris
        size += s
        print(f'{name}: {len(blds)} buildings, {M.tris} tris, {s / 1e6:.2f} MB')
    for f in os.listdir(P('game/assets')):
        if f.startswith('village_') and f.endswith('.glb') and f not in names:
            os.remove(P('game/assets', f))
    names += sorted(f for f in os.listdir(P('game/assets')) if f.startswith(('facades_', 'landmarks_markets')) and f.endswith('.glb'))
    json.dump(names, open(P('game/world/village.json'), 'w'))
    json.dump(colliders, open(P('data/build/colliders_village.json'), 'w'), separators=(',', ':'))
    print('attachments:', STATS)
    print(f'TOTAL {len(plan)} buildings, {total} tris, {size / 1e6:.2f} MB, {len(names)} tiles')


    if verify:
        print(f'roof ray check: {stats[0]} rays, {stats[1]} missed the roof, {stats[2]} hit a back face; buildings >2% bad: {len(stats[3])}')
        for q in stats[3][:15]:
            print('  ', q)


if __name__ == '__main__':
    main()

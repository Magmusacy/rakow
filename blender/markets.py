"""The two supermarkets of Raków as individually modelled sites (DINO, Kościuszki 44; BIEDRONKA, Łagowska 28).

    .venv/bin/python blender/markets.py          (pure Python, no Blender needed, ~5 s)
    sh tools/facades_build.sh                    (afterwards, when data/facades/markets.json changed)

Writes game/assets/landmarks_markets.glb, data/build/colliders_markets.json, data/facades/markets.json (ground,
clearings; consumed by tools/facades_build), registers the GLB in game/world/village.json and puts a few parked
cars into game/world/parked.json. Every run gives the same result.

Sources (viewing and measuring only, nothing is pasted): Street View 2024, place photos 2017-2026, GUGiK orthophoto.
Coordinates are the project's local metres (x east, n north, h up). Wall frame: u runs from the left corner to the
right one seen from outside, d is out of the wall, z is above the shop floor."""
import io, json, math, os, random, struct, sys, zlib
import numpy as np
import shapely
from shapely.geometry import Polygon, LineString, Point, box as sbox

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import facades_kit as K                       # read only: text outlines, triangulation, colour calibration

P = lambda *a: os.path.join(ROOT, *a)
_H = np.fromfile(P('game/world/height.bin'), '<u2').reshape(1801, 1801).astype(float) / 1000 - 10


def gh(x, n):
    c, r = x + 900, 900 - n
    i, j = int(c), int(r)
    a, b = c - i, r - j
    return float((_H[j, i] * (1 - a) + _H[j, i + 1] * a) * (1 - b) + (_H[j + 1, i] * (1 - a) + _H[j + 1, i + 1] * a) * b)


def surf(x, n):
    import facades
    r = facades.road_h(x, n)
    return gh(x, n) if r is None else max(gh(x, n), r)


# --------------------------------------------------------------------------- mesh
def paint(c, mat='paint'):
    if mat in ('mk_glass',):
        return (1.0, 1.0, 1.0)
    if mat == 'emissive':
        return K.lin(c)
    return K.col(mat, c)


class Mesh:
    def __init__(s):
        s.m = {}
        s.tris = 0

    def tri(s, p, mat, col, uv=None, nrm=None):
        a, b, c = (np.asarray(q, float) for q in p)
        n = np.cross(b - a, c - a)
        ln = np.linalg.norm(n)
        if ln < 1e-9:
            return
        n = n / ln if nrm is None else nrm
        v = s.m.setdefault(mat, ([], [], [], []))
        if uv is None:
            if abs(n[2]) > 0.95:
                uv = [(q[0], q[1]) for q in (a, b, c)]
            else:
                t = np.array([-n[1], n[0], 0.0])
                t /= np.linalg.norm(t)
                w = np.cross(n, t)
                uv = [(float(q @ t), float(q @ w)) for q in (a, b, c)]
        cc = (1.0, 1.0, 1.0) if col is None else paint(col, mat) if isinstance(col, str) else col
        for q, t_ in zip((a, b, c), uv):
            v[0].append(q)
            v[1].append(n)
            v[2].append(t_)
            v[3].append(cc)
        s.tris += 1

    def quad(s, a, b, c, d, mat, col, uv=None):
        s.tri((a, b, c), mat, col, None if uv is None else (uv[0], uv[1], uv[2]))
        s.tri((a, c, d), mat, col, None if uv is None else (uv[0], uv[2], uv[3]))

    def box(s, o, ax, ay, az, mat, col, skip=()):
        """o = corner, ax/ay/az edge vectors (right handed: ax x ay = +az direction)"""
        o, ax, ay, az = (np.asarray(q, float) for q in (o, ax, ay, az))
        if np.dot(np.cross(ax, ay), az) < 0:
            ax, ay = ay, ax
        p = lambda i, j, k: o + ax * i + ay * j + az * k
        faces = {'bottom': (p(0, 0, 0), p(0, 1, 0), p(1, 1, 0), p(1, 0, 0)), 'top': (p(0, 0, 1), p(1, 0, 1), p(1, 1, 1), p(0, 1, 1)),
                 'front': (p(0, 0, 0), p(1, 0, 0), p(1, 0, 1), p(0, 0, 1)), 'back': (p(1, 1, 0), p(0, 1, 0), p(0, 1, 1), p(1, 1, 1)),
                 'left': (p(0, 1, 0), p(0, 0, 0), p(0, 0, 1), p(0, 1, 1)), 'right': (p(1, 0, 0), p(1, 1, 0), p(1, 1, 1), p(1, 0, 1))}
        for k, f in faces.items():
            if k not in skip:
                s.quad(*f, mat, col)

    def obox(s, x, n, h0, h1, w, d, ang, mat, col, skip=()):
        """upright box centred at (x, n): w along direction ang (radians from +x), d across"""
        u = np.array([math.cos(ang), math.sin(ang), 0.0])
        v = np.array([-u[1], u[0], 0.0])
        o = np.array([x, n, h0]) - u * w / 2 - v * d / 2
        s.box(o, u * w, v * d, (0, 0, h1 - h0), mat, col, skip)

    def cyl(s, p0, p1, r, mat, col, seg=8, r2=None, caps=True):
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        r2 = r if r2 is None else r2
        ax = p1 - p0
        ax /= np.linalg.norm(ax)
        t = np.cross(ax, (0, 0, 1) if abs(ax[2]) < 0.9 else (1, 0, 0))
        t /= np.linalg.norm(t)
        w = np.cross(ax, t)
        ring = lambda p, rr: [p + (t * math.cos(a) + w * math.sin(a)) * rr for a in (2 * math.pi * i / seg for i in range(seg))]
        a, b = ring(p0, r), ring(p1, r2)
        for i in range(seg):
            j = (i + 1) % seg
            s.quad(a[i], a[j], b[j], b[i], mat, col)
        if caps:
            for i in range(1, seg - 1):
                s.tri((b[0], b[i], b[i + 1]), mat, col)
                s.tri((a[0], a[i + 1], a[i]), mat, col)

    def tube(s, path, r, mat, col, seg=4):
        for a, b in zip(path, path[1:]):
            s.cyl(a, b, r, mat, col, seg, caps=False)

    def poly3(s, pts, mat, col):
        for i in range(1, len(pts) - 1):
            s.tri((pts[0], pts[i], pts[i + 1]), mat, col)


class Wall:
    def __init__(s, a, b, floor):
        s.a = np.array([a[0], a[1], floor], float)
        e = np.array([b[0] - a[0], b[1] - a[1], 0.0])
        s.L = float(np.linalg.norm(e))
        s.t = e / s.L
        s.n = np.array([s.t[1], -s.t[0], 0.0])
        s.ang = math.atan2(s.t[1], s.t[0])
        s.floor = floor

    def __call__(s, u, z, d=0.0):
        return s.a + s.t * u + s.n * d + np.array([0, 0, z])

    def xy(s, u, d=0.0):
        p = s(u, 0, d)
        return float(p[0]), float(p[1])

    def box(s, M, u0, u1, z0, z1, d0, d1, mat, col, skip=()):
        M.box(s(u0, z0, d0), s.t * (u1 - u0), s.n * (d1 - d0), (0, 0, z1 - z0), mat, col, skip)

    def face(s, M, g, d, mat, col, flip=False):
        """triangulated (u,z) geometry at depth d, facing out of the wall (flip: facing into the building)"""
        for q in K.tris(g):
            q = q[::-1] if flip else q
            M.tri([s(u, z, d) for u, z in q], mat, col, [(u, z) for u, z in q])

    def rect(s, M, u0, u1, z0, z1, d, mat, col):
        s.face(M, sbox(u0, z0, u1, z1), d, mat, col)

    def extrude(s, M, g, d0, d1, mat, col, back=False, side_col=None):
        s.face(M, g, d1, mat, col)
        if back:
            s.face(M, g, d0, mat, col, flip=True)
        for p in K.polys(g):
            p = shapely.geometry.polygon.orient(p, 1.0)
            for ring in [p.exterior, *p.interiors]:
                c = list(ring.coords)
                for (u0, z0), (u1, z1) in zip(c, c[1:]):
                    M.quad(s(u0, z0, d1), s(u0, z0, d0), s(u1, z1, d0), s(u1, z1, d1), mat, side_col or col)

    def text(s, M, txt, u0, u1, z0, z1, d, depth, col, mat='paint'):
        for g in K.text_shapes(txt, u0, u1, z0, z1, 'sans'):
            if depth > 0.01:
                s.extrude(M, g, d, d + depth, mat, col)
            else:
                s.face(M, g, d, mat, col)


def rect(u0, u1, z0, z1):
    return sbox(u0, z0, u1, z1)


def rounded(u0, u1, z0, z1, r):
    return sbox(u0 + r, z0 + r, u1 - r, z1 - r).buffer(r, 5)


def ellipse(u, z, rx, rz, n=28):
    return Polygon([(u + rx * math.cos(2 * math.pi * i / n), z + rz * math.sin(2 * math.pi * i / n)) for i in range(n)])


# --------------------------------------------------------------------------- colliders
COL = []


def c_poly(pts, h0, h1):
    COL.append({'t': 'poly', 'p': [[round(float(x), 2), round(float(n), 2)] for x, n in pts], 'h0': round(h0, 2), 'h1': round(h1, 2)})


def c_seg(a, b, r, h0, h1):
    COL.append({'t': 'seg', 'a': [round(float(v), 2) for v in a], 'b': [round(float(v), 2) for v in b], 'r': r, 'h0': round(h0, 2), 'h1': round(h1, 2)})


def c_cyl(x, n, r, h0, h1):
    COL.append({'t': 'cyl', 'c': [round(float(x), 2), round(float(n), 2)], 'r': r, 'h0': round(h0, 2), 'h1': round(h1, 2)})


def c_box(x, n, w, d, ang, h0, h1):
    u = (math.cos(ang), math.sin(ang))
    v = (-u[1], u[0])
    c_poly([(x + u[0] * a * w / 2 + v[0] * b * d / 2, n + u[1] * a * w / 2 + v[1] * b * d / 2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], h0, h1)


# --------------------------------------------------------------------------- shared pieces
STEEL, DARK, GALV = '#9a9da0', '#2a2c30', '#b4b7b9'


def wall_with_holes(M, W, outline, holes, mat, col, d=0.0, reveal=0.0, reveal_col=None):
    g = outline
    for h in holes:
        g = g.difference(rect(*h))
    W.face(M, g, d, mat, col)
    if reveal:
        for u0, u1, z0, z1 in holes:
            rc = reveal_col or col
            M.quad(W(u0, z0, d), W(u0, z1, d), W(u0, z1, d - reveal), W(u0, z0, d - reveal), 'paint', rc)
            M.quad(W(u1, z0, d - reveal), W(u1, z1, d - reveal), W(u1, z1, d), W(u1, z0, d), 'paint', rc)
            M.quad(W(u0, z1, d), W(u1, z1, d), W(u1, z1, d - reveal), W(u0, z1, d - reveal), 'paint', rc)
            M.quad(W(u0, z0, d - reveal), W(u1, z0, d - reveal), W(u1, z0, d), W(u0, z0, d), 'paint', rc)


def window(M, W, u0, u1, z0, z1, d=-0.12, frame='#55585c', panes=2, dark='#1a2024', light=True):
    """strip window: dim backing with a lamp line, glass, frame"""
    W.rect(M, u0, u1, z0, z1, d - 0.08, 'paint', dark)
    if light:
        W.rect(M, u0 + 0.15, u1 - 0.15, z1 - 0.22, z1 - 0.16, d - 0.075, 'emissive', '#4d4a40')
    W.rect(M, u0, u1, z0, z1, d, 'mk_glass', None)
    f = 0.055
    for a, b, c, e in ((u0, u1, z0, z0 + f), (u0, u1, z1 - f, z1), (u0, u0 + f, z0 + f, z1 - f), (u1 - f, u1, z0 + f, z1 - f)):
        W.box(M, a, b, c, e, d - 0.02, d + 0.03, 'metal', frame, skip=())
    for i in range(1, panes):
        u = u0 + (u1 - u0) * i / panes
        W.box(M, u - f / 2, u + f / 2, z0 + f, z1 - f, d - 0.02, d + 0.025, 'metal', frame)


def poster(M, W, u0, u1, z0, z1, d, kind, bg=None):
    """our own neutral shop posters: coloured field, simple fruit / bread / bottle shapes and short words"""
    bgs = ['#2f7d46', '#c8452f', '#e2a62b', '#2b5f8c']
    words = ['ŚWIEŻE', 'PIECZYWO', 'OWOCE', 'NAPOJE']
    W.rect(M, u0, u1, z0, z1, d, 'paint', bg or bgs[kind % 4])
    w, h = u1 - u0, z1 - z0
    W.rect(M, u0 + 0.04, u1 - 0.04, z0 + 0.04, z0 + h * 0.22, d + 0.002, 'paint', '#f1ede2')
    W.text(M, words[kind % 4], u0 + w * 0.08, u1 - w * 0.08, z1 - h * 0.3, z1 - h * 0.05, d + 0.004, 0, '#f6f2e6')
    cu, cz, r = u0 + w / 2, z0 + h * 0.46, min(w, h) * 0.2
    if kind % 4 == 0:
        W.face(M, ellipse(cu - r * 0.6, cz, r, r), d + 0.004, 'paint', '#d8432e')
        W.face(M, ellipse(cu + r * 0.7, cz - r * 0.1, r * 0.85, r * 0.85), d + 0.006, 'paint', '#e9b72c')
    elif kind % 4 == 1:
        W.face(M, ellipse(cu, cz, r * 1.6, r * 0.85), d + 0.004, 'paint', '#d99a47')
        for i in (-1, 0, 1):
            W.face(M, ellipse(cu + i * r * 0.7, cz + r * 0.25, r * 0.18, r * 0.4), d + 0.006, 'paint', '#f0cf8e')
    elif kind % 4 == 2:
        for i, c in enumerate(('#c0392b', '#6c9a2f', '#d9772b')):
            W.face(M, ellipse(cu + (i - 1) * r * 1.05, cz + (i % 2) * r * 0.3, r * 0.7, r * 0.7), d + 0.004 + i * 0.001, 'paint', c)
    else:
        for i, c in enumerate(('#7fb2c9', '#e8e4d8', '#7fb2c9')):
            x = cu + (i - 1) * r
            W.face(M, shapely.union_all([rect(x - r * 0.32, x + r * 0.32, cz - r, cz + r * 0.5), rect(x - r * 0.13, x + r * 0.13, cz + r * 0.4, cz + r * 1.1)]),
                   d + 0.004, 'paint', c)


def interior(M, W, u0, u1, depth, h, rng, shelves=True, checkout=None):
    """the shop seen through the glass: floor, walls, bright ceiling strips, aisles of low shelves with goods, a checkout"""
    d0, d1 = -depth, -0.02
    M.quad(W(u0, 0.012, d1), W(u1, 0.012, d1), W(u1, 0.012, d0), W(u0, 0.012, d0), 'paint', '#c4bdae')
    M.quad(W(u0, h, d0), W(u1, h, d0), W(u1, h, d1), W(u0, h, d1), 'paint', '#d6d3ca')
    W.rect(M, u0, u1, 0, h, d0, 'paint', '#c6c2b6')
    M.quad(W(u0, 0, d0), W(u0, h, d0), W(u0, h, d1), W(u0, 0, d1), 'paint', '#bab6aa')
    M.quad(W(u1, 0, d1), W(u1, h, d1), W(u1, h, d0), W(u1, 0, d0), 'paint', '#bab6aa')
    u = u0 + 0.4
    while u < u1 - 0.3:
        M.quad(W(u, h - 0.012, d0 + 0.2), W(u + 0.2, h - 0.012, d0 + 0.2), W(u + 0.2, h - 0.012, d1 - 0.25), W(u, h - 0.012, d1 - 0.25), 'emissive', '#f4efdc')
        u += 1.15
    goods = ['#c8322a', '#e9b62a', '#3f8f45', '#2f6fb2', '#efe9da', '#9a4a9a', '#e8782a', '#d94f70', '#7fc4d8', '#8a5a30']
    W.rect(M, u0 + 0.1, u1 - 0.1, 2.05, 2.25, d0 + 0.004, 'emissive', '#cfe0e6')     # chilled cabinet along the back
    u = u0 + 0.15
    while u < u1 - 0.3:
        w = rng.uniform(0.12, 0.3)
        for z in (0.45, 0.95, 1.45):
            W.rect(M, u, u + w, z, z + rng.uniform(0.2, 0.4), d0 + 0.006, 'paint', rng.choice(goods))
        u += w + 0.05
    if shelves:
        u = u0 + 0.55
        far, near = d0 + 0.7, -1.7
        while u + 0.45 < u1 - 0.3 and far < near:           # aisles running back from the glass
            W.box(M, u + 0.19, u + 0.23, 0, 1.42, far, near, 'paint', '#d9d7d0')
            W.box(M, u, u + 0.42, 0, 0.16, far, near, 'paint', '#5a5d61', skip=('bottom',))
            for z in (0.16, 0.58, 1.0):
                for du, sgn in ((0.02, -1), (0.4, 1)):
                    v = near - 0.02
                    while v > far + 0.25:
                        w, hh = rng.uniform(0.12, 0.34), rng.uniform(0.16, 0.34)
                        q = [W(u + du, z, v), W(u + du, z, v - w), W(u + du, z + hh, v - w), W(u + du, z + hh, v)]
                        M.quad(*(q if sgn < 0 else q[::-1]), 'paint', rng.choice(goods))
                        v -= w + 0.03
                v = u + 0.01
                while v < u + 0.36:                           # end cap facing the glass
                    w = rng.uniform(0.08, 0.14)
                    W.rect(M, v, v + w, z, z + rng.uniform(0.18, 0.34), near + 0.004, 'paint', rng.choice(goods))
                    v += w + 0.015
                W.box(M, u, u + 0.42, z - 0.025, z, far, near + 0.03, 'paint', '#eceae4', skip=('bottom', 'back'))
            u += 1.3
    if checkout:
        a, b = checkout
        W.box(M, a, b, 0, 0.86, -1.3, -0.75, 'paint', '#d9dadc')
        W.box(M, a + 0.05, b - 0.35, 0.86, 0.885, -1.24, -0.81, 'paint', '#1d1f22')       # belt
        W.box(M, b - 0.3, b - 0.04, 0.98, 1.24, -1.12, -1.06, 'metal', '#26282b')          # till screen
        W.box(M, b - 0.19, b - 0.15, 0.86, 1.0, -1.11, -1.07, 'metal', '#8d9094')
        W.rect(M, a, b, 0.55, 0.68, -0.746, 'paint', '#c8322a')
        for i in range(4):
            u = a + 0.12 + i * 0.2
            W.box(M, u, u + 0.13, 0.885, 0.885 + rng.uniform(0.08, 0.2), -1.14, -0.96, 'paint', rng.choice(goods))


def shopfront(M, W, u0, u1, z1, d, mullions, door, frame='#63666a', posters=(), sliding=True):
    """aluminium glazing with an automatic sliding door door=(a, b); mullions = list of u"""
    W.face(M, rect(u0, u1, 0.03, z1) if sliding else rect(u0, u1, 0.03, z1).difference(rect(door[0], door[1], 0.0, 2.22)), d, 'mk_glass', None)
    bar = lambda a, b, c, e, dd=0.045: W.box(M, a, b, c, e, d - 0.03, d + dd, 'metal', frame)
    bar(u0, u1, z1 - 0.08, z1)
    bar(u0, u1, 2.22, 2.3, 0.05)
    for u in [u0 + 0.035, u1 - 0.035, *mullions]:
        bar(u - 0.035, u + 0.035, 0.03, z1 - 0.08)
    a, b = door
    for u0_, u1_ in ((u0, a), (b, u1)):
        if u1_ - u0_ > 0.1:
            bar(u0_, u1_, 0.03, 0.14)
    mid = (a + b) / 2
    for x0, x1 in ((a, mid - 0.004), (mid + 0.004, b)) if sliding else ():     # two sliding leaves (not sliding: the game builds them)
        for p in ((x0, x0 + 0.05, 0.03, 2.22), (x1 - 0.05, x1, 0.03, 2.22), (x0, x1, 0.03, 0.12), (x0, x1, 2.14, 2.22)):
            W.box(M, *p, d + 0.01, d + 0.07, 'metal', '#8d9094')
    for x in (mid - 0.11, mid + 0.08) if sliding else ():
        W.box(M, x, x + 0.03, 0.95, 1.25, d + 0.07, d + 0.1, 'metal', GALV)
    W.box(M, mid - 0.12, mid + 0.12, 2.32, 2.4, d + 0.04, d + 0.1, 'metal', DARK)      # motion sensor
    W.box(M, a - 0.1, b + 0.1, -0.05, 0.022, 0.03, 0.75, 'paint', '#2d2b29')          # door mat
    for i, (pu0, pu1, pz0, pz1, kind) in enumerate(posters):
        poster(M, W, pu0, pu1, pz0, pz1, d + 0.012, kind)


def downpipe(M, W, u, top, col, d=0.09, bottom=0.12):
    M.cyl(W(u, bottom, d), W(u, top - 0.35, d), 0.055, 'metal', col, 8)
    M.tube([W(u, top - 0.35, d), W(u, top - 0.05, d + 0.22)], 0.055, 'metal', col, 8)
    M.tube([W(u, bottom, d), W(u, bottom - 0.1, d + 0.16)], 0.055, 'metal', col, 8)
    for z in (0.6, 2.2):
        W.box(M, u - 0.08, u + 0.08, z, z + 0.05, 0.0, d + 0.02, 'metal', col)


def wall_lamp(M, W, u, z, col='#3a3c40'):
    W.box(M, u - 0.14, u + 0.14, z, z + 0.14, 0, 0.2, 'metal', col)
    W.box(M, u - 0.11, u + 0.11, z - 0.012, z, 0.05, 0.18, 'emissive', '#6a6452')


def street_lamp(M, x, n, h, head_dir, collide=True):
    g = gh(x, n)
    M.cyl((x, n, g - 0.2), (x, n, g + 0.9), 0.085, 'metal', '#8d9092', 8)
    M.cyl((x, n, g + 0.9), (x, n, g + h), 0.062, 'metal', '#8d9092', 8, r2=0.042)
    d = np.array([math.cos(head_dir), math.sin(head_dir), 0])
    top = np.array([x, n, g + h])
    M.tube([top, top + d * 0.35 + (0, 0, 0.12)], 0.035, 'metal', '#8d9092', 6)
    M.box(top + d * 0.3 + np.array([d[1], -d[0], 0]) * 0.13 + (0, 0, 0.07), d * 0.55, np.array([-d[1], d[0], 0]) * 0.26, (0, 0, 0.1), 'metal', '#6d7074')
    M.box(top + d * 0.38 + np.array([d[1], -d[0], 0]) * 0.09 + (0, 0, 0.055), d * 0.4, np.array([-d[1], d[0], 0]) * 0.18, (0, 0, 0.015), 'paint', '#d9d6cc')
    if collide:
        c_cyl(x, n, 0.12, g - 0.5, g + h)


def trolley(M, x, n, ang, handle='#b8231f'):
    """supermarket trolley, nose towards ang"""
    g = gh(x, n)
    f = np.array([math.cos(ang), math.sin(ang), 0.0])
    r = np.array([f[1], -f[0], 0.0])
    o = np.array([x, n, g])
    p = lambda a, b, z: o + f * a + r * b + (0, 0, z)
    t = 0.008
    top = [p(-0.42, -0.27, 0.99), p(0.45, -0.22, 0.95), p(0.45, 0.22, 0.95), p(-0.42, 0.27, 0.99)]
    bot = [p(-0.32, -0.22, 0.56), p(0.4, -0.18, 0.66), p(0.4, 0.18, 0.66), p(-0.32, 0.22, 0.56)]
    for ring in (top, bot):
        M.tube(ring + ring[:1], t * 1.4, 'metal', GALV, 3)
    for i in range(4):
        a0, a1, b0, b1 = top[i], top[(i + 1) % 4], bot[i], bot[(i + 1) % 4]
        k = 6 if i in (0, 2) else 4
        for j in range(k):
            M.tube([b0 + (b1 - b0) * j / k, a0 + (a1 - a0) * j / k], t, 'metal', GALV, 3)
    for j in range(5):
        M.tube([p(-0.32 + j * 0.17, -0.2, 0.56 + j * 0.02), p(-0.32 + j * 0.17, 0.2, 0.56 + j * 0.02)], t, 'metal', GALV, 3)
    for b in (-0.23, 0.23):
        M.tube([p(-0.55, b, 1.04), p(-0.42, b * 1.12, 0.99), p(-0.3, b, 0.3), p(0.36, b * 0.8, 0.22)], t * 1.8, 'metal', GALV, 4)
        M.tube([p(0.34, b * 0.8, 0.22), p(0.3, b * 0.8, 0.62)], t * 1.5, 'metal', GALV, 3)
    M.tube([p(-0.55, -0.25, 1.04), p(-0.55, 0.25, 1.04)], 0.022, 'paint', handle, 6)
    for a, b in ((-0.3, -0.24), (-0.3, 0.24), (0.36, -0.19), (0.36, 0.19)):
        M.cyl(p(a, b - 0.02, 0.075), p(a, b + 0.02, 0.075), 0.065, 'paint', '#1c1c1e', 8)
        M.tube([p(a, b, 0.09), p(a, b, 0.24)], t * 1.4, 'metal', GALV, 3)


def trolley_row(M, x, n, ang, count, handle='#b8231f'):
    """nested trolleys, the first at (x, n), each next one pushed in behind"""
    d = (math.cos(ang), math.sin(ang))
    for i in range(count):
        trolley(M, x - d[0] * 0.3 * i, n - d[1] * 0.3 * i, ang, handle)
    mid = (x - d[0] * 0.15 * (count - 1), n - d[1] * 0.15 * (count - 1))
    g = gh(*mid)
    c_box(mid[0], mid[1], 1.05 + 0.3 * (count - 1), 0.62, ang, g - 0.3, g + 1.05)


def wheelie(M, x, n, ang, col, big=False):
    g = gh(x, n)
    w, d, h = (1.35, 1.05, 1.25) if big else (0.6, 0.7, 1.0)
    M.obox(x, n, g + 0.14, g + h, w, d, ang, 'paint', col)
    M.obox(x, n, g + h, g + h + 0.08, w + 0.06, d + 0.08, ang, 'paint', K.shade(paint(col), 0.7))
    u = (math.cos(ang), math.sin(ang))
    for a in (-w / 2 + 0.09, w / 2 - 0.09):
        for b in (-d / 2 + 0.09, d / 2 - 0.09):
            c = np.array([x + u[0] * a - u[1] * b, n + u[1] * a + u[0] * b, g + 0.08])
            M.cyl(c - (u[0] * 0.03, u[1] * 0.03, 0), c + (u[0] * 0.03, u[1] * 0.03, 0), 0.08, 'paint', '#202022', 7)
    c_box(x, n, w, d, ang, g - 0.3, g + h)


def roll_cage(M, x, n, ang, closed='#22439c'):
    g = gh(x, n)
    u = np.array([math.cos(ang), math.sin(ang), 0])
    v = np.array([-u[1], u[0], 0])
    o = np.array([x, n, g])
    for a in (-0.4, 0.4):
        for b in (-0.35, 0.35):
            M.cyl(o + u * a + v * b + (0, 0, 0.12), o + u * a + v * b + (0, 0, 1.75), 0.015, 'metal', GALV, 4)
            M.cyl(o + u * a + v * (b - 0.02) + (0, 0, 0.07), o + u * a + v * (b + 0.02) + (0, 0, 0.07), 0.06, 'paint', '#202022', 7)
    M.obox(x, n, g + 0.13, g + 0.2, 0.84, 0.74, ang, 'metal', '#6f7276')
    if closed:
        M.obox(x, n, g + 0.22, g + 1.7, 0.78, 0.68, ang, 'paint', closed)
        for z in (0.62, 1.2):
            M.obox(x, n, g + z, g + z + 0.06, 0.8, 0.7, ang, 'paint', '#c9ccd0')
    else:
        for z in (0.5, 0.9, 1.3, 1.7):
            for b in (-0.35, 0.35):
                M.tube([o + u * -0.4 + v * b + (0, 0, z), o + u * 0.4 + v * b + (0, 0, z)], 0.01, 'metal', GALV, 3)
    c_box(x, n, 0.86, 0.76, ang, g - 0.3, g + 1.75)


def pallet_sacks(M, x, n, ang, rng, cols=('#dfe4ea', '#c7d3e0'), layers=4):
    g = gh(x, n)
    for z in (0.0, 0.1):
        M.obox(x, n, g + z, g + z + 0.045, 1.2, 0.8, ang, 'wood_planks', '#a98a5e')
    for k in range(layers):
        for i in (-0.3, 0.3):
            u = (math.cos(ang), math.sin(ang))
            M.obox(x + u[0] * i + rng.uniform(-.02, .02), n + u[1] * i + rng.uniform(-.02, .02), g + 0.145 + k * 0.17, g + 0.3 + k * 0.17,
                   0.56, 0.76, ang + rng.uniform(-.04, .04), 'paint', cols[(k + (i > 0)) % 2])
            M.obox(x + u[0] * i, n + u[1] * i, g + 0.2 + k * 0.17, g + 0.25 + k * 0.17, 0.3, 0.775, ang, 'paint', '#2f6fb0')
    c_box(x, n, 1.25, 0.85, ang, g - 0.3, g + 0.2 + layers * 0.17)


def bin_post(M, x, n, col='#c65a1e'):
    g = gh(x, n)
    M.cyl((x, n, g), (x, n, g + 0.3), 0.03, 'metal', DARK, 6)
    M.cyl((x, n, g + 0.3), (x, n, g + 0.95), 0.2, 'paint', col, 10, r2=0.23)
    M.cyl((x, n, g + 0.95), (x, n, g + 1.0), 0.25, 'metal', DARK, 10)
    c_cyl(x, n, 0.24, g - 0.3, g + 1.0)


def hoop_stand(M, x, n, ang, count=4):
    """bicycle hoops"""
    d = np.array([math.cos(ang), math.sin(ang), 0])
    v = np.array([-d[1], d[0], 0])
    for i in range(count):
        c = np.array([x, n, 0]) + d * (i * 0.55)
        g = gh(c[0], c[1])
        M.tube([c - v * 0.35 + (0, 0, g), c - v * 0.35 + (0, 0, g + 0.55), c - v * 0.2 + (0, 0, g + 0.68), c + v * 0.2 + (0, 0, g + 0.68),
                c + v * 0.35 + (0, 0, g + 0.55), c + v * 0.35 + (0, 0, g)], 0.022, 'metal', GALV, 6)
    a, b = (x, n), (x + d[0] * 0.55 * (count - 1), n + d[1] * 0.55 * (count - 1))
    c_seg(a, b, 0.35, gh(*a) - 0.3, gh(*a) + 0.7)


def sign_post(M, x, n, ang, plates, h=2.9):
    """pole with flat plates [(z0, z1, width, colour, text, text colour)] facing direction ang"""
    g = gh(x, n)
    M.cyl((x, n, g - 0.2), (x, n, g + h), 0.035, 'metal', GALV, 8)
    f = (math.cos(ang), math.sin(ang))
    for z0, z1, w, col, txt, tc in plates:
        a = (x - (-f[1]) * w / 2 + f[0] * 0.05, n - f[0] * w / 2 + f[1] * 0.05)
        b = (x + (-f[1]) * w / 2 + f[0] * 0.05, n + f[0] * w / 2 + f[1] * 0.05)
        W = Wall(a, b, g)
        W.extrude(M, rect(0, W.L, z0, z1), -0.02, 0.0, 'paint', col, back=True)
        if txt:
            W.text(M, txt, 0.04, W.L - 0.04, z0 + 0.03, z1 - 0.03, 0.006, 0, tc)
    c_cyl(x, n, 0.08, g - 0.3, g + h)


def gable_roof(M, ring, floor, eave, ridge, over_e, over_g, mat, col, fascia, under='#d9d4c8'):
    """ring = (A, B, C, D): the two gables are A-B and C-D, the long walls B-C and D-A.
    returns a function h(t, s): roof surface height, t = 0 at side BC ... 1 at side DA, s along from AB to CD"""
    A, B, C, D = (np.array([p[0], p[1], 0.0]) for p in ring)
    for long0, long1, far0, far1 in ((B, C, A, D), (D, A, C, B)):
        e = long1 - long0
        L = np.linalg.norm(e)
        t = e / L
        inward = ((far0 + far1) / 2 - (long0 + long1) / 2)
        half = np.linalg.norm(inward) / 2
        inward = inward / (2 * half)
        slope = (ridge - eave) / half
        lo = long0 - inward * over_e - t * over_g
        up = long0 + inward * half - t * over_g
        ll = t * (L + 2 * over_g)
        zl, zu = floor + eave - slope * over_e, floor + ridge
        a, b = lo + (0, 0, zl), lo + ll + (0, 0, zl)
        c, d = up + ll + (0, 0, zu), up + (0, 0, zu)
        sl = math.hypot(half + over_e, zu - zl)
        M.quad(a, b, c, d, mat, col, [(0, 0), (L + 2 * over_g, 0), (L + 2 * over_g, sl), (0, sl)])
        dz = np.array([0, 0, -0.09])
        M.quad(d + dz, c + dz, b + dz, a + dz, 'paint', under)
        M.quad(a + dz, b + dz, b, a, 'metal', fascia)                                   # eave fascia
        for p0, p1 in ((b, c), (d, a)):                                                  # verge boards
            M.quad(p0 + dz * 1.6, p1 + dz * 1.6, p1 + (0, 0, 0.03), p0 + (0, 0, 0.03), 'metal', fascia)
            M.quad(p0 + (0, 0, 0.03), p1 + (0, 0, 0.03), p1 + dz * 1.6, p0 + dz * 1.6, 'metal', fascia)
        out = -inward
        M.tube([a + out * 0.05 + (0, 0, -0.06), b + out * 0.05 + (0, 0, -0.06)], 0.065, 'metal', fascia, 6)   # gutter
    half = np.linalg.norm((A + D) / 2 - (B + C) / 2) / 2
    r0, r1 = (A + B) / 2, (C + D) / 2
    t = (r1 - r0) / np.linalg.norm(r1 - r0)
    M.tube([r0 - t * over_g + (0, 0, floor + ridge + 0.02), r1 + t * over_g + (0, 0, floor + ridge + 0.02)], 0.09, 'metal', fascia, 6)


def roof_point(ring, floor, eave, ridge, side, s, v):
    """point on a roof slope: side 'BC' or 'DA', s metres along the wall from its first corner, v metres inwards"""
    A, B, C, D = (np.array([p[0], p[1], 0.0]) for p in ring)
    l0, l1, f0, f1 = (B, C, A, D) if side == 'BC' else (D, A, C, B)
    t = (l1 - l0) / np.linalg.norm(l1 - l0)
    inward = (f0 + f1) / 2 - (l0 + l1) / 2
    half = np.linalg.norm(inward) / 2
    inward /= 2 * half
    return l0 + t * s + inward * v + (0, 0, floor + eave + (ridge - eave) * v / half)


def pv(M, ring, floor, eave, ridge, side, s0, s1, v0, v1, over=0.0):
    w, hgt = 1.05, (v1 - v0)
    s = s0
    while s + w <= s1 + 0.01:
        q = [roof_point(ring, floor, eave, ridge, side, a, b) + (0, 0, 0.09) for a, b in ((s + 0.02, v0), (s + w - 0.02, v0), (s + w - 0.02, v1), (s + 0.02, v1))]
        M.quad(*q, 'metal', '#171d2c')
        M.tube([q[0], q[1], q[2], q[3], q[0]], 0.014, 'metal', '#9aa0a8', 3)
        M.tube([(q[0] + q[3]) / 2, (q[1] + q[2]) / 2], 0.008, 'metal', '#6b7280', 3)
        s += w


def ground_line(M, pts, w, col, lift=0.058, mat='roadpaint'):
    """painted (or darker paving) line draped on the ground"""
    for a, b in zip(pts, pts[1:]):
        a, b = np.array(a, float), np.array(b, float)
        L = np.linalg.norm(b - a)
        if L < 0.02:
            continue
        t = (b - a) / L
        p = np.array([-t[1], t[0]]) * w / 2
        k = max(1, int(math.ceil(L / 0.7)))
        for i in range(k):
            q = [a + (b - a) * i / k - p, a + (b - a) * (i + 1) / k - p, a + (b - a) * (i + 1) / k + p, a + (b - a) * i / k + p]
            M.quad(*[(x, n, surf(x, n) + lift) for x, n in q], mat, col)


def ground_fill(M, poly, col, lift=0.05, mat='paint', cell=0.7):
    g = Polygon(poly)
    x0, n0, x1, n1 = g.bounds
    for i in range(math.floor(x0 / cell), math.ceil(x1 / cell)):
        for j in range(math.floor(n0 / cell), math.ceil(n1 / cell)):
            for t in K.tris(g.intersection(sbox(i * cell, j * cell, (i + 1) * cell, (j + 1) * cell))):
                M.tri([(x, n, surf(x, n) + lift) for x, n in t], mat, col)


def kerb(M, pts, col='#a9a69e', h=0.08, w=0.14, seg=1.0):
    """visual kerb only (no collider: cars drive over it without a bump)"""
    for a, b in zip(pts, pts[1:]):
        a, b = np.array(a, float), np.array(b, float)
        L = np.linalg.norm(b - a)
        t = (b - a) / L
        p = np.array([-t[1], t[0]]) * w / 2
        k = max(1, int(math.ceil(L / seg)))
        for i in range(k):
            s, e = a + (b - a) * i / k, a + (b - a) * (i + 0.985) / k
            gs, ge = surf(*s), surf(*e)
            o = np.array([s[0] - p[0], s[1] - p[1], gs - 0.05])
            M.box(o, (e[0] - s[0], e[1] - s[1], ge - gs), (2 * p[0], 2 * p[1], 0), (0, 0, h + 0.05), 'concrete', col, skip=('bottom',))


def wheelchair(M, x, n, ang, s=1.0, lift=0.066, col='#e9ebee'):
    """pictogram painted on the ground; ang = direction of the figure's up"""
    u = np.array([math.cos(ang), math.sin(ang)])
    r = np.array([u[1], -u[0]])
    P2 = lambda a, b: tuple(np.array([x, n]) + r * a * s + u * b * s)
    ground_line(M, [P2(-0.05, 0.55), P2(-0.05, 0.0), P2(0.35, 0.0), P2(0.52, -0.45), P2(0.68, -0.45)], 0.13 * s, col, lift)
    ground_line(M, [P2(-0.05, 0.3), P2(0.3, 0.3)], 0.11 * s, col, lift)
    ground_line(M, [P2(0.3 + 0.38 * math.cos(a), -0.2 + 0.38 * math.sin(a)) if False else P2(-0.05 + 0.42 * math.cos(a), -0.2 + 0.42 * math.sin(a))
                    for a in np.linspace(math.radians(110), math.radians(345), 14)], 0.11 * s, col, lift + 0.001)
    ground_fill(M, [P2(-0.05 + 0.13 * math.cos(a), 0.75 + 0.13 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 10)[:-1]], col, lift, cell=2.0)


# --------------------------------------------------------------------------- D I N O
D_A, D_B, D_C, D_D = (398.0, 415.0), (390.1, 405.5), (424.8, 376.9), (432.6, 386.4)     # OSM way 437294654
D_FLOOR, D_EAVE, D_RIDGE = 8.42, 3.52, 6.28
D_CREAM, D_BRICK, D_ROOF, D_FASCIA, D_RED, D_GREEN = '#f6efd9', '#8a4438', '#584440', '#3b2b27', '#d8262b', '#1f9a4a'


def dino_letters(M, W, u0, u1, z0, z1, d, depth):
    """the word "dino" as heavy rounded lowercase drawn here (ascender on d, round green dot on the i)"""
    H = z1 - z0
    x = H * 0.70                                            # x-height
    st = x * 0.33                                           # stroke
    def bowl(cx):
        return ellipse(cx, z0 + x / 2, x * 0.52, x / 2).difference(ellipse(cx, z0 + x / 2, x * 0.52 - st, x / 2 - st * 0.92))
    dg = shapely.union_all([bowl(x * 0.52), rounded(x * 1.04 - st, x * 1.04, z0, z0 + H * 0.985, st * 0.16)])
    iu = x * 1.04 + x * 0.13
    ig = rounded(iu, iu + st, z0, z0 + x, st * 0.16)
    dot = ellipse(iu + st / 2, z0 + x + st * 0.78, st * 0.60, st * 0.60)
    nu = iu + st + x * 0.13
    w = x * 0.95
    cz = z0 + x - w / 2
    arch = ellipse(nu + w / 2, cz, w / 2, w / 2).intersection(rect(nu, nu + w, cz, z0 + x)).difference(
        ellipse(nu + w / 2, cz, w / 2 - st, w / 2 - st))
    ng = shapely.union_all([rounded(nu, nu + st, z0, z0 + x, st * 0.16), arch, rounded(nu + w - st, nu + w, z0, cz + 0.01, st * 0.16)])
    og = bowl(nu + w + x * 0.11 + x * 0.52)
    total = nu + w + x * 0.11 + x * 1.04
    k = (u1 - u0) / total
    for g, col in ((dg, D_RED), (ig, D_RED), (ng, D_RED), (og, D_RED), (dot, D_GREEN)):
        g = shapely.affinity.affine_transform(g, [k, 0, 0, 1, u0, 0])
        if g.area > 0:
            W.extrude(M, g, d, d + depth, 'paint', col, back=True, side_col=K.shade(paint(col), 0.75))


def dino_building(M, rng):
    F = D_FLOOR
    ne, sg, sw, ng = Wall(D_D, D_A, F), Wall(D_C, D_D, F), Wall(D_B, D_C, F), Wall(D_A, D_B, F)
    low = -0.45
    plinth = 0.36
    gable_line = lambda W: Polygon([(0, plinth), (W.L, plinth), (W.L, D_EAVE), (W.L / 2, D_RIDGE), (0, D_EAVE)])
    wins = [(7.38, 9.95), (11.37, 13.96), (15.35, 18.07), (19.32, 21.85), (23.29, 26.14), (27.2, 29.69), (31.1, 33.74)]
    z0, z1 = 2.0, 2.86
    door_u = (0.47, 5.23)
    # ---- NE long wall (car park side), corner entrance at u = 0
    holes = [(a, b, z0, z1) for a, b in wins]
    front = rect(0, ne.L, plinth, D_EAVE).difference(rect(0, 6.45, plinth, 3.3))
    wall_with_holes(M, ne, front, holes, 'paint', D_CREAM, reveal=0.14)
    for a, b in wins:
        window(M, ne, a, b, z0, z1, d=-0.09, frame='#dfe2e4', panes=3, dark='#aebfc8', light=False)
        ne.rect(M, a + 0.07, b - 0.07, z0 + 0.45, z1 - 0.07, -0.085, 'paint', '#c3d2da')
        ne.box(M, a - 0.05, b + 0.05, z0 - 0.06, z0, -0.02, 0.06, 'metal', '#57433d')
    for (_, a), (b, _) in zip([(0, 6.45)] + wins, wins):     # brick panels between the windows
        ne.box(M, a, b, z0 - 0.06, z1 + 0.02, 0.0, 0.035, 'brick_red', '#ffffff', skip=('back',))
    ne.box(M, 6.45, ne.L, low, plinth, -0.03, 0.035, 'brick_red', '#ffffff')
    # brick portal with the automatic doors
    portal = rect(0, 6.45, 0, 3.3).difference(rect(door_u[0], door_u[1], 0, 2.77))
    ne.extrude(M, portal, 0.0, 0.09, 'brick_red', '#ffffff')
    ne.rect(M, 0, 6.45, 3.3, D_EAVE, 0.0, 'paint', D_FASCIA)
    ne.box(M, 0, 6.45, low, 0.0, -0.03, 0.09, 'concrete', '#8f8b84')
    shopfront(M, ne, door_u[0], door_u[1], 2.77, -0.03, [1.42, 2.36, 3.4, 4.3], (1.45, 3.37), sliding=False,
              posters=((0.62, 1.3, 0.75, 1.7, 0), (3.55, 4.18, 0.8, 1.75, 1), (4.42, 5.1, 0.8, 1.75, 2)))
    for u in (15.0 - 0.29, 30.64):
        downpipe(M, ne, u, D_EAVE, D_FASCIA)
    downpipe(M, ne, ne.L - 0.12, D_EAVE, D_FASCIA)
    # house number plate and the parking sign by the entrance
    ne.box(M, 6.56, 7.0, 2.55, 2.9, 0.0, 0.025, 'paint', '#2255a8')
    ne.text(M, '44', 6.6, 6.96, 2.6, 2.86, 0.03, 0, '#ffffff')
    ne.box(M, 7.55, 8.1, 1.25, 2.05, 0.0, 0.02, 'paint', '#e8e9ea')
    ne.rect(M, 7.6, 8.05, 1.6, 2.0, 0.025, 'paint', '#1d5fb5')
    ne.text(M, 'P', 7.66, 7.99, 1.62, 1.98, 0.03, 0, '#ffffff')
    ne.rect(M, 7.66, 7.99, 1.3, 1.56, 0.025, 'paint', '#1d5fb5')
    wall_lamp(M, ne, 6.9, 3.02)
    wall_lamp(M, ne, 24.7, 3.1)
    ne.box(M, 16.0, 16.5, 0.45, 0.85, 0.0, 0.12, 'metal', '#8a8d8e')
    # ---- SE gable (towards DW756): "dino" and the side of the corner entrance
    sp0, sp1 = 8.89, sg.L
    gwin = (9.34, 12.05)
    wall_with_holes(M, sg, gable_line(sg).difference(rect(sp0, sp1, 0, 3.0)), [], 'paint', D_CREAM)
    sg.box(M, 0, sp0, low, plinth, -0.03, 0.035, 'brick_red', '#ffffff')
    sg.extrude(M, rect(sp0, sp1, 0, 3.0).difference(rect(gwin[0], gwin[1], 0, 2.72)), 0.0, 0.09, 'brick_red', '#ffffff')
    sg.box(M, sp0, sp1, low, 0.0, -0.03, 0.09, 'concrete', '#8f8b84')
    shopfront(M, sg, gwin[0], gwin[1], 2.72, -0.03, [10.25, 11.15], (10.28, 11.95), posters=((9.45, 10.1, 0.8, 1.7, 3),))
    dino_letters(M, sg, 3.52, 8.43, 3.36, 4.92, 0.04, 0.1)
    sg.box(M, 5.62, 5.98, 5.62, 5.92, 0.0, 0.12, 'paint', '#d9d7d0')                    # alarm siren
    sg.box(M, 5.7, 5.9, 5.66, 5.76, 0.12, 0.14, 'paint', D_RED)
    wall_lamp(M, sg, 9.9, 3.12)
    # ---- NW gable (delivery side): small window, double service door, lamp, aerial
    wall_with_holes(M, ng, gable_line(ng), [(3.65, 4.58, 2.06, 2.95), (7.02, 8.63, plinth, 2.12)], 'paint', D_CREAM, reveal=0.12)
    window(M, ng, 3.65, 4.58, 2.06, 2.95, d=-0.09, frame='#7d8185', panes=1, light=False)
    ng.box(M, 0, 7.02, low, plinth, -0.03, 0.035, 'brick_red', '#ffffff')
    ng.box(M, 8.63, ng.L, low, plinth, -0.03, 0.035, 'brick_red', '#ffffff')
    ng.box(M, 6.96, 8.69, -0.02, 2.14, -0.12, -0.07, 'metal', '#6f7b88')
    ng.box(M, 7.815, 7.835, 0.02, 2.1, -0.07, -0.05, 'metal', '#414a55')
    for u in (7.65, 7.95):
        ng.box(M, u, u + 0.04, 0.98, 1.16, -0.07, -0.02, 'metal', DARK)
    ng.box(M, 6.96, 8.69, low, 0.02, -0.03, 0.2, 'concrete', '#8f8b84')
    wall_lamp(M, ng, 7.95, 2.4)
    ng.box(M, 5.95, 6.4, 1.0, 1.55, 0.0, 0.14, 'metal', '#c6c8c4')
    ng.box(M, 4.2, 4.34, 5.5, 5.75, 0.0, 0.1, 'paint', '#e6e4de')
    M.cyl(ng(4.27, 5.7, 0.08), ng(4.27, 6.9, 0.08), 0.018, 'metal', GALV, 6)
    ng.box(M, 4.1, 4.45, 6.75, 6.95, 0.02, 0.14, 'paint', '#d6d4ce')
    downpipe(M, ng, 0.12, D_EAVE, D_FASCIA)
    downpipe(M, ng, ng.L - 0.12, D_EAVE, D_FASCIA)
    # ---- SW long wall (back): plaster, two doors, air-conditioning units near the NW end
    wall_with_holes(M, sw, rect(0, sw.L, plinth, D_EAVE), [], 'paint', D_CREAM)
    sw.box(M, 0, sw.L, low, plinth, -0.03, 0.035, 'brick_red', '#ffffff')
    for u in (13.0, 36.0):
        sw.box(M, u, u + 1.0, 0.0, 2.1, -0.01, 0.03, 'metal', '#7a828c')
        wall_lamp(M, sw, u + 0.5, 2.35)
    for u in (2.0, 3.9, 5.8):
        ac_unit(M, sw, u, 1.7)
    for u in (0.12, 15.0, 30.0, sw.L - 0.12):
        downpipe(M, sw, u, D_EAVE, D_FASCIA)
    sw.box(M, 7.5, 8.3, 0.6, 1.7, 0.0, 0.2, 'metal', '#b9bcb6')
    # ---- roof
    ring = (D_A, D_B, D_C, D_D)
    gable_roof(M, ring, F, D_EAVE, D_RIDGE, 0.5, 0.38, 'roof_tile', D_ROOF, D_FASCIA)
    L = ne.L
    for side in ('DA', 'BC'):                                                    # snow guard along both eaves
        pts0 = [roof_point(ring, F, D_EAVE, D_RIDGE, side, s, 0.12) for s in np.arange(0.2, L - 0.1, 0.62)]
        for p in pts0:
            M.cyl(p, p + (0, 0, 0.3), 0.014, 'metal', D_FASCIA, 4, caps=False)
        for z in (0.17, 0.3):
            M.tube([pts0[0] + (0, 0, z), pts0[-1] + (0, 0, z)], 0.017, 'metal', D_FASCIA, 4)
    for s in (9.0, 15.5, 22.0, 24.2, 33.0, 38.5):                                 # roof vents on the NE slope
        p = roof_point(ring, F, D_EAVE, D_RIDGE, 'DA', s, 3.6 if s % 2 < 1 else 2.6)
        M.cyl(p - (0, 0, 0.05), p + (0, 0, 0.42), 0.09, 'metal', D_FASCIA, 8)
        M.cyl(p + (0, 0, 0.42), p + (0, 0, 0.5), 0.14, 'metal', D_FASCIA, 8)
    for s0, s1 in ((4.5, 12.9), (14.0, 24.6), (27.0, 40.0)):                      # photovoltaics on the SW slope
        pv(M, ring, F, D_EAVE, D_RIDGE, 'BC', s0, s1, 1.0, 2.75)
        pv(M, ring, F, D_EAVE, D_RIDGE, 'BC', s0, s1, 2.85, 4.6)
    # ---- big "dino" standing on the roof above the entrance
    d_set = -0.45
    for u in (0.75, 1.9, 3.1, 4.3, 5.4):
        M.cyl(ne(u, 3.6, d_set - 0.09), ne(u, 4.36, d_set - 0.09), 0.025, 'metal', D_FASCIA, 6)
        M.tube([ne(u, 4.3, d_set - 0.09), ne(u, 4.02, d_set - 0.9)], 0.018, 'metal', D_FASCIA, 4)
    M.tube([ne(0.6, 4.3, d_set - 0.09), ne(5.6, 4.3, d_set - 0.09)], 0.025, 'metal', D_FASCIA, 4)
    dino_letters(M, ne, 0.42, 5.8, 4.24, 6.16, d_set - 0.06, 0.13)
    # the building is hollow: four walls with a gap at the sliding door (inside: game/js/dino_layout.js)
    wall = lambda W, u0, u1, d0, d1, h0=F - 1.0: c_poly([W.xy(u0, d0), W.xy(u1, d0), W.xy(u1, d1), W.xy(u0, d1)], h0, F + D_EAVE + 1.5)
    wall(ne, 0, 1.45, 0.09, -0.25)
    wall(ne, 3.37, ne.L, 0.09, -0.25)
    wall(ne, 1.45, 3.37, 0.09, -0.25, F + 2.55)                                # lintel
    wall(sg, 0, sg.L, 0.09, -0.25)
    wall(sw, 0, sw.L, 0.04, -0.34)
    wall(ng, 0, ng.L, 0.04, -0.29)
    return ne, sg, sw, ng


def ac_unit(M, W, u, z, w=1.0, h=0.75, fans=1, d=0.1, depth=0.35):
    W.box(M, u, u + w, z, z + h, d, d + depth, 'paint', '#d8d9d5')
    for i in range(fans):
        for j in range(1):
            cu, cz = u + w / 2, z + h / 2 + (i - (fans - 1) / 2) * 0.55
            r = min(w * 0.36, h / fans * 0.42)
            W.face(M, ellipse(cu, cz, r, r, 16), d + depth + 0.005, 'paint', '#3a3d40')
            for a in range(4):
                an = a * math.pi / 4
                M.tube([W(cu - r * math.cos(an), cz - r * math.sin(an), d + depth + 0.012), W(cu + r * math.cos(an), cz + r * math.sin(an), d + depth + 0.012)], 0.008, 'metal', GALV, 3)
    for a in (u + 0.1, u + w - 0.14):
        W.box(M, a, a + 0.04, z - 0.06, z, 0.0, d + depth, 'metal', GALV)
        M.tube([W(a, z - 0.04, d + depth - 0.03), W(a, z - 0.6, 0.02)], 0.015, 'metal', GALV, 4)


DINO_PAVE = [(396.0, 428.6), (403.0, 429.8), (403.4, 426.0), (405.2, 424.6), (412.3, 421.2), (424.8, 413.6), (430.2, 410.0), (435.2, 405.4),
             (442.2, 399.8), (439.9, 396.3), (443.0, 391.7), (440.0, 389.4), (435.2, 384.5), (432.6, 386.4), (424.8, 376.9), (423.6, 377.9),
             (390.1, 405.5), (388.2, 403.6), (385.9, 408.2), (392.4, 417.2), (395.6, 418.8), (397.6, 424.0)]


DINO_LAWN = [(436.5, 384.0), (441.0, 389.5), (444.5, 391.5), (441.5, 396.3), (443.8, 400.0), (431.0, 411.0), (413.0, 422.3), (406.5, 426.0),
             (409.0, 431.0), (420.0, 429.0), (434.0, 421.0), (450.0, 409.0), (457.0, 396.0), (454.0, 378.0), (440.0, 372.0), (428.0, 374.0), (434.0, 382.0)]


def dino_site(M, rng):
    ne, sg, sw, ng = dino_building(M, rng)
    ang_n = math.atan2(ne.n[1], ne.n[0])
    # ---- bay markings (thin darker setts, as on the block paving)
    line = '#56524e'
    # row along the NE edge of the car park: perpendicular bays, d = 11.4 .. 16.2 from the wall
    u0, nb, bw = 8.2, 11, 2.5
    edge_d = lambda u: 16.3 - (u - 3) * 0.066
    for i in range(nb + 1):
        u = u0 + i * bw
        ground_line(M, [ne.xy(u, edge_d(u) - 4.8), ne.xy(u, edge_d(u))], 0.1, line)
    ground_line(M, [ne.xy(u0, edge_d(u0) - 4.8), ne.xy(u0 + nb * bw, edge_d(u0 + nb * bw) - 4.8)], 0.1, line)
    # row along the shop wall
    for i in range(12):
        u = 12.8 + i * 2.55
        ground_line(M, [ne.xy(u, 0.75), ne.xy(u, 5.4)], 0.1, line)
    ground_line(M, [ne.xy(12.8, 5.4), ne.xy(12.8 + 11 * 2.55, 5.4)], 0.1, line)
    # disabled bay in front of the trolleys: blue with a white frame and pictogram
    quad = [ne.xy(8.6, 1.7), ne.xy(12.25, 1.7), ne.xy(12.25, 6.3), ne.xy(8.6, 6.3)]
    ground_fill(M, quad, '#1f5f9e', lift=0.056)
    ground_line(M, quad + quad[:1], 0.12, '#e6e8ea', lift=0.062)
    wheelchair(M, *ne.xy(10.45, 4.0), math.atan2(-ne.n[1], -ne.n[0]), 1.3)
    # ---- kerbs
    kerb(M, [(403.0, 429.8), (403.4, 426.0), (405.2, 424.6), (412.3, 421.2), (424.8, 413.6), (430.2, 410.0), (435.2, 405.4), (442.2, 399.8)])
    kerb(M, [(442.2, 399.8), (439.9, 396.3), (443.0, 391.7), (440.0, 389.4), (435.2, 384.5)])
    kerb(M, [(392.4, 417.2), (395.6, 418.8), (397.6, 424.0), (396.0, 428.6)])
    kerb(M, [(423.6, 377.9), (390.1, 405.5)])
    # ---- trolleys chained along the wall right of the entrance, goods, bins
    trolley_row(M, *ne.xy(10.9, 0.62), math.atan2(ne.t[1], ne.t[0]), 9)
    trolley_row(M, *ne.xy(10.2, 1.3), math.atan2(ne.t[1], ne.t[0]), 4)
    M.tube([ne(7.9, 0.0, 1.62), ne(7.9, 0.95, 1.62), ne(12.0, 0.95, 1.62), ne(12.0, 0.0, 1.62)], 0.022, 'metal', GALV, 6)
    pallet_sacks(M, *ne.xy(7.25, 1.05), ne.ang, rng)
    pallet_sacks(M, *ne.xy(5.9, 0.6), ne.ang, rng, ('#e6e8e2', '#d7dbd2'), 3)
    bin_post(M, *ne.xy(5.55, 1.2))
    for i, u in enumerate((13.5, 14.6)):
        roll_cage(M, *ne.xy(u, 0.55), ne.ang, None)
    ne.box(M, 19.4, 20.5, 0.0, 0.55, 0.15, 0.6, 'paint', '#6f7376')                 # low bench/box by the wall
    c_box(*ne.xy(19.95, 0.38), 1.15, 0.5, ne.ang, D_FLOOR - 0.5, D_FLOOR + 0.55)
    # bicycle hoops in front of the SE gable, next to the entrance
    hoop_stand(M, *sg.xy(5.6, 1.1), sg.ang, 5)
    # ---- delivery side: roll cages, waste bins, containers, the corrugated enclosure
    for u, col in ((5.4, '#22439c'), (6.45, None), (9.2, '#22439c')):
        roll_cage(M, *ng.xy(u, 1.35), ng.ang, col)
    for i, (u, col) in enumerate(((9.95, '#7a1d1a'), (10.0, '#2c2e2f'))):
        g = gh(*ng.xy(u, 0.55))
        for k in range(3 if i == 0 else 1):
            ng.box(M, u + i * 0.6, u + i * 0.6 + 0.55, 0.05 + k * 0.27, 0.3 + k * 0.27, 0.3, 0.75, 'paint', col)
    for u, d, col in ((10.6, 2.0, '#2f3133'), (11.35, 2.05, '#1d4f9a'), (8.2, 3.0, '#6d4327'), (9.0, 3.05, '#e0b81e'), (9.8, 3.1, '#2e7d43')):
        wheelie(M, *ng.xy(u if u < 10 else u + 0.2, d), ng.ang, col)
    for u, d in ((11.8, 3.4), (13.4, 3.2)):
        wheelie(M, *ng.xy(u, d), ng.ang, '#3c4144', big=True)
    enc = [ng.xy(12.45, 0.0), ng.xy(12.45, 1.7), ng.xy(15.1, 1.7), ng.xy(15.1, -4.5), ng.xy(12.45, -4.5)]
    for a, b in zip(enc[:-1], enc[1:]):
        W = Wall(a, b, gh(*a))
        k = max(1, int(W.L / 0.18))
        W.box(M, 0, W.L, 0.1, 2.15, -0.03, 0.0, 'metal', '#77797a')
        for i in range(k):
            W.box(M, i * W.L / k, (i + 0.45) * W.L / k, 0.1, 2.15, 0.0, 0.035, 'metal', '#86888a', skip=('back', 'bottom'))
        W.box(M, 0, W.L, 2.15, 2.22, -0.05, 0.06, 'metal', '#55575a')
        c_seg(a, b, 0.05, gh(*a) - 0.3, gh(*a) + 2.2)
    # parcel locker (OSM node 13136115232) against the delivery gable
    locker(M, ng, 0.35, 2.65, 'PACZKOMAT', '#3a3d40', '#f2c400')
    # ---- white screen (cold-room enclosure) at the NE corner of the north entrance
    a, b = (405.4, 424.9), (411.6, 421.9)
    W = Wall(a, b, gh(*a))
    for i in range(6):
        W.box(M, i * W.L / 6 + 0.02, (i + 1) * W.L / 6 - 0.02, 0.22, 2.25, -1.0, -0.0, 'paint', '#e9eae6')
    for i in range(7):
        u = min(W.L - 0.08, i * W.L / 6)
        M.cyl(W(u, -0.2, 0.05), W(u, 0.5, 0.05), 0.035, 'metal', GALV, 6)
        M.cyl(W(u, 2.25, -0.5), W(u, 2.55, -0.5), 0.025, 'metal', DARK, 5)
    for d in (-0.95, -0.05):
        M.tube([W(0, 2.52, d), W(W.L, 2.52, d)], 0.035, 'metal', '#55585a', 6)
    for i in range(12):
        W.box(M, i * W.L / 12, i * W.L / 12 + 0.05, 2.53, 2.57, -1.05, 0.05, 'metal', '#55585a')
    c_poly([W.xy(0, 0), W.xy(W.L, 0), W.xy(W.L, -1.0), W.xy(0, -1.0)], gh(*a) - 0.5, gh(*a) + 2.5)
    # ---- billboard on the lawn (own artwork), lamps, road signs
    a, b = (442.0, 405.5), (445.5, 405.4)
    g = gh(443.7, 405.4)
    W = Wall((441.45, 405.5), (446.05, 405.4), g)
    for u in (0.75, 3.85):
        M.cyl(W(u, -0.2, -0.12), W(u, 1.75, -0.12), 0.06, 'metal', GALV, 8)
        for dd in (-0.85, 0.65):
            M.tube([W(u, 0.0, dd), W(u, 1.5, -0.12)], 0.03, 'metal', GALV, 5)
        c_cyl(*W.xy(u, -0.12), 0.12, g - 0.5, g + 1.8)
    W.extrude(M, rect(0, W.L, 1.7, 4.12), -0.12, -0.04, 'metal', '#8b8e91', back=True)
    W.rect(M, 0.08, W.L - 0.08, 1.78, 4.04, -0.035, 'paint', '#e9ecdd')
    W.rect(M, 0.08, W.L * 0.62, 1.78, 4.04, -0.032, 'paint', '#3d8a3f')
    for du, dz, r, c in ((0.9, 2.5, 0.45, '#b9d24a'), (1.55, 2.75, 0.4, '#cdde62'), (1.3, 2.2, 0.36, '#a5c23c'), (3.5, 2.75, 0.62, '#c6524c')):
        W.face(M, ellipse(du, dz, r, r * 0.85, 18), -0.028 + du * 0.0005, 'paint', c)
    W.text(M, 'ŚWIEŻE CO DZIEŃ', 0.3, 2.7, 3.35, 3.9, -0.024, 0, '#ffffff')
    W.text(M, 'ZAPRASZAMY', 2.9, 4.4, 1.9, 2.3, -0.024, 0, '#c4232b')
    W.text(M, 'WARZYWA\nI OWOCE', 2.9, 4.4, 3.3, 3.95, -0.022, 0, '#2c6b31')
    W2 = Wall(W.xy(W.L, -0.125), W.xy(0, -0.125), g)
    W2.rect(M, 0.0, W.L, 1.7, 4.12, 0.001, 'paint', '#4a4e50')
    for i in range(5):
        sapling(M, 445.6 - i * 3.1, 410.2 + i * 2.55, rng)
    # red hydrant on the lawn
    g = gh(450.4, 400.5)
    M.cyl((450.4, 400.5, g - 0.1), (450.4, 400.5, g + 0.75), 0.09, 'paint', '#b3201c', 8)
    M.cyl((450.4, 400.5, g + 0.75), (450.4, 400.5, g + 0.87), 0.12, 'paint', '#b3201c', 8, r2=0.05)
    M.cyl((450.22, 400.5, g + 0.52), (450.58, 400.5, g + 0.52), 0.055, 'paint', '#b3201c', 6)
    c_cyl(450.4, 400.5, 0.13, g - 0.3, g + 0.9)
    lattice_pole(M, 437.5, 382.7, 9.2)                        # concrete pole by the gable, its wires across the road
    top = np.array([437.5, 382.7, gh(437.5, 382.7) + 9.0])
    for q in ((459.14, 390.56, 8.6), (466.27, 366.45, 8.5), (412.0, 368.0, 7.6)):
        end = np.array([q[0], q[1], gh(q[0], q[1]) + q[2]])
        for dz in (0.0, -0.22):
            mid = (top + end) / 2 + (0, 0, dz - 0.3)
            M.tube([top + (0, 0, dz), mid, end + (0, 0, dz)], 0.009, 'paint', '#1d1d1f', 3)
    street_lamp(M, 438.7, 396.6, 7.0, math.radians(150))
    street_lamp(M, 413.6, 422.3, 7.0, math.radians(235))
    sign_post(M, 395.6, 425.6, math.radians(130), [(2.2, 2.55, 0.9, '#e9eaec', 'Strefa ruchu', '#1a1a1a'), (2.57, 2.87, 0.9, '#f3f4f5', None, None)], 2.95)
    sign_post(M, 404.2, 428.8, math.radians(130), [(2.0, 2.75, 0.75, '#1d5fb5', 'P', '#ffffff')], 2.8)
    # electrical cabinet by the entrance
    g = gh(391.6, 421.0)
    M.obox(391.6, 421.0, g, g + 1.25, 0.75, 0.35, math.radians(32), 'paint', '#cfd0ca')
    c_box(391.6, 421.0, 0.75, 0.35, math.radians(32), g - 0.3, g + 1.3)


def locker(M, W, u0, u1, text, body, accent, d=0.08):
    """a parcel locker standing against a wall"""
    W.box(M, u0, u1, -0.1, 2.05, d, d + 0.55, 'paint', body)
    W.box(M, u0 - 0.08, u1 + 0.08, 2.05, 2.18, d - 0.02, d + 0.75, 'metal', '#55585c')
    W.box(M, u0, u1, 1.82, 2.05, d + 0.55, d + 0.575, 'paint', accent)
    W.text(M, text, u0 + 0.1, u1 - 0.1, 1.84, 2.03, d + 0.58, 0, '#1b1b1d')
    cols = max(1, int((u1 - u0) / 0.42))
    w = (u1 - u0) / cols
    for i in range(cols):
        for j, (z0, z1) in enumerate(((0.12, 0.52), (0.54, 0.82), (0.84, 1.12), (1.14, 1.42), (1.44, 1.78))):
            if i == cols // 2 and j in (2, 3):
                W.box(M, u0 + i * w + 0.03, u0 + (i + 1) * w - 0.03, z0 + 0.04, z1 - 0.04, d + 0.55, d + 0.57, 'paint', '#1d2733')
                continue
            W.box(M, u0 + i * w + 0.008, u0 + (i + 1) * w - 0.008, z0, z1, d + 0.55, d + 0.565, 'paint', K.shade(paint(body), 1.25))
            W.box(M, u0 + (i + 1) * w - 0.07, u0 + (i + 1) * w - 0.05, (z0 + z1) / 2 - 0.04, (z0 + z1) / 2 + 0.04, d + 0.565, d + 0.58, 'metal', GALV)
    c_poly([W.xy(u0, d), W.xy(u1, d), W.xy(u1, d + 0.6), W.xy(u0, d + 0.6)], W.floor - 0.5, W.floor + 2.2)


# --------------------------------------------------------------------------- B I E D R O N K A
B_N, B_W, B_S, B_E = (621.9, 886.4), (609.8, 869.7), (647.0, 841.9), (659.5, 859.1)       # OSM way 1428970080
B_FLOOR, B_EAVE, B_RIDGE = 17.22, 3.95, 10.0
B_WHITE, B_GRAPH, B_ROOF, B_TRIM, B_YELLOW_V, B_RED = '#f2f3f5', '#2f3339', '#69707a', '#e7e8ea', K.lin('#ffc400'), '#cc1f26'


def biedronka_sign(M, W, u0, u1, z0, z1, d):
    """yellow rounded board with a red rim, our own plain seven-spot beetle and the shop's name and slogan"""
    h = z1 - z0
    board = rounded(u0 + h * 0.45, u1, z0 + h * 0.14, z1 - h * 0.14, h * 0.2)
    W.extrude(M, board, d, d + 0.07, 'paint', B_RED)
    W.face(M, board.buffer(-h * 0.06), d + 0.075, 'paint', B_YELLOW_V)
    W.text(M, 'Biedronka', u0 + h * 0.98, u1 - h * 0.05, z0 + h * 0.36, z1 - h * 0.1, d + 0.08, 0.025, B_RED)
    W.text(M, 'Codziennie niskie ceny', u0 + h * 1.02, u1 - h * 0.08, z0 + h * 0.17, z0 + h * 0.38, d + 0.083, 0, '#1c1c1c')
    cu, cz, r = u0 + h * 0.46, z0 + h * 0.45, h * 0.54
    black = '#141416'
    W.extrude(M, ellipse(cu, cz, r * 0.98, r), d, d + 0.12, 'paint', B_RED)
    W.face(M, rect(cu - r * 0.035, cu + r * 0.035, cz - r * 0.99, cz + r * 0.6), d + 0.123, 'paint', black)
    for du, dz in ((-0.5, 0.3), (0.55, 0.12), (-0.55, -0.24), (0.55, -0.34), (-0.24, -0.64), (0.24, -0.66)):
        W.face(M, ellipse(cu + du * r, cz + dz * r, r * 0.16, r * 0.16, 12), d + 0.124, 'paint', black)
    hu, hz, hr = cu + r * 0.34, cz + r * 0.93, r * 0.66
    W.extrude(M, ellipse(hu, hz, hr * 1.1, hr * 1.08), d, d + 0.13, 'paint', black)
    W.face(M, ellipse(hu, hz, hr * 0.97, hr * 0.95), d + 0.133, 'paint', K.lin('#ffffff'))
    for du in (-0.34, 0.34):
        W.face(M, ellipse(hu + du * hr, hz + hr * 0.2, hr * 0.22, hr * 0.32, 12), d + 0.136, 'paint', black)
        W.face(M, ellipse(hu + du * hr + hr * 0.07, hz + hr * 0.32, hr * 0.07, hr * 0.09, 8), d + 0.139, 'paint', K.lin('#ffffff'))
    smile = ellipse(hu, hz - hr * 0.1, hr * 0.56, hr * 0.5).difference(ellipse(hu, hz + hr * 0.12, hr * 0.66, hr * 0.5))
    W.face(M, smile, d + 0.136, 'paint', black)


def biedronka_building(M, rng):
    F = B_FLOOR
    se, ne, ng, sw = Wall(B_S, B_E, F), Wall(B_E, B_N, F), Wall(B_N, B_W, F), Wall(B_W, B_S, F)
    L = se.L
    low, plinth = -0.75, 0.28
    rise = B_RIDGE - B_EAVE
    roof_z = lambda u: B_EAVE + rise * (1 - abs(u - L / 2) / (L / 2))
    under = lambda u0, u1, z0: Polygon([(u0, z0), (u1, z0), (u1, roof_z(u1) - 0.05)] + ([(L / 2, B_RIDGE - 0.05)] if u0 < L / 2 < u1 else [])
                                       + [(u0, roof_z(u0) - 0.05)])
    # ---- SE front gable: white left part with the sign, graphite boarded right part with the glazed entrance
    du0, du1 = 13.36, 20.2
    gz1 = 3.45
    door = (16.45, 19.6)
    se.face(M, under(0, du0, plinth), 0.0, 'paint', B_WHITE)
    se.face(M, under(du1, L, plinth), 0.0, 'paint', B_WHITE)
    dark = under(du0, du1, gz1)
    se.face(M, dark, 0.0, 'paint', B_GRAPH)
    u = du0 + 0.06
    while u < du1 - 0.1:                                                    # vertical boarding
        top = roof_z(u + 0.05) - 0.75
        if top > gz1 + 0.1:
            se.box(M, u, u + 0.085, gz1, top, 0.0, 0.035, 'metal', '#383d44', skip=('back',))
        u += 0.21
    for u0_, u1_ in ((0, du0), (du1, L)):
        se.box(M, u0_, u1_, low, plinth, -0.03, 0.03, 'concrete', '#5a5c60')
    for k in np.arange(2.4, 13.0, 2.2):                                     # joints between the sandwich panels
        se.rect(M, k, k + 0.012, plinth, roof_z(k) - 0.75, 0.003, 'paint', '#b9bbbe')
    se.box(M, du0, du1, low, 0.02, -0.04, 0.0, 'concrete', '#6c6e70')
    interior(M, se, du0 + 0.02, du1 - 0.02, 6.0, 3.4, rng, checkout=(14.0, 15.9))
    # glazing: graphite aluminium, the yellow entrance frame and sliding doors inside it
    shopfront(M, se, du0, du1, gz1, -0.05, [14.3, 15.25, 16.2, 19.9], (17.05, 19.0), frame='#2b2e33',
              posters=((14.4, 15.15, 0.55, 1.75, 2), (15.35, 16.1, 0.55, 1.75, 0), (19.15, 19.75, 0.7, 1.8, 1)))
    se.extrude(M, rect(16.21, 19.85, 0, 2.82).difference(rect(16.45, 19.61, 0, 2.6)), -0.05, 0.2, 'paint', B_YELLOW_V)
    se.text(M, 'NISKIE CENY CODZIENNIE', 16.6, 19.45, 2.62, 2.8, 0.205, 0, '#8d1218')
    # white projecting frame around the gable (roof edge and pilasters)
    sm = L / 2
    outer = [(0.0, low), (0.0, B_EAVE + 0.06), (sm, B_RIDGE + 0.2), (L, B_EAVE + 0.06), (L, low)]
    inner = [(1.09, low), (1.09, B_EAVE - 0.08), (sm, B_RIDGE - 0.52), (L - 0.66, B_EAVE - 0.2), (L - 0.66, low)]
    frame = Polygon(outer + inner[::-1])
    se.extrude(M, frame, 0.0, 0.75, 'paint', B_TRIM)
    biedronka_sign(M, se, 7.75, 12.62, 5.36, 7.25, 0.02)
    # two framed boards on the white part (own artwork), siren, camera, lamps in the soffit
    for i, (a, b) in enumerate(((6.8, 7.9), (7.98, 9.08))):
        se.box(M, a, b, 1.33, 2.3, 0.0, 0.05, 'metal', '#232528')
        poster(M, se, a + 0.05, b - 0.05, 1.38, 2.25, 0.056, i + 1, ('#c6402e', '#d98a1d')[i])
    se.box(M, 12.6, 12.88, 3.75, 4.05, 0.0, 0.09, 'paint', '#dadbd6')
    for u in (2.6, 12.9):
        se.box(M, u, u + 0.2, 3.3, 3.42, 0.0, 0.22, 'metal', '#2b2e33')
    for u in (14.6, 16.5, 18.6):
        se.box(M, u, u + 0.3, gz1 + 0.02, gz1 + 0.1, 0.0, 0.25, 'metal', '#222428')
        se.box(M, u + 0.04, u + 0.26, gz1 + 0.01, gz1 + 0.02, 0.04, 0.22, 'emissive', '#8a8474')
    # ---- long walls and rear gable: white sandwich panels on a grey plinth
    for W in (ne, sw, ng):
        top = B_EAVE
        if W is ng:
            W.face(M, under(0, W.L, plinth), 0.0, 'paint', B_WHITE)
        else:
            W.rect(M, 0, W.L, plinth, top, 0.0, 'paint', B_WHITE)
        W.box(M, 0, W.L, low, plinth, -0.03, 0.03, 'concrete', '#5a5c60')
        u = 4.6
        while u < W.L - 1:
            W.rect(M, u, u + 0.014, plinth, min(top, roof_z(u) - 0.1 if W is ng else top), 0.003, 'paint', '#b9bbbe')
            u += 4.6
    # NE: poster cases near the entrance, air-conditioning condensers on brackets, service door, downpipes
    for i, a in enumerate((2.0, 7.4)):
        ne.box(M, a, a + 2.1, 0.65, 3.05, 0.0, 0.07, 'metal', '#26282b')
        poster(M, ne, a + 0.08, a + 2.02, 0.72, 2.98, 0.076, i * 2 + 1)
    for u in (19.0, 21.4):
        ac_unit(M, ne, u, 2.3, 1.2, 1.55, fans=2, d=0.35, depth=0.55)
    ne.box(M, 24.0, 24.9, 2.2, 3.1, 0.0, 0.25, 'paint', '#d8d9d5')
    for u, w in ((33.0, 1.1), (41.0, 1.5)):
        ne.box(M, u, u + w, 0.02, 2.2, -0.01, 0.035, 'metal', '#5d636b')
        ne.box(M, u + w - 0.18, u + w - 0.12, 1.0, 1.15, 0.035, 0.08, 'metal', GALV)
        wall_lamp(M, ne, u + w / 2, 2.45)
    for u in (0.9, 13.0, 29.0, ne.L - 0.25):
        downpipe(M, ne, u, B_EAVE, '#c9cbce')
    for u in (6.0, 18.5, 31.0, 44.0):
        downpipe(M, sw, u, B_EAVE, '#c9cbce')
    sw.box(M, 27.0, 28.1, 0.02, 2.15, -0.01, 0.035, 'metal', '#8b9097')
    sw.box(M, 30.0, 30.6, 0.9, 1.7, 0.0, 0.18, 'metal', '#c3c5c2')
    for u in (0.3, ng.L - 0.3):
        downpipe(M, ng, u, B_EAVE, '#c9cbce')
    ng.box(M, 9.0, 10.2, 0.02, 2.2, -0.01, 0.035, 'metal', '#5d636b')
    wall_lamp(M, ng, 9.6, 2.45)
    ng.box(M, 14.0, 15.2, 2.3, 3.0, 0.0, 0.1, 'metal', '#8f9396')
    # ---- roof
    ring = (B_N, B_W, B_S, B_E)                                              # gables N-W and S-E
    gable_roof(M, ring, F, B_EAVE, B_RIDGE, 0.3, 0.35, 'roof_metal', B_ROOF, '#c4c7ca', under='#d5d6d6')
    for s in (10.0, 22.0, 34.0):
        p = roof_point(ring, F, B_EAVE, B_RIDGE, 'DA', s, 8.2)
        M.cyl(p - (0, 0, 0.05), p + (0, 0, 0.4), 0.16, 'metal', '#8a9096', 8)
    for v0 in (3.6, 5.5, 7.4):                                                # three rows of panels on the SW slope
        pv(M, ring, F, B_EAVE, B_RIDGE, 'BC', 4.5, sw.L - 3.0, v0, v0 + 1.8)
    c_poly([B_N, B_W, B_S, B_E], F - 1.5, F + B_EAVE + 2.0)
    for a, b in ((0.0, 1.09), (L - 0.66, L)):                                 # the projecting pilasters
        c_poly([se.xy(a, 0), se.xy(b, 0), se.xy(b, 0.76), se.xy(a, 0.76)], F - 1.5, F + 4.0)
    return se, ne, ng, sw


BIED_PAVE = [(619.6, 889.8), (624.5, 896.0), (636.0, 892.0), (650.0, 883.0), (664.0, 873.6), (668.0, 877.4), (674.0, 881.6), (680.4, 878.6),
             (686.0, 868.0), (681.0, 861.5), (682.6, 855.8), (689.0, 852.6), (694.0, 856.5), (697.6, 846.6), (691.0, 843.0), (686.4, 847.0),
             (683.6, 847.6), (682.8, 846.0), (686.2, 843.0), (673.0, 824.6), (666.4, 828.2), (660.0, 826.5), (641.5, 835.5), (644.5, 842.5), (647.0, 841.9), (659.5, 859.1),
             (621.9, 886.4)]
CARWASH_PAVE = [(668.0, 877.4), (676.0, 866.5), (686.0, 868.0), (696.0, 874.0), (686.0, 887.0), (674.0, 881.6)]


def biedronka_site(M, rng):
    se, ne, ng, sw = biedronka_building(M, rng)
    F = B_FLOOR
    line, strip = '#4e4c49', '#6f6c69'
    Sx, Sn = B_S
    t = np.array([se.t[0], se.t[1]])          # along the front gable (south-west -> north-east)
    o = np.array([se.n[0], se.n[1]])          # out of the front gable (south-east)
    at = lambda u, d: (Sx + t[0] * u + o[0] * d, Sn + t[1] * u + o[1] * d)
    # ---- two bay strips of darker setts parallel to the front, towards the road
    for d0, d1, u0, u1 in ((14.8, 19.8, 2.8, 23.4), (25.2, 30.2, 1.6, 19.4)):
        ground_fill(M, [at(u0, d0), at(u1, d0), at(u1, d1), at(u0, d1)], strip, lift=0.052, mat='paving')
        n = int((u1 - u0) / 2.5)
        for i in range(n + 1):
            u = u0 + i * (u1 - u0) / n
            ground_line(M, [at(u, d0), at(u, d1)], 0.11, line, lift=0.062)
        for d in (d0, d1):
            ground_line(M, [at(u0, d), at(u1, d)], 0.11, line, lift=0.062)
    # ---- bays in front of the gable: two ordinary ones by the south corner, two blue disabled ones
    for u in (1.4, 3.9, 6.4, 8.9):
        ground_line(M, [at(u, 1.9), at(u, 6.9)], 0.11, line, lift=0.062)
    ground_line(M, [at(1.4, 6.9), at(8.9, 6.9)], 0.11, line, lift=0.062)
    quad = [at(11.5, 2.3), at(15.1, 2.3), at(15.1, 7.8), at(11.5, 7.8)]
    ground_fill(M, quad, '#2470b0', lift=0.056)
    ground_line(M, quad + quad[:1], 0.12, '#e8eaec', lift=0.064)
    wheelchair(M, *at(13.3, 5.2), math.atan2(-o[1], -o[0]), 1.5, lift=0.068)
    # ---- bays nose-in along the NE wall
    Ex, En = B_E
    a2 = lambda u, d: tuple(np.array(B_E) + np.array(ne.t[:2]) * u + np.array(ne.n[:2]) * d)
    ground_fill(M, [a2(0.6, 0.7), a2(30.6, 0.7), a2(30.6, 5.7), a2(0.6, 5.7)], strip, lift=0.052, mat='paving')
    for i in range(13):
        ground_line(M, [a2(0.6 + i * 2.5, 0.7), a2(0.6 + i * 2.5, 5.7)], 0.11, line, lift=0.062)
    ground_line(M, [a2(0.6, 5.7), a2(30.6, 5.7)], 0.11, line, lift=0.062)
    # ---- kerbs along the lawn and the ditch side
    kerb(M, [(673.0, 824.6), (686.2, 843.0), (682.8, 846.0), (683.6, 847.6), (686.4, 847.0), (691.0, 843.0)])
    kerb(M, [(673.0, 824.6), (666.4, 828.2), (660.0, 826.5), (641.5, 835.5), (644.5, 842.5)])
    kerb(M, [(624.5, 896.0), (636.0, 892.0), (650.0, 883.0), (664.0, 873.6), (668.0, 877.4)])
    kerb(M, [(689.0, 852.6), (682.6, 855.8), (681.0, 861.5), (686.0, 868.0)])
    # ---- in front of the wall: hoop rails with trolleys, parking sign, litter bin, goods, bicycle hoops
    for u in (5.0, 6.7, 8.4, 10.1):
        M.tube([se(u, -0.05, 1.75), se(u, 0.95, 1.75), se(u + 1.5, 0.95, 1.75), se(u + 1.5, -0.05, 1.75)], 0.028, 'metal', GALV, 6)
    c_seg(se.xy(5.0, 1.75), se.xy(11.6, 1.75), 0.08, F - 0.5, F + 1.0)
    trolley_row(M, *se.xy(8.0, 1.05), se.ang, 7, handle='#f3bd10')
    bin_post(M, *se.xy(11.0, 0.9), col='#2b2e33')
    sign_post(M, *se.xy(12.86, 1.5), math.atan2(se.n[1], se.n[0]), [(2.55, 3.3, 0.62, '#1d5fb5', 'P', '#ffffff'), (2.22, 2.52, 0.62, '#1d5fb5', None, None)], 3.35)
    for u, col in ((20.55, '#2f7a44'), (21.15, '#c9ccc9')):
        wheelie(M, *se.xy(u, 1.1), se.ang, col)
    hoop_stand(M, *se.xy(21.9, 1.3), se.ang, 4)
    g = gh(*se.xy(15.6, 0.9))
    W = Wall(se.xy(15.25, 1.0), se.xy(15.95, 1.0), g)                          # A-board by the door
    W.extrude(M, rect(0, 0.7, 0.18, 1.2), -0.05, 0.0, 'metal', '#232528', back=True)
    poster(M, W, 0.05, 0.65, 0.25, 1.15, 0.006, 3, '#b92c2c')
    c_seg(W.xy(0, 0), W.xy(0.7, 0), 0.06, g - 0.3, g + 1.2)
    # ---- parcel locker by the south corner (yellow and white, as photographed)
    W = Wall(at(-7.4, 2.1), at(-2.6, 3.5), gh(*at(-5.0, 2.8)))
    locker(M, W, 0.0, W.L, 'PACZKA W PUNKT', '#e6e7e3', '#f3bd10', d=-0.3)
    # ---- trolley shelter: timber posts, dark arched roof of clear sheeting, two rows of trolleys
    shelter(M, (680.4, 842.4), math.atan2(o[1], o[0]), 4.8, 2.2)
    # ---- small direction board at the exit, road sign, concrete pole, lamps
    a, b = (684.2, 845.9), (685.3, 847.1)
    g = gh(684.7, 846.5)
    W = Wall(a, b, g)
    for u in (0.12, W.L - 0.12):
        M.cyl(W(u, -0.2, -0.05), W(u, 1.0, -0.05), 0.035, 'metal', DARK, 6)
    W.extrude(M, rect(0, W.L, 0.95, 1.72), -0.08, -0.02, 'metal', '#26282c', back=True)
    W.rect(M, 0.08, W.L - 0.08, 1.3, 1.64, -0.015, 'paint', B_YELLOW_V)
    W.text(M, 'Biedronka', 0.14, W.L - 0.14, 1.33, 1.62, -0.01, 0, B_RED)
    W.text(M, 'PARKING', 0.2, W.L - 0.2, 1.02, 1.24, -0.012, 0, '#f2f2f2')
    Wb = Wall(b, a, g)
    Wb.text(M, 'Biedronka', 0.14, Wb.L - 0.14, 1.25, 1.62, 0.086, 0, B_YELLOW_V)
    c_seg(a, b, 0.08, g - 0.3, g + 1.75)
    sign_post(M, 692.6, 848.4, math.radians(-20), [(2.35, 3.15, 0.8, '#1d5fb5', 'P', '#ffffff'), (1.98, 2.3, 0.8, '#eef0f1', 'Strefa ruchu', '#1a1a1a')], 3.2)
    lattice_pole(M, 695.4, 853.1, 10.5)
    gas_tank(M, 631.0, 899.5, math.atan2(27.3, -37.6))
    street_lamp(M, 685.4, 865.9, 7.5, math.radians(200))
    street_lamp(M, 681.6, 843.8, 7.5, math.radians(145))
    street_lamp(M, 615.5, 866.0, 6.5, math.radians(35), collide=False)
    car_wash(M)


RAIL_Y = K.lin('#ffd11c')                          # saturated yellow, bypasses the photo desaturation


def railing(M, pts, style='bar'):
    """yellow road barrier: hoop-topped 2 m panels with a thick top tube; 'bar' has upright bars, 'open' one middle rail"""
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        k = max(1, round(L / 2.0))
        for i in range(k):
            p = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in ((i + 0.035) / k, (i + 0.965) / k)]
            g0, g1 = gh(*p[0]), gh(*p[1])
            at = lambda t, z: (p[0][0] + (p[1][0] - p[0][0]) * t, p[0][1] + (p[1][1] - p[0][1]) * t, g0 + (g1 - g0) * t + z)
            M.tube([at(0, -0.05), at(0, 1.15), at(0.07, 1.27), at(0.93, 1.27), at(1, 1.15), at(1, -0.05)], 0.042, 'paint', RAIL_Y, 4)
            if style == 'bar':
                M.tube([at(0, 0.24), at(1, 0.24)], 0.028, 'paint', RAIL_Y, 3)
                for j in range(1, 10):
                    M.cyl(at(j / 10, 0.24), at(j / 10, 1.27), 0.016, 'paint', RAIL_Y, 3, caps=False)
            else:
                M.tube([at(0, 0.66), at(1, 0.66)], 0.032, 'paint', RAIL_Y, 4)
        m = max(1, int(L // 6))
        for i in range(m):
            p, q = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in (i / m, (i + 1) / m)]
            c_seg(p, q, 0.06, min(gh(*p), gh(*q)) - 0.3, max(gh(*p), gh(*q)) + 1.3)


# --------------------------------------------------------------------------- DW756 between the two shops
_DW = None


def dw756():
    """centre line of the road as the game has it, sorted northwards"""
    global _DW
    if _DW is None:
        roads = json.load(open(P('game/world/map.json')))['roads']
        pts = {(p[0], p[1]) for r in roads if r.get('ref') == '756' for p in r['p'] if 250 < p[1] < 900 and 380 < p[0] < 800}
        _DW = sorted(pts, key=lambda p: p[1])
    return _DW


def rp(n, off):
    """point off metres east (+) or west (-) of the centre line at northing n"""
    pts = dw756()
    for a, b in zip(pts, pts[1:]):
        if n <= b[1]:
            break
    t = (n - a[1]) / (b[1] - a[1])
    x = a[0] + (b[0] - a[0]) * t
    dx, dn = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dn)
    return (x + off * dn / L, n - off * dx / L)


def run(n0, n1, off, step=4.0):
    k = max(1, int(math.ceil((n1 - n0) / step)))
    return [rp(n0 + (n1 - n0) * i / k, off) for i in range(k + 1)]


def strip(M, n0, n1, o0, o1, col, mat='paving', lift=0.058, across=2, step=1.6):
    """paving along the road with straight clean edges"""
    k = max(1, int(math.ceil((n1 - n0) / step)))
    g = [[rp(n0 + (n1 - n0) * i / k, o0 + (o1 - o0) * j / across) for j in range(across + 1)] for i in range(k + 1)]
    for i in range(k):
        for j in range(across):
            q = [g[i][j], g[i][j + 1], g[i + 1][j + 1], g[i + 1][j]]
            M.quad(*[(x, n, surf(x, n) + lift) for x, n in q], mat, col)


APRONS = [[(-3.28, 795.0), (-3.28, 807.0), (-10.0, 806.0), (-10.0, 801.0), (-6.0, 796.0)],
          [(-3.28, 812.5), (-3.28, 822.0), (-7.0, 822.0), (-10.5, 820.0), (-8.0, 816.5), (-4.5, 813.0)]]
ENTRY_RED = [(690.0, 845.3), (696.5, 843.3), (699.2, 847.2), (693.0, 849.0), (689.3, 851.6), (688.0, 848.0)]
PAVE_STRIPS = [(330.0, 451.0, -5.75, -3.3), (697.0, 785.0, -5.75, -4.1), (722.0, 785.0, -4.1, -3.3),
               (815.0, 845.0, 3.3, 5.4), (800.0, 876.0, 5.4, 7.6),
               (466.0, 800.0, 3.3, 5.8), (800.0, 815.0, 3.3, 5.4)]                                   # asphalt footway along the east side of DW756                     # bus bay setts and the path to the stop
RAILS = [(346.0, 428.0, -5.85, 'bar'), (697.0, 785.0, -5.85, 'bar'), (697.0, 722.0, -4.1, 'open'),
         (423.0, 448.0, 6.4, 'open'), (545.0, 556.0, 6.4, 'open'), (563.0, 574.0, 6.4, 'open'), (626.0, 681.0, 6.4, 'open'),
         (800.0, 826.0, 7.9, 'open'), (833.0, 852.5, 7.9, 'open'), (857.5, 861.0, 7.9, 'open'), (866.0, 875.0, 7.9, 'open')]
ROAD_LAMPS = [(397, 5.9), (434, 5.9), (470, -6.2), (513, 5.9), (550, 5.9), (590, 5.9), (641, 5.9), (680, 5.9), (722, 5.9), (764, 5.9),
              (814, 7.3), (850, 7.3)]


RAMPS = []   # flat aprons: the game reads them as decks (world.heightAt), so the car rides level over the ditch


def apron(M, poly, col, far=-10.5):
    """block-paved drive apron from the white line out: a flat ramp carried across the roadside ditch"""
    area = Polygon([rp(n, o) for o, n in poly])
    n0, n1 = min(n for _, n in poly), max(n for _, n in poly)
    nn = np.linspace(n0, n1, 24)
    edge = np.polyfit(nn, [surf(*rp(a, -3.3)) for a in nn], 1)
    end = np.polyfit(nn, [gh(*rp(a, far)) for a in nn], 1)

    def z(x, n):
        t = min(1.0, max(0.0, (rp(n, 0.0)[0] - x - 3.3) / (-far - 3.3)))
        a, b = np.polyval(edge, n), np.polyval(end, n)
        return float(max(gh(x, n) + 0.02, a + (b - a) * t + 0.035))
    cell = 0.7
    x0, y0, x1, y1 = area.bounds
    for i in range(math.floor(x0 / cell), math.ceil(x1 / cell)):
        for j in range(math.floor(y0 / cell), math.ceil(y1 / cell)):
            for t_ in K.tris(area.intersection(sbox(i * cell, j * cell, (i + 1) * cell, (j + 1) * cell))):
                M.tri([(x, n, z(x, n)) for x, n in t_], 'paving', col)
    # the embankment face under the open edges of the apron
    ring = list(area.exterior.coords)
    for a, b in zip(ring, ring[1:]):
        k = max(1, int(math.dist(a, b) / 0.7))
        for i in range(k):
            p, q = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in (i / k, (i + 1) / k)]
            if max(z(*p) - gh(*p), z(*q) - gh(*q)) > 0.08:
                f = [(*p, gh(*p) - 0.05), (*q, gh(*q) - 0.05), (*q, z(*q)), (*p, z(*p))]
                M.quad(*f, 'concrete', '#8d8a82')
                M.quad(*f[::-1], 'concrete', '#8d8a82')
    # drivable surface for the game, in slices short enough to follow the road's gradient
    k = max(1, int(math.ceil((n1 - n0) / 2.0)))
    for i in range(k):
        a, b = n0 + (n1 - n0) * i / k, n0 + (n1 - n0) * (i + 1) / k
        part = area.intersection(Polygon([rp(a, -3.0), rp(b, -3.0), rp(b, far - 2), rp(a, far - 2)]))
        if part.geom_type != 'Polygon' or part.area < 0.2:
            continue
        m = (a + b) / 2
        RAMPS.append({'poly': [[round(x, 2), round(n, 2)] for x, n in part.exterior.coords[:-1]],
                      'profile': [[round(v, 3) for v in (*rp(m, o), float(np.polyval(c, m)) + 0.035)]
                                  for o, c in ((-3.3, edge), (far, end))]})


def road_lamp(M, n, off):
    """tall galvanised road lamp with a curved arm over the carriageway"""
    x, nn = rp(n, off)
    cx, cn = rp(n, 0.0)
    g = gh(x, nn)
    d = np.array([cx - x, cn - nn, 0.0])
    d /= np.linalg.norm(d)
    top = np.array([x, nn, g + 8.3])
    M.cyl((x, nn, g - 0.2), top, 0.1, 'metal', '#a4a8ac', 6, r2=0.065, caps=False)
    arm = [top, top + d * 0.3 + (0, 0, 0.5), top + d * 0.85 + (0, 0, 0.82), top + d * 1.55 + (0, 0, 0.9)]
    M.tube(arm, 0.05, 'metal', '#a4a8ac', 5)
    side = np.array([-d[1], d[0], 0.0])
    M.box(arm[-1] - side * 0.14 - (0, 0, 0.07), d * 0.55, side * 0.28, (0, 0, 0.13), 'metal', '#70757a')
    c_cyl(x, nn, 0.13, g - 0.5, g + 8.3)


def disc_sign(M, n, off, kind, face_n=-1):
    """round or square road sign on a pole, facing traffic along the road"""
    x, nn = rp(n, off)
    g = gh(x, nn)
    ax, an = rp(n + 1.0 * face_n, off)
    ang = math.atan2(an - nn, ax - x)
    f = (math.cos(ang), math.sin(ang))
    M.cyl((x, nn, g - 0.2), (x, nn, g + 2.55), 0.034, 'metal', GALV, 6)
    W = Wall((x + f[1] * 0.45 + f[0] * 0.05, nn - f[0] * 0.45 + f[1] * 0.05), (x - f[1] * 0.45 + f[0] * 0.05, nn + f[0] * 0.45 + f[1] * 0.05), g)
    cu, cz = W.L / 2, 2.4
    white, blue = K.lin('#f4f4f2'), K.lin('#1457b0')
    if kind == 'crossing':
        W.extrude(M, rect(cu - 0.42, cu + 0.42, cz - 0.42, cz + 0.42), -0.02, 0.0, 'paint', blue, back=True)
        W.face(M, Polygon([(cu - 0.36, cz - 0.3), (cu + 0.36, cz - 0.3), (cu, cz + 0.34)]), 0.004, 'paint', white)
        W.face(M, ellipse(cu + 0.02, cz + 0.07, 0.055, 0.055, 10), 0.007, 'paint', '#141416')
        W.face(M, Polygon([(cu - 0.04, cz + 0.02), (cu + 0.07, cz + 0.0), (cu + 0.14, cz - 0.23), (cu + 0.07, cz - 0.24), (cu + 0.01, cz - 0.1),
                           (cu - 0.1, cz - 0.25), (cu - 0.16, cz - 0.21)]), 0.008, 'paint', '#141416')
    elif kind in ('right', 'cycle'):
        W.extrude(M, ellipse(cu, cz, 0.4, 0.4, 20), -0.02, 0.0, 'paint', blue, back=True)
        if kind == 'right':
            W.face(M, Polygon([(cu - 0.2, cz + 0.12), (cu - 0.12, cz + 0.2), (cu + 0.08, cz), (cu + 0.15, cz + 0.07), (cu + 0.17, cz - 0.19),
                               (cu - 0.09, cz - 0.17), (cu - 0.02, cz - 0.1)]), 0.004, 'paint', white)
        else:
            for du in (-0.17, 0.17):
                W.face(M, ellipse(cu + du, cz - 0.1, 0.11, 0.11, 12).difference(ellipse(cu + du, cz - 0.1, 0.08, 0.08, 12)), 0.004, 'paint', white)
            W.face(M, Polygon([(cu - 0.17, cz - 0.1), (cu - 0.04, cz + 0.14), (cu + 0.05, cz + 0.14), (cu + 0.17, cz - 0.1), (cu, cz - 0.03)]), 0.006, 'paint', white)
    else:                                                  # weight limit
        W.extrude(M, ellipse(cu, cz, 0.4, 0.4, 20), -0.02, 0.0, 'paint', K.lin('#c4161c'), back=True)
        W.face(M, ellipse(cu, cz, 0.32, 0.32, 20), 0.004, 'paint', white)
        W.text(M, '3,5t', cu - 0.25, cu + 0.25, cz - 0.12, cz + 0.12, 0.007, 0, '#141416')
    c_cyl(x, nn, 0.08, g - 0.3, g + 2.6)


def green_board(M, n, off, lines):
    x, nn = rp(n, off)
    g = gh(x, nn)
    ax, an = rp(n - 1.0, off)
    f = np.array([ax - x, an - nn]) / math.hypot(ax - x, an - nn)
    W = Wall((x + f[1] * 0.9, nn - f[0] * 0.9), (x - f[1] * 0.9, nn + f[0] * 0.9), g)
    for u in (0.3, 1.5):
        M.cyl(W(u, -0.2, -0.06), W(u, 2.9, -0.06), 0.035, 'metal', GALV, 6)
    for i, t in enumerate(lines):
        z = 2.45 - i * 0.55
        W.extrude(M, rect(0, W.L, z, z + 0.48), -0.02, 0.02, 'paint', K.lin('#0f7a45'), back=True)
        W.text(M, t, 0.12, W.L - 0.12, z + 0.1, z + 0.38, 0.026, 0, '#ffffff')
    c_seg(W.xy(0.3, 0), W.xy(1.5, 0), 0.08, g - 0.3, g + 3.0)


def bus_shelter(M, n, off):
    """green steel and glass bus shelter, open towards the road"""
    x, nn = rp(n, off)
    g = gh(x, nn)
    ax, an = rp(n + 1.8, off)
    bx, bn = rp(n - 1.8, off)
    W = Wall((bx, bn), (ax, an), g)                        # normal points east, away from the road
    green = K.lin('#1f7a4d')
    for u in (0.05, W.L / 2, W.L - 0.05):
        for d in (-0.65, 0.65):
            M.cyl(W(u, -0.1, d), W(u, 2.42, d), 0.035, 'metal', green, 6)
    W.box(M, -0.15, W.L + 0.15, 2.42, 2.52, -0.9, 0.8, 'metal', green)
    for z in (0.32, 1.95):
        W.box(M, 0.05, W.L - 0.05, z, z + 0.05, 0.63, 0.67, 'metal', green)
    W.rect(M, 0.08, W.L - 0.08, 0.37, 1.95, 0.65, 'mk_glass', None)
    for u in (0.05, W.L - 0.05):
        W.box(M, u - 0.02, u + 0.02, 0.32, 0.37, -0.1, 0.65, 'metal', green)
        M.quad(W(u, 0.37, -0.1), W(u, 0.37, 0.65), W(u, 1.95, 0.65), W(u, 1.95, -0.1), 'mk_glass', None)
    W.box(M, 0.4, W.L - 0.4, 0.42, 0.48, 0.3, 0.6, 'wood_planks', '#8a6a44')
    c_seg(W.xy(0, 0.65), W.xy(W.L, 0.65), 0.1, g - 0.3, g + 2.5)


def rubble(M, n0, n1, o0, o1, count, rng):
    for _ in range(count):
        x, n = rp(rng.uniform(n0, n1), rng.uniform(o0, o1))
        s_ = rng.uniform(0.05, 0.16)
        g = gh(x, n)
        a = rng.uniform(0, 6.28)
        b = [(x + math.cos(a + i * 2.09) * s_, n + math.sin(a + i * 2.09) * s_, g - 0.02) for i in range(3)]
        t = (x + rng.uniform(-0.3, 0.3) * s_, n, g + s_ * rng.uniform(0.5, 0.9))
        col = rng.choice(['#8d877c', '#a39d92', '#6f6a62'])
        for i in range(3):
            M.tri((b[i], b[(i + 1) % 3], t), 'paint', col)


def road_side(meshes, rng):
    """everything along DW756 between the Dino and the roundabout that no surveyed zone has; meshes by northing"""
    at = lambda n: meshes[min(len(meshes) - 1, max(0, int((n - 320) // 145)))]
    def cut(n0, n1):
        while n0 < n1 - 0.1:
            e = min(n1, 320 + 145 * (int((n0 - 320) // 145) + 1))
            yield n0, e
            n0 = e
    for n0, n1, o0, o1 in PAVE_STRIPS:
        setts = (o0, o1) == (-4.1, -3.3) or ((o0, o1) == (3.3, 5.4) and n0 >= 815)       # cobbled strips beside the northern paths
        dark = (o0, o1) == (5.4, 7.6)
        for a, b in cut(n0, n1):
            if o0 == 3.3 and n0 < 815:
                strip(at(a), a, b, o0, o1, '#9c9a95', 'concrete', across=1, step=3.0)
                kerb(at(a), run(a, b, 3.3), '#c4c1b8', h=0.1, seg=3.0)
                continue
            strip(at(a), a, b, o0, o1, '#b3ada2' if setts else '#8f8c86' if dark else '#d3cec3', 'paving' if setts or dark else 'paving_slabs')
            if o1 == -3.3:
                kerb(at(a), run(a, b, -3.3), '#c4c1b8', h=0.1)
    for n0, n1, off, style in RAILS:
        for a, b in cut(n0, n1):
            railing(at(a), run(a, b, off, 8.0), style)
    railing(at(784), [rp(785.0, -5.85), rp(785.3, -4.2)])     # return end by the crossing path
    road_side_red = Polygon([rp(n, -3.28) for n in range(780, 881, 4)] + [rp(n, 3.28) for n in range(880, 779, -4)])
    for poly in APRONS:
        apron(at(800), poly, '#b98278')
    for t in K.tris(Polygon(ENTRY_RED).difference(road_side_red)):
        at(847).tri([(x, n, surf(x, n) + 0.066) for x, n in t], 'paving', '#b98278')
    rubble(at(360), 352.0, 402.0, -7.6, -6.3, 90, rng)
    rubble(at(800), 796.0, 823.0, -11.6, -10.3, 45, rng)
    for n, off in ROAD_LAMPS:
        road_lamp(at(n), n, off)
    for n, off, kind, face in ((428.0, 6.0, 'crossing', -1), (437.0, -6.2, 'crossing', 1), (439.5, 4.2, 'cycle', -1),
                               (461.0, -7.2, 'right', 1), (463.0, -11.0, 'weight', 1)):
        disc_sign(at(n), n, off, kind, face)
    x, n = rp(459.0, -7.0)
    at(459).cyl((x, n, gh(x, n) - 0.1), (x, n, gh(x, n) + 0.75), 0.11, 'paint', K.lin('#ffc30a'), 8)
    c_cyl(x, n, 0.12, gh(x, n) - 0.3, gh(x, n) + 0.75)
    for k in range(6):                                        # zebra across the road at the junction
        o = -2.75 + k * 1.1
        ground_line(at(432), [rp(430.0, o), rp(434.0, o)], 0.5, '#e9e9e4', lift=0.02)
    green_board(at(353), 353.0, 7.4, ['1  Jasień', '4  Rakówek'])
    green_board(at(866), 866.0, 7.2, ['← Kielce', 'Staszów →'])
    bus_shelter(at(829), 829.5, 8.6)


def sapling(M, x, n, rng):
    g = gh(x, n)
    M.cyl((x, n, g - 0.1), (x, n, g + 2.3), 0.035, 'wood_clean', '#6b5a48', 5, r2=0.012)
    for i in range(9):
        a, z = rng.uniform(0, 6.28), 0.9 + i * 0.14
        M.cyl((x, n, g + z), (x + math.cos(a) * 0.35, n + math.sin(a) * 0.35, g + z + 0.4), 0.012, 'wood_clean', '#6b5a48', 4, r2=0.005, caps=False)
    M.cyl((x + 0.2, n, g - 0.1), (x + 0.2, n, g + 1.1), 0.03, 'wood_planks', '#a98a5e', 5)
    c_cyl(x, n, 0.08, g - 0.3, g + 1.5)


def shelter(M, centre, ang, length, width):
    cx, cn = centre
    g = gh(cx, cn)
    u = np.array([math.cos(ang), math.sin(ang), 0])
    v = np.array([-u[1], u[0], 0])
    o = np.array([cx, cn, 0.0])
    wood = '#9a6134'
    for i in range(4):
        a = -length / 2 + i * length / 3
        for b in (-width / 2, width / 2):
            p = o + u * a + v * b
            gg = gh(p[0], p[1])
            M.obox(p[0], p[1], gg - 0.2, g + 2.12, 0.1, 0.1, ang, 'wood_clean', wood)
            c_cyl(p[0], p[1], 0.09, gg - 0.3, g + 2.2)
        rib = [o + u * a + v * (width / 2 + 0.12) * math.cos(th) + (0, 0, g + 2.12 + 0.55 * math.sin(th)) for th in np.linspace(0, math.pi, 9)]
        M.tube(rib, 0.035, 'metal', '#33261e', 5)
    for b in (-width / 2, width / 2):
        M.tube([o + u * (-length / 2) + v * b + (0, 0, g + 2.12), o + u * (length / 2) + v * b + (0, 0, g + 2.12)], 0.05, 'metal', '#33261e', 5)
        M.tube([o + u * (-length / 2) + v * b + (0, 0, g + 0.75), o + u * (length / 2) + v * b + (0, 0, g + 0.75)], 0.028, 'metal', GALV, 5)
    ths = np.linspace(0, math.pi, 11)
    for t0, t1 in zip(ths, ths[1:]):
        q = []
        for a, th in ((-length / 2 - 0.18, t0), (length / 2 + 0.18, t0), (length / 2 + 0.18, t1), (-length / 2 - 0.18, t1)):
            q.append(o + u * a + v * (width / 2 + 0.14) * math.cos(th) + (0, 0, g + 2.15 + 0.55 * math.sin(th)))
        M.quad(*q, 'metal', '#c3cad0')
        M.quad(*q[::-1], 'metal', '#c3cad0')
        M.tube([q[0] + (0, 0, 0.012), q[1] + (0, 0, 0.012)], 0.014, 'metal', '#7d848a', 4)
    for b in (-0.5, 0.5):
        trolley_row(M, *(o + u * 1.7 + v * b)[:2], ang, 9, handle='#f3bd10')
    W = Wall(tuple((o + u * 0.9 + v * (-width / 2 - 0.06))[:2]), tuple((o + u * -0.9 + v * (-width / 2 - 0.06))[:2]), g)
    W = Wall(W.xy(0), W.xy(W.L), g)
    W.extrude(M, rect(0.2, 1.6, 1.35, 1.95), -0.03, 0.0, 'paint', '#2b3138', back=True)
    W.text(M, 'WÓZKI', 0.3, 1.5, 1.45, 1.85, 0.006, 0, '#f3bd10')


def lattice_pole(M, x, n, h):
    g = gh(x, n)
    for a in (-0.11, 0.11):
        M.cyl((x + a * 1.3, n, g - 0.2), (x + a * 0.55, n, g + h), 0.05, 'concrete', '#b5b2a8', 6)
    z = 0.4
    while z < h - 0.3:
        k = 1.3 - 0.75 * z / h
        M.obox(x, n, g + z, g + z + 0.16, 0.22 * k, 0.09, 0, 'concrete', '#b5b2a8')
        z += 0.55
    M.obox(x, n, g + h - 0.25, g + h - 0.17, 1.1, 0.07, 0.9, 'metal', '#6e7072')
    c_cyl(x, n, 0.2, g - 0.5, g + h)


def gas_tank(M, x, n, ang):
    """fenced LPG tank north-west of the shop"""
    g = gh(x, n)
    u = np.array([math.cos(ang), math.sin(ang), 0])
    v = np.array([-u[1], u[0], 0])
    o = np.array([x, n, g])
    M.cyl(o - u * 1.3 + (0, 0, 0.85), o + u * 1.3 + (0, 0, 0.85), 0.6, 'paint', '#d9dbd6', 14)
    for a in (-0.8, 0.8):
        M.obox(*(o + u * a)[:2], g - 0.1, g + 0.35, 0.2, 1.0, ang, 'concrete', '#9b978f')
    pts = [o + u * a * 2.2 + v * b * 1.3 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        for z in (0.2, 1.75):
            M.tube([a + (0, 0, z), b + (0, 0, z)], 0.022, 'metal', DARK, 4)
        k = max(2, int(np.linalg.norm(b - a) / 0.16))
        for i in range(k):
            p = a + (b - a) * i / k
            M.cyl(p + (0, 0, 0.1), p + (0, 0, 1.8), 0.01, 'metal', DARK, 3, caps=False)
        c_seg(a[:2], b[:2], 0.05, g - 0.3, g + 1.8)


def car_wash(M):
    """the self-service car wash beside the car park (in place of the generated house): canopy with three screens"""
    a, b = (678.4, 877.9), (686.6, 871.8)                      # front posts, along the drive
    g = gh(682.5, 875.0)
    W = Wall(a, b, g)
    depth = 5.6
    for u in (0.3, W.L / 2, W.L - 0.3):
        for d in (-0.3, -depth + 0.3):
            p = W.xy(u, d)
            M.obox(p[0], p[1], g - 0.3, g + 3.1, 0.18, 0.18, W.ang, 'metal', '#565b61')
            c_cyl(p[0], p[1], 0.13, g - 0.5, g + 3.1)
        W.box(M, u - 0.07, u + 0.07, 0.15, 2.5, -depth + 0.3, -0.5, 'paint', '#dfe6ee')       # screen between bays
        V = Wall(W.xy(u + 0.08, -depth + 0.4), W.xy(u + 0.08, -0.6), g)
        for side in (V, Wall(W.xy(u - 0.08, -0.6), W.xy(u - 0.08, -depth + 0.4), g)):
            side.face(M, ellipse(side.L / 2, 1.2, side.L * 0.42, 0.85), 0.004, 'paint', '#2f86c9')
            side.face(M, ellipse(side.L * 0.62, 1.5, side.L * 0.25, 0.45), 0.008, 'paint', '#8fd0ee')
            side.text(M, 'PIANA', 0.4, side.L - 0.4, 0.7, 1.25, 0.012, 0, '#ffd414')
        c_seg(W.xy(u, -depth + 0.3), W.xy(u, -1.6), 0.09, g - 0.3, g + 2.5)
    W.box(M, -0.2, W.L + 0.2, 3.1, 3.7, -depth - 0.1, 0.25, 'metal', '#4a4f55')
    W.box(M, -0.21, W.L + 0.21, 3.16, 3.64, -depth - 0.11, 0.26, 'paint', '#2462ad', skip=('top', 'bottom'))
    W.text(M, 'MYJNIA BEZDOTYKOWA', 0.4, W.L - 0.4, 3.2, 3.6, 0.265, 0, '#ffd414')
    W2 = Wall(b, a, g)
    W2.text(M, 'MYJNIA SAMOCHODOWA', 0.4, W2.L - 0.4, 3.2, 3.6, depth + 0.115, 0, '#ffd414')


# --------------------------------------------------------------------------- outputs
# parked cars: (kind, x, n, nose bearing deg, linear rgb)
def parked_cars():
    out = []
    ne = Wall(D_D, D_A, 0)
    nose = math.degrees(math.atan2(ne.n[0], ne.n[1]))             # compass bearing away from the shop
    silver, dark, black, blue, red, white, green = ((0.42, 0.44, 0.46), (0.12, 0.13, 0.14), (0.016, 0.017, 0.02), (0.03, 0.06, 0.135),
                                                    (0.2, 0.022, 0.02), (0.66, 0.66, 0.64), (0.045, 0.095, 0.07))
    for u, kind, col, b in ((9.45, 'sedan', black, 0), (11.95, 'estate', dark, 0), (14.45, 'sedan', blue, 180), (19.45, 'hatch', silver, 0),
                            (21.95, 'estate', black, 0), (16.95, 'sedan', silver, 180)):
        d = 16.3 - (u - 3) * 0.066 - 2.6
        out.append((kind, *ne.xy(u, d), (nose + b) % 360, col))
    for u, kind, col in ((16.6, 'hatch', dark), (24.25, 'suv', black)):
        out.append((kind, *ne.xy(u, 3.0), (nose + 180) % 360, col))
    se = Wall(B_S, B_E, 0)
    out_b = math.degrees(math.atan2(se.n[0], se.n[1]))
    for u, d, kind, col, b in ((2.65, 4.4, 'hatch', dark, 180), (5.15, 4.4, 'sedan', silver, 180), (4.9, 17.3, 'hatch', red, 0),
                               (10.0, 17.3, 'sedan', silver, 180), (17.6, 17.3, 'estate', white, 0), (7.9, 27.7, 'suv', black, 180),
                               (14.2, 27.7, 'hatch', blue, 0)):
        out.append((kind, *se.xy(u, d), (out_b + b) % 360, col))
    nw = Wall(B_E, B_N, 0)
    in_b = math.degrees(math.atan2(-nw.n[0], -nw.n[1]))
    for u, kind, col in ((1.85, 'sedan', black), (4.35, 'estate', dark), (16.85, 'hatch', green), (26.85, 'van', white)):
        out.append((kind, *nw.xy(u, 3.3), in_b, col))
    return out


SIZE = {'hatch': (4.06, 1.72, 1.49), 'sedan': (4.63, 1.79, 1.47), 'estate': (4.68, 1.78, 1.52), 'suv': (4.53, 1.87, 1.73), 'van': (5.28, 2.0, 2.37)}
AREAS = [Polygon(DINO_PAVE).union(sbox(386, 376, 447, 430)), Polygon(BIED_PAVE).union(sbox(606, 826, 690, 894))]


def write_parked():
    """idempotent: cars standing on the two sites are replaced by ours; everything else in the files is kept"""
    inside = lambda x, n: any(a.contains(Point(x, n)) for a in AREAS)
    cars = json.load(open(P('game/world/parked.json')))
    cars = [c for c in cars if not inside(c['x'], c['n'])]
    cols = json.load(open(P('data/build/colliders_parked.json')))
    cols = [c for c in cols if not inside(*np.mean(c['p'], axis=0))]
    for kind, x, n, b, col in parked_cars():
        rb = math.radians(b)
        cars.append({'k': kind, 'x': round(x, 2), 'n': round(n, 2), 'yaw': round(math.atan2(math.sin(rb), -math.cos(rb)), 4), 'c': list(col)})
        L, Wd, H = SIZE[kind]
        f, r = (math.sin(rb), math.cos(rb)), (math.cos(rb), -math.sin(rb))
        g = gh(x, n)
        cols.append({'t': 'poly', 'p': [[round(x + f[0] * a * L / 2 + r[0] * c * Wd / 2, 2), round(n + f[1] * a * L / 2 + r[1] * c * Wd / 2, 2)]
                                        for a, c in ((1, 1), (1, -1), (-1, -1), (-1, 1))], 'h0': round(g - 0.5, 2), 'h1': round(g + H, 2)})
    json.dump(cars, open(P('game/world/parked.json'), 'w'), separators=(',', ':'))
    json.dump(cols, open(P('data/build/colliders_parked.json'), 'w'), separators=(',', ':'))


def write_zone():
    """paving, clearings and saplings for tools/facades_build (survives its reruns)"""
    rnd = lambda poly: [[round(x, 2), round(n, 2)] for x, n in poly]
    dclear = rnd([(372, 408), (378, 428), (394, 431), (406, 434), (447, 403), (450, 388), (428, 370), (420, 373)])
    bclear = rnd([(606, 870), (622, 900), (640, 896), (666, 878), (686, 890), (700, 874), (700, 843), (672, 822), (642, 838)])
    band = lambda n0, n1, o0, o1: [rp(n, o0) for n in np.arange(n0, n1 + 0.1, 5.0)] + [rp(n, o1) for n in np.arange(n1, n0 - 0.1, -5.0)]
    under = [band(a, min(n1, a + 80.0), o0 + 0.1, o1) for n0, n1, o0, o1 in PAVE_STRIPS for a in np.arange(n0, n1 - 0.1, 80.0).tolist()] + [[rp(n, o) for o, n in p] for p in APRONS] + [ENTRY_RED]
    zone = {'zone': 'markets', 'note': 'written by blender/markets.py: paving and clearings of the Dino and Biedronka sites',
            'remove': ['osm1111710896'],                                        # generated house standing where the car wash is
            'buildings': [], 'fences': [], 'gates': [],
            'clear_fences': [dclear, bclear], 'clear_plants': [dclear, bclear] + [rnd(p) for p in under],
            # bins of the generator that stood in the new east footway; its poles move behind it, wires and all
            'clear_props': [dclear, bclear] + [rnd([(x - .6, n - .6), (x + .6, n - .6), (x + .6, n + .6), (x - .6, n + .6)]) for x, n in ((486.07, 494.84), (535.96, 587.24), (579.3, 666.07))],
            'poles': [{'x': round(rp(n, 6.3)[0], 2), 'n': round(rp(n, 6.3)[1], 2), 'h': 9.3, 'type': 'concrete', 'lamp': False} for n in (587.3, 619.2, 706.0, 733.3, 786.0)],
            'ground': [{'poly': rnd(DINO_LAWN), 'mat': 'grass', 'col': '#66863a'},
                       {'poly': rnd(DINO_PAVE), 'mat': 'paving', 'col': '#a9a6a0'},
                       {'poly': rnd(BIED_PAVE), 'mat': 'paving', 'col': '#98958f'},
                       {'poly': rnd(CARWASH_PAVE), 'mat': 'concrete', 'col': '#aaa8a2'},
                       ] + [{'poly': rnd(p), 'mat': 'gravel'} for p in under]}

    path = P('data/facades/markets.json')
    s = json.dumps(zone, ensure_ascii=False, separators=(',', ':'))
    if not os.path.exists(path) or open(path).read() != s:
        open(path + '.tmp', 'w').write(s)
        os.replace(path + '.tmp', path)


def png1x1():
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b'\x00\xff\xff\xff\xff')) + chunk(b'IEND', b''))


Q = 400.0                              # position quantisation: 2.5 mm, +-80 m around the node centre
PLAIN = ('paint', 'metal', 'emissive', 'roadpaint', 'mk_glass')


def write_glb(path, sites):
    """one primitive per material per site, KHR_mesh_quantization; returns (bytes, triangles, draws)"""
    bins, views, accs, meshes, nodes, mats, midx = bytearray(), [], [], [], [], [], {}

    def view(data, target=34962, stride=None):
        while len(bins) % 4:
            bins.append(0)
        v = {'buffer': 0, 'byteOffset': len(bins), 'byteLength': len(data)}
        if target:
            v['target'] = target
        if stride:
            v['byteStride'] = stride
        bins.extend(data)
        views.append(v)
        return len(views) - 1

    def acc(arr, ctype, typ, stride=None, target=34962, norm=False, minmax=False):
        a = {'bufferView': view(arr.tobytes(), target, stride), 'componentType': ctype, 'count': len(arr), 'type': typ}
        if norm:
            a['normalized'] = True
        if minmax:
            a['min'] = [int(q) for q in arr[:, :3].min(0)]
            a['max'] = [int(q) for q in arr[:, :3].max(0)]
        accs.append(a)
        return len(accs) - 1
    tris = 0
    for site, M in sites:
        for mat, (pos, nrm, uv, col) in sorted(M.m.items()):
            pos = np.array(pos)
            pos = np.stack([pos[:, 0], pos[:, 2], -pos[:, 1]], 1)               # x east, y up, z south
            nrm = np.array(nrm)
            nrm = np.stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]], 1)
            mid = (pos.max(0) + pos.min(0)) / 2
            ip = np.round((pos - mid) * Q).astype(np.int64)
            assert np.abs(ip).max() < 32767, (site, mat, np.abs(pos - mid).max())
            rec = np.concatenate([ip, np.round(nrm * 127).astype(np.int64), np.round(np.clip(col, 0, 1) * 255).astype(np.int64)], 1)
            if mat not in PLAIN:
                uva = np.array(uv, np.float64)
                uva -= np.floor(uva.min(0) / 60) * 60
                rec = np.concatenate([rec, np.round(uva * 500).astype(np.int64)], 1)
            uniq, first, inv = np.unique(rec, axis=0, return_index=True, return_inverse=True)
            n = len(uniq)
            p4 = np.zeros((n, 4), np.int16)
            p4[:, :3] = uniq[:, 0:3]
            n4 = np.zeros((n, 4), np.int8)
            n4[:, :3] = uniq[:, 3:6]
            c4 = np.full((n, 4), 255, np.uint8)
            c4[:, :3] = uniq[:, 6:9]
            attrs = {'POSITION': acc(p4, 5122, 'VEC3', 8, minmax=True), 'NORMAL': acc(n4, 5120, 'VEC3', 4, norm=True),
                     'COLOR_0': acc(c4, 5121, 'VEC4', norm=True)}
            if mat not in PLAIN or mat == 'mk_glass':
                attrs['TEXCOORD_0'] = acc((uniq[:, 9:11] / 500).astype(np.float32) if mat not in PLAIN else np.zeros((n, 2), np.float32), 5126, 'VEC2')
            ia = inv.ravel().astype(np.uint16 if n < 65535 else np.uint32)
            ind = acc(ia, 5123 if n < 65535 else 5125, 'SCALAR', target=34963)
            tris += len(ia) // 3
            if mat not in midx:
                midx[mat] = len(mats)
                m = {'name': mat, 'pbrMetallicRoughness': {'baseColorFactor': [1, 1, 1, 1], 'metallicFactor': 0, 'roughnessFactor': 0.8}}
                if mat == 'mk_glass':                                           # see-through pane: keeps its own material
                    m = {'name': mat, 'alphaMode': 'BLEND', 'doubleSided': False,
                         'pbrMetallicRoughness': {'baseColorFactor': [0.05, 0.07, 0.085, 0.30], 'baseColorTexture': {'index': 0},
                                                  'metallicFactor': 0.0, 'roughnessFactor': 0.04}}
                mats.append(m)
            name = f'markets_{site}_{mat}'
            meshes.append({'name': name, 'primitives': [{'attributes': attrs, 'indices': ind, 'material': midx[mat]}]})
            nodes.append({'name': name, 'mesh': len(meshes) - 1, 'translation': [float(v) for v in mid], 'scale': [1 / Q] * 3})
    png = view(png1x1(), target=None)
    while len(bins) % 4:
        bins.append(0)
    js = {'asset': {'version': '2.0', 'generator': 'rakow markets.py'}, 'extensionsUsed': ['KHR_mesh_quantization'],
          'extensionsRequired': ['KHR_mesh_quantization'], 'scene': 0, 'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes,
          'meshes': meshes, 'materials': mats, 'accessors': accs, 'bufferViews': views, 'buffers': [{'byteLength': len(bins)}],
          'images': [{'bufferView': png, 'mimeType': 'image/png'}], 'textures': [{'source': 0}]}
    j = json.dumps(js, separators=(',', ':')).encode()
    j += b' ' * (-len(j) % 4)
    with open(path + '.tmp', 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(bins)))
        f.write(struct.pack('<II', len(j), 0x4E4F534A) + j)
        f.write(struct.pack('<II', len(bins), 0x004E4942) + bytes(bins))
    os.replace(path + '.tmp', path)
    return os.path.getsize(path), tris, len(nodes)


def register():
    path = P('game/world/village.json')
    names = json.load(open(path))
    if 'landmarks_markets.glb' not in names:
        names.append('landmarks_markets.glb')
        json.dump(names, open(path + '.tmp', 'w'))
        os.replace(path + '.tmp', path)


def main():
    import shapely.affinity                                                    # noqa: F401  (used by dino_letters)
    COL.clear()
    dino, bied = Mesh(), Mesh()
    dino_site(dino, random.Random(44))
    biedronka_site(bied, random.Random(28))
    road = [Mesh() for _ in range(4)]
    road_side(road, random.Random(7))
    size, tris, draws = write_glb(P('game/assets/landmarks_markets.glb'), [('dino', dino), ('biedronka', bied)] + [(f'dw756_{i}', m) for i, m in enumerate(road)])
    json.dump(COL, open(P('data/build/colliders_markets.json'), 'w'), separators=(',', ':'))
    json.dump(RAMPS, open(P('data/build/ramps_markets.json'), 'w'), separators=(',', ':'))
    write_zone()
    write_parked()
    register()
    print(f'landmarks_markets.glb {size / 1e6:.2f} MB, {tris} tris (dino {dino.tris}, biedronka {bied.tris}, road {sum(m.tris for m in road)}), {draws} draws, {len(COL)} colliders')


if __name__ == '__main__':
    main()

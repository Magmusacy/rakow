"""Public buildings and grounds that the JSON format cannot express (data/facades/public.json does the rest):
the school complex on ul. Lagowska (massing = GUGiK LOD2, openings and colours from Street View 09.2024),
pitches, playgrounds, goals, bus shelters, flagpoles, masts, parking bay lines, road barriers.
Pure Python (facades_kit, no bpy):   .venv/bin/python blender/public_sites.py
-> game/assets/facades_public_sites.glb, data/build/colliders_public_sites.json (both picked up by every
rerun of tools/facades_build.sh)."""
import json, math, os, random, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import facades_kit as K
import facades as F_engine
from facades_kit import col, shade, rect, slab, sheet, fbox, Frame, ground
from shapely.geometry import Polygon, LineString, Point, box as sbox

TILES, COL = {}, []
RNG = random.Random(25)


def mesh(x, n):
    return TILES.setdefault((int((x + 900) // K.TILE), int((n + 900) // K.TILE)), K.Mesh())


def paint(c):
    return col('paint', c)


def metal(c):
    return col('metal', c)


def cyl_col(x, n, r, h):
    g = ground(x, n)
    COL.append({'t': 'cyl', 'c': [round(x, 2), round(n, 2)], 'r': r, 'h0': round(g - 0.5, 2), 'h1': round(g + h, 2)})


def surface_h(x, n):
    """top of the ground, over a road mesh where there is one"""
    g = ground(x, n)
    r = F_engine.road_h(x, n)
    return g if r is None else max(g, r - 0.02)


def patch(poly, mat, hexc, lift=0.045, cell=1.0):
    p = Polygon(poly).buffer(0)
    x0, n0, x1, n1 = p.bounds
    c = col(mat, hexc)
    for i in range(math.floor(x0 / cell), math.ceil(x1 / cell)):
        for j in range(math.floor(n0 / cell), math.ceil(n1 / cell)):
            for t in K.tris(p.intersection(sbox(i * cell, j * cell, (i + 1) * cell, (j + 1) * cell))):
                mesh(*t[0]).face([(x, n, surface_h(x, n) + lift) for x, n in t], mat, c)


def line(pts, w=0.1, hexc='#e8e8e2', lift=0.065):
    """painted line following the ground"""
    c = paint(hexc)
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        if L < 0.05:
            continue
        ox, on = -(b[1] - a[1]) / L * w / 2, (b[0] - a[0]) / L * w / 2
        k = max(1, int(math.ceil(L)))
        for s in range(k):
            p = [a[i] + (b[i] - a[i]) * s / k for i in (0, 1)]
            q = [a[i] + (b[i] - a[i]) * (s + 1) / k for i in (0, 1)]
            quad = [(p[0] - ox, p[1] - on), (q[0] - ox, q[1] - on), (q[0] + ox, q[1] + on), (p[0] + ox, p[1] + on)]
            mesh(*p).face([(x, n, surface_h(x, n) + lift) for x, n in quad], 'paint', c)


class Local:
    """frame of a site: s along heading `ang` (radians, from east, CCW), t to its left"""

    def __init__(s, x, n, ang):
        s.x, s.n, s.ang = x, n, ang
        s.c, s.s = math.cos(ang), math.sin(ang)

    def __call__(s, a, b):
        return (s.x + s.c * a - s.s * b, s.n + s.s * a + s.c * b)

    def p3(s, a, b, h):
        x, n = s(a, b)
        return (x, n, h)


def bar(pts, r, hexc, mat='metal', seg=6):
    mesh(pts[0][0], pts[0][1]).tube(pts, r, mat, col(mat, hexc), seg=seg, caps=True)


def box(x, n, z0, z1, w, d, hexc, mat='paint', ang=0.0):
    mesh(x, n).abox(x, n, z0, z1, w, d, mat, col(mat, hexc), ang)


# ------------------------------------------------------------------ school complex
ROOF, WALL, BLUE, OLIVE, YELLOW = '#55585d', '#d9dad8', '#6aa6d6', '#b9b64a', '#d8bd45'


def lod2_school():
    out = []
    for b in json.load(open(os.path.join(ROOT, 'data/build/buildings_lod2.json'))):
        pts = [p for s in b['surfaces'] for r in s['rings'] for p in r]
        c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        if math.dist(c, (677, 697)) < 45:
            out.append(b)
    return out


def newell(r):
    nx = ny = nz = 0.0
    for a, b in zip(r, r[1:] + r[:1]):
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    L = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
    return nx / L, ny / L, nz / L


def window(M, Fr, u, z, w, h, surround=None, cols=2, rows=1, frame='#ececea'):
    if surround:
        for r in (rect(u - w / 2 - 0.28, z + h, u + w / 2 + 0.06, z + h + 0.24),
                  rect(u - w / 2 - 0.28, z - 0.04, u - w / 2 - 0.02, z + h)):
            slab(M, Fr, r, 0.0, 0.14, 'paint', paint(surround))
    g = rect(u - w / 2, z, u + w / 2, z + h)
    K.glazing(M, Fr, g, 0.025, RNG)
    fc = paint(frame)
    slab(M, Fr, g.difference(rect(u - w / 2 + 0.07, z + 0.07, u + w / 2 - 0.07, z + h - 0.07)), 0.0, 0.07, 'paint', fc)
    for i in range(1, cols):
        x = u - w / 2 + w * i / cols
        slab(M, Fr, rect(x - 0.035, z + 0.05, x + 0.035, z + h - 0.05), 0.0, 0.06, 'paint', fc)
    for j in range(1, rows):
        y = z + h * j / rows
        slab(M, Fr, rect(u - w / 2 + 0.05, y - 0.035, u + w / 2 - 0.05, y + 0.035), 0.0, 0.06, 'paint', fc)
    fbox(M, Fr, u - w / 2 - 0.06, u + w / 2 + 0.06, z - 0.06, z, 0.0, 0.11, 'metal', metal('#8a8d90'), ())


def door(M, Fr, u, z, w, h, hexc, glass=True):
    g = rect(u - w / 2, z, u + w / 2, z + h)
    slab(M, Fr, g, 0.0, 0.03, 'paint', paint(hexc))
    if glass:
        K.glazing(M, Fr, rect(u - w / 2 + 0.14, z + 0.25, u + w / 2 - 0.14, z + h - 0.16), 0.035, RNG)
    if w > 1.3:
        sheet(M, Fr, rect(u - 0.025, z, u + 0.025, z + h), 0.04, 'paint', paint('#4a4c4e'))
    gz = ground(*Fr(u, 0, 0.6)[:2])
    n = int(max(0, z - gz) / 0.17)
    for i in range(n + 1):
        fbox(M, Fr, u - w / 2 - 0.35, u + w / 2 + 0.35, gz - 0.4, z - 0.17 * i, 1.1 + 0.3 * (i - 1) if i else 0.0,
             1.1 + 0.3 * i, 'concrete', col('concrete', '#b0ada4'), ())


def school():
    walls = []
    for b in lod2_school():
        for s in b['surfaces']:
            for r in s['rings']:
                r = [tuple(p) for p in r[:-1]]
                if s['type'] == 'roof':
                    M = mesh(r[0][0], r[0][1])
                    if newell(r)[2] < 0:
                        r = r[::-1]
                    up = [(x, n, h + 0.12) for x, n, h in r]
                    flat = [(x, n) for x, n, h in r]
                    # planar (possibly concave) roof polygon: triangulate in plan, lift back onto its plane
                    nx, ny, nz = newell(up)
                    x0, n0, h0 = up[0]
                    zz = lambda x, n: h0 - (nx * (x - x0) + ny * (n - n0)) / nz
                    for t in K.tris(Polygon(flat)):
                        M.face([(x, n, zz(x, n)) for x, n in t], 'roof_metal', col('roof_metal', ROOF))
                        M.face([(x, n, zz(x, n) - 0.14) for x, n in t][::-1], 'paint', paint('#c9c8c2'))
                    for a, c in zip(up, up[1:] + up[:1]):
                        M.tube([(a[0], a[1], a[2] - 0.08), (c[0], c[1], c[2] - 0.08)], 0.11, 'metal', metal('#4a4d52'), seg=4)
                elif s['type'] == 'wall':
                    walls.append(r)
    gz = 14.0
    frames = []
    for r in walls:
        a, b = max(((p, q) for p in r for q in r), key=lambda t: math.dist(t[0][:2], t[1][:2]))
        a, b = a[:2], b[:2]
        nx, ny, _ = newell(r)
        L = math.dist(a, b)
        if L < 0.15:
            continue
        # outward normal of a->b is its right side (facades_kit.Frame)
        if (b[1] - a[1]) * nx + (a[0] - b[0]) * ny < 0:
            a, b = b, a
        Fr = Frame(a, b)
        us = [((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L for p in r]
        prof = [(u, p[2]) for u, p in zip(us, r)]
        low = min(z for _, z in prof)
        prof = [(u, z - 0.9 if z < low + 0.2 else z) for u, z in prof]
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        frames.append((Fr, L, mid, a, b))
        near = lambda x, n: math.dist(mid, (x, n)) < 1.0
        c = WALL
        if any(near(*q) for q in ((693.9, 722.0), (678.4, 718.7), (679.0, 723.2), (694.6, 717.2), (706.0, 705.1), (671.9, 705.9))):
            c = BLUE                                                    # sports hall
        M = mesh(*mid)
        g = Polygon(prof).buffer(0)
        for part in K.polys(g):
            sheet(M, Fr, part, 0.0, 'plaster', col('plaster', c))
        fbox(M, Fr, 0, L, gz - 0.9, gz + 0.55, 0.0, 0.03, 'plaster', col('plaster', '#8e8f8d'))
    by = lambda x, n: min(frames, key=lambda f: math.dist(f[2], (x, n)))
    U, G = 18.85, 15.25                                                # sill heights, upper and ground floor
    acc = ['#d9733a', '#d9a063', '#9dbccb', '#d9bd45']
    # long south-west side towards the street: two floors of windows in coloured reveals, a side door
    Fr, L, mid, *_ = by(650.3, 679.6)
    for i in range(13):
        u = 4.9 + 4.6 * i
        window(mesh(*mid), Fr, u, U, 2.9, 1.8, acc[(0, 2, 1, 2, 3)[i % 5]] if i % 4 != 3 else None, 3)
        if i > 0:
            window(mesh(*mid), Fr, u + 0.1, G, 2.0, 1.7, acc[(1, 2, 0, 3)[i % 4]], 2)
    door(mesh(*mid), Fr, 4.15, 14.2, 1.7, 2.75, '#d9bd45')
    # western gable: three large upper windows with orange reveals, six small ones below
    Fr, L, mid, *_ = by(630.5, 706.9)
    for u, w in ((9.2, 4.2), (14.25, 3.6), (18.75, 4.5)):
        window(mesh(*mid), Fr, u, 19.0, w, 1.85, '#d9733a', 3)
    for k, u in enumerate((1.75, 4.35, 10.0, 12.1, 14.15, 20.35)):
        window(mesh(*mid), Fr, u, 15.3, 1.3, 1.55, acc[(2, 2, 0, 1, 2, 2)[k]], 1)
    # full-height glazed stair on the left gable
    Fr, L, mid, *_ = by(642.7, 720.0)
    window(mesh(*mid), Fr, L / 2, 14.3, L - 1.6, 7.6, None, 3, 6, '#55585d')
    for q, us, zs in (((650.4, 711.7), (1.6, 4.8), (G, U)), ((660.1, 710.9), (2.5, 5.2, 7.9), (G, U))):
        Fr, L, mid, *_ = by(*q)
        for u in us:
            for z in zs:
                if u < L - 0.8:
                    window(mesh(*mid), Fr, u, z, 1.5, 1.7, '#d9a063' if z == G else None)
    # entrance side (north-west, towards the yard): white wall with an orange window, yellow bay, entrance with plaques
    Fr, L, mid, *_ = by(660.1, 710.9)
    M = mesh(*mid)
    fbox(M, Fr, 8.0, L, gz + 0.55, 21.3, 0.0, 0.045, 'plaster', col('plaster', OLIVE))
    for z in (G, U):
        window(M, Fr, 2.4, z, 1.5, 1.7, None)
        window(M, Fr, 5.8, z, 1.3, 1.8, '#d9733a', 1)
    Fr, L, mid, *_ = by(654.5, 711.8)
    M = mesh(*mid)
    fbox(M, Fr, 0.0, L, gz + 0.55, 21.3, 0.0, 0.045, 'plaster', col('plaster', OLIVE))
    window(M, Fr, L / 2, 18.6, 1.6, 2.0, None)
    door(M, Fr, L / 2, 14.3, 2.0, 2.4, '#e9e8e2')
    Fr, L, mid, *_ = by(650.4, 711.8)
    M = mesh(*mid)
    fbox(M, Fr, 0.0, L, gz + 0.55, 17.0, 0.0, 0.045, 'plaster', col('plaster', YELLOW))
    for u in (1.1, 3.25, 5.4):
        window(M, Fr, u, 19.1, 1.25, 1.7, '#d9a063', 1)
    door(M, Fr, 3.25, 14.3, 2.6, 2.45, '#e9e8e2')
    fbox(M, Fr, 0.6, L - 0.6, 17.0, 17.14, 0.0, 1.3, 'metal', metal('#c9b846'), ())
    for k in range(3):
        u0 = 0.35 + 1.95 * k
        fbox(M, Fr, u0, u0 + 1.8, 17.4, 18.05, 0.04, 0.09, 'paint', paint('#b3262b'))
        K.text(M, Fr, ('ZESPÓŁ SZKOLNO-\nPRZEDSZKOLNY', 'SZKOŁA\nPODSTAWOWA', 'PRZEDSZKOLE\nSAMORZĄDOWE')[k],
               u0 + 0.06, u0 + 1.74, 17.45, 18.0, 0.092, 0.003, 'paint', paint('#ffffff'))
    Fr, L, mid, *_ = by(659.3, 700.8)
    for k in range(4):
        for z in (G, U):
            window(mesh(*mid), Fr, 2.4 + 4.1 * k, z, 1.9, 1.7, acc[k % 2], 2)
    # tall glazing of the left gable as seen from the street
    Fr, L, mid, *_ = by(636.7, 717.4)
    window(mesh(*mid), Fr, L / 2, 14.3, L - 0.5, 7.4, None, 2, 6, '#55585d')
    # south-east end of the classroom wing and the back walls
    for q in ((680.4, 666.9), (673.5, 679.0)):
        Fr, L, mid, *_ = by(*q)
        for k in range(max(1, int(L / 3.6))):
            u = L * (k + 0.5) / max(1, int(L / 3.6))
            for z in (G, U):
                window(mesh(*mid), Fr, u, z, 1.6, 1.7)
    # sports hall: tall slits on the end, door, paired high windows and a glazed lean-to along the long side
    Fr, L, mid, *_ = by(679.0, 723.2)
    window(mesh(*mid), Fr, 1.4, 15.6, 0.75, 6.2, None, 1, 4, '#55585d')
    door(mesh(*mid), Fr, 6.6, 14.1, 1.8, 2.2, '#4a5054')
    Fr, L, mid, *_ = by(671.9, 705.9)
    M = mesh(*mid)
    for c in (9.5, 21.2):
        for du in (-0.9, 0.9):
            window(M, Fr, c + du, 18.45, 1.0, 2.6, None, 1, 2, '#3f4448')
    u0, u1 = 3.0, L - 1.5
    q = [Fr(u0, 17.0, 2.6), Fr(u1, 17.0, 2.6), Fr(u1, 18.3, 0.0), Fr(u0, 18.3, 0.0)]
    M.face(q, 'metal', metal('#9fb4bd'))
    M.face(q[::-1], 'paint', paint('#c9cfd2'))
    for k in range(14):
        u = u0 + (u1 - u0) * k / 13
        M.tube([Fr(u, 17.02, 2.6), Fr(u, 18.32, 0.0)], 0.03, 'metal', metal('#e4e6e6'), seg=4)
    for k in range(6):
        u = u0 + (u1 - u0) * k / 5
        M.tube([Fr(u, ground(*Fr(u, 0, 2.5)[:2]), 2.5), Fr(u, 17.0, 2.5)], 0.05, 'metal', metal('#d8dadc'), seg=6)
    Fr, L, mid, *_ = by(694.6, 717.2)
    for k in range(7):
        window(mesh(*mid), Fr, L * (k + 0.5) / 7, 19.0, 1.1, 2.0, None, 1, 2)
    # white chimneys standing along the two roof ridges of the classroom wing
    a, b = (630.6, 706.9), (680.4, 671.9)
    for k in range(1, 8):
        x, n = (a[i] + (b[i] - a[i]) * k / 8 for i in (0, 1))
        box(x, n, 23.2, 25.55, 1.5, 0.75, '#dcdbd6', ang=-0.613)
        box(x, n, 25.55, 25.7, 1.7, 0.95, '#6f7174', ang=-0.613)
    for ring in (
        [(679.1, 676.6), (681.7, 680.7), (663.0, 693.9), (660.1, 689.9), (654.7, 693.8), (664.8, 708.0), (655.8, 714.4), (648.2, 713.8),
         (646.5, 720.9), (636.0, 719.1), (623.6, 697.9), (676.4, 660.7), (684.8, 672.6)],
        [(708.4, 707.9), (681.2, 727.1), (677.6, 718.7), (663.0, 693.9), (681.7, 680.7), (690.6, 682.8), (693.5, 680.8), (707.4, 700.5)]):
        COL.append({'t': 'poly', 'p': [list(p) for p in ring], 'h0': 12.0, 'h1': 24.0})


# ------------------------------------------------------------------ sports and play
def goal(x, n, ang, w=7.3, h=2.4):
    """ang = direction from the goal line into the pitch"""
    L = Local(x, n, ang)
    g = ground(x, n)
    for t in (-w / 2, w / 2):
        bar([L.p3(0, t, g - 0.2), L.p3(0, t, g + h), L.p3(-0.9, t, g + h), L.p3(-1.7, t, g)], 0.05, '#eeeeea')
        cyl_col(*L(0, t), 0.09, h)
    bar([L.p3(0, -w / 2, g + h), L.p3(0, w / 2, g + h)], 0.05, '#eeeeea')
    bar([L.p3(-1.7, -w / 2, g + 0.04), L.p3(-1.7, w / 2, g + 0.04)], 0.03, '#d0d2cf')
    for i in range(1, int(w / 0.6)):
        t = -w / 2 + i * 0.6
        bar([L.p3(-0.02, t, g + h), L.p3(-0.9, t, g + h), L.p3(-1.7, t, g + 0.05)], 0.006, '#c4c6c2', seg=3)


def pitch(x, n, ang, L_, W_, goals=True):
    F = Local(x, n, ang)
    a, b = L_ / 2, W_ / 2
    line([F(-a, -b), F(a, -b), F(a, b), F(-a, b), F(-a, -b)], 0.12)
    line([F(0, -b), F(0, b)], 0.12)
    r = min(9.15, W_ * 0.16)
    line([F(r * math.cos(k / 24 * 6.2832), r * math.sin(k / 24 * 6.2832)) for k in range(25)], 0.12)
    for s in (-1, 1):
        d, hw = min(16.5, L_ * 0.16), min(20.0, W_ * 0.34)
        line([F(s * a, -hw), F(s * (a - d), -hw), F(s * (a - d), hw), F(s * a, hw)], 0.12)
        if goals:
            goal(*F(s * a, 0), ang + (math.pi if s > 0 else 0), min(7.3, W_ * 0.22))


def hoop(x, n, ang):
    """ang = direction towards the court"""
    L = Local(x, n, ang)
    g = ground(x, n)
    bar([L.p3(-0.7, 0, g - 0.2), L.p3(-0.7, 0, g + 3.2), L.p3(0.1, 0, g + 3.3)], 0.07, '#3a4a5a')
    bx, bn = L(0.15, 0)
    box(bx, bn, g + 2.95, g + 4.0, 0.06, 1.8, '#e8e8e4', ang=ang)
    bar([L.p3(0.18 + 0.23 * (1 + math.cos(k / 12 * 6.2832)), 0.23 * math.sin(k / 12 * 6.2832), g + 3.05) for k in range(13)], 0.014, '#d8561e')
    cyl_col(*L(-0.7, 0), 0.1, 3.2)


def court(x, n, ang, L_, W_, hexc='#8d8f90'):
    F = Local(x, n, ang)
    a, b = L_ / 2, W_ / 2
    patch([F(-a - 1, -b - 1), F(a + 1, -b - 1), F(a + 1, b + 1), F(-a - 1, b + 1)], 'concrete_ground', hexc, 0.04)
    line([F(-a, -b), F(a, -b), F(a, b), F(-a, b), F(-a, -b)])
    line([F(0, -b), F(0, b)])
    line([F(1.8 * math.cos(k / 20 * 6.2832), 1.8 * math.sin(k / 20 * 6.2832)) for k in range(21)])
    for s in (-1, 1):
        line([F(s * a, -2.45), F(s * (a - 5.8), -2.45), F(s * (a - 5.8), 2.45), F(s * a, 2.45)])
        hoop(*F(s * (a - 0.9), 0), ang + (math.pi if s > 0 else 0))


WOOD = '#8a6238'


def swing(x, n, ang):
    L = Local(x, n, ang)
    g = ground(x, n)
    for s in (-1.7, 1.7):
        bar([L.p3(s, -0.9, g - 0.1), L.p3(s, 0, g + 2.3), L.p3(s, 0.9, g - 0.1)], 0.07, WOOD, 'wood_clean')
        cyl_col(*L(s, 0), 0.35, 2.3)
    bar([L.p3(-1.85, 0, g + 2.28), L.p3(1.85, 0, g + 2.28)], 0.08, WOOD, 'wood_clean')
    for s in (-0.75, 0.75):
        for e in (-0.22, 0.22):
            bar([L.p3(s + e, 0, g + 2.25), L.p3(s + e, 0, g + 0.55)], 0.009, '#77797c', seg=3)
        bx, bn = L(s, 0)
        box(bx, bn, g + 0.5, g + 0.56, 0.5, 0.2, '#b3262b', ang=ang)


def tower(x, n, ang):
    """play tower with a little gable roof and a slide"""
    L = Local(x, n, ang)
    g = ground(x, n)
    for a in (-0.7, 0.7):
        for b in (-0.7, 0.7):
            bar([L.p3(a, b, g - 0.1), L.p3(a, b, g + 2.7)], 0.06, WOOD, 'wood_clean')
    box(x, n, g + 1.15, g + 1.27, 1.5, 1.5, WOOD, 'wood_clean', ang)
    for b in (-0.72, 0.72):
        for z in (1.6, 1.95):
            bar([L.p3(-0.7, b, g + z), L.p3(0.7, b, g + z)], 0.035, WOOD, 'wood_clean')
    M = mesh(x, n)
    for s in (-1, 1):
        q = [L.p3(-0.95, s * 0.95, g + 2.6), L.p3(0.95, s * 0.95, g + 2.6), L.p3(0.95, 0, g + 3.25), L.p3(-0.95, 0, g + 3.25)]
        M.dface(q, 'paint', paint('#a8372e'))
    q = [L.p3(0.75, -0.3, g + 1.27), L.p3(2.9, -0.3, g + 0.35), L.p3(2.9, 0.3, g + 0.35), L.p3(0.75, 0.3, g + 1.27)]
    M.dface(q, 'metal', metal('#d8b42a'))
    for s in (-0.32, 0.32):
        bar([L.p3(0.75, s, g + 1.42), L.p3(2.95, s, g + 0.48)], 0.03, '#c0302a')
    for k in range(6):
        bar([L.p3(-0.75 - 0.12 * (5 - k), -0.3, g + 0.2 * k + 0.15), L.p3(-0.75 - 0.12 * (5 - k), 0.3, g + 0.2 * k + 0.15)], 0.03, WOOD, 'wood_clean')
    cyl_col(x, n, 0.95, 2.7)


def gazebo(x, n, ang, w, d):
    """wooden outdoor classroom with a red roof"""
    L = Local(x, n, ang)
    g = ground(x, n)
    for a in (-w / 2, 0.0, w / 2):
        for b in (-d / 2, d / 2):
            bar([L.p3(a, b, g - 0.2), L.p3(a, b, g + 2.4)], 0.09, WOOD, 'wood_clean')
            cyl_col(*L(a, b), 0.12, 2.4)
    M = mesh(x, n)
    for s in (-1, 1):
        M.dface([L.p3(-w / 2 - 0.4, s * (d / 2 + 0.5), g + 2.3), L.p3(w / 2 + 0.4, s * (d / 2 + 0.5), g + 2.3),
                 L.p3(w / 2 + 0.4, 0, g + 3.6), L.p3(-w / 2 - 0.4, 0, g + 3.6)], 'paint', paint('#7e342c'))


def conifer(x, n, h, r, hexc, fat=1.0):
    """dark evergreen of many small drooping blades: a slim column (fat > 1) or a cone (fat < 1)"""
    g = ground(x, n)
    M = mesh(x, n)
    base = col('paint', hexc)
    for i in range(int(520 * h * max(r, 0.6))):
        t = RNG.random()
        z = 0.12 + t * (h - 0.12)
        rr = r * (min(1.0, (1 - t) * 2.2) ** 0.7 * min(1.0, 0.55 + t * 4) if fat > 1 else (1 - t) * 1.1 + 0.05)
        a = RNG.random() * 6.2832
        d = rr * (0.62 + 0.45 * RNG.random())
        px, pn = x + d * math.cos(a), n + d * math.sin(a)
        tx, tn = -math.sin(a) * 0.055, math.cos(a) * 0.055
        up = 0.2 if fat > 1 else -0.08
        M.dface([(px - tx, pn - tn, g + z), (px + tx, pn + tn, g + z),
                 (px + 0.07 * math.cos(a), pn + 0.07 * math.sin(a), g + z + up)], 'paint', shade(base, 0.7 + 0.6 * RNG.random()))
    M.tube([(x, n, g), (x, n, g + h * (0.55 if fat > 1 else 0.3))], r * 0.45, 'paint', shade(base, 0.6), seg=7)
    cyl_col(x, n, r * 0.7, h)


def panel_fence(pts, h=1.5):
    white = '#f2f2ee'
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        k = max(1, int(round(L / 2.5)))
        P = lambda s, z: (a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L,
                          ground(a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L) + z)
        for i in range(k + 1):
            bar([P(L * i / k, -0.2), P(L * i / k, h + 0.06)], 0.045, white, seg=4)
        for i in range(k):
            for z in (0.16, h * 0.55, h - 0.06):
                bar([P(L * i / k, z), P(L * (i + 1) / k, z)], 0.022, white, seg=3)
        for i in range(int(L / 0.17)):
            s = 0.1 + 0.17 * i
            bar([P(s, 0.1), P(s, h)], 0.013, white, seg=3)
        o = (-(b[1] - a[1]) / L * 0.05, (b[0] - a[0]) / L * 0.05)
        COL.append({'t': 'poly', 'p': [[a[0] - o[0], a[1] - o[1]], [b[0] - o[0], b[1] - o[1]], [b[0] + o[0], b[1] + o[1]], [a[0] + o[0], a[1] + o[1]]],
                    'h0': round(min(ground(*a), ground(*b)) - 0.5, 2), 'h1': round(max(ground(*a), ground(*b)) + h, 2)})


def hydrant(x, n):
    g = ground(x, n)
    bar([(x, n, g - 0.1), (x, n, g + 0.8)], 0.11, '#c11f1c')
    bar([(x - 0.18, n, g + 0.55), (x + 0.18, n, g + 0.55)], 0.06, '#c11f1c')
    mesh(x, n).tube([(x, n, g + 0.8), (x, n, g + 0.92)], 0.13, 'paint', paint('#c11f1c'), seg=8, caps=True)
    cyl_col(x, n, 0.18, 0.9)


def bench(x, n, ang):
    L = Local(x, n, ang)
    g = ground(x, n)
    for z, b in ((0.45, 0.0), (0.45, 0.16), (0.45, -0.16), (0.72, -0.26), (0.9, -0.3)):
        bar([L.p3(-0.9, b, g + z), L.p3(0.9, b, g + z)], 0.04, '#7a4e2c', 'wood_clean', 4)
    for s in (-0.75, 0.75):
        bar([L.p3(s, -0.28, g), L.p3(s, -0.28, g + 0.92)], 0.03, '#2b2b2c')
        bar([L.p3(s, 0.18, g), L.p3(s, 0.18, g + 0.45)], 0.03, '#2b2b2c')
    cyl_col(x, n, 0.5, 0.6)


def lamp_globe(x, n, h=4.0):
    g = ground(x, n)
    bar([(x, n, g - 0.2), (x, n, g + h)], 0.06, '#8a8d90')
    mesh(x, n).tube([(x, n, g + h + d) for d in (0.0, 0.1, 0.24, 0.38, 0.46)], 0.2, 'paint', paint('#eeeae0'), seg=10, caps=True)
    cyl_col(x, n, 0.08, h)


def shelter(x, n, ang):
    """bus shelter, green steel frame and glass, open towards `ang`"""
    L = Local(x, n, ang)
    g = surface_h(x, n) + 0.06
    green = '#2f6b4a'
    for a, b in ((-0.7, -1.6), (-0.7, 1.6), (0.6, -1.6), (0.6, 1.6)):
        bar([L.p3(a, b, g - 0.2), L.p3(a, b, g + 2.35)], 0.04, green)
        cyl_col(*L(a, b), 0.07, 2.4)
    M = mesh(x, n)
    M.face([L.p3(-0.9, -1.85, g + 2.36), L.p3(0.85, -1.85, g + 2.45), L.p3(0.85, 1.85, g + 2.45), L.p3(-0.9, 1.85, g + 2.36)], 'metal', metal(green))
    M.face([L.p3(-0.9, -1.85, g + 2.3), L.p3(-0.9, 1.85, g + 2.3), L.p3(0.85, 1.85, g + 2.39), L.p3(0.85, -1.85, g + 2.39)], 'paint', paint('#c8ccc8'))
    for p, q in ((( -0.7, -1.6), (-0.7, 1.6)), ((-0.7, -1.6), (0.3, -1.6)), ((-0.7, 1.6), (0.3, 1.6))):
        for z in (0.35, 2.05):
            bar([L.p3(*p, g + z), L.p3(*q, g + z)], 0.025, green, seg=4)
        k = max(1, int(round(math.dist(p, q) / 1.0)))
        for i in range(1, k):
            bar([L.p3(p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k, g + 0.35),
                 L.p3(p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k, g + 2.05)], 0.018, green, seg=4)
    bench(*L(-0.4, 0), ang - math.pi / 2)
    # stop sign: blue square with the bus pictogram
    sx, sn = L(0.6, 2.4)
    bar([(sx, sn, g - 0.2), (sx, sn, g + 2.6)], 0.035, '#8f9497')
    box(sx, sn, g + 2.25, g + 2.95, 0.55, 0.05, '#1d5bb0', ang=ang)
    box(sx, sn, g + 2.45, g + 2.72, 0.4, 0.07, '#f2f2ee', ang=ang)
    box(sx, sn, g + 2.57, g + 2.68, 0.33, 0.09, '#1c2530', ang=ang)


def barrier(pts):
    """yellow U-shaped pedestrian barriers along the carriageway"""
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        k = max(1, int(L / 2.0))
        for i in range(k):
            p = [a[j] + (b[j] - a[j]) * (i + 0.04) / k for j in (0, 1)]
            q = [a[j] + (b[j] - a[j]) * (i + 0.96) / k for j in (0, 1)]
            gp, gq = surface_h(*p), surface_h(*q)
            bar([(p[0], p[1], gp - 0.1), (p[0], p[1], gp + 1.05), (q[0], q[1], gq + 1.05), (q[0], q[1], gq - 0.1)], 0.035, '#e8a81c')
            bar([(p[0], p[1], gp + 0.55), (q[0], q[1], gq + 0.55)], 0.025, '#e8a81c')
        COL.append({'t': 'poly', 'p': [[a[0], a[1]], [b[0], b[1]], [b[0] + 0.1, b[1] + 0.1], [a[0] + 0.1, a[1] + 0.1]],
                    'h0': round(ground(*a) - 0.5, 2), 'h1': round(ground(*a) + 1.05, 2)})


def flagpole(x, n, h, striped=False, flag=True):
    g = ground(x, n)
    bar([(x, n, g - 0.2), (x, n, g + h)], 0.06, '#e8e8e4')
    if striped:
        for k in range(int(h / 0.8)):
            mesh(x, n).tube([(x, n, g + 0.8 * k), (x, n, g + 0.8 * k + 0.4)], 0.066, 'paint', paint('#b3262b'), seg=8)
    if flag:
        for k, c in enumerate(('#f0efea', '#c4232e')):
            zt = g + h - 0.1 - 0.42 * k
            mesh(x, n).dface([(x + 0.06, n, zt - 0.42), (x + 1.25, n - 0.45, zt - 0.62), (x + 1.25, n - 0.45, zt - 0.2), (x + 0.06, n, zt)], 'paint', paint(c))
    cyl_col(x, n, 0.09, h)


def mast(x, n, z0, z1, w=0.45):
    """triangular lattice antenna mast from height z0 to z1 (absolute)"""
    legs = [(x + w * math.cos(k * 2.094), n + w * math.sin(k * 2.094)) for k in range(3)]
    top = [(x + 0.4 * (px - x), n + 0.4 * (pn - n)) for px, pn in legs]
    k_ = max(2, int((z1 - z0) / 0.7))
    at = lambda i, t: (legs[i][0] + (top[i][0] - legs[i][0]) * t, legs[i][1] + (top[i][1] - legs[i][1]) * t, z0 + (z1 - z0) * t)
    for i in range(3):
        bar([at(i, 0), at(i, 1)], 0.03, '#a9aeb2', seg=4)
        for k in range(k_):
            bar([at(i, k / k_), at((i + 1) % 3, (k + 1) / k_)], 0.012, '#a9aeb2', seg=3)
    bar([(x, n, z1), (x, n, z1 + 2.0)], 0.018, '#c4232e', seg=4)
    for dz, r in ((-0.3, 0.7), (-1.6, 0.5)):
        bar([(x - r, n, z1 + dz), (x + r, n, z1 + dz)], 0.015, '#d8dade', seg=4)
        for s in (-r, r):
            bar([(x + s, n, z1 + dz - 0.45), (x + s, n, z1 + dz + 0.45)], 0.02, '#e4e6e8', seg=4)


# ------------------------------------------------------------------ health centre on ul. Klasztorna
def health_site():
    """the building is surveyed (klasztorna_2980_9); Street View 03.2024 also shows a raised porch with stairs and a
    ramp with black railings, and cobbled perpendicular parking with a disabled bay"""
    F = Frame((304.66, 39.34), (282.21, 50.61))
    top, rail = 4.98, '#1d1d1f'
    low = lambda u, d: ground(*F(u, 0, d)[:2])
    pt = lambda u, z, d: F(u, z, d)
    M = mesh(*F(10, 0, 1)[:2])
    conc = col('concrete', '#aaa79e')
    fbox(M, F, 6.0, 15.6, low(10, 1.6) - 0.3, top, 0.0, 1.6, 'concrete', conc, ())
    for i in range(1, 9):                                        # stairs in front of the second door
        z = top - 0.18 * i
        if z <= low(13.7, 1.6 + 0.3 * i):
            break
        fbox(M, F, 12.6, 14.9, low(13.7, 1.6 + 0.3 * i) - 0.3, z, 1.6 + 0.3 * (i - 1), 1.6 + 0.3 * i, 'concrete', conc, ())
    u0, u1 = 15.6, 24.0                                          # ramp running down along the wall
    g1 = low(u1, 1.0) + 0.03
    q = [pt(u0, top, 0.05), pt(u0, top, 1.6), pt(u1, g1, 1.6), pt(u1, g1, 0.05)]
    M.dface(q, 'concrete', conc)
    M.dface([pt(u0, low(u0, 1.6) - 0.2, 1.6), pt(u1, g1 - 0.2, 1.6), pt(u1, g1, 1.6), pt(u0, top, 1.6)], 'concrete', conc)
    runs = [[(6.0, top, 1.55), (12.6, top, 1.55)], [(14.9, top, 1.55), (15.6, top, 1.55), (u1, g1, 1.55)],
            [(12.6, top, 1.6), (12.6, low(12.6, 3.0), 3.3)], [(14.9, top, 1.6), (14.9, low(14.9, 3.0), 3.3)]]
    for run in runs:
        for a, b in zip(run, run[1:]):
            k = max(1, int(math.dist((a[0], a[2]), (b[0], b[2])) / 1.3))
            for dz in (0.55, 1.05):
                bar([pt(a[0], a[1] + dz, a[2]), pt(b[0], b[1] + dz, b[2])], 0.028, rail, seg=4)
            for i in range(k + 1):
                u, z, d = (a[j] + (b[j] - a[j]) * i / k for j in range(3))
                bar([pt(u, z - 0.05, d), pt(u, z + 1.06, d)], 0.025, rail, seg=4)
    COL.append({'t': 'poly', 'p': [list(F(u, 0, d)[:2]) for u, d in ((6.0, 0.0), (6.0, 1.65), (24.0, 1.65), (24.0, 0.0))],
                'h0': 2.5, 'h1': 5.0})
    patch([F(u, 0, d)[:2] for u, d in ((-1.0, 8.5), (28.0, 8.5), (28.0, 13.8), (-1.0, 13.8))], 'paving', '#7d776e', 0.045)
    patch([F(u, 0, d)[:2] for u, d in ((-1.0, 6.4), (28.0, 6.4), (28.0, 8.4), (-1.0, 8.4))], 'paving', '#b4b0a8', 0.075)
    # disabled parking sign
    x, n = F(21.45, 0, 8.15)[:2]
    g = surface_h(x, n)
    bar([(x, n, g - 0.2), (x, n, g + 2.6)], 0.035, '#8f9497')
    fbox(M, F, 21.1, 21.8, g + 1.95, g + 2.65, 8.18, 8.22, 'paint', paint('#1d5bb0'), ())
    fbox(M, F, 21.12, 21.78, g + 1.6, g + 1.92, 8.18, 8.22, 'paint', paint('#eeeeea'), ())
    K.text(M, F, 'P', 21.2, 21.7, g + 2.05, g + 2.55, 8.222, 0.004, 'paint', paint('#ffffff'))


# ------------------------------------------------------------------ sites
def sites():
    # police antenna mast on the roof; thin aerial on the town hall
    mast(305.0, 167.5, 10.4, 19.5)
    bar([(327.5, 141.0, 10.5), (327.5, 141.0, 15.5)], 0.03, '#b9bdc0')
    # police: A-shaped pole of two concrete legs with a street-lamp arm, wires to the next pole
    foot = ((301.0, 149.8), (302.4, 148.5))
    g = ground(301.7, 149.15)
    head = (301.7, 149.15)
    for x, n in foot:
        bar([(x, n, g - 0.3), (head[0] + (x - head[0]) * 0.12, head[1] + (n - head[1]) * 0.12, g + 7.9)], 0.13, '#8d897f', 'concrete', 6)
        cyl_col(x, n, 0.18, 6.0)
    for z in (6.6, 7.5):
        bar([(301.3, 149.5, g + z), (302.1, 148.8, g + z)], 0.06, '#6f6b63', 'concrete', 4)
        for d in (-0.5, 0.5):
            bar([(301.7 + d * 0.7, 149.15 - d * 0.65, g + z + 0.1), (286.0 + d * 0.7, 152.6 - d * 0.65, 12.9 - 0.3 * (z < 7))], 0.008, '#222325', seg=3)
    bar([(301.6, 149.1, g + 6.9), (300.2, 147.9, g + 8.2), (299.5, 147.3, g + 8.25)], 0.05, '#8f9497')
    box(299.3, 147.1, g + 8.14, g + 8.32, 0.6, 0.28, '#6f7376', ang=0.7)
    # town hall: two brown posts under the entrance canopy, bay lines of the car park along ul. Ogrodowa
    for u in (10.85, 13.85):
        L = math.dist((320.8, 133.6), (344.5, 152.5))
        t = ((344.5 - 320.8) / L, (152.5 - 133.6) / L)
        x, n = 320.8 + t[0] * u + t[1] * 1.55, 133.6 + t[1] * u - t[0] * 1.55
        bar([(x, n, ground(x, n) - 0.2), (x, n, 6.56)], 0.08, '#6b4128', 'wood_clean')
        cyl_col(x, n, 0.1, 3.0)
    # worn asphalt car park with darker repairs, no painted bays
    A, B = (316.6, 130.2), (352.5, 158.8)
    u_ = Local(A[0], A[1], math.atan2(B[1] - A[1], B[0] - A[0]))
    L = math.dist(A, B)
    patch([u_(0, -4.4), u_(L, -4.4), u_(L, -17.5), u_(0, -17.5)], 'asphalt_worn', '#77767a', 0.045)
    for a, b, w, d in ((4.0, -8.0, 2.6, 1.7), (13.5, -13.6, 3.4, 1.2), (19.0, -7.2, 1.8, 2.3), (24.0, -12.0, 4.0, 1.9), (33.0, -8.8, 2.2, 1.4)):
        patch([u_(a, b), u_(a + w, b + 0.3), u_(a + w * 0.8, b - d), u_(a + 0.2, b - d * 0.9)], 'asphalt', '#4e4e52', 0.06, 0.5)
    # fire station: asphalt apron, dark columnar thujas and a spruce on the island
    patch([(85.9, 11.6), (66.7, 25.9), (72.5, 33.5), (79.0, 38.0), (85.0, 33.0), (89.5, 28.0), (87.4, 24.6), (84.6, 25.3), (81.7, 23.0), (79.2, 19.4), (80.6, 15.6), (83.0, 12.5)],
          'asphalt_worn', '#716f6e', 0.045)
    for x, n, h, r in ((83.8, 23.0, 5.6, 0.62), (83.6, 21.7, 6.4, 0.66)):
        conifer(x, n, h, r, '#1f3320', 1.4)
    # the yellow-green columns beside the entrance of Buzniczna 8, 3-4 m
    for x, n, h, r in ((82.9, 16.3, 3.8, 0.65), (84.5, 10.6, 3.5, 0.6), (86.0, 8.5, 3.3, 0.6), (87.2, 12.9, 3.2, 0.55),
                       (88.8, 9.6, 3.4, 0.6), (86.7, 15.0, 3.9, 0.8), (89.0, 15.4, 3.8, 0.85), (84.5, 18.0, 3.4, 0.65)):
        conifer(x, n, h, r, '#66751f', 1.4)
    conifer(86.0, 22.2, 4.6, 1.25, '#24382e', 0.75)
    # fire station: striped flagpole in the island, siren and small windows of the gates, ramp
    flagpole(87.0, 20.0, 13.0, striped=True, flag=False)
    fr = Frame((85.7, 11.3), (66.5, 25.6))
    M = mesh(76, 18)
    for c, w in ((12.4, 3.15), (16.8, 2.85), (21.25, 2.8)):
        for du in (-0.72, 0.0, 0.72):
            slab(M, fr, rect(c + du - 0.29, 6.72, c + du + 0.29, 7.02), -0.12, -0.08, 'paint', paint('#cfd0cc'))
            sheet(M, fr, rect(c + du - 0.25, 6.76, c + du + 0.25, 6.98), -0.075, 'glass', col('glass', '#2a3440'))
        slab(M, fr, rect(c - 0.35, 6.25, c + 0.35, 6.42), -0.12, -0.085, 'paint', paint('#e8e8e4'))
    slab(M, fr, rect(10.95, 4.66, 11.95, 6.9).difference(rect(11.03, 4.66, 11.87, 6.82)), -0.12, -0.075, 'paint', paint('#e8e8e4'))
    x, n = 76.2, 14.0
    bar([(x, n, 14.6), (x, n, 16.6)], 0.09, '#6a3a30')
    mesh(x, n).tube([(x, n, 16.6), (x, n, 16.95)], 0.38, 'metal', metal('#8a2a22'), seg=10, caps=True)
    bar([(70.5, 17.5, 15.2), (70.5, 17.5, 22.0)], 0.03, '#7a7d80')
    patch([(649.0, 757.2), (652.8, 761.3), (660.0, 754.0), (697.0, 729.5), (722.0, 713.0), (718.5, 707.5), (693.0, 724.0), (655.5, 749.0)],
          'asphalt_worn', '#77787a', 0.05)
    patch([(606.4, 697.2), (612.7, 701.6), (622.0, 705.5), (625.0, 701.0), (612.0, 693.0)], 'asphalt_worn', '#77787a', 0.05)
    patch([(636.0, 723.0), (648.0, 741.0), (656.0, 746.0), (668.0, 737.5), (665.0, 718.0), (658.0, 714.5), (647.0, 718.0)], 'paving', '#aaa59c', 0.04)
    # school: welded white panel fence along the road, gate leaves standing open, street lamps, globe lamps, hydrant
    for p in ([(596.0, 685.5), (606.3, 697.0)], [(612.8, 701.8), (625.0, 723.9), (648.8, 756.6)], [(653.0, 761.4), (668.0, 783.0)]):
        panel_fence(p)
    panel_fence([(649.6, 756.1), (652.3, 753.6)], 1.55)
    panel_fence([(652.8, 761.2), (655.5, 758.7)], 1.55)
    g = ground(651.5, 763.7)
    bar([(651.5, 763.7, g - 0.3), (651.5, 763.7, g + 9.0), (650.6, 763.0, g + 9.4)], 0.11, '#8f9497')
    box(650.4, 762.8, g + 9.3, g + 9.46, 0.55, 0.26, '#6f7376', ang=0.7)
    cyl_col(651.5, 763.7, 0.16, 6.0)
    for x, n in ((662.2, 760.9), (679.0, 756.3), (683.4, 749.7)):
        lamp_globe(x, n, 4.2)
    hydrant(649.7, 746.1)
    # school grounds on ul. Lagowska: courts, football pitch, play area, benches, lamps, bay lines
    court(738.0, 733.5, 0.0, 22.0, 14.0)
    court(765.5, 733.5, 0.0, 28.0, 15.0)
    pitch(736.8, 668.0, math.atan2(706.0 - 630.0, 761.6 - 712.0), 90.0, 45.0)
    swing(668.0, 779.0, 0.05)
    swing(693.0, 779.5, -0.05)
    tower(677.0, 776.0, 2.4)
    tower(703.0, 779.0, -0.6)
    gazebo(697.0, 771.5, -0.6, 8.5, 5.5)
    for x, n in ((668.0, 733.0), (673.5, 729.0), (679.0, 725.0), (661.0, 728.0)):
        bench(x, n, -0.6)
    for x, n in ((668.0, 737.0), (690.0, 722.0), (706.0, 711.0), (646.0, 736.0)):
        lamp_globe(x, n)
    t = Local(668.0, 746.5, -0.6)
    for k in range(16):
        line([t(2.6 * k, 0), t(2.6 * k, 4.6)])
    patch([t(-0.3, -0.2), t(39.3, -0.2), t(39.3, 4.9), t(-0.3, 4.9)], 'concrete_ground', '#9a9a96', 0.035)
    flagpole(652.0, 722.0, 7.0)
    # primary school on ul. Sienienskiego: play area behind the fence, court, field, car park
    swing(-99.0, 510.5, 0.75)
    swing(-92.5, 516.0, 0.75)
    tower(-105.0, 515.5, 2.2)
    for x, n in ((-97.0, 505.0), (-90.0, 511.0)):
        bench(x, n, 2.3)
    court(-90.5, 536.7, 0.77, 16.0, 11.0)
    pitch(-100.0, 568.5, -0.89, 36.0, 17.0)
    u = Local(-132.0, 560.5, -0.70)
    for k in range(13):
        line([u(2.6 * k, 0), u(2.6 * k, 4.8)])
    # bus stops on ul. Sienienskiego (OSM 14221316731/2) and the barriers in front of the school fence
    shelter(-266.6, 644.4, 3.99)
    barrier([(-120.7, 511.5), (-108.9, 501.7)])


def main():
    school()
    health_site()
    sites()
    tiles = {k: m for k, m in TILES.items() if m.tris}
    size = K.write_glb(os.path.join(ROOT, 'game/assets/facades_public_sites.glb'), tiles)
    json.dump(COL, open(os.path.join(ROOT, 'data/build/colliders_public_sites.json'), 'w'), separators=(',', ':'))
    F_engine.merge_and_register()
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools/merge_colliders.py')], check=True, stdout=subprocess.DEVNULL)
    print(f'public_sites: {sum(m.tris for m in tiles.values())} tris, {size / 1e6:.2f} MB, {len(COL)} colliders')


if __name__ == '__main__':
    main()

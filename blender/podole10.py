"""Podole 10 and its neighbourhood.  Run:
  Blender -b --factory-startup -P blender/podole10.py -- [export] [view,view,...]
views: gate, sw12, ne, od, yard, top, rear, house, gateclose  (renders to scratch dir or docs/ref with 'final')
"""
import sys, os, json, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib
import numpy as np
from mathutils import Vector

ROOT = lib.ROOT
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
random.seed(10)
lib.reset_scene()

NMPT = np.load(os.path.join(ROOT, 'data/build/nmpt.npy'))
DTMF = np.load(os.path.join(ROOT, 'data/build/dtm.npy'))
OSM = lib.osm_ways()
G = lib.ground
COL = []
COVERED = []

house = lib.Builder()     # Podole 10
yard = lib.Builder()      # outbuildings, canopy
neigh = lib.Builder()     # named neighbours
vill = lib.Builder()      # other buildings
fence = lib.Builder()     # walls, fences, gate posts
props = lib.Builder()


ROUTE = [(-4.6, 9.4), (-0.5, 6.2), (3.35, 3.85), (6.6, 0.95), (9.3, -3.2), (12.4, -9.5), (14.0, -15.0),
         (13.4, -22.0), (12.4, -30.0), (11.6, -37.0), (10.2, -43.5), (8.67, -48.48),
         (7.2, -53.2), (5.6, -60.0), (4.2, -68.5)]


def V3(p, h):
    return Vector((p[0], p[1], h))


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def along(a, b, s, off=0.0):
    """point at distance s from a towards b, offset `off` to the right-hand side"""
    L = math.dist(a, b)
    ux, un = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    return (a[0] + ux * s + un * off, a[1] + un * s - ux * off)


def heading(a, b):
    return math.atan2(b[1] - a[1], b[0] - a[0])


def bcol(poly, h0, h1):
    COL.append(lib.col_poly(poly, h0, h1))


def seg_col(a, b, r, h=1.8):
    g = min(G(*a), G(*b))
    COL.append(lib.col_seg(a, b, r, g - 0.5, max(G(*a), G(*b)) + h))


LOD2 = []
for b in json.load(open(os.path.join(ROOT, 'data/build/buildings_lod2.json'))):
    pts = [p for sf in b['surfaces'] for ring in sf['rings'] for p in ring]
    roofz = [p[2] for sf in b['surfaces'] if sf['type'] == 'roof' for ring in sf['rings'] for p in ring]
    cx, cn = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    if -90 < cx < 90 and -90 < cn < 100 and roofz:
        LOD2.append((cx, cn, min(roofz), max(roofz)))


def lod2(poly):
    """(eave h, ridge h) of the GUGiK LoD2 building matching this footprint, or None"""
    cx, cn = sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
    best = min(LOD2, key=lambda q: math.dist((cx, cn), q[:2]))
    return best[2:] if math.dist((cx, cn), best[:2]) < 3.5 else None


def heights(poly):
    """(p10, p50, p95) of surface height above terrain inside footprint (LiDAR NMPT-NMT)"""
    xs = [p[0] for p in poly]
    ns = [p[1] for p in poly]
    cx, cn = sum(xs) / len(xs), sum(ns) / len(ns)
    vals = []
    P = lib.ccw(poly)
    for x in range(int(min(xs)) - 1, int(max(xs)) + 2):
        for n in range(int(min(ns)) - 1, int(max(ns)) + 2):
            q = (cx + (x - cx) * 1.12, cn + (n - cn) * 1.12)
            inside = all((b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0]) > 0
                         for a, b in zip(P, P[1:] + P[:1]))
            if inside:
                vals.append(NMPT[900 - n, 900 + x] - DTMF[900 - n, 900 + x])
    if not vals:
        return (0, 0, 0)
    return tuple(float(v) for v in np.percentile(vals, [10, 50, 95]))


# ====================================================================== roofs with optional hips
def roof(B, r, h_eave, rise, hips=(False, False), over=0.45, over_g=0.25, mat='roof_metal', col='#8b2f2c',
         soffit='#6b4a38', gutter='#8a8a8a', wall_mat=None, wall_col=None, thick=0.11, gables=((), ()), edge=None):
    """ridge along r.U. hips = (at -u end, at +u end)"""
    k = rise / r.hv
    b = r.hv + over
    a0 = r.hu + (over if hips[0] else over_g)
    a1 = r.hu + (over if hips[1] else over_g)
    ez = h_eave - over * k + thick
    tz = h_eave + rise + thick
    r0 = -max(0.0, r.hu - r.hv) if hips[0] else -a0
    r1 = max(0.0, r.hu - r.hv) if hips[1] else a1
    c = [V3(r.pt(-a0, -b), ez), V3(r.pt(a1, -b), ez), V3(r.pt(a1, b), ez), V3(r.pt(-a0, b), ez)]
    R0, R1 = V3(r.pt(r0, 0), tz), V3(r.pt(r1, 0), tz)
    rc = lib.shade(col, 0.85)
    lib._roof_slab(B, [c[0], c[1], R1, R0], mat, col, thick, soffit, edge or soffit)
    lib._roof_slab(B, [c[2], c[3], R0, R1], mat, col, thick, soffit, edge or soffit)
    if hips[0]:
        lib._roof_slab(B, [c[3], c[0], R0], mat, col, thick, soffit, edge or soffit)
        B.tube([c[0], R0], 0.07, 'metal', rc)
        B.tube([c[3], R0], 0.07, 'metal', rc)
    if hips[1]:
        lib._roof_slab(B, [c[1], c[2], R1], mat, col, thick, soffit, edge or soffit)
        B.tube([c[1], R1], 0.07, 'metal', rc)
        B.tube([c[2], R1], 0.07, 'metal', rc)
    B.tube([R0 + Vector((0, 0, 0.03)), R1 + Vector((0, 0, 0.03))], 0.085, 'metal', rc)
    cs = r.corners()
    if wall_mat:
        for end, (i, j), ops in zip((1, 0), ((1, 2), (3, 0)), gables):
            if hips[end]:
                continue
            L = 2 * r.hv
            lib.wall(B, cs[i], cs[j], h_eave - 0.01, h_eave + rise, wall_mat, wall_col, ops, dirt=0,
                     base_h=h_eave - 3, top=lambda u, L=L: h_eave + rise * max(0.0, 1 - abs(u - L / 2) / (L / 2)))
    if gutter:
        z = ez - thick - 0.03
        o = 0.05
        lib.gutter(B, V3(r.pt(-a0, -b - o), z), V3(r.pt(a1, -b - o), z), gutter)
        lib.gutter(B, V3(r.pt(-a0, b + o), z), V3(r.pt(a1, b + o), z), gutter)
        if hips[0]:
            lib.gutter(B, V3(r.pt(-a0 - o, -b), z), V3(r.pt(-a0 - o, b), z), gutter)
        if hips[1]:
            lib.gutter(B, V3(r.pt(a1 + o, -b), z), V3(r.pt(a1 + o, b), z), gutter)
    return ez


# ====================================================================== PODOLE 10
def lantern(B, p, h, nrm):
    n = Vector((nrm[0], nrm[1], 0)).normalized()
    c = V3(p, h) + n * 0.17
    B.beam(V3(p, h + 0.12), c + Vector((0, 0, 0.16)), 0.02, 0.02, 'metal', '#1c1a18')
    B.box(p[0] + n.x * 0.015, p[1] + n.y * 0.015, h + 0.04, h + 0.2, 0.08, 0.08, 'metal', '#1c1a18')
    B.cyl(c + Vector((0, 0, -0.1)), c + Vector((0, 0, 0.09)), 0.055, 'glass_lit', '#f0d9a0', 6, r2=0.085)
    B.cyl(c + Vector((0, 0, 0.09)), c + Vector((0, 0, 0.17)), 0.12, 'metal', '#1c1a18', 6, r2=0.02)
    B.cyl(c + Vector((0, 0, -0.13)), c + Vector((0, 0, -0.1)), 0.06, 'metal', '#1c1a18', 6)


def antenna(B, x, n, h, size=1.0, ang=0.6):
    B.cyl((x, n, h), (x, n, h + 1.6 * size), 0.02, 'metal', '#9a9da0', 6)
    u = Vector((math.cos(ang), math.sin(ang), 0))
    w = Vector((-u.y, u.x, 0))
    top = Vector((x, n, h + 1.55 * size))
    B.beam(top - u * 0.55 * size, top + u * 0.55 * size, 0.02, 0.02, 'metal', '#b5b8bc')
    for i in range(7):
        c = top + u * (-0.55 + i * 0.18) * size
        B.beam(c - w * (0.22 - i * 0.012) * size, c + w * (0.22 - i * 0.012) * size, 0.01, 0.01, 'metal', '#b5b8bc')


def sat_dish(B, p, h, nrm, r=0.33):
    n = Vector((nrm[0], nrm[1], 0.35)).normalized()
    c = V3(p, h) + Vector((nrm[0], nrm[1], 0)).normalized() * 0.3
    u = n.orthogonal().normalized()
    w = n.cross(u)
    ring = [c + (u * math.cos(a) + w * math.sin(a)) * r for a in [2 * math.pi * i / 16 for i in range(16)]]
    back = c - n * 0.07
    for i in range(16):
        j = (i + 1) % 16
        B.face((back, ring[i], ring[j]), 'paint', '#d9d9d6', smooth=True)
        B.face((back - n * 0.005, ring[j], ring[i]), 'paint', '#b9b9b6', smooth=True)
    B.tube(ring + [ring[0]], 0.012, 'metal', '#aaaaaa', seg=4)
    B.tube([ring[12], c + n * 0.3], 0.008, 'metal', '#777777', seg=4)
    B.box((c + n * 0.3).x, (c + n * 0.3).y, c.z + n.z * 0.3 - 0.03, c.z + n.z * 0.3 + 0.03, 0.06, 0.06, 'metal', '#555555')
    B.tube([back, V3(p, h - 0.05)], 0.022, 'metal', '#888888', seg=5)


def balcony_rail(B, pts, h=0.93):
    """black wrought railing: straight bars and a row of rings under the top rail"""
    iron = '#1d1b1b'
    up = Vector((0, 0, 1))
    for p0, p1 in zip(pts, pts[1:]):
        L = (p1 - p0).length
        U = (p1 - p0) / L
        B.beam(p0 + up * h, p1 + up * h, 0.06, 0.04, 'metal', '#2b1d19', 0.008)
        B.beam(p0 + up * (h - 0.13), p1 + up * (h - 0.13), 0.022, 0.022, 'metal', iron)
        B.beam(p0 + up * 0.09, p1 + up * 0.09, 0.03, 0.022, 'metal', iron)
        n = max(1, int(round(L / 0.142)))
        for i in range(1, n):
            p = p0.lerp(p1, i / n)
            B.tube([p + up * 0.09, p + up * (h - 0.13)], 0.0095, 'metal', iron, seg=5, caps=False)
        k = max(1, int(round(L / 0.62)))
        for i in range(k):
            c = p0.lerp(p1, (i + 0.5) / k) + up * (h - 0.066)
            B.tube([c + U * 0.058 * math.cos(6.283 * j / 14) + up * 0.058 * math.sin(6.283 * j / 14) for j in range(14)],
                   0.009, 'metal', iron, seg=4, closed=True)
    for p in (pts[0], pts[1], pts[2], pts[-2], pts[-1]):
        B.beam(p, p + up * (h + 0.02), 0.045, 0.045, 'metal', iron, 0.006)


def house10():
    B = house
    COVERED.append(428443863)
    A, Bp, C, D = (22.3, -13.85), (16.1, -23.45), (23.7, -28.45), (30.2, -19.1)
    foot = [A, Bp, C, D]
    base = 3.45
    F = [3.65, 6.35, 9.05]        # floor levels
    FR = [3.2, 5.35, 8.35]        # recess entrance and balcony floors, measured on the owner's photos
    eave = 11.55
    wc, wm = '#cfd0ca', 'plaster'    # the low sun warms it: reads as dirty cream, about #cfc8ba, in game
    W, H = 1.0, 1.2
    nw_len = 11.3
    se_len = math.dist(C, D)
    ne_len = math.dist(D, A)
    wst = dict(frame='#ece9e0', surround=None, depth=0.14)

    def w(u, floor, ww=W, hh=H, **kw):
        s = dict(wst)
        s.update(kw)
        return lib.win(u, F[floor] + 0.88, ww, hh, **s)

    # NW (street) face (cadastral outline): flush part, protruding 3-window bay, recessed balcony corner
    nwA = lambda s, off=0.0: along(A, Bp, s, off)
    pu0, pu1, pd, rec = 3.3, 6.5, 0.75, -1.5
    bay_top = eave - 0.2
    lib.wall(B, A, nwA(pu0), 1.6, eave, wm, wc, [w(1.0, 0, 1.15, 1.2, curtain='lace'), w(1.0, 2, 1.15, 1.2, curtain='side')],
             base_h=base, dirt=0.45)
    bay = [nwA(pu0), nwA(pu0, pd), nwA(pu1, pd), nwA(pu1)]
    R0, R1 = nwA(pu1, rec), nwA(nw_len, rec)
    lib.wall(B, bay[0], bay[1], 1.6, bay_top, wm, wc, base_h=base, dirt=0.45)
    # the stair column: small square windows one above another
    lib.wall(B, bay[1], bay[2], 1.6, bay_top, wm, wc,
             [w(1.15, 0, 0.9, 1.0, curtain='blind', drop=0.55), w(1.15, 1, 0.9, 1.0, curtain='blind', drop=0.85),
              w(1.15, 2, 0.9, 1.0, curtain=None, mull=0)], base_h=base, dirt=0.45)
    lib.wall(B, bay[2], R0, 1.6, bay_top, wm, wc, base_h=base, dirt=0.45)
    lib.wall(B, R0, R1, 1.6, eave, wm, wc, [
        lib.door(0.55, FR[0], 1.0, 1.9, frame='#6a4a30', leaf='#6e4527', glazed=True),
        lib.win(2.9, FR[0] + 1.0, 0.8, 0.8, frame='#e6e2d8', grille=True, sill=True),
        lib.win(0.45, FR[1] + 0.05, 0.95, 2.2, frame='#eeebe2', curtain='lace', sill=False, transom=0.24, mull=0),
        lib.win(2.4, FR[1] + 0.9, 1.25, 1.35, frame='#eeebe2', curtain='side'),
        lib.win(0.45, FR[2] + 0.05, 0.95, 2.2, frame='#eeebe2', curtain='lace', sill=False, transom=0.24, mull=0),
        lib.win(2.4, FR[2] + 0.9, 1.25, 1.35, frame='#eeebe2', curtain='blind', drop=0.3),
    ], base_h=base, dirt=0.45)
    # SW face
    lib.wall(B, R1, C, 1.6, eave, wm, wc, [
        lib.win(0.7, FR[1] + 0.05, 0.95, 2.2, frame='#eeebe2', curtain='side', sill=False, transom=0.24, mull=0),
        lib.win(0.7, FR[2] + 0.05, 0.95, 2.2, frame='#eeebe2', curtain='lace', sill=False, transom=0.24, mull=0),
        lib.win(1.0, FR[0] + 0.9, 1.2, 1.1, frame='#eeebe2', curtain='blind'),
        lib.win(4.9, FR[1] + 0.9, 1.3, 1.35, curtain='lace', **wst), lib.win(4.9, FR[2] + 0.9, 1.3, 1.35, curtain='side', **wst),
        lib.win(6.8, FR[1] + 0.9, 0.6, 0.9, **wst), lib.win(6.8, FR[2] + 0.9, 0.6, 0.9, curtain='blind', **wst),
    ], base_h=2.5, dirt=0.45)
    lib.wall(B, C, D, 1.6, eave, wm, wc, [w(6.3, 0, curtain='lace'), w(6.1, 1, 1.5, 1.35, curtain='side'), w(8.9, 1, 0.8, 1.0),
               w(6.1, 2, 1.5, 1.35, curtain='blind'), w(8.9, 2, 0.8, 1.0, curtain='lace')]
             + [w(2.6, 1, 1.4, 1.35, curtain='lace'), w(2.6, 2, 0.8, 1.0)], base_h=2.5, dirt=0.4)
    lib.wall(B, D, A, 1.6, eave, wm, wc, [w(u, f, curtain=('lace', None, 'side')[f])
                                          for u in (1.3, 4.1, 6.8) for f in (1, 2)]
             + [w(1.3, 0), w(6.8, 0)], base_h=4.0, dirt=0.4)
    # plinth
    for a, b in ((A, nwA(pu0)), (bay[0], bay[1]), (bay[1], bay[2]), (bay[2], R0), (R1, C), (C, D), (D, A)):
        fr = lib._Frame(a, b)
        fr.box(B, -0.035, fr.L + 0.035, 1.6, base + 0.32, 0, 0.035, 'concrete', '#948a7c', 0.008)
    fr = lib._Frame(R0, R1)
    fr.box(B, -0.02, 0.5, 1.6, base + 0.32, 0, 0.035, 'concrete', '#948a7c', 0.008)
    fr.box(B, 1.62, fr.L + 0.02, 1.6, base + 0.32, 0, 0.035, 'concrete', '#948a7c', 0.008)
    # rain streaks / grime below sills and balconies (thin darker films)
    for a, b, us in ((A, nwA(pu0), (1.5,)), (bay[1], bay[2], (2.1,)), (R1, C, (1.6, 5.1, 7.25))):
        fr = lib._Frame(a, b)
        for u in us:
            for fl in (0, 1, 2):
                for du in (-0.42, 0.42):
                    z1 = F[fl] + 0.84
                    ln = 0.5 + 0.35 * random.random()
                    fr.rect(B, u + du - 0.035, u + du + 0.01, z1 - ln, z1, 0.004, wm, lib.shade(wc, 0.86))
    for u in (1.2, 5.6):
        fr = lib._Frame(R1, C)
        fr.box(B, u, u + 0.7, 2.75, 3.15, 0.03, 0.05, 'glass', '#1d2226')
        fr.box(B, u - 0.04, u + 0.74, 3.15, 3.2, 0.03, 0.065, 'concrete', '#8f877b')
        for k in range(1, 5):
            B.cyl(fr(u + k * 0.14, 2.75, 0.065), fr(u + k * 0.14, 3.15, 0.065), 0.007, 'metal', '#24201d', 4)
    # entrance: small landing and steps under the balconies
    n_nw = (-0.83, 0.56)
    d0 = nwA(pu1 + 1.05, rec + 0.45)
    B.box(d0[0], d0[1], base - 0.8, FR[0] - 0.02, 1.6, 0.9, 'concrete', '#8e8981', heading(A, Bp), 0.02)
    lib.steps(B, nwA(pu1 + 1.05, rec + 1.5), (-n_nw[0], -n_nw[1]), 1.5, base - 0.6, FR[0] - 0.02, col='#8e8981', tread=0.3)
    # balconies on floors 1, 2: out past the street face, round the corner and along the rear (SW) face
    s_len = 4.7
    p1 = nwA(pu1, 1.2)
    c_out = nwA(nw_len + 0.9, 1.2)
    q1 = along(R1, C, -0.4, 1.45)
    p4 = along(R1, C, s_len, 1.45)
    p5 = along(R1, C, s_len)
    for lvl in (1, 2):
        h = FR[lvl]
        poly = [R0, p1, c_out, q1, p4, p5, R1]
        B.prism(poly, h - 0.17, h, 'concrete', '#a9a397', bottom=True)
        for a, b in ((p1, c_out), (c_out, q1), (q1, p4), (p4, p5)):
            B.beam(V3(a, h - 0.035), V3(b, h - 0.035), 0.035, 0.08, 'concrete', '#66493c')
        bow = [along(R1, C, -0.4 + (s_len + 0.35) * i / 5, 1.38 + 0.12 * math.sin(math.pi * i / 5)) for i in range(6)]
        rail = [V3(nwA(pu1 + 0.04, 1.13), h), V3(nwA(nw_len + 0.86, 1.13), h)] + [V3(q, h) for q in bow] + [V3(along(R1, C, s_len - 0.05, 0.02), h)]
        balcony_rail(B, rail)
    # post carrying the balconies at the corner
    q = (16.9, -23.65)
    B.box(q[0], q[1], G(*q) - 0.3, FR[1] - 0.17, 0.16, 0.16, 'concrete', '#b4aea2', heading(A, Bp), 0.015)
    B.box(q[0], q[1], FR[1], FR[2] - 0.17, 0.14, 0.14, 'concrete', '#b4aea2', heading(A, Bp), 0.015)
    lib.downpipe(B, V3((q[0] - 0.12, q[1]), FR[1] - 0.2), (q[0] - 0.12, q[1]), G(*q), '#6e3a2a', 0.045)
    COL.append(lib.col_cyl(q, 0.12, G(*q) - 0.3, FR[1]))
    # things on balconies
    q = nwA(nw_len - 0.6, -0.7)
    B.box(q[0], q[1], FR[1], FR[1] + 0.45, 0.5, 0.35, 'paint', '#3f6e8c', heading(A, Bp), 0.03)
    # roof: weathered grey-brown tiles; main roof (gable to the NE, hip to the SW as in LoD2) ...
    rc = lib.Rect.fit(foot)
    hipm = rc.pt(-rc.hu, 0)[1] < rc.pt(rc.hu, 0)[1]
    rise, over = 2.25, 0.6
    tile, tc, sof, fas = 'roof_tile_old', '#8d7969', '#8b7a6c', '#56302a'
    roof(B, rc, eave, rise, hips=(hipm, not hipm), over=over, over_g=0.35, mat=tile, col=tc, soffit=sof, edge=fas,
         gutter='#573027', wall_mat=wm, wall_col=wc, thick=0.13)
    # ... plus the lower separate section over the stair bay
    zf, zb, of, ob = eave - 0.5, eave + 0.45, pd + 0.45, -0.35
    u0, u1 = pu0 - 0.35, pu1 + 0.3
    q = [V3(nwA(u0, of), zf), V3(nwA(u1, of), zf), V3(nwA(u1, ob), zb), V3(nwA(u0, ob), zb)]
    if (q[1] - q[0]).cross(q[3] - q[0]).z < 0:
        q = [q[1], q[0], q[3], q[2]]
    lib._roof_slab(B, q, tile, tc, 0.11, sof, fas)
    lib.gutter(B, V3(nwA(u0, of + 0.04), zf - 0.14), V3(nwA(u1, of + 0.04), zf - 0.14), '#573027')
    for u in (pu0, pu1):
        tri = [V3(nwA(u, 0), bay_top), V3(nwA(u, pd), bay_top), V3(nwA(u, pd), eave - 0.17), V3(nwA(u, 0), eave + 0.1)]
        B.face(tri, wm, wc)
        B.face(tri[::-1], wm, wc)
    fr = lib._Frame(bay[1], bay[2])
    fr.rect(B, 0, fr.L, bay_top, eave - 0.17, 0, wm, wc)
    # downpipes
    for top, wallp in ((nwA(0.15, 0.8), nwA(0.15, 0.07)), (nwA(pu0 - 0.1, 0.8), nwA(pu0 - 0.1, 0.09)),
                       (along(C, D, 0.2, 0.55), along(C, D, 0.2, 0.08))):
        lib.downpipe(B, V3(top, eave - 0.18), wallp, G(*wallp), '#573027', 0.05)
    # chimneys
    for (u, v, top, pipe) in ((3.0, 2.4, 14.9, 1.0), (7.6, 6.0, 14.4, 0)):
        inward = (0.83, -0.56)
        q = along(A, Bp, u)
        q = (q[0] + inward[0] * v, q[1] + inward[1] * v)
        lib.chimney(B, q[0], q[1], eave, top, 0.55, 0.55, 'plaster', '#b9b0a2', heading(A, Bp), True, pipe)
    antenna(B, *along(A, Bp, 6.0, -4.0), 13.2, 1.0)
    q = along(R1, C, 6.2)
    sat_dish(B, q, FR[2] + 1.6, (-0.56, -0.83))
    lantern(B, nwA(pu1 + 0.25, rec), FR[0] + 1.65, n_nw)
    lantern(B, along(R1, C, 2.2), FR[0] + 1.6, (-0.56, -0.83))
    # meter box, cables, house number plate
    q = nwA(1.0, 0.04)
    B.box(q[0], q[1], 4.6, 5.1, 0.38, 0.08, 'metal', '#8f9296', heading(A, Bp), 0.01)
    B.tube([V3(nwA(1.0, 0.02), 5.1), V3(nwA(1.0, 0.02), 10.6), V3(nwA(2.4, 0.02), 11.0)], 0.012, 'rubber', '#222222', seg=4)
    q = nwA(pu1 + 0.25, rec + 0.02)
    B.box(q[0], q[1], FR[0] + 1.4, FR[0] + 1.6, 0.3, 0.02, 'paint', '#1d3f8a', heading(A, Bp))
    bcol([A, bay[0], bay[1], bay[2], R0, R1, C, D], 1.0, 14.0)

    # ---- single storey annex along the SE face (roof ~5.6 m a.s.l.-220, LiDAR)
    r = lib.Rect.fit(foot)
    # house-local: ax along SW->NE, ay outwards to SE
    ax = Vector((A[0] - Bp[0], A[1] - Bp[1], 0)).normalized()
    ay = Vector((ax.y, -ax.x, 0))
    org = Vector((C[0], C[1], 0))

    def hp(a, o):
        p = org + ax * a + ay * o
        return (p.x, p.y)
    anx = [hp(1.8, 0.0), hp(1.8, 2.8), hp(9.0, 2.8), hp(9.0, 0.0)]
    an = lib.ccw(anx)
    g = min(G(*p) for p in an)
    he = 4.85
    lib.wall(B, anx[0], anx[1], g - 0.8, he, 'plaster', '#cfc5b2',
             [lib.door(1.2, g + 0.15, 1.0, 2.05, leaf='#5c3b25')], base_h=g)
    lib.wall(B, anx[1], anx[2], g - 0.8, he, 'plaster', '#cfc5b2',
             [lib.win(0.8, g + 1.05, 1.2, 1.0, curtain=None, frame='#6a4a30'),
              lib.win(3.0, g + 1.05, 1.2, 1.0, curtain='lace', frame='#e8e4da'),
              lib.door(5.4, g + 0.3, 0.95, 2.05, leaf='#4e3524')], base_h=g)
    lib.wall(B, anx[2], anx[3], g - 0.8, he, 'plaster', '#cfc5b2',
             [lib.win(1.6, 3.6, 1.0, 0.9, frame='#6a4a30')], base_h=G(*hp(9.0, 2)))
    rr = lib.Rect.fit(anx)
    low = '-v' if ((rr.pt(0, -rr.hv)[0] - hp(5.6, 2.1)[0]) * ay.x + (rr.pt(0, -rr.hv)[1] - hp(5.6, 2.1)[1]) * ay.y) > 0 else '+v'
    lib.shed_roof(B, rr, he + 0.05, he + 0.85, low, over=0.3, mat='roof_metal', col='#6d4034', thick=0.07,
                  wall_mat='plaster', wall_col='#cfc5b2', gutter_col='#573027')
    lib.chimney(B, *hp(7.0, 1.2), he, he + 1.6, 0.38, 0.38, 'brick_red', None, heading(Bp, A))
    bcol(an, g - 1, he + 0.8)
    # small outbuilding at the south corner (cadastral record 2924/3.2)
    k = [(24.8, -29.0), (22.0, -33.2), (24.9, -35.3), (27.7, -31.0)]
    gk = min(G(*p) for p in k)
    white = '#e6e4dd'
    lib.wall(B, k[0], k[1], gk - 0.8, gk + 2.35, 'plaster', white,
             [lib.win(0.7, gk + 0.95, 0.75, 0.75, frame='#6a3b2a', curtain=None, mull=1)], base_h=gk, dirt=0.4)
    lib.wall(B, k[1], k[2], gk - 0.8, gk + 2.35, 'plaster', white,
             [lib.door(1.0, gk + 0.1, 0.95, 1.95, leaf='#5c3b25', leaf_mat='wood_planks', panels=1)], base_h=gk, dirt=0.4)
    lib.wall(B, k[2], k[3], gk - 0.8, gk + 2.35, 'plaster', white, base_h=gk, dirt=0.4)
    hose = along(k[0], k[1], 2.4, 0.07)
    U_ = Vector((k[1][0] - k[0][0], k[1][1] - k[0][1], 0)).normalized()
    for rr in (0.26, 0.23, 0.2):
        B.tube([V3(hose, gk + 1.35) + U_ * rr * math.cos(6.283 * i / 16) + Vector((0, 0, rr * math.sin(6.283 * i / 16))) for i in range(16)],
               0.022, 'rubber', '#2b4a38', seg=5, closed=True)
    kr = lib.Rect.fit(k)
    lib.shed_roof(B, kr, gk + 2.4, gk + 2.95, '-v' if _low_is_minus(k, Vector((-0.55, -0.83, 0))) else '+v', over=0.25,
                  mat='roof_metal', col='#7c3b32', thick=0.05, wall_mat='plaster', wall_col='#e6e4dd')
    bcol(k, gk - 1, gk + 2.9)
    return foot


# ====================================================================== wrought iron
IRON = '#35302c'


class Plane:
    """vertical plane: s along from p0 towards p1, z above ground, d towards street"""

    def __init__(self, p0, p1, base):
        self.p0, self.p1 = p0, p1
        self.L = math.dist(p0, p1)
        self.U = Vector((p1[0] - p0[0], p1[1] - p0[1], 0)) / self.L
        self.N = Vector((-self.U.y, self.U.x, 0))
        self.o = Vector((p0[0], p0[1], base))

    def __call__(self, s, z, d=0.0):
        return self.o + self.U * s + self.N * d + Vector((0, 0, z))


def flat(B, P, pts, r=0.008, seg=4, d=0.0, col=IRON):
    B.tube([P(s, z, d) for s, z in pts], r, 'metal', col, seg=seg, caps=False, )


def curl(cx, cz, R, a_end, turns, ccw, n=16, rmin=0.28):
    """spiral ending on the circle (cx,cz,R) at angle a_end, having wound `turns` from the inside"""
    out = []
    for i in range(n + 1):
        t = i / n
        a = a_end - (1 - t) * turns * 2 * math.pi * (1 if ccw else -1)
        rr = R * (rmin + (1 - rmin) * t)
        out.append((cx + rr * math.cos(a), cz + rr * math.sin(a)))
    return out


def c_scroll(B, P, cs, cz, w, h, flip=False, r=0.008, rot=False):
    R = min(w / 2, h / 4)
    top = curl(0, h / 2 - R, R, math.pi, 1.2, True)
    bot = curl(0, -(h / 2 - R), R, math.pi, 1.2, False)[::-1]
    belly = [(-R - math.sin(math.pi * i / 6) * max(0, w / 2 - R), (h / 2 - R) * (1 - 2 * i / 6)) for i in range(1, 6)]
    pts = top + belly + bot
    pts = [(-a if flip else a, b) for a, b in pts]
    if rot:
        pts = [(b, a) for a, b in pts]
    flat(B, P, [(cs + a, cz + b) for a, b in pts], r)


def s_scroll(B, P, cs, cz, w, h, flip=False, r=0.008, rot=False):
    R = min(w / 2.6, h / 3.4)
    top = curl(w / 2 - R, h / 2 - R, R, math.pi / 2, 1.15, False)
    bot = curl(-(w / 2 - R), -(h / 2 - R), R, -math.pi / 2, 1.15, False)[::-1]
    mid = [(w / 2 - R, h / 2), (w * 0.08, h * 0.42), (0, 0), (-w * 0.08, -h * 0.42), (-(w / 2 - R), -h / 2)]
    top = curl(w / 2 - R, h / 2 - R, R, math.pi / 2, 1.1, True)
    bot = curl(-(w / 2 - R), -(h / 2 - R), R, -math.pi / 2, 1.1, True)[::-1]
    pts = top + mid[1:-1] + bot
    pts = [(-a if flip else a, b) for a, b in pts]
    if rot:
        pts = [(b, a) for a, b in pts]
    flat(B, P, [(cs + a, cz + b) for a, b in pts], r)


def spear(B, P, s, z):
    c = P(s, z)
    B.cyl(c, c + Vector((0, 0, 0.015)), 0.017, 'metal', IRON, 6, caps=False)
    a = c + Vector((0, 0, 0.015))
    mid = c + Vector((0, 0, 0.05))
    tip = c + Vector((0, 0, 0.13))
    ring = [mid + P.U * 0.028, mid + P.N * 0.009, mid - P.U * 0.028, mid - P.N * 0.009]
    for i in range(4):
        j = (i + 1) % 4
        B.face((a, ring[j], ring[i]), 'metal', IRON)
        B.face((ring[i], ring[j], tip), 'metal', IRON)


def twist(B, P, s, z, h=0.16, R=0.028):
    for k in range(4):
        pts = []
        for i in range(11):
            t = i / 10
            a = k * math.pi / 2 + t * math.pi * 1.3
            rr = R * math.sin(math.pi * t) + 0.006
            pts.append(P(s + rr * math.cos(a), z + h * t, rr * math.sin(a)))
        B.tube(pts, 0.0055, 'metal', IRON, seg=3, caps=False)
    for zz in (z, z + h):
        B.cyl(P(s, zz - 0.012), P(s, zz + 0.012), 0.017, 'metal', IRON, 6)


def lyre(B, P, s, z0, z1):
    zc = (z0 + z1) / 2
    h = z1 - z0
    for flip in (False, True):
        sgn = -1 if flip else 1
        c_scroll(B, P, s + sgn * 0.09, zc + h * 0.25, 0.15, h * 0.52, flip, 0.0095)
        c_scroll(B, P, s + sgn * 0.09, zc - h * 0.25, 0.15, h * 0.52, flip, 0.0095)
    B.cyl(P(s, zc - 0.028), P(s, zc + 0.028), 0.028, 'metal', IRON, 8)
    for zz in (z0 + 0.01, z1 - 0.01):
        B.cyl(P(s, zz - 0.015), P(s, zz + 0.015), 0.019, 'metal', IRON, 6)


def iron_panel(B, P, s0, s1, top, nlyre=3, stiles=True):
    """top(s) = height of the upper scroll rail"""
    W = s1 - s0
    zb = 0.13
    if stiles:
        for s in (s0 + 0.022, s1 - 0.022):
            B.beam(P(s, 0.07), P(s, top(s) + 0.02), 0.042, 0.042, 'metal', IRON, 0.005)
            spear(B, P, s, top(s) + 0.02)
    for z in (zb, 0.27, 0.56, 0.68):
        B.beam(P(s0, z), P(s1, z), 0.012 if z == 0.56 else 0.016, 0.032, 'metal', IRON, 0.003)
    n = 12
    for off in (0.0, -0.175):
        pts = [P(s0 + W * i / n, top(s0 + W * i / n) + off) for i in range(n + 1)]
        for a, b in zip(pts, pts[1:]):
            B.beam(a, b, 0.016, 0.03, 'metal', IRON, 0.003)
    nb = max(2, int(round(W / 0.118)))
    dx = W / nb
    lys = [s0 + dx * round((k + 0.5) * nb / nlyre) for k in range(nlyre)] if nlyre else []
    for i in range(1, nb):
        s = s0 + i * dx
        t = top(s)
        ly = any(abs(s - q) < dx * 0.45 for q in lys)
        extra = 0.13 if i % 2 == 0 else 0.055
        if ly:
            B.beam(P(s, zb), P(s, 0.68), 0.014, 0.014, 'metal', IRON)
            B.beam(P(s, t - 0.175), P(s, t + extra), 0.014, 0.014, 'metal', IRON)
            B.beam(P(s, 0.68), P(s, t - 0.175), 0.011, 0.011, 'metal', IRON)
            lyre(B, P, s, 0.71, t - 0.2)
        else:
            near = any(abs(s - q) < dx * 1.3 for q in lys)
            if near:
                B.beam(P(s, zb), P(s, 0.68), 0.012, 0.012, 'metal', IRON)
                B.beam(P(s, t - 0.175), P(s, t + extra), 0.012, 0.012, 'metal', IRON)
            else:
                B.beam(P(s, zb), P(s, t + extra), 0.012, 0.012, 'metal', IRON)
            if not near and i % 2 == 1:
                twist(B, P, s, 0.93, 0.15, 0.024)
        spear(B, P, s, t + extra)
    # scroll band between the two upper rails
    ns = max(2, int(round(W / 0.19)))
    for i in range(ns):
        s = s0 + W * (i + 0.5) / ns
        s_scroll(B, P, s, top(s) - 0.0875, 0.152, W / ns * 0.96, i % 2 == 1, 0.0075, rot=True)
    # low band: C scrolls
    ns = max(2, int(round(W / 0.165)))
    for i in range(ns):
        s = s0 + W * (i + 0.5) / ns
        c_scroll(B, P, s, 0.62, 0.11, W / ns * 0.9, i % 2 == 0, 0.0065, rot=True)


def post(B, p, h, s=0.095, col='#2e2826'):
    g = G(*p)
    a = heading(GR, GL)
    B.box(p[0], p[1], g - 0.3, g + h, s, s, 'metal', col, a, 0.008)
    B.box(p[0], p[1], g + h, g + h + 0.025, s + 0.04, s + 0.04, 'metal', col, a, 0.006)
    top = Vector((p[0], p[1], g + h + 0.085))
    u = Vector((math.cos(a), math.sin(a), 0)) * (s + 0.02) / 2
    w = Vector((-u.y, u.x, 0))
    base = Vector((p[0], p[1], g + h + 0.025))
    q = [base - u - w, base + u - w, base + u + w, base - u + w]
    for i in range(4):
        B.face((q[i], q[(i + 1) % 4], top), 'metal', col)
    COL.append(lib.col_cyl(p, s * 0.7, g - 0.3, g + h))


# main gate (R = SW post by the wall, L = NE post), wicket and fixed panel to the NE
GR = (-1.72, 4.6)
GL = (0.77, 7.79)
GU = ((GL[0] - GR[0]) / math.dist(GR, GL), (GL[1] - GR[1]) / math.dist(GR, GL))
WK = (GL[0] + GU[0] * 1.3, GL[1] + GU[1] * 1.3)
FX = (WK[0] + GU[0] * 0.55, WK[1] + GU[1] * 0.55)

gate_nodes = []


FONT = {   # stroke lettering on a 1 x 2 grid (x 0..1, y 0..2)
    'P': [[(0, 0), (0, 2), (1, 2), (1, 1), (0, 1)]], 'O': [[(0, 0), (0, 2), (1, 2), (1, 0), (0, 0)]],
    'D': [[(0, 0), (0, 2), (.65, 2), (1, 1.5), (1, .5), (.65, 0), (0, 0)]], 'L': [[(0, 2), (0, 0), (1, 0)]],
    'N': [[(0, 0), (0, 2), (1, 0), (1, 2)]], 'E': [[(1, 2), (0, 2), (0, 0), (1, 0)], [(0, 1), (.8, 1)]], 'A': [[(0, 0), (.5, 2), (1, 0)], [(.2, .75), (.8, .75)]],
    '1': [[(.1, 1.55), (.6, 2), (.6, 0)]], '0': [[(0, .35), (0, 1.65), (.3, 2), (.7, 2), (1, 1.65), (1, .35), (.7, 0),
                                               (.3, 0), (0, .35)]]}


def street_plate(B, P, s, z=1.24, w=0.19, h=0.27):
    """enamel street plate, centre at s; the viewer on the street reads towards decreasing s"""
    B.obox(P(s - w / 2, z, 0.012), P.U * w, P.N * 0.022, (0, 0, h), 'paint', '#17378c', 0.004)
    B.obox(P(s - w / 2 + 0.009, z + 0.009, 0.034), P.U * (w - 0.018), P.N * 0.002, (0, 0, h - 0.018), 'paint', '#d9dce0')
    B.obox(P(s - w / 2 + 0.015, z + 0.015, 0.036), P.U * (w - 0.030), P.N * 0.002, (0, 0, h - 0.030), 'paint', '#2352b4')

    def text(word, cw, ch, gap, base, stroke):
        x = -(len(word) * cw + (len(word) - 1) * gap) / 2
        for c in word:
            for line in FONT[c]:
                for (ax, ay), (bx, by) in zip(line, line[1:]):
                    B.beam(P(s - x - ax * cw, base + ay * ch / 2, 0.039), P(s - x - bx * cw, base + by * ch / 2, 0.039),
                           0.002, stroke, 'paint', '#eef0f2')
            x += cw + gap
    k = w / 0.19
    text('PODOLE', 0.0185 * k, 0.042 * k, 0.0056 * k, z + 0.190 * h / 0.27, 0.0042)
    text('10', 0.050 * k, 0.120 * k, 0.022 * k, z + 0.042 * h / 0.27, 0.013 * k)
    for ds in (-w / 2 + 0.024, w / 2 - 0.024):          # screw heads
        B.cyl(P(s + ds, z + 0.024, 0.036), P(s + ds, z + 0.024, 0.044), 0.006, 'metal', '#b9bcc0', 8)


def gate():
    g = G(*lerp(GR, GL, 0.5)) - 0.0
    # P runs R -> L; N = left of travel. travel R->L heads NE so left = NW = street.
    P = Plane(GR, GL, g)
    W = P.L
    top = lambda s: 1.50 + 0.27 * math.sin(math.pi * min(max(s / W, 0), 1))
    for name, s0, s1, hinge in (('gate_R', 0.065, W / 2 - 0.012, GR), ('gate_L', W / 2 + 0.012, W - 0.065, GL)):
        B = lib.Builder()
        iron_panel(B, P, s0, s1, top, 3)
        B.beam(P(s0, 0.93), P(s0 + 0.001, 0.93), 0.001, 0.001, 'metal', IRON)
        hs = s0 if name == 'gate_R' else s1
        for z in (0.35, 1.3):
            B.cyl(P(hs, z - 0.05), P(hs, z + 0.05), 0.028, 'metal', IRON, 8)
        sm = W / 2 - 0.08 if name == 'gate_R' else W / 2 + 0.08
        B.beam(P(sm, 0.98, -0.02), P(sm, 1.12, -0.02), 0.09, 0.05, 'metal', IRON, 0.008)
        B.beam(P(sm - 0.05, 1.06, 0.035), P(sm + 0.05, 1.06, 0.035), 0.02, 0.025, 'metal', '#777470', 0.005)
        if name == 'gate_L':
            street_plate(B, P, W - 0.37, 1.40, 0.165, 0.24)
        hp_ = P(hs, 0)
        gate_nodes.append(B.to_object(name, origin=(hp_.x, hp_.y, g)))
    # wicket: hinge on the NE post (WK), handle by GL
    Pw = Plane(GL, WK, g)
    wt = lambda s: 1.46 + 0.14 * math.sin(math.pi * min(max(s / Pw.L, 0), 1))
    B = lib.Builder()
    iron_panel(B, Pw, 0.065, Pw.L - 0.065, wt, 1)
    B.beam(Pw(0.16, 1.02, -0.02), Pw(0.16, 1.14, -0.02), 0.08, 0.045, 'metal', IRON, 0.008)
    B.beam(Pw(0.12, 1.08, 0.035), Pw(0.23, 1.08, 0.035), 0.02, 0.022, 'metal', '#777470', 0.005)
    mailbox(B, Pw, 0.42)
    hp_ = Pw(Pw.L - 0.065, 0)
    gate_nodes.append(B.to_object('wicket', origin=(hp_.x, hp_.y, g)))
    # fixed panel + posts (static)
    Pf = Plane(WK, FX, g)
    iron_panel(fence, Pf, 0.05, Pf.L - 0.05, lambda s: 1.47 + 0.08 * math.sin(math.pi * s / Pf.L), 0, False)
    post(fence, GR, 1.82)
    post(fence, GL, 1.82)
    post(fence, WK, 1.68)
    post(fence, FX, 1.68)
    seg_col(WK, FX, 0.04, 1.7)


def mailbox(B, P, s):
    z = 1.37
    brown = '#4b4740'        # dark grey bronze
    a = P.U * 0.3
    B.obox(P(s - 0.15, z, 0.02), a, P.N * 0.11, (0, 0, 0.36), 'metal', brown, 0.012)
    # curved lid
    pts = []
    for i in range(9):
        t = i / 8
        pts.append((s - 0.165 + 0.33 * t, z + 0.36 + 0.055 * math.sin(math.pi * t)))
    for (s0, z0), (s1, z1) in zip(pts, pts[1:]):
        B.face((P(s0, z0, 0.15), P(s1, z1, 0.15), P(s1, z1, 0.01), P(s0, z0, 0.01)), 'metal', brown)
        B.face((P(s0, z + 0.36, 0.15), P(s1, z + 0.36, 0.15), P(s1, z1, 0.15), P(s0, z0, 0.15)), 'metal', brown)
    B.obox(P(s - 0.11, z + 0.27, 0.131), P.U * 0.22, P.N * 0.004, (0, 0, 0.022), 'rubber', '#111111')
    # white label with "10"  (label faces the street; reads left->right for the viewer = towards -U)
    B.obox(P(s - 0.075, z + 0.07, 0.13), P.U * 0.15, P.N * 0.004, (0, 0, 0.12), 'paint', '#e8e6de')

    def stroke(x0, y0, x1, y1):
        B.beam(P(s - x0, z + 0.13 + y0, 0.137), P(s - x1, z + 0.13 + y1, 0.137), 0.004, 0.011, 'paint', '#151515')
    stroke(-0.028, -0.038, -0.028, 0.04)
    stroke(-0.028, 0.04, -0.043, 0.022)
    zero = [(0.012, 0.03), (0.022, 0.04), (0.036, 0.04), (0.046, 0.03), (0.046, -0.028), (0.036, -0.038),
            (0.022, -0.038), (0.012, -0.028), (0.012, 0.03)]
    for (x0, y0), (x1, y1) in zip(zero, zero[1:]):
        stroke(x0, y0, x1, y1)


# ====================================================================== walls and fences
def split(a, b, step=2.0):
    k = max(1, int(round(math.dist(a, b) / step)))
    return [lerp(a, b, i / k) for i in range(k + 1)]


def cream_wall(pts, h=1.79, t=0.27):
    B = fence
    total = []
    for a, b in zip(pts, pts[1:]):
        total += split(a, b, 1.6)[:-1]
    total.append(pts[-1])
    for i, (a, b) in enumerate(zip(total, total[1:])):
        ga, gb = G(*a), G(*b)
        L = math.dist(a, b)
        u = Vector((b[0] - a[0], b[1] - a[1], 0)) / L
        n = Vector((-u.y, u.x, 0))
        for side in (1, -1):
            p, q = (a, b) if side == -1 else (b, a)
            gp, gq = G(*p), G(*q)
            off = n * side * t / 2
            A0, B0 = V3(p, gp - 0.5) + off, V3(q, gq - 0.5) + off
            A1, B1 = V3(p, gp + 0.42) + off, V3(q, gq + 0.42) + off
            A2, B2 = V3(p, gp + h) + off, V3(q, gq + h) + off
            # plaster with patches (vertex colour)
            k = 2
            for j in range(k):
                for m in range(2):
                    z0, z1 = m / 2, (m + 1) / 2
                    f = lambda s, z: A1.lerp(B1, s).lerp(A2.lerp(B2, s), z)
                    quad = [f(j / k, z0), f((j + 1) / k, z0), f((j + 1) / k, z1), f(j / k, z1)]
                    cols = []
                    for v in quad:
                        cols.append(lib._vary(lib.lin('#f7dac4'), v, 0.07))
                    B.face(quad, 'plaster', cols=cols)
            B.face((A0, B0, B1, A1), 'plaster', '#bd8474')
            if (i * 2 + side) % 7 == 2:      # a few small spots of fallen plaster
                m = A1.lerp(B1, 0.5).lerp(A2.lerp(B2, 0.5), random.uniform(0.15, 0.65)) + n * side * 0.004
                w_ = (B1 - A1).normalized()
                blob = [m + w_ * math.cos(a) * random.uniform(.07, .19) + Vector((0, 0, math.sin(a) * random.uniform(.05, .12)))
                        for a in [j_ * math.pi / 4 for j_ in range(8)]]
                B.face(blob, 'concrete', '#a59a8c')
        # tiled coping
        for side in (1, -1):
            off = n * side * (t / 2 + 0.07)
            p0, p1 = V3(a, ga + h - 0.01) + off, V3(b, gb + h - 0.01) + off
            r0, r1 = V3(a, ga + h + 0.14), V3(b, gb + h + 0.14)
            quad = [p0, p1, r1, r0] if side == -1 else [p1, p0, r0, r1]
            B.face(quad, 'roof_tile_old', '#8a7468')
            B.face([v - Vector((0, 0, 0.045)) for v in quad[::-1]], 'concrete', '#8a8178')
            B.face((p0, p1, p1 - Vector((0, 0, 0.045)), p0 - Vector((0, 0, 0.045))), 'roof_tile_old', '#6e5a52')
        B.tube([V3(a, ga + h + 0.145), V3(b, gb + h + 0.145)], 0.04, 'roof_tile_old', '#7c675c', seg=6)
        seg_col(a, b, t / 2 + 0.03, h + 0.1)
    for p in (total[0], total[-1]):
        g = G(*p)
        ang = heading(pts[0], pts[1])
        B.box(p[0], p[1], g - 0.5, g + 0.42, 0.36, 0.36, 'plaster', '#bd8474', ang, 0.02)
        B.box(p[0], p[1], g + 0.42, g + 1.86, 0.33, 0.33, 'plaster', '#f7dac4', ang, 0.02)
        B.box(p[0], p[1], g + 1.86, g + 1.95, 0.44, 0.44, 'concrete', '#8a8178', ang, 0.02)


def mesh_fence(pts, h=1.5, post_col='#8d8a83', wire='#6c7068', step=2.4):
    for a, b in zip(pts, pts[1:]):
        s = split(a, b, step)
        for p, q in zip(s, s[1:]):
            gp, gq = G(*p), G(*q)
            fence.box(p[0], p[1], gp - 0.4, gp + h + 0.05, 0.09, 0.09, 'concrete', post_col, heading(a, b), 0.01)
            for z in (0.12, 0.45, 0.8, 1.15, h - 0.02):
                fence.cyl(V3(p, gp + z), V3(q, gq + z), 0.004 if z < h - 0.1 else 0.012, 'metal', wire, 3, caps=False)
            L = math.dist(p, q)
            k = int(L / 0.16)
            for i in range(1, k):
                m = lerp(p, q, i / k)
                gm = gp + (gq - gp) * i / k
                fence.cyl(V3(m, gm + 0.08), V3(m, gm + h), 0.0028, 'metal', wire, 3, caps=False)
        g = G(*b)
        fence.box(b[0], b[1], g - 0.4, g + h + 0.05, 0.09, 0.09, 'concrete', post_col, heading(a, b), 0.01)
        seg_col(a, b, 0.05, h)


def panel_fence(pts, h=1.95, step=2.05):
    """precast concrete fence: two solid plates, a row of flat concrete balusters with round heads, grooved posts"""
    for a, b in zip(pts, pts[1:]):
        s = split(a, b, step)
        for p, q in zip(s, s[1:]):
            g = min(G(*p), G(*q))
            fr = lib._Frame(p, q)
            col = lib.shade('#b4afa4', random.uniform(0.94, 1.05))
            for z0, z1 in ((-0.2, 0.5), (0.515, 1.02)):
                fr.box(fence, 0.07, fr.L - 0.07, g + z0, g + z1, -0.028, 0.028, 'concrete_panel', col, 0.012)
            k = max(1, int((fr.L - 0.16) / 0.145))
            bw = (fr.L - 0.16) / k
            for i in range(k):
                u = 0.08 + i * bw
                fr.box(fence, u + 0.022, u + bw - 0.022, g + 1.02, g + h - 0.07, -0.02, 0.02, 'concrete_panel', col, 0.008)
                fr.box(fence, u + 0.008, u + bw - 0.008, g + h - 0.085, g + h, -0.022, 0.022, 'concrete_panel', col, 0.02)
            fr.box(fence, 0.07, fr.L - 0.07, g + h - 0.2, g + h - 0.13, -0.032, 0.032, 'concrete_panel', col, 0.01)
        for p in s:
            g = G(*p)
            fence.box(p[0], p[1], g - 0.4, g + h + 0.12, 0.14, 0.14, 'concrete', '#aca79d', heading(a, b), 0.025)
        seg_col(a, b, 0.08, h)


def chevron_fence(pts, h=1.6):
    """burgundy plank fence with diagonal boards (Podole 8)"""
    for a, b in zip(pts, pts[1:]):
        s = split(a, b, 2.2)
        for idx, (p, q) in enumerate(zip(s, s[1:])):
            g = min(G(*p), G(*q))
            fr = lib._Frame(p, q)
            z0, z1 = g + 0.1, g + h
            slope = 1 if idx % 2 == 0 else -1
            W = fr.L
            c = -W if slope > 0 else 0.0
            step, bw = 0.15, 0.134
            off = -(z1 - z0)
            x = off
            while x < W:
                poly = [(x, z0), (x + bw, z0), (x + bw + (z1 - z0), z1), (x + (z1 - z0), z1)]
                for bound, sign in ((0.03, 1), (W - 0.03, -1)):
                    out = []
                    for i in range(len(poly)):
                        cur, nxt = poly[i], poly[(i + 1) % len(poly)]
                        ci, ni = sign * (cur[0] - bound) >= 0, sign * (nxt[0] - bound) >= 0
                        if ci:
                            out.append(cur)
                        if ci != ni:
                            t = (bound - cur[0]) / (nxt[0] - cur[0])
                            out.append((bound, cur[1] + (nxt[1] - cur[1]) * t))
                    poly = out
                if len(poly) >= 3:
                    mir = [(u if slope > 0 else W - u, z) for u, z in poly]
                    if slope < 0:
                        mir = mir[::-1]
                    col = lib.shade('#8a452f', random.uniform(0.82, 1.12))
                    for d, pp in ((0.02, mir), (-0.005, mir[::-1])):
                        fence.face([fr(u, z, d) for u, z in pp], 'wood_clean', col, uv=[(z, u) for u, z in pp])
                x += step
            for z in (z0 - 0.02, z1 - 0.01):
                fr.box(fence, 0, W, z, z + 0.06, -0.025, 0.035, 'wood_clean', '#6c3020', 0.008)
        for p in s:
            g = G(*p)
            fence.box(p[0], p[1], g - 0.3, g + h + 0.08, 0.09, 0.09, 'wood_clean', '#66301f', heading(a, b), 0.012)
        seg_col(a, b, 0.06, h)


def sheet_gate(a, b, h, col, B=fence):
    g = min(G(*a), G(*b))
    fr = lib._Frame(a, b)
    fr.box(B, 0, fr.L, g + 0.08, g + h, -0.015, 0.015, 'metal', col)
    k = int(fr.L / 0.18)
    for i in range(k):
        u = i * fr.L / k + 0.02
        fr.box(B, u, u + 0.07, g + 0.1, g + h - 0.02, 0.012, 0.036, 'metal', lib.shade(col, 1.07), 0.008)
    fr.box(B, 0, fr.L, g + h - 0.01, g + h + 0.04, -0.03, 0.04, 'metal', lib.shade(col, 0.8), 0.008)
    for u in (0.0, fr.L / 2, fr.L):
        p = along(a, b, u)
        B.box(p[0], p[1], g - 0.3, g + h + 0.08, 0.1, 0.1, 'metal', lib.shade(col, 0.7), heading(a, b), 0.01)
    seg_col(a, b, 0.05, h)


def precast_fence(a, b, h=1.9):
    s = split(a, b, 2.1)
    for p, q in zip(s, s[1:]):
        g = min(G(*p), G(*q))
        fr = lib._Frame(p, q)
        for i, (z0, z1) in enumerate(((0.0, 0.5), (0.5, 1.0), (1.0, 1.5))):
            fr.box(fence, 0.06, fr.L - 0.06, g + z0 - (0.2 if i == 0 else 0), g + z1 - 0.012, -0.03, 0.03,
                   'concrete_panel', '#bdb9b0', 0.012)
        k = 10
        for i in range(k):
            u0 = 0.06 + i * (fr.L - 0.12) / k
            u1 = u0 + (fr.L - 0.12) / k
            zt = g + 1.5 + 0.08 + 0.3 * ((i + 0.5) / k * 2 - 1) ** 2
            fr.box(fence, u0, u1, zt - 0.08, zt, -0.025, 0.025, 'concrete_panel', '#bdb9b0', 0.006)
            if i % 2:
                fr.box(fence, u0, u0 + 0.05, g + 1.49, zt - 0.07, -0.02, 0.02, 'concrete_panel', '#b5b1a8')
    for p in s:
        g = G(*p)
        fence.box(p[0], p[1], g - 0.4, g + h + 0.05, 0.14, 0.14, 'concrete', '#aba79e', heading(a, b), 0.02)
    seg_col(a, b, 0.07, h)


def picket_wall(a, b):
    """north side of the street: cream posts on a low wall with burgundy metal pickets"""
    s = split(a, b, 2.3)
    for p, q in zip(s, s[1:]):
        g = min(G(*p), G(*q))
        fr = lib._Frame(p, q)
        fr.box(fence, 0.17, fr.L - 0.17, g - 0.3, g + 0.55, -0.11, 0.11, 'plaster', '#e0d5bd', 0.012)
        fr.box(fence, 0.15, fr.L - 0.15, g + 0.55, g + 0.62, -0.14, 0.14, 'roof_tile', '#7c3530', 0.02)
        k = int((fr.L - 0.4) / 0.135)
        for i in range(k + 1):
            u = 0.22 + i * (fr.L - 0.44) / k
            fr.box(fence, u - 0.02, u + 0.02, g + 0.66, g + 1.55, -0.009, 0.009, 'metal', '#6b2624', 0.004)
        for z in (g + 0.74, g + 1.38):
            fr.box(fence, 0.17, fr.L - 0.17, z, z + 0.04, -0.025, -0.008, 'metal', '#5c201f')
    for p in s:
        g = G(*p)
        ang = heading(a, b)
        fence.box(p[0], p[1], g - 0.3, g + 1.62, 0.32, 0.32, 'plaster', '#e8ddc4', ang, 0.02)
        fence.box(p[0], p[1], g + 1.62, g + 1.72, 0.42, 0.42, 'roof_tile', '#7c3530', ang, 0.03)
    seg_col(a, b, 0.14, 1.65)


def lattice_fence(a, b, h=0.75):
    fr = lib._Frame(a, b)
    g = min(G(*a), G(*b))
    k = int(fr.L / 0.26)
    for i in range(k):
        u = i * fr.L / k
        for u0, u1, d in ((u, u + 0.45, 0.01), (u + 0.45, u, -0.01)):
            if max(u0, u1) <= fr.L:
                fence.beam(fr(u0, g + 0.08, d), fr(u1, g + h, d), 0.04, 0.015, 'wood_planks', '#8a6a4a')
    for z in (0.18, h - 0.08):
        fr.box(fence, 0, fr.L, g + z, g + z + 0.05, -0.03, -0.012, 'wood_planks', '#7a5c40')
    seg_col(a, b, 0.04, h)


# ====================================================================== outbuildings in the yard
def pv_panel(B, q):
    """module: dark cell field, thin aluminium frame, two faint busbar gaps (no glass shader: it draws curtains)"""
    if (q[1] - q[0]).cross(q[3] - q[0]).z < 0:
        q = [q[1], q[0], q[3], q[2]]
    B.face(q, 'metal', '#16213a')
    up = (q[1] - q[0]).cross(q[3] - q[0]).normalized() * 0.006
    for i in range(4):
        B.beam(q[i] + up, q[(i + 1) % 4] + up, 0.022, 0.012, 'metal', '#8f949b')
    for j in (1, 2):
        B.beam(q[0].lerp(q[1], j / 3) + up * 0.4, q[3].lerp(q[2], j / 3) + up * 0.4, 0.005, 0.003, 'metal', '#3d4a66')
    B.beam(q[0].lerp(q[3], 0.5) + up * 0.4, q[1].lerp(q[2], 0.5) + up * 0.4, 0.006, 0.003, 'metal', '#3d4a66')


def outbuildings():
    B = yard
    # ---- tall workshop (OSM 428444053) : eternit gable roof
    f53 = [(-1.7, -16.5), (-7.6, -24.9), (1.6, -31.3), (7.5, -22.9)]
    COVERED.extend([428444053, 428443550, 428444012, 428443514])
    base = 2.75
    eave, ridge = 7.2, 10.2
    wc = '#bfb9ab'
    a, b, c, d = f53
    lib.wall(B, a, b, 0.8, eave, 'plaster', wc, [], base_h=2.6, dirt=0.5)
    lib.wall(B, b, c, 0.8, eave, 'brick_white', '#c8c2b4',
             [lib.win(2.0, 3.0, 1.0, 0.7, frame='#5a4636', curtain=None, mull=2),
              lib.win(7.0, 3.0, 1.0, 0.7, frame='#5a4636', curtain=None, mull=2)], base_h=2.0, dirt=0.5)
    lib.wall(B, c, d, 0.8, eave, 'brick_white', '#d9d5ca', [], base_h=2.7, dirt=0.4)
    lib.wall(B, d, a, 0.8, eave, 'plaster', wc,
             [lib.win(1.6, 4.9, 1.0, 0.9, frame='#6b4a34', curtain=None),
              lib.door(5.0, 3.75, 1.0, 2.1, leaf='#4c3626', leaf_mat='wood_planks', panels=1),
              lib.win(7.6, 4.6, 0.9, 0.9, frame='#e4e0d5', curtain='lace')], base_h=3.7, dirt=0.45)
    rc = lib.Rect.fit(f53)
    roof(B, rc, eave, ridge - eave, over=0.35, over_g=0.2, mat='roof_corrugated', col='#57565a',
         soffit='#6a5f50', gutter='#8d9092', wall_mat='brick_white', wall_col='#d9d5ca')
    fg = lib._Frame(c, d)
    if fg.N.x * (c[0] - rc.pt(0, 0)[0]) + fg.N.y * (c[1] - rc.pt(0, 0)[1]) < 0:
        fg = lib._Frame(d, c)
    fg.box(B, -0.03, fg.L + 0.03, eave - 0.75, eave - 0.6, 0.0, 0.05, 'metal', '#3d3a39')
    fg.box(B, fg.L * 0.5 - 0.06, fg.L * 0.5 + 0.06, 3.0, eave - 0.7, 0.0, 0.05, 'metal', '#3d3a39')
    lib.chimney(B, *rc.pt(-3.0, 0.7), ridge - 1.0, ridge + 0.7, 0.42, 0.42, 'brick_red', None, rc.ang)
    antenna(B, *rc.pt(rc.hu - 0.3, 0), ridge + 0.1, 0.9, 1.9)
    lib.downpipe(B, V3((7.95, -22.9), eave - 0.45), (7.55, -23.0), G(7.6, -23), '#8d9092')
    bcol(f53, 0.8, ridge)
    # ---- light metal shed (OSM 428443550)
    f50 = [(-12.0, -21.9), (-7.6, -24.9), (-1.7, -16.5), (-6.1, -13.4)]
    r50 = lib.Rect.fit(f50)
    gm = lib.ground_avg(f50)
    he = 7.9
    for i in range(4):
        p, q = lib.ccw(f50)[i], lib.ccw(f50)[(i + 1) % 4]
        ops = []
        if math.dist(p, q) > 8 and (p[0] + q[0]) / 2 < -6:
            ops = [lib.garage(2.0, gm - 0.2, 2.8, 2.6, frame='#6e7a72'), lib.win(6.5, gm + 1.2, 1.1, 0.8, frame='#4c4238')]
        lib.wall(B, p, q, 0.6, he, 'brick_white', '#b0aca2', ops, base_h=gm, dirt=0.45)
    shed_dir = '-u' if r50.pt(-r50.hu, 0)[1] > r50.pt(r50.hu, 0)[1] else '+u'
    lib.shed_roof(B, r50, he, he + 1.1, '-v', over=0.3, mat='roof_metal', col='#c3c9cb', thick=0.06,
                  wall_mat='brick_white', wall_col='#b0aca2')
    bcol(f50, 0.6, he + 1.1)
    for p, q in ((c, d), (d, a), (b, c), (f50[3], f50[2]), (f50[0], f50[3])):
        ea, eb = (p, q)
        fr_ = lib._Frame(ea, eb)
        mx, mn = along(ea, eb, fr_.L / 2)
        cen = _centre(f53 if (p, q) in ((c, d), (d, a), (b, c)) else f50)
        if fr_.N.x * (mx - cen[0]) + fr_.N.y * (mn - cen[1]) < 0:
            ea, eb = eb, ea
        plinth_band(B, ea, eb)
    # NE face of the workshop: boarded barn door, lintels over the openings, corner pipes
    plank_door(B, d, a, 2.9, 1.7, 2.25, '#6a4e36')
    fr_ = lib._Frame(d, a)
    for u0, w_, z in ((1.6, 1.0, 5.8), (5.0, 1.0, 5.85), (7.6, 0.9, 5.5)):
        fr_.box(B, u0 - 0.1, u0 + w_ + 0.1, z + 0.02, z + 0.14, 0.0, 0.07, 'concrete', '#948f86', 0.01)
    for k in range(4):          # pilasters break up the long rendered face
        u = 0.02 + k * (fr_.L - 0.28) / 3
        if not 1.3 < u < 9.0 or k == 0:
            fr_.box(B, u, u + 0.24, G(*along(d, a, u)) - 0.2, eave - 0.15, 0.0, 0.07, 'plaster', '#a9a398', 0.01)
    # block shed: its end wall towards the yard gets a door, pipe and a tie beam
    sa, sb = f50[2], f50[3]
    fs = lib._Frame(sa, sb)
    mx, mn = along(sa, sb, fs.L / 2)
    if fs.N.x * (mx - _centre(f50)[0]) + fs.N.y * (mn - _centre(f50)[1]) < 0:
        sa, sb = sb, sa
        fs = lib._Frame(sa, sb)
    plinth_band(B, sa, sb)
    plank_door(B, sa, sb, fs.L * 0.45, 1.25, 2.2, '#4f5f58')
    fs.box(B, -0.02, fs.L + 0.02, he - 0.35, he - 0.17, 0.0, 0.06, 'concrete', '#8f8b83', 0.012)
    pg = along(sa, sb, 0.15, 0.08)
    lib.downpipe(B, V3(along(sa, sb, 0.15, 0.28), he - 0.1), pg, G(*pg), '#8d9092')
    shed()
    carport()
    kennel()
    swing()
    # ---- low makeshift shed where OSM has 428443514 (LiDAR: open yard, only junk) -> stacked materials
    for i in range(9):
        x, n = -12.5 + (i % 5) * 1.7 + random.uniform(-0.3, 0.3), -37.5 - (i // 5) * 2.2 - (i % 5) * 1.0
        g = G(x, n)
        if i % 3 == 0:
            pallet_stack(props, x, n, random.uniform(0, 3), 4)
        elif i % 3 == 1:
            for k in range(5):
                props.cyl((x - 0.8, n + k * 0.13 - 0.3, g + 0.1 + 0.06 * k), (x + 0.9, n + k * 0.11 - 0.2, g + 0.1 + 0.05 * k),
                          0.05, 'rust', None, 6)
        else:
            pallet_stack(props, x, n, random.uniform(0, 3), 2)
    # ---- other western sheds keep generic treatment


# ====================================================================== Podole 10: yard and rear (owner's photos)
# Positions come from a joint camera fit of the photos (balcony, ground, carport views) against orthophoto and LiDAR ground.
GATE_E, GATE_W = (10.12, -49.30), (7.22, -47.66)                  # rear gate posts (E is on the left seen from the house)
BACK_END = (14.10, -50.55)                                          # corner of back and side fence
EAST_FENCE = [BACK_END, (19.9, -42.9), (23.7, -37.6), (24.9, -35.75)]
BACK_FENCE_W = [GATE_W, (4.45, -46.4), (1.3, -44.8), (-4.6, -42.0)]
SHED_F0, SHED_U, SHED_W = (3.3, -41.8), (0.546, 0.838), (-0.838, 0.546)
CARPORT = [(17.73, -37.57), (20.49, -39.24), (15.65, -41.07), (18.41, -42.74)]     # N-W, N-E, S-W, S-E posts
KENNEL_O, KENNEL_U, KENNEL_V = (23.26, -38.04), (-0.573, -0.819), (-0.819, 0.573)  # along the fence / into the yard
rng = random.Random(1010)


def frame3(o, u, v):
    """world point of local (u, v) at height z above the ground under it (or absolute when z0 given)"""
    def f(a, b, z=0.0, z0=None):
        x, n = o[0] + u[0] * a + v[0] * b, o[1] + u[1] * a + v[1] * b
        return Vector((x, n, (G(x, n) if z0 is None else z0) + z))
    return f


def inpoly(p, q):
    c = False
    for a, b in zip(q, q[1:] + q[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            c = not c
    return c


def up_face(B, pts, mat, col=None, cols=None):
    if (pts[1] - pts[0]).cross(pts[2] - pts[0]).z < 0:
        pts = pts[::-1]
        cols = cols and cols[::-1]
    B.face(pts, mat, col, uv=[(p.x, p.y) for p in pts], cols=cols)


def decal(B, x, n, r, mat, col=None, lift=0.012, seg=9, squash=1.0, ang=0.0):
    """ragged patch lying on the terrain"""
    ca, sa = math.cos(ang), math.sin(ang)
    ring = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        q = r * rng.uniform(0.6, 1.25)
        dx, dy = math.cos(a) * q, math.sin(a) * q * squash
        px, py = x + dx * ca - dy * sa, n + dx * sa + dy * ca
        ring.append(Vector((px, py, G(px, py) + lift)))
    c = Vector((x, n, G(x, n) + lift + 0.002))
    for i in range(seg):
        up_face(B, [c, ring[i], ring[(i + 1) % seg]], mat, col)


def leaf(B, p, s, col):
    a = rng.uniform(0, 6.28)
    u = Vector((math.cos(a), math.sin(a), rng.uniform(-.55, .55))).normalized() * s * 1.1
    w = Vector((-math.sin(a), math.cos(a), rng.uniform(-.55, .55))).normalized() * s * 0.7
    B.face([p - u, p - w - u * 0.2, p + u * 1.2, p + w - u * 0.2], 'paint', col)


def shrub(B, x, n, r, h, cols, count, s=0.07, stems=5, flower=None, hazel=False):
    g = G(x, n)
    for i in range(stems):
        a = 6.28 * i / stems + rng.uniform(-.3, .3)
        top = Vector((x + math.cos(a) * r * 0.6, n + math.sin(a) * r * 0.6, g + h * rng.uniform(.7, .95)))
        B.tube([Vector((x, n, g - 0.05)), Vector((x + math.cos(a) * r * 0.2, n + math.sin(a) * r * 0.2, g + h * 0.45)), top],
               0.018, 'wood_planks', '#5a4a38', seg=4, caps=False)
    for _ in range(count):
        a, t = rng.uniform(0, 6.28), rng.random() ** 0.5
        z = rng.uniform(0.15, 1.0)
        q = r * t * (0.55 + 0.45 * math.sin(math.pi * min(0.92, z)))
        p = Vector((x + math.cos(a) * q, n + math.sin(a) * q, g + h * z))
        if hazel:
            a = rng.uniform(0, math.tau)
            u = Vector((math.cos(a), math.sin(a), rng.uniform(-1.3, .45))).normalized() * s * rng.uniform(.66, 1.25)
            v = Vector((-u.y, u.x, rng.uniform(-.04, .04))).normalized() * u.length * .83
            c = rng.choice(cols)
            # Dwie połówki sercowatej blaszki z wypukłym nerwem pośrodku.
            for sign in (-1, 1):
                edge = [p-u, p-.81*u+.64*sign*v, p-.24*u+sign*v, p+.52*u+.74*sign*v, p+1.22*u]
                q = [edge[0]] + [t - Vector((0,0,.014)) for t in edge[1:4]] + [edge[-1], p]
                if sign > 0:
                    q.reverse()
                B.face(q, 'paint', lib.shade(c, 1 + .08*sign))
                B.face(q[::-1], 'paint', lib.shade(c, .83))
        else:
            leaf(B, p, s * rng.uniform(.7, 1.3), rng.choice(cols))
    if flower:
        for _ in range(14):
            a, t = rng.uniform(0, 6.28), rng.random() ** 0.5
            c = Vector((x + math.cos(a) * r * t, n + math.sin(a) * r * t, g + h * rng.uniform(.6, 1.0)))
            for k in range(14):
                leaf(B, c + Vector((rng.uniform(-.09, .09), rng.uniform(-.09, .09), rng.uniform(-.05, .05))), 0.035, flower)


# ---------------------------------------------------------------- rear gate and precast fence
def rear_gate():
    R0, R1 = GATE_W, GATE_E
    g = G(*lerp(R0, R1, 0.5))
    P = Plane(R0, R1, g)          # d > 0 is away from the yard when P.N points south
    W = P.L
    yd = 1.0 if P.N.y > 0 else -1.0
    frm, skin = '#5c2f28', '#a89076'
    for name, s0, s1, hs in (('rear_gate_L', 0.08, W / 2 - 0.012, 0.08), ('rear_gate_R', W / 2 + 0.012, W - 0.08, W - 0.08)):
        B = lib.Builder()
        k = int((s1 - s0) / 0.11)
        for i in range(k):           # vertical trapezoidal sheet
            a, b = s0 + (s1 - s0) * i / k, s0 + (s1 - s0) * (i + 1) / k
            m = (a + b) / 2
            for x0, x1, d0, d1 in ((a, a + 0.035, 0.0, 0.022), (a + 0.035, m + 0.015, 0.022, 0.022), (m + 0.015, m + 0.05, 0.022, 0.0),
                                   (m + 0.05, b, 0.0, 0.0)):
                if x1 <= x0:
                    continue
                q = [P(x0, 0.1, yd * d0), P(x1, 0.1, yd * d1), P(x1, 1.66, yd * d1), P(x0, 1.66, yd * d0)]
                B.face(q, 'metal', lib.shade(skin, 1.0 + 0.04 * (i % 2)))
                B.face([v - P.N * yd * 0.004 for v in q[::-1]], 'metal', lib.shade(skin, 0.85))
        d = yd * 0.04
        for z in (0.12, 1.68):
            B.beam(P(s0, z, d), P(s1, z, d), 0.035, 0.05, 'metal', frm, 0.006)
        for s in (s0 + 0.022, s1 - 0.022):
            B.beam(P(s, 0.09, d), P(s, 1.71, d), 0.045, 0.045, 'metal', frm, 0.006)
        for a, b in ((0.14, 1.66), (1.66, 0.14)):
            B.beam(P(s0 + 0.04, a, d + yd * 0.008), P(s1 - 0.04, b, d + yd * 0.008), 0.028, 0.022, 'metal', frm)
        h = P(hs, 0)
        gate_nodes.append(B.to_object(name, origin=(h.x, h.y, g)))
    for p in (R0, R1):
        fence.box(p[0], p[1], g - 0.4, g + 1.82, 0.12, 0.12, 'metal', frm, heading(R0, R1), 0.012)
        COL.append(lib.col_cyl(p, 0.08, g - 0.4, g + 1.8))


def precast_run(pts, step=2.05):
    """grey precast fence: two slabs with a split-stone relief, a row of small pickets on top, red-brown posts"""
    B = fence
    col, post_c = '#918f89', '#6a3c36'
    for a, b in zip(pts, pts[1:]):
        s = split(a, b, step)
        for p, q in zip(s, s[1:]):
            g = min(G(*p), G(*q))
            fr = lib._Frame(p, q)
            L = fr.L
            fr.box(B, 0.05, L - 0.05, g - 0.3, g + 0.12, -0.035, 0.035, 'concrete', '#8b877d', 0.008)
            for i in range(2):
                z0 = g + 0.12 + i * 0.61
                fr.box(B, 0.05, L - 0.05, z0, z0 + 0.59, -0.02, 0.02, 'concrete_panel', lib.shade(col, 0.72))
                fr.box(B, 0.05, L - 0.05, z0 + 0.54, z0 + 0.605, -0.034, 0.034, 'concrete_panel', col, 0.006)
                for row in range(3):
                    w = (L - 0.12) / 6
                    u = 0.06 - (w / 2 if row % 2 else 0)
                    while u < L - 0.08:
                        u0, u1 = max(0.065, u + 0.012), min(L - 0.065, u + w - 0.012)
                        if u1 - u0 > 0.06:
                            d = rng.uniform(0.028, 0.038)
                            fr.box(B, u0, u1, z0 + 0.02 + row * 0.173, z0 + 0.175 + row * 0.173, -d, d, 'concrete_panel',
                                   lib.shade(col, rng.uniform(0.88, 1.12)))
                        u += w
            z = g + 1.35
            fr.box(B, 0.05, L - 0.05, z, z + 0.09, -0.026, 0.026, 'concrete_panel', col, 0.006)
            k = int((L - 0.1) / 0.115)
            for i in range(k):
                u = 0.07 + i * (L - 0.14) / k
                fr.box(B, u, u + 0.062, z + 0.09, z + 0.54, -0.018, 0.018, 'concrete_panel', lib.shade(col, rng.uniform(.93, 1.07)))
            fr.box(B, 0.05, L - 0.05, z + 0.33, z + 0.39, -0.012, 0.012, 'concrete_panel', col)
        for p in s:
            g = G(*p)
            B.box(p[0], p[1], g - 0.4, g + 1.96, 0.12, 0.12, 'concrete', post_c, heading(a, b), 0.015)
        seg_col(a, b, 0.07, 1.95)


def back_lean_to():
    """low corrugated roofing behind the back fence, right of the gate"""
    a, b = (6.3, -48.1), (1.6, -46.0)
    fr = frame3(a, ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)), (-0.41, -0.91))
    L = math.dist(a, b)
    g = G(*a)
    q = [fr(0, 0.05, 2.02, g), fr(L, 0.05, 2.02, g), fr(L, 1.5, 1.8, g), fr(0, 1.5, 1.8, g)]
    up_face(fence, q, 'roof_corrugated', '#8f8f8a')
    fence.face([v - Vector((0, 0, 0.03)) for v in q], 'roof_corrugated', '#77776f')
    for u in (0.1, L / 2, L - 0.1):
        p = fr(u, 1.4, 0, g)
        fence.box(p.x, p.y, g - 0.2, g + 1.8, 0.09, 0.09, 'wood_planks', '#665848')
    seg_col((fr(0, 0.8).x, fr(0, 0.8).y), (fr(L, 0.8).x, fr(L, 0.8).y), 0.7, 1.9)


# ---------------------------------------------------------------- long shed with solar racks
def shed():
    B = yard
    f = frame3(SHED_F0, SHED_U, SHED_W)
    L, D = 11.8, 6.8
    h0, h1 = 4.12, 5.3                      # eave towards the yard / high side at the workshop (absolute)
    green, roofc = '#55684f', '#56705a'

    def H(w):
        return h0 + (h1 - h0) * w / 6.2

    def P(u, w, z):
        x, n = SHED_F0[0] + SHED_U[0] * u + SHED_W[0] * w, SHED_F0[1] + SHED_U[1] * u + SHED_W[1] * w
        return Vector((x, n, z))

    def sheet_wall(u0, w0, u1, w1, top0, top1):
        a, b = P(u0, w0, 0), P(u1, w1, 0)
        ln = math.dist((a.x, a.y), (b.x, b.y))
        k = max(1, int(ln / 0.22))
        nrm = Vector((b.y - a.y, a.x - b.x, 0)).normalized()
        for i in range(k):
            t0, t1 = i / k, (i + 1) / k
            p, q = a.lerp(b, t0), a.lerp(b, t1)
            off = nrm * (0.02 if i % 2 else 0.0)
            g = min(G(p.x, p.y), G(q.x, q.y)) - 0.15
            face = [Vector((p.x, p.y, g)) + off, Vector((q.x, q.y, g)) + off,
                    Vector((q.x, q.y, top0 + (top1 - top0) * t1)) + off, Vector((p.x, p.y, top0 + (top1 - top0) * t0)) + off]
            B.face(face, 'metal', lib.shade(green, 0.9 if i % 2 else 1.0))
            B.face([v - nrm * 0.03 for v in face[::-1]], 'wood_planks', '#3b3128')
    sheet_wall(0, 0, L, 0, h0, h0)                      # long side towards the yard
    sheet_wall(0, D, 0, 0, H(D), h0)                    # far end
    sheet_wall(L, D, 0, D, H(D), H(D))                  # back
    sheet_wall(9.3, 0.05, 9.3, 2.0, h0, H(2.0))         # inner partition of the open bay
    for u, w in ((L, 0.06), (L, 3.0), (L, D - 0.1), (9.3, 2.0), (9.3, D - 0.1)):
        p = P(u, w, 0)
        B.box(p.x, p.y, G(p.x, p.y) - 0.2, H(w) - 0.05, 0.13, 0.13, 'wood_planks', '#5b3426', math.atan2(SHED_U[1], SHED_U[0]), 0.012)
        COL.append(lib.col_cyl((p.x, p.y), 0.09, G(p.x, p.y) - 0.2, H(w)))
    B.beam(P(L, 0, h0 - 0.08), P(L, D, H(D) - 0.08), 0.1, 0.16, 'wood_planks', '#4e3426')
    # roof: corrugated sheet with ribs up the slope
    over = 0.25
    zl, zh = H(-over) + 0.08, H(D + over * 0.2) + 0.08
    q = [P(-over, -over, zl), P(L + over, -over, zl), P(L + over, D + 0.05, zh), P(-over, D + 0.05, zh)]
    up_face(B, q, 'roof_corrugated', roofc)
    B.face([v - Vector((0, 0, 0.05)) for v in q[::-1]] if q else [], 'wood_planks', '#41372d')
    u = -over
    while u < L + over:
        B.beam(P(u, -over, zl + 0.012), P(u, D, zh + 0.012), 0.03, 0.02, 'metal', lib.shade(roofc, 1.12))
        u += 0.3
    for a, b in ((q[0], q[1]), (q[1], q[2]), (q[3], q[0]), (q[2], q[3])):
        B.beam(a - Vector((0, 0, 0.05)), b - Vector((0, 0, 0.05)), 0.03, 0.13, 'metal', '#3c4c3c')
    B.tube([q[0] + Vector((0, 0, -0.14)), q[1] + Vector((0, 0, -0.14))], 0.06, 'metal', '#3c4c3c', seg=6)
    # lower lean-to in front of the back half of the open end
    lt = [P(L - 0.2, 3.2, 4.2), P(L + 2.4, 3.2, 3.95), P(L + 2.4, D + 0.1, 4.75), P(L - 0.2, D + 0.1, 5.05)]
    up_face(B, lt, 'roof_corrugated', roofc)
    B.face([v - Vector((0, 0, 0.05)) for v in lt], 'wood_planks', '#41372d')
    for w in (3.3, D - 0.2):
        p = P(L + 2.25, w, 0)
        B.box(p.x, p.y, G(p.x, p.y) - 0.2, 3.95 + (w - 3.2) * 0.2, 0.11, 0.11, 'wood_planks', '#4e3426', 0.9)
        COL.append(lib.col_cyl((p.x, p.y), 0.08, G(p.x, p.y) - 0.2, 4.2))
    # four rows of tilted solar panels on metal racks
    for u0 in (3.3, 5.3, 7.3, 9.3):
        for k in range(5):
            w0, w1 = 0.3 + k * 1.04, 0.3 + k * 1.04 + 1.0
            lo0, lo1 = P(u0, w0, H(w0) + 0.3), P(u0, w1, H(w1) + 0.3)
            hi0, hi1 = P(u0 + 0.82, w0, H(w0) + 0.82), P(u0 + 0.82, w1, H(w1) + 0.82)
            top = [lo0, lo1, hi1, hi0]
            if (top[1] - top[0]).cross(top[3] - top[0]).z < 0:
                top = [top[1], top[0], top[3], top[2]]
            pv_panel(B, top)
            nn = (top[1] - top[0]).cross(top[3] - top[0]).normalized()
            B.face([v - nn * 0.02 for v in top[::-1]], 'metal', '#434a55')
            for t in (0.33, 0.66):
                B.beam(top[0].lerp(top[3], t) - nn * 0.028, top[1].lerp(top[2], t) - nn * 0.028, 0.012, 0.006, 'metal', '#a9aeb4')
        for du, dz in ((0.02, 0.26), (0.82, 0.78)):
            B.beam(P(u0 + du, 0.2, H(0.2) + dz), P(u0 + du, 5.55, H(5.55) + dz), 0.05, 0.05, 'metal', '#b9bec4')
        for w in (0.35, 1.65, 2.95, 4.25, 5.45):
            B.beam(P(u0 + 0.82, w, H(w) + 0.08), P(u0 + 0.82, w, H(w) + 0.78), 0.045, 0.045, 'metal', '#b9bec4')
            B.beam(P(u0 + 0.02, w, H(w) + 0.08), P(u0 + 0.02, w, H(w) + 0.27), 0.045, 0.045, 'metal', '#b9bec4')
            B.beam(P(u0 - 0.1, w, H(w) + 0.1), P(u0 + 0.95, w, H(w) + 0.1), 0.045, 0.035, 'metal', '#a3a8ae')
    bcol([(P(u, w, 0).x, P(u, w, 0).y) for u, w in ((0, 0), (9.3, 0), (9.3, D), (0, D))], 0.6, h1)
    # ---- contents of the open bay: split firewood, white big bags, a bicycle, leaning boards
    for u_, w_, ln, ht in ((10.0, 0.35, 1.8, 1.7), (9.75, 2.3, 2.6, 1.9), (10.1, 5.6, 1.6, 1.5)):
        z = 0.09
        row = 0
        while z < ht:
            a = -ln / 2 + (0.07 if row % 2 else 0)
            while a < ln / 2:
                r = rng.uniform(0.06, 0.1)
                c = P(u_ + (a if w_ < 1 else 0), w_ + (0 if w_ < 1 else a), 0)
                c.z = G(c.x, c.y) + z
                ax = Vector((SHED_W[0], SHED_W[1], 0)) if w_ < 1 else Vector((SHED_U[0], SHED_U[1], 0))
                side = Vector((ax.y, -ax.x, 0))
                ring = [side * math.cos(6.283 * i / 6 + row) * r + Vector((0, 0, math.sin(6.283 * i / 6 + row) * r)) for i in range(6)]
                fa, bk = [c + ax * 0.2 + v for v in ring], [c - ax * 0.2 + v for v in ring]
                wc_ = lib.shade('#8a6845', rng.uniform(0.6, 1.15))
                B.face(fa[::-1], 'wood_clean', wc_)
                B.face(bk, 'wood_clean', wc_)
                for i in range(6):
                    B.face((fa[i], fa[(i + 1) % 6], bk[(i + 1) % 6], bk[i]), 'bark', None)
                a += r * 2.0
            z += 0.155
            row += 1
    for u_, w_, s in ((11.4, 0.75, 1.0), (11.95, 1.35, 0.95), (12.35, 0.7, 0.8)):
        p = P(u_, w_, 0)
        g = G(p.x, p.y)
        ang_ = rng.uniform(0, 1.5)
        B.box(p.x, p.y, g, g + 0.72 * s, 0.6 * s, 0.6 * s, 'paint', '#d4d3cc', ang_, 0.09)
        B.box(p.x, p.y, g + 0.66 * s, g + 0.86 * s, 0.44 * s, 0.5 * s, 'paint', '#c6c5be', ang_ + 0.3, 0.07)
        for kx, ky in ((0.24, 0.24), (-0.24, 0.24), (0.24, -0.24), (-0.24, -0.24)):
            c_ = Vector((p.x + (kx * math.cos(ang_) - ky * math.sin(ang_)) * s, p.y + (kx * math.sin(ang_) + ky * math.cos(ang_)) * s, g + 0.7 * s))
            B.tube([c_, c_ + Vector((-kx * 0.2, -ky * 0.2, 0.16 * s)), c_ + Vector((-kx * 0.45, -ky * 0.45, 0.02))], 0.012, 'paint', '#b9b8b0', seg=4)
        COL.append(lib.col_cyl((p.x, p.y), 0.34 * s, g, g + 0.9))
    for i in range(11):                 # offcuts leaning against the front corner
        u_ = 10.9 + rng.uniform(-.7, .9)
        foot = P(u_, -0.75 + rng.uniform(-.2, .2), 0)
        foot.z = G(foot.x, foot.y)
        topp = P(u_ + rng.uniform(-.4, .4), -0.03, 0)
        topp.z = foot.z + rng.uniform(0.6, 1.5)
        B.beam(foot, topp, rng.uniform(.06, .14), 0.028, 'wood_planks', lib.shade('#a98a62', rng.uniform(.6, 1.15)))
    seg_col((P(10.2, -0.5, 0).x, P(10.2, -0.5, 0).y), (P(11.7, -0.5, 0).x, P(11.7, -0.5, 0).y), 0.3, 1.4)
    # Wykop wzdłuż szopy. Te same węzły siatki 1 m co w Terrain.load.
    depths = {(7, -41): .12, (7, -40): .21, (8, -39): .23, (8, -38): .20, (9, -37): .13}
    for x, n in depths:
        for i in (-1, 0):
            for j in (-1, 0):
                a, b = x+i, n+j
                if any((u, v) < (x, n) and a <= u <= a+1 and b <= v <= b+1 for u,v in depths):
                    continue
                q = [(a,b),(a+1,b),(a+1,b+1),(a,b+1)]
                for tri in (q[:3], [q[0],q[2],q[3]]):
                    if any(t in depths for t in tri):
                        up_face(B, [Vector((u,v,G(u,v)-depths.get((u,v),0)+(.032 if (u,v) in depths else -.021))) for u,v in tri],
                                'g_dirt', '#988f76')
    for i in range(34):
        u = 2.1 + i*.13
        p = P(u, -1.65 + rng.uniform(-.1,.1), 0)
        p.z = G(p.x,p.y)
        B.cyl(p-Vector((0,0,.07)),p+Vector((0,0,rng.uniform(.06,.17))),rng.uniform(.24,.38),
              'g_dirt',lib.shade('#a79a7c',rng.uniform(.75,1.05)),7,r2=.1)
    # Przekładki i stos tarcicy przy wykopie
    for u in (3.0, 5.9):
        a,b = P(u,-1.34,0),P(u,-.28,0)
        a.z,b.z = G(a.x,a.y)+.08,G(b.x,b.y)+.08
        B.beam(a,b,.12,.14,'wood_planks','#6b5034')
    for layer in range(3):
        for i in range(5-layer):
            w = -.43 - .185*i - .09*layer
            a,b = P(2.2+rng.uniform(-.18,.18),w,0), P(6.7+rng.uniform(-.15,.15),w,0)
            for pt in (a,b):
                pt.z = G(pt.x,pt.y) + .17 + layer*.06
            B.beam(a,b,.166,.055,'wood_clean',lib.shade('#bf9066',rng.uniform(.9,1.1)),.005)
    bicycle(B, P(12.3, 2.3, 0), math.atan2(SHED_W[1], SHED_W[0]))


def bicycle(B, p, ang):
    g = G(p.x, p.y)
    U = Vector((math.cos(ang), math.sin(ang), 0))
    c = Vector((p.x, p.y, g))
    Z = Vector((0, 0, 1))
    hubs = [c - U * 0.52 + Z * 0.31, c + U * 0.52 + Z * 0.31]
    for h in hubs:
        ring = [h + U * math.cos(6.283 * i / 18) * 0.3 + Z * math.sin(6.283 * i / 18) * 0.3 for i in range(18)]
        B.tube(ring, 0.022, 'rubber', '#161616', seg=6, closed=True)
        for i in range(0, 18, 3):
            B.cyl(h, ring[i], 0.003, 'metal', '#b0b4b8', 3, caps=False)
    bb, seat, head = c - U * 0.06 + Z * 0.3, c - U * 0.22 + Z * 0.78, c + U * 0.36 + Z * 0.8
    frame = '#d9c27e'
    for a, b in ((hubs[0], bb), (bb, seat), (bb, head), (hubs[0], seat), (head, hubs[1])):
        B.cyl(a, b, 0.018, 'paint', frame, 6)
    B.cyl(seat, seat + Z * 0.14, 0.012, 'metal', '#999999', 6)
    B.beam(seat + Z * 0.16 - U * 0.12, seat + Z * 0.16 + U * 0.1, 0.07, 0.04, 'rubber', '#222222')
    B.tube([head, head + Z * 0.24, head + Z * 0.27 - U * 0.14], 0.014, 'metal', '#999999', seg=5)
    COL.append(lib.col_cyl((p.x, p.y), 0.35, g, g + 1.0))


def ibc_and_tub():
    B = props
    x, n = 4.7, -42.7
    g = G(x, n)
    ang = math.atan2(SHED_U[1], SHED_U[0])
    B.box(x, n, g, g + 0.14, 1.2, 1.0, 'wood_planks', '#8b7357', ang)
    B.box(x, n, g + 0.15, g + 1.13, 1.1, 0.9, 'paint', '#c6cbcc', ang, 0.09)
    f = frame3((x, n), (math.cos(ang), math.sin(ang)), (-math.sin(ang), math.cos(ang)))
    for a, b in ((-0.58, -0.48), (0.58, -0.48), (0.58, 0.48), (-0.58, 0.48)):
        B.cyl(f(a, b, 0.14, g), f(a, b, 1.16, g), 0.014, 'metal', '#7d8288', 5)
    for k in range(1, 6):
        for b in (-0.48, 0.48):
            B.cyl(f(-0.58 + k * 0.193, b, 0.14, g), f(-0.58 + k * 0.193, b, 1.16, g), 0.008, 'metal', '#7d8288', 4)
    for z in (0.4, 0.66, 0.92, 1.16):
        for a, b in (((-0.58, -0.48), (0.58, -0.48)), ((0.58, -0.48), (0.58, 0.48)), ((0.58, 0.48), (-0.58, 0.48)), ((-0.58, 0.48), (-0.58, -0.48))):
            B.cyl(f(*a, z, g), f(*b, z, g), 0.01, 'metal', '#7d8288', 4)
    COL.append(lib.col_cyl((x, n), 0.66, g, g + 1.16))
    # old bathtub
    x, n = 6.0, -40.9
    g = G(x, n)
    f = frame3((x, n), SHED_U, SHED_W)

    def ring(a, b, z):
        return [f(math.copysign(abs(math.cos(t)) ** 0.5, math.cos(t)) * a, math.copysign(abs(math.sin(t)) ** 0.6, math.sin(t)) * b, z, g)
                for t in [6.283 * i / 20 for i in range(20)]]
    lo, hi, inr, bot = ring(0.66, 0.28, 0.06), ring(0.8, 0.36, 0.45), ring(0.73, 0.3, 0.45), ring(0.62, 0.22, 0.14)
    for a, b, c in ((lo, hi, '#c9c9c2'), (hi, inr, '#e4e4de'), (inr, bot, '#d4d4cd')):
        for i in range(20):
            j = (i + 1) % 20
            B.face((a[i], a[j], b[j], b[i]), 'paint', c, smooth=True)
    B.face(bot, 'paint', '#c4c4bc')
    COL.append(lib.col_cyl((x, n), 0.62, g, g + 0.5))


# ---------------------------------------------------------------- carport (finished state)
def carport():
    B = yard
    c1, c2, c3, c4 = CARPORT
    a = Vector((c2[0] - c1[0], c2[1] - c1[1], 0))
    b = Vector((c3[0] - c1[0], c3[1] - c1[1], 0))
    La, Lb = a.length, b.length
    a.normalize()
    b.normalize()
    zN, zS = 5.45, 4.05                          # beam height at the north / south post pair
    steel, timber, fascia = '#33383d', '#302220', '#303737'

    def P(s, t, z):                             # s along c1->c2, t along c1->c3
        v = Vector((c1[0], c1[1], 0)) + a * s + b * t
        v.z = z
        return v

    def beam_z(t):
        return zN + (zS - zN) * t / Lb
    for s, t in ((0, 0), (La, 0), (0, Lb), (La, Lb)):
        p = P(s, t, 0)
        g = G(p.x, p.y)
        B.cyl((p.x, p.y, g - 0.2), (p.x, p.y, g + 0.16), 0.13, 'concrete', '#a19d93', 10)
        B.box(p.x, p.y, g + 0.14, beam_z(t), 0.1, 0.1, 'metal', steel, math.atan2(a.y, a.x), 0.008)
        COL.append(lib.col_cyl((p.x, p.y), 0.08, g - 0.2, beam_z(t)))
    for t in (0, Lb):                           # cross beams along the car, with braces
        z = beam_z(t)
        B.beam(P(-0.55, t, z + 0.08), P(La + 0.55, t, z + 0.08), 0.12, 0.16, 'wood_clean', timber, 0.012)
        for s, k in ((0, 1), (0, -1), (La, 1), (La, -1)):
            if -0.6 < s + k * 0.6 < La + 0.6:
                B.beam(P(s, t, z - 0.7), P(s + k * 0.6, t, z), 0.09, 0.09, 'wood_clean', timber, 0.008)
    for s in (0, La):                           # side ties and braces down the slope
        B.beam(P(s, 0, zN - 0.85), P(s, Lb, zS - 0.45), 0.09, 0.12, 'wood_clean', timber, 0.008)
        for t, k in ((0, 1), (Lb, -1)):
            B.beam(P(s, t, beam_z(t) - 0.7), P(s, t + k * 0.6, beam_z(t + k * 0.6)), 0.09, 0.09, 'wood_clean', timber, 0.008)
    oa, on, os_ = 0.75, 0.55, 0.95

    def roof_z(t):
        return beam_z(t) + 0.34
    for i in range(7):                          # rafters
        s = -oa + 0.12 + i * (La + 2 * oa - 0.24) / 6
        B.beam(P(s, -on + 0.05, roof_z(-on) - 0.12), P(s, Lb + os_ - 0.05, roof_z(Lb + os_) - 0.12), 0.08, 0.16, 'wood_clean', '#312320')
    q = [P(-oa, -on, roof_z(-on)), P(La + oa, -on, roof_z(-on)), P(La + oa, Lb + os_, roof_z(Lb + os_)), P(-oa, Lb + os_, roof_z(Lb + os_))]
    up_face(B, q, 'roof_metal', '#4a5750')
    under = [v - Vector((0, 0, 0.035)) for v in q]
    if (under[1] - under[0]).cross(under[2] - under[0]).z > 0:
        under = under[::-1]
    B.face(under, 'paint', '#d5d8d6')
    for i in range(4):
        p0, p1 = q[i], q[(i + 1) % 4]
        B.beam(p0 - Vector((0, 0, 0.06)), p1 - Vector((0, 0, 0.06)), 0.045, 0.2, 'metal', fascia, 0.006)
    s = -oa + 0.2
    while s < La + oa:
        B.beam(P(s, -on, roof_z(-on) + 0.01), P(s, Lb + os_, roof_z(Lb + os_) + 0.01), 0.035, 0.018, 'metal', '#55635b')
        s += 0.35
    # grey block paving with a kerb, sunk into the slope
    def Q(s, t, lift):
        v = P(s, t, 0)
        v.z = G(v.x, v.y) + lift
        return v
    ns, nt = 18, 24
    s0, s1, t0, t1 = -0.45, La + 0.45, -0.3, Lb + 0.3
    for i in range(ns):
        for j in range(nt):
            u0, u1 = s0 + (s1 - s0) * i / ns, s0 + (s1 - s0) * (i + 1) / ns
            v0, v1 = t0 + (t1 - t0) * j / nt, t0 + (t1 - t0) * (j + 1) / nt
            c = lib.shade('#8d857c', rng.uniform(0.78, 1.12))
            up_face(B, [Q(u0 + .006, v0 + .006, 0.045), Q(u1 - .006, v0 + .006, 0.045), Q(u1 - .006, v1 - .006, 0.045), Q(u0 + .006, v1 - .006, 0.045)],
                    'concrete_ground', c)
    for j in range(8):                          # dark joint bed
        for i in range(4):
            u0, u1 = s0 + (s1 - s0) * i / 4, s0 + (s1 - s0) * (i + 1) / 4
            v0, v1 = t0 + (t1 - t0) * j / 8, t0 + (t1 - t0) * (j + 1) / 8
            up_face(B, [Q(u0, v0, 0.036), Q(u1, v0, 0.036), Q(u1, v1, 0.036), Q(u0, v1, 0.036)], 'concrete_ground', '#4d4a44')
    for p0, p1 in (((s0, t0), (s1, t0)), ((s0, t1), (s1, t1)), ((s0, t0), (s0, t1))):
        for k in range(5):
            u = (p0[0] + (p1[0] - p0[0]) * k / 5, p0[1] + (p1[1] - p0[1]) * k / 5)
            v = (p0[0] + (p1[0] - p0[0]) * (k + 1) / 5, p0[1] + (p1[1] - p0[1]) * (k + 1) / 5)
            B.beam(Q(*u, 0.04), Q(*v, 0.04), 0.09, 0.07, 'concrete', '#8b877f', 0.008)
    # low timber rail on the house side
    B.beam(Q(1.0, -0.12, 0.2), Q(La + 0.2, -0.12, 0.2), 0.08, 0.13, 'wood_clean', timber, 0.01)
    seg_col((P(1.4, -0.12, 0).x, P(1.4, -0.12, 0).y), (P(La + 0.2, -0.12, 0).x, P(La + 0.2, -0.12, 0).y), 0.07, 0.35)


# ---------------------------------------------------------------- dog kennel
def kennel():
    B = yard
    f = frame3(KENNEL_O, KENNEL_U, KENNEL_V)
    g = G(f(0.5, 0.7).x, f(0.5, 0.7).y)

    def K(u, v, z):
        return f(u, v, z, g)

    def slab(u0, u1, v0, v1, z0, z1, col, mat='wood_planks'):
        B.obox(K(u0, v0, z0), K(u1, v0, z0) - K(u0, v0, z0), K(u0, v1, z0) - K(u0, v0, z0), (0, 0, z1 - z0), mat, col, 0.008)
    for v in (0.2, 0.68, 1.16):                 # pallet
        for u in (0.28, 0.92, 1.56):
            slab(u - 0.06, u + 0.06, v - 0.06, v + 0.06, -0.02, 0.1, '#7d6b52')
    for i in range(6):
        slab(0.2 + i * 0.26, 0.2 + i * 0.26 + 0.19, 0.12, 1.26, 0.1, 0.135, lib.shade('#8f7d62', rng.uniform(.8, 1.15)))
    for u, w_, v0, v1 in ((0.45, 0.09, 0.2, 1.22), (1.42, 0.09, 0.18, 1.18), (0.95, 0.07, 0.3, 0.55)):     # uprights and stacked old boards
        slab(u - 0.05, u + 0.05, v0, v0 + 0.1, 0.13, 0.86, '#6d5c46')
        slab(u - 0.05, u + 0.05, v1 - 0.1, v1, 0.13, 0.86, '#6d5c46')
    for i in range(6):
        z0 = 0.14 + i * 0.125
        for v in (0.19, 1.19):
            du = rng.uniform(-.09, .09)
            if v > 1 and i in (2, 3):
                slab(0.95 + du, 1.55 + du, v, v + 0.035, z0, z0 + 0.1, lib.shade('#8c7a5e', rng.uniform(.7, 1.15)))
            else:
                slab(0.4 + du, 1.52 + du, v, v + 0.035, z0, z0 + 0.1, lib.shade('#8c7a5e', rng.uniform(.7, 1.15)))
        slab(1.47, 1.5, 0.24, 1.16, z0, z0 + 0.1, lib.shade('#7b6a52', rng.uniform(.75, 1.1)))
    B.face([K(0.5, 0.3, 0.14), K(1.4, 0.3, 0.14), K(1.4, 0.3, 0.8), K(0.5, 0.3, 0.8)], 'rubber', '#15110d')
    for i in range(5):                          # loose boards on top and beside
        c = lib.shade('#857257', rng.uniform(.7, 1.15))
        B.beam(K(rng.uniform(.4, .7), 0.3 + i * 0.2, 0.9 + 0.02 * i), K(rng.uniform(1.5, 1.95), 0.25 + i * 0.22, rng.uniform(.82, .96)), 0.13, 0.03,
               'wood_planks', c)

    def sheet(prof, v0, v1, mat, col, dz=0.0, thick=0.012, twist=0.0):
        for (u0, z0), (u1, z1) in zip(prof, prof[1:]):
            q = [K(u0, v0, z0 + dz), K(u1, v0, z1 + dz), K(u1, v1, z1 + dz + twist), K(u0, v1, z0 + dz + twist)]
            if (q[1] - q[0]).cross(q[3] - q[0]).z < 0:
                q = q[::-1]
            B.face(q, mat, col)
            B.face([p - Vector((0, 0, thick)) for p in q[::-1]], mat, lib.shade(col, 0.6))
            for v, t in ((v0, 0.0), (v1, twist)):
                B.beam(K(u0, v, z0 + dz + t), K(u1, v, z1 + dz + t), 0.02, 0.024, mat, lib.shade(col, 1.1))
    # the big dull galvanised sheet leaning over the dog's place, an older red-brown one under it
    sheet([(-0.55, 0.5), (0.1, 0.93), (0.72, 1.27), (1.2, 1.33)], 0.22, 1.4, 'metal', '#878e93', 0.012, twist=-0.3)
    sheet([(-0.42, 0.55), (0.1, 0.9), (0.72, 1.23), (1.45, 1.16)], -0.04, 0.6, 'rust', '#8a5a50', -0.035)
    for u, v in ((-0.5, 1.3),):
        B.cyl(K(u, v, -0.05), K(u, v, 0.5), 0.028, 'wood_planks', '#6a5a46', 6)
    for i in range(34):                         # the chain
        p = f(-0.05 + 0.04 * i + 0.1 * math.sin(i * 0.3), 1.25 + 0.035 * i)
        B.tube([Vector((p.x + 0.028 * math.cos(6.283 * j / 8), p.y + 0.018 * math.sin(6.283 * j / 8), G(p.x, p.y) + 0.03 + 0.008 * (i % 2))) for j in range(8)],
               0.005, 'rust', None, seg=4, closed=True)
    bcol([(p.x, p.y) for p in (K(0.3, 0.1, 0), K(1.6, 0.1, 0), K(1.6, 1.25, 0), K(0.3, 1.25, 0))], g - 0.2, g + 1.3)
    # bare soil, stones, brick pieces and weeds in front
    for u, v, r in ((-0.1, 0.8, 0.65), (0.5, 1.8, 0.75), (-0.3, 1.7, 0.6), (1.3, 1.7, 0.55), (0.2, 2.4, 0.55)):
        p = f(u, v)
        decal(B, p.x, p.y, r, 'g_dirt', '#aeb0ac', 0.02 + rng.uniform(0, .004), 11)
    for i in range(130):
        u, v = rng.uniform(-0.6, 1.6), rng.uniform(1.25, 2.7)
        p = f(u, v)
        s = rng.uniform(0.02, 0.07) if i % 13 else rng.uniform(.1, .15)
        brick = i % 9 == 0
        B.box(p.x, p.y, G(p.x, p.y), G(p.x, p.y) + 0.02 + s * 0.5, s * 1.7, s, 'brick_red' if brick else 'concrete',
              None if brick else lib.shade('#c9c2b2', rng.uniform(.7, 1.1)), rng.uniform(0, 3.1))
    for i in range(420):
        u, v = rng.uniform(-0.8, 0.1), rng.uniform(0.9, 2.0)
        if i % 3 == 0:
            u, v = rng.uniform(-1.1, -0.55), rng.uniform(0.1, 1.2)
        p = f(u, v)
        leaf(B, Vector((p.x, p.y, G(p.x, p.y) + rng.uniform(0.02, 0.13))), 0.035, rng.choice(('#4f7a2c', '#5f8a30', '#416524')))


# ---------------------------------------------------------------- swing, pipe rail, shrubs
def swing():
    B = yard
    c = (13.4, -43.6)
    ang = math.radians(46)
    f = frame3(c, (math.cos(ang), math.sin(ang)), (-math.sin(ang), math.cos(ang)))
    g = G(*c)
    log, r = '#7a4a30', 0.065

    def P(u, v, z):
        return f(u, v, z, g)
    for u in (-0.95, 0.95):
        for v in (-0.85, 0.85):
            p = P(u, v, 0)
            B.cyl((p.x, p.y, G(p.x, p.y) - 0.05), P(u, -v * 0.08, 2.14), r, 'wood_clean', log, 8)
            COL.append(lib.col_cyl((p.x, p.y), 0.09, g - 0.3, g + 0.6))
        B.cyl(P(u, -0.52, 0.85), P(u, 0.52, 0.85), r * 0.7, 'wood_clean', log, 8)
    B.cyl(P(-1.2, 0, 2.08), P(1.2, 0, 2.08), r * 1.15, 'wood_clean', log, 10)
    for i in range(5):                          # slatted seat and back, facing the house
        B.beam(P(-0.72, -0.2 + i * 0.11, 0.55), P(0.72, -0.2 + i * 0.11, 0.55), 0.09, 0.03, 'wood_clean', '#8a5636', 0.006)
    for i in range(3):
        B.beam(P(-0.72, -0.26 - i * 0.04, 0.68 + i * 0.16), P(0.72, -0.26 - i * 0.04, 0.68 + i * 0.16), 0.02, 0.11, 'wood_clean', '#8a5636', 0.006)
    for u in (-0.72, 0.72):
        B.beam(P(u, -0.22, 0.52), P(u, -0.36, 1.1), 0.05, 0.05, 'wood_clean', log)
        B.beam(P(u, -0.24, 0.52), P(u, 0.26, 0.52), 0.05, 0.06, 'wood_clean', log)
        for v in (-0.2, 0.22):
            B.cyl(P(u, v, 0.55), P(u, 0, 2.05), 0.008, 'metal', '#4c4c4c', 4)
    bcol([(p.x, p.y) for p in (P(-0.8, -0.35, 0), P(0.8, -0.35, 0), P(0.8, 0.3, 0), P(-0.8, 0.3, 0))], g - 0.2, g + 1.1)


def pipe_rail():
    pts = [(15.35, -44.55), (16.75, -45.4), (18.15, -46.25)]
    top = max(G(*p) for p in pts) + 1.22
    for p in pts:
        fence.cyl((p[0], p[1], G(*p) - 0.2), (p[0], p[1], top), 0.034, 'metal', '#666c73', 8)
    fence.cyl((pts[0][0] - 0.3, pts[0][1] + 0.18, top), (pts[-1][0] + 0.3, pts[-1][1] - 0.18, top), 0.04, 'metal', '#70767d', 8)
    seg_col(pts[0], pts[-1], 0.05, 1.3)


def garden():
    B = props
    greens = ('#46682a', '#55792f', '#3b5a26', '#67883a')
    shrub(B, 17.3, -45.3, 0.75, 0.95, greens, 420, 0.06, flower='#d9869f')       # pink hydrangea
    shrub(B, 16.0, -46.0, 0.8, 1.5, greens, 380)
    shrub(B, 19.0, -44.7, 0.7, 1.3, greens, 300)
    shrub(B, 6.55, -46.6, 0.75, 1.55, greens, 420)                                  # right of the gate
    shrub(B, 13.0, -48.9, 1.05, 2.0, greens, 650, 0.08)                             # big bush left of the gate
    shrub(B, 11.6, -46.3, 0.35, 0.7, greens, 90)


# ---------------------------------------------------------------- ground of the yard
def meadow(B, x, n, z, h, count, rnd):
    # Krótkie, rozchylone źdźbła. Ciemna nasada i prześwietlone końcówki.
    for _ in range(count):
        a = rnd.uniform(0, math.tau)
        u = Vector((math.cos(a), math.sin(a), 0))
        w = Vector((-u.y, u.x, 0)) * rnd.uniform(.0025, .0055)
        v = Vector((x, n, z)) + u * rnd.uniform(.002, .025)
        tip = v + (u * rnd.uniform(.18, .8) + Vector((0, 0, 1))) * h * rnd.uniform(.58, 1.15)
        c = lib.lin(rnd.choice(('#80994c', '#9bac55', '#63803c', '#739644')))
        root = tuple(t * .28 for t in c)
        B.face([v - w, v + w, tip], 'paint', cols=[root, root, c])


def yard_ground():
    B = yard
    # concrete grass pavers: green bed and a lattice of concrete webs over it
    area = [(11.0, -21.6), (15.2, -22.6), (16.2, -31.4), (11.0, -33.6)]
    red = [(14.35, -22.3), (17.2, -22.9), (16.6, -25.7), (14.5, -25.0)]
    # Kostka ma własną podsypkę. Nie nakładaj na nią trawnika ani kratki.
    def open_cell(x, n):
        return not (x < 12.46 and n > -28.06) and inpoly((x, n), area) and not inpoly((x, n), red)
    grass = random.Random(190)
    for i in range(26):
        for j in range(60):
            x, n = 11 + i * .2, -33.6 + j * .2
            if open_cell(x + .1, n + .1):
                up_face(B, [Vector((a, b, G(a, b) + .049)) for a, b in
                            ((x, n), (x + .2, n), (x + .2, n + .2), (x, n + .2))], 'g_grass', '#90ce75')
    ang = math.radians(28)
    for d0 in (ang, ang + math.pi / 2):
        ux, uy = math.cos(d0), math.sin(d0)
        for i in range(-30, 31):
            ox, oy = 13.5 - uy * i * 0.25, -27.5 + ux * i * 0.25
            prev = None
            for k in range(-32, 33):
                p = (ox + ux * k * 0.25, oy + uy * k * 0.25)
                ok = open_cell(*p)
                if ok and d0 == ang:
                    x, n = p[0] + (ux - uy) * .125, p[1] + (uy + ux) * .125
                    if open_cell(x, n) and grass.random() < .9:
                        for _ in range(grass.randint(2, 5)):
                            a, b = x + grass.uniform(-.05, .05), n + grass.uniform(-.05, .05)
                            meadow(B, a, b, G(a, b) + .046, grass.uniform(.045, .115), 5, grass)
                if ok and prev and rng.random() > 0.02:
                    s = rng.uniform(.028,.035)
                    q = [(prev[0] - uy * s, prev[1] + ux * s), (prev[0] + uy * s, prev[1] - ux * s),
                         (p[0] + uy * s, p[1] - ux * s), (p[0] - uy * s, p[1] + ux * s)]
                    up_face(B, [Vector((a, b, G(a, b) + (0.072 if d0 == ang else 0.074))) for a, b in q], 'concrete_ground',
                            lib.shade('#d2c8b3', rng.uniform(.84, 1.06)))
                prev = p if ok else None
    # reddish hexagonal pavers by the house wall
    r = 0.115
    for i in range(-2, 22):
        for j in range(-2, 24):
            cx = 14.2 + i * r * 1.5
            cy = -26.0 + j * r * 1.732 + (r * 0.866 if i % 2 else 0)
            if inpoly((cx, cy), red):
                c = lib.shade('#a96a5c', rng.uniform(0.82, 1.15))
                ring = [Vector((cx + r * 0.95 * math.cos(1.047 * k), cy + r * 0.95 * math.sin(1.047 * k), 0)) for k in range(6)]
                for v in ring:
                    v.z = G(v.x, v.y) + 0.078
                up_face(B, ring, 'paving', c)
    for x, n, rr, h in ((15.9, -23.35, 0.2, 0.68), (15.85, -25.2, 0.19, 0.95)):    # two upright log stumps
        g = G(x, n)
        B.tube([(x, n, g - 0.05), (x, n, g + 0.1), (x, n, g + h * 0.5), (x, n, g + h)], rr, 'bark', None, seg=14,
               radii=[rr * 1.2, rr * 1.04, rr, rr * 0.93])
        ring = [(x + rr * 0.9 * math.cos(6.283 * k / 14), n + rr * 0.9 * math.sin(6.283 * k / 14), g + h + 0.012) for k in range(14)]
        B.face(ring, 'wood_clean', '#b08a62')
        COL.append(lib.col_cyl((x, n), rr + 0.03, g, g + h))
    B.cyl((15.9, -23.35, G(15.9, -23.35) + 0.69), (15.9, -23.35, G(15.9, -23.35) + 0.74), 0.11, 'rust', None, 12)
    # Niska darń między koleinami
    def tuft(x, n, h):
        meadow(B, x, n, G(x, n) - .004, h * .72, 5, grass)
    for cx, cn, rx, rn, k in ((10.6, -35.0, 1.9, 2.6, 420), (9.4, -40.5, 1.6, 2.0, 260), (13.6, -37.0, 1.2, 1.8, 200),
                              (15.4, -34.5, 1.4, 1.2, 160), (10.0, -45.0, 1.3, 1.4, 130)):
        for _ in range(k):
            x, n = rng.gauss(cx, rx * 0.6), rng.gauss(cn, rn * 0.6)
            if not inpoly((x, n), area):
                tuft(x, n, 0.09)
    path = ROUTE[8:12]
    for a, b in zip(path, path[1:]):
        for k in range(int(math.dist(a, b) / 0.12)):
            for off in (-0.72, 0.72):
                p = along(a, b, k * 0.12, off + rng.gauss(0, .1))
                if not inpoly(p, area):
                    tuft(p[0], p[1], 0.07)


# ---------------------------------------------------------------- bins corner
STROKE = {'S': [((1, 1.75), (.75, 2), (.25, 2), (0, 1.75), (0, 1.25), (.25, 1), (.75, 1), (1, .75), (1, .25), (.75, 0), (.25, 0), (0, .25))],
          'Z': [((0, 2), (1, 2), (0, 0), (1, 0))], 'K': [((0, 0), (0, 2)), ((1, 2), (0, .9), (1, 0))],
          'Ł': [((0, 2), (0, 0), (1, 0)), ((-.2, .8), (.6, 1.25))], 'O': [((.25, 0), (0, .25), (0, 1.75), (.25, 2), (.75, 2), (1, 1.75), (1, .25), (.75, 0), (.25, 0))]}


def wheelie(B, x, n, col, text=None):
    """240 l bin with its front towards +x"""
    g = G(x, n)

    def ring(d, w, z, shift=0.0):
        return [Vector((x + shift + sx * d / 2, n + sy * w / 2, g + z)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    lo, hi = ring(0.54, 0.46, 0.04), ring(0.7, 0.57, 0.98)
    for i in range(4):
        j = (i + 1) % 4
        B.face((lo[i], lo[j], hi[j], hi[i]), 'paint', col)
    B.face(lo[::-1], 'paint', col)
    B.obox(ring(0.74, 0.62, 0.96)[0], (0.74, 0, 0), (0, 0.62, 0), (0, 0, 0.07), 'paint', lib.shade(col, 0.92), 0.018)
    B.obox((x - 0.34, n - 0.3, g + 1.03), (0.66, 0, 0), (0, 0.6, 0), (0, 0, 0.045), 'paint', lib.shade(col, 1.08), 0.018)
    B.cyl((x - 0.4, n - 0.27, g + 1.0), (x - 0.4, n + 0.27, g + 1.0), 0.02, 'paint', col, 6)
    for k in (-0.27, 0.27):
        B.cyl((x - 0.25, n + k - 0.04, g + 0.11), (x - 0.25, n + k + 0.04, g + 0.11), 0.11, 'rubber', '#151515', 12)
    if text:
        def F(y, z, d=0.006):                   # on the sloping front face
            return Vector((x + 0.27 + 0.08 * (z - 0.04) / 0.94 + d, n + y, g + z))
        B.face([F(-0.16, 0.45), F(0.16, 0.45), F(0.16, 0.86), F(-0.16, 0.86)], 'paint', '#e4e2da')
        w, hh, u = 0.04, 0.032, -0.135
        for ch in text:
            for line in STROKE[ch]:
                B.tube([F(u + px * w, 0.76 + py * hh, 0.011) for px, py in line], 0.0055, 'rubber', '#141414', seg=4)
            u += 0.056
        for y0, y1, z in ((-0.11, 0.11, 0.53), (-0.09, 0.09, 0.5)):
            B.beam(F(y0, z, 0.01), F(y1, z, 0.01), 0.006, 0.004, 'rubber', '#222222')
        B.tube([F(0.055 * math.cos(6.283 * i / 14), 0.645 + 0.055 * math.sin(6.283 * i / 14), 0.011) for i in range(14)], 0.004, 'rubber', '#333333',
               seg=4, closed=True)
    bcol([(x - 0.38, n - 0.31), (x + 0.38, n - 0.31), (x + 0.38, n + 0.31), (x - 0.38, n + 0.31)], g, g + 1.1)


def bins_corner():
    B = props
    # wall behind: rubble stone below, white brick above
    w0, w1 = (7.55, -23.2), (7.15, -29.6)
    fr = lib._Frame(w1, w0)
    g = G(*w0)
    fr.box(fence, 0, fr.L, 1.2, g + 1.35, -0.14, 0.14, 'limestone', None, 0.02)
    fr.box(fence, 0, fr.L, g + 1.35, g + 2.45, -0.12, 0.12, 'brick_white', '#d6d1c4', 0.008)
    fr.box(fence, -0.03, fr.L + 0.03, g + 2.45, g + 2.52, -0.15, 0.15, 'concrete', '#8f8b83', 0.015)
    out = 1.0 if fr.N.x > 0 else -1.0
    for i in range(240):
        u, z = rng.uniform(0.1, fr.L - 0.1), rng.uniform(1.4, g + 1.3)
        d = out * 0.14
        fr.box(fence, u - rng.uniform(.06, .16), u + rng.uniform(.06, .16), z - rng.uniform(.04, .09), z + rng.uniform(.04, .09),
               min(d, d + out * 0.035), max(d, d + out * 0.035), 'limestone', None)
    seg_col(w0, w1, 0.15, 2.5)
    wheelie(B, 8.55, -23.65, '#4d6b33', 'SZKŁO')
    wheelie(B, 8.5, -22.98, '#d9b514')
    # four full grey sacks
    for x, n, s, lean in ((8.5, -24.55, 1.0, -0.03), (8.3, -25.0, 0.92, 0.02), (8.6, -25.4, 0.88, 0.05), (8.75, -25.95, 0.62, 0.1)):
        g = G(x, n)
        col = rng.choice(('#7c8083', '#6d7175', '#8b8f92'))
        # Popiół rozpiera dół, folia marszczy się przy zawiązanym węźle.
        rings = []
        for j, (z, r) in enumerate(((0,.18),(.05,.25),(.19,.265),(.32,.255),(.44,.248),
                                     (.54,.24),(.64,.217),(.71,.18),(.79,.055),(.81,.032),(.85,.09),(.89,.115))):
            row = []
            for i in range(22):
                a = math.tau * i / 22
                rad = s * r * (1 + .055 * math.sin(5*a + z*3) + (.16 if z > .68 else .044)*math.sin(9*a + z) + rng.uniform(-.04,.04))
                row.append(Vector((x + lean*z*2.7 + math.cos(a)*rad, n + .14*z + math.sin(a)*rad*.92,
                                   g + s*(z + rng.uniform(-.014,.014) + .025*z*math.sin(3*a)))))
            if rings:
                for i in range(22):
                    B.face([rings[-1][i-1], rings[-1][i], row[i], row[i-1]], 'paint', lib.shade(col, rng.uniform(.76,.87)))
            rings.append(row)
        B.face(rings[-1], 'paint', '#434448')
        B.cyl((x+lean*2.16,n+.112,g+.803*s),(x+lean*2.16,n+.112,g+.818*s),.051*s,'rubber','#332f2c',12)
        COL.append(lib.col_cyl((x, n), 0.26 * s, g, g + 0.9 * s))
    # black crate with flower pots, a stack of pots beside it
    x, n = 9.08, -24.72
    g = G(x, n)
    for z in (0.02, 0.1, 0.2):
        for px, py, sx, sy in ((x - 0.2, n - 0.3, 0.4, 0.02), (x - 0.2, n + 0.28, 0.4, 0.02), (x - 0.2, n - 0.3, 0.02, 0.6), (x + 0.18, n - 0.3, 0.02, 0.6)):
            B.obox((px, py, g + z), (sx, 0, 0), (0, sy, 0), (0, 0, 0.045), 'rubber', '#16171a')
    B.cyl((x - 0.02, n - 0.18, g + 0.15), (x + 0.05, n + 0.1, g + 0.2), 0.1, 'paint', '#202226', 12, r2=0.13)
    for k in range(4):
        B.cyl((9.0, -24.2, g + k * 0.05), (9.0, -24.2, g + 0.09 + k * 0.05), 0.11, 'paint', '#1c1d20', 12, r2=0.135)
    bcol([(8.85, -25.05), (9.3, -25.05), (9.3, -24.1), (8.85, -24.1)], g, g + 0.3)
    # grass strip, kerb and octagon-and-square cobbles with mossy joints
    for i in range(14):
        n0, n1 = -28.0 + i * 0.5, -27.5 + i * 0.5
        for j in range(12):
            x0, x1 = 7.66 + .22*j, 7.88 + .22*j
            up_face(B, [Vector((a, b, G(a, b) + .026)) for a, b in
                        ((x0, n0), (x1, n0), (x1, n1), (x0, n1))], 'g_grass', '#82bf6a')
            for _ in range(15):
                a, b = rng.uniform(x0, x1), rng.uniform(n0, n1)
                meadow(B, a, b, G(a, b) + .021, rng.uniform(.045, .095), 6, rng)
        B.beam((10.34, n0 + .005, G(10.34, n0) + .038), (10.34, n1 - .005, G(10.34, n1) + .038), 0.08, .062, 'concrete', '#8d877c', 0.008)
        # Zbyt duże czworokąty przecinały nawierzchnię na nierównościach.
        for j in range(10):
            x0, x1 = 10.38 + .2*j, 10.58 + .2*j
            for b0 in (n0, n0 + .25):
                up_face(B, [Vector((a,b,G(a,b)+.042)) for a,b in
                            ((x0,b0),(x1,b0),(x1,b0+.25),(x0,b0+.25))], 'concrete_ground', '#625a4f')
    s = 0.2
    cols = ('#aca392', '#9d9587', '#b6ac9a', '#948f86')
    for i in range(10):
        for j in range(34):
            cx, cy = 10.48 + i * s, -27.9 + j * s
            for ox, oy, rad, k in ((0, 0, 0.103, 8), (s / 2, s / 2, 0.052, 4)):
                if cx + ox > 12.36 or cy + oy > -21.1:
                    continue
                off = math.pi / 8 if k == 8 else math.pi / 4
                ring = [Vector((cx + ox + rad * math.cos(off + 6.283 * t / k), cy + oy + rad * math.sin(off + 6.283 * t / k), 0)) for t in range(k)]
                for v in ring:
                    v.z = G(v.x, v.y) + 0.07
                up_face(B, ring, 'concrete_ground', lib.shade(rng.choice(cols), rng.uniform(.92, 1.08)))
    # hazel branching out over the sacks, a few yellow leaves
    hz = ('#54772b', '#72953b', '#446225', '#869941', '#657432')
    for x, n, r, h, k in ((7.95, -25.2, 0.9, 2.7, 650), (7.9, -23.9, 0.75, 2.5, 420), (8.0, -26.5, 0.9, 2.3, 450), (8.75, -26.35, 1.15, 3.4, 1000)):
        shrub(B, x, n, r, h, hz, k * 2, .081, 7, hazel=True)


# ====================================================================== props
def pallet_stack(B, x, n, ang, k=3):
    g = G(x, n)
    U = Vector((math.cos(ang), math.sin(ang), 0))
    W = Vector((-U.y, U.x, 0))
    c = Vector((x, n, g))
    for i in range(k):
        z = i * 0.15 + random.uniform(0, 0.005)
        o = c + W * random.uniform(-.05, .05) + Vector((0, 0, z))
        for j in range(3):
            B.obox(o - U * 0.6 + W * (-0.4 + j * 0.355), U * 1.2, W * 0.09, (0, 0, 0.09), 'wood_planks', '#a58b66')
        for j in range(6):
            B.obox(o - U * 0.6 + U * j * 0.21 - W * 0.4 + Vector((0, 0, 0.09)), U * 0.14, W * 0.8, (0, 0, 0.025),
                   'wood_planks', '#b59b74')
    COL.append(lib.col_cyl((x, n), 0.6, g, g + k * 0.15))





def firewood(B, x, n, ang, length, h):
    g0 = G(x, n)
    U = Vector((math.cos(ang), math.sin(ang), 0))
    W = Vector((-U.y, U.x, 0))
    c = Vector((x, n, g0))
    z = 0.09
    row = 0
    while z < h:
        s = -length / 2 + (0.08 if row % 2 else 0)
        while s < length / 2:
            r = random.uniform(0.055, 0.095)
            p = c + U * s + Vector((0, 0, z + random.uniform(-0.02, 0.02)))
            dep = 0.2 + random.uniform(-0.03, 0.03)
            sg = 7
            ring = [U * math.cos(2 * math.pi * i / sg) * r + Vector((0, 0, math.sin(2 * math.pi * i / sg) * r)) for i in range(sg)]
            f = [p + W * dep + v for v in ring]
            bk = [p - W * dep + v for v in ring]
            colr = lib.shade('#c79a66', random.uniform(0.8, 1.15))
            B.face(f[::-1], 'wood_clean', colr)
            B.face(bk, 'wood_clean', colr)
            for i in range(sg):
                j = (i + 1) % sg
                B.face((bk[i], bk[j], f[j], f[i])[::-1], 'bark', None)
            s += r * 2.05
        z += 0.145
        row += 1
    for k in (-1, 1):
        p = c + U * k * (length / 2 + 0.1)
        B.box(p.x, p.y, g0, g0 + h + 0.1, 0.07, 0.07, 'wood_planks', '#6e5a43', ang)
    # cover sheet
    B.obox(c - U * (length / 2 + 0.2) - W * 0.3 + Vector((0, 0, h + 0.06)), U * (length + 0.4), W * 0.6, (0, 0, 0.03),
           'rust', None)
    seg_col((x - U.x * length / 2, n - U.y * length / 2), (x + U.x * length / 2, n + U.y * length / 2), 0.25, h)


def bin_(B, x, n, ang, col):
    g = G(x, n)
    B.box(x, n, g + 0.06, g + 1.0, 0.55, 0.62, 'paint', col, ang, 0.06)
    B.box(x, n, g + 1.0, g + 1.09, 0.6, 0.7, 'paint', lib.shade(col, 0.8), ang, 0.03)
    u = Vector((math.cos(ang), math.sin(ang), 0))
    w = Vector((-u.y, u.x, 0))
    for k in (-1, 1):
        c = Vector((x, n, g + 0.1)) + w * 0.27 + u * k * 0.24
        B.cyl(c - u * 0.04, c + u * 0.04, 0.1, 'rubber', '#151515', 10)
    COL.append(lib.col_cyl((x, n), 0.38, g, g + 1.1))


def butt(B, x, n, col='#2d4f7a'):
    g = G(x, n)
    B.tube([(x, n, g), (x, n, g + 0.08), (x, n, g + 0.45), (x, n, g + 0.82), (x, n, g + 0.9)], 0.3, 'paint', col,
           seg=32, radii=[0.27, 0.3, 0.33, 0.3, 0.27])
    B.cyl((x, n, g + 0.9), (x, n, g + 0.93), 0.29, 'rubber', '#1a1a1a', 32)
    COL.append(lib.col_cyl((x, n), 0.33, g, g + 0.95))








POLE = (3.74, -0.18)      # fitted to the Street View photo of the gate (no survey point exists)


def power_pole(B, p, top_h, ang, arms=True, leg=0.44):
    """reinforced-concrete lattice pole (ZN)"""
    g = G(*p)
    U = Vector((math.cos(ang), math.sin(ang), 0))
    W = Vector((-U.y, U.x, 0))
    c = Vector((p[0], p[1], 0))
    H = top_h - g
    hw = lambda z: (leg - (leg - 0.2) * z / H) / 2

    def legp(s, z):
        return c + U * s * hw(z) + Vector((0, 0, g + z))
    n = 8
    for s in (-1, 1):
        for i in range(n):
            z0, z1 = -0.4 if i == 0 else H * i / n, H * (i + 1) / n
            B.beam(legp(s, max(z0, 0)) + Vector((0, 0, min(z0, 0))), legp(s, z1), 0.15, 0.095, 'concrete', '#77726a', 0.016)
    z = 0.35
    while z < H - 0.2:
        B.beam(legp(-1, z), legp(1, z), 0.11, 0.085, 'concrete', '#6f6a62', 0.012)
        z += 0.52
    B.beam(legp(-1, H - 0.08), legp(1, H - 0.08), 0.17, 0.16, 'concrete', '#6f6a62', 0.015)
    pins = []
    if arms:
        for dz, w in ((-0.12, 0.62), (-0.48, 0.5)):
            z = g + H + dz
            a, b = c - U * w + Vector((0, 0, z)), c + U * w + Vector((0, 0, z))
            B.beam(a, b, 0.06, 0.06, 'rust', None, 0.006)
            for q in (a, b):
                B.cyl(q, q + Vector((0, 0, 0.09)), 0.012, 'metal', '#555555', 6)
                B.cyl(q + Vector((0, 0, 0.09)), q + Vector((0, 0, 0.17)), 0.042, 'paint', '#e8e8e2', 8, r2=0.028)
                pins.append(q + Vector((0, 0, 0.15)))
    COL.append(lib.col_cyl(p, leg / 2, g - 0.4, g + H))
    return pins


def wire(B, a, b, sag=0.25, r=0.007, col='#141414'):
    a, b = Vector(a), Vector(b)
    pts = []
    for i in range(15):
        t = i / 14
        p = a.lerp(b, t)
        p.z -= sag * 4 * t * (1 - t)
        pts.append(p)
    B.tube(pts, r, 'rubber', col, seg=3, caps=False)


def poles_and_wires():
    B = props
    W = lib.Builder()    # overhead wires: a node of podole10_gate.glb, where facades_apply cannot cut them over replaced houses
    ang = math.atan2(GU[1], GU[0])
    main = power_pole(B, POLE, G(*POLE) + 8.9, ang)
    across = power_pole(B, (-10.6, 12.4), G(-10.6, 12.4) + 9.3, math.radians(20))
    # wires meet the pole where Street View has it (triangulated (-10.1, 14.2)); data/facades/podole.json draws that pole
    across = [Vector(p) + Vector((0.5, 1.8, 0)) for p in across]
    north = power_pole(B, (12.6, 34.8), G(12.6, 34.8) + 9.2, math.radians(-40))
    east = power_pole(B, (-17.5, -52.0), G(-17.5, -52.0) + 8.5, 0.5)
    for i in range(4):
        wire(W, main[i], across[i], 0.18)
        wire(W, across[i], north[i], 0.45)
    wire(W, across[0], east[0], 0.8)
    wire(W, across[2], east[2], 0.8)
    bp = (15.75, -50.75)
    top = G(*bp) + 11.3
    power_pole(B, bp, top, math.radians(65), arms=False, leg=0.36)
    U = Vector((math.cos(math.radians(65)), math.sin(math.radians(65)), 0))
    D_ = Vector((U.y, -U.x, 0))                     # along the line, roughly ESE
    c = Vector((bp[0], bp[1], top - 0.22))
    B.beam(c - U * 0.7, c + U * 0.7, 0.07, 0.07, 'rust', None, 0.008)
    B.beam(c - U * 0.5, Vector((bp[0], bp[1], top - 0.95)), 0.03, 0.03, 'rust', None)
    for q in (c - U * 0.66, c + U * 0.66, Vector((bp[0], bp[1], top + 0.02))):
        B.cyl(q, q + Vector((0, 0, 0.12)), 0.012, 'metal', '#555555', 6)
        for k in range(3):
            B.cyl(q + Vector((0, 0, 0.1 + k * 0.06)), q + Vector((0, 0, 0.15 + k * 0.06)), 0.055, 'paint', '#4a3b34', 8, r2=0.028)
        pin = q + Vector((0, 0, 0.26))
        for sgn in (-1, 1):
            wire(W, pin, pin + D_ * 42 * sgn + Vector((0, 0, 0.1)), 0.35, 0.009)
    wire(W, main[2], (22.3, -14.6, 10.9), 0.35, 0.009)
    wire(W, main[3], (0.9, -4.3, 7.4), 0.12, 0.009)
    wire(W, across[1], (-6.0, 0.9, 7.3), 0.2, 0.009)
    wire(W, across[3], (-6.6, 14.6, 7.2), 0.1, 0.009)
    wire(W, north[1], (10.0, 13.5, 11.0), 0.25, 0.009)
    gate_nodes.append(W.to_object('overhead_wires', origin=(0, 0, 0)))


def wheelbarrow(B, x, n, ang):
    g = G(x, n)
    U = Vector((math.cos(ang), math.sin(ang), 0))
    W = Vector((-U.y, U.x, 0))
    c = Vector((x, n, g))
    N = 28

    def ring(lx, ly, z, shift=0.0):
        out = []
        for i in range(N):
            a = 2 * math.pi * i / N
            ca, sa = math.cos(a), math.sin(a)
            out.append(c + U * (shift + lx * math.copysign(abs(ca) ** 0.6, ca)) + W * (ly * math.copysign(abs(sa) ** 0.6, sa))
                       + Vector((0, 0, z)))
        return out
    lo, mid, hi = ring(0.3, 0.2, 0.34), ring(0.43, 0.3, 0.46), ring(0.5, 0.35, 0.62, 0.03)
    for a, b in ((lo, mid), (mid, hi)):
        for i in range(N):
            j = (i + 1) % N
            B.face((a[i], a[j], b[j], b[i]), 'metal', '#4a6b4e', smooth=True)
    B.face(lo[::-1], 'metal', '#3e5a42')
    B.tube(hi, 0.018, 'metal', '#3e5a42', seg=8, closed=True)
    wheel = [c + U * (0.52 + 0.14 * math.cos(2 * math.pi * i / 24)) + Vector((0, 0, 0.19 + 0.14 * math.sin(2 * math.pi * i / 24)))
             for i in range(24)]
    B.tube(wheel, 0.05, 'rubber', '#171717', seg=10, closed=True)
    B.cyl(c + U * 0.52 - W * 0.06 + Vector((0, 0, 0.19)), c + U * 0.52 + W * 0.06 + Vector((0, 0, 0.19)), 0.07, 'metal', '#9a9a94', 16)
    for k in (-1, 1):
        B.tube([c + U * 0.52 + W * 0.08 * k + Vector((0, 0, 0.19)), c + U * 0.05 + W * 0.24 * k + Vector((0, 0, 0.34)),
                c - U * 0.5 + W * 0.26 * k + Vector((0, 0, 0.46)), c - U * 0.95 + W * 0.3 * k + Vector((0, 0, 0.58))],
               0.018, 'metal', '#3a3a36', seg=8)
        B.tube([c - U * 0.2 + W * 0.24 * k + Vector((0, 0, 0.37)), c - U * 0.38 + W * 0.27 * k], 0.016, 'metal', '#3a3a36', seg=8)
    COL.append(lib.col_cyl((x, n), 0.45, g, g + 0.65))


def yard_props():
    B = props
    pallet_stack(B, -0.6, -42.0, 0.95, 3)
    # pallets behind the cream wall
    pallet_stack(B, 2.6, -10.6, 0.5, 6)
    # cinder blocks near the gate wall end
    for i in range(14):
        x, n = 10.2 + (i % 4) * 0.02, -17.2 - (i % 7) * 0.26
        g = G(x, n) + (i // 7) * 0.24
        B.box(x, n, g, g + 0.235, 0.38, 0.245, 'concrete', lib.shade('#9d998f', random.uniform(.85, 1.1)), 0.15 * random.random(), 0.01)
    bins_corner()
    ibc_and_tub()
    pipe_rail()
    garden()
    yard_ground()
    back_lean_to()
    # small round manhole lid at the gate
    g = G(-3.4, 8.2)
    B.cyl((-3.4, 8.2, g - 0.02), (-3.4, 8.2, g + 0.012), 0.3, 'rust', None, 20)


# ====================================================================== named neighbours
def podole12():
    B = neigh
    COVERED.extend([428443604, 428443432])
    f = [(-11.8, -6.9), (-4.4, -12.4), (1.6, -4.4), (-5.8, 1.2)]
    E, N_, S, Wc = f[2], f[3], f[1], f[0]
    base = G(-2.0, -1.4)
    eave = base + 3.95
    ycol = '#f9e1a4'          # 'paint': brighter than textured plaster, stays butter yellow in shade
    # street (NE) face: u from the south-east corner
    lib.wall(B, E, N_, 1.4, eave, 'paint', ycol, [
        lib.door(4.25, base + 0.22, 1.02, 2.2, leaf='#8a5a33', frame='#6b4426', panels=2),
        lib.win(6.95, base + 1.0, 1.35, 1.3, frame='#7a4b2b', curtain='side', mull=1),
    ], base_h=base, dirt=0.3)
    lib.wall(B, S, E, 1.0, eave, 'paint', ycol, [lib.win(2.0, base + 0.9, 1.1, 1.2, frame='#7a4b2b'),
                                                   lib.win(6.0, base + 0.9, 1.1, 1.2, frame='#7a4b2b')], base_h=base - 0.6)
    lib.wall(B, Wc, S, 1.0, eave, 'paint', ycol, [lib.win(3.5, base - 0.1, 1.1, 1.2, frame='#7a4b2b')], base_h=2.8)
    fr = lib._Frame(E, N_)
    for u0, u1 in ((-0.03, 4.2), (5.34, fr.L + 0.0)):
        fr.box(B, u0, u1, base - 0.7, base + 0.45, 0, 0.04, 'plaster', '#8a4f38', 0.008)
    fr.box(B, 4.1, 5.45, base - 0.1, base + 0.14, 0.0, 0.55, 'concrete', '#8c877d', 0.02)
    fr.box(B, 4.0, 5.55, base - 0.3, base + 0.05, 0.55, 0.85, 'concrete', '#817c73', 0.02)
    fr.box(B, 3.55, 3.85, base + 1.35, base + 1.62, 0, 0.09, 'metal', '#1d1d1d', 0.02)
    lantern(B, along(E, N_, 3.9), base + 2.35, (0.6, 0.8))
    for p, h in ((along(E, N_, 0.3, 0.06), 0), (along(E, N_, 8.95, 0.06), 0)):
        lib.downpipe(B, V3(along(p, (p[0] + 0.6, p[1] + 0.8), 0.42), eave - 0.25), p, G(*p), '#8c8f92')
    # main roof: ridge parallel to the street, hipped at the south-east end
    r = lib.Rect(*_centre(f), math.atan2(N_[1] - E[1], N_[0] - E[0]) + math.pi,
                 math.dist(E, N_) / 2, math.dist(S, E) / 2)
    # r.U points from N_ to E  (+u = south-east)
    rise = 2.7
    roof(B, r, eave, rise, hips=(False, True), over=0.4, over_g=0.02, mat='roof_metal', col='#8c3430',
         soffit='#7a5a42', gutter='#8c8f92', wall_mat='paint', wall_col=ycol)
    # dormer with white boarding facing the street (+v or -v side nearest the street)
    sgn = 1 if (r.pt(0, 1)[0] - r.cx) * 0.6 + (r.pt(0, 1)[1] - r.cn) * 0.8 > 0 else -1
    vf, vb = sgn * (r.hv - 0.55), sgn * 0.5
    du0, du1 = -1.2, 1.4
    z0 = eave + rise * (1 - abs(vf) / r.hv) - 0.05
    z1 = z0 + 1.05
    a, b = r.pt(du1, vf), r.pt(du0, vf)
    fa = lib._Frame(a, b)
    if fa.N.x * 0.6 + fa.N.y * 0.8 < 0:
        a, b = b, a
    lib.wall(B, a, b, z0, z1, 'paint', '#e9e6dd',
             [lib.win(0.6, z0 + 0.12, 1.35, 0.85, frame='#f0ede6', curtain='side', sill=True)], dirt=0, base_h=z0 - 3)
    dfr = lib._Frame(a, b)
    for i in range(int(dfr.L / 0.14)):
        u = i * 0.14 + 0.05
        if not 0.5 < u < 2.05:
            dfr.box(B, u, u + 0.012, z0, z1, 0.0, 0.012, 'paint', '#cfccc3')
    for u in (du0, du1):
        p0, p1 = r.pt(u, vf), r.pt(u, vb)
        tri = [V3(p0, z0), V3(p0, z1), V3(p1, z1)]
        B.face(tri, 'paint', '#e4e1d8')
        B.face(tri[::-1], 'paint', '#e4e1d8')
    q = [V3(r.pt(du0 - 0.2, vf + sgn * 0.3), z1 + 0.03), V3(r.pt(du1 + 0.2, vf + sgn * 0.3), z1 + 0.03),
         V3(r.pt(du1 + 0.2, sgn * 0.1), eave + rise + 0.1), V3(r.pt(du0 - 0.2, sgn * 0.1), eave + rise + 0.1)]
    if (q[1] - q[0]).cross(q[3] - q[0]).z < 0:
        q = [q[1], q[0], q[3], q[2]]
    lib._roof_slab(B, q, 'roof_metal', '#8c3430', 0.08, '#7a5a42', '#6e2a27')
    lib.chimney(B, *r.pt(1.9, sgn * -0.5), eave + 1.8, eave + rise + 0.85, 0.55, 0.45, 'brick_red', None, r.ang)
    antenna(B, *r.pt(2.4, sgn * -0.5), eave + rise + 0.5, 0.85, 0.3)
    bcol(f, 1.0, eave + rise)

    # ---------- Podole 14 (salmon, corrugated eternit)
    g = [(-17.7, -2.5), (-11.8, -6.9), (-5.8, 1.2), (-11.8, 5.5)]
    base = G(-8.8, 3.3)
    eave = base + 3.7
    sc = '#ffbca0'
    a, b = g[2], g[3]          # street face, u from the joint with no. 12
    L = math.dist(a, b)
    ws = dict(frame='#efece4', surround='#ffe0d0', curtain='lace', mull=1)
    lib.wall(B, a, b, 1.4, eave, 'plaster', sc, [
        lib.win(1.0, base + 1.0, 0.98, 1.45, **ws),
        lib.win(2.75, base + 1.0, 0.98, 1.45, **ws),
        lib.door(5.55, base + 0.32, 0.95, 2.2, leaf='#6e3f26', frame='#5a3521', panels=3, glazed=True),
    ], base_h=base, dirt=0.35)
    lib.wall(B, g[3], g[0], 1.0, eave, 'plaster', sc, [lib.win(2.5, base + 0.9, 0.9, 1.1, frame='#efece4')], base_h=base - 0.7)
    lib.wall(B, g[0], g[1], 1.0, eave, 'plaster', sc, [lib.win(3.0, base + 0.5, 0.9, 1.1, frame='#efece4')], base_h=base - 1.2)
    fr = lib._Frame(a, b)
    for u0, u1 in ((0, 5.5), (6.55, fr.L + 0.02)):
        fr.box(B, u0, u1, base - 0.7, base + 0.42, 0, 0.035, 'plaster', '#a9705a', 0.008)
    for i, (d0, d1, z) in enumerate(((0.0, 0.5, 0.3), (0.5, 0.82, 0.15))):
        fr.box(B, 5.35, 6.75, base - 0.3, base + z, d0, d1, 'concrete', '#8c877d', 0.015)
    fr.box(B, 4.35, 4.75, base + 1.15, base + 1.65, 0, 0.11, 'metal', '#c5c7c4', 0.015)
    B.tube([fr(4.55, base + 1.15, 0.03), fr(4.55, base + 0.6, 0.03), fr(4.9, base + 0.55, 0.03), fr(4.9, eave - 0.2, 0.03)],
           0.012, 'rubber', '#b9b9b4', seg=5)
    fr.box(B, 6.75, 6.93, base + 1.75, base + 2.0, 0, 0.1, 'metal', '#1d1d1d', 0.02)
    for p in (along(a, b, 0.2, 0.06), along(a, b, L - 0.15, 0.06)):
        lib.downpipe(B, V3(along(p, (p[0] + 0.6, p[1] + 0.8), 0.4), eave - 0.22), p, G(*p), '#9a9da0')
    r = lib.Rect(*_centre(g), math.atan2(b[1] - a[1], b[0] - a[0]), L / 2, math.dist(g[0], g[3]) / 2)
    roof(B, r, eave, 2.6, over=0.35, over_g=0.12, mat='roof_corrugated', col='#77776a', soffit='#6e5a44',
         gutter='#9a9da0', wall_mat='plaster', wall_col=sc)
    lib.chimney(B, *r.pt(-0.6, 0.0), eave + 2.0, eave + 3.3, 0.4, 0.4, 'plaster', '#b0aba0', r.ang)
    bcol(g, 1.0, eave + 2.6)
    # brown sheet gate beside no. 14 and the arched concrete fence behind it
    sheet_gate((-11.9, 5.7), (-14.4, 7.4), 1.9, '#4e2c22')
    precast_fence((-14.5, 7.5), (-17.2, 4.0), 1.9)
    sheet_gate((-12.9, 9.4), (-7.3, 13.4), 2.0, '#9c1f27')
    precast_fence((-14.5, 7.6), (-13.0, 9.3), 2.1)


def _centre(f):
    return (sum(p[0] for p in f) / len(f), sum(p[1] for p in f) / len(f))


def iron_balconet(B, fr, u0, u1, z, d=0.32):
    B.obox(fr(u0, z - 0.1, 0), fr.U * (u1 - u0), fr.N * d, (0, 0, 0.1), 'concrete', '#b7b0a2', 0.012)
    lib.balustrade(B, [fr(u0 + 0.03, z, 0.02), fr(u0 + 0.03, z, d - 0.04), fr(u1 - 0.03, z, d - 0.04),
                       fr(u1 - 0.03, z, 0.02)], 0.82, '#171513', 0.11, 0.008)
    for i in range(2):
        u = u0 + (u1 - u0) * (i + 0.5) / 2
        P = lambda s, zz, dd=0.0, u=u: fr(u + s, z + zz, d - 0.035)
        c_scroll(B, P, -0.07, 0.42, 0.1, 0.42, False, 0.007)
        c_scroll(B, P, 0.07, 0.42, 0.1, 0.42, True, 0.007)


def plank_door(B, a, b, u0, w, h, col='#5a4330', d=0.02):
    """boarded door standing proud of a wall: boards with gaps, two ledges, a brace, hinges and a handle"""
    fr = lib._Frame(a, b)
    p = along(a, b, u0 + w / 2)
    g = G(*p)
    k = max(3, int(w / 0.17))
    k = min(k, 7)
    for i in range(k):
        u = u0 + w * i / k
        fr.box(B, u + 0.006, u + w / k - 0.006, g + 0.03, g + h, d, d + 0.035, 'wood_planks',
               lib.shade(col, 0.9 + 0.2 * ((i * 7) % 5) / 4))
    for z in (0.28, h - 0.3):
        fr.box(B, u0 + 0.03, u0 + w - 0.03, g + z - 0.07, g + z + 0.07, d + 0.035, d + 0.065, 'wood_planks', lib.shade(col, 0.75))
        fr.box(B, u0, u0 + 0.42, g + z - 0.02, g + z + 0.02, d + 0.066, d + 0.078, 'metal', '#3a3634')
    B.beam(fr(u0 + 0.08, g + 0.36, d + 0.05), fr(u0 + w - 0.08, g + h - 0.38, d + 0.05), 0.11, 0.025, 'wood_planks', lib.shade(col, 0.75))
    fr.box(B, u0 + w - 0.2, u0 + w - 0.12, g + 1.0, g + 1.18, d + 0.035, d + 0.09, 'metal', '#2b2826')
    for u in (u0 - 0.09, u0 + w):
        fr.box(B, u, u + 0.09, g - 0.1, g + h + 0.09, 0.0, d + 0.06, 'wood_planks', '#6e5a44')
    fr.box(B, u0 - 0.14, u0 + w + 0.14, g + h + 0.02, g + h + 0.14, 0.0, d + 0.09, 'concrete', '#948f86')


def plinth_band(B, a, b, h=0.42, col='#8f8a80', d=0.05):
    fr = lib._Frame(a, b)
    k = max(1, int(fr.L / 2.4))
    for i in range(k):
        u0, u1 = fr.L * i / k, fr.L * (i + 1) / k
        g0, g1 = G(*along(a, b, u0)), G(*along(a, b, u1))
        fr.box(B, u0 + 0.004, u1 - 0.004, min(g0, g1) - 0.3, max(g0, g1) + h, 0.0, d, 'concrete', col)


def peeling(B, a, b, z0, top, keep_out, seed=8):
    """flaking and cracked render on a gable wall (podole_NE.jpg): a second skin of irregular patches and hairlines"""
    fr = lib._Frame(a, b)
    rng = random.Random(seed)

    def free(u, z, r):
        if u - r < 0.12 or u + r > fr.L - 0.12 or z - r < z0 or z + r > top(u) - 0.3 or z + r > top(u - r) - 0.1 or z + r > top(u + r) - 0.1:
            return False
        return not any(u + r > a0 and u - r < a1 and z + r > h0 and z - r < h1 for a0, a1, h0, h1 in keep_out)

    def put(pts, d, mat, col):
        q = [fr(u, z, d) for u, z in pts]
        if (q[1] - q[0]).cross(q[2] - q[0]).dot(fr.N) < 0:
            q = q[::-1]
        B.face(q, mat, col, uv=[(u, z) for u, z in pts] if (q[0] - fr(*pts[0], d)).length < 1e-6 else None)

    # clusters of flakes, denser low on the wall and under the verges
    for c in range(80):
        cu = rng.uniform(0.3, fr.L - 0.3)
        cz = z0 + (top(cu) - z0) * rng.choice([rng.uniform(0.05, 0.45), rng.uniform(0.2, 0.95), rng.uniform(0.75, 0.93)])
        mat, col = rng.choice([('concrete', '#c9bda6'), ('concrete', '#b7ab96'), ('plaster', '#d8ccb6'), ('plaster', '#efe6d2')])
        for k in range(rng.randint(3, 9)):
            u, z, r = cu + rng.gauss(0, 0.3), cz + rng.gauss(0, 0.19), rng.uniform(0.05, 0.22)
            if not free(u, z, r):
                continue
            n = rng.randint(5, 8)
            ang = [2 * math.pi * (i + rng.uniform(-0.3, 0.3)) / n for i in range(n)]
            rad = [r * rng.uniform(0.45, 1.0) for _ in range(n)]
            pts = [(u + math.cos(t) * q * 1.3, z + math.sin(t) * q * 0.75) for t, q in zip(ang, rad)]
            d = 0.004 + 0.0004 * (k % 5) + 0.0007 * (c % 3)
            for i in range(n):
                put([(u, z), pts[i], pts[(i + 1) % n]], d, mat, col)
    # hairline cracks
    for c in range(55):
        u = rng.uniform(0.3, fr.L - 0.3)
        z = z0 + (top(u) - z0) * rng.uniform(0.1, 0.9)
        du, dz = rng.uniform(-0.5, 0.5), rng.uniform(-1.0, 1.0)
        for k in range(rng.randint(4, 12)):
            u2, z2 = u + (du + rng.uniform(-0.6, 0.6)) * 0.14, z + (dz + rng.uniform(-0.5, 0.5)) * 0.14
            if not (free(u, z, 0.02) and free(u2, z2, 0.02)):
                break
            L_ = math.hypot(u2 - u, z2 - z) or 1
            nu, nz = -(z2 - z) / L_ * 0.006, (u2 - u) / L_ * 0.006
            put([(u - nu, z - nz), (u2 - nu, z2 - nz), (u2 + nu, z2 + nz)], 0.0075, 'concrete', '#857a68')
            put([(u - nu, z - nz), (u2 + nu, z2 + nz), (u + nu, z + nz)], 0.0075, 'concrete', '#857a68')
            u, z = u2, z2


def podole8_6():
    B = neigh
    COVERED.extend([428444067, 428443697, 428443400])
    a8 = [(6.4, 15.2), (14.0, 8.7), (19.6, 15.3), (12.0, 21.8)]
    W0, S0, E0, N0 = a8
    base = 4.6
    eave = base + 6.5
    ridge = base + 11.0
    cc = '#e3cfb4'
    wi = dict(frame='#7a5138', curtain='lace', mull=1)
    # street (NW) face, u from the NE end
    L = math.dist(N0, W0)
    lib.wall(B, N0, W0, 2.8, eave, 'plaster', '#e8d9bd', [
        lib.win(0.9, base + 1.1, 1.15, 1.35, **wi), lib.win(3.0, base + 1.1, 1.15, 1.35, **wi),
        lib.door(5.3, base + 0.55, 1.05, 2.25, leaf='#5c3a24', glazed=True),
        lib.win(6.9, base + 1.1, 1.0, 1.35, **wi),
        lib.win(0.9, base + 3.9, 1.15, 1.4, **wi), lib.win(3.0, base + 3.9, 1.15, 1.4, **wi),
        lib.win(5.25, base + 3.35, 1.1, 2.1, frame='#7a5138', curtain='side', sill=False, transom=0.25, mull=0),
        lib.win(6.9, base + 3.9, 1.0, 1.4, **wi),
    ], base_h=base, dirt=0.3)
    fr = lib._Frame(N0, W0)
    iron_balconet(B, fr, 4.9, 6.75, base + 3.35, 0.6)
    fr.box(B, 4.95, 6.7, base - 0.2, base + 0.53, 0, 1.0, 'concrete', '#9a948a', 0.02)
    lib.steps(B, along(N0, W0, 7.7, 0.55), (-fr.U.x, -fr.U.y), 0.9, base - 0.1, base + 0.53, col='#958f85')
    lib.balustrade(B, [fr(7.6, base - 0.05, 1.02), fr(6.7, base + 0.53, 1.02), fr(4.95, base + 0.53, 1.02)], 0.9,
                   '#1a1816', 0.14)
    fr.box(B, -0.03, 4.9, 2.8, base + 0.35, 0, 0.035, 'plaster', '#8f7b68', 0.008)
    # SW gable face (seen from the junction), u from the street corner
    L = math.dist(W0, S0)
    mid = L / 2
    gable = lambda u: eave + (ridge - eave) * max(0.0, 1 - abs(u - mid) / (L / 2))
    pk = dict(frame='#5e4232', curtain='side', peak=0.5, sill=False, surround=None, depth=0.18)
    lib.wall(B, W0, S0, 2.8, ridge, 'plaster', '#dfc9a8', [
        lib.win(mid - 1.45, eave + 0.55, 1.05, 1.25, **pk), lib.win(mid + 0.4, eave + 0.55, 1.05, 1.25, **pk),
        lib.win(1.3, base + 0.9, 1.3, 1.3, frame='#7a5138', curtain='lace'),
        lib.win(6.8, base + 0.9, 1.3, 1.3, frame='#7a5138', curtain='side'),
    ], base_h=base, dirt=0.3, top=gable, uvk=2.1)
    fr = lib._Frame(W0, S0)
    for u in (mid - 1.45, mid + 0.4):
        iron_balconet(B, fr, u - 0.08, u + 1.13, eave + 0.55, 0.28)
    for u in (3.3, 5.6, 8.2):
        lantern(B, along(W0, S0, u), base + 2.75, (fr.N.x, fr.N.y))
    fr.box(B, 4.4, 4.85, base + 2.05, base + 2.45, 0, 0.1, 'metal', '#d8d8d4', 0.015)
    B.tube([fr(4.6, base + 2.45, 0.03), fr(4.65, base + 4.3, 0.03), fr(5.6, base + 4.4, 0.03)], 0.01, 'rubber', '#222222', seg=4)
    # other walls
    lib.wall(B, S0, E0, 2.8, eave, 'plaster', cc, [lib.win(2.0, base + 1.0, 1.1, 1.3, **wi),
                                                        lib.win(5.2, base + 3.9, 1.1, 1.3, **wi)], base_h=base)
    # NE gable, above the lower roof of no. 6; set 3 cm inside so it never fights the wall of no. 6
    e0, n0 = lerp(E0, S0, 0.004), lerp(N0, W0, 0.004)
    Lne = math.dist(e0, n0)
    lib.wall(B, e0, n0, 2.8, ridge, 'plaster', cc, [], base_h=base, dirt=0.2,
             top=lambda u: eave + (ridge - eave) * max(0.0, 1 - abs(u - Lne / 2) / (Lne / 2)))
    L_ = math.dist(W0, S0)
    ko = [(L_ / 2 - 1.7, L_ / 2 + 1.7, eave + 0.3, eave + 2.55), (1.15, 2.75, base + 0.7, base + 2.4),
          (6.65, 8.25, base + 0.7, base + 2.4), (4.3, 4.95, base + 1.95, base + 4.55), (3.05, 3.55, base + 2.5, base + 3.0),
          (5.35, 5.85, base + 2.5, base + 4.55), (7.95, 8.45, base + 2.5, base + 3.0)]
    peeling(B, W0, S0, base + 0.15, lambda u: eave + (ridge - eave) * max(0.0, 1 - abs(u - L_ / 2) / (L_ / 2)), ko)
    r = lib.Rect(*_centre(a8), math.atan2(N0[1] - W0[1], N0[0] - W0[0]), math.dist(N0, W0) / 2, math.dist(W0, S0) / 2)
    roof(B, r, eave, ridge - eave, over=0.45, over_g=0.3, mat='roof_tile', col='#a85438', soffit='#6a3527',
         gutter='#5b3a2c', thick=0.14)
    # triangular dormers towards the street
    sgn = 1 if (r.pt(0, 1)[0] - r.cx) * -0.65 + (r.pt(0, 1)[1] - r.cn) * 0.76 > 0 else -1

    def dormer(rc, u, sg, he, hr):
        half = 0.95
        vf = sg * (rc.hv - 0.15)
        a, b = rc.pt(u - half, vf), rc.pt(u + half, vf)
        fa = lib._Frame(a, b)
        if fa.N.x * -0.65 + fa.N.y * 0.76 < 0:
            a, b = b, a
        rise = 1.35
        slope = hr - he
        v_back = sg * rc.hv * (1 - (rise) / slope)
        lib.wall(B, a, b, he, he + rise, 'plaster', '#e8d9bd',
                 [lib.win(0.65, he + 0.2, 0.6, 0.55, frame='#7a5138', curtain=None, mull=0, sill=False)],
                 dirt=0, base_h=he - 3, top=lambda s: he + rise * max(0.0, 1 - abs(s - half) / half))
        apex_f = V3(rc.pt(u, vf + sg * 0.3), he + rise + 0.08)
        apex_b = V3(rc.pt(u, v_back * 0.75), he + rise + 0.08)
        for s in (-1, 1):
            e_f = V3(rc.pt(u + s * (half + 0.2), vf + sg * 0.3), he - 0.18)
            e_b = V3(rc.pt(u + s * (half + 0.2), vf - sg * 0.5), he + 0.1)
            q = [e_f, e_b, apex_b, apex_f]
            nrm = (q[1] - q[0]).cross(q[3] - q[0])
            if nrm.z < 0:
                q = [e_b, e_f, apex_f, apex_b]
            lib._roof_slab(B, q, 'roof_tile', '#b4583a', 0.09, '#6a3527', '#6a3527')
    for u in (-2.6, 1.9):
        dormer(r, u, sgn, eave, ridge)
    lib.chimney(B, *r.pt(-1.5, -sgn * 1.0), eave + 2.8, ridge + 0.9, 0.55, 0.55, 'brick_red', None, r.ang)
    lib.chimney(B, *r.pt(2.6, -sgn * 0.6), eave + 3.0, ridge + 0.8, 0.45, 0.45, 'brick_red', None, r.ang)
    lib.downpipe(B, V3(along(W0, along(W0, S0, -0.5), 0.45), eave - 0.3), along(N0, W0, L + 0.0, 0.08), base - 0.2)
    bcol(a8, 2.8, ridge)
    # loggia annex at the far (SE) end of the gable
    lg = [along(W0, S0, 10.05), along(W0, S0, 13.0), along(E0, S0, -3.0, 0.0), S0]
    fr = lib._Frame(W0, S0)
    pts = [fr(10.05, 0, -0.5), fr(12.6, 0, -0.5), fr(12.6, 0, -3.6), fr(10.05, 0, -3.6)]
    lp = [(p.x, p.y) for p in pts]
    for h0, h1 in ((base + 2.75, base + 2.95), (base + 5.6, base + 5.8)):
        B.prism(lp, h0, h1, 'plaster', '#e3cfb4', bottom=True)
    for p in lp[1:3]:
        B.box(p[0], p[1], base + 2.9, base + 5.6, 0.28, 0.28, 'plaster', '#e3cfb4', fr.U.to_2d().angle_signed((1, 0)), 0.02)
    lib.balustrade(B, [V3(lp[0], base + 2.95), V3(lp[1], base + 2.95), V3(lp[2], base + 2.95)], 0.95, '#171513', 0.12)
    for i in range(4):
        p, q = lp[i], lp[(i + 1) % 4]
        lib.wall(B, p, q, 2.8, base + 2.75, 'plaster', cc, base_h=base)
    rr = lib.Rect.fit(lp)
    lib.hip_roof(B, rr, base + 5.8, 0.9, over=0.4, mat='roof_tile', col='#b4583a', soffit='#6a3527', gutter_col='#5b3a2c')
    bcol(lp, 2.8, base + 6.6)

    # ---------- Podole 6: white boarding + beige plaster, red clinker plinth
    a6 = [(12.0, 21.8), (19.6, 15.3), (26.8, 23.7), (19.2, 30.2)]
    W0, S0, E0, N0 = a6
    base = 4.55
    eave = base + 5.0
    L = math.dist(N0, W0)
    fr = lib._Frame(N0, W0)
    bay0, bay1 = 0.4, 4.2
    wi = dict(frame='#efece4', curtain='lace', mull=1)
    lib.wall(B, N0, W0, 3.2, eave, 'plaster', '#e2c9a4', [
        lib.win(5.3, base + 1.55, 1.55, 1.25, **wi), lib.win(8.2, base + 1.55, 1.3, 1.25, **wi),
        lib.win(5.6, base + 0.25, 0.9, 0.45, frame='#efece4', curtain=None, sill=False),
        lib.win(8.4, base + 0.25, 0.9, 0.45, frame='#efece4', curtain=None, sill=False),
    ], base_h=base, dirt=0.2)
    fr.box(B, 0, L, 3.2, base + 1.05, 0.0, 0.05, 'brick_red', None, 0.008)
    # projecting bay with white vertical boards
    b0, b1 = along(N0, W0, bay0, 0.75), along(N0, W0, bay1, 0.75)
    pts = [along(N0, W0, bay0), b0, b1, along(N0, W0, bay1)]
    lib.wall(B, b0, b1, base + 1.05, eave - 0.5, 'paint', '#e6e4de',
             [lib.win(0.45, base + 2.05, 2.9, 1.7, frame='#f2f0ea', curtain='lace', mull=2)], dirt=0.05, base_h=base)
    for p, q in ((pts[0], pts[1]), (pts[2], pts[3])):
        lib.wall(B, p, q, base + 1.05, eave - 0.5, 'paint', '#e6e4de', dirt=0.05, base_h=base)
    bf = lib._Frame(b0, b1)
    for i in range(int(bf.L / 0.14) + 1):
        u = i * 0.14
        for z0, z1 in ((base + 1.05, base + 1.95), (base + 3.8, eave - 0.5)) if 0.4 < u < 3.4 else ((base + 1.05, eave - 0.5),):
            bf.box(B, u, u + 0.012, z0, z1, 0, 0.012, 'paint', '#d4d2cb')
    B.prism(pts, base + 0.9, base + 1.05, 'wood_painted', '#7c4a3a', bottom=True)
    lib.shed_roof(B, lib.Rect.fit(pts), eave - 0.48, eave - 0.05,
                  '-v' if _low_is_minus(pts, fr.N) else '+v', over=0.22, mat='roof_tile', col='#b4583a',
                  soffit='#7a3e2e', gutter_col='#5b3a2c')
    lib.wall(B, W0, S0, 3.2, eave, 'plaster', '#e2c9a4', [lib.win(4.0, base + 1.6, 1.2, 1.2, **wi)], base_h=base)
    lib.wall(B, S0, E0, 3.2, eave, 'plaster', '#e2c9a4', [lib.win(3.0, base + 1.4, 1.2, 1.3, **wi),
                                                          lib.win(7.0, base + 1.4, 1.2, 1.3, **wi)], base_h=base)
    # the NE end had no wall at all, and neither gable triangle was closed
    for a, b, z0 in ((E0, N0, 3.2), (W0, S0, eave)):
        Lg = math.dist(a, b)
        lib.wall(B, a, b, z0, eave + 4.4, 'plaster', '#e2c9a4',
                 [lib.win(Lg / 2 - 0.5, base + 1.6, 1.0, 1.1, **wi)] if z0 < eave else [], base_h=base, dirt=0.2,
                 top=lambda u, Lg=Lg: eave + 4.4 * max(0.0, 1 - abs(u - Lg / 2) / (Lg / 2)))
    r = lib.Rect(*_centre(a6), math.atan2(N0[1] - W0[1], N0[0] - W0[0]), math.dist(N0, W0) / 2, math.dist(W0, S0) / 2)
    roof(B, r, eave, 4.4, over=0.45, over_g=0.0, mat='roof_tile', col='#a45040', soffit='#6a3527', gutter='#5b3a2c')
    dormer(r, 0.5, 1 if (r.pt(0, 1)[0] - r.cx) * -0.65 + (r.pt(0, 1)[1] - r.cn) * 0.76 > 0 else -1, eave, eave + 4.4)
    lib.chimney(B, *r.pt(1.5, -1.0), eave + 2.4, eave + 5.2, 0.5, 0.5, 'brick_red', None, r.ang)
    lib.downpipe(B, V3(along(N0, W0, L - 0.1, 0.45), eave - 0.3), along(N0, W0, L - 0.1, 0.08), base - 0.1)
    bcol(a6, 3.0, eave + 4.4)
    bcol(pts, 3.0, eave)
    lattice_fence(along(N0, W0, 0.0, 1.9), along(N0, W0, 8.0, 1.9), 0.8)
    # next house NE of no. 6
    a4 = [(19.2, 30.2), (26.8, 23.7), (30.2, 27.7), (22.5, 34.1)]
    generic(428443400, a4, wall=('plaster', '#e9dcc0'), roofm=('roof_tile', '#a83f36'), h=(5.2, 3.2), B=neigh)


def _low_is_minus(pts, out):
    r = lib.Rect.fit(pts)
    p = r.pt(0, -r.hv)
    return (p[0] - r.cx) * out.x + (p[1] - r.cn) * out.y > 0


def solar_on_slope(B, r, eave, rise, side, u0, u1, rows=2, over=0.4):
    k = rise / r.hv

    def at(u, t):   # t 0 = eave .. 1 = ridge
        v = side * r.hv * (1 - t)
        return V3(r.pt(u, v), eave + rise * t + 0.19)
    for j in range(rows):
        t0 = 0.18 + j * 0.34
        u = u0
        while u + 1.0 <= u1:
            q = [at(u, t0), at(u + 0.98, t0), at(u + 0.98, t0 + 0.32), at(u, t0 + 0.32)]
            if (q[1] - q[0]).cross(q[3] - q[0]).z < 0:
                q = [q[1], q[0], q[3], q[2]]
            pv_panel(B, q)
            u += 1.02


def podole16():
    B = neigh
    COVERED.extend([428444119, 1204490890, 941779948])
    S, E, M = (-5.7, 14.3), (-0.1, 20.4), (4.1, 23.9)
    base = G(*E)
    cream = '#f2dfa0'
    # long cream wall right on the street (two parts: house + white-roofed annex)
    for a, b, he, ops in ((S, E, base + 2.75, []), (E, M, base + 2.55, [])):
        lib.wall(B, a, b, 3.0, he, 'plaster', cream, ops, base_h=base, dirt=0.3)
    for poly, he, rise, col, mat, solar in (
            ([S, E, (-8.2, 27.8), (-13.9, 21.7)], base + 2.8, 2.6, '#92292b', 'roof_metal', True),
            ([E, M, (-3.3, 30.8), (-6.9, 26.9)], base + 2.55, 1.0, '#dfe2df', 'roof_metal', False)):
        a, b, c, d = poly
        for p, q in ((b, c), (c, d), (d, a)):
            if not solar and p == d:
                continue
            ops = [lib.win(1.5, base + 0.9, 1.1, 1.1, frame='#7a4b2b'), lib.door(4.0, base + 0.1, 1.0, 2.05)] \
                if math.dist(p, q) > 6 else []
            lib.wall(B, p, q, 2.8, he, 'plaster', cream, ops, base_h=base)
        r = lib.Rect(*_centre(poly), math.atan2(b[1] - a[1], b[0] - a[0]), math.dist(a, b) / 2, math.dist(b, c) / 2)
        roof(B, r, he, rise, over=0.3, over_g=0.12, mat=mat, col=col, soffit='#8a806a', gutter='#d5d7d5',
             wall_mat='plaster', wall_col=cream)
        if solar:
            side = 1 if (r.pt(0, 1)[0] - r.cx) * (b[1] - a[1]) - (r.pt(0, 1)[1] - r.cn) * (b[0] - a[0]) > 0 else -1
            solar_on_slope(B, r, he, rise, side, -r.hu + 0.5, r.hu - 0.3, 2)
            lib.chimney(B, *r.pt(0.5, -side * 1.6), he + 1.2, he + rise + 0.7, 0.45, 0.45, 'brick_red', None, r.ang)
        bcol(poly, 2.8, he + rise)
    lib.downpipe(B, V3(along(S, E, 0.1, 0.34), base + 2.5), along(S, E, 0.1, 0.07), G(*S), '#d5d7d5')
    # farm auxiliary building behind (red roof)
    f = [(-13.1, 20.6), (-8.7, 16.5), (-11.5, 13.4), (-16.2, 17.1), (-19.4, 20.5), (-16.6, 23.7)]
    generic(941779948, [(-19.4, 20.5), (-11.5, 13.4), (-8.7, 16.5), (-16.6, 23.7)], wall=('brick_white', '#cdbfae'),
            roofm=('roof_metal', '#8c2e30'), h=(3.4, 1.8), B=neigh)


# ====================================================================== all other buildings
ORTO_ROOFS = {
    428443316: '#797a7b', 428443319: '#616873', 428443398: '#8a8e8d', 428443402: '#a8575a', 428443422: '#76606a',
    428443487: '#8d5f5b', 428443509: '#98928c', 428443521: '#aaa69c', 428443695: '#8d8a86', 428443741: '#6c525a',
    428443892: '#83867f', 428443907: '#d6d5d0', 428444006: '#a8a298', 428444034: '#4c5660', 428444081: '#c2745c',
    428444122: '#8a8985', 428444138: '#918d87', 428444211: '#9a958e', 428444267: '#787a7a', 428444279: '#8d8b8a',
    428444325: '#706a6a', 464693934: '#4d565f', 428443351: '#6d4744', 428443364: '#8c8a86', 428443468: '#73453e',
    428443669: '#8a8884', 428443840: '#8c8a84', 428443862: '#6f6d70', 1319137487: '#83867f', 1319137488: '#747d85',
    1319137489: '#7b7072', 1319137490: '#8a7676', 1319137491: '#9a938e', 1319137492: '#99807e', 1319137493: '#56636b',
    1319137494: '#cdd0cd', 1319137496: '#77736f', 1319137497: '#8a8780', 1319137505: '#84807a',
}
WALLS = [('plaster', '#d8cfbd'), ('plaster', '#e6e0d0'), ('plaster', '#d9c79a'), ('plaster', '#c9bfae'),
         ('plaster', '#d8a982'), ('plaster', '#c9c7c0'), ('plaster', '#d3c3a0'), ('plaster', '#e3d9b8')]
OUTW = [('brick_white', '#c9c0b0'), ('brick_white', '#a9a59c'), ('plaster', '#b9b0a0'), ('wood_planks', '#83735e'),
        ('brick_red', None), ('plaster', '#bdb6a6')]


def generic(wid, poly, wall=None, roofm=None, h=None, B=None):
    B = B or vill
    P = lib.ccw(poly)
    rng = random.Random(wid)
    r = lib.Rect.fit(P)
    area = abs(lib.area(P))
    if area < 6:
        return
    boxy = area / (4 * r.hu * r.hv) > 0.8
    corners = r.corners() if boxy else P
    gm = [G(*p) for p in corners]
    base = sum(gm) / len(gm)
    p10, p50, p95 = heights(P)
    tags = OSM.get(wid, {}).get('tags', {})
    dwelling = 'addr:housenumber' in tags
    ld = lod2(P)
    if h is None and ld and ld[1] - base > 2.0:
        eave_h = min(max(ld[0] - base, 2.2), 7.0)
        rise = min(max(ld[1] - base - eave_h, 0.4), 4.5)
    elif h is None:
        if p95 < 2.0:
            eave_h, rise = 2.3, 0.6
        else:
            eave_h = min(max(p10 - 0.15, 2.2), 6.2)
            rise = min(max(p95 - eave_h, 0.5), min(3.6, r.hv * 1.1))
            if not dwelling:
                eave_h = min(eave_h, 4.4)
    else:
        eave_h, rise = h
    eave = base + eave_h
    if wall is None:
        dwelling = dwelling or (area > 75 and eave_h > 2.8 and rng.random() < 0.4)
        wall = rng.choice(WALLS if dwelling else OUTW)
    else:
        dwelling = True
    if roofm is None:
        col = ORTO_ROOFS.get(wid, '#85827d')
        c = [int(col[i:i + 2], 16) for i in (1, 3, 5)]
        red = c[0] > c[2] + 20
        col = '#%02x%02x%02x' % (int(c[0] * (1.0 if red else 0.92)), int(c[1] * (0.8 if red else 0.92)),
                                 int(c[2] * (0.75 if red else 0.9)))
        if red:
            roofm = (rng.choice(['roof_metal', 'roof_tile']), col)
        elif c[0] > 180:
            roofm = ('roof_metal', col)
        else:
            roofm = (rng.choice(['roof_corrugated', 'roof_corrugated', 'roof_metal']), col)
    floors = 2 if eave_h > 4.3 else 1
    frame = rng.choice(['#e9e6dd', '#e9e6dd', '#6e4a30'])
    door_done = False
    lo = min(gm) - 0.9
    for i in range(len(corners)):
        a, b = corners[i], corners[(i + 1) % len(corners)]
        L = math.dist(a, b)
        ops = []
        if L > 3.0:
            step = 2.8 if dwelling else 5.0
            n = max(1, int((L - 0.8) / step))
            for k in range(n):
                u = (L / n) * (k + 0.5) - 0.55
                for fl in range(floors):
                    if not dwelling and rng.random() < 0.45:
                        continue
                    if dwelling and fl == 0 and not door_done and k == n // 2 and i == 0:
                        ops.append(lib.door(u, base + 0.15, 1.0, 2.1, leaf=rng.choice(['#5c3b25', '#6b4a32', '#d8d4ca'])))
                        door_done = True
                        continue
                    if dwelling:
                        ops.append(lib.win(u, base + 0.95 + fl * 2.75, 1.1, 1.25 if eave_h > 2.9 else 1.0, frame=frame,
                                           curtain=rng.choice(['lace', 'side', 'blind', None]), lit=False))
                    elif fl == 0:
                        if rng.random() < 0.25 and L > 4 and eave_h > 2.6:
                            ops.append(lib.garage(u - 0.6, base, 2.4, min(2.3, eave_h - 0.3),
                                                  frame=rng.choice(['#5a3426', '#4f5a5e', '#7a2a24'])))
                            break
                        ops.append(lib.win(u + 0.15, base + 1.2, 0.75, 0.6, frame='#5a4636', curtain=None))
        lib.wall(B, a, b, lo, eave, wall[0], wall[1], ops, base_h=base, dirt=0.4, cell=2.4)
        if not dwelling and L > 2.0:
            plinth_band(B, a, b, 0.3, '#8a857b', 0.04)
            if not door_done and L > 2.6 and eave_h > 2.2 and not ops:
                plank_door(B, a, b, L / 2 - 0.55, 1.1, min(2.05, eave_h - 0.25),
                           rng.choice(['#5a4330', '#6a5440', '#54605a']))
                door_done = True
    rise = max(0.4, rise)
    if boxy:
        hips = (rng.random() < 0.15,) * 2 if dwelling else (False, False)
        if rise < 0.9 and not dwelling:
            lib.shed_roof(B, r, eave, eave + rise, rng.choice(['-v', '+v']), over=0.25, mat=roofm[0], col=roofm[1],
                          wall_mat=wall[0], wall_col=wall[1])
        else:
            roof(B, r, eave, rise, hips=hips, over=0.35, over_g=0.2, mat=roofm[0], col=roofm[1], soffit='#6e5f4c',
                 gutter='#8d9092' if rng.random() < 0.7 else '#5b3a2c', wall_mat=wall[0], wall_col=wall[1])
            if dwelling or rng.random() < 0.2:
                lib.chimney(B, *r.pt(rng.uniform(-0.6, 0.6) * r.hu, 0.3), eave + rise * 0.5, eave + rise + 0.7, 0.45, 0.45,
                            'brick_red', None, r.ang)
    else:
        B.prism(P, eave, eave + 0.25, roofm[0], roofm[1])
    bcol(corners, lo, eave + rise)


def others():
    done = set(COVERED)
    for wid, w in OSM.items():
        if 'building' not in w['tags'] or wid in done:
            continue
        pts = lib.ccw(w['pts'])
        cx, cn = _centre(pts)
        if not (-65 < cx < 62 and -60 < cn < 75):
            continue
        generic(wid, pts)
        COVERED.append(wid)


# ====================================================================== fences layout
def drive():
    """old cobbled drive, gate to yard: moss and grass along the middle and the margins; at most 2 cm, no collider"""
    pts = [(-0.15, 5.95)] + ROUTE[2:7] + [(13.6, -19.8)]
    path = []
    for a, b in zip(pts, pts[1:]):
        m = max(1, int(math.dist(a, b) / 0.55))
        path += [(a[0] + (b[0] - a[0]) * i / m, a[1] + (b[1] - a[1]) * i / m) for i in range(m)]
    path.append(pts[-1])
    for _ in range(6):      # round the corners
        path = [path[0]] + [((p[0] + 2 * q[0] + r[0]) / 4, (p[1] + 2 * q[1] + r[1]) / 4)
                            for p, q, r in zip(path, path[1:], path[2:])] + [path[-1]]
    offs = (-1.0, -0.84, -0.6, -0.3, -0.08, 0.08, 0.3, 0.6, 0.84, 1.0)
    lift = (0.001, 0.015, 0.018, 0.018, 0.018, 0.018, 0.018, 0.018, 0.015, 0.001)
    rows, frames = [], []
    for i, p in enumerate(path):
        a, b = path[max(0, i - 1)], path[min(len(path) - 1, i + 1)]
        t = Vector((b[0] - a[0], b[1] - a[1], 0)).normalized()
        side = Vector((-t.y, t.x, 0))
        hw = 1.42 - 0.2 * min(1.0, i / 8)
        frames.append((Vector((p[0], p[1], 0)), t, side, hw))
        row = []
        for k, (o, z) in enumerate(zip(offs, lift)):
            j = 0.1 * lib.noise.noise(Vector((i * 0.45, k * 7.3, 0))) * (2.2 if k in (0, 9) else 1)
            q = Vector((p[0], p[1], 0)) + side * (o * hw + j)
            row.append(Vector((q.x, q.y, G(q.x, q.y) + z)))
        rows.append(row)
    stone, moss = Vector(lib.lin('#fff0d2')), Vector(lib.lin('#98995c'))

    def shade_(v, o):
        w = max(0.0, 1 - abs(o) / 0.34, (abs(o) - 0.62) / 0.38)     # green in the middle and at the margins
        n = lib.noise.noise(v * 1.7) * 0.8 + lib.noise.noise(v * 5.3) * 0.5
        t = min(1.0, max(0.0, w * 1.05 + n * 0.75 - 0.18))
        c = stone.lerp(moss, t) * (1 + 0.13 * lib.noise.noise(v * 3.1))
        return tuple(min(1.0, x) for x in c)

    def put(q, mat, cols):
        if (q[1] - q[0]).cross(q[-1] - q[0]).z < 0:
            q, cols = q[::-1], cols[::-1]
        k = 2.3 if mat == 'cobble' else 1.0          # small old setts
        yard.face(q, mat, uv=[(v.x * k, v.y * k) for v in q], cols=cols, smooth=True)
    for i in range(len(rows) - 1):
        for k in range(9):
            idx = ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))
            q = [rows[a][b] for a, b in idx]
            if k in (0, 8):
                put(q, 'g_grass', [(0.8, 0.82, 0.7)] * 4)
            else:
                put(q, 'cobble', [shade_(rows[a][b], offs[b]) for a, b in idx])
    rng = random.Random(77)
    for i in range(len(frames) - 1):                                 # ragged grass tufts grown into the joints
        c, t, side, hw = frames[i]
        for o, chance, size in ((0.0, 0.85, 0.17), (rng.uniform(-.12, .12), 0.5, 0.11), (-0.83, 0.7, 0.16), (0.83, 0.7, 0.16),
                                (rng.choice((-1, 1)) * rng.uniform(.3, .65), 0.18, 0.07)):
            if rng.random() > chance:
                continue
            m = c + side * (o * hw + rng.uniform(-.07, .07)) + t * rng.uniform(0, 0.5)
            ring = []
            for k in range(7):
                a = 2 * math.pi * k / 7
                r = size * rng.uniform(0.35, 1.15)
                q = m + t * math.cos(a) * r * 1.5 + side * math.sin(a) * r * 0.75
                ring.append(Vector((q.x, q.y, G(q.x, q.y) + 0.02)))
            put(ring, 'g_grass', [lib._vary((0.75, 0.8, 0.62), v, 0.2) for v in ring])


# Podole 8 front fence, triangulated from three Street View panoramas (2024 x2, 2012): straight line from the
# corner of no. 8 to the NE end of the iron gate; wicket, double gate of four leaves and one fixed panel
CH8 = [(6.21, 15.17), (5.47, 14.21), (4.72, 13.24), (4.02, 12.34), (3.29, 11.39), (2.52, 10.40)]


def chevron_panel(B, p, q, rise_to_q, g, h=1.9, step=0.15, bw=0.128):
    """one leaf of diagonal boards; rise_to_q: boards climb from p towards q"""
    fr = lib._Frame(p, q)
    z0, z1, W = g + 0.08, g + h, fr.L
    x = -(z1 - z0)
    while x < W:
        poly = [(x, z0), (x + bw, z0), (x + bw + (z1 - z0), z1), (x + (z1 - z0), z1)]
        for bound, sign in ((0.035, 1), (W - 0.035, -1)):
            out = []
            for i in range(len(poly)):
                cur, nxt = poly[i], poly[(i + 1) % len(poly)]
                ci, ni = sign * (cur[0] - bound) >= 0, sign * (nxt[0] - bound) >= 0
                if ci:
                    out.append(cur)
                if ci != ni:
                    t = (bound - cur[0]) / (nxt[0] - cur[0])
                    out.append((bound, cur[1] + (nxt[1] - cur[1]) * t))
            poly = out
        if len(poly) >= 3:
            mir = poly if rise_to_q else [(W - u, z) for u, z in poly][::-1]
            col = lib.shade('#5e2b27', random.uniform(0.84, 1.12))
            for d, pp in ((0.02, mir), (-0.004, mir[::-1])):
                B.face([fr(u, z, d) for u, z in pp], 'wood_clean', col, uv=[(z, u) for u, z in pp])
        x += step
    # frame of the leaf (rails behind the boards, stiles flush with them)
    for z in (z0 + 0.12, z1 - 0.22):
        fr.box(B, 0.02, W - 0.02, z, z + 0.07, -0.05, -0.006, 'wood_clean', '#47201c', 0.008)
    for u in (0.02, W - 0.065):
        fr.box(B, u, u + 0.045, z0, z1, -0.02, 0.03, 'wood_clean', '#52251f', 0.006)


def chevron8():
    """static node in podole10_gate.glb, so the surveys cannot clip it with the neighbour's footprint"""
    B = lib.Builder()
    pts = CH8 + [FX]
    # seen from the street (NW side), left to right: wicket "\\", then "/", "\\", "/", "\\", and the fixed "\\"
    rise = (False, True, False, True, False, False)
    g = min(G(*p) for p in pts)
    for (p, q), up in zip(zip(pts, pts[1:]), rise):
        chevron_panel(B, p, q, up, g)
    for i, h in ((0, 1.98), (1, 2.0), (5, 2.0)):          # steel posts: hinge/latch of the wicket and of the gate
        p = pts[i]
        B.box(p[0], p[1], G(*p) - 0.3, g + h, 0.085, 0.085, 'metal', '#4a221f', heading(pts[0], pts[-1]), 0.01)
    e = (FX[0] + GU[0] * 0.11, FX[1] + GU[1] * 0.11)        # thin pale end post next to the iron work
    B.box(e[0], e[1], G(*e) - 0.3, g + 2.02, 0.1, 0.1, 'concrete', '#b9b6ae', math.atan2(GU[1], GU[0]), 0.015)
    fr = lib._Frame(CH8[0], CH8[1])                          # letter box on the wicket
    fr.box(B, 0.24, 0.47, g + 1.23, g + 1.45, 0.02, 0.1, 'metal', '#3a342e', 0.012)
    gate_nodes.append(B.to_object('chevron8', origin=(pts[0][0], pts[0][1], g)))
    # one segment per run: its middle stays clear of the footprint the survey of no. 8 cuts around
    seg_col(CH8[0], CH8[-1], 0.05, 1.9)
    seg_col(CH8[-1], FX, 0.05, 1.9)


def board_fence(pts, h=1.6, col='#98938a'):
    """weathered grey board fence with pointed tops, running back from the gate along the drive"""
    for a, b in zip(pts, pts[1:]):
        fr = lib._Frame(a, b)
        k = int(fr.L / 0.125)
        for i in range(k):
            u = i * fr.L / k + 0.012
            p = along(a, b, u + 0.045)
            g = G(*p)
            c = lib.shade(col, random.uniform(0.86, 1.1))
            zt = h - 0.07 + random.uniform(-0.012, 0.012)
            fr.box(fence, u, u + 0.09, g + 0.07, g + zt, -0.011, 0.011, 'wood_planks', c, 0.004)
            for d in (0.011, -0.011):
                tip = [fr(u, g + zt, d), fr(u + 0.09, g + zt, d), fr(u + 0.045, g + zt + 0.07, d)]
                fence.face(tip if d > 0 else tip[::-1], 'wood_planks', c)
        for u0, u1 in ((i * 2.2, min(fr.L, (i + 1) * 2.2)) for i in range(int(math.ceil(fr.L / 2.2)))):
            g = G(*along(a, b, (u0 + u1) / 2))
            for z in (0.32, h - 0.35):
                fr.box(fence, u0, u1, g + z, g + z + 0.06, -0.045, -0.012, 'wood_planks', '#77726a', 0.006)
            q = along(a, b, u0)
            fence.box(q[0], q[1], G(*q) - 0.3, G(*q) + h - 0.05, 0.09, 0.09, 'wood_planks', '#6f6a62', heading(a, b), 0.01)
        seg_col(a, b, 0.05, h)


def fences():
    cream_wall([(GR[0] - GU[0] * 0.2, GR[1] - GU[1] * 0.2), (3.0, 0.6), (9.3, -10.8), (11.6, -18.8)])
    # NE side of the drive: grey boards from the last thin iron post (no thick pillar there)
    board_fence([(FX[0] + GU[0] * 0.14, FX[1] + GU[1] * 0.14 - 0.12), (7.2, 3.65), (12.8, -1.85)])
    mesh_fence([(12.8, -1.85), (24.0, -12.9), (33.5, -22.2), (24.9, -35.75)], 1.5)
    mesh_fence([BACK_END, (10.0, -56.6)], 1.5)
    mesh_fence([BACK_FENCE_W[-1], (-19.5, -35.5), (-37.0, -20.0), (-55.0, -4.5)], 1.45)
    precast_run(EAST_FENCE)
    precast_run([BACK_END, GATE_E])
    precast_run(BACK_FENCE_W)
    ga, gb = (1.35, -6.5), (3.05, -6.5)          # placed from the fitted Street View camera
    plank_door(fence, gb, ga, 0.1, math.dist(ga, gb) - 0.2, 2.65, '#3b312a', d=-0.02)
    plank_door(fence, ga, gb, 0.1, math.dist(ga, gb) - 0.2, 2.65, '#3b312a', d=-0.02)
    seg_col(ga, gb, 0.05, 2.7)
    wa, wb = (3.05, -6.5), (6.75, -6.5)          # low grey block wall up to the cream wall
    fr = lib._Frame(wa, wb)
    gw = G(*wa)
    fr.box(fence, 0.02, fr.L, min(G(*wa), G(*wb)) - 0.4, gw + 1.88, -0.11, 0.11, 'brick_white', '#96938c', 0.01)
    fr.box(fence, 0.0, fr.L + 0.03, gw + 1.88, gw + 1.96, -0.14, 0.14, 'concrete', '#8f8b83', 0.012)
    seg_col(wa, wb, 0.12, 2.0)
    # narrow worn concrete threshold at the gate line (photo: asphalt runs up to it)
    a_, b_ = (GR[0] + GU[0] * 0.05, GR[1] + GU[1] * 0.05), (FX[0], FX[1])
    m = int(math.dist(a_, b_) / 0.3)
    rows = []
    for i in range(m + 1):
        p = lerp(a_, b_, i / m)
        row = []
        for d, z in ((-0.17, 0.004), (-0.12, 0.028), (0.13, 0.028), (0.19, 0.004)):
            d += 0.025 * lib.noise.noise(Vector((i * 0.7, d * 9, 0)))
            x, n_ = p[0] - GU[1] * d, p[1] + GU[0] * d
            row.append(Vector((x, n_, G(x, n_) + z)))
        rows.append(row)
    for r0, r1 in zip(rows, rows[1:]):
        for k, c in enumerate(('#7d766a', '#a29d92', '#7d766a')):
            q = [r0[k], r1[k], r1[k + 1], r0[k + 1]]
            if (q[1] - q[0]).cross(q[3] - q[0]).z < 0:
                q = q[::-1]
            fence.face(q, 'concrete_ground', uv=[(v.x, v.y) for v in q], cols=[lib._vary(lib.lin(c), v, 0.18) for v in q])
    chevron8()
    # north side of the street
    picket_wall((4.35, 24.3), (11.4, 33.1))
    picket_wall((11.4, 33.1), (6.0, 37.6))


# ====================================================================== plants (positions only)
def plants():
    out = []

    def add(species, x, n, h, **kw):
        d = dict(species=species, x=round(x, 2), n=round(n, 2), height=h)
        d.update(kw)
        out.append(d)
    add('juniper', 4.3, 5.5, 6.0, radius=1.6, note='big old juniper/cypress left of the gate (photo)')
    add('juniper', 5.6, 4.4, 4.6, radius=1.0)
    add('shrub', 2.45, 7.55, 1.9, radius=0.55, note='bare twiggy shrub behind wicket')
    add('shrub', 9.8, 0.4, 1.7, radius=0.9, colour='dry-brown')
    add('shrub', 11.2, -0.9, 1.3, radius=0.7)
    for i in range(9):
        t = i / 8
        add('thuja' if i % 3 else 'shrub', 13.0 + 13.5 * t + random.uniform(-.3, .3), -3.4 - 13.0 * t, 2.2 + random.uniform(-.4, .6))
    add('willow', 19.5, 2.5, 5.0, radius=2.4, note='weeping willow seen left of juniper')
    add('spruce', 27.0, 5.5, 7.5)
    add('spruce', 31.0, 2.0, 6.5)
    add('fruit_tree', 19.0, -0.5, 4.2, radius=2.0)
    add('fruit_tree', 24.5, 3.0, 4.6, radius=2.3)
    add('walnut', 29.5, -12.5, 8.0, radius=3.4)
    add('shrub', -10.5, -45.0, 2.5, radius=1.7)
    add('fruit_tree', -17.0, -44.0, 4.0, radius=2.0)
    for i in range(8):
        add('thuja', 5.2 + i * 0.75 - 0.9, 26.9 + i * 0.95 + 0.7, 4.4 + random.uniform(-.5, .5), radius=0.6)
    for x, n in ((21.0, -2.5), (24.0, -7.0), (8.9, 1.2), (20.5, -12.0)):
        add('flowers', x, n, 0.4)
    json.dump(out, open(os.path.join(ROOT, 'data/build/plants_podole.json'), 'w'), indent=1)


# ====================================================================== build
house10()
drive()
gate()
rear_gate()
fences()
outbuildings()
poles_and_wires()
yard_props()
podole12()
podole8_6()
podole16()
others()
plants()

def shrink_glb(path):
    """lossless weld of identical vertices plus byte normals (KHR_mesh_quantization); positions, UVs and colours kept"""
    import struct
    raw = open(path, 'rb').read()
    n = struct.unpack('<I', raw[12:16])[0]
    j, blob = json.loads(raw[20:20 + n]), raw[28 + n:]
    DT = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}
    NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}

    def read(i):
        a = j['accessors'][i]
        v = j['bufferViews'][a['bufferView']]
        off = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        assert v.get('byteStride', 0) in (0, NC[a['type']] * np.dtype(DT[a['componentType']]).itemsize)
        return np.frombuffer(blob, DT[a['componentType']], a['count'] * NC[a['type']], off).reshape(a['count'], -1)
    out, views, accs = bytearray(), [], []

    def add(arr, ct, typ, target, stride=None, **kw):
        while len(out) % 4:
            out.append(0)
        data = arr.tobytes()
        v = {'buffer': 0, 'byteOffset': len(out), 'byteLength': len(data), 'target': target}
        if stride:
            v['byteStride'] = stride
        views.append(v)
        out.extend(data)
        accs.append(dict(bufferView=len(views) - 1, componentType=ct, count=len(arr), type=typ, **kw))
        return len(accs) - 1
    for mesh in j['meshes']:
        for p in mesh['primitives']:
            att = {k: read(i) for k, i in p['attributes'].items()}
            idx = read(p['indices']).ravel()
            nrm = np.zeros((len(att['NORMAL']), 4), np.int8)
            nrm[:, :3] = np.round(att['NORMAL'] * 127)
            att['NORMAL'] = nrm
            key = np.concatenate([np.ascontiguousarray(a).view(np.uint8).reshape(len(a), -1) for a in att.values()], 1)
            _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
            idx = inv.ravel()[idx]
            new = {}
            for k, a in att.items():
                a = np.ascontiguousarray(a[first])
                if k == 'NORMAL':
                    new[k] = add(a, 5120, 'VEC3', 34962, 4, normalized=True)
                elif k == 'POSITION':
                    new[k] = add(a, 5126, 'VEC3', 34962, min=a.min(0).tolist(), max=a.max(0).tolist())
                elif a.dtype == np.uint16:
                    new[k] = add(a, 5123, 'VEC%d' % a.shape[1], 34962, normalized=True)
                else:
                    new[k] = add(a, 5126, 'VEC%d' % a.shape[1], 34962)
            p['attributes'] = new
            small = len(first) < 65535
            p['indices'] = add(idx.astype(np.uint16 if small else np.uint32), 5123 if small else 5125, 'SCALAR', 34963)
    while len(out) % 4:
        out.append(0)
    j.update(accessors=accs, bufferViews=views, buffers=[{'byteLength': len(out)}])
    for key in ('extensionsUsed', 'extensionsRequired'):
        j[key] = sorted(set(j.get(key, []) + ['KHR_mesh_quantization']))
    head = json.dumps(j, separators=(',', ':')).encode()
    head += b' ' * (-len(head) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, 28 + len(head) + len(out)))
        f.write(struct.pack('<I4s', len(head), b'JSON') + head)
        f.write(struct.pack('<I4s', len(out), b'BIN\0') + out)


def merged(*builders):
    out = lib.Builder()
    for b in builders:
        base = len(out.v)
        out.v += b.v
        out.f += [[base + i for i in f] for f in b.f]
        out.fm += b.fm
        out.fs += b.fs
        out.uv += b.uv
        out.col += b.col
        out.triangles += b.triangles
    return out


# one mesh, one primitive per material: keeps the draw calls low
static = merged(house, yard, neigh, vill, fence, props)
print('MATERIALS', sorted(set(static.fm)))
objs = [static.to_object('podole10_static')]
tris = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs + gate_nodes}
print('TRIS', tris, 'total', sum(tris.values()))

# drive-through check: car corridor must be free of colliders



def _segd(p, a, b):
    ax, ay, bx, by = *a, *b
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy or 1)))
    return math.dist(p, (ax + dx * t, ay + dy * t))


worst = []
for a, b in zip(ROUTE, ROUTE[1:]):
    for i in range(int(math.dist(a, b) / 0.25) + 1):
        p = along(a, b, i * 0.25)
        for c in COL:
            if c['h1'] < G(*p) + 0.3 or c['h0'] > G(*p) + 2:
                continue
            if c['t'] == 'cyl':
                d = math.dist(p, c['c']) - c['r']
            elif c['t'] == 'seg':
                d = _segd(p, c['a'], c['b']) - c['r']
            else:
                q = c['p']
                d = min(_segd(p, q[k], q[(k + 1) % len(q)]) for k in range(len(q)))
            if d < 1.15:
                worst.append((round(d, 2), (round(p[0], 1), round(p[1], 1)), c['t']))
worst.sort()
print('ROUTE clearance violations (<1.15 m):', len(worst), worst[:8])

if 'export' in ARGS:
    lib.export_glb(os.path.join(ROOT, 'game/assets/podole10.glb'), objs)
    shrink_glb(os.path.join(ROOT, 'game/assets/podole10.glb'))
    lib.export_glb(os.path.join(ROOT, 'game/assets/podole10_gate.glb'), gate_nodes)
    json.dump(COL, open(os.path.join(ROOT, 'data/build/colliders_podole.json'), 'w'))
    json.dump(sorted(set(COVERED)), open(os.path.join(ROOT, 'data/build/covered_podole.json'), 'w'))
    json.dump({'route': ROUTE}, open(os.path.join(ROOT, 'data/build/route_podole.json'), 'w'))
    print('EXPORTED colliders', len(COL), 'covered', len(set(COVERED)))

# ====================================================================== preview renders
views = [a for a in ARGS if a not in ('export', 'final', 'cull', 'nojuniper')]
if views:
    import bpy
    # preview-only ground, street and drive
    gb = lib.Builder()

    def on_track(x, n):
        return None
    for xi in range(-95, 100, 2):
        for ni in range(-95, 100, 2):
            x, n = xi, ni
            d_route = min(_segd((x + 1, n + 1), a, b) for a, b in zip(ROUTE[1:], ROUTE[2:]))
            d_street = min(_segd((x + 1, n + 1), a, b) for a, b in
                           zip([(-4.8, 7.2), (18.3, 36.3), (52.7, 67.9)], [(18.3, 36.3), (52.7, 67.9), (80, 90)]))
            d_st2 = min(_segd((x + 1, n + 1), a, b) for a, b in [((-4.8, 7.2), (-1, 10)), ((-4.8, 7.2), (-30, -2))])
            mat = 'g_grass'
            if d_street < 2.6 or math.dist((x, n), (-5, 8)) < 6:
                mat = 'asphalt_worn'
            elif d_route < 1.8:
                mat = 'g_track'
            elif -35 < n < -12 and -2 < x < 22:
                mat = 'g_dirt'
            q = [(x, n), (x + 2, n), (x + 2, n + 2), (x, n + 2)]
            gb.face([V3(p, G(*p) - 0.02) for p in q], mat, None)
    ground_obj = gb.to_object('preview_ground')
    # preview-only juniper blobs so the composition can be compared
    jb = lib.Builder()
    for x, n, h, rad in ((4.3, 5.5, 6.0, 1.6), (5.6, 4.4, 4.6, 1.0)):
        g = G(x, n)
        for i in range(10):
            z0, z1 = g + 0.3 + h * i / 10, g + 0.3 + h * (i + 1.5) / 10
            jb.cyl((x, n, z0), (x, n, min(z1, g + h)), rad * (1 - (i / 10) ** 2 * 0.8), 'paint', '#4f5a2c', 11,
                   r2=rad * (1 - ((i + 1) / 10) ** 1.6 * 0.95))
    if 'nojuniper' not in ARGS:
        jb.to_object('preview_juniper')
    lib.preview_materials()
    if 'cull' in ARGS:
        for m in bpy.data.materials:
            m.use_backface_culling = True
    lib.sun_sky(azimuth=265, elevation=30, strength=3.6)
    out = os.path.join(ROOT, 'docs/ref') if 'final' in ARGS else \
        os.environ.get('SCRATCH', '/tmp')
    G0 = G(-1.5, 11.5)

    def look(cam, az_deg, pitch_deg, dist=10):
        a = math.radians(az_deg)
        return (cam[0] + math.sin(a) * dist, cam[1] + math.cos(a) * dist, cam[2] + math.tan(math.radians(pitch_deg)) * dist)
    VIEWS = {
        'roof86': ((-6.0, 33.0, 17.0), (15.0, 20.0, 11.0), 70, (1100, 700)),
        # name: (camera, target, hfov, res)
        'gate': ((-3.2, 11.05, G0 + 2.5), look((-3.2, 11.05, G0 + 2.5), 139, -1.8), 70, (1148, 1063)),
        'sw12': ((-0.5, 12.5, G0 + 2.4), look((-0.5, 12.5, G0 + 2.4), 214, -3), 100, (1091, 549)),
        'ne': ((-3.0, 9.0, G0 + 2.5), look((-3.0, 9.0, G0 + 2.5), 38, 1), 100, (1091, 549)),
        'od': ((17.0, 33.5, 4.4 + 2.5), look((17.0, 33.5, 4.4 + 2.5), 218, -1), 100, (1091, 549)),
        'yard': ((19.0, -46.0, 4.4), (7.0, -24.0, 3.6), 85, (1100, 700)),
        'rear': ((3.0, -74.0, 4.2), (12.0, -30.0, 4.5), 70, (1100, 700)),
        'house': ((6.0, -3.0, 5.8), (22.0, -22.0, 7.5), 70, (900, 900)),
        'sw10': ((10.0, -36.0, 3.5), (21.0, -23.0, 6.5), 75, (900, 900)),
        'gateclose': ((-2.4, 9.0, G0 + 1.5), (1.4, 6.3, G0 + 0.9), 70, (1100, 800)),
        'top': ((-2.0, -28.0, 150.0), (-2.0, -27.9, 0.0), 52, (1100, 1100)),
        'street2': ((3.0, 2.0, G0 + 2.2), (-8.0, 14.0, G0 + 1.5), 90, (1100, 700)),
    }
    for v in views:
        if v in VIEWS:
            cam, tgt, fov, res = VIEWS[v]
            if 'final' not in ARGS:
                res = (int(res[0] * 0.9), int(res[1] * 0.9))
            lib.render(os.path.join(out, 'render_podole_%s.jpg' % v), cam, tgt, fov, res, 24)
    print('RENDERED', views)

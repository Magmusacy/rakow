"""Second half of blender/north_sites.py (run it through that file): placement, walls, buildings, street furniture,
GLB with EXT_mesh_gpu_instancing and data/north_sites.json. Geometry helpers come from blender/markets.py."""
import json, math, os, random, struct
import numpy as np
from shapely.geometry import Polygon, box as sbox

import markets as MK
import facades_kit as K

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
P = lambda *a: os.path.join(ROOT, *a)

# --------------------------------------------------------------------------- terrain
_reg = json.load(open(P('data/build/north_region.json')))
_final = P('data/build/north/height_final.npy')
_H = np.load(_final if os.path.exists(_final) else P(_reg['height_npy'])).astype(float)
_X0, _N1 = _reg['height_origin']['x'], _reg['height_origin']['n']


def gh(x, n):
    if n < _reg['rect'][1] or x < _reg['rect'][0]:
        return MK.gh(x, n)
    c = min(max(x - _X0, 0), _H.shape[1] - 1.001)
    r = min(max(_N1 - n, 0), _H.shape[0] - 1.001)
    i, j = int(c), int(r)
    a, b = c - i, r - j
    return float((_H[j, i] * (1 - a) + _H[j, i + 1] * a) * (1 - b) + (_H[j + 1, i] * (1 - a) + _H[j + 1, i + 1] * a) * b)


# --------------------------------------------------------------------------- yard frame: a = into the yard, b = north along the front wall
G = (911.55, 1185.4)
E_A, E_B = (0.9397, -0.3420), (0.3420, 0.9397)
HEAD_A, HEAD_B = 110.0, 20.0


def ab(a, b):
    return (G[0] + a * E_A[0] + b * E_B[0], G[1] + a * E_A[1] + b * E_B[1])


def hab(a, b):
    return gh(*ab(a, b))


def vec(bearing):
    r = math.radians(bearing)
    return (math.sin(r), math.cos(r))


rng = random.Random(39)
M_KR, M_OR, M_RB = MK.Mesh(), MK.Mesh(), MK.Mesh()
BRICK_T = (0.40, 0.33, 0.33)            # tint over the red brick photo: dark brown clinker
CAP = '#3a3230'
BOARD = '#3d2c24'
c_poly, c_seg, c_cyl, c_box = MK.c_poly, MK.c_seg, MK.c_cyl, MK.c_box


def qbox(M, p0, p1, w, h0, h1, mat, col, h0b=None, h1b=None, skip=()):
    """upright box of width w along the ground segment p0-p1; optional different heights at p1"""
    dx, dn = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dn)
    if L < 1e-6:
        return
    u = (dx / L, dn / L)
    v = (-u[1], u[0])
    h0b = h0 if h0b is None else h0b
    h1b = h1 if h1b is None else h1b
    pt = lambda p, s, h: (p[0] + v[0] * s * w / 2, p[1] + v[1] * s * w / 2, h)
    a, b, c, d = pt(p0, -1, h0), pt(p1, -1, h0b), pt(p1, 1, h0b), pt(p0, 1, h0)
    A, B, C, D = pt(p0, -1, h1), pt(p1, -1, h1b), pt(p1, 1, h1b), pt(p0, 1, h1)
    for k, f in {'s0': (a, b, B, A), 's1': (c, d, D, C), 'e0': (d, a, A, D), 'e1': (b, c, C, B), 'top': (A, B, C, D), 'bottom': (a, d, c, b)}.items():
        if k not in skip:
            M.quad(*f, mat, col)


def along(p0, p1, t):
    return (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t)


# =========================================================================== KRAZTRANS
def brick_wall(M, p0, p1, h=1.30, pillar=3.3, collide=True):
    """stepped clinker wall with thicker pillars and dark caps"""
    L = math.dist(p0, p1)
    n = max(1, round(L / pillar))
    for i in range(n + 1):
        x, y = along(p0, p1, i / n)
        g = gh(x, y)
        q0, q1 = along(p0, p1, i / n - 0.23 / L), along(p0, p1, i / n + 0.23 / L)
        qbox(M, q0, q1, 0.46, g - 0.25, g + h + 0.30, 'brick_red', BRICK_T)
        qbox(M, along(p0, p1, i / n - 0.29 / L), along(p0, p1, i / n + 0.29 / L), 0.58, g + h + 0.30, g + h + 0.38, 'paint', CAP)
    for i in range(n):
        a, b = along(p0, p1, i / n), along(p0, p1, (i + 1) / n)
        top = max(gh(*a), gh(*b)) + h
        g = min(gh(*a), gh(*b))
        qbox(M, along(p0, p1, i / n + 0.22 / L), along(p0, p1, (i + 1) / n - 0.22 / L), 0.26, g - 0.25, top, 'brick_red', BRICK_T)
        qbox(M, along(p0, p1, i / n + 0.22 / L), along(p0, p1, (i + 1) / n - 0.22 / L), 0.36, top, top + 0.07, 'paint', CAP)
    if collide:
        c_seg(p0, p1, 0.28, min(gh(*p0), gh(*p1)) - 0.5, max(gh(*p0), gh(*p1)) + h + 0.3)


def board_fence(M, p0, p1, h=1.55):
    L = math.dist(p0, p1)
    n = int(L / 0.17)
    for i in range(n):
        a, b = along(p0, p1, (i + 0.12) * 0.17 / L), along(p0, p1, (i + 0.88) * 0.17 / L)
        g = gh(*a)
        qbox(M, a, b, 0.03, g + 0.06, g + h + rng.uniform(-0.01, 0.01), 'paint', BOARD, skip=('bottom',))
    for z in (0.35, h - 0.3):
        qbox(M, p0, p1, 0.05, gh(*p0) + z, gh(*p0) + z + 0.08, 'paint', '#2c201a', gh(*p1) + z, gh(*p1) + z + 0.08)
    for i in range(int(L / 2.5) + 1):
        a = along(p0, p1, min(1, i * 2.5 / L))
        g = gh(*a)
        MK.Mesh.obox(M, a[0], a[1], g - 0.2, g + h + 0.06, 0.09, 0.09, 0, 'metal', '#24201e')
    c_seg(p0, p1, 0.12, min(gh(*p0), gh(*p1)) - 0.5, max(gh(*p0), gh(*p1)) + h)


def panel_fence(M, p0, p1, h=1.8, col='#bdb9ae', collide=True):
    """precast concrete panel fence"""
    L = math.dist(p0, p1)
    n = max(1, round(L / 2.1))
    for i in range(n + 1):
        x, y = along(p0, p1, i / n)
        g = gh(x, y)
        M.obox(x, y, g - 0.25, g + h + 0.1, 0.16, 0.16, math.atan2(p1[1] - p0[1], p1[0] - p0[0]), 'concrete', '#a9a69c')
    for i in range(n):
        a, b = along(p0, p1, i / n), along(p0, p1, (i + 1) / n)
        for k in range(3):
            qbox(M, a, b, 0.07 if k % 2 else 0.055, gh(*a) + k * h / 3 - 0.02, gh(*a) + (k + 1) * h / 3 - 0.035, 'concrete_panel', col,
                 gh(*b) + k * h / 3 - 0.02, gh(*b) + (k + 1) * h / 3 - 0.035)
    if collide:
        c_seg(p0, p1, 0.12, min(gh(*p0), gh(*p1)) - 0.5, max(gh(*p0), gh(*p1)) + h)


def banner(M, a0, b0, b1, z0, z1, lines, bg, fg, a=None):
    """banner on the road side of the front wall between yard coordinates b0..b1 (b0 < b1)"""
    p0, p1 = ab(a0, b1), ab(a0, b0)
    g = (hab(a0, b0) + hab(a0, b1)) / 2
    W = MK.Wall(p0, p1, g)
    W.box(M, 0, W.L, z0, z1, 0.0, 0.02, 'paint', bg)
    h = (z1 - z0) / len(lines)
    for i, (t, c) in enumerate(lines):
        W.text(M, t, 0.15, W.L - 0.15, z1 - (i + 1) * h + 0.07, z1 - i * h - 0.07, 0.028, 0, c or fg)


def front(M):
    """wall towards the road: from north to south as seen on Street View"""
    A = 0.0
    brick_wall(M, ab(A, 31.0), ab(A, 21.2))
    board_fence(M, ab(A, 21.0), ab(A, 14.9))
    banner(M, -0.12, 15.3, 17.9, 0.62, 1.55, [('Leasing', None), ('dla firm', '#4a4f58')], '#f2f2ee', '#1d2f57')
    brick_wall(M, ab(A, 14.7), ab(A, 9.95), pillar=4.8)
    brick_wall(M, ab(A, 8.35), ab(A, 2.95), pillar=5.4)
    # wicket with a letterbox
    p0, p1 = ab(A, 9.7), ab(A, 8.6)
    g = hab(A, 9.1)
    for i in range(8):
        a, b = along(p0, p1, i / 8 + 0.02), along(p0, p1, (i + 0.82) / 8)
        qbox(M, a, b, 0.04, g + 0.08, g + 1.52, 'metal', '#2e241f')
    for z in (0.14, 1.40):
        qbox(M, p0, p1, 0.05, g + z, g + z + 0.08, 'metal', '#2e241f')
    qbox(M, ab(-0.09, 9.45), ab(-0.09, 9.0), 0.09, g + 0.95, g + 1.22, 'metal', '#c8cacc')
    c_seg(p0, p1, 0.12, g - 0.5, g + 1.6)
    # "ŁAGOWSKA 39" in pale metal letters
    W = MK.Wall(ab(-0.16, 5.9), ab(-0.16, 3.45), hab(0, 4.7))
    W.text(M, 'ŁAGOWSKA 39', 0, W.L, 0.98, 1.36, 0.02, 0.03, '#d8d6cc', 'metal')
    # south of the gate
    brick_wall(M, ab(A, -2.95), ab(A, -13.4))
    board_fence(M, ab(A, -13.6), ab(A, -24.4))
    banner(M, -0.12, -19.6, -16.3, 0.55, 1.55, [('Leasing', '#1d2f57')], '#f4f4f0', '#1d2f57')
    W = MK.Wall(ab(-0.10, -22.3), ab(-0.10, -23.5), hab(0, -23))
    W.box(M, 0, W.L, 1.25, 1.55, 0, 0.015, 'paint', '#d9d9d4')
    W.text(M, 'MONITORING', 0.06, W.L - 0.06, 1.3, 1.5, 0.02, 0, '#2a2c30')
    brick_wall(M, ab(A, -24.6), ab(A, -29.7))
    # gate pillars
    for b in (-2.95, 2.95):
        x, y = ab(0, b)
        g = gh(x, y)
        ang = math.atan2(E_B[1], E_B[0])
        M.obox(x, y, g - 0.25, g + 1.85, 0.52, 0.52, ang, 'brick_red', BRICK_T)
        M.obox(x, y, g + 1.85, g + 1.94, 0.64, 0.64, ang, 'paint', CAP)
        c_box(x, y, 0.52, 0.52, ang, g - 0.5, g + 2.0)
    x, y = ab(-0.05, -2.95)
    M.obox(x, y, gh(x, y) + 1.94, gh(x, y) + 2.08, 0.12, 0.12, 0, 'emissive', '#c8741a')


GATE_W = 5.4
GATE_A = 0.22


def gate_mesh():
    """the sliding leaf, built about its own origin (middle of the opening)"""
    M = MK.Mesh()
    g = 0.0
    n = 31
    for i in range(n):
        b = -GATE_W / 2 + 0.05 + i * (GATE_W - 0.2) / (n - 1)
        qbox(M, ab(GATE_A, b), ab(GATE_A, b + 0.085), 0.035, g + 0.16, g + 1.52, 'metal', '#2f2420')
    for z, h in ((0.10, 0.11), (1.22, 0.07)):
        qbox(M, ab(GATE_A + 0.045, -GATE_W / 2), ab(GATE_A + 0.045, GATE_W / 2), 0.06, g + z, g + z + h, 'metal', '#261d1a')
    for b in (-GATE_W / 2, GATE_W / 2 - 0.08):
        qbox(M, ab(GATE_A, b), ab(GATE_A, b + 0.08), 0.07, g + 0.08, g + 1.54, 'metal', '#261d1a')
    W = MK.Wall(ab(GATE_A - 0.03, 0.55), ab(GATE_A - 0.03, -0.35), g)
    W.box(M, 0, W.L, 1.12, 1.48, 0, 0.012, 'paint', '#e8e8e4')
    W.text(M, 'UWAGA', 0.08, W.L - 0.08, 1.31, 1.45, 0.016, 0, '#b02018')
    W.text(M, 'BRAMA\nAUTOMATYCZNA', 0.05, W.L - 0.05, 1.14, 1.31, 0.016, 0, '#2a2c30')
    for b in (-2.0, 2.0):
        x, y = ab(GATE_A, b)
        M.cyl((x - 0.02 * E_A[0], y - 0.02 * E_A[1], 0.08), (x + 0.02 * E_A[0], y + 0.02 * E_A[1], 0.08), 0.08, 'metal', '#55585c', 10)
    return M


def billboard(M):
    """blank white panel on a tall steel post, with our own plain lettering"""
    x, y = ab(-0.55, 8.4)
    g = gh(x, y)
    M.cyl((x, y, g - 0.3), (x, y, g + 4.15), 0.07, 'metal', '#6f747a', 10)
    c_cyl(x, y, 0.16, g - 0.5, g + 4.2)
    nb = 232.0                                            # turned towards the drivers coming from Orlen
    nx, ny = vec(nb)
    t = vec(nb - 90)                                      # u runs left to right for the viewer
    w = 2.7
    a = (x - t[0] * w / 2 + nx * 0.14, y - t[1] * w / 2 + ny * 0.14)
    b = (x + t[0] * w / 2 + nx * 0.14, y + t[1] * w / 2 + ny * 0.14)
    for p0, p1 in ((a, b), ((b[0] - nx * 0.16, b[1] - ny * 0.16), (a[0] - nx * 0.16, a[1] - ny * 0.16))):
        W = MK.Wall(p0, p1, g)
        W.box(M, 0, W.L, 4.05, 5.65, -0.04, 0.02, 'paint', '#eeefec')
        W.box(M, -0.04, W.L + 0.04, 4.01, 4.06, -0.05, 0.035, 'metal', '#9a9da0')
        W.box(M, -0.04, W.L + 0.04, 5.64, 5.70, -0.05, 0.035, 'metal', '#9a9da0')
        W.text(M, 'KRAZTRANS', 0.18, W.L - 0.18, 4.72, 5.38, 0.03, 0, '#1c3f7a')
        W.text(M, 'SERWIS  •  CIĘŻARÓWKI  •  BUSY', 0.25, W.L - 0.25, 4.22, 4.55, 0.03, 0, '#3a3f48')
        W.box(M, 0.2, W.L - 0.2, 4.64, 4.68, 0.02, 0.03, 'paint', '#c2392b')


def road_lamp(M, x, n, heading, h=10.0, arms=1, collide=True):
    """tall grey steel column with a curved arm (heading = where the arm points)"""
    g = gh(x, n)
    M.cyl((x, n, g - 0.3), (x, n, g + h - 0.7), 0.13, 'metal', '#9599 9d'.replace(' ', ''), 8, 0.075)
    for k in range(arms):
        d = vec(heading + k * 180)
        path = [(x, n, g + h - 0.75), (x + d[0] * 0.22, n + d[1] * 0.22, g + h - 0.18), (x + d[0] * 0.7, n + d[1] * 0.7, g + h + 0.04), (x + d[0] * 1.6, n + d[1] * 1.6, g + h + 0.10)]
        M.tube(path, 0.05, 'metal', '#95999d', 6)
        M.obox(x + d[0] * 1.82, n + d[1] * 1.82, g + h + 0.03, g + h + 0.20, 0.62, 0.28, math.atan2(d[1], d[0]), 'metal', '#6d7075')
        M.obox(x + d[0] * 1.86, n + d[1] * 1.86, g + h + 0.01, g + h + 0.035, 0.34, 0.2, math.atan2(d[1], d[0]), 'paint', '#dfe3e6')
    if collide:
        c_cyl(x, n, 0.15, g - 0.5, g + 3)


def pole(M, x, n, h=11.0, ang=0.0, collide=True):
    """concrete power pole with a cross arm"""
    g = gh(x, n)
    M.cyl((x, n, g - 0.3), (x, n, g + h), 0.17, 'concrete', '#b2aea2', 8, 0.11)
    u = (math.cos(ang), math.sin(ang))
    for z, w in ((h - 0.25, 1.7), (h - 1.0, 1.2)):
        M.cyl((x - u[0] * w / 2, n - u[1] * w / 2, g + z), (x + u[0] * w / 2, n + u[1] * w / 2, g + z), 0.045, 'metal', '#6d7075', 6)
        for s in (-1, -0.4, 0.4, 1):
            px, py = x + u[0] * w / 2 * s, n + u[1] * w / 2 * s
            M.cyl((px, py, g + z), (px, py, g + z + 0.16), 0.035, 'paint', '#5d7f86', 6)
    if collide:
        c_cyl(x, n, 0.2, g - 0.5, g + 3)


def wires(M, p0, p1, sag=0.35, offs=(-0.55, 0.0, 0.55)):
    dx, dn = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dn)
    v = (-dn / L, dx / L)
    for o in offs:
        pts = []
        for i in range(9):
            t = i / 8
            pts.append((p0[0] + dx * t + v[0] * o, p0[1] + dn * t + v[1] * o, p0[2] + (p1[2] - p0[2]) * t - sag * 4 * t * (1 - t)))
        M.tube(pts, 0.009, 'rubber', '#1c1d20', 3)


def hip_roof(M, rect, eave, ridge, over, mat, col, soffit='#d9d6cc', fascia='#3a3c40', solar_side=None):
    """rect: 4 ccw corners; shallow hip roof with wide eaves"""
    pts = [np.array(p) for p in rect]
    if np.linalg.norm(pts[1] - pts[0]) < np.linalg.norm(pts[2] - pts[1]):
        pts = pts[1:] + pts[:1]
    u = (pts[1] - pts[0]) / np.linalg.norm(pts[1] - pts[0])
    v = (pts[3] - pts[0]) / np.linalg.norm(pts[3] - pts[0])
    c = [pts[0] - u * over - v * over, pts[1] + u * over - v * over, pts[2] + u * over + v * over, pts[3] - u * over + v * over]
    half = np.linalg.norm(c[3] - c[0]) / 2
    r0 = c[0] + v * half + u * half
    r1 = c[1] + v * half - u * half
    V = lambda p, h: (float(p[0]), float(p[1]), h)
    faces = [(V(c[0], eave), V(c[1], eave), V(r1, ridge), V(r0, ridge)), (V(c[2], eave), V(c[3], eave), V(r0, ridge), V(r1, ridge))]
    for f in faces:
        M.quad(*f, mat, col)
    M.tri((V(c[1], eave), V(c[2], eave), V(r1, ridge)), mat, col)
    M.tri((V(c[3], eave), V(c[0], eave), V(r0, ridge)), mat, col)
    for i in range(4):
        a, b = c[i], c[(i + 1) % 4]
        M.quad(V(a, eave - 0.18), V(b, eave - 0.18), V(b, eave + 0.02), V(a, eave + 0.02), 'paint', fascia)
    M.quad(V(c[3], eave - 0.16), V(c[2], eave - 0.16), V(c[1], eave - 0.16), V(c[0], eave - 0.16), 'paint', soffit)
    if solar_side is not None:
        a, b, d_, e = [np.array(q) for q in faces[solar_side]]
        nrm = np.cross(b - a, e - a)
        nrm /= np.linalg.norm(nrm)
        for i in range(10):
            for j in range(3):
                s0, s1, t0, t1 = 0.2 + i * 0.06, 0.2 + i * 0.06 + 0.058, 0.1 + j * 0.25, 0.1 + j * 0.25 + 0.24
                at = lambda s, t: tuple((a + (b - a) * s) * (1 - t) + (e + (d_ - e) * s) * t + nrm * 0.06)
                M.quad(at(s0, t0), at(s1, t0), at(s1, t1), at(s0, t1), 'paint', '#11151a')


def walls_of(M, ring, floor, eave, col, mat='plaster', holes={}, plinth=None):
    """ccw ring; returns the Wall frames (edge k from ring[k] to ring[k+1])"""
    out = []
    for k in range(len(ring)):
        W = MK.Wall(ring[k], ring[(k + 1) % len(ring)], floor)
        MK.wall_with_holes(M, W, sbox(0, -0.3, W.L, eave), holes.get(k, []), mat, col, reveal=0.14 if holes.get(k) else 0, reveal_col=col)
        if plinth:
            for u0, u1 in [(0, W.L)]:
                cut = [h for h in holes.get(k, []) if h[2] < 0.3]
                x = u0
                for h in sorted(cut):
                    W.rect(M, x, h[0], -0.3, 0.28, 0.01, 'paint', plinth)
                    x = h[1]
                W.rect(M, x, u1, -0.3, 0.28, 0.01, 'paint', plinth)
        out.append(W)
    return out


def ccw(ring):
    s = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
    return ring if s > 0 else ring[::-1]


OFFICE = [(958.32, 1164.67), (957.2, 1162.17), (955.74, 1162.83), (953.42, 1157.74), (954.87, 1157.08), (953.43, 1153.89), (972.3, 1145.3), (977.27, 1156.09)]
ANNEX = [(957.0, 1165.28), (977.27, 1156.09), (980.15, 1162.35), (959.83, 1171.56)]
HALL = [(950.16, 1190.03), (968.68, 1182.25), (973.52, 1193.9), (955.04, 1201.62)]


def office(M):
    ring = ccw(OFFICE)
    floor = max(gh(*p) for p in ring) + 0.05
    holes, frames = {}, []
    lens = [math.dist(ring[k], ring[(k + 1) % len(ring)]) for k in range(len(ring))]
    for k, L in enumerate(lens):
        h = []
        nx, ny = (ring[(k + 1) % len(ring)][1] - ring[k][1]) / L, -(ring[(k + 1) % len(ring)][0] - ring[k][0]) / L
        west = nx * -E_A[0] + ny * -E_A[1] > 0.4
        if L > 4:
            if west or k == 0:
                h = [(0.4, L - 0.4, 0.15, 2.7), (0.4, L - 0.4, 3.45, 5.7)]
            else:
                m = int((L - 1.2) // 3.0)
                h = [(1.0 + i * 3.0, 2.6 + i * 3.0, z0, z0 + 1.35) for i in range(m) for z0 in (1.0, 3.9)]
        holes[k] = h
    fr = walls_of(M, ring, floor, 6.4, '#5d6064', holes=holes, plinth='#33353a')
    for k, W in enumerate(fr):
        for u0, u1, z0, z1 in holes[k]:
            wide = u1 - u0 > 2.5
            MK.window(M, W, u0, u1, z0, z1, d=-0.13, frame='#2b2e33', panes=max(2, int((u1 - u0) / 1.0)) if wide else 2, dark='#141c22', light=not wide)
        if holes[k] and holes[k][0][1] - holes[k][0][0] > 2.5:
            W.box(M, 0.2, W.L - 0.2, 2.82, 3.3, 0, 0.55, 'paint', '#d7d8d4')
    rect = list(Polygon(ring).minimum_rotated_rectangle.exterior.coords)[:4]
    hip_roof(M, ccw(rect), floor + 6.45, floor + 8.5, 1.0, 'roof_metal', '#8f9499', solar_side=0)
    x, n = Polygon(ring).centroid.coords[0]
    M.obox(x, n, floor + 7.6, floor + 9.2, 0.9, 0.9, 0.4, 'paint', '#3a3c40')
    c_poly(ring, floor - 0.6, floor + 6.4)
    # flat one-storey annex
    ring = ccw(ANNEX)
    f2 = max(gh(*p) for p in ring) + 0.05
    fr = walls_of(M, ring, f2, 3.3, '#696c70', plinth='#33353a')
    for W in fr:
        W.box(M, -0.05, W.L + 0.05, 3.3, 3.55, -0.1, 0.1, 'paint', '#3a3c40')
        for i in range(int(W.L // 4)):
            MK.window(M, W, 1.4 + i * 4, 3.0 + i * 4, 1.0, 2.3, d=0.05, frame='#2b2e33')
    M.poly3([(x, y, f2 + 3.42) for x, y in ring], 'paint', '#55585c')
    c_poly(ring, f2 - 0.6, f2 + 3.5)


def hall(M):
    """workshop hall: light sheet walls, pale gable roof, tall doors towards the yard"""
    ring = ccw(HALL)
    floor = max(gh(*p) for p in ring) + 0.03
    k_long = sorted(range(4), key=lambda k: -math.dist(ring[k], ring[(k + 1) % 4]))[:2]
    south = min(k_long, key=lambda k: (ring[k][1] + ring[(k + 1) % 4][1]))
    ring = ring[south:] + ring[:south]
    eave, ridge = 4.6, 6.4
    holes = {0: [(1.6, 6.0, 0.0, 3.9), (7.6, 12.0, 0.0, 3.9), (13.8, 14.9, 0.0, 2.15)]}
    fr = walls_of(M, ring, floor, eave, '#c9ccce', 'roof_metal', holes)
    W = fr[0]
    for u0, u1, z0, z1 in holes[0]:
        W.rect(M, u0, u1, z0, z1, -0.12, 'metal', '#5a5f66')
        for i in range(1, int((z1 - z0) / 0.45)):
            W.box(M, u0, u1, z0 + i * 0.45 - 0.015, z0 + i * 0.45 + 0.015, -0.12, -0.10, 'metal', '#43474d')
    W.text(M, 'SERWIS', 6.0 + 0.2, 7.4, 3.95, 4.45, 0.03, 0, '#1c3f7a')
    over = 0.45
    A, B = fr[0], fr[2]
    depth = math.dist(ring[1], ring[2])
    for Wd in (A, B):
        Wd_ = Wd
        a, b = Wd_(-over, eave - 0.12, over), Wd_(Wd_.L + over, eave - 0.12, over)
        c, d = Wd_(Wd_.L + over, ridge, -depth / 2), Wd_(-over, ridge, -depth / 2)
        M.quad(a, b, c, d, 'roof_metal', '#d9dcdd')
        M.quad(a - np.array([0, 0, 0.08]), d - np.array([0, 0, 0.08]), c - np.array([0, 0, 0.08]), b - np.array([0, 0, 0.08]), 'paint', '#7c8086')
        M.quad(a - np.array([0, 0, 0.12]), b - np.array([0, 0, 0.12]), b, a, 'paint', '#55585e')
    for Wg in (fr[1], fr[3]):
        M.tri((Wg(0, eave), Wg(Wg.L, eave), Wg(Wg.L / 2, ridge - 0.05)), 'roof_metal', '#c9ccce')
    c_poly(ring, floor - 0.6, floor + eave)


# --------------------------------------------------------------------------- vehicles
INST = []                                    # (model, x, n, h, heading, colour)
SIZE = {'tractor_a': (6.2, 2.55, 0.0), 'tractor_b': (6.2, 2.55, 0.0), 'trailer': (12.7, 2.6, 0), 'tanker': (11.1, 2.5, 0), 'container': (6.1, 2.55, 0),
        'van_panel': (6.0, 2.15, 0), 'van_crew': (6.0, 2.15, 0), 'van_box': (6.2, 2.3, -0.05), 'car_hatch': (4.05, 1.85, 0), 'car_estate': (4.6, 1.9, 0),
        'car_sedan': (4.6, 1.9, 0), 'car_suv': (4.5, 1.95, 0), 'forklift': (3.6, 1.45, 0.35), 'excavator': (4.1, 1.85, 0.8), 'army': (6.8, 2.45, 0.1)}
BLUE, BLUE2, RED, WHITE, BLACKP, SILVER, MAROON = '#3b8ad6', '#1e55b8', '#b81f26', '#e9eae6', '#262a31', '#b9bec4', '#7c2022'


def put(model, x, n, heading, col='#ffffff', collide=True, lift=0.0):
    f = vec(heading)
    hl, hw = SIZE[model][0] * 0.35, SIZE[model][1] * 0.45
    front, back = gh(x + f[0] * hl, n + f[1] * hl), gh(x - f[0] * hl, n - f[1] * hl)
    right, left = gh(x + f[1] * hw, n - f[0] * hw), gh(x - f[1] * hw, n + f[0] * hw)
    pitch, roll = math.atan2(front - back, 2 * hl), math.atan2(right - left, 2 * hw)
    INST.append((model, x, n, (front + back + right + left) / 4 + lift + 0.012, heading, col, pitch, roll))
    if collide:
        L, w, off = SIZE[model]
        cx, cn = x + f[0] * off, n + f[1] * off
        g = gh(x, n)
        c_box(cx, cn, L - 0.1, w - 0.05, math.atan2(f[1], f[0]), g - 0.6, g + 3.0)


def yard_vehicles():
    # south of the entrance: two blue ones close behind the wall, then the long row (noses to the aisle)
    for a, m, c in ((3.95, 'tractor_a', BLUE), (7.0, 'tractor_a', BLUE2), (17.9, 'tractor_b', WHITE), (21.5, 'tractor_a', BLUE), (25.1, 'tractor_a', BLUE),
                    (28.7, 'tractor_a', BLACKP), (32.3, 'tractor_a', BLUE2), (35.9, 'tractor_b', WHITE), (39.6, 'tractor_a', BLUE)):
        put(m, *ab(a, -6.25 if a < 10 else -5.0), HEAD_B + rng.uniform(-1, 1), c)
    # back row, noses south
    for a, m, c in ((18.3, 'tractor_b', WHITE), (21.9, 'tractor_a', BLUE2), (25.5, 'tractor_a', WHITE), (33.0, 'tractor_a', BLUE), (36.7, 'tractor_a', BLUE2)):
        put(m, *ab(a, -11.9), HEAD_B + 180 + rng.uniform(-1, 1), c)
    # north of the entrance: a line facing the road (blue by the gate, two white, red), more deeper in
    for b, m, c in ((5.9, 'tractor_a', BLUE), (9.4, 'tractor_b', WHITE), (12.9, 'tractor_b', WHITE), (16.4, 'tractor_a', RED)):
        put(m, *ab(5.6, b), HEAD_A + 180 + rng.uniform(-2, 2), c)
    for a, b, m, c in ((14.0, 10.6, 'tractor_b', WHITE), (21.0, 10.5, 'tractor_a', RED), (24.6, 10.5, 'tractor_a', RED), (28.2, 10.6, 'tractor_b', RED),
                       (34.6, 11.3, 'tractor_a', BLUE), (38.2, 11.4, 'tractor_a', BLUE)):
        put(m, *ab(a, b), HEAD_B + 180 + rng.uniform(-1.5, 1.5), c)
    # the big red one behind the left board fence
    put('tractor_b', *ab(5.0, 23.0), HEAD_A + 178, RED)
    # semi trailers along the north fence, containers, more trailers by the hall
    for a in (17.0, 20.4, 23.8, 27.2):
        put('trailer', *ab(a, 21.4), HEAD_B + 180, rng.choice(['#cfd2d4', '#e4e5e1', '#b9bfc4', '#8d99a6']))
    for a, b, h in ((12.8, 17.0, HEAD_A), (12.6, 20.2, HEAD_A), (11.8, 26.4, HEAD_A)):
        put('container', *ab(a, b), h, MAROON)
    put('container', *ab(12.8, 17.1), HEAD_A, MAROON, False, 2.26)
    put('van_box', *ab(44.4, 12.6), HEAD_B + 180, WHITE)
    put('van_box', *ab(47.4, 12.4), HEAD_B + 180, WHITE)
    put('forklift', *ab(39.8, 7.0), HEAD_A + 180)
    # the long diagonal row of white vans
    for a, m, c in ((3.3, 'van_crew', WHITE), (6.25, 'van_box', WHITE), (9.2, 'van_panel', WHITE), (12.15, 'van_panel', WHITE), (15.1, 'van_panel', WHITE),
                    (18.05, 'van_panel', WHITE), (21.0, 'van_panel', '#2b3038'), (23.95, 'van_panel', WHITE), (30.3, 'van_panel', WHITE), (33.25, 'van_crew', WHITE)):
        put(m, *ab(a, -25.4), HEAD_B + rng.uniform(-1.2, 1.2), c)
    # staff cars
    for a, m, c in ((36.6, 'car_hatch', '#2a2e35'), (39.3, 'car_estate', '#33363c'), (42.0, 'car_sedan', '#8a1f22'), (44.7, 'car_suv', '#1f2227')):
        put(m, *ab(a, -26.0), HEAD_B, c)
    for b, m, c in ((-22.6, 'car_hatch', WHITE), (-25.2, 'car_estate', WHITE), (-27.8, 'car_sedan', '#7d1b1e')):
        put(m, *ab(52.2, b), HEAD_A + 180, c)
    # beyond the office: the back lot
    for i, (a, b) in enumerate(((62, 9), (65.5, 9.3), (69, 9.6))):
        put(rng.choice(['car_estate', 'car_hatch']), *ab(a, b), HEAD_B, rng.choice([SILVER, WHITE, '#3a3f48']))
    put('tractor_b', *ab(63, 18), HEAD_B + 180, RED)
    put('trailer', *ab(68, 19), HEAD_B + 180, '#c9552c')


def south_lot(M):
    """gravel lot next door: excavator, army truck, panel fence, sand"""
    put('excavator', *ab(3.4, -38.8), 330.0)
    put('army', *ab(3.0, -51.5), 20.0)
    panel_fence(M, ab(13.0, -31.4), ab(11.0, -56.0))
    panel_fence(M, ab(11.0, -56.0), ab(-1.0, -69.0))
    for a, b, r, h, col in ((9.0, -39, 2.2, 1.2, '#b39a6c'), (8.0, -45, 2.8, 1.6, '#a88f63'), (8.6, -34.5, 1.4, 0.8, '#8c8a84')):
        x, n = ab(a, b)
        g = gh(x, n)
        ring = [(x + r * math.cos(t) * (1 + 0.15 * math.sin(3 * t)), n + r * math.sin(t), g - 0.05) for t in (2 * math.pi * i / 14 for i in range(14))]
        mid = [(x + (p[0] - x) * 0.5, n + (p[1] - n) * 0.5, g + h * 0.72) for p in ring]
        for i in range(14):
            j = (i + 1) % 14
            M.quad(ring[i], ring[j], mid[j], mid[i], 'paint', col)
            M.tri((mid[i], mid[j], (x + 0.2, n, g + h)), 'paint', col)
        c_cyl(x, n, r * 0.85, g - 0.5, g + h)


def kraztrans(M):
    front(M)
    billboard(M)
    office(M)
    hall(M)
    # the rest of the perimeter
    brick_wall(M, ab(0, -29.7), ab(2.6, -29.9))
    panel_fence(M, ab(2.6, -29.9), ab(56, -31.2))
    panel_fence(M, ab(56, -31.2), ab(74, -30.0))
    panel_fence(M, ab(74, -30.0), ab(74, 26.0))
    panel_fence(M, ab(74, 26.0), ab(56, 27.0))
    panel_fence(M, ab(56, 30.2), ab(0.0, 31.2))
    panel_fence(M, ab(56, 27.0), ab(56, 30.2))
    # road lamps on the shoulder, yard lamp, power pole and its line
    for x, n in ((895.0, 1167.4), (907.4, 1202.5), (880.0, 1127.5)):
        road_lamp(M, x, n, 290.0, 10.5)
    road_lamp(M, *ab(1.4, -13.2), 290.0, 8.6, collide=True)
    road_lamp(M, *ab(49.0, 15.6), 200.0, 7.5)
    px, pn = ab(31.6, 15.6)
    pole(M, px, pn, 11.5, math.atan2(E_B[1], E_B[0]))
    q = ab(-5.5, 24.0)
    pole(M, q[0], q[1], 11.0, math.atan2(E_B[1], E_B[0]))
    wires(M, (q[0], q[1], gh(*q) + 10.8), (px, pn, gh(px, pn) + 11.3))
    w = ab(-19.0, -28.0)
    wires(M, (w[0], w[1], gh(*w) + 10.5), (q[0], q[1], gh(*q) + 10.8), 0.8)
    # lines of the free parking space
    for a in (25.55, 28.75):
        pts = [(a, -28.2), (a + 0.1, -28.2), (a + 0.1, -22.6), (a, -22.6)]
        M.quad(*[(*ab(p, q_), hab(p, q_) + 0.045) for p, q_ in pts][::-1], 'roadpaint', '#e8e8e2')
    x, n = ab(27.2, -25.2)
    W = MK.Wall(ab(26.0, -28.9), ab(28.4, -28.9), hab(27, -28.9))
    W.box(M, 0.6, 1.8, 0.7, 1.55, -0.02, 0.02, 'paint', '#1f4fa0')
    W.text(M, 'P', 0.85, 1.55, 0.8, 1.45, 0.03, 0, '#ffffff')
    for u in (0.75, 1.65):
        W.box(M, u - 0.03, u + 0.03, -0.2, 0.7, -0.03, 0.03, 'metal', '#8c9095')
    # pallets and tyres by the hall
    for a, b in ((31.6, 24.0), (31.6, 26.6), (33.0, 25.0)):
        x, n = ab(a, b)
        g = gh(x, n)
        for k in range(rng.randint(3, 6)):
            M.cyl((x, n, g + k * 0.3), (x, n, g + k * 0.3 + 0.28), 0.52, 'rubber', '#1c1d20', 12)
        c_cyl(x, n, 0.55, g - 0.5, g + 1.5)
    yard_vehicles()
    south_lot(M)


# =========================================================================== ORLEN
OR_B = [(859.0, 1063.0), (850.3, 1048.5), (863.5, 1041.0), (872.0, 1055.5)]
RED_O, WHITE_W = '#c3141c', '#e9e9e4'


def orlen_building(M):
    ring = OR_B
    floor = max(gh(*p) for p in ring) + 0.02
    eave = 5.95
    holes = {
        0: [(0.25, 3.15, 0.1, 5.7), (4.95, 5.75, 3.1, 5.3), (7.1, 8.55, 4.2, 5.25), (11.55, 12.35, 4.1, 5.2), (13.0, 13.85, 4.05, 5.2), (4.95, 5.7, 0.06, 2.35),
            (7.05, 8.45, 0.03, 2.15)],
        1: [(1.2, 3.0, 1.0, 2.4), (6.0, 7.8, 1.0, 2.4), (10.0, 11.0, 0.03, 2.2), (2.0, 3.4, 3.9, 5.2), (8.0, 9.4, 3.9, 5.2)],
        2: [(1.5, 3.9, 0.03, 2.5), (5.5, 7.5, 1.0, 2.3), (10.5, 12.5, 1.0, 2.3), (2.5, 3.8, 3.9, 5.2), (9.5, 10.8, 3.9, 5.2), (13.0, 14.3, 3.9, 5.2)],
        3: [(12.1, 14.75, 0.1, 5.7), (8.9, 11.5, 1.25, 2.2)] + [(9.6 + i * 0.95, 10.15 + i * 0.95, 3.9, 4.95) for i in range(4)],
    }
    fr = walls_of(M, ring, floor, eave, WHITE_W, holes=holes, plinth='#3a3d42')
    for k, W in enumerate(fr):
        for u0, u1, z0, z1 in holes[k]:
            tower = z1 > 5.6
            if tower:
                W.rect(M, u0, u1, z0, z1, -0.07, 'metal', '#141d26')
                for i in range(4):
                    u = u0 + i * (u1 - u0) / 3
                    W.box(M, u - 0.04, u + 0.04, z0, z1, -0.08, 0.02, 'paint', '#0d0e10')
                for z in (z0, 2.35, 3.0, 4.05, z1 - 0.08):
                    W.box(M, u0, u1, z, z + 0.09, -0.08, 0.025, 'paint', '#0d0e10')
                W.rect(M, u0, u1, 2.4, 3.05, -0.03, 'paint', '#101114')
                W.rect(M, u0, u1, 0.1, 2.35, -0.035, 'paint', '#101114')
                for i in range(13):
                    W.box(M, u0, u1, 0.22 + i * 0.16, 0.27 + i * 0.16, -0.035, 0.0, 'paint', '#22242a')
                # black cladding framing the glass
                for a0, a1 in ((max(0.0, u0 - 0.3), u0), (u1, min(W.L, u1 + 0.3))):
                    W.box(M, a0, a1, -0.1, eave, -0.01, 0.035, 'paint', '#101114')
            elif z0 < 0.1:
                W.rect(M, u0, u1, z0, z1, -0.12, 'veh_glass', '#202c34')
                for a, b in ((u0, u0 + 0.08), (u1 - 0.08, u1), ((u0 + u1) / 2 - 0.035, (u0 + u1) / 2 + 0.035)):
                    W.box(M, a, b, z0, z1, -0.14, -0.08, 'metal', '#2b2e33')
                W.box(M, u0, u1, z1 - 0.08, z1, -0.14, -0.08, 'metal', '#2b2e33')
                W.box(M, u0, u1, z0, z0 + 0.1, -0.14, -0.08, 'metal', '#2b2e33')
            else:
                MK.window(M, W, u0, u1, z0, z1, d=-0.13, frame='#2b2e33', panes=2 if u1 - u0 > 1.0 else 1, light=False)
        # parapet band, slightly proud, with red roof-edge accents at the corners
        W.box(M, -0.12, W.L + 0.12, eave, eave + 0.72, -0.2, 0.14, 'paint', '#dfe0dc')
        W.box(M, -0.14, W.L + 0.14, eave + 0.72, eave + 0.80, -0.22, 0.17, 'metal', '#8c9095')
        for u0, u1, s in ((-0.16, 1.9, 1), (W.L - 1.3, W.L + 0.16, -1)):
            pts = [(u0, eave + 0.18), (u1 - (0.45 if s > 0 else 0), eave + 0.18), (u1, eave + 0.66), (u0, eave + 0.66)] if s > 0 else [(u0 + 0.45, eave + 0.18), (u1, eave + 0.18), (u1, eave + 0.66), (u0, eave + 0.66)]
            W.extrude(M, Polygon(pts), 0.14, 0.26, 'paint', RED_O)
    M.poly3([(x, y, floor + eave + 0.45) for x, y in ccw(list(ring))], 'paint', '#4a4d52')
    W = fr[0]
    # dark slab on the right third of the road face
    W.box(M, 15.1, W.L - 0.02, 0.0, 5.7, 0.0, 0.05, 'paint', '#5c6066')
    W.rect(M, 15.3, W.L - 0.25, 2.9, 4.6, 0.055, 'veh_glass', '#1b2a36')
    # poster: our own food artwork
    W.box(M, 9.35, 14.35, 0.28, 2.4, 0, 0.07, 'metal', '#7a2a22')
    W.rect(M, 9.45, 14.25, 0.38, 2.3, 0.075, 'paint', '#bfe0f0')
    W.text(M, 'GORĄCE\nPRZEKĄSKI', 9.6, 11.6, 1.45, 2.2, 0.085, 0, '#14315c')
    W.text(M, 'kawa i hot dog na drogę', 9.6, 11.8, 1.12, 1.36, 0.085, 0, '#2b4a78')
    for cu, cz, s in ((12.4, 1.1, 1.0), (13.3, 1.55, 0.8)):                       # hot dogs
        W.face(M, MK.rounded(cu - 0.6 * s, cu + 0.6 * s, cz - 0.16 * s, cz + 0.14 * s, 0.13 * s), 0.09, 'paint', '#d39a52')
        W.face(M, MK.rounded(cu - 0.68 * s, cu + 0.68 * s, cz + 0.02 * s, cz + 0.2 * s, 0.085 * s), 0.095, 'paint', '#a83c24')
        for i in range(5):
            W.face(M, MK.ellipse(cu - 0.44 * s + i * 0.22 * s, cz + (0.14 if i % 2 else 0.09) * s, 0.07 * s, 0.03 * s), 0.1, 'paint', '#e9c22c')
    W.face(M, Polygon([(13.45, 0.5), (13.95, 0.5), (14.05, 1.12), (13.35, 1.12)]), 0.09, 'paint', '#7a3b22')    # cup
    W.face(M, MK.rect(13.33, 14.07, 1.12, 1.2), 0.095, 'paint', '#f1ede2')
    W.face(M, MK.ellipse(10.3, 0.7, 0.34, 0.24), 0.09, 'paint', '#e04a2c')
    W.text(M, '8,99', 10.0, 10.6, 0.57, 0.85, 0.1, 0, '#ffffff')
    for u in (10.4, 11.9, 13.3):
        W.box(M, u - 0.08, u + 0.08, 2.55, 2.68, 0.0, 0.22, 'metal', '#2b2e33')
    W.box(M, 3.75, 4.25, 2.55, 2.82, 0, 0.03, 'paint', '#20242a')
    W.text(M, '37', 3.82, 4.18, 2.58, 2.8, 0.035, 0, '#f0f0ea')
    for i in range(3):                                                             # waste bins by the door
        W.box(M, 5.95 + i * 0.36, 6.27 + i * 0.36, 0.02, 1.02, 0.12, 0.55, 'metal', '#8c9095')
        W.box(M, 6.0 + i * 0.36, 6.22 + i * 0.36, 0.72, 0.9, 0.55, 0.565, 'paint', ('#2e7d46', '#e1b12c', '#2b5f8c')[i])
    W.box(M, 6.75, 8.75, 2.18, 2.75, 0, 0.05, 'paint', '#1d2420')
    W.text(M, 'SKLEP  24h', 6.85, 8.65, 2.28, 2.65, 0.06, 0, '#e8ece4')
    for i in range(7):                                                             # antennae / lightning rods
        x, n = along(ring[0], ring[1], 0.08 + i * 0.14)
        M.cyl((x + 0.5, n - 0.3, floor + 6.7), (x + 0.5, n - 0.3, floor + 6.7 + rng.uniform(0.5, 1.6)), 0.012, 'metal', '#6d7075', 4)
    for x, n in ((861, 1052), (866, 1047)):
        M.obox(x, n, floor + 6.4, floor + 7.0, 1.3, 1.0, 1.05, 'metal', '#a9adb1')
    c_poly(ring, floor - 0.8, floor + 7)


# canopy: the long axis runs from its south-west end to its north-east end
CAN0, CAN1 = (847.5, 1026.0), (854.6, 1039.0)
CAN_W = 11.0


def canopy(M):
    L = math.dist(CAN0, CAN1)
    u = ((CAN1[0] - CAN0[0]) / L, (CAN1[1] - CAN0[1]) / L)
    v = (-u[1], u[0])
    at = lambda s, t: (CAN0[0] + u[0] * s + v[0] * t, CAN0[1] + u[1] * s + v[1] * t)
    floor = max(gh(*at(s, t)) for s in (0, L) for t in (-CAN_W / 2, CAN_W / 2))
    z0, z1 = floor + 4.35, floor + 5.15
    ring = [at(-0.6, -CAN_W / 2), at(L + 0.6, -CAN_W / 2), at(L + 0.6, CAN_W / 2), at(-0.6, CAN_W / 2)]
    M.poly3([(x, y, z0 + 0.02) for x, y in ring[::-1]], 'paint', '#e6e7e3')
    M.poly3([(x, y, z1) for x, y in ring], 'paint', '#b4b7b9')
    for k in range(4):
        W = MK.Wall(ring[k], ring[(k + 1) % 4], floor)
        W.box(M, -0.02, W.L + 0.02, 4.35, 5.15, -0.18, 0.02, 'paint', '#eeeee9')
        W.box(M, 0.9 if k % 2 else 1.7, W.L - (0.9 if k % 2 else 0.25), 4.55, 4.98, 0.02, 0.05, 'paint', RED_O)
        if W.L > 8:
            W.text(M, 'ORLEN', W.L - 3.3, W.L - 1.0, 4.6, 4.94, 0.06, 0.02, '#ffffff')
    for s in (2.2, 5.2, 8.6, L - 2.2):
        for t in (-2.8, 2.8):
            x, n = at(s, t)
            M.obox(x, n, z0 - 0.06, z0 + 0.015, 0.7, 0.7, math.atan2(u[1], u[0]), 'emissive', '#8c8a80')
    # island with columns and two pumps
    ang = math.atan2(u[1], u[0])
    mid = at(L / 2, 0)
    g = gh(*mid)
    qbox(M, at(2.0, 0), at(L - 2.0, 0), 1.25, g - 0.3, g + 0.14, 'concrete', '#b8b5ac')
    c_poly([at(2.0, -0.62), at(L - 2.0, -0.62), at(L - 2.0, 0.62), at(2.0, 0.62)], g - 0.5, g + 1.9)
    for s in (2.6, L - 2.6):
        x, n = at(s, 0)
        M.obox(x, n, g, z0 + 0.05, 0.38, 0.38, ang, 'paint', '#dfe0dc')
        M.obox(x, n, g + 2.9, g + 3.5, 0.46, 0.46, ang, 'paint', RED_O)
    for s, no in ((5.0, '1'), (L - 5.0, '2')):
        x, n = at(s, 0)
        M.obox(x, n, g + 0.14, g + 0.35, 1.1, 0.62, ang, 'metal', '#4a4d52')
        M.obox(x, n, g + 0.35, g + 1.55, 0.95, 0.5, ang, 'paint', '#e8e9e5')
        M.obox(x, n, g + 1.55, g + 1.95, 1.0, 0.55, ang, 'paint', RED_O)
        for side in (-1, 1):
            W = MK.Wall(at(s - 0.45 * side, -0.26 * side), at(s + 0.45 * side, -0.26 * side), g)
            W.box(M, 0.12, 0.78, 1.12, 1.45, -0.01, 0.012, 'paint', '#20303a')
            W.text(M, no, 0.3, 0.6, 1.6, 1.9, 0.04, 0, '#ffffff')
            for i, c in enumerate(('#2f8f4a', '#22252a', '#e0b02c', '#c3141c')):
                W.box(M, 0.08 + i * 0.2, 0.2 + i * 0.2, 0.72, 0.98, 0, 0.08, 'paint', c)
                pa, pb = W(0.14 + i * 0.2, 0.72, 0.06), W(0.14 + i * 0.2, 0.36, 0.22)
                M.tube([pa, pb, W(0.22 + i * 0.2, 0.7, 0.04)], 0.018, 'rubber', '#17181a', 4)
    for s in (1.5, L - 1.5):
        x, n = at(s, 0)
        M.cyl((x, n, g), (x, n, g + 0.95), 0.09, 'paint', '#e1b12c', 10)
        c_cyl(x, n, 0.14, g - 0.5, g + 1.0)


def pylon(M):
    """price sign: the station name in plain letters on red, a cafe panel, LED prices"""
    x, n = 837.3, 1051.6
    g = gh(x, n)
    t = vec(120.0)
    a, b = (x - t[0] * 0.7, n - t[1] * 0.7), (x + t[0] * 0.7, n + t[1] * 0.7)
    for p0, p1 in ((b, a), (a, b)):
        W = MK.Wall(p0, p1, g)
        W.box(M, 0.0, 1.4, 4.55, 6.15, -0.02, 0.17, 'paint', RED_O)
        swoosh = Polygon([(0.28, 5.42), (0.62, 5.93), (1.14, 5.98), (0.94, 5.8), (1.12, 5.62), (0.78, 5.72), (0.56, 5.62)])
        W.face(M, swoosh, 0.175, 'paint', '#ffffff')
        W.text(M, 'ORLEN', 0.1, 1.3, 4.66, 5.14, 0.176, 0, '#ffffff')
        W.box(M, 0.06, 1.34, 3.55, 4.52, -0.02, 0.16, 'paint', '#7d1418')
        W.text(M, 'stop\nkawa', 0.3, 1.1, 3.62, 4.45, 0.165, 0, '#f4ece0')
        W.box(M, 0.06, 1.34, 1.35, 3.52, -0.02, 0.15, 'paint', '#17181c')
        for i, (lab, price) in enumerate((('95', '6.13'), ('ON', '6.15'), ('LPG', '2.79'))):
            z = 3.15 - i * 0.34
            W.text(M, lab, 0.12, 0.45, z, z + 0.25, 0.155, 0, '#cfd3d8')
            W.text(M, price, 0.55, 1.25, z, z + 0.29, 0.156, 0, '#ff3a28', 'emissive')
        W.box(M, 0.1, 1.3, 2.08, 2.36, 0.15, 0.155, 'paint', '#1d3f9a')
        W.text(M, 'premium', 0.2, 1.2, 2.11, 2.33, 0.16, 0, '#ffffff')
        for i, (lab, price) in enumerate((('98', '6.80'), ('ON+', '6.35'))):
            z = 1.74 - i * 0.33
            W.text(M, lab, 0.12, 0.45, z, z + 0.25, 0.155, 0, '#cfd3d8')
            W.text(M, price, 0.55, 1.25, z, z + 0.28, 0.156, 0, '#ff3a28', 'emissive')
        W.box(M, 0.06, 1.34, 0.2, 1.32, -0.02, 0.12, 'paint', '#7fb04a')
        W.face(M, MK.rounded(0.32, 1.1, 0.34, 0.8, 0.1), 0.125, 'paint', '#d8432e')
        W.text(M, 'MYJNIA', 0.18, 1.22, 0.92, 1.22, 0.13, 0, '#ffffff')
    c_seg(a, b, 0.16, g - 0.5, g + 3)


def car_wash(M):
    ring = ccw([(868.6, 1013.6), (873.4, 1011.0), (881.4, 1024.4), (876.8, 1027.0)])
    floor = max(gh(*p) for p in ring) + 0.02
    fr = [MK.Wall(ring[k], ring[(k + 1) % 4], floor) for k in range(4)]
    for W in fr:
        end = W.L < 8
        holes = [(0.8, W.L - 0.8, -0.3, 3.0)] if end else []
        MK.wall_with_holes(M, W, sbox(0, -0.3, W.L, 3.6), holes, 'roof_metal', '#c3c8cc', reveal=0.2 if end else 0)
        W.box(M, -0.05, W.L + 0.05, 3.15, 3.5, -0.02, 0.05, 'paint', RED_O)
        W.box(M, -0.08, W.L + 0.08, 3.6, 3.72, -0.1, 0.1, 'metal', '#8c9095')
        if end:
            W.rect(M, 0.8, W.L - 0.8, 0, 3.0, -0.2, 'metal', '#3c4148')
            for i in range(1, 8):
                W.box(M, 0.8, W.L - 0.8, i * 0.37, i * 0.37 + 0.03, -0.2, -0.17, 'metal', '#2b2f35')
            W.text(M, 'MYJNIA', 0.9, W.L - 0.9, 3.05, 3.55, 0.07, 0, '#ffffff')
    M.poly3([(x, y, floor + 3.66) for x, y in ring], 'paint', '#eceeec')
    c_poly(ring, floor - 0.8, floor + 3.7)
    # air and vacuum unit
    x, n = 879.6, 1030.2
    g = gh(x, n)
    M.obox(x, n, g, g + 1.5, 0.7, 0.5, 1.05, 'paint', '#2b5f8c')
    M.obox(x, n, g + 1.5, g + 1.72, 0.8, 0.6, 1.05, 'paint', '#e8e9e5')
    M.obox(x + 0.6, n + 1.0, g, g + 1.2, 0.5, 0.4, 1.05, 'paint', RED_O)
    M.tube([(x, n - 0.3, g + 1.2), (x + 0.3, n - 0.7, g + 0.2), (x + 0.7, n - 0.4, g + 0.9)], 0.03, 'rubber', '#17181a', 5)
    c_box(x + 0.2, n + 0.4, 1.3, 1.8, 1.05, g - 0.5, g + 1.7)


def parking_row(M, p0, p1, count, heading, cars, lines=True):
    L = math.dist(p0, p1)
    u = ((p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L)
    f = vec(heading)
    step = L / count
    for i in range(count + 1):
        if not lines:
            break
        cx, cn = p0[0] + u[0] * i * step, p0[1] + u[1] * i * step
        q = [(cx - f[0] * 2.4 - u[0] * 0.05, cn - f[1] * 2.4 - u[1] * 0.05), (cx - f[0] * 2.4 + u[0] * 0.05, cn - f[1] * 2.4 + u[1] * 0.05),
             (cx + f[0] * 2.4 + u[0] * 0.05, cn + f[1] * 2.4 + u[1] * 0.05), (cx + f[0] * 2.4 - u[0] * 0.05, cn + f[1] * 2.4 - u[1] * 0.05)]
        M.quad(*[(x, y, gh(x, y) + 0.045) for x, y in ccw(q)], 'roadpaint', '#e8e8e2')
    for i in cars:
        cx, cn = p0[0] + u[0] * (i + 0.5) * step, p0[1] + u[1] * (i + 0.5) * step
        put(rng.choice(['car_hatch', 'car_estate', 'car_sedan', 'car_suv']), cx, cn, heading + rng.choice([0, 180]) + rng.uniform(-2, 2),
            rng.choice([WHITE, SILVER, '#2a2e35', '#1f3a66', '#8a1f22', '#6d7278', '#1f2227']))


def orlen(M):
    orlen_building(M)
    canopy(M)
    pylon(M)
    car_wash(M)
    parking_row(M, (876.0, 1079.0), (895.5, 1067.6), 8, 30.0, [0, 1, 2, 3, 5, 6, 7])
    parking_row(M, (877.0, 1093.2), (899.5, 1080.0), 9, 30.0, [0, 1, 3, 4, 5, 8])
    parking_row(M, (890.3, 1022.0), (880.5, 1004.5), 8, 118.0, [0, 1, 3, 4, 6])
    put('car_suv', 866.2, 1064.3, 120.0, WHITE)
    put('van_panel', 869.5, 1067.4, 120.0, RED)
    put('car_estate', 849.9, 1055.3, 31.0, '#3a3f48')
    put('car_hatch', 869.0, 1047.5, 121.0, SILVER)
    put('van_panel', 887.0, 1072.6, 30.0, WHITE)                   # fifth bay of the first parking row
    # panel fence on the east side with vans behind it
    panel_fence(M, (899.0, 1031.0), (916.0, 1062.0))
    for i in range(3):
        put('van_panel' if i else 'van_box', 904.2 + i * 3.1, 1033.5 + i * 5.6, 300.0, WHITE)
    for x, n, h in ((853.2, 1070.9, 200.0), (884.0, 1043.0, 270.0), (897.0, 1062.0, 250.0)):
        road_lamp(M, x, n, h, 8.0)
    road_lamp(M, 837.9, 1057.0, 300.0, 10.5)
    road_lamp(M, 865.0, 1099.0, 300.0, 10.5)
    road_lamp(M, 820.0, 1022.0, 300.0, 10.5)
    # entrance direction signs and the bin by the parking bay
    for x, n, txt in ((852.6, 1060.4, None), (841.0, 1040.5, 'WJAZD')):
        g = gh(x, n)
        if txt:
            M.cyl((x, n, g - 0.2), (x, n, g + 1.0), 0.04, 'metal', '#8c9095', 6)
            W = MK.Wall((x - 0.45, n + 0.25), (x + 0.45, n - 0.25), g)
            W.box(M, 0, W.L, 0.85, 1.35, -0.03, 0.03, 'paint', RED_O)
            W.text(M, txt, 0.08, W.L - 0.08, 0.95, 1.25, 0.035, 0, '#ffffff')
        else:
            M.cyl((x, n, g), (x, n, g + 0.95), 0.22, 'metal', '#8c9095', 10)
            M.cyl((x, n, g + 0.95), (x, n, g + 1.05), 0.25, 'metal', '#3a3d42', 10)
        c_cyl(x, n, 0.25, g - 0.5, g + 1)
    # planters / propane cage by the building
    for i in range(5):
        x, n = 871.0 + i * 0.35, 1053.2 - i * 0.6
        M.cyl((x, n, gh(x, n)), (x, n, gh(x, n) + 0.75), 0.16, 'metal', '#c9ccd0', 10)


# =========================================================================== ROUNDABOUT AND SOUTH
def disc_sign(M, x, n, face, give_way=True):
    """C-12 (blue roundabout disc) with a give-way triangle above it; face = bearing the signs look at"""
    g = gh(x, n)
    M.cyl((x, n, g - 0.3), (x, n, g + 2.9), 0.038, 'metal', '#9a9da0', 8)
    f, t = vec(face), vec(face - 90)
    W = MK.Wall((x - t[0] * 0.5 + f[0] * 0.05, n - t[1] * 0.5 + f[1] * 0.05), (x + t[0] * 0.5 + f[0] * 0.05, n + t[1] * 0.5 + f[1] * 0.05), g)
    W.face(M, MK.ellipse(0.5, 1.95, 0.40, 0.40), 0.0, 'paint', '#f0f0ea')
    W.face(M, MK.ellipse(0.5, 1.95, 0.375, 0.375), 0.004, 'paint', '#1555a8')
    W.face(M, MK.ellipse(0.5, 1.95, 0.40, 0.40), -0.006, 'metal', '#8c9095', flip=True)
    for k in range(3):
        a0 = math.radians(90 + k * 120)
        pts = [(0.5 + r * math.cos(a0 + d), 1.95 + r * math.sin(a0 + d)) for r, d in [(0.24, i * 0.22) for i in range(6)] + [(0.16, i * 0.22) for i in range(5, -1, -1)]]
        W.face(M, Polygon(pts), 0.008, 'paint', '#ffffff')
        am = a0 + 1.1
        head = [(0.5 + 0.29 * math.cos(am), 1.95 + 0.29 * math.sin(am)), (0.5 + 0.20 * math.cos(am + 0.55), 1.95 + 0.20 * math.sin(am + 0.55)), (0.5 + 0.11 * math.cos(am), 1.95 + 0.11 * math.sin(am))]
        W.face(M, Polygon(head), 0.009, 'paint', '#ffffff')
    if give_way:
        tri = Polygon([(0.0, 3.25), (1.0, 3.25), (0.5, 2.42)])
        W.face(M, tri, 0.0, 'paint', '#c3141c')
        W.face(M, tri.buffer(-0.085, join_style=2), 0.005, 'paint', '#f2c21a')
        W.face(M, tri, -0.006, 'metal', '#8c9095', flip=True)
    c_cyl(x, n, 0.07, g - 0.5, g + 2.5)


def bollard(M, x, n):
    g = gh(x, n)
    M.cyl((x, n, g), (x, n, g + 0.85), 0.16, 'paint', '#f0b81c', 10, 0.13)
    M.cyl((x, n, g + 0.62), (x, n, g + 0.74), 0.148, 'paint', '#e8e8e0', 10)
    M.cyl((x, n, g + 0.85), (x, n, g + 0.93), 0.13, 'paint', '#f0b81c', 10, 0.05)
    c_cyl(x, n, 0.18, g - 0.5, g + 0.9)


def green_board(M, x, n, face, lines, w=4.6, z0=2.2, h=2.4):
    g = gh(x, n)
    f, t = vec(face), vec(face - 90)
    W = MK.Wall((x - t[0] * w / 2 + f[0] * 0.1, n - t[1] * w / 2 + f[1] * 0.1), (x + t[0] * w / 2 + f[0] * 0.1, n + t[1] * w / 2 + f[1] * 0.1), g)
    W.box(M, 0, w, z0, z0 + h, -0.07, 0.0, 'metal', '#8c9095')
    W.rect(M, 0.03, w - 0.03, z0 + 0.03, z0 + h - 0.03, 0.004, 'paint', '#f2f2ec')
    W.rect(M, 0.09, w - 0.09, z0 + 0.09, z0 + h - 0.09, 0.008, 'paint', '#106b45')
    step = (h - 0.3) / len(lines)
    for i, s in enumerate(lines):
        W.text(M, s, 0.3, w - 0.3, z0 + h - 0.15 - (i + 1) * step + 0.06, z0 + h - 0.15 - i * step - 0.06, 0.014, 0, '#ffffff')
    for u in (0.5, w / 2, w - 0.5):
        p = W(u, 0, -0.16)
        M.cyl((p[0], p[1], gh(p[0], p[1]) - 0.3), (p[0], p[1], g + z0 + h - 0.1), 0.07, 'metal', '#8c9095', 8)
        c_cyl(p[0], p[1], 0.1, g - 1, g + 2)
    for z in (z0 + 0.35, z0 + h - 0.35):
        W.box(M, 0.1, w - 0.1, z, z + 0.08, -0.12, -0.07, 'metal', '#6d7075')


def arrow_sign(M, x, n, face, number, town, w=4.2, z0=3.0):
    g = gh(x, n)
    f, t = vec(face), vec(face - 90)
    W = MK.Wall((x - t[0] * w / 2 + f[0] * 0.08, n - t[1] * w / 2 + f[1] * 0.08), (x + t[0] * w / 2 + f[0] * 0.08, n + t[1] * w / 2 + f[1] * 0.08), g)
    shape = Polygon([(0, z0), (w - 0.6, z0), (w, z0 + 0.5), (w - 0.6, z0 + 1.0), (0, z0 + 1.0)])
    W.extrude(M, shape, -0.05, 0.0, 'paint', '#f2f2ec', back=True)
    W.face(M, shape.buffer(-0.06, join_style=2), 0.004, 'paint', '#106b45')
    W.rect(M, 0.2, 1.35, z0 + 0.2, z0 + 0.8, 0.008, 'paint', '#e87a1c')
    W.text(M, number, 0.3, 1.25, z0 + 0.26, z0 + 0.74, 0.012, 0, '#ffffff')
    W.text(M, town, 1.5, w - 0.55, z0 + 0.18, z0 + 0.82, 0.012, 0, '#ffffff')
    for u in (0.8, w - 1.2):
        p = W(u, 0, -0.12)
        M.cyl((p[0], p[1], gh(p[0], p[1]) - 0.3), (p[0], p[1], g + z0 + 0.9), 0.06, 'metal', '#8c9095', 8)
        c_cyl(p[0], p[1], 0.09, g - 1, g + 2)


def mesh_fence(M, p0, p1, h=1.6):
    L = math.dist(p0, p1)
    n = max(1, round(L / 2.5))
    for i in range(n + 1):
        x, y = along(p0, p1, i / n)
        g = gh(x, y)
        M.obox(x, y, g - 0.3, g + h + 0.08, 0.07, 0.07, 0, 'metal', '#33373c')
    for i in range(n):
        a, b = along(p0, p1, i / n), along(p0, p1, (i + 1) / n)
        ga, gb = gh(*a), gh(*b)
        for z in (0.12, 0.62, 1.12, h - 0.02):
            M.cyl((a[0], a[1], ga + z), (b[0], b[1], gb + z), 0.012, 'metal', '#3f4449', 3, caps=False)
        for k in range(1, 14):
            x, y = along(a, b, k / 14)
            g = ga + (gb - ga) * k / 14
            M.cyl((x, y, g + 0.08), (x, y, g + h), 0.006, 'metal', '#3f4449', 3, caps=False)
    c_seg(p0, p1, 0.1, min(gh(*p0), gh(*p1)) - 0.6, max(gh(*p0), gh(*p1)) + h)


LOT_EDGE = [(713.0, 884.0), (727.2, 916.0), (731.6, 925.6), (728.4, 932.6), (724.6, 943.2), (715.4, 952.2), (700.2, 957.2), (690.0, 955.4), (660.2, 963.2), (647.8, 953.4)]


def lot_banner(M, p0, p1, t, bg, lines):
    """invented advertising banner on the road side of the fence (p0 is left as seen from the road)"""
    g = (gh(*p0) + gh(*p1)) / 2
    W = MK.Wall(p0, p1, g)
    w = W.L
    W.box(M, 0, w, 0.45, 1.6, 0.04, 0.06, 'paint', bg)
    for i, (s, c, z0, z1) in enumerate(lines):
        W.text(M, s, 0.15, w - 0.15, z0, z1, 0.065, 0, c)


def used_cars(M):
    for a, b in zip(LOT_EDGE, LOT_EDGE[1:]):
        mesh_fence(M, a, b)
    mesh_fence(M, (647.8, 953.4), (643.0, 941.0))
    ads = [('#b0261c', [('HOTEL NAD ZALEWEM', '#ffffff', 1.02, 1.5), ('pokoje  •  wesela  •  Chańcza', '#f4e6b0', 0.58, 0.92)]),
           ('#eef0ec', [('OKNA • DRZWI • ROLETY', '#1c3f7a', 1.02, 1.5), ('montaż i serwis', '#2a2c30', 0.6, 0.92)]),
           ('#e9c11e', [('SKUP I SPRZEDAŻ AUT', '#17181c', 1.0, 1.48), ('osobowe i dostawcze', '#17181c', 0.6, 0.9)]),
           ('#1f4a34', [('PELLET • WĘGIEL', '#ffffff', 1.02, 1.5), ('transport na miejsce', '#d9e8c8', 0.6, 0.92)])]
    spots = [((727.2, 916.0), (728.9, 919.8), 0), ((730.0, 922.1), (731.4, 925.2), 1), ((724.9, 942.3), (721.6, 945.9), 2), ((720.4, 947.2), (717.0, 950.6), 3),
             ((720.5, 901.0), (722.1, 904.6), 1), ((710.0, 954.0), (705.4, 955.5), 0)]
    for a, b, k in spots:
        lot_banner(M, a, b, k, *ads[k])

    def col():
        return rng.choice([WHITE, WHITE, SILVER, SILVER, '#2a2e35', '#1f2227', '#1f3a66', '#8a1f22', '#6d7278', '#3f6db0'])

    def row(p0, p1, count, heading, van=False, skip=()):
        for i in range(count):
            if i in skip:
                continue
            x, n = along(p0, p1, i / max(1, count - 1))
            m = 'van_panel' if van else rng.choice(['car_hatch', 'car_estate', 'car_sedan', 'car_suv'])
            put(m, x, n, heading + rng.uniform(-3, 3), col() if not van else WHITE)

    row((661.0, 961.0), (699.0, 941.5), 17, 28.0, skip=(9,))
    row((658.0, 953.0), (686.5, 937.5), 12, 208.0, skip=(5,))
    row((652.5, 949.6), (679.5, 933.6), 11, 28.0)
    row((647.0, 941.5), (658.0, 934.0), 5, 30.0, True)
    row((663.5, 927.5), (682.0, 915.5), 9, 28.0)
    row((705.0, 950.6), (726.0, 941.8), 9, 20.0)
    row((691.6, 937.0), (692.2, 912.0), 10, 95.0)
    row((697.8, 937.0), (695.8, 903.0), 14, 280.0, skip=(4, 11))
    row((702.8, 940.0), (706.0, 906.5), 12, 95.0, skip=(7,))
    row((712.8, 937.0), (710.0, 921.0), 7, 280.0)
    row((716.0, 919.0), (712.0, 903.0), 7, 100.0)
    row((726.2, 937.0), (723.0, 906.0), 12, 278.0, skip=(3,))
    row((715.0, 892.0), (692.0, 896.0), 6, 10.0, skip=(2,))
    # silver tank semi-trailer with a red cab
    f = vec(112.0)
    put('tanker', 690.0, 901.0, 112.0, '#cfd4da')
    put('tractor_b', 690.0 + f[0] * 6.3, 901.0 + f[1] * 6.3, 112.0, RED)
    # sales cabin with a brown gable roof
    x, n = 688.0, 944.0
    g = gh(x, n)
    M.obox(x, n, g - 0.1, g + 2.4, 4.2, 3.0, -0.5, 'plaster', '#b98d5c')
    ring = [(x + math.cos(-0.5) * a - math.sin(-0.5) * b, n + math.sin(-0.5) * a + math.cos(-0.5) * b) for a, b in ((-2.4, -1.8), (2.4, -1.8), (2.4, 1.8), (-2.4, 1.8))]
    MK.gable_roof(M, ring, g, 2.4, 3.5, 0.15, 0.1, 'roof_metal', '#6b3b28', '#4a2c1c')
    c_box(x, n, 4.3, 3.1, -0.5, g - 0.5, g + 2.5)


def roundabout(M):
    # lamps: double arms on the splitter islands, single arm on the central island
    for x, n, h in ((730.0, 963.0, 80.0), (748.6, 916.4, 30.0), (779.0, 968.0, 45.0), (788.0, 925.5, 130.0)):
        road_lamp(M, x, n, h, 9.5, arms=2)
    road_lamp(M, 760.0, 957.8, 345.0, 10.0)
    road_lamp(M, 806.0, 999.0, 300.0, 10.0)
    road_lamp(M, 736.6, 883.6, 110.0, 10.0)
    for x, n, face in ((778.4, 966.4, 25.0), (744.0, 955.6, 285.0), (782.6, 929.4, 120.0)):
        disc_sign(M, x, n, face)
    for x, n in ((727.6, 964.0), (746.4, 912.2), (785.6, 979.0), (793.6, 919.8)):
        bollard(M, x, n)
    # boards: big destination boards on the approaches, the Kielce arrow seen across the island
    green_board(M, 778.6, 995.0, 32.0, ['↑  Raków  Stopnica', '764  Kielce  →', '←  764  Staszów'])
    green_board(M, 776.6, 944.0, 122.0, ['764  Kielce', '756  Starachowice', '756  Stopnica'], 5.4, 1.6, 2.3)
    arrow_sign(M, 752.6, 937.4, 40.0, '764', 'Kielce', 4.4, 3.1)
    green_board(M, 727.5, 952.5, 285.0, ['Raków ↑', '756  Łagów  ←'], 3.4, 1.7, 1.5)
    used_cars(M)


# =========================================================================== GLB
Q = 1000.0
CELL = 80.0


def png1x1():
    return MK.png1x1()


class Glb:
    def __init__(s):
        s.bin, s.views, s.accs, s.meshes, s.nodes, s.mats, s.midx = bytearray(), [], [], [], [], [], {}

    def view(s, data, target=34962, stride=None):
        while len(s.bin) % 4:
            s.bin.append(0)
        v = {'buffer': 0, 'byteOffset': len(s.bin), 'byteLength': len(data)}
        if target:
            v['target'] = target
        if stride:
            v['byteStride'] = stride
        s.bin.extend(data)
        s.views.append(v)
        return len(s.views) - 1

    def acc(s, arr, ctype, typ, stride=None, target=34962, norm=False, minmax=None):
        a = {'bufferView': s.view(arr.tobytes(), target, stride), 'componentType': ctype, 'count': len(arr), 'type': typ}
        if norm:
            a['normalized'] = True
        if minmax is not None:
            a['min'], a['max'] = minmax
        s.accs.append(a)
        return len(s.accs) - 1

    def mat(s, name):
        if name not in s.midx:
            m = {'name': name, 'pbrMetallicRoughness': {'baseColorFactor': [1, 1, 1, 1], 'metallicFactor': 0, 'roughnessFactor': 0.8}}
            if name == 'mk_glass':
                m = {'name': name, 'alphaMode': 'BLEND', 'pbrMetallicRoughness': {'baseColorFactor': [0.05, 0.07, 0.085, 0.30], 'baseColorTexture': {'index': 0}, 'metallicFactor': 0.0, 'roughnessFactor': 0.04}}
            elif name == 'veh_paint':
                m = {'name': name, 'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicFactor': 0.12, 'roughnessFactor': 0.34}}
            elif name == 'veh_glass':
                m = {'name': name, 'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicFactor': 0.55, 'roughnessFactor': 0.07}}
            s.midx[name] = len(s.mats)
            s.mats.append(m)
        return s.midx[name]

    def primitive(s, mat, pos, nrm, uv, col, q=Q):
        """pos/nrm in glTF axes, metres; returns (primitive, triangles). Positions are int16 millimetres about mid."""
        mid = (pos.max(0) + pos.min(0)) / 2
        ip = np.round((pos - mid) * q).astype(np.int64)
        assert np.abs(ip).max() < 32767, (mat, np.abs(pos - mid).max())
        rec = np.concatenate([ip, np.round(nrm * 127).astype(np.int64), np.round(np.clip(col, 0, 1) * 255).astype(np.int64)], 1)
        textured = mat not in K.PLAIN and mat not in ('mk_glass', 'veh_paint', 'veh_glass', 'roadpaint')
        if textured:
            uv = uv - np.floor(uv.min(0) / 60) * 60
            rec = np.concatenate([rec, np.round(uv * 500).astype(np.int64)], 1)
        uniq, inv = np.unique(rec, axis=0, return_inverse=True)
        n = len(uniq)
        p4 = np.zeros((n, 4), np.int16)
        p4[:, :3] = uniq[:, 0:3]
        n4 = np.zeros((n, 4), np.int8)
        n4[:, :3] = uniq[:, 3:6]
        c4 = np.full((n, 4), 255, np.uint8)
        c4[:, :3] = uniq[:, 6:9]
        attrs = {'POSITION': s.acc(p4, 5122, 'VEC3', 8, minmax=([int(q) for q in p4[:, :3].min(0)], [int(q) for q in p4[:, :3].max(0)])),
                 'NORMAL': s.acc(n4, 5120, 'VEC3', 4, norm=True), 'COLOR_0': s.acc(c4, 5121, 'VEC4', norm=True)}
        if textured:
            attrs['TEXCOORD_0'] = s.acc((uniq[:, 9:11] / 500).astype(np.float32), 5126, 'VEC2')
        elif mat in ('mk_glass', 'veh_paint', 'veh_glass'):
            attrs['TEXCOORD_0'] = s.acc(np.zeros((n, 2), np.float32), 5126, 'VEC2')
        ia = inv.ravel().astype(np.uint16 if n < 65535 else np.uint32)
        ind = s.acc(ia, 5123 if n < 65535 else 5125, 'SCALAR', target=34963)
        return {'attributes': attrs, 'indices': ind, 'material': s.mat(mat)}, mid, len(ia) // 3

    def static(s, name, M):
        tris = 0
        for mat, (pos, nrm, uv, col) in sorted(M.m.items()):
            pos, nrm = np.array(pos), np.array(nrm)
            pos = np.stack([pos[:, 0], pos[:, 2], -pos[:, 1]], 1)
            nrm = np.stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]], 1)
            uv, col = np.array(uv, float), np.array(col, float)
            cen = pos.reshape(-1, 3, 3).mean(1)
            keys = np.floor(cen[:, [0, 2]] / CELL).astype(int)
            uk, inv = np.unique(keys, axis=0, return_inverse=True)
            for k in range(len(uk)):
                sel = np.repeat(inv.ravel() == k, 3)
                prim, mid, t = s.primitive(mat, pos[sel], nrm[sel], uv[sel], col[sel], Q / 2)
                tris += t
                nm = f'{name}_{mat}_{k}'
                s.meshes.append({'name': nm, 'primitives': [prim]})
                s.nodes.append({'name': nm, 'mesh': len(s.meshes) - 1, 'translation': [float(v) for v in mid], 'scale': [2 / Q] * 3})
        return tris

    def write(s, path, roots):
        s.view(png1x1(), target=None)
        png = len(s.views) - 1
        while len(s.bin) % 4:
            s.bin.append(0)
        ext = ['KHR_mesh_quantization', 'EXT_mesh_gpu_instancing']
        js = {'asset': {'version': '2.0', 'generator': 'rakow north_sites.py'}, 'extensionsUsed': ext, 'extensionsRequired': ext, 'scene': 0,
              'scenes': [{'nodes': roots}], 'nodes': s.nodes, 'meshes': s.meshes, 'materials': s.mats, 'accessors': s.accs, 'bufferViews': s.views,
              'buffers': [{'byteLength': len(s.bin)}], 'images': [{'bufferView': png, 'mimeType': 'image/png'}], 'textures': [{'source': 0}]}
        j = json.dumps(js, separators=(',', ':')).encode()
        j += b' ' * (-len(j) % 4)
        with open(path + '.tmp', 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(s.bin)))
            f.write(struct.pack('<II', len(j), 0x4E4F534A) + j)
            f.write(struct.pack('<II', len(s.bin), 0x004E4942) + bytes(s.bin))
        os.replace(path + '.tmp', path)
        return os.path.getsize(path)


def calib(c):
    """vertex/instance colours from the palette, toned for the game's warm light"""
    return np.clip(np.array(K.calibrate(tuple(c))) * 1.0, 0, 1)


def instances(glb):
    """one mesh per (model, lod, part) shared by all cells; one instancing node per cell"""
    data = np.load(P('data/build/north/vehicles.npz'))
    meshes = {}
    for key in data.files:
        model, lod, part, mat = key.split('|')
        if mat == 'rubber' or (lod == '1' and part == 'fix'):
            mat = 'paint'
        a = data[key]
        pos = np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(float)
        nrm = np.stack([a[:, 3], a[:, 5], -a[:, 4]], 1).astype(float)
        col = a[:, 6:9].astype(float)
        uniq, inv = np.unique(col, axis=0, return_inverse=True)
        col = np.array([calib(c) for c in uniq])[inv.ravel()]
        old = meshes.setdefault((model, int(lod), part), {}).get(mat)
        meshes[(model, int(lod), part)][mat] = (pos, nrm, col) if old is None else tuple(np.concatenate(z) for z in zip(old, (pos, nrm, col)))
    built = {}
    for key, prims in meshes.items():
        prims = [(m, *v) for m, v in sorted(prims.items())]
        allpos = np.concatenate([p[1] for p in prims])
        mid = (allpos.max(0) + allpos.min(0)) / 2
        out, tris = [], 0
        for mat, pos, nrm, col in prims:
            prim, m2, t = glb.primitive(mat, pos, nrm, np.zeros((len(pos), 2)), col)
            # re-centre on the common origin
            a = glb.accs[prim['attributes']['POSITION']]
            v = glb.views[a['bufferView']]
            raw = np.frombuffer(bytes(glb.bin[v['byteOffset']:v['byteOffset'] + v['byteLength']]), np.int16).reshape(-1, 4).copy()
            raw[:, :3] += np.round((m2 - mid) * Q).astype(np.int16)
            glb.bin[v['byteOffset']:v['byteOffset'] + v['byteLength']] = raw.tobytes()
            a['min'], a['max'] = [int(q) for q in raw[:, :3].min(0)], [int(q) for q in raw[:, :3].max(0)]
            out.append(prim)
            tris += t
        glb.meshes.append({'name': '_'.join(map(str, key)), 'primitives': out})
        built[key] = (len(glb.meshes) - 1, mid, tris)
    groups = {}
    for model, *rest in INST:
        groups.setdefault(model, []).append(rest)
    total = {0: 0, 1: 0}
    for model, items in sorted(groups.items()):
        for lod in (0, 1):
            for part in ('body', 'fix'):
                if (model, lod, part) not in built:
                    continue
                mesh, mid, tris = built[(model, lod, part)]
                tr, rot, colors, where = [], [], [], []
                for x, n, h, heading, col, pitch, roll in items:
                    th, sp, cp, sr, cr = math.radians(90 - heading), math.sin(pitch), math.cos(pitch), math.sin(roll), math.cos(roll)
                    # basis in glTF axes: X forward, Z right
                    f = np.array([math.cos(th) * cp, sp, -math.sin(th) * cp])
                    r = np.array([math.sin(th) * cr, -sr, math.cos(th) * cr])
                    r -= f * (r @ f)
                    r /= np.linalg.norm(r)
                    R = np.stack([f, np.cross(r, f), r], 1)
                    qw = math.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
                    qx = math.copysign(math.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2])) / 2, R[2, 1] - R[1, 2])
                    qy = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] + R[1, 1] - R[2, 2])) / 2, R[0, 2] - R[2, 0])
                    qz = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] - R[1, 1] + R[2, 2])) / 2, R[1, 0] - R[0, 1])
                    q = np.array([qx, qy, qz, qw])
                    tr.append(np.array([x, h, -n]) + R @ mid)      # the node scale (mm) sits inside the instance matrix
                    rot.append(q / np.linalg.norm(q))
                    colors.append(calib(K.lin(col)))
                    where.append([round(x, 1), round(-n, 1)])
                attrs = {'TRANSLATION': glb.acc(np.array(tr, np.float32), 5126, 'VEC3', target=None),
                         'ROTATION': glb.acc(np.array(rot, np.float32), 5126, 'VEC4', target=None),
                         'SCALE': glb.acc(np.full((len(items), 3), 1 / Q, np.float32), 5126, 'VEC3', target=None)}
                if part == 'body':
                    attrs['_COLOR_0'] = glb.acc(np.array(colors, np.float32), 5126, 'VEC3', target=None)
                glb.nodes.append({'name': f'veh_{lod}_{model}_{part}', 'mesh': mesh, 'extras': {'lod': lod, 'model': model, 'pos': where},
                                  'extensions': {'EXT_mesh_gpu_instancing': {'attributes': attrs}}})
                total[lod] += tris * len(items)
    return total


# =========================================================================== JSON
def ground_polys():
    R = lambda pts: [[round(x, 2), round(n, 2)] for x, n in pts]
    yard = [ab(0.2, -29.6), ab(56, -31.1), ab(74, -30), ab(74, 26), ab(56, 27), ab(56, 30.1), ab(0.2, 31.0)]
    orlen_p = [(830, 1031), (838, 1050), (847, 1067), (857, 1083), (866, 1094), (879, 1095), (901, 1083), (906, 1062), (899, 1031), (892, 1003), (879, 999), (863, 1012), (845, 1021), (832, 1027)]
    lot = [(647.8, 953.4), (660.2, 963.2), (690, 955.4), (700.2, 957.2), (715.4, 952.2), (724.6, 943.2), (728.4, 932.6), (731.6, 925.6), (727.2, 916), (713, 884), (690, 890), (643, 941)]
    south = [ab(0.2, -30.3), ab(12.8, -31.0), ab(10.8, -55.8), ab(-1, -68.5)]
    return [{'poly': R(yard), 'mat': 'concrete'}, {'poly': R(orlen_p), 'mat': 'paving'}, {'poly': R(lot), 'mat': 'gravel'}, {'poly': R(south), 'mat': 'gravel'},
            {'poly': R([(846.6, 1069.6), (851.5, 1077.6), (856.8, 1074.2), (853.8, 1069.2), (849.4, 1067.8)]), 'mat': 'grass'},
            {'poly': R([(876.5, 1045.2), (884.8, 1034.6), (885.0, 1033.4), (877.0, 1037.6)]), 'mat': 'grass'}]


def main():
    kraztrans(M_KR)
    orlen(M_OR)
    roundabout(M_RB)
    gate = gate_mesh()

    glb = Glb()
    merged = {}
    for M in (M_KR, M_OR, M_RB):
        for mat, v in M.m.items():
            into = merged.setdefault('paint' if mat == 'rubber' else mat, ([], [], [], []))
            for a, b in zip(into, v):
                a.extend(b)
    ALL = MK.Mesh()
    ALL.m = merged
    tris_static = glb.static('site', ALL)
    # the gate: one group node with its pivot in the middle of the opening, so that it can slide
    gx, gz = G[0] + GATE_A * E_A[0], -(G[1] + GATE_A * E_A[1])
    g0 = gh(G[0], G[1])
    first = len(glb.nodes)
    for mat, v in gate.m.items():
        gate.m[mat] = ([np.array(p) + (0, 0, g0) for p in v[0]], v[1], v[2], v[3])
    tris_static += glb.static('krazgate', gate)
    kids = list(range(first, len(glb.nodes)))
    pivot = [float(gx), float(g0), float(gz)]
    for k in kids:
        glb.nodes[k]['translation'] = [a - b for a, b in zip(glb.nodes[k]['translation'], pivot)]
    glb.nodes.append({'name': 'kraz_gate', 'children': kids, 'translation': pivot, 'extras': {}})
    gate_node = len(glb.nodes) - 1
    totals = instances(glb)
    roots = [i for i in range(len(glb.nodes)) if i not in kids]
    # collider / gate data
    half = GATE_W / 2
    hinge = ab(GATE_A, -half)
    tip = ab(GATE_A, half)
    slide = (-E_B[0] * (GATE_W + 0.15), -E_B[1] * (GATE_W + 0.15))
    gate_json = {'id': 'kraztrans', 'x': round(gx, 2), 'z': round(gz, 2), 'axis': round(math.atan2(E_B[0], -E_B[1]), 4), 'width': GATE_W, 'openAngle': 1,
                 'h0': round(g0 - 1, 2), 'h1': round(g0 + 2, 2),
                 'leaves': [{'node': 'kraz_gate', 'hinge': [round(hinge[0], 2), round(-hinge[1], 2)], 'tip': [round(tip[0], 2), round(-tip[1], 2)],
                             'slide': [round(slide[0], 3), round(-slide[1], 3)], 'sign': 1}]}
    glb.nodes[gate_node]['extras'] = {'gate': gate_json}          # read back by game/js/north_sites.js
    size = glb.write(P('game/assets/north_sites.glb'), roots)

    R = lambda pts: [[round(x, 2), round(n, 2)] for x, n in pts]
    gpolys = ground_polys()
    can = [(850, 1041), (843, 1028), (852, 1024), (859, 1037)]
    wash = [(868.6, 1013.6), (873.4, 1011.0), (881.4, 1024.4), (876.8, 1027.0)]
    road_clear = [ab(-12, -60), ab(0.5, -30), ab(0.5, 33), ab(-12, 33)]
    rb_clear = [[766 + 27 * math.cos(t), 945 + 27 * math.sin(t)] for t in (2 * math.pi * i / 16 for i in range(16))]
    data = {'note': 'written by blender/north_sites.py; x,n metres, gate in three.js x,z (z = -n)',
            'footprints': [R(OFFICE), R(ANNEX), R(HALL), R(OR_B), R(wash), R(can)],
            'exclude_buildings': ['260416_2.0018.1054.1_BUD', '260416_2.0018.1054.2_BUD', '260416_2.0018.1054.3_BUD', '260416_2.0018.1060.1_BUD',
                                  'osm428425836', 'osm428425905', 'osm1225529630', 'osm752292477', 'osm752292474'],
            'ground': gpolys,
            'clear_plants': [g['poly'] for g in gpolys[:4]] + [R(road_clear), R(rb_clear)],
            'gate': [[round(v, 2) for v in ab(0, -half)], [round(v, 2) for v in ab(0, half)]],   # for tools/north_build.py (drive, drain)
            'colliders': MK.COL}
    json.dump(data, open(P('data/north_sites.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f'north_sites.glb {size / 1e6:.2f} MB; static {tris_static} tris; vehicles {len(INST)} instances, lod0 {totals[0]} lod1 {totals[1]} tris; '
          f'draw nodes {len(glb.nodes)}; colliders {len(MK.COL)}')

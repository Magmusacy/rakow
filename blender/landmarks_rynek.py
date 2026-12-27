"""Rynek / Plac Wolnosci: fountain, pergola, bollards, benches, lamps, shelters, playground, monuments."""
import json
import math
import bmesh
from mathutils import Vector
import lib
import landmarks_util as U
from landmarks_util import Wall, revolve, cp, cs, cc

FX, FN = 38.3, 192.3
STEEL = '#3f4447'


def P(px, py):
    """pixel of the planning ortho crop (x -40.., n ..290, 7 px/m) -> local plan"""
    return (-40 + px / 7, 290 - py / 7)


_ROADS = None


def clear(x, n, margin=0.35):
    """push a street-furniture position off the carriageways of game/world/map.json"""
    global _ROADS
    if _ROADS is None:
        _ROADS = []
        try:
            for r in json.load(open(lib.ROOT + '/game/world/map.json'))['roads']:
                if r.get('kind') not in ('paving', 'paving_slabs', 'dirt', 'g_track', 'concrete_ground'):
                    _ROADS += [(Vector(a[:2]), Vector(b[:2]), r['w']) for a, b in zip(r['p'], r['p'][1:])]
        except (OSError, KeyError, ValueError):
            pass
    p = Vector((x, n))
    for _ in range(4):
        for a, b, w in _ROADS:
            d = b - a
            t = max(0.0, min(1.0, (p - a).dot(d) / max(1e-6, d.length_squared)))
            q = a + d * t
            gap = (p - q).length
            if gap < w / 2 + margin and gap > 0.05:
                p = q + (p - q) / gap * (w / 2 + margin)
    return p.x, p.y


def along(path, spacing, start=0.0):
    out = []
    d = start
    for a, b in zip(path, path[1:]):
        a, b = Vector(a), Vector(b)
        L = (b - a).length
        while d < L:
            p = a.lerp(b, d / L)
            out.append((p.x, p.y, math.atan2(b.y - a.y, b.x - a.x)))
            d += spacing
        d -= L
    return out


# ------------------------------------------------------------------ fountain
def loft(B, path, widths, depths, side, mat, col, seg=14, caps=True):
    """smooth tube with elliptical section: `side` = width axis. Vertices are welded later for smooth normals."""
    P = [Vector(p) for p in path]
    n = len(P)
    rings = []
    for i in range(n):
        T = (P[min(i + 1, n - 1)] - P[max(i - 1, 0)]).normalized()
        S = (side - T * side.dot(T)).normalized()
        N = T.cross(S)
        rings.append([P[i] + S * (math.cos(2 * math.pi * k / seg) * widths[i])
                      + N * (math.sin(2 * math.pi * k / seg) * depths[i]) for k in range(seg)])
    cl = lib.lin(col)
    for i in range(n - 1):
        for k in range(seg):
            m = (k + 1) % seg
            B.face((rings[i][k], rings[i][m], rings[i + 1][m], rings[i + 1][k]), mat,
                   uv=[(k * 0.04, i * 0.04), ((k + 1) * 0.04, i * 0.04), ((k + 1) * 0.04, (i + 1) * 0.04),
                       (k * 0.04, (i + 1) * 0.04)], smooth=True, cols=[cl] * 4)
    if caps:
        B.face(rings[0][::-1], mat, col)
        B.face(rings[-1], mat, col)


def spline(pts, rad, sub=4):
    """Catmull-Rom through control points (with a radius per point)"""
    P = [Vector(p) for p in pts]
    out, rr = [], []
    for i in range(len(P) - 1):
        p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
        for k in range(sub):
            t = k / sub
            out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
            rr.append(rad[i] + (rad[i + 1] - rad[i]) * t)
    return out + [P[-1]], rr + [rad[-1]]


def limb(B, pts, rad, side, mat, col, seg=10, flat=1.0, sub=4):
    p, r = spline(pts, rad, sub)
    loft(B, p, r, [v * flat for v in r], side, mat, col, seg)


def crayfish(B, c, g, az):
    """one crayfish climbing the sphere: tail fan flat on the plinth, claws raised above"""
    f = Vector((math.cos(az), math.sin(az), 0))
    s = Vector((-f.y, f.x, 0))
    C = Vector((c[0], c[1], 0))
    col, col2, dark = '#696e73', '#54595e', '#141517'

    def pt(r, z, side=0.0):
        return C + f * r + s * side + Vector((0, 0, g + z))

    # abdomen: six overlapping shell segments, each flaring towards the tail
    ap, _ = spline([pt(0.655, 1.20), pt(0.665, 1.04), pt(0.71, 0.87), pt(0.82, 0.77)], [1, 1, 1, 1], 8)
    ln = [0.0]
    for i in range(1, len(ap)):
        ln.append(ln[-1] + (ap[i] - ap[i - 1]).length)

    def at(u):
        u *= ln[-1]
        i = next(i for i in range(1, len(ap)) if ln[i] >= u - 1e-6)
        return ap[i - 1].lerp(ap[i], min(1.0, (u - ln[i - 1]) / max(ln[i] - ln[i - 1], 1e-6)))

    for k in range(6):
        w = 0.108 - 0.007 * k
        u = [k / 6, (k + 0.35) / 6, (k + 0.8) / 6, min(1.0, (k + 1.12) / 6)]
        ws = [w * 0.82, w * 0.95, w * 1.06, w * 0.86]
        loft(B, [at(x) for x in u], ws, [v * 0.72 for v in ws], s, 'metal', col if k % 2 else col2, 16)
    # tail fan: five rounded plates lying on the plinth
    for a in (-0.82, -0.42, 0.0, 0.42, 0.82):
        d = f * math.cos(a) + s * math.sin(a)
        o = pt(0.80, 0.765 - abs(a) * 0.006)
        ln_ = 0.21 - abs(a) * 0.04
        loft(B, [o, o + d * ln_ * 0.45, o + d * ln_ * 0.85, o + d * ln_], [0.026, 0.06, 0.05, 0.008],
             [0.022, 0.014, 0.011, 0.004], Vector((-d.y, d.x, 0)), 'metal', col, 10)
    # carapace and head, with the pointed rostrum
    cp_, cw = spline([pt(0.655, 1.18), pt(0.66, 1.30), pt(0.60, 1.45), pt(0.50, 1.59), pt(0.44, 1.69),
                      pt(0.385, 1.80)], [0.108, 0.135, 0.13, 0.085, 0.045, 0.006], 4)
    loft(B, cp_, cw, [v * 0.82 for v in cw], s, 'metal', col, 20)
    for k in (4, 9):      # cervical grooves
        ring_ = cw[k] + 0.003
        loft(B, [cp_[k - 1].lerp(cp_[k], 0.8), cp_[k], cp_[k].lerp(cp_[k + 1], 0.2)], [ring_] * 3,
             [ring_ * 0.82] * 3, s, 'metal', col2, 20, False)
    for sg in (-1, 1):
        # eye on a short stalk
        limb(B, [pt(0.50, 1.63, sg * 0.05), pt(0.54, 1.66, sg * 0.09)], [0.016, 0.014], s, 'metal', col2, 8, sub=1)
        limb(B, [pt(0.536, 1.657, sg * 0.088), pt(0.558, 1.67, sg * 0.105), pt(0.566, 1.676, sg * 0.112)],
             [0.015, 0.027, 0.006], s, 'metal', dark, 10, sub=3)
        # long antenna and short antennule
        limb(B, [pt(0.46, 1.70, sg * 0.035), pt(0.54, 2.02, sg * 0.10), pt(0.63, 2.28, sg * 0.24),
                 pt(0.80, 2.40, sg * 0.42), pt(1.00, 2.34, sg * 0.56)], [0.012, 0.009, 0.007, 0.005, 0.0025],
             s, 'metal', col, 6, sub=6)
        limb(B, [pt(0.45, 1.73, sg * 0.02), pt(0.46, 1.90, sg * 0.05), pt(0.54, 2.02, sg * 0.04)],
             [0.007, 0.005, 0.002], s, 'metal', col, 6)
        # claw arm: merus, carpus, raised narrow pincer
        sh_, el, wr = pt(0.57, 1.48, sg * 0.10), pt(0.72, 1.56, sg * 0.29), pt(0.66, 1.76, sg * 0.33)
        limb(B, [sh_, sh_.lerp(el, 0.6), el], [0.028, 0.044, 0.033], s, 'metal', col)
        limb(B, [el, el.lerp(wr, 0.55), wr], [0.034, 0.05, 0.038], s, 'metal', col2)
        palm = pt(0.60, 1.98, sg * 0.34)
        limb(B, [wr, wr.lerp(palm, 0.35), wr.lerp(palm, 0.75), palm], [0.04, 0.078, 0.07, 0.048], s, 'metal',
             col, 14, flat=0.55, sub=5)
        for ds, tz, tr, rr in ((-0.075, 2.27, 0.54, 0.030), (0.055, 2.21, 0.58, 0.027)):
            tip = pt(tr, tz, sg * (0.34 + ds))
            base = palm + s * (sg * ds * 0.35) - Vector((0, 0, 0.02))
            mid = base.lerp(tip, 0.5) + s * (sg * ds * 0.55)
            limb(B, [base, mid, tip], [rr, rr * 0.8, 0.003], s, 'metal', col, 10, flat=0.6, sub=6)
        # four walking legs gripping the sphere: each at its own angle, the front pair reaching up
        for i, (z0, kn_s, kn_z, ft_s, ft_z, kn_r) in enumerate((
                (1.15, 0.27, -0.06, 0.37, -0.24, 0.73), (1.25, 0.31, 0.00, 0.43, -0.14, 0.69),
                (1.36, 0.33, 0.09, 0.47, 0.02, 0.62), (1.45, 0.24, 0.19, 0.36, 0.25, 0.60))):
            zf = z0 + ft_z
            rf = math.sqrt(max(0.56 ** 2 - ft_s ** 2 - ((zf - 1.22) / 0.92) ** 2, 0.008)) + 0.014
            a = pt(0.66 - 0.035 * i, z0, sg * 0.085)
            zk = min(z0 + kn_z, 1.67)
            kn_s = min(kn_s, 0.30)
            rk = math.sqrt(max(0.56 ** 2 - kn_s ** 2 - ((zk - 1.22) / 0.92) ** 2, 0.008)) + 0.085
            knee = pt(rk, zk, sg * kn_s)
            foot = pt(rf, zf, sg * ft_s)
            mid = knee.lerp(foot, 0.5) + f * 0.035 + s * (sg * 0.025)
            limb(B, [a, knee], [0.024, 0.018], Vector((0, 0, 1)), 'metal', col2, 8, sub=3)
            limb(B, [knee, mid], [0.019, 0.014], s, 'metal', col, 8, sub=3)
            limb(B, [mid, foot], [0.014, 0.003], s, 'metal', col2, 8, sub=3)


def sculpture(c, g, ang):
    """sphere and crayfish as one welded, smooth-shaded object"""
    B = lib.Builder()
    R, zc = 0.56, g + 1.22
    prof = [(R * math.sin(math.pi * i / 24), zc - R * 0.92 * math.cos(math.pi * i / 24)) for i in range(25)]
    prof[0], prof[-1] = (0.0, prof[0][1]), (0.0, prof[-1][1])
    revolve(B, c, prof, 'metal', '#232527', 48)
    B.tube([(FX + (R + 0.004) * math.cos(2 * math.pi * k / 48), FN + (R + 0.004) * math.sin(2 * math.pi * k / 48), zc)
            for k in range(48)], 0.008, 'paint', '#08090a', seg=4, closed=True)
    for k in range(3):
        crayfish(B, c, g, ang + math.pi / 4 + k * 2 * math.pi / 3)
    ob = B.to_object('lm_rynek_sculpt')
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    for e in bm.edges:
        e.smooth = len(e.link_faces) == 2 and e.calc_face_angle(3.2) < math.radians(62)
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def fountain(B):
    g = lib.ground(FX, FN) + 0.04
    c = (FX, FN)
    # rings of small light cobbles around the basin
    for i in range(6):
        r0, r1 = 2.86 + i * 0.29, 2.86 + (i + 1) * 0.29 - 0.015
        revolve(B, c, [(r1, g + 0.035), (r0, g + 0.035)], 'paving', '#c9c5bc' if i % 2 else '#aaa69e', 48, False,
                i * 0.05, cap_top=False)
    for k in range(5):
        a = 0.4 + k * 1.26
        x, n = FX + 3.75 * math.cos(a), FN + 3.75 * math.sin(a)
        B.box(x, n, g + 0.02, g + 0.048, 0.34, 0.2, 'metal', '#33363a', a)
    revolve(B, c, [(2.87, g - 0.3), (2.87, g + 0.4), (2.9, g + 0.42)], 'stone_blocks', '#8d8a84', 48, False, cap_top=False)
    revolve(B, c, [(2.9, g + 0.42), (2.92, g + 0.5), (2.86, g + 0.54), (2.46, g + 0.54), (2.42, g + 0.5),
                   (2.42, g + 0.08)], 'concrete', '#aaa69e', 48, False, cap_top=False)
    for k in range(16):    # joints of the granite coping
        a = 2 * math.pi * (k + 0.5) / 16
        d = Vector((math.cos(a), math.sin(a), 0))
        B.beam(Vector((FX, FN, g + 0.541)) + d * 2.45, Vector((FX, FN, g + 0.541)) + d * 2.87, 0.012, 0.006, 'paint',
               '#4a4845')
    revolve(B, c, [(2.43, g + 0.09), (0.0, g + 0.09)], 'concrete', '#62666b', 48, False, cap_top=False)
    for r_ in (1.45, 1.95):      # joints of the dark granite floor slabs
        B.tube([(FX + r_ * math.cos(2 * math.pi * k / 14), FN + r_ * math.sin(2 * math.pi * k / 14), g + 0.09)
                for k in range(14)], 0.007, 'paint', '#24272b', seg=4, closed=True)
    for k in range(14):
        a = 2 * math.pi * (k + 0.5) / 14
        d = Vector((math.cos(a), math.sin(a), 0))
        B.beam(Vector((FX, FN, g + 0.091)) + d * 1.43, Vector((FX, FN, g + 0.091)) + d * 2.41, 0.014, 0.006, 'paint',
               '#24272b')
    ang = 0.6
    for i in (-1, 1):
        for j in (-1, 1):
            x = FX + (i * math.cos(ang) - j * math.sin(ang)) * 0.41
            n = FN + (i * math.sin(ang) + j * math.cos(ang)) * 0.41
            B.box(x, n, g + 0.09, g + 0.72, 0.8, 0.8, 'concrete', '#56595e', ang, 0.015)
    for k in range(4):
        a = ang + k * math.pi / 2
        x, n = FX + 0.68 * math.cos(a), FN + 0.68 * math.sin(a)
        revolve(B, (x, n), [(0.09, g + 0.72), (0.1, g + 0.79), (0.07, g + 0.81)], 'metal', '#25262a', 10)
        revolve(B, (x, n), [(0.06, g + 0.812), (0.0, g + 0.815)], 'emissive', '#ffcf8a', 10, cap_top=False)
    for k in range(8):
        a = math.pi / 8 + k * math.pi / 4
        x, n = FX + 1.85 * math.cos(a), FN + 1.85 * math.sin(a)
        revolve(B, (x, n), [(0.06, g + 0.09), (0.045, g + 0.24), (0.02, g + 0.26)], 'metal', '#6d7073', 8)
    B.box(FX + 3.3, FN - 2.6, g + 0.02, g + 0.06, 0.6, 0.42, 'metal', '#141518', 0.7)
    cc(c, 2.9, g - 0.3, g + 0.54)
    cc(c, 0.9, g, g + 2.2)

    W = lib.Builder()
    revolve(W, c, [(2.42, g + 0.2), (1.6, g + 0.2), (0.8, g + 0.2), (0.0, g + 0.2)], 'glass', '#2f4650', 32, True,
            cap_top=False)
    water = W.to_object('fountain_water')
    J = lib.Builder()
    for k in range(8):
        a = math.pi / 8 + k * math.pi / 4
        d = Vector((math.cos(a), math.sin(a), 0))
        p0 = Vector((FX, FN, g + 0.26)) + d * 1.85
        path = [p0 - d * (0.95 * t) + Vector((0, 0, 4.6 * t * (1 - t) * 1.15)) for t in [i / 10 for i in range(11)]]
        J.tube(path, 0.008, 'emissive', '#8fa9b8', seg=4, radii=[0.011, 0.009, 0.008, 0.007, 0.007, 0.006, 0.006,
                                                                0.007, 0.009, 0.012, 0.016])
    jets = J.to_object('fountain_jets')
    return water, jets, sculpture(c, g, ang)


# ------------------------------------------------------------------ pergola
def pergola(B):
    a, b = Vector(P(703, 488)), Vector(P(992, 790))
    d = (b - a)
    Ld = d.length
    d /= Ld
    s = Vector((d.y, -d.x))
    ang = math.atan2(d.y, d.x)
    bays = 17
    wood, wood2 = '#c9995a', '#b8864a'
    half = 2.6

    def q(u, v, z):
        p = a + d * u + s * v
        return Vector((p.x, p.y, lib.ground(a.x + d.x * u, a.y + d.y * u) + z))

    for i in range(bays + 1):
        u = 0.3 + (Ld - 0.6) * i / bays
        for v, h in ((-half, 2.95), (half, 2.7)):
            p = q(u, v, 0)
            B.box(p.x, p.y, p.z - 0.3, p.z + h, 0.2, 0.14, 'wood_clean', wood, ang, 0.012)
            B.box(p.x, p.y, p.z - 0.05, p.z + 0.14, 0.28, 0.22, 'metal', '#5b5f63', ang, 0.01)
            cc((p.x, p.y), 0.16, p.z - 0.3, p.z + h)
            for du in (-1, 1):
                if (i == 0 and du < 0) or (i == bays and du > 0):
                    continue
                B.beam(q(u, v, h - 0.7), q(u + du * 0.65, v, h - 0.08), 0.09, 0.1, 'wood_clean', wood2)
        B.beam(q(u, -half - 0.45, 3.12), q(u, half + 0.45, 2.86), 0.12, 0.22, 'wood_clean', wood)
    for v, h in ((-half, 2.99), (half, 2.74)):
        for i in range(bays):
            u0, u1 = 0.3 + (Ld - 0.6) * i / bays, 0.3 + (Ld - 0.6) * (i + 1) / bays
            B.beam(q(u0 - 0.06, v, h), q(u1 + 0.06, v, h), 0.14, 0.24, 'wood_clean', wood)
    for i in range(bays):
        u0, u1 = 0.3 + (Ld - 0.6) * i / bays + 0.12, 0.3 + (Ld - 0.6) * (i + 1) / bays - 0.12
        for k in range(1, 3):
            u = u0 + (u1 - u0) * k / 3
            B.beam(q(u, -half - 0.35, 3.19), q(u, half + 0.35, 2.94), 0.07, 0.1, 'wood_clean', wood2)
        p = [q(u0, half + 0.6, 3.0), q(u0, -half - 0.6, 3.29), q(u1, -half - 0.6, 3.29), q(u1, half + 0.6, 3.0)]
        if (p[1] - p[0]).cross(p[3] - p[0]).z < 0:
            p = p[::-1]
        B.face(p, 'paint', '#fbfbf9')
        low = [v - Vector((0, 0, 0.035)) for v in p]
        B.face(low[::-1], 'paint', '#eeeeea')
        for j in range(4):
            B.face((low[j], low[(j + 1) % 4], p[(j + 1) % 4], p[j]), 'paint', '#e2e2dd')


# ------------------------------------------------------------------ small furniture
def bollard(B, x, n):
    x, n = clear(x, n, 0.3)
    g = lib.ground(x, n)
    revolve(B, (x, n), [(0.062, g - 0.1), (0.058, g + 0.74)], 'metal', STEEL, 8, cap_top=False)
    revolve(B, (x, n), [(0.062, g + 0.74), (0.062, g + 0.8)], 'paint', '#c8cacb', 8, cap_top=False)
    revolve(B, (x, n), [(0.058, g + 0.8), (0.058, g + 0.88), (0.03, g + 0.92)], 'metal', STEEL, 8)
    cc((x, n), 0.09, g, g + 0.9)


def lamp(B, x, n, ang):
    x, n = clear(x, n, 0.55)
    g = lib.ground(x, n)
    d = Vector((math.cos(ang), math.sin(ang), 0))
    base = Vector((x, n, g))
    B.cyl(base + Vector((0, 0, -0.2)), base + Vector((0, 0, 0.5)), 0.13, 'metal', '#6b7074', 10)
    B.cyl(base + Vector((0, 0, 0.5)), base + Vector((0, 0, 6.2)), 0.08, 'metal', '#81878b', 10, r2=0.055)
    B.tube([base + Vector((0, 0, 6.2)), base + d * 0.12 + Vector((0, 0, 6.55)), base + d * 0.45 + Vector((0, 0, 6.7))],
           0.05, 'metal', '#81878b', seg=8)
    c = (x + d.x * 0.6, n + d.y * 0.6)
    revolve(B, c, [(0.1, g + 6.6), (0.32, g + 6.66), (0.31, g + 6.71), (0.12, g + 6.78)], 'metal', '#4b5054', 16,
            cap_bottom=True)
    revolve(B, c, [(0.0, g + 6.595), (0.22, g + 6.61)], 'emissive', '#ffe2b0', 16, cap_top=False)
    cc((x, n), 0.14, g, g + 6)


def park_bench(B, x, n, ang):
    g = lib.ground(x, n)
    u = Vector((math.cos(ang), math.sin(ang), 0))
    w = Vector((-u.y, u.x, 0))
    O = Vector((x, n, g))
    for sg in (-0.82, 0.82):
        p = O + u * sg
        for a, b in (((-0.22, 0.0), (-0.2, 0.43)), ((0.2, 0.0), (0.24, 0.86)), ((-0.25, 0.43), (0.24, 0.43)),
                     ((-0.24, 0.45), (-0.24, 0.63)), ((-0.26, 0.64), (0.2, 0.66))):
            B.beam(p + w * a[0] + Vector((0, 0, a[1])), p + w * b[0] + Vector((0, 0, b[1])), 0.045, 0.045, 'metal',
                   '#1d1e1f')
    for dv, z, t in ((-0.17, 0.46, 0.0), (-0.04, 0.46, 0.0), (0.09, 0.46, 0.0), (0.22, 0.62, 1), (0.25, 0.77, 1)):
        c = O + w * dv + Vector((0, 0, z))
        B.beam(c - u * 0.9, c + u * 0.9, 0.035 if t else 0.11, 0.11 if t else 0.035, 'wood_clean', '#9a6434')
    cs(tuple((O - u * 0.9).xy), tuple((O + u * 0.9).xy), 0.26, g, g + 0.8)


def block_bench(B, x, n, ang, stone):
    g = lib.ground(x, n)
    if stone:
        B.box(x, n, g - 0.1, g + 0.45, 2.9, 0.55, 'stone_blocks', '#e3ded2', ang, 0.035)
    else:
        B.box(x, n, g - 0.1, g + 0.36, 2.8, 0.46, 'concrete', '#8f8c86', ang, 0.015)
        u = Vector((math.cos(ang), math.sin(ang), 0))
        w = Vector((-u.y, u.x, 0))
        for k in range(4):
            c = Vector((x, n, g + 0.42)) + w * (-0.195 + k * 0.13)
            B.beam(c - u * 1.45, c + u * 1.45, 0.11, 0.07, 'wood_clean', '#c08a3e')
    u = (math.cos(ang), math.sin(ang))
    cs((x - u[0] * 1.45, n - u[1] * 1.45), (x + u[0] * 1.45, n + u[1] * 1.45), 0.28, g - 0.1, g + 0.48)


def bin_(B, x, n, col='#4a4e52', lid='#2f3235'):
    x, n = clear(x, n, 0.4)
    g = lib.ground(x, n)
    revolve(B, (x, n), [(0.21, g - 0.05), (0.24, g + 0.82)], 'metal', col, 14, cap_top=False)
    revolve(B, (x, n), [(0.265, g + 0.82), (0.265, g + 0.9), (0.14, g + 0.98)], 'metal', lid, 14)
    cc((x, n), 0.26, g, g + 0.95)


def post_sign(B, x, n, ang, kind):
    x, n = clear(x, n, 0.45)
    g = lib.ground(x, n)
    B.cyl((x, n, g - 0.2), (x, n, g + 2.5), 0.03, 'metal', '#9ea2a5', 8)
    u = (math.cos(ang), math.sin(ang))
    W = Wall((x - u[0] * 0.35, n - u[1] * 0.35), (x + u[0] * 0.35, n + u[1] * 0.35))
    z = g + 2.45
    if kind == 'noentry':
        pts = [(0.35 + 0.32 * math.cos(2 * math.pi * i / 16), z + 0.32 * math.sin(2 * math.pi * i / 16))
               for i in range(16)]
        W.slab(B, pts, 0.035, 0.05, 'paint', '#c22a22', back=True)
        W.fbox(B, 0.15, 0.55, z - 0.06, z + 0.06, 0.05, 0.056, 'paint', '#f4f2ee')
    else:
        W.slab(B, [(0.05, z - 0.3), (0.65, z - 0.3), (0.65, z + 0.3), (0.05, z + 0.3)], 0.035, 0.05, 'paint',
               '#1f5fae', back=True)
        U.text(B, W, 'P' if kind == 'parking' else 'BUS', 0.35, z, 0.42 if kind == 'parking' else 0.2, '#ffffff', 0.056)
    cc((x, n), 0.06, g, g + 2.5)


def shelter_glass(B):
    cx, cn = 34.6, 150.4
    ang = math.radians(-38)
    u = Vector((math.cos(ang), math.sin(ang), 0))
    w = Vector((-u.y, u.x, 0))
    g = lib.ground(cx, cn)
    C = Vector((cx, cn, g))
    st = '#8c9296'
    for i in (-3.8, 0, 3.8):
        for j, h in ((-2.7, 3.1), (2.7, 2.7)):
            p = C + u * i + w * j
            B.cyl(p, p + Vector((0, 0, h)), 0.07, 'metal', st, 10)
            cc((p.x, p.y), 0.09, g, g + h)
        B.beam(C + u * i + w * -3.1 + Vector((0, 0, 3.16)), C + u * i + w * 3.1 + Vector((0, 0, 2.66)), 0.09, 0.16,
               'metal', st)
    for j, z in ((-2.7, 3.2), (0, 2.99), (2.7, 2.76)):
        B.beam(C + u * -4.1 + w * j + Vector((0, 0, z)), C + u * 4.1 + w * j + Vector((0, 0, z)), 0.07, 0.1, 'metal', st)
    for k in range(6):
        a, b = -4.0 + k * 1.34, -4.0 + k * 1.34 + 1.28
        p = [C + u * a + w * -3.1 + Vector((0, 0, 3.29)), C + u * b + w * -3.1 + Vector((0, 0, 3.29)),
             C + u * b + w * 3.1 + Vector((0, 0, 2.79)), C + u * a + w * 3.1 + Vector((0, 0, 2.79))]
        B.face(p, 'glass', '#7f98a4')
        B.face(p[::-1], 'glass', '#6c828e')
    for k in range(5):    # bike stands
        p = C + u * (-2.4 + k * 1.2) + w * -1.4
        B.tube([p + w * -0.4, p + w * -0.4 + Vector((0, 0, 0.75)), p + w * 0.4 + Vector((0, 0, 0.75)), p + w * 0.4],
               0.025, 'metal', '#b7bbbe', seg=6)
    park_bench(B, *(C + w * 1.6).xy, ang)


def pavilion(B):
    pts = lib.ccw(lib.osm_ways()[371774351]['pts'])
    r = lib.Rect.fit(pts)
    g = lib.ground_avg(pts)
    brown = '#8a5c36'
    cor = r.corners()
    for i in range(4):
        a, b = cor[i], cor[(i + 1) % 4]
        W = Wall(a, b)
        ops = []
        if W.L > 8:
            for k, u in enumerate((2.0, 4.6, W.L - 4.6, W.L - 2.0)):
                if k in (1, 2):
                    ops.append(dict(u=u, z=g + 0.05, w=1.0, h=2.2, kind='door', leaf='#6e4526', frame='#5a3820',
                                    step=False))
                else:
                    ops.append(dict(u=u, z=g + 1.35, w=1.2, h=0.9, frame='#5a3820'))
        U.facade(B, a, b, g - 0.6, g + 2.75, 'wood_planks', brown, ops, ground=g, dirt=0.25, maxe=2.5)
        for k in range(int(W.L / 0.6) + 1):
            u = min(W.L - 0.04, 0.03 + k * 0.6)
            if not any(abs(u - o['u']) < o['w'] / 2 + 0.08 for o in ops):
                W.fbox(B, u - 0.025, u + 0.025, g, g + 2.75, 0, 0.025, 'wood_planks', '#74492a')
        cs(a, b, 0.12, g - 0.6, g + 2.75)
    lib.hip_roof(B, r, g + 2.75, 1.0, 0.55, 'roof_metal', '#5a3b30', '#8a6a48', 0.1, '#4a3428')
    a, b = cor[0], cor[1]
    W = Wall(a, b)
    U.signboard(B, W, 'INFORMACJA TURYSTYCZNA', W.L / 2, g + 2.52, 4.2, 0.32, '#e8dfc4', '#3a2a1c', 0.05)


def bus_stop(B):
    x, n = 36.6, 132.8
    g = lib.ground(x, n)
    B.box(x, n, g - 0.2, g + 2.9, 0.16, 0.16, 'wood_clean', '#8a5c34', -0.66, 0.02)
    post_sign(B, x + 0.01, n - 0.2, math.radians(52), 'bus')
    park_bench(B, x - 2.6, n + 1.6, math.radians(-38))
    bin_(B, x + 1.0, n - 0.8, '#6c6a64')


def flagpoles(B):
    for k, (x, n) in enumerate(((35.6, 213.2), (37.4, 215.4), (39.2, 217.6))):
        g = lib.ground(x, n)
        B.cyl((x, n, g - 0.2), (x, n, g + 9.0), 0.065, 'metal', '#d5d8da', 10, r2=0.04)
        revolve(B, (x, n), [(0.04, g + 9.0), (0.07, g + 9.08), (0.0, g + 9.16)], 'gold', '#c9a44a', 10)
        cc((x, n), 0.08, g, g + 9)
        d = Vector((0.8, -0.6, 0))
        cols = [('#e9e7e2', '#c4232e'), ('#e9e7e2', '#c4232e'), ('#3a6ea5', '#d8b23a')][k]
        for band, col in enumerate(cols):
            zt, zb = g + 8.9 - band * 0.45, g + 8.45 - band * 0.45
            prev = None
            for i in range(7):
                t = i / 6
                off = Vector((-d.y, d.x, 0)) * (0.14 * math.sin(t * 7.5 + k) * t)
                base = Vector((x, n, 0)) + d * (0.07 + 1.35 * t) + off
                pair = (base + Vector((0, 0, zt - 0.5 * t * t)), base + Vector((0, 0, zb - 0.5 * t * t)))
                if prev:
                    B.face((prev[1], pair[1], pair[0], prev[0]), 'paint', col)
                    B.face((prev[0], pair[0], pair[1], prev[1]), 'paint', col)
                prev = pair


def info_kiosk(B):
    x, n = 44.0, 224.0
    g = lib.ground(x, n)
    ang = math.radians(52)
    B.box(x, n, g - 0.2, g + 2.45, 2.4, 2.0, 'paint', '#e6e4dd', ang, 0.03)
    B.box(x, n, g + 2.45, g + 2.62, 3.0, 2.6, 'metal', '#33363a', ang, 0.04)
    cp(lib.Rect(x, n, ang, 1.2, 1.0).corners(), g - 0.2, g + 2.6)
    W = Wall(lib.Rect(x, n, ang, 1.2, 1.0).corners()[0], lib.Rect(x, n, ang, 1.2, 1.0).corners()[1])
    W.fbox(B, 0.3, 2.1, g + 1.0, g + 2.0, 0.0, 0.03, 'glass', '#26333c')
    U.text(B, W, 'INFORMACJA', 1.2, g + 2.22, 0.26, '#20466e', 0.04)


def info_board(B, x, n, ang):
    g = lib.ground(x, n)
    u = Vector((math.cos(ang), math.sin(ang), 0))
    for sg in (-0.95, 0.95):
        p = Vector((x, n, 0)) + u * sg
        B.box(p.x, p.y, g - 0.2, g + 2.3, 0.14, 0.14, 'wood_clean', '#8a5c34', ang, 0.012)
    W = Wall((x - u.x * 0.95, n - u.y * 0.95), (x + u.x * 0.95, n + u.y * 0.95))
    W.fbox(B, 0.1, 1.8, g + 0.85, g + 1.95, -0.03, 0.03, 'paint', '#e8e4d4')
    W.fbox(B, 0.2, 0.9, g + 0.98, g + 1.7, 0.03, 0.034, 'paint', '#6f8f5a')
    for k in range(6):
        W.fbox(B, 1.0, 1.7, g + 1.05 + k * 0.11, g + 1.085 + k * 0.11, 0.03, 0.034, 'paint', '#55524a')
    for d in (-1, 1):
        B.face([W(-0.1, g + 2.18, d * 0.25), W(2.0, g + 2.18, d * 0.25), W(2.0, g + 2.45, 0), W(-0.1, g + 2.45, 0)]
               [::d], 'wood_planks', '#6e4a2c')
        B.face([W(-0.1, g + 2.18, d * 0.25), W(2.0, g + 2.18, d * 0.25), W(2.0, g + 2.45, 0), W(-0.1, g + 2.45, 0)]
               [::-d], 'wood_planks', '#5e3e24')
    cs((x - u.x, n - u.y), (x + u.x, n + u.y), 0.1, g, g + 2.3)


def playground(B):
    def tower(x, n, ang):
        g = lib.ground(x, n)
        u = Vector((math.cos(ang), math.sin(ang), 0))
        w = Vector((-u.y, u.x, 0))
        C = Vector((x, n, g))
        for i in (-0.75, 0.75):
            for j in (-0.75, 0.75):
                p = C + u * i + w * j
                B.cyl(p + Vector((0, 0, -0.3)), p + Vector((0, 0, 2.6)), 0.08, 'wood_clean', '#b07a3c', 8)
        for k in range(8):
            c = C + u * (-0.7 + k * 0.2) + Vector((0, 0, 1.2))
            B.beam(c - w * 0.82, c + w * 0.82, 0.18, 0.06, 'wood_planks', '#b98448')
        for j in (-0.78, 0.78):
            for z in (1.55, 2.0):
                B.beam(C + u * -0.75 + w * j + Vector((0, 0, z)), C + u * 0.75 + w * j + Vector((0, 0, z)), 0.06, 0.1,
                       'wood_clean', '#c08a44')
        top = C + Vector((0, 0, 3.45))
        cor = [C + u * i + w * j + Vector((0, 0, 2.5)) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for k in range(4):
            B.face((cor[k], cor[(k + 1) % 4], top), 'paint', '#3f7a3c')
            B.face((top, cor[(k + 1) % 4], cor[k]), 'paint', '#2f5a2c')
        cp([tuple((C + u * i + w * j).xy) for i, j in ((-.8, -.8), (.8, -.8), (.8, .8), (-.8, .8))], g - 0.3, g + 1.3)
        return C, u, w

    C, u, w = tower(72.0, 134.0, -0.3)
    D, u2, w2 = tower(77.0, 132.4, -0.3)
    for j in (-0.3, 0.3):
        B.beam(C + u * 0.75 + w * j + Vector((0, 0, 1.2)), D - u2 * 0.75 + w2 * j + Vector((0, 0, 1.2)), 0.08, 0.1,
               'wood_clean', '#b07a3c')
        B.beam(C + u * 0.75 + w * j + Vector((0, 0, 1.85)), D - u2 * 0.75 + w2 * j + Vector((0, 0, 1.85)), 0.04, 0.05,
               'metal', '#3f7a3c')
    for k in range(12):
        c = C.lerp(D, 0.2 + k * 0.055) + Vector((0, 0, 1.2))
        B.beam(c - w * 0.3, c + w * 0.3, 0.14, 0.04, 'wood_planks', '#b98448')
    # slide
    prof = [(0.75, 1.2), (1.1, 1.12), (2.1, 0.55), (2.8, 0.32), (3.2, 0.3)]
    for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
        a, b = D + u2 * r0 + Vector((0, 0, z0)), D + u2 * r1 + Vector((0, 0, z1))
        B.face((a - w2 * 0.28, b - w2 * 0.28, b + w2 * 0.28, a + w2 * 0.28), 'paint', '#3d8a44')
        for sg in (-1, 1):
            B.beam(a + w2 * sg * 0.3 + Vector((0, 0, 0.08)), b + w2 * sg * 0.3 + Vector((0, 0, 0.08)), 0.05, 0.14,
                   'paint', '#2f7038')
    # swings
    x, n = 66.0, 139.0
    g = lib.ground(x, n)
    a, b = Vector((x - 1.8, n + 0.8, g)), Vector((x + 1.8, n - 0.8, g))
    d = (b - a).normalized()
    s = Vector((-d.y, d.x, 0))
    for p in (a, b):
        for sg in (-1, 1):
            B.cyl(p + s * sg * 0.9, p + Vector((0, 0, 2.4)), 0.07, 'wood_clean', '#b07a3c', 8)
    B.cyl(a + Vector((0, 0, 2.4)), b + Vector((0, 0, 2.4)), 0.07, 'metal', '#3f7a3c', 8)
    for t in (0.33, 0.68):
        c = a.lerp(b, t)
        for sg in (-0.22, 0.22):
            B.cyl(c + d * sg + Vector((0, 0, 2.35)), c + d * sg + Vector((0, 0, 0.55)), 0.008, 'metal', '#888888', 4)
        B.beam(c - d * 0.25 + Vector((0, 0, 0.53)), c + d * 0.25 + Vector((0, 0, 0.53)), 0.18, 0.04, 'rubber', '#2a2a2a')
    cs((a.x, a.y), (b.x, b.y), 0.3, g, g + 2.4)


def obelisk(B):
    x, n = 91.2, 150.1
    g = lib.ground(x, n)
    ang = -0.65
    st = '#c9c2b2'
    for w, h0, h1 in ((2.6, -0.3, 0.18), (2.0, 0.18, 0.36), (1.45, 0.36, 0.54), (0.95, 0.54, 1.2), (1.1, 1.2, 1.32),
                      (0.66, 1.32, 2.75), (0.92, 2.75, 2.9)):
        B.box(x, n, g + h0, g + h1, w, w, 'stone_blocks', st, ang, 0.03)
    revolve(B, (x, n), [(0.55, g + 2.9), (0.0, g + 3.3)], 'stone_blocks', '#bdb6a6', 4, False, ang + math.pi / 4)
    r = lib.Rect(x, n, ang, 0.33, 0.33).corners()
    W = Wall(r[0], r[1])
    W.fbox(B, 0.09, 0.57, g + 1.6, g + 2.4, 0.0, 0.025, 'metal', '#2e2a26')
    for k in range(5):
        W.fbox(B, 0.15, 0.51, g + 1.75 + k * 0.12, g + 1.775 + k * 0.12, 0.025, 0.028, 'gold', '#b89a50')
    cc((x, n), 1.1, g - 0.3, g + 3.2)


def rynek_shrines(B):
    # 450th anniversary stone
    x, n = -9.0, 413.0
    g = lib.ground(x, n)
    B.tube([(x, n, g - 0.3), (x, n, g + 0.45), (x + 0.05, n, g + 0.95), (x, n, g + 1.25)], 0.6, 'limestone', '#b7b0a2',
           seg=9, radii=[0.75, 0.66, 0.5, 0.18], smooth=False)
    B.box(x, n - 0.62, g + 0.45, g + 0.85, 0.7, 0.05, 'metal', '#33302c', 0)
    cc((x, n), 0.75, g, g + 1.3)


def furniture(B):
    # bollards around the paved plate
    for path in ([P(590, 388), P(690, 372), P(1108, 800), P(1140, 862), P(1132, 905), P(1100, 950), P(1068, 972)],
                 [P(338, 868), P(308, 835), P(312, 778), P(330, 752), P(368, 718), P(470, 576), P(578, 424), P(590, 388)]):
        for x, n, a in along(path, 2.2):
            bollard(B, x, n)
    # white stone / wooden bench blocks along the greens
    k = 0
    for path in ([P(600, 446), P(598, 520), P(556, 590), P(488, 645), P(446, 716), P(384, 756), P(332, 766)],
                 [P(346, 862), P(468, 838), P(590, 890)],
                 [P(622, 918), P(728, 934), P(880, 922), P(975, 934), P(1052, 966)]):
        for x, n, a in along(path, 4.4, 1.6):
            block_bench(B, x, n, a, k % 2 == 0)
            k += 1
    # lamps along the pavements and the plate
    for x, n, look in (
            (-12, 168, 0), (3, 190, 0), (14, 207, 0), (27, 224, 0), (38, 241, 0), (62, 246, -90), (78, 236, -135),
            (95, 218, -135), (112, 201, -135), (126, 184, -135), (128, 160, 180), (103, 138, 135), (90, 125, 135),
            (74, 119, 90), (52, 128, 45), (30, 146, 45), (14, 160, 45), (50, 228, -60), (20, 186, 0), (62, 158, 90)):
        lamp(B, x, n, math.radians(look))
    for x, n, a in ((48.0, 156.0, 160), (58, 152, 170), (84, 158, 190), (96, 152, 215), (25, 165, 140), (68, 142, 80),
                    (80, 141, 100), (33, 205, 52), (41, 222, 52), (54, 147, 10)):
        park_bench(B, x, n, math.radians(a))
        bin_(B, x + 1.25 * math.cos(math.radians(a)), n + 1.25 * math.sin(math.radians(a)))
    for k, col in enumerate(('#d8b92c', '#3f7f3a', '#2d5f9e')):
        bin_(B, 55.0 + k * 0.62, 158.6 - k * 0.12, col, lib.shade(col, 0.7))
    post_sign(B, -2.0, 166.5, math.radians(52), 'noentry')
    post_sign(B, 92.0, 122.0, math.radians(135), 'noentry')
    post_sign(B, 118.0, 196.0, math.radians(-135 + 90), 'parking')
    post_sign(B, 6.0, 196.0, math.radians(52), 'parking')
    info_board(B, 46.0, 153.0, math.radians(-35))
    # low concrete planters at the south entrance
    for x, n in ((22.0, 170.0), (24.5, 167.2), (100.0, 143.5), (103.0, 146.5)):
        g = lib.ground(x, n)
        revolve(B, (x, n), [(0.42, g - 0.05), (0.55, g + 0.55), (0.55, g + 0.62), (0.47, g + 0.62), (0.45, g + 0.52)],
                'concrete', '#b7b2a8', 16, False, cap_top=False)
        revolve(B, (x, n), [(0.46, g + 0.52), (0.0, g + 0.56)], 'paint', '#3a2c20', 16, cap_top=False)
        for i in range(9):
            a = i * 2.4
            r = 0.1 + 0.03 * (i % 4)
            px, pn = x + r * 1.6 * math.cos(a), n + r * 1.6 * math.sin(a)
            revolve(B, (px, pn), [(0.02, g + 0.52), (0.13, g + 0.64), (0.09, g + 0.74), (0.0, g + 0.78)], 'paint',
                    ('#3f6a2a', '#a8323c', '#4c7a30')[i % 3], 7, False)
        cc((x, n), 0.55, g, g + 0.7)
    # stone kerb ring with the lonely lime
    x, n = 78.9, 182.6
    g = lib.ground(x, n)
    revolve(B, (x, n), [(2.6, g - 0.2), (2.6, g + 0.38), (2.55, g + 0.45), (2.15, g + 0.45), (2.1, g + 0.4),
                        (2.1, g + 0.1)], 'stone_blocks', '#d6d0c2', 28, False, cap_top=False)
    revolve(B, (x, n), [(2.12, g + 0.3), (0.0, g + 0.42)], 'paint', '#3f4a22', 28, cap_top=False)
    cc((x, n), 2.6, g - 0.2, g + 0.45)


def build():
    out = []
    B = lib.Builder()
    fountain_objs = fountain(B)
    obelisk(B)
    flagpoles(B)
    info_kiosk(B)
    out.append(B.to_object('lm_rynek_fountain'))
    B = lib.Builder()
    pergola(B)
    out.append(B.to_object('lm_rynek_pergola'))
    B = lib.Builder()
    furniture(B)
    shelter_glass(B)
    pavilion(B)
    bus_stop(B)
    playground(B)
    rynek_shrines(B)
    out.append(B.to_object('lm_rynek_furniture'))
    out += list(fountain_objs)
    return out

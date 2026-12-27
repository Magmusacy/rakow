"""Hero car: blue estate after the Audi A4 B6 Avant (8E5). Writes game/assets/car.glb and car_lod1.glb.
Run: /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/car.py"""
import bpy, math, os, sys
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from car_geom import *  # noqa
import functools
mesh_surface = functools.partial(mesh_surface, nudge=0.015)   # smooth panels: normals close to the vertex
import car_parts

WB = 2.650
FA, RA = WB / 2, -WB / 2          # axle positions (s)
RT = 0.316                        # tyre radius
TF, TR = 0.764, 0.763             # half tracks
ARCH = 0.372

# ------------------------------------------------------------------ lower shell
# profiles measured on the 8E Avant drawings (side / front / rear / top)
S_FRONT = Spline([(0.15, 2.11), (0.27, 2.19), (0.36, 2.222), (0.45, 2.232), (0.52, 2.224), (0.56, 2.204), (0.62, 2.198), (0.68, 2.19), (0.72, 2.178), (0.76, 2.15), (0.85, 2.04), (1.0, 1.9)])
S_REAR = Spline([(0.15, -2.17), (0.30, -2.270), (0.42, -2.312), (0.52, -2.318), (0.57, -2.302), (0.62, -2.266), (0.75, -2.262), (0.88, -2.240), (0.96, -2.205), (1.02, -2.155), (1.08, -2.09), (1.2, -2.0)])
W_MAX = Spline([(-2.4, 0.815), (-2.05, 0.850), (-1.7, 0.866), (-1.325, 0.868), (-0.8, 0.866), (0.0, 0.868), (0.8, 0.864), (1.325, 0.868), (1.75, 0.856), (2.0, 0.842), (2.3, 0.815)])
INSET = Spline([(0.10, 0.130), (0.17, 0.088), (0.25, 0.036), (0.33, 0.013), (0.44, 0.002), (0.56, 0.0), (0.68, 0.005), (0.78, 0.015), (0.87, 0.029), (0.96, 0.050), (1.08, 0.085)])
CREASE = Spline([(-2.35, 0.928), (-1.96, 0.918), (-0.95, 0.885), (-0.2, 0.862), (0.85, 0.820), (1.40, 0.772), (1.85, 0.712), (2.25, 0.650)])   # line through the handles
Z_TOP = Spline([(-2.35, 0.996), (-2.0, 0.992), (-1.77, 0.992), (-1.2, 0.975), (-0.25, 0.945), (0.825, 0.906), (1.08, 0.896), (1.53, 0.860), (1.85, 0.806), (2.0, 0.772), (2.115, 0.739), (2.154, 0.717), (2.185, 0.698), (2.25, 0.693)])
Z_BOT = Spline([(-2.3, 0.35), (-1.95, 0.29), (-1.6, 0.225), (-0.9, 0.19), (0.0, 0.185), (0.9, 0.19), (1.6, 0.20), (1.95, 0.19), (2.25, 0.20)])

LOD = False
LF, LR = 0.46, 0.40
ARC = 0.075                       # how far the headlamp corners sit behind the nose centre               # plan-view rounding lengths nose / tail


def superellipse_table(L, W, p, n=400):
    pts = []
    for i in range(n + 1):
        f = math.pi / 2 * i / n
        pts.append((math.sin(f) ** (2 / p), 1 - math.cos(f) ** (2 / p)))
    acc = [0.0]
    for i in range(1, n + 1):
        acc.append(acc[-1] + math.hypot((pts[i][0] - pts[i - 1][0]) * W, (pts[i][1] - pts[i - 1][1]) * L))
    tot = acc[-1]

    def f(r):
        import bisect
        d = max(0.0, min(1.0, r)) * tot
        i = min(n - 1, max(0, bisect.bisect_right(acc, d) - 1))
        t = (d - acc[i]) / (acc[i + 1] - acc[i] + 1e-12)
        a = lerp(pts[i][0], pts[i + 1][0], t)
        b = lerp(pts[i][1], pts[i + 1][1], t)
        return a, b
    return tot, f


F_LEN, F_TAB = superellipse_table(LF, 0.84, 3.5)
R_LEN, R_TAB = superellipse_table(LR, 0.84, 3.5)
M_LEN = (2.20 - LF) - (-2.27 + LR)
U_MAX = F_LEN + M_LEN + R_LEN


def width(s, z):
    w = W_MAX(s) - INSET(z)
    k = 1 - smoothstep(1.7, 2.1, s)
    d = z - CREASE(s)
    h = 0.024
    if d > -h:                    # soft shoulder rolling over above the character line
        t = d if d > h else (d + h) ** 2 / (4 * h)
        w -= k * (0.16 * t + 2.9 * t * t)
    if not LOD:
        w += 0.0040 * k * math.exp(-((d + 0.016) / 0.028) ** 2)    # the one subtle line
    for a in (FA, RA):            # flared, softly lipped arches
        r = math.hypot(s - a, z - RT)
        w += 0.021 * (1 - smoothstep(0.385, 0.535, r)) * smoothstep(0.19, 0.36, z)   # soft, rounded flare
    return w


def nose_arc(s, x):
    return ARC * min(1.0, x / 0.84) ** 2 * smoothstep(1.35, 1.85, s)


def lower_sx(u, z):
    if u < F_LEN:
        a, b = F_TAB(max(0.0, u) / F_LEN)
        s = S_FRONT(z) - LF * b
        x = width(s, z) * a
        return s - nose_arc(s, x), x
    if u < F_LEN + M_LEN:
        t = (u - F_LEN) / M_LEN
        s0 = S_FRONT(z) - LF
        s = lerp(s0 - nose_arc(s0, width(s0, z)), S_REAR(z) + LR, t)
        return s, width(s, z)
    a, b = R_TAB((U_MAX - min(U_MAX, u)) / R_LEN)
    s = S_REAR(z) + LR * b
    return s, width(s, z) * a


def lower(u, z):
    if u < 0:
        p = lower(-u, z)
        return mirror_x(p)
    s, x = lower_sx(u, z)
    return V(s, x, z)


def zt_u(u):
    z = 0.95
    for _ in range(5):
        z = Z_TOP(lower_sx(u, z)[0])
    return z


def zb_u(u):
    z = 0.22
    for _ in range(4):
        z = Z_BOT(lower_sx(u, z)[0])
    return z


def edge(u):
    return lower(u, zt_u(max(0, u)))


LOWER = Surf(lower, (0.0, U_MAX), (0.12, 1.08), lambda p: Vector((p.x, p.y, 0)), res=(300, 60))
U_SIDE = (F_LEN * 0.55, F_LEN + M_LEN + R_LEN * 0.45)


def LP(spec):
    """feature point -> lower (u,z). ('F',x,z) nose face, ('R',x,z) tail face, ('S',s,z) side"""
    k, a, z = spec
    if k == "F":
        if a <= 0:
            return (-0.03, z)
        return (LOWER.invert((0, 2), V(0, a, z), urange=(0, F_LEN * 0.93))[0], z)
    if k == "R":
        if a <= 0:
            return (U_MAX + 0.03, z)
        return (LOWER.invert((0, 2), V(0, a, z), urange=(U_MAX - R_LEN * 0.93, U_MAX))[0], z)
    return (LOWER.invert((1, 2), V(a, 0, z), urange=U_SIDE)[0], z)


def Lpoly(specs, step=0.04):
    """densify in the feature's own space so edges stay straight on the body"""
    out = []
    n = len(specs)
    for i in range(n):
        a, b = specs[i], specs[(i + 1) % n]
        if a[0] == b[0]:
            k = max(1, int(math.hypot(b[1] - a[1], b[2] - a[2]) / step))
            out += [LP((a[0], lerp(a[1], b[1], j / k), lerp(a[2], b[2], j / k))) for j in range(k)]
        else:
            pa, pb = LP(a), LP(b)
            out += [(lerp(pa[0], pb[0], j / 3), lerp(pa[1], pb[1], j / 3)) for j in range(3)]
    return out


def Lline(specs, step=0.04):
    pts = Lpoly(specs + specs[::-1], step) if False else None
    out = []
    for a, b in zip(specs, specs[1:]):
        if a[0] == b[0]:
            k = max(1, int(math.hypot(b[1] - a[1], b[2] - a[2]) / step))
            out += [LP((a[0], lerp(a[1], b[1], j / k), lerp(a[2], b[2], j / k))) for j in range(k)]
        else:
            pa, pb = LP(a), LP(b)
            out += [(lerp(pa[0], pb[0], j / 4), lerp(pa[1], pb[1], j / 4)) for j in range(4)]
    out.append(LP(specs[-1]))
    return out


def surf_pt(spec, off=0.0):
    u, z = LP(spec)
    u = max(0.0, min(U_MAX, u))
    return LOWER.fn(u, z) + LOWER.normal(u, z) * off


def surf_n(spec):
    u, z = LP(spec)
    return LOWER.normal(max(0.0, min(U_MAX, u)), z)


def clip_z(poly, lo, hi):
    def clip(pts, keep, z):
        out = []
        for i, a in enumerate(pts):
            b = pts[(i + 1) % len(pts)]
            ka, kb = keep(a[1]), keep(b[1])
            if ka:
                out.append(a)
            if ka != kb:
                t = (z - a[1]) / (b[1] - a[1])
                out.append((lerp(a[0], b[0], t), z))
        return out
    return clip(clip(poly, lambda v: v >= lo, lo), lambda v: v <= hi, hi)


# door outlines in side view (s, z)
DOOR_F = [(0.845, 0.27), (-0.20, 0.27), (-0.215, 0.6), (-0.228, 0.95), (-0.285, 1.36), (0.05, 1.36), (0.47, 1.17), (0.805, 0.918), (0.853, 0.75), (0.858, 0.45)]
def offset_poly(poly, d):
    pts = [Vector(p) for p in poly]
    area = sum(pts[i - 1].x * pts[i].y - pts[i].x * pts[i - 1].y for i in range(len(pts)))
    sg = 1 if area > 0 else -1
    out = []
    for i, p in enumerate(pts):
        d0 = (p - pts[i - 1]).normalized()
        d1 = (pts[(i + 1) % len(pts)] - p).normalized()
        n0 = Vector((d0.y, -d0.x)) * sg
        n1 = Vector((d1.y, -d1.x)) * sg
        n = (n0 + n1).normalized()
        out.append(tuple(p + n * (d / max(0.5, n.dot(n0)))))
    return out


DOOR_F = offset_poly(DOOR_F, 0.007)
DOOR_R_LINE = [(-0.20, 0.27), (-0.85, 0.27), (-0.915, 0.42), (-1.03, 0.62), (-1.14, 0.79), (-1.19, 0.90), (-1.18, 0.98)]

# front outlines: ray cast from a camera-fitted photo of the real car onto this nose
HEAD_SPEC = [("F", 0.418, 0.556), ("F", 0.429, 0.628), ("F", 0.440, 0.698), ("F", 0.520, 0.706), ("F", 0.600, 0.710), ("F", 0.715, 0.714), ("F", 0.790, 0.714),
             ("S", 1.850, 0.712), ("S", 1.884, 0.692), ("F", 0.809, 0.645), ("F", 0.807, 0.598), ("F", 0.790, 0.580), ("F", 0.738, 0.570), ("F", 0.610, 0.559), ("F", 0.500, 0.552)]
BLINK_SPEC = [("F", 0.702, 0.705), ("F", 0.790, 0.706), ("S", 1.852, 0.703), ("S", 1.874, 0.688), ("F", 0.801, 0.597), ("F", 0.785, 0.586), ("F", 0.700, 0.577)]
GRILLE_OUT = [("F", 0, 0.695), ("F", 0.352, 0.693), ("F", 0.381, 0.678), ("F", 0.381, 0.650), ("F", 0.370, 0.556), ("F", 0.350, 0.532), ("F", 0.215, 0.529), ("F", 0, 0.528)]
GRILLE_IN = [("F", 0, 0.677), ("F", 0.348, 0.675), ("F", 0.363, 0.667), ("F", 0.362, 0.648), ("F", 0.353, 0.563), ("F", 0.340, 0.549), ("F", 0.215, 0.547), ("F", 0, 0.546)]
INTAKE_C = [("F", 0, 0.340), ("F", 0.336, 0.340), ("F", 0.343, 0.328), ("F", 0.324, 0.268), ("F", 0.296, 0.232), ("F", 0, 0.224)]
INTAKE_S = [("F", 0.362, 0.340), ("F", 0.45, 0.344), ("F", 0.722, 0.360), ("F", 0.704, 0.298), ("F", 0.664, 0.268), ("F", 0.47, 0.243), ("F", 0.362, 0.236)]
TAIL = [("R", 0.622, 0.968), ("R", 0.67, 0.976), ("S", -2.04, 0.966), ("S", -1.985, 0.938), ("S", -1.962, 0.865), ("S", -1.962, 0.775), ("S", -1.978, 0.690),
        ("S", -2.015, 0.628), ("S", -2.065, 0.607), ("R", 0.68, 0.600), ("R", 0.578, 0.602), ("R", 0.590, 0.79)]
CLEAR_IN = [("R", 0.600, 0.840), ("R", 0.668, 0.842), ("R", 0.668, 0.736), ("R", 0.598, 0.740)]
CLEAR_OUT = [("R", 0.672, 0.842), ("R", 0.720, 0.842), ("S", -2.085, 0.838), ("S", -2.05, 0.824), ("S", -2.05, 0.754), ("S", -2.085, 0.740), ("R", 0.720, 0.736), ("R", 0.672, 0.736)]


def arch_poly(axle, r=ARCH):
    pts = [("S", axle + r + 0.005, 0.10)]
    for i in range(0, 25):
        a = math.pi * i / 24
        pts.append(("S", axle + r * math.cos(a), RT + r * math.sin(a)))
    pts.append(("S", axle - r - 0.005, 0.10))
    return [LP(p) for p in pts]


def round_poly(pts, r, n=5):
    """round the corners of a domain polygon (corners on the centre line stay sharp)"""
    out = []
    N = len(pts)
    for i in range(N):
        a, p, b = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[(i + 1) % N])
        if p.x < 0.02 or p.x > U_MAX - 0.02 or (a - p).length < 1e-6 or (b - p).length < 1e-6:
            out.append(tuple(p))
            continue
        d0 = min(r, (a - p).length * 0.45)
        d1 = min(r, (b - p).length * 0.45)
        q0 = p + (a - p).normalized() * d0
        q1 = p + (b - p).normalized() * d1
        for k in range(n + 1):
            t = k / n
            out.append(tuple(q0 * (1 - t) ** 2 + p * 2 * t * (1 - t) + q1 * t * t))
    return out


def RP(specs, r):
    """rounded feature polygon from corner specs"""
    return round_poly([LP(x) for x in specs], r, 1 if LOD else 5)


def lower_outline():
    n = 96 if LOD else 160
    us = [U_MAX * i / n for i in range(n + 1)]
    return [(u, zb_u(u)) for u in us] + [(u, zt_u(u)) for u in reversed(us)]


def strip(specs, w=0.007, step=0.035):
    return strip_poly(Lline(specs, step), w)


def build_lower(acc, lod):
    P = lambda mat, off=0.0, obj="body": [(obj, mat, off, False)]
    regs = [(arch_poly(FA), None), (arch_poly(RA), None)]
    rims = [(0, 0.028, "car_black"), (1, 0.028, "car_black")]
    lines = []
    lamp = lambda mat, off, obj="body": [(obj, mat, off, False), ("body", "car_lamp_glass", 0.003, False)]
    hp = RP(HEAD_SPEC, 0.005)
    bp = RP(BLINK_SPEC, 0.005)
    tp = RP(TAIL, 0.015)
    if not lod:
        regs.append((strip_poly(hp + [hp[0]], 0.009), P("car_black", -0.010)))
    regs += [(bp, [("blinker_L", "car_indicator", -0.022, False), ("body", "car_lamp_glass", 0.003, False)]),
             (hp, lamp("car_lamp_back", -0.05)),
             (RP(GRILLE_IN, 0.016), P("car_black", -0.040)),
             (RP(GRILLE_OUT, 0.028), P("car_chrome" if lod else "car_black", 0.002)),
             (RP(INTAKE_C, 0.020), P("car_black", -0.045)),
             (RP(INTAKE_S, 0.022), P("car_black", -0.035))]
    if not lod:
        regs.append((strip_poly(tp + [tp[0]], 0.006), P("car_black", -0.005)))
    lamp_clear = lambda mat, obj: [(obj, mat, 0.0048 if lod else -0.014, False)] + ([] if lod else [("body", "car_lamp_glass", 0.0045, False)])
    regs += [(RP(CLEAR_IN, 0.008), lamp_clear("car_reverse", "lights_reverse")),
             (RP(CLEAR_OUT, 0.008), lamp_clear("car_indicator_rear", "blinker_L")),
             (clip_z(tp, 0.79, 2.0), P("car_taillight", 0.004, "lights_tail")),
             (clip_z(tp, 0.0, 0.79), P("car_taillight", 0.004, "lights_brake"))]
    if not lod:
        # shut lines
        gap = lambda specs, w=0.008: regs.append((strip(specs, w), P("car_black", -0.007)))
        gap([("S", 0.845, 0.27), ("S", 0.858, 0.45), ("S", 0.853, 0.75), ("S", 0.805, 0.915)])
        gap([("S", -0.20, 0.27), ("S", -0.215, 0.6), ("S", -0.228, 0.935)])
        gap([("S", 0.845, 0.272), ("S", -0.20, 0.272), ("S", -0.85, 0.272)])
        gap([("S", s, z) for s, z in DOOR_R_LINE[1:-1]] + [("S", -1.182, zt_u(LP(("S", -1.18, 1.0))[0]))])
        gap([("F", 0, 0.516), ("F", 0.30, 0.517), ("F", 0.37, 0.524), ("F", 0.42, 0.545), ("F", 0.50, 0.543), ("F", 0.61, 0.550), ("F", 0.77, 0.564), ("S", 1.86, 0.556), ("S", 1.71, 0.540)], 0.006)     # bumper top seam
        # bonnet front edge: it meets the grille frame and the lamp tops, the side shut lines start at the outer lamp corners
        gap([("F", 0, 0.696), ("F", 0.20, 0.696), ("F", 0.36, 0.696), ("F", 0.40, 0.699), ("F", 0.444, 0.701)], 0.004)
        gap([("S", 1.850, 0.716), ("S", 1.868, 0.750), ("S", 1.872, 0.797)], 0.007)
        # headlamp washer covers and the tow-eye cover (driver's left is +x)
        flap = lambda x0, x1, z0, z1: Lpoly([("F", x0, z0), ("F", x1, z0), ("F", x1, z1), ("F", x0, z1)])
        for poly in (flap(0.556, 0.650, 0.488, 0.536),):
            regs.append((strip_poly(poly + [poly[0]], 0.0045), P("car_black", -0.004)))
        gap([("S", -1.71, 0.565), ("S", -1.9, 0.578), ("S", -2.05, 0.584), ("R", 0.64, 0.585), ("R", 0.4, 0.585), ("R", 0, 0.585)])   # rear bumper
        gap([("R", 0.566, zt_u(LP(("R", 0.56, 1.02))[0]) + 0.01), ("R", 0.568, 0.95), ("R", 0.57, 0.62), ("R", 0.545, 0.592), ("R", 0.42, 0.587)], 0.007)      # tailgate
    # plate holders, body-colour strips
    trim = [(Lpoly([("R", 0, 0.852), ("R", 0.30, 0.852), ("R", 0.33, 0.828), ("R", 0.31, 0.690), ("R", 0.28, 0.676), ("R", 0, 0.676)]), P("car_paint", 0.0 if lod else -0.018)),
             (strip([("S", 0.79, 0.425), ("S", 0.0, 0.425), ("S", -0.17, 0.425)], 0.034), P("car_paint", 0.0085)),
             (strip([("S", -0.255, 0.425), ("S", -0.55, 0.425), ("S", -0.895, 0.425)], 0.034), P("car_paint", 0.0085)),
             (strip([("S", -1.75, 0.435), ("S", -1.9, 0.442), ("S", -2.05, 0.448)], 0.034), P("car_paint", 0.0075))]
    regs += trim[:1] if lod else trim
    # unpainted underside edge
    regs.append((Lpoly([("F", 0, 0.190), ("F", 0.45, 0.193), ("F", 0.72, 0.215), ("S", 1.71, 0.235), ("S", 0.94, 0.232), ("S", 0, 0.232),
                        ("S", -0.94, 0.232), ("S", -1.72, 0.29), ("S", -2.0, 0.315), ("R", 0.55, 0.33), ("R", 0, 0.33),
                        ("R", 0, 0.05), ("S", -2.0, 0.05), ("S", 0, 0.05), ("S", 2.0, 0.05), ("F", 0, 0.05)], 0.08), P("car_black", 0.002)))
    regs.append((lambda u, v: True, P("car_paint", 0.0)))

    if not lod:
        for dz in (-0.060, -0.038, -0.016, 0.006, 0.030, 0.052):
            k = 90
            lines.append([LP(("S", s_, CREASE(s_) + dz)) for s_ in (lerp(-1.94, 1.76, i / k) for i in range(k + 1))])
        for a in (FA, RA):
            for r in (0.385, 0.415, 0.445, 0.475, 0.505, 0.535):
                pts = [(a + r * math.cos(t), RT + r * math.sin(t)) for t in (math.pi * i / 40 for i in range(41))]
                lines.append([LP(("S", s_, z_)) for s_, z_ in pts if z_ > 0.27])

    def remap(obj, p):
        if p.x > 0.66 and obj in ("body",) and in_poly((-p.y, p.z), DOOR_F):
            return "door_FL"
        return obj

    mesh_surface(acc, LOWER, lower_outline(), regs, 0.20 if lod else 0.029, rims=rims, lines=lines + [Lline(DOOR_F + [], 0.03) if False else Lline([("S", a, min(b, 1.06)) for a, b in DOOR_F + DOOR_F[:1]], 0.03)], remap=remap)


# ------------------------------------------------------------------ hood
U_COWL = LOWER.invert((1, 2), V(0.835, 0, Z_TOP(0.835)), urange=U_SIDE)[0]
U_NOSE_K = F_LEN * 0.74
_e = edge(U_COWL)
XC, ZC = _e.x, _e.z
S_COWL = -_e.y


def cowl(w):
    return (S_COWL + 0.235 * (1 - abs(w) ** 2.4), XC * w, ZC + 0.040 * (1 - w * w))


def sxz(p):
    return (-p.y, p.x, p.z)


_n0 = sxz(edge(0))
HOOD_C = Spline([(cowl(0)[0], cowl(0)[2]), (1.3, 0.925), (1.65, 0.880), (1.95, 0.820), (_n0[0], _n0[2])])
def hood_base(w, a):
    c = cowl(w)
    n = sxz(edge(w * U_NOSE_K))
    sd = sxz(edge(lerp(U_COWL, U_NOSE_K, a)))
    cs = lerp(cowl(0)[0], _n0[0], a)
    ce = (cs, 0.0, HOOD_C(cs))
    c00, c10, c01, c11 = cowl(0), cowl(1), _n0, sxz(edge(U_NOSE_K))
    h = w * w
    return [(1 - a) * c[i] + a * n[i] + h * sd[i] + (1 - h) * ce[i]
            - ((1 - h) * (1 - a) * c00[i] + h * (1 - a) * c10[i] + (1 - h) * a * c01[i] + h * a * c11[i]) for i in range(3)]


def w_of_x(a, x):
    """hood domain position whose plan-view half width is x"""
    lo, hi = 0.0, 1.0
    for _ in range(30):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if hood_base(m, a)[1] < x else (lo, m)
    return lo


def x_table(spline):
    ws = [w_of_x(i / 40, spline(i / 40)) for i in range(41)]
    return Spline([(i / 40, w) for i, w in enumerate(ws)])


crease_w_tab = x_table(Spline([(0.0, 0.560), (0.3, 0.515), (0.6, 0.470), (0.85, 0.432), (1.0, 0.398)]))
shut_w_tab = x_table(Spline([(0.0, 0.728), (0.45, 0.750), (0.8, 0.757), (1.0, 0.754)]))


def crease_w(a):
    return crease_w_tab(max(0.0, min(1.0, a)))


def shut_w(a):
    return shut_w_tab(max(0.0, min(1.0, a)))


def hood(w, a):
    if w < 0:
        return mirror_x(hood(-w, a))
    r = hood_base(w, a)
    env = smoothstep(0, 0.10, a) * (1 - smoothstep(0.93, 1.02, a))
    wc = crease_w(a)
    # domed middle, raised between two sharp creases; the wings start outside the shut line
    r[2] += 0.0105 * env * (1 - smoothstep(wc - 0.022, wc + 0.012, w)) + 0.012 * env * (1 - w * w)
    r[2] -= 0.004 * env * math.exp(-((w - shut_w(a) - 0.03) / 0.04) ** 2) * (1 - smoothstep(0.95, 1.0, w))
    return V(r[0], r[1], r[2])


HOOD = Surf(hood, (0, 1), (0, 1), lambda p: Vector((0, 0, 1)), res=(60, 60))


def build_hood(acc, lod):
    P = lambda mat, off=0.0: [("body", mat, off, False)]
    regs = []
    if not lod:
        av = [-0.05 + 1.10 * i / 44 for i in range(45)]
        shut = [(shut_w(a) - 0.0038, a) for a in av] + [(shut_w(a) + 0.0038, a) for a in av[::-1]]
        regs += [(shut, P("car_black", -0.005)),
                 ([(-0.1, 0.0), (1.1, 0.0), (1.1, 0.022), (-0.1, 0.022)], P("car_black", -0.004))]
    regs.append((lambda u, v: True, P("car_paint")))
    creases = [] if lod else [[(crease_w(i / 32) + dw, i / 32) for i in range(33)] for dw in (-0.046, -0.022, -0.008, 0.002, 0.012, 0.028)]
    mesh_surface(acc, HOOD, [(-0.0, 0), (1, 0), (1, 1), (0, 1)], regs, 0.11 if lod else 0.036, scale=(0.82, 1.35), lines=creases)


# ------------------------------------------------------------------ greenhouse
def build_loops():
    belt, roof, tang, seg = [], [], [], []

    def ROOF_X(s):
        return Spline([(-1.72, 0.528), (-1.35, 0.560), (-1.0, 0.572), (-0.45, 0.578), (-0.1, 0.565), (0.08, 0.545)])(s)

    ROOF_Z = Spline([(-1.72, 1.326), (-1.35, 1.355), (-0.9, 1.374), (-0.45, 1.378), (0.08, 1.348)])
    n1, n2, n3 = 50, 50, 50
    for i in range(n1):
        w = i / n1
        belt.append(cowl(w))
        roof.append((0.19 - 0.11 * w ** 2.4, 0.545 * w, 1.372 - 0.024 * w * w))
        tang.append((-1.0, 0.0, 0.13))
        seg.append(0)
    bk = [S_COWL, -0.30, -1.20, -1.98]
    rk = [0.08, -0.31, -1.12, -1.70]
    for j in range(3):
        for i in range(n2):
            t = i / n2
            sb, sr = lerp(bk[j], bk[j + 1], t), lerp(rk[j], rk[j + 1], t)
            u = U_COWL if (j == 0 and i == 0) else LOWER.invert((1, 2), V(sb, 0, Z_TOP(sb)), urange=(F_LEN * 0.6, U_MAX - R_LEN * 0.4))[0]
            belt.append(sxz(edge(u)))
            roof.append((sr, ROOF_X(sr), ROOF_Z(sr)))
            tang.append((0.0, -1.0, 0.2))
            seg.append(1)
    u_r = LOWER.invert((1, 2), V(bk[3], 0, Z_TOP(bk[3])), urange=(F_LEN, U_MAX))[0]
    for i in range(n3 + 1):
        t = i / n3
        belt.append(sxz(edge(lerp(u_r, U_MAX, t))))
        w = 1 - t
        roof.append((-1.775 + 0.075 * w ** 4, 0.528 * w, 1.352 - 0.026 * w ** 2))
        tang.append((1.0, 0.0, 0.08))
        seg.append(2)

    def smooth(arr, centers, rad, it):
        arr = [list(p) for p in arr]
        for _ in range(it):
            new = [p[:] for p in arr]
            for c in centers:
                for i in range(max(1, c - rad), min(len(arr) - 1, c + rad)):
                    f = 0.5
                    for k in range(3):
                        new[i][k] = arr[i][k] * (1 - f) + f * (arr[i - 1][k] + arr[i + 1][k]) / 2
            arr = new
        return arr

    c1, c2 = n1, n1 + 3 * n2
    belt = smooth(belt, [c1, c2], 9, 40)
    roof = smooth(roof, [c1, c2], 14, 90)
    tang = smooth(tang, [c1, c2], 22, 250)
    return belt, roof, tang, c1, c2


BELT, ROOF, TANG, C1, C2 = build_loops()
NL = len(BELT)
PARC = [0.0]
for i in range(1, NL):
    PARC.append(PARC[-1] + math.dist(BELT[i - 1], BELT[i]))
P_MAX = PARC[-1]
PA, PD = PARC[C1], PARC[C2]


def interp(arr, fi):
    """Catmull-Rom over dense loop, mirrored at the two centre ends"""
    n = len(arr)

    def at(i):
        if i < 0:
            q = arr[-i]
            return (q[0], -q[1], q[2])
        if i >= n:
            q = arr[2 * (n - 1) - i]
            return (q[0], -q[1], q[2])
        return arr[i]
    i = int(math.floor(fi))
    i = max(0, min(n - 2, i))
    t = fi - i
    p0, p1, p2, p3 = at(i - 1), at(i), at(i + 1), at(i + 2)
    return Vector([0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t ** 3) for k in range(3)])


def p_index(p):
    import bisect
    if p < 0:
        return 0.0
    if p >= P_MAX:
        return NL - 1.0
    i = bisect.bisect_right(PARC, p) - 1
    return i + (p - PARC[i]) / (PARC[i + 1] - PARC[i] + 1e-12)


def green(p, t):
    if p < 0:
        return mirror_x(green(-p, t))
    if p > P_MAX:
        return mirror_x(green(2 * P_MAX - p, t))
    fi = p_index(p)
    B, R, T = interp(BELT, fi), interp(ROOF, fi), interp(TANG, fi)
    T.normalize()
    out = Vector((-T.x, -T.y, 0))
    d = R - B
    P1 = B + d * 0.36 + out * 0.030
    P2 = R - T * 0.100
    u = 1 - t
    q = B * u ** 3 + P1 * 3 * u * u * t + P2 * 3 * u * t * t + R * t ** 3
    return V(q.x, q.y, q.z)


GREEN = Surf(green, (0, P_MAX), (0, 1), lambda p: Vector((p.x, p.y * 0.6, 0.3)), res=(240, 40))

ROOF_C = Spline([(-1.775, 1.352), (-1.45, 1.392), (-1.0, 1.414), (-0.5, 1.422), (-0.1, 1.408), (0.19, 1.372)])


def roof_fn(w, a):
    if w < 0:
        return mirror_x(roof_fn(-w, a))
    front = lambda q: interp(ROOF, q * C1)
    rear = lambda q: interp(ROOF, NL - 1 - q * (NL - 1 - C2))
    side = lambda q: interp(ROOF, lerp(C1, C2, q))
    cs = lambda q: lerp(ROOF[0][0], ROOF[-1][0], q)
    f, r, sd = front(w), rear(w), side(a)
    s0 = cs(a)
    ce = Vector((s0, 0, ROOF_C(s0)))
    c00, c10, c01, c11 = front(0), front(1), rear(0), rear(1)
    h = w * w
    q = (1 - a) * f + a * r + h * sd + (1 - h) * ce - ((1 - h) * (1 - a) * c00 + h * (1 - a) * c10 + (1 - h) * a * c01 + h * a * c11)
    return V(q.x, q.y, q.z)


ROOFS = Surf(roof_fn, (0, 1), (0, 1), lambda p: Vector((0, 0, 1)), res=(40, 60))

G_SIDE = (PA - 0.3, PD + 0.22)


def GP(s, z):
    return GREEN.invert((1, 2), V(s, 0, z), urange=G_SIDE)


def Gpoly(pts, step=0.05):
    out = []
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        k = max(1, int(math.dist(a, b) / step))
        out += [GP(lerp(a[0], b[0], j / k), lerp(a[1], b[1], j / k)) for j in range(k)]
    return out


_apil = [green(PA, i / 40) for i in range(41)]
A_PILLAR = Spline([(p.z, -p.y) for p in _apil])          # s of the screen/side corner at height z


def apillar(z, m):
    return (A_PILLAR(z) - m, z)


# daylight opening, side view (s, z)
DLO = [apillar(z, 0.04) for z in (0.93, 0.99, 1.07, 1.15, 1.22, 1.29)] + [(-0.15, 1.322), (-0.55, 1.335), (-0.95, 1.332), (-1.28, 1.318),
       (-1.48, 1.295), (-1.60, 1.255), (-1.69, 1.165), (-1.785, 1.060), (-1.77, 1.032), (-1.70, 1.024), (-1.40, 1.006), (-0.9, 0.986), (-0.3, 0.961), (0.3, 0.937), (0.72, 0.921)]
WIN_F = [apillar(z, 0.085) for z in (0.945, 1.02, 1.09, 1.16, 1.22, 1.265)] + [(-0.10, 1.292), (-0.225, 1.296), (-0.198, 0.975), (0.3, 0.955)]
WIN_R = [(-0.30, 0.978), (-0.345, 1.302), (-0.6, 1.308), (-0.875, 1.306), (-0.93, 1.27), (-1.03, 1.12), (-1.105, 1.003), (-0.7, 0.993)]
WIN_Q = [(-1.19, 1.012), (-1.085, 1.17), (-1.005, 1.295), (-1.25, 1.292), (-1.45, 1.272), (-1.565, 1.235), (-1.73, 1.062), (-1.70, 1.043), (-1.45, 1.028)]
FRAME_F = [(0.90, 0.86), (-0.285, 0.86), (-0.285, 1.41)] + [apillar(z, -0.012) for z in (1.33, 1.25, 1.15, 1.05, 0.95)]


def build_green(acc, lod):
    P = lambda mat, off=0.0, obj="body": [(obj, mat, off, False)]
    ws = [(-0.05, 0.06), (PA * 0.6, 0.062), (PA - 0.085, 0.085), (PA - 0.07, 0.5), (PA - 0.055, 0.90), (PA - 0.11, 0.935), (PA * 0.5, 0.945), (-0.05, 0.945)]
    rw = [(P_MAX + 0.05, 0.035), (PD + 0.10, 0.04), (PD + 0.03, 0.09), (PD + 0.0, 0.87), (PD + 0.06, 0.925), (P_MAX + 0.05, 0.935)]
    inset = lambda poly, d: [(x - d if x > 0 and x < P_MAX else x, y) for x, y in poly]
    winf, winr, winq = Gpoly(WIN_F), Gpoly(WIN_R), Gpoly(WIN_Q)
    regs = [(ws, P("car_glass", -0.004, "glass")),
            (rw, P("car_glass", -0.004, "glass")),
            (winf, P("car_glass", -0.012, "glass")),
            (winr, P("car_glass", -0.012, "glass")),
            (winq, P("car_glass", -0.012, "glass"))]
    # ceramic / rubber borders of the screens
    wso = [(-0.05, 0.03), (PA - 0.05, 0.05), (PA - 0.035, 0.5), (PA - 0.02, 0.925), (PA - 0.09, 0.97), (-0.05, 0.975)]
    rwo = [(P_MAX + 0.05, 0.012), (PD + 0.08, 0.018), (PD + 0.0, 0.07), (PD - 0.03, 0.885), (PD + 0.04, 0.955), (P_MAX + 0.05, 0.965)]
    regs += [(wso, P("car_black", 0.002)), (rwo, P("car_black", 0.002))]
    lines = []
    if not lod:
        dlo_in = [(s - 0.0, z) for s, z in DLO]
        regs.append((strip_poly(Gpoly(dlo_in) + [GP(*DLO[0])], 0.0125), P("car_chrome", 0.004)))
    regs.append((Gpoly(DLO), P("car_gloss", -0.003)))
    if not lod:
        regs.append((strip_poly([GP(*apillar(z, 0.006)) for z in (0.93, 1.02, 1.11, 1.19, 1.26, 1.32)], 0.006), P("car_black", -0.006)))
        regs.append((strip_poly([GP(s, z) for s, z in [(-0.282, 1.362), (-0.75, 1.364), (-1.13, 1.346), (-1.19, 1.32)]], 0.006), P("car_black", -0.006)))
    regs.append((lambda u, v: True, P("car_paint")))

    def remap(obj, p):
        if p.x > 0.5 and obj in ("body", "glass") and in_poly((-p.y, p.z), FRAME_F) and -p.y < 0.9:
            return "door_FL" if obj == "body" else "door_FL_glass"
        return obj

    mesh_surface(acc, GREEN, [(0, 0), (P_MAX, 0), (P_MAX, 1), (0, 1)], regs, 0.20 if lod else 0.032, scale=(1, 0.52), remap=remap, lines=lines + [[GP(-0.285, z) for z in (0.95, 1.05, 1.15, 1.25, 1.33, 1.375)], [GP(*apillar(z, -0.012)) for z in (0.93, 0.99, 1.05, 1.10, 1.15, 1.20, 1.25, 1.30, 1.33)]])
    mesh_surface(acc, ROOFS, [(0, 0), (1, 0), (1, 1), (0, 1)], [(lambda u, v: True, P("car_paint"))], 0.3 if lod else 0.055, scale=(0.6, 1.9))
    if lod:
        return
    # inner skin: headliner and pillar trims
    holes = [(q, None) for q in (ws, rw, winf, winr, winq)]
    holes.append((lambda u, v: v > 0.87, [("interior", "car_headliner", -0.04, True)]))
    holes.append((lambda u, v: True, [("interior", "car_pillar", -0.04, True)]))
    mesh_surface(acc, GREEN, [(0, 0.012), (P_MAX, 0.012), (P_MAX, 1), (0, 1)], holes, 0.075, scale=(1, 0.52), rims=[(i, -0.034, "car_black") for i in range(5)], remap=lambda o, p: "door_FL" if (p.x > 0.5 and in_poly((-p.y, p.z), FRAME_F) and o == "interior") else o)
    mesh_surface(acc, ROOFS, [(0, 0), (1, 0), (1, 1), (0, 1)], [(lambda u, v: True, [("interior", "car_headliner", -0.035, True)])], 0.11, scale=(0.6, 1.9))
    # roof-edge rail hides the seam between side and roof trim
    edge_path = [green(lerp(0, P_MAX, i / 80), 1.0) + Vector((0, 0, -0.045)) for i in range(81)]
    full = edge_path + [mirror_x(p) for p in edge_path[::-1]][1:-1]
    sweep(acc, "interior", "car_pillar", full, 0.011, seg=8, closed=True)


def build_door_cards(acc):
    """inner trim from the window sill down to the floor: ledge, card, fabric insert, armrest, sill"""
    ss = sorted({0.875, -0.25, -0.27, 0.45, 0.42, -0.12, -0.15, -0.42, -0.45, -0.88, -0.91, -1.25, -1.96}
                | {lerp(0.875, -1.96, i / 56) for i in range(57)} | {RA + (ARCH + 0.03) * math.cos(math.pi * i / 14) for i in range(15)}, reverse=True)
    prof = []
    for s in ss:
        e = edge(LP(("S", s, 0.8))[0])
        xb, zb = e.x, e.z
        rest = (-0.12 <= s <= 0.42) or (-0.88 <= s <= -0.45)
        ax = 0.675 if rest else 0.742
        pts = [(xb - 0.002, zb - 0.002), (xb - 0.058, zb + 0.004), (xb - 0.070, zb - 0.028), (0.748, 0.86), (0.736, 0.83), (0.732, 0.69),
               (0.742, 0.665), (ax, 0.655), (ax, 0.615), (0.748, 0.59), (0.752, 0.42), (0.71, 0.40), (0.715, 0.33), (0.66, 0.30)]
        lo = 0.0
        if abs(s - RA) < ARCH + 0.03:
            lo = RT + math.sqrt((ARCH + 0.03) ** 2 - (s - RA) ** 2)
        prof.append([(min(x, xb - 0.002), min(max(z, lo), zb + 0.004)) for x, z in pts])
    mats = ["car_black", "car_black", "car_pillar", "car_interior", "car_fabric", "car_interior", "car_interior", "car_black", "car_interior", "car_interior", "car_black", "car_black", "car_black"]
    for sg in (1, -1):
        for j, mat in enumerate(mats):
            for i in range(len(ss) - 1):
                q = [V(ss[i], sg * prof[i][j][0], prof[i][j][1]), V(ss[i], sg * prof[i][j + 1][0], prof[i][j + 1][1]),
                     V(ss[i + 1], sg * prof[i + 1][j + 1][0], prof[i + 1][j + 1][1]), V(ss[i + 1], sg * prof[i + 1][j][0], prof[i + 1][j][1])]
                obj = "door_FL" if (sg > 0 and -0.262 < (ss[i] + ss[i + 1]) / 2 < 0.875) else "interior"
                dx, dz = prof[i][j + 1][0] - prof[i][j][0], prof[i][j + 1][1] - prof[i][j][1]
                want = Vector((sg * (dz if abs(dz) + abs(dx) > 0 else -1), 0, -dx))   # left of a downward profile = into the cabin
                for a, b, c in ((0, 1, 2), (0, 2, 3)):
                    n = (q[b] - q[a]).cross(q[c] - q[a])
                    if n.length < 1e-9:
                        continue
                    n.normalize()
                    if n.dot(want) < 0:
                        n = -n
                    acc.tri(obj, mat, [q[a], q[b], q[c]], [n] * 3)
    superbox(acc, "interior", "car_interior_light", V(-0.30, 0, 1.372), (0.17, 0.11, 0.018), power=4, seg=16, rings=6)   # dome lamp
    # door pulls, release levers and speakers
    for sg in (1, -1):
        for s0, obj in ((0.20, "door_FL" if sg > 0 else "interior"), (-0.66, "interior")):
            sweep(acc, obj, "car_interior_trim", [V(s0 + 0.09, sg * 0.725, 0.66), V(s0 + 0.02, sg * 0.690, 0.705), V(s0 - 0.08, sg * 0.690, 0.705), V(s0 - 0.13, sg * 0.725, 0.675)], 0.014, seg=8)
            superbox(acc, obj, "car_interior_trim", V(s0 + 0.22, sg * 0.728, 0.775), (0.014, 0.085, 0.030), power=3, seg=12, rings=6)
        for s0, obj in ((0.66, "door_FL" if sg > 0 else "interior"), (-0.60, "interior")):
            c = V(s0, sg * 0.744, 0.49)
            car_parts.cyl(acc, obj, "car_black", c, Vector((-sg, 0, 0)), 0.082, 0.012, seg=28)
            for r in (0.028, 0.050, 0.070):
                car_parts.torus(acc, obj, "car_interior_trim", c + Vector((-sg * 0.007, 0, 0)), Vector((-sg, 0, 0)), r, 0.0025, seg=28, sub=5)

    # door sills, visible with the door open
    for sg in (1, -1):
        for s0, s1 in ((0.875, -0.25), (-0.25, -0.93)):
            c = [V(s0, sg * 0.66, 0.30), V(s0, sg * 0.815, 0.285), V(s1, sg * 0.815, 0.285), V(s1, sg * 0.66, 0.30)]
            for t in ((0, 1, 2), (0, 2, 3)):
                acc.tri("body", "car_black", [c[k] for k in t], [Vector((0, 0, 1))] * 3)
        superbox(acc, "interior", "car_pillar", V(-0.262, sg * 0.748, 0.60), (0.035, 0.085, 0.54), power=4, seg=12, rings=8)
    # inner tailgate trim
    rows = []
    for k in range(13):
        x = lerp(-0.60, 0.60, k / 12)
        rows.append([V(surf_pt(("R", max(0.001, abs(x)), z)).y * -1 + 0.055, x, z) for z in (0.66, 0.80, 0.92, 1.0)])
    for r0, r1 in zip(rows, rows[1:]):
        for j in range(3):
            for t in ((r0[j], r1[j], r1[j + 1]), (r0[j], r1[j + 1], r0[j + 1])):
                n = (t[1] - t[0]).cross(t[2] - t[0]).normalized()
                if n.y > 0:
                    n = -n
                acc.tri("interior", "car_pillar", list(t), [n] * 3)


# ------------------------------------------------------------------ assembly
MATS = {
    # name: (linear rgb, metallic, roughness, extra)
    "car_paint": ((0.012, 0.034, 0.095), 0.62, 0.19, {"coat": 1.0}),
    "car_glass": ((0.012, 0.018, 0.020), 0.0, 0.015, {"alpha": 0.48}),
    "car_chrome": ((0.72, 0.74, 0.76), 1.0, 0.12, {}),
    "car_black": ((0.008, 0.008, 0.009), 0.0, 0.55, {}),
    "car_gloss": ((0.004, 0.004, 0.005), 0.0, 0.22, {}),
    "car_trim": ((0.016, 0.017, 0.019), 0.2, 0.34, {}),
    "car_rubber": ((0.012, 0.012, 0.012), 0.0, 0.82, {}),
    "car_rim": ((0.44, 0.46, 0.49), 0.88, 0.36, {}),
    "car_rim_dark": ((0.08, 0.08, 0.085), 0.8, 0.5, {}),
    "car_disc": ((0.09, 0.09, 0.095), 0.95, 0.42, {}),
    "car_interior": ((0.062, 0.066, 0.074), 0.0, 0.72, {}),
    "car_interior_trim": ((0.2, 0.21, 0.22), 0.5, 0.38, {}),
    "car_interior_light": ((0.23, 0.22, 0.20), 0.0, 0.9, {}),
    "car_fabric": ((0.075, 0.088, 0.12), 0.0, 0.95, {}),
    "car_headliner": ((1, 1, 1), 0.0, 0.9, {"tex": "car_headliner.png"}),
    "car_pillar": ((1, 1, 1), 0.0, 0.85, {"tex": "car_pillar.png"}),
    "car_headlight": ((0.68, 0.70, 0.74), 1.0, 0.09, {}),
    "car_fog": ((.014,.016,.018), .44, .22, {}),
    "car_lamp_back": ((0.20, 0.215, 0.23), 1.0, 0.16, {}),
    "car_lens": ((0.55, 0.62, 0.68), 0.6, 0.05, {"coat": 1.0}),
    "car_lamp_glass": ((0.75, 0.80, 0.85), 0.0, 0.01, {"alpha": 0.05}),
    "car_taillight": ((0.17, 0.002, 0.003), 0.15, 0.07, {"coat": 1.0}),
    "car_reverse": ((0.30, 0.31, 0.33), 0.85, 0.22, {"coat": 1.0}),
    "car_indicator": ((0.56, 0.58, 0.60), 0.9, 0.12, {"coat": 1.0}),
    "car_indicator_rear": ((0.33, 0.31, 0.30), 0.85, 0.22, {"coat": 1.0}),
    "car_dial": ((0.01, 0.01, 0.012), 0.0, 0.35, {}),
    "car_dial_mark": ((0.75, 0.75, 0.72), 0.0, 0.5, {"emit": 0.15}),
    "car_needle": ((0.6, 0.02, 0.01), 0.0, 0.4, {"emit": 0.3}),
    "car_plate": ((1, 1, 1), 0.0, 0.35, {"tex": "car_plate.png"}),
    "car_slat": ((0.095, 0.102, 0.112), 0.55, 0.30, {}),
    "car_amber": ((0.62, 0.16, 0.006), 0.35, 0.14, {"coat": 1.0}),
    "car_toy": ((0.62, 0.55, 0.38), 0.0, 0.95, {}),
}


def make_materials():
    out = {}
    for name, (col, met, rough, ex) in MATS.items():
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (*col, 1)
        b.inputs["Metallic"].default_value = met
        b.inputs["Roughness"].default_value = rough
        if ex.get("coat"):
            b.inputs["Coat Weight"].default_value = ex["coat"]
            b.inputs["Coat Roughness"].default_value = 0.03
        if "alpha" in ex:
            b.inputs["Alpha"].default_value = ex["alpha"]
            m.surface_render_method = "BLENDED"
        if ex.get("emit"):
            b.inputs["Emission Color"].default_value = (*col, 1)
            b.inputs["Emission Strength"].default_value = ex["emit"]
        if ex.get("tex"):
            t = m.node_tree.nodes.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(os.path.join(HERE, ex["tex"]))
            t.image.pack()
            m.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
        m.use_backface_culling = False
        out[name] = m
    return out


def to_object(name, data, mats, origin=Vector((0, 0, 0)), rot=None):
    me = bpy.data.meshes.new(name)
    R = rot or Matrix.Identity(3)
    Ri = R.inverted()
    verts = [Ri @ (v - origin) for v in data["v"]]
    normals = [Ri @ n for n in data["n"]]
    # merge identical positions so the file stays small (normals remain per corner)
    idx, uniq, remap = {}, [], []
    for v in verts:
        k = (round(v.x, 5), round(v.y, 5), round(v.z, 5))
        if k not in idx:
            idx[k] = len(uniq)
            uniq.append(v)
        remap.append(idx[k])
    faces, fm, ln, uvs, seen = [], [], [], [], set()
    used = []
    for (a, b, c), m in zip(data["f"], data["m"]):
        f = (remap[a], remap[b], remap[c])
        key = tuple(sorted(f))
        if len(set(f)) < 3 or key in seen:
            continue
        seen.add(key)
        if m not in used:
            used.append(m)
        faces.append(f)
        fm.append(used.index(m))
        ln += [normals[a], normals[b], normals[c]]
        if m in ("car_headliner", "car_pillar"):
            uvs += [((data["v"][i].y + data["v"][i].x * 0.3) * 9, (data["v"][i].z + data["v"][i].x * 0.7) * 9) for i in (a, b, c)]
        else:
            uvs += [data["uv"][a], data["uv"][b], data["uv"][c]]
    me.from_pydata(uniq, [], faces)
    for m in used:
        me.materials.append(mats[m])
    me.polygons.foreach_set("material_index", fm)
    me.polygons.foreach_set("use_smooth", [True] * len(faces))
    if {"car_plate", "car_headliner", "car_pillar"} & set(used):
        uvl = me.uv_layers.new(name="UVMap")
        uvl.data.foreach_set("uv", [c for uv in uvs for c in uv])
    me.update()
    me.normals_split_custom_set([tuple(n.normalized()) for n in ln])
    ob = bpy.data.objects.new(name, me)
    ob.location = origin
    if rot:
        ob.rotation_euler = R.to_euler()
    bpy.context.collection.objects.link(ob)
    return ob


def build(lod=False):
    global LOD
    LOD = lod
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials()
    acc = Acc()
    build_lower(acc, lod)
    build_hood(acc, lod)
    build_green(acc, lod)
    if not lod:
        build_door_cards(acc)
    car_parts.build(sys.modules[__name__], acc, lod)

    hinge = V(0.88, 0.845, 0.0)
    sw_c, sw_rot = car_parts.STEER_C, car_parts.STEER_ROT
    objs = {}
    order = ["body", "glass", "interior", "door_FL", "steering_wheel", "lights_head", "lights_tail", "lights_brake", "lights_reverse", "blinker_L", "blinker_R", "plate"]
    for name in order:
        d = acc.o.get(name)
        if not d:
            continue
        if name == "door_FL":
            objs[name] = to_object(name, d, mats, hinge)
        elif name == "steering_wheel":
            objs[name] = to_object(name, d, mats, sw_c, sw_rot)
        else:
            objs[name] = to_object(name, d, mats)
    if "door_FL_glass" in acc.o:
        g = to_object("door_FL_glass", acc.o["door_FL_glass"], mats, hinge)
        g.parent = objs["door_FL"]
        g.location = (0, 0, 0)
    # wheels
    for name, s, x in (("wheel_FL", FA, TF), ("wheel_FR", FA, -TF), ("wheel_RL", RA, TR), ("wheel_RR", RA, -TR)):
        w = Acc()
        car_parts.wheel(w, "w", 1 if x > 0 else -1, lod)
        o = to_object(name, w.o["w"], mats)
        o.location = V(s, x, RT)
    tris = {o.name: len(o.data.polygons) for o in bpy.context.collection.objects if o.type == "MESH"}
    out = os.path.join(ROOT, "game", "assets", "car_lod1.glb" if lod else "car.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True, export_normals=True,
                              export_apply=False, export_animations=False, export_cameras=False, export_lights=False)
    print("TRIS", "lod1" if lod else "hero", sum(tris.values()), tris)
    print("SIZE", out, os.path.getsize(out))


if __name__ == "__main__":
    build(False)
    build(True)

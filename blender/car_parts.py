"""Details for car.py: wheels, lamps, trim, mirrors, rails, underbody, interior."""
import math
from mathutils import Vector, Matrix
from mathutils.geometry import delaunay_2d_cdt
from car_geom import *  # noqa

X = Vector((1, 0, 0))
UP = Vector((0, 0, 1))
STEER_C = V(0.375, 0.37, 0.855)
STEER_ROT = Matrix.Rotation(math.radians(22), 3, "X")    # local -Y (three.js +Z) = column axis


def rot_x(deg):
    return Matrix.Rotation(math.radians(deg), 3, "X")


def torus(acc, obj, mat, center, axis, R, r, seg=32, sub=8):
    prof = [(R + r * math.cos(2 * math.pi * k / sub + math.pi), r * math.sin(2 * math.pi * k / sub + math.pi)) for k in range(sub + 1)]
    revolve(acc, obj, mat, center, axis, prof, seg=seg, crease=60)


def cyl(acc, obj, mat, center, axis, r, h, seg=20, bevel=0.004):
    b = min(bevel, r * 0.4, h * 0.4)
    revolve(acc, obj, mat, center, axis, [(0.0, -h / 2), (r - b, -h / 2), (r, -h / 2 + b), (r, h / 2 - b), (r - b, h / 2), (0.0, h / 2)], seg=seg)


def box(acc, obj, mat, s, x, z, sx, sy, sz, power=8, rot=None, seg=16, rings=8):
    """size: across, along, up"""
    superbox(acc, obj, mat, V(s, x, z), (sx, sy, sz), power=power, rot=rot, seg=seg, rings=rings)


# ------------------------------------------------------------------ wheels
def wheel(acc, obj, side, lod):
    O = Vector((0, 0, 0))
    ax = Vector((side, 0, 0))
    e1 = Vector((0, 1, 0))
    e2 = ax.cross(e1)
    seg = 30 if lod else 108
    # tyre with circumferential grooves and lateral sipes
    prof = [(0.214, -0.082), (0.236, -0.098), (0.262, -0.1035), (0.290, -0.101), (0.306, -0.092), (0.3135, -0.080)]
    if lod:
        prof += [(0.316, -0.06), (0.316, 0.06)]
    else:
        for g in (-0.046, -0.016, 0.016, 0.046):
            prof += [(0.3155, g - 0.007), (0.3075, g - 0.004), (0.3075, g + 0.004), (0.3155, g + 0.007)]
    prof += [(0.3135, 0.080), (0.306, 0.092), (0.290, 0.101), (0.272, 0.1035), (0.268, 0.1062), (0.246, 0.1052), (0.242, 0.0995), (0.228, 0.094), (0.216, 0.090)]
    rows = []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        d = e1 * math.cos(a) + e2 * math.sin(a)
        row = []
        for r, h in prof:
            rr = r
            if not lod and r > 0.311 and abs(h) < 0.064:
                if (k + int((h + 0.1) * 70)) % 4 == 0:
                    rr = r - 0.003
            row.append(d * rr + ax * h)
        rows.append(row)
    add_grid(acc, obj, "car_rubber", rows, closed_v=True, crease=35, flip=(side > 0))
    fix_radial(acc, obj, len(rows) * (len(prof) - 1) * 2, O, 0.265)
    revolve(acc, obj, "car_rim", O, ax, [(0.203, 0.082), (0.214, 0.087), (0.218, 0.095), (0.212, 0.100), (0.204, 0.096)], seg=28 if lod else 72)
    revolve(acc, obj, "car_rim_dark", O, ax, [(0.203, 0.082), (0.185, 0.03), (0.182, -0.085)], seg=20 if lod else 48)
    revolve(acc, obj, "car_rim_dark", O, ax, [(0.182, -0.085), (0.215, -0.088), (0.214, -0.078)], seg=20 if lod else 48)
    wheel_face(acc, obj, ax, lod)
    revolve(acc, obj, "car_rubber", O, ax, [(0.198, 0.060), (0.10, 0.061), (0.0, 0.061)], seg=18 if lod else 40)
    for h in (-0.010, 0.014):
        revolve(acc, obj, "car_disc", ax * h, ax, [(0.070, -0.006), (0.132, -0.006), (0.132, 0.006), (0.070, 0.006)], seg=20 if lod else 48)
    cyl(acc, obj, "car_disc", ax * 0.02, ax, 0.075, 0.075, seg=12 if lod else 24)
    # large centre cap and the valve
    revolve(acc, obj, "car_rim", O, ax, [(0.066, 0.0845), (0.064, 0.0905), (0.056, 0.0930), (0.032, 0.0947), (0.0, 0.095)], seg=16 if lod else 40)
    if lod:
        return
    torus(acc, obj, "car_rim_dark", ax * 0.0878, ax, 0.0668, 0.0016, seg=40, sub=5)
    for k in range(4):
        torus(acc, obj, "car_rim_dark", ax * 0.0955 + Vector((0, (k - 1.5) * 0.0118, 0)), ax, 0.0080, 0.0011, seg=14, sub=5)
    cyl(acc, obj, "car_rubber", (e1 * math.cos(0.349) + e2 * math.sin(0.349)) * 0.19 + ax * 0.090, ax, 0.005, 0.024, seg=8)


def wheel_face(acc, obj, ax, lod):
    """full silver face with nine long slots, wider towards the rim"""
    e1 = Vector((0, 1, 0))
    e2 = ax.cross(e1)
    dish = Spline([(0.0, 0.083), (0.045, 0.083), (0.065, 0.084), (0.11, 0.089), (0.16, 0.0915), (0.19, 0.091), (0.205, 0.092)])
    pol = lambda r, a: (r * math.cos(a), r * math.sin(a))
    P3 = lambda p, h=0.0: (e1 * p[0] + e2 * p[1]) + ax * (dish(math.hypot(*p)) - h)
    n_o = 42 if lod else 112
    verts, edges, holes = [], [], []

    def loop(pts):
        b = len(verts)
        verts.extend(Vector(p) for p in pts)
        edges.extend((b + i, b + (i + 1) % len(pts)) for i in range(len(pts)))
    loop([pol(0.205, 2 * math.pi * i / n_o) for i in range(n_o)])
    for k in range(9):
        a = 2 * math.pi * k / 9
        # (radius, half width in metres) of one slot
        half = ((0.087, 0.0086), (0.105, 0.0130), (0.140, 0.0198), (0.168, 0.0222))
        key = [(r, -w / r) for r, w in half] + [(0.180, -0.062), (0.183, 0.0), (0.180, 0.062)] + [(r, w / r) for r, w in half[::-1]] + [(0.082, 0.0)]
        pts = []
        sub_ = 1 if lod else 3
        for i in range(len(key)):                      # Catmull-Rom for rounded openings
            q = [Vector(pol(key[(i + j - 1) % len(key)][0], a + key[(i + j - 1) % len(key)][1])) for j in range(4)]
            for m in range(sub_):
                t = m / sub_
                pts.append(tuple(0.5 * ((2 * q[1]) + (-q[0] + q[2]) * t + (2 * q[0] - 5 * q[1] + 4 * q[2] - q[3]) * t * t + (-q[0] + 3 * q[1] - 3 * q[2] + q[3]) * t ** 3)))
        holes.append(pts)
        loop(pts)
    if not lod:
        for r, m in ((0.045, 24), (0.064, 36), (0.090, 49), (0.125, 63), (0.150, 70), (0.188, 98)):
            for i in range(m):
                p = pol(r, 2 * math.pi * i / m)
                if not any(in_poly(p, h) for h in holes) and all((Vector(p) - v).length > 0.006 for v in verts):
                    verts.append(Vector(p))
    res = delaunay_2d_cdt(verts, edges, [], 0, 1e-6)
    cv = res[0]

    def nrm(p):
        r = max(1e-5, math.hypot(*p))
        slope = (dish(r + 1e-3) - dish(r - 1e-3)) / 2e-3
        radial = (e1 * p[0] + e2 * p[1]) / r
        return (ax - radial * slope).normalized()
    for f in res[2]:
        c = sum((cv[i] for i in f), Vector((0, 0))) / 3
        if c.length > 0.205 or any(in_poly(c, h) for h in holes):
            continue
        acc.tri(obj, "car_rim", [P3(cv[i]) for i in f], [nrm(cv[i]) for i in f])
    for h in holes:
        c = Vector((sum(p[0] for p in h) / len(h), sum(p[1] for p in h) / len(h)))
        for i, a in enumerate(h):
            b = h[(i + 1) % len(h)]
            q = [P3(a), P3(b), P3(b, 0.028), P3(a, 0.028)]
            for t in ((0, 1, 2), (0, 2, 3)):
                p = [q[j] for j in t]
                nw = (p[1] - p[0]).cross(p[2] - p[0])
                if nw.length < 1e-10:
                    continue
                nw.normalize()
                mid = (Vector(a) + Vector(b)) / 2
                inward = e1 * (c.x - mid.x) + e2 * (c.y - mid.y)
                if nw.dot(inward) < 0:
                    nw = -nw
                acc.tri(obj, "car_rim_dark", p, [nw] * 3)


def fix_out(acc, obj, start, centers):
    o = acc.obj(obj)
    score = 0
    for fi in range(start, len(o["f"])):
        i = o["f"][fi][0]
        p = o["v"][i]
        c = min(centers, key=lambda q: (q - p).length_squared)
        score += 1 if o["n"][i].dot(p - c) < 0 else -1
    if score > 0:
        flip_last(o, len(o["f"]) - start)


def fix_radial(acc, obj, nf, O, rm):
    """tyre: normals must point away from the circle of radius rm in the YZ plane"""
    o = acc.obj(obj)
    nf = min(nf, len(o["f"]))
    score = 0
    for fi in range(len(o["f"]) - nf, len(o["f"])):
        i = o["f"][fi][0]
        p = o["v"][i] - O
        r = Vector((0, p.y, p.z))
        c = r.normalized() * rm
        score += 1 if o["n"][i].dot(p - c) < 0 else -1
    if score > 0:
        flip_last(o, nf)


def caliper(acc, s, x):
    sg = 1 if x > 0 else -1
    c = V(s, x, 0.316)
    for i in range(7):
        a = math.radians(150 + i * 10) if s > 0 else math.radians(30 - i * 10)
        p = c + Vector((0.002 * sg, -math.cos(a) * 0.128, math.sin(a) * 0.128))
        superbox(acc, "body", "car_rim_dark", p, (0.072, 0.04, 0.05), power=5, rot=Matrix.Rotation(-(a - math.pi / 2) if s > 0 else -(a - math.pi / 2), 3, "X"), seg=10, rings=5)


# ------------------------------------------------------------------ exterior
def build(C, acc, lod):
    exterior(C, acc, lod)
    if lod:
        box(acc, "interior", "car_interior", -0.55, 0, 0.62, 1.45, 2.3, 0.55, power=6, seg=14, rings=6)
        return
    interior(C, acc)


def gpt(C, p, t, off=0.0):
    return C.GREEN.fn(p, t) + C.GREEN.normal(p, t) * off


def roof_point(C, s, x, off=0.0):
    u, v = C.ROOFS.invert((0, 1), V(s, x, 0))
    u = min(1, max(0, u))
    v = min(1, max(0, v))
    return C.ROOFS.fn(u, v) + UP * off


def interp_(x, pts):
    """piecewise linear, clamped"""
    if x <= pts[0][0]:
        return pts[0][1]
    for (a, b), (c, d) in zip(pts, pts[1:]):
        if x <= c:
            return lerp(b, d, (x - a) / (c - a))
    return pts[-1][1]


def rings_logo(acc, obj, center, normal, R, tube, lod=False):
    n = normal.normalized()
    side = UP.cross(n).normalized()
    for k in range(4):
        torus(acc, obj, "car_chrome", center + side * (k - 1.5) * R * 1.44, n, R, tube, seg=10 if lod else 30, sub=4 if lod else 7)


def plate(acc, center, normal, w=0.52, h=0.114):
    n = normal.normalized()
    right = UP.cross(n).normalized()       # viewer's right
    up = n.cross(right).normalized()
    c = [center + right * (a * w / 2) + up * (b * h / 2) + n * 0.004 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
    for t in ((0, 1, 2), (0, 2, 3)):
        acc.tri("plate", "car_plate", [c[i] for i in t], [n] * 3, [uv[i] for i in t])
    # backing
    prism(acc, "body", "car_black", [(-w / 2 - 0.006, -h / 2 - 0.006), (w / 2 + 0.006, -h / 2 - 0.006), (w / 2 + 0.006, h / 2 + 0.006), (-w / 2 - 0.006, h / 2 + 0.006)],
          lambda a, b, d: center + right * a + up * b + n * (d - 0.012), 0.014)


def text_mesh(acc, obj, mat, text, center, normal, size, depth=0.003):
    import bpy
    cu = bpy.data.curves.new("t", "FONT")
    cu.body = text
    cu.size = size
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.extrude = depth
    cu.resolution_u = 3
    cu.font = bpy.data.fonts.load("/System/Library/Fonts/Supplemental/Arial Bold.ttf", check_existing=True)
    ob = bpy.data.objects.new("t", cu)
    bpy.context.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    n = normal.normalized()
    right = UP.cross(n).normalized()
    up = n.cross(right).normalized()
    me.calc_loop_triangles()
    for lt in me.loop_triangles:
        p = [center + right * me.vertices[i].co.x + up * me.vertices[i].co.y + n * (me.vertices[i].co.z + depth) for i in lt.vertices]
        gn = (p[1] - p[0]).cross(p[2] - p[0])
        if gn.length > 1e-12:
            acc.tri(obj, mat, p, [gn.normalized()] * 3) if gn.dot(n) > -1e-9 else None
    bpy.data.objects.remove(ob)


def headlamp(C, acc, fx, sg, lod):
    """behind the clear cover, inner to outer: projector lens, main reflector with bulb, amber indicator"""
    def at(x, z, off):
        p = fx(C.surf_pt(("F", x, z), off))
        n = fx(C.surf_n(("F", x, z)))
        return p, (n + Vector((0, -2.2, 0))).normalized()
    n_seg = 12 if lod else 32
    blink = "blinker_L" if sg > 0 else "blinker_R"
    # projector
    p, n = at(0.513, 0.632, -0.046)
    revolve(acc, "body", "car_chrome", p, n, [(0.061, 0.027), (0.055, 0.031), (0.046, 0.010)], seg=n_seg)
    revolve(acc, "body", "car_rim", p, n, [(0.046, 0.010), (0.036, 0.006), (0.0, 0.004)], seg=n_seg)
    revolve(acc, "body", "car_lens", p, n, [(0.036, 0.008), (0.031, 0.022), (0.019, 0.032), (0.0, 0.036)], seg=n_seg)
    # reflector bowl with the bulb in the middle
    p, n = at(0.632, 0.638, -0.046)
    revolve(acc, "body", "car_chrome", p, n, [(0.063, 0.027), (0.057, 0.031), (0.052, 0.022)], seg=n_seg)
    revolve(acc, "lights_head", "car_headlight", p, n, [(0.052, 0.022), (0.040, 0.008), (0.022, 0.000), (0.0, -0.002)], seg=n_seg)
    if not lod:
        a1 = n.cross(Vector((0, 0, 1))).normalized(); a2 = n.cross(a1).normalized()
        for k in range(16):
            d = a1 * math.cos(k * math.tau / 16) + a2 * math.sin(k * math.tau / 16)
            sweep(acc, "body", "car_chrome", [p + d * r + n * h for r, h in ((0.019, 0.003), (0.033, 0.008), (0.048, 0.020))], 0.0016, seg=4)
    revolve(acc, "lights_head", "car_lens", p, n, [(0.015, 0.000), (0.013, 0.014), (0.007, 0.022), (0.0, 0.024)], seg=n_seg)
    # indicator: small chrome cup with an amber bulb
    p, n = at(0.752, 0.638, -0.040)
    revolve(acc, "body", "car_chrome", p, n, [(0.038, 0.020), (0.033, 0.024), (0.022, 0.004), (0.0, 0.002)], seg=n_seg)
    revolve(acc, blink, "car_amber", p, n, [(0.019, 0.005), (0.015, 0.020), (0.008, 0.027), (0.0, 0.029)], seg=n_seg)
    if lod:
        return
    brow = [fx(C.surf_pt(("F", x, z), -0.016)) for x, z in ((0.468, 0.678), (0.50, 0.690), (0.60, 0.696), (0.71, 0.699), (0.79, 0.694), (0.802, 0.66), (0.802, 0.60))]
    sweep(acc, "body", "car_chrome", brow, 0.0045, seg=6)
    low = [fx(C.surf_pt(("F", x, z), -0.020)) for x, z in ((0.432, 0.580), (0.52, 0.572), (0.62, 0.576), (0.72, 0.586), (0.79, 0.592))]
    sweep(acc, "body", "car_chrome", low, 0.007, seg=6)
    wall = [fx(C.surf_pt(("F", x, z), -0.024)) for x, z in ((0.705, 0.698), (0.694, 0.66), (0.694, 0.615), (0.706, 0.583))]
    sweep(acc, "body", "car_chrome", wall, 0.004, seg=6)


def round_path(pts, r, n=5):
    """open (x, z) polyline with rounded inner corners"""
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, p, b = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[i + 1])
        q0 = p + (a - p).normalized() * min(r, (a - p).length * 0.45)
        q1 = p + (b - p).normalized() * min(r, (b - p).length * 0.45)
        for k in range(n + 1):
            t = k / n
            out.append(tuple(q0 * (1 - t) ** 2 + p * 2 * t * (1 - t) + q1 * t * t))
    out.append(pts[-1])
    return out


def exterior(C, acc, lod):
    FA, RA = C.FA, C.RA
    # arch liners, closed at the inner side
    for axle in (FA, RA):
        for sg in (1, -1):
            seg = 8 if lod else 24
            rows = []
            for i in range(seg + 1):
                a = math.radians(-12 + 204 * i / seg)
                s = axle + (C.ARCH + 0.004) * math.cos(a)
                z = 0.316 + (C.ARCH + 0.004) * math.sin(a)
                xo = C.width(s, max(0.22, z)) - 0.032
                rows.append([V(s, sg * xo, z), V(s, sg * 0.54, z)])
            start = len(acc.obj("body")["f"])
            add_grid(acc, "body", "car_black", rows, crease=40)
            o = acc.obj("body")
            i0 = o["f"][start + (len(o["f"]) - start) // 2][0]
            if o["n"][i0].dot(V(axle, o["v"][i0].x, 0.316) - o["v"][i0]) < 0:
                flip_last(o, len(o["f"]) - start)
            wall = [rows[i][1] for i in range(seg + 1)]
            c = V(axle, sg * 0.54, 0.2)
            for i in range(seg):
                nn = Vector((sg, 0, 0))
                acc.tri("body", "car_black", [c, wall[i], wall[i + 1]], [nn] * 3)
    if not lod:
        for axle, t in ((FA, 0.764), (RA, 0.763)):
            for sg in (1, -1):
                caliper(acc, axle, sg * (t - 0.012))

    # grille: black horizontal slats, thin upright dividers, slim chrome frame, four rings
    nose = C.surf_pt
    def both(half):
        return [mirror_x(p) for p in half[::-1]][:-1] + half
    if not lod:
        gw = lambda z: interp_(z, ((0.546, 0.340), (0.563, 0.354), (0.648, 0.363), (0.675, 0.350)))
        for k in range(6):
            z = 0.5605 + k * 0.0207
            sweep(acc, "body", "car_slat", both([nose(("F", max(0.001, x), z), -0.011) for x in [gw(z) * i / 8 for i in range(9)]]), 0.0056, seg=6, squash=(1, 0.75))
        for k in range(-4, 5):
            x = 0.074 * k
            path = [nose(("F", max(0.001, abs(x)), z), -0.015) for z in (0.548, 0.61, 0.674)]
            sweep(acc, "body", "car_black", path if x >= 0 else [mirror_x(p) for p in path], 0.0026, seg=5)
    # frame: centre line of the chrome band between the two grille outlines
    ring = round_path([(0.001, 0.686), (0.350, 0.684), (0.372, 0.673), (0.372, 0.649), (0.3615, 0.559), (0.345, 0.5405), (0.215, 0.5385), (0.001, 0.537)], 0.020, 1 if lod else 5)
    path = [nose(("F", max(0.001, x), z), 0.003) for x, z in ring]
    path[0].x = path[-1].x = 0
    full = path + [mirror_x(p) for p in path[::-1]][1:-1]
    sweep(acc, "body", "car_chrome", full, 0.0088, seg=4 if lod else 10, closed=True, squash=(1.0, 1.0))
    fc = nose(("F", 0.001, 0.613), 0.010)
    fc.x = 0
    rings_logo(acc, "body", fc, Vector((0, -1, 0.10)), 0.0440, 0.0056, lod)

    # lower openings: side grilles with slats and fog lamps, centre grille with a satin U
    u_half = [nose(("F", max(0.001, x), z), 0.001) for x, z in round_path([(0.001, 0.222), (0.160, 0.2235), (0.290, 0.227), (0.338, 0.348)], 0.050, 1 if lod else 6)]
    u_half[0].x = 0
    sweep(acc, "body", "car_rim", both(u_half), 0.0068, seg=4 if lod else 10)
    for sg in (1, -1):
        fx = (lambda p: p) if sg > 0 else mirror_x
        if not lod:
            for z in (0.249, 0.273, 0.297, 0.320):
                x1 = interp_(z, ((0.224, 0.29), (0.268, 0.317), (0.340, 0.334)))
                path = [fx(nose(("F", lerp(0.001, x1, i / 6), z), -0.026)) for i in range(7)]
                sweep(acc, "body", "car_slat", path, 0.0058, seg=5, squash=(1, 0.7))
            for z in (0.268, 0.292, 0.318):
                x1 = interp_(z, ((0.243, 0.50), (0.268, 0.66), (0.298, 0.700), (0.350, 0.712)))
                path = [fx(nose(("F", lerp(0.368, x1, i / 8), z), -0.019)) for i in range(9)]
                sweep(acc, "body", "car_slat", path, 0.0056, seg=5, squash=(1, 0.7))
        c = fx(nose(("F", 0.628, 0.308), -0.008))
        n = fx(C.surf_n(("F", 0.618, 0.308)))
        revolve(acc, "body", "car_black", c, n, [(0.049, -0.014), (0.046, 0.008), (0.038, 0.010), (0.036, -0.004)], seg=12 if lod else 32)
        revolve(acc, "body", "car_fog", c, n, [(0.036, -0.002), (0.028, -0.008), (0.0, -0.010)], seg=12 if lod else 32)
        if not lod:
            revolve(acc, "body", "car_rim_dark", c, n, [(0.019, -0.001), (0.014, -0.006), (0.007, -0.008), (0.0, -0.008)], seg=24)
            revolve(acc, "body", "car_fog", c, n, [(0.007, -0.007), (0.005, -0.002), (0.0, 0.000)], seg=12)
            revolve(acc, "body", "car_fog", c, n, [(0.036, -0.002), (0.030, 0.005), (0.016, 0.010), (0.0, 0.011)], seg=32)
        headlamp(C, acc, fx, sg, lod)
    if not lod:
        # tow-eye cover on the passenger side, and the body-colour lip under the openings
        flap = round_path([(0.410, 0.400), (0.410, 0.378), (0.475, 0.378), (0.475, 0.422), (0.410, 0.422), (0.410, 0.400)], 0.012, 4)
        sweep(acc, "body", "car_black", [mirror_x(nose(("F", x, z), 0.0004)) for x, z in flap], 0.0022, seg=5)
        lip = [nose(("F", max(0.001, x), z), 0.001) for x, z in ((0.001, 0.205), (0.2, 0.206), (0.35, 0.212), (0.5, 0.219), (0.66, 0.240), (0.74, 0.262))]
        lip[0].x = 0
        sweep(acc, "body", "car_paint", both(lip), 0.010, seg=8, squash=(1.0, 0.8))
    # tail lamp optics: fine ribs across the lenses
    if not lod:
        for sg in (1, -1):
            fx = (lambda p: p) if sg > 0 else mirror_x
            def rib(z, x0, x1, obj, mat, off, r):
                sweep(acc, obj, mat, [fx(C.surf_pt(("R", lerp(x0, x1, i / 5), z), off)) for i in range(6)], r, seg=6)
            for x in (0.636, 0.700):
                p, n = fx(C.surf_pt(("R", x, 0.789), -0.012)), fx(C.surf_n(("R", x, 0.789)))
                ob, mat = ("lights_reverse", "car_reverse") if x < 0.66 else ("blinker_L" if sg > 0 else "blinker_R", "car_indicator_rear")
                revolve(acc, ob, "car_chrome", p, n, [(0.023, 0.008), (0.017, 0.001), (0.007, -0.001)], seg=20)
                revolve(acc, ob, mat, p, n, [(0.009, -0.001), (0.006, 0.006), (0.0, 0.008)], seg=12)
            for z in (0.748, 0.762, 0.776, 0.802, 0.816, 0.830):
                rib(z, 0.604, 0.730, "body", "car_rim", -0.011, 0.0011)

    # badges
    # bright strip on the top edge of the rear bumper
    if not lod:
        half = [C.surf_pt(("R", x, 0.557), 0.003) for x in (0.60, 0.50, 0.35, 0.2, 0.001)]
        sweep(acc, "body", "car_chrome", half + [mirror_x(p) for p in reversed(half)][1:], 0.011, seg=8, squash=(1, 0.8))
    # plates
    fp = C.surf_pt(("F", 0.001, 0.404), 0.016)
    fp.x = 0
    plate(acc, fp, Vector((0, -1, 0.02)))
    rp = C.surf_pt(("R", 0.001, 0.762), 0.014)
    rp.x = 0
    plate(acc, rp, Vector((0, 1, 0.09)))
    if not lod:
        for x, z, t, size in ((0.44, 0.665, "A4", 0.078), (-0.42, 0.665, "1.9 TDI", 0.054)):
            p = C.surf_pt(("R", abs(x), z), 0.001)
            n = C.surf_n(("R", abs(x), z))
            if x < 0:
                p, n = mirror_x(p), mirror_x(n)
            text_mesh(acc, "body", "car_chrome", t, p, n, size)

    mirrors(C, acc, lod)
    handles(C, acc, lod)
    roof_things(C, acc, lod)
    wipers(C, acc, lod)
    underbody(C, acc, lod)


def mirrors(C, acc, lod):
    for sg, obj in ((1, "door_FL"), (-1, "body")):
        c = V(0.700, sg * 0.848, 1.005)
        # housing: flat-bottomed shell, wider at the outer end, flat at the back where the glass sits
        def taper(p, sg=sg):
            q = p.copy()
            out = sg * q.x / 0.108                      # -1 inboard .. +1 tip
            if q.y > 0.020:
                q.y = 0.020 + (q.y - 0.020) * 0.08
            else:
                q.y *= 1.0 - 0.18 * max(0.0, -out)
                q.y += 0.019 * max(0.0, out) ** 2       # front face sweeps back to the tip
            if q.z > 0:
                q.z *= 1.0 - 0.22 * max(0.0, -out) + 0.06 * max(0.0, out) - 0.10 * out ** 4
            else:
                q.z = max(q.z * 0.92, -0.047) + 0.004 * max(0.0, -out)
            return q
        superbox(acc, obj, "car_paint", c, (0.220, 0.103, 0.109), power=3.0, seg=12 if lod else 34, rings=6 if lod else 20, taper=taper)
        if lod:
            continue
        superbox(acc, obj, "car_black", c + Vector((0, 0.018, -0.001)), (0.197, 0.011, 0.086), power=3.6, seg=28, rings=12)
        superbox(acc, obj, "car_chrome", c + Vector((0, 0.0240, -0.001)), (0.181, 0.004, 0.073), power=3.6, seg=28, rings=12)
        superbox(acc, obj, "car_black", c + Vector((-sg * 0.012, -0.006, -0.047)), (0.150, 0.092, 0.016), power=3.0, seg=24, rings=8)
        sweep(acc, obj, "car_black", [V(0.775, sg * 0.745, 0.928), V(0.745, sg * 0.785, 0.938), V(0.705, sg * 0.828, 0.958)], 0.036, seg=10, squash=(1.0, 0.55))


def handles(C, acc, lod):
    if lod:
        return
    for s, z, door in ((-0.060, 0.800, True), (-0.965, 0.818, False)):
        for sg in (1, -1):
            obj = "door_FL" if (door and sg > 0) else "body"
            u = C.LP(("S", s, z))[0]
            p = C.LOWER.fn(u, z)
            n = C.LOWER.normal(u, z)
            if sg < 0:
                p, n = mirror_x(p), mirror_x(n)
            ydir = Vector((0, 1, 0))
            zdir = n.cross(ydir).normalized()
            if zdir.z < 0:
                zdir = -zdir
            R = Matrix((n, ydir, zdir)).transposed()
            if R.determinant() < 0:
                R = Matrix((n, -ydir, zdir)).transposed()
            superbox(acc, obj, "car_black", p - n * 0.008, (0.022, 0.196, 0.078), power=3, rot=R, seg=28, rings=10)
            superbox(acc, obj, "car_paint", p + n * 0.013 + zdir * 0.010, (0.024, 0.150, 0.030), power=3.5, rot=R, seg=28, rings=10)
        if s > -0.5:
            p = C.surf_pt(("S", -0.20, 0.835), 0.002)
    # small S line plate at the end of each rear door strip
    for sg in (1, -1):
        p = C.surf_pt(("S", -0.945, 0.425), 0.008)
        superbox(acc, "body", "car_rim", mirror_x(p) if sg < 0 else p, (0.008, 0.074, 0.017), power=4, seg=16, rings=8)
    # fuel flap, right rear wing
    path = []
    for i in range(24):
        a = 2 * math.pi * i / 24
        ca, sa = math.cos(a), math.sin(a)
        ds = 0.082 * math.copysign(abs(ca) ** 0.6, ca)
        dz = 0.068 * math.copysign(abs(sa) ** 0.6, sa)
        path.append(mirror_x(C.surf_pt(("S", -1.60 + ds, 0.800 + dz), 0.0008)))
    sweep(acc, "body", "car_black", path, 0.0028, seg=5, closed=True)
    # side repeaters on the front wings
    for sg, obj in ((1, "blinker_L"), (-1, "blinker_R")):
        p = C.surf_pt(("S", 0.985, 0.715), 0.004)
        if sg < 0:
            p = mirror_x(p)
        superbox(acc, obj, "car_indicator_rear", p, (0.014, 0.068, 0.030), power=3, seg=16, rings=8)


def roof_things(C, acc, lod):
    # roof rails
    for sg in (1, -1):
        path = []
        n = 8 if lod else 26
        for i in range(n + 1):
            s = lerp(0.04, -1.62, i / n)
            x = 0.490 + 0.022 * math.sin(math.pi * i / n)
            lift = 0.031 * min(1.0, math.sin(math.pi * (0.015 + 0.97 * i / n)) * 3.2)
            p = roof_point(C, s, x, lift - 0.004)
            if sg < 0:
                p = mirror_x(p)
            path.append(p)
        sweep(acc, "body", "car_rim", path, 0.0150, seg=6 if lod else 12, squash=(1.15, 0.9))
        for i in (0, n):
            p = path[i]
            superbox(acc, "body", "car_black", p - Vector((0, 0, 0.006)), (0.048, 0.13, 0.028), power=3, seg=10 if lod else 16, rings=6)
    # roof spoiler lip over the tailgate glass
    rows = []
    n = 10 if lod else 30
    for i in range(-n, n + 1):
        w = abs(i) / n
        base = C.interp(C.ROOF, C.NL - 1 - w * (C.NL - 1 - C.C2) * 0.94)
        s, x, z = base.x, base.y * (1 if i >= 0 else -1), base.z
        L = 0.092 * (1 - 0.25 * w ** 4)
        rows.append([V(s + 0.035, x, z + 0.006), V(s - L * 0.55, x, z + 0.002), V(s - L, x, z - 0.010), V(s - L * 0.94, x, z - 0.028), V(s - 0.015, x, z - 0.040)])
    start = len(acc.obj("body")["f"])
    add_grid(acc, "body", "car_paint", rows, crease=50)
    o = acc.obj("body")
    up = sum(o["n"][o["f"][fi][0]].z for fi in range(start, len(o["f"])) if o["v"][o["f"][fi][0]].z > 1.33)
    if up < 0:
        flip_last(o, len(o["f"]) - start)
    box(acc, "lights_brake", "car_taillight", -1.862, 0, 1.336, 0.27, 0.008, 0.012, power=4, seg=12, rings=6)
    # aerial
    b = roof_point(C, -1.50, 0.0, 0.0)
    cyl(acc, "body", "car_black", b + Vector((0, 0, 0.008)), UP, 0.018, 0.028, seg=8)
    sweep(acc, "body", "car_black", [b, b + Vector((0, 0.10, 0.065)), b + Vector((0, 0.27, 0.16))], 0.0032, seg=5)


def wipers(C, acc, lod):
    if lod:
        return
    # cowl panel under the windscreen
    pts = [gpt(C, lerp(0, C.PA * 0.97, i / 16), 0.012, 0.004) for i in range(17)]
    pts = [mirror_x(p) for p in pts[::-1]] + pts[1:]
    sweep(acc, "body", "car_black", pts, 0.026, seg=8, squash=(1.0, 0.42), up=Vector((0, 0, 1)))

    def gp(p, t, off=0.016):
        v = gpt(C, abs(p), t, off)
        return v if p >= 0 else mirror_x(v)
    # two parked blades, driver's one longer
    for p0, p1, t0, t1 in ((0.46, -0.04, 0.038, 0.092), (-0.06, -0.50, 0.035, 0.098)):
        blade = [gp(lerp(p0, p1, i / 10), lerp(t0, t1, i / 10), 0.014) for i in range(11)]
        sweep(acc, "body", "car_black", blade, 0.0075, seg=6, squash=(1, 1.4))
        arm = [gp(p0 + 0.08, 0.02, 0.02), gp(lerp(p0, p1, 0.25), lerp(t0, t1, 0.25) - 0.012, 0.03), gp(lerp(p0, p1, 0.55), lerp(t0, t1, 0.55), 0.028)]
        sweep(acc, "body", "car_black", arm, 0.006, seg=6)
    # rear wiper
    pm = C.P_MAX
    wp = lambda x, t, off: mirror_x(gpt(C, pm - x, t, off))
    blade = [wp(lerp(0.04, 0.50, i / 10), 0.15 - 0.02 * i / 10, 0.018) for i in range(11)]
    sweep(acc, "body", "car_black", blade, 0.016, seg=6, squash=(1, 1.7))
    piv = gpt(C, pm, 0.075, 0.012)
    piv.x = 0
    cyl(acc, "body", "car_black", piv, Vector((0, 1, 0.8)).normalized(), 0.034, 0.034, seg=16)
    sweep(acc, "body", "car_black", [piv, wp(0.09, 0.15, 0.045), blade[5]], 0.012, seg=6)


def underbody(C, acc, lod):
    def plate_(s0, s1, x0, x1, z):
        c = [V(s0, x0, z), V(s0, x1, z), V(s1, x1, z), V(s1, x0, z)]
        n = Vector((0, 0, -1))
        acc.tri("body", "car_black", [c[0], c[1], c[2]], [n] * 3)
        acc.tri("body", "car_black", [c[0], c[2], c[3]], [n] * 3)
    plate_(2.06, 1.70, -0.66, 0.66, 0.245)
    plate_(1.70, 0.92, -0.55, 0.55, 0.215)
    plate_(0.92, -0.92, -0.835, 0.835, 0.215)
    plate_(-0.92, -1.72, -0.55, 0.55, 0.245)
    plate_(-1.72, -2.12, -0.68, 0.68, 0.34)
    if lod:
        return
    pipe = [V(1.05, 0.10, 0.20), V(0.2, 0.13, 0.175), V(-0.8, 0.16, 0.175), V(-1.1, 0.36, 0.23), V(-1.55, 0.43, 0.27), V(-1.8, 0.47, 0.36), V(-2.0, 0.50, 0.385)]
    sweep(acc, "body", "car_disc", pipe, 0.030, seg=10, caps=False)
    box(acc, "body", "car_black", -1.85, 0.30, 0.40, 0.55, 0.28, 0.11, power=4)
    tip = [V(-2.0, 0.50, 0.385), V(-2.10, 0.50, 0.33), V(-2.19, 0.50, 0.315)]       # TDI: one small pipe tucked under the bumper
    sweep(acc, "body", "car_rim_dark", tip, 0.028, seg=16, caps=False)
    cyl(acc, "body", "car_black", V(-2.175, 0.50, 0.317), Vector((0, 1, 0)), 0.025, 0.006, seg=16)
    box(acc, "body", "car_black", -1.0, -0.2, 0.25, 0.7, 0.45, 0.14, power=5)     # tank
    box(acc, "body", "car_rim_dark", 1.55, 0.0, 0.30, 0.62, 0.55, 0.20, power=4)  # sump
    for s in (C.FA, C.RA):
        sweep(acc, "body", "car_black", [V(s, -0.66, 0.30), V(s, 0, 0.27), V(s, 0.66, 0.30)], 0.035, seg=8)


# ------------------------------------------------------------------ interior
def interior(C, acc):
    I = "interior"

    def quad(a, b, c, d, mat, n):
        acc.tri(I, mat, [a, b, c], [n] * 3)
        acc.tri(I, mat, [a, c, d], [n] * 3)
    U = Vector((0, 0, 1))
    quad(V(0.88, -0.78, 0.31), V(0.88, 0.78, 0.31), V(-0.95, 0.78, 0.31), V(-0.95, -0.78, 0.31), "car_interior", U)
    quad(V(-1.30, -0.54, 0.64), V(-1.30, 0.54, 0.64), V(-2.13, 0.54, 0.64), V(-2.13, -0.54, 0.64), "car_fabric", U)
    for sg in (1, -1):
        box(acc, I, "car_fabric", -1.55, sg * 0.66, 0.74, 0.22, 0.55, 0.20, power=4)
    quad(V(-1.30, -0.55, 0.31), V(-1.30, 0.55, 0.31), V(-1.30, 0.55, 0.64), V(-1.30, -0.55, 0.64), "car_interior", Vector((0, -1, 0)))
    quad(V(0.88, -0.74, 0.31), V(0.88, 0.74, 0.31), V(0.88, 0.74, 0.925), V(0.88, -0.74, 0.925), "car_black", Vector((0, 1, 0)))
    quad(V(-2.14, -0.6, 0.64), V(-2.14, 0.6, 0.64), V(-2.14, 0.6, 0.71), V(-2.14, -0.6, 0.71), "car_black", Vector((0, -1, 0)))

    # dashboard: lofted section with instrument binnacle in front of the driver
    rows = []
    n = 72
    for i in range(n + 1):
        x = lerp(-0.745, 0.745, i / n)
        h = math.exp(-((x - 0.375) / 0.135) ** 4)
        endk = smoothstep(0.62, 0.78, abs(x))
        prof = [(0.875, 0.928 - 0.02 * endk), (0.72, 0.985 - 0.04 * endk + 0.030 * h), (0.60, 0.985 - 0.045 * endk + 0.058 * h),
                (0.50 - 0.03 * h, 0.965 - 0.03 * endk + 0.050 * h), (0.485 - 0.028 * h, 0.945 - 0.03 * endk + 0.042 * h),
                (0.505 + 0.055 * h, 0.928 - 0.03 * endk + 0.022 * h), (0.53 + 0.028 * h, 0.855), (0.525, 0.79), (0.55, 0.73), (0.60, 0.66), (0.74, 0.57), (0.88, 0.55)]
        rows.append([V(s, x, z) for s, z in prof])
    start = len(acc.obj(I)["f"])
    add_grid(acc, I, "car_interior", rows, crease=45)
    o = acc.obj(I)
    if sum(o["n"][o["f"][fi][0]].z for fi in range(start, len(o["f"])) if o["v"][o["f"][fi][0]].z > 0.985) < 0:
        flip_last(o, len(o["f"]) - start)
    for x in (-0.745, 0.745):
        r = rows[0 if x < 0 else -1]
        c = sum(r, Vector()) / len(r)
        for a, b in zip(r, r[1:]):
            acc.tri(I, "car_interior", [c, a, b], [Vector((1 if x > 0 else -1, 0, 0))] * 3)
    # decorative strip across the facia
    for x0, x1 in ((-0.74, -0.17), (0.17, 0.235), (0.515, 0.74)):
        box(acc, I, "car_interior_trim", 0.522, (x0 + x1) / 2, 0.825, x1 - x0, 0.018, 0.045, power=8)

    # dials
    back = Vector((0, 1, 0.22)).normalized()
    for dx, r, ang in ((0.072, 0.056, 215), (-0.072, 0.056, 140)):
        c = V(0.522, 0.375 + dx, 0.933)
        cyl(acc, I, "car_dial", c, back, r, 0.010, seg=36)
        torus(acc, I, "car_chrome", c + back * 0.007, back, r, 0.0042, seg=36, sub=7)
        right = UP.cross(back).normalized()
        up = back.cross(right).normalized()
        for k in range(25):
            a = math.radians(225 - 270 * k / 24)
            d = right * math.cos(a) + up * math.sin(a)
            L = 0.011 if k % 3 == 0 else 0.006
            p0, p1 = c + back * 0.0062 + d * (r - 0.008 - L), c + back * 0.0062 + d * (r - 0.008)
            side = back.cross(d).normalized() * (0.0011 if k % 3 == 0 else 0.0007)
            acc.tri(I, "car_dial_mark", [p0 - side, p1 - side, p1 + side], [back] * 3)
            acc.tri(I, "car_dial_mark", [p0 - side, p1 + side, p0 + side], [back] * 3)
        a = math.radians(ang)
        d = right * math.cos(a) + up * math.sin(a)
        sweep(acc, I, "car_needle", [c + back * 0.009 - d * 0.008, c + back * 0.009 + d * (r - 0.012)], 0.0016, seg=5)
        cyl(acc, I, "car_black", c + back * 0.010, back, 0.009, 0.008, seg=16)
    box(acc, I, "car_dial", 0.515, 0.375, 0.885, 0.07, 0.008, 0.035)
    box(acc, I, "car_needle", 0.520, 0.375, 0.892, 0.04, 0.002, 0.006)

    # centre stack: vents, radio, climate
    box(acc, I, "car_interior", 0.535, 0, 0.775, 0.315, 0.075, 0.325, power=7, seg=24, rings=10)
    for x in (-0.068, 0.068, -0.69, 0.69):
        z = 0.905 if abs(x) < 0.2 else 0.875
        s = 0.548 if abs(x) < 0.2 else 0.50
        box(acc, I, "car_black", s - 0.028, x, z, 0.118, 0.016, 0.062, power=5)
        torus(acc, I, "car_chrome", V(s - 0.038, x, z), Vector((0, 1, 0)), 0.012, 0.0025, seg=14, sub=6)
        for k in range(4):
            box(acc, I, "car_interior_trim", s - 0.038, x, z - 0.022 + k * 0.0147, 0.102, 0.008, 0.0038, power=6, seg=8, rings=4)
    # radio
    box(acc, I, "car_interior_trim", 0.496, 0, 0.805, 0.262, 0.012, 0.105)
    box(acc, I, "car_dial", 0.488, 0, 0.827, 0.135, 0.008, 0.038)
    box(acc, I, "car_needle", 0.484, -0.015, 0.831, 0.075, 0.002, 0.007)
    for x in (-0.103, 0.103):
        cyl(acc, I, "car_black", V(0.480, x, 0.815), Vector((0, 1, 0)), 0.017, 0.022, seg=20)
        cyl(acc, I, "car_chrome", V(0.468, x, 0.815), Vector((0, 1, 0)), 0.011, 0.003, seg=16)
    for k in range(6):
        box(acc, I, "car_black", 0.488, -0.0625 + 0.025 * k, 0.778, 0.021, 0.008, 0.017, seg=10, rings=4)
    # climate controls
    box(acc, I, "car_black", 0.497, 0, 0.695, 0.262, 0.012, 0.075)
    for x in (-0.085, 0, 0.085):
        cyl(acc, I, "car_interior_trim", V(0.485, x, 0.697), Vector((0, 1, 0)), 0.024, 0.02, seg=24)
        box(acc, I, "car_dial_mark", 0.474, x, 0.712, 0.003, 0.002, 0.012, seg=6, rings=4)
    box(acc, I, "car_needle", 0.488, 0, 0.745, 0.032, 0.008, 0.022)        # hazard switch

    # tunnel, gear lever, handbrake, armrest
    box(acc, I, "car_interior", 0.30, 0, 0.45, 0.245, 0.55, 0.22, power=6, seg=24)
    box(acc, I, "car_interior", -0.25, 0, 0.41, 0.245, 0.65, 0.16, power=6, seg=24)
    box(acc, I, "car_interior_trim", 0.24, 0, 0.562, 0.155, 0.22, 0.016, power=5, seg=24)
    revolve(acc, I, "car_black", V(0.25, 0, 0.565), UP, [(0.055, 0.0), (0.040, 0.025), (0.022, 0.065), (0.016, 0.082)], seg=20)
    sweep(acc, I, "car_chrome", [V(0.25, 0, 0.63), V(0.235, 0, 0.695)], 0.009, seg=10)
    superbox(acc, I, "car_black", V(0.228, 0, 0.728), (0.052, 0.058, 0.075), power=2.6, seg=20, rings=12)
    torus(acc, I, "car_chrome", V(0.228, 0, 0.700), UP, 0.022, 0.004, seg=20)
    sweep(acc, I, "car_black", [V(-0.02, -0.055, 0.50), V(0.10, -0.055, 0.565), V(0.14, -0.055, 0.58)], 0.017, seg=10)
    box(acc, I, "car_interior", -0.36, 0, 0.575, 0.19, 0.30, 0.09, power=4)

    # front seats
    for x in (0.37, -0.37):
        box(acc, I, "car_fabric", -0.155, x, 0.475, 0.34, 0.50, 0.14, power=4, rot=rot_x(5), seg=24, rings=10)
        for sg in (1, -1):
            box(acc, I, "car_interior", -0.15, x + sg * 0.215, 0.50, 0.11, 0.52, 0.16, power=3, rot=rot_x(5), seg=18, rings=10)
        R = rot_x(-17)
        base = V(-0.43, x, 0.50)
        def at(dx, dz, dy=0.0):
            return base + R @ Vector((dx, dy, dz))
        superbox(acc, I, "car_fabric", at(0, 0.30), (0.32, 0.12, 0.56), power=4, rot=R, seg=24, rings=14)
        for sg in (1, -1):
            superbox(acc, I, "car_interior", at(sg * 0.205, 0.30, -0.018), (0.11, 0.14, 0.58), power=2.8, rot=R, seg=18, rings=14)
        superbox(acc, I, "car_interior", at(0, 0.60, 0.005), (0.46, 0.11, 0.13), power=3, rot=R, seg=24, rings=10)
        superbox(acc, I, "car_interior", at(0, 0.755, 0.0), (0.24, 0.10, 0.155), power=3, rot=R, seg=20, rings=12)
        for sg in (1, -1):
            sweep(acc, I, "car_chrome", [at(sg * 0.06, 0.62), at(sg * 0.06, 0.71)], 0.006, seg=8)
        box(acc, I, "car_black", -0.2, x, 0.36, 0.44, 0.45, 0.10, power=5)
    # rear bench
    box(acc, I, "car_fabric", -0.95, 0, 0.50, 1.36, 0.46, 0.17, power=6, rot=rot_x(6), seg=32, rings=10)
    R = rot_x(-20)
    for x, w in ((0.41, 0.56), (-0.21, 0.96)):
        superbox(acc, I, "car_fabric", V(-1.235, x, 0.78), (w - 0.02, 0.15, 0.54), power=5, rot=R, seg=28, rings=12)
    for x in (0.42, -0.42):
        superbox(acc, I, "car_interior", V(-1.35, x, 1.10), (0.23, 0.09, 0.13), power=3, rot=R, seg=20, rings=10)
    box(acc, I, "car_black", -1.52, 0, 0.945, 1.20, 0.11, 0.07, power=4, seg=24)          # load cover roller
    box(acc, I, "car_fabric", -1.76, 0, 0.945, 1.16, 0.40, 0.014, power=8, seg=24)

    # rear-view mirror, sun visors
    box(acc, I, "car_black", 0.165, 0, 1.285, 0.21, 0.035, 0.062, power=4)
    box(acc, I, "car_chrome", 0.145, 0, 1.285, 0.19, 0.004, 0.048, power=5)
    sweep(acc, I, "car_black", [V(0.175, 0, 1.30), V(0.20, 0, 1.345)], 0.008, seg=8)

    toy_and_charm(acc)

    # steering column (static) and wheel (own node)
    fwd = STEER_ROT @ Vector((0, -1, 0))
    sweep(acc, I, "car_black", [STEER_C + fwd * 0.04, STEER_C + fwd * 0.22], 0.042, seg=14)
    for sg, z in ((0.11, 0.0), (-0.11, -0.01)):
        sweep(acc, I, "car_black", [STEER_C + fwd * 0.09, STEER_C + fwd * 0.09 + Vector((sg, 0, z))], 0.011, seg=8)
    steering(acc)


def toy_and_charm(acc):
    I, s, x, z = "interior", 0.690, -0.560, 0.962
    def blob(mat, ds, dx, dz, size, seg=12, rings=8):
        superbox(acc, I, mat, V(s + ds, x + dx, z + dz), size, power=2.2, seg=seg, rings=rings)
    blob("car_toy", 0.0, -0.015, 0.040, (0.155, 0.095, 0.085), 14, 10)       # body lying down (x, s, z)
    blob("car_toy", 0.015, 0.078, 0.058, (0.092, 0.082, 0.080), 14, 10)      # head
    blob("car_toy", 0.040, 0.112, 0.044, (0.042, 0.040, 0.034))              # muzzle
    for sg in (-1, 1):
        blob("car_interior", 0.015 + sg * 0.030, 0.070, 0.098, (0.026, 0.018, 0.034), 8, 6)      # ears
        blob("car_interior", 0.050, 0.092 + sg * 0.018, 0.070, (0.010, 0.008, 0.010), 8, 4)      # eyes
        blob("car_toy", 0.030 * sg + 0.01, 0.052, 0.012, (0.060, 0.030, 0.028), 8, 6)            # paws
    blob("car_interior", 0.058, 0.122, 0.048, (0.012, 0.010, 0.010), 8, 4)   # nose
    sweep(acc, I, "car_black", [V(0.160, 0.0, 1.255), V(0.163, 0.004, 1.150)], 0.0013, seg=4)
    cyl(acc, I, "car_lens", V(0.164, 0.004, 1.128), Vector((0, 1, 0)), 0.015, 0.007, seg=14)
    box(acc, I, "car_lens", 0.164, 0.004, 1.106, 0.015, 0.005, 0.024, power=3, seg=10, rings=4)


def steering(acc):
    W = "steering_wheel"
    R = STEER_ROT
    P = lambda x, y, z: STEER_C + R @ Vector((x, y, z))     # y>0 toward the driver
    axis = R @ Vector((0, 1, 0))
    torus(acc, W, "car_interior", STEER_C, axis, 0.183, 0.018, seg=64, sub=12)
    superbox(acc, W, "car_interior", P(0, 0.000, -0.012), (0.165, 0.062, 0.128), power=3.2, rot=R, seg=28, rings=12)
    for ang in (8, 172, -52, 232):
        a = math.radians(ang)
        d = Vector((math.cos(a), 0, math.sin(a)))
        pts = [STEER_C + R @ (d * r + Vector((0, y, -0.012 if r < 0.1 else 0))) for r, y in ((0.055, 0.0), (0.12, -0.012), (0.175, -0.002))]
        sweep(acc, W, "car_interior", pts, lambda t: 0.024 - 0.006 * math.sin(math.pi * t), seg=10, squash=(1.0, 0.55), up=axis)
    for k in range(4):
        torus(acc, W, "car_chrome", P((k - 1.5) * 0.0165, 0.033, -0.005), axis, 0.0115, 0.0016, seg=18, sub=6)

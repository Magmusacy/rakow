"""Kraztrans (Łagowska 39), the Orlen station and the DW756/DW764 roundabout surroundings. Own generic vehicle
models, no maker badges, no registration plates.

    tools/lock.sh blender /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/north_sites.py   (vehicles, once)
    .venv/bin/python blender/north_sites.py                                                             (site + GLB + JSON)

The first run models the vehicles (bmesh bevels) into data/build/north/vehicles.npz; the second one places them,
builds walls/buildings/street furniture and writes game/assets/north_sites.glb and data/north_sites.json.
Vehicle frame: +X forward, +Y left, +Z up, origin on the ground under the middle. Site frame: x east, n north, h up.
Sources (viewing and measuring only): Street View 2024, GUGiK orthophoto and terrain. Nothing is pasted."""
import math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
P = lambda *a: os.path.join(ROOT, *a)

try:
    import bpy, bmesh
    from mathutils import Matrix, Vector
except ImportError:
    bpy = None

if bpy is None:
    sys.path[:0] = [HERE]
    import north_site_build
    north_site_build.main()
    sys.exit(0)


# ----------------------------------------------------------------------------------------------- accumulation
def lin(c):
    if isinstance(c, str):
        c = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)
    return c


class Acc:
    def __init__(s):
        s.d = {}

    def add(s, part, mat, pos, nrm, col):
        v = s.d.setdefault((part, mat), ([], [], []))
        v[0].append(pos)
        v[1].append(nrm)
        v[2].append(col)

    def emit(s, bm, part, mat, col, smooth=38.0):
        """triangulate a bmesh with area-weighted auto-smooth normals"""
        bm.normal_update()
        c = lin(col)
        limit = math.cos(math.radians(smooth))
        areas = {f.index: f.calc_area() for f in bm.faces}
        for tri in bm.calc_loop_triangles():
            f = tri[0].face
            for loop in tri:
                n = Vector((0, 0, 0))
                for g in loop.vert.link_faces:
                    if g.normal.dot(f.normal) > limit:
                        n += g.normal * (areas[g.index] + 1e-9)
                n.normalize()
                s.add(part, mat, tuple(loop.vert.co), tuple(n), c)
        bm.free()


def finish(bm, bevel, seg):
    bm.verts.index_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel:
        edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(25)]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=seg, profile=0.5, affect='EDGES', clamp_overlap=True)
    bm.faces.index_update()
    return bm


def prism(A, part, mat, col, prof, y0, y1, bevel=0.0, seg=2, taper=None, smooth=38.0):
    """side profile [(x,z)] extruded from y0 to y1; taper=(z0,z1,k): width shrinks to k above z0"""
    bm = bmesh.new()
    a = [bm.verts.new((x, y0, z)) for x, z in prof]
    b = [bm.verts.new((x, y1, z)) for x, z in prof]
    n = len(prof)
    bm.faces.new(a)
    bm.faces.new(b[::-1])
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[j], a[i], b[i], b[j]))
    finish(bm, bevel, seg)
    if taper:
        z0, z1, k = taper
        for v in bm.verts:
            t = min(1.0, max(0.0, (v.co.z - z0) / (z1 - z0)))
            v.co.y *= 1 - (1 - k) * t
    A.emit(bm, part, mat, col, smooth)


def box(A, part, mat, col, x0, x1, y0, y1, z0, z1, bevel=0.0, seg=1):
    prism(A, part, mat, col, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y0, y1, bevel, seg)


def poly(A, part, mat, col, pts):
    """one flat polygon; the side seen counter-clockwise faces out"""
    bm = bmesh.new()
    bm.faces.new([bm.verts.new(p) for p in pts])
    bm.faces.index_update()
    A.emit(bm, part, mat, col, 1.0)


def rod(A, part, mat, col, p0, p1, r, seg=6, r2=None, caps=True):
    p0, p1 = Vector(p0), Vector(p1)
    ax = (p1 - p0).normalized()
    t = ax.orthogonal().normalized()
    w = ax.cross(t)
    bm = bmesh.new()
    ring = lambda p, rr: [bm.verts.new(p + (t * math.cos(a) + w * math.sin(a)) * rr) for a in (2 * math.pi * i / seg for i in range(seg))]
    a, b = ring(p0, r), ring(p1, r if r2 is None else r2)
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((a[i], a[j], b[j], b[i]))
    if caps:
        bm.faces.new(a[::-1])
        bm.faces.new(b)
    bm.faces.index_update()
    A.emit(bm, part, mat, col, 46.0)


def tube(A, part, mat, col, path, r, seg=4):
    for a, b in zip(path, path[1:]):
        rod(A, part, mat, col, a, b, r, seg, caps=False)


def lathe(A, part, mat, col, x, y, z, prof, seg, smooth=40.0):
    """profile [(radius, offset along the axle)] turned about an axle parallel to Y"""
    bm = bmesh.new()
    rings = [[bm.verts.new((x + r * math.cos(a), y + o, z + r * math.sin(a))) for a in (2 * math.pi * i / seg for i in range(seg))] for r, o in prof]
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((r0[j], r0[i], r1[i], r1[j]))
    bm.faces.index_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # make sure the tread faces away from the axle
    bm.faces.ensure_lookup_table()
    out = sum(f.normal.dot(f.calc_center_median() - Vector((x, f.calc_center_median().y, z))) * f.calc_area() for f in bm.faces)
    if out < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    A.emit(bm, part, mat, col, smooth)


def disc(A, part, mat, col, x, y, z, r, seg, s):
    """flat disc facing s*Y"""
    pts = [(x + r * math.cos(a), y, z + r * math.sin(a)) for a in (2 * math.pi * i / seg for i in range(seg))]
    poly(A, part, mat, col, pts if s < 0 else pts[::-1])


TYRE, RIM, HUB, BLACK, DARK, CHROME, STEEL = '#1a1a1c', '#b9bcc0', '#6d7075', '#141517', '#2b2d31', '#c9ccd0', '#8c9095'
RED_L, AMBER, LAMP = '#9a1712', '#d8861c', '#e8ecef'


def wheel(A, x, y, z, R, w, s, hi=True, dual=False, rim=RIM):
    """s = +1 left / -1 right: the side the rim dish shows"""
    half = w / 2
    ys = [y] if not dual else [y, y - s * (w + 0.03)]
    for k, yy in enumerate(ys):
        if hi:
            lathe(A, 'fix', 'rubber', TYRE, x, yy, z, [(R * 0.62, -half * 0.8), (R * 0.9, -half), (R * 0.985, -half * 0.82), (R, -half * 0.45), (R, half * 0.45), (R * 0.985, half * 0.82), (R * 0.9, half), (R * 0.62, half * 0.8)], 24)
        else:
            lathe(A, 'fix', 'rubber', TYRE, x, yy, z, [(R * 0.6, -half * 0.9), (R, -half * 0.7), (R, half * 0.7), (R * 0.6, half * 0.9)], 8)
        if k:
            continue
        o = s * half * 0.8
        if hi:
            lathe(A, 'fix', 'metal', rim, x, yy, z, [(R * 0.63, o), (R * 0.60, o + s * 0.02), (R * 0.54, o - s * 0.03), (R * 0.44, o - s * 0.075), (R * 0.27, o - s * 0.06), (R * 0.22, o + s * 0.0)], 18)
            lathe(A, 'fix', 'metal', HUB, x, yy, z, [(R * 0.22, o - s * 0.01), (R * 0.19, o + s * 0.05), (R * 0.10, o + s * 0.075)], 10)
            disc(A, 'fix', 'metal', HUB, x, yy + o + s * 0.075, z, R * 0.10, 10, s)
            for i in range(8):                                   # wheel nuts and hand holes
                a = 2 * math.pi * i / 8
                cx, cz = x + R * 0.33 * math.cos(a), z + R * 0.33 * math.sin(a)
                disc(A, 'fix', 'metal', STEEL, cx, yy + o - s * 0.055, cz, R * 0.036, 6, s)
                cx, cz = x + R * 0.47 * math.cos(a + 0.39), z + R * 0.47 * math.sin(a + 0.39)
                disc(A, 'fix', 'rubber', BLACK, cx, yy + o - s * 0.062, cz, R * 0.055, 6, s)
        else:
            disc(A, 'fix', 'metal', rim, x, yy + o, z, R * 0.62, 8, s)


def side_poly(A, part, mat, col, y, pts, s):
    """polygon [(x,z)] on a side wall, facing s*Y"""
    q = [(x, y, z) for x, z in pts]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    # counter-clockwise in (x,z) faces -Y
    if (area > 0) != (s < 0):
        q = q[::-1]
    poly(A, part, mat, col, q)


def strip(A, part, mat, col, y, pts, w, s):
    """thin line along a path on a side wall"""
    for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
        dx, dz = x1 - x0, z1 - z0
        L = math.hypot(dx, dz) or 1
        ox, oz = -dz / L * w / 2, dx / L * w / 2
        side_poly(A, part, mat, col, y, [(x0 - ox, z0 - oz), (x1 - ox, z1 - oz), (x1 + ox, z1 + oz), (x0 + ox, z0 + oz)], s)


def front_quad(A, part, mat, col, xz0, xz1, y0, y1, off=0.008):
    """panel on a raked front face between (x,z) lines xz0 (bottom) and xz1 (top)"""
    (x0, z0), (x1, z1) = xz0, xz1
    poly(A, part, mat, col, [(x0 + off, y0, z0), (x0 + off, y1, z0), (x1 + off, y1, z1), (x1 + off, y0, z1)])


def arch(cx, cz, R, x_from, x_to, z_floor, n=7):
    """wheel cut-out along a bottom edge running towards +x"""
    a0 = math.acos(max(-1, min(1, (x_from - cx) / R)))
    a1 = math.acos(max(-1, min(1, (x_to - cx) / R)))
    return [(cx + R * math.cos(a0 + (a1 - a0) * i / n), max(z_floor, cz + R * math.sin(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


# ----------------------------------------------------------------------------------------------- tractor units
def tractor(kind, hi):
    """4x2 long-haul tractor. kind 'a' = tall aero sleeper with deflector and side skirts, 'b' = boxier flat-front cab."""
    A = Acc()
    B = 'body'
    FX, RX, R = 1.62, -1.98, 0.52
    W = 1.24
    bev = 0.21 if hi else 0.0
    floor = 0.98
    cut = arch(FX, R, 0.66, FX - 0.62, FX + 0.62, floor, 8 if hi else 3)
    if kind == 'a':
        fx0, fx1 = (3.02, 2.28), (2.80, 3.22)                    # windscreen foot and head
        prof = [(0.72, floor)] + cut + [(2.96, floor), (3.07, 1.30), (3.04, 2.20), (2.80, 3.26), (2.55, 3.62), (1.95, 3.90), (0.86, 3.93), (0.72, 3.80)]
    else:
        fx0, fx1 = (3.05, 2.20), (2.93, 3.16)
        prof = [(0.80, floor)] + cut + [(2.99, floor), (3.08, 1.15), (3.06, 2.15), (2.93, 3.18), (2.80, 3.44), (2.45, 3.62), (0.94, 3.66), (0.80, 3.52)]
    prism(A, B, 'veh_paint', '#ffffff', prof, -W, W, bev, 4 if hi else 1)
    x_back = prof[0][0]
    ws_y = W - 0.13
    front_quad(A, 'fix', 'rubber', BLACK, (fx0[0] + 0.002, fx0[1] - 0.07), (fx1[0] + 0.002, fx1[1] + 0.05), -ws_y - 0.04, ws_y + 0.04, 0.006)
    front_quad(A, 'fix', 'veh_glass', '#20303a', fx0, fx1, -ws_y, ws_y, 0.014)
    if hi:
        ring = [(fx0[0] + 0.02, -ws_y, fx0[1]), (fx0[0] + 0.02, ws_y, fx0[1]), (fx1[0] + 0.02, ws_y, fx1[1]), (fx1[0] + 0.02, -ws_y, fx1[1])]
        tube(A, 'fix', 'rubber', BLACK, ring + ring[:1], 0.038, 6)
    for s in (-1, 1):
        yw = s * (W + 0.006)
        win = [(1.72, 2.30), (2.86, 2.30), (2.66, 3.14), (1.80, 3.18)]
        side_poly(A, 'fix', 'rubber', BLACK, yw, [(1.66, 2.24), (2.93, 2.24), (2.70, 3.21), (1.74, 3.25)], s)
        side_poly(A, 'fix', 'veh_glass', '#20303a', s * (W + 0.012), win, s)
        if hi:
            strip(A, 'fix', 'rubber', DARK, yw, [(1.56, 1.22), (1.56, 3.34), (2.62, 3.34), (2.95, 2.1), (2.94, 1.22)], 0.028, s)
            strip(A, 'fix', 'rubber', DARK, yw, [(1.56, 1.22), (2.25, 1.22)], 0.025, s)
            box(A, 'fix', 'rubber', BLACK, 1.68, 1.95, min(s * W, s * (W + 0.05)), max(s * W, s * (W + 0.05)), 2.05, 2.12, 0.01)
            # sleeper window and locker lid
            side_poly(A, 'fix', 'veh_glass', '#1a242c', yw, [(0.95, 2.75), (1.36, 2.75), (1.36, 3.12), (0.95, 3.12)], s)
            strip(A, 'fix', 'rubber', DARK, yw, [(0.90, 1.35), (1.42, 1.35), (1.42, 2.05), (0.90, 2.05), (0.90, 1.35)], 0.02, s)
        # arch trim
        pts = arch(FX, R, 0.70, FX - 0.66, FX + 0.66, floor - 0.05, 10 if hi else 3)
        strip(A, 'fix', 'rubber', BLACK, s * (W + 0.02), pts, 0.11, s)
        # entrance steps ahead of the front wheel
        for z0, z1 in ((0.40, 0.52), (0.68, 0.80)):
            box(A, 'fix', 'rubber', DARK, 2.34, 2.96, min(s * 0.92, s * (W - 0.02)), max(s * 0.92, s * (W - 0.02)), z0, z1, 0.02 if hi else 0)
        box(A, 'fix', 'rubber', BLACK, 2.32, 2.98, min(s * 0.80, s * 0.92), max(s * 0.80, s * 0.92), 0.38, 0.98)
        # mirrors
        ym = s * (W + 0.20)
        if hi:
            tube(A, 'fix', 'rubber', BLACK, [(2.80, s * W, 3.12), (2.98, ym, 3.02), (3.00, ym, 2.35), (2.90, s * W, 2.28)], 0.022, 5)
        box(A, 'fix', 'rubber', BLACK, 2.90, 3.04, ym - 0.11, ym + 0.11, 2.42, 2.98, 0.04 if hi else 0, 2)
        box(A, B, 'veh_paint', '#ffffff', 3.03, 3.08, ym - 0.10, ym + 0.10, 2.48, 2.94, 0.02 if hi else 0)
        if hi:
            box(A, 'fix', 'rubber', BLACK, 2.90, 3.02, ym - 0.09, ym + 0.09, 2.12, 2.36, 0.03)
    # bumper, lamps, grille
    bx = prof[-6][0] if False else 3.10
    prism(A, B, 'veh_paint', '#ffffff', [(2.70, 0.52), (3.04, 0.52), (bx + 0.02, 0.70), (bx, 1.02), (2.70, 1.02)], -W, W, 0.07 if hi else 0, 2)
    box(A, 'fix', 'rubber', BLACK, 2.72, 3.07, -W + 0.08, W - 0.08, 0.38, 0.55, 0.04 if hi else 0)
    for s in (-1, 1):
        y0, y1 = sorted((s * 0.66, s * 1.12))
        box(A, 'fix', 'rubber', BLACK, 3.06, 3.13, y0, y1, 0.66, 0.93, 0.03 if hi else 0)
        box(A, 'fix', 'metal', CHROME, 3.12, 3.14, y0 + 0.04, y1 - 0.15, 0.70, 0.89)
        box(A, 'fix', 'veh_glass', '#e6f0f6', 3.135, 3.19, y0 + 0.06, y1 - 0.17, 0.72, 0.87, 0.024 if hi else 0, 3)
        if hi:
            for k in (0.30, 0.68):
                yy = y0 + 0.06 + (y1 - y0 - 0.23) * k
                rod(A, 'fix', 'metal', LAMP, (3.185, yy, 0.795), (3.20, yy, 0.795), 0.04, 10)
        box(A, 'fix', 'metal', AMBER, 3.12, 3.15, *sorted((s * 1.00, s * 1.08)), 0.71, 0.88)
    gz0, gz1 = (1.12, 2.08) if kind == 'a' else (1.18, 1.98)
    gx = 3.075
    box(A, 'fix', 'rubber', BLACK, gx - 0.07, gx, -0.86, 0.86, gz0, gz1, 0.05 if hi else 0, 2)
    if hi:
        if kind == 'a':
            for i in range(5):
                z = gz0 + 0.10 + i * (gz1 - gz0 - 0.2) / 4
                box(A, 'fix', 'metal', STEEL, gx, gx + 0.02, -0.80 + 0.02 * i, 0.80 - 0.02 * i, z - 0.022, z + 0.022, 0.008)
        else:
            for i in range(9):
                y = -0.72 + i * 0.18
                box(A, 'fix', 'metal', STEEL, gx, gx + 0.018, y - 0.016, y + 0.016, gz0 + 0.08, gz1 - 0.08)
            box(A, 'fix', 'metal', CHROME, gx, gx + 0.03, -0.84, 0.84, 1.55, 1.62, 0.01)
        # Clearance lamps under the visor and contrasting fog light surrounds.
        for y in (-.90, -.45, 0, .45, .90):
            box(A, 'fix', 'metal', AMBER, fx1[0]+.23, fx1[0]+.26, y-.054, y+.054, fx1[1]+.01, fx1[1]+.047, .007)
        for side in (-1, 1):
            y = side*.84
            box(A, 'fix', 'rubber', BLACK, 3.11, 3.16, y-.14, y+.14, .49, .62, .025, 2)
            box(A, 'fix', 'veh_glass', '#bccad0', 3.15, 3.18, y-.10, y+.10, .515, .59, .018, 2)
            for x in (1.05, 2.45):
                box(A, 'fix', 'metal', AMBER, x, x+.13, *sorted((side*1.24, side*1.26)), 1.073, 1.115, .006)
        # air intake slot under the screen, wipers, clearance lamps
        box(A, 'fix', 'rubber', BLACK, 3.00, 3.06, -0.95, 0.95, 2.11, 2.17)
        for y in (-0.55, 0.25):
            rod(A, 'fix', 'rubber', BLACK, (fx0[0] + 0.02, y, fx0[1] + 0.02), (fx0[0] - 0.03, y + 0.62, fx0[1] + 0.22), 0.014, 4)
    # sun visor
    vx, vz = fx1[0], fx1[1]
    prism(A, 'fix', 'rubber', DARK, [(vx - 0.06, vz + 0.06), (vx + 0.24, vz - 0.02), (vx + 0.25, vz + 0.05), (vx - 0.04, vz + 0.17)], -W + 0.04, W - 0.04, 0.025 if hi else 0)
    if kind == 'a':
        # roof deflector and the side extenders behind the cab
        prism(A, B, 'veh_paint', '#ffffff', [(0.78, 3.90), (2.0, 3.88), (1.55, 4.03), (0.66, 4.12)], -W + 0.14, W - 0.14, 0.05 if hi else 0, 2)
        for s in (-1, 1):
            prism(A, B, 'veh_paint', '#ffffff', [(x_back - 0.36, 1.42), (x_back + 0.02, 1.25), (x_back + 0.02, 3.86), (x_back - 0.30, 3.98)],
                  *sorted((s * (W - 0.07), s * (W + 0.005))), 0.025 if hi else 0)
    elif hi:
        for y in (-0.62, 0.62):                                  # roof air horns / beacons
            rod(A, 'fix', 'metal', CHROME, (2.2, y, 3.69), (2.65, y, 3.69), 0.035, 8, 0.06)
    if hi:
        for y in (-1.02, -0.5, 0.0, 0.5, 1.02):
            box(A, 'fix', 'metal', AMBER, fx1[0] - 0.13, fx1[0] - 0.06, y - 0.05, y + 0.05, fx1[1] + 0.28, fx1[1] + 0.33, 0.012)
        # back wall: window, air hoses, ladder lines
        poly(A, 'fix', 'veh_glass', '#1a242c', [(x_back - 0.012, 0.45, 2.75), (x_back - 0.012, -0.45, 2.75), (x_back - 0.012, -0.45, 3.1), (x_back - 0.012, 0.45, 3.1)])
        for k, c in enumerate(('#b03028', '#e0b23c', '#20242a')):
            y = -0.25 + 0.25 * k
            tube(A, 'fix', 'rubber', c, [(x_back, y, 1.75), (x_back - 0.25, y, 1.55), (x_back - 0.42, y + 0.05, 1.30), (x_back - 0.55, y, 1.14)], 0.02, 5)
    # chassis
    for y in (-0.48, 0.38):
        box(A, 'fix', 'metal', DARK, -3.05, 2.6, y, y + 0.10, 0.72, 1.02)
    for x in (-2.95, -1.1, 0.2, 1.2):
        box(A, 'fix', 'metal', DARK, x, x + 0.14, -0.4, 0.4, 0.74, 0.94)
    box(A, 'fix', 'rubber', BLACK, 0.72, 2.4, -0.75, 0.75, 0.75, 1.0)          # engine under the cab
    for y in (-0.93, 0.93):                                                       # fuel tank / AdBlue and batteries
        s = 1 if y > 0 else -1
        length = (-0.95, 0.72) if s > 0 else (-0.45, 0.72)
        if hi:
            rod(A, 'fix', 'metal', CHROME, (length[0], y, 0.70), (length[1], y, 0.70), 0.31, 14)
            for x in (length[0] + 0.22, length[1] - 0.22):
                rod(A, 'fix', 'rubber', BLACK, (x - 0.03, y, 0.70), (x + 0.03, y, 0.70), 0.325, 14, caps=False)
            rod(A, 'fix', 'metal', STEEL, (length[0] + 0.45, y + s * 0.22, 0.95), (length[0] + 0.45, y + s * 0.26, 1.02), 0.05, 8)
        else:
            box(A, 'fix', 'metal', CHROME, length[0], length[1], y - 0.3, y + 0.3, 0.42, 0.98)
    box(A, 'fix', 'rubber', DARK, -1.02, -0.52, -1.22, -0.62, 0.45, 1.02, 0.05 if hi else 0)
    if kind == 'a':
        for s in (-1, 1):                                                          # side skirts in body colour
            prism(A, B, 'veh_paint', '#ffffff', [(-1.28, 0.46), (0.82, 0.46), (0.95, 0.98), (-1.08, 0.98)], *sorted((s * 1.16, s * 1.23)), 0.03 if hi else 0)
    # axles and wheels
    for s in (-1, 1):
        wheel(A, FX, s * 1.06, R, R, 0.34, s, hi)
        wheel(A, RX, s * 1.08, R, R, 0.29, s, hi, dual=True)
    rod(A, 'fix', 'metal', DARK, (RX, -0.8, R), (RX, 0.8, R), 0.09, 8)
    if hi:
        rod(A, 'fix', 'metal', DARK, (RX, -0.2, R), (RX, 0.2, R), 0.22, 12)
    # rear mudguards, flaps, tail lamps
    for s in (-1, 1):
        ya, yb = sorted((s * 0.62, s * 1.27))
        n = 9 if hi else 3
        outer = [(RX + 0.66 * math.cos(a), R + 0.66 * math.sin(a)) for a in (math.radians(15 + 150 * i / n) for i in range(n + 1))]
        inner = [(RX + 0.61 * math.cos(a), R + 0.61 * math.sin(a)) for a in (math.radians(15 + 150 * i / n) for i in range(n + 1))]
        prism(A, 'fix', 'rubber', BLACK, outer + inner[::-1], ya, yb)
        box(A, 'fix', 'rubber', BLACK, -2.76, -2.72, ya + 0.04, yb - 0.04, 0.24, 0.74)
        box(A, 'fix', 'metal', RED_L, -3.10, -3.05, *sorted((s * 0.62, s * 1.05)), 0.80, 0.98, 0.012 if hi else 0)
    box(A, 'fix', 'metal', DARK, -3.06, -2.98, -1.1, 1.1, 0.74, 0.82)
    # fifth wheel with its V slot, ramps and deck plate
    z = 1.12
    box(A, 'fix', 'metal', DARK, -2.25, -1.25, -0.56, 0.56, 1.0, 1.08, 0.02 if hi else 0)
    for s in (-1, 1):
        pts = [(-1.25, s * 0.05), (-1.25, s * 0.40), (-1.55, s * 0.50), (-2.05, s * 0.48), (-2.45, s * 0.34), (-2.45, s * 0.18), (-1.80, s * 0.06)]
        top = [(x, y, z + 0.06 if x > -2.3 else z - 0.02) for x, y in pts]
        poly(A, 'fix', 'metal', '#3a3d42', top if s > 0 else top[::-1])
        for i in range(len(pts)):
            a, b = top[i], top[(i + 1) % len(pts)]
            q = [(a[0], a[1], 1.06), (b[0], b[1], 1.06), b, a]
            poly(A, 'fix', 'metal', DARK, q[::-1] if s > 0 else q)
    box(A, 'fix', 'metal', '#45484d', -0.9, 0.55, -0.6, 0.6, 1.02, 1.06)       # walkway plate
    return A


# ----------------------------------------------------------------------------------------------- trailers, box, containers
def trailer(kind, hi, L=12.6):
    """curtain/box semi-trailer (kind 'box') or silver tank trailer"""
    A = Acc()
    h = L / 2
    for y in (-0.55, 0.45):
        box(A, 'fix', 'metal', DARK, -h + 0.1, h - 0.3, y, y + 0.1, 0.98, 1.30)
    axles = [-h + 1.45, -h + 2.76, -h + 4.07]
    for x in axles:
        for s in (-1, 1):
            wheel(A, x, s * 1.05, 0.52, 0.52, 0.38, s, hi, rim=STEEL)
            box(A, 'fix', 'rubber', BLACK, x - 0.6, x + 0.6, *sorted((s * 0.8, s * 1.27)), 1.08, 1.12)
    for s in (-1, 1):
        box(A, 'fix', 'metal', STEEL, h - 3.5, h - 3.32, *sorted((s * 0.7, s * 0.86)), 0.05, 1.1)
        box(A, 'fix', 'metal', STEEL, h - 3.62, h - 3.2, *sorted((s * 0.62, s * 0.95)), 0.0, 0.07)
        for z in (0.55, 0.85):
            box(A, 'fix', 'metal', STEEL, -h + 4.85, h - 4.1, *sorted((s * 1.18, s * 1.22)), z - 0.05, z + 0.05)
        box(A, 'fix', 'metal', RED_L, -h - 0.02, -h + 0.02, *sorted((s * 0.55, s * 1.15)), 0.72, 0.9)
        box(A, 'fix', 'rubber', BLACK, -h + 0.55, -h + 0.6, *sorted((s * 0.75, s * 1.2)), 0.3, 1.0)
    box(A, 'fix', 'metal', DARK, -h, -h + 0.12, -1.2, 1.2, 0.68, 0.94)
    if kind == 'tank':
        # elliptical tank with dished ends
        seg = 24 if hi else 10
        for z0 in (2.35,):
            prof = [(-h + 0.25, 0.55), (-h + 0.45, 0.93), (-h + 0.8, 1.0), (h - 0.6, 1.0), (h - 0.25, 0.93), (h - 0.05, 0.55)]
            bm = bmesh.new()
            rings = [[bm.verts.new((x, 1.2 * k * math.cos(a), z0 + 1.0 * k * math.sin(a))) for a in (2 * math.pi * i / seg for i in range(seg))] for x, k in prof]
            for r0, r1 in zip(rings, rings[1:]):
                for i in range(seg):
                    j = (i + 1) % seg
                    bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            bm.faces.new(rings[0][::-1])
            bm.faces.new(rings[-1])
            bm.faces.index_update()
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            A.emit(bm, 'body', 'veh_paint', '#ffffff', 40)
        if hi:
            for x in (-h + 2.5, 0.0, h - 2.5):
                box(A, 'fix', 'metal', STEEL, x - 0.25, x + 0.25, -0.3, 0.3, 3.3, 3.45, 0.04)
            box(A, 'fix', 'metal', STEEL, -h + 1.0, h - 1.0, -0.45, -0.38, 3.36, 3.40)
        for x in (-h + 1.2, h - 1.4):
            box(A, 'fix', 'metal', DARK, x, x + 0.3, -0.95, 0.95, 1.25, 1.62)
        return A
    z0, z1 = 1.30, 4.0
    box(A, 'body', 'veh_paint', '#ffffff', -h, h, -1.26, 1.26, z0 + 0.14, z1 - 0.1, 0.05 if hi else 0)
    box(A, 'fix', 'metal', STEEL, -h - 0.01, h + 0.01, -1.275, 1.275, z0, z0 + 0.14)
    box(A, 'fix', 'paint', '#c9cbc8', -h + 0.05, h - 0.05, -1.24, 1.24, z1 - 0.12, z1, 0.05 if hi else 0)
    if hi:
        n = int(L / 1.25)
        for i in range(n + 1):
            x = -h + 0.12 + i * (L - 0.24) / n
            for s in (-1, 1):
                box(A, 'fix', 'paint', '#8f9296', x - 0.025, x + 0.025, *sorted((s * 1.258, s * 1.268)), z0 + 0.14, z1 - 0.12)
        for y in (-0.95, -0.35, 0.35, 0.95):
            rod(A, 'fix', 'metal', STEEL, (-h - 0.02, y, z0 + 0.15), (-h - 0.02, y, z1 - 0.15), 0.018, 6)
        box(A, 'fix', 'rubber', DARK, -h - 0.012, -h, -0.012, 0.012, z0 + 0.14, z1 - 0.1)
    return A


def container(hi):
    """open-topped roll-off steel container, ribbed; 6 m"""
    A = Acc()
    L, W, z0, z1 = 6.0, 1.22, 0.24, 2.25
    box(A, 'body', 'veh_paint', '#ffffff', -L / 2, L / 2, -W, W, z0, z0 + 0.12)
    for s in (-1, 1):
        box(A, 'body', 'veh_paint', '#ffffff', -L / 2, L / 2, *sorted((s * (W - 0.07), s * W)), z0, z1)
        box(A, 'body', 'veh_paint', '#ffffff', -L / 2 - 0.02, L / 2 + 0.02, *sorted((s * (W - 0.1), s * (W + 0.05))), z1 - 0.09, z1 + 0.03, 0.015 if hi else 0)
        for i in range(8 if hi else 4):
            x = -L / 2 + 0.25 + i * (L - 0.5) / (7 if hi else 3)
            box(A, 'body', 'veh_paint', '#e4e4e4', x - 0.06, x + 0.06, *sorted((s * W, s * (W + 0.05))), z0, z1 - 0.09, 0.012 if hi else 0)
        if hi:
            for x in (-1.6, 1.4):
                side_poly(A, 'fix', 'paint', '#d9d9d4', s * (W + 0.056), [(x - 0.22, 1.35), (x + 0.22, 1.35), (x + 0.22, 1.65), (x - 0.22, 1.65)], s)
        box(A, 'fix', 'metal', DARK, -L / 2 + 0.2, L / 2 - 0.2, *sorted((s * 0.45, s * 0.6)), 0.02, z0)
    for x in (-L / 2, L / 2 - 0.08):
        box(A, 'body', 'veh_paint', '#f0f0f0', x, x + 0.08, -W, W, z0, z1)
    return A


# ----------------------------------------------------------------------------------------------- vans
def van(kind, hi):
    """panel van ('panel'), double-cab dropside ('crew'), cab with box body ('box'); about 6 m"""
    A = Acc()
    B = 'body'
    W = 1.02
    FX, RX, R = 2.02, -1.55, 0.36
    floor = 0.50
    bev = 0.19 if hi else 0.0
    n = 7 if hi else 3
    cutf = arch(FX, R, 0.46, FX - 0.44, FX + 0.44, floor, n)
    cutr = arch(RX, R, 0.46, RX - 0.44, RX + 0.44, floor, n)
    nose = [(2.90, floor), (2.98, 0.72), (2.93, 1.12), (2.38, 1.40)]
    if kind == 'panel':
        prof = [(-2.95, floor)] + cutr + cutf + nose + [(1.50, 2.42), (1.05, 2.66), (-2.90, 2.68), (-2.95, 2.55)]
    else:
        back = 0.15 if kind == 'crew' else 1.05
        prof = [(back, floor)] + cutf + nose + [(1.55, 2.28), (1.20, 2.44), (back + 0.05, 2.44), (back, 2.36)]
    prism(A, B, 'veh_paint', '#ffffff', prof, -W, W, bev, 3 if hi else 1, taper=(1.45, 2.7, 0.92))
    ty = lambda z: 1 - 0.08 * min(1, max(0, (z - 1.45) / 1.25))
    top = (1.575, 2.34) if kind == 'panel' else (1.615, 2.22)
    foot = (2.34, 1.45)
    wy = W * ty(1.45) - 0.11
    if hi:
        ring = [(foot[0] + 0.025, -wy, foot[1]), (foot[0] + 0.025, wy, foot[1]), (top[0] + 0.025, W * ty(top[1]) - 0.13, top[1]), (top[0] + 0.025, -W * ty(top[1]) + 0.13, top[1])]
        tube(A, 'fix', 'rubber', BLACK, ring + ring[:1], 0.032, 6)
        for y in (-0.45, 0.2):                                   # wipers
            rod(A, 'fix', 'rubber', BLACK, (foot[0] + 0.05, y, foot[1] + 0.03), (foot[0] - 0.14, y + 0.45, foot[1] + 0.22), 0.012, 4)
    poly(A, 'fix', 'veh_glass', '#20303a', [(foot[0] + 0.02, -wy, foot[1]), (foot[0] + 0.02, wy, foot[1]), (top[0] + 0.02, W * ty(top[1]) - 0.13, top[1]), (top[0] + 0.02, -W * ty(top[1]) + 0.13, top[1])])
    for s in (-1, 1):
        def side(pts, mat, col, off):
            q = [(x, s * (W * ty(z) + off), z) for x, z in pts]
            poly(A, 'fix', mat, col, q if s < 0 else q[::-1])
        side([(1.07, 1.45), (2.27, 1.45), (1.63, 2.27), (1.07, 2.29)], 'rubber', BLACK, 0.007)
        side([(1.12, 1.50), (2.18, 1.50), (1.60, 2.22), (1.12, 2.24)], 'veh_glass', '#31454f', 0.014)
        if kind == 'crew':
            side([(0.29, 1.45), (1.03, 1.45), (1.03, 2.29), (0.29, 2.29)], 'rubber', BLACK, 0.007)
            side([(0.34, 1.50), (0.98, 1.50), (0.98, 2.24), (0.34, 2.24)], 'veh_glass', '#31454f', 0.014)
        if hi:
            strip(A, 'fix', 'rubber', DARK, s * (W + 0.006), [(1.04, 0.62), (1.04, 1.45)], 0.032, s)
            strip(A, 'fix', 'rubber', DARK, s * (W + 0.006), [(2.35, 0.62), (2.35, 1.38), (2.20, 1.45)], 0.032, s)
            box(A, 'fix', 'rubber', BLACK, 1.14, 1.38, *sorted((s * W, s * (W + 0.045))), 1.28, 1.34, 0.01)
            if kind == 'panel':
                strip(A, 'fix', 'rubber', DARK, s * (W + 0.008), [(-0.55, 1.42), (1.0, 1.42)], 0.04, s)
                strip(A, 'fix', 'rubber', DARK, s * (W + 0.006), [(-0.55, 0.62), (-0.55, 2.3), (1.04, 2.34), (1.04, 1.45)], 0.026, s)
                box(A, 'fix', 'rubber', BLACK, -0.45, -0.21, *sorted((s * W, s * (W + 0.045))), 1.20, 1.26, 0.01)
            strip(A, 'fix', 'rubber', BLACK, s * (W + 0.008), [(-2.9 if kind == 'panel' else back, 0.80), (RX - 0.5 if kind == 'panel' else 1.0, 0.80)], 0.10, s)
            strip(A, 'fix', 'rubber', BLACK, s * (W + 0.012), arch(FX, R, 0.49, FX - 0.47, FX + 0.47, floor, 8), 0.07, s)
        box(A, 'fix', 'rubber', BLACK, 2.12, 2.26, *sorted((s * (W + 0.02), s * (W + 0.24))), 1.45, 1.78, 0.03 if hi else 0)
        box(A, 'fix', 'metal', CHROME, 2.93, 2.965, *sorted((s * 0.59, s * 0.93)), 0.85, 1.06)
        box(A, 'fix', 'veh_glass', '#e6f0f6', 2.955, 3.02, *sorted((s * 0.62, s * 0.90)), 0.88, 1.03, 0.028 if hi else 0, 3)
        box(A, 'fix', 'metal', RED_L, -2.99, -2.93, *sorted((s * 0.86, s * 0.99)), 0.85, 1.45)
    box(A, 'fix', 'rubber', BLACK, 2.93, 3.0, -0.52, 0.52, 0.78, 1.10, 0.03 if hi else 0)
    box(A, 'fix', 'rubber', BLACK, 2.80, 3.02, -W + 0.06, W - 0.06, 0.40, 0.70, 0.06 if hi else 0, 2)
    box(A, 'fix', 'rubber', BLACK, -3.02, -2.86 if kind == 'panel' else -2.9, -W + 0.08, W - 0.08, 0.40, 0.56, 0.02 if hi else 0)
    box(A, 'fix', 'rubber', BLACK, -2.85, 2.6, -0.6, 0.6, 0.36, 0.56)
    if hi:
        for i in range(4):
            z = .823 + i*.074
            box(A, 'fix', 'metal', STEEL, 2.996, 3.014, -.485, .485, z, z+.015, .004)
        for side in (-1,1):
            y = side*.76
            box(A, 'fix', 'metal', AMBER, 2.979, 3.016, y-.14, y+.14, 1.036, 1.063, .006)
            box(A, 'fix', 'rubber', BLACK, 2.994, 3.027, y-.102, y+.102, .485, .596, .014)
            for offset in (-.072,.072):
                rod(A, 'fix', 'metal', LAMP, (3.012,y+offset,.956),(3.029,y+offset,.956), .05, 12)
            rod(A,'fix','rubber',BLACK,(2.21,side*.95,1.42),(2.21,side*1.19,1.52),.027,6)
            if kind == 'panel':
                box(A, 'fix', 'metal', STEEL, -2.57, -.58, *sorted((side*W,side*(W+.025))), 1.31,1.36,.009)
    if kind == 'crew':
        box(A, 'fix', 'metal', DARK, -2.95, 0.05, -1.0, 1.0, 0.82, 0.92)
        for s in (-1, 1):
            box(A, 'body', 'veh_paint', '#d8d8d8', -2.98, 0.02, *sorted((s * 1.0, s * 1.05)), 0.92, 1.32, 0.012 if hi else 0)
        box(A, 'body', 'veh_paint', '#d8d8d8', -3.0, -2.95, -1.05, 1.05, 0.92, 1.32)
        box(A, 'fix', 'paint', '#7a5a40', -2.93, 0.0, -0.97, 0.97, 0.92, 0.94)
    if kind == 'box':
        box(A, 'fix', 'paint', '#e6e7e4', -3.15, 0.95, -1.13, 1.13, 0.95, 3.0, 0.04 if hi else 0)
        box(A, 'fix', 'metal', STEEL, -3.16, 0.96, -1.14, 1.14, 0.90, 0.98)
    elif kind == 'panel' and hi:
        box(A, 'fix', 'rubber', DARK, -2.96, -2.95, -0.01, 0.01, 0.65, 2.45)
    for s in (-1, 1):
        wheel(A, FX, s * 0.88, R, R, 0.24, s, hi)
        wheel(A, RX, s * 0.88, R, R, 0.24, s, hi)
    return A


# ----------------------------------------------------------------------------------------------- passenger cars
CAR_MATS = {'body': ('body', 'veh_paint', '#ffffff'), 'glass_dark': ('fix', 'veh_glass', '#141c24'), 'trim': ('fix', 'rubber', '#15161a'),
            'wheel': ('fix', 'metal', '#3a3c40'), 'lamp_r': ('fix', 'paint', '#7a0a08'), 'lamp_w': ('fix', 'metal', '#c9ccd0')}
_parked = {}


def car(kind, hi):
    """a copy of one of the game's parked cars, turned to face +X"""
    if not _parked:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=P('game/assets/parked.glb'))
        for o in bpy.context.scene.objects:
            if o.type == 'MESH':
                _parked[o.name.split('.')[0]] = o
    src = _parked[kind]
    full = sum(len(p.vertices) - 2 for p in src.data.polygons)
    ob = src.copy()
    ob.data = src.data.copy()
    bpy.context.collection.objects.link(ob)
    mod = ob.modifiers.new('d', 'DECIMATE')
    mod.ratio = min(1.0, (2800 if hi else 600) / full)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    me.transform(src.matrix_world)
    me.transform(Matrix.Rotation(math.pi / 2, 4, 'Z'))
    names = [m.name.split('.')[0] for m in me.materials]
    A = Acc()
    for i, name in enumerate(names):
        part, mat, col = CAR_MATS.get(name, CAR_MATS['trim'])
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index != i], context='FACES')
        bm.faces.index_update()
        A.emit(bm, part, mat, col, 50.0)
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    print(f'car {kind}: {max(xs) - min(xs):.2f} x {max(ys) - min(ys):.2f} m, from {full} tris')
    bpy.data.objects.remove(ob)
    return A


# ----------------------------------------------------------------------------------------------- plant
def forklift(hi):
    A = Acc()
    Y, D = '#e2a916', DARK
    prism(A, 'fix', 'paint', Y, [(-1.25, 0.25), (0.65, 0.25), (0.75, 1.05), (-0.55, 1.12), (-0.75, 1.42), (-1.32, 1.42), (-1.42, 0.55)], -0.60, 0.60, 0.10, 2)
    for s in (-1, 1):
        wheel(A, 0.42, s * 0.62, 0.38, 0.38, 0.28, s, hi, rim=Y)
        wheel(A, -0.92, s * 0.55, 0.29, 0.29, 0.22, s, hi, rim=Y)
        for p0, p1 in (((0.55, s * 0.54, 1.05), (0.40, s * 0.54, 2.20)), ((-0.85, s * 0.54, 1.35), (-0.75, s * 0.54, 2.20))):
            rod(A, 'fix', 'metal', D, p0, p1, 0.035, 6)
        box(A, 'fix', 'metal', D, 0.86, 0.96, *sorted((s * 0.36, s * 0.46)), 0.08, 2.65)
        box(A, 'fix', 'metal', '#3c3f44', 1.04, 2.14, *sorted((s * 0.18, s * 0.32)), 0.04, 0.10)
        box(A, 'fix', 'metal', '#3c3f44', 1.00, 1.08, *sorted((s * 0.18, s * 0.32)), 0.06, 1.05)
        rod(A, 'fix', 'metal', CHROME, (0.80, s * 0.22, 0.4), (0.80, s * 0.22, 2.1), 0.04, 8)
    box(A, 'fix', 'paint', Y, -0.85, 0.48, -0.58, 0.58, 2.20, 2.27, 0.02)
    for z in (0.35, 1.0, 1.7, 2.55):
        box(A, 'fix', 'metal', D, 0.90, 0.99, -0.46, 0.46, z - 0.05, z + 0.05)
    box(A, 'fix', 'rubber', BLACK, -0.55, -0.20, -0.28, 0.28, 1.08, 1.28, 0.06)
    box(A, 'fix', 'rubber', BLACK, -0.68, -0.54, -0.28, 0.28, 1.2, 1.75, 0.05)
    rod(A, 'fix', 'rubber', BLACK, (0.45, 0, 1.05), (0.15, 0, 1.45), 0.03, 6)
    disc(A, 'fix', 'metal', AMBER, -0.6, 0.0, 2.35, 0.08, 8, 1)
    return A


def excavator(hi):
    """yellow mini excavator, boom folded in front"""
    A = Acc()
    Y = '#e5b11c'
    for s in (-1, 1):
        prism(A, 'fix', 'rubber', BLACK, [(-0.95, 0.0), (0.95, 0.0), (1.15, 0.2), (1.0, 0.45), (-1.0, 0.45), (-1.15, 0.2)], *sorted((s * 0.55, s * 0.90)), 0.05, 2)
        for x in (-0.82, 0.0, 0.82):
            disc(A, 'fix', 'metal', HUB, x, s * 0.905, 0.22, 0.17, 10, s)
    box(A, 'fix', 'metal', DARK, -0.4, 0.4, -0.55, 0.55, 0.25, 0.55)
    box(A, 'fix', 'metal', Y, 1.25, 1.38, -0.92, 0.92, 0.02, 0.42, 0.02)
    prism(A, 'fix', 'paint', Y, [(-1.2, 0.55), (0.75, 0.55), (0.75, 1.05), (-1.15, 1.20), (-1.28, 0.9)], -0.85, 0.85, 0.16, 3)
    box(A, 'fix', 'veh_glass', '#26333b', -0.45, 0.62, 0.0, 0.75, 1.18, 2.35, 0.08, 2)
    box(A, 'fix', 'rubber', DARK, -0.52, 0.68, -0.04, 0.80, 2.33, 2.46, 0.05, 2)
    for x in (-0.46, 0.63):
        for y in (0.0, 0.76):
            rod(A, 'fix', 'rubber', DARK, (x, y, 1.1), (x, y, 2.35), 0.035, 6)
    for p0, p1, r in (((0.6, -0.35, 0.9), (1.6, -0.35, 2.45), 0.15), ((1.6, -0.35, 2.45), (2.5, -0.35, 1.25), 0.11)):
        rod(A, 'fix', 'paint', Y, p0, p1, r, 6, r * 0.8)
    rod(A, 'fix', 'metal', CHROME, (0.95, -0.35, 0.95), (1.55, -0.35, 1.95), 0.045, 8)
    rod(A, 'fix', 'metal', CHROME, (1.75, -0.35, 2.5), (2.35, -0.35, 1.7), 0.04, 8)
    prism(A, 'fix', 'metal', '#4a4438', [(2.25, 0.75), (2.75, 0.55), (2.9, 0.95), (2.55, 1.3), (2.38, 1.25)], -0.62, -0.08, 0.02)
    return A


def army_truck(hi):
    """dark olive off-road 6x6 with a canvas back"""
    A = Acc()
    O, C = '#3f4630', '#4b5138'
    prism(A, 'fix', 'paint', O, [(1.2, 1.05), (3.3, 1.05), (3.35, 1.95), (2.55, 2.1), (2.35, 2.85), (1.2, 2.85)], -1.18, 1.18, 0.1, 2)
    front_quad(A, 'fix', 'veh_glass', '#1e2a2c', (2.55, 2.12), (2.36, 2.76), -1.0, 1.0, 0.03)
    for s in (-1, 1):
        side_poly(A, 'fix', 'veh_glass', '#1e2a2c', s * 1.186, [(1.5, 2.15), (2.35, 2.15), (2.2, 2.68), (1.5, 2.68)], s)
        box(A, 'fix', 'metal', LAMP, 3.33, 3.38, *sorted((s * 0.6, s * 0.85)), 1.45, 1.65)
        for x in (2.45, -1.0, -2.4):
            wheel(A, x, s * 1.02, 0.62, 0.62, 0.40, s, hi, rim=O)
    box(A, 'fix', 'metal', DARK, -3.2, 3.2, -0.55, 0.55, 0.9, 1.15)
    box(A, 'fix', 'paint', O, -3.25, 0.95, -1.2, 1.2, 1.35, 1.95, 0.04)
    prism(A, 'fix', 'paint', C, [(-3.2, 1.95), (0.9, 1.95), (0.85, 2.85), (0.55, 3.05), (-2.9, 3.05), (-3.15, 2.85)], -1.19, 1.19, 0.12, 3)
    box(A, 'fix', 'metal', DARK, 3.3, 3.5, -1.15, 1.15, 0.9, 1.2, 0.03)
    return A


MODELS = {
    'tractor_a': lambda hi: tractor('a', hi), 'tractor_b': lambda hi: tractor('b', hi),
    'trailer': lambda hi: trailer('box', hi), 'tanker': lambda hi: trailer('tank', hi, 11.0), 'container': container,
    'van_panel': lambda hi: van('panel', hi), 'van_crew': lambda hi: van('crew', hi), 'van_box': lambda hi: van('box', hi),
    'car_hatch': lambda hi: car('hatch', hi), 'car_estate': lambda hi: car('estate', hi), 'car_sedan': lambda hi: car('sedan', hi), 'car_suv': lambda hi: car('suv', hi),
    'forklift': forklift, 'excavator': excavator, 'army': army_truck,
}


def vehicles():
    out = {}
    for name, fn in MODELS.items():
        for lod, hi in ((0, True), (1, False)):
            A = fn(hi)
            tris = 0
            for (part, mat), (p, n, c) in A.d.items():
                k = f'{name}|{lod}|{part}|{mat}'
                out[k] = np.concatenate([np.array(p, np.float32), np.array(n, np.float32), np.array(c, np.float32)], 1)
                tris += len(p) // 3
            print(f'{name} lod{lod}: {tris} tris')
    os.makedirs(P('data/build/north'), exist_ok=True)
    np.savez_compressed(P('data/build/north/vehicles.npz'), **out)


vehicles()

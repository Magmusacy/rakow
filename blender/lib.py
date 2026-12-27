"""Raków 3D - shared Blender helpers (import from blender/*.py).

    import sys, os; sys.path.insert(0, os.path.dirname(__file__)); import lib

COORDINATES (Blender): X = x (east), Y = n (north), Z = h (up), metres. GLB export (+Y up) gives three.js
(x, h, -n). All functions take plan points as (x, n) and heights as h.
COLOURS: '#rrggbb' or sRGB (r,g,b) 0..1; stored linear in vertex attribute `Color`. None = near white.
MATERIALS: names from game/assets/tex/materials.json + paint, metal, glass, glass_lit, rubber, gold, emissive.
UVs are in metres (auto box projection; roofs: V runs up the slope).

GROUND
    lib.ground(x, n) -> h            bilinear terrain height (game/world/height.bin, else data/build/dtm.npy)
    lib.ground_min(pts) / ground_max(pts) / ground_avg(pts)
    lib.osm_ways() -> {way_id: {'tags':..., 'pts':[(x,n),...]}}

BUILDER (collects geometry; one Blender object per builder, one slot per material)
    B = lib.Builder()
    B.face(pts3d, mat, col=None, uv=None, smooth=False)        # CCW seen from the visible side
    B.quad(p0,p1,p2,p3, mat, col)                              # same
    B.box(x, n, h0, h1, w, d, mat, col, ang=0, bevel=0)        # w along direction `ang` (rad, CCW from east)
    B.obox(origin3, ax, ay, az, mat, col, bevel=0)             # box spanned by 3 edge vectors from a corner
    B.beam(p0, p1, w, t, mat, col)                             # rectangular bar between two 3D points
    B.cyl(p0, p1, r, mat, col, seg=8, r2=None, caps=True)
    B.tube(path3d, r, mat, col, seg=6, closed=False, caps=True, radii=None)   # swept circle (scrolls, pipes, wires)
    B.prism(poly2d, h0, h1, mat, col, top_mat=None, top_col=None, top=True, bottom=False)
    B.triangles                                                # current triangle count
    obj = B.to_object('name', origin=(0,0,0))                  # origin = node translation (pivot)

ARCHITECTURE
    lib.wall(B, a, b, h0, h1, mat, col, openings=[op,...], thick=0.0, base_h=None, dirt=0.35, top=None,
             cell=1.4 (tessellation step; 2.4 saves triangles), vary=0.09, uvk=1.0 (>1 = finer texture))
        Facade from plan point a to b, seen from OUTSIDE a is on the LEFT (outward normal = right-hand side
        of a->b, i.e. walk a footprint COUNTER-CLOCKWISE). top(u)->h optional sloped top (gable walls).
        op = lib.win(u, z, w, h, **style) | lib.door(u, z, w, h, **style) | lib.garage(u,z,w,h) | lib.hole(u,z,w,h)
             u = distance from a to the LEFT edge of the opening, z = sill height as absolute h.
             style: frame='#..', depth=0.12, sill=True, surround='#..' (painted band), mull=1 (vertical
             divisions), transom=0.0 (fraction), curtain='lace'|'blind'|'side'|None, lit=False,
             peak=0.0 (pointed triangular top, extra height), grille=False
    lib.walls(B, footprint, h0, h1, mat, col, openings={edge_index:[op,..]}, **kw)   # all edges of CCW polygon
    r = lib.Rect.fit(footprint)  | lib.Rect(cx, cn, ang, hu, hv)    # oriented rectangle, u = long axis in fit()
        r.pt(u, v) -> (x,n); r.corners() CCW: [(-,-),(+,-),(+,+),(-,+)]; r.hu, r.hv half sizes
    lib.hip_roof(B, rect, h_eave, rise, over=0.5, mat='roof_tile', col=.., soffit=.., thick=0.14, gutter='#..')
    lib.gable_roof(B, rect, h_eave, rise, over=0.4, over_gable=0.3, mat=.., col=.., wall_mat=None, wall_col=None,
                   gutter='#..', axis='u'|'v', gable_openings=([..],[..]))   # ridge parallel to axis
    lib.shed_roof(B, rect, h_low, h_high, low_side='-v'|'+v'|'-u'|'+u', over=.25, mat=.., col=.., wall_mat, wall_col)
    lib.gutter(B, p0, p1, col, r=0.065); lib.downpipe(B, top3, wall_xy, h_ground, col, r=0.045)
    lib.chimney(B, x, n, h0, h1, w, d, mat='brick_red', col=None, ang=0, cap=True, pipe=0.0)
    lib.balustrade(B, pts3d, h=1.05, col=.., spacing=0.13, r=0.009)   # pts at floor level
    lib.steps(B, a_xy, dir_xy, width, h_from, h_to, mat='concrete', col=None)

EXPORT / PREVIEW
    lib.reset_scene()
    lib.export_glb(path, objects)      # no textures embedded, vertex colours + metre UVs, no Draco
    lib.preview_materials()            # after export: plug texture library into materials for renders
    lib.sun_sky(); lib.render(path, cam3, target3, fov_deg=75, res=(960,720), samples=24)
    lib.colliders: helpers col_poly(pts,h0,h1), col_seg(a,b,r,h0,h1), col_cyl(c,r,h0,h1) -> dicts
"""
import bpy, json, math, os
import numpy as np
from mathutils import Vector, noise, geometry

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXDIR = os.path.join(ROOT, 'game/assets/tex')

# ---------------------------------------------------------------- ground / data
_dtm = None


def _load_dtm():
    """1801x1801 grid, 1 m, samples at integer (x, n) in [-900, 900], row 0 = south.
    Preference: game/world/height.bin (the terrain the game really renders, roads levelled),
    then data/build/dtm.npy (raw NMT)."""
    global _dtm
    if _dtm is not None:
        return _dtm
    hb = os.path.join(ROOT, 'game/world/height.bin')
    if os.path.exists(hb) and os.path.getsize(hb) == 1801 * 1801 * 2:
        _dtm = (np.fromfile(hb, '<u2').reshape(1801, 1801).astype(np.float32) / 1000 - 10)[::-1]
    else:
        _dtm = np.load(os.path.join(ROOT, 'data/build/dtm.npy'))[::-1]
    return _dtm


def ground(x, n):
    g = _load_dtm()
    fx = min(max(x + 900.0, 0), 1799.999)
    fy = min(max(n + 900.0, 0), 1799.999)
    j, i = int(fx), int(fy)
    tx, ty = fx - j, fy - i
    q = g[i:i + 2, j:j + 2]
    v = (q[0, 0] * (1 - tx) + q[0, 1] * tx) * (1 - ty) + (q[1, 0] * (1 - tx) + q[1, 1] * tx) * ty
    return float(v) if v == v else 0.0


def ground_min(pts):
    return min(ground(*p) for p in pts)


def ground_max(pts):
    return max(ground(*p) for p in pts)


def ground_avg(pts):
    return sum(ground(*p) for p in pts) / len(pts)


def wgs_to_local(lat, lon):
    """WGS84 -> local (x, n) (PUWG 1992 / EPSG:2180, GRS80 transverse Mercator)."""
    a, f = 6378137.0, 1 / 298.257222101
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    la, lo = math.radians(lat), math.radians(lon - 19.0)
    N = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
    T, C, A = math.tan(la) ** 2, ep2 * math.cos(la) ** 2, math.cos(la) * lo
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * la
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * la)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * la)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * la))
    k = 0.9993
    E = 500000 + k * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120)
    Nn = -5300000 + k * (M + N * math.tan(la) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24
                                                 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720))
    return (E - 644200, Nn - 313800)


def osm_ways():
    d = json.load(open(os.path.join(ROOT, 'data/raw/osm.json')))
    out = {}
    for e in d['elements']:
        if e['type'] == 'way' and 'geometry' in e:
            out[e['id']] = {'tags': e.get('tags', {}),
                            'pts': [wgs_to_local(g['lat'], g['lon']) for g in e['geometry']]}
    return out


# ---------------------------------------------------------------- colours
def lin(c):
    if c is None:
        c = (0.93, 0.93, 0.93)
    if isinstance(c, str):
        c = tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c[:3])


def shade(c, k):
    """multiply an sRGB colour by k"""
    if c is None:
        c = (0.93, 0.93, 0.93)
    if isinstance(c, str):
        c = tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return tuple(min(1, max(0, v * k)) for v in c)


def V(p, h=None):
    return Vector((p[0], p[1], h)) if h is not None else Vector(p)


# ---------------------------------------------------------------- builder
class Builder:
    def __init__(self):
        self.v = []      # positions
        self.f = []      # index lists
        self.fm = []     # material name per face
        self.fs = []     # smooth flag
        self.uv = []     # per loop
        self.col = []    # per loop (linear rgb)
        self.triangles = 0

    def face(self, pts, mat, col=None, uv=None, smooth=False, cols=None):
        pts = [Vector(p) for p in pts]
        if len(pts) < 3:
            return
        if uv is None:
            nrm = Vector((0, 0, 0))
            for i in range(len(pts)):
                p, q = pts[i], pts[(i + 1) % len(pts)]
                nrm += p.cross(q)
            nrm = (pts[1] - pts[0]).cross(pts[2] - pts[0]) if nrm.length < 1e-12 else nrm
            if nrm.length < 1e-12:
                return
            nrm.normalize()
            if abs(nrm.z) > 0.999:
                U, W = Vector((1, 0, 0)), Vector((0, 1, 0))
            else:
                U = Vector((0, 0, 1)).cross(nrm).normalized()
                W = nrm.cross(U)
            uv = [(p.dot(U), p.dot(W)) for p in pts]
        base = len(self.v)
        self.v.extend(pts)
        self.f.append(list(range(base, base + len(pts))))
        self.fm.append(mat)
        self.fs.append(smooth)
        self.uv.extend(uv)
        if cols is None:
            c = lin(col)
            cols = [c] * len(pts)
        self.col.extend(cols)
        self.triangles += len(pts) - 2

    def quad(self, p0, p1, p2, p3, mat, col=None, uv=None):
        self.face((p0, p1, p2, p3), mat, col, uv)

    def obox(self, o, ax, ay, az, mat, col=None, bevel=0.0, skip=()):
        o, ax, ay, az = Vector(o), Vector(ax), Vector(ay), Vector(az)
        if ax.cross(ay).dot(az) < 0:
            o, ax = o + ax, -ax
        if bevel > 0:
            return self._chamfer(o, ax, ay, az, mat, col, bevel)
        p = lambda i, j, k: o + ax * i + ay * j + az * k
        faces = {'-z': (p(0, 0, 0), p(0, 1, 0), p(1, 1, 0), p(1, 0, 0)),
                 '+z': (p(0, 0, 1), p(1, 0, 1), p(1, 1, 1), p(0, 1, 1)),
                 '-y': (p(0, 0, 0), p(1, 0, 0), p(1, 0, 1), p(0, 0, 1)),
                 '+x': (p(1, 0, 0), p(1, 1, 0), p(1, 1, 1), p(1, 0, 1)),
                 '+y': (p(1, 1, 0), p(0, 1, 0), p(0, 1, 1), p(1, 1, 1)),
                 '-x': (p(0, 1, 0), p(0, 0, 0), p(0, 0, 1), p(0, 1, 1))}
        for k, q in faces.items():
            if k not in skip:
                self.face(q, mat, col)

    def _chamfer(self, o, ax, ay, az, mat, col, b):
        L = [ax.length, ay.length, az.length]
        E = [ax / L[0], ay / L[1], az / L[2]]
        b = min(b, min(L) * 0.45)

        def p(c, inset):
            q = o.copy()
            for d in range(3):
                t = L[d] * c[d] + (0 if d == inset else (b if c[d] == 0 else -b))
                q += E[d] * t
            return q
        cen = o + (ax + ay + az) / 2

        def emit(pts):
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.dot(sum(pts, Vector()) / len(pts) - cen) < 0:
                pts = pts[::-1]
            self.face(pts, mat, col)
        for d in range(3):
            u, w = (d + 1) % 3, (d + 2) % 3
            for s in (0, 1):
                q = []
                for i, j in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    c = [0, 0, 0]
                    c[d], c[u], c[w] = s, i, j
                    q.append(p(c, d))
                emit(q)
        for d in range(3):  # edges parallel to d
            u, w = (d + 1) % 3, (d + 2) % 3
            for i in (0, 1):
                for j in (0, 1):
                    c0 = [0, 0, 0]
                    c1 = [0, 0, 0]
                    c0[u], c0[w], c1[u], c1[w], c1[d] = i, j, i, j, 1
                    emit([p(c0, u), p(c1, u), p(c1, w), p(c0, w)])
        for i in (0, 1):
            for j in (0, 1):
                for k in (0, 1):
                    c = [i, j, k]
                    emit([p(c, 0), p(c, 1), p(c, 2)])

    def box(self, x, n, h0, h1, w, d, mat, col=None, ang=0.0, bevel=0.0, skip=()):
        U = Vector((math.cos(ang), math.sin(ang), 0))
        W = Vector((-U.y, U.x, 0))
        o = Vector((x, n, h0)) - U * w / 2 - W * d / 2
        self.obox(o, U * w, W * d, (0, 0, h1 - h0), mat, col, bevel, skip)

    def beam(self, p0, p1, w, t, mat, col=None, bevel=0.0):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        if d.length < 1e-6:
            return
        dn = d.normalized()
        side = dn.cross(Vector((0, 0, 1)))
        if side.length < 1e-4:
            side = Vector((1, 0, 0))
        side.normalize()
        up = side.cross(dn)
        self.obox(p0 - side * w / 2 - up * t / 2, d, side * w, up * t, mat, col, bevel)

    def cyl(self, p0, p1, r, mat, col=None, seg=8, r2=None, caps=True):
        self.tube([p0, p1], r, mat, col, seg=seg, caps=caps, radii=[r, r if r2 is None else r2])

    def tube(self, path, r, mat, col=None, seg=6, closed=False, caps=True, radii=None, smooth=True):
        P = [Vector(p) for p in path]
        n = len(P)
        if n < 2:
            return
        T = []
        for i in range(n):
            a = P[(i - 1) % n] if (closed or i > 0) else P[i]
            b = P[(i + 1) % n] if (closed or i < n - 1) else P[i]
            T.append((b - a).normalized())
        ref = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
        N = (ref - T[0] * ref.dot(T[0])).normalized()
        rings, lens, s = [], [], 0.0
        for i in range(n):
            N = N - T[i] * N.dot(T[i])
            if N.length < 1e-6:
                N = T[i].orthogonal()
            N.normalize()
            Bn = T[i].cross(N)
            rr = r if radii is None else radii[i]
            rings.append([P[i] + (N * math.cos(2 * math.pi * k / seg) + Bn * math.sin(2 * math.pi * k / seg)) * rr
                          for k in range(seg)])
            if i:
                s += (P[i] - P[i - 1]).length
            lens.append(s)
        c = lin(col)
        per = 2 * math.pi * r
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            for k in range(seg):
                l = (k + 1) % seg
                u0, u1 = per * k / seg, per * (k + 1) / seg
                v1 = lens[j] if j else s + (P[0] - P[-1]).length
                self.face((rings[i][k], rings[i][l], rings[j][l], rings[j][k]), mat,
                          uv=[(u0, lens[i]), (u1, lens[i]), (u1, v1), (u0, v1)], smooth=smooth, cols=[c] * 4)
        if caps and not closed:
            self.face(rings[0][::-1], mat, col)
            self.face(rings[-1], mat, col)

    def prism(self, poly, h0, h1, mat, col=None, top_mat=None, top_col=None, top=True, bottom=False):
        poly = ccw(poly)
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            self.face((V(a, h0), V(b, h0), V(b, h1), V(a, h1)), mat, col)
        if top:
            self.face([V(p, h1) for p in poly], top_mat or mat, top_col if top_mat else col)
        if bottom:
            self.face([V(p, h0) for p in poly[::-1]], mat, col)

    def to_object(self, name, origin=(0, 0, 0), collection=None):
        o = Vector(origin)
        me = bpy.data.meshes.new(name)
        me.from_pydata([p - o for p in self.v], [], self.f)
        mats = sorted(set(self.fm))
        for m in mats:
            me.materials.append(material(m))
        idx = {m: i for i, m in enumerate(mats)}
        me.polygons.foreach_set('material_index', np.array([idx[m] for m in self.fm], np.int32))
        me.polygons.foreach_set('use_smooth', np.array(self.fs, bool))
        uvl = me.uv_layers.new(name='UVMap')
        uvl.data.foreach_set('uv', np.array(self.uv, np.float32).ravel())
        ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'CORNER')
        rgba = np.ones((len(self.col), 4), np.float32)
        rgba[:, :3] = np.array(self.col, np.float32)
        ca.data.foreach_set('color', rgba.ravel())
        me.color_attributes.active_color = ca
        me.update()
        ob = bpy.data.objects.new(name, me)
        ob.location = o
        (collection or bpy.context.scene.collection).objects.link(ob)
        return ob


def material(name):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
        m.use_backface_culling = False
    return m


# ---------------------------------------------------------------- polygons / rects
def area(poly):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) / 2


def ccw(poly):
    poly = [tuple(p[:2]) for p in poly]
    if len(poly) > 1 and math.dist(poly[0], poly[-1]) < 1e-3:
        poly = poly[:-1]
    return poly if area(poly) > 0 else poly[::-1]


class Rect:
    def __init__(self, cx, cn, ang, hu, hv):
        self.cx, self.cn, self.ang, self.hu, self.hv = cx, cn, ang, hu, hv
        self.U = (math.cos(ang), math.sin(ang))
        self.W = (-self.U[1], self.U[0])

    @staticmethod
    def fit(poly):
        poly = ccw(poly)
        best = None
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            c, s = math.cos(ang), math.sin(ang)
            us = [p[0] * c + p[1] * s for p in poly]
            vs = [-p[0] * s + p[1] * c for p in poly]
            A = (max(us) - min(us)) * (max(vs) - min(vs))
            if best is None or A < best[0] - 0.05:
                mu, mv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
                best = (A, ang, mu * c - mv * s, mu * s + mv * c, (max(us) - min(us)) / 2, (max(vs) - min(vs)) / 2)
        _, ang, cx, cn, hu, hv = best
        if hv > hu:
            ang, hu, hv = ang + math.pi / 2, hv, hu
        ang = (ang + math.pi / 2) % math.pi - math.pi / 2
        return Rect(cx, cn, ang, hu, hv)

    def pt(self, u, v):
        return (self.cx + self.U[0] * u + self.W[0] * v, self.cn + self.U[1] * u + self.W[1] * v)

    def corners(self, grow=0.0):
        a, b = self.hu + grow, self.hv + grow
        return [self.pt(-a, -b), self.pt(a, -b), self.pt(a, b), self.pt(-a, b)]

    def swapped(self):
        return Rect(self.cx, self.cn, self.ang + math.pi / 2, self.hv, self.hu)


# ---------------------------------------------------------------- openings
def _op(kind, u, z, w, h, **kw):
    d = dict(kind=kind, u=u, z=z, w=w, h=h)
    d.update(kw)
    return d


def win(u, z, w, h, **kw):
    return _op('window', u, z, w, h, **kw)


def door(u, z, w, h, **kw):
    return _op('door', u, z, w, h, **kw)


def garage(u, z, w, h, **kw):
    return _op('garage', u, z, w, h, **kw)


def hole(u, z, w, h, **kw):
    return _op('hole', u, z, w, h, **kw)


class _Frame:
    """wall-local frame: u along wall, z = absolute h, d = outward offset"""
    def __init__(self, a, b):
        self.a = Vector((a[0], a[1], 0))
        e = Vector((b[0] - a[0], b[1] - a[1], 0))
        self.L = e.length
        self.U = e / self.L
        self.N = Vector((self.U.y, -self.U.x, 0))

    def __call__(self, u, z, d=0.0):
        return self.a + self.U * u + self.N * d + Vector((0, 0, z))

    def box(self, B, u0, u1, z0, z1, d0, d1, mat, col, bevel=0.0):
        B.obox(self(u0, z0, d0), self.U * (u1 - u0), self.N * (d1 - d0), (0, 0, z1 - z0), mat, col, bevel)

    def rect(self, B, u0, u1, z0, z1, d, mat, col):
        B.face((self(u0, z0, d), self(u1, z0, d), self(u1, z1, d), self(u0, z1, d)), mat, col,
               uv=[(u0, z0), (u1, z0), (u1, z1), (u0, z1)])


def _vary(c, p, amp):
    k = 1 + amp * noise.noise(Vector((p.x * 0.7, p.y * 0.7, p.z * 0.9))) \
        + amp * 0.6 * noise.noise(Vector((p.x * 2.3 + 9, p.y * 2.3, p.z * 2.3)))
    return tuple(min(1, max(0, v * k)) for v in c)


def wall(B, a, b, h0, h1, mat, col=None, openings=(), thick=0.0, base_h=None, dirt=0.35, top=None, cell=1.4,
         vary=0.09, uvk=1.0):
    """uvk scales the wall UVs (>1 = smaller texture features)"""
    F = _Frame(a, b)
    L = F.L
    base = lin(col)
    if base_h is None:
        base_h = max(h0, ground_avg([a, b]))
    ops = []
    for o in openings:
        o = dict(o)
        o['u'] = min(max(o['u'], 0.02), L - o['w'] - 0.02)
        ops.append(o)
    us = {0.0, L}
    zs = {h0, h1}
    for o in ops:
        us |= {o['u'], o['u'] + o['w']}
        zs |= {o['z'], o['z'] + o['h'] + o.get('peak', 0)}
    for z in (base_h + 0.25, base_h + 0.7, base_h + 1.4, h1 - 0.45):
        if h0 < z < h1:
            zs.add(z)

    def refine(vals, step):
        vals = sorted(vals)
        out = [vals[0]]
        for x, y in zip(vals, vals[1:]):
            if y - x < 1e-4:
                continue
            k = max(1, int(math.ceil((y - x) / step)))
            out += [x + (y - x) * (i + 1) / k for i in range(k)]
        return out
    us, zs = refine(us, cell), refine(zs, cell)

    def tint(u, z):
        p = F(u, z)
        c = _vary(base, p, vary)
        if dirt:
            t = max(0.0, 1 - (z - base_h) / (0.9 + 0.5 * noise.noise(p * 1.3)))
            t = min(1.0, t)
            c = (c[0] * (1 - dirt * t), c[1] * (1 - dirt * t * 1.05), c[2] * (1 - dirt * t * 1.15))
            s = max(0.0, 1 - (h1 - z) / 0.45) * 0.25 * dirt * (1 + noise.noise(p * 0.8))
            c = tuple(v * (1 - s) for v in c)
        return c

    def emit(pts2, d=0.0, rev=False):
        pts = [F(u, z, d) for u, z in pts2]
        uv = [(u * uvk, z * uvk) for u, z in pts2]
        cols = [tint(u, z) for u, z in pts2]
        if rev:
            pts, uv, cols = pts[::-1], uv[::-1], cols[::-1]
        B.face(pts, mat, uv=uv, cols=cols)

    for u0, u1 in zip(us, us[1:]):
        for z0, z1 in zip(zs, zs[1:]):
            mu, mz = (u0 + u1) / 2, (z0 + z1) / 2
            if any(o['u'] - 1e-5 < mu < o['u'] + o['w'] + 1e-5 and o['z'] - 1e-5 < mz < o['z'] + o['h'] + o.get('peak', 0)
                   for o in ops):
                continue
            q = [(u0, z0), (u1, z0), (u1, z1), (u0, z1)]
            if top:
                t0, t1 = top(u0), top(u1)
                if z0 >= max(t0, t1) - 1e-6:
                    continue
                q = [(u0, min(z0, t0)), (u1, min(z0, t1)), (u1, min(z1, t1)), (u0, min(z1, t0))]
                q = [p for i, p in enumerate(q) if math.dist(p, q[i - 1]) > 1e-4]
                if len(q) < 3:
                    continue
            emit(q)
            if thick:
                emit(q, -thick, True)
    if thick:
        for u, rev in ((0.0, True), (L, False)):
            q = [F(u, h0, 0), F(u, h0, -thick), F(u, top(u) if top else h1, -thick), F(u, top(u) if top else h1, 0)]
            B.face(q if not rev else q[::-1], mat, col)
        k = len(us) - 1
        for u0, u1 in zip(us, us[1:]):
            t0, t1 = (top(u0), top(u1)) if top else (h1, h1)
            B.face((F(u0, t0, 0), F(u1, t1, 0), F(u1, t1, -thick), F(u0, t0, -thick)), mat, col)
    for o in ops:
        _opening(B, F, o, mat, col, emit)
    return F


def _opening(B, F, o, mat, col, emit):
    u0, u1, z0, z1 = o['u'], o['u'] + o['w'], o['z'], o['z'] + o['h']
    peak = o.get('peak', 0)
    um = (u0 + u1) / 2
    d = o.get('depth', 0.12)
    kind = o['kind']
    rc = shade(col, 0.82)
    # reveals
    B.face((F(u0, z0), F(u1, z0), F(u1, z0, -d), F(u0, z0, -d)), mat, rc)
    B.face((F(u0, z0), F(u0, z0, -d), F(u0, z1, -d), F(u0, z1)), mat, rc)
    B.face((F(u1, z0, -d), F(u1, z0), F(u1, z1), F(u1, z1, -d)), mat, rc)
    if peak:
        zp = z1 + peak
        emit([(u0, z1), (um, zp), (u0, zp)])
        emit([(u1, z1), (u1, zp), (um, zp)])
        B.face((F(u0, z1), F(u0, z1, -d), F(um, zp, -d), F(um, zp)), mat, rc)
        B.face((F(um, zp), F(um, zp, -d), F(u1, z1, -d), F(u1, z1)), mat, rc)
    else:
        B.face((F(u0, z1, -d), F(u1, z1, -d), F(u1, z1), F(u0, z1)), mat, rc)
    if kind == 'hole':
        return
    fc = o.get('frame', '#e8e6df' if kind == 'window' else '#5a3a24')
    if kind == 'garage':
        F.rect(B, u0, u1, z0, z1, -d, 'metal', fc)
        z = z0 + 0.02
        while z < z1 - 0.05:
            F.box(B, u0 + 0.03, u1 - 0.03, z, z + 0.035, -d, -d + 0.025, 'metal', shade(fc, 0.85))
            z += 0.21
        F.box(B, um - 0.09, um + 0.09, z0 + 0.95, z0 + 1.0, -d, -d + 0.07, 'metal', '#222222')
        return
    fw = o.get('fw', 0.07)
    if o.get('surround'):
        s, bw = o['surround'], 0.11
        F.box(B, u0 - bw, u0, z0 - bw, z1 + bw, 0, 0.022, 'paint', s, 0.006)
        F.box(B, u1, u1 + bw, z0 - bw, z1 + bw, 0, 0.022, 'paint', s, 0.006)
        F.box(B, u0, u1, z1, z1 + bw, 0, 0.022, 'paint', s, 0.006)
    wmat = 'paint'
    F.box(B, u0, u0 + fw, z0, z1, -d, -d + 0.055, wmat, fc, 0.006)
    F.box(B, u1 - fw, u1, z0, z1, -d, -d + 0.055, wmat, fc, 0.006)
    F.box(B, u0 + fw, u1 - fw, z0, z0 + fw, -d, -d + 0.05, wmat, fc, 0.006)
    if peak:
        zp = z1 + peak
        B.beam(F(u0 + fw / 2, z1, -d + 0.03), F(um, zp - fw / 2, -d + 0.03), 0.055, fw, wmat, fc)
        B.beam(F(um, zp - fw / 2, -d + 0.03), F(u1 - fw / 2, z1, -d + 0.03), 0.055, fw, wmat, fc)
        F.box(B, u0 + fw, u1 - fw, z1 - fw / 2, z1 + fw / 2, -d, -d + 0.045, wmat, fc)
        B.face((F(u0, z1, -d), F(u1, z1, -d), F(um, zp, -d)), 'glass', '#232a30')
    else:
        F.box(B, u0 + fw, u1 - fw, z1 - fw, z1, -d, -d + 0.055, wmat, fc, 0.006)
    if kind == 'door':
        dc = o.get('leaf', fc)
        lm = o.get('leaf_mat', 'wood_clean')
        F.rect(B, u0 + fw, u1 - fw, z0, z1 - fw, -d + 0.008, lm, dc)
        n = o.get('panels', 3)
        ph = (z1 - z0 - fw - 0.25) / n
        for i in range(n):
            zz = z0 + 0.18 + i * ph
            F.box(B, u0 + fw + 0.11, u1 - fw - 0.11, zz, zz + ph - 0.1, -d, -d + 0.028, lm, shade(dc, 1.08), 0.012)
        if o.get('glazed'):
            F.box(B, um - 0.09, um + 0.09, z1 - 0.75, z1 - 0.28, -d + 0.02, -d + 0.035, 'glass', '#2a3035')
        B.cyl(F(u1 - fw - 0.1, z0 + 1.02, -d + 0.02), F(u1 - fw - 0.1, z0 + 1.02, -d + 0.09), 0.016, 'metal', '#b8a86a', 8)
        F.box(B, u1 - fw - 0.2, u1 - fw - 0.09, z0 + 1.0, z0 + 1.035, -d + 0.06, -d + 0.09, 'metal', '#b8a86a')
        F.box(B, u0 - 0.05, u1 + 0.05, z0 - 0.06, z0 + 0.012, -d, 0.09, 'concrete', '#9a958c', 0.01)
        return
    # window
    gm, gc = ('glass_lit', '#e8b060') if o.get('lit') else ('glass', o.get('glass', '#27313a'))
    F.rect(B, u0 + fw, u1 - fw, z0 + fw, z1 - fw, -d + 0.008, gm, gc)
    mull = o.get('mull', 1 if o['w'] > 0.75 else 0)
    for i in range(1, mull + 1):
        x = u0 + (u1 - u0) * i / (mull + 1)
        F.box(B, x - 0.032, x + 0.032, z0 + fw, z1 - fw, -d + 0.005, -d + 0.048, wmat, fc, 0.005)
    tr = o.get('transom', 0)
    if tr:
        zz = z1 - (z1 - z0) * tr
        F.box(B, u0 + fw, u1 - fw, zz - 0.028, zz + 0.028, -d + 0.005, -d + 0.045, wmat, fc, 0.005)
    cur = o.get('curtain')
    iu0, iu1, iz0, iz1 = u0 + fw, u1 - fw, z0 + fw, z1 - fw
    dc = -d + 0.014
    if cur in ('lace', 'side'):
        # soft folds: one continuous wavy sheet, shading carried by per-vertex colour
        W, H = iu1 - iu0, iz1 - iz0
        if cur == 'lace':
            spans = [(iu0, iu1)]
        else:
            spans = [(iu0, iu0 + W * 0.27), (iu1 - W * 0.27, iu1)]
        fold = 0.14
        for a, b in spans:
            nf = max(8, int((b - a) / 0.022))
            row = []
            for i in range(nf + 1):
                s_ = a + (b - a) * i / nf
                ph = 2 * math.pi * (s_ - a) / fold
                k = 0.40 + 0.09 * math.cos(ph) + 0.025 * math.sin(ph * 0.43 + 1.0)
                scal = math.sin(math.pi * ((s_ - a) / 0.28 % 1.0))
                zb = iz0 + H * (0.17 - 0.035 * scal) if cur == 'lace' else iz0 + H * 0.035
                row.append((s_, zb, dc + 0.006 * math.sin(ph), (k * 1.02, k, k * 0.94)))
            for (s0, z0_, d0, c0), (s1, z1_, d1, c1) in zip(row, row[1:]):
                B.face((F(s0, z0_, d0), F(s1, z1_, d1), F(s1, iz1, d1), F(s0, iz1, d0)), 'paint',
                       cols=[c0, c1, c1, c0])
    elif cur == 'blind':
        drop = o.get('drop', 0.55)
        z = iz1
        while z > iz1 - (iz1 - iz0) * drop:
            F.box(B, iu0, iu1, z - 0.045, z, dc - 0.004, dc + 0.012, 'paint', '#d9d5c8', 0.004)
            z -= 0.052
    if o.get('grille'):
        k = max(2, int((u1 - u0) / 0.14))
        for i in range(1, k):
            x = u0 + (u1 - u0) * i / k
            B.cyl(F(x, z0, -0.02), F(x, z1, -0.02), 0.007, 'metal', '#201d1b', 5)
        for z in (z0 + 0.12, z1 - 0.12):
            B.cyl(F(u0, z, -0.02), F(u1, z, -0.02), 0.009, 'metal', '#201d1b', 5)
    if o.get('sill', True):
        sc = o.get('sill_col', '#b9b6ae')
        F.box(B, u0 - 0.06, u1 + 0.06, z0 - 0.045, z0 + 0.008, -d + 0.02, 0.07, 'metal', sc, 0.008)


def walls(B, footprint, h0, h1, mat, col=None, openings=None, **kw):
    p = ccw(footprint)
    openings = openings or {}
    for i in range(len(p)):
        wall(B, p[i], p[(i + 1) % len(p)], h0, h1, mat, col, openings.get(i, ()), **kw)


# ---------------------------------------------------------------- roofs
def _roof_slab(B, pts, mat, col, thick, soffit, edge_col, soffit_mat='paint'):
    """pts: CCW (seen from above) roof plane, first edge = eave. Adds top, underside, edges."""
    pts = [Vector(p) for p in pts]
    e = (pts[1] - pts[0]).normalized()
    nrm = (pts[1] - pts[0]).cross(pts[-1] - pts[0]).normalized()
    up = nrm.cross(e)
    uv = [((p - pts[0]).dot(e), (p - pts[0]).dot(up)) for p in pts]
    base = lin(col)
    B.face(pts, mat, uv=uv, cols=[_vary(base, p, 0.1) for p in pts])
    low = [p - Vector((0, 0, thick)) for p in pts]
    B.face(low[::-1], soffit_mat, soffit)
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        B.face((low[i], low[j], pts[j], pts[i]), 'metal', edge_col)


def gutter(B, p0, p1, col='#5b3a2c', r=0.065):
    B.tube([p0, p1], r, 'metal', col, seg=8, caps=True)
    p0, p1 = Vector(p0), Vector(p1)
    n = int((p1 - p0).length / 0.9)
    for i in range(1, n + 1):
        p = p0.lerp(p1, (i - 0.5) / n)
        B.tube([p + Vector((0, 0, r + 0.01)), p, p - Vector((0, 0, r + 0.008))], 0.008, 'metal', col, seg=4)


def downpipe(B, top, wall_xy, h_ground, col='#5b3a2c', r=0.045):
    top = Vector(top)
    w = Vector((wall_xy[0], wall_xy[1], top.z - 0.45))
    path = [top, top - Vector((0, 0, 0.12)), w, Vector((w.x, w.y, h_ground + 0.3)),
            Vector((w.x, w.y, h_ground + 0.3)) + (Vector((top.x, top.y, 0)) - Vector((w.x, w.y, 0))).normalized() * 0.22
            - Vector((0, 0, 0.12))]
    B.tube(path, r, 'metal', col, seg=8)
    z = h_ground + 0.8
    while z < w.z:
        B.cyl((w.x, w.y, z), (w.x, w.y, z + 0.04), r + 0.012, 'metal', col, 8)
        z += 1.7


def hip_roof(B, r, h_eave, rise, over=0.5, mat='roof_tile', col='#8a5a4a', soffit='#8a4a38', thick=0.14,
             gutter_col='#5b3a2c', edge_col=None, ridge_col=None):
    a, b = r.hu + over, r.hv + over
    eave_z = h_eave - over * rise / max(r.hv, 0.1) * 0.5 + thick
    top_z = h_eave + rise + thick
    ru = max(0.0, a - b)
    c = [V(r.pt(-a, -b), eave_z), V(r.pt(a, -b), eave_z), V(r.pt(a, b), eave_z), V(r.pt(-a, b), eave_z)]
    R0, R1 = V(r.pt(-ru, 0), top_z), V(r.pt(ru, 0), top_z)
    planes = [[c[0], c[1], R1, R0], [c[1], c[2], R1], [c[2], c[3], R0, R1], [c[3], c[0], R0]]
    for p in planes:
        if (p[-1] - p[-2]).length < 1e-4:
            p = p[:-1]
        _roof_slab(B, p, mat, col, thick, soffit, edge_col or soffit)
    rc = ridge_col or shade(col, 0.9)
    for p0, p1 in ((R0, R1), (c[0], R0), (c[3], R0), (c[1], R1), (c[2], R1)):
        if (p1 - p0).length > 0.05:
            B.tube([p0 + Vector((0, 0, 0.02)), p1 + Vector((0, 0, 0.03))], 0.075, 'metal', rc, seg=6)
    if gutter_col:
        z = eave_z - thick - 0.02
        o = 0.05
        g = [V(r.pt(-a - o, -b - o), z), V(r.pt(a + o, -b - o), z), V(r.pt(a + o, b + o), z), V(r.pt(-a - o, b + o), z)]
        for i in range(4):
            gutter(B, g[i], g[(i + 1) % 4], gutter_col)
    return eave_z


def gable_roof(B, r, h_eave, rise, over=0.4, over_gable=0.3, mat='roof_tile', col='#8a4a3a', soffit='#6b4a38',
               thick=0.12, wall_mat=None, wall_col=None, gutter_col='#777777', axis='u', edge_col=None,
               gable_openings=((), ())):
    if axis == 'v':
        r = r.swapped()
    k = rise / r.hv
    a, b = r.hu + over_gable, r.hv + over
    ez = h_eave - over * k + thick
    tz = h_eave + rise + thick
    R0, R1 = V(r.pt(-a, 0), tz), V(r.pt(a, 0), tz)
    for p in ([V(r.pt(-a, -b), ez), V(r.pt(a, -b), ez), R1, R0], [V(r.pt(a, b), ez), V(r.pt(-a, b), ez), R0, R1]):
        _roof_slab(B, p, mat, col, thick, soffit, edge_col or soffit)
    B.tube([R0 + Vector((0, 0, 0.02)), R1 + Vector((0, 0, 0.02))], 0.085, 'metal', shade(col, 0.85), seg=6)
    if wall_mat:
        c = r.corners()
        for (i, j), ops in zip(((1, 2), (3, 0)), gable_openings):
            L = 2 * r.hv
            wall(B, c[i], c[j], h_eave, h_eave + rise, wall_mat, wall_col, ops, dirt=0, base_h=h_eave - 3,
                 top=lambda u, L=L: h_eave + rise * max(0.0, 1 - abs(u - L / 2) / (L / 2)))
    if gutter_col:
        z = ez - thick - 0.02
        for s in (-1, 1):
            gutter(B, V(r.pt(-a, s * (b + 0.05)), z), V(r.pt(a, s * (b + 0.05)), z), gutter_col)
    return ez


def shed_roof(B, r, h_low, h_high, low_side='-v', over=0.25, mat='roof_corrugated', col='#8b8b86', soffit='#5a5650',
              thick=0.05, wall_mat=None, wall_col=None, gutter_col=None, edge_col=None):
    if low_side in ('-u', '+u'):
        r = r.swapped()   # new v = old -u
        low_side = '+v' if low_side == '-u' else '-v'
    s = -1 if low_side == '-v' else 1
    k = (h_high - h_low) / (2 * r.hv)
    a, b = r.hu + over, r.hv + over
    zl, zh = h_low - over * k + thick, h_high + over * k + thick
    if s == -1:
        p = [V(r.pt(-a, -b), zl), V(r.pt(a, -b), zl), V(r.pt(a, b), zh), V(r.pt(-a, b), zh)]
    else:
        p = [V(r.pt(a, b), zl), V(r.pt(-a, b), zl), V(r.pt(-a, -b), zh), V(r.pt(a, -b), zh)]
    _roof_slab(B, p, mat, col, thick, soffit, edge_col or soffit)
    if wall_mat:
        lo, hi = s * r.hv, -s * r.hv
        for e in (-r.hu, r.hu):
            a2, b2 = (r.pt(e, -r.hv), r.pt(e, r.hv)) if e > 0 else (r.pt(e, r.hv), r.pt(e, -r.hv))
            L = 2 * r.hv
            first_is_low = (lo < 0) == (e > 0)
            f = (lambda u, L=L, q=first_is_low: h_low + (h_high - h_low) * (u / L if q else 1 - u / L))
            wall(B, a2, b2, h_low, h_high, wall_mat, wall_col, dirt=0, base_h=h_low - 3, top=f)
        a2, b2 = (r.pt(r.hu, hi), r.pt(-r.hu, hi)) if hi > 0 else (r.pt(-r.hu, hi), r.pt(r.hu, hi))
        wall(B, a2, b2, h_low, h_high, wall_mat, wall_col, dirt=0, base_h=h_low - 3)
    if gutter_col:
        gutter(B, p[0] - Vector((0, 0, thick + 0.04)), p[1] - Vector((0, 0, thick + 0.04)), gutter_col)


# ---------------------------------------------------------------- details
def chimney(B, x, n, h0, h1, w=0.5, d=0.5, mat='brick_red', col=None, ang=0.0, cap=True, pipe=0.0):
    B.box(x, n, h0, h1, w, d, mat, col, ang, 0.012, skip=())
    if cap:
        B.box(x, n, h1, h1 + 0.07, w + 0.12, d + 0.12, 'concrete', '#8d8982', ang, 0.015)
        B.box(x, n, h1 + 0.07, h1 + 0.13, w * 0.5, d * 0.5, 'metal', '#3a3a3a', ang, 0.006)
    if pipe:
        B.cyl((x, n, h1), (x, n, h1 + pipe), 0.09, 'metal', '#b9bcc0', 10)
        B.cyl((x, n, h1 + pipe + 0.05), (x, n, h1 + pipe + 0.13), 0.14, 'metal', '#b9bcc0', 10, r2=0.04)


def balustrade(B, pts, h=1.05, col='#3a3634', spacing=0.13, r=0.009, mat='metal'):
    pts = [Vector(p) for p in pts]
    up = Vector((0, 0, 1))
    for p0, p1 in zip(pts, pts[1:]):
        L = (p1 - p0).length
        B.beam(p0 + up * h, p1 + up * h, 0.055, 0.035, mat, col, 0.008)
        B.beam(p0 + up * (h - 0.1), p1 + up * (h - 0.1), 0.02, 0.02, mat, col)
        B.beam(p0 + up * 0.1, p1 + up * 0.1, 0.03, 0.02, mat, col)
        n = max(1, int(L / spacing))
        for i in range(1, n):
            p = p0.lerp(p1, i / n)
            B.tube([p + up * 0.1, p + up * (h - 0.02)], r, mat, col, seg=5, caps=False)
    for p in pts:
        B.beam(p, p + up * (h + 0.03), 0.045, 0.045, mat, col, 0.006)


def steps(B, a, d, width, h_from, h_to, mat='concrete', col=None, tread=0.29):
    """stairs starting at plan point a (bottom front centre) going in plan direction d up to h_to"""
    d = Vector((d[0], d[1], 0)).normalized()
    side = Vector((-d.y, d.x, 0))
    n = max(1, int(round((h_to - h_from) / 0.17)))
    rh = (h_to - h_from) / n
    for i in range(n):
        o = Vector((a[0], a[1], h_from - 0.4)) + d * tread * i - side * width / 2
        B.obox(o, d * (tread * (n - i)), side * width, (0, 0, 0.4 + rh * (i + 1)), mat, col, 0.012)


# ---------------------------------------------------------------- colliders
def col_poly(pts, h0, h1):
    return {"t": "poly", "p": [[round(p[0], 3), round(p[1], 3)] for p in pts], "h0": round(h0, 2), "h1": round(h1, 2)}


def col_seg(a, b, r, h0, h1):
    return {"t": "seg", "a": [round(a[0], 3), round(a[1], 3)], "b": [round(b[0], 3), round(b[1], 3)], "r": r,
            "h0": round(h0, 2), "h1": round(h1, 2)}


def col_cyl(c, r, h0, h1):
    return {"t": "cyl", "c": [round(c[0], 3), round(c[1], 3)], "r": r, "h0": round(h0, 2), "h1": round(h1, 2)}


# ---------------------------------------------------------------- scene / export / preview
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def export_glb(path, objects=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.object.select_all(action='DESELECT')
    objs = objects or [o for o in bpy.context.scene.collection.all_objects if o.type == 'MESH']
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_image_format='NONE',
                              export_yup=True, export_apply=True, export_normals=True, export_texcoords=True,
                              export_vertex_color='ACTIVE', export_all_vertex_colors=True,
                              export_active_vertex_color_when_no_material=True,
                              export_draco_mesh_compression_enable=False, export_animations=False,
                              export_cameras=False, export_lights=False)


_SIMPLE = {'paint': (0.6, 0.0), 'metal': (0.45, 0.6), 'glass': (0.06, 0.0), 'glass_lit': (0.2, 0.0),
           'rubber': (0.9, 0.0), 'gold': (0.3, 1.0), 'emissive': (0.5, 0.0)}


def preview_materials():
    lib = json.load(open(os.path.join(TEXDIR, 'materials.json')))
    for m in bpy.data.materials:
        name = m.name.split('.')[0]
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        bs = nt.nodes.new('ShaderNodeBsdfPrincipled')
        nt.links.new(bs.outputs[0], out.inputs[0])
        vc = nt.nodes.new('ShaderNodeVertexColor')
        vc.layer_name = 'Color'
        base = vc.outputs['Color']
        rough, metal = _SIMPLE.get(name, (0.82, 0.0))
        bs.inputs['Roughness'].default_value = rough
        bs.inputs['Metallic'].default_value = metal
        info = lib.get(name)
        if info:
            uv = nt.nodes.new('ShaderNodeUVMap')
            mp = nt.nodes.new('ShaderNodeMapping')
            s = 1 / info['size']
            mp.inputs['Scale'].default_value = (s, s, s)
            nt.links.new(uv.outputs[0], mp.inputs[0])
            tx = nt.nodes.new('ShaderNodeTexImage')
            tx.image = bpy.data.images.load(os.path.join(TEXDIR, name + '_d.jpg'), check_existing=True)
            nt.links.new(mp.outputs[0], tx.inputs[0])
            col = tx.outputs['Color']
            if info.get('tint'):
                # like the game: texture luminance-ish modulated by the tint
                bw = nt.nodes.new('ShaderNodeHueSaturation')
                bw.inputs['Saturation'].default_value = 0.25
                bw.inputs['Value'].default_value = 1.6
                nt.links.new(col, bw.inputs['Color'])
                col = bw.outputs['Color']
            mix = nt.nodes.new('ShaderNodeMix')
            mix.data_type = 'RGBA'
            mix.blend_type = 'MULTIPLY'
            mix.inputs[0].default_value = 1.0
            nt.links.new(col, mix.inputs[6])
            nt.links.new(vc.outputs['Color'], mix.inputs[7])
            base = mix.outputs[2]
            np_ = os.path.join(TEXDIR, name + '_n.webp')
            if os.path.exists(np_):
                tn = nt.nodes.new('ShaderNodeTexImage')
                tn.image = bpy.data.images.load(np_, check_existing=True)
                tn.image.colorspace_settings.name = 'Non-Color'
                nt.links.new(mp.outputs[0], tn.inputs[0])
                nm = nt.nodes.new('ShaderNodeNormalMap')
                nm.uv_map = 'UVMap'
                nt.links.new(tn.outputs[0], nm.inputs['Color'])
                nt.links.new(nm.outputs[0], bs.inputs['Normal'])
        nt.links.new(base, bs.inputs['Base Color'])
        if name in ('glass_lit', 'emissive'):
            nt.links.new(base, bs.inputs['Emission Color'])
            bs.inputs['Emission Strength'].default_value = 1.5


def sun_sky(azimuth=250, elevation=28, strength=3.5):
    sc = bpy.context.scene
    w = bpy.data.worlds.new('w')
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes['Background']
    bg.inputs[0].default_value = (0.42, 0.56, 0.85, 1)
    bg.inputs[1].default_value = 0.75
    l = bpy.data.lights.new('sun', 'SUN')
    l.energy = strength
    l.color = (1.0, 0.91, 0.78)
    l.angle = math.radians(0.6)
    o = bpy.data.objects.new('sun', l)
    sc.collection.objects.link(o)
    az, el = math.radians(azimuth), math.radians(elevation)
    d = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()


def render(path, cam, target, fov=75, res=(960, 720), samples=24):
    sc = bpy.context.scene
    c = bpy.data.cameras.new('c')
    c.angle = math.radians(fov)
    c.clip_end = 3000
    o = bpy.data.objects.new('c', c)
    sc.collection.objects.link(o)
    o.location = cam
    o.rotation_euler = (Vector(target) - Vector(cam)).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = o
    sc.render.engine = 'BLENDER_EEVEE'
    try:
        sc.eevee.taa_render_samples = samples
        sc.eevee.use_shadows = True
        sc.eevee.use_raytracing = True
    except AttributeError:
        pass
    sc.view_settings.view_transform = 'AgX'
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    sc.render.image_settings.file_format = 'JPEG' if path.endswith('.jpg') else 'PNG'
    bpy.ops.render.render(write_still=True)

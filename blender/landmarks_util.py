"""Helpers for blender/landmarks*.py (on top of lib.py, which is not edited here)."""
import math
import bpy
from mathutils import Vector, noise, geometry
import lib

COL = []   # colliders collected by all landmark modules
RAMPS = []  # walkable stair surfaces: {'poly': [[x, n]], 'profile': [[x, n, h]]}


def stairs(B, foot, up, width, h0, h1, n, tread, mat, col):
    """flight of n steps; foot = bottom front centre in plan, up = climbing direction"""
    d = Vector((up[0], up[1], 0)).normalized()
    side = Vector((-d.y, d.x, 0))
    rh = (h1 - h0) / n
    for i in range(n):
        o = Vector((foot[0], foot[1], h0 - 0.5)) + d * (tread * i) - side * (width / 2)
        B.obox(o, d * (tread * (n - i)), side * width, (0, 0, 0.5 + rh * (i + 1)), mat, col, 0.012)


def ramp(points, width):
    """points = [(x, n, h), ...] along the walking line; registers the walkable surface"""
    pts = [Vector((p[0], p[1])) for p in points]
    left, right = [], []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        s = Vector((-d.y, d.x)) * (width / 2)
        left.append(p + s)
        right.append(p - s)
    RAMPS.append({'poly': [[round(float(q.x), 2), round(float(q.y), 2)] for q in left + right[::-1]],
                  'profile': [[round(float(v), 2) for v in p] for p in points]})




def cp(pts, h0, h1):
    COL.append(lib.col_poly(pts, h0, h1))


def cs(a, b, r, h0, h1):
    COL.append(lib.col_seg(a, b, r, h0, h1))


def cc(c, r, h0, h1):
    COL.append(lib.col_cyl(c, r, h0, h1))


class Local:
    """local plan frame: s along axis `a`, t to the right of it"""

    def __init__(self, origin, ang):
        self.o = (origin[0], origin[1])
        self.a = (math.cos(ang), math.sin(ang))
        self.r = (self.a[1], -self.a[0])
        self.ang = ang

    def __call__(self, s, t):
        return (self.o[0] + self.a[0] * s + self.r[0] * t, self.o[1] + self.a[1] * s + self.r[1] * t)

    def p3(self, s, t, h):
        x, n = self(s, t)
        return Vector((x, n, h))


def tone(c, p, amp=0.07):
    k = 1 + amp * noise.noise(Vector((p[0] * 0.45, p[1] * 0.45, p[2] * 0.55))) \
        + amp * 0.7 * noise.noise(Vector((p[0] * 2.1 + 7, p[1] * 2.1, p[2] * 1.4)))
    return tuple(min(1.0, max(0.0, v * k)) for v in c)


def weather(base, p, ground_h, top_h, dirt):
    c = tone(base, p)
    if dirt and ground_h is not None:
        t = min(1.0, max(0.0, 1 - (p[2] - ground_h) / (1.1 + 0.7 * noise.noise(p * 0.9))))
        c = (c[0] * (1 - dirt * t), c[1] * (1 - dirt * t * 1.07), c[2] * (1 - dirt * t * 1.2))
        if top_h is not None:
            s = max(0.0, 1 - (top_h - p[2]) / 0.9)
            st = max(0.0, noise.noise(Vector((p[0] * 3.1, p[1] * 3.1, p[2] * 0.25))) + 0.15)
            k = dirt * s * (0.25 + 0.9 * st)
            c = (c[0] * (1 - k), c[1] * (1 - k), c[2] * (1 - k))
    return c


def tess(loops):
    """loops of (u,z) tuples; returns triangles as lists of (u,z), CCW"""
    pts = [p for lp in loops for p in lp]
    tris = geometry.tessellate_polygon([[Vector((u, z, 0)) for u, z in lp] for lp in loops])
    out = []
    for t in tris:
        q = [pts[i] for i in t]
        ar = (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1])
        if abs(ar) < 1e-7:
            continue
        out.append(q if ar > 0 else q[::-1])
    return out


def subdiv(tri, maxe):
    a, b, c = tri
    e = [math.dist(a, b), math.dist(b, c), math.dist(c, a)]
    m = max(e)
    if m <= maxe:
        yield tri
        return
    i = e.index(m)
    a, b, c = tri[i], tri[(i + 1) % 3], tri[(i + 2) % 3]
    d = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    yield from subdiv([a, d, c], maxe)
    yield from subdiv([d, b, c], maxe)


class Wall:
    """wall plane from plan point a to b; outward normal = right of a->b (walk footprints CCW)"""

    def __init__(self, a, b):
        self.a = Vector((a[0], a[1], 0))
        e = Vector((b[0] - a[0], b[1] - a[1], 0))
        self.L = e.length
        self.U = e / self.L
        self.N = Vector((self.U.y, -self.U.x, 0))

    def __call__(self, u, z, d=0.0):
        return self.a + self.U * u + self.N * d + Vector((0, 0, z))

    def box(self, B, u0, u1, z0, z1, d0, d1, mat, col, bevel=0.0, skip=()):
        B.obox(self(u0, z0, d0), self.U * (u1 - u0), self.N * (d1 - d0), (0, 0, z1 - z0), mat, col, bevel, skip)

    def fbox(self, B, u0, u1, z0, z1, d0, d1, mat, col):
        """box attached to the wall: no back face"""
        o = self(u0, z0, d0)
        U, N, Z = self.U * (u1 - u0), self.N * (d1 - d0), Vector((0, 0, z1 - z0))
        p = [o, o + U, o + U + Z, o + Z]
        q = [v + N for v in p]
        B.face((q[0], q[1], q[2], q[3]), mat, col)
        B.face((p[0], q[0], q[3], p[3]), mat, col)
        B.face((q[1], p[1], p[2], q[2]), mat, col)
        B.face((q[3], q[2], p[2], p[3]), mat, col)
        B.face((p[0], p[1], q[1], q[0]), mat, col)

    def poly(self, B, pts, d, mat, col, flip=False, loops=None, maxe=None, ground=None, top=None, dirt=0.0):
        base = lib.lin(col)
        for t in tess(loops if loops else [pts]):
            for tri in (subdiv(t, maxe) if maxe else [t]):
                P = [self(u, z, d) for u, z in tri]
                uv = [(u, z) for u, z in tri]
                cols = [weather(base, p, ground, top, dirt) for p in P]
                if flip:
                    P, uv, cols = P[::-1], uv[::-1], cols[::-1]
                B.face(P, mat, uv=uv, cols=cols)

    def slab(self, B, pts, d0, d1, mat, col, back=False):
        """extruded (u,z) polygon (CCW) from depth d0 to d1"""
        self.poly(B, pts, d1, mat, col)
        if back:
            self.poly(B, pts, d0, mat, col, flip=True)
        for i in range(len(pts)):
            (u0, z0), (u1, z1) = pts[i], pts[(i + 1) % len(pts)]
            B.face((self(u0, z0, d0), self(u1, z1, d0), self(u1, z1, d1), self(u0, z0, d1)), mat, col)


def outline_of(op):
    u, z, w, h = op['u'], op['z'], op['w'], op['h']
    x0, x1 = u - w / 2, u + w / 2
    sh = op.get('shape', 'rect')
    if sh == 'rect':
        return [(x0, z), (x1, z), (x1, z + h), (x0, z + h)]
    if sh == 'round':
        n = op.get('seg', 14)
        return [(u + w / 2 * math.cos(2 * math.pi * i / n), z + h / 2 + h / 2 * math.sin(2 * math.pi * i / n))
                for i in range(n)]
    rise = w / 2 if sh == 'arch' else op.get('rise', w * 0.18)
    spring = z + h - rise
    R = (rise * rise + (w / 2) ** 2) / (2 * rise)
    cz = z + h - R
    a0 = math.asin(min(1.0, (w / 2) / R))
    n = op.get('seg', 10 if sh == 'arch' else 6)
    pts = [(x0, z), (x1, z)]
    for i in range(n + 1):
        a = a0 - 2 * a0 * i / n
        pts.append((u + R * math.sin(a), max(spring, cz + R * math.cos(a))))
    return pts


def inset(poly, d):
    """offset a convex CCW polygon inward by d (negative = outward)"""
    n = len(poly)
    out = []
    for i in range(n):
        p0, p1, p2 = Vector(poly[i - 1]), Vector(poly[i]), Vector(poly[(i + 1) % n])
        e0, e1 = (p1 - p0), (p2 - p1)
        if e0.length < 1e-6 or e1.length < 1e-6:
            out.append(tuple(p1))
            continue
        e0.normalize()
        e1.normalize()
        n0, n1 = Vector((-e0.y, e0.x)), Vector((-e1.y, e1.x))
        m = n0 + n1
        k = m.dot(n0)
        m = m / k if k > 0.2 else n0
        out.append(tuple(p1 + m * d))
    return out


def ring(B, W, outer, inner, d, mat, col, side=None, d_back=None, skip_bottom=False):
    """flat ring between two same-length outlines at depth d, optionally with inner/outer side walls"""
    n = len(outer)
    for i in range(n):
        j = (i + 1) % n
        if skip_bottom and i == 0:
            continue
        q = [outer[i], outer[j], inner[j], inner[i]]
        B.face([W(u, z, d) for u, z in q], mat, col)
        if d_back is not None:
            if side in ('in', 'both'):
                B.face((W(*inner[i], d), W(*inner[j], d), W(*inner[j], d_back), W(*inner[i], d_back)), mat, col)
            if side in ('out', 'both'):
                B.face((W(*outer[j], d), W(*outer[i], d), W(*outer[i], d_back), W(*outer[j], d_back)), mat, col)


def opening(B, W, op, mat, col):
    pts = outline_of(op)
    d = op.get('depth', 0.14)
    kind = op.get('kind', 'window')
    rc = lib.shade(op.get('reveal', col), 0.93)
    rm = op.get('reveal_mat', mat)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        (u0, z0), (u1, z1) = pts[i], pts[j]
        B.face((W(u0, z0), W(u1, z1), W(u1, z1, -d), W(u0, z0, -d)), rm, rc)
    u, z, w, h = op['u'], op['z'], op['w'], op['h']
    x0, x1 = u - w / 2, u + w / 2
    fw = op.get('fw', 0.07)
    fc = op.get('frame', '#e8e6df' if kind == 'window' else '#5a3a24')
    sh = op.get('shape', 'rect')
    top_rect = z + h - (w / 2 if sh == 'arch' else op.get('rise', w * 0.18) if sh == 'seg' else 0)
    if op.get('surround'):
        sw = op.get('sw', 0.13)
        outer = inset(pts, -sw)
        ring(B, W, outer, pts, 0.035, op.get('surround_mat', 'paint'), op['surround'], 'both', 0.0,
             skip_bottom=kind != 'window')
    if op.get('hood'):
        zz = z + h + op.get('sw', 0.13)
        W.fbox(B, x0 - 0.2, x1 + 0.2, zz + 0.06, zz + 0.12, 0, 0.11, 'paint', op['hood'])
        W.fbox(B, x0 - 0.16, x1 + 0.16, zz, zz + 0.06, 0, 0.07, 'paint', op['hood'])
    if kind == 'void':
        return
    if kind == 'niche':
        W.poly(B, pts, -d, mat, lib.shade(col, 0.95))
        return
    back = -d + 0.012
    if kind == 'garage':
        W.poly(B, pts, back, 'metal', fc)
        zz = z + 0.04
        while zz < z + h - 0.08:
            W.fbox(B, x0 + 0.04, x1 - 0.04, zz, zz + 0.04, back, back + 0.02, 'metal', lib.shade(fc, 0.8))
            zz += 0.24
        W.fbox(B, u - 0.1, u + 0.1, z + 0.95, z + 1.01, back, back + 0.06, 'metal', '#2a2a2a')
        return
    inner = inset(pts, fw)
    ring(B, W, pts, inner, -d + 0.06, 'paint', fc, 'in', back, skip_bottom=kind == 'door')
    iu0, iu1, iz0 = x0 + fw, x1 - fw, z + fw
    if kind == 'door':
        lm = op.get('leaf_mat', 'wood_clean')
        lc = op.get('leaf', fc)
        W.poly(B, inner, back + 0.008, lm, lc)
        leaves = op.get('leaves', 2 if w > 1.3 else 1)
        lw = (iu1 - iu0) / leaves
        ph = (top_rect - z - 0.3) / 3
        for li in range(leaves):
            a = iu0 + li * lw
            for k in range(3):
                zz = z + 0.2 + k * ph
                if op.get('glazed') and k == 2:
                    W.fbox(B, a + 0.13, a + lw - 0.13, zz, zz + ph - 0.12, back, back + 0.022, 'glass', '#242b30')
                else:
                    W.fbox(B, a + 0.12, a + lw - 0.12, zz, zz + ph - 0.12, back, back + 0.035, lm, lib.shade(lc, 1.12))
        if leaves == 2:
            W.fbox(B, u - 0.025, u + 0.025, z, top_rect, back, back + 0.045, lm, lib.shade(lc, 0.8))
        hx = u + 0.09 if leaves == 2 else iu1 - 0.14
        W.fbox(B, hx - 0.02, hx + 0.1, z + 1.02, z + 1.06, back + 0.03, back + 0.1, 'metal', '#c8b46a')
        if op.get('step', True):
            W.fbox(B, x0 - 0.12, x1 + 0.12, z - 0.16, z + 0.015, -d, 0.34, 'concrete', '#a29d93')
        return
    # window / shop glass
    if op.get('lit'):
        W.poly(B, inner, back, 'glass_lit', '#c99a58')
    else:
        W.poly(B, inner, back, 'glass', op.get('glass', '#28323b'))
    mull = op.get('mull', 1 if w > 0.75 else 0)
    for i in range(1, mull + 1):
        x = x0 + w * i / (mull + 1)
        ztop = z + h - fw
        if sh == 'arch' or sh == 'round':
            ztop = z + h - fw - (w / 2 - math.sqrt(max(0.0, (w / 2) ** 2 - (x - u) ** 2)))
        W.fbox(B, x - 0.03, x + 0.03, iz0, ztop, back, -d + 0.05, 'paint', fc)
    trs = op.get('transoms', [])
    if op.get('transom'):
        trs = [z + h * (1 - op['transom'])]
    for zz in trs:
        hw = w / 2 - fw
        if sh == 'arch' and zz > top_rect:
            hw = math.sqrt(max(0.0, (w / 2) ** 2 - (zz - top_rect) ** 2)) - fw * 0.5
        W.fbox(B, u - hw, u + hw, zz - 0.025, zz + 0.025, back, -d + 0.045, 'paint', fc)
    if op.get('grid'):
        du, dz = op['grid']
        x = iu0 + du
        while x < iu1 - 0.06:
            ztop = z + h - fw
            if sh == 'arch':
                ztop = z + h - fw - (w / 2 - math.sqrt(max(0.0, (w / 2) ** 2 - (x - u) ** 2)))
            W.fbox(B, x - 0.012, x + 0.012, iz0, ztop, back, back + 0.02, 'metal', '#15171a')
            x += du
        zz = z + dz
        while zz < z + h - 0.12:
            hw = w / 2 - fw
            if sh == 'arch' and zz > top_rect:
                hw = math.sqrt(max(0.0, (w / 2) ** 2 - (zz - top_rect) ** 2)) - fw * 0.6
            W.fbox(B, u - hw, u + hw, zz - 0.012, zz + 0.012, back, back + 0.02, 'metal', '#15171a')
            zz += dz
    if op.get('blind'):
        W.fbox(B, iu0, iu1, z + h - fw - h * op['blind'], z + h - fw, back, back + 0.02, 'paint', '#cfc9bb')
    if op.get('curtain'):
        ch = h * 0.34
        W.fbox(B, iu0, iu1, z + h - fw - ch * 0.55, z + h - fw, back, back + 0.016, 'paint', '#b9b8b0')
        for s0 in (iu0, iu1 - (iu1 - iu0) * 0.24):
            W.fbox(B, s0, s0 + (iu1 - iu0) * 0.24, z + fw, z + h - fw - ch * 0.55, back, back + 0.016, 'paint',
                   '#a8a69c')
    if op.get('sill', True):
        W.fbox(B, x0 - 0.07, x1 + 0.07, z - 0.05, z + 0.014, -d + 0.02, op.get('sill_out', 0.07),
               op.get('sill_mat', 'metal'), op.get('sill_col', '#b4b0a8'))


def facade(B, a, b, h0, h1, mat, col, ops=(), outline=None, ground=None, dirt=0.3, maxe=1.6, thick=0.0,
           back_mat=None):
    """wall with arbitrary outline (list of (u,z), CCW) and openings"""
    W = Wall(a, b)
    out = outline or [(0, h0), (W.L, h0), (W.L, h1), (0, h1)]
    ops = [dict(o) for o in ops]
    for o in ops:
        o['u'] = min(max(o['u'], o['w'] / 2 + 0.03), W.L - o['w'] / 2 - 0.03)
    loops = [out] + [outline_of(o) for o in ops]
    if ground is None:
        ground = lib.ground_avg([a, b])
    top = max(z for _, z in out)
    W.poly(B, None, 0.0, mat, col, loops=loops, maxe=maxe, ground=ground, top=top, dirt=dirt)
    if thick:
        W.poly(B, out, -thick, back_mat or mat, col, flip=True, maxe=maxe, ground=ground, top=top, dirt=dirt)
        for i in range(len(out)):
            (u0, z0), (u1, z1) = out[i], out[(i + 1) % len(out)]
            B.face((W(u0, z0), W(u0, z0, -thick), W(u1, z1, -thick), W(u1, z1)), mat, col)
    for o in ops:
        opening(B, W, o, mat, col)
    return W


def sweep(B, path, z0, profile, mat, col, closed=False, caps=True):
    """moulding: profile [(out, dz)...] bottom->top swept along plan path; `out` = right of travel direction"""
    n = len(path)
    P = [Vector((p[0], p[1], 0)) for p in path]
    miters = []
    for i in range(n):
        ds = []
        if closed or i > 0:
            ds.append((P[i] - P[i - 1]).normalized())
        if closed or i < n - 1:
            ds.append((P[(i + 1) % n] - P[i]).normalized())
        ns = [Vector((d.y, -d.x, 0)) for d in ds]
        m = sum(ns, Vector())
        m.normalize()
        k = m.dot(ns[0])
        miters.append(m / max(k, 0.3))
    zs = z0 if isinstance(z0, (list, tuple)) else [z0] * n
    rings = [[P[i] + miters[i] * o + Vector((0, 0, zs[i] + dz)) for o, dz in profile] for i in range(n)]
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        for k in range(len(profile) - 1):
            B.face((rings[i][k], rings[j][k], rings[j][k + 1], rings[i][k + 1]), mat, col)
    if caps and not closed:
        B.face(rings[0], mat, col)
        B.face(rings[-1][::-1], mat, col)


def revolve(B, c, profile, mat, col, seg=16, smooth=True, rot=0.0, cap_top=True, cap_bottom=False, squash=None):
    """profile [(r, z)...] bottom->top around vertical axis at plan point c"""
    rings = []
    for r, z in profile:
        rings.append([Vector((c[0] + r * math.cos(rot + 2 * math.pi * k / seg),
                              c[1] + r * math.sin(rot + 2 * math.pi * k / seg), z)) for k in range(seg)])
    cl = lib.lin(col)
    for i in range(len(rings) - 1):
        for k in range(seg):
            l = (k + 1) % seg
            q = [rings[i][k], rings[i][l], rings[i + 1][l], rings[i + 1][k]]
            q = [p for j, p in enumerate(q) if (p - q[j - 1]).length > 1e-5]
            if len(q) < 3:
                continue
            per = 2 * math.pi * max(profile[i][0], profile[i + 1][0], 0.05)
            u0, u1 = per * k / seg, per * (k + 1) / seg
            v0, v1 = profile[i][1], profile[i + 1][1]
            if abs(v1 - v0) < 1e-4:
                v0, v1 = profile[i][0], profile[i + 1][0]
            uv = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)][:len(q)]
            B.face(q, mat, uv=uv, smooth=smooth, cols=[tone(cl, p, 0.05) for p in q])
    if cap_top and profile[-1][0] > 1e-4:
        B.face(rings[-1], mat, col)
    if cap_bottom and profile[0][0] > 1e-4:
        B.face(rings[0][::-1], mat, col)


def text(B, W, s, u, z, size, col, d=0.02, mat='paint', maxw=None):
    """flat lettering on wall W centred at (u, z)"""
    cu = bpy.data.curves.new('t', 'FONT')
    cu.body = s
    cu.size = size
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.resolution_u = 2
    cu.offset = size * 0.012
    ob = bpy.data.objects.new('t', cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    k = 1.0
    if me.vertices:
        xs = [v.co.x for v in me.vertices]
        wid = max(xs) - min(xs)
        if maxw and wid > maxw:
            k = maxw / wid
    for p in me.polygons:
        pts = [me.vertices[i].co for i in p.vertices]
        ar = (pts[1].x - pts[0].x) * (pts[2].y - pts[0].y) - (pts[2].x - pts[0].x) * (pts[1].y - pts[0].y)
        if ar < 0:
            pts = pts[::-1]
        B.face([W(u + v.x * k, z + v.y * k, d) for v in pts], mat, col)
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    bpy.data.curves.remove(cu)


def signboard(B, W, s, u, z, w, h, bg, fg, d=0.06):
    W.fbox(B, u - w / 2, u + w / 2, z - h / 2, z + h / 2, 0.0, d, 'paint', bg)
    text(B, W, s, u, z, h * 0.62, fg, d + 0.013, maxw=w * 0.92)


def roof_plane(B, pts, mat, col, thick=0.1, soffit='#6b4a38', edge=None, maxe=None):
    """sloped roof polygon (CCW seen from above), first edge = eave; V runs up the slope"""
    pts = [Vector(p) for p in pts]
    e = (pts[1] - pts[0]).normalized()
    nrm = (pts[1] - pts[0]).cross(pts[-1] - pts[0]).normalized()
    up = nrm.cross(e)
    uv = [((p - pts[0]).dot(e), (p - pts[0]).dot(up)) for p in pts]
    base = lib.lin(col)
    B.face(pts, mat, uv=uv, cols=[tone(base, p, 0.12) for p in pts])
    low = [p - Vector((0, 0, thick)) for p in pts]
    B.face(low[::-1], 'paint', soffit)
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        B.face((low[i], low[j], pts[j], pts[i]), 'metal', edge or soffit)


def seams(B, p_eave0, p_eave1, p_top0, p_top1, col, spacing=0.6, h=0.035):
    """standing seams on a quadrilateral metal roof plane"""
    a0, a1, b0, b1 = Vector(p_eave0), Vector(p_eave1), Vector(p_top0), Vector(p_top1)
    n = max(1, int((a1 - a0).length / spacing))
    up = (a1 - a0).cross(b0 - a0).normalized()
    if up.z < 0:
        up = -up
    for i in range(n + 1):
        t = i / n
        p, q = a0.lerp(a1, t), b0.lerp(b1, t)
        d = (q - p).normalized()
        side = d.cross(up).normalized() * 0.012
        B.face((p - side + up * h, p + side + up * h, q + side + up * h, q - side + up * h), 'metal', col)
        B.face((p - side, p - side + up * h, q - side + up * h, q - side), 'metal', col)
        B.face((p + side + up * h, p + side, q + side, q + side + up * h), 'metal', col)


def cross(B, p, h, w, col='#2b2a28', ang=0.0, t=0.05, mat='metal'):
    x, n, z = p
    B.box(x, n, z, z + h, t, t, mat, col, ang)
    B.box(x, n, z + h * 0.66, z + h * 0.66 + t, w, t, mat, col, ang)

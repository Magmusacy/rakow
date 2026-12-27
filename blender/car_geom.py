"""Surface kit for car.py: splines, trimmed parametric surfaces (CDT), mesh accumulator.
Car frame: s = forward (0 = mid wheelbase), x = +left (driver side), z = up.
Blender point = (x, -s, z)  ->  three.js (x, z, s)."""
import math, bisect
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt, tessellate_polygon


def V(s, x, z):
    return Vector((x, -s, z))


class Spline:
    """natural cubic spline, clamped to end values outside the range"""
    def __init__(self, pts):
        pts = sorted(pts)
        self.x = [p[0] for p in pts]
        self.y = [p[1] for p in pts]
        n = len(pts)
        y2 = [0.0] * n
        u = [0.0] * n
        x, y = self.x, self.y
        for i in range(1, n - 1):
            sig = (x[i] - x[i - 1]) / (x[i + 1] - x[i - 1])
            p = sig * y2[i - 1] + 2.0
            y2[i] = (sig - 1.0) / p
            d = (y[i + 1] - y[i]) / (x[i + 1] - x[i]) - (y[i] - y[i - 1]) / (x[i] - x[i - 1])
            u[i] = (6.0 * d / (x[i + 1] - x[i - 1]) - sig * u[i - 1]) / p
        for i in range(n - 2, -1, -1):
            y2[i] = y2[i] * y2[i + 1] + u[i]
        self.y2 = y2

    def __call__(self, t):
        x, y, y2 = self.x, self.y, self.y2
        if t <= x[0]:
            return y[0]
        if t >= x[-1]:
            return y[-1]
        i = bisect.bisect_right(x, t) - 1
        h = x[i + 1] - x[i]
        a = (x[i + 1] - t) / h
        b = 1 - a
        return a * y[i] + b * y[i + 1] + ((a ** 3 - a) * y2[i] + (b ** 3 - b) * y2[i + 1]) * h * h / 6


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(a, b, x):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def in_poly(p, poly):
    x, y = p
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def densify(pts, step, closed=True):
    out = []
    n = len(pts)
    for i in range(n if closed else n - 1):
        a = Vector(pts[i]).to_2d()
        b = Vector(pts[(i + 1) % n]).to_2d()
        k = max(1, int((b - a).length / step))
        for j in range(k):
            out.append(tuple(a.lerp(b, j / k)))
    if not closed:
        out.append(tuple(pts[-1]))
    return out


def strip_poly(line, width):
    """2D polyline -> closed polygon of given width (mitred)"""
    pts = [Vector(p) for p in line]
    left, right = [], []
    for i, p in enumerate(pts):
        d0 = (p - pts[i - 1]).normalized() if i else None
        d1 = (pts[i + 1] - p).normalized() if i < len(pts) - 1 else None
        d0 = d0 or d1
        d1 = d1 or d0
        n0 = Vector((-d0.y, d0.x))
        n1 = Vector((-d1.y, d1.x))
        n = (n0 + n1)
        n = n.normalized() if n.length > 1e-6 else n0
        k = width / 2 / max(0.5, n.dot(n0))
        left.append(tuple(p + n * k))
        right.append(tuple(p - n * k))
    return left + right[::-1]


class Acc:
    """accumulates triangles per object with per-corner normals and material names"""
    def __init__(self):
        self.o = {}

    def obj(self, name):
        if name not in self.o:
            self.o[name] = {"v": [], "f": [], "n": [], "m": [], "uv": []}
        return self.o[name]

    def tri(self, name, mat, p, n, uv=None):
        o = self.obj(name)
        a, b, c = p
        gn = (b - a).cross(c - a)
        if gn.length < 1e-10:
            return
        if gn.dot(n[0] + n[1] + n[2]) < 0:
            p = (p[0], p[2], p[1])
            n = (n[0], n[2], n[1])
            if uv:
                uv = (uv[0], uv[2], uv[1])
        i = len(o["v"])
        o["v"].extend(p)
        o["f"].append((i, i + 1, i + 2))
        o["n"].extend(n)
        o["m"].append(mat)
        o["uv"].extend(uv or ((0, 0), (0, 0), (0, 0)))


def mirror_x(v):
    return Vector((-v.x, v.y, v.z))


class Surf:
    """trimmed parametric surface. fn(u,v)->Vector; out(P)->rough outward direction"""
    def __init__(self, fn, urange, vrange, out, res=(160, 60)):
        self.fn = fn
        self.ur, self.vr = urange, vrange
        self.out = out
        self.res = res
        self._grid = None
        # orientation
        um = lerp(*urange, 0.5)
        vm = lerp(*vrange, 0.5)
        self.sign = 1
        if self.normal(um, vm).dot(out(fn(um, vm))) < 0:
            self.sign = -1

    def normal(self, u, v):
        e = 2e-4
        du = self.fn(u + e, v) - self.fn(u - e, v)
        dv = self.fn(u, v + e) - self.fn(u, v - e)
        n = du.cross(dv)
        if n.length < 1e-14:
            return Vector((0, 0, 1))
        return n.normalized() * self.sign

    def grid(self):
        if self._grid is None:
            nu, nv = self.res
            self._grid = []
            for i in range(nu + 1):
                u = lerp(*self.ur, i / nu)
                for j in range(nv + 1):
                    v = lerp(*self.vr, j / nv)
                    self._grid.append((u, v, self.fn(u, v)))
        return self._grid

    def invert(self, axes, target, urange=None, vclamp=None):
        """find (u,v) whose Blender coords axes match target. axes: two of 0(x),1(y),2(z)"""
        a, b = axes
        best = None
        for u, v, p in self.grid():
            if urange and not (urange[0] <= u <= urange[1]):
                continue
            d = (p[a] - target[a]) ** 2 + (p[b] - target[b]) ** 2
            if best is None or d < best[0]:
                best = (d, u, v)
        _, u, v = best
        e = 1e-4
        lam = 1e-6
        for _ in range(12):
            p = self.fn(u, v)
            r0, r1 = p[a] - target[a], p[b] - target[b]
            pu = (self.fn(u + e, v) - self.fn(u - e, v)) / (2 * e)
            pv = (self.fn(u, v + e) - self.fn(u, v - e)) / (2 * e)
            j00, j01, j10, j11 = pu[a], pv[a], pu[b], pv[b]
            A = j00 * j00 + j10 * j10 + lam
            B = j00 * j01 + j10 * j11
            C = j01 * j01 + j11 * j11 + lam
            g0 = j00 * r0 + j10 * r1
            g1 = j01 * r0 + j11 * r1
            det = A * C - B * B
            du = (C * g0 - B * g1) / det
            dv = (A * g1 - B * g0) / det
            du = max(-0.08, min(0.08, du))
            dv = max(-0.08, min(0.08, dv))
            u -= du
            v -= dv
            u = max(self.ur[0], min(self.ur[1], u))
            if urange:
                u = max(urange[0], min(urange[1], u))
            v = max(self.vr[0] - 0.05, min(self.vr[1] + 0.05, v))
        return (u, v)


def mesh_surface(acc, surf, outline, regions, spacing, scale=(1, 1), lines=(), mirror=True, rims=(), remap=None, nudge=0.07):
    """outline: closed polygon in (u,v). regions: list of (poly or callable, layers) in priority order;
    layers: list of (obj, mat, offset, flip) or None for a hole. Last region should be catch-all.
    scale maps (u,v) to metres for triangulation. rims: list of (tagA_index, depth, obj, mat)."""
    su, sv = scale
    S = lambda p: (p[0] * su, p[1] * sv)
    verts, edges = [], []

    def add_loop(pts, closed=True):
        base = len(verts)
        pts = densify(pts, spacing * 0.9, closed)
        verts.extend(Vector(p) for p in pts)
        n = len(pts)
        for i in range(n if closed else n - 1):
            edges.append((base + i, base + (i + 1) % n))

    outline_s = [S(p) for p in outline]
    add_loop(outline_s)
    cons = []
    for poly, _ in regions:
        if not callable(poly):
            q = [S(p) for p in poly]
            add_loop(q)
            cons.append(q)
        else:
            cons.append(None)
    for ln in lines:
        q = [S(p) for p in ln]
        add_loop(q, False)
        cons.append(q)
    xs = [p[0] for p in outline_s]
    ys = [p[1] for p in outline_s]
    # staggered interior grid, skipping points that crowd constraint vertices
    cell = spacing * 0.55
    occ = set((int(v.x / cell), int(v.y / cell)) for v in verts)
    y = min(ys)
    row = 0
    while y < max(ys):
        x = min(xs) + (spacing / 2 if row % 2 else 0)
        while x < max(xs):
            k = (int(x / cell), int(y / cell))
            if k not in occ and in_poly((x, y), outline_s):
                verts.append(Vector((x, y)))
            x += spacing
        y += spacing * 0.866
        row += 1
    res = delaunay_2d_cdt(verts, edges, [], 0, 1e-6)
    cv, faces = res[0], res[2]
    cache_p, cache_n = {}, {}

    def PN(i, c):
        """position of cdt vertex i; normal nudged toward triangle centre c (keeps creases sharp)"""
        if i not in cache_p:
            cache_p[i] = surf.fn(cv[i].x / su, cv[i].y / sv)
        qu = (cv[i].x * (1 - nudge) + c[0] * nudge) / su
        qv = (cv[i].y * (1 - nudge) + c[1] * nudge) / sv
        return cache_p[i], surf.normal(qu, qv)

    layered = {}  # edge -> list of (region index, tri normals)
    for f in faces:
        if len(f) != 3:
            continue
        c = ((cv[f[0]].x + cv[f[1]].x + cv[f[2]].x) / 3, (cv[f[0]].y + cv[f[1]].y + cv[f[2]].y) / 3)
        if not in_poly(c, outline_s):
            continue
        ri = None
        for k, (poly, layers) in enumerate(regions):
            if (poly(c[0] / su, c[1] / sv) if callable(poly) else in_poly(c, cons[k])):
                ri = k
                break
        if ri is None:
            continue
        pn = [PN(i, c) for i in f]
        ns = [n.copy() for _, n in pn]
        for n, (p, _) in zip(ns, pn):
            if abs(p.x) < 2e-3 and mirror:
                n.x = 0
                n.normalize()
        layers = regions[ri][1]
        for a in range(3):
            i, j = f[a], f[(a + 1) % 3]
            layered.setdefault((min(i, j), max(i, j)), []).append((ri, {i: (pn[a][0], ns[a]), j: (pn[(a + 1) % 3][0], ns[(a + 1) % 3])}, c))
        for L in layers or []:
            obj, mat, off, flip = L
            P = [pn[k][0] + ns[k] * off for k in range(3)]
            N = [-n if flip else n for n in ns]
            acc.tri(remap(obj, (P[0] + P[1] + P[2]) / 3) if remap else obj, mat, P, N)
            if mirror:
                m = mirror_obj(obj)
                if m:
                    acc.tri(m, mat, [mirror_x(p) for p in P], [mirror_x(n) for n in N])
    # walls between regions of different primary offset
    for e, lst in layered.items():
        if len(lst) == 2 and lst[0][0] != lst[1][0]:
            a, b = lst
        else:
            continue
        la = regions[a[0]][1]
        lb = regions[b[0]][1]
        for (hi, lo) in ((a, b), (b, a)):
            L1 = regions[hi[0]][1]
            L2 = regions[lo[0]][1]
            if not L1:
                continue
            o1 = L1[0][2]
            if L2:
                o2 = L2[0][2]
                if o1 - o2 < 1e-4:
                    continue
                obj, mat = L2[0][0], ("car_headlight" if L2[0][1] in ("car_headlight", "car_indicator", "car_lamp_back") else "car_black" if (L2[0][1] == "car_black" or o1 - o2 > 0.02) else L1[0][1])
            else:
                depth = dict((r[0], r[1:]) for r in rims).get(lo[0])
                if not depth:
                    continue
                o2 = o1 - depth[0]
                obj, mat = L1[0][0], depth[1]
            (i, j) = e
            pi, ni = hi[1][i]
            pj, nj = hi[1][j]
            q = [pi + ni * o1, pj + nj * o1, pj + nj * o2, pi + ni * o2]
            # wall faces toward the lower / empty region
            lc = surf.fn(lo[2][0] / su, lo[2][1] / sv)
            d = lc - (pi + pj) / 2
            nw = (pj - pi).cross(ni)
            if nw.length < 1e-9:
                continue
            nw.normalize()
            if nw.dot(d) < 0:
                nw = -nw
            for t in ((0, 1, 2), (0, 2, 3)):
                P = [q[k] for k in t]
                N = [nw] * 3
                acc.tri(remap(obj, (P[0] + P[1] + P[2]) / 3) if remap else obj, mat, P, N)
                if mirror:
                    m = mirror_obj(obj)
                    if m:
                        acc.tri(m, mat, [mirror_x(p) for p in P], [mirror_x(n) for n in N])


def mirror_obj(name):
    """where the mirrored (right side, x<0) copy of a left-side triangle goes"""
    return {"door_FL": "body", "door_FL_glass": "glass", "blinker_L": "blinker_R"}.get(name, name)


# ---------------------------------------------------------------- primitives
def add_grid(acc, obj, mat, rows, smooth=True, closed_u=False, closed_v=False, flip=False, crease=40):
    """rows[i][j] points; normals averaged with crease angle"""
    nr, nc = len(rows), len(rows[0])
    faces = []
    for i in range(nr if closed_v else nr - 1):
        for j in range(nc if closed_u else nc - 1):
            a = (i, j)
            b = (i, (j + 1) % nc)
            c = ((i + 1) % nr, (j + 1) % nc)
            d = ((i + 1) % nr, j)
            faces.append((a, b, c))
            faces.append((a, c, d))
    add_tris(acc, obj, mat, [[rows[i][j] for i, j in f] for f in faces], crease if smooth else 0, flip)


def add_tris(acc, obj, mat, tris, crease=40, flip=False):
    fn = []
    by_pos = {}
    key = lambda p: (round(p.x, 5), round(p.y, 5), round(p.z, 5))
    for k, t in enumerate(tris):
        n = (t[1] - t[0]).cross(t[2] - t[0])
        if flip:
            n = -n
        fn.append(n)
        for p in t:
            by_pos.setdefault(key(p), []).append(k)
    cc = math.cos(math.radians(crease))
    for k, t in enumerate(tris):
        if fn[k].length < 1e-10:
            continue
        me = fn[k].normalized()
        ns = []
        for p in t:
            acc_n = Vector((0, 0, 0))
            for q in by_pos[key(p)]:
                if fn[q].length > 1e-10 and fn[q].normalized().dot(me) >= cc:
                    acc_n += fn[q]
            ns.append(acc_n.normalized() if acc_n.length > 1e-12 else me)
        P = list(t)
        gn = (P[1] - P[0]).cross(P[2] - P[0])
        if gn.dot(me) < 0:
            P = [P[0], P[2], P[1]]
            ns = [ns[0], ns[2], ns[1]]
        o = acc.obj(obj)
        i = len(o["v"])
        o["v"].extend(P)
        o["f"].append((i, i + 1, i + 2))
        o["n"].extend(ns)
        o["m"].append(mat)
        o["uv"].extend(((0, 0),) * 3)


def revolve(acc, obj, mat, center, axis, profile, seg=48, crease=35):
    """profile: list of (radius, along-axis). axis: unit Vector; faces point away from the profile's left side"""
    ax = axis.normalized()
    e1 = ax.orthogonal().normalized()
    e2 = ax.cross(e1)
    rows = []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        d = e1 * math.cos(a) + e2 * math.sin(a)
        rows.append([center + d * r + ax * h for r, h in profile])
    add_grid(acc, obj, mat, rows, closed_v=True, crease=crease, flip=True)


def sweep(acc, obj, mat, path, radius, seg=8, closed=False, squash=(1, 1), up=Vector((0, 0, 1)), caps=True):
    rows = []
    n = len(path)
    for i, p in enumerate(path):
        a = path[(i - 1) % n] if (closed or i) else p
        b = path[(i + 1) % n] if (closed or i < n - 1) else p
        t = (b - a).normalized()
        e1 = up.cross(t)
        if e1.length < 1e-5:
            e1 = t.orthogonal()
        e1.normalize()
        e2 = t.cross(e1)
        r = radius(i / max(1, n - 1)) if callable(radius) else radius
        rows.append([p + e1 * math.cos(2 * math.pi * k / seg) * r * squash[0] + e2 * math.sin(2 * math.pi * k / seg) * r * squash[1] for k in range(seg)])
    o = acc.obj(obj)
    start = len(o["f"])
    add_grid(acc, obj, mat, rows, closed_u=True, closed_v=closed, crease=50)
    # make sure faces point outward
    nf = len(o["f"]) - start
    f0 = o["f"][-nf]
    c = sum(rows[0], Vector()) / seg
    if o["n"][f0[0]].dot(o["v"][f0[0]] - c) < 0:
        flip_last(o, nf)
    if caps and not closed:
        for r, d in ((rows[0], path[0] - path[1]), (rows[-1], path[-1] - path[-2])):
            d = d.normalized()
            cc = sum(r, Vector()) / seg
            for k in range(seg):
                acc.tri(obj, mat, [cc, r[k], r[(k + 1) % seg]], [d, d, d])


def flip_last(o, nf):
    for fi in range(len(o["f"]) - nf, len(o["f"])):
        a, b, c = o["f"][fi]
        o["v"][b], o["v"][c] = o["v"][c], o["v"][b]
        o["n"][b], o["n"][c] = o["n"][c], o["n"][b]
        for i in (a, b, c):
            o["n"][i] = -o["n"][i]


def superbox(acc, obj, mat, center, size, power=4, rot=None, seg=20, rings=12, taper=None):
    """rounded box (superellipsoid). size = full extents (x, y, z) in Blender axes"""
    from mathutils import Matrix
    R = rot or Matrix.Identity(3)
    e = 2 / power
    sg = lambda v: math.copysign(abs(v) ** e, v)
    rows = []
    for i in range(rings + 1):
        phi = -math.pi / 2 + math.pi * i / rings
        row = []
        for k in range(seg):
            th = 2 * math.pi * k / seg
            p = Vector((size[0] / 2 * sg(math.cos(phi)) * sg(math.cos(th)),
                        size[1] / 2 * sg(math.cos(phi)) * sg(math.sin(th)),
                        size[2] / 2 * sg(math.sin(phi))))
            if taper:
                p = taper(p)
            row.append(center + R @ p)
        rows.append(row)
    o = acc.obj(obj)
    start = len(o["f"])
    add_grid(acc, obj, mat, rows, closed_u=True, crease=50)
    nf = len(o["f"]) - start
    bad = 0
    for fi in range(start, len(o["f"])):
        i = o["f"][fi][0]
        bad += 1 if o["n"][i].dot(o["v"][i] - center) < 0 else -1
    if bad > 0:
        flip_last(o, nf)


def prism(acc, obj, mat, pts2d, plane, depth, bevel=0.0):
    """extrude a 2D polygon. plane: fn(a,b,d)->Vector, d in 0..depth (d=depth is the front face)"""
    tess = tessellate_polygon([[Vector((a, b, 0)) for a, b in pts2d]])
    front = [plane(a, b, depth) for a, b in pts2d]
    back = [plane(a, b, 0) for a, b in pts2d]
    n = len(pts2d)
    ca = sum(a for a, _ in pts2d) / n
    cb = sum(b for _, b in pts2d) / n
    out = plane(ca, cb, depth) - plane(ca, cb, 0)
    out.normalize()
    for t in tess:
        acc.tri(obj, mat, [front[i] for i in t], [out] * 3)
        acc.tri(obj, mat, [back[i] for i in t], [-out] * 3)
    mid = plane(ca, cb, depth / 2)
    for i in range(n):
        j = (i + 1) % n
        nw = (front[j] - front[i]).cross(out)
        if nw.length < 1e-9:
            continue
        nw.normalize()
        if nw.dot((front[i] + front[j]) / 2 - plane(ca, cb, depth)) < 0:
            nw = -nw
        for t in ((front[i], front[j], back[j]), (front[i], back[j], back[i])):
            acc.tri(obj, mat, list(t), [nw] * 3)

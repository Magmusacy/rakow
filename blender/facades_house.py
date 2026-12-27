"""One surveyed building (docs/FACADES.md) -> geometry: roofs, walls, openings and everything on them."""
import math
import numpy as np, random
import shapely
from shapely.geometry import Polygon, LineString, Point, box as sbox
from shapely.ops import unary_union
import facades_kit as K
from facades_kit import col, shade, rect, polys, tris, slab, sheet, rim, fbox, Frame, ground, vnoise

MODELS = ('gable_u', 'gable_v', 'hip', 'half_hip', 'shed', 'flat', 'mansard')
RTH = 0.13                       # roof slab thickness


# ------------------------------------------------------------------ roofs
class Part:
    def __init__(s, r, i):
        p = [(float(a), float(b)) for a, b in r['poly']]
        s.i, s.r = i, r
        s.cuts = []
        s.model = r['model']
        du = ((p[1][0] - p[0][0] + p[2][0] - p[3][0]) / 2, (p[1][1] - p[0][1] + p[2][1] - p[3][1]) / 2)
        dv = ((p[3][0] - p[0][0] + p[2][0] - p[1][0]) / 2, (p[3][1] - p[0][1] + p[2][1] - p[1][1]) / 2)
        L = math.hypot(*du) or 1
        s.ax = (du[0] / L, du[1] / L)
        s.ay = (-s.ax[1], s.ax[0])
        if s.ay[0] * dv[0] + s.ay[1] * dv[1] < 0:
            s.ay = (-s.ay[0], -s.ay[1])
        s.hu = L / 2
        s.hv = abs(s.ay[0] * dv[0] + s.ay[1] * dv[1]) / 2
        s.cx, s.cn = sum(q[0] for q in p) / 4, sum(q[1] for q in p) / 4
        e, R = float(r['eave']), float(r.get('ridge', r['eave']))
        s.eave, s.ridge = e, max(R, e)
        rr = s.ridge - e
        over = float(r.get('over', 0.5))
        og = float(r.get('over_gable', over))
        hu, hv, m = s.hu, s.hv, s.model
        along_u = r.get('axis', 'u' if hu >= hv else 'v') == 'u'
        # planes z = a*u + b*v + c; the roof is their minimum
        V_ = lambda k, base: [(0, -k, base), (0, k, base)]          # base = height at v = 0
        U_ = lambda k, base: [(-k, 0, base), (k, 0, base)]
        gable_axis_u = m == 'gable_u' or (m in ('half_hip', 'mansard') and along_u)
        if m == 'flat':
            s.planes = [(0, 0, e)]
            o = (over, over, over, over)
        elif m in ('gable_u', 'gable_v'):
            # "ridge_off" moves the ridge off centre (+ towards edge 2-3 / 1-2), "eave2" is the eave on that side
            half = hv if m == 'gable_u' else hu
            off = min(max(float(r.get('ridge_off', 0)), -half + 0.2), half - 0.2)
            e2 = min(float(r.get('eave2', e)), s.ridge)
            k1, k2 = rr / (half + off), (s.ridge - e2) / (half - off)
            if m == 'gable_u':
                s.planes = [(0, k1, s.ridge - k1 * off), (0, -k2, s.ridge + k2 * off)]
                o = (og, og, over, over)
            else:
                s.planes = [(k1, 0, s.ridge - k1 * off), (-k2, 0, s.ridge + k2 * off)]
                o = (over, over, og, og)
        elif m == 'hip':
            k = rr / min(hu, hv)
            s.planes = [(0, -k, e + k * hv), (0, k, e + k * hv), (-k, 0, e + k * hu), (k, 0, e + k * hu)]
            o = (over,) * 4
        elif m == 'half_hip':
            half = float(r.get('half', 0.55))
            if gable_axis_u:
                k = rr / hv
                s.planes = V_(k, e + rr) + [(-k, 0, e + half * rr + k * hu), (k, 0, e + half * rr + k * hu)]
                o = (og, og, over, over)
            else:
                k = rr / hu
                s.planes = U_(k, e + rr) + [(0, -k, e + half * rr + k * hv), (0, k, e + half * rr + k * hv)]
                o = (over, over, og, og)
        elif m == 'mansard':
            # steep lower slope up to 65 % of the height within 30 % of the half span, gentle above
            H = hv if gable_axis_u else hu
            k1, k2 = 0.65 * rr / (0.3 * H), 0.35 * rr / (0.7 * H)
            mk = V_ if gable_axis_u else U_
            s.planes = mk(k1, e + k1 * H) + mk(k2, e + rr)
            if r.get('hipped'):
                G = hu if gable_axis_u else hv
                mk2 = U_ if gable_axis_u else V_
                s.planes += mk2(k1, e + k1 * G) + mk2(k2, e + 0.65 * rr + k2 * (G - 0.3 * H))
                o = (over,) * 4
            else:
                o = (og, og, over, over) if gable_axis_u else (over, over, og, og)
        else:  # shed; "high" = side of poly that is higher (0: poly0-1, 1: poly1-2, ...)
            high = int(r.get('high', 2)) % 4
            if high in (0, 2):
                k = rr / (2 * hv) * (1 if high == 2 else -1)
                s.planes = [(0, k, e + rr / 2)]
                o = (og, og, over, over)
            else:
                k = rr / (2 * hu) * (1 if high == 1 else -1)
                s.planes = [(k, 0, e + rr / 2)]
                o = (over, over, og, og)
        s.o = o                                             # [u-, u+, v-, v+]
        s.outer_local = [(-hu - o[0], -hv - o[2]), (hu + o[1], -hv - o[2]), (hu + o[1], hv + o[3]), (-hu - o[0], hv + o[3])]
        s.wall = Polygon([s.world(*q) for q in ((-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv))])
        s.outer = Polygon([s.world(*q) for q in s.outer_local])
        s.faces = []                                        # (poly in plan, (a, b, c) world plane)
        for k, pl in enumerate(s.planes):
            q = list(s.outer_local)
            for j, pj in enumerate(s.planes):
                if j != k and q:
                    d = (pj[0] - pl[0], pj[1] - pl[1], pj[2] - pl[2])
                    if abs(d[0]) < 1e-9 and abs(d[1]) < 1e-9 and abs(d[2]) < 1e-9:
                        if j < k:
                            q = []
                        continue
                    q = clip(q, d)
            if len(q) >= 3:
                poly = Polygon([s.world(*v) for v in q])
                if poly.area > 0.01:
                    a, b, c = pl
                    wa, wn = a * s.ax[0] + b * s.ay[0], a * s.ax[1] + b * s.ay[1]
                    s.faces.append((poly, (wa, wn, c - wa * s.cx - wn * s.cn)))

    def world(s, u, v):
        return s.cx + s.ax[0] * u + s.ay[0] * v, s.cn + s.ax[1] * u + s.ay[1] * v

    def local(s, x, n):
        dx, dn = x - s.cx, n - s.cn
        return dx * s.ax[0] + dn * s.ax[1], dx * s.ay[0] + dn * s.ay[1]

    def h(s, x, n, clamp=False):
        u, v = s.local(x, n)
        if clamp:
            u, v = min(max(u, -s.hu), s.hu), min(max(v, -s.hv), s.hv)
        return min(a * u + b * v + c for a, b, c in s.planes)

    def inside(s, x, n, grow=0.0):
        u, v = s.local(x, n)
        return abs(u) <= s.hu + grow and abs(v) <= s.hv + grow


def clip(q, d):
    """keep the part of convex polygon q where d0*u + d1*v + d2 >= 0"""
    out = []
    for i in range(len(q)):
        p, n = q[i], q[(i + 1) % len(q)]
        dp, dn = d[0] * p[0] + d[1] * p[1] + d[2], d[0] * n[0] + d[1] * n[1] + d[2]
        if dp >= 0:
            out.append(p)
        if (dp >= 0) != (dn >= 0):
            t = dp / (dp - dn)
            out.append((p[0] + (n[0] - p[0]) * t, p[1] + (n[1] - p[1]) * t))
    return out


def halfplane(a, b, c, bounds):
    x0, y0, x1, y1 = bounds
    q = clip([(x0 - 1, y0 - 1), (x1 + 1, y0 - 1), (x1 + 1, y1 + 1), (x0 - 1, y1 + 1)], (a, b, c))
    return Polygon(q) if len(q) >= 3 else None


def visible(parts, p, poly, pl):
    """region of one roof plane not buried under a higher roof of the same building"""
    reg = poly
    for cut in p.cuts:                                  # eave interrupted by a facade-flush gable or attic
        reg = reg.difference(cut)
    for q in parts:
        if q is p or not q.outer.intersects(poly):
            continue
        for qpoly, qp in q.faces:
            I = poly.intersection(qpoly)
            if I.area < 0.005:
                continue
            d = (qp[0] - pl[0], qp[1] - pl[1], qp[2] - pl[2])
            eps = -0.015 if q.i < p.i else 0.015
            higher = halfplane(d[0], d[1], d[2] - eps, I.bounds)
            if higher is None:
                continue
            I = I.intersection(higher)
            # inside q's walls: anything lower is buried. Under q's eaves: only roofs close enough to collide
            near = halfplane(-d[0], -d[1], 0.45 - d[2], qpoly.bounds)
            zone = q.wall.buffer(0.03, join_style='mitre')
            if near is not None:
                zone = zone.union(q.outer.difference(q.wall).intersection(near))
            I = I.intersection(zone)
            if I.area > 0.003:
                reg = reg.difference(I)
    out = []
    for g in polys(reg):
        g = g.buffer(-0.02, join_style='mitre').buffer(0.02, join_style='mitre').intersection(g)   # drop slivers
        out += [x for x in polys(g) if x.area > 0.05]
    return out


def roof_surface(parts, x, n):
    hs = [p.h(x, n) for p in parts if p.inside(x, n, 0.25)]
    if hs:
        return max(hs)
    p = min(parts, key=lambda p: p.wall.distance(Point(x, n)))
    return p.h(x, n, clamp=True)


def build_roof(M, B, parts):
    spec = B['spec']
    for p in parts:
        r = p.r
        mat = r.get('mat', 'roof_tile')
        rc = col(mat, r.get('col', '#8a3a30'), 0.98)
        fc = col('metal', r.get('fascia', r.get('col', '#6b3a30')))
        soff = r.get('soffit', '#d9d5cc')
        smat = 'paint'
        sc = col(smat, soff)
        gut = r.get('gutter')
        lift = 0.003 * p.i
        flat = p.model == 'flat'
        regions = []
        for poly, pl in p.faces:
            for g in visible(parts, p, poly, pl):
                regions.append((g, pl))
        for g, pl in regions:
            z = lambda x, n: pl[0] * x + pl[1] * n + pl[2] + lift + (0.04 if flat else 0)
            B['cover'].append(g)
            for t in tris(g):
                M.face([(x, n, z(x, n)) for x, n in t], mat, rc)
                M.face([(x, n, z(x, n) - (0.06 if flat else RTH)) for x, n in t][::-1], smat, sc)
            # fascia / barge boards and gutters along the outer edge of the roof
            g = shapely.geometry.polygon.orient(g, 1.0)
            edge = p.outer.exterior
            for ring in [g.exterior] + list(g.interiors):
                cs = list(ring.coords)
                for a, b in zip(cs, cs[1:]):
                    L = math.dist(a, b)
                    if L < 0.02:
                        continue
                    mid = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                    za, zb = z(*a), z(*b)
                    outer = edge.distance(mid) < 0.02
                    if not outer and not flat:
                        continue
                    nx, nn = (b[1] - a[1]) / L, -(b[0] - a[0]) / L        # outward for a CCW ring
                    drop = 0.22 if flat else RTH + 0.035
                    d = 0.022
                    A, Bq = (a[0] + nx * d, a[1] + nn * d), (b[0] + nx * d, b[1] + nn * d)
                    M.face(((*A, za - drop), (*Bq, zb - drop), (*Bq, zb + 0.025), (*A, za + 0.025)), 'metal', fc)
                    M.face(((*a, za + 0.025), (*A, za + 0.025), (*Bq, zb + 0.025), (*b, zb + 0.025))[::-1], 'metal', shade(fc, 1.1))
                    M.face(((*a, za - drop), (*b, zb - drop), (*Bq, zb - drop), (*A, za - drop))[::-1], 'metal', fc)
                    eaveside = abs(za - zb) < 0.03 and pl[0] * nx + pl[1] * nn < -0.05
                    if gut and eaveside and L > 0.5:
                        gutter(M, a, b, (nx, nn), za - RTH + 0.02, col('metal', gut))
                        B['gutters'].append((a, b, (nx, nn), za - RTH - 0.06, gut, L))
        # ridge and hip caps along the folds between planes of one part
        for i in range(len(p.faces)):
            for j in range(i + 1, len(p.faces)):
                A, pa = p.faces[i]
                Bf, pb = p.faces[j]
                shared = A.exterior.intersection(Bf.buffer(0.015).exterior if False else Bf.exterior.buffer(0.012))
                lines = [shared] if shared.geom_type == 'LineString' else list(getattr(shared, 'geoms', []))
                pts = [c for ln in lines if ln.geom_type == 'LineString' for c in ln.coords]
                if len(pts) < 2:
                    continue
                a, b = max(((u, v) for u in pts for v in pts), key=lambda e: math.dist(*e))
                L = math.dist(a, b)
                if L < 0.25:
                    continue
                mx, mn = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                ex, en = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
                zz = lambda x, n: min(pa[0] * x + pa[1] * n + pa[2], pb[0] * x + pb[1] * n + pb[2])
                if max(zz(mx + ex * .15, mn + en * .15), zz(mx - ex * .15, mn - en * .15)) > zz(mx, mn) - 0.005:
                    continue                                   # a valley or a flat joint, no cap
                seen = [g for g, _ in regions]
                line = LineString([a, b])
                if seen:
                    line = line.intersection(unary_union(seen).buffer(0.04))
                for ln in ([line] if line.geom_type == 'LineString' else getattr(line, 'geoms', [])):
                    cs = list(ln.coords)
                    if len(cs) > 1 and ln.length > 0.2:
                        M.tube([(x, n, zz(x, n) + lift + 0.015) for x, n in (cs[0], cs[-1])], 0.085,
                               'metal', col('metal', p.r.get('col', '#8a3a30'), 0.85), seg=6, caps=True)
    downpipes(M, B, parts)


def gutter(M, a, b, nrm, z, c):
    """half-round channel along edge a-b, hanging outside"""
    r = 0.065
    pts = [(0.022 + r - r * math.cos(t), -r * math.sin(t)) for t in [math.pi * i / 4 for i in range(5)]]
    ring = lambda p: [(p[0] + nrm[0] * d, p[1] + nrm[1] * d, z + dz) for d, dz in pts]
    A, B_ = ring(a), ring(b)
    for i in range(len(pts) - 1):
        M.dface((A[i], B_[i], B_[i + 1], A[i + 1]), 'metal', c)
    M.dface(A, 'metal', c)
    M.dface(B_, 'metal', c)


def downpipes(M, B, parts):
    """one pipe per gutter edge (max 4), from the end nearest to a corner of the walls down to the ground"""
    ring = B['ring']
    used = []
    for a, b, nrm, z, gc, L in sorted(B['gutters'], key=lambda g: -g[5]):
        if len(used) >= 4 or L < 2.0 or B['spec'].get('no_downpipes'):
            break
        ends = []
        for end, other in ((a, b), (b, a)):
            t = ((other[0] - end[0]) / L, (other[1] - end[1]) / L)
            corner = min(ring, key=lambda c: math.dist(c, end))
            d = math.dist(corner, end)
            if d < 1.6:
                # the wall corner, pushed 6 cm out of the wall that runs under this eave
                wx = corner[0] + t[0] * 0.14
                wn = corner[1] + t[1] * 0.14
                over = (end[0] - wx) * nrm[0] + (end[1] - wn) * nrm[1]
                ends.append((d, (wx, wn), over, (end[0] + t[0] * 0.2, end[1] + t[1] * 0.2)))
        if not ends:
            continue
        _, c, over, top = min(ends)
        if any(math.dist(c, u) < 1.2 for u in used) or over < 0:
            continue
        used.append(c)
        foot = (c[0] + nrm[0] * 0.07, c[1] + nrm[1] * 0.07)
        g = ground(*foot)
        cc = col('metal', gc)
        M.tube([(top[0] + nrm[0] * 0.07, top[1] + nrm[1] * 0.07, z), (foot[0], foot[1], z - 0.35), (foot[0], foot[1], g + 0.25),
                (foot[0] + nrm[0] * 0.18, foot[1] + nrm[1] * 0.18, g + 0.08)], 0.045, 'metal', cc, seg=6, caps=True)


# ------------------------------------------------------------------ openings
def hole_of(o, z=None):
    u, w, z, h = o['u'], o['w'], o['z'] if z is None else z, o['h']
    if not o.get('arch'):
        return rect(u, z, u + w, z + h)
    rise = min(w / 2, h * 0.45) if o['arch'] is True else float(o['arch'])
    pts = [(u, z), (u + w, z)]
    pts += [(u + w / 2 + w / 2 * math.cos(math.pi * i / 12), z + h - rise + rise * math.sin(math.pi * i / 12)) for i in range(13)]
    return Polygon(pts)


def curtain(M, F, B, inner, kind, d, rng):
    u0, z0, u1, z1 = inner.bounds
    white = col('paint', rng.choice(['#dcdcd4', '#d2d3cc', '#e2ded2', '#c9ccc8']))      # seen through glass: never pure white

    def strip(poly, k, dd=0.0, c=white):
        if not poly.is_valid:
            poly = poly.buffer(0)                               # a narrow fold that crossed itself
        if not poly.is_empty:
            sheet(M, F, poly.intersection(inner), d + dd, 'paint', shade(c, k))
    w, h = u1 - u0, z1 - z0

    def net(a, b, bottom, fold=0.16, tones=(1.0, 0.9), dd=0.0):
        n = max(2, int((b - a) / fold))
        for i in range(n):
            p, q = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
            sc = 0.035 * abs(math.sin(i * math.pi / 3))
            strip(Polygon([(p, bottom + sc), (q, bottom + sc * .5), (q, z1), (p, z1)]), tones[i % len(tones)], dd + 0.001 * (i % 2))

    def lace(pa, pb, qa, qb, bottom):
        """net panel from top edge pa..pb to hem qa..qb; thin gaps between the folds let the dark glass through"""
        n = max(2, int(abs(pb - pa) / 0.11))
        for i in range(n):
            s, e, gap = i / n, (i + 1) / n, 0.07
            t0, t1 = pa + (pb - pa) * s, pa + (pb - pa) * (e - gap / n)
            b0, b1 = qa + (qb - qa) * s, qa + (qb - qa) * (e - gap / n)
            sc = 0.07 * abs(math.sin(i * math.pi / 3))
            strip(Polygon([(b0, bottom + sc), (b1, bottom + sc * .4), (t1, z1), (t0, z1)]), (0.84, 0.77, 0.81, 0.74)[i % 4], 0.001 * (i % 2))
    if kind == 'lace':
        pick, m = rng.random(), (u0 + u1) / 2
        if pick < 0.3:                                          # across the whole light
            lace(u0, u1, u0, u1, z0 + h * rng.uniform(0.03, 0.22))
        elif pick < 0.65:                                       # parted in the middle and tied back
            for e, sgn in ((u0, 1), (u1, -1)):
                lace(e, m - sgn * 0.015, e, e + sgn * w * rng.uniform(0.14, 0.26), z0 + h * 0.04)
            strip(rect(u0, z1 - h * 0.1, u1, z1), 0.9, 0.004)
        elif pick < 0.85:                                       # lower half and a short valance
            lace(u0, u1, u0, u1, z1 - h * 0.2)
            z1, top = z0 + h * rng.uniform(0.45, 0.6), z1
            lace(u0, u1, u0, u1, z0 + 0.02)
            z1 = top
        else:                                                   # pushed to one side
            a, sgn = (u0, 1) if rng.random() < 0.5 else (u1, -1)
            lace(a, a + sgn * w * rng.uniform(0.62, 0.78), a, a + sgn * w * rng.uniform(0.35, 0.55), z0 + h * 0.05)
    elif kind == 'half':                                        # drapes at one or both sides, the rest dark glass
        pick = rng.random()
        for s, e in ((1, u0), (-1, u1))[:1 if pick < 0.35 else 2]:
            wd = w * rng.uniform(0.16, 0.3)
            for i, k in enumerate((0.9, 0.72, 0.84)):
                a0, a1 = s * wd * i / 3, s * wd * (i + 1) / 3
                strip(Polygon([(e + a0 * 0.6, z0), (e + a1 * 0.6, z0), (e + a1, z1), (e + a0, z1)]), k, 0.001 * (i % 2))
    elif kind == 'side':                                        # net across, gathered drapes at both sides
        net(u0, u1, z0 + h * rng.uniform(0.18, 0.34), tones=(0.86, 0.76))
        for s, e in ((1, u0), (-1, u1)):
            for i, k in enumerate((1.0, 0.86, 0.96, 0.8)):
                a, b = e + s * w * 0.055 * i, e + s * w * 0.055 * (i + 1)
                strip(rect(min(a, b), z0, max(a, b), z1), k, 0.003 + 0.001 * (i % 2))
        strip(rect(u0, z1 - 0.1, u1, z1), 0.9, 0.006)
    elif kind == 'zebra':                                       # day-night roller blind: opaque and sheer stripes
        z = z1
        while z > z0 + 0.01:
            strip(rect(u0, max(z0, z - 0.09), u1, z), 0.95)
            strip(rect(u0, max(z0, z - 0.15), u1, z - 0.09), 0.36, 0.001)
            z -= 0.15
    elif kind == 'blind':
        bot = z1 - h * rng.uniform(0.3, 0.55)
        z = z1
        i = 0
        while z - 0.055 > bot:
            strip(rect(u0, z - 0.05, u1, z), (0.8, 0.66)[i % 2])
            z -= 0.055
            i += 1
        strip(rect(u0, z - 0.02, u1, z), 0.5)


def window(M, F, B, o, hole):
    u, w, z, h = o['u'], o['w'], o['z'], o['h']
    dp = float(o.get('depth', 0.13))
    fc = col('paint', o.get('frame', '#e9e8e3'))
    sur = o.get('surround')
    rm, rc = (('paint', col('paint', sur)) if sur else (B['mat'], B['wrgb']))
    rim(M, F, hole, -dp, 0, rm, shade(rc, 0.88), inner=True)
    lit = o.get('lit')
    if lit:
        sheet(M, F, hole, -dp, 'glass_lit', col('glass_lit', '#e8b060'))
    else:
        K.glazing(M, F, hole, -dp, B['rng'], o.get('glass'))
    fw = 0.065
    inner = hole.buffer(-fw, join_style='mitre')
    slab(M, F, hole.difference(inner), -dp, -dp + 0.06, 'paint', fc)
    u0, z0, u1, z1 = inner.bounds
    pn = o.get('panes') or ([1, 1] if w < 0.75 else [2, 1] if w < 1.9 else [3, 1])
    nx, ny = int(pn[0]), int(pn[1]) if len(pn) > 1 else 1
    tr = o.get('transom') or 0
    tr = 0.28 if tr is True or tr == 1 else float(tr)
    ztr = z1 - h * tr if tr > 0.05 else None
    bars = []
    cells = []
    zs = [z0 + ((ztr or z1) - z0) * j / ny for j in range(ny + 1)]
    us = [u0 + (u1 - u0) * i / nx for i in range(nx + 1)]
    for i in range(nx):
        for j in range(ny):
            cells.append((us[i], zs[j], us[i + 1], zs[j + 1]))
        if ztr:
            cells.append((us[i], ztr, us[i + 1], z1))
    for x in us[1:-1]:
        bars.append(rect(x - 0.028, z0, x + 0.028, z1))
    for y in zs[1:-1] + ([ztr] if ztr else []):
        bars.append(rect(u0, y - 0.028, u1, y + 0.028))
    if bars:
        slab(M, F, unary_union(bars).intersection(inner), -dp, -dp + 0.052, 'paint', fc)
    for a, b, c, d in cells:                                   # sash frames inside every light
        cell = rect(a, b, c, d).intersection(inner).buffer(-0.026 if nx + ny + bool(ztr) > 2 else 0, join_style='mitre')
        if cell.is_empty:
            continue
        sheet(M, F, cell.difference(cell.buffer(-0.038, join_style='mitre')), -dp + 0.035, 'paint', shade(fc, 0.94))
    kind = o.get('curtain')
    rng = random.Random('%.2f,%.2f,%.2f' % F(u, z, 0.0))      # per window, so editing one house leaves the others alone
    if not kind and not lit and not o.get('shutter') and not o.get('door_like'):
        kind = rng.choices(['none', 'lace', 'half', 'blind'], [38, 24, 24, 14])[0]
    if kind and kind != 'none':
        with K.fine(M):
            curtain(M, F, B, inner, kind, -dp + 0.008, rng)
    elif kind == 'none' and not lit:                            # bare window: dark glass, frame and a sky reflection
        a, b, c, d = inner.bounds
        x, wd, lean = a + (c - a) * rng.uniform(0.25, 0.6), (c - a) * 0.13, (d - b) * 0.35
        streak = Polygon([(x - lean, b), (x - lean + wd, b), (x + wd, d), (x, d)]).intersection(inner)
        sheet(M, F, streak.difference(unary_union(bars)) if bars else streak, -dp + 0.004, 'metal', col('metal', '#8d9aa6'))
    if o.get('shutter') and o.get('shutter_style') == 'vertical':
        ribs(M, F, u + 0.02, z + h * (1 - min(1.0, float(o['shutter']))), u + w - 0.02, z + h, -dp + 0.07,
             col('metal', o.get('shutter_col', '#a8acb0')))
    elif o.get('shutter'):
        f = min(1.0, float(o['shutter']))
        c = col('paint', o.get('shutter_col', o.get('shutter_box', '#c9c6bd')))
        z = z + h
        i = 0
        while z - 0.055 >= o['z'] + o['h'] * (1 - f) - 1e-3:
            sheet(M, F, rect(u + 0.02, z - 0.05, u + w - 0.02, z).intersection(hole), -dp + 0.075, 'paint', shade(c, (0.95, 0.8)[i % 2]))
            z -= 0.055
            i += 1
    if o.get('shutter_box'):
        c = col('paint', o['shutter_box'])
        top = o['z'] + o['h']
        fbox(M, F, u - 0.05, u + w + 0.05, top - 0.02, top + 0.19, 0.0, 0.085, 'paint', c)
        for a in (u - 0.04, u + w):
            fbox(M, F, a, a + 0.04, o['z'], top, -0.01, 0.045, 'paint', c)
    if sur:
        ring = hole.buffer(0.11, join_style='mitre').difference(hole).difference(rect(u - 1, o['z'] - 2, u + w + 1, o['z']))
        slab(M, F, ring, 0.0, 0.028, 'paint', col('paint', sur))
    if o.get('sill', True) is not False and not o.get('door_like'):
        c = col('paint', o['sill'] if isinstance(o.get('sill'), str) else '#b9b6ae')
        fbox(M, F, u - 0.06, u + w + 0.06, o['z'] - 0.05, o['z'] + 0.004, -dp + 0.05, 0.065, 'paint', c, ())
    if o.get('grille'):
        with K.fine(M):
            grille(M, F, o, col('metal', o['grille']))


def grille(M, F, o, c):
    u, w, z, h = o['u'], o['w'], o['z'], o['h']
    gh = h * float(o.get('grille_h', 1.0))
    d = 0.055
    n = max(3, int(w / 0.13))
    for zz in (z + 0.05, z + gh - 0.05, z + gh - 0.17):
        K.curve(M, F, [(u - 0.04, zz), (u + w + 0.04, zz)], d, 0.011, 'metal', c)
    for i in range(n + 1):
        x = u + w * i / n
        K.curve(M, F, [(x, z + 0.03), (x, z + gh - 0.03)], d, 0.008, 'metal', c)
        if i < n:
            K.curve(M, F, K.spiral(x + w / n / 2, z + gh - 0.11, min(0.05, w / n / 2.2), 1.3, 1.57, 1 if i % 2 else -1, 12), d, 0.006, 'metal', c)
    for x in (u - 0.04, u + w + 0.04):
        for zz in (z + 0.05, z + gh - 0.05):
            M.tube([F(x, zz, 0), F(x, zz, d)], 0.009, 'metal', c)


def door(M, F, B, o, hole):
    u, w, z, h = o['u'], o['w'], o['z'], o['h']
    dp = float(o.get('depth', 0.18))
    dc = o.get('col', '#6b4128')
    mat = o.get('mat', 'wood_clean' if dc.lower() not in ('#ffffff', '#f0f0f0', '#e8e8e8') else 'paint')
    c = col(mat, dc)
    rim(M, F, hole, -dp, 0, B['mat'], shade(B['wrgb'], 0.86), inner=True)
    fc = col('paint', o.get('frame', dc), 0.8 if 'frame' not in o else 1.0)
    u0, z0, u1, z1 = hole.bounds
    frame = hole.difference(rect(u0 + 0.075, z0 - 1, u1 - 0.075, z1 - 0.075))
    slab(M, F, frame, -dp, -dp + 0.07, 'paint', fc)
    leafa = hole.difference(frame)
    sheet(M, F, leafa, -dp + 0.02, mat, c)
    leaves = 2 if w >= 1.45 else 1
    glass = float(o.get('glass', 0) or 0)
    iw = (w - 0.15) / leaves
    for k in range(leaves):
        a, b = u + 0.075 + iw * k, u + 0.075 + iw * (k + 1)
        if leaves == 2 and k:
            sheet(M, F, rect(a - 0.012, z, a + 0.012, z1 - 0.08), -dp + 0.024, 'paint', shade(fc, 0.5))
        zl = z + 0.16
        zt = z + h - 0.22
        if glass > 0.02:
            gw = (b - a) - 0.26 if glass >= 0.45 else min(0.3, (b - a) * 0.34)
            gz0 = zt - max(0.25, (h - 0.35) * min(0.85, glass * (1 if glass >= 0.45 else 2.0)))
            gr = rect((a + b - gw) / 2, gz0, (a + b + gw) / 2, zt)
            K.glazing(M, F, gr, -dp + 0.028, B['rng'])
            slab(M, F, gr.buffer(0.035, join_style='mitre').difference(gr), -dp + 0.02, -dp + 0.045, mat, shade(c, 1.12))
            if gz0 - zl > 0.35:
                slab(M, F, rect(a + 0.12, zl, b - 0.12, gz0 - 0.14), -dp + 0.02, -dp + 0.038, mat, shade(c, 1.1))
        else:
            mid = z + h * 0.45
            for p, q in ((zl, mid - 0.06), (mid + 0.06, zt)):
                slab(M, F, rect(a + 0.12, p, b - 0.12, q), -dp + 0.02, -dp + 0.04, mat, shade(c, 1.1))
    for poly in o.get('lites') or []:                           # extra glass pieces, [[fx, fz], ..] of the opening
        g = Polygon([(u + w * p[0], z + h * p[1]) for p in poly])
        K.glazing(M, F, g, -dp + 0.044, B['rng'])
        slab(M, F, g.buffer(0.022, join_style='mitre').difference(g), -dp + 0.02, -dp + 0.055, 'paint', col('paint', '#c9b98a'))
    hx = u + w - 0.2 if leaves == 1 else u + w / 2 - 0.09
    mc = col('metal', '#c9c7c0')
    M.tube([F(hx, z + 1.05, -dp + 0.02), F(hx, z + 1.05, -dp + 0.075), F(hx - 0.11, z + 1.05, -dp + 0.075)], 0.013, 'metal', mc, seg=6, caps=True)
    fbox(M, F, u - 0.02, u + w + 0.02, z - 0.04, z + 0.015, -dp, 0.02, 'concrete', col('concrete', '#9a968e'), ())
    steps(M, F, B, o)
    cn = o.get('canopy')
    if cn:
        canopy(M, F, B, o, cn)


def steps(M, F, B, o):
    u, w, z = o['u'], o['w'], o['z']
    gz = ground(*F(u + w / 2, 0, 1.0)[:2])
    rise = z - gz
    n = int(o.get('steps') or 0)
    if rise < 0.1 or o.get('steps') == 0 or (not n and rise > 1.3):     # balcony doors and the like
        return
    n = n or max(1, round(rise / 0.17))
    step_h = rise / n
    mat = o.get('step_mat', 'concrete')
    c = col(mat, o.get('step_col', '#b5b0a6'))
    side = o.get('step_dir', 'front')
    a, b = u - 0.3, u + w + 0.3
    bottom = gz - 0.5
    land = 1.0 if side != 'front' or n > 1 else 0.45
    fbox(M, F, a, b, bottom, z - 0.01, 0.0, land, mat, c)
    for i in range(1, n):
        top = z - step_h * i
        if side == 'front':
            fbox(M, F, a, b, bottom, top, land + 0.29 * (i - 1), land + 0.29 * i, mat, c)
        else:
            s = -1 if side == 'left' else 1
            e = a if s < 0 else b
            x0, x1 = sorted((e + s * 0.29 * (i - 1), e + s * 0.29 * i))
            fbox(M, F, x0, x1, bottom, top, 0.0, land, mat, c)
    if rise > 0.55:                                             # handrail on the open side of the flight
        rc = col('metal', o.get('rail_col', '#2b2a2a'))
        run = 0.29 * (n - 1)
        if side == 'front':
            for x in (a + 0.05, b - 0.05):
                path = [(x, z + 0.9, 0.05), (x, z + 0.9, land - 0.05), (x, gz + step_h + 0.9, land + run - 0.1)]
                M.tube([F(p[0], p[1], p[2]) for p in path], 0.022, 'metal', rc, seg=6, caps=True)
                for p in path[1:]:
                    M.tube([F(p[0], p[1] - 0.9, p[2]), F(p[0], p[1], p[2])], 0.016, 'metal', rc)
        else:
            s = -1 if side == 'left' else 1
            e, far = (a, b) if s < 0 else (b, a)
            path = [(far - s * 0.05, z + 0.9), (e, z + 0.9), (e + s * run, gz + step_h + 0.9)]
            M.tube([F(x, y, land - 0.05) for x, y in path], 0.022, 'metal', rc, seg=6, caps=True)
            for x, y in path:
                M.tube([F(x, y - 0.9, land - 0.05), F(x, y, land - 0.05)], 0.016, 'metal', rc)


def canopy(M, F, B, o, cn):
    u = o['u'] + o['w'] / 2
    w, d = float(cn.get('w', o['w'] + 0.6)), float(cn.get('d', 0.9))
    z = float(cn.get('z', o['z'] + o['h'] + 0.18))
    c = col('metal', cn.get('col', '#7a2f28'))
    style = cn.get('style', 'flat')
    under = col('paint', '#d9d5cc')
    if style == 'gable':
        rise = 0.32
        for s in (-1, 1):
            q = (F(u + s * w / 2, z, 0), F(u + s * w / 2, z, d), F(u, z + rise, d), F(u, z + rise, 0))
            q = q if s > 0 else q[::-1]
            M.face(q, 'metal', c)
            M.face([(p[0], p[1], p[2] - 0.05) for p in q][::-1], 'paint', under)
            M.tube([F(u + s * w / 2, z - 0.02, d), F(u, z + rise - 0.02, d)], 0.035, 'metal', shade(c, 0.8), seg=4, caps=True)
    elif style == 'round':
        arc = [(u - w / 2 * math.cos(math.pi * i / 10), z + 0.34 * math.sin(math.pi * i / 10)) for i in range(11)]
        for (a, za), (b, zb) in zip(arc, arc[1:]):
            q = (F(a, za, 0), F(a, za, d), F(b, zb, d), F(b, zb, 0))
            M.face(q[::-1], 'metal', c)
            M.face([(p[0], p[1], p[2] - 0.035) for p in q], 'paint', under)
        K.curve(M, F, arc, d, 0.025, 'metal', shade(c, 0.7))
    else:
        fbox(M, F, u - w / 2, u + w / 2, z, z + 0.11, 0.0, d, 'metal', c, ('+y',))
        sheet(M, F, rect(u - w / 2, z, u + w / 2, z + 0.001), 0, 'paint', under)
    for x in (u - w / 2 + 0.08, u + w / 2 - 0.08):
        M.tube([F(x, z - 0.42, 0.02), F(x, z - 0.02, d * 0.7)], 0.018, 'metal', col('metal', '#3a3836'))


def ribs(M, F, u0, z0, u1, z1, d, c, pitch=0.09):
    """vertical corrugated sheet between u0 and u1"""
    n = max(2, int((u1 - u0) / pitch))
    for i in range(n):
        a, b = u0 + (u1 - u0) * i / n, u0 + (u1 - u0) * (i + 1) / n
        m = (a + b) / 2
        for p, q, dp, dq, k in ((a, m, d, d + 0.025, 1.08), (m, b, d + 0.025, d, 0.72)):
            M.face([F(p, z0, dp), F(q, z0, dq), F(q, z1, dq), F(p, z1, dp)], 'metal', shade(c, k))


def garage(M, F, B, o, hole):
    u, w, z, h = o['u'], o['w'], o['z'], o['h']
    dp = float(o.get('depth', 0.14))
    mat = o.get('mat', 'metal')
    c = col('metal' if mat == 'corrugated' else mat, o.get('col', '#6b4128'))
    rim(M, F, hole, -dp, 0, B['mat'], shade(B['wrgb'], 0.85), inner=True)
    sheet(M, F, hole, -dp, 'metal' if mat == 'corrugated' else mat, c)
    u0, z0, u1, z1 = hole.bounds
    slab(M, F, hole.difference(rect(u0 + 0.07, z0 - 1, u1 - 0.07, z1 - 0.07)), -dp, -dp + 0.05, 'metal', col('metal', o.get('frame', '#4a4a48')))
    if mat == 'corrugated':
        ribs(M, F, u + 0.07, z + 0.01, u + w - 0.07, z + h - 0.07, -dp + 0.004, col('metal', o.get('col', '#9aa0a4')))
    elif mat == 'wood_planks':
        n = max(2, int(w / 0.16))
        for i in range(n):
            a = u + 0.08 + (w - 0.16) * i / n
            slab(M, F, rect(a + 0.006, z + 0.02, a + (w - 0.16) / n - 0.006, z + h - 0.08).intersection(hole), -dp, -dp + 0.018, mat,
                 shade(c, 0.9 + 0.18 * ((i * 7) % 5) / 5))
        sheet(M, F, rect(u + w / 2 - 0.012, z, u + w / 2 + 0.012, z + h - 0.08), -dp + 0.022, 'paint', shade(c, 0.3))
    else:
        zz = z + 0.03
        while zz + 0.2 < z + h - 0.06:
            slab(M, F, rect(u + 0.08, zz, u + w - 0.08, zz + 0.27).intersection(hole), -dp, -dp + 0.022, mat, c)
            zz += 0.29
    M.tube([F(u + w / 2 - 0.12, z + 1.0, -dp + 0.05), F(u + w / 2 + 0.12, z + 1.0, -dp + 0.05)], 0.014, 'metal', col('metal', '#b9b6ae'), caps=True)
    gz = ground(*F(u + w / 2, 0, 0.3)[:2])
    if z - gz > 0.04 and o.get('ramp', True):                    # ramp up to the sill
        q = (F(u - 0.1, gz - 0.02, 0.9), F(u + w + 0.1, gz - 0.02, 0.9), F(u + w + 0.1, z, 0.0), F(u - 0.1, z, 0.0))
        M.face(q, 'concrete', col('concrete', '#a8a49c'))


POSTER_WORDS = {True: (('KEBAB', 'rollo · pita', 'od 22 zł'), ('MENU', 'box · talerz', 'frytki · sosy'), ('ZESTAW', 'kebab + napój', '29 zł')),
                False: (('PROMOCJA', 'tylko teraz', 'zapraszamy'), ('NOWOŚĆ', 'świeża dostawa', 'codziennie'), ('OFERTA', 'sprawdź ceny', 'w sklepie'))}
PICS = ('#c8862e', '#7a3a1c', '#5f8a34', '#c4402c', '#e8c24a')


def poster(M, F, a, b, z0, z1, pc, words, rng):
    """printed window poster: headline, a simple product picture on a plate, two lines of small print"""
    W, H = b - a, z1 - z0
    slab(M, F, rect(a, z0, b, z1), -0.12, -0.106, 'paint', col('paint', pc))
    K.text(M, F, words[0], a + 0.04 * W, b - 0.04 * W, z0 + 0.72 * H, z0 + 0.96 * H, -0.092, 0, 'paint', col('paint', '#fbf7ea'))
    cx, cz, r = (a + b) / 2, z0 + 0.5 * H, min(W * 0.34, H * 0.2)
    disc = lambda x, y, rr, sy=1.0: shapely.geometry.Polygon([(x + rr * math.cos(t), y + rr * sy * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 11)[:-1]])
    sheet(M, F, disc(cx, cz, r * 1.25, 0.78), -0.099, 'paint', col('paint', '#f4efe2'))
    taken = []
    for k in range(6):                                                    # food on the plate, later pieces cut around earlier ones
        g = disc(cx + rng.uniform(-.6, .6) * r, cz + rng.uniform(-.35, .35) * r, r * rng.uniform(.28, .46))
        sheet(M, F, g.difference(unary_union(taken)) if taken else g, -0.0955, 'paint', col('paint', PICS[(k + int(rng.random() * 3)) % len(PICS)]))
        taken.append(g)
    K.text(M, F, words[1], a + 0.08 * W, b - 0.08 * W, z0 + 0.17 * H, z0 + 0.28 * H, -0.092, 0, 'paint', col('paint', '#fbf7ea'))
    K.text(M, F, words[2], a + 0.1 * W, b - 0.1 * W, z0 + 0.04 * H, z0 + 0.15 * H, -0.092, 0, 'paint', col('paint', '#f6d84a'))


def shopwindow(M, F, B, o, hole):
    u, w, z, h = o['u'], o['w'], o['z'], o['h']
    rng = B['rng']
    rim(M, F, hole, -0.14, 0, B['mat'], shade(B['wrgb'], 0.86), inner=True)
    u0, z0, u1, z1 = hole.bounds
    # dark glass reflecting the sky: what a shop window looks like from the street (posters go in front)
    K.glazing(M, F, hole.buffer(0.02), -0.127, rng, o.get('inside', '#34363a'))
    lean = (z1 - z0) * 0.45
    for k, (at, wd) in enumerate(((rng.uniform(0.2, 0.4), 0.16), (rng.uniform(0.62, 0.8), 0.07))):
        x = u0 + (u1 - u0) * at
        streak = shapely.geometry.Polygon([(x - lean, z0), (x - lean + wd, z0), (x + wd, z1), (x, z1)]).intersection(hole)
        if not streak.is_empty:
            sheet(M, F, streak, -0.125 + 0.0004 * k, 'metal', col('metal', '#77838c'))
    fc = col('metal', o.get('frame', '#d8d8d4'))
    ring = hole.difference(hole.buffer(-0.07, join_style='mitre'))
    slab(M, F, ring, -0.14, -0.08, 'metal', fc, back=False)
    pn = o.get('panes') or [max(1, round(w / 1.2)), 1]
    for i in range(1, int(pn[0])):
        x = u + w * i / pn[0]
        fbox(M, F, x - 0.028, x + 0.028, z0, z1, -0.14, -0.085, 'metal', fc)
    for j in range(1, int(pn[1]) if len(pn) > 1 else 1):
        y = z + h * j / pn[1]
        fbox(M, F, u0, u1, y - 0.028, y + 0.028, -0.14, -0.088, 'metal', fc)
    tr = o.get('transom') or 0
    if tr:
        y = z1 - h * (0.25 if tr is True or tr == 1 else float(tr))
        fbox(M, F, u0, u1, y - 0.03, y + 0.03, -0.14, -0.083, 'metal', fc)
    post = o.get('poster') or []
    if post:
        np_ = max(1, int(pn[0]))
        kebab = 'kebab' in str(B['spec'].get('id', '')).lower()
        for i, pc in enumerate(post):
            pane = i * np_ // len(post) if len(post) >= np_ else i        # never across a mullion
            mates = [k for k in range(len(post)) if (k * np_ // len(post) if len(post) >= np_ else k) == pane]
            cw = w / np_ / len(mates)
            pw = min(cw * 0.8, 0.62)
            a = u + w / np_ * pane + cw * mates.index(i) + (cw - pw) / 2
            pz = z + 0.16 + (0.04 * (i % 2))
            ph = min(h * 0.45, 0.95, pw * 1.6)
            poster(M, F, a, a + pw, pz, pz + ph, pc, POSTER_WORDS[kebab][i % 3], rng)
    fbox(M, F, u0 - 0.04, u1 + 0.04, z0 - 0.05, z0, -0.1, 0.05, 'concrete', col('concrete', '#9a968e'), ())


def hatch(M, F, B, o, hole):
    """boarded loading hatch high in a wall: no ramp"""
    garage(M, F, B, dict(o, mat=o.get('mat', 'wood_planks'), ramp=False, frame=o.get('frame', '#4a3a2c'), col=o.get('col', '#7a6248')), hole)


OPENINGS = {'window': window, 'door': door, 'garage': garage, 'shopwindow': shopwindow, 'hatch': hatch}


# ------------------------------------------------------------------ balconies, signs, awnings, items
def scroll_band(M, F, u0, u1, z0, z1, d, c, step=0.34):
    r = (z1 - z0) / 2 * 0.86
    n = max(1, int((u1 - u0) / step))
    w = (u1 - u0) / n
    for i in range(n):
        x = u0 + w * (i + 0.5)
        zm = (z0 + z1) / 2
        K.curve(M, F, K.spiral(x - r * 0.95, zm, r, 1.45, 0.0, 1, 14), d, 0.007, 'metal', c)
        K.curve(M, F, K.spiral(x + r * 0.95, zm, r, 1.45, math.pi, -1, 14), d, 0.007, 'metal', c)


def rail_run(M, F, u0, u1, z, d, kind, rc, rh, side=None, belly=None, key=False):
    """one straight stretch of railing in the plane d of frame F"""
    L = u1 - u0
    if L < 0.05:
        return
    if kind == 'solid':
        fbox(M, F, u0, u1, z, z + rh, d - 0.1, d, 'paint', rc, ('-z',))
        fbox(M, F, u0 - 0.01, u1 + 0.01, z + rh, z + rh + 0.04, d - 0.13, d + 0.03, 'metal', shade(rc, 0.6), ())
        return
    if kind == 'glass':
        n = max(1, round(L / 1.1))
        for i in range(n):
            a, b = u0 + L * i / n + 0.03, u0 + L * (i + 1) / n - 0.03
            q = (F(a, z + 0.1, d), F(b, z + 0.1, d), F(b, z + rh - 0.06, d), F(a, z + rh - 0.06, d))
            M.dface(q, 'glass', col('glass', '#6f8a96'))
        for i in range(n + 1):
            x = u0 + L * i / n
            fbox(M, F, x - 0.022, x + 0.022, z, z + rh, d - 0.022, d + 0.022, 'metal', col('metal', '#9a9ea2'), ())
        K.curve(M, F, [(u0, z + rh), (u1, z + rh)], d, 0.028, 'metal', col('metal', '#b9bcc0'), 6)
        return
    if kind == 'wood':
        fbox(M, F, u0, u1, z + rh - 0.08, z + rh, d - 0.05, d + 0.05, 'wood_clean', rc, ())
        fbox(M, F, u0, u1, z + 0.08, z + 0.16, d - 0.025, d + 0.025, 'wood_clean', rc, ())
        n = max(1, int(L / 0.17))
        for i in range(n):
            a = u0 + L * (i + 0.18) / n
            fbox(M, F, a, a + L / n * 0.64, z + 0.04, z + rh - 0.08, d - 0.015, d + 0.015, 'wood_clean', shade(rc, 0.92 + 0.14 * (i % 3) / 3), ('+z',))
        return
    wrought = kind == 'wrought'
    top = z + rh
    for zz, r in ((top, 0.026), (z + 0.09, 0.014)) + (((top - 0.19, 0.012),) if wrought else ()):
        K.curve(M, F, [(u0, zz), (u1, zz)], d, r, 'metal', rc, 6)
    n = max(1, int(L / 0.125))
    M.fine += 1
    for i in range(n + 1):
        x = u0 + L * i / n
        if wrought:                                               # bellied bar: bulges out over its lower half
            if belly is None:
                path = [(z + 0.09, 0), (z + 0.25, 0.12), (z + 0.41, 0.09), (z + 0.6, 0), (top - 0.19, 0)]
            else:                                                  # pot-bellied over the whole height
                za, zb = z + 0.09, top - 0.19
                path = [(za + (zb - za) * t, belly * math.sin(math.pi * t ** 0.8)) for t in (0, .12, .28, .45, .62, .8, 1)]
            M.tube([F(x, zz, d + dd) for zz, dd in path], 0.0085 if belly is None else 0.014, 'metal', rc, seg=4)
        else:
            K.curve(M, F, [(x, z + 0.04), (x, top)], d, 0.009, 'metal', rc)
    if wrought and key:                                           # meander (greek key) bands, top and bottom
        for za, zb in ((top - 0.19, top), (z + 0.09, z + 0.24)):
            for zz in (za, zb):
                K.curve(M, F, [(u0, zz), (u1, zz)], d, 0.012, 'metal', rc, 4)
            w_ = L / max(1, round(L / 0.16))
            x = u0
            while x < u1 - 0.02:
                a, b, c_, e = x + w_ * .15, x + w_ * .85, za + 0.035, zb - 0.035
                K.curve(M, F, [(a, za), (a, e), (b, e), (b, c_), ((a + b) / 2, c_), ((a + b) / 2, (c_ + e) / 2)], d, 0.008, 'metal', rc, 4)
                x += w_
    elif wrought:
        scroll_band(M, F, u0, u1, top - 0.19, top, d, rc, 0.3)
    M.fine -= 1
    for x in [u0 + L * i / max(1, round(L / 1.5)) for i in range(max(1, round(L / 1.5)) + 1)]:
        K.curve(M, F, [(x, z - 0.02), (x, top + (0.05 if wrought else 0))], d, 0.019, 'metal', rc)


def balcony(M, F, B, b):
    u0, u1, z, d = b['u0'], b['u1'], b['z'], float(b.get('d', 1.1))
    rh = float(b.get('rail_h', 1.0))
    sc = col('concrete', b.get('slab', '#e0ddd4'))
    th = float(b.get('slab_th', 0.15))
    fbox(M, F, u0, u1, z - th, z, 0.0, d, 'concrete', sc)
    for cl in b.get('columns') or []:                              # round columns under the slab: {"u", "d", "r", "z0"}
        x, cd, cr = float(cl['u']), float(cl.get('d', d - 0.2)), float(cl.get('r', 0.15))
        base = float(cl.get('z0', ground(*F(x, 0, cd)[:2])))
        K.curve(M, F, [(x, base - 0.1), (x, z - th)], cd, cr, 'paint', col('paint', cl.get('col', b.get('slab', '#e0ddd4'))), 14)
    fbox(M, F, u0 - 0.015, u1 + 0.015, z - 0.04, z + 0.012, 0.0, d + 0.015, 'concrete', shade(sc, 0.8), ('+y',))
    kind = b.get('rail', 'bars')
    mat = 'wood_clean' if kind == 'wood' else 'paint' if kind == 'solid' else 'metal'
    rc = col(mat, b.get('rail_col', '#2b2a2a'))
    bulge = 0.0
    belly, key = b.get('belly'), bool(b.get('key'))
    rail_run(M, F, u0 + 0.04, u1 - 0.04, z, d - 0.05 - bulge, kind, rc, rh, belly=belly, key=key)
    for x, a, bb in ((u0 + 0.04, u0, u0), (u1 - 0.04, u1, u1)):    # short sides
        P, Q = F(x, 0, 0.0), F(x, 0, d - 0.05)
        S = Frame(P[:2], Q[:2]) if x < (u0 + u1) / 2 else Frame(Q[:2], P[:2])
        rail_run(M, S, 0.0, S.L, z, 0.0, kind, rc, rh, belly=belly, key=key)
    if b.get('posts'):
        for x in (u0 + 0.12, u1 - 0.12):
            g = ground(*F(x, 0, d - 0.14)[:2])
            fbox(M, F, x - 0.09, x + 0.09, g - 0.2, z - 0.15, d - 0.23, d - 0.05, 'concrete', sc, ('-z',))
    if b.get('roof'):
        rz = z + 2.55
        c = col('metal', b.get('roof_col', B['roofc']))
        q = (F(u0 - 0.1, rz, d + 0.15), F(u1 + 0.1, rz, d + 0.15), F(u1 + 0.1, rz + 0.35, 0.0), F(u0 - 0.1, rz + 0.35, 0.0))
        M.face(q, 'metal', c)
        M.face([(p[0], p[1], p[2] - 0.08) for p in q][::-1], 'paint', col('paint', '#d9d5cc'))
        K.curve(M, F, [(u0 - 0.1, rz - 0.04), (u1 + 0.1, rz - 0.04)], d + 0.15, 0.05, 'metal', shade(c, 0.8), 6)
        for x in (u0 + 0.1, u1 - 0.1):
            fbox(M, F, x - 0.05, x + 0.05, z, rz, d - 0.14, d - 0.04, 'wood_clean', col('wood_clean', '#8a6a4a'), ())


def sign(M, F, B, s):
    u0, u1, z0, z1 = s['u0'], s['u1'], s['z0'], s['z1']
    d = float(s.get('d', 0.06))
    bg = s.get('bg')
    if bg:
        fbox(M, F, u0, u1, z0, z1, 0.0, d, 'paint', col('paint', bg))
        edge = s.get('edge')
        if edge:
            slab(M, F, rect(u0, z0, u1, z1).difference(rect(u0 + 0.035, z0 + 0.035, u1 - 0.035, z1 - 0.035)), d, d + 0.012, 'paint', col('paint', edge))
    else:
        d = 0.0
    fg = col('paint', s.get('fg', '#ffffff'))
    m = 'emissive' if s.get('lit') else 'paint'
    fg = col(m, s.get('fg', '#ffffff'), 0.55 if s.get('lit') else 1.0)
    pad = min(0.1, (z1 - z0) * 0.08) if bg else 0.0
    K.text(M, F, s.get('text', ''), u0 + pad * 2, u1 - pad * 2, z0 + pad, z1 - pad, d, 0.012 if bg else 0.035, m, fg, s.get('font', 'sans'))


def awning(M, F, B, a):
    u0, u1, z, d = a['u0'], a['u1'], a['z'], float(a.get('d', 1.0))
    c1 = col('paint', a.get('col', '#f0ead8'))
    c2 = col('paint', a['stripe']) if a.get('stripe') else shade(c1, 0.93)
    drop = d * 0.34
    fbox(M, F, u0, u1, z - 0.04, z + 0.1, 0.0, 0.12, 'metal', col('metal', '#c9c6bc'))
    n = max(2, int((u1 - u0) / 0.16))
    w = (u1 - u0) / n
    for i in range(n):
        p, q, c = u0 + w * i, u0 + w * (i + 1), (c1, c2)[i % 2]
        M.dface((F(p, z - drop, d), F(q, z - drop, d), F(q, z, 0.11), F(p, z, 0.11)), 'paint', c)
        M.dface((F(p, z - drop - 0.11, d), F(p + w / 2, z - drop - 0.17, d), F(q, z - drop - 0.11, d), F(q, z - drop, d), F(p, z - drop, d)), 'paint', c)
    K.curve(M, F, [(u0, z - drop), (u1, z - drop)], d, 0.022, 'metal', col('metal', '#c9c6bc'), 6)
    for x in (u0 + 0.12, u1 - 0.12):
        M.tube([F(x, z - 0.35, 0.02), F(x, z - drop - 0.02, d - 0.03)], 0.014, 'metal', col('metal', '#9a9c9e'))


def item(M, F, B, it):
    t, u, z = it['t'], it['u'], it['z']
    c = it.get('col')
    metal = lambda h: col('metal', h)
    paint = lambda h: col('paint', h)
    if t == 'dish':
        r = float(it.get('r', 0.38))
        pts = [F(u + math.cos(a) * r, z + math.sin(a) * r, 0.24 + 0.07 * math.sin(a)) for a in [i / 14 * 2 * math.pi for i in range(14)]]
        M.face(pts, 'paint', paint(c or '#cfd0cc'))
        M.face(pts[::-1], 'metal', metal('#8a8c8c'))
        M.tube([F(u, z, 0.0), F(u, z - 0.05, 0.22)], 0.022, 'metal', metal('#55575a'))
        M.tube([F(u, z - r, 0.2), F(u, z - 0.12, 0.62)], 0.009, 'metal', metal('#55575a'))
        fbox(M, F, u - 0.035, u + 0.035, z - 0.14, z - 0.07, 0.58, 0.68, 'paint', paint('#3a3a3c'), ())
    elif t == 'lamp':
        fbox(M, F, u - 0.06, u + 0.06, z - 0.09, z + 0.09, 0.0, 0.03, 'metal', metal(c or '#2c2a28'))
        M.tube([F(u, z + 0.04, 0.02), F(u, z + 0.11, 0.11), F(u, z + 0.05, 0.16)], 0.012, 'metal', metal(c or '#2c2a28'))
        fbox(M, F, u - 0.06, u + 0.06, z - 0.12, z + 0.05, 0.1, 0.22, 'glass_lit', col('glass_lit', '#f0d9a0'), ())
        fbox(M, F, u - 0.085, u + 0.085, z + 0.05, z + 0.085, 0.075, 0.245, 'metal', metal(c or '#2c2a28'), ())
    elif t == 'ac':
        fbox(M, F, u - 0.42, u + 0.42, z - 0.28, z + 0.28, 0.04, 0.36, 'paint', paint(c or '#d8d8d4'), ())
        sheet(M, F, K.ngon(u - 0.14, z, 0.22, 16), 0.362, 'metal', metal('#55575a'))
        for i in range(-3, 4):
            sheet(M, F, rect(u - 0.36, z + i * 0.06, u + 0.08, z + i * 0.06 + 0.012), 0.364, 'paint', paint('#c9c9c4'))
    elif t == 'downpipe':
        g = ground(*F(u, 0, 0.1)[:2])
        M.tube([F(u, z, 0.09), F(u, g + 0.25, 0.09), F(u, g + 0.08, 0.28)], 0.045, 'metal', metal(c or '#6a5f58'), seg=6, caps=True)
    elif t == 'flag_pl':
        L = float(it.get('len', 1.7))
        s = -1 if it.get('dir', 'left') == 'left' else 1
        base = F(u, z, 0.0)
        tip = (u + s * L * 0.55, z + L * 0.5, L * 0.55)
        M.tube([base, F(*tip)], 0.018, 'metal', metal('#8a6a4a'), seg=6, caps=True)
        fw, fh, n = 1.0, 0.64, 10
        def pt(i, k):
            a = i / n
            x = tip[0] - s * 0.03 + (-s * 0.0) + s * a * fw * -0.0
            uu = tip[0] + (u - tip[0]) * (0.45 * k) - s * a * fw * 0.9
            zz = tip[1] + (z - tip[1]) * (0.45 * k) - a * a * 0.28 - k * fh * 0.62
            dd = tip[2] * (1 - 0.45 * k) + 0.07 * math.sin(a * 7.5) * a
            return F(uu, zz, dd)
        for k, cc in ((0, '#f4f4f2'), (1, '#d4213d')):
            for i in range(n):
                M.dface((pt(i, k / 1 * 0.5 * 2 if False else k * 0.5), pt(i + 1, k * 0.5), pt(i + 1, k * 0.5 + 0.5), pt(i, k * 0.5 + 0.5)), 'paint', paint(cc))
    elif t == 'number':
        txt = str(it.get('text', ''))
        w = max(0.24, 0.13 * len(txt) + 0.1)
        fbox(M, F, u - w / 2, u + w / 2, z - 0.11, z + 0.11, 0.0, 0.025, 'paint', paint(c or '#f0efe8'))
        if txt:
            K.text(M, F, txt, u - w / 2 + 0.03, u + w / 2 - 0.03, z - 0.09, z + 0.09, 0.026, 0.004, 'paint', paint(it.get('fg', '#1c1c1e')))
    elif t == 'meter':
        fbox(M, F, u - 0.22, u + 0.22, z - 0.3, z + 0.3, 0.0, 0.14, 'paint', paint(c or '#c9c6bc'))
        sheet(M, F, rect(u - 0.1, z + 0.02, u + 0.1, z + 0.16), 0.142, 'glass', col('glass', '#27313a'))
    elif t == 'beam':                                             # purlin end sticking out under a verge
        w, h = float(it.get('w', 0.16)), float(it.get('h', 0.2))
        fbox(M, F, u - w / 2, u + w / 2, z - h / 2, z + h / 2, 0.0, float(it.get('len', 0.6)), 'wood_clean', col('wood_clean', c or '#4a2a1e'), ())
    elif t == 'mailbox':
        fbox(M, F, u - 0.17, u + 0.17, z - 0.12, z + 0.12, 0.0, 0.11, 'metal', metal(c or '#4a2e24'))
        sheet(M, F, rect(u - 0.12, z + 0.04, u + 0.12, z + 0.06), 0.112, 'paint', paint('#14100e'))
    elif t == 'vent':
        fbox(M, F, u - 0.13, u + 0.13, z - 0.13, z + 0.13, 0.0, 0.03, 'paint', paint(c or '#c9c6bc'))
        for i in range(-2, 3):
            sheet(M, F, rect(u - 0.1, z + i * 0.04, u + 0.1, z + i * 0.04 + 0.015), 0.031, 'paint', paint('#55575a'))
    elif t == 'bench':
        g = ground(*F(u, 0, 0.35)[:2])
        wc = col('wood_planks', c or '#7a5a3a')
        for x in (u - 0.65, u + 0.57):
            fbox(M, F, x, x + 0.08, g - 0.05, g + 0.43, 0.14, 0.5, 'metal', metal('#3a3836'), ())
        for k in range(3):
            fbox(M, F, u - 0.75, u + 0.75, g + 0.43, g + 0.47, 0.14 + k * 0.13, 0.25 + k * 0.13, 'wood_planks', wc, ())
            fbox(M, F, u - 0.75, u + 0.75, g + 0.58 + k * 0.12, g + 0.67 + k * 0.12, 0.08, 0.12, 'wood_planks', wc, ())
    elif t == 'flowerbox':
        w = float(it.get('w', 1.0))
        fbox(M, F, u - w / 2, u + w / 2, z - 0.14, z, 0.02, 0.2, 'paint', paint(c or '#8a5a3a'), ())
        rng = B['rng']
        for i in range(int(w / 0.07)):
            x = u - w / 2 + 0.04 + i * 0.07
            h = rng.uniform(0.05, 0.14)
            sheet(M, F, K.ngon(x, z + h * 0.4, 0.05, 6), 0.1 + rng.uniform(-0.05, 0.07), 'paint', paint(rng.choice(['#3f6a2a', '#4f7a32', '#c43a3a', '#3f6a2a', '#d9719a'])))
    elif t == 'ladder':
        g = ground(*F(u, 0, 0.3)[:2])
        top = float(it.get('top', z))
        for x in (u - 0.22, u + 0.22):
            M.tube([F(x, g, 0.2), F(x, top, 0.2)], 0.022, 'metal', metal(c or '#55575a'), seg=6)
        zz = g + 0.3
        while zz < top:
            M.tube([F(u - 0.22, zz, 0.2), F(u + 0.22, zz, 0.2)], 0.012, 'metal', metal(c or '#55575a'))
            zz += 0.28
    else:
        B['warn'](f'unknown item type "{t}"')


# ------------------------------------------------------------------ walls
def wall_profile(parts, F, L):
    n = max(2, int(L / 0.1) + 1)
    samp = []
    para = None
    for i in range(n):
        u = L * i / (n - 1)
        p = F(min(max(u, 0.03), L - 0.03), 0, -0.09)
        z = roof_surface(parts, p[0], p[1])
        q = [r for r in parts if r.inside(p[0], p[1], 0.25)] or parts
        top = max(q, key=lambda r: r.h(p[0], p[1], True))
        if top.model == 'flat':
            z = top.eave + (float(top.r.get('parapet_h', 0.45)) if top.r.get('parapet') else 0.0)
        else:
            z -= 0.075
        samp.append((u, z))
    return V_rdp(samp, 0.012)


def V_rdp(pts, tol):
    return K.V.rdp(pts, tol)


def squeeze(o, ops, L):
    """measurements from a photo often overlap a little: slide the opening sideways or trim it until it fits.
    None when it is mostly the same hole as one already there"""
    hole = hole_of(o)
    taken = unary_union([h for _, h in ops])
    if hole.intersection(taken).area > 0.6 * hole.area:
        return None
    best = None
    for trim in (0.0, 0.1, 0.2, 0.3, 0.42):
        w = o['w'] * (1 - trim)
        if w < 0.35:
            break
        for k in range(0, 25):
            for d in ((0.0,) if k == 0 else (-0.05 * k, 0.05 * k)):
                u = o['u'] + (o['w'] - w) / 2 + d
                if u < 0.04 or u + w > L - 0.04:
                    continue
                q = dict(o, u=u, w=w)
                if hole_of(q).distance(taken) > 0.03 and (best is None or abs(d) + trim < best[0]):
                    best = (abs(d) + trim, q)
    return best and best[1]


def build_walls(M, B, parts):
    b = B['spec']
    ring = B['ring']
    base = b['ground']
    faces = b.get('faces') or {}
    plinth = b.get('plinth') or {}
    ph = float(plinth.get('h', 0) or 0)
    holes_out = []
    for k in range(len(ring)):
        a, c = ring[k], ring[(k + 1) % len(ring)]
        if math.dist(a, c) < 0.05:
            continue
        F = Frame(a, c)
        L = F.L
        face = faces.get(str(k)) or {}
        w = face.get('wall') or b.get('wall') or {}
        mat = w.get('mat', 'plaster')
        wrgb = col(mat, w.get('col', '#e8e4da'))
        B.update(mat=mat, wrgb=wrgb)
        prof = wall_profile(parts, F, L)
        gmin = min(ground(*F(L * i / 8, 0, 0.3)[:2]) for i in range(9))
        z0 = min(gmin, base) - 0.5
        wpoly = K.polys(Polygon([(0, z0), (L, z0)] + [(u, max(z, z0 + 0.2)) for u, z in prof[::-1]]).buffer(0))
        if not wpoly:
            continue
        wpoly = max(wpoly, key=lambda p: p.area)
        ops = []
        for j, o in enumerate(face.get('ops') or []):
            o = dict(o)
            o['u'] = o['u'] - o['w'] / 2                          # spec: u is the centre of the opening
            where = f'face {k} op {j} ({o["t"]})'
            if o['u'] < 0.03 or o['u'] + o['w'] > L - 0.03:
                nu = min(max(o['u'], 0.05), max(0.05, L - o['w'] - 0.05))
                nw = min(o['w'], L - 0.1)
                B['warn'](f'{where}: u {o["u"]:.2f}..{o["u"] + o["w"]:.2f} outside the wall (length {L:.2f}), moved to {nu:.2f}..{nu + nw:.2f}')
                o['u'], o['w'] = nu, nw
            top = min(K.V.interp(prof, o['u'] + o['w'] * t) for t in (0.02, 0.5, 0.98)) - 0.04
            if o['z'] + o['h'] > top and not o.get('arch'):
                if top - o['z'] < 0.25:
                    B['warn'](f'{where}: z {o["z"]:.2f} is above the wall top {top:.2f} there, skipped')
                    continue
                if o['z'] + o['h'] - top > 0.12:
                    B['warn'](f'{where}: top {o["z"] + o["h"]:.2f} above the wall/roof {top:.2f}, shortened')
                o['h'] = top - o['z']
            hole = hole_of(o)
            if any(hole.intersection(h).area > 0.02 for _, h in ops):
                fitted = squeeze(o, ops, L)
                if not fitted:
                    B['warn'](f'{where}: overlaps another opening, skipped')
                    continue
                o, hole = fitted, hole_of(fitted)
            ops.append((o, hole))
        holes = unary_union([h for _, h in ops]) if ops else Polygon()
        body = wpoly.difference(holes)

        def tint(u, z, cc, F=F):
            p = F(u, z)
            kk = 1 + 0.035 * vnoise(p[0] * 0.6, p[1] * 0.6, z * 0.9) + 0.02 * vnoise(p[0] * 2.3 + 5, p[1] * 2.1, z * 1.9)
            t = min(1.0, max(0.0, 1 - (z - base) / 0.8))
            kk *= 1 - 0.14 * t * (1 + 0.5 * vnoise(p[0] * 1.3, p[1] * 1.3, 0))
            return (min(1, cc[0] * kk), min(1, cc[1] * kk * (1 - 0.015 * t)), min(1, cc[2] * kk * (1 - 0.035 * t)))
        zp = base + ph if ph > 0 else z0
        cuts = [z0 - 1, zp, base + 0.8, base + 3.6, 1e4]
        cuts = sorted({c for c in cuts if c == z0 - 1 or c >= zp})
        nu = max(1, int(math.ceil(L / 4.5)))
        for i in range(nu):
            colm = body.intersection(sbox(L * i / nu, z0 - 2, L * (i + 1) / nu, 1e4))
            for p, q in zip(cuts, cuts[1:]):
                if q <= zp:
                    continue
                sheet(M, F, colm.intersection(sbox(-1, p, L + 1, q)), 0.0, mat, wrgb, tint)
        if ph > 0:
            pm = plinth.get('mat', 'plaster')
            pc = col(pm, plinth.get('col', '#7a5a4c'))
            pl = body.intersection(sbox(-0.03, z0 - 1, L + 0.03, zp))
            slab(M, F, pl, 0.0, 0.03, pm, pc)
        for bd in face.get('bands') or []:
            bm = bd.get('mat', 'plaster')
            z_a, z_b = bd.get('z0', z0), bd.get('z1', 99)
            area = Polygon(bd['poly']).buffer(0) if bd.get('poly') else rect(bd.get('u0', 0), z_a, bd.get('u1', L), z_b)
            g = area.intersection(wpoly).difference(holes)
            slab(M, F, g, 0.0, float(bd.get('d', 0.03)), bm, col(bm, bd.get('col', '#d8d4ca')))
        for at in face.get('attics') or []:                     # raised gable wall with an arched head above the cornice
            attic(M, F, at, wrgb)
        para = [r for r in parts if r.model == 'flat' and r.r.get('parapet')]
        if para:                                                # coping and inner face of the parapet
            r = para[0]
            zt = K.V.interp(prof, L / 2)
            if zt > r.eave + 0.2:
                fbox(M, F, -0.03, L + 0.03, zt, zt + 0.06, -0.25, 0.05, 'metal', col('metal', r.r.get('fascia', '#8a8a86')), ())
                sheet(M, Frame(F(L, 0, -0.2)[:2], F(0, 0, -0.2)[:2]), rect(0, r.eave, L, zt), 0.0, 'plaster', shade(wrgb, 0.85))
        for o, hole in ops:
            OPENINGS[o['t']](M, F, B, o, hole)
        for cn in face.get('canopies') or []:                   # bare slab over an entrance, shop front, ...
            a0_, a1_ = float(cn['u0']), float(cn['u1'])
            cz, cd, th = float(cn['z']), float(cn.get('d', 0.9)), float(cn.get('th', 0.14))
            cm = cn.get('mat', 'concrete')
            fbox(M, F, a0_, a1_, cz, cz + th, 0.0, cd, cm, col(cm, cn.get('col', '#c9c6bd')), ('+y',))
            sheet(M, F, rect(a0_ - 0.02, cz + th - 0.035, a1_ + 0.02, cz + th + 0.012), cd + 0.012, 'metal', col('metal', cn.get('edge', '#4a3a34')))
            if cn.get('brackets'):
                for x in (a0_ + 0.12, a1_ - 0.12):
                    M.tube([F(x, cz - 0.45, 0.02), F(x, cz, cd * 0.7)], 0.022, 'metal', col('metal', '#2a2a2c'))
        for bal in face.get('balconies') or []:
            balcony(M, F, B, bal)
        for s in face.get('signs') or []:
            sign(M, F, B, unhide(F, B, parts, s, ops, f'face {k} sign "{s.get("text", "")}"'))
        for aw in face.get('awnings') or []:
            awning(M, F, B, aw)
        hung = [s for s in face.get('signs') or []]
        for it in face.get('items') or []:
            if it.get('t') in ('lamp', 'camera', 'meter', 'mailbox', 'dish'):      # never in front of lettering
                for s in hung:
                    if s['u0'] - 0.15 < it['u'] < s['u1'] + 0.15 and s['z0'] - 0.25 < it['z'] < s['z1'] + 0.15:
                        it = dict(it, z=s['z0'] - 0.3)
            with K.fine(M):
                item(M, F, B, it)


def attic(M, F, a, wrgb):
    u0, u1, z0, z1 = float(a['u0']), float(a['u1']), float(a['z0']), float(a['z1'])
    shape = a.get('shape', 'arch')
    w, mid = u1 - u0, (u0 + u1) / 2
    rise = float(a.get('rise', w * 0.35))
    if shape == 'triangle':
        head = [(u0, z1), (mid, z1 + rise), (u1, z1)]
    elif shape == 'step':
        st = max(1, int(a.get('steps', 2)))
        sw, sh = w / (2 * st + 1), rise / st
        left = [(u0 + sw * (i + d), z1 + sh * i) for i in range(st) for d in (0, 1)]
        head = left + [(u0 + sw * st, z1 + rise), (u1 - sw * st, z1 + rise)] + [(u0 + u1 - p, z) for p, z in left[::-1]]
    elif shape == 'curve':                              # baroque: concave shoulders and a rounded top
        sw = w * 0.28
        left = [(u0 + sw * math.sin(math.pi / 2 * i / 6), z1 + rise * 0.55 * (1 - math.cos(math.pi / 2 * i / 6))) for i in range(7)]
        r = w / 2 - sw
        top = [(mid - r * math.cos(math.pi * i / 10), z1 + rise * 0.55 + rise * 0.45 * math.sin(math.pi * i / 10)) for i in range(11)]
        head = left + top + [(u0 + u1 - p, z) for p, z in left[::-1]]
    else:
        head = [(u0 + w * i / 14, z1 + rise * math.sin(math.pi * i / 14) ** 0.8) for i in range(15)]
    g = shapely.geometry.Polygon([(u0, z0), (u1, z0)] + head[::-1])
    mat = a.get('mat', 'plaster')
    c = col(mat, a['col']) if a.get('col') else wrgb
    d = float(a.get('d', 0.04))
    slab(M, F, g, d - 0.24, d, mat, c, back=True)
    trim = shapely.geometry.LineString([(u0 - 0.08, z1)] + head + [(u1 + 0.08, z1)]).buffer(0.065, cap_style='flat', quad_segs=2)
    slab(M, F, trim, d - 0.28, d + 0.08, mat, col(mat, a.get('trim', '#eeeeea')), back=True)
    if a.get('oculus'):
        r = float(a['oculus'])
        zc = z1 + rise * 0.35
        slab(M, F, K.ngon(mid, zc, r + 0.07, 16), d, d + 0.05, mat, col(mat, a.get('trim', '#eeeeea')))
        K.glazing(M, F, K.ngon(mid, zc, r, 16), d + 0.055, random.Random(0), '#2c3034')


def unhide(F, B, parts, s, ops, where):
    """a sign tucked under the overhang is invisible from the street: lower it until a person 10 m away sees it"""
    z0, z1, d = float(s['z0']), float(s['z1']), float(s.get('d', 0.06))
    eye, dist = ground(*F((s['u0'] + s['u1']) / 2, 0, 6.0)[:2]) + 1.7, 10.0
    limit = 1e9
    for i in range(5):
        u = s['u0'] + (s['u1'] - s['u0']) * (0.05 + 0.225 * i)
        o = 0.0
        while o < 1.6 and any(p.outer.contains(Point(*F(u, 0, o + 0.05)[:2])) for p in parts):
            o += 0.05
        if o < d + 0.05:
            continue
        hs = [p.h(*F(u, 0, o - 0.02)[:2]) for p in parts if p.outer.contains(Point(*F(u, 0, o - 0.02)[:2]))]
        edge = max(hs) - 0.14                                   # lower edge of the fascia
        limit = min(limit, edge - (edge - eye) * (o - d) / (dist - d) if edge > eye else edge)
    if z1 <= limit + 0.04:
        return s
    drop = z1 - limit
    head = max((o['z'] + o['h'] for o, _ in ops if o['u'] < s['u1'] and o['u'] + o['w'] > s['u0'] and o['z'] < z0), default=-1e9)
    new0 = max(z0 - drop, min(head + 0.04, z0))
    new1 = max(new0 + 0.22, min(z1 - drop, limit))
    B['warn'](f'{where}: hidden under the eaves, moved from z {z0:.2f}..{z1:.2f} to {new0:.2f}..{new1:.2f}')
    return dict(s, z0=new0, z1=new1)


def step_walls(M, B, parts):
    """vertical walls where one roof part stands above another inside the footprint"""
    if len(parts) < 2:
        return
    ring = Polygon(B['ring']).buffer(0)
    w = B['spec'].get('wall') or {}
    mat = w.get('mat', 'plaster')
    c = col(mat, w.get('col', '#e8e4da'))
    for p in parts:
        cs = list(shapely.geometry.polygon.orient(p.wall, 1.0).exterior.coords)
        for a, b in zip(cs, cs[1:]):
            L = math.dist(a, b)
            nx, nn = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
            k = max(1, int(math.ceil(L / 0.25)))
            row = []
            for i in range(k + 1):
                t = min(max(i / k, 0.002), 0.998)
                x, n = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                out = Point(x + nx * 0.08, n + nn * 0.08)
                top = p.h(x, n, True) - 0.06
                low = None
                if ring.contains(out) and ring.exterior.distance(out) > 0.02:
                    hs = [q.h(out.x, out.y) for q in parts if q is not p and q.inside(out.x, out.y, 0.02)]
                    if hs:
                        low = max(hs)
                row.append(((a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k), top, low))
            for (p0, t0, l0), (p1, t1, l1) in zip(row, row[1:]):
                if l0 is None or l1 is None or (t0 - l0 < 0.12 and t1 - l1 < 0.12):
                    continue
                M.face(((*p0, min(l0, t0) - 0.12), (*p1, min(l1, t1) - 0.12), (*p1, t1), (*p0, t0)), mat, c)


def cap_holes(M, B, parts):
    """footprint under no roof part gets a flat lid (and a warning: the description is incomplete)"""
    ring = Polygon(B['ring']).buffer(0)
    rest = ring.difference(unary_union([p.outer for p in parts]))
    for g in polys(rest):
        if g.area < 0.05:
            continue
        p = min(parts, key=lambda p: p.wall.distance(g))
        if g.area > 1.0:
            B['warn'](f'{g.area:.1f} m2 of the footprint is under no roof part; closed with a flat lid')
        for t in tris(g):
            M.face([(x, n, p.h(x, n, True) - 0.09) for x, n in t], 'roof_metal', col('roof_metal', p.r.get('col', '#7a3a30'), 0.85))


# ------------------------------------------------------------------ on the roof
def roof_z(parts, x, n):
    hs = [p.h(x, n) for p in parts if p.outer.contains(Point(x, n))]
    return max(hs) if hs else roof_surface(parts, x, n)


def roof_slope(parts, x, n):
    """unit downhill direction and pitch at (x, n)"""
    e = 0.12
    gx = (roof_z(parts, x + e, n) - roof_z(parts, x - e, n)) / (2 * e)
    gn = (roof_z(parts, x, n + e) - roof_z(parts, x, n - e)) / (2 * e)
    s = math.hypot(gx, gn)
    return ((-gx / s, -gn / s), s) if s > 0.02 else (None, 0.0)


def chimney(M, B, parts, ch):
    x, n, top = ch['x'], ch['n'], ch['top']
    w, d = float(ch.get('w', 0.5)), float(ch.get('d', 0.5))
    mat = ch.get('mat', 'brick_red')
    c = col(mat, ch.get('col', '#c9a090' if mat == 'brick_red' else '#c9c2b2'))
    if mat == 'brick_red' and 'col' not in ch:
        c = K.BRICK
    ang = math.atan2(parts[0].ax[1], parts[0].ax[0])
    ca, sa = math.cos(ang), math.sin(ang)
    zs = [roof_z(parts, x + ca * i * w / 2 - sa * j * d / 2, n + sa * i * w / 2 + ca * j * d / 2) for i in (-1, 1) for j in (-1, 1)]
    lo = min(zs) - 0.3
    if top < max(zs) + 0.2:
        B['warn'](f'chimney at ({x:.1f},{n:.1f}): top {top:.2f} is not above the roof {max(zs):.2f}, raised')
        top = max(zs) + 0.45
    M.abox(x, n, lo, top, w, d, mat, c, ang, ('-z', '+z'))
    M.abox(x, n, top, top + 0.09, w + 0.12, d + 0.12, 'concrete', col('concrete', ch.get('cap', '#8d8982')), ang)
    M.abox(x, n, max(zs) - 0.02, max(zs) + 0.07, w + 0.05, d + 0.05, 'metal', col('metal', '#5a5450'), ang, ('-z',))
    for i in range(max(1, int(w / 0.3))):
        k = (i + 0.5) / max(1, int(w / 0.3)) - 0.5
        M.tube([(x + ca * k * w * 0.8, n + sa * k * w * 0.8, top + 0.09), (x + ca * k * w * 0.8, n + sa * k * w * 0.8, top + 0.26)], 0.075,
               'metal', col('metal', '#4a4846'), seg=8, caps=True)


def dormer(M, B, parts, dm):
    x, n = dm['x'], dm['n']
    w, h = float(dm.get('w', 1.4)), float(dm.get('h', 1.2))
    down, pitch = roof_slope(parts, x, n)
    face = dm.get('face')
    if face is not None and 0 <= int(face) < len(B['ring']):
        a, c = B['ring'][int(face)], B['ring'][(int(face) + 1) % len(B['ring'])]
        L = math.dist(a, c)
        down = ((c[1] - a[1]) / L, -(c[0] - a[0]) / L)
    if down is None or pitch < 0.15:
        B['warn'](f'dormer at ({x:.1f},{n:.1f}) is not on a sloped roof, skipped')
        return
    t = (-down[1], down[0])                                   # left -> right seen from outside
    F = Frame((x - t[0] * w / 2, n - t[1] * w / 2), (x + t[0] * w / 2, n + t[1] * w / 2))
    z0 = roof_z(parts, x, n)
    z1 = z0 + h
    model = dm.get('model', 'gable')
    mc = dm.get('col', (B['spec'].get('wall') or {}).get('col', '#e8e4da'))
    main = max((p for p in parts if p.outer.contains(Point(x, n))), key=lambda p: p.h(x, n), default=parts[0])
    rmat = main.r.get('mat', 'roof_tile')
    rc = col(rmat, main.r.get('col', '#8a3a30'))
    fc = col('metal', main.r.get('fascia', main.r.get('col', '#6b3a30')))

    def back(u, z):
        """how far behind the front the roof reaches height z"""
        d = 0.0
        while d < 8 and roof_z(parts, *F(u, 0, -d)[:2]) < z:
            d += 0.08
        return d
    rise = 0.45 if model == 'gable' else 0.0
    pts = [(0, z0 - 0.1), (w, z0 - 0.1), (w, z1), (w / 2, z1 + rise), (0, z1)]
    if model == 'eyebrow':
        pts = [(0, z0 - 0.1), (w, z0 - 0.1)] + [(w / 2 + w / 2 * math.cos(math.pi * i / 10), z0 + h * math.sin(math.pi * i / 10)) for i in range(11)]
    front = Polygon(pts)
    nw = max(1, int(dm.get('windows', 1)))
    tri = dm.get('window') == 'triangle'
    if tri:
        apex = z0 + h + rise - 0.2
        holes = [Polygon([(0.16, z0 + 0.14), (w - 0.16, z0 + 0.14), (w / 2, apex)])]
    elif model == 'eyebrow':
        holes = [K.ngon(w / 2, z0 + h * 0.38, w * 0.27, 16, 0, h * 0.34)]
    else:
        pier = 0.14
        each = (w - 2 * 0.14 - pier * (nw - 1)) / nw
        holes = [rect(0.14 + i * (each + pier), z0 + 0.14, 0.14 + i * (each + pier) + each, z0 + h - 0.12) for i in range(nw)]
    B.update(mat='plaster', wrgb=col('plaster', mc))
    sheet(M, F, front.difference(unary_union(holes)), 0.0, 'plaster', col('plaster', mc))
    fr = dm.get('frame', '#e8e6df')
    for hole in holes:
        u0, a0, u1, a1 = hole.bounds
        if tri:
            rim(M, F, hole, -0.08, 0, 'plaster', col('plaster', mc, 0.85), inner=True)
            K.glazing(M, F, hole, -0.08, B['rng'])
            ring = hole.difference(hole.buffer(-0.07, join_style='mitre'))
            bar = rect(w / 2 - 0.025, a0, w / 2 + 0.025, a1).intersection(hole)
            slab(M, F, unary_union([ring, bar]), -0.08, -0.04, 'paint', col('paint', fr))
        else:
            window(M, F, B, dict(u=u0, z=a0, w=u1 - u0, h=a1 - a0, depth=0.08, frame=fr, sill=False,
                                 panes=[2 if u1 - u0 > 0.7 else 1, 1], curtain=dm.get('curtain'), key=f'dormer {x:.1f} {n:.1f} {u0:.2f}'), hole)
    if model == 'eyebrow':
        for i in range(10):
            (ua, za), (ub, zb) = [(w / 2 + (w / 2 + .1) * math.cos(math.pi * j / 10), z0 + (h + .08) * math.sin(math.pi * j / 10)) for j in (i, i + 1)]
            da, db = back(ua, za) + 0.1, back(ub, zb) + 0.1
            q = (F(ua, za, 0.12), F(ub, zb, 0.12), F(ub, zb, -db), F(ua, za, -da))
            M.face(q[::-1], rmat, rc)
            M.face(q, 'paint', col('paint', mc))
        return
    for u, s in ((0.0, -1), (w, 1)):                           # cheeks
        d = back(u, z1) + 0.05
        q = (F(u, z0 - 0.1, 0), F(u, z1, 0), F(u, z1, -d))
        M.face(q if s < 0 else q[::-1], 'plaster', col('plaster', mc, 0.92))
        M.face(q[::-1] if s < 0 else q, 'plaster', col('plaster', mc, 0.92))
    if model == 'shed':
        za = z1 + 0.06
        d = back(w / 2, za + 0.3) + 0.1
        q = (F(-0.15, za, 0.2), F(w + 0.15, za, 0.2), F(w + 0.15, za + 0.3, -d), F(-0.15, za + 0.3, -d))
        M.face(q, rmat, rc)
        M.face([(p[0], p[1], p[2] - 0.08) for p in q][::-1], 'paint', col('paint', '#d9d5cc'))
        fbox(M, F, -0.15, w + 0.15, za - 0.1, za + 0.015, 0.19, 0.22, 'metal', fc, ())
        return
    for s in (-1, 1):
        ue = w / 2 + s * (w / 2 + 0.16)
        ze = z1 - rise * 0.16 / (w / 2) + 0.06
        zr = z1 + rise + 0.06
        de, dr = back(min(max(ue, 0), w), ze) + 0.12, back(w / 2, zr) + 0.12
        q = (F(ue, ze, 0.18), F(w / 2, zr, 0.18), F(w / 2, zr, -dr), F(ue, ze, -de))
        q = q[::-1] if s < 0 else q
        M.face(q, rmat, rc)
        M.face([(p[0], p[1], p[2] - 0.08) for p in q][::-1], 'paint', col('paint', '#d9d5cc'))
        M.tube([F(ue, ze - 0.04, 0.18), F(w / 2, zr - 0.04, 0.18)], 0.05, 'metal', fc, seg=4, caps=True)


def roof_plane(parts, x, n):
    """the visible roof face at (x, n): ((a, b, c) with h = a*x + b*n + c, its plan region), or None"""
    best = None
    pt = Point(x, n)
    for p in parts:
        for poly, pl in p.faces:
            if not poly.buffer(0.02).contains(pt):
                continue
            h = pl[0] * x + pl[1] * n + pl[2]
            if best is None or h > best[0]:
                best = (h, p, poly, pl)
    if best is None:
        return None
    _, p, poly, pl = best
    reg = unary_union(visible(parts, p, poly, pl))
    return (pl, reg) if not reg.is_empty else None


def on_plane(pl, x, n, lift):
    """point 'lift' metres above the plane, measured along its normal"""
    k = math.sqrt(1 + pl[0] ** 2 + pl[1] ** 2)
    return (x - pl[0] / k * lift, n - pl[1] / k * lift, pl[0] * x + pl[1] * n + pl[2] + lift / k)


def skylight(M, parts, sk, warn):
    x, n = sk['x'], sk['n']
    w, h = float(sk.get('w', 0.8)), float(sk.get('h', 1.1))
    found = roof_plane(parts, x, n)
    if not found:
        warn(f'skylight at ({x:.1f},{n:.1f}) is not on the roof, skipped')
        return
    pl, reg = found
    s = math.hypot(pl[0], pl[1])
    down = (-pl[0] / s, -pl[1] / s) if s > 0.02 else (0.0, -1.0)
    t = (-down[1], down[0])
    k = 1 / math.sqrt(1 + s * s)

    def plan(hw, hh, cx, cn):
        return [(cx + t[0] * i + down[0] * j * k, cn + t[1] * i + down[1] * j * k) for i, j in ((-hw, hh), (hw, hh), (hw, -hh), (-hw, -hh))]
    cx, cn = x, n
    for _ in range(15):                                        # slide down the slope until it clears ridge and hips
        if reg.buffer(0.02).contains(Polygon(plan(w / 2 + 0.07, h / 2 + 0.07, cx, cn))):
            break
        cx, cn = cx + down[0] * 0.1, cn + down[1] * 0.1

    def quad(hw, hh, lift, mat, c):
        q = [on_plane(pl, px, pn, lift) for px, pn in plan(hw, hh, cx, cn)]
        M.face(q if ccw(q) else q[::-1], mat, c)
        return q
    o = quad(w / 2 + 0.07, h / 2 + 0.07, 0.1, 'metal', col('metal', '#55585c'))
    quad(w / 2, h / 2, 0.115, 'metal', col('metal', '#8496a8'))
    base = [on_plane(pl, px, pn, -0.02) for px, pn in plan(w / 2 + 0.07, h / 2 + 0.07, cx, cn)]
    for i in range(4):
        j = (i + 1) % 4
        M.dface((base[i], base[j], o[j], o[i]), 'metal', col('metal', '#55585c'))


def ccw(q):
    a = sum(q[i - 1][0] * q[i][1] - q[i][0] * q[i - 1][1] for i in range(len(q)))
    return a > 0


def pv(M, parts, p, warn):
    """panel array: poly = four plan corners; every module lies flat on the roof plane under its centre"""
    c = [(float(a), float(b)) for a, b in p['poly']]
    if not ccw(c):
        c = c[::-1]

    def plan(s, t):
        a = [c[0][i] + (c[1][i] - c[0][i]) * s for i in range(2)]
        b = [c[3][i] + (c[2][i] - c[3][i]) * s for i in range(2)]
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
    lu, lv = math.dist(c[0], c[1]), math.dist(c[0], c[3])
    mid = roof_plane(parts, *plan(0.5, 0.5))
    pl0 = mid[0] if mid else (0.0, 0.0, 0.0)
    s0_ = math.hypot(pl0[0], pl0[1])
    stretch = math.sqrt(1 + s0_ * s0_)
    du = ((c[1][0] - c[0][0]) / lu, (c[1][1] - c[0][1]) / lu)
    flip = s0_ > 0.02 and abs(du[0] * pl0[0] + du[1] * pl0[1]) / s0_ > 0.7      # edge 0-1 runs up the slope
    nu = max(1, round(lu * (stretch if flip else 1) / (1.7 if flip else 1.05)))
    nv = max(1, round(lv * (1 if flip else stretch) / (1.05 if flip else 1.7)))
    done = 0
    for i in range(nu):
        for j in range(nv):
            s0, s1 = (i + 0.012) / nu, (i + 0.988) / nu
            t0, t1 = (j + 0.012) / nv, (j + 0.988) / nv
            found = roof_plane(parts, *plan((s0 + s1) / 2, (t0 + t1) / 2))
            if not found:
                continue
            pl, reg = found
            if not reg.buffer(0.12).contains(Polygon([plan(s0, t0), plan(s1, t0), plan(s1, t1), plan(s0, t1)])):
                continue                                        # would stick over a ridge, hip or edge

            def at(s, t, lift, pl=pl):
                return on_plane(pl, *plan(s, t), lift)
            q = [at(s0, t0, 0.1), at(s1, t0, 0.1), at(s1, t1, 0.1), at(s0, t1, 0.1)]
            M.face(q, 'metal', col('metal', '#8e949a'))
            ms, mt = 0.025 / lu, 0.025 / lv
            q = [at(s0 + ms, t0 + mt, 0.108), at(s1 - ms, t0 + mt, 0.108), at(s1 - ms, t1 - mt, 0.108), at(s0 + ms, t1 - mt, 0.108)]
            M.face(q, 'metal', col('metal', '#1a2440'))
            for a in (1, 2, 3):
                s = s0 + (s1 - s0) * a / 4
                M.face([at(s - 0.004 / lu, t0 + mt, 0.112), at(s + 0.004 / lu, t0 + mt, 0.112), at(s + 0.004 / lu, t1 - mt, 0.112), at(s - 0.004 / lu, t1 - mt, 0.112)],
                       'metal', col('metal', '#5a6478'))
            ring = ((s0, t0), (s1, t0), (s1, t1), (s0, t1))
            for a in range(4):
                A, E = ring[a], ring[(a + 1) % 4]
                M.face((at(*A, 0.02), at(*E, 0.02), at(*E, 0.1), at(*A, 0.1)), 'metal', col('metal', '#6a7076'))
            done += 1
    if done < nu * nv:
        warn(f'pv at ({c[0][0]:.1f},{c[0][1]:.1f}): {nu * nv - done} of {nu * nv} modules do not fit on one roof face, left out')


def glazed_walls(M, B, e, pts, ringline, z0, z1):
    """low wall, window frames with mullions up to the roof on every side away from the house; "door": side index"""
    base = col('plaster', e.get('base_col', (B['spec'].get('wall') or {}).get('col', '#d8d4ca')))
    fc = col('paint', e.get('frame', '#e8e6df'))
    sill, top = z0 + float(e.get('sill', 0.8)), z1 - 0.14
    k = 0
    for p, q in zip(pts, pts[1:] + pts[:1]):
        if ringline.distance(Point((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)) < 0.3:
            continue
        F = Frame(p, q)
        door = k == int(e.get('door', -1))
        k += 1
        d0, d1 = (F.L / 2 - 0.5, F.L / 2 + 0.5) if door and F.L > 1.2 else (-9, -9)
        for a, b in ((0.0, F.L),) if d0 < 0 else ((0.0, d0), (d1, F.L)):
            sheet(M, F, rect(a, z0 - 0.4, b, sill), 0.0, 'plaster', base)
            K.glazing(M, F, rect(a, sill, b, top), -0.04, B['rng'])
            fbox(M, F, a, b, sill - 0.02, sill + 0.05, -0.05, 0.05, 'paint', fc, ())
            fbox(M, F, a, b, top - 0.55, top - 0.5, -0.04, 0.02, 'paint', fc, ())
            n = max(1, round((b - a) / 0.6))
            for i in range(n + 1):
                x = a + (b - a) * i / n
                fbox(M, F, x - 0.03, x + 0.03, sill, top, -0.04, 0.025, 'paint', fc, ())
        if d0 >= 0:
            sheet(M, F, rect(d0, z0, d1, top), -0.03, 'paint', shade(fc, 0.9))
            K.glazing(M, F, rect(d0 + 0.14, z0 + 1.0, d1 - 0.14, top - 0.15), -0.02, B['rng'])
            fbox(M, F, d1 - 0.16, d1 - 0.12, z0 + 1.0, z0 + 1.12, -0.03, 0.04, 'metal', col('metal', '#b9b6ae'), ())
        fbox(M, F, -0.02, F.L + 0.02, top, z1 - 0.02, -0.08, 0.04, 'paint', fc, ())


def extra(M, B, e):
    t = e['t']
    pts = [(float(a), float(b)) for a, b in e['poly']]
    poly = Polygon(pts)
    if not poly.exterior.is_ccw:
        pts = pts[::-1]
        poly = Polygon(pts)
    z0, z1 = float(e.get('z0', B['spec']['ground'])), float(e.get('z1', B['spec']['ground'] + 2.6))
    mat = e.get('mat', 'concrete' if t in ('terrace', 'stairs') else 'wood_clean')
    c = col(mat, e.get('col', '#b0aba0' if mat == 'concrete' else '#7a5a3c'))

    def prism(a, b, m, cc):
        for q in tris(poly):
            M.face([(x, n, b) for x, n in q], m, cc)
            M.face([(x, n, a) for x, n in q][::-1], m, cc)
        for p, q in zip(pts, pts[1:] + pts[:1]):
            M.face(((*p, a), (*q, a), (*q, b), (*p, b)), m, cc)
    ringline = LineString(B['ring'] + B['ring'][:1])
    free = [p for p in pts if ringline.distance(Point(p)) > 0.35] or pts
    if t == 'solar_heater':                                     # vacuum-tube collector with its tank, on the roof
        q = [(x, n, roof_z(B['parts'], x, n) + 0.12) for x, n in pts]
        if len(q) == 4:
            at = lambda i, j, s: tuple(q[i][k] + (q[j][k] - q[i][k]) * s for k in range(3))
            for k in range(12):
                M.tube([at(0, 1, (k + 0.5) / 12), at(3, 2, (k + 0.5) / 12)], 0.029, 'glass', col('glass', '#20283a'), seg=6, caps=True)
            top = max((0, 1), (3, 2), key=lambda e: q[e[0]][2] + q[e[1]][2])
            M.tube([(q[i][0], q[i][1], q[i][2] + 0.14) for i in top], 0.17, 'metal', col('metal', '#d8dade'), seg=10, caps=True)
        return
    if t == 'terrace':
        g = min(ground(*p) for p in pts)
        prism(min(g - 0.3, z0), z1, mat, c)
        if e.get('rail'):
            rc = col('metal', e.get('rail_col', '#2b2a2a'))
            for p, q in zip(pts, pts[1:] + pts[:1]):
                if ringline.distance(Point((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)) > 0.35:
                    S = Frame(p, q)
                    rail_run(M, S, 0, S.L, z1, -0.06, e['rail'], rc, 1.0)
    elif t == 'stairs':
        if len(pts) != 4:
            B['warn']('stairs need 4 points (bottom edge = poly[0]-poly[1]); drawn as a block')
            prism(min(ground(*p) for p in pts) - 0.2, z1, mat, c)
            return
        n = max(2, round(abs(z1 - z0) / 0.17))
        raw = [(float(a), float(b)) for a, b in e['poly']]
        for i in range(n):
            a, b = i / n, 1.0
            p0 = [raw[0][k] + (raw[3][k] - raw[0][k]) * a for k in range(2)]
            p1 = [raw[1][k] + (raw[2][k] - raw[1][k]) * a for k in range(2)]
            p2 = [raw[1][k] + (raw[2][k] - raw[1][k]) * (i + 1) / n for k in range(2)]
            p3 = [raw[0][k] + (raw[3][k] - raw[0][k]) * (i + 1) / n for k in range(2)]
            q = [p0, p1, p2, p3]
            if not ccw([(x, y, 0) for x, y in q]):
                q = q[::-1]
            top = z0 + (z1 - z0) * (i + 1) / n
            bot = min(z0, ground(*p0)) - 0.3
            M.face([(*p, top) for p in q], mat, c)
            for p, r in zip(q, q[1:] + q[:1]):
                M.face(((*p, bot), (*r, bot), (*r, top), (*p, top)), mat, c)
    else:                                                       # porch / veranda / carport: posts and a roof
        rc = col('metal', e.get('roof_col', B['roofc']))
        pc = col('wood_clean' if t != 'carport' else 'metal', e.get('col', '#6b4a32' if t != 'carport' else '#4a4a48'))
        pm = 'wood_clean' if t != 'carport' else 'metal'
        if t != 'carport':
            prism(min(ground(*p) for p in pts) - 0.3, z0, 'concrete', col('concrete', e.get('floor', '#a8a39a')))
        if e.get('glazed'):
            glazed_walls(M, B, e, pts, ringline, z0, z1)
        for p in free:
            cx, cn = poly.centroid.x, poly.centroid.y
            d = math.dist(p, (cx, cn)) or 1
            x, n = p[0] + (cx - p[0]) / d * 0.12, p[1] + (cn - p[1]) / d * 0.12
            M.abox(x, n, min(ground(x, n), z0) - 0.1, z1 - 0.12, 0.11, 0.11, pm, pc)
        # roof: falls away from the house wall
        far = max(ringline.distance(Point(p)) for p in pts) or 1
        fall = 0.0 if t == 'carport' and ringline.distance(poly) > 0.5 else float(e.get('fall', 0.35))
        zr = lambda p: z1 + fall * (1 - ringline.distance(Point(p)) / far)
        over = poly.buffer(0.18, join_style='mitre')
        for q in tris(over):
            M.face([(x, n, zr((x, n))) for x, n in q], 'roof_metal', rc)
            M.face([(x, n, zr((x, n)) - 0.1) for x, n in q][::-1], 'paint', col('paint', '#d9d5cc'))
        cs = list(shapely.geometry.polygon.orient(over, 1.0).exterior.coords)
        for p, q in zip(cs, cs[1:]):
            M.face(((*p, zr(p) - 0.16), (*q, zr(q) - 0.16), (*q, zr(q) + 0.01), (*p, zr(p) + 0.01)), 'metal', shade(rc, 0.8))


# ------------------------------------------------------------------ one building
def stretch(parts, ring):
    """roof rectangles measured a bit short of the walls are widened over the leftover (up to 2.5 m per side)"""
    foot = Polygon(ring).buffer(0)
    for _ in range(3):
        rest = [g for g in polys(foot.difference(unary_union([p.outer for p in parts]))) if g.area > 0.8]
        if not rest:
            break
        g = max(rest, key=lambda g: g.area)
        best = None
        for p in parts:
            uv = [p.local(*q) for q in g.exterior.coords]
            u0, u1 = min(-p.hu, min(u for u, _ in uv)), max(p.hu, max(u for u, _ in uv))
            v0, v1 = min(-p.hv, min(v for _, v in uv)), max(p.hv, max(v for _, v in uv))
            grow = (-p.hu - u0, u1 - p.hu, -p.hv - v0, v1 - p.hv)
            if max(grow) <= 2.5 and (best is None or sum(grow) < best[0]):
                best = (sum(grow), p, u0, u1, v0, v1)
        if not best:
            break
        _, p, u0, u1, v0, v1 = best
        r = dict(p.r, poly=[list(p.world(u, v)) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))])
        r.setdefault('axis', 'u' if p.hu >= p.hv else 'v')
        parts[p.i] = Part(r, p.i)
    return parts


def front_gables(b, ring, parts, warn):
    """faces[k].gables: the facade continues upward into a cross gable (facjata) with its own roof running back into
    the main one; faces[k].gables and tall attics also interrupt the main eave in front of them"""
    main = list(parts)
    for k, face in (b.get('faces') or {}).items():
        k = int(k)
        a, c = ring[k], ring[(k + 1) % len(ring)]
        if not (face.get('gables') or face.get('attics')):
            continue
        F = Frame(a, c)

        def P(u, d):
            return list(F(u, 0, d)[:2])

        def cut(u0, u1):
            q = Polygon([P(u0 - 0.03, -0.02), P(u1 + 0.03, -0.02), P(u1 + 0.03, 2.0), P(u0 - 0.03, 2.0)])
            for p in main:
                p.cuts.append(q)
        for g in face.get('gables') or []:
            u0, u1, eave, ridge = float(g['u0']), float(g['u1']), float(g['eave']), float(g['ridge'])
            depth = g.get('depth')
            if depth is None:                                   # run back until the main roof reaches the ridge
                depth = 0.6
                while depth < 7.0:
                    x, n = P((u0 + u1) / 2, -depth)
                    if roof_surface(main, x, n) >= ridge + 0.02:
                        break
                    depth += 0.25
                depth += 0.15
            depth = float(depth)
            top = main[0].r
            r = dict(poly=[P(u0, 0), P(u1, 0), P(u1, -depth), P(u0, -depth)], model='gable_v', eave=eave, ridge=ridge,
                     over=float(g.get('over', 0.14)), over_gable=float(g.get('over_gable', 0.1)), mat=g.get('mat', top.get('mat', 'roof_tile')),
                     col=g.get('col', top.get('col', '#7a3a30')))
            for key in ('fascia', 'soffit'):
                if g.get(key, top.get(key)):
                    r[key] = g.get(key, top.get(key))
            cut(u0, u1)
            parts.append(Part(r, len(parts)))
        for at in face.get('attics') or []:
            x, n = P((float(at['u0']) + float(at['u1'])) / 2, -0.09)
            if at.get('cut_eave', float(at['z0']) < roof_surface(main, x, n) - 0.05):
                cut(float(at['u0']) - 0.08, float(at['u1']) + 0.08)


def build(b, warn):
    """-> (Mesh, colliders, footprint ring)"""
    M = K.Mesh()
    ring = [(float(x), float(n)) for x, n in b['ring']]
    parts = stretch([Part(r, i) for i, r in enumerate(b['roofs'])], ring)
    front_gables(b, ring, parts, warn)
    B = {'spec': b, 'ring': ring, 'rng': random.Random(b['id']), 'warn': warn, 'cover': [], 'gutters': [],
         'roofc': b['roofs'][0].get('col', '#7a3a30'), 'parts': parts, 'mat': 'plaster', 'wrgb': col('plaster', '#e8e4da')}
    build_walls(M, B, parts)
    step_walls(M, B, parts)
    build_roof(M, B, parts)
    cap_holes(M, B, parts)
    for ch in b.get('chimneys') or []:
        chimney(M, B, parts, ch)
    for dm in b.get('dormers') or []:
        dormer(M, B, parts, dm)
    for sk in b.get('skylights') or []:
        skylight(M, parts, sk, warn)
    for p in b.get('pv') or []:
        pv(M, parts, p, warn)
    for e in b.get('extras') or []:
        extra(M, B, e)
    gmin = min(ground(*p) for p in ring)
    top = max(p.ridge for p in parts)
    cols = [{'t': 'poly', 'p': [[round(x, 2), round(n, 2)] for x, n in ring], 'h0': round(min(gmin, b['ground']) - 0.8, 2), 'h1': round(top, 2)}]
    for e in b.get('extras') or []:
        if e['t'] == 'terrace' and float(e.get('z1', 0)) - b['ground'] > 0.45:
            cols.append({'t': 'poly', 'p': [[round(float(x), 2), round(float(n), 2)] for x, n in e['poly']], 'h0': round(gmin - 0.5, 2), 'h1': round(float(e['z1']), 2)})
        elif e['t'] in ('porch', 'veranda', 'carport'):
            for p in e['poly']:
                cols.append({'t': 'cyl', 'c': [round(float(p[0]), 2), round(float(p[1]), 2)], 'r': 0.1, 'h0': round(gmin - 0.5, 2), 'h1': round(float(e.get('z1', b['ground'] + 2.6)), 2)})
    return M, cols

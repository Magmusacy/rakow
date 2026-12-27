"""Surveyed fences and gates (static, closed). A run is described along its path: s = metres from the start,
z = height above the terrain, d = towards the street."""
import bisect, contextlib, json, math, os, random
import shapely
import shapely.prepared
import shapely.geometry
from shapely.geometry import Polygon, LineString, Point, MultiPoint, box as sbox
from shapely.ops import unary_union
import facades_kit as K
from facades_kit import col, shade, polys, tris, ground, rect, slab

MASONRY = ('stone_white', 'stone_grey', 'brick', 'plaster')
TYPES = MASONRY + ('concrete_panel', 'bars', 'wrought', 'sheet', 'picket', 'mesh', 'hedge', 'rail', 'wood', 'slat_h', 'plank_wavy',
                   'diagonal', 'herringbone', 'concrete_openwork', 'guardrail')
GATE_TYPES = ('wrought', 'bars', 'sheet', 'wood', 'mesh', 'slat_h', 'plank_wavy', 'picket', 'diagonal', 'herringbone')
DEF_COL = {'guardrail': '#a4a8ab', 'concrete_openwork': '#b4b0a6', 'diagonal': '#7a5a3c', 'herringbone': '#7a5a3c', 'stone_white': '#e8e3d6', 'stone_grey': '#b4b0a6', 'brick': '#d9b0a0', 'plaster': '#e2ddd0', 'concrete_panel': '#b0aca2',
           'bars': '#2b292a', 'wrought': '#232426', 'sheet': '#6b2a26', 'picket': '#7a4a2e', 'mesh': '#6f7470', 'rail': '#3a3c3f',
           'wood': '#7a5236', 'hedge': '#3f5a2a',
           'slat_h': '#6a6e74', 'plank_wavy': '#8a4a24'}

_roads = None


def roads():
    global _roads
    if _roads is None:
        m = json.load(open(os.path.join(K.ROOT, 'game/world/map.json')))
        _roads = [(LineString([q[:2] for q in r['p']]), r['w'], r['kind']) for r in m['roads'] if len(r['p']) > 1]
        _roads_route = json.load(open(os.path.join(K.ROOT, 'data/build/route_podole.json')))['route']
        _roads.append((LineString(_roads_route), 3.0, 'route'))
    return _roads


class Path:
    def __init__(s, pts):
        s.p = [(float(a), float(b)) for a, b in pts]
        s.s = [0.0]
        for a, b in zip(s.p, s.p[1:]):
            s.s.append(s.s[-1] + math.dist(a, b))
        s.L = s.s[-1]
        # ground profile sampled every ~2 m and at the corners
        s.ks, s.kg = [], []
        for i in range(len(s.p) - 1):
            n = max(1, int(math.ceil((s.s[i + 1] - s.s[i]) / 2.0)))
            for j in range(n + (i == len(s.p) - 2)):
                q = s.s[i] + (s.s[i + 1] - s.s[i]) * j / n
                s.ks.append(q)
                s.kg.append(ground(*s.xy(q)))

    def seg(s, q):
        return min(max(bisect.bisect_right(s.s, q) - 1, 0), len(s.p) - 2)

    def xy(s, q, d=0.0):
        i = s.seg(q)
        a, b = s.p[i], s.p[i + 1]
        L = s.s[i + 1] - s.s[i] or 1
        ux, un = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        t = q - s.s[i]
        return a[0] + ux * t + un * d, a[1] + un * t - ux * d

    def g(s, q):
        i = min(max(bisect.bisect_right(s.ks, q) - 1, 0), len(s.ks) - 2)
        t = (q - s.ks[i]) / ((s.ks[i + 1] - s.ks[i]) or 1)
        return s.kg[i] + (s.kg[i + 1] - s.kg[i]) * min(max(t, 0), 1)

    def __call__(s, q, z, d=0.0):
        x, n = s.xy(q, d)
        return (x, n, s.g(q) + z)

    def cuts(s, a, b):
        """sub-intervals of [a, b] that do not cross a corner or a ground knot"""
        c = [a] + [k for k in sorted(set(s.ks) | set(s.s)) if a + 0.02 < k < b - 0.02] + [b]
        return list(zip(c, c[1:]))


def street_side(pts):
    """+1 if the street is on the right of the path (d > 0), else -1"""
    path = Path(pts)
    score = 0.0
    for t in (0.2, 0.5, 0.8):
        q = path.L * t
        p = Point(path.xy(q))
        line, w, _ = min(roads(), key=lambda r: r[0].distance(p))
        near = line.interpolate(line.project(p))
        rx, rn = path.xy(q, 1.0)
        score += math.dist((rx, rn), (near.x, near.y)) - p.distance(near)
    return 1 if score <= 0 else -1


def blocked(x, n):
    """on a carriageway or in the car route: surveyed geometry must not narrow it"""
    p = Point(x, n)
    return any(line.distance(p) < (1.4 if kind == 'route' else w / 2 - 0.25) for line, w, kind in roads() if kind not in ('footway', 'path', 'steps', 'cycleway'))


def face_slab(M, P, g, d, mat, c, flip=False, tint=True):
    """flat polygon (s, z) at depth d, split so that it follows the ground"""
    b = g.bounds
    if not b:
        return
    for a, e in P.cuts(b[0], b[2]):
        for t in tris(g.intersection(sbox(a, -10, e, 50))):
            pts = [P(q, z, d) for q, z in t]
            M.face(pts[::-1] if flip else pts, mat, c)


def band(M, P, s0, s1, z0, z1, d0, d1, mat, c, ends=True):
    """rectangular bar following the path, between depths d0 < d1"""
    for a, b in P.cuts(s0, s1):
        M.face((P(a, z0, d1), P(b, z0, d1), P(b, z1, d1), P(a, z1, d1)), mat, c)
        M.face((P(b, z0, d0), P(a, z0, d0), P(a, z1, d0), P(b, z1, d0)), mat, c)
        M.face((P(a, z1, d1), P(b, z1, d1), P(b, z1, d0), P(a, z1, d0)), mat, c)
        M.face((P(a, z0, d0), P(b, z0, d0), P(b, z0, d1), P(a, z0, d1)), mat, c)
    if ends:
        M.face((P(s0, z0, d0), P(s0, z0, d1), P(s0, z1, d1), P(s0, z1, d0)), mat, c)
        M.face((P(s1, z0, d1), P(s1, z0, d0), P(s1, z1, d0), P(s1, z1, d1)), mat, c)


# ------------------------------------------------------------------ rubble stone
def relief(s, z):
    """low swelling of a rubble face in metres (the stones themselves are in the stone_white normal map)"""
    return 0.016 * K.V.vnoise(s * 4.1, z * 5.3, 0.3) + 0.009 * K.V.vnoise(s * 9.7 + 3, z * 8.9, 1.7)


def stones(M, P, region, d, c, rng, flip=False, cell=0.3, bumps=1.3):
    """rubble face in the plane at depth d (region in (s, z)): a coarse displaced sheet with the stone_white texture
    plus a few stones standing proud; flip = the face looks towards -d, bumps = proud stones per square metre"""
    out = -1 if flip else 1
    if region.is_empty:
        return
    x0, z0, x1, z1 = region.bounds
    inner = region.buffer(-0.04)
    edge = region.exterior if hasattr(region, 'exterior') else region.boundary
    cache = {}

    def vert(q, z):
        key = (round(q, 3), round(z, 3))
        if key not in cache:
            def f(a, b):
                return max(0.0, 0.012 + relief(a, b)) * min(1.0, max(0.0, edge.distance(Point(a, b)) / 0.06))
            h = f(q, z)
            fs, fz = (f(q + 0.03, z) - f(q - 0.03, z)) / 0.06, (f(q, z + 0.03) - f(q, z - 0.03)) / 0.06
            p = P(q, z, d + out * h)
            o, t = P(q, z, d + out * 0.1), P(q + 0.02, z, d)
            b0 = P(q, z, d)
            N = ((o[0] - b0[0]) / 0.1, (o[1] - b0[1]) / 0.1)
            T = (t[0] - b0[0], t[1] - b0[1])
            L = math.hypot(*T) or 1
            T = (T[0] / L, T[1] / L)
            n = (N[0] - T[0] * fs, N[1] - T[1] * fs, -fz)
            L = math.sqrt(sum(v * v for v in n)) or 1
            cache[key] = (p, tuple(v / L for v in n))
        return cache[key]
    corners = [s for s in P.s[1:-1] if x0 < s < x1]
    xs = sorted({x0, x1, *corners, *[x0 + cell * i for i in range(1, int((x1 - x0) / cell) + 1)]})
    zs = sorted({z0, z1, *[z0 + cell * i for i in range(1, int((z1 - z0) / cell) + 1)]})
    prep = shapely.prepared.prep(region.buffer(1e-6))
    for a, b in zip(xs, xs[1:]):
        for e, g in zip(zs, zs[1:]):
            if b - a < 0.005 or g - e < 0.005:
                continue
            box = sbox(a, e, b, g)
            if prep.contains(box):
                pieces = [[(a, e), (b, e), (b, g), (a, g)]]
            else:
                pieces = tris(region.intersection(box))
            for poly in pieces:
                vv = [vert(q, z) for q, z in poly]
                tone = [shade(c, 0.94 + 0.12 * K.V.vnoise(q * 1.7, z * 1.9, 4.0)) for q, z in poly]
                pts, nrm, uv = [v[0] for v in vv], [v[1] for v in vv], [(q * out, z) for q, z in poly]
                if flip:
                    pts, nrm, uv, tone = pts[::-1], nrm[::-1], uv[::-1], tone[::-1]
                M.face(pts, 'stone_white', tone, uv, nrm)
    if inner.is_empty:
        return
    for _ in range(int(inner.area * bumps + rng.random())):
        for _try in range(8):
            q, z = rng.uniform(x0, x1), rng.uniform(z0, z1)
            if inner.contains(Point(q, z)):
                proud(M, P, q, z, d, c, rng, flip)
                break


def proud(M, P, q, z, d, c, rng, flip=False, size=None, depth=None):
    """one stone sticking out of the face: an irregular five/six-sided stub"""
    out = -1 if flip else 1
    rx, rz = size or (rng.uniform(0.04, 0.085), rng.uniform(0.03, 0.055))
    n = rng.choice((5, 6))
    a0 = rng.uniform(0, 6.3)
    ring = [(rx * math.cos(a0 + 6.283 * i / n) * rng.uniform(0.75, 1.15), rz * math.sin(a0 + 6.283 * i / n) * rng.uniform(0.75, 1.15)) for i in range(n)]
    h = depth or rng.uniform(0.028, 0.05)
    cc = shade(c, rng.uniform(0.86, 1.12))
    base = [P(q + a, z + b, d) for a, b in ring]
    top = [P(q + a * 0.7, z + b * 0.7, d + out * h) for a, b in ring]
    uv = [(q + a, z + b) for a, b in ring]
    M.face(top[::-1] if flip else top, 'stone_white', cc, uv[::-1] if flip else uv)
    for i in range(n):
        j = (i + 1) % n
        quad = (base[i], base[j], top[j], top[i])
        for tri, t in (((0, 1, 2), (i, j, j)), ((0, 2, 3), (i, j, i))):
            pts = [quad[k] for k in tri]
            u = [uv[i], uv[j], (uv[j][0], uv[j][1] + h)] if tri == (0, 1, 2) else [uv[i], (uv[j][0], uv[j][1] + h), (uv[i][0], uv[i][1] + h)]
            M.face(pts[::-1] if flip else pts, 'stone_white', shade(cc, 0.9), u[::-1] if flip else u)


def cap_slab(M, P, s0, s1, z, half, c):
    """one flat poured slab on top of the rubble"""
    if s1 - s0 > 0.03:
        band(M, P, s0, s1, z - 0.01, z + 0.06, -half - 0.035, half + 0.035, 'concrete', c)


def whiten(c, k=0.65):
    """limestone is nearly colourless; keep only a trace of the surveyed tint"""
    g = 0.3 * c[0] + 0.55 * c[1] + 0.15 * c[2]
    return tuple(min(1.0, (v + (g - v) * k) * 1.07) for v in c[:3])


def pillar(M, P, s, w, h, mat, c, cap, rng, lift=0.0, pc_hex='#e8e3d6'):
    """square post of side w centred on the path at s, height h above the ground"""
    x, n = P.xy(s)
    g = P.g(s)
    a, b = P.xy(s - w / 2), P.xy(s + w / 2)
    if math.dist(a, b) < w * 0.5:                              # at a path end: extrapolate
        i = P.seg(s)
        p, q = P.p[i], P.p[i + 1]
        L = math.dist(p, q)
        ux, un = (q[0] - p[0]) / L, (q[1] - p[1]) / L
    else:
        ux, un = (b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)
    ang = math.atan2(un, ux)
    capc = col('concrete', cap) if cap else None
    if mat in ('stone_white', 'stone_grey'):
        # textured box (the masonry pattern does the work) plus a few stones breaking the silhouette at the corners
        core = w - 0.04
        sc = whiten(col('stone_white', pc_hex))
        M.abox(x, n, g - 0.1, g + h, core, core, 'stone_white', sc, ang, ('-z', '+z'))
        ca, sa = math.cos(ang), math.sin(ang)
        nk = max(3, min(5, int(round(h * 2.6))))
        for k in range(nk):
            i, j = ((-1, -1), (1, -1), (1, 1), (-1, 1))[(k * 3 + rng.randrange(2)) % 4]
            z = g + (k + rng.uniform(0.25, 0.75)) * (h - 0.04) / nk
            cx, cn = x + (ca * i - sa * j) * core * 0.47, n + (sa * i + ca * j) * core * 0.47
            M.abox(cx, cn, z - 0.035, z + rng.uniform(0.02, 0.05), rng.uniform(0.07, 0.12), rng.uniform(0.07, 0.12), 'stone_white',
                   shade(sc, rng.uniform(0.86, 1.12)), ang + rng.uniform(-0.6, 0.6), ('-z',))
        cc = capc or col('concrete', '#b6b3ac')
        M.abox(x, n, g + h - 0.01, g + h + 0.07, w + 0.07, w + 0.07, 'concrete', cc, ang)
    elif mat == 'split_block':                                  # stacked rough concrete blocks, one course per 20 cm
        nk = max(1, int(round(h / 0.2)))
        for k in range(nk):
            z0, z1 = g + h * k / nk - (0.15 if k == 0 else 0), g + h * (k + 1) / nk - 0.012
            ww = w + rng.uniform(-0.012, 0.022)
            M.abox(x, n, z0, z1, ww, ww, 'concrete', shade(c, rng.uniform(0.82, 1.16)), ang + rng.uniform(-0.035, 0.035), ('-z',))
        M.abox(x, n, g - 0.1, g + h - 0.012, w - 0.035, w - 0.035, 'concrete', shade(c, 0.55), ang, ('-z', '+z'))
        M.abox(x, n, g + h - 0.012, g + h + 0.055, w + 0.07, w + 0.07, 'concrete', capc or shade(c, 1.05), ang)
    else:
        m = {'stone_blocks': 'concrete', 'brick': 'brick_red'}.get(mat, mat)
        if m not in K.MATLIB and m not in K.PLAIN:
            m = 'concrete'
        cc = K.BRICK if m == 'brick_red' else c
        M.abox(x, n, g - 0.3, g + h, w, w, m, cc, ang, ('-z',))
        if capc:
            M.abox(x, n, g + h, g + h + 0.06, w + 0.08, w + 0.08, 'concrete', capc, ang)


class Flat:
    """one straight face for stones(): s along A->B, d outward (right of A->B)"""
    def __init__(s, a, b, g):
        s.a, s.L, s.g = a, math.dist(a, b), g
        s.U = ((b[0] - a[0]) / s.L, (b[1] - a[1]) / s.L)
        s.s = [0.0, s.L]

    def __call__(s, q, z, d=0.0):
        return (s.a[0] + s.U[0] * q + s.U[1] * d, s.a[1] + s.U[1] * q - s.U[0] * d, s.g + z)


# ------------------------------------------------------------------ metal and timber panels
def top_fn(kind, s0, s1, h, rise):
    L = max(s1 - s0, 1e-3)
    if kind == 'arch':
        return lambda s: h + rise * math.sin(math.pi * min(max((s - s0) / L, 0), 1))
    if kind == 'concave':
        return lambda s: h + rise * (1 - math.sin(math.pi * min(max((s - s0) / L, 0), 1)))
    if kind == 'wave':
        return lambda s: h + rise * 0.7 * math.cos(2 * math.pi * (s - s0) / L)
    return lambda s: h


def rod(M, P, pts, d, r, c, seg=4):
    M.tube([P(s, z, d) for s, z in pts], r, 'metal', c, seg)


def flat(M, P, pts, d, r, c):
    """thin flat iron (scrolls, lattice) seen from either side: two shared vertices a point instead of a three-sided tube"""
    pts = [p for i, p in enumerate(pts) if not i or math.dist(p, pts[i - 1]) > 0.004]
    if len(pts) < 2:
        return
    o, q = P(pts[0][0], pts[0][1], d), P(pts[0][0], pts[0][1], d + 0.1)
    n = tuple((q[k] - o[k]) * 10 for k in range(3))
    side = []
    for i, (s, z) in enumerate(pts):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
        L = math.dist(a, b) or 1.0
        ds, dz = -(b[1] - a[1]) / L * r * 1.15, (b[0] - a[0]) / L * r * 1.15
        side.append((P(s - ds, z - dz, d), P(s + ds, z + dz, d)))
    for (a0, a1), (b0, b1) in zip(side, side[1:]):
        quad = [a0, b0, b1, a1]
        M.face(quad, 'metal', c, nrm=[n] * 4)
        M.face(quad[::-1], 'metal', c, nrm=[n] * 4)


def along(s0, s1, f, n=None):
    n = n or max(2, int((s1 - s0) / 0.2))
    return [(s0 + (s1 - s0) * i / n, f(s0 + (s1 - s0) * i / n)) for i in range(n + 1)]


def scrolls(M, P, s0, s1, top, c, d, drop=0.2, step=0.26):
    """band of paired C-scrolls under the (possibly curved) top rail"""
    n = max(1, round((s1 - s0) / step))
    w = (s1 - s0) / n
    r = min(drop * 0.46, w * 0.27)
    rod(M, P, along(s0, s1, lambda s: top(s) - drop), d, 0.011, c)
    for i in range(n):
        x = s0 + w * (i + 0.5)
        for sg in (-1, 1):
            z = top(x + sg * r * 0.95) - drop / 2
            flat(M, P, K.spiral(x + sg * r * 0.98, z, r, 1.4, math.pi if sg > 0 else 0.0, -sg, 12), d, 0.0075, c)


def lattice(M, P, s0, s1, z0, z1, d, c, step=0.115):
    for z in (z0, z1):
        rod(M, P, [(s0, z), (s1, z)], d, 0.014, c)
    H = z1 - z0
    for sg in (1, -1):
        a = s0 - H
        while a < s1:
            t0, t1 = max(0.0, s0 - a), min(H, s1 - a)              # 45 degree bar from (a, foot) rising H
            if t1 - t0 > 0.02:
                z = (lambda t: z0 + t) if sg > 0 else (lambda t: z1 - t)
                flat(M, P, [(a + t0, z(t0)), (a + t1, z(t1))], d, 0.0065, c)
            a += step


kind_wood = [False]


def panel(M, P, s0, s1, z0, top, kind, c, gate=False, d=0.0, rng=None, wood=False, board=None):
    kind_wood[0] = wood
    if kind in ('slat_h', 'plank_wavy'):
        boards(M, P, s0, s1, z0, top, kind, c, gate, d, rng or random.Random(1), wood or kind == 'plank_wavy', board)
        return
    with K.fine(M) if kind not in ('sheet', 'wood', 'picket') else contextlib.nullcontext():
        _panel(M, P, s0, s1, z0, top, kind, c, gate, d, rng)


def boards(M, P, s0, s1, z0, top, kind, c, gate, d, rng, wood, board=None):
    """horizontal boards: straight metal / timber slats with gaps (slat_h) or waney planks (plank_wavy)"""
    L = s1 - s0
    if L < 0.08:
        return
    mat = 'wood_planks' if wood else 'metal'
    bc = col(mat, c)
    wavy = kind == 'plank_wavy'
    zmax = min(top(s0), top(s1))
    bh, gap = board or ((0.19, 0.014) if wavy else (0.105, 0.045))      # "board": [height, gap]
    n = max(2, int(round((zmax - z0 + gap) / (bh + gap))))
    heights = [rng.uniform(0.7, 1.35) if wavy else 1.0 for _ in range(n)]
    k_ = (zmax - z0 - gap * (n - 1)) / sum(heights)
    nx = max(2, int(math.ceil(L / (0.2 if wavy else 3.0))))
    xs = [s0 + L * i / nx for i in range(nx + 1)]

    def edge(amp):                                             # one wavy joint, shared by the two planks at it
        f1, f2, f3 = rng.uniform(2.0, 4.5), rng.uniform(5.5, 9.0), rng.uniform(11.0, 16.0)
        p1, p2, p3 = (rng.uniform(0, 6.3) for _ in range(3))
        return [amp * (math.sin(f1 * x + p1) * 0.55 + math.sin(f2 * x + p2) * 0.3 + math.sin(f3 * x + p3) * 0.15) for x in xs]
    joints = [edge(rng.uniform(0.035, 0.075) if wavy and 0 < k < n else 0.012 if wavy else 0.0) for k in range(n + 1)]
    lo = z0
    for k in range(n):
        hi = lo + heights[k] * k_
        el, eh = joints[k], joints[k + 1]
        cc = shade(bc, rng.uniform(0.76, 1.2) if wood else 1.0)
        for i in range(nx):
            q = [(xs[i], lo + el[i]), (xs[i + 1], lo + el[i + 1]), (xs[i + 1], hi + eh[i + 1]), (xs[i], hi + eh[i])]
            front, back = [P(x, z, d + 0.016) for x, z in q], [P(x, z, d - 0.008) for x, z in q]
            M.face(front, mat, cc)
            M.face(back[::-1], mat, cc)
            for a, b in ((0, 1), (2, 3)):                       # lower and upper edge of the board
                M.face((back[a], back[b], front[b], front[a]), mat, shade(cc, 0.72))
        lo = hi + gap
    if gate:
        fc = col('metal', '#33353a' if not wood else '#2a2826')
        for s in (s0 + 0.025, s1 - 0.025):
            band(M, P, s - 0.025, s + 0.025, z0 - 0.02, top(s), d - 0.03, d + 0.028, 'metal', fc)


def slanted(M, P, s0, s1, z0, top, kind, c, gate, d, rng, wood):
    """diagonal boards, or herringbone: bays with the slope alternating"""
    L = s1 - s0
    if L < 0.15:
        return
    mat = 'wood_planks' if wood else 'metal'
    bc = col(mat, c)
    zmax = min(top(s0), top(s1))
    bays = max(2, round(L / 0.65)) if kind == 'herringbone' else 1
    w, gap = 0.11, 0.014
    for j in range(bays):
        a, b = s0 + L * j / bays, s0 + L * (j + 1) / bays
        up = 1 if j % 2 == 0 else -1
        bay = rect(a, z0, b, zmax)
        step = (w + gap) * math.sqrt(2)
        t = a - (zmax - z0)
        while t < b + (zmax - z0):
            x0 = t if up > 0 else a + b - t - step + gap * 1.41
            dx = (zmax - z0) * up
            strip = Polygon([(x0, z0), (x0 + w * 1.414, z0), (x0 + w * 1.414 + dx, zmax), (x0 + dx, zmax)])
            t += step
            cc = shade(bc, rng.uniform(0.8, 1.16) if wood else 1.0)
            for g in polys(strip.intersection(bay)):
                if g.area < 0.004:
                    continue
                q = list(shapely.geometry.polygon.orient(g, 1.0).exterior.coords)[:-1]
                M.face([P(x, z, d + 0.014) for x, z in q], mat, cc, q)
                M.face([P(x, z, d - 0.008) for x, z in q][::-1], mat, cc, q[::-1])
    fc = col(mat, c, 0.7)
    for x in [s0 + L * j / bays for j in range(bays + 1)]:       # frame
        band(M, P, x - 0.025, x + 0.025, z0 - 0.02, zmax + 0.02, d - 0.03, d + 0.028, mat, fc)
    for z in (z0 - 0.02, zmax - 0.03):
        band(M, P, s0, s1, z, z + 0.055, d - 0.03, d + 0.03, mat, fc)


def openwork(M, P, s0, s1, z0, top, c, d, hole):
    """cast concrete panel pierced with rows of circles; the top follows the panel's top line (arched)"""
    L = s1 - s0
    if L < 0.3:
        return
    cc = col('concrete_panel', c)
    g = Polygon([(s0, z0), (s1, z0)] + along(s0, s1, top, 10)[::-1])
    r = hole
    zt = min(top(s0), top(s1))
    nx = max(1, int((L - 0.12) / (2 * r + 0.07)))
    nz = max(1, int((zt - z0 - 0.45) / (2 * r + 0.07)))
    holes = [K.ngon(s0 + L * (i + 0.5) / nx, zt - 0.12 - r - (2 * r + 0.07) * j, r, 8, math.pi / 8) for i in range(nx) for j in range(nz)]
    g = g.difference(unary_union(holes))
    d0, d1 = d - 0.035, d + 0.035
    for q in K.tris(g):
        M.face([P(s, z, d1) for s, z in q], 'concrete_panel', cc, q)
        M.face([P(s, z, d0) for s, z in q][::-1], 'concrete_panel', cc, q[::-1])
    for part in K.polys(g):
        part = shapely.geometry.polygon.orient(part, 1.0)
        K.rim(M, P, Polygon(part.exterior), d0, d1, 'concrete_panel', cc)
        for ring in part.interiors:                  # hole walls: smooth, so neighbouring facets share their vertices
            pts = list(ring.coords)
            mid = ring.centroid
            at, run = [], 0.0
            for i, (s, z) in enumerate(pts):
                run += math.dist(pts[i - 1], (s, z)) if i else 0.0
                L2 = math.dist((mid.x, mid.y), (s, z)) or 1.0
                o, c = P(s, z, d0), P(s + (mid.x - s) / L2 * 0.01, z + (mid.y - z) / L2 * 0.01, d0)
                nl = math.dist(o, c) or 1.0
                at.append((s, z, run, tuple((c[k] - o[k]) / nl for k in range(3))))
            for a, b in zip(at, at[1:]):
                M.face([P(a[0], a[1], d0), P(b[0], b[1], d0), P(b[0], b[1], d1), P(a[0], a[1], d1)], 'concrete_panel', cc,
                       [(a[2], 0), (b[2], 0), (b[2], 0.07), (a[2], 0.07)], [a[3], b[3], b[3], a[3]])


def lattice_panel(M, P, s0, s1, z0, top, c, d, pitch=0.21, half=0.075):
    """cast panel: solid foot, upper part a diagonal lattice (diamond openings), arched top"""
    L = s1 - s0
    if L < 0.4:
        return
    cc = col('concrete_panel', c)
    g = Polygon([(s0, z0), (s1, z0)] + along(s0, s1, top, 10)[::-1])
    foot = z0 + (min(top(s0), top(s1)) - z0) * 0.4
    inner = Polygon([(s0 + 0.07, foot), (s1 - 0.07, foot)] + along(s0 + 0.07, s1 - 0.07, lambda s: top(s) - 0.085, 10)[::-1])
    holes, j = [], 0
    while foot + j * pitch / 2 < max(top((s0 + s1) / 2), top(s0)):
        x = s0 + (pitch / 2 if j % 2 else 0.0)
        while x < s1 + half:
            z = foot + j * pitch / 2
            q = Polygon([(x - half, z), (x, z - half), (x + half, z), (x, z + half)]).intersection(inner)
            if q.area > 0.0015:
                holes.append(q)
            x += pitch
        j += 1
    slab(M, P, g.difference(unary_union(holes)), d - 0.035, d + 0.035, 'concrete_panel', cc, back=True)


def fan_panel(M, P, s0, s1, z0, h, c, d):
    """cast panel with an arched crown filled by a fan of openings (the common "wachlarz" mould)"""
    L = s1 - s0
    if L < 0.5:
        return
    cc = col('concrete_panel', c)
    mid = (s0 + s1) / 2
    rise = min(0.34, L * 0.2)
    zs = h - rise                                                # shoulder: where the crown starts
    half = L * 0.4
    arc = [(mid - half * math.cos(math.pi * i / 14), zs + rise * math.sin(math.pi * i / 14)) for i in range(15)]
    g = Polygon([(s0, z0), (s1, z0), (s1, zs)] + arc[::-1] + [(s0, zs)])
    ax, az, base = half - 0.09, rise - 0.07 + 0.1, zs - 0.1       # the fan reaches a little below the shoulder
    spokes, holes = 7, []
    for i in range(spokes):
        t0, t1 = math.pi * (i + 0.12) / spokes, math.pi * (i + 0.88) / spokes
        ring = lambda k, t: (mid - ax * k * math.cos(t), base + az * k * math.sin(t))
        holes.append(Polygon([ring(0.42, t0), ring(1.0, t0), ring(1.0, (t0 + t1) / 2), ring(1.0, t1), ring(0.42, t1)]))
    holes.append(Polygon([(mid - ax * 0.28 * math.cos(math.pi * i / 8), base + az * 0.28 * math.sin(math.pi * i / 8)) for i in range(9)]))
    g = g.difference(unary_union(holes))
    slab(M, P, g, d - 0.035, d + 0.035, 'concrete_panel', cc, back=True)
    for z in (z0 + (zs - z0) * 0.36, z0 + (zs - z0) * 0.68):     # moulded grooves of the lower slabs
        for dd in (0.035, -0.035):
            q = (P(s0, z - 0.012, d + dd * 1.04), P(s1, z - 0.012, d + dd * 1.04), P(s1, z + 0.012, d + dd * 1.04), P(s0, z + 0.012, d + dd * 1.04))
            M.face(q if dd > 0 else q[::-1], 'concrete_panel', shade(cc, 0.72))


def portal(M, P, s0, s1, q, h, d=0.0):
    """arched brick or stone portal around a wicket: two piers and the arch ring over them"""
    mat = {'brick': 'brick_red'}.get(q.get('mat', 'brick_red'), q.get('mat', 'brick_red'))
    stone = mat.startswith('stone')
    c = K.BRICK if mat == 'brick_red' else whiten(col('stone_white', q.get('col', '#d8d2c4'))) if stone else col(mat, q.get('col', '#c8c0b0'))
    mat = 'stone_white' if stone else mat
    wp, depth = float(q.get('w', 0.38)), float(q.get('d', 0.4))
    w = s1 - s0
    rise = float(q.get('rise', w * 0.45))
    spring = float(q.get('h', h + rise + 0.35)) - rise - wp
    mid = (s0 + s1) / 2
    arc = [(mid - w / 2 * math.cos(math.pi * i / 14), spring + rise * math.sin(math.pi * i / 14)) for i in range(15)]
    out = [(mid + (w / 2 + wp) * math.cos(math.pi * i / 14), spring + (rise + wp) * math.sin(math.pi * i / 14)) for i in range(15)]
    roof = q.get('roof')
    if roof:                                                     # square body with a gable facing the street
        roof = roof if isinstance(roof, dict) else {}
        eave = spring + rise * 0.75
        apex = max(eave + float(roof.get('rise', (w / 2 + wp) * 0.55)), spring + rise + 0.22)
        x0, x1 = s0 - wp, s1 + wp
        g = Polygon([(x0, -0.15), (s0, -0.15)] + arc + [(s1, -0.15), (x1, -0.15), (x1, eave), (mid, apex), (x0, eave)])
        slab(M, P, g, d - depth / 2, d + depth / 2, mat, c, back=True)
        over, th = float(roof.get('over', 0.14)), 0.07
        rm = roof.get('mat', 'roof_metal')
        rc = col(rm, roof.get('col', '#4a3430'))
        k = (apex - eave) / ((x1 - x0) / 2)
        f, b = d + depth / 2 + over, d - depth / 2 - over
        for xe, side in ((x0 - over, 1), (x1 + over, -1)):
            ze = eave - k * over
            lo_f, lo_b, hi_f, hi_b = (xe, ze, f), (xe, ze, b), (mid, apex, f), (mid, apex, b)
            top = [P(u, z + th, dd) for u, z, dd in (lo_f, hi_f, hi_b, lo_b)]
            under = [P(u, z + 0.005, dd) for u, z, dd in (lo_f, hi_f, hi_b, lo_b)]
            M.face(top if side > 0 else top[::-1], rm, rc)
            M.face(under[::-1] if side > 0 else under, rm, shade(rc, 0.6))
            for a_, b_ in ((lo_f, hi_f), (hi_b, lo_b), (lo_b, lo_f)):      # fascia round the edges
                M.dface((P(a_[0], a_[1], a_[2]), P(b_[0], b_[1], b_[2]), P(b_[0], b_[1] + th, b_[2]), P(a_[0], a_[1] + th, a_[2])), 'metal', col('metal', roof.get('col', '#4a3430')))
        return wp
    g = Polygon([(s0 - wp, -0.15), (s0, -0.15)] + arc + [(s1, -0.15), (s1 + wp, -0.15)] + out)
    slab(M, P, g, d - depth / 2, d + depth / 2, mat, c, back=True)
    cap = col('concrete', q.get('cap', '#b0aba0'))
    for a, b in zip(out, out[1:]):                               # weathering course along the top of the arch
        for dd in (-depth / 2 - 0.03, depth / 2 + 0.03):
            M.face((P(a[0], a[1] + 0.05, dd), P(b[0], b[1] + 0.05, dd), P(b[0], b[1], dd), P(a[0], a[1], dd))[::-1 if dd > 0 else 1], 'concrete', cap)
        M.face((P(a[0], a[1] + 0.05, depth / 2 + 0.03), P(b[0], b[1] + 0.05, depth / 2 + 0.03), P(b[0], b[1] + 0.05, -depth / 2 - 0.03), P(a[0], a[1] + 0.05, -depth / 2 - 0.03))[::-1], 'concrete', cap)
    return wp


mesh_wire = [0.0045, 0.12]          # wire radius and spacing of the fence being built ("wire", "cell")


def _panel(M, P, s0, s1, z0, top, kind, c, gate, d, rng):
    """one panel between two posts: bars / wrought / sheet / wood / picket / mesh"""
    L = s1 - s0
    if L < 0.08:
        return
    mc = col('metal', c)
    if kind in ('wood', 'picket'):
        wc = col('wood_planks', c)
        bw, gap = (0.11, 0.012) if kind == 'wood' else (0.085, 0.045)
        n = max(1, int(round(L / (bw + gap))))
        w = L / n
        for i in range(n):
            a, b = s0 + i * w + gap / 2, s0 + (i + 1) * w - gap / 2
            zt = top((a + b) / 2)
            pts = [(a, z0), (b, z0), (b, zt - 0.05), ((a + b) / 2, zt), (a, zt - 0.05)] if kind == 'picket' else [(a, z0), (b, z0), (b, top(b)), (a, top(a))]
            cc = shade(wc, (rng or random).uniform(0.84, 1.12))
            front = [P(q, z, d + 0.014) for q, z in pts]
            back = [P(q, z, d - 0.008) for q, z in pts]
            M.face(front, 'wood_planks', cc)
            M.face(back[::-1], 'wood_planks', cc)
        for z in (z0 + 0.14, min(top(s0), top(s1)) - 0.22):
            band(M, P, s0, s1, z, z + 0.07, d - 0.05, d - 0.008, 'wood_planks', shade(wc, 0.7))
        if gate:                                             # frame and brace of the leaf
            fc = col('metal', '#2a2826')
            band(M, P, s0 + 0.02, s1 - 0.02, z0 + 0.1, z0 + 0.14, d + 0.014, d + 0.024, 'metal', fc)
            zt = min(top(s0), top(s1)) - 0.24
            band(M, P, s0 + 0.02, s1 - 0.02, zt, zt + 0.04, d + 0.014, d + 0.024, 'metal', fc)
            for s in (s0 + 0.03, s1 - 0.03):
                band(M, P, s - 0.025, s + 0.025, z0, top(s) - 0.08, d - 0.05, d - 0.01, 'metal', fc)
        return
    if kind in ('diagonal', 'herringbone'):
        slanted(M, P, s0, s1, z0, top, kind, c, gate, d, rng or random.Random(1), kind_wood[0])
        return
    if kind == 'sheet':
        n = max(1, int(round(L / 0.2)))
        for i in range(n):
            a, b = s0 + L * i / n, s0 + L * (i + 1) / n
            raised = d + (0.012 if i % 2 else -0.004)
            cc = shade(mc, 1.0 if i % 2 else 0.86)
            q = [(a, z0), (b, z0), (b, top(b) - 0.02), (a, top(a) - 0.02)]
            M.face([P(x, z, raised) for x, z in q], 'metal', cc)
            M.face([P(x, z, raised - 0.012) for x, z in q][::-1], 'metal', cc)
        for z in (z0, ):
            band(M, P, s0, s1, z, z + 0.06, d - 0.03, d + 0.03, 'metal', shade(mc, 0.75))
        rod(M, P, along(s0, s1, top), d, 0.028, shade(mc, 0.75), 6)
        for s in (s0 + 0.02, s1 - 0.02):
            rod(M, P, [(s, z0), (s, top(s))], d, 0.024, shade(mc, 0.75), 4)
        return
    if kind == 'mesh':
        wire, cell = mesh_wire
        n = max(1, int(L / cell))
        for i in range(n + 1):
            s = s0 + L * i / n
            rod(M, P, [(s, z0), (s, top(s))], d, wire, mc, 3)
        z = z0 + 0.05
        while z < top(s0) - 0.03:
            rod(M, P, [(s0, z), (s1, z)], d, wire, mc, 3)
            z += cell * 1.67
        rod(M, P, along(s0, s1, top), d, 0.02, mc, 6)
        for s in (s0, s1):
            rod(M, P, [(s, z0), (s, top(s))], d, 0.02, mc, 6)
        return
    wrought = kind == 'wrought'
    fr = 0.028 if gate else 0.016
    rod(M, P, along(s0, s1, top), d, fr, mc, 6)
    rod(M, P, [(s0, z0 + 0.03), (s1, z0 + 0.03)], d, fr, mc, 6)
    if gate:
        for s in (s0 + fr, s1 - fr):
            rod(M, P, [(s, z0), (s, top(s))], d, fr, mc, 6)
    sp = 0.115
    n = max(1, int(round((L - 0.06) / sp)))
    tip = not wrought
    for i in range(n + 1):
        s = s0 + 0.03 + (L - 0.06) * i / n
        zt = top(s) + (0.08 if tip else 0.0)
        rod(M, P, [(s, z0 + 0.03), (s, zt)], d, 0.0085, mc)
        if tip:
            q, up = [P(s - 0.02, zt, d), P(s + 0.02, zt, d), P(s, zt + 0.06, d)], [(0, 0, 1)] * 3
            M.face(q, 'metal', mc, nrm=up)
            M.face(q[::-1], 'metal', mc, nrm=up)
        elif wrought and i % 2 == 0:                               # small finial over every other bar
            rod(M, P, [(s, zt), (s, zt + 0.055)], d, 0.006, mc)
            M.face([P(s - 0.018, zt + 0.055, d), P(s, zt + 0.03, d), P(s + 0.018, zt + 0.055, d), P(s, zt + 0.095, d)], 'metal', mc)
            M.face([P(s, zt + 0.095, d), P(s + 0.018, zt + 0.055, d), P(s, zt + 0.03, d), P(s - 0.018, zt + 0.055, d)], 'metal', mc)
    if wrought:
        hh = min(top(s0), top(s1)) - z0
        scrolls(M, P, s0 + 0.03, s1 - 0.03, top, mc, d, drop=min(0.28 if gate else 0.22, hh * 0.32))
        if gate:                                                   # dense diagonal lattice in the lower third
            lattice(M, P, s0 + 0.03, s1 - 0.03, z0 + 0.04, z0 + hh * 0.34, d, mc)
        elif hh > 0.9:                                       # dense lower part
            zl = z0 + min(0.5, hh * 0.34)
            rod(M, P, [(s0, zl), (s1, zl)], d, 0.012, mc)
            for i in range(n):
                s = s0 + 0.03 + (L - 0.06) * (i + 0.5) / n
                rod(M, P, [(s, z0 + 0.03), (s, zl - 0.06)], d, 0.0065, mc)
                flat(M, P, K.spiral(s, zl - 0.04, 0.028, 1.2, -1.57, 1, 8), d, 0.005, mc)
    else:
        rod(M, P, along(s0, s1, lambda s: top(s) - 0.14), d, 0.012, mc)


# ------------------------------------------------------------------ solid foliage (opt-in hedge styles)
def leaf(M, p, nrm, w, l, c, rng):
    """one leaf card: a diamond at p whose face looks along nrm (tilted at random)"""
    n = [v + rng.uniform(-0.55, 0.55) for v in nrm]
    k = math.sqrt(sum(v * v for v in n)) or 1.0
    n = [v / k for v in n]
    a = [rng.uniform(-1, 1) for _ in range(3)]
    d = sum(x * y for x, y in zip(a, n))
    u = [x - d * y for x, y in zip(a, n)]
    k = math.sqrt(sum(v * v for v in u)) or 1.0
    u = [v / k for v in u]
    v = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
    M.face([tuple(p[i] - u[i] * l for i in range(3)), tuple(p[i] - v[i] * w for i in range(3)),
            tuple(p[i] + u[i] * l for i in range(3)), tuple(p[i] + v[i] * w for i in range(3))], 'rubber', shade(c, rng.uniform(0.7, 1.3)))


def clipped_hedge(f, rng):
    """{"type":"hedge","style":"clipped"}: a box-shaped body along "p" with flat top and leaf cards on the surface"""
    M, cols = K.Mesh(), []
    pts = [tuple(map(float, p)) for p in f['p']]
    h, w = float(f.get('h', 0.8)), float(f.get('w', 0.7))
    c = col('rubber', f.get('col', '#4f8a22'))
    dens = float(f.get('leaves', 90))
    core = LineString(pts).buffer(w / 2 - 0.03, cap_style=2, join_style=2, mitre_limit=2.0)
    for t in tris(core):
        M.face([(x, n, ground(x, n) + h - 0.03) for x, n in t], 'rubber', shade(c, 0.85))
    M.fine += 1
    for t in tris(core):                                       # leaves on the top
        (ax, an), (bx, bn), (cx, cn) = t
        area = abs((bx - ax) * (cn - an) - (cx - ax) * (bn - an)) / 2
        for _ in range(int(area * dens + rng.random())):
            r1, r2 = math.sqrt(rng.random()), rng.random()
            x = ax * (1 - r1) + bx * r1 * (1 - r2) + cx * r1 * r2
            n = an * (1 - r1) + bn * r1 * (1 - r2) + cn * r1 * r2
            leaf(M, (x, n, ground(x, n) + h - 0.02 + rng.uniform(0, 0.025)), (0, 0, 1), 0.035, 0.065, shade(c, 1.12), rng)
    M.fine -= 1
    for part in polys(core):
        part = shapely.geometry.polygon.orient(part, 1.0)      # outline CCW, holes CW: outside is to the right
        for ring in [part.exterior, *part.interiors]:
            q = list(ring.coords)
            for (ax, an), (bx, bn) in zip(q, q[1:]):
                L = math.hypot(bx - ax, bn - an)
                if L < 0.01:
                    continue
                out = ((bn - an) / L, -(bx - ax) / L, 0.0)
                m = max(1, int(math.ceil(L / 0.6)))
                for j in range(m):
                    x0, n0 = ax + (bx - ax) * j / m, an + (bn - an) * j / m
                    x1, n1 = ax + (bx - ax) * (j + 1) / m, an + (bn - an) * (j + 1) / m
                    g0, g1 = ground(x0, n0), ground(x1, n1)
                    M.face([(x0, n0, g0 - 0.05), (x1, n1, g1 - 0.05), (x1, n1, g1 + h - 0.03), (x0, n0, g0 + h - 0.03)], 'rubber', shade(c, 0.6))
                M.fine += 1
                for _ in range(int(L * h * dens + rng.random())):
                    s, z = rng.random(), rng.random() * (h - 0.02)
                    x, n = ax + (bx - ax) * s, an + (bn - an) * s
                    d = rng.uniform(0.0, 0.03)
                    leaf(M, (x + out[0] * d, n + out[1] * d, ground(x, n) + z), out, 0.035, 0.065, shade(c, 0.65 + 0.4 * z / h), rng)
                M.fine -= 1
    for a, b in zip(pts, pts[1:]):
        g = (ground(*a), ground(*b))
        cols.append({'t': 'seg', 'a': [round(a[0], 2), round(a[1], 2)], 'b': [round(b[0], 2), round(b[1], 2)],
                     'r': round(w / 2, 2), 'h0': round(min(g) - 0.4, 2), 'h1': round(max(g) + h, 2)})
    return M, cols


def ground_cover(f, rng):
    """{"type":"hedge","style":"mound"}: "p" is the outline of a bed closed by one mass of low shrubs, "h" high"""
    M = K.Mesh()
    bed = Polygon([tuple(map(float, p)) for p in f['p']]).buffer(0)
    h = float(f.get('h', 0.4))
    c = col('rubber', f.get('col', '#6c6a2e'))
    dens = float(f.get('leaves', 70))
    lw, ll = f.get('leaf', (0.028, 0.055))
    blades = bool(f.get('blades'))                              # upright grass blades instead of leaves
    cell = 0.35
    lumps = {}

    def lump(i, j):
        if (i, j) not in lumps:
            lumps[i, j] = rng.uniform(0.55, 1.25)
        return lumps[i, j]

    def top(x, n):
        a, b = x / 0.6, n / 0.6
        i, j = math.floor(a), math.floor(b)
        u, v = a - i, b - j
        y = (lump(i, j) * (1 - u) + lump(i + 1, j) * u) * (1 - v) + (lump(i, j + 1) * (1 - u) + lump(i + 1, j + 1) * u) * v
        edge = min(1.0, bed.exterior.distance(Point(x, n)) / 0.45)
        return ground(x, n) + 0.04 + h * y * edge ** 0.5
    x0, n0, x1, n1 = bed.bounds
    for i in range(math.floor(x0 / cell), math.ceil(x1 / cell)):
        for j in range(math.floor(n0 / cell), math.ceil(n1 / cell)):
            for t in tris(bed.intersection(sbox(i * cell, j * cell, (i + 1) * cell, (j + 1) * cell))):
                M.face([(x, n, top(x, n) - 0.05) for x, n in t], 'rubber', shade(c, 0.6))
                (ax, an), (bx, bn), (cx, cn) = t
                area = abs((bx - ax) * (cn - an) - (cx - ax) * (bn - an)) / 2
                M.fine += 1
                for _ in range(int(area * dens + rng.random())):
                    r1, r2 = math.sqrt(rng.random()), rng.random()
                    x = ax * (1 - r1) + bx * r1 * (1 - r2) + cx * r1 * r2
                    n = an * (1 - r1) + bn * r1 * (1 - r2) + cn * r1 * r2
                    if blades:
                        a, z = rng.uniform(0, 6.283), ground(x, n)
                        ux, un = math.cos(a) * lw, math.sin(a) * lw
                        hx, hn = rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12)
                        tri = [(x - ux, n - un, z), (x + ux, n + un, z), (x + hx, n + hn, top(x, n) + rng.uniform(0, 0.1))]
                        cc = shade(c, rng.uniform(0.75, 1.35))
                        M.face(tri, 'rubber', cc, nrm=[(0, 0, 1)] * 3)
                        M.face(tri[::-1], 'rubber', cc, nrm=[(0, 0, 1)] * 3)
                    else:
                        leaf(M, (x, n, top(x, n) + rng.uniform(-0.04, 0.07)), (0, 0, 1), lw, ll, c, rng)
                M.fine -= 1
    return M, []


# ------------------------------------------------------------------ fence run
def fence(f, warn, ctx):
    """-> (Mesh, colliders)"""
    M = K.Mesh()
    mesh_wire[:] = [float(f.get('wire', 0.0045)), float(f.get('cell', 0.12))]
    cols = []
    rng = random.Random(f'{f["p"][0]}')
    t = f['type']
    h = float(f.get('h', 0.75 if f['type'] == 'guardrail' else 1.5))
    if t == 'hedge':
        if f.get('style') == 'clipped':
            return clipped_hedge(f, rng)
        if f.get('style') == 'mound':
            return ground_cover(f, rng)
        return M, cols                                         # planted by the vegetation patch
    pts = [tuple(map(float, p)) for p in f['p']]
    total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    infill = [dict(i) for i in f.get('infill') or []]
    if street_side(pts) < 0:
        pts = pts[::-1]
        for i in infill:
            i['d0'], i['d1'] = total - i['d1'], total - i['d0']
    P = Path(pts)
    colr = f.get('col', DEF_COL[t])
    base = f.get('base') or {}
    bh = float(base.get('h', 0) or 0)
    posts = f.get('posts') or ({} if t in MASONRY else {'every': 2.5, 'w': 0.3 if bh else 0.08, 'mat': 'concrete' if bh else 'metal'})
    top = f.get('top', 'flat')
    # parts of the path taken by gates or by the carriageway
    gaps = []
    for a, b in ctx['gates']:
        line = LineString(pts)
        if line.distance(Point(a)) < 0.45 and line.distance(Point(b)) < 0.45:
            sa, sb = sorted((line.project(Point(a)), line.project(Point(b))))
            gaps.append((sa, sb))
    bad = [P.L * i / 200 for i in range(201) if blocked(*P.xy(P.L * i / 200))]
    if bad:
        warn(f'fence at {pts[0]}: {len(bad) / 2:.0f}% of it lies on a road / the car route, that part is left out')
        gaps += [(s - P.L / 400, s + P.L / 400) for s in bad]
    keep = [(0.0, P.L)]
    for a, b in gaps:
        keep = [q for p, r in keep for q in ((p, min(r, a)), (max(p, b), r)) if q[1] - q[0] > 0.03]
    mason = t in MASONRY
    stone = t in ('stone_white', 'stone_grey')
    thick = float(f.get('w', 0.3 if stone else 0.25))
    half = thick / 2
    mat = {'brick': 'brick_red', 'plaster': 'plaster'}.get(t, 'plaster')
    mc = col('plaster' if stone else mat, colr) if t != 'brick' else K.BRICK
    sc = whiten(col('stone_white', colr)) if stone else col('concrete', colr)
    capc = f.get('cap')

    for k0, k1 in keep:
        # posts along the run
        pw = float(posts.get('w', 0.3))
        ps = []
        if posts.get('every'):
            n = max(1, int(math.ceil((k1 - k0) / float(posts['every']) - 0.15)))
            ps = [k0 + (k1 - k0) * i / n for i in range(n + 1)]
        if mason:
            holes = []
            for i in infill:
                a, b = max(k0, i['d0']), min(k1, i['d1'])
                if b - a > 0.15:
                    holes.append((a, b, float(i.get('z', h * 0.55)), i))
            top_f = top_fn(top, k0, k1, h, 0.15)
            outline = [(k0, -0.3), (k1, -0.3)] + along(k0, k1, top_f)[::-1]
            region = Polygon(outline)
            for a, b, z, _ in holes:
                region = region.difference(rect(a, z, b, h + 2))
            region = max(polys(region), key=lambda g: g.area) if polys(region) else region
            face_mat = 'plaster' if stone else mat
            backing = shade(whiten(mc), 0.72) if stone else mc
            for d, flip in ((half, False), (-half, True)):
                if stone:
                    stones(M, P, region, d, sc, rng, flip, cell=0.3 if not flip else 0.7, bumps=1.3 if not flip else 0)
                else:
                    face_slab(M, P, region, d, face_mat, backing, flip)
            # ends of the wall and sides of the openings
            for s, z1, sg in [(k0, top_f(k0), -1), (k1, top_f(k1), 1)]:
                q = (P(s, -0.3, -half), P(s, -0.3, half), P(s, z1, half), P(s, z1, -half))
                if stone:
                    A, B_ = P.xy(s, -half), P.xy(s, half)
                    F = Flat(A, B_, P.g(s)) if sg < 0 else Flat(B_, A, P.g(s))
                    stones(M, F, rect(0.0, -0.3, F.L, z1), 0.0, sc, rng, bumps=2.0)
                else:
                    M.face(q if sg < 0 else q[::-1], face_mat, mc)
            for a, b, z, i in holes:
                for s, sg in ((a, 1), (b, -1)):
                    q = (P(s, z, -half), P(s, z, half), P(s, h, half), P(s, h, -half))
                    if not stone:
                        M.face(q if sg < 0 else q[::-1], face_mat, shade(mc, 0.85))
                    else:                                          # reveal of the opening, with a ragged edge
                        uv = [(half, z), (-half, z), (-half, h), (half, h)]
                        M.face(q if sg < 0 else q[::-1], 'stone_white', shade(sc, 0.88), None)
                        zz = z + 0.05
                        while zz < h - 0.05:
                            proud(M, P, s - sg * 0.025, zz, half - 0.015, sc, rng, size=(0.045, 0.04), depth=0.04)
                            zz += rng.uniform(0.12, 0.2)
            if stone:
                last = k0
                slabc = col('concrete', capc or '#c0beb9')
                for a, b, z, _ in holes:
                    cap_slab(M, P, last, a, h, half, slabc)
                    cap_slab(M, P, a, b, z, half, slabc)
                    last = b
                cap_slab(M, P, last, k1, h, half, slabc)
            else:
                cc = col('concrete', capc or '#8b877e')
                last = k0
                for a, b, z, _ in holes + [(k1, k1, h, None)]:
                    if a - last > 0.05:
                        band(M, P, last, a, h, h + 0.06, -half - 0.04, half + 0.04, 'concrete', cc)
                    if b > a:
                        band(M, P, a, b, z, z + 0.05, -half - 0.04, half + 0.04, 'concrete', cc)
                    last = b
            for a, b, z, i in holes:
                zt = float(i.get('h', h - 0.12))
                tf = top_fn(i.get('top', 'arch'), a, b, zt, 0.17)
                panel(M, P, a + 0.05, b - 0.05, z + 0.08, tf, i.get('type', 'wrought'), i.get('col', '#2a2c30'), rng=rng, wood=i.get('mat') == 'wood')
        elif t == 'concrete_panel':
            if not ps:
                ps = [k0, k1]
            pc = col('concrete_panel', colr)
            var = int(f.get('var', 0))
            for a, b in zip(ps, ps[1:]):
                n = 4
                for i in range(n):
                    z0, z1 = h * i / n, h * (i + 1) / n - 0.012
                    if i == n - 1 and var == 1:
                        band(M, P, a + 0.06, b - 0.06, z0, z0 + 0.05, -0.03, 0.03, 'concrete_panel', pc)
                        band(M, P, a + 0.06, b - 0.06, z1 - 0.06, z1, -0.035, 0.035, 'concrete_panel', pc)
                        for k in range(1, 9):
                            x = a + (b - a) * k / 9
                            band(M, P, x - 0.045, x + 0.045, z0 + 0.05, z1 - 0.06, -0.022, 0.022, 'concrete_panel', pc)
                    else:
                        band(M, P, a + 0.06, b - 0.06, z0 - (0.25 if i == 0 else 0), z1, -0.03, 0.03, 'concrete_panel', pc)
            posts = {'w': 0.14, 'mat': posts.get('mat', 'concrete'), 'col': posts.get('col'), 'cap': posts.get('cap')}
            pw = 0.14
        elif t == 'concrete_openwork':
            if not ps:
                ps = [k0, k1]
            var_top = f.get('top', 'arch')
            for a, b in zip(ps, ps[1:]):
                if f.get('pattern') == 'lattice':
                    lattice_panel(M, P, a + 0.07, b - 0.07, 0.05, top_fn('arch', a + 0.07, b - 0.07, h - 0.12, 0.12), colr, 0.0)
                    continue
                if f.get('crown') == 'fan':
                    fan_panel(M, P, a + 0.07, b - 0.07, 0.05, h, colr, 0.0)
                    continue
                tf = top_fn(var_top, a + 0.08, b - 0.08, h - (0.14 if var_top == 'arch' else 0), 0.14)
                openwork(M, P, a + 0.07, b - 0.07, 0.05, tf, colr, 0.0, float(f.get('hole', 0.09)))
            posts = {'w': float(posts.get('w', 0.16)), 'mat': posts.get('mat', 'concrete'), 'col': posts.get('col', colr), 'cap': posts.get('cap')}
            pw = posts['w']
        elif t == 'guardrail':
            guardrail(M, P, k0, k1, h, col('metal', colr), float((f.get('posts') or {}).get('every', 2.0)), f.get('ends', True))
            ps = []
        elif t == 'rail':
            mm = col('metal', colr)
            for z in (h, h * 0.55):
                rod(M, P, along(k0, k1, lambda s: z), 0, 0.022, mm, 6)
            for s in ps or [k0, k1]:
                rod(M, P, [(s, -0.1), (s, h)], 0, 0.028, mm, 6)
            ps = []
        else:
            if bh > 0:
                bm = base.get('mat', 'concrete')
                if bm in ('stone_white', 'stone_grey'):
                    bc = whiten(col('stone_white', base.get('col', DEF_COL[bm])))
                    g = rect(k0, -0.25, k1, bh)
                    for d, flip in ((0.11, False), (-0.11, True)):
                        stones(M, P, g, d, bc, rng, flip, cell=0.35, bumps=1.0 if not flip else 0)
                    cap_slab(M, P, k0, k1, bh, 0.11, col('concrete', capc or '#b6b3ac'))
                elif bm == 'split_block':                        # courses of split-face blocks, joints staggered
                    bc = col('concrete', base.get('col', '#b8ab98'))
                    band(M, P, k0, k1, -0.3, bh - 0.012, -0.095, 0.095, 'concrete', shade(bc, 0.55))
                    nk = max(1, int(round(bh / 0.17)))
                    for k in range(nk):
                        z0, z1 = bh * k / nk - (0.2 if k == 0 else 0), bh * (k + 1) / nk - 0.014
                        s = k0 - (0.19 if k % 2 else 0)
                        while s < k1 - 0.05:
                            a, b = max(k0, s), min(k1, s + 0.38 - 0.012)
                            if b - a > 0.04:
                                out = rng.uniform(0.108, 0.125)
                                band(M, P, a, b, z0, z1, -out, out, 'concrete', shade(bc, rng.uniform(0.84, 1.14)))
                            s += 0.38
                    band(M, P, k0, k1, bh - 0.012, bh + 0.045, -0.14, 0.14, 'concrete', col('concrete', capc or '#cfc6b4'))
                else:
                    bm = {'brick': 'brick_red'}.get(bm, bm)
                    bm = bm if bm in K.MATLIB else 'concrete'
                    band(M, P, k0, k1, -0.3, bh, -0.11, 0.11, bm, K.BRICK if bm == 'brick_red' else col(bm, base.get('col', '#a8a49a')))
                    band(M, P, k0, k1, bh, bh + 0.045, -0.14, 0.14, 'concrete', col('concrete', capc or '#8f8b82'))
            spans = list(zip(ps, ps[1:])) if ps else [(k0, k1)]
            for a, b in spans:
                m = pw / 2 + 0.015 if ps else 0.02
                tf = top_fn(top, a + m, b - m, h - (0.16 if top == 'arch' else 0), 0.16)
                panel(M, P, a + m, b - m, bh + 0.08 if bh else 0.08, tf, t, colr, rng=rng, wood=f.get('mat') == 'wood', board=f.get('board'))
        pm = posts.get('mat', 'stone_white' if stone else 'concrete')
        pc = col('concrete' if pm.startswith('stone') or pm == 'concrete' else 'metal' if pm == 'metal' else 'plaster',
                 posts.get('col') or DEF_COL.get(pm, colr if pm == 'metal' else '#b8b2a6'))
        ph = float(posts.get('h', h + (0.1 if mason else 0.06)))
        for s in ps:
            key = P.xy(s)
            if any(math.dist(key, q) < pw * 0.8 for q in ctx['posts']):
                continue
            ctx['posts'].append(key)
            pillar(M, P, s, pw, ph, pm, pc, posts.get('cap') or (None if pm == 'metal' else '#9a968d'), rng,
                   pc_hex=posts.get('col') or DEF_COL.get(pm, '#e8e3d6'))
        for q in f.get('boxes') or []:                       # letterbox / intercom housing on the fence
            bs, bw, out = k0 + float(q['s']), float(q.get('w', 0.34)), float(q.get('out', 0.17))
            z = float(q.get('z', 1.0))
            band(M, P, bs - bw / 2, bs + bw / 2, z, z + float(q.get('h', 0.26)), -out, out, 'metal', col('metal', q.get('col', '#3a3c40')))
        extras_on_top(M, P, f, k0, k1, h, half if mason else 0.04, top_fn(top, k0, k1, h, 0.15 if mason else 0.16))
        for a, b in P.cuts(k0, k1):
            A, B_ = P.xy(a), P.xy(b)
            ga, gb = P.g(a), P.g(b)
            cols.append({'t': 'seg', 'a': [round(A[0], 2), round(A[1], 2)], 'b': [round(B_[0], 2), round(B_[1], 2)],
                         'r': round(half + 0.03 if mason else 0.1, 2), 'h0': round(min(ga, gb) - 0.4, 2), 'h1': round(max(ga, gb) + h, 2)})
    return M, cols


def extras_on_top(M, P, f, k0, k1, h, half, tf):
    """its own coping following the top line, and a corrugated lean-to roof carried over the fence"""
    ss = [s for s, _ in along(k0, k1, tf, max(2, int((k1 - k0) / 0.5)))]
    cp = f.get('coping')
    if cp:
        cp = cp if isinstance(cp, dict) else {}
        mat = cp.get('mat', 'concrete')
        c = col(mat, cp.get('col', '#a8a49c'))
        ch, over, gable = float(cp.get('h', 0.08)), float(cp.get('over', 0.06)), cp.get('model') == 'gable'
        rise = float(cp.get('rise', 0.14 if gable else 0.0))
        w = half + over
        for a, b in zip(ss, ss[1:]):
            za, zb = tf(a) + 0.01, tf(b) + 0.01
            for d in (w, -w):                                   # edges
                q = (P(a, za, d), P(b, zb, d), P(b, zb + ch, d), P(a, za + ch, d))
                M.face(q if d > 0 else q[::-1], mat, shade(c, 0.85))
            if gable:
                for d in (w, -w):
                    q = (P(a, za + ch, d), P(b, zb + ch, d), P(b, zb + ch + rise, 0), P(a, za + ch + rise, 0))
                    M.face(q if d > 0 else q[::-1], mat, c)
            else:
                M.face((P(a, za + ch, w), P(b, zb + ch, w), P(b, zb + ch, -w), P(a, za + ch, -w)), mat, c)
            M.face((P(a, za, -w), P(b, zb, -w), P(b, zb, w), P(a, za, w)), mat, shade(c, 0.6))
        for s, flip in ((ss[0], False), (ss[-1], True)):
            z = tf(s) + 0.01
            q = [P(s, z, -w), P(s, z, w), P(s, z + ch, w)] + ([P(s, z + ch + rise, 0)] if gable else []) + [P(s, z + ch, -w)]
            M.face(q[::-1] if flip else q, mat, c)
    rf = f.get('roof')
    if rf:
        mat = rf.get('mat', 'roof_corrugated')
        c = col(mat, rf.get('col', '#8a8a86'))
        d0, d1 = float(rf.get('d0', 0.3)), float(rf.get('d1', 1.2))       # reach to the street side, into the yard
        z0 = float(rf.get('z0', h + 0.22))
        z1 = float(rf.get('z1', z0 + 0.35))
        a0, a1 = max(k0, float(rf.get('s0', k0))), min(k1, float(rf.get('s1', k1)))
        if a1 - a0 < 0.3:
            return
        n = max(1, int(math.ceil((a1 - a0) / 1.5)))
        wood = col('wood_clean', rf.get('wood', '#5a4432'))
        for i in range(n):
            a, b = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n
            q = (P(a, z0, d0), P(b, z0, d0), P(b, z1, -d1), P(a, z1, -d1))
            M.face(q, mat, c)
            M.face([(p[0], p[1], p[2] - 0.03) for p in q][::-1], mat, shade(c, 0.6))
        for i in range(n + 1):
            s = a0 + (a1 - a0) * i / n
            M.tube([P(s, z0 - 0.06, d0 - 0.05), P(s, z1 - 0.06, -d1 + 0.05)], 0.035, 'wood_clean', wood)
            M.tube([P(s, -0.1, -d1 + 0.12), P(s, z1 - 0.1, -d1 + 0.12)], 0.05, 'wood_clean', wood, seg=4)


def guardrail(M, P, k0, k1, h, c, every, ends):
    """road barrier: W-profile galvanised beam on short posts, both ends bent down to the ground"""
    ramp = min(1.6, (k1 - k0) / 4) if ends else 0.0
    top = lambda s: h - (h - 0.3) * max(0.0, 1 - min(s - k0, k1 - s) / ramp) if ramp else h
    cuts = sorted({k0, k1, k0 + ramp, k1 - ramp} | {a for a, _ in P.cuts(k0, k1)})
    prof = ((0.035, 0.0), (0.095, -0.05), (0.045, -0.155), (0.095, -0.26), (0.035, -0.31))      # (towards the road, below the top)
    for a, b in zip(cuts, cuts[1:]):
        if b - a < 0.02:
            continue
        for (d0, z0), (d1, z1) in zip(prof, prof[1:]):
            q = [P(a, top(a) + z0, d0), P(b, top(b) + z0, d0), P(b, top(b) + z1, d1), P(a, top(a) + z1, d1)]
            M.face(q, 'metal', c)
            M.face(q[::-1], 'metal', shade(c, 0.75))
    n = max(1, int(math.ceil((k1 - k0 - 2 * ramp) / every)))
    for i in range(n + 1):
        s = k0 + ramp + (k1 - k0 - 2 * ramp) * i / n
        band(M, P, s - 0.035, s + 0.035, -0.25, top(s) - 0.02, -0.05, 0.035, 'metal', shade(c, 0.85))


def gate(q, warn, ctx):
    M = K.Mesh()
    a, b = tuple(map(float, q['a'])), tuple(map(float, q['b']))
    rng = random.Random(f'{a}{b}')
    if street_side([a, b]) < 0:
        a, b = b, a
    if blocked((a[0] + b[0]) / 2, (a[1] + b[1]) / 2):
        warn(f'gate {a}-{b} stands on a road / the car route, left out')
        return M, []
    w = math.dist(a, b)
    ux, un = (b[0] - a[0]) / w, (b[1] - a[1]) / w
    po = q.get('posts') or {}
    pw = float(po.get('w', 0.4 if po else 0.12))
    arch = q.get('portal')
    arch = arch if isinstance(arch, dict) else {} if arch else None
    ext = max(pw, float(arch.get('w', 0.38)) if arch is not None else 0) + 0.05
    P = Path([(a[0] - ux * ext, a[1] - un * ext), (b[0] + ux * ext, b[1] + un * ext)])
    s0, s1 = ext, ext + w
    t = q.get('type', 'bars')
    h = float(q.get('h', 1.6))
    top = q.get('top', 'flat')
    leaves = int(q.get('leaves', 2 if w > 2.0 else 1))
    colr = q.get('col', DEF_COL.get(t, '#2b292a'))
    rise = min(0.22, 0.09 * w)
    tf = top_fn(top, s0, s1, h, rise)
    lw = w / leaves
    for i in range(leaves):
        panel(M, P, s0 + lw * i + 0.02, s0 + lw * (i + 1) - 0.02, 0.09, tf, t, colr, gate=True, rng=rng, wood=q.get('mat') == 'wood', board=q.get('board'))
    mc = col('metal', '#1d1d1f')
    for s in (s0 + 0.02, s1 - 0.02):                              # hinges
        for z in (0.28, h - 0.3):
            band(M, P, s - 0.035, s + 0.035, z, z + 0.09, -0.04, 0.04, 'metal', mc)
    hs = s0 + lw - 0.09 if leaves == 2 else s0 + w - 0.12
    band(M, P, hs - 0.02, hs + 0.02, h * 0.55, h * 0.55 + 0.14, 0.02, 0.055, 'metal', col('metal', '#8d8f92'))
    pm = po.get('mat', 'metal')
    ph = float(po.get('h', h + 0.08))
    pc = col('concrete' if pm.startswith('stone') or pm == 'concrete' else 'metal' if pm == 'metal' else 'plaster',
             po.get('col') or DEF_COL.get(pm, colr))
    arch_cols = []
    if arch is not None:
        wp = portal(M, P, s0, s1, arch, h)
        for a_, b_ in ((s0 - wp, s0), (s1, s1 + wp)):
            A, E = P.xy(a_), P.xy(b_)
            arch_cols.append({'t': 'seg', 'a': [round(A[0], 2), round(A[1], 2)], 'b': [round(E[0], 2), round(E[1], 2)],
                              'r': round(float(arch.get('d', 0.4)) / 2, 2), 'h0': round(P.g(a_) - 0.3, 2), 'h1': round(P.g(a_) + h + 0.6, 2)})
    for s in (s0 - pw / 2, s1 + pw / 2) if arch is None else ():
        key = P.xy(s)
        if any(math.dist(key, k) < pw * 0.8 for k in ctx['posts']):
            continue
        ctx['posts'].append(key)
        pillar(M, P, s, pw, ph, pm, pc, po.get('cap') or (None if pm == 'metal' else '#9a968d'), rng)
    g = (P.g(s0), P.g(s1))
    cols = [{'t': 'seg', 'a': [round(a[0], 2), round(a[1], 2)], 'b': [round(b[0], 2), round(b[1], 2)], 'r': 0.08,
             'h0': round(min(g) - 0.3, 2), 'h1': round(max(g) + h, 2)}]
    return M, cols + arch_cols

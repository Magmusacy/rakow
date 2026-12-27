"""free-standing things from the top-level "structures" list: gazebo, well, ground-mounted PV"""
import math
import facades_kit as K
from facades_kit import col, shade, ground

TYPES = ('gazebo', 'well', 'pv_ground', 'bench')


def ring(x, n, r, k, a0):
    return [(x + r * math.cos(a0 + 2 * math.pi * i / k), n + r * math.sin(a0 + 2 * math.pi * i / k)) for i in range(k)]


def cyl_col(x, n, r, h0, h1):
    return {'t': 'cyl', 'c': [round(x, 2), round(n, 2)], 'r': round(r, 2), 'h0': round(h0, 2), 'h1': round(h1, 2)}


def prism(M, pts, z0, z1, mat, c, top=True):
    for p, q in zip(pts, pts[1:] + pts[:1]):
        M.face(((*p, z0), (*q, z0), (*q, z1), (*p, z1)), mat, c)
    if top:
        M.face([(*p, z1) for p in pts], mat, c)


def roof_cone(M, x, n, pts, ze, za, mat, c):
    under = col('paint', '#8a6a4a')
    for p, q in zip(pts, pts[1:] + pts[:1]):
        M.face(((*p, ze), (*q, ze), (x, n, za)), mat, c)
        M.face(((*p, ze - 0.05), (x, n, za - 0.07), (*q, ze - 0.05)), 'paint', under)
        M.face(((*p, ze - 0.07), (*q, ze - 0.07), (*q, ze), (*p, ze)), 'metal', shade(c, 0.8))
        M.tube([(*p, ze + 0.015), (x, n, za + 0.015)], 0.04, 'metal', shade(c, 0.75), seg=4)
    M.tube([(x, n, za - 0.05), (x, n, za + 0.3)], 0.035, 'metal', col('metal', '#2a2a2c'), seg=5, caps=True)


def well(M, s, x, n, g):
    r, h = float(s.get('r', 0.65)), float(s.get('h', 0.85))
    mat = s.get('mat', 'stone_white')
    c = col(mat, s.get('col', '#c9c3b4'))
    out, inner = ring(x, n, r, 12, 0), ring(x, n, r - 0.18, 12, 0)
    prism(M, out, g - 0.2, g + h, mat, c, top=False)
    for i in range(12):
        j = (i + 1) % 12
        M.face(((*out[i], g + h), (*out[j], g + h), (*inner[j], g + h), (*inner[i], g + h)), mat, shade(c, 1.08))
        M.face(((*inner[j], g + 0.1), (*inner[i], g + 0.1), (*inner[i], g + h), (*inner[j], g + h)), mat, shade(c, 0.5))
    M.face([(*p, g + 0.12) for p in inner], 'paint', col('paint', '#141a1e'))
    if s.get('cover'):                                          # dark lid resting on the rim
        lid = ring(x, n, r - 0.05, 12, 0)
        prism(M, lid, g + h, g + h + 0.06, 'metal', col('metal', s.get('cover_col', '#3a332c')))
    if s.get('roof', True):
        wc = col('wood_clean', s.get('wood', '#6b4628'))
        for side in (-1, 1):
            M.abox(x + side * (r - 0.08), n, g + h - 0.05, g + h + 1.15, 0.1, 0.1, 'wood_clean', wc)
        M.tube([(x - r + 0.08, n, g + h + 0.6), (x + r - 0.08, n, g + h + 0.6)], 0.07, 'wood_clean', shade(wc, 0.8), seg=8, caps=True)
        rc = col('roof_metal', s.get('roof_col', '#5a3428'))
        a, b = x - r - 0.15, x + r + 0.15
        for side in (-1, 1):
            q = ((a, n + side * 0.55, g + h + 1.05), (b, n + side * 0.55, g + h + 1.05), (b, n, g + h + 1.45), (a, n, g + h + 1.45))
            M.dface(q if side < 0 else q[::-1], 'roof_metal', rc)
    return [cyl_col(x, n, r + 0.02, g - 0.3, g + h)]


def gazebo(M, s, warn):
    x, n = float(s['x']), float(s['n'])
    r, k = float(s.get('r', 1.8)), int(s.get('sides', 6))
    a0 = math.radians(float(s.get('rot', 0)))
    g = ground(x, n)
    floor = g + float(s.get('floor_h', 0.15))
    eave = floor + float(s.get('h', 2.3))
    apex = eave + float(s.get('roof_h', 1.1))
    wc = col('wood_clean', s.get('col', '#7a4c2a'))
    pts = ring(x, n, r, k, a0)
    if floor - g > 0.04:
        prism(M, pts, g - 0.3, floor, 'concrete', col('concrete', s.get('floor', '#a8a39a')))
    cols = []
    for p in pts:
        pw = float(s.get('post', 0.13))
        M.abox(p[0], p[1], floor, eave, pw, pw, 'wood_clean', wc, ang=math.atan2(p[1] - n, p[0] - x))
        cols.append(cyl_col(p[0], p[1], 0.11, g - 0.3, eave))
    opening = int(s.get('open', 0)) % k
    for i, (p, q) in enumerate(zip(pts, pts[1:] + pts[:1])):
        M.tube([(*p, eave - 0.1), (*q, eave - 0.1)], 0.065, 'wood_clean', wc, seg=4)
        for a, b in ((p, q), (q, p)):                               # knee braces
            L = math.dist(a, b)
            M.tube([(*a, eave - 0.55), (a[0] + (b[0] - a[0]) * 0.45 / L, a[1] + (b[1] - a[1]) * 0.45 / L, eave - 0.12)], 0.035, 'wood_clean', wc, seg=4)
        if i == opening or not s.get('rail', True):
            continue
        for z in (floor + 0.22, floor + 0.95):
            M.tube([(*p, z), (*q, z)], 0.045, 'wood_clean', wc, seg=4)
        m = max(2, int(math.dist(p, q) / 0.16))
        for j in range(1, m):
            t = j / m
            e = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
            M.tube([(*e, floor + 0.22), (*e, floor + 0.95)], 0.022, 'wood_clean', shade(wc, 0.9), seg=3)
        mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        cols.append({'t': 'seg', 'a': [round(p[0], 2), round(p[1], 2)], 'b': [round(q[0], 2), round(q[1], 2)], 'r': 0.07,
                     'h0': round(g - 0.3, 2), 'h1': round(floor + 0.95, 2)})
    mat = s.get('roof_mat', 'roof_tile')
    roof_cone(M, x, n, ring(x, n, r + float(s.get('over', 0.35)), k, a0), eave, apex, mat, col(mat, s.get('roof_col', '#6a3226')))
    if s.get('well'):
        w = s['well'] if isinstance(s['well'], dict) else {}
        cols += well(M, dict(w, roof=w.get('roof', False)), x, n, floor)
    return cols


def bench(M, s, x, n, g):
    """park bench with a backrest; "face" = compass bearing the sitter looks, "col" default white"""
    a = math.radians(90 - float(s.get('face', 180)))
    fx, fn, w = math.cos(a), math.sin(a), float(s.get('w', 1.8)) / 2
    c = K.col('paint', s.get('col', '#f2f1ec'))

    def box(u0, u1, d0, d1, z0, z1):                           # u along the bench, d towards the front
        q = [(x - fn * u + fx * d, n + fx * u + fn * d) for u, d in ((u0, d0), (u1, d0), (u1, d1), (u0, d1))]
        area = sum(q[i - 1][0] * q[i][1] - q[i][0] * q[i - 1][1] for i in range(4))
        prism(M, q if area > 0 else q[::-1], g + z0, g + z1, 'paint', c)
    for u in (-w + 0.12, w - 0.12):
        box(u - 0.04, u + 0.04, 0.1, 0.18, -0.05, 0.43)
        box(u - 0.04, u + 0.04, -0.24, -0.16, -0.05, 0.86)
    for d in (-0.14, 0.01, 0.16):
        box(-w, w, d - 0.06, d + 0.06, 0.43, 0.47)
    for z in (0.58, 0.75):
        box(-w, w, -0.27, -0.235, z, z + 0.11)
    q = [(x - fn * u - fx * 0.02, n + fx * u - fn * 0.02) for u in (-w, w)]
    return [{'t': 'seg', 'a': [round(v, 2) for v in q[0]], 'b': [round(v, 2) for v in q[1]], 'r': 0.25, 'h0': round(g - 0.3, 2), 'h1': round(g + 0.9, 2)}]


def pv_ground(M, s, warn):
    """poly = plan rectangle; edge poly[0]-poly[1] is the low (front, usually south) side"""
    p = [(float(a), float(b)) for a, b in s['poly']]
    low = float(s.get('h', 0.6))
    depth = (math.dist(p[0], p[3]) + math.dist(p[1], p[2])) / 2
    tilt = math.radians(float(s.get('tilt', 30)))
    rows = int(s.get('rows', max(1, round(depth / 3.2))))
    cols = []
    for k in range(rows):
        t0, t1 = k / rows, (k + min(0.82, 1.9 * math.cos(tilt) / (depth / rows))) / rows
        a, b = [(p[0][i] + (p[3][i] - p[0][i]) * t0, p[1][i] + (p[2][i] - p[1][i]) * t0) for i in (0, 1)]
        c, d = [(p[0][i] + (p[3][i] - p[0][i]) * t1, p[1][i] + (p[2][i] - p[1][i]) * t1) for i in (0, 1)]
        front, back = ((a[0], b[0]), (a[1], b[1])), ((c[0], d[0]), (c[1], d[1]))
        run = math.dist(front[0], back[0])
        rise = run * math.tan(tilt)
        width = math.dist(front[0], front[1])
        m = max(1, round(width / 1.05))

        def at(u, v, lift=0.0):
            f = [front[0][i] + (front[1][i] - front[0][i]) * u for i in (0, 1)]
            e = [back[0][i] + (back[1][i] - back[0][i]) * u for i in (0, 1)]
            x, n = f[0] + (e[0] - f[0]) * v, f[1] + (e[1] - f[1]) * v
            gu = ground(*front[0]) + (ground(*front[1]) - ground(*front[0])) * u
            return (x, n, gu + low + rise * v + lift)
        frame = col('metal', '#9aa0a6')
        for i in range(m):
            u0, u1 = (i + 0.012) / m, (i + 0.988) / m
            q = [at(u0, 0), at(u1, 0), at(u1, 1), at(u0, 1)]
            M.dface(q, 'metal', frame)
            q = [at(u0 + 0.025 / width, 0.02, 0.012), at(u1 - 0.025 / width, 0.02, 0.012), at(u1 - 0.025 / width, 0.98, 0.012), at(u0 + 0.025 / width, 0.98, 0.012)]
            M.face(q, 'metal', col('metal', '#1a2440'))
            for v in (0.333, 0.667):
                M.face([at(u0, v - 0.006, 0.016), at(u1, v - 0.006, 0.016), at(u1, v + 0.006, 0.016), at(u0, v + 0.006, 0.016)], 'metal', col('metal', '#6a7488'))
        n_legs = max(2, int(width / 2.6) + 1)
        for i in range(n_legs):
            u = 0.04 + 0.92 * i / (n_legs - 1)
            for v in (0.12, 0.85):
                x, n_, z = at(u, v, -0.02)
                M.tube([(x, n_, ground(x, n_) - 0.2), (x, n_, z)], 0.035, 'metal', frame, seg=4)
        for u in (0.04, 0.96):
            cols.append({'t': 'seg', 'a': [round(v, 2) for v in at(u, 0)[:2]], 'b': [round(v, 2) for v in at(u, 1)[:2]], 'r': 0.1,
                         'h0': round(ground(*front[0]) - 0.3, 2), 'h1': round(ground(*front[0]) + low + rise, 2)})
        for v in (0, 1):
            cols.append({'t': 'seg', 'a': [round(w, 2) for w in at(0, v)[:2]], 'b': [round(w, 2) for w in at(1, v)[:2]], 'r': 0.08,
                         'h0': round(ground(*front[0]) - 0.3, 2), 'h1': round(ground(*front[0]) + low + rise * v + 0.1, 2)})
    return cols


def build(s, warn):
    """-> (Mesh, colliders, anchor point)"""
    M = K.Mesh()
    t = s['type']
    if t == 'pv_ground':
        cols = pv_ground(M, s, warn)
        at = s['poly'][0]
    else:
        at = (float(s['x']), float(s['n']))
        cols = gazebo(M, s, warn) if t == 'gazebo' else (bench if t == 'bench' else well)(M, s, *at, ground(*at))
    return M, cols, at

"""Surveyed houses and fences: data/facades/<zone>.json -> game/assets/facades_area_<i>_<j>.glb (all zones merged by area),
data/build/colliders_facades.json and the list in game/world/village.json. Pure Python (numpy, shapely,
fontTools); no bpy, so no Blender run is needed.

    .venv/bin/python blender/facades.py            all zones
    .venv/bin/python blender/facades.py pagowiec   one zone

A description with an error is reported and skipped, the rest of the file is still built."""
import json, pickle, math, os, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import shapely.geometry
import facades_common as C
import facades_kit as K
import facades_house as H
import facades_fence as Fn
import facades_struct as St

CACHE = C.P('data/build/facades_cache')


class Bad(Exception):
    pass


def num(o, k, lo=-1000, hi=1000, req=True):
    v = o.get(k)
    if v is None and not req:
        return
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or not lo <= v <= hi:
        raise Bad(f'"{k}" must be a number in [{lo}, {hi}], got {v!r}')


def pts(o, k, n=2, exact=None):
    v = o.get(k)
    if not isinstance(v, list) or len(v) < n or (exact and len(v) != exact):
        raise Bad(f'"{k}" must be a list of {exact or "at least " + str(n)} [x, n] points')
    for p in v:
        if not (isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(q, (int, float)) and abs(q) <= 900 for q in p)):
            raise Bad(f'"{k}" has a bad point {p!r} (local metres, |x|,|n| <= 900)')


def check_building(b):
    if not isinstance(b, dict) or not b.get('id'):
        raise Bad('a building needs an "id"')
    pts(b, 'ring', 3)
    if C.area(b['ring']) <= 1:
        raise Bad(f'"ring" must be counter-clockwise seen from above (signed area {C.area(b["ring"]):.1f} m2)')
    num(b, 'ground', -50, 400)
    g = b['ground']
    roofs = b.get('roofs')
    if not isinstance(roofs, list) or not roofs:
        raise Bad('"roofs" must be a non-empty list')
    for i, r in enumerate(roofs):
        try:
            pts(r, 'poly', 4, 4)
            if r.get('model') not in H.MODELS:
                raise Bad(f'"model" must be one of {", ".join(H.MODELS)}')
            num(r, 'eave', g + 1.0, g + 40)
            num(r, 'ridge', r['eave'] - 0.01, g + 60, req=r['model'] != 'flat')
            num(r, 'over', 0, 3, req=False)
            num(r, 'over_gable', 0, 3, req=False)
            p = r['poly']
            if min(math.dist(p[0], p[1]), math.dist(p[1], p[2])) < 0.4:
                raise Bad('"poly" is degenerate (four corners of the walls under this roof, in order)')
        except Bad as e:
            raise Bad(f'roofs[{i}]: {e}')
    n = len(b['ring'])
    for k, f in (b.get('faces') or {}).items():
        if not str(k).isdigit() or int(k) >= n:
            raise Bad(f'faces["{k}"]: face keys are wall numbers 0..{n - 1}')
        for i, o in enumerate(f.get('ops') or []):
            try:
                if o.get('t') not in H.OPENINGS:
                    raise Bad(f'"t" must be one of {", ".join(H.OPENINGS)}, got {o.get("t")!r}')
                num(o, 'u', -1, 200)
                num(o, 'z', g - 3, g + 40)
                num(o, 'w', 0.15, 30)
                num(o, 'h', 0.15, 12)
            except Bad as e:
                raise Bad(f'faces["{k}"].ops[{i}]: {e}')
        for key, req in (('balconies', ('u0', 'u1', 'z')), ('signs', ('u0', 'u1', 'z0', 'z1')), ('awnings', ('u0', 'u1', 'z')),
                         ('bands', ()), ('items', ('u', 'z')), ('canopies', ('u0', 'u1', 'z')), ('gables', ('u0', 'u1', 'eave', 'ridge')),
                         ('attics', ('u0', 'u1', 'z0', 'z1'))):
            for i, o in enumerate(f.get(key) or []):
                try:
                    for q in req:
                        num(o, q, -5, 400)
                    if 'u0' in req and o['u1'] <= o['u0']:
                        raise Bad('"u1" must be greater than "u0"')
                    if key == 'items' and not o.get('t'):
                        raise Bad('missing "t"')
                except Bad as e:
                    raise Bad(f'faces["{k}"].{key}[{i}]: {e}')
    for key, req in (('chimneys', ('x', 'n', 'top')), ('dormers', ('x', 'n')), ('skylights', ('x', 'n'))):
        for i, o in enumerate(b.get(key) or []):
            try:
                for q in req:
                    num(o, q, -900, 900)
            except Bad as e:
                raise Bad(f'{key}[{i}]: {e}')
    for i, o in enumerate(b.get('pv') or []):
        pts(o, 'poly', 4, 4)
    for i, o in enumerate(b.get('extras') or []):
        if o.get('t') not in ('porch', 'veranda', 'carport', 'terrace', 'stairs', 'solar_heater'):
            raise Bad(f'extras[{i}]: unknown type {o.get("t")!r}')
        pts(o, 'poly', 3)


_rings = []


def other_rings(ring):
    """footprints of every other surveyed building (what can hide a wall from the street)"""
    if not _rings:
        _rings.extend(shapely.geometry.Polygon(r).buffer(-0.2) for r in C.suppression()['rings'])
    me = shapely.geometry.Polygon(ring).buffer(0)
    return [g for g in _rings if g.distance(me) < 30 and g.intersection(me).area < 0.5 * max(g.area, 1)]


def sanity(b, warn):
    """warnings for descriptions that build fine but are almost certainly measuring mistakes"""
    ring = b['ring']
    faces = b.get('faces') or {}

    def frame(k):
        a, c = ring[k], ring[(k + 1) % len(ring)]
        L = math.dist(a, c) or 1
        u = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
        return a, u, (u[1], -u[0]), L                                  # start, along, outward, length

    def road_side(p):
        """(unit vector towards the nearest carriageway, distance)"""
        P = shapely.geometry.Point(p)
        line = min((r for r in Fn.roads() if r[2] not in ('footway', 'path', 'steps', 'cycleway', 'route')), key=lambda r: r[0].distance(P))[0]
        q = line.interpolate(line.project(P))
        d = math.dist(p, (q.x, q.y)) or 1
        return ((q.x - p[0]) / d, (q.y - p[1]) / d), d
    raised = [shapely.geometry.Polygon(e['poly']).buffer(1.0) for e in b.get('extras') or [] if e.get('t') in ('terrace', 'stairs', 'porch', 'veranda')]
    front = faces.get('0') or {}
    a0, u0_, n0, L0 = frame(0)
    if L0 > 3.0 and not front.get('ops') and not front.get('blank') and not b.get('blank'):
        mid = (a0[0] + u0_[0] * L0 / 2, a0[1] + u0_[1] * L0 / 2)
        to, dist = road_side(mid)
        sight = shapely.geometry.LineString([(mid[0] + n0[0] * 0.3, mid[1] + n0[1] * 0.3), (mid[0] + to[0] * dist, mid[1] + to[1] * dist)])
        if dist < 25 and n0[0] * to[0] + n0[1] * to[1] > 0.7 and not any(o.intersects(sight) for o in other_rings(ring)):
            warn(f'face 0 faces the street ({dist:.1f} m, {L0:.1f} m wide) but has no window or door: lost openings? (if the wall is really blank add "blank": true)')
    facing = {}
    for key, f in faces.items():
        k = int(key)
        a, u, nrm, L = frame(k)
        ops = f.get('ops') or []
        if f.get('src') == 'sv' and ops and L > 2.0:
            mid = (a[0] + u[0] * L / 2, a[1] + u[1] * L / 2)
            to, dist = road_side(mid)
            facing[k] = (nrm[0] * to[0] + nrm[1] * to[1], dist)
        bal = f.get('balconies') or []
        for i, q in enumerate(bal):
            if float(q.get('rail_h', 1.0)) < 0:
                warn(f'face {k} balcony {i}: rail_h {float(q["rail_h"]):.2f} is negative')
            doors = [o for o in ops if o['t'] in ('door', 'window') and o['h'] >= 1.8 and o['u'] > q['u0'] - 0.3 and o['u'] < q['u1'] + 0.3
                     and abs(o['z'] - q['z']) < 2.0]
            if doors:
                o = min(doors, key=lambda o: abs(o['z'] - q['z']))
                if abs(q['z'] - o['z']) > 0.3:
                    warn(f'face {k} balcony {i}: slab top z {q["z"]:.2f} is {q["z"] - o["z"]:+.2f} m from the door sill {o["z"]:.2f} (u {o["u"]:.2f})')
        for i, o in enumerate(ops):
            if o['t'] not in ('door', 'garage') or (o['t'] == 'door' and (o.get('steps') or 0) > 0):
                continue
            p = (a[0] + u[0] * o['u'] + nrm[0] * 0.5, a[1] + u[1] * o['u'] + nrm[1] * 0.5)
            rise = o['z'] - K.ground(*p)
            if rise <= 0.4:
                continue
            if any(q['u0'] - 0.3 < o['u'] < q['u1'] + 0.3 and abs(q['z'] - o['z']) < 0.6 for q in bal):
                continue
            if any(g.intersects(shapely.geometry.Point(p)) for g in raised):
                continue
            warn(f'face {k} op {i} ({o["t"]}): sill z {o["z"]:.2f} is {rise:.2f} m above the ground outside ({o["z"] - rise:.2f}) with no steps given')
    if any(d > 0.7 for d, _ in facing.values()):
        for k, (d, dist) in facing.items():
            if d < -0.7:
                best = max(facing, key=lambda j: facing[j][0])
                warn(f'face {k} is marked "sv" but looks away from the nearest road ({dist:.1f} m) while face {best} looks at it: are the faces swapped?')
    for i, r in enumerate(b.get('roofs') or []):
        if r.get('model') != 'shed':
            continue
        p = r['poly']
        hi = int(r.get('high', 2)) % 4
        a, c = p[hi], p[(hi + 1) % 4]
        L = math.dist(a, c) or 1
        mid = ((a[0] + c[0]) / 2, (a[1] + c[1]) / 2)
        nrm = ((c[1] - a[1]) / L, -(c[0] - a[0]) / L)
        if (mid[0] - sum(q[0] for q in p) / 4) * nrm[0] + (mid[1] - sum(q[1] for q in p) / 4) * nrm[1] < 0:
            nrm = (-nrm[0], -nrm[1])
        to, dist = road_side(mid)
        if nrm[0] * to[0] + nrm[1] * to[1] > 0.8 and dist < 12 and r.get('ridge', r['eave']) - r['eave'] > 0.25:
            warn(f'roofs[{i}]: shed roof, high side {hi} (H {r["ridge"]:.2f}, low {r["eave"]:.2f}) faces the street {dist:.1f} m away')


def check_fence(f):
    pts(f, 'p', 2)
    if f.get('type') not in Fn.TYPES:
        raise Bad(f'"type" must be one of {", ".join(Fn.TYPES)}')
    num(f, 'h', 0.2, 5, req=f.get('type') != 'guardrail')
    for i in f.get('infill') or []:
        num(i, 'd0', -0.5, 500)
        num(i, 'd1', -0.5, 500)
        if i['d1'] <= i['d0']:
            raise Bad('infill "d1" must be greater than "d0"')


def check_gate(g):
    for k in 'ab':
        if not (isinstance(g.get(k), list) and len(g[k]) == 2):
            raise Bad(f'"{k}" must be [x, n]')
    if not 0.4 <= math.dist(g['a'], g['b']) <= 12:
        raise Bad(f'gate width {math.dist(g["a"], g["b"]):.2f} m is implausible')
    if g.get('type', 'bars') not in Fn.GATE_TYPES:
        raise Bad(f'"type" must be one of {", ".join(Fn.GATE_TYPES)}')
    num(g, 'h', 0.4, 4)


def build_zone(zone, path):
    t0 = time.time()
    os.makedirs(CACHE, exist_ok=True)
    data, err = C.load_zone(path)
    if data is None:
        print(f'ERROR {zone}: {os.path.relpath(path, ROOT)} is not valid JSON ({err}); previous output kept')
        return False
    tiles, colliders, log = {}, [], []
    sizes = {}

    def place(M, x, n):
        key = (int((x + 900) // K.TILE), int((n + 900) // K.TILE))
        tiles.setdefault(key, K.Mesh()).merge(M)

    def run(label, fn):
        try:
            fn()
        except Bad as e:
            log.append(f'ERROR {zone}/{label}: {e}')
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)
            at = ' < '.join(f'{os.path.basename(f.filename)}:{f.lineno}' for f in reversed(tb[-3:]))
            src = next((f.line for f in reversed(tb) if os.path.basename(f.filename).startswith('facades')), '')
            log.append(f'ERROR {zone}/{label}: {type(e).__name__}: {e} ({at}: {src})')

    nb = 0
    for i, b in enumerate(data.get('buildings') or []):
        label = b.get('id', f'buildings[{i}]') if isinstance(b, dict) else f'buildings[{i}]'

        def one(b=b, label=label):
            nonlocal nb
            check_building(b)
            sanity(b, lambda m: log.append(f'warn  {zone}/{label}: {m}'))
            M, cols = H.build(b, lambda m: log.append(f'warn  {zone}/{label}: {m}'))
            road = [p for p in b['ring'] if Fn.blocked(*p)]
            if road:
                log.append(f'warn  {zone}/{label}: corner(s) {road} lie on a road / the car route; no collider for this house')
                cols = [c for c in cols if c['t'] != 'poly']
            place(M, *b['ring'][0])
            colliders.extend(cols)
            nb += 1
            sizes[b['id']] = (M.tris, K.weight(M))
        run(label, one)
    fw = [0, 0]
    ctx = {'gates': [], 'posts': []}
    for g in data.get('gates') or []:
        if isinstance(g, dict) and g.get('a') and g.get('b'):
            ctx['gates'].append((tuple(g['a']), tuple(g['b'])))
    # gates first: their pillars win where a fence post would coincide
    for kind, check, make in (('gates', check_gate, Fn.gate), ('fences', check_fence, Fn.fence)):
        for i, f in enumerate(data.get(kind) or []):
            def one(f=f, i=i):
                check(f)
                M, cols = make(f, lambda m: log.append(f'warn  {zone}/{kind}[{i}]: {m}'), ctx)
                p = f.get('p', [f.get('a')])[0]
                place(M, *p)
                colliders.extend(cols)
                fw[0] += M.tris
                fw[1] += K.weight(M)
            run(f'{kind}[{i}]', one)
    for i, s in enumerate(data.get('structures') or []):
        def one(s=s, i=i):
            if s.get('type') not in St.TYPES:
                raise Bad(f'"type" must be one of {", ".join(St.TYPES)}')
            if s['type'] == 'pv_ground':
                pts(s, 'poly', 4, 4)
            else:
                num(s, 'x', -900, 900)
                num(s, 'n', -900, 900)
            M, cols, at = St.build(s, lambda m: log.append(f'warn  {zone}/structures[{i}]: {m}'))
            place(M, *at)
            colliders.extend(cols)
        run(f'structures[{i}]', one)
    ground_patches(data.get('ground') or [], tiles, place, log, zone)
    run('kerb', lambda: kerbs(data, place, log, zone))
    tiles = {k: m for k, m in tiles.items() if m.tris}
    part = os.path.join(CACHE, zone + '.tiles.pkl')            # merge_and_register() turns all zones' tiles into the GLBs
    with open(part + '.tmp', 'wb') as f:
        pickle.dump({k: ({mat: d[:5] for mat, d in m.m.items()}, m.tris) for k, m in tiles.items()}, f, protocol=4)
    os.replace(part + '.tmp', part)
    size = sum(len(d[0]) * 24 + len(d[4]) * 2 for m in tiles.values() for d in m.m.values())     # rough, for the log
    json.dump(colliders, open(os.path.join(CACHE, zone + '.colliders.json'), 'w'), separators=(',', ':'))
    json.dump(data, open(os.path.join(CACHE, zone + '.spec.json'), 'w'), separators=(',', ':'))
    open(os.path.join(CACHE, zone + '.log'), 'w').write('\n'.join(log) + '\n')
    for line in log:
        print(line)
    json.dump({'houses': sizes, 'fences': fw}, open(os.path.join(CACHE, zone + '.weight.json'), 'w'))
    if sizes:
        t, w = [v[0] for v in sizes.values()], [v[1] for v in sizes.values()]
        print(f'{zone} weight: house avg {sum(t) / len(t):.0f} tris {sum(w) / len(w) / 1000:.0f} kB (max {max(t)} tris {max(w) / 1000:.0f} kB), '
              f'fences+gates {fw[0]} tris {fw[1] / 1000:.0f} kB')
    print(f'{zone}: {nb}/{len(data.get("buildings") or [])} buildings, {len(data.get("fences") or [])} fences, {len(data.get("gates") or [])} gates, '
          f'{sum(m.tris for m in tiles.values())} tris, {size / 1e6:.2f} MB, {time.time() - t0:.1f}s')
    return True


_road = None


def road_tris():
    """[(3 x (x, n, h))] of the carriageway meshes in game/world/roads.glb, bucketed in 4 m cells"""
    global _road
    if _road is None:
        import struct
        import numpy as np
        b = open(C.P('game/world/roads.glb'), 'rb').read()
        jl = struct.unpack('<I', b[12:16])[0]
        j = json.loads(b[20:20 + jl])
        data = b[28 + jl:]

        def arr(i, ncomp):
            a, v = j['accessors'][i], j['bufferViews'][j['accessors'][i]['bufferView']]
            dtype = {5126: '<f4', 5125: '<u4', 5123: '<u2', 5121: 'u1'}[a['componentType']]
            size = np.dtype(dtype).itemsize
            off = v.get('byteOffset', 0) + a.get('byteOffset', 0)
            stride = v.get('byteStride', size * ncomp) // size
            raw = np.frombuffer(data, dtype, stride * (a['count'] - 1) + ncomp, off)
            return np.stack([raw[k::stride][:a['count']] for k in range(ncomp)], 1)
        _road = {}
        for m in j['meshes']:
            for pr in m['primitives']:
                v = arr(pr['attributes']['POSITION'], 3)
                v = np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)
                for t in v[arr(pr['indices'], 1).reshape(-1, 3)].tolist():
                    xs, ns = [p[0] for p in t], [p[1] for p in t]
                    for cx in range(int(min(xs) // 4), int(max(xs) // 4) + 1):
                        for cn in range(int(min(ns) // 4), int(max(ns) // 4) + 1):
                            _road.setdefault((cx, cn), []).append(t)
    return _road


def road_h(x, n):
    best = None
    for a, b, c in road_tris().get((int(x // 4), int(n // 4)), ()):
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-9:
            continue
        u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (n - c[1])) / d
        v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (n - c[1])) / d
        if u >= -1e-4 and v >= -1e-4 and u + v <= 1.0001:
            h = u * a[2] + v * b[2] + (1 - u - v) * c[2]
            if best is None or h > best:
                best = h
    return best


def kerbs(data, place, log, zone):
    """concrete kerb lines: "kerb": [[x,n],...] or a list of such lines, at the top level or in a ground patch"""
    lines = []
    for src in [data] + [g for g in data.get('ground') or [] if isinstance(g, dict)]:
        k = src.get('kerb')
        if k:
            lines += [k] if isinstance(k[0][0], (int, float)) else k
    for i, line in enumerate(lines):
        try:
            pts({'kerb': line}, 'kerb', 2)
        except Bad as e:
            log.append(f'ERROR {zone}/kerb[{i}]: {e}')
            continue
        M = K.Mesh()
        c = K.col('concrete', '#d2d0c9')
        for a, b in zip(line, line[1:]):
            L = math.dist(a, b)
            steps = max(1, int(math.ceil(L)))
            for s in range(steps):
                p = [a[0] + (b[0] - a[0]) * s / steps, a[1] + (b[1] - a[1]) * s / steps]
                q = [a[0] + (b[0] - a[0]) * (s + 0.99) / steps, a[1] + (b[1] - a[1]) * (s + 0.99) / steps]
                nx, nn = -(b[1] - a[1]) / L * 0.075, (b[0] - a[0]) / L * 0.075
                base = []
                for x, n in (p, q):
                    rh = road_h(x, n)
                    base.append(max(K.ground(x, n), rh if rh is not None else -1e9) + 0.1)
                lo = [min(K.ground(*p), base[0]) - 0.1, min(K.ground(*q), base[1]) - 0.1]
                quad = [(p[0] - nx, p[1] - nn), (q[0] - nx, q[1] - nn), (q[0] + nx, q[1] + nn), (p[0] + nx, p[1] + nn)]
                hh = [base[0], base[1], base[1], base[0]]
                bb = [lo[0], lo[1], lo[1], lo[0]]
                top = [(x, n, h) for (x, n), h in zip(quad, hh)]
                M.face(top, 'concrete', c)
                for k in range(4):
                    m = (k + 1) % 4
                    M.face(((*quad[k], bb[k]), (*quad[m], bb[m]), (*quad[m], hh[m]), (*quad[k], hh[k])), 'concrete', K.shade(c, 0.88))
        if M.tris:
            place(M, *line[0])


def ground_patches(patches, tiles, place, log, zone):
    """paved yards and drives: a thin skin following the terrain or lying over a road mesh; grass needs geometry only
    where it covers a road (elsewhere the splat maps draw it)"""
    import shapely
    from shapely.geometry import Polygon, box as sbox
    from shapely.ops import unary_union
    streets = unary_union([line.buffer(w / 2 - 0.05) for line, w, kind in Fn.roads() if kind not in ('footway', 'path', 'steps', 'cycleway', 'route')])
    mats = {'sand': ('g_sand', '#ffffff'), 'dirt': ('g_dirt', '#ffffff'), 'grass': ('g_grass', '#688c3a'), 'paving_red': ('paving', '#a8877d'), 'paving': ('paving', '#aaa59c'), 'gravel': ('g_gravel', '#ffffff'),
            'concrete': ('concrete_ground', '#b0ada4'), 'paving_slabs': ('paving_slabs', '#aaa69d'),
            'asphalt': ('asphalt', (0.86, 0.86, 0.87)), 'asphalt_worn': ('asphalt_worn', (0.93, 0.92, 0.9)),
            'paving_blocks': ('paving_blocks', '#c4b29a'), 'cobble_pale': ('cobble_pale', '#ffffff')}
    for i, g in enumerate(patches):
        try:
            pts(g, 'poly', 3)
            m = g.get('mat', 'paving')
            if m not in mats:
                log.append(f'warn  {zone}/ground[{i}]: unknown mat "{m}"')
                continue
            mat, c = mats[m]
            cc = K.col(mat, c if isinstance(c, tuple) else g.get('col', c))
            poly = Polygon(g['poly']).buffer(0)
            soft = m in ('grass', 'sand', 'gravel', 'dirt')
            if soft and g.get('splat_only'):
                # Przy koleinach na Podolu miękkie pobocze wyznacza już maska terenu.
                continue
            if m != 'grass' and not g.get('over_road'):
                poly = poly.difference(streets)               # paving and soil stop at the edge of the carriageway
            if poly.is_empty:
                continue                                          # wholly on a street that is already there
            M = K.Mesh()
            # "raise": m lifts the patch with side faces down to the ground (a kerb line)
            up = min(0.3, max(0.0, float(g.get('raise', 0) or 0)))
            lift = 0.035 + 0.003 * (i % 4) + up
            cell = 0.5
            # "rot": degrees the pattern is turned from east; "border": {"w", "col"} or true = darker frame round a paved patch
            rot = math.radians(float(g['rot'])) if 'rot' in g else None
            ca, sa = (math.cos(rot), math.sin(rot)) if rot is not None else (1.0, 0.0)
            areas = [(poly, cc)]
            edge = g.get('border')
            if edge and not soft:
                edge = edge if isinstance(edge, dict) else {}
                inner = Polygon(g['poly']).buffer(0).buffer(-float(edge.get('w', 0.2)), join_style='mitre')
                bc = K.col(mat, edge['col']) if 'col' in edge else K.shade(cc, 0.68)
                areas = [(poly.intersection(inner), cc), (poly.difference(inner), bc)]
            for area, ac in areas:
                if area.is_empty:
                    continue
                x0, n0, x1, n1 = area.bounds
                for ix in range(math.floor(x0 / cell), math.ceil(x1 / cell)):        # small cells follow terrain and road
                    for iN in range(math.floor(n0 / cell), math.ceil(n1 / cell)):
                        for t in K.tris(area.intersection(sbox(ix * cell, iN * cell, (ix + 1) * cell, (iN + 1) * cell))):
                            rh = [road_h(x, n) for x, n in t]
                            if soft and any(h is None for h in rh):               # off the road the splat maps draw it, softly
                                continue
                            uv = None if rot is None else [(x * ca + n * sa, n * ca - x * sa) for x, n in t]
                            M.face([(x, n, max(K.ground(x, n) + lift, -1e9 if r is None else r + 0.022 + 0.003 * (i % 4) + up))
                                    for (x, n), r in zip(t, rh)], mat, ac, uv=uv)
            if up:
                def z(x, n):
                    r = road_h(x, n)
                    return max(K.ground(x, n) + lift, -1e9 if r is None else r + 0.022 + 0.003 * (i % 4) + up)
                for part in K.polys(poly):
                    part = shapely.geometry.polygon.orient(part, 1.0)
                    for ring in [part.exterior, *part.interiors]:
                        q = list(ring.segmentize(0.5).coords)
                        for a, b in zip(q, q[1:]):
                            za, zb = z(*a), z(*b)
                            M.face([(*a, za - up - 0.06), (*b, zb - up - 0.06), (*b, zb), (*a, za)], mat, K.shade(cc, 0.8))
            if M.tris:
                place(M, *g['poly'][0])
        except Bad as e:
            log.append(f'ERROR {zone}/ground[{i}]: {e}')


MACRO = 2                                                     # tiles per side of one merged GLB (400 m)


def merge_glbs(zones):
    """Surveys overlap, and a mesh per zone x tile x material was most of the draw calls in town: one mesh per tile and
    material for all zones together, a few GLBs by area (each well under 30 MB)"""
    tiles = {}
    for z in sorted(zones):
        part = os.path.join(CACHE, z + '.tiles.pkl')
        if not os.path.exists(part):
            continue
        with open(part, 'rb') as f:
            for key, (mats, ntris) in pickle.load(f).items():
                M = K.Mesh()
                M.m = {mat: d + [{}] for mat, d in mats.items()}
                M.tris = ntris
                tiles.setdefault(key, K.Mesh()).merge(M)
    groups = {}
    for (i, j), M in tiles.items():
        groups.setdefault((i // MACRO, j // MACRO), {})[(i, j)] = M
    names = []
    for (a, b), group in sorted(groups.items()):
        names.append(f'facades_area_{a}_{b}.glb')
        size = K.write_glb(C.P('game/assets', names[-1]), group)
        if size > 28e6:
            print(f'warn  {names[-1]} is {size / 1e6:.1f} MB (limit 30): lower facades.MACRO')
    return names


def merge_and_register():
    """one collider file for all zones; register the GLBs with the game"""
    cols = []
    live = C.zone_files()
    if os.path.isdir(CACHE):
        for f in sorted(os.listdir(CACHE)):
            if f.endswith('.colliders.json'):
                z = f[:-len('.colliders.json')]
                if z in live:
                    cols += json.load(open(os.path.join(CACHE, f)))
                else:                                           # zone file deleted: drop its outputs
                    for q in (os.path.join(CACHE, f), os.path.join(CACHE, z + '.spec.json'), os.path.join(CACHE, z + '.log'),
                              os.path.join(CACHE, z + '.tiles.pkl')):
                        if os.path.exists(q):
                            os.remove(q)
    json.dump(cols, open(C.P('data/build/colliders_facades.json'), 'w'), separators=(',', ':'))
    areas = merge_glbs(live)
    vj = C.P('game/world/village.json')
    names = [n for n in json.load(open(vj)) if not n.startswith('facades_')]
    names += sorted(f for f in os.listdir(C.P('game/assets')) if f.startswith('facades_') and f.endswith('.glb'))
    gone = [f for f in names if f.startswith('facades_') and f not in areas and f != 'facades_public_sites.glb']
    names = [n for n in names if n not in gone]
    json.dump(names, open(vj + '.tmp', 'w'))
    os.replace(vj + '.tmp', vj)
    for f in gone:                                             # per-zone files of earlier builds and emptied areas
        os.remove(C.P('game/assets', f))


def main():
    files = C.zone_files()
    want = [a for a in sys.argv[1:] if not a.startswith('-')] or list(files)
    for z in want:
        if z not in files:
            print(f'no data/facades/{z}.json')
            continue
        build_zone(z, files[z])
    if '--no-merge' not in sys.argv:
        merge_and_register()


if __name__ == '__main__':
    main()

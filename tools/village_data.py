"""Building plan for the village tiles: footprints, fitted roofs (LiDAR), colours (ortho), adjacency, street side.
    .venv/bin/python tools/village_data.py   ->  data/build/village_plan.json + printed statistics
"""
import json, math, os, sys, zlib, colorsys, random
import numpy as np
from PIL import Image
from scipy import ndimage
from shapely.geometry import Polygon, Point, LineString, box, MultiPolygon
from shapely.ops import unary_union
from shapely.strtree import STRtree
from shapely import affinity, contains_xy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
Image.MAX_IMAGE_PIXELS = None
sys.path.insert(0, P('tools'))

# ------------------------------------------------------------------ rasters
_h = P('game/world/height.bin')
if os.path.exists(_h) and os.path.getsize(_h) == 1801 * 1801 * 2:
    GRID = np.fromfile(_h, '<u2').reshape(1801, 1801).astype(np.float32) / 1000 - 10   # row0 = north
else:
    GRID = np.load(P('data/build/dtm.npy'))


def ground(x, n):
    return ndimage.map_coordinates(GRID, [900 - np.asarray(n, float), np.asarray(x, float) + 900], order=1, mode='nearest')


CLS = None
if os.path.exists(P('data/build/dsm05.npy')):
    DSM = np.load(P('data/build/dsm05.npy'))
    RES = 0.5
    if os.path.exists(P('data/build/cls05.npy')):
        CLS = np.load(P('data/build/cls05.npy'))
    SRC = 'lidar dsm05'
else:
    DSM = np.load(P('data/build/nmpt.npy'))
    RES = 1.0
    SRC = 'nmpt 1m'
    if os.path.exists(P('data/build/village_lidar.npz')):       # tools/village_lidar.py (class 6 = building)
        z = np.load(P('data/build/village_lidar.npz'))
        c = np.minimum(((np.arange(3600) + 0.5) * 0.5).round().astype(int), 1800)
        DSM = DSM[np.ix_(c, c)].copy()
        CLS = np.ones(DSM.shape, np.uint8)                       # 1 = unclassified (NMPT only)
        bld, top = z['bld'], z['top']
        cov = np.zeros(DSM.shape, bool)
        for x0, x1, n0, n1 in z['ok']:
            cov[max(0, int((900 - n1) * 2) + 1):max(0, int((900 - n0) * 2)), max(0, int((x0 + 900) * 2) + 1):max(0, int((x1 + 900) * 2))] = True
        cov &= top > -1e8
        DSM[cov] = np.where(bld > -1e8, bld, top)[cov]
        CLS[cov] = np.where(bld > -1e8, 6, 0)[cov]
        RES = 0.5
        SRC = 'lidar 0.5m (%.0f%% of area) + nmpt' % (100 * cov.mean())
        del z, bld, top


def dsm(x, n):
    """top surface h at points; returns (h, cls)"""
    x, n = np.asarray(x), np.asarray(n)
    if RES == 0.5:
        c = np.clip(((x + 900) / 0.5).astype(int), 0, 3599)
        r = np.clip(((900 - n) / 0.5).astype(int), 0, 3599)
        return DSM[r, c], (CLS[r, c] if CLS is not None else None)
    c = np.clip(np.round(x + 900).astype(int), 0, 1800)
    r = np.clip(np.round(900 - n).astype(int), 0, 1800)
    return DSM[r, c], None


_orto = {}


def ortho(x, n):
    """RGB samples (N,3) at local points"""
    x, n = np.asarray(x), np.asarray(n)
    out = np.zeros((len(x), 3), np.float32)
    ti = np.clip(((x + 900) // 450).astype(int), 0, 3)
    tj = np.clip(((n + 900) // 450).astype(int), 0, 3)
    for i in range(4):
        for j in range(4):
            k = (ti == i) & (tj == j)
            if not k.any():
                continue
            if (i, j) not in _orto:
                _orto[i, j] = np.asarray(Image.open(P('data/raw', f'orto_{i}{j}.jpg')).convert('RGB'))
            a = _orto[i, j]
            s = a.shape[0] / 450
            px = np.clip(((x[k] - (-900 + 450 * i)) * s).astype(int), 0, a.shape[1] - 1)
            py = np.clip((a.shape[0] - (n[k] - (-900 + 450 * j)) * s).astype(int), 0, a.shape[0] - 1)
            out[k] = a[py, px]
    return out


# ------------------------------------------------------------------ vectors
def wgs_to_local(lat, lon):
    a, f = 6378137.0, 1 / 298.257222101
    e2 = f * (2 - f); ep2 = e2 / (1 - e2)
    la, lo = math.radians(lat), math.radians(lon - 19.0)
    N = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
    T, C, A = math.tan(la) ** 2, ep2 * math.cos(la) ** 2, math.cos(la) * lo
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * la - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * la)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * la) - (35 * e2 ** 3 / 3072) * math.sin(6 * la))
    k = 0.9993
    E = 500000 + k * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120)
    Nn = -5300000 + k * (M + N * math.tan(la) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720))
    return (E - 644200, Nn - 313800)


def J(*a):
    return json.load(open(P(*a)))


def poly_from(pts):
    if len(pts) < 3:
        return None
    g = Polygon(pts).buffer(0)
    if isinstance(g, MultiPolygon):
        g = max(g.geoms, key=lambda q: q.area)
    return g if g.area > 4 else None


def load():
    osm = {}
    for e in J('data/raw/osm.json')['elements']:
        if e['type'] == 'way' and 'building' in e.get('tags', {}) and 'geometry' in e:
            g = poly_from([wgs_to_local(q['lat'], q['lon']) for q in e['geometry']])
            if g:
                osm[e['id']] = (g, e['tags'])
        elif e['type'] == 'relation' and 'building' in e.get('tags', {}):
            for m in e.get('members', []):
                if m.get('role') == 'outer' and 'geometry' in m:
                    g = poly_from([wgs_to_local(q['lat'], q['lon']) for q in m['geometry']])
                    if g:
                        osm[m['ref']] = (g, e['tags'])
    cov = set()
    for f in ('covered_podole.json', 'covered_landmarks.json'):
        if os.path.exists(P('data/build', f)):
            cov |= set(J('data/build', f))
    allway = {}
    for e in J('data/raw/osm.json')['elements']:
        if e['type'] == 'way' and e['id'] in cov and 'geometry' in e:
            g = poly_from([wgs_to_local(q['lat'], q['lon']) for q in e['geometry']])
            if g:
                allway[e['id']] = g
    covered = list(allway.values())
    eg = []
    for f in J('data/build/egib_buildings.geojson')['features']:
        c = f['geometry']['coordinates']
        if f['geometry']['type'] == 'MultiPolygon':
            c = max(c, key=len)
        g = poly_from(c[0])
        if g:
            eg.append((g, f['properties']))
    return osm, covered, eg


def select(osm, covered, eg):
    ct = STRtree(covered) if covered else None

    def is_cov(g):
        if ct is None:
            return False
        for i in ct.query(g):
            a = g.intersection(covered[i]).area
            if a > 0.25 * g.area or a > 0.5 * covered[i].area:
                return True
        return False
    out, skipped = [], 0
    for g, p in eg:
        if is_cov(g):
            skipped += 1
            continue
        out.append({'g': g, 'egib': p['ID_BUDYNKU'], 'rodzaj': p['RODZAJ']})
    et = STRtree([g for g, _ in eg])
    extra = 0
    for wid, (g, tags) in osm.items():
        hit = sum(g.intersection(eg[i][0]).area for i in et.query(g))
        if hit < 0.2 * g.area and not is_cov(g):
            out.append({'g': g, 'egib': f'osm{wid}', 'rodzaj': 'm' if tags.get('building') in ('house', 'residential') else 'g', 'osm': wid})
            extra += 1
    out = [b for b in out if max(abs(b['g'].centroid.x), abs(b['g'].centroid.y)) < 900]
    # drop duplicates inside the set itself (identical / nested footprints)
    out.sort(key=lambda b: -b['g'].area)
    t = STRtree([b['g'] for b in out])
    drop = set()
    for i, b in enumerate(out):
        for j in t.query(b['g']):
            if j > i and j not in drop and i not in drop and b['g'].intersection(out[j]['g']).area > 0.7 * out[j]['g'].area:
                drop.add(int(j))
    out = [b for i, b in enumerate(out) if i not in drop]
    print(f'covered footprints {len(covered)}; EGiB skipped as covered {skipped}; OSM-only added {extra}; nested dropped {len(drop)}; buildings {len(out)}')
    return out


def attach(blds, osm):
    bd = {f['properties'].get('identyfikatorEGiB'): f['properties'] for f in J('data/build/bdot/BUBD_A.geojson')['features']}
    ot = STRtree([g for g, _ in osm.values()])
    ov = list(osm.values())
    for b in blds:
        p = bd.get(b['egib'], {})
        b['floors'] = int(p['liczbaKondygnacji']) if p.get('liczbaKondygnacji') else None
        b['func'] = (p.get('przewazajacaFunkcjaBudynku') or '')
        b['tags'] = {}
        for i in ot.query(b['g']):
            if b['g'].intersection(ov[i][0]).area > 0.4 * b['g'].area:
                b['tags'] = ov[i][1]


# ------------------------------------------------------------------ footprint -> orthogonal polygon + rectangles
def dominant_angle(g):
    c = np.array(g.exterior.coords)
    e = np.diff(c, axis=0)
    L = np.hypot(*e.T)
    a = np.arctan2(e[:, 1], e[:, 0])
    z = np.sum(L ** 2 * np.exp(4j * a))
    return float(np.angle(z) / 4)


def cluster(vals, tol):
    v = np.sort(vals)
    groups = [[v[0]]]
    for q in v[1:]:
        if q - groups[-1][0] < tol:
            groups[-1].append(q)
        else:
            groups.append([q])
    return np.array([float(np.mean(q)) for q in groups])


def decompose(g):
    """-> (orthogonal polygon (world), [rect dicts], angle)"""
    s = g.simplify(0.45)
    if s.area < 1 or not isinstance(s, Polygon):
        s = g
    ang = dominant_angle(s)
    c0 = g.centroid
    local = affinity.rotate(s, -ang, origin=c0, use_radians=True)
    c = np.array(local.exterior.coords)
    mrr = s.minimum_rotated_rectangle

    def as_world(q):
        return affinity.rotate(q, ang, origin=c0, use_radians=True)
    rects = None
    if not (s.area / mrr.area > 0.9):
        xs, ys = cluster(c[:, 0], 1.1), cluster(c[:, 1], 1.1)
        if 2 <= len(xs) <= 14 and 2 <= len(ys) <= 14:
            nx, ny = len(xs) - 1, len(ys) - 1
            M = np.zeros((ny, nx), bool)
            for j in range(ny):
                for i in range(nx):
                    cell = box(xs[i], ys[j], xs[i + 1], ys[j + 1])
                    M[j, i] = cell.intersection(local).area > 0.5 * cell.area
            lab, nlab = ndimage.label(M)
            if nlab > 1:
                areas = [(np.outer(np.diff(ys), np.diff(xs)) * (lab == k + 1)).sum() for k in range(nlab)]
                M = lab == (1 + int(np.argmax(areas)))
            if M.any():
                poly = unary_union([box(xs[i] - 1e-3, ys[j] - 1e-3, xs[i + 1] + 1e-3, ys[j + 1] + 1e-3)
                                    for j in range(ny) for i in range(nx) if M[j, i]]).simplify(0.05)
                iou = poly.intersection(local).area / poly.union(local).area
                if isinstance(poly, Polygon) and iou > 0.8:
                    W = np.outer(np.diff(ys), np.diff(xs))
                    cand = []
                    for j0 in range(ny):
                        for j1 in range(j0 + 1, ny + 1):
                            for i0 in range(nx):
                                for i1 in range(i0 + 1, nx + 1):
                                    if M[j0:j1, i0:i1].all():
                                        cand.append((j0, j1, i0, i1, W[j0:j1, i0:i1].sum(), min(xs[i1] - xs[i0], ys[j1] - ys[j0])))
                    covm = np.zeros_like(M)
                    chosen = []
                    total = W[M].sum()
                    while (W * covm).sum() < 0.97 * total and len(chosen) < 5:
                        best = max(cand, key=lambda q: ((W * ~covm)[q[0]:q[1], q[2]:q[3]].sum() * min(1.0, q[5] / 3.0), q[4]))
                        gain = (W * ~covm)[best[0]:best[1], best[2]:best[3]].sum()
                        if gain < 4:
                            break
                        covm[best[0]:best[1], best[2]:best[3]] = True
                        chosen.append(best)
                    rects = [(xs[i0], ys[j0], xs[i1], ys[j1]) for j0, j1, i0, i1, _, _ in chosen]
                    outline = poly
    if not rects:
        mr = np.array(mrr.exterior.coords)[:4]
        e0, e1 = mr[1] - mr[0], mr[2] - mr[1]
        ang = math.atan2(e0[1], e0[0])
        c0 = mrr.centroid
        k = math.sqrt(min(1.0, max(0.8, s.area / mrr.area)))
        a, b = np.linalg.norm(e0) * k / 2, np.linalg.norm(e1) * k / 2
        rects = [(c0.x - a, c0.y - b, c0.x + a, c0.y + b)]
        outline = box(*rects[0])
    if len(rects) > 1 and s.area / mrr.area > 0.84:
        mr = np.array(mrr.exterior.coords)[:4]
        e0, e1 = mr[1] - mr[0], mr[2] - mr[1]
        ang = math.atan2(e0[1], e0[0])
        c0 = mrr.centroid
        k = math.sqrt(min(1.0, s.area / mrr.area + 0.04))
        a, b = np.linalg.norm(e0) * k / 2, np.linalg.norm(e1) * k / 2
        rects = [(c0.x - a, c0.y - b, c0.x + a, c0.y + b)]
        outline = box(*rects[0])
    wpoly = as_world(outline)
    wpoly = Polygon(wpoly.exterior.coords)
    if not wpoly.exterior.is_ccw:
        wpoly = Polygon(list(wpoly.exterior.coords)[::-1])
    out = []
    for x0, y0, x1, y1 in rects:
        q = as_world(Point((x0 + x1) / 2, (y0 + y1) / 2))
        hu, hv, a = (x1 - x0) / 2, (y1 - y0) / 2, ang
        if hv > hu:
            hu, hv, a = hv, hu, a + math.pi / 2
        out.append({'cx': q.x, 'cn': q.y, 'ang': a, 'hu': float(hu), 'hv': float(hv)})
    return wpoly, out


def rpts(r, u, v):
    c, s = math.cos(r['ang']), math.sin(r['ang'])
    return r['cx'] + c * u - s * v, r['cn'] + s * u + c * v


def samples(r, shrink, step):
    a, b = max(0.3, r['hu'] - shrink), max(0.3, r['hv'] - shrink)
    nu, nv = max(2, int(2 * a / step) + 1), max(2, int(2 * b / step) + 1)
    u, v = np.meshgrid(np.linspace(-a, a, nu), np.linspace(-b, b, nv))
    u, v = u.ravel(), v.ravel()
    x, n = rpts(r, u, v)
    return u, v, x, n


def shape_f(model, r, u, v):
    """normalised roof profile 0 (eave) .. 1 (ridge)"""
    a, b = u / r['hu'], v / r['hv']
    if model == 'flat':
        return np.zeros_like(a)
    if model == 'gable_u':
        return np.clip(1 - np.abs(b), 0, 1)
    if model == 'gable_v':
        return np.clip(1 - np.abs(a), 0, 1)
    if model == 'hip':
        return np.clip(np.minimum(1 - np.abs(b), (r['hu'] - np.abs(u)) / r['hv']), 0, 1)
    ax, sg = (b if model[-1] == 'v' else a), (1 if model[-2] == '+' else -1)   # shed_+v: high side +v
    return np.clip((sg * ax + 1) / 2, 0, 1)


def solve(f, h, rmax, rmin=0.0):
    w = np.ones_like(h)
    e, rr = float(np.median(h)), 0.0
    for it in range(7):
        sw = w.sum()
        mf, mh = (w * f).sum() / sw, (w * h).sum() / sw
        var = (w * (f - mf) ** 2).sum()
        rr = float((w * (f - mf) * (h - mh)).sum() / var) if var > 1e-6 else 0.0
        rr = min(max(rr, rmin), rmax)
        e = float(mh - rr * mf)
        res = h - (e + rr * f)
        w = 1 / np.maximum(np.abs(res), 0.12)
        w[res > 1.0] *= 0.15          # overhanging trees / chimneys
    res = np.sort(np.abs(h - (e + rr * f)))
    return e, rr, float(res[:max(1, int(len(res) * 0.85))].mean())


def fit_roof(r, x, n, u, v, h, hint=None):
    models = ['flat', 'gable_u', 'hip', 'shed_+v', 'shed_-v', 'shed_+u', 'shed_-u']
    if r['hu'] < r['hv'] * 1.6:
        models.append('gable_v')
    best = None
    fits = {}
    for m in models:
        f = shape_f(m, r, u, v)
        rise_max = r['hv'] * 1.25
        if m.startswith('shed'):
            rise_max = 2 * (r['hv'] if m[-1] == 'v' else r['hu']) * 0.6
        if m == 'gable_v':
            rise_max = r['hu'] * 1.25
        e, rr, sc = solve(f, h, min(rise_max, 5.5))
        bias = {'gable_u': 1.0, 'gable_v': 1.08, 'hip': 1.1, 'flat': 1.0}.get(m, 1.12)
        fits[m] = (e, rr, sc)
        if best is None or sc * bias + 0.01 < best[0]:
            best = (sc * bias, m, e, rr, sc)
    _, m, e, rr, sc = best
    span = 2 * (r['hv'] if m in ('gable_u', 'hip', 'shed_+v', 'shed_-v') else r['hu'])
    if m != 'flat' and rr / max(span, 0.1) < (0.07 if m.startswith('shed') else 0.05):
        m, (e, rr, sc) = 'flat', fits['flat']
    return {'model': m, 'e': e, 'r': rr, 'res': sc}


# ------------------------------------------------------------------ colours
def roof_colour(rects):
    pts = []
    for r in rects:
        u, v, x, n = samples(r, 0.55, 0.35)
        pts.append(ortho(x, n))
    a = np.concatenate(pts)
    r_, g_, b_ = a.T
    veg = (g_ > r_ * 1.04) & (g_ > b_ * 1.02)
    if (~veg).sum() > 8:
        a = a[~veg]
    lum = a @ np.array([0.3, 0.59, 0.11])
    lo, hi = np.percentile(lum, [35, 90])
    sel = a[(lum >= lo) & (lum <= hi)]
    med = np.median(sel if len(sel) else a, axis=0)
    dark = float(((lum < 95) & (a[:, 2] > a[:, 0] * 1.12)).mean())
    return med, dark


def classify_roof(med, rng, kind):
    """ortho roof median -> (material, sRGB albedo). Measured over all roofs: haze lifts blacks to ~100 and mutes chroma,
    maroon reads mauve (R>G, B>=G), brown reads warm grey, graphite reads blue-grey."""
    R, G, B = (float(v) for v in med)
    lum = 0.3 * R + 0.59 * G + 0.11 * B
    rg, rb = R - G, R - B
    house = kind in ('old', 'reno', 'kostka', 'new', 'town')
    tile = lambda: rng.choice(['roof_tile', 'roof_metal', 'roof_tile'] if house else ['roof_metal', 'roof_tile_old'])
    if rg >= 9 and rb >= 34:
        return tile(), rng.choice(['#a8402f', '#9c3a30', '#b04a32'] if lum < 175 else ['#b85a38', '#a94a34'])
    if rg >= 7:
        return tile(), rng.choice(['#722c2c', '#66302a', '#7c3a30'] if lum < 150 else ['#8c3c32', '#93483a'])
    if rg >= 4.5 and rb > 9:
        return tile(), rng.choice(['#5e3a30', '#6a4236', '#553a32'])
    if G > R * 1.06 and G > B * 1.02:
        return 'roof_metal', '#4f7a5a'
    if B - R > 45 and lum > 110:
        return 'roof_metal', '#4f7fb8'
    if lum > 205:
        return 'roof_metal', '#c4c8cc'
    if lum < 122:
        return 'roof_metal', rng.choice(['#3a3d42', '#43464b', '#33353a'])
    if house and kind != 'old' and lum < 158:
        return rng.choice([('roof_metal', '#44474c'), ('roof_tile', '#4c4a4a'), ('roof_tile', '#5e3a30')])
    if rb > 12 and rng.random() < 0.5:
        return ('roof_tile_old' if kind != 'new' else 'roof_tile'), rng.choice(['#7a5244', '#6e4a3c', '#84584a'])
    return ('roof_corrugated' if rng.random() < 0.7 else 'roof_metal'), '#8f8c86' if lum > 160 else '#6f6d69'


# ------------------------------------------------------------------ styles
def choose_kind(b, rng, area, eave_above, roof0):
    f, rod, floors = b['func'], b['rodzaj'], b['floors']
    c = b['g'].centroid
    market = math.hypot(c.x - 64, c.y - 178) < 105
    residential = rod == 'm' or 'mieszkal' in f or 'jednorodzinny' in f
    if residential and area > 30:
        if market:
            return 'town'
        if (floors or 0) >= 2 and eave_above > 4.6 and roof0 in ('flat', 'hip') and area < 190:
            return 'kostka'
        if eave_above > 4.5 or (floors or 0) >= 3:
            return 'kostka' if roof0 in ('flat', 'hip') else 'new'
        if eave_above > 3.7:
            return 'new' if rng.random() < 0.5 else 'reno'
        return 'old' if rng.random() < 0.62 else 'reno'
    if rod in ('h', 'b') or 'handl' in f or 'biur' in f or 'urz' in f or 'szko' in f or 'sklep' in f:
        return 'town' if market else 'shop'
    if rod == 'i' and area > 120:
        return 'public' if eave_above > 4 else 'shop'
    if 'gara' in f or rod == 't':
        return 'garage'
    if area < 32 or eave_above < 2.5:
        return 'shed'
    return 'barn' if area > 55 else ('garage' if rng.random() < 0.4 else 'shed')


# cream / yellow / salmon / light green dominate; a few white and grey
# mostly white, cream, beige, light grey and pale pink; strong colours are the exception (one entry in ~9)
NEUTRAL = ['#e6e4de', '#e6e4de', '#e3dac3', '#e3dac3', '#d6c9b0', '#d6c9b0', '#c9c7c0', '#dbc6ba', '#d9d2c2', '#cfc6b4']
HOUSE_COLS = NEUTRAL + ['#d9c69a', '#d3ac92', '#c2c9b6', '#dbcb9c', '#c99a78', '#b8a06c']
OLD_COLS = ['#c6c0b2', '#c6c0b2', '#b0aba0', '#b0aba0', '#d0c3a6', '#d0c3a6', '#dcd8cc', '#c9b49c', '#c6a89c', '#dcd2b6', '#b9a57c', '#aeb29e', '#b89078']
NEW_COLS = NEUTRAL + ['#e8e8e4', '#e8e8e4', '#e2d2a6', '#d9b59a', '#c8d0ba', '#cfae72']
TOWN_COLS = NEUTRAL + ['#d8c496', '#c99a90', '#c6b095', '#bcc6b4', '#c8a064']
PLINTHS = ['#8a8681', '#9a958c', '#86827b', '#927565', '#9a8a7c', '#8e645c', '#a29c90', '#8f8c86']
FRAMES = ['#eceae3', '#eceae3', '#eceae3', '#6b4128', '#6b4128', '#4a3426', '#d8d5ca']


def style(b, kind, rng):
    s = {'frame': rng.choice(FRAMES), 'door': rng.choice(['#6b4128', '#5a3a24', '#7a4a2c', '#8a8a86', '#3f4a3a', '#d8d4c8']),
         'plinth': rng.choice(PLINTHS), 'gutter': rng.choice(['#5b3a2c', '#5b3a2c', '#8c8e90', '#3a3c40', '#6f2a2e']),
         'fascia': rng.choice(['#6b4a38', '#4a382e', '#c9c6bc', '#5a5650'])}
    if kind in ('old', 'reno', 'kostka', 'new', 'town', 'shop', 'public'):
        cols = {'old': OLD_COLS, 'reno': HOUSE_COLS, 'kostka': OLD_COLS + HOUSE_COLS, 'new': NEW_COLS, 'town': TOWN_COLS, 'shop': NEW_COLS + TOWN_COLS, 'public': NEW_COLS}[kind]
        s['wall'] = rng.choice(cols)
        s['mat'] = 'plaster'
        if kind == 'old':
            s['mat'] = rng.choice(['plaster_worn', 'plaster', 'plaster', 'plaster'])
            q = rng.random()
            if q < 0.06:
                s['mat'], s['wall'] = 'brick_red', '#e8e2dc'
            elif q < 0.1:
                s['mat'], s['wall'] = 'wood_planks', rng.choice(['#8a735a', '#6f5a48'])
    elif kind == 'barn':
        s['mat'], s['wall'] = rng.choice([('brick_red', '#ece6e0'), ('limestone', '#f0ece4'), ('brick_white', '#d8d5cc'), ('concrete', '#a7a298'),
                                          ('concrete', '#8f8b83'), ('concrete', '#b0aca2'), ('wood_planks', '#8c7a66'), ('wood_planks', '#6e6254'), ('plaster_cracked', '#bdb29c')])
    else:
        s['mat'], s['wall'] = rng.choice([('wood_planks', '#85745f'), ('wood_planks', '#63584c'), ('plaster_worn', '#9d998f'), ('brick_red', '#e4ded8'),
                                          ('roof_metal', '#6a6e70'), ('roof_metal', '#5c4438'), ('roof_metal', '#54645a'), ('brick_white', '#c9c6bd'), ('plaster_worn', '#c0b59c')])
    return s


# one-offs read off the street photos in docs/ref; footprints picked by OSM house number where there is one
def H(wall, roof=None, **kw):
    d = dict(wall=wall, mat='plaster', plain=True, **kw)        # plain: no invented porch or canopy
    if roof:
        d['roof'] = roof
    return d


ASBESTOS, BROWN_TILE, RED_TILE = ('roof_corrugated', '#8f8c86'), ('roof_tile', '#6a3b2e'), ('roof_tile', '#96402e')
PHOTO = {
    # mlynska_1: camera (-84.3,103.1) looking NE: ochre roughcast + red tile, white gable + graphite, pink/burgundy cottage
    '2887.4_BUD': H('#bfa984', RED_TILE, mat2='concrete', nodoor=True, plinth='#8f8c86', frame='#eceae3', surround='#e4e2dc', kind='old'),
    '2887.1_BUD': H('#bfa984', RED_TILE, mat2='concrete', nodoor=True, plinth='#8f8c86', frame='#eceae3', surround='#e4e2dc', kind='old'),
    '444186': H('#e8e7e2', ('roof_tile', '#3c3e43'), plinth='#9a9791', frame='#eceae3', kind='old'),
    '2905.1_BUD': H('#c9948c', ('roof_metal', '#b4b7ba'), plinth='#7f3438', plinth_h=1.05, surround='#8a3a40', frame='#eceae3', door='#6b3a2a', door_t=0.72, kind='old'),
    # bardzka_1: camera (140.4,413.5) looking NNE: pink-cream cottage under dark fibre cement, muted yellow block closing the street
    '2523.1_BUD': H('#efcdbb', ('roof_corrugated', '#77736c'), plinth='#8a6250', gutter='#7a3e28', frame='#eceae3', kind='old'),
    '2524.1_BUD': H('#c4c5c4', ('roof_corrugated', '#6e6b66'), plinth='#8d8a84', gutter='#7a3e28', frame='#eceae3', kind='old'),
    '2555.1_BUD': H('#d2bb84', ('roof_tile', '#3f3c3c'), plinth='#7a6458', frame='#6b4128', kind='town'),
    # sienienskiego_1: camera (-42.8,427.1) looking NNW: peach two-storey, white cottage, grey gable with red sheet roof
    '2825.1_BUD': H('#e3bd98', RED_TILE, plinth='#7d3b36', frame='#6b4128', surround='#e6dcc4'),
    '2480.1_BUD': H('#ebeae6', ('roof_tile', '#4a332b'), plinth='#8c3a36', plinth_h=1.1, frame='#eceae3', door='#7a3a30', kind='old', ridge='along'),
    '2481.1_BUD': H('#8f8a80', ('roof_metal', '#b03438'), plinth='#874540', plinth_h=1.6, frame='#6b5a48', kind='old', ridge='along'),
    # kosciuszki_1: camera (210.1,295.6) looking NE: dirty beige-grey row on the left, beige + graphite on the right
    '2624.1_BUD': H('#b3ac9c', ('roof_corrugated', '#77736c'), plinth='#8d877c', kind='old'),
    '2622.1_BUD': H('#b8b09e', ('roof_corrugated', '#77736c'), plinth='#8d877c', kind='old'),
    '2647.1_BUD': H('#d0c0a2', ('roof_tile', '#383b41'), plinth='#6e3a34', plinth_h=1.0, gutter='#3a3c40', fascia='#3a3c40', kind='reno', ridge='along'),
    '2646.1_BUD': H('#d0c0a2', ('roof_tile', '#383b41'), plinth='#6e3a34', plinth_h=1.0, gutter='#3a3c40', fascia='#3a3c40', kind='reno'),
    # buzniczna_1: camera (80.9,-54.1) looking N: no. 13 cream over pink with a brown garage door; yellow outbuilding with PV
    '2925/2.1_BUD': H('#e6e0d2', ('roof_tile', '#5e3a32'), plinth='#d6b4aa', frame='#6b4128', door='#6b4128', kind='new', garage_front=True, plinth_h=2.5, wk=1.35, hk=1.1),
    '2971.2_BUD': H('#ceb479', ('roof_metal', '#4a4d52'), plinth='#a0998c', pv=True, kind='barn', south_block=True),
    # pagowiec_1
    '5151_BUD': H('#d6ab92', BROWN_TILE, plinth='#7a5248', frame='#6b4128', kind='new'),
}
EXCLUDE = {'osm428422425'}        # OSM outline shifted against the EGiB hall it duplicates
HALLS = ('1413/1.2_BUD', '1413/2.1_BUD', 'hall_w')
# long white shed by the bridge yard, visible on the orthophoto but in no register
EXTRA = {'hall_w': [(-413.1, -59.4), (-407.5, -53.1), (-368.1, -90.0), (-373.8, -96.25)]}


def photo(egib):
    for k, v in PHOTO.items():
        if egib.endswith('.' + k) or egib.endswith(k):
            return v
    return {}


# ------------------------------------------------------------------ main
def lod2_index():
    out = []
    for b in J('data/build/buildings_lod2.json'):
        roof = [p for s in b['surfaces'] if s['type'] == 'roof' for r in s['rings'] for p in r]
        if roof:
            a = np.array(roof)
            out.append((Point(a[:, 0].mean(), a[:, 1].mean()), float(a[:, 2].min()), float(a[:, 2].max())))
    return out


def main():
    osm, covered, eg = load()
    blds = [b for b in select(osm, covered, eg) if b['egib'] not in EXCLUDE]
    for name, ring in EXTRA.items():
        blds.append({'g': Polygon(ring), 'egib': name, 'rodzaj': 'i'})
    attach(blds, osm)
    lod2 = lod2_index()
    lt = STRtree([p for p, _, _ in lod2])
    roads = [LineString([(q[0], q[1]) for q in r['p']]) for r in J('game/world/map.json')['roads'] if len(r['p']) > 1]
    rt = STRtree(roads)
    plan, stats = [], {'lidar': 0, 'lod2': 0, 'default': 0}
    for b in blds:
        g = b['g']
        rng = random.Random(zlib.crc32(b['egib'].encode()))
        poly, rects = decompose(g)
        gx = ground(*np.array(poly.exterior.coords).T)
        gmin, gmed = float(gx.min()), float(np.median(gx))
        rects.sort(key=lambda r: -r['hu'] * r['hv'])
        # height evidence
        x0, y0, x1, y1 = poly.bounds
        xs, ys = np.meshgrid(np.arange(x0, x1, 0.5), np.arange(y0, y1, 0.5))
        xs, ys = xs.ravel(), ys.ravel()
        inside = contains_xy(poly.buffer(-0.3), xs, ys)
        if inside.sum() < 4:
            inside = contains_xy(poly, xs, ys)
        hs, cl = dsm(xs[inside], ys[inside])
        above = hs - ground(xs[inside], ys[inside])
        solid = above > 1.6
        if cl is not None:
            solid &= (cl == 6) | (cl == 1)
        measured = len(above) and solid.mean() > 0.45
        anyclass = False
        if not measured and len(above) and (above > 1.8).mean() > 0.75:      # not classified as building
            solid, measured, anyclass = above > 1.8, True, True
        c = g.centroid
        if measured:
            src = 'lidar'
            top95 = float(np.percentile(hs[solid], 95))
        else:
            near = [i for i in lt.query(g.buffer(1.5)) if g.buffer(1.5).contains(lod2[i][0])]
            src = 'lod2' if near else 'default'
        stats[src] += 1
        for k, r in enumerate(rects):
            u, v, x, n = samples(r, 0.3, 0.5 if RES == 0.5 else 0.7)
            h, cl = dsm(x, n)
            gg = ground(x, n)
            ok = h - gg > 1.4
            if cl is not None and not anyclass:
                ok &= (cl == 6) | (cl == 1)
            if k and ok.sum() > 6:            # secondary wing: fit on the part the bigger rects do not cover
                own = ok.copy()
                for q in rects[:k]:
                    cs, sn = math.cos(q['ang']), math.sin(q['ang'])
                    du, dn = x - q['cx'], n - q['cn']
                    own &= ~((np.abs(du * cs + dn * sn) < q['hu']) & (np.abs(-du * sn + dn * cs) < q['hv']))
                if own.sum() > 6:
                    ok = own
            if measured and ok.sum() >= 6:
                hh = h[ok]
                keep = hh < np.median(hh) + 3.5
                r.update(fit_roof(r, x[ok][keep], n[ok][keep], u[ok][keep], v[ok][keep], hh[keep]))
                r['src'] = 'lidar'
            else:
                if src == 'lod2':
                    i = near[0]
                    lo, hi = lod2[i][1], lod2[i][2]
                    model = 'gable_u' if hi - lo > 0.7 else 'flat'
                    r.update(model=model, e=lo, r=min(hi - lo, r['hv'] * 1.2) if model != 'flat' else 0.0, res=0, src='lod2')
                else:
                    big = r['hu'] * r['hv'] * 4
                    if b['egib'] == 'hall_w':
                        r.update(model='gable_u', e=gmed + 3.6, r=0.9, res=0, src='default')
                        lowest = gmed
                        continue
                    res_h = b['rodzaj'] == 'm'
                    eh = (3.0 if (b['floors'] or 1) < 2 else 5.8) if res_h else (2.2 if big < 30 else 2.9)
                    model = 'gable_u' if (res_h or big > 40) else 'shed_+v'
                    r.update(model=model, e=gmed + eh, r=r['hv'] * (0.75 if res_h else (0.45 if model == 'gable_u' else 0.25)), res=0, src='default')
            lowest = float(np.median(gg)) + 1.9
            if r['e'] < lowest:
                r['r'] = max(0.0, r['r'] - (lowest - r['e']) * 0.7)
                r['e'] = lowest
        main_r = rects[0]
        for r in rects[1:]:     # wings: no hips, and a clearly smaller one never pokes above the main ridge (trees, noise)
            if r['model'] == 'hip':
                r['model'] = 'gable_u'
            if r['hu'] * r['hv'] < 0.65 * main_r['hu'] * main_r['hv']:
                cs, sn = math.cos(main_r['ang']), math.sin(main_r['ang'])
                du, dn = r['cx'] - main_r['cx'], r['cn'] - main_r['cn']
                u = min(max(du * cs + dn * sn, -main_r['hu']), main_r['hu'])
                v = min(max(-du * sn + dn * cs, -main_r['hv']), main_r['hv'])
                here = main_r['e'] + main_r['r'] * float(shape_f(main_r['model'], main_r, np.float64(u), np.float64(v)))
                over = r['e'] + r['r'] - min(main_r['e'] + main_r['r'] - 0.15, here + 0.5)
                if over > 0:
                    cut = min(over, r['r'] * 0.5)
                    r['r'] -= cut
                    r['e'] -= over - cut
            else:
                r['e'] = min(r['e'], main_r['e'] + main_r['r'] + 1.0)
        area = poly.area
        eave_above = main_r['e'] - gmed
        kind = choose_kind(b, rng, area, eave_above, main_r['model'])
        st = style(b, kind, rng)
        med, dark = roof_colour(rects)
        rmat, rcol = classify_roof(med, rng, kind)
        pv = bool(dark > 0.18 and (max(med) - min(med) > 25) and area > 50)
        ov = photo(b['egib'])
        if 'ridge' in ov:            # the street photo shows which way the roof falls
            r0 = rects[0]
            ring = b['g'].exterior.coords
            # longest footprint edge stands for the street facade
            p0, p1 = max(zip(ring, ring[1:]), key=lambda e: math.dist(*e))
            along_u = abs(math.cos(r0['ang'] - math.atan2(p1[1] - p0[1], p1[0] - p0[0]))) > 0.7
            model = 'gable_u' if along_u == (ov['ridge'] == 'along') else 'gable_v'
            if r0['model'] != model:
                r0.update(model=model, r=min(max(r0['r'], 1.6), 2.6))
            del rects[1:]
        kind = ov.get('kind', kind)
        st.update({k: v for k, v in ov.items() if k not in ('roof', 'kind', 'pv', 'mat2')})
        if 'mat2' in ov:
            st['mat'] = ov['mat2']
        rmat, rcol = ov.get('roof', (rmat, rcol))
        pv = pv or ov.get('pv', False)
        if b['egib'].endswith(HALLS):
            kind = 'hall'
            st.update(mat='roof_metal', wall='#c9ccc8' if b['egib'] != 'hall_w' else '#dcdedc', plinth='#8f8c86', gutter='#8c8e90', fascia='#8c8e90')
            rmat, rcol = 'roof_metal', '#cfd3d6'
            if b['egib'].endswith('2.1_BUD'):          # most_koscielna_1: brown brick hall, dark brown roof
                st.update(mat='brick_red', wall='#c9a590', gutter='#4a3a34', fascia='#4a3a34')
                rmat, rcol = 'roof_metal', '#4a3832'
        # chimneys from residuals
        chim = []
        if measured and area > 40 and kind not in ('shed', 'garage', 'barn'):
            step = RES
            gxs = np.arange(x0, x1, step) + step / 2
            gys = np.arange(y0, y1, step) + step / 2
            X, Y = np.meshgrid(gxs, gys)
            msk = contains_xy(poly.buffer(-0.7), X.ravel(), Y.ravel()).reshape(X.shape)
            if msk.any():
                Hh, _ = dsm(X.ravel(), Y.ravel())
                Hh = Hh.reshape(X.shape)
                roof = np.full(X.shape, -1e9)
                for r in rects:
                    cs, sn = math.cos(r['ang']), math.sin(r['ang'])
                    u = (X - r['cx']) * cs + (Y - r['cn']) * sn
                    v = -(X - r['cx']) * sn + (Y - r['cn']) * cs
                    k = (np.abs(u) <= r['hu']) & (np.abs(v) <= r['hv'])
                    roof = np.where(k, np.maximum(roof, r['e'] + r['r'] * shape_f(r['model'], r, u, v)), roof)
                d = np.where(msk & (roof > -1e8), Hh - roof, 0)
                lab, nl = ndimage.label((d > 0.35) & (d < 2.2))
                for k in range(1, nl + 1):
                    iy, ix = np.nonzero(lab == k)
                    a = len(iy) * step * step
                    if (0.2 if step < 1 else 1.0) <= a <= 2.6:
                        chim.append([round(float(gxs[ix].mean()), 2), round(float(gys[iy].mean()), 2), round(float(Hh[iy, ix].max()), 2)])
                chim = chim[:2]
        ring = [[round(float(q[0]), 3), round(float(q[1]), 3)] for q in np.array(poly.exterior.coords)[:-1]]
        plan.append({'id': b['egib'], 'kind': kind, 'src': src, 'area': round(area, 1), 'ring': ring,
                     'rects': [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in rects],
                     'gmin': round(gmin, 2), 'gmed': round(gmed, 2), 'roof_mat': rmat, 'roof_col': rcol, 'style': st,
                     'chim': chim, 'pv': pv, 'floors': b['floors'], 'func': b['func'],
                     'cx': round(c.x, 1), 'cn': round(c.y, 1), 'seed': zlib.crc32(b['egib'].encode()) % 100000, '_poly': poly})
    adjacency(plan, covered)
    streets(plan, roads, rt)
    for p in plan:
        del p['_poly']
    json.dump({'source': SRC, 'b': plan}, open(P('data/build/village_plan.json'), 'w'), separators=(',', ':'))
    print('height source', SRC, stats)
    from collections import Counter
    print('kinds', Counter(p['kind'] for p in plan).most_common())
    print('roof models', Counter(r['model'] for p in plan for r in p['rects']).most_common())
    print('roof mats', Counter(p['roof_mat'] for p in plan).most_common(), 'pv', sum(p['pv'] for p in plan), 'chim', sum(len(p['chim']) for p in plan))
    res = [r['res'] for p in plan for r in p['rects'] if r.get('src') == 'lidar']
    print('roof fit trimmed |res| median %.2f p90 %.2f' % (np.median(res), np.percentile(res, 90)))


def adjacency(plan, covered):
    """per ring edge: intervals [t0,t1,h_top] (metres along edge) where another building touches from outside"""
    others, tops = [], []
    for p in plan:
        others.append(p['_poly'])
        tops.append(min(r['e'] + 0.3 * r['r'] for r in p['rects']))
    for g in covered:
        others.append(g)
        c = g.centroid
        h, _ = dsm([c.x], [c.y])
        tops.append(float(min(h[0], ground([c.x], [c.y])[0] + 4.5)))
    t = STRtree(others)
    for i, p in enumerate(plan):
        ring = p['ring']
        adj = []
        for k in range(len(ring)):
            a, b = np.array(ring[k]), np.array(ring[(k + 1) % len(ring)])
            L = float(np.linalg.norm(b - a))
            if L < 0.3:
                adj.append([])
                continue
            d = (b - a) / L
            nrm = np.array([d[1], -d[0]])
            ts = np.arange(0.12, L, 0.25)
            pts = a + np.outer(ts, d) + nrm * 0.35
            hit = np.full(len(ts), -1e9)
            for j in t.query(LineString([pts[0], pts[-1]]) if len(pts) > 1 else Point(*pts[0])):
                if j == i:
                    continue
                m = contains_xy(others[j], pts[:, 0], pts[:, 1])
                hit[m] = np.maximum(hit[m], tops[j])
            iv = []
            start = None
            for q in range(len(ts) + 1):
                on = q < len(ts) and hit[q] > -1e8
                if on and start is None:
                    start = q
                if not on and start is not None:
                    if q - start >= 2:
                        iv.append([round(float(max(0, ts[start] - 0.12)), 2), round(float(min(L, ts[q - 1] + 0.13)), 2), round(float(np.median(hit[start:q])), 2)])
                    start = None
            adj.append(iv)
        p['adj'] = adj


def streets(plan, roads, rt):
    """per edge: distance to the road it faces (99 = faces no road); front = best edge"""
    for p in plan:
        ring = p['ring']
        dist = []
        for k in range(len(ring)):
            a, b = np.array(ring[k]), np.array(ring[(k + 1) % len(ring)])
            L = float(np.linalg.norm(b - a))
            if L < 0.5:
                dist.append(99.0)
                continue
            d = (b - a) / L
            nrm = np.array([d[1], -d[0]])
            m = (a + b) / 2
            ray = LineString([m + nrm * 0.1, m + nrm * 30])
            best = 99.0
            for i in rt.query(ray):
                q = ray.intersection(roads[i])
                if not q.is_empty:
                    best = min(best, Point(*(m + nrm * 0.1)).distance(q))
            dist.append(round(float(best), 1))
        p['street'] = dist

        def score(k):
            a, b = np.array(ring[k]), np.array(ring[(k + 1) % len(ring)])
            L = float(np.linalg.norm(b - a))
            covered_len = sum(q[1] - q[0] for q in p['adj'][k])
            free = L - covered_len
            return (free > 2.5) * 1000 + (dist[k] < 99) * 500 - min(dist[k], 40) * 8 + free
        p['front'] = max(range(len(ring)), key=score)


if __name__ == '__main__':
    main()

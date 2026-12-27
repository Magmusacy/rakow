"""Wysokosci: profile drog (rozwiazanie sieciowe), pole projektowe D pod nawierzchnie, koryto Czarnej,
height.bin, far.bin. Zapisuje data/build/world_cache/terrain.npz dla pozostalych skryptow."""
import math, os
import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import unary_union, polygonize
from world_common import *
import world_vectors as V

CROSSFALL = 0.018


def load_dtm():
    p = f'{BUILD}/dtm.npy'
    if os.path.exists(p):
        return np.load(p).astype(np.float64)
    a = dtm_raw()
    ind = ndimage.distance_transform_edt(np.isnan(a), return_distances=False, return_indices=True)
    a = a[ind[0], ind[1]]
    a = np.pad(a, ((0, 1), (0, 1)), mode='edge')
    return a.astype(np.float64)


def bil(g, x, n):
    r, c = rc(x, n)
    return ndimage.map_coordinates(g, [np.atleast_1d(r), np.atleast_1d(c)], order=1, mode='nearest')


def raster(geom, res):
    """maska komorek res-metrowych (wiersz 0 = polnoc), geometrie shapely."""
    N = int(round(1800 / res))
    im = Image.new('L', (N, N), 0)
    d = ImageDraw.Draw(im)
    def ring(r):
        a = np.asarray(r.coords)
        return list(zip(((a[:, 0] + 900) / res - 0.5).tolist(), ((900 - a[:, 1]) / res - 0.5).tolist()))
    polys = []
    def walk(g):
        if g.is_empty:
            return
        if g.geom_type == 'Polygon':
            polys.append(g)
        else:
            for p in getattr(g, 'geoms', []):
                walk(p)
    walk(geom)
    for p in polys:
        if p.interiors:
            m = Image.new('L', (N, N), 0)
            md = ImageDraw.Draw(m)
            md.polygon(ring(p.exterior), fill=255)
            for i in p.interiors:
                md.polygon(ring(i), fill=0)
            im.paste(255, (0, 0), m)
        else:
            d.polygon(ring(p.exterior), fill=255)
    return np.asarray(im) > 0


def node_dist(mask_half):
    """odleglosc [m] wezlow 1 m od maski 0.5 m (0 wewnatrz)."""
    d = ndimage.distance_transform_edt(~mask_half) * 0.5
    idx = np.clip(np.arange(NG) * 2, 0, 3599)
    idx0 = np.clip(np.arange(NG) * 2 - 1, 0, 3599)
    return np.minimum.reduce([d[np.ix_(a, b)] for a in (idx, idx0) for b in (idx, idx0)])


def deck_zone():
    zs = []
    for d in V.DECKS:
        line = LineString(d['p'])
        zs.append(line.buffer(d['width'] / 2 + 0.5, cap_style='flat'))
    return unary_union(zs)


def under_decks(dtm):
    """grunt pod mostem: interpolacja w poprzek przesla z terenu po obu jego bokach (bez resztek filarow)."""
    out = dtm.copy()
    for d in V.DECKS:
        line = LineString(d['p'])
        half = d['width'] / 2 + 3.0
        mask = shapely_nodes(line.buffer(d['width'] / 2 + 0.6, cap_style='flat'))
        rr, cc = np.nonzero(mask)
        P = np.stack([cc - 900.0, 900.0 - rr], 1)
        pts = V.densify(d['p'], 0.25)
        tg = np.gradient(pts, axis=0)
        tg = ndimage.gaussian_filter1d(tg, 12, axis=0, mode='nearest')
        tg /= np.linalg.norm(tg, axis=1)[:, None]
        nr = np.stack([-tg[:, 1], tg[:, 0]], 1)
        _, i = cKDTree(pts).query(P)
        lat = ((P - pts[i]) * nr[i]).sum(1)
        along = np.minimum(i, len(pts) - 1 - i) * line.length / (len(pts) - 1)
        za = bil(dtm, *(pts[i] + nr[i] * half).T)
        zb = bil(dtm, *(pts[i] - nr[i] * half).T)
        u = np.clip((lat + half) / (2 * half), 0, 1)
        w = np.clip(along / 6.0, 0, 1)
        out[rr, cc] = dtm[rr, cc] * (1 - w) + (zb * (1 - u) + za * u) * w
    return out


# ---------------------------------------------------------------- profile
def limit_grade(P, E, h, gmax):
    """przycina spadki w calej sieci do gmax (iteracyjnie, symetrycznie)."""
    a, b = np.array([e[0] for e in E]), np.array([e[1] for e in E])
    lim = gmax * np.linalg.norm(P[a] - P[b], axis=1)
    cnt = np.maximum(np.bincount(np.r_[a, b], minlength=len(h)), 1)
    h = h.copy()
    for _ in range(4000):
        d = h[b] - h[a]
        ex = np.sign(d) * np.maximum(np.abs(d) - lim, 0)
        if np.abs(ex).max() < 0.002:
            break
        step = np.zeros_like(h)
        np.add.at(step, a, ex * 0.5)
        np.add.at(step, b, -ex * 0.5)
        h += step * np.minimum(1.6 / cnt, 1.0)
    return h


def solve_profiles(dtm):
    keys, pts, ids = {}, [], []
    for r in V.ROADS:
        row = []
        for q in r['p']:
            k = (round(float(q[0]) * 5), round(float(q[1]) * 5))
            if k not in keys:
                keys[k] = len(pts)
                pts.append(q)
            row.append(keys[k])
        ids.append(row)
    P = np.array(pts)
    N = len(P)
    z = bil(dtm, P[:, 0], P[:, 1])
    W = np.ones(N)
    lam = np.zeros(N)
    for r, row in zip(V.ROADS, ids):
        hw = r['hw']
        l = (900.0 if hw in ('primary', 'secondary') else 300.0 if hw == 'tertiary' else
             25.0 if hw in ('track', 'exit', 'path', 'footway') else 90.0)
        lam[row] = np.maximum(lam[row], l)
        if r['id'] in V.EMBANK_TRACK:  # korona walu: srednia z przekroju
            a = np.array(row)
            d = np.gradient(r['p'], axis=0)
            nrm = np.stack([-d[:, 1], d[:, 0]], 1) / (np.linalg.norm(d, axis=1)[:, None] + 1e-9)
            z[a] = np.mean([bil(dtm, *(r['p'] + nrm * o).T) for o in (-0.8, 0, 0.8)], axis=0)
    # mosty: brak danych NMT w przesle i przy przyczolkach
    zone = deck_zone().buffer(3.0)
    inside = shapely.contains_xy(zone, P[:, 0], P[:, 1])
    bridge_nodes = np.zeros(N, bool)
    for r, row in zip(V.ROADS, ids):
        if r['bridge']:
            bridge_nodes[row] = True
    W[inside] = 0.0
    W[bridge_nodes] = 0.0
    r2, c2, v2, lw = [], [], [], []
    k = 0
    def second(a, b, c, weight):
        nonlocal k
        r2.extend([k, k, k]); c2.extend([a, b, c]); v2.extend([1, -2, 1]); lw.append(weight); k += 1
    nb = {}
    for r, row in zip(V.ROADS, ids):
        for i in range(1, len(row) - 1):
            second(row[i - 1], row[i], row[i + 1], lam[row[i]])
        for a, b in zip(row, row[1:]):
            nb.setdefault(a, set()).add(b)
            nb.setdefault(b, set()).add(a)
    ends = set(row[0] for row in ids) | set(row[-1] for row in ids)
    for j in ends:  # ciaglosc przez wezly: pary mniej wiecej wspolliniowe
        ns = [n for n in nb.get(j, []) if n != j]
        for a in range(len(ns)):
            for b in range(a + 1, len(ns)):
                u, v = P[ns[a]] - P[j], P[ns[b]] - P[j]
                cs = np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-9)
                if cs < -0.7:
                    second(ns[a], j, ns[b], lam[j])
    D2 = sparse.csr_matrix((v2, (r2, c2)), shape=(k, N))
    E = [(a, b) for a in nb for b in nb[a] if a < b]
    D1 = sparse.csr_matrix((np.r_[np.ones(len(E)), -np.ones(len(E))],
                            (np.r_[np.arange(len(E)), np.arange(len(E))], np.r_[[e[0] for e in E], [e[1] for e in E]])),
                           shape=(len(E), N))
    A = sparse.diags(W + 1e-7) + D2.T @ sparse.diags(lw) @ D2 + 0.4 * D1.T @ D1
    h = spsolve(A.tocsc(), (W + 1e-7) * z)
    h = limit_grade(P, E, h, 0.14)
    prof = [h[np.array(row)] for row in ids]
    return prof


# ---------------------------------------------------------------- pole projektowe
def design_field(dtm, prof, area_geom):
    num = np.zeros((NG, NG))
    den = np.zeros((NG, NG))
    for r, h in zip(V.ROADS, prof):
        if r['kind'] == 'dirt':
            continue
        p = r['p']
        hw = r['w'] / 2
        R = hw + 5.0 + (max(r['sw']) if max(r['sw']) else 0)
        tree = cKDTree(p)
        x0, n0 = p.min(0) - R
        x1, n1 = p.max(0) + R
        c0, c1 = max(int(x0 + 900), 0), min(int(x1 + 900) + 2, NG)
        r0, r1 = max(int(900 - n1), 0), min(int(900 - n0) + 2, NG)
        if c1 <= c0 or r1 <= r0:
            continue
        cc, rr = np.meshgrid(np.arange(c0, c1), np.arange(r0, r1))
        d, i = tree.query(np.stack([cc.ravel() - 900, 900 - rr.ravel()], 1), distance_upper_bound=R)
        ok = np.isfinite(d)
        d, i = d[ok], i[ok]
        prio = 2.0 if r['hw'] in ('primary', 'secondary') else 0.6 if r['hw'] in ('footway', 'cycleway', 'service') else 1.0
        w = prio / (0.12 + (d / hw) ** 2) ** 3
        cross = CROSSFALL if r['kind'] not in ('g_track',) else 0.0
        v = h[i] - cross * np.minimum(d, hw)
        flat = (rr.ravel()[ok], cc.ravel()[ok])
        np.add.at(num, flat, w * v)
        np.add.at(den, flat, w)
    # place, parkingi: lekko wygladzony teren
    am = shapely_nodes(area_geom.buffer(1.6))
    smoothd = ndimage.gaussian_filter(dtm, 3.0)
    wa = 0.12
    num += np.where(am, wa * smoothd, 0)
    den += np.where(am, wa, 0)
    D = np.where(den > 0, num / np.maximum(den, 1e-30), dtm)
    # daleko od osi (male wagi) wracamy do NMT
    a = np.clip(den / 0.004, 0, 1)
    return dtm * (1 - a) + D * a


def shapely_nodes(g):
    m = raster(g, 0.5)
    return node_dist(m) < 0.3


# ---------------------------------------------------------------- woda
def ortho_water(area):
    """otwarta woda, odnogi i mule wg ortofotomapy (gorny koniec zalewu: poligon OSM obejmuje trzcinowiska)."""
    import cv2
    img = cv2.resize(np.ascontiguousarray(ortho20()), (1800, 1800), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    H, S, Vv = [hsv[..., i].astype(np.float32) for i in range(3)]
    gray = img.astype(np.float32).mean(2)
    tex = np.sqrt(np.maximum(cv2.blur(gray * gray, (5, 5)) - cv2.blur(gray, (5, 5)) ** 2, 0))
    H = cv2.medianBlur(H, 5); S = cv2.medianBlur(S, 5); Vv = cv2.medianBlur(Vv, 5)
    water = ((tex < 3.5) & (S < 50) & (Vv < 116)) | ((tex < 6.0) & (H > 88) & (H < 118) & (Vv < 112)) \
        | ((tex < 8.0) & ((H < 20) | (H > 165)) & (S > 34) & (Vv < 172))
    m = water.astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2)))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((4, 4)))
    cs, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    outer, holes = [], []
    for c, h in zip(cs, hier[0]):
        if len(c) < 4 or cv2.contourArea(c) < 60:
            continue
        xy = c[:, 0, :].astype(float)
        poly = Polygon(np.c_[xy[:, 0] + 0.5 - 900, 900 - xy[:, 1] - 0.5]).buffer(0)
        (outer if h[3] < 0 else holes).append(poly)
    # brunatne odnogi delty i meander (zbyt malo kontrastu dla klasyfikacji): zdigitalizowane z orto
    P = lambda pts: [(px / (1600 / 560) + 320, -370 - py / (1600 / 560)) for px, py in pts]
    chans = [(9, [(355, 857), (480, 858), (560, 808), (640, 815), (712, 872)]),
             (7, [(712, 872), (650, 925), (628, 1000), (630, 1140)]),
             (9, [(870, 780), (940, 900), (1010, 950), (960, 1012), (925, 1100), (870, 1150), (780, 1205), (690, 1228),
                  (600, 1268), (540, 1325), (475, 1420)]),
             (8, [(1118, 1050), (1108, 1180), (1042, 1310), (1052, 1400), (1100, 1442), (1085, 1512)]),
             (6, [(910, 1130), (890, 1290), (975, 1450)])]
    extra = unary_union([LineString(P(c)).buffer(w / 2, quad_segs=4) for w, c in chans])
    found = unary_union(outer).difference(unary_union(holes)).intersection(area).simplify(0.6)
    return unary_union([found, extra])


def water_geoms():
    rel = {}
    polys, lines = [], []
    for w in V.S:
        t = w['tags']
        if w.get('node'):
            continue
        if w.get('rel'):
            if t.get('natural') == 'water':
                rel.setdefault(w['id'], []).append(w)
        elif t.get('natural') == 'water' and len(w['p']) >= 4 and w['id'] != V.DRY_DITCH:
            polys.append((Polygon(w['p']).buffer(0), 'pond' if w['id'] in (428443285, 371776518) else 'water'))
        elif t.get('waterway') in ('river', 'stream') and t.get('tunnel') is None:
            lines.append((w['id'], t['waterway'], w['p']))
    for rid, ms in rel.items():
        outer = list(polygonize(unary_union([LineString(m['p']) for m in ms if m.get('role') != 'inner'])))
        inner = list(polygonize(unary_union([LineString(m['p']) for m in ms if m.get('role') == 'inner'] or [LineString()])))
        if outer:
            polys.append((unary_union(outer).difference(unary_union(inner)), 'river'))
    big = [p for p, k in polys if p.area > 1e6]
    if big:
        area = unary_union(big + [shapely.box(330, -900, 900, -600)]).intersection(shapely.box(250, -900, 900, -330))
        polys = [(p, k) for p, k in polys if p.area <= 1e6] + [(ortho_water(area), 'lake')]
    return polys, lines


def bridge_gaps(courses, water):
    """tam gdzie poligon rzeki urywa sie lub zweza (mosty, luki w OSM), dopelnia koryto do szerokosci z sasiedztwa."""
    out = []
    shapely.prepare(water)
    for c in courses:
        if c['kind'] != 'river':
            continue
        d = V.densify(c['p'], 1.0)
        g = np.gradient(d, axis=0)
        nr = np.stack([-g[:, 1], g[:, 0]], 1) / (np.linalg.norm(g, axis=1)[:, None] + 1e-9)
        wd = np.zeros(len(d))
        for i, (p, n) in enumerate(zip(d, nr)):
            cut = LineString([p - n * 12, p + n * 12]).intersection(water)
            for q in getattr(cut, 'geoms', [cut]):
                if not q.is_empty and q.distance(shapely.Point(p)) < 0.8:
                    wd[i] = q.length
        usual = ndimage.percentile_filter(wd, 70, 61, mode='nearest')
        usual = np.clip(usual, 5.0, 11.0)
        span = unary_union([LineString(x['p']).buffer(x['width'] / 2 + 9) for x in V.DECKS])
        thin = (wd == 0) | ((wd < usual * 0.85) & shapely.contains_xy(span, d[:, 0], d[:, 1]))
        near = ndimage.binary_dilation(thin, iterations=4)
        lab, k = ndimage.label(near)
        for sl in ndimage.find_objects(lab):
            i0, i1 = sl[0].start, sl[0].stop
            if i1 - i0 >= 2:
                r = float(np.median(usual[i0:i1])) / 2
                out.append(LineString(d[i0:i1]).buffer(r, quad_segs=4))
    return out


def chain_arcs(courses):
    """metry wzdluz cieku, ciagle miedzy kolejnymi way'ami i rosnace z pradem; doplyw konczy sie wartoscia z ujscia."""
    own = [np.r_[0, np.cumsum(np.hypot(*np.diff(c['p'], axis=0).T))] for c in courses]
    riv = [k for k, c in enumerate(courses) if c['kind'] == 'river']
    off = {}
    def offset(k, seen=()):
        if k not in off:
            prev = [j for j in riv if j != k and j not in seen
                    and np.hypot(*(courses[j]['p'][-1] - courses[k]['p'][0])) < 30]
            off[k] = offset(prev[0], seen + (k,)) + own[prev[0]][-1] if prev else 1000.0
        return off[k]
    for k in riv:
        offset(k)
    for k, c in enumerate(courses):
        if k not in off:
            dist = [(np.hypot(*(courses[j]['p'] - c['p'][-1]).T), j) for j in riv]
            d, j = min(((x.min(), j) for x, j in dist), key=lambda t: t[0])
            x = dict((j2, x2) for x2, j2 in dist)[j]
            off[k] = off[j] + own[j][np.argmin(x)] - own[k][-1] if d < 15 else 1000.0
    return [own[k] + off[k] for k in range(len(courses))]


def bank_field(bodies):
    """odleglosc ze znakiem (+ w wodzie) od wygladzonej, lekko falujacej linii brzegowej."""
    U = unary_union([b['geom'] for b in bodies])
    U = U.buffer(1.5, quad_segs=6).buffer(-2.4, quad_segs=6).buffer(0.9, quad_segs=6)
    U = unary_union([U, unary_union([b['geom'] for b in bodies]).difference(U.buffer(1.0))])
    shapely.prepare(U)
    pts = np.vstack([V.densify(np.asarray(r.coords), 0.25) for g in getattr(U, 'geoms', [U]) for r in [g.exterior, *g.interiors]])
    tree = cKDTree(pts)
    g = np.random.default_rng(41).random((256, 256))

    def sd(P):
        d, _ = tree.query(P, workers=-1)
        d = np.where(shapely.contains_xy(U, P[:, 0], P[:, 1]), d, -d)
        noise = ndimage.map_coordinates(g, [(P[:, 1] / 4.5) % 256, (P[:, 0] / 4.5) % 256], order=3, mode='grid-wrap')
        return d + (noise - 0.5) * 0.55
    return sd, tree


def shape_banks(T, lvl, sd_fn, tree, allowed):
    """teren przy wodzie liniowo przechodzi przez poziom lustra, wiec linia wody jest gladka mimo siatki 1 m."""
    rr, cc = np.nonzero(np.isfinite(lvl) | allowed)
    near = tree.query(np.stack([cc - 900.0, 900.0 - rr], 1), distance_upper_bound=4.5, workers=-1)[0] < 4.5
    rr, cc = rr[near], cc[near]
    sd = sd_fn(np.stack([cc - 900.0, 900.0 - rr], 1))
    _, (ir, ic) = ndimage.distance_transform_edt(~np.isfinite(lvl), return_indices=True)
    L = lvl[ir[rr, cc], ic[rr, cc]]
    want = L - 0.36 * sd
    w = np.where(sd >= 0, 1 - np.clip((sd - 1.2) / 1.0, 0, 1), 1 - np.clip((-sd - 1.6) / 1.8, 0, 1))
    w = w * allowed[rr, cc]
    out, field = T.copy(), np.full(T.shape, -9.0)
    cap = 0.3 + 0.55 * np.clip(2.0 - np.abs(sd), 0, 1)   # waly i skarpy zostaja, ksztaltujemy tylko sama linie wody
    out[rr, cc] = T[rr, cc] + np.clip(want - T[rr, cc], -cap, cap) * w
    field[rr, cc] = sd
    return out, field


def isotonic(y):
    """nierosnaca regresja (PAV)."""
    vals, wts = [], []
    for v in y:
        vals.append(v); wts.append(1)
        while len(vals) > 1 and vals[-2] < vals[-1]:
            v2, w2 = vals.pop(), wts.pop()
            v1, w1 = vals.pop(), wts.pop()
            vals.append((v1 * w1 + v2 * w2) / (w1 + w2)); wts.append(w1 + w2)
    return np.repeat(vals, wts)


def build_water(dtm):
    polys, lines = water_geoms()
    frame = shapely.box(-900, -900, 900, 900)
    riv = unary_union([p for p, k in polys])
    courses = []
    for wid, kind, p in lines:
        d = V.densify(p, 2.0)
        d = V.smooth(d, 2.5, 2.0)
        m = (np.abs(d) < 940).all(1)
        if m.sum() < 3:
            continue
        i0, i1 = np.argmax(m), len(m) - np.argmax(m[::-1])
        d = d[i0:i1]
        if kind == 'river':
            widths = []
        inpoly = shapely.contains_xy(riv, d[:, 0], d[:, 1])
        width = 6.0 if kind == 'river' else 2.2
        # poziom: niski percentyl NMT w przekroju
        g = np.gradient(d, axis=0)
        nr = np.stack([-g[:, 1], g[:, 0]], 1) / (np.linalg.norm(g, axis=1)[:, None] + 1e-9)
        sec = np.stack([bil(dtm, *(d + nr * o).T) for o in np.linspace(-width * 0.6, width * 0.6, 7)], 1)
        z = np.percentile(sec, 25, axis=1)
        deck = deck_zone().buffer(8)
        bad = shapely.contains_xy(deck, d[:, 0], d[:, 1])
        if bad.any() and (~bad).any():
            z[bad] = np.interp(np.flatnonzero(bad), np.flatnonzero(~bad), z[~bad])
        # kierunek nurtu wg kierunku way (OSM: z pradem)
        lvl = isotonic(z)
        lvl = ndimage.gaussian_filter1d(lvl, 6, mode='nearest') - 0.04
        courses.append(dict(id=wid, kind=kind, p=d, level=lvl, width=width, inpoly=inpoly))
    # dopasowanie doplywow do rzeki glownej
    main = [c for c in courses if c['kind'] == 'river']
    mt = cKDTree(np.vstack([c['p'] for c in main]))
    ml = np.concatenate([c['level'] for c in main])
    for c in courses:
        if c['kind'] == 'stream':
            d, i = mt.query(c['p'][-1])
            if d < 15:
                c['level'] = np.maximum(c['level'], ml[i])
    # zbiory wody: bufor cieku tam, gdzie nie ma poligonu
    parts = [p for p, k in polys]
    for c in courses:
        buf = LineString(c['p']).buffer(c['width'] / 2 if c['kind'] == 'river' else 1.1, quad_segs=4)
        if c['kind'] == 'river':
            buf = buf.difference(riv.buffer(4))
        parts.append(buf)
    parts += bridge_gaps(courses, unary_union(parts))
    union = unary_union(parts).intersection(frame).buffer(0)
    bodies = [g for g in getattr(union, 'geoms', [union]) if g.area > 6]
    ct = cKDTree(np.vstack([c['p'] for c in courses]))
    cl = np.concatenate([c['level'] for c in courses])
    arcs = chain_arcs(courses)
    arc = np.concatenate(arcs)
    # nurt: w korycie rzeki decyduje os rzeki (nie doplywu), zeby uv.y nie przeskakiwalo
    rt = cKDTree(np.vstack([c['p'] for c in courses if c['kind'] == 'river']))
    r_idx = np.flatnonzero(np.concatenate([np.full(len(c['p']), c['kind'] == 'river') for c in courses]))
    out = []
    smoothed = [g.buffer(0.8).buffer(-0.8).simplify(0.25) for g in bodies]
    for smooth_g in [q for g in smoothed for q in getattr(g, 'geoms', [g]) if q.area > 6]:
        xs = shapely.get_coordinates(smooth_g.boundary.segmentize(2.0))
        dd, ii = ct.query(xs)
        flowing = (dd < 9).mean() > 0.25
        flat = None if flowing else float(np.percentile(bil(dtm, xs[:, 0], xs[:, 1]), 15) - 0.03)
        out.append(dict(geom=smooth_g, flat=flat))

    def level_at(body, pts):
        if body['flat'] is not None:
            return np.full(len(pts), body['flat'])
        d, i = ct.query(pts, k=6)
        w = 1 / (d + 1.0) ** 3
        return (cl[i] * w).sum(1) / w.sum(1)

    def flow_at(body, pts):
        d, i = ct.query(pts)
        dr, ir = rt.query(pts)
        i = np.where(dr < 9, r_idx[ir], i)
        j = np.minimum(i + 1, len(cl) - 1)
        P = ct.data
        t = P[j] - P[np.maximum(i - 1, 0)]
        t /= (np.linalg.norm(t, axis=1)[:, None] + 1e-9)
        rel = pts - P[i]
        v = arc[i] + (rel * t).sum(1)
        side = t[:, 0] * rel[:, 1] - t[:, 1] * rel[:, 0]
        return np.clip(side / 7.0 + 0.5, 0, 1), v, (0.55 if body['flat'] is None else 0.08)

    return out, courses, level_at, flow_at


def carve(T, bodies, level_at):
    """rzezbi koryta, zwraca T, maske wody i poziom wody w wezlach."""
    lvl = np.full((NG, NG), np.nan)
    wm = np.zeros((3600, 3600), bool)
    for b in bodies:
        m = raster(b['geom'], 0.5)
        wm |= m
        x0, n0, x1, n1 = b['geom'].bounds
        c0, c1 = max(int(x0 + 900) - 4, 0), min(int(x1 + 900) + 5, NG)
        r0, r1 = max(int(900 - n1) - 4, 0), min(int(900 - n0) + 5, NG)
        sub = m[max(2 * r0 - 1, 0):2 * r1, max(2 * c0 - 1, 0):2 * c1]
        near = ndimage.binary_dilation(sub, iterations=7)
        rr, cc = np.nonzero(near)
        rows = np.unique(np.clip((rr + max(2 * r0 - 1, 0) + 1) // 2, 0, NG - 1) * NG + np.clip((cc + max(2 * c0 - 1, 0) + 1) // 2, 0, NG - 1))
        r_, c_ = np.divmod(rows, NG)
        lvl[r_, c_] = level_at(b, np.stack([c_ - 900.0, 900.0 - r_], 1))
    dout = node_dist(wm)
    din_h = ndimage.distance_transform_edt(wm) * 0.5
    idx = np.clip(np.arange(NG) * 2, 0, 3599)
    din = din_h[np.ix_(idx, idx)]
    inside = din > 0
    have = np.isfinite(lvl)
    x = np.arange(NG) - 900.0
    X, Nn = np.meshgrid(x, -x)
    noise = ndimage.gaussian_filter(np.random.default_rng(3).standard_normal((NG, NG)), 4) * 7
    dmax = np.clip(0.8 + noise * 0.3, 0.45, 1.15)
    depth = 0.22 + (dmax - 0.22) * np.clip(din / 2.6, 0, 1) ** 0.8
    T = np.where(inside & have, np.minimum(T, lvl - depth), T)
    edge = (~inside) & have & (dout < 1.6)
    T = np.where(edge & (dout < 0.6), np.minimum(np.maximum(T, lvl - 0.12), lvl + 0.35 + 0 * T), T)
    T = np.where(edge & (dout >= 0.6), np.maximum(T, lvl + 0.07), T)
    return T, wm, lvl, din


# ----------------------------------------------------------------
def build():
    os.makedirs(CACHE, exist_ok=True)
    dtm = load_dtm()
    surf, car, bunion = V.build_surfaces()
    prof = solve_profiles(dtm)
    areas = unary_union([surf['plaza'], surf['walk'], surf['concrete_ground'], surf['paving'], V.RYNEK])
    D = design_field(dtm, prof, areas)

    car_m = raster(car, 0.5)
    walk_m = raster(unary_union([surf['walk'], surf['walk_red'], surf['plaza']]), 0.5)
    dc = node_dist(car_m)
    dw = node_dist(walk_m)
    d_any = np.minimum(dc, dw)
    deck = shapely_nodes(deck_zone())

    T = dtm.copy()
    # pobocza: plynne przejscie do NMT
    sh = np.clip(np.abs(D - 0.04 - dtm) / 0.33, 1.4, 6.0)
    t = np.clip((d_any - 1.45) / sh, 0, 1)
    t = t * t * (3 - 2 * t)
    # obok przesla (bocznie) nie usypujemy skarp: tam zostaje dolina z NMT
    beside = shapely_nodes(unary_union([LineString(d['p']).buffer(d['width'] / 2 + 8, cap_style='flat') for d in V.DECKS]))
    near = (d_any < 8) & ~deck & ~beside
    T = np.where(near, (D - 0.035) * (1 - t) + dtm * t, T)
    # wnetrze jezdni glebiej, wnetrze chodnika wyzej
    din_car = node_dist(~car_m)
    T = np.where((din_car > 0.7) & ~deck & ~beside, D - 0.05, T)
    T = np.where((dw == 0) & (dc > 1.45) & ~deck & ~beside, D + 0.055, T)

    T = np.where(deck, np.minimum(under_decks(dtm), D - 0.06), T)
    bodies, courses, level_at, flow_at = build_water(dtm)
    keep = (d_any < 1.5)
    T2, wm, lvl, din = carve(T, bodies, level_at)
    T = np.where(keep & ~deck & ~beside, T, T2)

    # dno pod woda wzdluz calej osi cieku (poza przepustami pod jezdnia)
    axis = shapely_nodes(unary_union([LineString(c['p']) for c in courses]).buffer(0.9))
    T = np.where(axis & np.isfinite(lvl) & ~((d_any < 1.5) & ~deck), np.minimum(T, lvl - 0.15), T)
    # pod przeslami brzegi schodza lagodnie od wody do przyczolkow, bez walu ziemi wokol filara
    if np.isfinite(lvl).any():
        _, (ir, ic) = ndimage.distance_transform_edt(~np.isfinite(lvl), return_indices=True)
        bank = lvl[ir, ic] + 0.1 + np.maximum(node_dist(wm) - 0.8, 0) * 0.35
        span = shapely_nodes(unary_union([LineString(d['p']).buffer(d['width'] / 2 + 3.5, cap_style='flat') for d in V.DECKS])) & deck
        T = np.where(span & (din == 0), np.minimum(T, bank), T)

    sd_fn, sd_tree = bank_field(bodies)
    T, sd = shape_banks(T, lvl, sd_fn, sd_tree, ~((d_any < 1.5) & ~deck))
    if np.isfinite(lvl).any():          # w nurcie (i na osi cieku) dno zawsze pod lustrem
        _, (ir, ic) = ndimage.distance_transform_edt(~np.isfinite(lvl), return_indices=True)
        deep = ((sd > 0.7) | (axis & (sd > -1.0))) & ~((d_any < 1.5) & ~deck)
        T = np.where(deep, np.minimum(T, lvl[ir, ic] - 0.16), T)

    hb = np.clip(np.round((T + 10) * 1000), 0, 65535).astype('<u2')
    # Podole 10: budynki sa dopasowane do tych wysokosci, nie wolno ich zmieniac
    lock = np.load(f'{ROOT}/tools/world_lock_podole.npz')
    r0, c0, h = int(lock['r0']), int(lock['c0']), lock['h']
    hb[r0:r0 + h.shape[0], c0:c0 + h.shape[1]] = h
    flatten(hb, bunion)
    os.makedirs(OUT, exist_ok=True)
    hb.tofile(f'{OUT}/height.bin.tmp')
    os.replace(f'{OUT}/height.bin.tmp', f'{OUT}/height.bin')
    T = hb.astype(np.float64) / 1000 - 10
    np.savez_compressed(f'{CACHE}/terrain.npz', T=T.astype(np.float32), D=D.astype(np.float32),
                        dtm=dtm.astype(np.float32), lvl=lvl.astype(np.float32))
    far(dtm)
    return dict(dtm=dtm, T=T, D=D, surf=surf, car=car, bunion=bunion, prof=prof, bodies=bodies, courses=courses,
                level_at=level_at, flow_at=flow_at, sd=sd, sd_fn=sd_fn)


# mounds the elevation model has and the street photos do not: polygon [x, n], level on the street side -> far side
FLATTEN = [dict(p=[(-24, 99), (-9, 105), (-7, 114), (-17, 121), (-23, 115)], street=((-7, 114), (-17, 121)), h=(4.75, 4.85), soft=3.0)]


def flatten(hb, buildings):
    """lower (never raise) the ground inside FLATTEN with soft edges; carriageways and the ground under buildings stay"""
    from shapely.geometry import Point, Polygon
    import shapely
    roads = unary_union([r['line'].buffer(r['w'] / 2 + 0.6) for r in V.ROADS])
    for f in FLATTEN:
        P, E = Polygon(f['p']), LineString(f['street'])
        keep = roads if buildings is None else unary_union([roads, buildings.buffer(0.3)])
        x0, n0, x1, n1 = P.buffer(f['soft']).bounds
        X, N = np.meshgrid(np.arange(math.floor(x0), math.ceil(x1) + 1), np.arange(math.floor(n0), math.ceil(n1) + 1))
        pts = shapely.points(X.ravel(), N.ravel())
        depth = max(E.distance(Point(q)) for q in f['p'])
        want = f['h'][0] + (f['h'][1] - f['h'][0]) * np.clip(shapely.distance(pts, E) / depth, 0, 1)
        w = np.clip(1 - shapely.distance(pts, P) / f['soft'], 0, 1)
        w = w * w * (3 - 2 * w) * np.clip(shapely.distance(pts, keep) / 1.0, 0, 1)
        r, c = (900 - N.ravel()).astype(int), (X.ravel() + 900).astype(int)
        h = hb[r, c] / 1000 - 10
        hb[r, c] = np.round((h + (np.minimum(h, want) - h) * w + 10) * 1000).astype('<u2')


def far(dtm):
    c = np.arange(801) * 10.0 - 4000
    X, Nn = np.meshgrid(c, -c)
    p = f'{BUILD}/dtm_far.npy'
    if os.path.exists(p):
        a = np.load(p).astype(np.float64)
        a = np.nan_to_num(a, nan=float(np.nanmedian(a)))
        if a.shape != (801, 801):
            a = ndimage.zoom(a, (801 / a.shape[0], 801 / a.shape[1]), order=1)
        F = a
    else:
        print('UWAGA: brak dtm_far.npy, far.bin z ekstrapolacji brzegu NMT')
        r, cc = rc(X, Nn)
        F = ndimage.map_coordinates(ndimage.gaussian_filter(dtm, 20), [r, cc], order=1, mode='nearest')
    # w obszarze szczegolowym zgodnosc z NMT
    r, cc = rc(X, Nn)
    inner = ndimage.map_coordinates(ndimage.gaussian_filter(dtm, 4), [r, cc], order=1, mode='nearest')
    edge = np.maximum(np.abs(X), np.abs(Nn))
    w = np.clip((940 - edge) / 40, 0, 1)
    F = F * (1 - w) + inner * w
    np.clip(np.round((F + 100) * 100), 0, 65535).astype('<u2').tofile(f'{OUT}/far.bin')


if __name__ == '__main__':
    import time
    t0 = time.time()
    r = build()
    print('czas', time.time() - t0)
    print('T', r['T'].min(), r['T'].max())
    for c in r['courses']:
        print(c['id'], c['kind'], len(c['p']), c['p'][0].round(), c['p'][-1].round(), c['level'][[0, len(c['level']) // 2, -1]].round(2))
    for b in r['bodies']:
        print('body', round(b['geom'].area), b['flat'], np.round(b['geom'].representative_point().coords[0]))
    for d in V.DECKS:
        i = [k for k, x in enumerate(V.ROADS) if x['id'] == d['road']][0]
        h = r['prof'][i]
        print(d['name'], h[0].round(2), h[len(h) // 2].round(2), h[-1].round(2), len(h))

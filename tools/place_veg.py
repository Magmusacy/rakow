"""Drzewa, krzewy, runo: korony z LiDAR (ndsm05+cls05 jesli sa, inaczej NMPT-NMT + zielen z ortofoto),
gatunek z kontekstu; zapis game/world/veg.{json,bin} i data/build/colliders_veg.json."""
import json, math, os, sys
import numpy as np
import shapely
from shapely.geometry import Polygon, Point, LineString
from scipy import ndimage as ndi
from skimage.segmentation import watershed
from place_common import *

rng = np.random.default_rng(7)
MAN = jload('game/assets/veg/manifest.json')['species']
BUDGET = 8000
FILL = 600

# ---------------------------------------------------------------- korony
def canopy():
    """(wysokosc roslinnosci, piksele na metr, zrodlo)"""
    if os.path.exists(f'{B}/ndsm05.npy') and os.path.exists(f'{B}/cls05.npy'):
        a = np.load(f'{B}/ndsm05.npy').astype(np.float32); c = np.load(f'{B}/cls05.npy')
        a[~np.isin(c, (3, 4, 5))] = 0
        return a, 2, 'lidar ndsm05/cls05'
    if os.path.exists(f'{B}/lidar.npz'):
        L = np.load(f'{B}/lidar.npz'); x, n, h, c = L['x'], L['n'], L['h'], L['cls']
        m = (c >= 3) & (c <= 5) & (np.abs(x) < 900) & (np.abs(n) < 900)
        x, n, h = x[m], n[m], h[m]
        a = np.zeros((3600, 3600), np.float32)
        np.maximum.at(a, (np.clip(((900 - n) * 2).astype(int), 0, 3599), np.clip(((x + 900) * 2).astype(int), 0, 3599)),
                      (h - ground(x, n, DTM)).astype(np.float32))
        return a, 2, 'lidar.npz klasy 3-5'
    a = (np.load(f'{B}/nmpt.npy') - DTM)[:1800, :1800].astype(np.float32)
    a = np.clip(a, 0, 40)
    return a, 1, 'NMPT-NMT 1 m'

A, PPM, SRC = canopy()
N = A.shape[0]
print('zrodlo koron:', SRC)

def rc_xy(r, c):
    return -900 + (c + .5) / PPM, 900 - (r + .5) / PPM

def raster_polys(polys, buf):
    from PIL import ImageDraw
    im = Image.new('L', (N, N), 0); d = ImageDraw.Draw(im)
    for p in polys:
        q = p.buffer(buf)
        for g in getattr(q, 'geoms', [q]):
            d.polygon([((x + 900) * PPM, (900 - n) * PPM) for x, n in g.exterior.coords], fill=1)
    return np.array(im, bool)

mask_b = raster_polys(BUILDINGS, 1.6 if PPM == 1 else 0.8)
A[mask_b] = 0
thr = 0.8 if PPM == 2 else 1.3
if PPM == 1:
    # bez klasyfikacji: odsiej auta, dachy spoza ewidencji i przewody po kolorze ortofoto
    rr, cc = np.nonzero(A > thr)
    xs, ns = rc_xy(rr, cc)
    rgb = orto_rgb(xs, ns)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    green = (g - r > 3) & (g - b > -16) & (g < 215)
    A[rr[~green], cc[~green]] = 0
    op = ndi.binary_opening(A > thr, iterations=1)
    A[~(op | (A > 5))] = 0

S = ndi.gaussian_filter(A, 0.6 * PPM)
peaks = np.zeros(A.shape, bool)
for lo, hi, diam in ((thr, 3, 2.5), (3, 8, 3.5), (8, 16, 4.5), (16, 99, 5.5)):
    k = int(round(diam * PPM)) | 1
    yy, xx = np.mgrid[-(k // 2):k // 2 + 1, -(k // 2):k // 2 + 1]
    fp = xx * xx + yy * yy <= (k / 2) ** 2
    peaks |= (S >= ndi.maximum_filter(S, footprint=fp)) & (S >= lo) & (S < hi)
markers, nm = ndi.label(peaks)
labels = watershed(-S, markers, mask=A > thr * .8)
idx = np.arange(1, labels.max() + 1)
area = np.bincount(labels.ravel(), minlength=nm + 1)[1:len(idx) + 1] / PPM ** 2
hmax = ndi.maximum(A, labels, idx)
pos = np.array(ndi.maximum_position(S, labels, idx))
ok = (area >= 1.0) & (hmax >= thr)
px, pn = rc_xy(pos[ok, 0].astype(float), pos[ok, 1].astype(float))
ph = hmax[ok].astype(float); pr = np.sqrt(area[ok] / math.pi)
px = px + rng.uniform(-.25, .25, len(px)); pn = pn + rng.uniform(-.25, .25, len(pn))
print('wykryte korony:', len(px))

# ---------------------------------------------------------------- kontekst
def bd(name):
    out = []
    for f in jload(f'data/build/bdot/{name}.geojson')['features']:
        out.append((shape(f['geometry']).buffer(0), f['properties']))
    return out

FOREST = np.zeros((1800, 1800), np.uint8)      # 1 iglasty, 2 lisciasty, 3 mieszany
from PIL import ImageDraw
_im = Image.new('L', (1800, 1800), 0); _d = ImageDraw.Draw(_im)
for g, p in bd('PTLZ_A'):
    code = {'iglasty': 1, 'liściasty': 2}.get(p.get('kategoria'), 3)
    for q in getattr(g, 'geoms', [g]):
        if q.is_empty: continue
        _d.polygon([(x + 900, 900 - n) for x, n in q.exterior.coords], fill=code)
        for h in q.interiors:
            _d.polygon([(x + 900, 900 - n) for x, n in h.coords], fill=0)
FOREST = np.array(_im)
FOREST_EDGE_D = ndi.distance_transform_edt(FOREST > 0)

riv = np.zeros((1800, 1800), bool)
_im = Image.new('L', (1800, 1800), 0); _d = ImageDraw.Draw(_im)
for r in MAP['rivers']:
    if r.get('kind') in ('river', 'stream'):
        _d.line([(q[0] + 900, 900 - q[1]) for q in r['p']], fill=1, width=max(1, int(r.get('w', 3))))
riv = np.array(_im, bool)
RIVER_D = ndi.distance_transform_edt(~riv)

small = np.zeros((1800, 1800), bool)
_im = Image.new('L', (1800, 1800), 0); _d = ImageDraw.Draw(_im)
for g in BUILDINGS:
    for q in getattr(g, 'geoms', [g]):
        _d.polygon([(x + 900, 900 - n) for x, n in q.exterior.coords], fill=1)
bmask1 = np.array(_im, bool)
BUILD_D = ndi.distance_transform_edt(~bmask1)
road1 = np.isin(SURF, (1, 2, 3, 7))
ACCESS_D = ndi.distance_transform_edt(~(road1 | bmask1))

def at(a, x, n):
    return a[np.clip((900 - np.asarray(n)).astype(int), 0, 1799), np.clip((np.asarray(x) + 900).astype(int), 0, 1799)]

PRECINCT = None
for w in jload('data/raw/osm.json')['elements']:
    if w.get('id') == 292470315:
        break
sys_path_lib = None
def osm_local(wid):
    """wielokat OSM w ukladzie lokalnym (przez te sama projekcje co blender/lib.py)."""
    from world_common import osm
    for w in osm():
        if w.get('id') == wid and not w.get('node') and not w.get('rel'):
            return Polygon(w['p'])
sys.path.insert(0, os.path.dirname(__file__))
PRECINCT = osm_local(292470315) or Point(-105, 185).buffer(38)

# miejsca zajete przez mala architekture rynku (blender/landmarks_rynek.py)
KEEP_OUT = [LineString([(60, 221), (105, 177)]).buffer(5.5), Point(38.3, 192.3).buffer(7.5),
            Point(78.9, 182.6).buffer(4.5), Point(35, 148).buffer(7)]
for d in MAP.get('decks', []):
    KEEP_OUT.append(Polygon(d['poly']).buffer(2))
KEEP = unary_union(KEEP_OUT)
PLATE = Polygon([(-40 + x / 7, 290 - y / 7) for x, y in
                 [(590, 388), (690, 372), (1108, 800), (1140, 862), (1132, 905), (1100, 950), (1068, 972), (880, 922),
                  (728, 934), (622, 918), (590, 890), (468, 838), (346, 862), (332, 766), (446, 716), (556, 590), (600, 446)]])

# ---------------------------------------------------------------- gatunki
def variants(sp):
    return [(sp, k, v) for k, v in MAN[sp]['variants'].items()]

W = {  # waga gatunku w kontekscie
    'conifer': dict(pine=10, birch=1, spruce=.6),
    'broad':   dict(alder=2, birch=3, lime=1, maple=1, robinia=.6, poplar=.3, pine=1, lilac=1),
    'mixed':   dict(pine=5, birch=3, alder=1, maple=.5, spruce=.6, lilac=.5),
    'flood':   dict(alder=5, willow=1.6, osier=4, poplar=.7, birch=1.2, robinia=.5, lilac=1.2),
    'park':    dict(lime=5, maple=3, robinia=2, birch=.7, spruce=.3, lilac=.3),
    'church':  dict(spruce=5, lime=3, maple=2, bluespruce=1, thuja=.4, lilac=.5),
    'garden':  dict(apple=4, cherry=3, walnut=1.3, spruce=1.2, bluespruce=.7, thuja=1.6, juniper=.6, birch=.7,
                    lilac=2.5, lime=.35, maple=.35, boxball=.6),
    'open':    dict(birch=3, pine=2.5, willow=.5, lime=.8, robinia=.8, alder=1, poplar=.3, apple=.6, cherry=.4,
                    lilac=1.5, osier=.7),
}
SHRUBS = {'lilac', 'osier', 'boxball', 'juniper', 'thuja', 'forsythia'}

def choose(ctx, h, r, dark):
    cand, wt = [], []
    for sp, w in W[ctx].items():
        for spn, vn, v in variants(sp):
            s = h / v['height']
            if not (0.38 <= s <= 1.35) or (h < 2.8 and sp not in SHRUBS):
                continue
            if vn == 'young' and h > 11: continue
            if sp == 'pine' and vn != 'young' and h < 10: continue
            f = w / len(MAN[sp]['variants']) * math.exp(-(math.log(s) / .38) ** 2)
            asp = r / max(h, 1)
            if sp in ('poplar', 'thuja', 'spruce'): f *= 2.0 if asp < .16 else .7 if asp > .3 else 1
            if sp in ('spruce', 'pine', 'bluespruce', 'thuja', 'juniper'): f *= 1.5 if dark else .7
            cand.append((sp, vn, s)); wt.append(f)
    if not cand:
        sp = 'lilac' if h < 6 else {'conifer': 'pine', 'mixed': 'pine', 'flood': 'alder', 'garden': 'spruce'}.get(ctx, 'birch')
        vn, v = next(iter(MAN[sp]['variants'].items()))
        return sp, vn, float(np.clip(h / v['height'], .25, 1.35))
    wt = np.array(wt); i = rng.choice(len(cand), p=wt / wt.sum())
    return cand[i]

def context(x, n):
    p = Point(x, n)
    if PRECINCT.buffer(6).contains(p): return 'church'
    if math.hypot(x - 64, n - 178) < 72: return 'park'
    f = int(at(FOREST, x, n))
    if (at(RIVER_D, x, n) < 70 or at(RIVER_D, x, n) < 100 and f != 1) and at(BUILD_D, x, n) > 12: return 'flood'
    if at(BUILD_D, x, n) < 24: return 'garden'
    if f: return {1: 'conifer', 2: 'broad', 3: 'mixed'}[f]
    return 'open'

FENCES = jload('tools/place_fences.json') if os.path.exists(f'{ROOT}/tools/place_fences.json') else {'runs': [], 'gates': []}
FTREE = shapely.STRtree([LineString(r['p']) for r in FENCES['runs']] + [LineString([g['a'], g['b']]) for g in FENCES['gates']])

def clear_ok(x, n, rad, tree):
    """czy wolno posadzic: poza budynkiem, droga, woda, trasa wyjazdu, strefa Podole 10."""
    if abs(x) > 899 or abs(n) > 899: return False
    p = Point(x, n)
    if PODOLE_ZONE.contains(p) or KEEP.contains(p): return False
    if len(FTREE.query(p, predicate='dwithin', distance=.45 if tree else .35 + rad * .3)): return False
    if ROUTE.distance(p) < 2.6 + (0 if tree else rad * .7): return False
    if near_building(x, n, .7 if tree else max(.5, rad * .65)): return False
    s = int(surf(x, n))
    if s in (1, 2, 3, 6, 7): return False
    if road_clear(x, n, foot=True) < (.7 if tree else max(.5, rad * .75)): return False
    if PLATE.contains(p): return False
    return True

# ---------------------------------------------------------------- wybor w budzecie
rgb = orto_rgb(px, pn)
dark = rgb.mean(1) < 82
access = at(ACCESS_D, px, pn); edge = at(FOREST_EDGE_D, px, pn); forest = at(FOREST, px, pn)
dpod = np.hypot(px - 23, pn + 21); dtown = np.hypot(px - 0, pn - 80)

def spacing(i, k):
    a, e, f = access[i], edge[i], forest[i]
    if f:
        s = 4.6 if e < 9 and a < 140 else 5.2 if a < 14 else 7.5 if (a < 40 or e < 9) else 11.5
    else:
        s = 2.6 if a < 30 else 4.0 if a < 90 else 6.5
    if dpod[i] < 170: s *= .72
    elif dtown[i] > 520: s *= 1.25
    if ph[i] < 3: s *= .85
    return s * (k if (dpod[i] > 170) else max(1, k * .75))

valid = np.zeros(len(px), bool)
for i in range(len(px)):
    valid[i] = clear_ok(px[i], pn[i], min(pr[i], 2.0), ph[i] >= 3.2)
print('po wykluczeniach:', int(valid.sum()))
# runo niskie (<2 m) daleko od ludzi nie jest warte instancji
valid &= ~((ph < 2.0) & ((access > 45) | (forest > 0) & (access > 12)))
order = np.argsort(-(ph + rng.uniform(0, 3, len(ph)) - access * .02 - dpod * .004))
order = order[valid[order]]

def select(k):
    grid, sel = {}, []
    for i in order:
        s = spacing(i, k)
        gx, gn = int(px[i] // 6), int(pn[i] // 6); R = int(s // 6) + 1
        hit = False
        for a in range(gx - R, gx + R + 1):
            for b in range(gn - R, gn + R + 1):
                for j in grid.get((a, b), ()):
                    ss = s * (.75 if ph[i] < ph[j] * .5 else 1)
                    if (px[i] - px[j]) ** 2 + (pn[i] - pn[j]) ** 2 < ss * ss:
                        hit = True; break
                if hit: break
            if hit: break
        if not hit:
            grid.setdefault((gx, gn), []).append(i); sel.append(i)
    return sel

lo, hi = .4, 3.0
for _ in range(9):
    mid = (lo + hi) / 2
    sel = select(mid)
    if len(sel) > BUDGET: lo = mid
    else: hi = mid
sel = select(hi)
print('wybrane:', len(sel), 'mnoznik odstepu %.2f' % hi)

items = []   # (species, variant, x, n, scale, rot, kind)
def add(sp, vn, x, n, s, rot=None, src='lidar'):
    items.append((sp, vn, float(x), float(n), float(s), float(rng.uniform(0, 6.283) if rot is None else rot), src))

for i in sel:
    x, n = px[i], pn[i]
    ctx = context(x, n)
    sp, vn, s = choose(ctx, float(ph[i]), float(pr[i]), bool(dark[i]))
    v = MAN[sp]['variants'][vn]
    rad = v['maxRadius'] * s
    if sp in SHRUBS and not clear_ok(x, n, rad, False):
        s2 = s * .6
        if not clear_ok(x, n, v['maxRadius'] * s2, False): continue
        s = s2
    add(sp, vn, x, n, s)
# samotna lipa w kwietniku na rynku (landmarks_rynek)
add('lime', 'a', 78.9, 182.6, 10.0 / MAN['lime']['variants']['a']['height'], src='ref')

# ---------------------------------------------------------------- dogeszczenie zarosli (korona jest w LiDAR, a brak rosliny)
def fill_scrub():
    cov = Image.new('L', (1800, 1800), 0); d = ImageDraw.Draw(cov)
    for sp, vn, x, n, sc, rot, src in items:
        R = max(1.0, MAN[sp]['variants'][vn]['maxRadius'] * sc * .65)
        d.ellipse((x + 900 - R, 900 - n - R, x + 900 + R, 900 - n + R), fill=1)
    cov = np.array(cov, bool)
    A1 = A if PPM == 1 else A.reshape(1800, 2, 1800, 2).max((1, 3))
    rr, cc = np.nonzero((A1 > 1.6) & ~cov & (FOREST != 1))
    x = cc - 900 + .5; n = 900 - rr - .5
    keyv = np.hypot(x - 10, n + 60) - 60 * (RIVER_D[rr, cc] < 60) - 40 * (ACCESS_D[rr, cc] < 25) + rng.uniform(0, 60, len(rr))
    taken, added = {}, 0
    for i in np.argsort(keyv):
        if added >= FILL: break
        h = float(A1[rr[i], cc[i]]); gx, gn = int(x[i] // 4), int(n[i] // 4)
        if any((x[i] - a) ** 2 + (n[i] - b) ** 2 < 14 for u in (-1, 0, 1) for v in (-1, 0, 1) for a, b in taken.get((gx + u, gn + v), ())):
            continue
        if h > 7: sp, vn = ('alder', 'b') if RIVER_D[rr[i], cc[i]] < 85 else ('birch', 'b')
        elif RIVER_D[rr[i], cc[i]] < 85: sp, vn = ('osier', 'a') if h > 4 else ('osier', 'b') if rng.random() < .6 else ('lilac', 'b')
        else: sp, vn = ('lilac', 'a' if h > 4 else 'b')
        sc = float(np.clip(h / MAN[sp]['variants'][vn]['height'], .4, 1.2))
        if not clear_ok(x[i], n[i], MAN[sp]['variants'][vn]['maxRadius'] * sc, sp == 'alder' or sp == 'birch'): continue
        add(sp, vn, x[i], n[i], sc, src='fill'); taken.setdefault((gx, gn), []).append((x[i], n[i])); added += 1
    print('dogeszczone', added)
fill_scrub()

# ---------------------------------------------------------------- nadpisania wg zdjec (uwagi krytyka)
def drop(pred):
    items[:] = [i for i in items if not pred(i)]

def hgt(i):
    return MAN[i[0]]['variants'][i[1]]['height'] * i[4]

def put(sp, vn, x, n, h, src='ref'):
    add(sp, vn, x, n, h / MAN[sp]['variants'][vn]['height'], src=src)

def near_pt(i, x, n, r):
    return math.hypot(i[2] - x, i[3] - n) < r

# ---------------------------------------------------------------- zwarte lasy (LiDAR: klasy 3-5, >5 m)
import cv2
from scipy.spatial import cKDTree
FOREST_MAX, HORIZON_MAX = 12600, 7000
A1 = (A if PPM == 1 else A.reshape(1800, 2, 1800, 2).max((1, 3))).astype(np.float32)
frac = cv2.boxFilter((A1 > 5).astype(np.float32), -1, (13, 13))
closed = cv2.morphologyEx((frac > .55).astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
# pinie przeswiecaja w LiDAR: dolaczamy miejsca ciemnozielone na orto z czesciowa korona
_far = np.asarray(Image.open(f'{ROOT}/game/world/orto_far.jpg').convert('RGB')).astype(np.int16)
_dark = (_far[..., 1] - _far[..., 2] > 5) & (_far[..., 1] > _far[..., 0]) & (_far[..., 1] < 100) & (_far[..., 0] < 80)
_k = _far.shape[0] / 8000.0
_ix = ((np.arange(1800) - 900 + .5 + 4000) * _k).astype(int); _iy = ((4000 - (900 - np.arange(1800) - .5)) * _k).astype(int)
dark1 = _dark[_iy][:, _ix].astype(np.uint8)
closed |= ((dark1 > 0) & (frac > .3)).astype(np.uint8)
closed = cv2.morphologyEx(closed, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
closed[(BUILD_D < 18) | road1 | (SURF == 6)] = 0
inner = cv2.erode(closed, np.ones((11, 11), np.uint8))
tall = cv2.dilate(A1, np.ones((7, 7), np.uint8))

class Grid:
    def __init__(self):
        self.g = {}
        for i in items:
            if MAN[i[0]]['kind'] == 'tree' and hgt(i) > 5: self.add(i[2], i[3])
    def add(self, x, n): self.g.setdefault((int(x // 12), int(n // 12)), []).append((x, n))
    def free(self, x, n, r):
        gx, gn = int(x // 12), int(n // 12)
        return not any((x - a) ** 2 + (n - b) ** 2 < r * r for u in (-1, 0, 1) for v in (-1, 0, 1) for a, b in self.g.get((gx + u, gn + v), ()))

def forest_tree(x, n, h, dk):
    r = at(RIVER_D, x, n)
    u = rng.random()
    if r < 70: sp, vn = (('alder', 'a'), ('alder', 'b'), ('birch', 'a'))[rng.integers(3)]
    elif h < 10: sp, vn = 'pine', 'young'
    elif u < .45: sp, vn = 'pine', ('a', 'b')[rng.integers(2)]
    elif u < .65: sp, vn = 'spruce', 'a'
    elif u < .9: sp, vn = 'alder', 'b'
    else: sp, vn = 'birch', ('a', 'b')[rng.integers(2)]
    put(sp, vn, x, n, float(np.clip(h * rng.uniform(.95, 1.12), 7, 25)), src='forest')

def jitter_points(mask, step):
    xs, ns = np.meshgrid(np.arange(-897, 897, step), np.arange(-897, 897, step * .87))
    xs = xs + (np.arange(xs.shape[0]) % 2)[:, None] * step / 2
    xs = (xs + rng.uniform(-.28, .28, xs.shape) * step).ravel(); ns = (ns + rng.uniform(-.28, .28, ns.shape) * step).ravel()
    m = at(mask, xs, ns) > 0
    return xs[m], ns[m]

def fill_closed():
    grid = Grid(); added = 0
    passes = [(closed & (1 - inner), 6.0, 4.6), (inner, 9.6, 7.0)]
    cands = []
    for mask, step, rmin in passes:
        xs, ns = jitter_points(mask, step)
        cands.append((xs, ns, rmin))
    # budzet: najpierw skraj lasu i to, co widac z wioski
    merged = [(x, n, rmin, math.hypot(x, n) * (.55 if rmin < 5 else 1.0) + rng.uniform(0, 90)) for xs, ns, rmin in cands for x, n in zip(xs, ns)]
    for x, n, rmin, _ in sorted(merged, key=lambda t: t[3]):
        if added >= FOREST_MAX: break
        if not grid.free(x, n, rmin) or not clear_ok(x, n, 1.5, True): continue
        forest_tree(x, n, float(at(tall, x, n)), 0); grid.add(x, n); added += 1
    print('kandydatow', len(merged))
    print('las zwarty', added, 'ha', round(float(closed.sum()) / 1e4, 1))
fill_closed()

# ---------------------------------------------------------------- lasy z BDOT10k (PTLZ_A): domkniety okap i sciana lasu
def fill_bdot():
    grid = Grid(); low = Grid.__new__(Grid); low.g = {}
    water_ = (SURF == 6); added = edge_n = 0
    wood = ((FOREST > 0) & (BUILD_D > 14) & ~road1 & ~water_).astype(np.uint8)
    gx, gn = np.meshgrid(np.arange(1800) - 899.5, 899.5 - np.arange(1800))
    for cx, cn in ((3, -8), (60, 30)):     # przy Podolu i rynku bez dogeszczania: koszt klatki
        wood[np.hypot(gx - cx, gn - cn) < 128] = 0
    band = wood & (FOREST_EDGE_D <= 22)
    for mask, step, rmin in ((band, 5.2, 3.9), (wood & (1 - band), 8.0, 5.8)):
        for x, n in zip(*jitter_points(mask, step)):
            if not grid.free(x, n, rmin) or not clear_ok(x, n, 1.2, True): continue
            h = float(at(tall, x, n)); code = int(at(FOREST, x, n)); u = rng.random(); edge = at(FOREST_EDGE_D, x, n)
            if h < 5: h = float(rng.uniform(4, 9))              # mlodnik albo luka w LiDAR
            else: h = float(np.clip(h * rng.uniform(.9, 1.1), 8, 23))
            broad = {1: .12, 2: .85, 3: .4}[code] + (.2 if edge < 9 else 0)
            if at(RIVER_D, x, n) < 70 or u < broad: sp, vn = (('alder', 'a'), ('alder', 'b'), ('birch', 'a'), ('maple', 'a'))[rng.choice(4, p=(.28, .4, .2, .12))]
            elif h < 10: sp, vn = 'pine', 'young'
            elif edge < 9 or rng.random() < .3: sp, vn = 'spruce', 'a'        # skraj: korony do ziemi
            else: sp, vn = 'pine', ('a', 'b')[rng.integers(2)]
            if sp == 'maple': h = min(h, 13)
            put(sp, vn, x, n, h, src='forest'); grid.add(x, n); added += 1
    # podszyt i krzewy okrajkowe
    for x, n in zip(*jitter_points(wood & (FOREST_EDGE_D <= 9), 4.2)):
        if at(ACCESS_D, x, n) > 160 or not low.free(x, n, 2.4) or not clear_ok(x, n, 1.0, False): continue
        u = rng.random()
        if u < .55: put('spruce', 'a', x, n, float(rng.uniform(2.2, 5.0)), src='edge')
        elif u < .75: put('pine', 'young', x, n, float(rng.uniform(2.5, 5.5)), src='edge')
        else: put('osier', 'b', x, n, float(rng.uniform(1.6, 3.0)), src='edge')
        low.add(x, n); edge_n += 1
    print('las BDOT: drzewa', added, 'skraj/podszyt', edge_n)
fill_bdot()

# ---------------------------------------------------------------- nadpisania (po lasach)
# rynek: rzedy malych kulistych drzew w kwadratowych donicach (orto) - pozycje wspolne z place_props
from market import MARKET_TREES, ISLAND
for x, n in MARKET_TREES:
    drop(lambda i: near_pt(i, x, n, 3.2))
    put('maple', 'a', x, n, float(rng.uniform(4.3, 5.2)), src='market')
# wyspa drzew: lipy i niskie strzyzone zywoploty po obwodzie
isl = Polygon(ISLAND)
items[:] = [('lime', 'a', i[2], i[3], max(8.0, min(14.0, hgt(i))) / MAN['lime']['variants']['a']['height'], i[5], i[6])
            if isl.contains(Point(i[2], i[3])) and MAN[i[0]]['kind'] == 'tree' and hgt(i) > 5 else i for i in items]
ring = LineString(list(isl.buffer(-1.0).exterior.coords))
hh = MAN['hedge']['variants']['a']['height']
for d in np.arange(0, ring.length, 1.0):
    c, e = ring.interpolate(d), ring.interpolate(min(ring.length, d + .5))
    if Point(35, 148).distance(c) < 8 or Point(112, 151).distance(c) < 3 or road_clear(c.x, c.y, foot=False) < .4 or (int(d / 14) % 4 == 3):
        continue
    items.append(('hedge', 'a', float(c.x), float(c.y), float(.8 / hh), float(math.atan2(e.y - c.y, e.x - c.x)), 'hedge'))

# Koscielna: rzad mlodych tui na trawniku; bez swierka na pasie zieleni i rzedu przy murze
a_, b_ = np.array((-51.5, 226.0)), np.array((-59.5, 204.0))
row = LineString([a_, b_])
drop(lambda i: row.distance(Point(i[2], i[3])) < 3.5 and MAN[i[0]]['kind'] == 'tree')
for u in np.linspace(0, 1, 15):
    q = a_ + (b_ - a_) * u
    put('thuja', 'a', q[0], q[1], float(rng.uniform(1.6, 2.1)))
drop(lambda i: near_pt(i, -63.6, 196.5, 4))
wallband = LineString([(-96, 135), (-85.4, 170)])
drop(lambda i: i[0] in ('spruce', 'bluespruce') and wallband.distance(Point(i[2], i[3])) < 7)
put('spruce', 'a', -84.8, 174.5, 10.5)
# widok z (-150,130) na kosciol: na orto sa tu drzewa lisciaste, a przy placu pusto
drop(lambda i: near_pt(i, -147.1, 137.1, 4) or near_pt(i, -151.8, 147.5, 4) or (near_pt(i, -150, 130, 9) and MAN[i[0]]['kind'] == 'tree'))
items[:] = [('alder', 'a', i[2], i[3], 13.0 / MAN['alder']['variants']['a']['height'], i[5], i[6])
            if i[0] == 'spruce' and near_pt(i, -153.8, 137.5, 4) else i for i in items]
# remiza: kepa wysokich waskich tui zamiast bialych krzewow (osp_sv_1)
yard = Polygon([(76, 11), (93, 11), (94, 24), (78, 26)])
drop(lambda i: yard.contains(Point(i[2], i[3])))
for x, n, h in ((80.0, 19.5, 3.8), (82.6, 21.4, 3.3), (85.6, 21.8, 4.1), (88.3, 19.4, 3.5), (90.0, 16.3, 3.9), (88.8, 13.6, 3.0),
                (83.4, 17.2, 3.6), (86.0, 15.6, 3.2)):
    if not near_building(x, n, .5):
        put('thuja', 'a', x, n, h)
# dojazd do mostu od SW (most_koscielna_3): otwarty widok i rzad wysokich smuklych pni po prawej
sw = LineString([(-190, -22), (-209, -49), (-223, -68), (-236, -86), (-246, -99)])
nw = LineString([(-209, -49), (-229, -37), (-250, -24)])
drop(lambda i: (sw.distance(Point(i[2], i[3])) < 13 or nw.distance(Point(i[2], i[3])) < 9) and i[3] < -20)
right = sw.parallel_offset(6.2, 'right')
if right.interpolate(0).x > -190:       # shapely: kierunek zalezy od strony
    pass
def side(line, d, off):
    c, e = line.interpolate(d), line.interpolate(d + 1.0)
    t = np.array((e.x - c.x, e.y - c.y)); t /= np.linalg.norm(t)
    return np.array((c.x, c.y)) + np.array((t[1], -t[0])) * off          # prawa strona kierunku jazdy
for d in np.arange(31, 82, 7.2):
    q = side(sw, d, 6.6)
    if road_clear(q[0], q[1]) > .8 and not near_building(q[0], q[1], 1.0):
        put('alder', 'a', q[0], q[1], float(rng.uniform(13, 16)))
for d in np.arange(10, 40, 8.0):
    q = side(nw, d, -5.5)
    if road_clear(q[0], q[1]) > .8 and not near_building(q[0], q[1], 1.0):
        put('alder', 'a', q[0], q[1], float(rng.uniform(12, 15)))

# ---------------------------------------------------------------- horyzont 0.9-2.5 km (tylko daleko: impostory)
def stilts():
    tr = np.array([(i[2], i[3]) for i in items if MAN[i[0]]['kind'] == 'tree' and hgt(i) > 6])
    T = cKDTree(tr); swapped = 0
    for k, i in enumerate(items):
        if i[0] != 'pine' or i[1] == 'young' or i[6] in ('exact', 'ref', 'gate', 'market'): continue
        if len(T.query_ball_point((i[2], i[3]), 9.0)) - 1 >= 5: continue
        h = hgt(i); u = rng.random()
        sp, vn = ('spruce', 'a') if u < .45 else ('birch', 'a') if u < .7 else ('pine', 'young') if h < 12 else ('alder', 'b')
        h = min(h, 14) if vn == 'young' else h
        items[k] = (sp, vn, i[2], i[3], h / MAN[sp]['variants'][vn]['height'], i[5], i[6]); swapped += 1
    print('sosny poza zwarciem zamienione', swapped)
stilts()

FARIM = np.asarray(Image.open(f'{ROOT}/game/world/orto_far.jpg').convert('RGB')).astype(np.int16)
_r, _g, _b = FARIM[..., 0], FARIM[..., 1], FARIM[..., 2]
farm = ((_g - _b > 5) & (_g > _r) & (_g < 100) & (_g > 34) & (_r < 80)).astype(np.uint8)
farm = cv2.morphologyEx(farm, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
farm = cv2.morphologyEx(farm, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
FS = FARIM.shape[0] / 8000.0

def far_at(x, n):
    return farm[np.clip(((4000 - n) * FS).astype(int), 0, FARIM.shape[0] - 1), np.clip(((x + 4000) * FS).astype(int), 0, FARIM.shape[1] - 1)]

def horizon():
    cand = []          # (x, n, priorytet): pojedyncze drzewa tuz za granica obszaru szczegolowego
    cs_, _ = cv2.findContours(farm, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    for c in cs_:
        if len(c) < 12: continue
        pts = c[:, 0, :] / FS
        x, n = pts[:, 0] - 4000, 4000 - pts[:, 1]
        L = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(n)))])
        for d in np.arange(0, L[-1], 11.0):
            a, b = float(np.interp(d, L, x)), float(np.interp(d, L, n))
            if 901 < max(abs(a), abs(b)) < 1020:
                cand.append((a + rng.uniform(-3, 3), b + rng.uniform(-3, 3), rng.uniform(0, 100)))
    xs, ns = np.meshgrid(np.arange(-1012, 1012, 11.0), np.arange(-1012, 1012, 11.0))
    xs = (xs + rng.uniform(-.4, .4, xs.shape) * 11).ravel(); ns = (ns + rng.uniform(-.4, .4, ns.shape) * 11).ravel()
    cheb = np.maximum(np.abs(xs), np.abs(ns)); m = (cheb > 901) & (cheb < 1008) & (far_at(xs, ns) > 0)
    cand += [(a, b, 100 + rng.uniform(0, 100)) for a, b in zip(xs[m], ns[m])]
    cand.sort(key=lambda t: t[2])
    for x, n, _ in cand[:HORIZON_MAX]:
        u = rng.random()
        sp, vn = ('pine', ('a', 'b')[rng.integers(2)]) if u < .3 else ('spruce', 'a') if u < .68 else ('alder', 'b')
        put(sp, vn, x, n, float(rng.uniform(15, 21)), src='horizon')
    print('horyzont: drzewa', min(len(cand), HORIZON_MAX), 'z kandydatow', len(cand))
    # dalej: masy lasu (gatunek 'forest' = kepa ~48 m jako jeden impostor)
    total = 0
    for r0, r1, step, sc in ((0, 1900, 30.0, 1.0), (1900, 2900, 44.0, 1.4), (2900, 3800, 66.0, 2.0)):
        xs, ns = np.meshgrid(np.arange(-r1, r1, step), np.arange(-r1, r1, step))
        xs = (xs + rng.uniform(-.35, .35, xs.shape) * step).ravel(); ns = (ns + rng.uniform(-.35, .35, ns.shape) * step).ravel()
        rr = np.hypot(xs, ns); cheb = np.maximum(np.abs(xs), np.abs(ns))
        cover = sum(far_at(xs + dx * step, ns + dn * step).astype(int) for dx, dn in ((0, 0), (.3, 0), (-.3, 0), (0, .3), (0, -.3)))
        m = (cheb > 900 + 26 * sc) & (rr < r1) & (rr >= r0) & (cover >= 2)
        for x, n in zip(xs[m], ns[m]):
            vn = 'pine' if rng.random() < .55 else 'mix'
            put('forest', vn, x, n, float(rng.uniform(20, 27) * sc * (1.0 if sc == 1 else .8)), src='horizon'); total += 1
    print('horyzont: masy lasu', total)
horizon()

# ---------------------------------------------------------------- Podole 10: pozycje dokladne
under = []
for k, p in enumerate(jload('data/build/plants_podole.json')):
    sp = p['species']; h = p['height']
    if sp == 'flowers':
        for j in range(7):
            vn = ('daisy', 'poppy', 'dandelion')[j % 3]
            a = j * 2.4
            under.append(('herbs', vn, p['x'] + .14 * j ** .5 * math.cos(a), p['n'] + .14 * j ** .5 * math.sin(a),
                          h / MAN['herbs']['variants'][vn]['height'], a, 'exact'))
        continue
    if sp == 'fruit_tree': sp, vn = ('apple', 'a') if h < 4.3 else ('cherry', 'a')
    elif sp == 'shrub': sp, vn = 'lilac', ('b' if p.get('colour') == 'dry-brown' or k % 3 == 0 else 'a')
    else: vn = 'a'
    if sp == 'juniper' and p['n'] > 3: continue                    # zastepuje je kepa przy bramie (nizej)
    if sp == 'lilac' and p['x'] < 3 and p['n'] > 6: continue        # bezlistny krzak za furtka: galazki w props
    add(sp, vn, p['x'], p['n'], h / MAN[sp]['variants'][vn]['height'], src='exact')

# wielki rozlozysty jalowiec po lewej od wjazdu (ref podole10_brama.png): jedna szeroka, poszarpana masa do ziemi.
# (u wzdluz wjazdu, v w lewo od osi, wysokosc)
O, t, nl = np.array((3.35, 3.85)), np.array((.746, -.666)), np.array((.666, .746))
# jedna bryla (veg_trees.junipergate), modelowana w ukladzie swiata wokol GATE_C, wiec bez obrotu i skali
GATE_C = O - t * .4 + nl * 2.6
add('junipergate', 'a', GATE_C[0], GATE_C[1], 1.0, rot=0, src='gate')
q = O - t * 2.0 + nl * 3.4                                     # zielony krzew za furtka zamiast suchych galazek
add('forsythia', 'a', q[0], q[1], .65, src='gate')
# lisciasty krzew dalej wzdluz wjazdu
add('lilac', 'a', 10.9, .7, 2.9 / MAN['lilac']['variants']['a']['height'], src='gate')

# krzewy przy wjezdzie i tylnej bramie Podole 10: brzeg lisci >= 2,5 m od osi przejazdu
for k_, it in enumerate(items):
    sp_, vn_, x_, n_, s_ = it[:5]
    if sp_ not in ('lilac', 'osier', 'forsythia'): continue
    need = (4.0 if -75 < n_ < -40 else 2.5) + MAN[sp_]['variants'][vn_]['crownRadius'] * s_
    p_ = Point(x_, n_); d_ = ROUTE.distance(p_)
    if d_ >= need or d_ > 8: continue
    q_ = ROUTE.interpolate(ROUTE.project(p_))
    dv = np.array((x_ - q_.x, n_ - q_.y)); dv /= np.linalg.norm(dv) or 1
    m_ = np.array((x_, n_))
    for _ in range(80):
        if ROUTE.distance(Point(*m_)) >= need: break
        m_ = m_ + dv * .1
    print('krzew odsuniety', sp_, round(x_, 1), round(n_, 1), '->', np.round(m_, 1))
    items[k_] = (sp_, vn_, float(m_[0]), float(m_[1])) + it[4:]

# ---------------------------------------------------------------- runo i trzciny
def U(sp, vn, x, n, s):
    under.append((sp, vn, float(x), float(n), float(s), float(rng.uniform(0, 6.283)), 'under'))

def scatter(mask, count, weight=None, minsp=1.2, avoid=True):
    rr, cc = np.nonzero(mask)
    if len(rr) == 0: return []
    x = cc - 900 + rng.uniform(0, 1, len(rr)); n = 900 - rr - rng.uniform(0, 1, len(rr))
    w = np.ones(len(rr)) if weight is None else weight(x, n)
    # skupiska zamiast rownej siatki
    w = w * (ndi.gaussian_filter(rng.standard_normal((1800, 1800)).astype(np.float32), 5)[rr, cc] * 14).clip(-.9, 2.5).__add__(1)
    w = np.clip(w, 1e-4, None)
    idx = rng.choice(len(rr), size=min(len(rr), count * 3), replace=False, p=w / w.sum())
    grid, out = set(), []
    for i in idx:
        key = (int(x[i] // minsp), int(n[i] // minsp))
        if key in grid: continue
        p = Point(x[i], n[i])
        if KEEP.contains(p) or (avoid and (PODOLE_ZONE.contains(p) or ROUTE.distance(p) < 2.6 or near_building(x[i], n[i], .6)
                                             or road_clear(x[i], n[i]) < .5)):
            continue
        grid.add(key); out.append((x[i], n[i]))
        if len(out) >= count: break
    return out

near_w = lambda x, n: 1 / (1 + (np.hypot(x + 60, n + 40) / 260) ** 2)
water = SURF == 6
WD = ndi.distance_transform_edt(~water); WDin = ndi.distance_transform_edt(water)
bank = (~water) & (WD > 1.2) & (WD < 9) & ~road1 & (BUILD_D > 3)
for x, n in scatter(bank, 900, near_w, 1.4):
    vn = ('nettle', 'nettle', 'dock', 'fern')[rng.integers(4)]
    U('herbs', vn, x, n, rng.uniform(.5, .8) if vn == 'dock' else rng.uniform(.55, 1.0) if vn == 'nettle' else rng.uniform(.7, 1.25))
for x, n in scatter((RIVER_D < 55) & (WD > 2) & ~road1 & (BUILD_D > 6), 600, near_w, 2.0):
    U('grass', 'meadow' if rng.random() < .75 else 'lush_tall', x, n, rng.uniform(.75, 1.2))
# brzegi: turzyce i trzciny w nieregularnych kepach tuz przy linii wody, miedzy nimi otwarte odcinki
rv = []
for r in MAP['rivers']:
    pp = np.array(r['p'], float)
    for a_, b_ in zip(pp[:-1], pp[1:]):
        for f_ in np.linspace(0, 1, max(2, int(np.linalg.norm(b_[:2] - a_[:2])))): rv.append(a_ + (b_ - a_) * f_)
rv = np.array(rv)
RVT = cKDTree(rv[:, :2])
level = lambda x, n: float(rv[RVT.query((x, n))[1], 2])
WATER = unary_union([Polygon(q).buffer(0) for q in MAP['water']])

def waterline(x, n, lv):
    """przesuwa punkt po spadku terenu do miejsca, gdzie teren = poziom wody."""
    x0, n0 = x, n
    for _ in range(14):
        gx = float(ground(x + .4, n) - ground(x - .4, n)) / .8; gn = float(ground(x, n + .4) - ground(x, n - .4)) / .8
        e = float(ground(x, n)) - lv; g2 = gx * gx + gn * gn
        if abs(e) < .03 or g2 < 1e-5: break
        st = float(np.clip(-e / g2, -2.0, 2.0)); st_l = min(1.0, .7 / (abs(st) * math.sqrt(g2) + 1e-6))
        x += gx * st * st_l; n += gn * st * st_l
    if math.hypot(x - x0, n - n0) > 3.0 or abs(float(ground(x, n)) - lv) > .3: return None
    return x, n

def shores():
    clumps = []
    edge = WATER.boundary.intersection(box(-898, -898, 898, 898))
    for g_ in getattr(edge, 'geoms', [edge]):
        d = float(rng.uniform(0, 8))
        while d < g_.length:
            q = g_.interpolate(d); bridge = -222 < q.x < -135 and -45 < q.y < 30
            ln = float(rng.uniform(1.5, 5.5) if bridge else rng.uniform(2.0, 8.0))
            clumps.append((g_, d, ln, bridge, math.hypot(q.x + 60, q.y + 40) + rng.uniform(0, 120)))
            d += ln + float(rng.uniform(4, 10) if bridge else rng.uniform(5, 18))
    nr = ng = 0
    for g_, d0, ln, bridge, pr in sorted(clumps, key=lambda c: c[4]):
        if nr >= 2600: break
        step = .55 if pr < 350 else 1.2
        tall_ = not bridge and rng.random() < .35                      # trzcina wyzsza niz turzyca
        for d in np.arange(d0, min(d0 + ln, g_.length), step):
            u = (d - d0) / ln; k = .6 + .4 * math.sin(math.pi * u)       # kepa nizsza na brzegach
            for j in range(2 if rng.random() < .35 else 1):
                p_ = g_.interpolate(d + rng.uniform(-.3, .3)); lv = level(p_.x, p_.y)
                w = waterline(p_.x, p_.y, lv)
                if w is None or near_building(w[0], w[1], .3) or road_clear(*w) < .3 and float(ground(*w)) > lv + .15: continue
                gx = float(ground(w[0] + .5, w[1]) - ground(w[0] - .5, w[1])); gn = float(ground(w[0], w[1] + .5) - ground(w[0], w[1] - .5))
                up = np.array((gx, gn)) / (math.hypot(gx, gn) or 1)
                q = np.array(w) + up * rng.uniform(-.35, .3) + rng.uniform(-.15, .15, 2)
                if float(ground(*q)) < lv - .3: continue
                U('reed', 'a', q[0], q[1], (rng.uniform(.6, .95) if tall_ else rng.uniform(.3, .55)) * k); nr += 1
                if rng.random() < .3:
                    q2 = np.array(w) + up * rng.uniform(.25, .8)
                    if float(ground(*q2)) > lv + .02 and road_clear(*q2) > .3:
                        U('grass', 'lush_tall' if rng.random() < .7 else 'meadow', q2[0], q2[1], rng.uniform(.6, 1.0) * k); ng += 1
    print('brzegi: kep', len(clumps), 'trzciny/turzyce', nr, 'trawy', ng)
shores()

# osuszone kwiaty i ziola przy drogach gruntowych i na walach
verge = (ndi.distance_transform_edt(SURF != 3) < 4) & ~road1 & ~water
for x, n in scatter(verge, 500, near_w, 1.3):
    vn = ('daisy', 'dandelion', 'poppy', 'dock')[rng.integers(4)]
    U('herbs', vn, x, n, rng.uniform(.45, .7) if vn == 'dock' else rng.uniform(.8, 1.3))
for x, n in scatter((FOREST > 0) & (ACCESS_D < 30) & ~water & ~road1, 500, near_w, 1.6):
    U('herbs', 'fern', x, n, rng.uniform(.8, 1.4))

# ---------------------------------------------------------------- zywoploty (linie z place_fences)
hh = MAN['hedge']['variants']['a']['height']
for r in FENCES['runs']:
    if r['type'] != 'hedge': continue
    line = LineString(r['p'])
    for d in np.arange(.9, line.length - .5, 1.7):
        a, b = line.interpolate(d - .5), line.interpolate(min(line.length, d + .5))
        c = line.interpolate(d)
        under.append(('hedge', 'a', float(c.x), float(c.y), float(r['h'] / hh * rng.uniform(.92, 1.08)),
                      float(math.atan2(b.y - a.y, b.x - a.x) + (math.pi if rng.random() < .5 else 0)), 'hedge'))

# runo nie moze rosnac w koleinach ani na utwardzonym podworku
under = [i for i in under if ROUTE.distance(Point(i[2], i[3])) > 1.9
         and not (PODOLE_ZONE.contains(Point(i[2], i[3])) and int(surf(i[2], i[3])) in (1, 2, 3, 7))]

# podworko Podole 10: kepki trawy i chwastow przy murach, plotach, w naroznikach i miedzy koleinami
def yard_tufts():
    pc = jload('data/build/colliders_podole.json')
    polys = [Polygon(c['p']) for c in pc if c['t'] == 'poly' and len(c['p']) > 2]
    extra = [q for q in BUILDINGS if q.intersects(PODOLE_ZONE)]
    pc += [{'t': 'poly', 'p': list(q.exterior.coords)[:-1], 'h0': -999} for g_ in extra for q in getattr(g_, 'geoms', [g_])]
    solid = unary_union([q.buffer(0) for q in polys + extra])
    lines = []
    for c in pc:
        if c['t'] == 'seg': lines.append((np.array(c['a']), np.array(c['b']), c['r'], c['h0']))
        elif c['t'] == 'poly':
            for a_, b_ in zip(c['p'], c['p'][1:] + c['p'][:1]): lines.append((np.array(a_), np.array(b_), 0.0, c['h0']))
    area = PODOLE_ZONE.buffer(2.0); n0 = len(under)

    def tuft(x, n, s=1.0):
        p = Point(x, n)
        if not area.contains(p) or solid.contains(p) or int(surf(x, n)) in (1, 6) or road_clear(x, n, foot=False) < .2: return
        low_ = ROUTE.distance(p) < 1.9                                   # w przejezdzie tylko niskie
        u = rng.random()
        if u < .55: U('grass', 'lush', x, n, rng.uniform(.22, .3) if low_ else rng.uniform(.35, .7) * s)
        elif u < .85: U('grass', 'dry', x, n, rng.uniform(.4, .6) if low_ else rng.uniform(.7, 1.3) * s)
        elif not low_: U('herbs', ('dock', 'dandelion')[rng.integers(2)], x, n, rng.uniform(.4, .75) * s)

    for a_, b_, r, h0 in lines:
        L = float(np.linalg.norm(b_ - a_))
        if L < .3: continue
        mid = (a_ + b_) / 2
        if h0 - float(ground(*mid)) > .6 or not area.contains(Point(*mid)): continue
        t = (b_ - a_) / L; nl = np.array((-t[1], t[0]))
        for side in (-1, 1):
            d = float(rng.uniform(0, .5))
            while d < L:
                if rng.random() < .72:                                    # przerwy miedzy kepami
                    for j in range(int(rng.integers(1, 4))):
                        q = a_ + t * (d + rng.uniform(-.18, .18)) + nl * side * (r + rng.uniform(.06, .28))
                        tuft(q[0], q[1])
                d += float(rng.uniform(.3, .8))
        for e in (a_, b_):                                                # narozniki: gestsza kepa
            for j in range(5):
                q = e + rng.uniform(-.45, .45, 2); tuft(q[0], q[1], 1.15)
    # miedzy koleinami i na skraju podjazdu (brama -> podworko -> wyjazd na wal)
    for d in np.arange(3.0, ROUTE.length - 2, .28):
        a_, b_ = ROUTE.interpolate(d - .3), ROUTE.interpolate(d + .3); c = ROUTE.interpolate(d)
        nl = np.array((-(b_.y - a_.y), b_.x - a_.x)); nl /= np.linalg.norm(nl) or 1
        if rng.random() < .55:
            q = np.array((c.x, c.y)) + nl * rng.normal(0, .13); tuft(q[0], q[1])
        if rng.random() < .3:
            q = np.array((c.x, c.y)) + nl * rng.choice((-1, 1)) * rng.uniform(1.6, 2.5); tuft(q[0], q[1])
    # pojedyncze chwasty na ubitej ziemi poza przejazdem
    for _ in range(2600):
        x, n = rng.uniform(-14, 30), rng.uniform(-50, 4)
        if int(surf(x, n)) == 0 and ROUTE.distance(Point(x, n)) > 2.3 and rng.random() < .35: tuft(x, n, .8)
    print('kepki na podworku', len(under) - n0)
yard_tufts()

# w wodzie tylko trzciny
def wet(i):
    x_, n_ = i[2], i[3]
    if abs(x_) > 899 or abs(n_) > 899 or i[0] == 'reed': return False
    return int(surf(x_, n_)) == 6 and (float(ground(x_, n_)) < level(x_, n_) or WATER.contains(Point(x_, n_))) or WATER.contains(Point(x_, n_)) and float(ground(x_, n_)) < level(x_, n_) + .02
wc = [i for i in items + under if wet(i)]
print('usuniete z wody:', len(wc))
items = [i for i in items if not wet(i)]; under = [i for i in under if not wet(i)]

# ---------------------------------------------------------------- zapis
FARH = np.fromfile(f'{ROOT}/game/world/far.bin', '<u2').reshape(801, 801) / 100.0 - 100
def far_h(x, n):
    fx = np.clip((x + 4000) / 10, 0, 799.99); fz = np.clip((4000 - n) / 10, 0, 799.99)
    c, r = fx.astype(int), fz.astype(int); u, v = fx - c, fz - r
    return (FARH[r, c] * (1 - u) + FARH[r, c + 1] * u) * (1 - v) + (FARH[r + 1, c] * (1 - u) + FARH[r + 1, c + 1] * u) * v
items += under
keys = sorted({(i[0], i[1]) for i in items})
data, spec, off = [], [], 0
for sp, vn in keys:
    rows = [i for i in items if i[0] == sp and i[1] == vn]
    x = np.array([r[2] for r in rows]); n = np.array([r[3] for r in rows])
    h = ground(x, n) - .04
    out = (np.abs(x) > 899) | (np.abs(n) > 899)
    if out.any(): h = np.where(out, far_h(x, n) - 1.0, h)
    rec = np.stack([x, n, h, [r[4] for r in rows], [r[5] for r in rows]], 1).astype('<f4')
    data.append(rec)
    spec.append({'species': sp, 'variant': vn, 'offset': off, 'count': len(rows)})
    off += len(rows)
np.concatenate(data).tofile(f'{ROOT}/game/world/veg.bin')
json.dump({'record': ['x', 'n', 'h', 'scale', 'rot'], 'source': SRC, 'species': spec},
          open(f'{ROOT}/game/world/veg.json', 'w'), separators=(',', ':'))

col = []
for sp, vn, x, n, s, rot, src in items:
    v = MAN[sp]['variants'][vn]
    if MAN[sp]['kind'] != 'tree' or v.get('trunkRadius', 0) <= 0 or v['height'] * s < 2.8: continue
    if src in ('horizon', 'edge') or (src == 'forest' and at(ACCESS_D, x, n) > 25): continue
    r = max(.07, v['trunkRadius'] * s)
    g = float(ground(x, n))
    if ROUTE.distance(Point(x, n)) < r + 1.3 or at(ACCESS_D, x, n) > 90: continue
    col.append({'t': 'cyl', 'c': [round(x, 2), round(n, 2)], 'r': round(r, 2), 'h0': round(g - .4, 2),
                'h1': round(g + min(v['height'] * s, 4), 2)})
json.dump(col, open(f'{B}/colliders_veg.json', 'w'), separators=(',', ':'))

import collections
cnt = collections.Counter(i[0] for i in items)
nt = sum(1 for i in items if i[0] not in ('herbs', 'reed', 'grass', 'hedge'))
print('drzewa+krzewy', nt, 'runo', len(items) - nt, 'kolizje', len(col))
print(dict(cnt))

# ---------------------------------------------------------------- kontrola
def check():
    bad_b = bad_r = bad_rt = 0; ex = []
    for sp, vn, x, n, s, rot, src in items:
        if sp in ('herbs', 'reed', 'grass', 'hedge'): continue
        if src in ('exact', 'horizon', 'market'): continue
        b = near_building(x, n, 0); r = road_clear(x, n, foot=False) < 0; t = ROUTE.distance(Point(x, n)) < 2.5
        bad_b += b; bad_r += r; bad_rt += t
        if b or r or t: ex.append((sp, round(x, 1), round(n, 1), src, 'B' if b else '', 'R' if r else '', 'T' if t else ''))
    print(f'w budynku {bad_b}, na jezdni {bad_r}, w korytarzu trasy {bad_rt}')
    print('jalowce przy bramie: min odleglosc od osi wjazdu %.2f m' % min(ROUTE.distance(Point(i[2], i[3])) for i in items if i[6] == 'gate'))
    for e in ex[:12]: print('  ', e)
check()

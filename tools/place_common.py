"""Wspolne dane dla tools/place_*.py. Uklad: x (wschod), n (polnoc), h; rastry 1 m: wiersz 0 = n=+900."""
import json, math, os
import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, Point, shape, box
from shapely.ops import unary_union
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = f'{ROOT}/data/build'
def jload(p): return json.load(open(f'{ROOT}/{p}'))

DTM = np.load(f'{B}/dtm.npy')
def _height_bin():
    p = f'{ROOT}/game/world/height.bin'
    if os.path.exists(p):
        return np.fromfile(p, '<u2').reshape(1801, 1801) / 1000.0 - 10.0
    return DTM
H = _height_bin()           # teren widoczny w grze (po korekcie drog i koryta)

def ground(x, n, a=None):
    a = H if a is None else a
    x = np.clip(np.asarray(x, float) + 900, 0, 1799.999); r = np.clip(900 - np.asarray(n, float), 0, 1799.999)
    i, j = x.astype(int), r.astype(int); fx, fy = x - i, r - j
    return (a[j, i] * (1 - fx) * (1 - fy) + a[j, i + 1] * fx * (1 - fy) + a[j + 1, i] * (1 - fx) * fy + a[j + 1, i + 1] * fx * fy)

MAP = jload('game/world/map.json')
SURF = np.array(Image.open(f'{ROOT}/game/world/surface.png'))
def surf(x, n):
    return SURF[np.clip((900 - np.asarray(n)).astype(int), 0, 1799), np.clip((np.asarray(x) + 900).astype(int), 0, 1799)]

def _polys():
    out = []
    for f in jload('data/build/egib_buildings.geojson')['features']:
        g = shape(f['geometry'])
        out.append(g.buffer(0))
    for p in MAP.get('buildings', []):
        if len(p) > 2:
            out.append(Polygon(p).buffer(0))
    return out
BUILDINGS = _polys()
BTREE = shapely.STRtree(BUILDINGS)

def near_building(x, n, d):
    """True jesli punkt lezy w obrysie lub blizej niz d."""
    p = Point(x, n)
    return len(BTREE.query(p, predicate='dwithin', distance=max(d, 1e-3))) > 0

ROADS = MAP['roads']
_RL = [LineString([q[:2] for q in r['p']]) for r in ROADS]
RTREE = shapely.STRtree(_RL)
DRIVE_KINDS = {'footway', 'path', 'cycleway', 'steps'}

def road_clear(x, n, extra=0.0, foot=True):
    """min (odleglosc od osi - polowa szerokosci) do drog w poblizu; duze = daleko."""
    p = Point(x, n); best = 99.0
    for k in RTREE.query(p, predicate='dwithin', distance=15 + extra):
        r = ROADS[k]
        if not foot and r.get('hw') in DRIVE_KINDS:
            continue
        best = min(best, _RL[k].distance(p) - r['w'] / 2)
    return best

ROUTE = LineString(jload('data/build/route_podole.json')['route'])

# teren Podole 10 z sasiadami: ogrodzenia, slupy i rosliny sa juz opisane recznie
PODOLE_ZONE = Polygon([(-19, -2), (-19, 9), (-8, 17), (-9, 28), (-1, 22), (13, 27), (27, 25), (21, 12), (19, 5), (34, -12),
                       (36, -23), (20, -48), (13, -55), (6, -54), (-6, -49), (-13, -42), (-6, -20), (-8, -8)])

def orto_rgb(xs, ns):
    """kolory ortofoto (kafle 450 m, 0.2 m/px) w punktach."""
    xs, ns = np.asarray(xs, float), np.asarray(ns, float)
    out = np.zeros((len(xs), 3), np.float32)
    ti = np.clip(((xs + 900) // 450).astype(int), 0, 3); tj = np.clip(((ns + 900) // 450).astype(int), 0, 3)
    for i in range(4):
        for j in range(4):
            m = (ti == i) & (tj == j)
            if not m.any():
                continue
            im = np.asarray(Image.open(f'{ROOT}/data/raw/orto_{i}{j}.jpg').convert('RGB'))
            s = im.shape[0] / 450.0
            c = np.clip(((xs[m] - (-900 + i * 450)) * s).astype(int), 0, im.shape[1] - 1)
            r = np.clip(((-900 + (j + 1) * 450 - ns[m]) * s).astype(int), 0, im.shape[0] - 1)
            out[m] = im[r, c]
    return out

def orto_crop(x0, n0, x1, n1, px_per_m=4):
    """wycinek ortofoto do kontroli; zwraca (PIL.Image, funkcja (x,n)->px)."""
    W, Hh = int((x1 - x0) * px_per_m), int((n1 - n0) * px_per_m)
    out = Image.new('RGB', (W, Hh))
    for i in range(4):
        for j in range(4):
            tx0, tn0 = -900 + i * 450, -900 + j * 450
            if tx0 >= x1 or tx0 + 450 <= x0 or tn0 >= n1 or tn0 + 450 <= n0:
                continue
            im = Image.open(f'{ROOT}/data/raw/orto_{i}{j}.jpg').convert('RGB')
            im = im.resize((int(450 * px_per_m),) * 2, Image.BILINEAR)
            out.paste(im, (int((tx0 - x0) * px_per_m), int((n1 - tn0 - 450) * px_per_m)))
    return out, lambda x, n: ((x - x0) * px_per_m, (n1 - n) * px_per_m)

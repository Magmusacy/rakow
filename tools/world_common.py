"""Wspolne: uklad wspolrzednych, OSM, ortofotomapa 20 cm, NMT. Uzywane przez tools/world_*.py."""
import json, math, os, glob
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, 'data/raw')
BUILD = os.path.join(ROOT, 'data/build')
CACHE = os.path.join(BUILD, 'world_cache')
OUT = os.path.join(ROOT, 'game/world')
E0, N0, H0 = 644200, 313800, 220.0
HALF = 900
NG = 1801  # wezly siatki 1 m

def rc(x, n):
    """lokalne metry -> (wiersz, kolumna) float w siatce wezlow 1 m (wiersz 0 = polnoc)."""
    return 900.0 - np.asarray(n), np.asarray(x) + 900.0

def osm():
    from pyproj import Transformer
    T = Transformer.from_crs(4326, 2180, always_xy=True)
    d = json.load(open(f'{RAW}/osm.json'))
    def loc(g):
        E, N = T.transform([p['lon'] for p in g], [p['lat'] for p in g])
        return np.stack([np.array(E) - E0, np.array(N) - N0], 1)
    out = []
    for e in d['elements']:
        t = e.get('tags', {})
        if e['type'] == 'way' and 'geometry' in e:
            out.append(dict(id=e['id'], tags=t, p=loc(e['geometry'])))
        elif e['type'] == 'relation':
            for k, m in enumerate(e.get('members', [])):
                if m.get('type') == 'way' and 'geometry' in m:
                    out.append(dict(id=e['id'], tags=t, p=loc(m['geometry']), role=m.get('role'), rel=True))
        elif e['type'] == 'node' and t:
            out.append(dict(id=e['id'], tags=t, p=loc([e]), node=True))
    return out

def ortho20():
    """Mozaika 9000x9000 (0.2 m/px), wiersz 0 = polnoc; cache .npy."""
    path = f'{CACHE}/orto20.npy'
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        m = np.zeros((9000, 9000, 3), np.uint8)
        for i in range(4):
            for j in range(4):
                im = np.asarray(Image.open(f'{RAW}/orto_{i}{j}.jpg').convert('RGB'))
                m[(3 - j) * 2250:(4 - j) * 2250, i * 2250:(i + 1) * 2250] = im
        np.save(path, m)
    return np.load(path, mmap_mode='r')

def crop(x, n, half, px=1200):
    """wycinek orto wokol (x,n); zwraca obraz PIL px x px i funkcje (x,n)->piksel."""
    o = ortho20()
    s = int(half * 2 * 5)
    c0, r0 = int((x - half + 900) * 5), int((900 - n - half) * 5)
    a = np.zeros((s, s, 3), np.uint8)
    cc0, rr0 = max(c0, 0), max(r0, 0)
    sub = o[rr0:r0 + s, cc0:c0 + s]
    a[rr0 - r0:rr0 - r0 + sub.shape[0], cc0 - c0:cc0 - c0 + sub.shape[1]] = sub
    im = Image.fromarray(a).resize((px, px), Image.LANCZOS)
    k = px / (2 * half)
    return im, lambda X, N: ((X - (x - half)) * k, ((n + half) - N) * k)

def dtm_raw():
    """NMT 1 m z surowych tif (wysokosc lokalna h), siatka 1801x1801 wezlow."""
    import tifffile
    from scipy import ndimage
    acc = np.full((1800, 1800), np.nan, np.float32)  # komorki, wiersz 0 = polnoc
    for f in sorted(glob.glob(f'{RAW}/dtm_*.tif')):
        t = tifffile.TiffFile(f); p = t.pages[0]
        a = p.asarray().astype(np.float32)
        tp = p.tags['ModelTiepointTag'].value  # lewy gorny rog
        c = int(round(tp[3] - E0 + 900)); r = int(round(900 - (tp[4] - N0)))
        h, w = a.shape
        acc[r:r + h, c:c + w] = np.where(a > 100, a - H0, np.nan)
    return acc

"""Top-down check of the exported village tiles against LiDAR and the orthophoto.
    .venv/bin/python tools/village_verify.py OUT_DIR [x0 x1 n0 n1]
Rasterises the GLB triangles (0.5 m, highest surface), prints height errors against the 2023 LiDAR
(building class, only where data/build/village_lidar.npz or dsm05 covers) and writes OUT_DIR/verify_top.jpg."""
import json, os, struct, sys
import numpy as np
from PIL import Image
from shapely.geometry import Polygon
from shapely import contains_xy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
Image.MAX_IMAGE_PIXELS = None
N = 3600
top = np.full((N, N), -1e9, np.float32)       # row 0 = north
rgb = np.zeros((N, N, 3), np.uint8)
COL = {5120: ('i1', 1), 5121: ('u1', 1), 5122: ('i2', 2), 5123: ('u2', 2), 5125: ('u4', 4), 5126: ('f4', 4)}
for name in json.load(open(P('game/world/village.json'))):
    d = open(P('game/assets', name), 'rb').read()
    jl = struct.unpack_from('<I', d, 12)[0]
    g = json.loads(d[20:20 + jl])
    bin0 = 20 + jl + 8

    def acc(i, comps):
        a = g['accessors'][i]
        v = g['bufferViews'][a['bufferView']]
        t, sz = COL[a['componentType']]
        stride = v.get('byteStride', sz * comps) // sz
        return np.frombuffer(d, '<' + t, a['count'] * stride, bin0 + v['byteOffset']).reshape(a['count'], stride)[:, :comps]
    for node in g['nodes']:
        pr = g['meshes'][node['mesh']]['primitives'][0]
        pos = acc(pr['attributes']['POSITION'], 3) * node['scale'][0] + node['translation']
        cl = acc(pr['attributes']['COLOR_0'], 4)[:, :3] / 255.0
        idx = acc(pr['indices'], 1).ravel().reshape(-1, 3)
        T = pos[idx]                                   # (x, h, -n)
        C = cl[idx].mean(1)
        for tri, c in zip(T, C):
            px = (tri[:, 0] + 900) * 2 - 0.5
            py = (tri[:, 2] + 900) * 2 - 0.5
            x0, x1 = max(0, int(np.ceil(px.min()))), min(N - 1, int(px.max()))
            y0, y1 = max(0, int(np.ceil(py.min()))), min(N - 1, int(py.max()))
            if x1 < x0 or y1 < y0:
                continue
            den = (py[1] - py[2]) * (px[0] - px[2]) + (px[2] - px[1]) * (py[0] - py[2])
            if abs(den) < 1e-9:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
            l1 = ((py[1] - py[2]) * (X - px[2]) + (px[2] - px[1]) * (Y - py[2])) / den
            l2 = ((py[2] - py[0]) * (X - px[2]) + (px[0] - px[2]) * (Y - py[2])) / den
            l3 = 1 - l1 - l2
            m = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
            if not m.any():
                continue
            h = l1 * tri[0, 1] + l2 * tri[1, 1] + l3 * tri[2, 1]
            sub = top[y0:y1 + 1, x0:x1 + 1]
            w = m & (h > sub)
            sub[w] = h[w]
            srgb = np.clip(c, 0, 1) ** (1 / 2.2) * 255
            rgb[y0:y1 + 1, x0:x1 + 1][w] = srgb

plan = json.load(open(P('data/build/village_plan.json')))
if os.path.exists(P('data/build/village_lidar.npz')):
    lid = np.load(P('data/build/village_lidar.npz'))['bld']
else:
    lid = np.where(np.load(P('data/build/cls05.npy')) == 6, np.load(P('data/build/dsm05.npy')), -1e9)
ridge, eave, cells = [], [], []
for b in plan['b']:
    poly = Polygon(b['ring'])
    x0, n0, x1, n1 = poly.bounds
    c0, c1 = max(0, int((x0 + 900) * 2)), min(N, int((x1 + 900) * 2) + 2)
    r0, r1 = max(0, int((900 - n1) * 2)), min(N, int((900 - n0) * 2) + 2)
    X, Y = np.meshgrid(-900 + (np.arange(c0, c1) + 0.5) / 2, 900 - (np.arange(r0, r1) + 0.5) / 2)
    inside = contains_xy(poly.buffer(-0.25), X.ravel(), Y.ravel()).reshape(X.shape)
    rim = inside & ~contains_xy(poly.buffer(-1.1), X.ravel(), Y.ravel()).reshape(X.shape)
    L, M = lid[r0:r1, c0:c1], top[r0:r1, c0:c1]
    ok = inside & (L > -1e8) & (M > -1e8)
    if inside.sum() < 8 or ok.sum() < 0.7 * inside.sum():
        continue                                    # outside the LiDAR tiles we could read, or not classified
    cells.append(np.abs(M - L)[ok])
    ridge.append(float(np.percentile(M[ok], 95) - np.percentile(L[ok], 95)))
    k = rim & ok
    if k.sum() >= 6:
        eave.append(float(np.median(M[k] - L[k])))
cells = np.concatenate(cells)
for label, a in (('ridge (95th percentile height)', ridge), ('eave (1 m rim of footprint)', eave)):
    a = np.array(a)
    print(f'{label}: n={len(a)} bias {np.median(a):+.2f} m, |error| median {np.median(np.abs(a)):.2f} m, p90 {np.percentile(np.abs(a), 90):.2f} m')
print(f'per 0.5 m roof cell: n={len(cells)} |error| median {np.median(cells):.2f} m, p90 {np.percentile(cells, 90):.2f} m')

out = sys.argv[1] if len(sys.argv) > 1 else '.'
x0, x1, n0, n1 = map(float, sys.argv[2:6]) if len(sys.argv) > 5 else (-20, 200, 100, 260)
W = 900
H = int(W * (n1 - n0) / (x1 - x0))
o = Image.open(P('data/raw/orto_std.jpg'))
a = o.crop((int((x0 + 900) * 2), int((900 - n1) * 2), int((x1 + 900) * 2), int((900 - n0) * 2))).resize((W, H), Image.BICUBIC)
m = np.where((top > -1e8)[..., None], rgb, (np.asarray(o.convert('RGB')) * 0.3).astype(np.uint8))
m = Image.fromarray(m[int((900 - n1) * 2):int((900 - n0) * 2), int((x0 + 900) * 2):int((x1 + 900) * 2)]).resize((W, H), Image.NEAREST)
c = Image.new('RGB', (W * 2 + 8, H), 'white')
c.paste(a, (0, 0))
c.paste(m, (W + 8, 0))
c.save(os.path.join(out, 'verify_top.jpg'), quality=88)

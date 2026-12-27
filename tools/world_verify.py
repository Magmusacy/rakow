"""Weryfikacja liczbowa plikow terenu."""
import json
from collections import Counter
import numpy as np
import shapely
from PIL import Image
from scipy import ndimage
from shapely.geometry import LineString
from shapely.ops import unary_union
from world_common import *
from world_gltf import read_glb
import world_vectors as V
from world_terrain import deck_zone


def main():
    H = np.fromfile(f'{OUT}/height.bin', '<u2').reshape(NG, NG).astype(float) / 1000 - 10

    def hat(x, z):  # ta sama triangulacja co game/js/terrain.js
        fx, fz = x + 900, z + 900
        c, r = np.clip(fx.astype(int), 0, NG - 2), np.clip(fz.astype(int), 0, NG - 2)
        fx, fz = fx - c, fz - r
        a, b, d, e = H[r, c], H[r, c + 1], H[r + 1, c], H[r + 1, c + 1]
        return np.where(fx + fz < 1, a + (b - a) * fx + (d - a) * fz, e + (d - e) * (1 - fx) + (b - e) * (1 - fz))

    surf, car, _ = V.build_surfaces()
    deck = deck_zone().buffer(1.0)
    raised = unary_union([surf['walk'], surf['walk_red'], surf['plaza']]).buffer(0.2)
    for g in (car, deck, raised):
        shapely.prepare(g)
    stat = {'jezdnie': [], 'chodniki/plac': []}
    nan = 0
    bad = []
    for name, mat, pos, col, I, uv in read_glb(f'{OUT}/roads.glb'):
        nan += int(~np.isfinite(pos).all())
        if mat in ('roadpaint', 'concrete'):  # farba i krawezniki (celowo wystaja 12 cm)
            continue
        t = pos[I]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        flat = np.abs(n[:, 1]) > 0.6 * np.linalg.norm(n, axis=1)
        down = (n[:, 1] < 0) & flat
        pts = np.vstack([t[flat].reshape(-1, 3), t[flat].mean(1), (t[flat] * np.array([.5, .5, 0])[None, :, None]).sum(1)])
        x, y, z = pts.T.astype(float)
        m = ~shapely.contains_xy(deck, x, -z)
        rs = shapely.contains_xy(raised, x, -z) & ~shapely.contains_xy(car, x, -z)
        dz = y - hat(x, z)
        stat['jezdnie'].append(dz[m & ~rs])
        for i in np.flatnonzero(m & ~rs & ((dz < -0.005) | (dz > 0.09))):
            bad.append((mat, round(float(x[i]) / 5) * 5, round(float(-z[i]) / 5) * 5, bool(dz[i] < 0)))
        stat['chodniki/plac'].append(dz[m & rs])
        if down.any():
            print('trojkaty w dol', name, int(down.sum()))
    for k, v in stat.items():
        v = np.concatenate(v)
        print(f'{k}: y-teren min {v.min():.3f} p1 {np.percentile(v, 1):.3f} med {np.median(v):.3f} p99 {np.percentile(v, 99):.3f} '
              f'max {v.max():.3f}; <0: {(v < 0).mean()*100:.3f}%  >0.08: {(v > 0.08).mean()*100:.3f}%')
    print('NaN siatek', nan)
    print('najczestsze miejsca odchylek (mat, x, n, pod terenem):', Counter(bad).most_common(8))
    mp = json.load(open(f'{OUT}/map.json'))
    worst = {}
    dz_ = deck_zone()
    for r in mp['roads']:
        if r['kind'] == 'dirt':
            continue
        p = np.array(r['p'])
        if (np.abs(p[:, :2]) > 895).all(1).any():
            p = p[(np.abs(p[:, :2]) < 895).all(1)]
        if len(p) < 2:
            continue
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
        if s[-1] < 6:
            continue
        ss = np.arange(0, s[-1], 1.0)
        h = np.interp(ss, s, p[:, 2])
        sl = np.abs(h[4:] - h[:-4]) / 4
        if len(sl):
            worst[(r['name'], r['kind'], tuple(p[0, :2].round()))] = (sl.max(), np.percentile(sl, 95))
    top = sorted(worst.items(), key=lambda kv: -kv[1][0])[:6]
    print('max spadki podluzne (baza 4 m):', [(k[0], k[1], k[2], f'{v[0]*100:.1f}%') for k, v in top])
    # Podole 10: ulica -> podjazd -> podworko -> wal
    line = LineString([(18, 36), (-4.6, 9.4)] + V.EXIT_PATH[1:])
    ss = np.arange(0, line.length, 0.5)
    q = np.array([line.interpolate(s).coords[0] for s in ss])
    h = hat(q[:, 0], -q[:, 1])
    sl = (h[4:] - h[:-4]) / 2
    print('Podole10 trasa: h', h[::20].round(2).tolist(), 'max spadek %.1f%%' % (np.abs(sl).max() * 100),
          'max skok/0.5m %.3f' % np.abs(np.diff(h)).max())
    # woda nad dnem
    ws = []
    for name, mat, pos, col, I, uv in read_glb(f'{OUT}/water.glb'):
        x, y, z = pos.T.astype(float)
        inner = col[:, 2] > 0.2  # > 1 m od brzegu
        ws.append((y - hat(x, z))[inner])
        nan += int(~np.isfinite(pos).all())
    ws = np.concatenate(ws)
    print(f'woda (>1 m od brzegu): glebokosc min {ws.min():.2f} p2 {np.percentile(ws, 2):.2f} med {np.median(ws):.2f}; na sucho {(ws <= 0).mean()*100:.2f}%')
    for c in mp['rivers']:
        if c['kind'] == 'river':
            z = np.array(c['p'])[:, 2]
            print('rzeka poziom', z[0], '->', z[-1], 'max wzrost z pradem', np.diff(z).max().round(3))
    far = np.fromfile(f'{OUT}/far.bin', '<u2').astype(float) / 100 - 100
    print('far', far.min(), far.max(), 'height', H.min(), H.max())
    for f in ('splat0', 'splat1', 'splat2', 'surface'):
        a = np.asarray(Image.open(f'{OUT}/{f}.png'))
        print(f, a.shape, a.min(), a.max())


if __name__ == '__main__':
    main()

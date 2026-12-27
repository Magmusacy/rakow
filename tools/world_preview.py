"""Podglady z gory: siatki roads.glb/water.glb narysowane na orto. world_preview.py nazwa x n polowa [alpha]"""
import sys
import numpy as np
from PIL import Image, ImageDraw
from world_common import *
from world_gltf import read_glb

COL = dict(asphalt=(70, 70, 80), asphalt_worn=(120, 110, 110), sett=(150, 90, 160), concrete_ground=(190, 180, 140),
           paving=(230, 140, 60), paving_slabs=(230, 220, 90), g_track=(200, 150, 80), concrete=(255, 255, 255),
           roadpaint=(255, 255, 0), water=(30, 120, 255), cobble=(150, 90, 90))


def draw(name, x, n, half, px=1600, alpha=0.55):
    base, f = crop(x, n, half, px)
    ov = base.copy()
    d = ImageDraw.Draw(ov, 'RGBA')
    edges = ImageDraw.Draw(ov)
    for file in ('water.glb', 'roads.glb'):
        for nm, mat, pos, col, I, uv in read_glb(f'{OUT}/{file}'):
            X, N = pos[:, 0], -pos[:, 2]
            m = (np.abs(X - x) < half + 3) & (np.abs(N - n) < half + 3)
            sel = I[m[I].any(1)]
            sx, sy = f(X, N)
            c = COL.get(mat, (255, 0, 255))
            for t in sel:
                a = 1.0 if col is None or file == 'water.glb' else col[t, 3].mean()
                d.polygon([(sx[i], sy[i]) for i in t], fill=c + (int(255 * a),))
    Image.blend(base, ov, alpha).save(name, quality=90)


if __name__ == '__main__':
    a = sys.argv
    draw(a[1], float(a[2]), float(a[3]), float(a[4]), alpha=float(a[5]) if len(a) > 5 else 0.6)

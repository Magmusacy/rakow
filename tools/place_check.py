"""Nakladka pozycji na ortofoto + kontrole. .venv/bin/python tools/place_check.py OUT.jpg x0 n0 x1 n1 [px/m] [warstwy: vfp]"""
import json, math, os, sys
import numpy as np
from PIL import ImageDraw
from place_common import *

def main(out, x0, n0, x1, n1, ppm=4, layers='vfp'):
    im, P = orto_crop(x0, n0, x1, n1, ppm); d = ImageDraw.Draw(im)
    inside = lambda x, n: x0 - 5 <= x <= x1 + 5 and n0 - 5 <= n <= n1 + 5
    if 'v' in layers:
        vj = jload('game/world/veg.json'); a = np.fromfile(f'{ROOT}/game/world/veg.bin', '<f4').reshape(-1, 5)
        man = jload('game/assets/veg/manifest.json')['species']
        col = dict(pine=(0, 90, 255), spruce=(0, 0, 160), bluespruce=(90, 160, 255), birch=(255, 255, 255), alder=(0, 255, 255),
                   willow=(255, 255, 0), osier=(190, 255, 60), lime=(255, 140, 0), maple=(255, 80, 0), robinia=(255, 200, 120),
                   apple=(255, 0, 0), cherry=(255, 0, 140), walnut=(160, 60, 0), thuja=(160, 0, 255), juniper=(90, 0, 160),
                   lilac=(255, 160, 255), poplar=(0, 255, 120), reed=(230, 230, 0), herbs=(120, 255, 120), grass=(200, 200, 140), hedge=(0, 160, 0))
        for e in vj['species']:
            v = man[e['species']]['variants'][e['variant']]
            for x, n, h, s, r in a[e['offset']:e['offset'] + e['count']]:
                if not inside(x, n): continue
                X, Y = P(x, n)
                if e['species'] in ('herbs', 'reed', 'grass', 'hedge'):
                    d.point((X, Y), fill=col.get(e['species'], (255, 0, 255))); d.point((X + 1, Y), fill=col.get(e['species'], (255, 0, 255))); continue
                R = max(2, v['crownRadius'] * s * ppm * .8)
                d.ellipse((X - R, Y - R, X + R, Y + R), outline=col.get(e['species'], (255, 0, 255))); d.point((X, Y), fill=col.get(e['species'], (255, 0, 255)))
    for layer, f in (('f', 'tools/place_fences.json'), ('p', 'tools/place_props.json')):
        if layer not in layers or not os.path.exists(f'{ROOT}/{f}'): continue
        J = jload(f)
        if layer == 'f':
            fc = dict(panel=(255, 255, 255), mesh=(0, 255, 255), bars=(255, 0, 0), picket=(255, 160, 0), hedge=(0, 255, 0))
            for run in J['runs']:
                d.line([P(x, n) for x, n in run['p']], fill=fc.get(run['type'], (255, 0, 255)), width=2)
            for g in J.get('gates', []):
                d.line([P(*g['a']), P(*g['b'])], fill=(255, 0, 255), width=3)
        else:
            pc = dict(lamp=(255, 255, 0), pole=(255, 0, 0), pole_wood=(255, 120, 0), sign=(0, 0, 255), bale=(255, 255, 255))
            for o in J['items']:
                if not inside(o['x'], o['n']): continue
                X, Y = P(o['x'], o['n']); c = pc.get(o['t'], (255, 0, 255))
                d.ellipse((X - 3, Y - 3, X + 3, Y + 3), fill=c, outline=(0, 0, 0))
            for s in J.get('spans', []):
                d.line([P(*s['a'][:2]), P(*s['b'][:2])], fill=(20, 20, 20), width=1)
    d.line([P(x, n) for x, n in jload('data/build/route_podole.json')['route']], fill=(255, 255, 255), width=2)
    im.save(out, quality=90)

if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], *map(float, a[1:5]), ppm=float(a[5]) if len(a) > 5 else 4, layers=a[6] if len(a) > 6 else 'vfp')

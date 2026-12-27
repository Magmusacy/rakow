"""Kontrole automatyczne ogrodzen, rekwizytow i kolizji: drogi, budynki, trasa Podole 10."""
import json, math, os
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from place_common import *

geoms, names = [], []
for f in ('veg', 'fences', 'props'):
    for c in jload(f'data/build/colliders_{f}.json'):
        if c['t'] == 'cyl': g = Point(c['c']).buffer(c['r'], 8)
        elif c['t'] == 'seg': g = LineString([c['a'], c['b']]).buffer(c['r'], 4)
        else: g = Polygon(c['p'])
        geoms.append(g); names.append(f)
T = shapely.STRtree(geoms)

# 1) przejezdnosc: os kazdej jezdni, pas +-1.0 m
bad = {}
total = 0.0
for r in ROADS:
    if r.get('hw') in DRIVE_KINDS or r.get('bridge'): continue
    line = LineString([q[:2] for q in r['p']]); total += line.length
    lane = line.buffer(min(1.0, r['w'] / 2), cap_style='flat')
    for k in T.query(lane, predicate='intersects'):
        c = geoms[k].centroid
        bad.setdefault((names[k], round(c.x), round(c.y)), r['name'])
print(f'drogi {total / 1000:.1f} km, kolidery w pasie +-1 m od osi: {len(bad)}')
for k, v in list(bad.items())[:10]: print('  ', k, v)

# 2) trasa wyjazdu z Podole 10
near = T.query(ROUTE, predicate='dwithin', distance=1.3)
print('kolidery < 1.3 m od trasy Podole:', len(near), [(names[k], round(geoms[k].centroid.x, 1), round(geoms[k].centroid.y, 1)) for k in near][:8])

# 3) ogrodzenia przez jezdnie / budynki / strefe Podole
J = jload('tools/place_fences.json')
road = bld = zone = n = 0
for r in J['runs'] + [{'p': [g['a'], g['b']]} for g in J['gates']]:
    line = LineString(r['p'])
    for d in np.arange(0, line.length + 1e-6, .5):
        p = line.interpolate(d); n += 1
        road += road_clear(p.x, p.y) < 0; bld += near_building(p.x, p.y, 0); zone += PODOLE_ZONE.contains(p)
print(f'ogrodzenia: probek {n}, na drodze {road}, w budynku {bld}, w strefie Podole10 {zone}')

# 4) rekwizyty
P = jload('tools/place_props.json')
road = [i for i in P['items'] if i['t'] not in ('manhole', 'barrier') and road_clear(i['x'], i['n'], foot=False) < 0]
bld = [i for i in P['items'] if i['t'] != 'manhole' and near_building(i['x'], i['n'], 0)]
print('rekwizyty na jezdni:', len(road), 'w budynku:', len(bld))
man = jload('game/assets/veg/manifest.json')

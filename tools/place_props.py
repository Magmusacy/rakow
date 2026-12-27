"""Rekwizyty, slupy i przewody -> tools/place_props.json (dla blender/props.py) i game/world/wires.json.
Zrodla: OSM (hydranty, znaki, slupy, linie, przystanki, lawki), BDOT SULN_L, ortofoto (baloty), NMT (bariery).
Zgadywane: rytm slupow i lamp wzdluz ulic, wlazy, kosze, slupki przy DW."""
import json, math, os, sys
import numpy as np
import shapely.geometry
from shapely.geometry import LineString, Polygon, Point
from place_common import *
from world_common import osm

rng = np.random.default_rng(23)
OSM = osm()
WAYS = [w for w in OSM if not w.get('node') and not w.get('rel')]
NODES = [w for w in OSM if w.get('node')]
def nodes(k, v):
    return [(float(w['p'][0][0]), float(w['p'][0][1]), w['tags']) for w in NODES if w['tags'].get(k) == v and abs(w['p'][0][0]) < 890 and abs(w['p'][0][1]) < 890]

FENCES = jload('tools/place_fences.json')
# teren rynku ma wlasne latarnie i slupki (landmarks_rynek)
RYNEK = Polygon([(-25, 165), (10, 235), (55, 262), (115, 215), (150, 160), (110, 112), (55, 105), (10, 140)])
ITEMS, SPANS = [], []
def item(t, x, n, **kw):
    ITEMS.append(dict(t=t, x=round(float(x), 2), n=round(float(n), 2), **kw))

def free(x, n, road=.3, build=.35, route=2.2, podole=True):
    p = Point(x, n)
    if abs(x) > 890 or abs(n) > 890: return False
    if podole and PODOLE_ZONE.buffer(1.5).contains(p): return False
    if ROUTE.distance(p) < route: return False
    if near_building(x, n, build): return False
    return road_clear(x, n, foot=False) >= road

# ---------------------------------------------------------------- slupy i przewody
POLES = []                         # dict(x,n,h(grunt),top,kind,ang,geom)
def find_pole(x, n, d):
    for i, p in enumerate(POLES):
        if math.hypot(p['x'] - x, p['n'] - n) < d: return i
    return None

def new_pole(x, n, top, kind, ang, geom=True):
    POLES.append(dict(x=float(x), n=float(n), g=float(ground(x, n)), top=top, kind=kind, ang=float(ang), geom=geom, lamp=None))
    return len(POLES) - 1

# slupy zbudowane w podole10.glb: tylko punkty zaczepienia
for (x, n), top, ang in [((3.65, 1.2), 8.9, -.65), ((-10.6, 12.4), 9.3, math.radians(20)), ((12.6, 34.8), 9.2, math.radians(-40)), ((-17.5, -52.0), 8.5, .5)]:
    new_pole(x, n, top, 'ext', ang, False)

EDGES = {}                          # (i,j) -> 'mv' | 'lv'
def link(i, j, kind):
    if i != j and (min(i, j), max(i, j)) not in EDGES:
        EDGES[(min(i, j), max(i, j))] = kind

# 1) linie SN/nn z OSM i BDOT
lines = [[(float(a), float(b)) for a, b in w['p']] for w in WAYS if w['tags'].get('power') == 'minor_line']
for f in jload('data/build/bdot/SULN_L.geojson')['features']:
    g = shapely.geometry.shape(f['geometry'])
    lines += [[(c[0], c[1]) for c in q.coords] for q in getattr(g, 'geoms', [g])]
osm_poles = [(x, n) for x, n, t in nodes('power', 'pole')]
for line in lines:
    prev = None
    for a, b in zip(line, line[1:]):
        L = math.dist(a, b); m = max(1, int(math.ceil(L / 62)))
        for k in range(m + 1):
            x = a[0] + (b[0] - a[0]) * k / m; n = a[1] + (b[1] - a[1]) * k / m
            if abs(x) > 895 or abs(n) > 895: prev = None; continue
            i = find_pole(x, n, 11)
            if i is None:
                if not free(x, n, .5, .8):                    # przesun w bok, jak w terenie
                    for r, th in ((r, th) for r in (2, 4, 6) for th in range(0, 360, 45)):
                        xx, nn = x + r * math.cos(math.radians(th)), n + r * math.sin(math.radians(th))
                        if free(xx, nn, .5, .8): x, n = xx, nn; break
                    else:
                        continue
                i = new_pole(x, n, 10.6, 'mv', math.atan2(b[1] - a[1], b[0] - a[0]) + math.pi / 2)
            if prev is not None: link(prev, i, 'mv')
            prev = i
for x, n in osm_poles:
    if find_pole(x, n, 11) is None and free(x, n, .3, .5):
        new_pole(x, n, 9.0, 'wir', 0)
transformers = [(x, n) for x, n, t in nodes('power', 'transformer')]

# 2) slupy wzdluz ulic (rytm ~34 m, jedna strona)
STREET = {'residential', 'unclassified', 'tertiary', 'secondary', 'living_street'}
done_lines = []
for r in sorted(ROADS, key=lambda r: -LineString([q[:2] for q in r['p']]).length):
    if r.get('hw') not in STREET or r.get('bridge'): continue
    line = LineString([q[:2] for q in r['p']])
    if line.length < 18: continue
    side = 1 if rng.random() < .5 else -1
    kind = 'wood' if rng.random() < .16 else 'zn' if rng.random() < .55 else 'wir'
    prev = None; s = 4.0
    while s < line.length:
        q = line.interpolate(s); a, b = line.interpolate(max(0, s - 1)), line.interpolate(min(line.length, s + 1))
        d = np.array((b.x - a.x, b.y - a.y)); d /= np.linalg.norm(d) or 1
        nrm = np.array((-d[1], d[0]))
        placed = None
        for sg in (side, -side):
            x, n = np.array((q.x, q.y)) + nrm * sg * (r['w'] / 2 + .85)
            built = any(near_building(x + nrm[0] * sg * k, n + nrm[1] * sg * k, 12) for k in (4, 16))
            if built and not RYNEK.contains(Point(x, n)) and free(x, n, .4, .45):
                placed = (x, n, sg); break
        if placed:
            x, n, sg = placed
            i = find_pole(x, n, 17)
            if i is None:
                i = new_pole(x, n, 8.3 if kind == 'wood' else float(rng.uniform(8.6, 9.4)), kind, math.atan2(nrm[1], nrm[0]))
                if len(POLES) % 2 == 0:
                    POLES[i]['lamp'] = math.atan2(-nrm[1] * sg, -nrm[0] * sg)    # wysiegnik nad jezdnie
            if prev is not None and math.dist((POLES[prev]['x'], POLES[prev]['n']), (POLES[i]['x'], POLES[i]['n'])) < 62:
                link(prev, i, 'lv')
            prev = i
            s += rng.uniform(30, 38)
        else:
            s += 6
# gniazda slupow Podola 10 wlaczone w siec uliczna
for e in range(4):
    cand = sorted((math.dist((p['x'], p['n']), (POLES[e]['x'], POLES[e]['n'])), i) for i, p in enumerate(POLES) if i >= 4)
    if cand and cand[0][0] < 45: link(e, cand[0][1], 'lv')

def attach(p, k, kind):
    """punkt zaczepienia k-tego przewodu na slupie."""
    ca, sa = math.cos(p['ang']), math.sin(p['ang'])
    if kind == 'mv':
        u, z = (-.75, 0, .75)[k], p['top'] + (.22, .5, .22)[k]
    else:
        u, z = (-.45, -.18, .18, .45)[k], p['top'] - (.12 if k in (0, 3) else .1)
    return [round(p['x'] + ca * u, 2), round(p['n'] + sa * u, 2), round(p['g'] + z, 2)]

deg = {}
for (i, j), kind in EDGES.items():
    a, b = POLES[i], POLES[j]
    L = math.dist((a['x'], a['n']), (b['x'], b['n']))
    nk = 3 if kind == 'mv' else 4
    deg[i] = deg.get(i, 0) + 1; deg[j] = deg.get(j, 0) + 1
    # kolejnosc przewodow tak, by sie nie krzyzowaly
    flip = math.cos(a['ang'] - b['ang']) < 0
    for k in range(nk):
        SPANS.append({'a': attach(a, k, kind), 'b': attach(b, nk - 1 - k if flip else k, kind),
                      'sag': round(float(L * L * .00018 + rng.uniform(.04, .14)), 2)})
n_line = len(SPANS)
# przylacza do domow
BC = [(g, g.centroid) for g in BUILDINGS if g.area > 45]
used = set()
for i, p in enumerate(POLES):
    if p['kind'] in ('mv', 'ext'): continue
    pt = Point(p['x'], p['n']); cnt = 0
    for k in sorted(BTREE.query(pt, predicate='dwithin', distance=22), key=lambda k: BUILDINGS[k].distance(pt)):
        g = BUILDINGS[k]; key = (round(g.centroid.x / 4), round(g.centroid.y / 4))
        if key in used or g.area < 45 or cnt >= 2: continue
        q = g.exterior.interpolate(g.exterior.project(pt))
        if PODOLE_ZONE.contains(q): continue
        used.add(key); cnt += 1
        SPANS.append({'a': [round(p['x'], 2), round(p['n'], 2), round(p['g'] + p['top'] - .5, 2)],
                      'b': [round(q.x, 2), round(q.y, 2), round(float(ground(q.x, q.y)) + float(rng.uniform(3.1, 4.2)), 2)],
                      'sag': round(float(rng.uniform(.15, .45)), 2)})
for i, p in enumerate(POLES):
    if p['geom']:
        item('pole' if p['kind'] != 'wood' else 'pole_wood', p['x'], p['n'], kind=p['kind'], top=round(p['top'], 2), ang=round(p['ang'], 3),
             lamp=None if p['lamp'] is None else round(p['lamp'], 3), brace=deg.get(i, 0) <= 1)
for x, n in transformers:
    cand = sorted((math.dist((p['x'], p['n']), (x, n)), i) for i, p in enumerate(POLES) if p['geom'])
    if cand and cand[0][0] < 30:
        p = POLES[cand[0][1]]; item('transformer', p['x'], p['n'], top=p['top'], ang=p['ang'])

# ---------------------------------------------------------------- lampy stalowe
for x, n, t in nodes('highway', 'street_lamp'):
    if free(x, n, .2, .3):
        item("lamp", x, n, ang=0.0)
def road_dir(x, n, hws=None, ways=None):
    """najblizsza droga OSM: (punkt na osi, kierunek zgodny z OSM, szerokosc)."""
    p = Point(x, n); best = None
    for w in WAYS:
        if 'highway' not in w['tags'] or w['tags']['highway'] in ('footway', 'path', 'cycleway', 'steps', 'platform'): continue
        line = LineString(w['p']); d = line.distance(p)
        if best is None or d < best[0]: best = (d, line, w)
    d, line, w = best
    s = line.project(p); a, b = line.interpolate(max(0, s - 2)), line.interpolate(min(line.length, s + 2))
    v = np.array((b.x - a.x, b.y - a.y)); v /= np.linalg.norm(v) or 1
    q = line.interpolate(s)
    width = 6.0
    for r in ROADS:
        if LineString([c[:2] for c in r['p']]).distance(q) < 1.0:
            width = r['w']; break
    return (q.x, q.y), v, width
for it in ITEMS:
    if it['t'] == 'lamp':
        q, v, w = road_dir(it['x'], it['n'])
        it['ang'] = round(math.atan2(q[1] - it['n'], q[0] - it['x']), 3)
# DW756: rzad lamp po jednej stronie w obszarze zabudowanym
for r in ROADS:
    if r.get('hw') != 'primary' or r.get('bridge'): continue
    line = LineString([c[:2] for c in r['p']]); s = 10.0
    while s < line.length:
        a, b = line.interpolate(max(0, s - 1)), line.interpolate(min(line.length, s + 1))
        d = np.array((b.x - a.x, b.y - a.y)); d /= np.linalg.norm(d) or 1
        nrm = np.array((-d[1], d[0])); q = line.interpolate(s)
        x, n = np.array((q.x, q.y)) + nrm * (r['w'] / 2 + 1.3)
        if any(near_building(x + nrm[0] * k, n + nrm[1] * k, 25) for k in (-18, 18)) and free(x, n, .6, .6) \
                and not any(i['t'] in ('lamp', 'pole') and math.hypot(i['x'] - x, i['n'] - n) < 14 for i in ITEMS):
            item('lamp', x, n, ang=round(math.atan2(-nrm[1], -nrm[0]), 3))
        s += 38

# ---------------------------------------------------------------- znaki
def sign(kind, x, n, travel, w, q=None, road=.35, **kw):
    """znak po prawej stronie jadacych w kierunku `travel`, tarcza ku nim."""
    t = np.array(travel); right = np.array((t[1], -t[0]))
    base = np.array(q if q is not None else (x, n))
    for off in (w / 2 + .9, w / 2 + 1.5, w / 2 + 2.3):
        for shift in (0, -3, 3):
            p = base + right * off + t * shift
            if free(p[0], p[1], road, .2, 2.4) and not any(math.hypot(i['x'] - p[0], i['n'] - p[1]) < 1.0 for i in ITEMS):
                item('sign', p[0], p[1], sign=kind, ang=round(math.atan2(-t[1], -t[0]), 3), **kw)
                return True
    return False

def osm_travel(x, n, tags):
    q, v, w = road_dir(x, n)
    d = tags.get('direction')
    if d == 'backward': v = -v
    elif d != 'forward':
        v = v if np.dot(v, np.array((0, 150)) - np.array((x, n))) > 0 else -v
    return q, v, w
for x, n, t in nodes('highway', 'stop'):
    q, v, w = osm_travel(x, n, t); sign('stop', x, n, v, w, q)
for x, n, t in nodes('highway', 'give_way'):
    q, v, w = osm_travel(x, n, t); sign('yield', x, n, v, w, q)
done = []
for x, n, t in nodes('highway', 'crossing'):
    if any(math.hypot(x - a, n - b) < 14 for a, b in done): continue
    done.append((x, n)); q, v, w = road_dir(x, n)
    sign('crossing', x, n, v, w, (q[0] - v[0] * 1.2, q[1] - v[1] * 1.2))
    sign('crossing', x, n, -v, w, (q[0] + v[0] * 1.2, q[1] + v[1] * 1.2))
# tablice miejscowosci: OSM city_limit (po jednej parze na wlot) + dwa wloty dopisane na oko
limits = [(x, n) for x, n, t in nodes('traffic_sign', 'city_limit')]
limits += [(-300.0, 92.0), (60.0, -520.0)]
seen = []
for x, n in limits:
    if any(math.hypot(x - a, n - b) < 40 for a, b in seen): continue
    seen.append((x, n)); q, v, w = road_dir(x, n)
    if np.dot(v, np.array((0, 150)) - np.array(q)) < 0: v = -v        # v = do miasta
    ok = sign('town_in', x, n, v, w, q) | sign('town_out', x, n, -v, w, q)
# ograniczenia i pierwszenstwo (rozmieszczenie zgadywane)
for x, n, kind in [(-42, 420, 'limit40'), (150, -340, 'limit40'), (330, 90, 'priority'), (215, -190, 'priority'), (420, 300, 'priority'),
                   (-240, 640, 'limit40'), (500, -90, 'limit40')]:
    q, v, w = road_dir(x, n); sign(kind, x, n, v, w, q)
for x, n, t in nodes('highway', 'bus_stop') + nodes('public_transport', 'platform'):
    if RYNEK.contains(Point(x, n)) or any(i.get('sign') == 'bus' and math.hypot(i['x'] - x, i['n'] - n) < 25 for i in ITEMS): continue
    q, v, w = road_dir(x, n)
    right = np.array((v[1], -v[0]))
    if np.dot(right, np.array((x, n)) - np.array(q)) < 0: v, right = -v, -right
    sign('bus', x, n, v, w, q)
    if t.get('shelter') == 'yes':
        for off in (w / 2 + 2.6, w / 2 + 3.6):
            p = np.array(q) + right * off + v * 3.5
            if free(p[0], p[1], 1.2, 1.5):
                item('shelter', p[0], p[1], ang=round(math.atan2(-right[1], -right[0]), 3)); break

# ---------------------------------------------------------------- drobiazgi
for x, n, t in nodes('emergency', 'fire_hydrant'):
    for r, th in [(0, 0)] + [(r, th) for r in (1, 2, 3) for th in range(0, 360, 45)]:
        xx, nn = x + r * math.cos(math.radians(th)), n + r * math.sin(math.radians(th))
        if free(xx, nn, .35, .3): item('hydrant', xx, nn); break
for x, n, t in nodes('amenity', 'bench'):
    if not RYNEK.contains(Point(x, n)) and free(x, n, .5, .3):
        q, v, w = road_dir(x, n); item('bench', x, n, ang=round(math.atan2(q[1] - n, q[0] - x), 3))
for x, n, t in nodes('amenity', 'waste_basket'):
    if not RYNEK.contains(Point(x, n)) and free(x, n, .3, .3): item('bin', x, n)
# kubly na odpady przy bramach (zgadywane)
for g in FENCES['gates']:
    if g.get('wicket') or rng.random() > .11: continue
    a, b = np.array(g['a']), np.array(g['b']); d = (b - a) / np.linalg.norm(b - a); nrm = np.array((-d[1], d[0]))
    m = a - d * .7
    for sg in (1, -1):
        p = m + nrm * sg * .55
        if free(p[0], p[1], .25, .3) and road_clear(*p, foot=False) < road_clear(*m, foot=False):
            item('wheelie', p[0], p[1], ang=round(math.atan2(d[1], d[0]), 3), col=str(rng.choice(['#2f3431', '#2c4a7a', '#3c6b36', '#c8a92e', '#5a4030'])))
            break
# wlazy na jezdni (zgadywane co ~55 m)
for r in ROADS:
    if r.get('hw') not in STREET or r.get('bridge') or r.get('kind') == 'g_track': continue
    pts = r['p']; line = LineString([c[:2] for c in pts]); s = float(rng.uniform(8, 40))
    cum = np.cumsum([0] + [math.dist(a[:2], b[:2]) for a, b in zip(pts, pts[1:])])
    while s < line.length:
        q = line.interpolate(s); a, b = line.interpolate(max(0, s - 1)), line.interpolate(min(line.length, s + 1))
        d = np.array((b.x - a.x, b.y - a.y)); d /= np.linalg.norm(d) or 1
        p = np.array((q.x, q.y)) + np.array((-d[1], d[0])) * rng.uniform(-.25, .25) * r['w']
        if abs(p[0]) < 880 and abs(p[1]) < 880 and not PODOLE_ZONE.contains(Point(p)) and math.hypot(p[0] - 23, p[1] + 21) > 35:
            item('manhole', p[0], p[1], h=round(float(max(np.interp(s, cum, [c[2] for c in pts]), ground(*p))) + .012, 3))
        s += float(rng.uniform(42, 70))
# bariery przy wysokich skarpach i slupki prowadzace na drogach poza zabudowa
for r in ROADS:
    if r.get('hw') not in ('primary', 'secondary', 'tertiary', 'unclassified') or r.get('bridge'): continue
    pts = r['p']; line = LineString([c[:2] for c in pts])
    cum = np.cumsum([0] + [math.dist(a[:2], b[:2]) for a, b in zip(pts, pts[1:])])
    for sg in (1, -1):
        run = []
        def flush():
            if len(run) >= 4: ITEMS.append(dict(t='barrier', x=run[0][0], n=run[0][1], p=list(run)))
            run.clear()
        for s in np.arange(0, line.length, 4.0):
            q = line.interpolate(s); a, b = line.interpolate(max(0, s - 1)), line.interpolate(min(line.length, s + 1))
            d = np.array((b.x - a.x, b.y - a.y)); d /= np.linalg.norm(d) or 1
            nrm = np.array((-d[1], d[0])) * sg
            p = np.array((q.x, q.y)) + nrm * (r['w'] / 2 + .9)
            out = np.array((q.x, q.y)) + nrm * (r['w'] / 2 + 4.5)
            drop = float(np.interp(s, cum, [c[2] for c in pts])) - float(ground(*out, DTM)) if np.abs(out).max() < 895 else 0
            if drop > 1.5 and free(p[0], p[1], .35, 1.0) and math.hypot(p[0] - 10, p[1] + 20) > 90:
                run.append([round(float(p[0]), 2), round(float(p[1]), 2)])
            else:
                flush()
                if r.get('hw') in ('primary', 'secondary') and int(s) % 48 < 4 and free(p[0], p[1], .6, 1.0) \
                        and not any(near_building(p[0], p[1], k) for k in (45,)):
                    item('marker', p[0], p[1], ang=round(math.atan2(d[1], d[0]), 3))
        flush()
# baloty w foliach przy drodze na zachodzie (policzone na ortofoto)
for px, py in [(205, 370), (255, 385), (312, 375), (290, 405), (350, 397), (505, 405), (540, 382), (600, 450), (630, 410), (660, 425), (685, 405)]:
    item('bale', -560 + px / 10, 110 - py / 10, ang=round(float(rng.uniform(0, 3.14)), 2))

# rynek: kwadratowe donice drzew i luk slupkow na nosie wyspy
from market import MARKET_TREES, NOSE
for x, n in MARKET_TREES:
    item('treebed', x, n, ang=round(math.radians(-42), 3))
for line in NOSE:
    L = LineString(line)
    for d in np.arange(0, L.length, 1.6):
        c = L.interpolate(d)
        if not near_building(c.x, c.y, .4):
            item('bollard', c.x, c.y)

# drogowskazy (nazwy z OSM destination/place; ustawienie i dobor nazw przy moscie zgadywane)
def dirsign(x, n, names, toward=None, left=False):
    q, v, w = road_dir(x, n)
    if toward is not None and np.dot(v, np.array(toward) - np.array(q)) < 0: v = -v
    t = np.array(v); right = np.array((t[1], -t[0]))
    offs = (w / 2 + 1.3, w / 2 + 2.0, -(w / 2 + 1.3), w / 2 + 3.0)
    for off in ([-o for o in offs] if left else offs):
        for shift in (0, 3, -3, 6, -6):
            p = np.array(q) + right * off + t * shift
            if free(p[0], p[1], .35, .6, 2.4):
                item('dirsign', p[0], p[1], ang=round(math.atan2(-t[1], -t[0]), 3), names=names)
                return
    print('brak miejsca na drogowskaz', x, n)
dirsign(-202, -40, [['PĄGOWIEC', 0], ['KIELCE 764', -1]], toward=(-260, -120), left=True)
dirsign(815, -350, [['KIELCE 764', 1], ['STASZÓW 764', -1]], toward=(860, -360))
dirsign(795, -338, [['RAKÓW', 0]], toward=(700, -300))
dirsign(-415, 815, [['STASZÓW 764', 1], ['POŁANIEC', 1]], toward=(-380, 860))

# sienienskiego_1: slup ze znakiem 40 po prawej i latarnia po lewej
ITEMS[:] = [i for i in ITEMS if not (i.get('sign') == 'limit40' and math.hypot(i['x'] + 43, i['n'] - 446) < 35)]
_near = sorted(POLES, key=lambda p: math.hypot(p['x'] + 43, p['n'] - 446))[:2]
item('pole', -43.0, 446.0, kind='wir', top=9.0, ang=0.6, lamp=None, brace=False)
for q in _near:
    if math.hypot(q['x'] + 43, q['n'] - 446) < 70:
        for dz in (-.15, -.4):
            SPANS.append({'a': [-43.0, 446.0, round(float(ground(-43, 446)) + 9.0 + dz, 2)],
                          'b': [round(q['x'], 2), round(q['n'], 2), round(q['g'] + q['top'] + dz, 2)], 'sag': .3})
_r = road_dir(-43, 446)
_t = np.array((_r[0][0] + 43, _r[0][1] - 446)); _t /= np.linalg.norm(_t)
item('sign', -43 + _t[0] * .4, 446 + _t[1] * .4, sign='limit40', ang=round(math.radians(-60), 3))
_p = np.array((-53.0, 440.0)); _r = road_dir(*_p); _t = np.array(_r[0]) - _p; _t /= np.linalg.norm(_t)
while near_building(_p[0], _p[1], .3): _p += _t * .3
item('lamp', _p[0], _p[1], ang=round(math.atan2(_t[1], _t[0]), 3))

# nic nie stoi "pod" plyta mostu
DECKS = [Polygon(d['poly']) for d in MAP.get('decks', [])]
ITEMS[:] = [i for i in ITEMS if not any(d.contains(Point(i['x'], i['n'])) for d in DECKS)]

json.dump({'items': ITEMS, 'spans': SPANS}, open(f'{ROOT}/tools/place_props.json', 'w'), separators=(',', ':'))
json.dump({'spans': SPANS}, open(f'{ROOT}/game/world/wires.json', 'w'), separators=(',', ':'))
import collections
C = collections.Counter(i['t'] + (':' + i['sign'] if 'sign' in i else '') for i in ITEMS)
print(dict(C))
print('przewody: odcinki', len(SPANS), 'w tym przylacza', len(SPANS) - n_line)

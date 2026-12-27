"""Uklad ogrodzen -> tools/place_fences.json (czyta go blender/fences.py i tools/place_veg.py dla zywoplotow).
Fronty: linie odsuniete od ulic tam, gdzie stoja domy; boki: prostopadle miedzy posesjami (zgadywane);
okolice Podole: granice dzialek ULDK; ogrodzenia z OSM; mur cmentarza. Nic w strefie Podole 10 (podole10.glb)."""
import json, math, os, sys
import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import unary_union
from place_common import *
from world_common import osm

rng = np.random.default_rng(11)
OSM = osm()
WAY = {w['id']: w for w in OSM if not w.get('node') and not w.get('rel')}

excl = [PODOLE_ZONE.buffer(1.2)]
excl.append(Point(64, 178).buffer(80))                                   # rynek: pierzeje bez plotow
excl.append(Polygon(WAY[292470315]['p']).buffer(6))                      # mur koscielny (landmarks)
excl.append(Polygon(WAY[373731582]['p']).buffer(4))                      # mur sw. Anny (landmarks)
for w in OSM:
    t = w['tags']
    if not w.get('node') and len(w['p']) > 3 and (t.get('amenity') in ('parking', 'fire_station', 'fountain', 'marketplace')
                                                  or t.get('landuse') in ('retail',) or t.get('leisure') == 'playground'):
        excl.append(Polygon(w['p']).buffer(1.0))
for d in MAP.get('decks', []):
    excl.append(Polygon(d['poly']).buffer(3))
for f in ('colliders_landmarks',):
    p = f'{B}/{f}.json'
    if os.path.exists(p):
        for c in json.load(open(p)):
            g = Polygon(c['p']) if c['t'] == 'poly' and len(c['p']) > 2 else LineString([c['a'], c['b']]) if c['t'] == 'seg' else Point(c['c']) if c['t'] == 'cyl' else None
            if g is not None:
                excl.append(g.buffer(1.0))
EXCL = unary_union(excl)
shapely.prepare(EXCL)

def allowed(x, n, road=.75, build=.3):
    if abs(x) > 880 or abs(n) > 880: return False
    p = Point(x, n)
    if EXCL.contains(p) or ROUTE.distance(p) < 2.8: return False
    if int(surf(x, n)) in (1, 2, 6): return False
    if road_clear(x, n) < road: return False
    if near_building(x, n, build): return False
    return True

def samples(line, step=.5):
    L = line.length
    return [tuple(line.interpolate(s).coords[0]) for s in np.arange(0, L + 1e-6, step)]

occ = {}
def taken(x, n, d=1.3, run=None):
    k = (int(x // 2), int(n // 2))
    for u in (-1, 0, 1):
        for v in (-1, 0, 1):
            for a, b, r in occ.get((k[0] + u, k[1] + v), ()):
                if r != run and (a - x) ** 2 + (b - n) ** 2 < d * d:
                    return True
    return False

def mark(pts, run):
    for x, n in pts:
        occ.setdefault((int(x // 2), int(n // 2)), []).append((x, n, run))

def split(pts, ok):
    out, cur = [], []
    for p, o in zip(pts, ok):
        if o: cur.append(p)
        else:
            if len(cur) > 1: out.append(cur)
            cur = []
    if len(cur) > 1: out.append(cur)
    return out

def simplify(pts):
    return [[round(a, 2), round(b, 2)] for a, b in LineString(pts).simplify(.08).coords]

RUNS, GATES = [], []
RID = [0]
COLS = dict(panel=['#a7a49c', '#b5ae9f', '#8f8d87', '#bdb9ae'], mesh=['#6f7470', '#4d5a4c', '#8a8d8a'],
            bars=['#6b2a24', '#2b292a', '#54342a', '#3a3c3f', '#7a3029'], picket=['#7a2a26', '#6a4a32', '#8c6a46', '#4e3426'],
            hedge=['#3f5a2a'])
GATE_COL = ['#8f231f', '#5a2322', '#4a3026', '#2b2a2c', '#d8d6cf', '#5b3f30', '#394a3a']

def style(kind):
    if kind == 'front':
        t = rng.choice(['bars', 'mesh', 'picket', 'panel', 'hedge'], p=[.40, .19, .13, .18, .10])
    else:
        t = rng.choice(['mesh', 'panel', 'picket'], p=[.62, .28, .10])
    h = dict(panel=rng.uniform(1.6, 2.0), mesh=rng.uniform(1.25, 1.55), bars=rng.uniform(1.35, 1.65), picket=rng.uniform(1.2, 1.5),
             hedge=rng.uniform(1.3, 1.8))[t]
    return str(t), round(float(h), 2), str(rng.choice(COLS[t])), int(rng.integers(3))

def add_run(pts, kind, st=None):
    if len(pts) < 2 or LineString(pts).length < 1.4: return
    t, h, col, var = st or style(kind)
    RUNS.append({'type': t, 'h': h, 'col': col, 'var': var, 'kind': kind, 'p': simplify(pts)})

PARC = [shape(f['geometry']) for f in jload('data/build/parcels.geojson')['features']]
PARC_U = unary_union([p.buffer(1.0) for p in PARC]).buffer(-1.0)
shapely.prepare(PARC_U)

# ---------------------------------------------------------------- 1) mur cmentarza i ogrodzenia z OSM
def ring_runs(wid, st, gates=(), road=.3):
    p = [tuple(q) for q in WAY[wid]['p']]
    pts = samples(LineString(p))
    ok = [road_clear(x, n) > road and not near_building(x, n, .2) and all(math.hypot(x - gx, n - gn) > gw / 2 for gx, gn, gw in gates) for x, n in pts]
    for r in split(pts, ok):
        add_run(r, 'osm', st); mark(r, -1)
ring_runs(225855173, ('wall', 1.9, '#e6e2d6', 0), gates=[(81, 688, 4.2), (81, 684, 2)])
for wid in (1111710906, 1111710913, 1111710914):
    ring_runs(wid, ('mesh', 1.6, '#6f7470', 0))

# ---------------------------------------------------------------- 2) granice dzialek (ULDK) przy Podole / Buznicznej
edges, seen = [], set()
for poly in PARC:
    for g in getattr(poly, 'geoms', [poly]):
        c = list(g.exterior.coords)
        for a, b in zip(c, c[1:]):
            k = tuple(sorted([(round(a[0]), round(a[1])), (round(b[0]), round(b[1]))]))
            if k not in seen:
                seen.add(k); edges.append((a, b))
for a, b in sorted(edges, key=lambda e: -math.dist(*e)):
    if math.dist(a, b) < 2.5: continue
    pts = samples(LineString([a, b]))
    rid = RID[0] = RID[0] + 1
    ok = [allowed(x, n, .55) and not taken(x, n, 1.3) and near_building(x, n, 30) for x, n in pts]
    for r in split(pts, ok):
        if LineString(r).length < 2.5: continue
        front = min(road_clear(x, n, foot=False) for x, n in r[::max(1, len(r) // 4)]) < 3.5
        add_run(r, 'front' if front else 'side'); mark(r, rid)
nparc = len(RUNS)

# ---------------------------------------------------------------- 3) fronty ulic
STREET = {'residential', 'unclassified', 'tertiary', 'secondary', 'primary', 'living_street'}
def built_behind(p, nx, nn):
    return any(near_building(p[0] + nx * d, p[1] + nn * d, 9) for d in (6, 16))

order = sorted(range(len(ROADS)), key=lambda i: -LineString([q[:2] for q in ROADS[i]['p']]).length)
chunks = []
for ri in order:
    r = ROADS[ri]
    if r.get('hw') not in STREET or r.get('bridge'): continue
    line = LineString([q[:2] for q in r['p']])
    if line.length < 12: continue
    for side in (1, -1):
        off = line.offset_curve(side * (r['w'] / 2 + 1.7), join_style='round')
        for part in getattr(off, 'geoms', [off]):
            if part.length < 4: continue
            pts = samples(part)
            ok = []
            rid = RID[0] = RID[0] + 1
            for i, p in enumerate(pts):
                q = line.interpolate(line.project(Point(p)))
                dx, dn = p[0] - q.x, p[1] - q.y; l = math.hypot(dx, dn) or 1
                ok.append(not PARC_U.contains(Point(p)) and allowed(*p) and not taken(*p, 1.6, rid)
                          and (i % 4 != 0 or True) and built_behind(p, dx / l, dn / l))
            for run in split(pts, ok):
                L = LineString(run).length
                if L < 3: continue
                mark(run, rid)
                # podzial na posesje po 13-24 m
                i0 = 0
                while i0 < len(run) - 3:
                    n = int(rng.uniform(13, 24) * 2)
                    if len(run) - i0 - n < 14: n = len(run) - i0
                    chunk = run[i0:i0 + n + 1]; i0 += n
                    q = line.interpolate(line.project(Point(chunk[0])))
                    dx, dn = chunk[0][0] - q.x, chunk[0][1] - q.y; l = math.hypot(dx, dn) or 1
                    chunks.append((chunk, (dx / l, dn / l)))

for chunk, out in chunks:
    st = style('front')
    m = len(chunk)
    if m >= 19:                                                # brama wjazdowa + furtka
        gw, ww = 6 + int(rng.integers(3)), 2
        i0 = int(rng.integers(3, m - gw - ww - 4))
        a, b, c = chunk[i0], chunk[i0 + gw], chunk[i0 + gw + 1 + ww]
        gcol = str(rng.choice(GATE_COL))
        gstyle = 'sheet' if rng.random() < .45 or st[0] in ('panel', 'picket') else 'bars'
        GATES.append({'a': [round(v, 2) for v in a], 'b': [round(v, 2) for v in b], 'h': round(st[1] + .1, 2), 'style': gstyle, 'col': gcol})
        GATES.append({'a': [round(v, 2) for v in chunk[i0 + gw + 1]], 'b': [round(v, 2) for v in c], 'h': round(st[1] + .05, 2), 'style': gstyle, 'col': gcol, 'wicket': True})
        add_run(chunk[:i0 + 1], 'front', st)
        add_run(chunk[i0 + gw:i0 + gw + 2], 'front', st)
        add_run(chunk[i0 + gw + 1 + ww:], 'front', st)
    else:
        add_run(chunk, 'front', st)

# ---------------------------------------------------------------- 4) boki posesji (polozenie zgadywane)
for chunk, (ox, on) in chunks:
    if rng.random() > .75: continue
    x0, n0 = chunk[0]
    pts = [(x0 + ox * s, n0 + on * s) for s in np.arange(0, rng.uniform(12, 30), .5)]
    rid = RID[0] = RID[0] + 1
    run = []
    for i, p in enumerate(pts):
        if PARC_U.contains(Point(p)) or not allowed(*p) or (i > 4 and taken(*p, 1.2, rid)): break
        run.append(p)
    if len(run) > 9:
        add_run(run, 'side'); mark(run, rid)

# usun rownolegle dublety (np. dwie granice dzialek 1 m od siebie)
def heading(line, d):
    a, b = line.interpolate(max(0, d - .5)), line.interpolate(min(line.length, d + .5))
    return math.atan2(b.y - a.y, b.x - a.x)
kept, KL, grid, dropped = [], [], {}, 0.0
for r in sorted(RUNS, key=lambda r: (r['type'] != 'wall', -LineString(r['p']).length)):
    line = LineString(r['p']); ds = np.arange(0, line.length + 1e-6, .5); pts, ok = [], []
    for d in ds:
        q = line.interpolate(d); h = heading(line, d); bad = False
        k = (int(q.x // 3), int(q.y // 3))
        for u in (-1, 0, 1):
            for v in (-1, 0, 1):
                for a, b, hh in grid.get((k[0] + u, k[1] + v), ()):
                    if (a - q.x) ** 2 + (b - q.y) ** 2 < 1.7 and abs(math.sin(hh - h)) < .5:
                        bad = True; break
                if bad: break
            if bad: break
        pts.append((q.x, q.y)); ok.append(not bad)
    for run in split(pts, ok):
        L = LineString(run)
        if L.length < 1.4: continue
        kept.append(dict(r, p=simplify(run)))
        for d in np.arange(0, L.length + 1e-6, .5):
            q = L.interpolate(d); grid.setdefault((int(q.x // 3), int(q.y // 3)), []).append((q.x, q.y, heading(L, d)))
RUNS = kept
# ---------------------------------------------------------------- konkretne ploty ze zdjec (docs/ref)
def side_line(street, anchor, n0, n1, east, extra=1.3):
    """linia obok jezdni `street` przy punkcie anchor, dla n w [n0, n1], po stronie wschodniej (east=1) lub zachodniej (-1)."""
    best = min((r for r in ROADS if r['name'] == street), key=lambda r: LineString([q[:2] for q in r['p']]).distance(Point(anchor)))
    line = LineString([q[:2] for q in best['p']]); pts = []
    for d in np.arange(0, line.length + .01, .5):
        c = line.interpolate(d)
        if not (n0 <= c.y <= n1) or c.distance(Point(anchor)) > 45: continue
        a, b = line.interpolate(max(0, d - .5)), line.interpolate(min(line.length, d + .5))
        t = np.array((b.x - a.x, b.y - a.y)); t /= np.linalg.norm(t)
        nv = np.array((t[1], -t[0]))
        if nv[0] * east < 0: nv = -nv
        pts.append(tuple(np.array((c.x, c.y)) + nv * (best['w'] / 2 + extra)))
    pts.sort(key=lambda q: q[1])
    return pts

def cut(zone):
    """usuwa ploty i bramy w strefie."""
    out = []
    for r in RUNS:
        line = LineString(r['p'])
        if not line.intersects(zone): out.append(r); continue
        rest = line.difference(zone)
        for g in getattr(rest, 'geoms', [rest]):
            if g.length > 1.2: out.append(dict(r, p=[[round(a, 2), round(b, 2)] for a, b in g.coords]))
    RUNS[:] = out
    GATES[:] = [g for g in GATES if not LineString([g['a'], g['b']]).intersects(zone)]

def named(pts, type_, h, col, var=0):
    if len(pts) < 2: return
    ds = LineString(pts)
    samples = [ds.interpolate(d) for d in np.arange(0, ds.length + .01, .5)]
    ok = [not near_building(c.x, c.y, .15) and road_clear(c.x, c.y) > .5 for c in samples]
    for run in split([(c.x, c.y) for c in samples], ok):
        if LineString(run).length > 1.4:
            RUNS.append({'type': type_, 'h': h, 'col': col, 'var': var, 'kind': 'ref', 'p': simplify(run)})

def street(name, anchor, n0, n1, east, parts):
    pts = side_line(name, anchor, n0, n1, east)
    if len(pts) < 2: print('brak linii', name); return
    cut(LineString(pts).buffer(3.2, cap_style='flat'))
    for a, b, type_, h, col, var in parts:
        named(side_line(name, anchor, a, b, east), type_, h, col, var)

def ref(pts, type_, h, col, var=0):
    RUNS.append({'type': type_, 'h': h, 'col': col, 'var': var, 'kind': 'ref', 'p': [[round(float(v), 2) for v in q] for q in pts]})

def road_of(name, anchor):
    return min((r for r in ROADS if r['name'] == name), key=lambda r: LineString([q[:2] for q in r['p']]).distance(Point(anchor)))

# Bardzka (bardzka_1, kamera dopasowana): czerwona blacha i szaro-rozowe plyty po prawej; przed domkiem nic
cut(LineString([(141.6, 399.4), (148.5, 419.3), (152.5, 430.8)]).buffer(3.5))
cut(Polygon([(128, 399), (141, 420), (147, 434), (141, 437), (126, 414), (123, 402)]))
ref([(148.5, 419.3), (150.3, 424.5)], 'sheet', 1.85, '#9e2a2c')
named([(141.6, 399.4), (148.5, 419.3)], 'panel', 1.75, '#b9aca8', 1)
# Sienienskiego (sienienskiego_1): biale bramy w romby po pn-wsch., bordowe sztachety na murku po lewej od domu na polnoc
cut(road_side := LineString([q[:2] for q in road_of('Jana Sienieńskiego', (-42, 437))['p']]).intersection(box(-75, 425, -30, 470)).buffer(6.5))
cut(box(-47, 434, -30, 450))
ref([(-45.6, 449.9), (-39.0, 448.0)], 'sheet', 1.65, '#dfe1de', 1)
named(side_line('Jana Sienieńskiego', (-48, 450), 442.5, 470, -1, 1.5), 'picket', 1.5, '#8c343c', 2)
# Buzniczna (buzniczna_1): wysoka szara plyta przed budynkiem gospodarczym; po lewej prety jak bylo
street('Buźniczna', (86, -44), -57, -32, -1, [(-57, -32, 'bars', 1.4, '#a4685c', 1)])
cut(box(83.2, -59, 94, -34.5))
ref([(84.6, -45.1), (87.6, -45.7)], 'panel', 2.4, '#9a9a96', 1)
# Kosciuszki (kosciuszki_1): przed domem po prawej nie ma plotu
cut(box(207, 286, 222.5, 300))
# Mlynska (mlynska_1): tylko czerwona porecz przy drzwiach bordowego domku
h_ = min(BUILDINGS, key=lambda g: g.distance(Point(-75, 105)))
L_ = h_.exterior; d_ = L_.project(Point(-75, 105))
c_, e_ = L_.interpolate(d_), L_.interpolate(d_ + .5)
t_ = np.array((e_.x - c_.x, e_.y - c_.y)); t_ /= np.linalg.norm(t_); nv_ = np.array((t_[1], -t_[0]))
if h_.contains(Point(*(np.array((c_.x, c_.y)) + nv_ * .3))): nv_ = -nv_
m_ = np.array((c_.x, c_.y)) + nv_ * .55
cut(Point(*m_).buffer(4.5))
RAIL = [m_ - t_ * 1.7, m_ + t_ * 1.7]
# remiza: otwarty plac, za nim mur z czerwonej cegly (osp_sv_1)
cut(Polygon([(64, 6), (92, 6), (90, -7.5), (82, -10.5), (66, 2)]))
RUNS.append({'type': 'wall', 'h': 1.55, 'col': '#c9a79c', 'var': 1, 'kind': 'ref', 'p': [[69.5, 2.2], [81.5, -7.6]]})
# nic nie stoi na chodniku (mury z OSM zostaja)
import world_vectors as WV
_s = WV.build_surfaces()[0]
WALK = unary_union([_s['walk'], _s['walk_red']]).buffer(.08)
_walls = [r for r in RUNS if r['type'] == 'wall']
RUNS[:] = [r for r in RUNS if r['type'] != 'wall']
cut(WALK)
RUNS.extend(_walls)
ref(RAIL, 'rail', 1.0, '#8a2a2e')
# Buzniczna 13: rozowordzawe prety po zach., tuz ZA chodnikiem
for _extra in np.arange(1.3, 4.0, .2):
    _pts = side_line('Buźniczna', (86, -44), -53, -33, -1, float(_extra))
    if _pts and LineString(_pts).intersection(WALK).length < .5:
        named(_pts, 'bars', 1.4, '#a4685c', 1); print('Buzniczna: prety za chodnikiem, odsuniecie', round(float(_extra), 1)); break
json.dump({'runs': RUNS, 'gates': GATES}, open(f'{ROOT}/tools/place_fences.json', 'w'), separators=(',', ':'))
import collections
L = collections.Counter()
for r in RUNS: L[r['type']] += LineString(r['p']).length
print('odcinki', len(RUNS), '(dzialki', nparc, ') bramy/furtki', len(GATES), 'dlugosci m', {k: int(v) for k, v in L.items()}, 'razem', int(sum(L.values())))

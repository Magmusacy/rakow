"""Model wektorowy: osie drog (wygladzone), szerokosci z ortofoto, powierzchnie (union bez nakladek), chodniki,
rondo, rynek, mosty. Szerokosci i poligony reczne mierzone na orto 20 cm."""
import json, math, os
import numpy as np
import shapely
import shapely.ops
from shapely.geometry import LineString, Polygon, Point, MultiPolygon, box, shape
from shapely.ops import unary_union
from world_common import osm, BUILD

S = osm()
WAYS = {}
for w in S:
    if not w.get('rel') and not w.get('node'):
        WAYS[w['id']] = w

BUILDINGS = [Polygon(w['p']).buffer(0) for w in S if 'building' in w['tags'] and not w.get('node') and len(w['p']) >= 4
             and abs(w['p'][0][0]) < 960 and abs(w['p'][0][1]) < 960 and w['tags']['building'] != 'roof']


def official_buildings():
    """obrysy EGiB i LoD2 (te modeluje agent budynkow), jesli sa."""
    egib, lod2 = [], []
    p = f'{BUILD}/egib_buildings.geojson'
    if os.path.exists(p):
        egib = [shape(f['geometry']).buffer(0) for f in json.load(open(p))['features']]
    p = f'{BUILD}/buildings_lod2.json'
    if os.path.exists(p):
        lod2 = [Polygon([q[:2] for q in s['rings'][0]]).buffer(0) for b in json.load(open(p)) for s in b['surfaces']
                if s['type'] == 'ground' and len(s['rings'][0]) > 3]
    return egib, lod2


EGIB, LOD2 = official_buildings()
FOOTPRINTS = BUILDINGS + EGIB + LOD2   # suma: nic nawierzchniowego nie wchodzi w sciany

# ---------------------------------------------------------------- klasyfikacja drog
# kind: asphalt | asphalt_worn | sett | concrete_ground | paving | paving_slabs | g_track | dirt (tylko splat)
PODOLE = {225855160, 112102786, 35762665}
WIDTH_ID = {
    225855160: 4.4, 112102786: 4.5, 35762665: 4.6,
    760: 0,
    35760451: 4.2, 292470312: 4.6, 225855166: 4.6, 1073321577: 4.4, 1561716713: 4.6,
    396452841: 6.2, 628522444: 6.6,
    112102754: 5.8, 210581993: 6.4, 112102822: 6.8, 383134447: 6.4, 437080068: 5.8, 1380041355: 5.6, 437080070: 5.6,
    1111529436: 2.7, 210581991: 5.2,
    35713554: 4.4,
    292470322: 6.0, 112102808: 6.0,                  # Osiedle 70-lecia, measured on the aerial photo
}
COBBLE = {35712820, 112102747, 628522433, 628522434, 1232148319, 35761577}
NAMED_WIDTH = {'Podole': 4.5, 'Buźniczna': 4.3, 'Osiedle 70-lecia Niepodległości': 5.6, 'Jana Sienieńskiego': 5.2,
               'Tadeusza Kościuszki': 5.4, 'Listopadowa': 5.0, 'Leśna': 4.6, 'Bardzka': 5.0, 'Ogrodowa': 4.6,
               '400-lecia Rakowa': 5.0, 'Kolejowa': 4.8, 'Górki': 4.6, 'Targowa': 4.6, 'Jana Chicińskiego': 4.4}
EMBANK_TRACK = {359226929, 1229262309}
# przechodzi srodkiem tylnej bramy Podole 10 (blender/podole10.py: x 8.25..11.75, n ~ -52.5)
# trasa przejazdu przez Podole 10 (brama -> podworko -> tylna brama), z data/build/route_podole.json
# (blender/podole10.py); ostatnie 2 punkty doprowadzaja do drogi na wale
EXIT_PATH = [tuple(q) for q in json.load(open(f'{BUILD}/route_podole.json'))['route']] 


def classify(wid, t):
    """-> (kind, width) albo None."""
    hw = t.get('highway')
    if hw is None or hw in ('bus_stop', 'crossing', 'steps', 'rest_area', 'street_lamp') or t.get('area') == 'yes':
        return None
    name = t.get('name', '')
    surf = t.get('surface', '')
    if t.get('junction') == 'roundabout':
        return None
    kind, w = None, None
    if hw == 'primary':
        kind, w = 'asphalt', 7.2 if t.get('oneway') != 'yes' else 4.6
    elif hw == 'secondary':
        kind, w = 'asphalt', 6.6
    elif hw == 'tertiary':
        kind, w = 'asphalt', 6.0 if t.get('oneway') != 'yes' else 4.4
        if surf == 'paving_stones':
            kind = 'sett'
    elif hw in ('residential', 'unclassified', 'living_street'):
        kind, w = 'asphalt_worn', NAMED_WIDTH.get(name, 4.8)
        if wid in COBBLE or surf in ('sett', 'cobblestone:flattened', 'paving_stones'):
            kind, w = 'sett', 5.6 if 'Plac' not in name else 6.2
        elif surf == 'concrete:plates':
            kind = 'concrete_ground'
        elif surf in ('unpaved', 'gravel', 'ground'):
            kind, w = 'g_track', 4.2
        if t.get('oneway') == 'yes' and name == 'Jana Sienieńskiego':
            kind, w = 'asphalt', 4.4
    elif hw == 'service':
        if surf == 'paving_stones':
            kind, w = 'paving', 3.6
        elif surf in ('ground', 'sand', 'compacted', 'dirt'):
            kind, w = 'g_track', 2.8
        else:
            kind, w = 'concrete_ground', 3.2
    elif hw == 'track':
        g = t.get('tracktype', '')
        if surf == 'paved':
            kind, w = 'concrete_ground', 3.2
        elif wid in EMBANK_TRACK:
            kind, w = 'g_track', 3.1
        elif surf in ('gravel', 'fine_gravel') or g in ('grade1', 'grade2'):
            kind, w = 'g_track', 3.0
        else:
            kind, w = 'dirt', 2.6
    elif hw in ('footway', 'path', 'cycleway', 'pedestrian'):
        if t.get('footway') == 'crossing':
            return None
        if hw == 'cycleway':
            kind, w = ('paving', 2.5) if surf != 'asphalt' else ('asphalt_worn', 2.5)
        elif surf in ('sand', 'ground', 'dirt', 'grass'):
            kind, w = 'dirt', 1.2
        elif surf == 'paving_stones':
            kind, w = 'paving_slabs', 1.8
        elif hw == 'path':
            kind, w = 'dirt', 1.0
        else:
            kind, w = 'paving', 1.6
    if kind is None:
        return None
    if 'width' in t and hw in ('track', 'path'):
        try:
            w = max(2.2, float(t['width']))
        except ValueError:
            pass
    if wid in PODOLE:
        kind = 'concrete_ground'  # stary jasny beton jak na placu przed brama
    w = WIDTH_ID.get(wid, w)
    return kind, w


# strona chodnika wzgledem kierunku way: (lewa, prawa) szerokosc [m], 0 = brak
SIDEWALKS = {
    112102822: (2.2, 2.2), 210581993: (2.0, 2.0), 383134447: (2.0, 2.0),
    112102754: (1.6, 1.6), 1232148319: (1.6, 1.4), 35712820: (1.5, 1.5), 112102747: (1.5, 1.5),
    112102716: (1.4, 1.4), 628522434: (1.4, 1.4), 35761577: (1.5, 1.5),
    396452841: (2.2, 2.2), 112102756: (1.4, 1.4), 396452840: (1.4, 1.4),
    225855160: (1.3, 0), 112102786: (1.4, 0), 35762665: (1.4, 0),
    35760451: (0, 1.3), 225855166: (0, 1.3), 1073321577: (0, 1.2),
    225855169: (1.3, 1.3), 210581468: (1.5, 0), 437080068: (0, 0),
    112102847: (0, 0), 112102784: (0, 2.0), 1098728019: (0, 2.0), 1173004201: (0, 2.0), 35761256: (2.0, 0),
    245376276: (1.8, 0), 112102676: (0, 1.8),
    112102730: (1.6, 0), 112102808: (1.6, 0), 112102828: (1.6, 0),
}
RED_PAVING = {112102822, 210581993, 383134447, 35760451, 225855166, 1073321577}

# ---------------------------------------------------------------- reczne poligony (z kadrow orto)
def _px(pts, ox, on, k):
    return [(px / k + ox, on - py / k) for px, py in pts]

# rynek: kadr srodek (55,185) polowa 110 m, 1600 px
_R = lambda pts: _px(pts, -55.0, 295.0, 1600 / 220)
RYNEK = Polygon(_R([(668, 258), (708, 188), (765, 232), (1000, 455), (1215, 690), (1420, 890), (1482, 978),
                    (1350, 1095), (1150, 1290), (935, 1505), (700, 1305), (335, 1022), (195, 970), (400, 660)])).buffer(0)
RYNEK_GRASS = Polygon(_R([(712, 450), (738, 510), (736, 580), (700, 635), (640, 685), (610, 725), (575, 782), (522, 820),
                          (480, 832), (442, 836), (520, 725), (620, 580)])).buffer(0)
RYNEK_PARK = Polygon(_R([(445, 940), (572, 903), (618, 906), (738, 966), (862, 1003), (1025, 992), (1118, 1002),
                         (1212, 1045), (1130, 1125), (1005, 1290), (940, 1322), (880, 1308), (740, 1195), (625, 1105),
                         (460, 955)])).buffer(0)
FOUNTAIN = (38.3, 192.3)
MARKET_HALL = Polygon(_R([(828, 555), (862, 530), (1162, 842), (1128, 872)]))

# Podole przy bramie: betonowy plac na koncu ulicy (kadr srodek (2,-8), polowa 35 m)
_P = lambda pts: _px(pts, -33.0, 27.0, 1600 / 70)
PODOLE_APRON = Polygon(_P([(705, 262), (790, 335), (762, 385), (712, 455), (672, 515), (650, 560), (620, 580),
                           (520, 505), (505, 455), (420, 440), (445, 385), (540, 335), (650, 300)])).buffer(0)

ROUNDABOUTS = [dict(c=(824.4, -360.6), r_in=17.9, r_out=22.6, r_apron=16.0),
               dict(c=(-431.0, 828.3), r_in=17.9, r_out=22.6, r_apron=16.0)]
# wyspy rozdzielajace (kadry orto 1600 px, polowa 80 m)
_A = lambda pts: _px(pts, 750.0, -285.0, 10.0)
_B = lambda pts: _px(pts, -510.0, 908.0, 10.0)
ISLANDS = [Polygon(_A([(398, 562), (555, 628), (532, 662), (495, 640)])),
           Polygon(_A([(912, 372), (925, 385), (908, 598), (822, 538)])),
           Polygon(_A([(956, 862), (1110, 962), (880, 942)])),
           Polygon(_B([(310, 643), (575, 722), (492, 802)])),
           Polygon(_B([(1062, 660), (915, 866), (872, 764)])),
           Polygon(_B([(778, 1127), (815, 1114), (870, 1265), (858, 1268)]))]

PARK_AREAS = []
for w in S:
    t = w['tags']
    if not w.get('node') and t.get('amenity') == 'parking' and len(w['p']) >= 4 and np.abs(w['p']).max() < 900:
        surf = t.get('surface', '')
        mat = {'asphalt': 'asphalt_worn', 'paving_stones': 'paving', 'gravel': 'g_track', 'ground': 'g_track',
               'sand': 'g_track', 'unpaved': 'g_track'}.get(surf, 'concrete_ground')
        PARK_AREAS.append((mat, Polygon(w['p']).buffer(0)))

PEDESTRIAN = [Polygon(w['p']).buffer(0) for w in S if not w.get('node') and w['tags'].get('highway') == 'pedestrian'
              and w['tags'].get('area') == 'yes' and w['id'] != 371774149]


# ---------------------------------------------------------------- osie
def densify(p, step=0.8):
    p = np.asarray(p, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    if d[-1] < 1e-6:
        return p[:1]
    n = max(int(math.ceil(d[-1] / step)), 1)
    s = np.linspace(0, d[-1], n + 1)
    return np.stack([np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])], 1)


def smooth(p, sigma_m, step=0.8):
    q = p.copy()
    it = int((sigma_m / step) ** 2 * 2)
    for _ in range(it):
        q[1:-1] = 0.25 * q[:-2] + 0.5 * q[1:-1] + 0.25 * q[2:]
    return q


# axis corrections measured on the aerial photo where OSM runs beside the real carriageway:
# way id -> (distance along the way [m], shift to the left of its direction [m]); zero at both ends (junctions stay)
AXIS_SHIFT = {
    35713554: [(0, 0), (120, 0), (190, 0.45), (260, 0.75), (300, 1.1), (350, 1.15), (390, 0.8), (420, 0.95), (460, 0.9), (480, 0.25), (492, 0)],   # Pagowiec, to the SW
}


# stretches measured anew on the aerial photo (+-0.5 m): way id -> points [x, n] that replace the way between their ends
AXIS_REPLACE = {
    292470322: [(-687.2, 648.1), (-665.2, 642.2), (-650.3, 637.8), (-628.1, 631.2)],
    112102808: [(-650.3, 637.8), (-646.3, 654), (-643.5, 665), (-640, 677.5), (-636.6, 690), (-633, 702), (-629, 717.5)],
}


def shift_axes():
    key = lambda q: (round(float(q[0]) * 5), round(float(q[1]) * 5))
    moved = {}
    for wid, pts in AXIS_REPLACE.items():
        old = np.asarray(LineString(np.vstack([WAYS[wid]['p']])).segmentize(2.0).coords)
        line = LineString(old)
        a, b = (line.project(Point(pts[0])), line.project(Point(pts[-1])))
        if a > b:                                                   # the way runs the other way round
            pts, a, b = pts[::-1], b, a
        a, b = (0, b) if a < 3 else (a, b)                          # an end at a junction: replace to the end of the way
        b = line.length if b > line.length - 3 else b
        d = np.array([line.project(Point(q)) for q in old])
        new = LineString(pts)
        for q, s in zip(old, d):
            if a - 14 <= s <= b + 14:
                moved[key(q)] = np.array(new.interpolate(new.project(Point(q))).coords[0]) - q
        WAYS[wid]['p'] = np.vstack([old[d < a - 14], np.array(pts, float), old[d > b + 14]])
    for wid, table in AXIS_SHIFT.items():
        p = densify(WAYS[wid]['p'], 4.0)
        keep = np.asarray(WAYS[wid]['p'], float)                    # original nodes stay as vertices (side roads meet them)
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(keep, axis=0).T))]
        dd = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        t = np.unique(np.r_[d, dd[np.abs(dd[:, None] - d[None]).min(1) > 0.7]])
        p = np.stack([np.interp(t, d, keep[:, 0]), np.interp(t, d, keep[:, 1])], 1)
        q = np.gradient(p, axis=0)
        q /= np.linalg.norm(q, axis=1)[:, None] + 1e-9
        off = np.interp(t, *np.array(table, float).T)
        new = p + np.stack([-q[:, 1], q[:, 0]], 1) * off[:, None]
        moved.update({key(a): b - a for a, b in zip(p, new)})
        WAYS[wid]['p'] = new
    for wid, w in WAYS.items():
        if wid not in AXIS_SHIFT and wid not in AXIS_REPLACE and 'highway' in w['tags']:
            w['p'] = np.array([q + moved.get(key(q), 0) for q in w['p']])


def build_roads():
    shift_axes()
    raw = []
    for wid, w in WAYS.items():
        c = classify(wid, w['tags'])
        if not c:
            continue
        p = w['p']
        if not ((np.abs(p) < 960).all(1)).any():
            continue
        kind, width = c
        t = w['tags']
        sw = SIDEWALKS.get(wid, (0, 0))
        raw.append(dict(id=wid, kind=kind, w=width, p=p, name=t.get('name', ''), sw=sw, hw=t.get('highway'),
                        bridge=t.get('bridge') == 'yes', ref=t.get('ref', ''), oneway=t.get('oneway') == 'yes',
                        red=wid in RED_PAVING))
    for r in raw:  # zachodni dojazd gospodarczy: zwir, konczy sie przy szarej stodole
        if r['id'] == 1111529436:
            r['kind'], r['p'] = 'dirt', np.vstack([r['p'][r['p'][:, 1] > -15.5], [(6.4, -16.0)]])
    raw.append(dict(id=1, kind='dirt', w=2.9, p=np.array(EXIT_PATH, float), name='wyjazd Podole 10', sw=(0, 0),
                hw='exit', bridge=False, ref='', oneway=False, red=False))
    # wezly wspolne
    key = lambda q: (round(float(q[0]) * 5), round(float(q[1]) * 5))
    deg = {}
    for r in raw:
        for i, q in enumerate(r['p']):
            deg[key(q)] = deg.get(key(q), 0) + (1 if i in (0, len(r['p']) - 1) else 2)
    for r in raw:
        # wygladzamy odcinkami miedzy wezlami (stopien >= 3 zostaje na miejscu)
        cuts = [0] + [i for i in range(1, len(r['p']) - 1) if deg[key(r['p'][i])] >= 3] + [len(r['p']) - 1]
        out = []
        for a, b in zip(cuts, cuts[1:]):
            d = densify(r['p'][a:b + 1])
            sig = 1.2 if r['id'] in (1111529436,) else 2.0 if r['id'] in PODOLE or r['id'] == 1 else 3.2
            if r['hw'] in ('primary', 'secondary', 'tertiary'):
                sig = 4.5
            d = smooth(d, sig)
            out.append(d if not out else d[1:])
        r['p'] = np.vstack(out)
        r['line'] = LineString(r['p'])
    return raw


ROADS = build_roads()


def bridge_decks():
    """Obrysy mostow: z man_made=bridge oraz drog bridge=yes."""
    out = []
    for r in ROADS:
        if not r['bridge']:
            continue
        sw = sum(r['sw'])
        width = r['w'] + max(sw, 1.6) + 1.0
        out.append(dict(name={112102822: 'most na Koscielnej', 245376281: 'most DW756'}.get(r['id'], 'most'),
                        road=r['id'], width=width, p=r['p'], sw=r['sw'], w=r['w']))
    return out


DECKS = bridge_decks()

# ---------------------------------------------------------------- powierzchnie
SETT_STUBS = (1319137523,)
PRIORITY = ['asphalt', 'asphalt_worn', 'sett', 'concrete_ground', 'paving', 'paving_slabs', 'g_track']


# brama Podole 10: linia GR->GL (jak w blender/podole10.py), stary asfalt dochodzi do betonowego progu
_GR, _GL = np.array((-1.72, 4.6)), np.array((0.77, 7.79))
GATE_U = (_GL - _GR) / np.linalg.norm(_GL - _GR)
GATE_O = np.array((-GATE_U[1], GATE_U[0]))                       # na zewnatrz, ku ulicy
GATE_APRON = Polygon([_GR + GATE_U * s + GATE_O * o for s, o in ((-0.7, 0.12), (6.1, 0.12), (6.1, 1.3), (3.0, 2.4), (-0.7, 2.4))])
# chodnik po stronie SE zaczyna sie dopiero przy ogrodzeniu nr 8 (podole_NE.jpg); przed brama go nie ma
_T = np.array((0.61, 0.79))
_P = np.array((5.0, 13.3))
NO_WALK = Polygon([_P + np.array((-_T[1], _T[0])) * a + _T * b for a, b in ((-18, 0), (18, 0), (18, -30), (-18, -30))])


def side_strip(line, inner, outer, left):
    """pas miedzy odlegloscia inner i outer po jednej stronie linii."""
    big = line.buffer(outer if left else -outer, single_sided=True)
    return big.difference(line.buffer(inner, cap_style='flat'))


DRY_DITCH = 1122949383      # row przy moscie na Koscielnej: wg NMT dno nad poziomem rzeki, trawiasty
TRIMS = []      # (punkt ciecia, kierunek ku szutrowi, szerokosc) - konce asfaltu przy drodze gruntowej


def trim_ends():
    """slepe konce nawierzchni utwardzonej koncza sie na krawedzi drogi szutrowej/polnej, nie na niej."""
    TRIMS.clear()
    tracks = [r for r in ROADS if r['kind'] == 'g_track' or (r['kind'] == 'dirt' and r['w'] >= 2 and r['id'] not in (1, 1111529436))]
    paved = [r for r in ROADS if r['kind'] not in ('g_track', 'dirt') and r['id'] != 1111529436]
    out = {}
    for r in paved:
        if r['id'] in PODOLE or r['id'] == 225855160 or r['kind'] not in ('asphalt', 'asphalt_worn', 'concrete_ground') or r['w'] < 3:
            continue
        line = r['line']
        for end in (0, 1):
            L = line.length
            p = line.interpolate(0 if end == 0 else L)
            if any(o is not r and o['line'].distance(p) < 0.6 for o in paved):
                continue
            near = [t for t in tracks if t['line'].distance(p) < t['w'] / 2 + 0.5]
            if not near:
                continue
            for s in np.arange(0.0, min(L - 2, 15), 0.2):
                q = line.interpolate(s if end == 0 else L - s)
                if all(t['line'].distance(q) >= t['w'] / 2 - 0.1 for t in near):
                    break
            if s <= 0:
                continue
            inner = line.interpolate(min(s + 1.5, L) if end == 0 else max(L - s - 1.5, 0))
            d = np.array([q.x - inner.x, q.y - inner.y])
            TRIMS.append(((q.x, q.y), d / (np.linalg.norm(d) + 1e-9), r['w']))
            line = shapely.ops.substring(line, s, L) if end == 0 else shapely.ops.substring(line, 0, L - s)
            out[id(r)] = line
    return out


def build_surfaces():
    bunion = unary_union([b.buffer(0.15, join_style='mitre') for b in FOOTPRINTS])
    lines = {k: [] for k in PRIORITY}
    trimmed = trim_ends()
    for r in ROADS:
        if r['kind'] == 'dirt' or r['id'] == 1111529436:
            continue
        ln = trimmed.get(id(r), r['line'])
        cap = 'flat' if id(r) in trimmed else 'round'
        lines[r['kind']].append(ln.simplify(0.05).buffer(r['w'] / 2, cap_style=cap, join_style='round', quad_segs=5))
    for mat, poly in PARK_AREAS:
        lines[mat].append(poly)
    for i, ro in enumerate(ROUNDABOUTS):
        c = Point(ro['c'])
        ring = c.buffer(ro['r_out'], 48).difference(c.buffer(ro['r_in'], 48))
        lines['asphalt'].append(ring)
    lines['concrete_ground'].append(PODOLE_APRON)
    lines['concrete_ground'].append(GATE_APRON)

    # short access stubs ending on a cobbled street: the cobbles go through, otherwise the rounded end sits on them as a pale blob
    stubs = unary_union([r['line'].buffer(r['w'] / 2 + 1.5) for r in ROADS if r['id'] in SETT_STUBS] or [Polygon()])
    cobbled = unary_union([r['line'].buffer(r['w'] / 2) for r in ROADS if r['kind'] == 'sett'] or [Polygon()]).intersection(stubs)
    for k in ('asphalt', 'asphalt_worn'):
        lines[k] = [g.difference(cobbled) for g in lines[k]]
    isl = unary_union(ISLANDS)
    inner = unary_union([Point(r['c']).buffer(r['r_in'], 48) for r in ROUNDABOUTS])
    uni = {k: unary_union(v) if v else Polygon() for k, v in lines.items()}
    # zaokraglenia osobno dla bitych i szutrowych, zeby asfalt nie dostawal "uszu" na drodze szutrowej
    paved_u = unary_union([v for k, v in uni.items() if k != 'g_track'])
    fill = lambda g: g.buffer(2.6, quad_segs=4).buffer(-2.6, quad_segs=4).difference(g)
    fillet = unary_union([fill(paved_u), fill(uni['g_track']).difference(paved_u.buffer(2.6))])
    car = unary_union(list(uni.values()))
    for part in getattr(fillet, 'geoms', [fillet]):
        if part.area < 0.3:
            continue
        probe = part.buffer(0.3)
        best = max(PRIORITY[::-1], key=lambda k: (probe.intersection(uni[k]).area > 0.2, -PRIORITY.index(k)))
        uni[best] = uni[best].union(part)

    surf = {}
    taken = unary_union([isl, inner, bunion])
    frame900 = box(-899.5, -899.5, 899.5, 899.5)
    for k in PRIORITY:
        g = uni[k].intersection(frame900).difference(taken).buffer(0)
        surf[k] = g
        taken = unary_union([taken, g])

    # wyspy i pierscien najazdowy ronda
    apron = unary_union([Point(r['c']).buffer(r['r_in'], 48).difference(Point(r['c']).buffer(r['r_apron'], 48))
                         for r in ROUNDABOUTS])
    islands = isl.difference(unary_union([Point(r['c']).buffer(r['r_out'], 48) for r in ROUNDABOUTS]))
    surf['concrete_ground'] = unary_union([surf['concrete_ground'], apron, islands])

    carriage = unary_union([surf[k] for k in PRIORITY])

    # chodniki
    walks, red = [], []
    for r in ROADS:
        for side, width in enumerate(r['sw']):
            if width <= 0:
                continue
            st = side_strip(r['line'].simplify(0.08), r['w'] / 2 - 0.05, r['w'] / 2 + width, side == 0)
            if r['id'] == 225855160:
                st = st.difference(NO_WALK)
            (red if r['red'] else walks).append(st)
    clean = lambda g: g.difference(carriage).difference(bunion).difference(isl).buffer(-0.12).buffer(0.12, join_style='mitre')
    red = clean(unary_union(red))
    walks = clean(unary_union(walks).difference(red))

    # rynek
    holes = unary_union([RYNEK_GRASS, RYNEK_PARK, bunion, carriage, red, walks])
    square_outer = RYNEK.difference(holes)
    ring = unary_union([r['line'] for r in ROADS if 'Plac' in r['name'] and r['hw'] != 'pedestrian'])
    inside = Polygon(_R([(745, 385), (835, 408), (1290, 890), (1315, 950), (1300, 1000), (960, 1315), (900, 1320),
                         (420, 925), (398, 880), (405, 830), (715, 400)])).buffer(0)
    plaza = square_outer.intersection(inside)
    frame = square_outer.difference(inside)
    ped = unary_union(PEDESTRIAN).difference(unary_union([carriage, bunion, walks, red, square_outer]))
    surf['walk'] = unary_union([walks, frame, ped]).buffer(0)
    surf['walk_red'] = red
    surf = {k: v.simplify(0.04).buffer(0) for k, v in surf.items()}
    carriage = unary_union([surf[k] for k in PRIORITY])
    surf['plaza'] = plaza.buffer(0)
    return surf, carriage, bunion


if __name__ == '__main__':
    surf, car, b = build_surfaces()
    for k, v in surf.items():
        print(k, round(v.area))
    for r in ROADS:
        if r['kind'] in ('asphalt', 'asphalt_worn', 'sett'):
            ov = r['line'].intersection(b).length
            if ov > 1:
                print('os w budynku', r['id'], r['name'], round(ov, 1))

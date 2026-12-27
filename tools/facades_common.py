"""Shared by the facade engine and by the generators that must make room for surveyed houses.
Only json/math at import time (also imported inside Blender by blender/landmarks_houses.py)."""
import glob, json, math, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def P(*a):
    return os.path.join(ROOT, *a)


def zone_files():
    return {os.path.basename(f)[:-5]: f for f in sorted(glob.glob(P('data/facades/*.json')))}


def load_zone(path):
    """-> (data, error)"""
    try:
        d = json.load(open(path))
        if not isinstance(d, dict):
            return None, 'top level must be an object'
        return d, None
    except (OSError, ValueError) as e:
        return None, str(e)


def zones():
    """{zone: data}; unreadable files fall back to the last good copy"""
    out = {}
    for z, f in zone_files().items():
        d, err = load_zone(f)
        good = P('data/build/facades_cache', z + '.spec.json')
        if d is None and os.path.exists(good):
            d = json.load(open(good))
        if d is not None:
            out[z] = d
    return out


def _ring_ok(r):
    return (isinstance(r, list) and len(r) >= 3 and all(isinstance(p, (list, tuple)) and len(p) == 2
            and all(isinstance(v, (int, float)) and abs(v) <= 900 for v in p) for p in r))


def area(r):
    return sum(r[i - 1][0] * r[i][1] - r[i][0] * r[i - 1][1] for i in range(len(r))) / 2


def suppression():
    """what the surveys replace: ids of generated buildings, OSM ways of landmark houses, footprints of the new ones,
    clearing polygons and fence lines"""
    s = {'ids': set(), 'landmarks': set(), 'rings': [], 'clear_fences': [], 'clear_plants': [], 'lines': [], 'gates': [],
         'plants': [], 'ground': [], 'hedges': [], 'poles': [], 'clear_props': [], 'clear_poles': [], 'podole': set()}
    for z, d in zones().items():
        names = list(d.get('remove') or [])
        for b in d.get('buildings') or []:
            if not isinstance(b, dict) or not _ring_ok(b.get('ring')) or not b.get('roofs'):
                continue                                      # an invalid building must not delete the generated one
            names += b.get('replaces') or []
            s['rings'].append([tuple(p) for p in b['ring']])
        for n in names:
            m = re.match(r'landmark:(\d+)', str(n))
            p = re.match(r'podole:(\d+)', str(n))
            if p:
                s['podole'].add(int(p.group(1)))
            elif m:
                s['landmarks'].add(int(m.group(1)))
            else:
                s['ids'].add(str(n))
        s['poles'] += [p for p in d.get('poles') or [] if isinstance(p, dict) and all(isinstance(p.get(k), (int, float)) for k in 'xn')]
        for k in ('clear_fences', 'clear_plants', 'clear_props'):
            s[k] += [r for r in d.get(k) or [] if _ring_ok(r)]
        s['clear_poles'] += [r for r in d.get('clear_poles') or [] if isinstance(r, list) and len(r) > 1
                             and all(isinstance(p, list) and len(p) == 2 for p in r)]
        for f in d.get('fences') or []:
            if isinstance(f, dict) and isinstance(f.get('p'), list) and len(f['p']) > 1:
                (s['hedges'] if f.get('type') == 'hedge' and f.get('style') not in ('clipped', 'mound') else s['lines']).append(f)
        for g in d.get('gates') or []:
            if isinstance(g, dict) and g.get('a') and g.get('b'):
                s['gates'].append((tuple(g['a']), tuple(g['b'])))
        s['plants'] += [p for p in d.get('plants') or [] if isinstance(p, dict) and 'x' in p and 'n' in p]
        s['ground'] += [g for g in d.get('ground') or [] if isinstance(g, dict) and _ring_ok(g.get('poly'))]
    return s


def landmark_rings(ids):
    """plan outlines of OSM ways (for the map and for clearing)"""
    if not ids:
        return []
    ns = {'math': math}
    src = open(P('tools/village_data.py')).read()
    exec(src[src.index('def wgs_to_local'):src.index('def J(')], ns)
    out = []
    for e in json.load(open(P('data/raw/osm.json')))['elements']:
        if e['type'] == 'way' and e.get('id') in ids and 'geometry' in e:
            out.append([tuple(ns['wgs_to_local'](q['lat'], q['lon'])) for q in e['geometry']])
    return out


POLE_KIND = {'concrete_round': 'wir', 'concrete': 'wir', 'concrete_lattice': 'zn', 'wood': 'wood', 'wood_a': 'wood', 'concrete_a': 'wir'}
_h = []


def ground_h(x, n):
    """terrain height from game/world/height.bin (1 m grid, mm + 10 m offset)"""
    if not _h:
        import array
        a = array.array('H')
        a.frombytes(open(P('game/world/height.bin'), 'rb').read())
        _h.append(a)
    i, j = min(max(int(round(x + 900)), 0), 1800), min(max(int(round(900 - n)), 0), 1800)
    return _h[0][j * 1801 + i] / 1000 - 10


def pole_wires(poles):
    """spans of the poles that ask for them: "wire": "next" (the following pole in the list) or "wire_to": [x, n]"""
    out = []
    for i, p in enumerate(poles):
        q = p.get('wire_to')
        if not q and p.get('wire') and i + 1 < len(poles):
            q = poles[i + 1]
        if not q:
            continue
        b = (q['x'], q['n'], float(q.get('h', 9.0))) if isinstance(q, dict) else (q[0], q[1], float(p.get('h', 9.0)))
        a = (p['x'], p['n'], float(p.get('h', 9.0)))
        L = math.dist(a[:2], b[:2]) or 1
        px, pn = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
        for off in (-0.42, 0.42):
            out.append({'a': [round(a[0] + px * off, 2), round(a[1] + pn * off, 2), round(ground_h(*a[:2]) + a[2] - 0.15, 2)],
                        'b': [round(b[0] + px * off, 2), round(b[1] + pn * off, 2), round(ground_h(*b[:2]) + b[2] - 0.15, 2)],
                        'sag': round(min(1.0, L * 0.012), 2)})
    return out


# pedestrian crossings Street View shows and OSM lacks: (x, n, signs "school" plate)
CROSSINGS = [(-221.0, 596.5, True)]


# street lamps of Sienienskiego / Nowy Rynek seen in Street View; a zone's own lamp within 5 m replaces the entry
STREET_LAMPS = [{'x': x, 'n': n, 'type': 'lamp_curved'} for x, n in ((-26, 338), (-31.5, 356), (-28.5, 380), (-31.5, 403), (-38, 423), (-54, 442))]
STREET_LAMPS.append({'x': 8, 'n': 297, 'type': 'lamp_grey', 'signs': [{'sign': 'curve_right', 'z': 3.0, 'face': 130},
                                                                      {'sign': 'limit20', 'z': 2.2, 'face': 130}]})
WRONG_POLES = [(-23.6, 343.4), (-20.9, 367.6), (-29.8, 404.8), (12.2, 292.8)]     # generated where a lamp really stands


def crossing_signs(lines):
    """the sign pair of each extra crossing: right-hand side of each travel direction"""
    from shapely.geometry import Point
    out = []
    for x, n, school in CROSSINGS:
        ln = min(lines, key=lambda g: g.distance(Point(x, n)))
        s = ln.project(Point(x, n))
        c, a, b = ln.interpolate(s), ln.interpolate(max(s - 1, 0)), ln.interpolate(min(s + 1, ln.length))
        L = math.hypot(b.x - a.x, b.y - a.y) or 1
        for d in (1, -1):
            tx, tn = (b.x - a.x) / L * d, (b.y - a.y) / L * d
            px, pn = c.x - tx * 2.6 + tn * 3.3, c.y - tn * 2.6 - tx * 3.3
            it = {'t': 'sign', 'x': round(px, 2), 'n': round(pn, 2), 'ang': round(math.atan2(-tn, -tx), 3), 'sign': 'crossing'}
            out.append(it)
            if school:
                out.append(dict(it, sign='school', hz=1.5, post=False,
                                x=round(px - tx * 0.05, 2), n=round(pn - tn * 0.05, 2)))
    return out


def filter_props(J, s=None):
    """tools/place_props.json (items + wire spans) with the surveyed poles and clearings applied:
    a surveyed pole takes over the nearest generated one within 12 m together with its wires; generated things inside
    "clear_props" (manholes also inside grass patches) disappear; so does a generated pole standing in a gate or house"""
    s = s or suppression()
    if not (s['poles'] or s['clear_props'] or s['clear_poles'] or s['gates'] or s['rings'] or s['ground']):
        return J
    from shapely.geometry import Polygon, LineString, Point
    from shapely.ops import unary_union
    items = [dict(i) for i in J['items']]
    spans = [dict(a=list(q['a']), b=list(q['b']), sag=q['sag']) for q in J['spans']]
    pole_ix = [i for i, it in enumerate(items) if it['t'] in ('pole', 'pole_wood')]
    old = {i: (items[i]['x'], items[i]['n']) for i in pole_ix}

    def pole_at(pt):
        best = min(old, key=lambda i: math.dist(old[i], pt[:2]), default=None)
        return best if best is not None and math.dist(old[best], pt[:2]) < 1.2 else None
    ends = [(pole_at(q['a']), pole_at(q['b'])) for q in spans]

    map_roads = json.load(open(P('game/world/map.json')))['roads']
    lines = [LineString([c[:2] for c in r['p']]) for r in map_roads if len(r['p']) > 1]

    def toward_road(x, n):
        line = min(lines, key=lambda g: g.distance(Point(x, n)))
        q = line.interpolate(line.project(Point(x, n)))
        return math.atan2(q.y - n, q.x - x)
    claimed, moved, fresh = set(), {}, []
    lamps = []
    mine = [p for p in s['poles'] if p.get('type') in ('lamp_curved', 'lamp_grey')]
    extra = [p for p in STREET_LAMPS if all(math.dist((p['x'], p['n']), (q['x'], q['n'])) >= 5 for q in mine)]
    for p in s['poles'] + extra:
        if p.get('type') in ('lamp_curved', 'lamp_grey'):     # street lamps: added as they are, they carry no wires
            a = math.radians(90 - p['dir']) if 'dir' in p else toward_road(p['x'], p['n'])
            lamps.append({'t': p['type'], 'x': p['x'], 'n': p['n'], 'ang': round(a, 3), 'top': float(p.get('h', 7.5)),
                          'curved': p['type'] == 'lamp_curved', 'signs': p.get('signs')})
            continue
        kind = POLE_KIND.get(p.get('type'), 'wir')
        a = toward_road(p['x'], p['n'])
        top = float(p.get('h', 9.0))
        cand = [i for i in pole_ix if i not in claimed and math.dist(old[i], (p['x'], p['n'])) < 12]
        lamp = round(a, 3) if p.get('lamp') else None
        if cand:
            i = min(cand, key=lambda i: math.dist(old[i], (p['x'], p['n'])))
            claimed.add(i)
            moved[i] = (p['x'] - old[i][0], p['n'] - old[i][1], top - items[i]['top'])
            items[i].update(t='pole_wood' if kind == 'wood' else 'pole', x=p['x'], n=p['n'], kind=kind, top=top, lamp=lamp, brace=False,
                            a=str(p.get('type', '')).endswith('_a'))
        else:
            fresh.append({'t': 'pole_wood' if kind == 'wood' else 'pole', 'x': p['x'], 'n': p['n'], 'kind': kind, 'top': top,
                          'ang': round(a, 3), 'lamp': lamp, 'brace': False, 'a': str(p.get('type', '')).endswith('_a')})
    clear = [Polygon(r).buffer(0) for r in s['clear_props']]
    zone = unary_union(clear) if clear else None
    stretch = unary_union([LineString(r).buffer(3.5) for r in s['clear_poles']] or [Polygon()])
    verge = unary_union([Polygon(g['poly']).buffer(0) for g in s['ground'] if g.get('mat') == 'grass'] or [Polygon()])
    built = unary_union([Polygon(r).buffer(0) for r in s['rings']] + [LineString(g).buffer(2.0) for g in s['gates'] if math.dist(*g) > 0.2]
                        or [Polygon()])

    def goes(i, it):
        if i in claimed or 'x' not in it:
            return False
        pt = Point(it['x'], it['n'])
        if zone is not None and zone.contains(pt):
            return True
        if it['t'] in ('pole', 'pole_wood') and stretch.contains(pt):
            return True
        if it['t'] == 'manhole':
            return verge.contains(pt)
        return it['t'] in ('pole', 'pole_wood', 'lamp') and built.contains(pt)
    gone = {i for i, it in enumerate(items) if goes(i, it)}
    # a generated pole or lamp where a surveyed street lamp stands would be its double
    gone |= {i for i, it in enumerate(items) if i not in claimed and it['t'] in ('pole', 'pole_wood', 'lamp')
             and (any(math.dist((it['x'], it['n']), (q['x'], q['n'])) < 4 for q in lamps)
                  or any(math.dist((it['x'], it['n']), w) < 0.6 for w in WRONG_POLES))}
    out = []
    for q, (ia, ib) in zip(spans, ends):
        if ia in gone or ib in gone:
            continue
        for key, i in (('a', ia), ('b', ib)):
            if i in moved:
                dx, dn, dz = moved[i]
                q[key] = [round(q[key][0] + dx, 2), round(q[key][1] + dn, 2), round(q[key][2] + dz, 2)]
        out.append(q)
    for g in gone:                                              # a removed pole between two others: run the wires through
        near = {}
        for q, (ia, ib) in zip(J['spans'], ends):
            for me, other, far in ((ia, ib, q['b']), (ib, ia, q['a'])):
                if me == g and other is not None and other not in gone:
                    mine = q['a'] if me == ia else q['b']
                    near.setdefault(other, []).append((mine, far, q['sag']))
        if len(near) == 2:
            u, v = near.values()
            u = sorted(u, key=lambda t: (t[0][0], t[0][1]))
            v = sorted(v, key=lambda t: (t[0][0], t[0][1]))
            out += [{'a': a[1], 'b': b[1], 'sag': round(a[2] + b[2], 2)} for a, b in zip(u, v)]
    return {'items': [it for i, it in enumerate(items) if i not in gone] + fresh + lamps + crossing_signs(lines), 'spans': out + pole_wires(s['poles'])}


def clear_zone(s=None, kind='fences'):
    """shapely geometry where generated fences / plants have to go (None if nothing)"""
    from shapely.geometry import Polygon, LineString, Point
    from shapely.ops import unary_union
    s = s or suppression()
    g = []
    for r in s['rings']:
        g.append(Polygon(r).buffer(0).buffer(0.9 if kind == 'fences' else 0.7))
    for r in s[f'clear_{kind}']:
        g.append(Polygon(r).buffer(0))
    for f in s['lines'] + (s['hedges'] if kind == 'fences' else []):
        g.append(LineString(f['p']).buffer(1.2 if kind == 'fences' else 0.5, cap_style='flat'))
    for a, b in s['gates']:
        if math.dist(a, b) < 0.2:
            continue
        line = LineString([a, b])
        g.append(line.buffer(1.3 if kind == 'fences' else 0.5, cap_style='flat'))
        # keep the way through the gate open a few metres into the yard and to the street
        g.append(line.buffer(2.2 if kind == 'fences' else 1.6, cap_style='flat'))
    return unary_union(g) if g else None


def filter_fences(J):
    """tools/place_fences.json content minus everything the surveys replace"""
    zone = clear_zone(kind='fences')
    if zone is None:
        return J
    from shapely.geometry import LineString
    from shapely.prepared import prep
    pz = prep(zone)
    runs = []
    for r in J['runs']:
        line = LineString(r['p'])
        if not pz.intersects(line):
            runs.append(r)
            continue
        rest = line.difference(zone)
        for g in getattr(rest, 'geoms', [rest]):
            if not g.is_empty and g.length > 1.2:
                runs.append(dict(r, p=[[round(a, 2), round(b, 2)] for a, b in g.coords]))
    gates = [g for g in J['gates'] if not pz.intersects(LineString([g['a'], g['b']]))]
    return {'runs': runs, 'gates': gates}


def village_keep(plan):
    """village buildings that survive the surveys (by id, or mostly covered by a surveyed footprint)"""
    s = suppression()
    if not s['ids'] and not s['rings'] and not s['landmarks']:
        return plan, []
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    new = unary_union([Polygon(r).buffer(0) for r in s['rings'] + landmark_rings(s['landmarks'])])
    keep, auto = [], []
    for b in plan:
        if str(b['id']) in s['ids']:
            continue
        g = Polygon(b['ring']).buffer(0)
        if g.intersects(new) and g.intersection(new).area > 0.45 * g.area:
            auto.append(b['id'])
            continue
        keep.append(b)
    return keep, auto

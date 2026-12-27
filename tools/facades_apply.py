"""Applies the surveys to the world files other generators write: minimap footprints (map.json), ground splats and
footstep surfaces (splat0-2.png, surface.png), vegetation (veg.json/bin, colliders_veg.json).
Each output is recomputed from a saved copy of the generator's version, so running it again changes nothing, and a
fresh run of world_build.py / place_veg.py is picked up automatically (its file no longer matches what we wrote)."""
import hashlib, io, json, math, os, shutil, sys, zlib
import numpy as np
from shapely.ops import unary_union
from PIL import Image, ImageDraw
import facades_common as C

Image.MAX_IMAGE_PIXELS = None
CACHE = C.P('data/build/facades_cache')
BASE = os.path.join(CACHE, 'base')
STATE = os.path.join(CACHE, 'applied.json')


def atomic(path, write):
    """write beside the target and rename: a game loading during a build never reads half a file"""
    t = os.path.join(os.path.dirname(path), '.tmp-' + os.path.basename(path))
    write(t)
    os.replace(t, path)


def sha(p):
    return hashlib.sha1(open(p, 'rb').read()).hexdigest() if os.path.exists(p) else None


class Target:
    """group of generated files patched together: base() gives the unpatched copies"""

    def __init__(s, state, name, files, key):
        s.state, s.name, s.files = state, name, files
        st = state.get(name, {})
        fresh = any(sha(C.P(f)) != st.get('out', {}).get(f) for f in files)
        s.changed = fresh or st.get('key') != key
        s.key = key
        os.makedirs(BASE, exist_ok=True)
        for f in files:
            b = os.path.join(BASE, os.path.basename(f))
            if sha(C.P(f)) != st.get('out', {}).get(f) or not os.path.exists(b):
                if os.path.exists(C.P(f)):
                    shutil.copy(C.P(f), b)

    def base(s, f):
        return os.path.join(BASE, os.path.basename(f))

    def done(s):
        s.state[s.name] = {'key': s.key, 'out': {f: sha(C.P(f)) for f in s.files}}
        json.dump(s.state, open(STATE, 'w'))


def digest(*o):
    return hashlib.sha1(json.dumps(o, sort_keys=True, default=sorted).encode()).hexdigest()


def footprints(state, s):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    f = 'game/world/map.json'
    plan = json.load(open(C.P('data/build/village_plan.json')))['b']
    old = [b['ring'] for b in plan if str(b['id']) in s['ids']]
    eg = json.load(open(C.P('data/build/egib_buildings.geojson')))['features']
    old += [(g['geometry']['coordinates'] if g['geometry']['type'] == 'Polygon' else g['geometry']['coordinates'][0])[0]
            for g in eg if g['properties'].get('ID_BUDYNKU') in s['ids']]
    old += C.landmark_rings(s['landmarks'])
    T = Target(state, 'map', [f], digest(old, s['rings']))
    if not T.changed:
        return False
    m = json.load(open(T.base(f)))
    gone = unary_union([Polygon(r).buffer(0) for r in old + s['rings']]) if old or s['rings'] else None
    if gone is not None:
        keep = []
        for r in m['buildings']:
            g = Polygon(r).buffer(0)
            if not (g.intersects(gone) and g.intersection(gone).area > 0.45 * g.area):
                keep.append(r)
        m['buildings'] = keep + [[[round(x, 1), round(n, 1)] for x, n in r] for r in s['rings']]
    atomic(C.P(f), lambda t: open(t, 'w').write(json.dumps(m, separators=(',', ':'), ensure_ascii=False)))
    T.done()
    return True


# paving/gravel/concrete -> (splat image, channel, weight), surface id
GROUND = {'asphalt': ((2, 0, 0.6), 1), 'asphalt_worn': ((2, 0, 0.6), 1), 'paving_red': ((2, 0, 0.6), 2), 'paving': ((2, 0, 0.6), 2), 'paving_slabs': ((2, 0, 0.6), 7), 'concrete': ((2, 0, 0.6), 7), 'paving_blocks': ((2, 0, 0.6), 2), 'cobble_pale': ((2, 0, 0.6), 2),
          'gravel': ((2, 0, 1.0), 3), 'sand': ((0, 2, 0.9), 3), 'dirt': ((0, 0, 0.9), 3), 'grass': (None, 0)}
SOFT = ('grass', 'gravel', 'sand', 'dirt')                     # these melt into the terrain around them


def ground(state, s):
    import walks
    from scipy import ndimage
    patches = walks.splat_patches() + s['ground']          # a surveyed patch wins over the generated defaults
    files = ['game/world/splat0.png', 'game/world/splat1.png', 'game/world/splat2.png', 'game/world/surface.png']
    T = Target(state, 'ground', files, digest(patches, s['rings'], sha(__file__)))
    if not T.changed:
        return False
    from shapely.geometry import Polygon
    splats = [np.array(Image.open(T.base(f)).convert('RGB')) for f in files[:3]]
    surf = np.array(Image.open(T.base(files[3])))

    def mask(poly, size, ppm):
        im = Image.new('L', (size, size), 0)
        ImageDraw.Draw(im).polygon([((x + 900) * ppm, (900 - n) * ppm) for x, n in poly], fill=1)
        return np.array(im, bool)

    def window(poly, ppm, size):
        xs, ns = [p[0] for p in poly], [p[1] for p in poly]
        c0, c1 = max(0, int((min(xs) + 900) * ppm) - 1), min(size, int((max(xs) + 900) * ppm) + 2)
        r0, r1 = max(0, int((900 - max(ns)) * ppm) - 1), min(size, int((900 - min(ns)) * ppm) + 2)
        im = Image.new('L', (c1 - c0, r1 - r0), 0)
        ImageDraw.Draw(im).polygon([((x + 900) * ppm - c0, (900 - n) * ppm - r0) for x, n in poly], fill=1)
        return (slice(r0, r1), slice(c0, c1)), np.array(im, bool)
    for r in s['rings']:                                       # no grass blades inside a house
        w, m = window(r, 2, 3600)
        splats[2][w][m, 2] = 0
    noise = np.random.default_rng(5).random((256, 256)).astype(np.float32) - 0.5
    for g in patches:
        mat = g.get('mat', 'paving')
        if mat not in GROUND:
            continue
        sp, sid = GROUND[mat]
        xs, ns = [p[0] for p in g['poly']], [p[1] for p in g['poly']]
        pad = [[min(xs) - 2, min(ns) - 2], [max(xs) + 2, min(ns) - 2], [max(xs) + 2, max(ns) + 2], [min(xs) - 2, max(ns) + 2]]
        w, _ = window(pad, 2, 3600)
        im = Image.new('L', (w[1].stop - w[1].start, w[0].stop - w[0].start), 0)
        ImageDraw.Draw(im).polygon([((x + 900) * 2 - w[1].start, (900 - n) * 2 - w[0].start) for x, n in g['poly']], fill=255)
        a = np.array(im, np.float32) / 255
        if mat in SOFT:                                       # ragged, blended edge
            rr, cc = np.mgrid[w[0], w[1]]
            a = ndimage.gaussian_filter(a, 1.0)
            a = np.clip(a + noise[rr % 256, cc % 256] * 0.6 * (a > 0.03) * (a < 0.97), 0, 1)
        for i in range(3):
            tgt = np.zeros(3)
            if sp and sp[0] == i:
                tgt[sp[1]] = 255 * sp[2]
            if i == 2:
                tgt[2] = 0 if sp else 135
            view = splats[i][w].astype(np.float32)
            splats[i][w] = np.round(view + (tgt - view) * a[..., None]).astype(np.uint8)
        if sp and mat not in SOFT:                            # blades must not lean in over paving: clear a 0.5 m margin too
            grown = Polygon(g['poly']).buffer(0).buffer(0.5, join_style='mitre')
            for part in getattr(grown, 'geoms', [grown]):
                gw, gm = window(list(part.exterior.coords), 2, 3600)
                splats[2][gw][gm, 2] = 0
        w, m = window(g['poly'], 1, surf.shape[0])
        surf[w][m] = sid
    for f, a in zip(files[:3], splats):
        atomic(C.P(f), lambda t: Image.fromarray(a).save(t, compress_level=4))
    atomic(C.P(files[3]), lambda t: Image.fromarray(surf).save(t, compress_level=9))
    T.done()
    return True


SPECIES = {'fruit': ('apple', 'a'), 'fruit_tree': ('apple', 'a'), 'apple': ('apple', 'a'), 'cherry': ('cherry', 'a'), 'walnut': ('walnut', 'a'),
           'shrub': ('lilac', 'a'), 'bush': ('lilac', 'b'), 'lilac': ('lilac', 'a'), 'forsythia': ('forsythia', 'a'), 'boxwood': ('boxball', 'a'),
           'boxball': ('boxball', 'a'), 'thuja': ('thuja', 'a'), 'spruce': ('spruce', 'a'), 'bluespruce': ('bluespruce', 'a'),
           'juniper': ('juniper', 'a'), 'birch': ('birch', 'a'), 'pine': ('pine', 'young'), 'scots_pine': ('pine', 'a'), 'maple': ('maple', 'a'), 'lime': ('lime', 'a'),
           'willow': ('willow', 'a'), 'poplar': ('poplar', 'a'), 'robinia': ('robinia', 'a'), 'hedge': ('hedge', 'a'),
           'flowers': ('herbs', 'poppy'), 'grass': ('grass', 'lush_tall')}


def tufts(r, gh, cell=3.2):
    rnd = lambda *k: zlib.crc32(repr(k).encode()) / 4294967295
    out = []
    for row in r:
        x, n, h, sc, rot = (float(v) for v in row)
        k = (round(x, 2), round(n, 2))
        if rnd(k, 0) < 0.18:
            continue
        ci, cj = math.floor(x / cell), math.floor(n / cell)
        cx, cn = (ci + 0.2 + 0.6 * rnd(ci, cj, 1)) * cell, (cj + 0.2 + 0.6 * rnd(ci, cj, 2)) * cell
        for pull, jit in ((0.6, 1.1), (0.3, 0.5), (0.0, 0.0)):        # the bank is steep: take the boldest move that stays at the same level
            x1 = x + (cx - x) * pull + (rnd(k, 3) - 0.5) * jit
            n1 = n + (cn - n) * pull + (rnd(k, 4) - 0.5) * jit
            if abs(gh(x1, n1) - gh(x, n)) < 0.22:
                break
        out.append((x1, n1, h + gh(x1, n1) - gh(x, n), sc * (0.65 + 0.8 * rnd(k, 5)) * (0.75 + 0.5 * rnd(ci, cj, 6)), rot))
    return np.array(out, '<f4')


def vegetation(state, s):
    from shapely.geometry import Point, LineString, Polygon
    from shapely.prepared import prep
    files = ['game/world/veg.json', 'game/world/veg.bin', 'data/build/colliders_veg.json']
    T = Target(state, 'veg', files, digest(s['plants'], s['rings'], s['clear_plants'], s['clear_fences'], s['hedges'], s['ground'], sha(C.P('game/world/height.bin')),
                                            [l['p'] for l in s['lines']], s['gates'], sha(__file__)))
    if not T.changed:
        return False
    spec = json.load(open(T.base(files[0])))
    data = np.fromfile(T.base(files[1]), '<f4').reshape(-1, 5).copy()
    man = json.load(open(C.P('game/assets/veg/manifest.json')))['species']
    H = np.fromfile(C.P('game/world/height.bin'), '<u2').reshape(1801, 1801).astype(np.float32) / 1000 - 10

    def gh(x, n):
        c, r = min(max(x + 900, 0), 1799.99), min(max(900 - n, 0), 1799.99)
        i, j = int(c), int(r)
        a, b = c - i, r - j
        return float((H[j, i] * (1 - a) + H[j, i + 1] * a) * (1 - b) + (H[j + 1, i] * (1 - a) + H[j + 1, i + 1] * a) * b)
    import world_terrain                                       # plants follow ground that was flattened after they were placed
    for f in world_terrain.FLATTEN:
        area = prep(Polygon(f['p']).buffer(f['soft'] + 1))
        for i, (x, n) in enumerate(data[:, :2]):
            if area.contains(Point(float(x), float(n))):
                data[i, 2] = gh(float(x), float(n)) - 0.04
    zone = C.clear_zone(s, 'plants')
    zf = C.clear_zone(s, 'fences')          # generated hedges disappear with the generated fences
    rows = {(e['species'], e['variant']): data[e['offset']:e['offset'] + e['count']] for e in spec['species']}
    for key, r in list(rows.items()):
        z = zf if key[0] == 'hedge' else zone
        if z is None or not len(r):
            continue
        pz = prep(z)
        x0, n0, x1, n1 = z.bounds
        keep = np.ones(len(r), bool)
        near = np.nonzero((r[:, 0] >= x0) & (r[:, 0] <= x1) & (r[:, 1] >= n0) & (r[:, 1] <= n1))[0]
        for i in near:
            if pz.contains(Point(float(r[i, 0]), float(r[i, 1]))):
                keep[i] = False
        rows[key] = r[keep]
    bare = [Polygon(g['poly']).buffer(0) for g in s['ground'] if g.get('mat') in GROUND and g.get('mat') != 'grass']
    if bare:                                                   # no weeds standing on surveyed paving, gravel or soil
        area = unary_union(bare)
        pz = prep(area)
        for key, r in list(rows.items()):
            if key[0] in ('herbs', 'grass'):
                rows[key] = r[[not pz.contains(Point(float(x), float(n))) for x, n in r[:, :2]]]
    if ('reed', 'a') in rows:                  # place_veg lays reeds at a fixed step along the bank: gather them into tufts with gaps
        rows[('reed', 'a')] = tufts(rows[('reed', 'a')], gh)
    add = {}

    def plant(sp, x, n, h=None, rot=None, var=None):
        if sp not in SPECIES:
            print(f'warn  plants: unknown species "{sp}" (known: {", ".join(sorted(SPECIES))})')
            return
        name, v = SPECIES[sp]
        if var is None and (sp == 'scots_pine' or sp == 'pine' and h and h >= 11):    # tall bare trunk, open crown high up
            v, h = ('a', 'b')[zlib.crc32(f'{x:.1f},{n:.1f}'.encode()) % 2], h or 16.0
        v = var or v
        nat = man[name]['variants'][v]['height']
        sc = (h / nat) if h else 1.0
        rot = (zlib.crc32(f'{x:.2f},{n:.2f}'.encode()) % 628) / 100 if rot is None else rot
        add.setdefault((name, v), []).append((x, n, gh(x, n) - 0.04, sc, rot))
    for p in s['plants']:
        plant(p.get('species', 'shrub'), float(p['x']), float(p['n']), p.get('h'))
    for f in s['hedges']:
        line = LineString(f['p'])
        d = 0.7
        while d < line.length - 0.3:
            a, b, c = line.interpolate(d - 0.4), line.interpolate(min(line.length, d + 0.4)), line.interpolate(d)
            plant('hedge', c.x, c.y, float(f.get('h', 1.4)), math.atan2(b.y - a.y, b.x - a.x))
            d += 1.4
    for key, r in add.items():
        r = np.array(r, '<f4')
        rows[key] = np.concatenate([rows[key], r]) if key in rows else r
    out, off, blobs = [], 0, []
    for key in sorted(rows):
        r = rows[key]
        if len(r):
            out.append({'species': key[0], 'variant': key[1], 'offset': off, 'count': len(r)})
            off += len(r)
            blobs.append(r)
    atomic(C.P(files[1]), np.concatenate(blobs).astype('<f4').tofile)
    spec['species'] = out
    atomic(C.P(files[0]), lambda t: open(t, 'w').write(json.dumps(spec, separators=(',', ':'))))
    col = json.load(open(T.base(files[2])))
    if zone is not None:
        pz = prep(zone)
        col = [c for c in col if not (c.get('t') == 'cyl' and pz.contains(Point(c['c'])))]
    for p in s['plants']:
        sp = p.get('species')
        if sp in SPECIES and man[SPECIES[sp][0]]['kind'] == 'tree' and float(p.get('h', 4)) >= 2.8:
            x, n = float(p['x']), float(p['n'])
            col.append({'t': 'cyl', 'c': [round(x, 2), round(n, 2)], 'r': 0.18, 'h0': round(gh(x, n) - 0.4, 2), 'h1': round(gh(x, n) + 3, 2)})
    json.dump(col, open(C.P(files[2]), 'w'), separators=(',', ':'))
    T.done()
    return True


# Podole 10 itself (house, outbuildings) and the strip of its own walls and gates are never touched
PODOLE_OWN = [428443863, 428444053, 428443550, 428444012, 428443514]
PODOLE_WALL = [(-1.72, 4.6), (3.0, 0.6), (9.3, -10.8), (11.6, -18.8)]
PODOLE_GATE = [(-1.72, 4.6), (2.0, 8.9)]


# the fences and gates podole10.py builds for neighbouring lots: they go with any of the lot's buildings
PODOLE_FENCES = [((428443400, 428444067, 428443697), [[(5.0, 13.3), (8.6, 10.2), (9.5, 9.45), (13.4, 6.1), (16.6, 9.6)]]),
                 ((428443604, 428443432), [[(-11.9, 5.7), (-14.4, 7.4)], [(-14.5, 7.5), (-17.2, 4.0)], [(-12.9, 9.4), (-7.3, 13.4)], [(-14.5, 7.6), (-13.0, 9.3)]])]


def podole(state, s):
    """houses and fences made by blender/podole10.py that a survey replaces: cut their triangles out of
    game/assets/podole10.glb ("podole:<osm way id>", surveyed footprints, clear_fences, surveyed fence lines)"""
    import struct
    import shapely
    from shapely.geometry import Polygon, LineString
    from shapely.ops import unary_union
    files = ['game/assets/podole10.glb', 'data/build/colliders_podole.json']
    lines = [f['p'] for f in s['lines'] + s['hedges']] + [list(g) for g in s['gates'] if math.dist(*g) > 0.2]
    T = Target(state, 'podole', files, digest(s['podole'], s['rings'], s['clear_fences'], lines, sha(__file__)))
    if not T.changed:
        return False
    zone = [Polygon(r).buffer(2.4) for r in C.landmark_rings(s['podole']) if len(r) > 2]        # porches, canopies, eaves
    zone += [LineString(p).buffer(0.6) for ids, ps in PODOLE_FENCES if s['podole'] & set(ids) for p in ps]
    zone += [Polygon(r).buffer(0.9) for r in s['rings']] + [Polygon(r).buffer(0) for r in s['clear_fences']]
    zone += [LineString(p).buffer(1.0) for p in lines]
    own = [Polygon(r).buffer(0.8) for r in C.landmark_rings(set(PODOLE_OWN))] + [LineString(PODOLE_WALL).buffer(0.7), LineString(PODOLE_GATE).buffer(0.7)]
    z = unary_union(zone).difference(unary_union(own)) if zone else Polygon()
    shapely.prepare(z)
    b = open(T.base(files[0]), 'rb').read()
    jl = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20:20 + jl])
    data = bytearray(b[28 + jl:])

    def arr(i, ncomp):
        a, v = j['accessors'][i], j['bufferViews'][j['accessors'][i]['bufferView']]
        dtype = {5126: '<f4', 5125: '<u4', 5123: '<u2', 5122: '<i2'}[a['componentType']]
        size = np.dtype(dtype).itemsize
        stride = v.get('byteStride', size * ncomp) // size
        raw = np.frombuffer(bytes(data), dtype, stride * (a['count'] - 1) + ncomp, v.get('byteOffset', 0) + a.get('byteOffset', 0))
        return np.stack([raw[k::stride][:a['count']] for k in range(ncomp)], 1)
    removed = 0
    for node in j['nodes']:
        if 'mesh' not in node:
            continue
        t, sc = np.array(node.get('translation', [0, 0, 0])), np.array(node.get('scale', [1, 1, 1]))
        for pr in j['meshes'][node['mesh']]['primitives']:
            if zone and j['materials'][pr['material']]['name'] not in ('cobble', 'g_grass', 'concrete_ground'):
                v = arr(pr['attributes']['POSITION'], 3) * sc + t
                ix = arr(pr['indices'], 1).reshape(-1, 3)
                c = v[ix].mean(1)
                inside = shapely.contains_xy(z, c[:, 0], -c[:, 2])
                if not inside.any():
                    continue
                keep = ix[~inside] if (~inside).any() else ix[:1] * 0
                removed += int(inside.sum())
                out = keep.astype(j['accessors'][pr['indices']]['componentType'] == 5123 and '<u2' or '<u4').tobytes()
                while len(data) % 4:
                    data.append(0)
                j['bufferViews'].append({'buffer': 0, 'byteOffset': len(data), 'byteLength': len(out), 'target': 34963})
                data += out
                j['accessors'].append({'bufferView': len(j['bufferViews']) - 1, 'componentType': j['accessors'][pr['indices']]['componentType'],
                                       'count': int(keep.size), 'type': 'SCALAR'})
                pr['indices'] = len(j['accessors']) - 1
    if removed:
        while len(data) % 4:
            data.append(0)
        j['buffers'][0]['byteLength'] = len(data)
        js = json.dumps(j, separators=(',', ':')).encode()
        js += b' ' * (-len(js) % 4)
        with open(C.P(files[0]), 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(data)) + struct.pack('<II', len(js), 0x4E4F534A) + js
                    + struct.pack('<II', len(data), 0x004E4942) + bytes(data))
    else:
        shutil.copy(T.base(files[0]), C.P(files[0]))
    col = json.load(open(T.base(files[1])))

    def middle(c):
        if c['t'] == 'poly':
            return np.mean(c['p'], 0)
        return np.mean([c['a'], c['b']], 0) if c['t'] == 'seg' else c['c']
    if zone:
        col = [c for c in col if not shapely.contains_xy(z, *middle(c))]
    json.dump(col, open(C.P(files[1]), 'w'))
    T.done()
    print(f'podole10.glb: {removed} triangles left out')
    return True


def wires(state, s):
    f = 'game/world/wires.json'
    J = json.load(open(C.P('tools/place_props.json')))
    out = json.dumps({'spans': C.filter_props(J, s)['spans']}, separators=(',', ':'))
    if open(C.P(f)).read() == out:
        return False
    open(C.P(f), 'w').write(out)
    return True


def main():
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    s = C.suppression()
    done = [n for n, f in (('minimap', footprints), ('ground', ground), ('plants', vegetation), ('wires', wires), ('podole', podole)) if f(state, s)]
    print('world files updated:', ', '.join(done) if done else 'nothing to do')


if __name__ == '__main__':
    main()

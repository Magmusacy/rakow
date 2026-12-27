"""Survey control over the generated raised sidewalks and kerbs.
Zone files: "walks": [{"poly": [[x,n],...] | "road": name, "from": [x,n], "to": [x,n], "side": "left|right|both",
"to_mat": "remove|grass|sand|gravel|dirt|slabs_old|blocks_yellow|blocks_red|blocks_grey", "col": "#..", "h": m, "kerb": bool}]
Every "ground" patch also takes the raised sidewalk away underneath itself (otherwise it would be hidden)."""
import json
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import unary_union, substring
import facades_common as C

MATS = {'slabs_old': ('paving_slabs', (0.68, 0.665, 0.61), 0.16), 'blocks_yellow': ('paving', (0.9, 0.76, 0.5), 0.08),
        'blocks_red': ('paving', (0.92, 0.56, 0.47), 0.08), 'blocks_grey': ('paving', (0.74, 0.72, 0.7), 0.05)}
OPEN = ('remove', 'grass', 'sand', 'gravel', 'dirt', 'earth')


def road_region(e, warn):
    import world_vectors as V
    lines = [r['line'] for r in V.ROADS if r['name'] == e['road']]
    if not lines:
        warn(f'walks: no road named "{e["road"]}"')
        return None
    a, b = Point(e['from']), Point(e['to'])
    ln = min(lines, key=lambda g: g.distance(a) + g.distance(b))
    w = next(r['w'] for r in V.ROADS if r['line'] is ln)
    s0, s1 = ln.project(a), ln.project(b)
    part = substring(ln, min(s0, s1), max(s0, s1))
    if s1 < s0:
        part = LineString(part.coords[::-1])
    side = e.get('side', 'both')
    reach = w / 2 + float(e.get('width', 4.0))
    if side == 'both':
        return part.buffer(reach, cap_style='flat')
    return part.buffer(reach if side == 'left' else -reach, single_sided=True)


def collect(warn=print):
    """[{geom, to, col, h, kerb}] from all zone files; later entries win, ground patches win over walks"""
    out, patches = [], []
    for z, d in C.zones().items():
        for g in d.get('ground') or []:
            if isinstance(g, dict) and C._ring_ok(g.get('poly')):
                hard = g.get('mat', 'paving') not in ('grass', 'sand', 'gravel', 'dirt')
                patches.append(dict(geom=Polygon(g['poly']).buffer(0), to='remove', kerb=bool(g.get('keep_kerb', hard))))
        for i, e in enumerate(d.get('walks') or []):
            try:
                to = e.get('to_mat') or e.get('mat') or 'remove'
                if to not in MATS and to not in OPEN:
                    warn(f'walks {z}[{i}]: unknown material "{to}"')
                    continue
                geom = Polygon(e['poly']).buffer(0) if 'poly' in e else road_region(e, warn)
                if geom is None or geom.is_empty:
                    continue
                out.append(dict(geom=geom, to=to, col=e.get('col'), h=e.get('h'), kerb=bool(e.get('kerb', to in MATS))))
            except (KeyError, ValueError, TypeError) as ex:
                warn(f'walks {z}[{i}]: {type(ex).__name__}: {ex}')
    out += patches                      # a ground patch wins over a "walks" stretch it crosses
    return out


# recoloured flat paths seen in Street View; zone files add theirs with "paths": [{"p": [[x,n],...], "mat", "w", "col"}]
PATHS = [{'p': [[387.3, 53.8], [425.3, 110.3], [436.1, 129.9], [443.5, 145.8], [447.2, 154.9]], 'mat': 'blocks_red'}]   # way 437477096
FLAT = ('paving', 'paving_slabs', 'concrete_ground', 'asphalt', 'asphalt_worn', 'sett')


def paths(warn=print):
    out = []
    for i, e in enumerate(PATHS + [e for d in C.zones().values() for e in d.get('paths') or []]):
        try:
            mat = {'walk_red': 'blocks_red'}.get(e.get('mat'), e.get('mat', 'blocks_red'))
            if mat not in MATS:
                warn(f'paths[{i}]: unknown material "{mat}" (use {", ".join(MATS)})')
                continue
            out.append(dict(p=[[float(x), float(n)] for x, n in e['p']], mat=mat, w=float(e.get('w', 2.5)), col=e.get('col')))
        except (KeyError, ValueError, TypeError) as ex:
            warn(f'paths[{i}]: {type(ex).__name__}: {ex}')
    return out


def key():
    return json.dumps([[[o['geom'].wkt, o['to'], o.get('col'), o.get('h'), o['kerb']] for o in collect(lambda m: None)], paths(lambda m: None)])


def splat_patches():
    """open-ground overrides as ground patches, so the splat maps show grass / sand / gravel there"""
    import shapely
    res = []
    for z, d in C.zones().items():
        for e in d.get('walks') or []:
            to = e.get('to_mat') or e.get('mat')
            if to in ('grass', 'sand', 'gravel', 'dirt', 'earth'):
                try:
                    g = Polygon(e['poly']).buffer(0) if 'poly' in e else road_region(e, lambda m: None)
                    import world_vectors as V
                    g = g.difference(unary_union([r['line'].buffer(r['w'] / 2) for r in V.ROADS if r['line'].distance(g) < 1]))
                    for p in getattr(g, 'geoms', [g]):
                        if p.area > 0.5:
                            res.append(dict(mat='dirt' if to == 'earth' else to, poly=[[round(x, 2), round(n, 2)] for x, n in p.exterior.coords[:-1]]))
                except (KeyError, ValueError, TypeError, AttributeError):
                    pass
    return res


def apply(R, warn=print):
    """change R['surf'] in place (after the terrain, before roads and splats)"""
    base = unary_union([R['surf']['walk'], R['surf']['walk_red']])
    taken = Polygon()
    mats, kerbs, gone = [], [], []
    for o in reversed(collect(warn)):                         # later entries win
        g = o['geom'].difference(taken)
        taken = unary_union([taken, o['geom']])
        part = g.intersection(base).buffer(0)
        if part.is_empty:
            continue
        if o['to'] in MATS:
            mats.append((part, o))
        else:
            gone.append(part)
            if o['kerb']:
                kerbs.append(part)
    removed = unary_union(gone)
    if not removed.is_empty:
        for k in ('walk', 'walk_red', 'plaza'):
            R['surf'][k] = R['surf'][k].difference(removed).buffer(0)
    R['walk_base'], R['walk_mats'], R['walk_kerbs'] = base, mats, kerbs
    flat = unary_union([R['surf'][k] for k in FLAT if k in R['surf']])
    R['path_mats'] = [(LineString(e['p']).buffer(e['w'] / 2 + 0.12, cap_style='flat', join_style='round').intersection(flat).buffer(0), e)
                      for e in paths(warn)]
    print('walk overrides:', len(mats), 'materials,', round(removed.area), 'm2 removed')

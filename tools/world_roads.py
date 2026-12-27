"""roads.glb: nawierzchnie (union bez nakladek, siatka 1.25 m), pasy koleinowe, chodniki z kraweznikami, oznakowanie."""
import math
import numpy as np
import shapely
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Polygon, Point, MultiLineString, box
from shapely.ops import unary_union
from world_common import *
import world_vectors as V
import facades_common
from world_mesh import grid_tris, polys_of
from world_gltf import write_glb

TILE = 300.0


def vnoise(P, scale, seed):
    rng = np.random.default_rng(seed)
    g = rng.random((256, 256))
    return ndimage.map_coordinates(g, [(P[:, 1] / scale) % 256, (P[:, 0] / scale) % 256], order=3, mode='grid-wrap')


class Builder:
    def __init__(self, R):
        self.D = R['D'].astype(float)
        gy, gx = np.gradient(self.D)
        self.gx, self.gn = gx, -gy
        self.parts = {}
        # probki osi do UV
        pts, rid, s, tg, hw = [], [], [], [], []
        roads = [r for r in V.ROADS if r['kind'] != 'dirt']
        for ro in V.ROUNDABOUTS:
            a = np.linspace(0, 2 * math.pi, 200)
            rad = (ro['r_in'] + ro['r_out']) / 2
            p = np.array(ro['c']) + rad * np.stack([np.cos(a), np.sin(a)], 1)
            roads.append(dict(p=p, w=ro['r_out'] - ro['r_in'], kind='asphalt'))
        for k, r in enumerate(roads):
            p = r['p']
            d = np.gradient(p, axis=0)
            d /= np.linalg.norm(d, axis=1)[:, None] + 1e-9
            pts.append(p); tg.append(d)
            s.append(np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))] + (k * 7.3) % 11)
            rid.append(np.full(len(p), k)); hw.append(np.full(len(p), r['w'] / 2))
        self.pts, self.tg = np.vstack(pts), np.vstack(tg)
        self.s, self.rid, self.hw = np.concatenate(s), np.concatenate(rid), np.concatenate(hw)
        self.tree = cKDTree(self.pts)
        # UV "road" tylko wzgledem drog tej samej rodziny (szuter / utwardzone), inaczej przy stykach tekstura sie lamie
        gt = np.array([r['kind'] == 'g_track' for r in roads])[self.rid]
        self.family = {True: (np.flatnonzero(gt), cKDTree(self.pts[gt])), False: (np.flatnonzero(~gt), cKDTree(self.pts[~gt]))}
        self.road_trees = {}
        self.road_slice = {}
        for k in range(len(roads)):
            i = np.flatnonzero(self.rid == k)
            self.road_slice[k] = i
            self.road_trees[k] = cKDTree(self.pts[i])

    def height(self, P):
        r, c = rc(P[:, 0], P[:, 1])
        return ndimage.map_coordinates(self.D, [r, c], order=1, mode='nearest')

    def drape(self, P, y):
        lock = np.load(f'{ROOT}/tools/world_lock_podole.npz')
        x0, n0 = float(lock['c0']) - 900, 900 - float(lock['r0'])
        inside = (P[:, 0] > x0 + 1) & (P[:, 0] < x0 + lock['h'].shape[1] - 2) & (P[:, 1] < n0 - 1) & (P[:, 1] > n0 - lock['h'].shape[0] + 2)
        if not inside.any():
            return y
        if not hasattr(self, 'T'):
            self.T = np.fromfile(f'{OUT}/height.bin', '<u2').reshape(NG, NG).astype(float) / 1000 - 10
        fx, fz = P[inside, 0] + 900, 900 - P[inside, 1]
        c, r = fx.astype(int), fz.astype(int)
        fx, fz = fx - c, fz - r
        T = self.T
        a, b, d, e = T[r, c], T[r, c + 1], T[r + 1, c], T[r + 1, c + 1]
        y = y.copy()
        y[inside] = np.where(fx + fz < 1, a + (b - a) * fx + (d - a) * fz, e + (d - e) * (1 - fx) + (b - e) * (1 - fz)) + 0.045
        return y

    def normal(self, P):
        r, c = rc(P[:, 0], P[:, 1])
        gx = ndimage.map_coordinates(self.gx, [r, c], order=1, mode='nearest')
        gn = ndimage.map_coordinates(self.gn, [r, c], order=1, mode='nearest')
        n = np.stack([-gx, np.ones(len(P)), gn], 1)
        return n / np.linalg.norm(n, axis=1)[:, None]

    def add(self, mat, P, I, col, lift=0.0, uvmode='road', tag=''):
        """col: funkcja (P)->rgba (N,4)."""
        if len(I) == 0:
            return
        cen = P[I].mean(1)
        idx, tree = self.family[mat == 'g_track']
        d, i = tree.query(cen)
        i = idx[i]
        k = self.rid[i]
        k = np.where((uvmode == 'planar') | (d > self.hw[i] + 3.5), -1, k)
        for tile_key in [None]:
            tk = (np.floor((cen[:, 0] + 900) / TILE).astype(int) * 100 + np.floor((cen[:, 1] + 900) / TILE).astype(int))
        for t in np.unique(tk):
            sel = np.flatnonzero(tk == t)
            key = np.stack([I[sel].ravel(), np.repeat(k[sel], 3)], 1)
            u, inv = np.unique(key, axis=0, return_inverse=True)
            vp = P[u[:, 0]]
            uv = vp.copy()
            for road in np.unique(u[:, 1]):
                if road < 0:
                    continue
                m = u[:, 1] == road
                _, j = self.road_trees[road].query(vp[m])
                j = self.road_slice[road][j]
                rel = vp[m] - self.pts[j]
                t_ = self.tg[j]
                uv[m, 0] = rel[:, 1] * t_[:, 0] - rel[:, 0] * t_[:, 1]
                uv[m, 1] = self.s[j] + (rel * t_).sum(1)
            y = self.height(vp) + lift
            if mat == 'g_track' or tag == 'drape':
                y = self.drape(vp, y)
            if tag.startswith('gate'):      # przy progu bramy: tuz pod wierzchem betonowego pasa (teren +2,5 cm)
                y = self.drape(vp, y) - (0.025 if tag == 'gate' else 0.018)
            self.raw(mat + ('|' + tag if tag else ''), t, vp, y, self.normal(vp), uv, col(vp), inv.reshape(-1, 3))

    def raw(self, mat, tile, P, y, nrm, uv, col, I):
        pos = np.stack([P[:, 0], y, -P[:, 1]], 1)
        lst = self.parts.setdefault((mat, int(tile)), [])
        lst.append((pos, nrm, uv, col, I))

    def walls(self, mat, lines, y0, y1, col, top=0.0, inward=None):
        """pionowe scianki wzdluz linii (y wzgledem D); top>0: pasek gorny w strone inward."""
        for ln in lines:
            if ln.length < 0.3:
                continue
            p = V.densify(np.asarray(ln.coords), 1.5)
            if len(p) < 2:
                continue
            d = np.gradient(p, axis=0)
            d /= np.linalg.norm(d, axis=1)[:, None] + 1e-9
            nr = np.stack([-d[:, 1], d[:, 0]], 1)
            if inward is not None:
                q = p + nr * 0.12
                flip = shapely.contains_xy(inward, q[:, 0], q[:, 1]).mean() < 0.5
                if flip:
                    nr = -nr
            h = self.height(p)
            s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
            n = len(p)
            cen = p.mean(0)
            tile = int(np.floor((cen[0] + 900) / TILE)) * 100 + int(np.floor((cen[1] + 900) / TILE))
            def strip(a, ya, b, yb, nvec, va, vb):
                P = np.vstack([a, b])
                y = np.r_[ya, yb]
                uv = np.stack([np.r_[s, s], np.r_[np.full(n, va), np.full(n, vb)]], 1)
                I = []
                for i in range(n - 1):
                    I += [(i, i + 1, n + i + 1), (i, n + i + 1, n + i)]
                I = np.array(I)
                v = np.stack([P[:, 0], y, -P[:, 1]], 1)
                fn = np.cross(v[I[:, 1]] - v[I[:, 0]], v[I[:, 2]] - v[I[:, 0]])
                if (fn * nvec[0]).sum() < 0:
                    I = I[:, [0, 2, 1]]
                self.raw(mat, tile, P, y, np.tile(nvec[0], (2 * n, 1)) if len(nvec) == 1 else np.vstack([nvec, nvec]), uv,
                         np.tile(col, (2 * n, 1)), I)
            outn = np.stack([-nr[:, 0], np.zeros(n), nr[:, 1]], 1)  # na zewnatrz (od inward)
            strip(p, h + y0, p, h + y1, outn, 0, y1 - y0)
            if top > 0:
                up = np.tile([0.0, 1.0, 0.0], (n, 1))
                strip(p, h + y1, p + nr * top, h + y1 + 0.004, up, 0, top)

    def meshes(self):
        out = []
        for (mat, tile), lst in sorted(self.parts.items()):
            off = 0
            I = []
            for p, n, uv, c, i in lst:
                I.append(i + off)
                off += len(p)
            out.append((f'{mat.replace("|", "_")}_{tile}', mat.split('|')[0], *[np.vstack([x[j] for x in lst]) for j in range(4)], np.vstack(I)))
        return out


def lines_of(g):
    if g.is_empty:
        return []
    if g.geom_type == 'LineString':
        return [g]
    out = []
    for p in getattr(g, 'geoms', []):
        out += lines_of(p)
    return out


def tint(base, amp=0.12, seed=0, alpha=None, patches=0.0):
    def f(P):
        n = vnoise(P, 9.0, seed) * 0.6 + vnoise(P, 2.3, seed + 1) * 0.4
        c = np.array(base)[None, :] * (1 + (n - 0.5) * 2 * amp)[:, None]
        if patches:
            q = vnoise(P, 4.0, seed + 7)
            c *= np.where(q > 0.68, 1 - patches, np.where(q < 0.27, 1 + patches * 0.6, 1.0))[:, None]
        a = np.ones(len(P)) if alpha is None else alpha(P)
        return np.concatenate([np.clip(c, 0, 1), a[:, None]], 1)
    return f


def bands(B, mat, area, lines, radii, alphas, shades, base, seed, lift=0.0, cell=2.2, widths=None):
    """pasy wokol osi: granice siatki na promieniach radii; alfa i jasnosc wg odleglosci od osi."""
    pts = np.vstack([V.densify(np.asarray(l.coords), 0.2) for l in lines])
    tree = cKDTree(pts)
    hws = None
    if widths is not None:
        hws = np.concatenate([np.full(len(V.densify(np.asarray(l.coords), 0.2)), w / 2) for l, w in zip(lines, widths)])
    def col(P):
        d, _ = tree.query(P)
        a = np.interp(d, radii, alphas)
        if hws is not None:
            _, i = tree.query(P)
            u = hws[i] - d - vnoise(P, 1.3, seed + 3) * 0.4   # odleglosc od poszarpanego brzegu
            a = a * np.clip(u / 0.45, 0, 1)
        sh = np.interp(d, radii, shades)
        c = tint(base, 0.14, seed)(P)
        c[:, :3] = np.clip(c[:, :3] * sh[:, None], 0, 1)
        c[:, 3] = a
        return c
    ml = MultiLineString([l.simplify(0.05) for l in lines])
    prev = Polygon()
    covered = Polygon()
    for r in radii[1:]:
        cur = ml.buffer(r, quad_segs=3).simplify(0.04)
        ring = cur.difference(prev).intersection(area)
        prev = cur
        P, I = grid_tris(ring, cell)
        B.add(mat, P, I, col, lift)
    return area.difference(prev)


def build(R):
    B = Builder(R)
    surf, bunion = R['surf'], R['bunion']
    car = R['car']
    outer = car.buffer(-0.45, quad_segs=2).simplify(0.06)

    def edge_alpha(edge_val):
        sh = car.buffer(-0.12, quad_segs=2)
        shapely.prepare(sh)
        return lambda P: np.where(shapely.contains_xy(sh, P[:, 0], P[:, 1]), 1.0, edge_val)

    BASE = dict(asphalt=(0.86, 0.86, 0.87), asphalt_worn=(0.93, 0.92, 0.9), sett=(0.9, 0.89, 0.87),
                concrete_ground=(0.78, 0.76, 0.72), paving=(0.72, 0.7, 0.68), paving_slabs=(0.85, 0.83, 0.8))
    ea = edge_alpha(0.35)
    # ulice lokalne: jasny, wytarty asfalt
    jasne = ('Tadeusza Kościuszki', 'Buźniczna')                 # wg zdjec: splowialy, jasny
    asfalt = ('Jana Sienieńskiego', 'Bardzka', 'Klasztorna')     # wg zdjec: zwykly szary asfalt
    lokalne = [q for q in V.ROADS if q['kind'] in ('asphalt', 'asphalt_worn') and q['id'] != 225855160 and q['name'] not in asfalt
               and (q['hw'] in ('residential', 'unclassified', 'living_street', 'service') or q['name'] in jasne)]
    glowne = [q['line'].buffer(q['w'] / 2 + 0.3) for q in V.ROADS
              if q['hw'] in ('primary', 'secondary', 'tertiary') and q['name'] not in jasne]
    minor = unary_union([q['line'].buffer(q['w'] / 2 + 0.8) for q in lokalne]).difference(unary_union(glowne))
    path_cut = unary_union([g for g, _ in R.get('path_mats', [])] or [Polygon()])
    for k, (g, e) in enumerate(R.get('path_mats', [])):          # recoloured stretches of the flat paths
        import walks
        mat, base, _ = walks.MATS[e['mat']]
        if e.get('col'):
            base = tuple(min(1.0, int(e['col'][i:i + 2], 16) / 255 * 1.25) for i in (1, 3, 5))
        P, I = grid_tris(g, 1.5)
        B.add(mat, P, I, tint(base, 0.07, 140 + k, ea, 0.05), 0.004, 'road')
    for k, (mat, base) in enumerate(BASE.items()):
        g = surf[mat].difference(path_cut) if not path_cut.is_empty else surf[mat]
        if g.is_empty:
            continue
        if mat in ('asphalt', 'asphalt_worn'):
            old = g.intersection(minor)
            g = g.difference(minor)
            for part, cs in ((old.intersection(outer), 1.6), (old.difference(outer), 3.0)):
                P, I = grid_tris(part, cs)
                B.add('concrete_ground', P, I, tint((0.6, 0.58, 0.545), 0.16, 120 + k, ea, 0.1), 0.0, 'road')
        if mat == 'concrete_ground':
            g = g.difference(V.GATE_APRON)
            apron = surf[mat].intersection(V.GATE_APRON)
            for part, cs in ((apron.intersection(outer), 0.45), (apron.difference(outer), 0.45)):
                P, I = grid_tris(part, cs)
                B.add(mat, P, I, tint((0.64, 0.625, 0.59), 0.12, 91, ea), 0.0, 'road', 'gate')
        core = g.intersection(outer)
        rim = g.difference(outer)
        pat = dict(asphalt=0.07, asphalt_worn=0.14, concrete_ground=0.12).get(mat, 0.05)
        for part, cs in ((core, 1.5), (rim, 3.0)):
            P, I = grid_tris(part, cs)
            tn = tint(base, 0.09, k * 11, ea, pat)
            if mat == 'concrete_ground':   # ul. Podole: szarszy, bardziej zniszczony beton
                def tn(p, f=tn):
                    c = f(p)
                    m = (p[:, 0] > -20) & (p[:, 0] < 24) & (p[:, 1] > -2) & (p[:, 1] < 42)
                    c[m, :3] *= (0.82 + 0.16 * (vnoise(p[m], 1.7, 91) - 0.5) * 2)[:, None]
                    c[~m, :3] *= (0.72 + 0.3 * (vnoise(p[~m], 2.4, 94) - 0.5))[:, None]
                    return c
            B.add(mat, P, I, tn, 0.0,
                  'planar' if mat in ('paving_slabs',) else 'road')
    # szuter: koleiny
    tracks = [r['line'] for r in V.ROADS if r['kind'] == 'g_track']
    hw = 1.55
    left = bands(B, 'g_track', surf['g_track'], tracks,
                 [0.0, 0.25, 0.55, 0.95, 1.3, 1.75],
                 [0.05, 0.2, 1.0, 1.0, 1.0, 1.0],
                 [0.7, 0.75, 1.0, 1.0, 0.9, 0.82], (0.98, 0.95, 0.9), 40,
                 widths=[r['w'] for r in V.ROADS if r['kind'] == 'g_track'])
    park = unary_union([g for m, g in V.PARK_AREAS if m == 'g_track'] or [Polygon()])
    P, I = grid_tris(left.intersection(park), 1.6)   # szutrowe parkingi
    B.add('g_track', P, I, tint((0.9, 0.87, 0.83), 0.14, 41, ea), 0.0, 'planar')
    # chodniki, plac: podniesione, krawezniki
    rynek = V.RYNEK.buffer(0.5)
    raised = [('plaza', surf['plaza'], 'paving_slabs', (0.74, 0.725, 0.7), 0.06),
              ('walk_rynek', surf['walk'].intersection(rynek), 'paving', (0.86, 0.83, 0.79), 0.06),
              ('walk', surf['walk'].difference(rynek), 'paving', (0.74, 0.72, 0.7), 0.11),
              ('walk_red', surf['walk_red'], 'paving', (0.92, 0.56, 0.47), 0.11)]
    hgts = {}
    for k, (part, o) in enumerate(R.get('walk_mats', [])):        # surveyed material / colour of a stretch of sidewalk
        import walks
        mat, base, _ = walks.MATS[o['to']]
        if o.get('col'):
            base = tuple(min(1.0, int(o['col'][i:i + 2], 16) / 255 * 1.25) for i in (1, 3, 5))
        had = next((h_ for n_, g_, _, _, h_ in raised if g_.intersection(part).area > 0.3 * part.area), 0.11)
        raised = [(n_, g_.difference(part).buffer(0), m_, b_, h_) for n_, g_, m_, b_, h_ in raised]
        raised.append((f'walk_z{k}', part, mat, base, float(o['h']) if o.get('h') is not None else had))
    islands = surf['concrete_ground'].intersection(unary_union(V.ISLANDS))
    allraised = unary_union([g for _, g, _, _, _ in raised])
    carb = car.buffer(0.06, quad_segs=2)
    for part in R.get('walk_kerbs', []):                          # sidewalk taken away but the kerb stays
        line = R['walk_base'].boundary.simplify(0.04).intersection(carb).intersection(part.buffer(0.15))
        B.walls('concrete', lines_of(shapely.line_merge(line) if line.geom_type != 'LineString' else line),
                -0.03, 0.09, np.array([0.76, 0.75, 0.72, 1.0]), 0.15, part)
    for k, (name, g, mat, base, hgt) in enumerate(raised):
        if g.is_empty:
            continue
        P, I = grid_tris(g, 2.0 if name == 'plaza' else 1.5)
        B.add(mat, P, I, tint(base, 0.07, 70 + k, None, 0.05), hgt, 'planar' if name in ('plaza', 'walk_rynek') else 'road')
        bnd = g.boundary.simplify(0.04)
        kerb = bnd.intersection(carb)
        B.walls('concrete', lines_of(shapely.line_merge(kerb) if kerb.geom_type != 'LineString' else kerb),
                -0.02, hgt + 0.012, np.array([0.78, 0.77, 0.74, 1.0]), 0.15, g)
        rest = bnd.difference(carb).difference(allraised.buffer(-0.06).buffer(0.1) if False else Polygon())
        others = unary_union([h for n2, h, _, _, _ in raised if n2 != name])
        rest = rest.difference(others.buffer(0.08))
        B.walls(mat, lines_of(rest), -0.08, hgt, np.array([base[0] * 0.7, base[1] * 0.7, base[2] * 0.7, 1.0]), 0.0, g)
    # pierscien najazdowy i wyspy rond: kraweznik
    for ro in V.ROUNDABOUTS:
        c = Point(ro['c'])
        B.walls('concrete', [LineString(c.buffer(ro['r_apron'], 48).exterior.coords)], -0.05, 0.14,
                np.array([0.8, 0.79, 0.76, 1.0]), 0.25, c.buffer(ro['r_apron'] + 1, 48).difference(c.buffer(ro['r_apron'], 48)))
    B.walls('concrete', lines_of(islands.boundary.simplify(0.05)), -0.02, 0.07, np.array([0.82, 0.81, 0.78, 1.0]), 0.2, islands)

    crumbled_ends(B, car)
    worn(B, car, minor.difference(surf['g_track']), lokalne)
    rynek_bands(B, surf)
    podole(B, surf, car)
    markings(B, car, surf)
    ms = B.meshes()
    write_glb(f'{OUT}/roads.glb', ms)
    return sum(len(m[6]) for m in ms), sum(len(m[2]) for m in ms)


def worn(B, car, minor, streets):
    """laty i piaszczyste, poszarpane brzegi ulic lokalnych."""
    rng = np.random.default_rng(31)
    area = car.intersection(minor)
    shapely.prepare(area)
    dark, pale = [], []
    for q in streets:
        ln = q['line']
        for s in np.arange(rng.uniform(8, 30), ln.length, 45.0):
            p = np.array(ln.interpolate(s + rng.uniform(-5, 5)).coords[0])
            t = np.array(ln.interpolate(s + 1).coords[0]) - np.array(ln.interpolate(s - 1).coords[0])
            t /= np.linalg.norm(t) + 1e-9
            nr = np.array([-t[1], t[0]])
            if not area.contains(Point(p)):
                continue
            c = p + nr * rng.uniform(-0.2, 0.2) * q['w']
            a, b = rng.uniform(0.7, 2.0), rng.uniform(0.35, 0.7)          # ciete pila: prostokaty wzdluz jezdni
            poly = [c + t * u * a + nr * v * b for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            (dark if rng.random() < 0.65 else pale).append(Polygon(poly))
    for polys, mat, base, al in ((dark, 'asphalt_worn', (0.95, 0.94, 0.92), 0.38), (pale, 'concrete_ground', (0.78, 0.76, 0.71), 0.35)):
        P, I = grid_tris(unary_union(polys).intersection(area), 2.0)
        B.add(mat, P, I, tint(base, 0.08, 95, lambda p, al=al: np.full(len(p), al)), 0.007, 'planar', 'paint')
    # brzegi: piasek nawiany na jezdnie
    rim = car.difference(car.buffer(-0.65, quad_segs=2)).intersection(minor.buffer(-0.2))
    rim = rim.difference(shapely.box(-45, -85, 60, 45)).simplify(0.08)
    edge = []
    for ln in lines_of(car.boundary):
        edge.append(V.densify(np.asarray(ln.coords), 0.25))
    tree = cKDTree(np.vstack(edge))
    def alpha(p):
        d, _ = tree.query(p)
        return np.clip(1 - d / 0.6, 0, 1) * np.clip(vnoise(p, 0.9, 96) * 3.2 - 0.9, 0, 1)
    P, I = grid_tris(rim, 1.2)
    B.add('g_track', P, I, tint((0.92, 0.86, 0.74), 0.1, 97, alpha), 0.009, 'planar', 'paint')


def rynek_bands(B, surf):
    """ciemniejsze pasy w posadzce placu (rynek_7), rownolegle do dluzszej pierzei."""
    plaza = surf['plaza']
    if plaza.is_empty:
        return
    box_ = np.array(V.RYNEK.minimum_rotated_rectangle.exterior.coords)[:-1]
    e = max((box_[(i + 1) % 4] - box_[i] for i in range(4)), key=np.linalg.norm)
    t = e / np.linalg.norm(e)
    nr = np.array([-t[1], t[0]])
    c = np.array(V.RYNEK.centroid.coords[0])
    rng = np.random.default_rng(7)
    stripes = []
    for off in np.arange(-70, 70, 4.6):
        s = -90.0
        while s < 90:
            ln = rng.uniform(9, 30)
            a, b = c + nr * off + t * s, c + nr * off + t * min(s + ln, 90)
            stripes.append(LineString([a, b]).buffer(0.45, cap_style='flat'))
            s += ln + rng.uniform(2, 14)
    P, I = grid_tris(unary_union(stripes).intersection(plaza.buffer(-0.4)), 2.0)
    B.add('paving', P, I, tint((0.47, 0.45, 0.44), 0.08, 98), 0.064, 'planar', 'paint')      # a different, smaller bond: in the slab texture itself the band read as a see-through sheet


def podole(B, surf, car):
    """ulica przy bramie Podole 10 (plyty z fugami, lata, wlazy, kraweznik) i slad przez tylna czesc posesji."""
    way = next(q for q in V.ROADS if q['id'] == 225855160)['line']
    if way.coords[0][1] > way.coords[-1][1]:
        way = LineString(way.coords[::-1])     # od bramy na NE
    area = surf['concrete_ground'].intersection(unary_union([way.buffer(3.0), V.PODOLE_APRON]))
    o = np.array(way.interpolate(0).coords[0])
    t = np.array(way.interpolate(14).coords[0]) - o
    t /= np.linalg.norm(t)
    nr = np.array([-t[1], t[0]])
    rng = np.random.default_rng(10)
    joints = []
    for s in np.arange(-15, way.length, 3.1):
        c = o + t * (s + rng.uniform(-0.25, 0.25))
        joints.append(LineString([c + nr * a + t * rng.uniform(-0.06, 0.06) for a in np.linspace(-9, 9, 13)]))
    for off in (0.05, -3.2, 3.3):
        joints.append(LineString([o + t * s + nr * (off + rng.uniform(-0.04, 0.04)) for s in np.arange(-16, way.length, 1.5)]))
    j = unary_union([q.buffer(0.014, cap_style='flat', quad_segs=1) for q in joints]).intersection(area.buffer(-0.05))
    flat = lambda rgb, a: (lambda p: np.tile(np.r_[rgb, a], (len(p), 1)))
    P, I = grid_tris(j, 1.5)
    B.add('roadpaint', P, I, flat((0.16, 0.15, 0.135), 0.6), 0.006, 'planar')

    def rect(s_, off, a, b):
        c = o + t * s_ + nr * off
        return Polygon([c + t * u * a + nr * v * b for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    patch = unary_union([rect(15.5, -0.7, 1.7, 0.5), rect(26.0, 0.9, 1.1, 0.4)]).intersection(area)
    P, I = grid_tris(patch, 0.8)
    B.add('asphalt_worn', P, I, tint((1.0, 0.98, 0.95), 0.03, 92, lambda p: np.full(len(p), 0.38)), 0.008, 'planar', 'paint')
    for c in ((-6.6, 3.9), tuple(o + t * 15.2 + nr * -0.55)):
        for rad, rgb, lift in ((0.4, (0.30, 0.29, 0.27), 0.011), (0.31, (0.075, 0.065, 0.055), 0.014)):
            P, I = grid_tris(Point(c).buffer(rad, 8), 2.0)
            B.add('roadpaint', P, I, flat(rgb, 1.0), lift, 'planar')
    # kraweznik z trawa po stronie NW, ciemna kostka po stronie SE (przed Podole 8)
    foot = unary_union(V.FOOTPRINTS)
    edge = way.offset_curve(2.28)
    edge = edge.intersection(shapely.box(-20, 10.5, 30, 60)).difference(foot.buffer(0.15))
    kerbs = lines_of(edge)
    if kerbs:
        B.walls('concrete', kerbs, -0.04, 0.06, np.array([0.66, 0.65, 0.61, 1.0]), 0.15,
                way.offset_curve(2.55).buffer(0.3))
    cob = way.buffer(4.6, cap_style='flat').difference(way.buffer(2.15)).intersection(
        way.offset_curve(-3.2).buffer(1.6, cap_style='flat')).intersection(shapely.box(-2, 9.5, 20, 30))
    cob = cob.difference(unary_union([foot.buffer(0.1), car, V.NO_WALK]))
    P, I = grid_tris(cob, 1.0)
    B.add('paving', P, I, tint((0.42, 0.40, 0.39), 0.12, 93), 0.012, 'planar', 'drape')
    gate_joint(B)
    # dwie koleiny od konca siatki podjazdu (n -22) przez tylna brame na wal, poszarpane krawedzie
    ex = LineString(V.densify(np.array(V.EXIT_PATH), 0.5)).intersection(shapely.box(-20, -90, 30, -21.5))
    ex = max(lines_of(ex), key=lambda q: q.length)
    tree = cKDTree(V.densify(np.asarray(ex.coords), 0.1))
    def rut(p):
        d, _ = tree.query(p)
        u = np.abs(d - 0.86) + (vnoise(p, 0.45, 57) - 0.5) * 0.3 + (vnoise(p, 2.1, 58) - 0.5) * 0.16
        a = np.clip((0.33 - u) / 0.12, 0, 1) * np.clip(0.55 + vnoise(p, 1.6, 59) * 0.8, 0, 1)
        return a * np.clip((-21.5 - p[:, 1]) / 2.0, 0, 1) * 0.92
    area = ex.buffer(1.35, cap_style='flat').difference(ex.buffer(0.45, cap_style='flat')).difference(car)
    P, I = grid_tris(area, 0.24)
    col = tint((1.0, 0.98, 0.92), 0.10, 55, rut)          # jasne, ubite koleiny jak na siatce podjazdu i na wale
    B.add('g_track', P, I, col, 0.0, 'planar', 'drape')


def gate_joint(B):
    """przy progu bramy: spekania, lata starego asfaltu oraz mech i ziemia w spoinie."""
    g0, u, o = V._GR, V.GATE_U, V.GATE_O
    at = lambda s, d: g0 + u * s + o * d
    rng = np.random.default_rng(12)
    cracks = []
    for k in range(9):
        p = at(rng.uniform(-0.4, 5.6), rng.uniform(0.2, 1.6))
        a = rng.uniform(0, math.pi)
        pts = [p]
        for _ in range(6):
            a += rng.uniform(-0.7, 0.7)
            pts.append(pts[-1] + 0.22 * np.array((math.cos(a), math.sin(a))))
        cracks.append(LineString(pts))
    area = V.GATE_APRON.buffer(-0.02)
    P, I = grid_tris(unary_union([c.buffer(0.008, quad_segs=1) for c in cracks]).intersection(area), 1.0)
    B.add('roadpaint', P, I, lambda p: np.tile((0.12, 0.115, 0.105, 0.55), (len(p), 1)), 0.0, 'planar', 'gatepaint')
    patch = Polygon([at(s, d) for s, d in ((1.1, 0.55), (2.7, 0.55), (2.7, 1.35), (1.1, 1.35))])
    P, I = grid_tris(patch, 0.6)
    B.add('asphalt_worn', P, I, tint((0.9, 0.89, 0.87), 0.05, 99, lambda p: np.full(len(p), 0.32)), 0.0, 'planar', 'gatepaint')

    def moss(p):
        d = (p - g0) @ o
        n = vnoise(p, 0.22, 101) * 0.6 + vnoise(p, 0.8, 102) * 0.7
        return np.clip((n - 0.42 - np.maximum(d - 0.22, 0) * 2.2) * 2.6, 0, 1) * 0.85
    band = Polygon([at(s, d) for s, d in ((-0.7, 0.14), (6.1, 0.14), (6.1, 0.55), (-0.7, 0.55))])
    P, I = grid_tris(band, 0.12)
    B.add('g_track', P, I, tint((0.34, 0.36, 0.2), 0.22, 103, moss), 0.0, 'planar', 'paint')


def crumbled_ends(B, car):
    """koniec asfaltu przy szutrze: nawiany zwir na krawedzi i okruchy asfaltu dalej."""
    for k, (q, d, w) in enumerate(V.TRIMS):
        q = np.asarray(q)
        nr = np.array([-d[1], d[0]])
        box_ = lambda s0, s1: Polygon([q + d * s + nr * v for s, v in ((s0, -w / 2 - .25), (s1, -w / 2 - .25), (s1, w / 2 + .25), (s0, w / 2 + .25))])
        def grit(p, q=q, d=d, k=k):
            s = (p - q) @ d
            n = vnoise(p, 0.35, 70 + k % 5) * 0.65 + vnoise(p, 1.1, 71) * 0.6
            side = np.clip((w / 2 + 0.25 - np.abs((p - q) @ np.array([-d[1], d[0]]))) / 0.5 + (n - 0.8), 0, 1)
            return np.clip((s + 1.3 + (n - 0.6) * 1.8) * 1.6, 0, 1) * np.clip(1 - (s - 0.25) / 0.6, 0, 1) * side
        def crumbs(p, q=q, d=d, k=k):
            s = (p - q) @ d
            return np.clip((vnoise(p, 0.3, 80 + k % 5) - 0.56 - s * 0.6) * 7, 0, 1) * 0.75
        P, I = grid_tris(box_(-1.6, 0.8), 0.25)
        B.add('g_track', P, I, tint((1.0, 0.96, 0.88), 0.08, 97, lambda p, g=grit: g(p) * 0.8), 0.012, 'planar', 'paint')
        P, I = grid_tris(box_(-0.05, 0.9).difference(car.difference(box_(-0.05, 0.9).buffer(0.01))), 0.2)
        B.add('concrete_ground', P, I, tint((0.6, 0.58, 0.545), 0.08, 98, crumbs), 0.014, 'road', 'paint')   # ten sam kolor co jezdnia


def markings(B, car, surf):
    white = np.array([0.82, 0.81, 0.78, 0.92])
    paved = unary_union([surf['asphalt'], surf['asphalt_worn']]).intersection(shapely.box(-899, -899, 899, 899))
    shapely.prepare(paved)

    def paint(line, width, dash=None, gap=0.0, lift=0.007):
        if line.length < 0.5:
            return
        segs = [(0, line.length)] if dash is None else [(s, min(s + dash, line.length))
                                                        for s in np.arange(0.5, line.length, dash + gap)]
        polys = []
        for a, b in segs:
            if b - a < 0.3:
                continue
            pts = [line.interpolate(s) for s in np.linspace(a, b, max(int((b - a) / 1.0) + 2, 2))]
            polys.append(LineString(pts).buffer(width / 2, cap_style='flat', join_style='mitre'))
        if not polys:
            return
        P, I = grid_tris(unary_union(polys).intersection(paved), 3.0)
        B.add('roadpaint', P, I, lambda p: np.tile(white, (len(p), 1)) * np.r_[1, 1, 1, 1][None, :], lift)

    roads = V.ROADS
    bufs = [r['line'].buffer(r['w'] / 2 + 0.6) if r['kind'] in ('asphalt', 'asphalt_worn', 'sett') else Polygon() for r in roads]
    circles = unary_union([Point(r['c']).buffer(r['r_out'] + 0.4, 48) for r in V.ROUNDABOUTS])
    isl = unary_union(V.ISLANDS).buffer(0.3)
    for k, r in enumerate(roads):
        main = r['hw'] in ('primary', 'secondary')   # zdjecia: na ulicach lokalnych i Koscielnej brak linii
        sien = r['name'] == 'Jana Sienieńskiego' and not r['oneway'] and r['kind'] == 'asphalt_worn'
        if not main and not sien:
            continue
        # skrzyzowania: przerwy tam, gdzie wpada inna droga
        others = [bufs[j] for j, o in enumerate(roads) if j != k and o['hw'] not in ('footway', 'cycleway', 'path')
                  and bufs[k].intersects(bufs[j]) and o['hw'] not in ('primary', 'secondary')
                  and not (o['hw'] == r['hw'])]
        junction = unary_union(others).buffer(0.5) if others else Polygon()
        ln = r['line']
        if not r['oneway']:
            c = ln.difference(unary_union([junction, circles, isl]))
            if sien:                        # Street View 2021-2024: brak linii na poludnie od n=400 (przy Nowym Rynku),
                c = c.intersection(box(-900, 400, 900, 900))     # przerywana dalej, podwojna tylko na luku przy nr 9-11
                twin = c.intersection(unary_union([Point(-52, 447).buffer(27), Point(-221, 596.5).buffer(20)]))   # i przed zebra
                for part in lines_of(c.difference(twin.buffer(0.3))):
                    paint(part, 0.12, 4.0, 4.0)
            else:
                # podwojna linia: DW756 przy moscie (most_dw756_sv_1.jpg)
                dz = unary_union([LineString(d['p']) for d in V.DECKS if d['road'] == 245376281]).buffer(140)
                twin = c.intersection(dz) if r['ref'] == '756' else LineString()
                for part in lines_of(c.difference(twin.buffer(0.3))):
                    paint(part, 0.12, 3.0 if r['hw'] != 'primary' else 4.0, 3.0 if r['hw'] != 'primary' else 8.0)
            for part in lines_of(twin):
                for off in (-0.11, 0.11):
                    for q in lines_of(part.offset_curve(off)):
                        paint(q, 0.09)
        if r['hw'] in ('primary', 'secondary'):
            for side in (1, -1):
                o = ln.offset_curve(side * (r['w'] / 2 - 0.28), join_style='round')
                cut = [junction, circles]
                if r['oneway']:
                    cut += [bufs[j] for j, q in enumerate(roads) if j != k and q['ref'] == '764' and bufs[k].intersects(bufs[j])]
                o = o.difference(unary_union(cut))
                for part in lines_of(o):
                    paint(part, 0.12)
    for ro in V.ROUNDABOUTS:
        c = Point(ro['c'])
        arms = unary_union([r['line'].buffer(r['w'] / 2) for r in roads if r['ref'] == '764'])
        paint(LineString(c.buffer(ro['r_out'] - 0.25, 64).exterior.coords).difference(arms) if False else
              LineString(c.buffer(ro['r_in'] + 0.2, 64).exterior.coords), 0.14)
        for part in lines_of(LineString(c.buffer(ro['r_out'] - 0.2, 64).exterior.coords).difference(arms)):
            paint(part, 0.14)
    for isl_ in V.ISLANDS:
        for part in lines_of(LineString(isl_.buffer(0.3).exterior.coords)):
            paint(part, 0.14)
    # zygzaki zatok autobusowych na polnocnym koncu Sienienskiego (Street View 2024): (od, do, strona drogi)
    for a_, b_, toward in (((-340, 700), (-361, 723), (-360, 705)), ((-264, 641), (-251, 630), (-250, 640))):
        best = min((r for r in roads if r['name'] == 'Jana Sienieńskiego'), key=lambda r: r['line'].distance(Point(a_)))
        ln = best['line']
        s0, s1 = sorted((ln.project(Point(a_)), ln.project(Point(b_))))
        mid = np.array(ln.interpolate((s0 + s1) / 2).coords[0])
        steps = int((s1 - s0) // 3)
        pts = []
        for i in range(steps + 1):
            s = s0 + (s1 - s0) * i / max(steps, 1)
            p0, p1 = np.array(ln.interpolate(max(s - 1, 0)).coords[0]), np.array(ln.interpolate(min(s + 1, ln.length)).coords[0])
            t = (p1 - p0) / (np.linalg.norm(p1 - p0) + 1e-9)
            nr = np.array([-t[1], t[0]])
            if np.dot(np.array(toward) - mid, nr) < 0:
                nr = -nr
            pts.append(np.array(ln.interpolate(s).coords[0]) + nr * (best['w'] / 2 - (0.25 if i % 2 == 0 else 1.25)))
        paint(LineString(pts), 0.12)

    # przejscia dla pieszych (zebra)
    crossings = [w['p'][0] for w in V.S if w.get('node') and w['tags'].get('highway') == 'crossing']
    crossings += [np.array(c[:2]) for c in facades_common.CROSSINGS]      # seen in Street View, missing in OSM
    carr = [r for r in roads if r['kind'] in ('asphalt', 'asphalt_worn', 'sett')]
    stripes = []
    for q in crossings:
        if np.abs(q).max() > 890:
            continue
        best = min(carr, key=lambda r: r['line'].distance(Point(q)))
        ln = best['line']
        if ln.distance(Point(q)) > 3:
            continue
        s = ln.project(Point(q))
        a, b = np.array(ln.interpolate(max(s - 1, 0)).coords[0]), np.array(ln.interpolate(min(s + 1, ln.length)).coords[0])
        t = (b - a) / (np.linalg.norm(b - a) + 1e-9)
        n = np.array([-t[1], t[0]])
        c = np.array(ln.interpolate(s).coords[0])
        for o in np.arange(-best['w'] / 2 + 0.55, best['w'] / 2 - 0.3, 1.0):
            m = c + n * o
            stripes.append(Polygon([m - t * 2 - n * 0.25, m + t * 2 - n * 0.25, m + t * 2 + n * 0.25, m - t * 2 + n * 0.25]))
    if stripes:
        P, I = grid_tris(unary_union(stripes).intersection(car), 1.25)
        B.add('roadpaint', P, I, lambda p: np.tile(white, (len(p), 1)), 0.008)

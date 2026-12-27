"""Watertightness check of exported buildings, as the game sees them (single-sided materials).
    .venv/bin/python tools/village_leaks.py [village|podole] [--list N]
For points inside every footprint (below the roof, above the ground) rays come in from 12 azimuths and 3 elevations.
A ray that reaches the inside point without meeting a front face first is a hole: missing gable or step wall,
gap between wall and roof, or a flipped face."""
import json, math, os, struct, sys
import numpy as np
from shapely.geometry import Polygon
from shapely import contains_xy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
P = lambda *a: os.path.join(ROOT, *a)
COL = {5120: ('i1', 1), 5121: ('u1', 1), 5122: ('i2', 2), 5123: ('u2', 2), 5125: ('u4', 4), 5126: ('f4', 4)}


def load(path):
    """triangles as (x, n, h)"""
    d = open(path, 'rb').read()
    jl = struct.unpack_from('<I', d, 12)[0]
    g = json.loads(d[20:20 + jl])
    bin0 = 20 + jl + 8

    def acc(i, comps):
        a = g['accessors'][i]
        v = g['bufferViews'][a['bufferView']]
        t, sz = COL[a['componentType']]
        stride = v.get('byteStride', sz * comps) // sz
        off = bin0 + v.get('byteOffset', 0) + a.get('byteOffset', 0)
        n = (a['count'] - 1) * stride + comps
        flat = np.frombuffer(d, '<' + t, n, off)
        return flat[np.arange(a['count'])[:, None] * stride + np.arange(comps)]
    out = []
    for node in g['nodes']:
        if 'mesh' not in node:
            continue
        sc = np.array(node.get('scale', [1, 1, 1]))
        tr = np.array(node.get('translation', [0, 0, 0]))
        assert 'rotation' not in node
        for pr in g['meshes'][node['mesh']]['primitives']:
            pos = acc(pr['attributes']['POSITION'], 3) * sc + tr
            idx = acc(pr['indices'], 1).ravel().reshape(-1, 3)
            out.append(pos[idx])
    T = np.concatenate(out)
    return np.stack([T[..., 0], -T[..., 2], T[..., 1]], -1).astype(np.float64)


def ground():
    H = np.fromfile(P('game/world/height.bin'), '<u2').reshape(1801, 1801) / 1000 - 10

    def g(x, n):
        c, r = min(max(x + 900, 0), 1799.999), min(max(900 - n, 0), 1799.999)
        i, j = int(c), int(r)
        fx, fy = c - i, r - j
        return (H[j, i] * (1 - fx) * (1 - fy) + H[j, i + 1] * fx * (1 - fy) + H[j + 1, i] * (1 - fx) * fy + H[j + 1, i + 1] * fx * fy)
    return g


class Scene:
    def __init__(self, T, cell=25.0):
        self.T = T
        self.v0, self.e1, self.e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
        self.lo, self.hi = T.min(1), T.max(1)
        self.cell = cell
        self.grid = {}
        a = np.floor(self.lo[:, :2] / cell).astype(int)
        b = np.floor(self.hi[:, :2] / cell).astype(int)
        for k in range(len(T)):
            for i in range(a[k, 0], b[k, 0] + 1):
                for j in range(a[k, 1], b[k, 1] + 1):
                    self.grid.setdefault((i, j), []).append(k)

    def near(self, x0, n0, x1, n1):
        c = self.cell
        ks = set()
        for i in range(int(x0 // c), int(x1 // c) + 1):
            for j in range(int(n0 // c), int(n1 // c) + 1):
                ks.update(self.grid.get((i, j), ()))
        ks = np.fromiter(ks, int, len(ks))
        m = (self.hi[ks, 0] >= x0) & (self.lo[ks, 0] <= x1) & (self.hi[ks, 1] >= n0) & (self.lo[ks, 1] <= n1)
        return ks[m]

    def hits(self, ks, O, D, L):
        """per ray: is there a front face between O and O + D*L"""
        v0, e1, e2 = self.v0[ks], self.e1[ks], self.e2[ks]
        out = np.zeros(len(O), bool)
        for s in range(0, len(O), 96):
            o, d, l = O[s:s + 96, None, :], D[s:s + 96, None, :], L[s:s + 96, None]
            p = np.cross(d, e2[None])
            det = (p * e1[None]).sum(-1)
            front = det > 1e-9                                  # ray runs against the face normal
            inv = np.where(front, 1.0 / np.where(front, det, 1), 0)
            t_ = o - v0[None]
            u = (t_ * p).sum(-1) * inv
            q = np.cross(t_, e1[None])
            v = (d * q).sum(-1) * inv
            t = (e2[None] * q).sum(-1) * inv
            out[s:s + 96] = (front & (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1.0001) & (t > 0) & (t < l)).any(1)
        return out


DIRS = []
for el in (2, 25, 58):
    for k in range(12):
        a, e = math.radians(k * 30 + 7), math.radians(el)
        DIRS.append((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
DIRS = np.array(DIRS)


def targets(S, poly, g):
    """points inside the building, under its own roof"""
    core = poly.buffer(-0.45)
    if core.is_empty:
        core = poly.buffer(-0.15)
    if core.is_empty:
        return []
    x0, n0, x1, n1 = core.bounds
    step = max(0.9, math.sqrt(core.area / 14))
    X, N = np.meshgrid(np.arange(x0 + 0.3, x1, step), np.arange(n0 + 0.3, n1, step))
    X, N = X.ravel(), N.ravel()
    m = contains_xy(core, X, N)
    pts = list(zip(X[m], N[m]))
    if not pts:
        c = core.representative_point()
        pts = [(c.x, c.y)]
    ks = S.near(x0 - 1, n0 - 1, x1 + 1, n1 + 1)
    out = []
    v0, e1, e2 = S.v0[ks], S.e1[ks], S.e2[ks]
    pv = np.cross((0, 0, -1.0), e2)
    det = (pv * e1).sum(-1)
    ok = det > 1e-9
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    for x, n in pts:
        gz = g(x, n)
        # the roof above the point: the lowest of five downward casts, so aerials, wires and chimneys do not count
        tops = []
        for dx, dn in ((0, 0), (0.32, 0), (-0.32, 0), (0, 0.32), (0, -0.32)):
            t_ = np.array([x + dx, n + dn, gz + 40.0]) - v0
            u = (t_ * pv).sum(-1) * inv
            q = np.cross(t_, e1)
            v = -q[:, 2] * inv
            t = (e2 * q).sum(-1) * inv
            h = ok & (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1.0001) & (t > 0)
            if h.any():
                tops.append(gz + 40 - t[h].min())
        if len(tops) < 5:
            continue
        top = min(tops)
        for z in (gz + 1.1, (gz + 1.1 + top - 0.45) / 2, top - 0.45):
            if gz + 0.9 <= z <= top - 0.4:
                out.append((x, n, z))
    return out


def check(S, poly, g):
    """(leaking rays, rays, points where they leak)"""
    pts = targets(S, poly, g)
    if not pts:
        return 0, 0, []
    T = np.array(pts)
    x0, n0, x1, n1 = poly.bounds
    own = S.near(x0 - 0.8, n0 - 0.8, x1 + 0.8, n1 + 0.8)
    R = 30.0
    tgt = np.repeat(T, len(DIRS), 0)
    d = np.tile(DIRS, (len(T), 1))
    O = tgt + d * R
    hit = S.hits(own, O, -d, np.full(len(O), R))          # its own walls stop most rays
    rest = np.flatnonzero(~hit)
    if len(rest):                                          # neighbours may occlude the others
        ks = np.setdiff1d(S.near(x0 - 9, n0 - 9, x1 + 9, n1 + 9), own, assume_unique=True)
        hit[rest] = S.hits(ks, O[rest], -d[rest], np.full(len(rest), R))
    bad = np.flatnonzero(~hit)
    return len(bad), len(O), [(tgt[i], d[i]) for i in bad]


def buildings(which):
    """(name, footprint) and the triangles of one of the two building sets"""
    if which == 'village':
        T = np.concatenate([load(P('game/assets', f)) for f in json.load(open(P('game/world/village.json')))])
        plan = json.load(open(P('data/build/village_plan.json')))['b']
        return T, [(b['id'], Polygon(b['ring'])) for b in plan]
    from village_data import wgs_to_local
    T = load(P('game/assets/podole10.glb'))
    cov = set(json.load(open(P('data/build/covered_podole.json'))))
    out = []
    for e in json.load(open(P('data/raw/osm.json')))['elements']:
        if e.get('id') in cov and e.get('geometry'):
            out.append((str(e['id']), Polygon([wgs_to_local(q['lat'], q['lon']) for q in e['geometry']]).buffer(0)))
    return T, out


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'village'
    T, bl = buildings(which)
    S, g = Scene(T), ground()
    res = []
    for name, poly in bl:
        bad, n, pts = check(S, poly, g)
        if n:
            res.append((bad / n, bad, n, name, poly, pts))
    res.sort(key=lambda r: -r[0])
    hit = [r for r in res if r[1] >= 3 and r[0] > 0.004]
    print(f'{which}: {len(res)} buildings tested, {sum(r[2] for r in res)} rays, {sum(r[1] for r in res)} leaks, '
          f'{len(hit)} buildings with holes (>0.4% of rays)')
    for r in res[:int(sys.argv[sys.argv.index("--list") + 1]) if '--list' in sys.argv else 8]:
        p = np.array([q[0] for q in r[5]]) if r[5] else np.zeros((1, 3))
        print(f'  {r[3][-18:]} {r[1]}/{r[2]} at {[round(float(v), 1) for v in p.mean(0)]} centre {[round(r[4].centroid.x, 1), round(r[4].centroid.y, 1)]}')
    json.dump([r[3] for r in hit], open(os.path.join(os.environ.get('SCRATCH', '/tmp'), f'leaks_{which}.json'), 'w'))

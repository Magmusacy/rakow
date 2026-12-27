"""Geometry kit of the facade engine (pure Python + shapely): mesh with 4 mm quantisation and optional smooth
normals, triangulation, extruded wall polygons, boxes, tubes, real text from OFL fonts, GLB writer.
Coordinates (x, n, h) like village.py; wall frames are village.Frame (u along the wall, d outward, z absolute)."""
import contextlib, json, math, os, struct, sys
import numpy as np
import shapely
from shapely.geometry import Polygon, MultiPolygon, box as sbox

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import village as V                                  # Frame, col, lin, vnoise, ground are shared with the generator

ROOT = V.ROOT
Frame, ground, vnoise, lin = V.Frame, V.ground, V.vnoise, V.lin
Q = 250.0                                            # position steps per metre (4 mm)
TILE = 200.0                                         # int16 * 4 mm reaches +-131 m around the node
MATLIB = json.load(open(os.path.join(ROOT, 'game/assets/tex/materials.json')))
PLAIN = {'paint', 'metal', 'glass', 'glass_lit', 'rubber', 'gold', 'emissive'}
NO_UV = PLAIN - {'glass', 'glass_lit'}


@contextlib.contextmanager
def fine(M):
    M.fine += 1
    try:
        yield
    finally:
        M.fine -= 1


def weight(M):
    """bytes this mesh adds to a GLB (vertex attributes + 16-bit indices)"""
    return sum(len(v[0]) * (16 if k.split('|')[0] in NO_UV else 24) + len(v[4]) * 2 for k, v in M.m.items())


# names surveyors may write -> library material
NAMES = {'stone_grey': 'stone_white', 'paving_red': 'paving', 'tile': 'roof_tile', 'metal_sheet': 'roof_metal',
         'sheet': 'roof_metal', 'brick': 'brick_red', 'eternit': 'roof_eternit', 'wood': 'wood_clean', 'stone': 'stone_white', 'aerated': 'block_aerated', 'peeled': 'plaster_peeled'}
UNKNOWN = set()


def resolve(mat):
    mat = NAMES.get(mat, mat)
    if mat in MATLIB or mat in PLAIN:
        return mat
    UNKNOWN.add(mat)
    return 'paint'


def col(mat, c, k=1.0):
    """spec colour (sRGB hex) -> linear vertex colour; textured materials get their mean compensated"""
    if isinstance(c, (list, tuple)) and not isinstance(c, str):
        return tuple(min(1.0, v * k) for v in c)
    mat = resolve(mat)
    info = MATLIB.get(mat)
    if info and not info.get('tint'):                # photo albedo already coloured: near white
        return (min(1.0, 0.92 * k),) * 3
    g = (1.3 if info else 1.0) * k
    return tuple(min(1.0, v * g) for v in calibrate(lin(c)))


# Fitted on patches of Street View photos against renders from the same cameras (white, yellow, pink, red, orange,
# grey): under the game's warm sun and grading a colour read from a photo comes out about 1.6x as saturated and warmer.
SATURATION, BALANCE = 0.70, (1.0, 1.0, 1.0)
BRICK = (0.72, 0.84, 0.88)                             # vertex colour over the (very red) brick albedo


def calibrate(c):
    y = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    return tuple((y + (v - y) * SATURATION) * b for v, b in zip(c, BALANCE))


def shade(c, k):
    return tuple(min(1.0, v * k) for v in c)


class Mesh:
    def __init__(self):
        self.m = {}
        self.tris = 0
        self.fine = 0                     # > 0: small stuff, goes into the distance-culled "detail" meshes

    def face(self, pts, mat, c, uv=None, nrm=None):
        """planar convex polygon, CCW seen from the visible side; c = colour or one per vertex"""
        mat = resolve(mat)
        mat = V.ALIAS.get(mat, mat)
        nx = ny = nz = 0.0
        for k in range(len(pts)):
            a, b = pts[k - 1], pts[k]
            nx += (a[1] - b[1]) * (a[2] + b[2])
            ny += (a[2] - b[2]) * (a[0] + b[0])
            nz += (a[0] - b[0]) * (a[1] + b[1])
        L = math.sqrt(nx * nx + ny * ny + nz * nz)
        if L < 3e-6:
            return
        nx, ny, nz = nx / L, ny / L, nz / L
        cols = c if isinstance(c[0], (tuple, list)) else [c] * len(pts)
        if uv is None:
            if abs(nz) > 0.999:
                uv = [(p[0], p[1]) for p in pts]
            else:                                    # u horizontal, v up the face (up the slope on roofs)
                h = math.hypot(nx, ny)
                ux, uy = -ny / h, nx / h
                wx, wy, wz = -nz * uy, nz * ux, nx * uy - ny * ux
                uv = [(p[0] * ux + p[1] * uy, p[0] * wx + p[1] * wy + p[2] * wz) for p in pts]
        if mat in NO_UV:
            uv = [(0, 0)] * len(pts)
        d = self.m.setdefault(mat + '|d' if self.fine else mat, [[], [], [], [], [], {}])
        flat = (int(round(nx * 127)), int(round(nz * 127)), int(round(-ny * 127)))
        ids = []
        for i, p in enumerate(pts):
            nb = flat
            if nrm is not None:
                a, b, cz = nrm[i]
                nb = (int(round(a * 127)), int(round(cz * 127)), int(round(-b * 127)))
            cc = cols[i]
            key = (int(round(p[0] * Q)), int(round(p[2] * Q)), int(round(-p[1] * Q)), nb,
                   min(255, int(cc[0] * 255 + .5)), min(255, int(cc[1] * 255 + .5)), min(255, int(cc[2] * 255 + .5)),
                   round(uv[i][0], 2), round(uv[i][1], 2))
            j = d[5].get(key)
            if j is None:
                j = d[5][key] = len(d[0])
                d[0].append(key[:3])
                d[1].append(nb)
                d[2].append(key[7:9])
                d[3].append(key[4:7])
            ids.append(j)
        for k in range(1, len(ids) - 1):
            if ids[0] != ids[k] != ids[k + 1] != ids[0]:
                d[4] += (ids[0], ids[k], ids[k + 1])
                self.tris += 1

    def dface(self, pts, mat, c):
        """visible from both sides"""
        self.face(pts, mat, c)
        self.face(pts[::-1], mat, c)

    def box(self, o, ax, ay, az, mat, c, skip=()):
        V.Mesh.box(self, o, ax, ay, az, mat, c, skip)

    def abox(self, x, n, z0, z1, w, d, mat, c, ang=0.0, skip=()):
        ca, sa = math.cos(ang), math.sin(ang)
        self.box((x - ca * w / 2 + sa * d / 2, n - sa * w / 2 - ca * d / 2, z0), (ca * w, sa * w, 0), (-sa * d, ca * d, 0), (0, 0, z1 - z0), mat, c, skip)

    def tube(self, path, r, mat, c, seg=4, caps=False):
        """swept n-gon with smooth normals (bars, pipes, scrolls)"""
        if r < 0.03:
            seg = 3
        P = _thin([np.array(p, float) for p in path], min(0.004, r * 0.6))      # straight runs need no inner rings
        rings = []
        s = None
        for i, p in enumerate(P):
            d = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
            d /= np.linalg.norm(d) or 1.0
            if s is None:
                up = np.array((0, 0, 1.0)) if abs(d[2]) < .9 else np.array((1.0, 0, 0))
                s = np.cross(up, d)
            s = s - d * (s @ d)                      # parallel transport: no twisting along scrolls
            s /= np.linalg.norm(s) or 1.0
            t = np.cross(d, s)
            ns = [s * math.cos(2 * math.pi * k / seg) + t * math.sin(2 * math.pi * k / seg) for k in range(seg)]
            rings.append([(tuple(p + v * r), tuple(v)) for v in ns])
        for A, B in zip(rings, rings[1:]):
            for k in range(seg):
                j = (k + 1) % seg
                q = (A[k], A[j], B[j], B[k])
                self.face([v[0] for v in q], mat, c, nrm=[v[1] for v in q])
        if caps:
            self.face([v[0] for v in rings[-1]], mat, c)
            self.face([v[0] for v in rings[0]][::-1], mat, c)

    def merge(self, other):
        for mat, (pos, nrm, uv, cl, idx, _) in other.m.items():
            d = self.m.setdefault(mat, [[], [], [], [], [], {}])
            base = len(d[0])
            d[0] += pos
            d[1] += nrm
            d[2] += uv
            d[3] += cl
            d[4] += [i + base for i in idx]
        self.tris += other.tris


def _thin(P, tol):
    """Douglas-Peucker on a 3D polyline"""
    if len(P) < 3:
        return P
    a, ab = P[0], P[-1] - P[0]
    L2 = float(ab @ ab)
    worst, at = 0.0, 0
    for i in range(1, len(P) - 1):
        v = P[i] - a
        k = max(0.0, min(1.0, float(v @ ab) / L2)) if L2 else 0.0
        d = float(np.linalg.norm(v - ab * k))
        if d > worst:
            worst, at = d, i
    if worst <= tol:
        return [P[0], P[-1]]
    return _thin(P[:at + 1], tol)[:-1] + _thin(P[at:], tol)


# ------------------------------------------------------------------ 2D
def polys(g):
    """valid polygons out of any shapely geometry"""
    if g.is_empty:
        return []
    if not g.is_valid:
        g = shapely.make_valid(g)
    if g.geom_type == 'Polygon':
        return [g]
    out = []
    for q in getattr(g, 'geoms', []):
        out += polys(q)
    return out


def tris(g):
    """CCW triangles of a shapely geometry"""
    for p in polys(g):
        if p.area < 2e-5:
            continue
        if not p.interiors and len(p.exterior.coords) == 4:
            tl = [p]
        else:
            tl = shapely.constrained_delaunay_triangles(p).geoms
        for t in tl:
            q = list(t.exterior.coords)[:3]
            if (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]) < 0:
                q = q[::-1]
            yield q


def rect(u0, z0, u1, z1):
    return sbox(min(u0, u1), min(z0, z1), max(u0, u1), max(z0, z1))


def sheet(M, F, g, d, mat, c, tint=None):
    """flat polygon (u, z) at depth d, facing outward; UVs = metres along the wall"""
    for q in tris(g):
        cols = c if tint is None else [tint(u, z, c) for u, z in q]
        M.face([F(u, z, d) for u, z in q], mat, cols, q)


def rim(M, F, g, d0, d1, mat, c, inner=False):
    """side faces of an extrusion of polygon g between depths d0 and d1"""
    for p in polys(g):
        p = shapely.geometry.polygon.orient(p, 1.0)
        for ring in [p.exterior] + list(p.interiors):
            pts = list(ring.coords)
            for a, b in zip(pts, pts[1:]):
                if math.dist(a, b) < .004:
                    continue
                q = [F(a[0], a[1], d0), F(b[0], b[1], d0), F(b[0], b[1], d1), F(a[0], a[1], d1)]
                M.face(q[::-1] if inner else q, mat, c)


def slab(M, F, g, d0, d1, mat, c, back=False):
    """polygon g(u, z) extruded from d0 to d1 (front face at d1)"""
    sheet(M, F, g, d1, mat, c)
    rim(M, F, g, d0, d1, mat, c)
    if back:
        for q in tris(g):
            M.face([F(u, z, d0) for u, z in q][::-1], mat, c)


def fbox(M, F, u0, u1, z0, z1, d0, d1, mat, c, skip=('+y',)):
    """box in wall coordinates; skip '+y' = the face against the wall (at d0)"""
    o = F(u0, z0, d1)
    a, b, e = F(u1, z0, d1), F(u0, z0, d0), F(u0, z1, d1)
    M.box(o, tuple(a[i] - o[i] for i in range(3)), tuple(b[i] - o[i] for i in range(3)), tuple(e[i] - o[i] for i in range(3)), mat, c, skip)


def ngon(u, z, r, n=12, a0=0.0, rz=None):
    return Polygon([(u + r * math.cos(a0 + 2 * math.pi * i / n), z + (rz or r) * math.sin(a0 + 2 * math.pi * i / n)) for i in range(n)])


def spiral(u, z, r, turns=1.4, a0=0.0, s=1, n=16):
    """(u, z) points of a scroll curling inwards"""
    n = max(9, int(n * 0.7))
    return [(u + r * (1 - .7 * i / n) * math.cos(a0 + s * turns * 2 * math.pi * i / n),
             z + r * (1 - .7 * i / n) * math.sin(a0 + s * turns * 2 * math.pi * i / n)) for i in range(n + 1)]


def curve(M, F, pts, d, r, mat, c, seg=3):
    M.tube([F(u, z, d) for u, z in pts], r, mat, c, seg)


def glazing(M, F, g, d, rng, inside=None):
    """window glass as a gradient of vertex colours: reflected sky above, dim room below. The reflective 'metal'
    material picks up the environment; the game's 'glass' material reads black on a wall seen face on"""
    if g.is_empty:
        return
    inside = inside if isinstance(inside, str) else None
    z0, z1 = g.bounds[1], g.bounds[3]
    k = rng.uniform(0.85, 1.15)
    sky, room = calibrate(lin('#8497ab')), calibrate(lin(inside or rng.choice(['#4c4640', '#545052', '#46484c', '#5a5046'])))

    def tint(u, z, c):
        t = min(1.0, max(0.0, (z - z0) / max(z1 - z0, 0.1))) ** 1.6
        return tuple(min(1.0, (a * (1 - t) + b * t) * k) for a, b in zip(room, sky))
    sheet(M, F, g, d, 'metal', room, tint)


# ------------------------------------------------------------------ text
FONTS = {'sans': 'PT_Sans-Web-Bold.ttf', 'serif': 'PT_Serif-Web-Bold.ttf', 'script': 'Pacifico-Regular.ttf'}
_font, _glyph = {}, {}


def _load(name):
    if name not in _font:
        from fontTools.ttLib import TTFont
        f = TTFont(os.path.join(ROOT, 'tools/fonts', FONTS.get(name, FONTS['sans'])))
        _font[name] = (f, f.getGlyphSet(), f.getBestCmap(), f['head'].unitsPerEm, f['OS/2'].sCapHeight or f['head'].unitsPerEm * .7)
    return _font[name]


def glyph(name, ch):
    """-> (geometry in em units with baseline at 0, advance)"""
    if (name, ch) in _glyph:
        return _glyph[(name, ch)]
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    f, gs, cmap, upm, cap = _load(name)
    g = cmap.get(ord(ch)) or cmap.get(ord('?'))
    pen = DecomposingRecordingPen(gs)
    gs[g].draw(pen)
    rings, cur = [], []

    def bez(ctrl, n=2):
        p0 = cur[-1]
        pts = [p0] + list(ctrl)
        for i in range(1, n + 1):
            t = i / n
            q = pts
            while len(q) > 1:
                q = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(q, q[1:])]
            cur.append(q[0])
    for op, args in pen.value:
        if op == 'moveTo':
            cur = [args[0]]
        elif op == 'lineTo':
            cur.append(args[0])
        elif op == 'curveTo':
            bez(args)
        elif op == 'qCurveTo':
            pts = [p for p in args if p is not None]
            for i in range(len(pts) - 2):
                mid = ((pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2)
                bez([pts[i], mid], 3)
            bez(pts[-2:], 3)
        elif op in ('closePath', 'endPath'):
            if len(cur) > 2:
                rings.append(cur)
            cur = []
    geo = Polygon()
    for r in sorted(rings, key=lambda r: -abs(Polygon(r).area)):
        p = shapely.make_valid(Polygon(r))
        geo = geo.symmetric_difference(p)          # nested contours are holes
    geo = shapely.affinity.scale(geo, 1 / upm, 1 / upm, origin=(0, 0))
    out = (geo, gs[g].width / upm)
    _glyph[(name, ch)] = out
    return out


def text_shapes(s, u0, u1, z0, z1, font='sans'):
    """glyph polygons fitted (uniform scale, centred) into the box; '\\n' separates lines"""
    import shapely.affinity as A
    f, gs, cmap, upm, cap = _load(font)
    lines = str(s).split('\n')
    lines_geo, widths = [], []
    for ln in lines:
        x, gl = 0.0, []
        for ch in ln:
            g, adv = glyph(font, ch)
            if not g.is_empty:
                gl.append(A.translate(g, x, 0))
            x += adv
        lines_geo.append(gl)
        widths.append(x)
    capf = cap / upm
    lh = capf * 1.55
    total = capf * 1.25 + lh * (len(lines) - 1)       # room for Polish accents and descenders
    k = min((u1 - u0) / max(max(widths), .01), (z1 - z0) / total)
    out = []
    top = (z0 + z1) / 2 + total * k / 2
    for i, gl in enumerate(lines_geo):
        base = top - (capf * 1.12 + lh * i) * k
        x0 = (u0 + u1) / 2 - widths[i] * k / 2
        out += [A.affine_transform(g, [k, 0, 0, k, x0, base]) for g in gl]
    return out


def text(M, F, s, u0, u1, z0, z1, d, depth, mat, c, font='sans'):
    for g in text_shapes(s, u0, u1, z0, z1, font):
        g = g.simplify(.006 if z1 - z0 > 0.2 else .0015)        # small print loses its stems at 6 mm
        if depth > 0.02:
            slab(M, F, g, d, d + depth, mat, c)
        else:
            sheet(M, F, g, d + max(depth, 0), mat, c)


# ------------------------------------------------------------------ GLB
def write_glb(path, tiles):
    """tiles = {(i, j): Mesh}; one primitive per material per tile, KHR_mesh_quantization"""
    bins = bytearray()
    views, accs, meshes, nodes, mats = [], [], [], [], []
    midx = {}

    def add(arr, ctype, typ, stride=None, target=34962, norm=False, minmax=False):
        while len(bins) % 4:
            bins.append(0)
        data = arr.tobytes()
        v = {'buffer': 0, 'byteOffset': len(bins), 'byteLength': len(data), 'target': target}
        if stride:
            v['byteStride'] = stride
        bins.extend(data)
        views.append(v)
        a = {'bufferView': len(views) - 1, 'componentType': ctype, 'count': len(arr), 'type': typ}
        if norm:
            a['normalized'] = True
        if minmax:
            a['min'] = [int(q) for q in arr[:, :3].min(0)]
            a['max'] = [int(q) for q in arr[:, :3].max(0)]
        accs.append(a)
        return len(accs) - 1
    for (i, j), M in sorted(tiles.items()):
        for key in sorted(M.m):
            pos, nrm, uv, cl, idx, _ = M.m[key]
            mat, fine = key.split('|')[0], key.endswith('|d')
            if not idx:
                continue
            pos = np.array(pos, np.int64)
            mid = (pos.max(0) + pos.min(0)) // 2                  # each node is centred on its own geometry
            pos -= mid
            if np.abs(pos).max() > 32760:
                raise ValueError(f'geometry {np.abs(pos).max() / Q:.0f} m from its tile centre ({i},{j}) in {path}')
            p4 = np.zeros((len(pos), 4), np.int16)
            p4[:, :3] = pos
            n4 = np.zeros((len(pos), 4), np.int8)
            n4[:, :3] = nrm
            c4 = np.full((len(pos), 4), 255, np.uint8)
            c4[:, :3] = cl
            attrs = {'POSITION': add(p4, 5122, 'VEC3', 8, minmax=True), 'NORMAL': add(n4, 5120, 'VEC3', 4, norm=True),
                     'COLOR_0': add(c4, 5121, 'VEC4', norm=True)}
            if mat not in NO_UV:                                  # plain materials never sample a texture
                uva = np.array(uv, np.float32)
                uva -= np.floor(uva.min(0) / 60) * 60
                attrs['TEXCOORD_0'] = add(uva.astype(np.float32), 5126, 'VEC2')
            ia = np.array(idx, np.uint32)
            short = len(pos) < 65535
            ind = add(ia.astype(np.uint16) if short else ia, 5123 if short else 5125, 'SCALAR', target=34963)
            if mat not in midx:
                midx[mat] = len(mats)
                mats.append({'name': mat, 'pbrMetallicRoughness': {'baseColorFactor': [1, 1, 1, 1], 'metallicFactor': 0, 'roughnessFactor': 0.8}})
            name = f'facades_{"d_" if fine else ""}{i}_{j}_{mat}'
            meshes.append({'name': name, 'primitives': [{'attributes': attrs, 'indices': ind, 'material': midx[mat]}]})
            nodes.append({'name': name, 'mesh': len(meshes) - 1, 'translation': [int(v) / Q for v in mid], 'scale': [1 / Q] * 3})
    while len(bins) % 4:
        bins.append(0)
    js = {'asset': {'version': '2.0', 'generator': 'rakow facades.py'}, 'extensionsUsed': ['KHR_mesh_quantization'],
          'extensionsRequired': ['KHR_mesh_quantization'], 'scene': 0, 'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes,
          'meshes': meshes, 'materials': mats, 'accessors': accs, 'bufferViews': views, 'buffers': [{'byteLength': len(bins)}]}
    j = json.dumps(js, separators=(',', ':')).encode()
    j += b' ' * (-len(j) % 4)
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(bins)))
        f.write(struct.pack('<II', len(j), 0x4E4F534A) + j)
        f.write(struct.pack('<II', len(bins), 0x004E4942) + bytes(bins))
    os.replace(tmp, path)
    return os.path.getsize(path)

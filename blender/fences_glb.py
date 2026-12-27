"""Lekki budowniczy siatek i zapis GLB (numpy, bez Blendera) dla fences.py i props.py.
Uklad wejsciowy jak w Blenderze/lib.py: (x, n, h); zapis: (x, h, -n). Pozycje int16 + skala wezla
(KHR_mesh_quantization), normalne int8, kolor uint8 (liniowy), UV float w metrach tylko dla materialow teksturowanych."""
import json, math, struct
import numpy as np

TEXTURED = {'concrete', 'concrete_panel', 'wood_planks', 'wood_painted', 'plaster', 'roof_tile', 'brick_red', 'rust', 'paving', 'g_dirt', 'glass'}
TILE = 600.0

def lin(c):
    if isinstance(c, str):
        c = tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return tuple(((v / 12.92) if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for v in c)

_LC = {}
def col8(c):
    if c not in _LC:
        _LC[c] = tuple(int(round(v * 255)) for v in (lin(c) if c else (.8, .8, .8))) + (255,)
    return _LC[c]

class Builder:
    def __init__(self):
        self.g = {}          # (tile, mat) -> [pos, nrm, col, uv, idx]
        self.tile = (0, 0)
        self.tris = 0

    def at(self, x, n):
        self.tile = (int((x + 900) // TILE), int((n + 900) // TILE))

    def _buf(self, mat):
        k = (self.tile, mat)
        if k not in self.g:
            self.g[k] = [[], [], [], [], []]
        return self.g[k]

    def face(self, pts, mat, col, nrms=None, uv=None):
        """wielokat CCW widziany od strony widocznej; pts w (x, n, h)."""
        P, N, C, U, I = self._buf(mat)
        a, b, c = pts[0], pts[1], pts[2]
        if nrms is None:
            u = (b[0] - a[0], b[1] - a[1], b[2] - a[2]); v = (pts[-1][0] - a[0], pts[-1][1] - a[1], pts[-1][2] - a[2])
            nx, ny, nz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
            l = math.sqrt(nx * nx + ny * ny + nz * nz)
            if l < 1e-12: return
            nrms = [(nx / l, ny / l, nz / l)] * len(pts)
        i0 = len(P)
        cc = col8(col)
        tex = mat in TEXTURED
        for k, p in enumerate(pts):
            P.append(p); N.append(nrms[k]); C.append(cc)
            if tex:
                if uv is not None: U.append(uv[k])
                else:
                    nx, ny, nz = nrms[k]
                    if abs(nz) > .7: U.append((p[0], p[1]))
                    else: U.append((p[0] * -ny + p[1] * nx, p[2]))
        for k in range(1, len(pts) - 1):
            I.extend((i0, i0 + k, i0 + k + 1))
        self.tris += len(pts) - 2

    def hexa(self, c, mat, col, skip=('bottom',)):
        """8 naroznikow: dol 0-3 (CCW z gory), gora 4-7."""
        F = dict(bottom=(0, 3, 2, 1), top=(4, 5, 6, 7), f=(0, 1, 5, 4), r=(1, 2, 6, 5), b=(2, 3, 7, 6), l=(3, 0, 4, 7))
        for name, f in F.items():
            if name not in skip:
                self.face([c[i] for i in f], mat, col)

    def box(self, x, n, h0, h1, w, d, mat, col, ang=0.0, skip=('bottom',)):
        ca, sa = math.cos(ang), math.sin(ang)
        q = [(x + ca * u - sa * v, n + sa * u + ca * v) for u, v in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
        self.hexa([(a, b, h0) for a, b in q] + [(a, b, h1) for a, b in q], mat, col, skip)

    def beam(self, p0, p1, w, t, mat, col, caps=False):
        """prostokatny pret miedzy punktami 3D (w poziomo, t pionowo)."""
        d = np.subtract(p1, p0).astype(float); l = np.linalg.norm(d)
        if l < 1e-6: return
        d /= l
        up = np.array((0, 0, 1.0)) if abs(d[2]) < .99 else np.array((1.0, 0, 0))
        s = np.cross(d, up); s /= np.linalg.norm(s); u = np.cross(s, d)
        s *= w / 2; u *= t / 2
        def ring(p): return [tuple(np.add(p, v)) for v in (-s - u, s - u, s + u, -s + u)]
        a, b = ring(p0), ring(p1)
        for i in range(4):
            j = (i + 1) % 4
            self.face([a[i], a[j], b[j], b[i]], mat, col)
        if caps:
            self.face([a[3], a[2], a[1], a[0]], mat, col); self.face(b, mat, col)

    def tube(self, path, radii, mat, col, seg=6, cap=False):
        path = [np.array(p, float) for p in path]
        if not hasattr(radii, '__len__'): radii = [radii] * len(path)
        rings = []
        for i, p in enumerate(path):
            d = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
            d /= (np.linalg.norm(d) or 1)
            up = np.array((0, 0, 1.0)) if abs(d[2]) < .9 else np.array((1.0, 0, 0))
            s = np.cross(up, d); s /= np.linalg.norm(s); u = np.cross(d, s)
            dirs = [s * math.cos(2 * math.pi * k / seg) + u * math.sin(2 * math.pi * k / seg) for k in range(seg)]
            rings.append([(tuple(p + v * radii[i]), tuple(v)) for v in dirs])
        for a, b in zip(rings, rings[1:]):
            for k in range(seg):
                j = (k + 1) % seg
                q = [a[k], a[j], b[j], b[k]]
                self.face([v[0] for v in q], mat, col, [v[1] for v in q])
        if cap:
            self.face([v[0] for v in rings[-1]], mat, col)

    def cyl(self, x, n, h0, h1, r, mat, col, seg=8, r2=None, cap=True):
        self.tube([(x, n, h0), (x, n, h1)], [r, r if r2 is None else r2], mat, col, seg, cap)

    def write(self, path, prefix):
        gltf = dict(asset={'version': '2.0', 'generator': 'rakow fences_glb'}, extensionsUsed=['KHR_mesh_quantization'],
                    extensionsRequired=['KHR_mesh_quantization'], scene=0, scenes=[{'nodes': []}], nodes=[], meshes=[],
                    materials=[], accessors=[], bufferViews=[])
        blob = bytearray()
        mats = {}

        def view(arr, stride=None, target=34962):
            while len(blob) % 4: blob.append(0)
            v = dict(buffer=0, byteOffset=len(blob), byteLength=arr.nbytes, target=target)
            if stride: v['byteStride'] = stride
            blob.extend(arr.tobytes()); gltf['bufferViews'].append(v)
            return len(gltf['bufferViews']) - 1

        def acc(view_i, ctype, count, typ, **kw):
            gltf['accessors'].append(dict(bufferView=view_i, componentType=ctype, count=count, type=typ, **kw))
            return len(gltf['accessors']) - 1

        for (tile, mat), (P, N, C, U, I) in sorted(self.g.items()):
            if not I: continue
            if mat not in mats:
                mats[mat] = len(gltf['materials']); gltf['materials'].append({'name': mat})
            P = np.array(P, float)[:, [0, 2, 1]]; P[:, 2] *= -1
            N = np.array(N, float)[:, [0, 2, 1]]; N[:, 2] *= -1
            lo, hi = P.min(0), P.max(0); mid = (lo + hi) / 2; sc = float(max((hi - lo).max() / 2, 1.0)) / 32767
            q = np.zeros((len(P), 4), np.int16); q[:, :3] = np.round((P - mid) / sc)
            nq = np.zeros((len(P), 4), np.int8); nq[:, :3] = np.round(N * 127)
            attrs = {}
            attrs['POSITION'] = acc(view(q, 8), 5122, len(P), 'VEC3', min=q[:, :3].min(0).tolist(), max=q[:, :3].max(0).tolist())
            attrs['NORMAL'] = acc(view(nq, 4), 5120, len(P), 'VEC3', normalized=True)
            attrs['COLOR_0'] = acc(view(np.array(C, np.uint8), 4), 5121, len(P), 'VEC4', normalized=True)
            if U:
                attrs['TEXCOORD_0'] = acc(view(np.array(U, np.float32), 8), 5126, len(P), 'VEC2')
            I = np.array(I, np.uint32)
            if len(P) < 65535:
                ia = acc(view(I.astype(np.uint16), None, 34963), 5123, len(I), 'SCALAR')
            else:
                ia = acc(view(I, None, 34963), 5125, len(I), 'SCALAR')
            name = f'{prefix}_{tile[0]}_{tile[1]}_{mat}'
            gltf['meshes'].append({'name': name, 'primitives': [{'attributes': attrs, 'indices': ia, 'material': mats[mat]}]})
            gltf['scenes'][0]['nodes'].append(len(gltf['nodes']))
            gltf['nodes'].append({'name': name, 'mesh': len(gltf['meshes']) - 1, 'translation': mid.tolist(), 'scale': [sc] * 3})
        while len(blob) % 4: blob.append(0)
        gltf['buffers'] = [{'byteLength': len(blob)}]
        js = json.dumps(gltf, separators=(',', ':')).encode()
        js += b' ' * (-len(js) % 4)
        with open(path, 'wb') as f:
            f.write(struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(blob)))
            f.write(struct.pack('<I4s', len(js), b'JSON') + js)
            f.write(struct.pack('<I4s', len(blob), b'BIN\0') + bytes(blob))
        return len(gltf['meshes']), 12 + 16 + len(js) + len(blob)

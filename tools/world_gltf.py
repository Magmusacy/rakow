"""Minimalny zapis GLB: lista (nazwa_wezla, material, pos, normal, uv, rgba, indeksy)."""
import json, struct
import numpy as np


def write_glb(path, meshes, extras=None):
    buf = bytearray()
    views, accs, gmeshes, nodes, mats = [], [], [], [], []
    midx = {}

    def add(a, ctype, atype, target, normalized=False, minmax=False):
        while len(buf) % 4:
            buf.append(0)
        off = len(buf)
        buf.extend(a.tobytes())
        v = dict(buffer=0, byteOffset=off, byteLength=a.nbytes, target=target)
        if a.ndim == 2 and target == 34962:
            v['byteStride'] = a.shape[1] * a.itemsize
        views.append(v)
        acc = dict(bufferView=len(views) - 1, componentType=ctype, count=len(a), type=atype)
        if normalized:
            acc['normalized'] = True
        if minmax:
            acc['min'] = a.min(0).tolist()
            acc['max'] = a.max(0).tolist()
        accs.append(acc)
        return len(accs) - 1

    for name, mat, pos, nrm, uv, col, idx in meshes:
        if mat not in midx:
            midx[mat] = len(mats)
            mats.append(dict(name=mat, pbrMetallicRoughness=dict(metallicFactor=0, roughnessFactor=0.9)))
        attr = dict(POSITION=add(pos.astype('<f4'), 5126, 'VEC3', 34962, minmax=True),
                    NORMAL=add(np.pad(np.round(np.clip(nrm, -1, 1) * 127).astype(np.int8), ((0, 0), (0, 1))), 5120, 'VEC3', 34962,
                               normalized=True))   # KHR_mesh_quantization: 4 B zamiast 12
        if uv is not None:
            attr['TEXCOORD_0'] = add(uv.astype('<f4'), 5126, 'VEC2', 34962)
        if col is not None:
            attr['COLOR_0'] = add(np.clip(col * 255 + 0.5, 0, 255).astype(np.uint8), 5121, 'VEC4', 34962, normalized=True)
        if len(pos) < 65535:
            ia = add(idx.astype('<u2').ravel(), 5123, 'SCALAR', 34963)
        else:
            ia = add(idx.astype('<u4').ravel(), 5125, 'SCALAR', 34963)
        gmeshes.append(dict(name=name, primitives=[dict(attributes=attr, indices=ia, material=midx[mat])]))
        nodes.append(dict(name=name, mesh=len(gmeshes) - 1))
    while len(buf) % 4:
        buf.append(0)
    g = dict(asset=dict(version='2.0', generator='world_gltf'), scene=0,
             extensionsUsed=['KHR_mesh_quantization'], extensionsRequired=['KHR_mesh_quantization'],
             scenes=[dict(nodes=list(range(len(nodes))))], nodes=nodes, meshes=gmeshes, materials=mats,
             accessors=accs, bufferViews=views, buffers=[dict(byteLength=len(buf))])
    js = json.dumps(g, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(buf)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A) + js)
        f.write(struct.pack('<II', len(buf), 0x004E4942) + bytes(buf))


def read_glb(path):
    """-> lista (nazwa, material, pos, rgba, indeksy) - do weryfikacji i podgladow."""
    b = open(path, 'rb').read()
    jl = struct.unpack('<I', b[12:16])[0]
    g = json.loads(b[20:20 + jl])
    data = b[20 + jl + 8:]
    def acc(i):
        a = g['accessors'][i]; v = g['bufferViews'][a['bufferView']]
        dt = {5126: '<f4', 5121: 'u1', 5123: '<u2', 5125: '<u4'}[a['componentType']]
        n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
        arr = np.frombuffer(data, dt, a['count'] * n, v.get('byteOffset', 0))
        return arr.reshape(-1, n) if n > 1 else arr
    out = []
    for m in g['meshes']:
        p = m['primitives'][0]; at = p['attributes']
        col = acc(at['COLOR_0']) / 255 if 'COLOR_0' in at else None
        uv = acc(at['TEXCOORD_0']) if 'TEXCOORD_0' in at else None
        out.append((m['name'], g['materials'][p['material']]['name'], acc(at['POSITION']), col,
                    acc(p['indices']).reshape(-1, 3), uv))
    return out

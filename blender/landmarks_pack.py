"""Shrinks a GLB in place: weld identical vertices, colours -> u8, normals -> int8 (KHR_mesh_quantization)."""
import json, struct
import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def pack(path):
    raw = open(path, 'rb').read()
    jl = struct.unpack('<I', raw[12:16])[0]
    g = json.loads(raw[20:20 + jl])
    bin0 = raw[20 + jl + 8:]

    def read(i):
        a = g['accessors'][i]
        bv = g['bufferViews'][a['bufferView']]
        dt, n = CT[a['componentType']], NC[a['type']]
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        item = dt().itemsize * n
        st = bv.get('byteStride', item)
        b = np.frombuffer(bin0, np.uint8, st * (a['count'] - 1) + item, off)
        if st != item:
            b = np.stack([b[k * st:k * st + item] for k in range(a['count'])]).ravel()
        return np.frombuffer(b.tobytes(), dt).reshape(a['count'], n), a

    accs, views, chunks, size = [], [], [], 0

    def add(arr, comp, typ, target, normalized=False, minmax=False, stride=None):
        nonlocal size
        data = arr.tobytes()
        pad = (-len(data)) % 4
        v = {'buffer': 0, 'byteOffset': size, 'byteLength': len(data), 'target': target}
        if stride:
            v['byteStride'] = stride
        views.append(v)
        chunks.append(data + b'\0' * pad)
        size += len(data) + pad
        a = {'bufferView': len(views) - 1, 'componentType': comp, 'count': len(arr), 'type': typ}
        if normalized:
            a['normalized'] = True
        if minmax:
            a['min'], a['max'] = arr.min(0).tolist(), arr.max(0).tolist()
        accs.append(a)
        return len(accs) - 1

    for mesh in g['meshes']:
        for pr in mesh['primitives']:
            at = pr['attributes']
            pos = read(at['POSITION'])[0].astype(np.float32)
            nrm = read(at['NORMAL'])[0]
            uv = read(at['TEXCOORD_0'])[0].astype(np.float32)
            colr, ca = read(at['COLOR_0'])
            if colr.dtype == np.float32:
                c16 = (np.clip(colr, 0, 1) * 65535 + .5).astype(np.uint16)
            elif colr.dtype == np.uint8:
                c16 = colr.astype(np.uint16) * 257
            else:
                c16 = colr.astype(np.uint16)
            if c16.shape[1] == 3:
                c16 = np.hstack([c16, np.full((len(c16), 1), 65535, np.uint16)])
            n8 = np.zeros((len(pos), 4), np.int8)
            n8[:, :3] = np.clip(np.round(nrm * 127), -127, 127)
            idx = read(pr['indices'])[0].ravel().astype(np.int64) if 'indices' in pr else np.arange(len(pos))
            key = np.zeros(len(pos), dtype=[('p', 'f4', 3), ('n', 'i1', 4), ('u', 'i4', 2), ('c', 'u2', 4)])
            key['p'], key['n'], key['u'], key['c'] = pos, n8, np.round(uv * 500).astype(np.int32), c16 >> 4
            _, first, inv = np.unique(key.view('V%d' % key.dtype.itemsize), return_index=True, return_inverse=True)
            idx = inv.ravel()[idx]
            new = {'POSITION': add(pos[first], 5126, 'VEC3', 34962, minmax=True),
                   'NORMAL': add(n8[first], 5120, 'VEC3', 34962, normalized=True, stride=4),
                   'TEXCOORD_0': add(uv[first], 5126, 'VEC2', 34962),
                   'COLOR_0': add(((c16[first].astype(np.uint32) + 128) // 257).astype(np.uint8), 5121, 'VEC4', 34962,
                                  normalized=True)}
            if len(first) < 65535:
                pr['indices'] = add(idx.astype(np.uint16), 5123, 'SCALAR', 34963)
            else:
                pr['indices'] = add(idx.astype(np.uint32), 5125, 'SCALAR', 34963)
            pr['attributes'] = new
    g['accessors'], g['bufferViews'] = accs, views
    g['buffers'] = [{'byteLength': size}]
    for k in ('extensionsUsed', 'extensionsRequired'):
        g[k] = sorted(set(g.get(k, [])) | {'KHR_mesh_quantization'})
    js = json.dumps(g, separators=(',', ':')).encode()
    js += b' ' * ((-len(js)) % 4)
    body = b''.join(chunks)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(body)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A) + js)
        f.write(struct.pack('<II', len(body), 0x004E4942) + body)

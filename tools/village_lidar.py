"""LAZ -> data/build/village_lidar.npz: 0.5 m max height of BUILDING-class points (class 6) and of ground-free
all-class surface, only what village_data.py needs. Streams chunk by chunk (low memory, one process).
    .venv/bin/python tools/village_lidar.py
"""
import glob, os
import numpy as np, laspy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = 3600
bld = np.full(N * N, -1e9, np.float32)
top = np.full(N * N, -1e9, np.float32)
ok = []
for path in sorted(glob.glob(os.path.join(ROOT, 'data/raw/laz/*.laz'))):
    try:
        with laspy.open(path) as f:
            h = f.header
            if h.maxs[0] < 644200 - 900 or h.mins[0] > 644200 + 900 or h.maxs[1] < 313800 - 900 or h.mins[1] > 313800 + 900:
                continue
            for p in f.chunk_iterator(1_000_000):
                x = np.asarray(p.x) - 644200
                n = np.asarray(p.y) - 313800
                c = np.asarray(p.classification)
                k = (np.abs(x) < 900) & (np.abs(n) < 900) & (c != 2) & (c != 7) & (c != 18)
                if not k.any():
                    continue
                idx = np.clip(((900 - n[k]) * 2).astype(np.int64), 0, N - 1) * N + np.clip(((x[k] + 900) * 2).astype(np.int64), 0, N - 1)
                z = (np.asarray(p.z)[k] - 220).astype(np.float32)
                np.maximum.at(top, idx, z)
                b = c[k] == 6
                np.maximum.at(bld, idx[b], z[b])
        ok.append((h.mins[0] - 644200, h.maxs[0] - 644200, h.mins[1] - 313800, h.maxs[1] - 313800))
        print(os.path.basename(path), 'done', flush=True)
    except Exception as e:
        print(os.path.basename(path), 'UNREADABLE', e, flush=True)
np.savez_compressed(os.path.join(ROOT, 'data/build/village_lidar.npz'), bld=bld.reshape(N, N), top=top.reshape(N, N), ok=np.array(ok))
print('building cells', int((bld > -1e8).sum()))

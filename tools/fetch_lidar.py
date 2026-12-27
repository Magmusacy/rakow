"""LAZ (data/raw/laz, nalot 2023, EVRF2007) -> data/build/lidar.npz + rastry 0,5 m (dsm05, ndsm05, cls05, int05).
Punkty klasy 12 (overlap: nadmiarowe z zakladki szeregow) i szum 7/18 sa odrzucane. Chmura 2023 nie ma RGB.
Wymaga fetch_sheets.py i fetch_terrain.py."""

import glob, os, collections
import numpy as np, laspy
from concurrent.futures import ProcessPoolExecutor

R = os.path.join(os.path.dirname(__file__), "../data/raw")
B = os.path.join(os.path.dirname(__file__), "../data/build")
E0, N0, H0, HALF = 644200, 313800, 220.0, 900
TILE, NT = 100, 18  # kafle indeksu przestrzennego
RES, N = 0.5, 3600


def load(path):
    cols = collections.defaultdict(list)
    info = None
    with laspy.open(path) as f:
        h = f.header
        info = (os.path.basename(path), str(h.version), h.point_format.id, h.point_count, str(h.creation_date), h.mins, h.maxs)
        for p in f.chunk_iterator(2_000_000):
            x = np.asarray(p.x) - E0
            n = np.asarray(p.y) - N0
            k = (np.abs(x) < HALF) & (np.abs(n) < HALF) & ~np.isin(np.asarray(p.classification), [7, 12, 18])
            if not k.any():
                continue
            cols["x"].append(x[k].astype(np.float32))
            cols["n"].append(n[k].astype(np.float32))
            cols["h"].append((np.asarray(p.z)[k] - H0).astype(np.float32))
            cols["cls"].append(np.asarray(p.classification)[k].astype(np.uint8))
            cols["intensity"].append(np.asarray(p.intensity)[k].astype(np.uint16))
            cols["ret"].append((np.asarray(p.return_number)[k] | (np.asarray(p.number_of_returns)[k] << 4)).astype(np.uint8))
    return info, {k: np.concatenate(v) for k, v in cols.items()}


if __name__ == "__main__":
    files = sorted(glob.glob(f"{R}/laz/*.laz"))
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(load, files))
    for info, c in res:
        print(*info[:5], "w obszarze:", len(c.get("x", [])))
    d = {k: np.concatenate([c[k] for _, c in res if k in c]) for k in res[0][1]}
    for k in ("x", "n", "h"):
        d[k] = np.round(d[k], 2)
    ti = np.clip(((d["x"] + HALF) // TILE).astype(int), 0, NT - 1)
    tj = np.clip(((d["n"] + HALF) // TILE).astype(int), 0, NT - 1)
    tile = tj * NT + ti
    order = np.argsort(tile, kind="stable")
    for k in list(d):
        d[k] = d[k][order]
    d["tile_start"] = np.searchsorted(tile[order], np.arange(NT * NT + 1)).astype(np.int64)
    np.savez_compressed(f"{B}/.lidar.tmp.npz", **d)
    os.replace(f"{B}/.lidar.tmp.npz", f"{B}/lidar.npz")
    total = len(d["x"])
    print("punktow", total, "gestosc /m2", total / (2 * HALF) ** 2, "klasy", dict(zip(*[a.tolist() for a in np.unique(d["cls"], return_counts=True)])))

    # rastry 0,5 m, row 0 = polnoc, komorki: x = -900 + (col+0.5)*0.5, n = 900 - (row+0.5)*0.5
    col = np.clip(((d["x"] + HALF) / RES).astype(np.int64), 0, N - 1)
    row = np.clip(((HALF - d["n"]) / RES).astype(np.int64), 0, N - 1)
    idx = row * N + col
    h = d["h"]
    o = np.lexsort((h, idx))
    idx = idx[o]
    top = o[np.r_[idx[1:] != idx[:-1], True]]  # najwyzszy punkt w kazdej komorce
    cells = idx[np.r_[idx[1:] != idx[:-1], True]]
    dsm = np.full(N * N, np.nan, np.float32)
    dsm[cells] = h[top]
    cls = np.zeros(N * N, np.uint8)
    cls[cells] = d["cls"][top]
    print("puste komorki DSM", float(np.isnan(dsm).mean()))
    inten = np.zeros(N * N, np.uint16)
    inten[cells] = d["intensity"][top]
    dsm = dsm.reshape(N, N)
    cls = cls.reshape(N, N)
    # DTM w srodkach komorek (bilinearnie z siatki 1 m)
    from scipy.ndimage import map_coordinates, maximum_filter

    dtm = np.load(f"{B}/dtm.npy")
    c = (np.arange(N) + 0.5) * RES
    ground = map_coordinates(dtm, np.meshgrid(c, c, indexing="ij"), order=1).astype(np.float32)
    # male dziury: max z otoczenia 3x3; reszta (glownie woda) = teren
    empty = np.isnan(dsm)
    near = maximum_filter(np.where(empty, -1e9, dsm), 3)
    dsm = np.where(empty, np.where(near > -1e8, near, ground), dsm).astype(np.float32)
    for name, arr in (("dsm05", dsm), ("ndsm05", np.maximum(dsm - ground, 0).astype(np.float32)), ("cls05", cls), ("int05", inten.reshape(N, N))):
        np.save(f"{B}/.{name}.tmp.npy", arr)
        os.replace(f"{B}/.{name}.tmp.npy", f"{B}/{name}.npy")
    # kontrola pionu: punkty gruntu vs NMT
    g = np.where(d["cls"] == 2)[0][::200]
    dz = d["h"][g] - map_coordinates(dtm, [HALF - d["n"][g], d["x"][g] + HALF], order=1)
    print("grunt LiDAR - NMT: mediana", float(np.median(dz)), "P5/P95", np.percentile(dz, [5, 95]).tolist())

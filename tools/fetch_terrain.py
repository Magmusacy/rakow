"""Buduje data/build/{dtm,nmpt,dtm_far}.npy z arkuszy GUGiK (EVRF2007). Wymaga fetch_index.py i fetch_sheets.py.
Uklad: h[row, col], row 0 = polnoc, col 0 = zachod, probki w weznach calkowitych metrow; h = H - 220."""

import glob, os, sys, requests
import numpy as np
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(__file__))
import fetch_index

R = os.path.join(os.path.dirname(__file__), "../data/raw")
B = os.path.join(os.path.dirname(__file__), "../data/build")
E0, N0, H0 = 644200, 313800, 220.0


def read_asc(path):
    """-> (tablica float32 [row0=polnoc], x lokalne pierwszej kolumny, n lokalne pierwszego wiersza, krok)"""
    with open(path) as f:
        hdr = {}
        for _ in range(6):
            k, v = f.readline().split()
            hdr[k.lower()] = float(v.replace(",", "."))
        a = np.fromstring(f.read().replace(",", "."), dtype=np.float32, sep=" ")
    nc, nr, cs = int(hdr["ncols"]), int(hdr["nrows"]), hdr["cellsize"]
    a = a.reshape(nr, nc)
    a[a == hdr.get("nodata_value", -9999)] = np.nan
    x = hdr.get("xllcenter", hdr.get("xllcorner", 0) + cs / 2) - E0
    y = hdr.get("yllcenter", hdr.get("yllcorner", 0) + cs / 2) - N0
    return a - H0, x, y + (nr - 1) * cs, cs


def mosaic(files, half, step):
    """Probkuje arkusze (najblizsza probka) na siatce [-half, half] co step metrow."""
    xs = np.arange(-half, half + step, step, dtype=np.float64)
    ns = xs[::-1]
    out = np.full((len(ns), len(xs)), np.nan, np.float32)
    for f in files:
        a, x0, n0, cs = read_asc(f)
        col = np.rint((xs - x0) / cs).astype(int)
        row = np.rint((n0 - ns) / cs).astype(int)
        ci = np.where((col >= 0) & (col < a.shape[1]))[0]
        ri = np.where((row >= 0) & (row < a.shape[0]))[0]
        if not len(ci) or not len(ri):
            continue
        sub = a[np.ix_(row[ri], col[ci])]
        cur = out[np.ix_(ri, ci)]
        out[np.ix_(ri, ci)] = np.where(np.isnan(cur), sub, cur)
    return out


def far_sheets(half=4000):
    """Arkusze NMT 5 m (ASCII GRID, EVRF2007) dla dalekiego planu."""
    fetch_index.R = half + 100
    with ThreadPoolExecutor(4) as ex:
        rows = sum(ex.map(lambda y: fetch_index.query("nmt_evrf", y), range(2019, 2027)), [])
    best = {}
    for d in rows:
        if d.get("char_przestrz", "").startswith("5") and d.get("format") == "ARC/INFO ASCII GRID":
            key = d["godlo"]
            rank = (d.get("akt_rok", ""), int(d["url_do_pobrania"].split("/NMT/")[1].split("/")[0]))
            if key not in best or rank > best[key][0]:
                best[key] = (rank, d["url_do_pobrania"])
    os.makedirs(f"{R}/nmt5", exist_ok=True)

    def get(u):
        p = f"{R}/nmt5/{u.rsplit('/', 1)[1]}"
        if not os.path.exists(p):
            for i in range(4):
                try:
                    r = requests.get(u, timeout=60)
                    r.raise_for_status()
                    open(p, "wb").write(r.content)
                    break
                except Exception as e:
                    print("retry", u, repr(e)[:100])
        return p

    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(get, [v[1] for v in best.values()]))


def fill_nearest(a):
    bad = np.isnan(a)
    if bad.any():
        from scipy.ndimage import distance_transform_edt

        i = distance_transform_edt(bad, return_distances=False, return_indices=True)
        a = a[tuple(i)]
    return a, int(bad.sum())


if __name__ == "__main__":
    os.makedirs(B, exist_ok=True)
    nmt = sorted(glob.glob(f"{R}/nmt/*.asc"))
    for name, files in (("dtm", nmt), ("nmpt", sorted(glob.glob(f"{R}/nmpt/*.asc")))):
        a = mosaic(files, 900, 1.0)
        a, n = fill_nearest(a)
        np.save(f"{B}/{name}.npy", a)
        print(name, a.shape, a.min(), a.max(), "filled", n)
    five = far_sheets()
    print(len(five), "5m sheets")
    far = mosaic(five, 4000, 10.0)
    fine = mosaic(nmt, 4000, 10.0)  # tam gdzie jest 1 m, ma pierwszenstwo
    far = np.where(np.isnan(fine), far, fine)
    far, n = fill_nearest(far)
    np.save(f"{B}/dtm_far.npy", far)
    print("dtm_far", far.shape, far.min(), far.max(), "filled", n)

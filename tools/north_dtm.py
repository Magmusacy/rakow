"""NMT 1 m obszaru polnocnego z arkuszy GUGiK -> data/build/north/dtm.npy (h = H-220, wiersz 0 = polnoc)."""
import glob
import numpy as np
from north_common import *
from fetch_terrain import read_asc, fill_nearest

os.makedirs(BUILD, exist_ok=True)
xs = np.arange(X0, X1 + 1.0)
ns = np.arange(N1, N0 - 1.0, -1)
out = np.full((len(ns), len(xs)), np.nan, np.float32)
for f in sorted(glob.glob(f'{ROOT}/data/raw/nmt/*.asc')):
    a, x0, n0, cs = read_asc(f)
    col = np.rint((xs - x0) / cs).astype(int)
    row = np.rint((n0 - ns) / cs).astype(int)
    ci = np.where((col >= 0) & (col < a.shape[1]))[0]
    ri = np.where((row >= 0) & (row < a.shape[0]))[0]
    if len(ci) and len(ri):
        sub, cur = a[np.ix_(row[ri], col[ci])], out[np.ix_(ri, ci)]
        out[np.ix_(ri, ci)] = np.where(np.isnan(cur), sub, cur)
out, n = fill_nearest(out)
np.save(f'{BUILD}/dtm.npy', out)
print(out.shape, out.min(), out.max(), 'filled', n)

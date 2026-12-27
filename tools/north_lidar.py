"""LiDAR (nalot 2023) w prostokacie polnocnym -> rastry 0.5 m: wysokosc roslin i dachow nad terenem."""
import glob
import laspy
import numpy as np
from north_common import *

RES = 0.5
nx, ny = int(W / RES), int(H / RES)
veg = np.full(ny * nx, -1e9, np.float32)
roof = veg.copy()
for f in glob.glob(f'{ROOT}/data/raw/laz/*.laz'):
    with laspy.open(f) as r:
        h = r.header
        if h.maxs[0] - E0_ < X0 or h.mins[0] - E0_ > X1 or h.maxs[1] - N0_ < N0 or h.mins[1] - N0_ > N1:
            continue
        for c in r.chunk_iterator(2_000_000):
            x, n, z = np.asarray(c.x) - E0_, np.asarray(c.y) - N0_, np.asarray(c.z)
            m = (x >= X0) & (x < X1) & (n > N0) & (n <= N1)
            if not m.any():
                continue
            cls = np.asarray(c.classification)[m]
            i = ((N1 - n[m]) / RES).astype(int).clip(0, ny - 1) * nx + ((x[m] - X0) / RES).astype(int).clip(0, nx - 1)
            z = (z[m] - 220).astype(np.float32)
            for buf, sel in ((veg, np.isin(cls, (3, 4, 5))), (roof, cls == 6)):
                np.maximum.at(buf, i[sel], z[sel])
    print(f[-30:])
dtm = np.load(f'{BUILD}/dtm.npy')
from scipy.ndimage import map_coordinates
rr, cc = np.mgrid[0:ny, 0:nx]
g = map_coordinates(dtm, [(rr + .5) * RES, (cc + .5) * RES], order=1, mode='nearest')
for name, buf in (('canopy', veg), ('roof', roof)):
    a = np.where(buf.reshape(ny, nx) > -1e8, buf.reshape(ny, nx) - g, 0).clip(0, 60).astype(np.float32)
    np.save(f'{BUILD}/{name}05.npy', a)
    print(name, (a > 2).mean())

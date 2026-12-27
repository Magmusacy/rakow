"""Wspolne dla obszaru polnocnego (rondo, Orlen, Kraztrans). Osobny od world_*: nie zmienia danych +-900 m."""
import os
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = f'{ROOT}/data/raw/north'
BUILD = f'{ROOT}/data/build/north'
OUT = f'{ROOT}/game/world/north'
X0, N0, X1, N1 = 500, 900, 1100, 1400      # prostokat danych; n=900 to polnocna krawedz starego obszaru
W, H = X1 - X0, N1 - N0                     # 600 x 500 m
NX, NY = W + 1, H + 1                       # wezly 1 m, wiersz 0 = polnoc (n = N1)
E0_, N0_ = 644200, 313800


def rc(x, n):
    return N1 - np.asarray(n, float), np.asarray(x, float) - X0


def old_grid(name='height'):
    """siatka 1801x1801 starego obszaru z game/world/height.bin (to, co widzi gra)."""
    return np.fromfile(f'{ROOT}/game/world/height.bin', '<u2').reshape(1801, 1801).astype(float) / 1000 - 10

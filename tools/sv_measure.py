"""Pomiar elewacji ze zrzutu Street View (zdjecie sluzy tylko do ogladania i mierzenia, nie trafia do gry).
Kamera: pozycja z adresu URL (lat,lon,heading h, tilt t), dopasowana do znanych narożników budynkow.

  from sv_measure import View, building
  v = View(lat, lon, h, t, size=(1483, 812))            # h,t z adresu ".../@LAT,LON,226a,90y,35h,85t"
  v.fit([(px, x, n), ...], up=[(px, py, x, n, H), ...])  # px pionowych krawedzi budynkow o znanym (x,n); up: punkty o znanej wysokosci
  v.wall((ax, an), (bx, bn), px, py) -> (u, H)           # u = metry od a wzdluz sciany a->b, H = wysokosc bezwzgledna
  v.at_height(px, py, H) -> (x, n)                       # punkt na poziomie H (np. grunt pod plotem)
  v.ground(px, py) -> (x, n, H)                          # przeciecie z terenem
  v.pix(x, n, H) -> (px, py)                             # odwrotnie: kontrola
"""
import json, math, os, sys
import numpy as np
from scipy.optimize import least_squares
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRID = np.fromfile(f'{ROOT}/game/world/height.bin', '<u2').reshape(1801, 1801).astype(float) / 1000 - 10


def gh(x, n):
    c, r = x + 900, 900 - n
    i, j = int(c), int(r); a, b = c - i, r - j
    return float((GRID[j, i] * (1 - a) + GRID[j, i + 1] * a) * (1 - b) + (GRID[j + 1, i] * (1 - a) + GRID[j + 1, i + 1] * a) * b)


def wgs(lat, lon):
    src = open(f'{ROOT}/tools/village_data.py').read()
    ns = {'math': math}; exec(src[src.index('def wgs_to_local'):src.index('def J(')], ns)
    return ns['wgs_to_local'](lat, lon)


def building(bid):
    return next(b for b in json.load(open(f'{ROOT}/data/build/village_plan.json'))['b'] if b['id'] == bid)


class View:
    def __init__(s, lat, lon, h, t, size=(1483, 812), fov=90, cam=2.5, axis='v'):
        s.x, s.n = wgs(lat, lon); s.w, s.hh = size
        s.f = (size[1] if axis == 'v' else size[0]) / 2 / math.tan(math.radians(fov / 2))
        s.conv = (lon - 19) * math.sin(math.radians(lat))
        s.yaw, s.pitch, s.roll = math.radians(h - s.conv), math.radians(t - 90), 0.0
        s.H = gh(s.x, s.n) + cam
        s.p0 = (s.x, s.n, s.yaw, s.pitch, s.H)

    def basis(s):
        cy, sy, cp, sp = math.cos(s.yaw), math.sin(s.yaw), math.cos(s.pitch), math.sin(s.pitch)
        F = np.array([sy * cp, cy * cp, sp]); R = np.array([cy, -sy, 0.0]); U = np.cross(R, F)
        return F, R, U

    def pix(s, x, n, H):
        F, R, U = s.basis(); d = np.array([x - s.x, n - s.n, H - s.H]); z = d @ F
        return (s.w / 2 + s.f * (d @ R) / z, s.hh / 2 - s.f * (d @ U) / z) if z > .05 else (1e5, 1e5)

    def ray(s, px, py):
        F, R, U = s.basis(); return F + R * (px - s.w / 2) / s.f + U * (s.hh / 2 - py) / s.f

    def fit(s, verticals=(), up=(), free_f=False, py=None):
        def put(q):
            s.x, s.n, s.yaw, s.pitch, s.H = q[:5]
            if free_f: s.f = q[5]
        def res(q):
            put(q); out = []
            for p in verticals:
                px, x, n = p[:3]; H = p[3] if len(p) > 3 else s.H
                out.append((s.pix(x, n, H)[0] - px) / 4)
            for px, py_, x, n, H in up:
                a, b = s.pix(x, n, H); out += [(a - px) / 4, (b - py_) / 4]
            pr = s.p0
            out += [(q[0] - pr[0]) / 1.5, (q[1] - pr[1]) / 1.5, (q[2] - pr[2]) / .04, (q[3] - pr[3]) / .02, (q[4] - pr[4]) / .25]
            return out
        q0 = list(s.p0) + ([s.f] if free_f else [])
        r = least_squares(res, q0, loss='soft_l1', x_scale=[1, 1, .05, .05, .3] + ([200] if free_f else []))
        put(r.x)
        e = [s.pix(p[1], p[2], p[3] if len(p) > 3 else s.H)[0] - p[0] for p in verticals]
        e2 = [(s.pix(x, n, H)[0] - a, s.pix(x, n, H)[1] - b) for a, b, x, n, H in up]
        s.report = dict(shift=(round(s.x - s.p0[0], 2), round(s.n - s.p0[1], 2)), dyaw=round(math.degrees(s.yaw - s.p0[2]), 2), dpitch=round(math.degrees(s.pitch - s.p0[3]), 2),
                        dH=round(s.H - s.p0[4], 2), f=round(s.f, 1), px=[round(q, 1) for q in e], up=[(round(a, 1), round(b, 1)) for a, b in e2], cost=round(r.cost, 2))
        return s

    def wall(s, a, b, px, py):
        d = s.ray(px, py); a, b = np.array(a[:2], float), np.array(b[:2], float); t = (b - a) / np.linalg.norm(b - a); nn = np.array([t[1], -t[0]])
        k = ((a - (s.x, s.n)) @ nn) / (d[:2] @ nn); p = np.array([s.x, s.n]) + d[:2] * k
        return round(float((p - a) @ t), 2), round(float(s.H + d[2] * k), 2)

    def at_height(s, px, py, H):
        d = s.ray(px, py); k = (H - s.H) / d[2]; return round(float(s.x + d[0] * k), 2), round(float(s.n + d[1] * k), 2)

    def ground(s, px, py):
        d = s.ray(px, py); k = .5
        while k < 80:
            x, n = s.x + d[0] * k, s.n + d[1] * k
            if s.H + d[2] * k <= gh(x, n): return round(float(x), 2), round(float(n), 2), round(gh(x, n), 2)
            k += .02

    def shot(s):
        """argument dla tools/shot.mjs: ten sam kadr w grze"""
        return f'{s.x:.2f},{s.H - gh(s.x, s.n):.2f},{s.n:.2f},{math.degrees(s.yaw):.2f},{math.degrees(s.pitch):.2f},{2 * math.degrees(math.atan(s.hh / 2 / s.f)):.1f}'

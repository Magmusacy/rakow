"""Holy Trinity church, bell tower, precinct wall, presbytery, Dom ministra arianskiego."""
import math
import os
import random
import numpy as np
from mathutils import Vector, Matrix, noise
import lib
import landmarks_util as U
from landmarks_util import Wall, facade, sweep, revolve, cp, cs, cc

PL = '#eceae3'      # church plaster (bright white render)
PL2 = '#f4f2ec'     # mouldings
RB = '#8a4a44'      # red-brown band
ROOF = '#4c302f'
COPPER = '#4f8a78'
WOOD = '#8a5a34'

ANG = math.atan2(0.894, 0.449)
L = U.Local((-112.85, 166.95), ANG)
G = 3.85           # ground at facade
S_END = 31.0
TW, TE = -9.0, 8.6
TC = -0.2
NH = 5.4           # nave half width
ZP = G + 1.5       # plinth top


def H(z):
    return G + z


def pilaster(B, W, u, w, z0, z1, d=0.2):
    W.fbox(B, u - w / 2, u + w / 2, z0 + 0.45, z1 - 0.45, 0, d, 'paint', PL)
    for dz, ex, dd in ((0.0, 0.14, 0.1), (0.25, 0.07, 0.05)):
        W.fbox(B, u - w / 2 - ex, u + w / 2 + ex, z0 + dz, z0 + dz + 0.25 if dz == 0 else z0 + 0.45, 0, d + dd,
               'paint', PL2)
    for k, (ex, dd) in enumerate(((0.03, 0.03), (0.09, 0.08), (0.16, 0.13))):
        W.fbox(B, u - w / 2 - ex, u + w / 2 + ex, z1 - 0.45 + k * 0.15, z1 - 0.3 + k * 0.15, 0, d + dd, 'paint', PL2)


def cornice_prof(h, out):
    return [(0, 0), (out * 0.15, 0), (out * 0.2, h * 0.18), (out * 0.12, h * 0.2), (out * 0.14, h * 0.45),
            (out * 0.45, h * 0.55), (out * 0.5, h * 0.68), (out * 0.95, h * 0.75), (out, h * 0.93), (0, h)]


def pinnacle(B, x, n, z, k=1.0):
    B.box(x, n, z, z + 0.7 * k, 0.6 * k, 0.6 * k, 'paint', PL2, ANG, 0.03)
    B.box(x, n, z + 0.7 * k, z + 0.82 * k, 0.76 * k, 0.76 * k, 'paint', PL2, ANG, 0.03)
    revolve(B, (x, n), [(0.16 * k, z + 0.82 * k), (0.11 * k, z + 1.0 * k), (0.25 * k, z + 1.25 * k),
                        (0.2 * k, z + 1.45 * k), (0.07 * k, z + 1.6 * k), (0.09 * k, z + 1.75 * k),
                        (0.0, z + 1.9 * k)], 'stone_blocks', '#c8c2b4', 8)


def shield(B, W, u, z, k, col='#b9b4a8', d=0.05):
    pts = [(u, z - 0.5 * k), (u + 0.3 * k, z - 0.25 * k), (u + 0.34 * k, z + 0.3 * k), (u + 0.12 * k, z + 0.42 * k),
           (u - 0.12 * k, z + 0.42 * k), (u - 0.34 * k, z + 0.3 * k), (u - 0.3 * k, z - 0.25 * k)]
    W.slab(B, pts, 0, d, 'stone_blocks', col)
    W.slab(B, U.inset(pts, 0.09 * k), d, d + 0.035, 'stone_blocks', lib.shade(col, 0.85))
    B.tube([W(u + math.cos(a) * 0.45 * k, z + math.sin(a) * 0.55 * k, 0.03)
            for a in [i * math.pi / 8 for i in range(16)]], 0.03 * k, 'paint', '#cfc9ba', seg=5, closed=True)


def front(B):
    a, b = L(0, TW), L(0, TE)
    W = Wall(a, b)
    Lw = W.L
    uc = Lw / 2 - 0.0
    door = dict(shape='arch', u=uc, z=H(0.18), w=2.0, h=3.35, depth=0.45, kind='door', leaf='#8b5a30',
                frame='#7a4c2a', surround='#b9b3a5', sw=0.3, surround_mat='stone_blocks', leaves=2)
    facade(B, a, b, H(-1.2), H(11.5), 'paint', PL, [door], ground=G + 0.0, dirt=0.28, maxe=1.3)
    # limestone plinth + red band, broken by the portal
    for u0, u1 in ((-0.12, uc - 1.55), (uc + 1.55, Lw + 0.12)):
        W.fbox(B, u0, u1, H(-1.2), ZP, 0, 0.16, 'limestone', '#e6e0d2')
        sweep(B, [W(u0, 0).xy, W(u1, 0).xy], ZP, [(0.0, 0), (0.22, 0.02), (0.24, 0.12), (0.17, 0.2), (0, 0.28)],
              'paint', RB)
        cs(W(u0, 0, 0.0).xy, W(u1, 0, 0.0).xy, 0.18, H(-1), H(11))
    # pilasters of the lower order
    for u in (0.42, 1.55, uc - 3.35, uc + 3.35, Lw - 1.55, Lw - 0.42):
        pilaster(B, W, u, 0.82, ZP + 0.28, H(10.2), 0.22 if u in (0.42, Lw - 0.42) else 0.3)
    # portal entablature + cartouche
    for k, (ex, dd, hh) in enumerate(((0.0, 0.14, 0.22), (0.1, 0.24, 0.12), (0.22, 0.34, 0.14))):
        z = H(3.85) + [0, 0.22, 0.34][k]
        W.fbox(B, uc - 1.45 - ex, uc + 1.45 + ex, z, z + hh, 0, dd, 'stone_blocks', '#bdb7a9')
    for s in (-1, 1):
        W.fbox(B, uc + s * 1.42 - 0.17, uc + s * 1.42 + 0.17, H(0.0), H(3.85), 0, 0.2, 'stone_blocks', '#b3ad9f')
    W.slab(B, [(uc - 0.75, H(4.35)), (uc + 0.75, H(4.35)), (uc + 0.55, H(4.85)), (uc - 0.55, H(4.85))], 0, 0.12,
           'stone_blocks', '#a9a498')
    shield(B, W, uc, H(5.45), 1.35, '#9d998f', 0.14)
    for s in (-1, 1):
        shield(B, W, uc + s * 1.0, H(6.25), 0.35, '#a5a096')
    # tiny wall slits
    for u in (3.1, Lw - 3.1):
        W.fbox(B, u - 0.07, u + 0.07, H(6.2), H(6.55), -0.02, 0.012, 'paint', '#3a342e')
    # main entablature (returns around corners)
    path = [L(1.6, TW), L(0, TW), L(0, TE), L(1.6, TE)]
    path = [(p[0], p[1]) for p in path]
    sweep(B, path, H(10.2), [(0.02, 0), (0.34, 0.02), (0.36, 0.14), (0.28, 0.18), (0.28, 0.72), (0.36, 0.76),
                             (0.55, 0.9), (0.58, 1.0), (0.8, 1.05), (0.82, 1.22), (0.02, 1.34)], 'paint', PL2)
    for u in (0.42, 1.55, uc - 3.35, uc + 3.35, Lw - 1.55, Lw - 0.42):   # ressauts
        W.fbox(B, u - 0.55, u + 0.55, H(10.2), H(10.92), 0, 0.48, 'paint', PL2)
        W.fbox(B, u - 0.62, u + 0.62, H(11.2), H(11.44), 0, 0.95, 'paint', PL2)
    W.fbox(B, -0.1, Lw + 0.1, H(11.5), H(11.58), -0.85, 0.78, 'metal', ROOF)
    # back of the lower screen
    W.poly(B, [(0, H(7.4)), (Lw, H(7.4)), (Lw, H(11.5)), (0, H(11.5))], -0.8, 'paint', PL, flip=True, maxe=3)
    for u in (0, Lw):
        B.face((W(u, H(7.4), 0), W(u, H(7.4), -0.8), W(u, H(11.5), -0.8), W(u, H(11.5), 0))[::(-1 if u == 0 else 1)],
               'paint', PL)

    # upper order
    hu = 5.6
    a2, b2 = W(uc - hu, 0).xy, W(uc + hu, 0).xy
    W2 = Wall(a2, b2)
    niche = dict(shape='arch', u=hu, z=H(12.1), w=1.55, h=2.75, depth=0.35, kind='niche', surround=PL2, sw=0.18)
    facade(B, a2, b2, H(11.5), H(16.6), 'paint', PL, [niche], dirt=0.2, ground=G - 5, thick=0.8, maxe=1.3)
    W2.fbox(B, hu - 1.1, hu + 1.1, H(11.9), H(12.08), 0, 0.2, 'paint', PL2)
    for u in (0.4, 2.55, 2 * hu - 2.55, 2 * hu - 0.4):
        pilaster(B, W2, u, 0.62, H(11.55), H(16.0), 0.16)
    for du, z, k in ((-1.25, 15.25, 0.85), (0, 15.45, 0.95), (1.25, 15.25, 0.85)):
        shield(B, W2, hu + du, H(z), k)
    sweep(B, [W2(-0.05, 0).xy, W2(2 * hu + 0.05, 0).xy], H(16.0),
          [(0.0, 0), (0.22, 0.03), (0.22, 0.45), (0.4, 0.55), (0.62, 0.68), (0.66, 0.9), (0.0, 1.02)], 'paint', PL2)
    for u in (0.4, 2.55, 2 * hu - 2.55, 2 * hu - 0.4):
        W2.fbox(B, u - 0.42, u + 0.42, H(16.0), H(16.55), 0, 0.34, 'paint', PL2)
    W2.fbox(B, -0.1, 2 * hu + 0.1, H(17.0), H(17.08), -0.85, 0.6, 'metal', ROOF)

    # volutes
    def vol(sign):
        pts = [(5.55, 11.5), (8.55, 11.5), (8.6, 12.0)]
        pts += [(7.45 + 1.15 * math.cos(t), 12.55 + 1.05 * math.sin(t)) for t in [i * math.pi / 16 for i in range(9)]]
        p0, p1, p2 = Vector((7.45, 13.6)), Vector((5.75, 13.75)), Vector((6.0, 16.55))
        curve = [tuple(p0.lerp(p1, t).lerp(p1.lerp(p2, t), t)) for t in [i / 7 for i in range(1, 8)]]
        pts += curve + [(5.55, 16.55)]
        q = [(uc + sign * x, H(z)) for x, z in pts]
        if sign < 0:
            q = q[::-1]
        W.slab(B, q, -0.55, -0.05, 'paint', PL, back=True)
        edge = [(8.6, 12.0)] + [(7.45 + 1.15 * math.cos(t), 12.55 + 1.05 * math.sin(t))
                                for t in [i * math.pi / 16 for i in range(9)]] + curve
        B.tube([W(uc + sign * x, H(z), -0.02) for x, z in edge], 0.13, 'paint', PL2, seg=8)
        sp = []
        for i in range(40):
            t = i / 39
            ang = math.pi * 0.5 + t * math.pi * 3.6
            r = 0.95 * (1 - t * 0.85)
            sp.append(W(uc + sign * (7.45 + r * math.cos(ang)), H(12.55 + r * math.sin(ang)), 0.02))
        B.tube(sp, 0.09, 'paint', PL2, seg=7)
        revolve(B, W(uc + sign * 7.45, 0, 0.0).xy, [(0.13, H(12.42)), (0.0, H(12.68))], 'paint', PL2, 8)

    vol(1)
    vol(-1)
    for u in (0.5, Lw - 0.5):
        p = W(u, 0, -0.3)
        pinnacle(B, p.x, p.y, H(11.55), 1.15)
    for u in (uc - hu + 0.4, uc + hu - 0.4):
        p = W(u, 0, -0.25)
        pinnacle(B, p.x, p.y, H(17.05), 1.0)

    # pediment
    ph, apex = 5.35, H(21.75)
    tri = [(uc - ph, H(17.02)), (uc + ph, H(17.02)), (uc, apex)]
    ocs = [dict(shape='round', u=uc + s * 0.55, z=H(18.85), w=0.55, h=0.55, depth=0.3, kind='window',
                sill=False, surround=PL2, sw=0.1, mull=0, fw=0.05, frame='#4a4038') for s in (-1, 1)]
    Wp = Wall(a, b)
    loops = [tri] + [U.outline_of(o) for o in ocs]
    Wp.poly(B, None, 0.0, 'paint', PL, loops=loops, maxe=1.2, ground=G - 5, top=apex, dirt=0.25)
    for o in ocs:
        U.opening(B, Wp, o, 'paint', PL)
    Wp.poly(B, tri, -0.7, 'paint', PL, flip=True, maxe=2.5)
    for i in range(3):
        (u0, z0), (u1, z1) = tri[i], tri[(i + 1) % 3]
        B.face((Wp(u0, z0), Wp(u0, z0, -0.7), Wp(u1, z1, -0.7), Wp(u1, z1)), 'paint', PL)
    for (u0, z0), (u1, z1) in ((tri[0], tri[2]), (tri[2], tri[1])):
        for dz, dd, hh, c in ((-0.34, 0.12, 0.2, PL2), (-0.14, 0.26, 0.2, PL2), (0.06, 0.34, 0.07, ROOF)):
            o = Wp(u0, z0 + dz, -0.75)
            B.obox(o, Wp(u1, z1 + dz, -0.75) - o, Wp.N * (0.75 + dd), (0, 0, hh),
                   'metal' if c == ROOF else 'plaster', c)
    p = Wp(uc, 0, -0.25)
    B.box(p.x, p.y, apex, apex + 0.55, 0.45, 0.45, 'paint', PL2, ANG, 0.04)
    U.cross(B, (p.x, p.y, apex + 0.55), 1.5, 0.8, '#3a3632', ANG + math.pi / 2, 0.07)


def side_wall(B, east):
    if east:
        a, b = L(0, TE), L(S_END, TE)
        su = lambda s: s
    else:
        a, b = L(S_END, TW), L(0, TW)
        su = lambda s: S_END - s
    W = Wall(a, b)
    ops = []
    for s in (4.3, 9.3, 21.0, 24.8, 28.6):
        ops.append(dict(shape='arch', u=su(s), z=H(2.9), w=1.5, h=2.8, depth=0.5, kind='window', grid=(0.24, 0.24),
                        frame='#2c2824', glass='#1a2228', mull=1, surround=PL2, sw=0.24, sill_out=0.12,
                        sill_col='#5a3a36'))
    facade(B, a, b, H(-1.2), H(7.85), 'paint', PL, ops, ground=G, dirt=0.4, maxe=1.4)
    for s0, s1 in ((0.0, 12.4), (18.1, S_END + 0.15)):
        u0, u1 = sorted((su(s0), su(s1)))
        W.fbox(B, u0, u1, H(-1.2), ZP, 0, 0.14, 'limestone', '#e6e0d2')
        sweep(B, [W(u0, 0).xy, W(u1, 0).xy], ZP, [(0.0, 0), (0.2, 0.02), (0.22, 0.12), (0.15, 0.2), (0, 0.28)],
              'paint', RB)
        cs(W(u0, 0, -0.1).xy, W(u1, 0, -0.1).xy, 0.25, H(-1), H(7.8))
    for s in (0.6, 6.8, 11.9, 18.6, 22.9, 26.7, 30.6):
        u = su(s)
        W.fbox(B, u - 0.42, u + 0.42, ZP + 0.28, H(6.9), 0, 0.16, 'paint', PL)
        W.fbox(B, u - 0.5, u + 0.5, H(6.9), H(7.15), 0, 0.22, 'paint', PL2)
    sweep(B, [W(0, 0).xy, W(W.L, 0).xy], H(7.1), cornice_prof(0.7, 0.42), 'paint', PL2)
    for s in (0.9, 11.4, 19.4, 29.9):
        u = su(s)
        lib.downpipe(B, W(u, H(7.7), 0.42), W(u, 0, 0.17).xy, G + 0.0, '#3b2c2a', 0.06)


def porch(B, east):
    s0, s1 = 12.5, 18.0
    sg = 1 if east else -1
    t0 = TE if east else TW
    t1 = 12.2 if east else -12.3
    if east:
        pts = [L(s0, t0), L(s0, t1), L(s1, t1), L(s1, t0)]
    else:
        pts = [L(s1, t0), L(s1, t1), L(s0, t1), L(s0, t0)]
    wallh = H(4.1)
    for i in range(3):
        a, b = pts[i], pts[i + 1]
        W = Wall(a, b)
        ops = []
        if i == 1:
            ops.append(dict(shape='seg', rise=0.3, u=W.L / 2, z=H(0.2), w=1.5, h=2.8, depth=0.22, kind='door',
                            leaf=WOOD, frame='#6e4426', surround=PL2, sw=0.28, leaves=2))
        facade(B, a, b, H(-1), wallh, 'paint', PL, ops, ground=G, dirt=0.4, maxe=1.2)
        for u0, u1 in (((-0.1, W.L / 2 - 1.05), (W.L / 2 + 1.05, W.L + 0.1)) if i == 1 else ((0, W.L),)):
            W.fbox(B, u0, u1, H(-1), H(0.9), 0, 0.1, 'limestone', '#e6e0d2')
            W.fbox(B, u0, u1, H(0.9), H(1.08), 0, 0.14, 'paint', RB)
        for u in (0.28, W.L - 0.28):
            W.fbox(B, u - 0.28, u + 0.28, H(1.08), H(3.55), 0, 0.09, 'paint', PL2)
        cs(a, b, 0.2, H(-1), wallh)
    sweep(B, [(p[0], p[1]) for p in pts], H(3.55), cornice_prof(0.55, 0.3), 'paint', PL2)
    # gable roof, ridge perpendicular to nave
    tm = (s0 + s1) / 2
    W = Wall(pts[1], pts[2])
    apex = H(5.75)
    W.slab(B, [(0, wallh), (W.L, wallh), (W.L / 2, apex)], -0.25, 0.0, 'paint', PL)
    sweep(B, [W(0, 0).xy, W(W.L, 0).xy], wallh, [(0, 0), (0.16, 0.02), (0.18, 0.12), (0, 0.14)], 'paint', PL2)
    shield(B, W, W.L / 2, H(4.75), 0.55)
    out = t1 + 0.35 * sg
    R0, R1 = L.p3(tm, out, apex + 0.16), L.p3(tm, t0, apex + 0.16)
    for side in (-1, 1):
        se = tm + side * ((s1 - s0) / 2 + 0.3)
        e0, e1 = L.p3(se, out, wallh - 0.02), L.p3(se, t0, wallh - 0.02)
        q = [e0, e1, R1, R0]
        if (q[1] - q[0]).cross(q[3] - q[0]).z < 0:
            q = [e1, e0, R0, R1]
        U.roof_plane(B, q, 'metal', ROOF, 0.09, '#d8d0bc', ROOF)
        U.seams(B, e0, e1, R0, R1, ROOF, 0.55)
    B.tube([R0, R1], 0.08, 'metal', ROOF, seg=6)


def high_parts(B):
    tw, te = TC - NH, TC + NH
    eave, ridge = H(14.0), H(20.35)
    # clerestory walls
    for a, b, su in ((L(0.02, te), L(S_END, te), lambda s: s - 0.02),
                     (L(S_END, tw), L(0.02, tw), lambda s: S_END - s)):
        W = Wall(a, b)
        ops = [dict(shape='arch', u=su(s), z=H(11.2), w=1.0, h=1.75, depth=0.35, kind='window', grid=(0.2, 0.2),
                    frame='#2c2824', glass='#1b2329', surround=PL2, sw=0.16, mull=0, sill_col='#5a3a36')
               for s in (4.2, 9.2, 14.2, 19.2, 24.2, 28.6)]
        facade(B, a, b, H(9.3), eave, 'paint', PL, ops, ground=H(10.3), dirt=0.35, maxe=1.5)
        for s in (1.6, 6.7, 11.7, 16.7, 21.7, 26.4, 30.6):
            u = su(s)
            W.fbox(B, u - 0.3, u + 0.3, H(9.6), H(12.6), 0, 0.45, 'paint', PL)
            p = [W(u - 0.36, H(12.6), 0.52), W(u + 0.36, H(12.6), 0.52), W(u + 0.36, H(13.25), 0.0),
                 W(u - 0.36, H(13.25), 0.0)]
            B.face(p, 'metal', ROOF)
            B.face((W(u - 0.36, H(12.6), 0), p[0], p[3]), 'paint', PL)
            B.face((p[1], W(u + 0.36, H(12.6), 0), p[2]), 'paint', PL)
            B.face((W(u - 0.36, H(12.6), 0.52), W(u - 0.36, H(12.6), 0), W(u + 0.36, H(12.6), 0),
                    W(u + 0.36, H(12.6), 0.52)), 'paint', PL2)
        sweep(B, [W(0, 0).xy, W(W.L, 0).xy], H(13.35), cornice_prof(0.65, 0.4), 'paint', PL2)
    # nave roof
    ov = NH + 0.55
    ez = eave - 0.55 * (ridge - eave) / NH + 0.14
    for sg in (1, -1):
        e0, e1 = L.p3(0.02, TC + sg * ov, ez), L.p3(S_END + 0.3, TC + sg * ov, ez)
        r0, r1 = L.p3(0.02, TC, ridge), L.p3(S_END + 0.3, TC, ridge)
        q = [e0, e1, r1, r0] if sg > 0 else [e1, e0, r0, r1]
        U.roof_plane(B, q, 'metal', ROOF, 0.12, '#cfc7b2', ROOF)
        U.seams(B, e0, e1, r0, r1, lib.shade(ROOF, 1.08), 0.62)
        lib.gutter(B, e0 + Vector((0, 0, -0.14)), e1 + Vector((0, 0, -0.14)), '#3b2c2a', 0.08)
    B.tube([L.p3(0.02, TC, ridge + 0.04), L.p3(S_END + 0.3, TC, ridge + 0.04)], 0.11, 'metal', ROOF, seg=8)
    # north gable
    # east end below the nave gable (closes the slivers between the apse and the aisle end walls)
    a, b = L(S_END - 0.03, TC + NH + 0.05), L(S_END - 0.03, TC - NH - 0.05)
    facade(B, a, b, H(-1.2), H(9.05), 'paint', PL, ground=G, dirt=0.15, maxe=2.5)
    cs(a, b, 0.2, H(-1.2), H(9.0))
    Wn = Wall(L(S_END, te), L(S_END, tw))
    facade(B, L(S_END, te), L(S_END, tw), H(9.0), ridge, 'paint', PL,
           outline=[(0, H(9.0)), (2 * NH, H(9.0)), (2 * NH, eave), (NH, ridge - 0.05), (0, eave)], ground=G - 5,
           dirt=0.3, maxe=1.6)
    sweep(B, [Wn(0, 0).xy, Wn(2 * NH, 0).xy], H(13.6), cornice_prof(0.4, 0.3), 'paint', PL2)
    pn = L.p3(S_END - 0.2, TC, ridge)
    U.cross(B, (pn.x, pn.y, ridge), 1.3, 0.7, '#3a3632', ANG + math.pi / 2, 0.07)
    # aisle shed roofs + end walls
    for sg, tn, to in ((1, te, TE), (-1, tw, TW)):
        e0, e1 = L.p3(0.02, to + sg * 0.5, H(7.88)), L.p3(S_END + 0.25, to + sg * 0.5, H(7.88))
        r0, r1 = L.p3(0.02, tn, H(10.45)), L.p3(S_END + 0.25, tn, H(10.45))
        q = [e0, e1, r1, r0] if sg > 0 else [e1, e0, r0, r1]
        U.roof_plane(B, q, 'metal', ROOF, 0.1, '#cfc7b2', ROOF)
        U.seams(B, e0, e1, r0, r1, lib.shade(ROOF, 1.08), 0.62)
        lib.gutter(B, e0 + Vector((0, 0, -0.14)), e1 + Vector((0, 0, -0.14)), '#3b2c2a', 0.08)
        a, b = L(S_END, to), L(S_END, tn)
        if sg < 0:
            a, b = b, a
        w = abs(to - tn)
        zo, zi = H(7.8), H(10.3)
        out = [(0, H(-1.2)), (w, H(-1.2)), (w, zi if sg > 0 else zo), (0, zo if sg > 0 else zi)]
        facade(B, a, b, 0, 0, 'paint', PL, outline=out, ground=G, dirt=0.4)
        W = Wall(a, b)
        W.fbox(B, 0, w, H(-1.2), ZP, 0, 0.14, 'limestone', '#e6e0d2')
        W.fbox(B, 0, w, ZP, ZP + 0.24, 0, 0.18, 'paint', RB)
        cs(a, b, 0.25, H(-1), zo)


def apse(B):
    R = 4.75
    n = 7
    pts = []
    for i in range(n + 1):
        th = math.pi / 2 - math.pi * i / n
        pts.append(L(S_END + R * 1.05 * math.cos(th), TC + R * math.sin(th)))
    eave = H(9.9)
    for i in range(n):
        a, b = pts[i], pts[i + 1]
        W = Wall(a, b)
        ops = []
        if i in (1, 3, 5):
            ops.append(dict(shape='arch', u=W.L / 2, z=H(3.8), w=1.1, h=2.9, depth=0.5, kind='window',
                            grid=(0.22, 0.22), frame='#2c2824', glass='#1b2329', surround=PL2, sw=0.18, mull=0,
                            sill_col='#5a3a36'))
        facade(B, a, b, H(-1.2), eave, 'paint', PL, ops, ground=G, dirt=0.4, maxe=1.3)
        W.fbox(B, -0.05, W.L + 0.05, H(-1.2), ZP, 0, 0.14, 'limestone', '#e6e0d2')
        W.fbox(B, -0.06, W.L + 0.06, ZP, ZP + 0.24, 0, 0.18, 'paint', RB)
        W.fbox(B, -0.18, 0.18, ZP + 0.24, eave - 0.6, -0.05, 0.14, 'paint', PL)
        cs(a, b, 0.25, H(-1), eave)
    sweep(B, pts, H(9.2), cornice_prof(0.7, 0.42), 'paint', PL2)
    top = L.p3(S_END + 0.05, TC, H(14.1))
    eav = [L.p3(S_END + (R * 1.05 + 0.55) * math.cos(math.pi / 2 - math.pi * i / n),
                TC + (R + 0.55) * math.sin(math.pi / 2 - math.pi * i / n), eave - 0.1) for i in range(n + 1)]
    for i in range(n):
        q = [eav[i], eav[i + 1], top]
        if (q[1] - q[0]).cross(q[2] - q[0]).z < 0:
            q = [eav[i + 1], eav[i], top]
        U.roof_plane(B, q, 'metal', ROOF, 0.1, '#cfc7b2', ROOF)
        B.tube([eav[i] + Vector((0, 0, 0.03)), top], 0.06, 'metal', lib.shade(ROOF, 1.1), seg=5)
        B.tube([eav[i] + Vector((0, 0, -0.14)), eav[i + 1] + Vector((0, 0, -0.14))], 0.08, 'metal', '#3b2c2a', seg=6)


def signature_turret(B):
    c = L(19.0, TC)
    d = '#3f2a26'
    d2 = '#4a302a'
    ridge = H(20.35)
    rot = ANG + math.pi / 8

    def rv(prof, col=d, seg=8, smooth=False, mat='metal'):
        revolve(B, c, prof, mat, col, seg, smooth, rot)

    def lantern(z0, z1, r, post):
        for k in range(8):
            a = rot + 2 * math.pi * k / 8
            x, n = c[0] + r * math.cos(a), c[1] + r * math.sin(a)
            B.box(x, n, z0, z1, post, post, 'metal', d2, a, 0.02)
            x2, n2 = c[0] + r * math.cos(a + 2 * math.pi / 8), c[1] + r * math.sin(a + 2 * math.pi / 8)
            zm = z1 - (z1 - z0) * 0.22
            path = []
            for i in range(7):
                t = i / 6
                path.append((x + (x2 - x) * t, n + (n2 - n) * t, zm + math.sin(math.pi * t) * (z1 - z0) * 0.14))
            B.tube(path, 0.05, 'metal', d2, seg=5)
            B.tube([(x, n, z0 + 0.45), (x2, n2, z0 + 0.45)], 0.035, 'metal', d2, seg=5)
        revolve(B, c, [(r * 0.45, z0), (r * 0.45, z1)], 'metal', '#1d1614', 8, False, rot)

    z = ridge - 1.4
    rv([(1.55, z), (1.5, z + 2.1), (1.75, z + 2.25), (1.75, z + 2.4), (1.25, z + 2.55)])
    z += 2.55
    lantern(z, z + 2.3, 1.15, 0.2)
    z += 2.3
    rv([(1.3, z), (1.55, z + 0.15), (1.55, z + 0.3), (1.0, z + 0.5), (1.18, z + 0.9), (1.02, z + 1.35),
        (0.6, z + 1.65), (0.8, z + 1.75)], d, 8, False)
    z += 1.75
    lantern(z, z + 1.75, 0.72, 0.13)
    z += 1.75
    rv([(0.85, z), (1.0, z + 0.14), (1.0, z + 0.24), (0.55, z + 0.4), (0.68, z + 0.75), (0.45, z + 1.15),
        (0.24, z + 1.35)], d)
    z += 1.35
    rv([(0.27, z), (0.36, z + 0.25), (0.22, z + 0.5), (0.2, z + 0.7), (0.035, z + 3.7)], COPPER)
    z += 3.7
    rv([(0.03, z), (0.16, z + 0.14), (0.03, z + 0.3)], '#c9a54a', 10, True, 'gold')
    U.cross(B, (c[0], c[1], z + 0.28), 1.0, 0.55, '#2b2a28', ANG + math.pi / 2, 0.05)


def bell_tower(B):
    pts = lib.ccw(lib.osm_ways()[292470318]['pts'])
    r = lib.Rect.fit(pts)
    g = lib.ground_avg(pts)
    cor = r.corners()
    top = g + 10.3
    for i in range(4):
        a, b = cor[i], cor[(i + 1) % 4]
        W = Wall(a, b)
        ops = [dict(shape='arch', u=W.L / 2, z=g + 7.0, w=1.35, h=2.35, depth=0.45, kind='niche', surround=PL2,
                    sw=0.18)]
        if i == 0:
            ops.append(dict(shape='seg', u=W.L / 2, z=g + 0.15, w=1.2, h=2.4, depth=0.25, kind='door', leaf='#5a3a24',
                            surround=PL2, leaves=1))
        facade(B, a, b, g - 1, top, 'plaster', '#eeeade', ops, ground=g, dirt=0.4, maxe=1.3)
        # louvres in the belfry openings
        for k in range(9):
            z = g + 7.1 + k * 0.19
            W.fbox(B, W.L / 2 - 0.62, W.L / 2 + 0.62, z, z + 0.04, -0.45, -0.3, 'wood_planks', '#4a3628')
        W.fbox(B, -0.04, W.L + 0.04, g - 1, g + 1.0, 0, 0.1, 'plaster', '#d8d2c0')
        for u in (0.3, W.L - 0.3):
            W.fbox(B, u - 0.3, u + 0.3, g + 1.0, g + 5.6, 0, 0.09, 'paint', PL2)
            W.fbox(B, u - 0.3, u + 0.3, g + 6.3, g + 9.6, 0, 0.09, 'paint', PL2)
        cs(a, b, 0.2, g - 1, top)
    ring = [(p[0], p[1]) for p in cor]
    sweep(B, ring, g + 5.6, cornice_prof(0.6, 0.35), 'paint', PL2, closed=True)
    sweep(B, ring, g + 9.6, cornice_prof(0.75, 0.55), 'paint', PL2, closed=True)
    c = (r.cx, r.cn)
    half = max(r.hu, r.hv)
    d = '#46302a'
    rot = r.ang + math.pi / 4
    k = math.sqrt(2)
    z = top + 0.05
    # bell-shaped four sided roof
    revolve(B, c, [((half + 0.55) * k, z), ((half + 0.15) * k, z + 0.3), (half * 0.86 * k, z + 0.9),
                   (half * 0.74 * k, z + 1.5), (half * 0.55 * k, z + 1.95), (1.25 * k, z + 2.15)],
            'metal', d, 4, False, rot)
    z += 2.15
    r8 = r.ang + math.pi / 8
    revolve(B, c, [(1.25, z), (1.2, z + 1.2), (1.45, z + 1.35), (1.45, z + 1.48), (0.9, z + 1.65),
                   (1.25, z + 2.1), (1.2, z + 2.5), (0.7, z + 3.0), (0.25, z + 3.3), (0.18, z + 3.55)],
            'metal', d, 8, False, r8)
    revolve(B, c, [(0.17, z + 3.55), (0.3, z + 3.8), (0.16, z + 4.05)], 'gold', '#b8963e', 10)
    U.cross(B, (c[0], c[1], z + 4.0), 1.1, 0.6, '#2b2a28', r.ang, 0.06)
    for k2 in range(4):
        a = r8 + math.pi / 8 + k2 * math.pi / 2
        x, n = c[0] + 1.2 * math.cos(a), c[1] + 1.2 * math.sin(a)
        B.box(x, n, z + 0.2, z + 1.0, 0.08, 0.5, 'paint', '#171312', a)


def wrought_gate(B, p, along, width, z0, h=2.4, open_ang=1.15, inward=(0, 1)):
    ax = Vector((along[0], along[1], 0)).normalized()
    inn = Vector((inward[0], inward[1], 0)).normalized()
    P = Vector((p[0], p[1], 0))
    for sg in (-1, 1):
        hinge = P + ax * (sg * width / 2)
        d = (-ax * sg) * math.cos(open_ang) + inn * math.sin(open_ang)
        w = width / 2 - 0.05
        up = lambda u, z: hinge + d * u + Vector((0, 0, z0 + z))
        for z in (0.12, 1.0, h - 0.45):
            B.beam(up(0, z), up(w, z), 0.04, 0.05, 'metal', '#1e1d1c')
        nb = int(w / 0.14)
        for i in range(nb + 1):
            u = w * i / nb
            top = h - 0.35 + 0.35 * math.sin(math.pi / 2 * (u / w))
            B.tube([up(u, 0.1), up(u, top)], 0.012, 'metal', '#1e1d1c', seg=4, caps=False)
            B.tube([up(u, top), up(u, top + 0.1)], 0.022, 'metal', '#1e1d1c', seg=4, radii=[0.022, 0.001])


_HB = None


def game_ground(x, n):
    """height of the terrain that the game renders (differs slightly from the DTM)"""
    global _HB
    if _HB is None:
        _HB = np.fromfile(os.path.join(lib.ROOT, 'game/world/height.bin'), '<u2').reshape(1801, 1801) / 1000 - 10
    fx, fy = x + 900, 900 - n
    j, i = int(fx), int(fy)
    tx, ty = fx - j, fy - i
    q = _HB[i:i + 2, j:j + 2]
    return float((q[0, 0] * (1 - tx) + q[0, 1] * tx) * (1 - ty) + (q[1, 0] * (1 - tx) + q[1, 1] * tx) * ty)


_STAINED = [0]


def stain(B):
    """damp patches, rain streaks under the coping and splash dirt on the faces added since the last call"""
    base_i = _STAINED[0]
    for vi in range(base_i, len(B.v)):
        p = B.v[vi]
        blot = noise.noise(Vector((p.x * 0.9, p.y * 0.9, p.z * 1.3)))
        streak = max(0.0, noise.noise(Vector((p.x * 4.1, p.y * 4.1, p.z * 0.35)))) * 0.65
        h = p.z - game_ground(p.x, p.y)
        damp = max(0.0, 1 - h / (0.9 + 0.35 * blot)) * 0.55
        t = 1 - max(0.0, blot - 0.05) * 0.8 - streak * min(1.0, max(0.0, h - 0.8)) - damp
        r, g_, b_ = B.col[vi]
        B.col[vi] = (r * t, g_ * t * (0.995 - damp * 0.02), b_ * t * (0.97 - damp * 0.06))
    _STAINED[0] = len(B.v)


def limestone_foot(B, p, q, nrm):
    """stone plinth on both sides, top following the ground, bottom at least 40 cm below it"""
    for sg, off in ((1, 0.0), (-1, -0.45)):
        a, b = p + nrm * off, q + nrm * off
        o = nrm * (sg * 0.06)
        h0, h1 = game_ground(*(a + o)), game_ground(*(b + o))
        z0 = min(h0, h1) - 0.55
        lo = [(a.x + o.x, a.y + o.y, z0), (b.x + o.x, b.y + o.y, z0), (b.x + o.x, b.y + o.y, h1 + 0.46),
              (a.x + o.x, a.y + o.y, h0 + 0.46)]
        top = [(a.x + o.x, a.y + o.y, h0 + 0.46), (b.x + o.x, b.y + o.y, h1 + 0.46), (b.x, b.y, h1 + 0.52),
               (a.x, a.y, h0 + 0.52)]
        for f in (lo, top):
            B.face(f if sg > 0 else f[::-1], 'stone_blocks', '#d9d3c4')
    _STAINED[0] = len(B.v)


def cracks(B, p, q, nrm, top):
    """a few hairline cracks and patches of fallen render on the street side of one wall piece"""
    rnd = random.Random(int(p.x * 71 + p.y * 313))
    L_ = (q - p).length
    if L_ < 0.8 or rnd.random() > 0.6:
        return
    W = Wall(tuple(p), tuple(q))
    u = rnd.uniform(0.2, L_ - 0.3)
    z0 = game_ground(*(p.lerp(q, u / L_) + nrm * 0.1)) + 0.5
    up = rnd.random() < 0.6
    z = z0 if up else top - 0.08
    pts = [(u, z)]
    for _ in range(rnd.randrange(5, 11)):
        u = min(L_ - 0.05, max(0.05, u + rnd.uniform(-0.09, 0.11)))
        z = z + (1 if up else -1) * rnd.uniform(0.07, 0.17)
        if not z0 <= z <= top - 0.06:
            break
        pts.append((u, z))
    for i, ((ua, za), (ub, zb)) in enumerate(zip(pts, pts[1:])):
        w = 0.008 * (1 - i / len(pts)) + 0.003
        B.face((W(ua - w, za, 0.012), W(ua + w, za, 0.012), W(ub + w * 0.8, zb, 0.012), W(ub - w * 0.8, zb, 0.012))
               if zb > za else
               (W(ub - w * 0.8, zb, 0.012), W(ub + w * 0.8, zb, 0.012), W(ua + w, za, 0.012), W(ua - w, za, 0.012)),
               'paint', '#8d8578')
    if rnd.random() < 0.45:      # fallen render showing brick
        uc, rr = rnd.uniform(0.35, L_ - 0.35), rnd.uniform(0.07, 0.17)
        zc = game_ground(*(p.lerp(q, uc / L_) + nrm * 0.1)) + 0.62 + rr * 0.4
        ring_ = [(uc + math.cos(k * math.pi / 5) * rr * rnd.uniform(0.6, 1.4),
                  max(zc - 0.16, zc + math.sin(k * math.pi / 5) * rr * 0.6 * rnd.uniform(0.5, 1.3))) for k in range(10)]
        B.face([W(a_, b_, 0.012) for a_, b_ in ring_], 'brick_red', '#c9a593')


def precinct(B):
    poly = lib.ccw(lib.osm_ways()[292470315]['pts'])
    gates = [((-85.9, 171.3), 4.4), ((-121.0, 150.6), 3.2)]
    n = len(poly)
    for i in range(n):
        a, b = Vector(poly[i]), Vector(poly[(i + 1) % n])
        e = b - a
        Ld = e.length
        d = e / Ld
        iv = [(0.0, Ld)]
        for gp, gw in gates:
            g = Vector(gp) - a
            u = g.dot(d)
            if -gw / 2 < u < Ld + gw / 2 and abs(g.x * d.y - g.y * d.x) < 1.2:
                out = []
                for s0, s1 in iv:
                    if u - gw / 2 > s0:
                        out.append((s0, min(s1, u - gw / 2)))
                    if u + gw / 2 < s1:
                        out.append((max(s0, u + gw / 2), s1))
                iv = out
        nrm = Vector((d.y, -d.x))
        for s0, s1 in iv:
            m2 = max(1, int(math.ceil((s1 - s0) / 3.2)))     # colliders keep the coarser pieces
            for k in range(m2):
                p, q = a + d * (s0 + (s1 - s0) * k / m2), a + d * (s0 + (s1 - s0) * (k + 1) / m2)
                g0, g1 = lib.ground(*(p + nrm * 0.4)), lib.ground(*(q + nrm * 0.4))
                gi = max(lib.ground(*(p - nrm * 0.4)), lib.ground(*(q - nrm * 0.4)))
                cs(tuple(p - nrm * 0.22), tuple(q - nrm * 0.22), 0.28, min(g0, g1) - 0.5,
                   max(max(g0, g1) + 1.9, gi + 1.35) + 0.3)
            m = max(1, int(math.ceil((s1 - s0) / 1.6)))
            for k in range(m):
                u0, u1 = s0 + (s1 - s0) * k / m, s0 + (s1 - s0) * (k + 1) / m
                p, q = a + d * u0, a + d * u1
                g0, g1 = lib.ground(*(p + nrm * 0.4)), lib.ground(*(q + nrm * 0.4))
                gi = max(lib.ground(*(p - nrm * 0.4)), lib.ground(*(q - nrm * 0.4)))
                top = max(max(g0, g1) + 1.9, gi + 1.35)
                _STAINED[0] = len(B.v)
                facade(B, tuple(p), tuple(q), min(g0, g1, gi) - 0.6, top, 'plaster', '#fffcf4',
                           ground=min(g0, g1) + 0.3, dirt=0.3, thick=0.45, maxe=0.65)
                stain(B)
                limestone_foot(B, p, q, nrm)
                cracks(B, p, q, nrm, top)
                pt, qt = p - nrm * 0.22, q - nrm * 0.22
                for sg in (1, -1):
                    c0, c1 = pt + nrm * (sg * 0.36), qt + nrm * (sg * 0.36)
                    f = [(c0.x, c0.y, top), (c1.x, c1.y, top), (qt.x, qt.y, top + 0.2), (pt.x, pt.y, top + 0.2)]
                    if sg < 0:
                        f = [f[1], f[0], f[3], f[2]]
                    B.face(f, 'roof_tile_old', '#8a5446')
                    e = [(c0.x, c0.y, top - 0.06), (c1.x, c1.y, top - 0.06), (c1.x, c1.y, top), (c0.x, c0.y, top)]
                    B.face(e if sg > 0 else e[::-1], 'paint', '#6b3a2e')
                    i0, i1 = pt + nrm * (sg * 0.22), qt + nrm * (sg * 0.22)
                    u = [(i0.x, i0.y, top - 0.06), (i1.x, i1.y, top - 0.06), (c1.x, c1.y, top - 0.06),
                         (c0.x, c0.y, top - 0.06)]
                    B.face(u if sg > 0 else u[::-1], 'paint', '#7a5a48')
                B.tube([(pt.x, pt.y, top + 0.2), (qt.x, qt.y, top + 0.2)], 0.065, 'roof_tile_old', '#7a3f34', seg=8)
                for c, sg in ((pt, -1), (qt, 1)):
                    f = ((c + nrm * 0.36).to_3d() + Vector((0, 0, top)), (c - nrm * 0.36).to_3d() +
                         Vector((0, 0, top)), c.to_3d() + Vector((0, 0, top + 0.2)))
                    B.face(f[::sg], 'plaster', '#fffcf4')
        # corner post
        g = lib.ground(*a)
        ang = math.atan2(d.y, d.x)
        if any((Vector(gp) - a).length < 2.8 for gp, _ in gates):
            continue
        B.box(a.x, a.y, g - 0.8, g + 2.35, 0.65, 0.65, 'paint', '#eae8e0', ang, 0.02)
        B.box(a.x, a.y, g + 2.35, g + 2.5, 0.8, 0.8, 'roof_tile_old', '#7a3f34', ang, 0.03)
    # gates with stone piers
    for gp, gw, outd in ((gates[0][0], gates[0][1], (0.957, -0.29)), (gates[1][0], gates[1][1], (-0.449, -0.894))):
        o = Vector(outd).normalized()
        al = Vector((-o.y, o.x))
        g = lib.ground(*gp)
        ang = math.atan2(al.y, al.x)
        for sg in (-1, 1):
            p = Vector(gp) + al * (sg * (gw / 2 + 0.3))
            B.box(p.x, p.y, g - 1.5, g + 2.75, 0.75, 0.75, 'paint', PL2, ang, 0.03)
            B.box(p.x, p.y, g + 2.75, g + 2.95, 1.0, 1.0, 'paint', PL2, ang, 0.05)
            revolve(B, tuple(p), [(0.3, g + 2.95), (0.1, g + 3.2), (0.22, g + 3.42), (0.0, g + 3.65)],
                    'stone_blocks', '#c8c2b4', 8)
            cc(tuple(p), 0.45, g - 1, g + 3)
        wrought_gate(B, gp, al, gw, g + 0.05, inward=-o)
        # steps with balusters down to the street
        east = gw > 4
        top_land, run = (4.0, 5.0) if east else (2.6, 2.4)
        foot = Vector(gp) + o * (top_land + run)
        low = lib.ground(*foot)
        drop = g - low
        if drop > 0.35:
            sw = 4.8 if east else gw
            nst = max(2, int(round((drop + 0.02) / 0.14)))
            U.stairs(B, tuple(foot), tuple(-o), sw, low, g + 0.02, nst, run / nst, 'stone_blocks', '#d6d1c4')
            land = Vector(gp) + o * (top_land / 2)
            B.box(land.x, land.y, low - 0.5, g + 0.02, top_land, sw, 'stone_blocks', '#cbc5b8',
                  math.atan2(o.y, o.x), 0.02)
            in0, lt = Vector(gp) - o * 0.6, Vector(gp) + o * top_land
            U.ramp([(in0.x, in0.y, g + 0.04), (lt.x, lt.y, g + 0.02),
                    (foot.x, foot.y, low + 0.5 * (g + 0.02 - low) / nst)], sw)
            for sg in (-1, 1):
                e = al * (sg * (sw / 2 + 0.18))
                p0 = Vector(gp) + o * 0.4 + e
                p1 = Vector(gp) + o * top_land + e
                p2 = foot + e
                for q0, q1, h0, h1 in ((p0, p1, g, g), (p1, p2, g, low + 0.15)):
                    seg_len = (q1 - q0).length
                    nb = max(2, int(seg_len / 0.3))
                    dv = Vector((q1.x - q0.x, q1.y - q0.y, h1 - h0))
                    s0 = Vector((q0.x, q0.y, h0))
                    B.beam(s0 + Vector((0, 0, 0.1)), s0 + dv + Vector((0, 0, 0.1)), 0.32, 0.22, 'stone_blocks', '#d3cdbf')
                    B.beam(s0 + Vector((0, 0, 0.92)), s0 + dv + Vector((0, 0, 0.92)), 0.3, 0.14, 'stone_blocks', '#d8d2c4')
                    for k in range(nb):
                        c = s0 + dv * ((k + 0.5) / nb)
                        revolve(B, (c.x, c.y), [(0.065, c.z + 0.2), (0.045, c.z + 0.3), (0.095, c.z + 0.48),
                                                (0.04, c.z + 0.72), (0.065, c.z + 0.86)], 'stone_blocks', '#d8d2c4', 8)
                    cs(tuple(q0), tuple(q1), 0.18, low - 0.5, g + 1.0)
                for q, h in ((p1, g), (p2, low + 0.1)):
                    B.box(q.x, q.y, h - 0.4, h + 1.15, 0.42, 0.42, 'stone_blocks', '#cdc7b9', ang, 0.04)
                    B.box(q.x, q.y, h + 1.15, h + 1.28, 0.52, 0.52, 'stone_blocks', '#d8d2c4', ang, 0.04)


def statues(B):
    # St Florian on a stone pedestal
    x, n = -76.2, 175.4      # OSM node
    g = lib.ground(x, n)
    face = math.atan2(-0.29, 0.957)
    for w, h0, h1 in ((1.3, -0.4, 0.3), (1.0, 0.3, 0.55), (0.66, 0.55, 2.0), (0.9, 2.0, 2.2), (0.62, 2.2, 2.4)):
        B.box(x, n, g + h0, g + h1, w, w, 'stone_blocks', '#c4bdac', face, 0.035)
    figure(B, x, n, g + 2.4, face, '#7d8a78', 1.45, flag=True)
    cc((x, n), 0.6, g, g + 4)
    # white memorial column on its stepped terrace right of the east stair
    o = Vector((0.957, -0.29)).normalized()
    al = Vector((-o.y, o.x))
    gate = Vector((-85.9, 171.3))
    x, n = gate + o * 3.3 + al * 6.3
    g = lib.ground(x, n)
    ta = math.atan2(o.y, o.x)
    for w, d, h1, col, mat in ((3.8, 3.8, 0.12, '#d9d6cd', 'stone_blocks'), (3.3, 3.3, 0.17, '#fbfaf6', 'concrete'),
                               (2.2, 2.2, 0.36, '#f4f2ea', 'concrete')):
        B.box(x, n, g - 0.7, g + h1, w, d, mat, col, ta, 0.03)
    for sg in (-1, 1):
        for q, w, d in ((Vector((x, n)) + al * (sg * 1.85), 3.9, 0.2), (Vector((x, n)) + o * (sg * 1.85), 0.2, 3.9)):
            B.box(q.x, q.y, g - 0.7, g + 0.3, w, d, 'stone_blocks', '#c9c5ba', ta, 0.04)
    B.box(x, n, g + 0.36, g + 0.6, 1.3, 1.3, 'plaster', '#f6f4ec', ta, 0.04)
    B.box(x, n, g + 0.6, g + 1.3, 0.8, 0.8, 'plaster', '#fbfaf4', ta, 0.03)
    B.box(x, n, g + 1.3, g + 1.45, 0.98, 0.98, 'plaster', '#ffffff', ta, 0.03)
    face = ta
    revolve(B, (x, n), [(0.25, g + 1.45), (0.2, g + 3.6), (0.3, g + 3.7), (0.3, g + 3.82)], 'plaster', '#f0ede4', 14)
    U.cross(B, (x, n, g + 3.82), 0.75, 0.45, '#4a4640', face + math.pi / 2, 0.06)
    for k in range(7):
        a = k * 0.9
        px, pn = x + 0.68 * math.cos(a), n + 0.68 * math.sin(a)
        revolve(B, (px, pn), [(0.06, g + 0.35), (0.07, g + 0.48), (0.03, g + 0.53)],
                'glass_lit' if k % 2 else 'paint', '#c8402c', 8)
    cc((x, n), 0.9, g, g + 3.8)
    # wooden mission cross
    x, n = L(3.0, 12.5)
    g = lib.ground(x, n)
    B.box(x, n, g - 0.3, g + 5.2, 0.2, 0.2, 'wood_planks', '#6e4c30', ANG, 0.02)
    B.box(x, n, g + 3.9, g + 4.1, 0.2, 1.7, 'wood_planks', '#6e4c30', ANG, 0.02)
    cc((x, n), 0.2, g, g + 5)


def hedge_run(B, p, q, hh):
    """clipped box hedge: lumpy rounded section in leaf texture with loose leaves on the surface"""
    d = q - p
    L_ = d.length
    d = d / L_
    s = Vector((-d.y, d.x))
    m = max(1, int(L_ / 0.19))
    rnd = random.Random(int(p.x * 131 + p.y * 977 + hh * 100))
    prof = [(-0.21, -0.12), (-0.235, 0.5), (-0.17, 0.92), (-0.04, 1.03), (0.1, 0.98), (0.215, 0.82), (0.23, 0.42),
            (0.21, -0.12)]
    rings = []
    for k in range(m + 1):
        c = p + d * (L_ * k / m)
        g = game_ground(*c)
        ring_ = []
        for j, (w, z) in enumerate(prof):
            v = Vector((c.x + s.x * w, c.y + s.y * w, g + z * hh))
            if 0 < j < len(prof) - 1:
                v += Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))) * 0.028
            ring_.append(v)
        rings.append(ring_)
    base = lib.lin('#9cf8bc')

    def shade_at(v):     # smooth mottling shared by neighbouring faces
        t = 1 + 0.45 * noise.noise(v * 3.1) - 0.25 * (noise.noise(v * 1.1 + Vector((7, 3, 1))) > 0.3)
        return tuple(min(1.0, x * t) for x in base)
    for k in range(m):
        for j in range(len(prof) - 1):
            q_ = (rings[k][j], rings[k + 1][j], rings[k + 1][j + 1], rings[k][j + 1])[::-1]
            B.face(q_, 'g_grass', cols=[shade_at(v) for v in q_])
    B.face(rings[0], 'g_grass', '#9cf8bc')
    B.face(rings[-1][::-1], 'g_grass', '#9cf8bc')
    for _ in range(int(L_ * 30)):
        k, j = rnd.randrange(m), rnd.randrange(1, len(prof) - 2)
        a, b = rings[k][j].lerp(rings[k + 1][j], rnd.random()), rings[k][j + 1].lerp(rings[k + 1][j + 1], rnd.random())
        c = a.lerp(b, rnd.random())
        g = game_ground(c.x, c.y)
        axis = p + d * max(0.0, min(L_, (Vector((c.x, c.y)) - p).dot(d)))
        out = (c - Vector((axis.x, axis.y, g + hh * 0.5))).normalized()
        t = out.orthogonal().normalized()
        t.rotate(Matrix.Rotation(rnd.uniform(0, 6.28), 3, out))
        u = out.cross(t)
        c = c + out * 0.022
        tip = c + t * 0.055 + out * 0.032
        col = ('#578f39', '#6aaa45', '#467a30', '#7dbc52')[rnd.randrange(4)]
        tri = (c - u * 0.026, tip, c + u * 0.026)
        if (tri[1] - tri[0]).cross(tri[2] - tri[0]).dot(out) < 0:
            tri = tri[::-1]
        B.face(tri, 'paint', col)


def east_yard(B):
    """clipped box hedges in rectangular quarters in front of the east precinct wall"""
    o = Vector((0.957, -0.29)).normalized()
    al = Vector((-o.y, o.x))
    gate = Vector((-85.9, 171.3))
    ang = math.atan2(al.y, al.x)
    for a0, a1 in ((-9.2, -3.8), (-15.6, -10.2), (-22.0, -16.6), (9.3, 15.0), (16.0, 21.7)):
        c = [gate + o * 1.0 + al * a0, gate + o * 1.0 + al * a1, gate + o * 5.0 + al * a1, gate + o * 5.0 + al * a0]
        mid = [gate + o * 2.9 + al * ((a0 + a1) / 2 - 1.2), gate + o * 2.9 + al * ((a0 + a1) / 2 + 1.2)]
        for p, q, hh in [(c[i], c[(i + 1) % 4], 0.56) for i in range(4)] + [(mid[0], mid[1], 0.4)]:
            hedge_run(B, p, q, hh)
            cs(tuple(p), tuple(q), 0.22, lib.ground(*p) - 0.3, lib.ground(*p) + hh)


def figure(B, x, n, z, face, col, h, flag=False):
    """simple draped standing figure"""
    k = h / 1.75
    revolve(B, (x, n), [(0.3 * k, z), (0.27 * k, z + 0.4 * k), (0.2 * k, z + 0.85 * k), (0.23 * k, z + 1.2 * k),
                        (0.27 * k, z + 1.4 * k), (0.09 * k, z + 1.5 * k)], 'metal', col, 12)
    revolve(B, (x, n), [(0.07 * k, z + 1.48 * k), (0.13 * k, z + 1.62 * k), (0.11 * k, z + 1.73 * k),
                        (0.02, z + 1.8 * k)], 'metal', col, 10)
    revolve(B, (x, n), [(0.15 * k, z + 1.68 * k), (0.12 * k, z + 1.78 * k), (0.02, z + 1.86 * k)], 'metal', col, 10)
    f = Vector((math.cos(face), math.sin(face), 0))
    s = Vector((-f.y, f.x, 0))
    c = Vector((x, n, z))
    for sg in (-1, 1):
        sh = c + s * (sg * 0.24 * k) + Vector((0, 0, 1.36 * k))
        el = sh + s * (sg * 0.14 * k) + Vector((0, 0, -0.28 * k))
        hand = el + f * (0.24 * k) + Vector((0, 0, 0.05 * k))
        B.tube([sh, el, hand], 0.055 * k, 'metal', col, seg=6)
    cape = [c - f * 0.2 * k + s * a * k + Vector((0, 0, zz * k)) for a, zz in
            ((-0.26, 1.42), (0.26, 1.42), (0.36, 0.25), (-0.36, 0.25))]
    B.face(cape, 'metal', lib.shade(col, 0.85))
    if flag:
        p = c - s * 0.42 * k + f * 0.15 * k
        B.tube([p + Vector((0, 0, 0.1)), p + Vector((0, 0, 2.35 * k))], 0.022, 'metal', '#3a3a34', seg=6)
        q = p + Vector((0, 0, 2.3 * k))
        B.face((q, q - s * 0.55 * k + Vector((0, 0, -0.05)), q - s * 0.45 * k + Vector((0, 0, -0.4 * k)),
                q + Vector((0, 0, -0.45 * k))), 'metal', '#8a3a34')


def house(B, wid, wall_col, roof_col, eave, rise, roof='roof_metal', hip=False, plinth='#8a6a5a', mat='plaster',
          chim=True, step=2.6, frame='#e9e6dd', storeys=1, door_edge=None, lit=False):
    """simple detached house on an OSM footprint"""
    pts = lib.ccw(lib.osm_ways()[wid]['pts'])
    r = lib.Rect.fit(pts)
    g = lib.ground_avg(pts)
    gmin = lib.ground_min(pts)
    top = g + eave
    n = len(pts)
    longest = door_edge if door_edge is not None else max(range(n), key=lambda i: math.dist(pts[i], pts[(i + 1) % n]))
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        W = Wall(a, b)
        ops = []
        if W.L > 2.2:
            m = max(1, int(W.L / step))
            for k in range(m):
                u = W.L * (k + 0.5) / m
                for st in range(storeys):
                    z = g + 1.0 + st * 2.95
                    if i == longest and st == 0 and k == m // 2:
                        ops.append(dict(u=u, z=g + 0.2, w=1.15, h=2.25, kind='door', leaf='#6e4a2c', surround=PL2))
                    else:
                        ops.append(dict(u=u, z=z, w=1.05, h=1.4, surround=PL2 if mat == 'plaster' else None,
                                        curtain=(k + st) % 2 == 0, frame=frame, transom=0.3))
        facade(B, a, b, gmin - 1, top, mat, wall_col, ops, ground=g, dirt=0.35, maxe=2.0)
        W.fbox(B, -0.03, W.L + 0.03, gmin - 1, g + 0.55, 0, 0.05, 'plaster_worn', plinth)
        cs(a, b, 0.2, gmin - 1, top)
    if hip:
        lib.hip_roof(B, r, top, rise, 0.55, roof, roof_col, '#d9d0bc', 0.12, '#4a342c')
    else:
        lib.gable_roof(B, r, top, rise, 0.45, 0.3, roof, roof_col, '#8a6a50', 0.1, mat, wall_col, '#4a342c',
                       gable_openings=([lib.win(r.hv - 0.4, top + 0.3, 0.8, 0.9)],) * 2)
    if chim:
        for k in (-0.4, 0.45):
            x, nn = r.pt(r.hu * k, r.hv * 0.18)
            lib.chimney(B, x, nn, top, top + rise + 0.55, 0.55, 0.4, 'brick_red', None, r.ang)


def build():
    _STAINED[0] = 0
    out = []
    B = lib.Builder()
    front(B)
    side_wall(B, True)
    side_wall(B, False)
    porch(B, True)
    porch(B, False)
    high_parts(B)
    apse(B)
    signature_turret(B)
    cp([L(12.5, TE), L(12.5, 12.2), L(18, 12.2), L(18, TE)], H(-1), H(4))
    out.append(B.to_object('lm_church'))
    B = lib.Builder()
    bell_tower(B)
    precinct(B)
    statues(B)
    east_yard(B)
    out.append(B.to_object('lm_church_yard'))
    B = lib.Builder()
    house(B, 292470316, '#e8e4d8', '#8a3b34', 3.8, 3.4, 'roof_metal', plinth='#7e5a48', step=2.6)
    house(B, 1319102368, '#e4ddca', '#6f4a3c', 4.4, 3.4, 'roof_tile_old', hip=True, plinth='#b7ae9c',
          mat='plaster_worn', step=3.0, frame='#5a3a28')
    house(B, 292470317, '#eeece6', '#6f2a2e', 6.0, 3.4, 'roof_tile', hip=True, plinth='#8a8580', storeys=2, step=3.2,
          frame='#5a3a28')
    # rounded balcony of the villa north of the church
    pts = lib.ccw(lib.osm_ways()[292470317]['pts'])
    r = lib.Rect.fit(pts)
    g = lib.ground_avg(pts)
    cx, cn = r.pt(r.hu * 0.45, -r.hv)
    a0 = r.ang - math.pi
    arc = [(cx + 1.8 * math.cos(a0 + math.pi * i / 10), cn + 1.8 * math.sin(a0 + math.pi * i / 10))
           for i in range(11)]
    B.prism(arc, g + 2.85, g + 3.05, 'concrete', '#d8d4ca', bottom=True)
    lib.balustrade(B, [(p[0], p[1], g + 3.05) for p in arc], 1.0, '#3a3432', 0.14)
    out.append(B.to_object('lm_church_houses'))
    return out

"""Frontages around the Rynek (OSM footprints, heights from LiDAR)."""
import math
import sys
import numpy as np
from mathutils import Vector
import lib
import landmarks_util as U
from landmarks_util import Wall, facade, sweep, cp, cs

CENTER = Vector((55.0, 182.0))
_W = None
_DSM = None


def ways():
    global _W, _DSM
    if _W is None:
        _W = lib.osm_ways()
        _DSM = (np.load(lib.ROOT + '/data/build/nmpt.npy'), np.load(lib.ROOT + '/data/build/dtm.npy'))
    return _W


def inside(p, poly):
    c = False
    for i in range(len(poly)):
        a, b = poly[i], poly[i - 1]
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            c = not c
    return c


def heights(poly):
    ways()
    d, t = _DSM
    xs, ns = [p[0] for p in poly], [p[1] for p in poly]
    v = []
    for x in np.arange(min(xs), max(xs), 0.8):
        for n in np.arange(min(ns), max(ns), 0.8):
            if inside((x, n), poly):
                i, j = int(round(900 - n)), int(round(x + 900))
                v.append(d[i, j] - t[i, j])
    return np.percentile(v, [10, 50, 95]) if v else (3.5, 4.5, 6.0)


def S(c, roof='#8a3a32', m='roof_tile', **kw):
    d = dict(c=c, roof=roof, m=m)
    d.update(kw)
    return d


RED, BRICK, BORD, GRAPH, BROWN, ETER, RUST, GREEN, BLUE, ORNG = (
    '#9c3b33', '#b05a3c', '#6f2a2e', '#4a4c50', '#5c4036', '#8f8c86', '#8a4b30', '#4f7a5a', '#4f7fb8', '#c4673a')

SPEC = {
    # north-west side, south -> north
    359226874: S('#dcc57e', ETER, 'roof_metal', eave=6.0, shop=('SKLEP ODZIEŻOWY', '#6e2b2c', '#f2ead8')),
    1111710923: S('#b9b4aa', ETER, 'roof_corrugated', eave=3.4, mat='plaster_worn'),
    359226902: S('#c3beb2', GRAPH, 'roof_metal', eave=3.6),
    359226906: S('#eceae3', RED, 'roof_metal', eave=6.4, balcony=True, frame='#5a3822', storeys=2),
    359226851: S('#eadfc0', RED, eave=3.5, dormers=1, frame='#7a4a2a'),
    359226908: S('#e6d5b0', BRICK, eave=3.6),
    359226827: S('#e8c9a0', RED, 'roof_metal', eave=5.6, dormers=2, pv=True),
    1227566052: S('#e9e6dc', ETER, 'roof_corrugated', eave=3.3, shop=('PIZZERIA', '#a82a22', '#fbf3df'),
                  awning='#8c2a24'),
    359226828: S('#e3a56a', BROWN, 'roof_metal', eave=3.4),
    359226848: S('#e9e4d6', BLUE, 'roof_metal', eave=3.4, shop=('FRYZJER', '#2f5a86', '#ffffff')),
    359226903: S('#d9a69a', ORNG, eave=3.4),
    292470321: S('#e3c36e', RED, eave=3.7, shop=('WARZYWA I OWOCE', '#3f6f34', '#f4efdc')),
    359226838: S('#ecebe6', BORD, 'roof_metal', eave=5.8, shop=('DELIKATESY', '#2f7a3e', '#ffffff'), dormers=1),
    359226823: S('#ecebe6', BORD, 'roof_metal', eave=4.6, shop=('DELIKATESY CENTRUM', '#f7faf5', '#12652c'),
                 sign=dict(h=0.85, w=0.96, stripe='#1d8a3c')),
    1111710932: S('#b9b4aa', ETER, 'roof_corrugated', eave=2.4),
    359226855: S('#e8dfc6', RED, 'roof_metal', eave=5.0),
    # north-east side
    428443467: S('#d9b044', '#a84a3a', 'roof_metal', eave=5.6, dormers=2, pv=True,
                 shop=('SKLEP SPOŻYWCZY', '#2a4c92', '#ffd94a')),
    428443867: S('#d9b044', '#a84a3a', 'roof_metal', eave=5.4, dormers=3, pv=True,
                 shop=('LEWIATAN', '#f6f0d8', '#0d469e'),
                 sign=dict(h=0.85, w=0.9)),
    428443428: S('#ecebe6', RED, eave=3.8, shop=('APTEKA', '#ecebe6', '#1f7a43'), dormers=1),
    1111710928: S('#e8dfc6', RED, 'roof_metal', eave=3.6, shop=('DELIKATESY', '#b0262c', '#ffffff')),
    428443361: S('#e3c36e', BRICK, eave=5.4, pv=True),
    428443665: S('#d99a78', RED, 'roof_metal', eave=3.5),
    428443603: S('#ecebe6', GRAPH, 'roof_metal', eave=6.2, balcony=True, frame='#e8e6df', storeys=2),
    428444293: S('#eeece5', GRAPH, 'roof_metal', eave=3.6, door='#5a3822', stairs=True),
    428444051: S('#e3c36e', RED, eave=5.2, shop=('SKLEP SPOŻYWCZY', '#d8602a', '#ffffff')),
    428443510: S('#e8dfc6', RED, eave=5.2, shop=('BANK SPÓŁDZIELCZY', '#1f5a3a', '#ffffff')),
    428443694: S('#d8d2c2', RED, eave=3.0),
    292470319: S('#e8dfc6', BROWN, 'roof_metal', eave=5.6, storeys=2),
    428444099: S('#e8d49a', GREEN, 'roof_metal', eave=3.5, hip=True),
    428443263: S('#e6d9b4', GREEN, 'roof_metal', eave=3.5, shop=('KWIACIARNIA', '#4f7a5a', '#f6f1e2')),
    428444083: S('#d8d4c8', BORD, 'roof_metal', eave=3.5),
    428443254: S('#e8dfc6', GRAPH, 'roof_metal', eave=3.5, shop=('PIEKARNIA', '#8a5a2a', '#fbe9bc')),
    428443532: S('#b9b4aa', GRAPH, 'roof_corrugated', eave=3.4, mat='plaster_worn'),
    428444041: S('#eadfc0', GRAPH, 'roof_metal', eave=3.4),
    428443499: S('#e9e6dc', ETER, 'roof_corrugated', eave=3.2, shop=('KEBAB', '#c4232e', '#ffe28a')),
    # east corner
    428444132: S('#ecebe6', BRICK, 'roof_metal', eave=5.8, storeys=2, balcony=True),
    428444056: S('#d9a69a', ETER, 'roof_corrugated', eave=3.4),
    428444143: S('#ecebe6', ETER, 'roof_corrugated', eave=3.3, shop=('SKLEP', '#e3c02e', '#5a3412')),
    # south-east side
    428444266: S('#b9b4aa', ORNG, 'roof_metal', eave=3.5, shop=('ART. BUDOWLANE', '#d8502a', '#ffffff')),
    428443858: S('#eeece5', ETER, 'roof_corrugated', eave=3.4),
    428443346: S('#e3c36e', ETER, 'roof_corrugated', eave=3.4),
    428443704: S('#d9a69a', RUST, 'roof_corrugated', eave=3.4, mat='plaster_worn'),
    428444210: S('#ecebe6', RED, eave=5.6, storeys=2, balcony=True, wood_balcony=True),
    428444120: S('#e8dfc6', RED, 'roof_metal', eave=5.2, dormers=2),
    428444015: S('#e3a56a', BORD, 'roof_metal', eave=4.6, shop=('PIZZERIA', '#3a2a22', '#f4d27a')),
    428444110: S('#e8dfc6', BROWN, eave=3.6),
    # south-west side, west -> east
    428443366: S('#e8dfc6', BRICK, eave=3.6, hip=True),
    428443430: S('#d9a69a', ETER, 'roof_corrugated', eave=3.6),
    428443890: S('#eeece5', BROWN, 'roof_metal', eave=3.6),
    428443471: S('#b9b4aa', BROWN, 'roof_metal', eave=3.5, mat='plaster_worn'),
    428443434: S('#e0b45a', ETER, 'roof_corrugated', eave=3.5, door='#5a3822'),
    428443482: S('#a8785c', RUST, 'roof_metal', eave=5.4, storeys=2, balcony=True, frame='#4a2e1e'),
    428444019: S('#c8b49a', BROWN, 'roof_metal', eave=5.8, storeys=2, frame='#4a2e1e', blinds=True),
    428443525: S('#eceae3', ETER, 'roof_metal', eave=6.2, storeys=2, attic=True, balcony=True, frame='#4a2e1e',
                 blinds=True),
    428444068: S('#d9a69a', ETER, 'roof_corrugated', eave=3.5),
    428443235: S('#e0b45a', ETER, 'roof_corrugated', eave=3.4),
    428443850: S('#e3a56a', '#a8362c', 'roof_metal', eave=3.5, door='#5a3822'),
}

PLINTHS = ['#7e5a48', '#6e2b2c', '#8a8580', '#9a6a55', '#5f5a55']


def front_edge(pts):
    best = None
    for i in range(len(pts)):
        a, b = Vector(pts[i]), Vector(pts[(i + 1) % len(pts)])
        e = b - a
        if e.length < 2.5:
            continue
        nr = Vector((e.y, -e.x)).normalized()
        v = (CENTER - (a + b) / 2).normalized()
        sc = max(0.0, nr.dot(v)) ** 2 * min(e.length, 14)
        if best is None or sc > best[0]:
            best = (sc, i, e.normalized(), nr)
    return best[1], best[2], best[3]


def party(a, b, nr, others):
    m = (Vector(a) + Vector(b)) / 2 + nr * 0.7
    return any(inside(m, o) for o in others)


def pv_panels(B, e0, e1, r0, r1, rnd, lo=0.14, step=0.38):
    """panels on a roof plane given by eave and ridge ends"""
    up = (e1 - e0).cross(r0 - e0).normalized()
    if up.z < 0:
        up = -up
    Lr = (e1 - e0).length
    nx = int(Lr * 0.6 / 1.05)
    for i in range(nx):
        for j in range(2):
            t0, t1 = 0.2 + i * 1.05 / Lr, 0.2 + (i * 1.05 + 1.0) / Lr
            v0, v1 = lo + j * step, lo + j * step + step - 0.03

            def q(t, v):
                return e0.lerp(e1, t).lerp(r0.lerp(r1, t), v) + up * 0.07
            p = [q(t0, v0), q(t1, v0), q(t1, v1), q(t0, v1)]
            c = (p[0] + p[2]) / 2
            su, sv = (p[1] - p[0]).normalized(), (p[3] - p[0]).normalized()
            inner = [v + su * (0.03 if (v - c).dot(su) < 0 else -0.03) + sv * (0.03 if (v - c).dot(sv) < 0 else -0.03)
                     for v in p]
            B.face(inner, 'metal', '#1c2a48')
            for m in range(4):
                n = (m + 1) % 4
                B.face((p[m], p[n], inner[n], inner[m]), 'metal', '#aeb4ba')
                B.face((p[m] - up * 0.04, p[n] - up * 0.04, p[n], p[m]), 'metal', '#8e949a')


def dormer(B, W, u, eave_z, slope, spec, g):
    """gabled dormer on the front roof slope; W = front wall, slope = rise per metre going inwards"""
    w, d0 = 1.5, -0.5
    z0 = eave_z - d0 * slope - 0.1
    z1 = z0 + 1.25
    depth = d0 - (z1 + 0.45 - z0) / slope
    fw = Wall(W(u - w / 2, 0, d0).xy, W(u + w / 2, 0, d0).xy)
    facade(B, W(u - w / 2, 0, d0).xy, W(u + w / 2, 0, d0).xy, z0, z1, spec.get('mat', 'plaster'), spec['c'],
           [dict(u=w / 2, z=z0 + 0.22, w=0.9, h=0.9, depth=0.08, frame=spec.get('frame', '#e8e6df'),
                 sill=False)],
           outline=[(0, z0), (w, z0), (w, z1), (w / 2, z1 + 0.55), (0, z1)], dirt=0.1, maxe=3)
    for s in (0, w):
        a, b, c = fw(s, z0, 0), fw(s, z1, 0), W(u - w / 2 + s, z1, depth + 0.3)
        B.face((a, b, c) if s == 0 else (a, c, b), 'plaster', lib.shade(spec['c'], 0.9))
    for sg in (-1, 1):
        e0 = W(u + sg * (w / 2 + 0.15), z1 - 0.05, d0 + 0.18)
        e1 = W(u + sg * (w / 2 + 0.15), z1 - 0.05, depth)
        r0, r1 = W(u, z1 + 0.62, d0 + 0.18), W(u, z1 + 0.62, depth)
        q = [e0, e1, r1, r0]
        if (q[1] - q[0]).cross(q[3] - q[0]).z < 0:
            q = [e1, e0, r0, r1]
        U.roof_plane(B, q, spec['m'], spec['roof'], 0.06, '#d8d0bc', spec['roof'])


def building(B, wid, spec, k):
    w = ways()
    pts = lib.ccw(w[wid]['pts'])
    others = [lib.ccw(v['pts']) for i, v in w.items()
              if i != wid and 'building' in v['tags'] and math.dist(v['pts'][0], pts[0]) < 45]
    p10, p50, p95 = heights(pts)
    fi, fd, fn = front_edge(pts)
    fa, fb = pts[fi], pts[(fi + 1) % len(pts)]
    g = lib.ground((fa[0] + fb[0]) / 2 + fn.x * 0.6, (fa[1] + fb[1]) / 2 + fn.y * 0.6)
    gmin = min(lib.ground_min(pts), g)
    eave_h = spec.get('eave', 6.0 if (p95 > 8.6 and p50 > 6.5) else 3.5)
    eave = g + eave_h
    storeys = 2 if eave_h >= 5.0 else 1
    mat, col = spec.get('mat', 'plaster'), spec['c']
    frame = spec.get('frame', ('#ecebe6', '#ecebe6', '#5a3822', '#ecebe6')[k % 4])
    plinth = spec.get('plinth', PLINTHS[k % len(PLINTHS)])
    doorc = spec.get('door', ('#6e4a2c', '#5a3822', '#7a3a2a', '#8c8f92')[k % 4])
    shop = spec.get('shop')

    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        W = Wall(a, b)
        if W.L < 0.15:
            continue
        isfront = W.N.xy.dot(fn) > 0.8 and W.N.xy.dot(CENTER - Vector(a)) > 0
        pw = party(a, b, W.N.xy, others)
        ops = []
        u_door = None
        if isfront and W.L > 2.4:
            n = max(1, int(round((W.L - 0.6) / 2.45)))
            step = W.L / n
            di = (k % n) if not shop else n // 2
            for j in range(n):
                u = step * (j + 0.5)
                if shop:
                    if j == di:
                        ops.append(dict(u=u, z=g + 0.12, w=min(1.3, step - 0.4), h=2.45, depth=0.2, kind='door',
                                        leaf='#d8d6cf', frame='#d8d6cf', glazed=True, leaf_mat='paint'))
                        u_door = u
                    else:
                        ops.append(dict(u=u, z=g + 0.55, w=step - 0.55, h=1.95, depth=0.16, frame='#d9d8d2',
                                        mull=max(1, int(step / 1.0)) - 1, transom=0.22, sill=False,
                                        glass='#31414a'))
                else:
                    if j == di and n > 1:
                        ops.append(dict(u=u, z=g + 0.18, w=1.1, h=2.35, depth=0.2, kind='door', leaf=doorc,
                                        frame=doorc, surround='#e4dfd0', leaves=1))
                        u_door = u
                    else:
                        o = dict(u=u, z=g + 0.95, w=1.1, h=1.45, frame=frame, transom=0.3, curtain=(j + k) % 3 != 0,
                                 surround='#e4dfd0' if k % 3 else None, hood='#e4dfd0' if k % 5 == 0 else None)
                        if spec.get('blinds'):
                            o['blind'] = 0.22
                        ops.append(o)
                if storeys == 2:
                    o = dict(u=u, z=g + eave_h - 2.35, w=1.1, h=1.5, frame=frame, transom=0.3,
                             curtain=(j + k) % 2 == 0, surround='#e4dfd0' if k % 2 else None)
                    if spec.get('blinds'):
                        o['blind'] = 0.45 if j % 2 else 0.3
                    if spec.get('balcony') and j == n // 2:
                        o.update(z=g + eave_h - 2.9, h=2.2, w=1.0, kind='door', leaf=frame, frame=frame,
                                 glazed=True, step=False, leaf_mat='paint')
                    ops.append(o)
        elif not pw and W.L > 3.5:
            n = max(1, int(W.L / 4.2))
            for j in range(n):
                u = W.L / n * (j + 0.5)
                if (j + i + k) % 3 == 0:
                    continue
                ops.append(dict(u=u, z=g + 1.0, w=0.95, h=1.25, frame=frame, transom=0.3))
                if storeys == 2:
                    ops.append(dict(u=u, z=g + eave_h - 2.3, w=0.95, h=1.3, frame=frame))
        facade(B, a, b, gmin - 1.0, eave, mat, col, ops, ground=lib.ground_avg([a, b]), dirt=0.48, maxe=1.7)
        if not (pw and not isfront):
            cs(a, b, 0.15, gmin - 1, eave)
        # plinth
        segs = [(0.0, W.L)]
        for o in ops:
            if o['z'] < g + 0.5:
                l, r = o['u'] - o['w'] / 2 - 0.08, o['u'] + o['w'] / 2 + 0.08
                segs = [s for s0, s1 in segs for s in ((s0, min(s1, l)), (max(s0, r), s1)) if s[1] - s[0] > 0.02]
        for s0, s1 in segs:
            W.fbox(B, s0, s1, gmin - 1.0, g + 0.48, 0, 0.045, 'plaster_worn', plinth)
        if isfront:
            if storeys == 2:
                sweep(B, [W(0, 0).xy, W(W.L, 0).xy], g + 2.95, [(0, 0), (0.07, 0.02), (0.09, 0.14), (0, 0.17)],
                      'paint', '#e6e0d0')
            sweep(B, [W(0, 0).xy, W(W.L, 0).xy], eave - 0.34,
                  [(0, 0), (0.05, 0.02), (0.08, 0.14), (0.17, 0.22), (0.2, 0.32), (0, 0.34)], 'paint', '#e6e0d0')
            if shop and W.L > 3.5:
                name, bg, fg = shop
                big = spec.get('sign')
                sw = W.L * big['w'] if big else min(W.L - 0.5, max(3.0, len(name) * 0.38 + 1.0))
                sh = big['h'] if big else 0.62 if storeys == 1 else 0.5
                sz = g + (2.95 if storeys == 1 else 2.86) + (0.08 if big else 0)
                U.signboard(B, W, name, W.L / 2, sz, sw, sh, bg, fg, 0.13)
                if big and big.get('stripe'):
                    for z0 in (sz - sh / 2, sz + sh / 2 - 0.1):
                        W.fbox(B, W.L / 2 - sw / 2, W.L / 2 + sw / 2, z0, z0 + 0.1, 0.13, 0.15, 'paint', big['stripe'])
                # a-board / goods by the door
                if k % 2 == 0:
                    for s in (-1, 1):
                        B.face([W(0.5, g + 0.04, 0.55 + s * 0.22), W(1.15, g + 0.04, 0.55 + s * 0.22),
                                W(1.15, g + 0.95, 0.55), W(0.5, g + 0.95, 0.55)][::s], 'paint', '#d8d0bc')
            if spec.get('awning') and u_door is not None:
                for o in ops:
                    if o['z'] < g + 1.5:
                        l, r = o['u'] - o['w'] / 2 - 0.15, o['u'] + o['w'] / 2 + 0.15
                        q = [W(l, g + 2.45, 0.75), W(r, g + 2.45, 0.75), W(r, g + 2.72, 0.02), W(l, g + 2.72, 0.02)]
                        B.face(q, 'paint', spec['awning'])
                        B.face(q[::-1], 'paint', spec['awning'])
            if u_door is not None and (spec.get('stairs') or k % 4 == 1):
                for s, (dd, h) in enumerate(((0.62, 0.09), (0.36, 0.18))):
                    W.fbox(B, u_door - 0.85 + s * 0.1, u_door + 0.85 - s * 0.1, g - 0.2, g + h, 0, dd, 'concrete',
                           '#a8a398')
            if spec.get('balcony') and storeys == 2 and W.L > 5:
                z = g + eave_h - 2.93
                um = W.L / max(1, int(round((W.L - 0.6) / 2.45))) * (max(1, int(round((W.L - 0.6) / 2.45))) // 2 + 0.5)
                l, r = um - 1.35, um + 1.35
                W.fbox(B, l, r, z - 0.16, z, 0, 0.82, 'concrete', '#c9c4b8')
                for s in (l + 0.25, r - 0.33):
                    W.fbox(B, s, s + 0.08, z - 0.45, z - 0.16, 0, 0.5, 'concrete', '#b9b4a8')
                path = [W(l + 0.05, z, 0.02), W(l + 0.05, z, 0.77), W(r - 0.05, z, 0.77), W(r - 0.05, z, 0.02)]
                if spec.get('wood_balcony'):
                    lib.balustrade(B, path, 1.0, '#7a4a28', 0.17, 0.024, 'wood_clean')
                else:
                    lib.balustrade(B, path, 1.0, '#2a2724', 0.14)
            # downpipe, meter box, lamp
            u = 0.14 if k % 2 else W.L - 0.14
            lib.downpipe(B, W(u, eave - 0.02, 0.42), W(u, 0, 0.09).xy, g, '#6a5f58' if k % 3 else '#4a3028')
            u2 = W.L - 0.55 if k % 2 else 0.35
            W.fbox(B, u2, u2 + 0.3, g + 1.1, g + 1.5, 0, 0.09, 'paint', '#c9c6bc')
            if k % 5 == 2:    # satellite dish
                p = W(W.L - u2 - 0.15, eave - 0.75, 0.32)
                B.tube([p, p + W.N * 0.05 + Vector((0, 0, 0.02))], 0.3, 'paint', '#d8d8d4', seg=14)
                B.tube([p - W.N * 0.3 + Vector((0, 0, -0.15)), p], 0.018, 'metal', '#77797c', seg=5)
                B.tube([p + Vector((0, 0, -0.28)), p + W.N * 0.36], 0.01, 'metal', '#55575a', seg=4)
            if k % 4 == 3:    # cable along the facade
                B.tube([W(0.1, eave - 0.5, 0.06), W(W.L * 0.5, eave - 0.58, 0.06), W(W.L - 0.1, eave - 0.47, 0.06)],
                       0.012, 'rubber', '#1c1c1c', seg=4)
        if spec.get('attic') and isfront and W.L > 6:
            L = W.L
            rise = 1.55
            top = [(L / 2 + (L / 2 - 0.9) * math.cos(t), eave + 0.35 + rise * math.sin(t))
                   for t in [math.pi * i / 14 for i in range(15)]]
            outl = [(0.1, eave - 0.05), (L - 0.1, eave - 0.05), (L - 0.1, eave + 0.35)] + top + [(0.1, eave + 0.35)]
            facade(B, a, b, eave, eave + 2, mat, col, outline=outl, ground=g - 5, dirt=0.15, thick=0.25, maxe=2)
            B.tube([W(u, z, -0.1) for u, z in [(0.05, eave + 0.38)] + top[::-1] + [(L - 0.05, eave + 0.38)]], 0.11,
                   'paint', '#e8e4d8', seg=6)

    # roof
    ang = math.atan2(fd.y, fd.x)
    c, s = math.cos(ang), math.sin(ang)
    us = [p[0] * c + p[1] * s for p in pts]
    vs = [-p[0] * s + p[1] * c for p in pts]
    mu, mv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
    r = lib.Rect(mu * c - mv * s, mu * s + mv * c, ang, (max(us) - min(us)) / 2, (max(vs) - min(vs)) / 2)
    rise = float(np.clip(p95 - eave_h, 1.3, max(1.4, r.hv * 0.95)))
    area = abs(lib.area(pts)) / (4 * r.hu * r.hv)
    if area < 0.86:     # L-shaped: cover only the front wing with the pitched roof
        hv = r.hv * max(0.6, area)
        r = lib.Rect(*r.pt(0, -(r.hv - hv)), ang, r.hu, hv) if True else r
        cap = [p for p in pts]
        B.face([(p[0], p[1], eave + 0.02) for p in cap], 'roof_metal', lib.shade(spec['roof'], 0.9))
    soffit = '#a89a80' if k % 2 else '#7a5a40'
    if spec.get('hip'):
        lib.hip_roof(B, r, eave, rise, 0.4, spec['m'], spec['roof'], soffit, 0.1, '#6a5f58')
    else:
        lib.gable_roof(B, r, eave, rise, 0.42, 0.04, spec['m'], spec['roof'], soffit, 0.1, mat, col, '#6a5f58')
    cp(pts, eave - 0.1, eave + rise * 0.6)
    slope = rise / r.hv
    # roof front is the -v side of r
    e0, e1 = Vector((*r.pt(-r.hu, -r.hv), eave + 0.12)), Vector((*r.pt(r.hu, -r.hv), eave + 0.12))
    r0, r1 = Vector((*r.pt(-r.hu, 0), eave + rise + 0.12)), Vector((*r.pt(r.hu, 0), eave + rise + 0.12))
    W = Wall(r.pt(-r.hu, -r.hv), r.pt(r.hu, -r.hv))
    nd = spec.get('dormers', 0)
    for j in range(nd):
        if rise > 1.9:
            dormer(B, W, W.L * (j + 0.5) / nd, eave, slope, spec, g)
    if spec.get('pv'):
        if nd:
            b0, b1 = Vector((*r.pt(r.hu, r.hv), eave + 0.12)), Vector((*r.pt(-r.hu, r.hv), eave + 0.12))
            pv_panels(B, b0, b1, r1, r0, k)
            pv_panels(B, e0, e1, r0, r1, k, 0.66, 0.15)
        else:
            pv_panels(B, e0, e1, r0, r1, k)
    for j, t in enumerate((-0.55, 0.5)[:1 + (r.hu > 4.5)]):
        x, nn = r.pt(r.hu * t, r.hv * (0.12 if (k + j) % 2 else -0.12))
        zr = eave + rise * (1 - 0.12) - 0.2
        lib.chimney(B, x, nn, zr, eave + rise + 0.75, 0.62, 0.42,
                    'brick_red' if (k + j) % 3 else 'plaster_worn', None if (k + j) % 3 else '#b9b4aa', r.ang)
    if k % 3 == 0:    # satellite dish / aerial
        x, nn = r.pt(r.hu * 0.15, 0)
        zz = eave + rise
        B.cyl((x, nn, zz), (x, nn, zz + 1.7), 0.02, 'metal', '#9a9ea2', 5)
        for q in range(4):
            x0, n0 = r.pt(r.hu * 0.15 - 0.35 + q * 0.03, 0)
            x1, n1 = r.pt(r.hu * 0.15 + 0.35 - q * 0.03, 0)
            B.cyl((x0, n0, zz + 1.0 + q * 0.2), (x1, n1, zz + 1.0 + q * 0.2), 0.01, 'metal', '#9a9ea2', 4)


def red_fence(B):
    """red sheet-metal fence and gate in the north-east frontage"""
    path = [(94.6, 229.8), (98.2, 225.2), (102.6, 219.6)]
    for a, b in zip(path, path[1:]):
        W = Wall(b, a)
        g = lib.ground_avg([a, b])
        n = int(W.L / 0.24)
        for i in range(n):
            u0, u1 = W.L * i / n, W.L * (i + 1) / n
            W.fbox(B, u0 + 0.01, u1 - 0.01, g + 0.12, g + 1.95, -0.03, 0.0 if i % 2 else 0.025, 'metal', '#b5292c')
        for u in (0.0, W.L):
            W.fbox(B, u - 0.08, u + 0.08, g - 0.2, g + 2.05, -0.08, 0.05, 'metal', '#8a1f22')
        for z in (0.3, 1.7):
            W.fbox(B, 0, W.L, g + z, g + z + 0.06, -0.06, -0.03, 'metal', '#8a1f22')
        cs(a, b, 0.08, g - 0.2, g + 2.0)


def build():
    out = []
    groups = {'w': [], 'n': [], 's': [], 'e': []}
    W = ways()
    sys.path.insert(0, lib.ROOT + '/tools')
    import facades_common                               # surveyed houses are built by blender/facades.py
    skip = facades_common.suppression()['landmarks']
    for k, (wid, spec) in enumerate(SPEC.items()):
        if wid in skip:
            continue
        p = W[wid]['pts']
        x = sum(a for a, _ in p) / len(p)
        n = sum(b for _, b in p) / len(p)
        key = 'w' if x < 42 and n > 160 else 'n' if n > 200 else 's' if x < 62 else 'e'
        groups[key].append((k, wid, spec))
    for key, lst in groups.items():
        if not lst:
            continue
        B = lib.Builder()
        for k, wid, spec in lst:
            building(B, wid, spec, k)
        if key == 'n':
            red_fence(B)
        out.append(B.to_object('lm_front_' + key))
    return out

"""OSP fire station, St Anne's church, town hall, police, school, markets, wayside shrines."""
import math
from mathutils import Vector
import lib
import landmarks_util as U
from landmarks_util import Wall, facade, sweep, revolve, cp, cs, cc
import landmarks_church as CH


def gable_over(B, pts_or_rect, eave, rise, mat, col, soffit, wall_mat, wall_col, over=0.45, gable_ops=((), ())):
    lib.gable_roof(B, pts_or_rect, eave, rise, over, 0.15, mat, col, soffit, 0.11, wall_mat, wall_col, '#5a4a42',
                   gable_openings=gable_ops)


def osp(B):
    pts = lib.ccw(lib.osm_ways()[428444088]['pts'])
    r = lib.Rect.fit(pts)
    # front = long side towards north-east
    c = r.corners()
    edges = [(c[i], c[(i + 1) % 4]) for i in range(4)]
    g = lib.ground_avg(pts)
    gmin = lib.ground_min(pts)
    eave = g + 6.3
    white, red = '#eceae4', '#b3262b'
    for a, b in edges:
        W = Wall(a, b)
        long = W.L > 18
        front = long and W.N.y > 0
        ops = []
        if front:
            L = W.L
            for k in range(10):
                u = 1.4 + k * (L - 2.8) / 9
                ops.append(dict(u=u, z=g + 4.15, w=1.25, h=1.35, frame='#f0efea', transom=0.3))
            for u in (L - 2.6, L - 6.5, L - 10.4):
                ops.append(dict(u=u, z=g + 0.04, w=3.15, h=3.1, depth=0.3, kind='garage', frame=red))
            ops.append(dict(u=2.6, z=g + 0.2, w=1.4, h=2.4, depth=0.2, kind='door', leaf='#8a2a26', frame='#f0efea',
                            glazed=True))
            for u in (5.2, 7.3, 9.3):
                ops.append(dict(u=u, z=g + 1.0, w=1.3, h=1.45, frame='#f0efea', transom=0.3))
        elif long:
            for k in range(6):
                u = 2.0 + k * (W.L - 4) / 5
                ops.append(dict(u=u, z=g + 4.15, w=1.1, h=1.3, frame='#f0efea'))
                if k % 2 == 0:
                    ops.append(dict(u=u, z=g + 1.2, w=1.1, h=1.1, frame='#f0efea'))
        else:
            street = W.N.x > 0
            ops = [dict(u=W.L * 0.3, z=g + 4.1, w=1.1, h=1.4, frame='#f0efea'),
                   dict(u=W.L * 0.7, z=g + 4.1, w=1.1, h=1.4, frame='#f0efea')]
            if street:
                ops.append(dict(u=W.L * 0.45, z=g + 0.85, w=1.2, h=2.3, depth=0.2, kind='door', leaf='#6e4a30',
                                frame='#f0efea', step=False, leaves=1))
            else:
                ops += [dict(u=W.L * 0.3, z=g + 1.1, w=1.1, h=1.3), dict(u=W.L * 0.7, z=g + 1.1, w=1.1, h=1.3)]
        facade(B, a, b, gmin - 1, eave, 'plaster', white, ops, ground=g, dirt=0.25, maxe=2.2)
        segs = [(0.0, W.L)]
        for o in ops:
            if o['z'] < g + 0.6:
                l, rr = o['u'] - o['w'] / 2 - 0.1, o['u'] + o['w'] / 2 + 0.1
                segs = [s for s0, s1 in segs for s in ((s0, min(s1, l)), (max(s0, rr), s1)) if s[1] - s[0] > 0.02]
        for s0, s1 in segs:
            W.fbox(B, s0, s1, gmin - 1, g + 0.62, 0, 0.05, 'plaster', '#7d3b3a')
        cs(a, b, 0.15, gmin - 1, eave)
        if front:
            L = W.L
            U.signboard(B, W, 'OCHOTNICZA STRAŻ POŻARNA W RAKOWIE', L - 6.5, g + 3.55, 10.8, 0.6, '#a8232a', '#ffffff', 0.08)
            lib.downpipe(B, W(0.15, eave, 0.45), W(0.15, 0, 0.1).xy, g, '#8a3a34')
            lib.downpipe(B, W(L - 0.15, eave, 0.45), W(L - 0.15, 0, 0.1).xy, g, '#8a3a34')
            q = [W(L - 12.4, g + 0.03, 4.2), W(L - 0.6, g + 0.03, 4.2), W(L - 0.6, g + 0.05, 0), W(L - 12.4, g + 0.05, 0)]
            B.face(q, 'concrete_ground', '#c4c0b6')
        if not long and W.N.x > 0:
            u = W.L * 0.45
            W.fbox(B, u - 1.3, u + 1.3, g + 3.25, g + 3.4, 0, 1.0, 'paint', '#e8e6e0')
            hf = lib.ground(*W(u, 0, 1.75).xy)     # flight starts on the real ground
            ns = max(3, int(round((g + 0.85 - hf) / 0.17)))
            U.stairs(B, tuple(W(u, 0, 1.75).xy), tuple(-W.N.xy), 1.9, hf, g + 0.85, ns, 0.27, 'concrete', '#a8a49a')
            top = 1.75 - 0.27 * (ns - 1)
            # landing at the door
            a_, b_ = W(u - 0.95, 0, top / 2), W(u + 0.95, 0, top / 2)
            m_, e_ = (a_ + b_) / 2, b_ - a_
            B.box(m_.x, m_.y, g - 0.6, g + 0.85, 1.9, top, 'concrete', '#a8a49a', math.atan2(e_.y, e_.x))
            U.ramp([(*W(u, 0, d).xy, h) for d, h in ((0.05, g + 0.85), (top, g + 0.85), (1.75, hf + 0.08))], 1.9)
            for s in (-1.0, 1.0):
                path = [W(u + s, g + 0.05, 1.75), W(u + s, g + 0.88, 0.3), W(u + s, g + 0.88, 0.05)]
                for z in (0.95, 0.55):
                    B.tube([p + Vector((0, 0, z)) for p in path], 0.022, 'metal', '#8f9497', seg=6)
                for p in path:
                    B.cyl(p, p + Vector((0, 0, 0.95)), 0.022, 'metal', '#8f9497', 6)
    rise = r.hv * math.tan(math.radians(30))
    gable_over(B, r, eave, rise, 'roof_metal', '#b0353c', '#d8d2c4', 'plaster', white, 0.5,
               (([lib.win(r.hv - 0.45, eave + 0.8, 0.9, 1.0)],) * 2))
    for t in (-0.6, -0.05, 0.55):
        x, n = r.pt(r.hu * t, r.hv * 0.12)
        lib.chimney(B, x, n, eave + rise * 0.5, eave + rise + 0.8, 0.7, 0.45, 'plaster', '#eceae4', r.ang)
    x, n = r.pt(r.hu * 0.3, 0)
    z = eave + rise
    B.cyl((x, n, z), (x, n, z + 3.4), 0.04, 'metal', '#9ea2a5', 8)
    for k in range(3):
        a = r.ang + k * 2.1
        revolve(B, (x + 0.2 * math.cos(a), n + 0.2 * math.sin(a)),
                [(0.05, z + 2.1), (0.17, z + 2.3), (0.04, z + 2.45)], 'metal', '#b3262b', 10)
    # blue information board on a post by the street
    x, n = r.pt(r.hu + 4.5, 0.5)
    gg = lib.ground(x, n)
    ax, side = Vector((math.cos(r.ang), math.sin(r.ang))), Vector((-math.sin(r.ang), math.cos(r.ang)))
    c = Vector((x, n))
    for sg in (-1, 1):
        q = c + side * (sg * 0.52)
        B.cyl((q.x, q.y, gg), (q.x, q.y, gg + 2.25), 0.035, 'metal', '#8f9497', 8)
    B.box(x, n, gg + 1.1, gg + 2.2, 0.06, 1.0, 'paint', '#1d4f8c', r.ang)
    for sg in (1, -1):          # both faces carry the same notice layout
        p0, p1 = c + ax * (sg * 0.031) - side * (sg * 0.5), c + ax * (sg * 0.031) + side * (sg * 0.5)
        W = Wall(tuple(p0), tuple(p1))
        W.fbox(B, 0.04, 0.96, gg + 1.96, gg + 2.16, 0, 0.012, 'paint', '#a8232a')
        U.text(B, W, 'OSP RAKÓW', 0.5, gg + 2.06, 0.13, '#ffffff', 0.026, maxw=0.86)
        U.text(B, W, 'TABLICA OGŁOSZEŃ', 0.5, gg + 1.89, 0.06, '#ffffff', 0.013, maxw=0.86)
        for u0, u1, z0, z1, title, lines in (
                (0.06, 0.48, 1.48, 1.82, 'ĆWICZENIA', ('czwartki, godz. 18.00', 'plac przed remizą', 'udział druhów')),
                (0.52, 0.94, 1.48, 1.82, 'ZEBRANIE', ('pierwsza sobota', 'miesiąca', 'świetlica w remizie')),
                (0.06, 0.94, 1.15, 1.43, 'BEZPIECZEŃSTWO', ('Nie wypalaj traw i nieużytków.',
                                                            'Sprawdź przewody kominowe przed zimą.'))):
            W.fbox(B, u0, u1, gg + z0, gg + z1, 0, 0.012, 'paint', '#eeeae0')
            um = (u0 + u1) / 2
            U.text(B, W, title, um, gg + z1 - 0.05, 0.05, '#8a1c22', 0.025, maxw=u1 - u0 - 0.04)
            for k, line in enumerate(lines):
                U.text(B, W, line, um, gg + z1 - 0.12 - k * 0.065, 0.038, '#24282c', 0.025, maxw=u1 - u0 - 0.04)


def st_anne(B):
    Lc = U.Local((326.45, -0.25), math.radians(56))   # middle of the SW front
    hw = 4.9
    g = lib.ground(*Lc(8, 0))
    gmin = min(lib.ground(*Lc(0, -hw)), lib.ground(*Lc(0, hw)), g)
    white = '#eeebe2'
    eave, ridge = g + 8.0, g + 14.0
    trim = '#f4f1e8'
    # nave walls
    for a, b, long, su in ((Lc(0, hw), Lc(15, hw), True, lambda s: s), (Lc(15, -hw), Lc(0, -hw), True, lambda s: 15 - s)):
        ops = [dict(shape='arch', u=su(s), z=g + 3.8, w=1.15, h=2.7, depth=0.35, kind='window', grid=(0.28, 0.3),
                    frame='#3a3028', surround=trim, sw=0.18) for s in (4.0, 8.2, 12.3)]
        W = facade(B, a, b, gmin - 1, eave, 'plaster', white, ops, ground=g, dirt=0.4, maxe=1.6)
        W.fbox(B, 0, W.L, gmin - 1, g + 0.7, 0, 0.08, 'plaster_worn', '#c9c2b2')
        sweep(B, [W(0, 0).xy, W(W.L, 0).xy], eave - 0.45, CH.cornice_prof(0.5, 0.28), 'plaster', trim)
        cs(a, b, 0.2, gmin - 1, eave)
    # front
    a, b = Lc(0, -hw), Lc(0, hw)
    W = facade(B, a, b, gmin - 1, eave, 'plaster', white,
               [dict(shape='arch', u=hw, z=g + 0.2, w=1.7, h=3.0, depth=0.35, kind='door', leaf='#6e4526',
                     frame='#5a3820', surround='#c4bdac', sw=0.25, surround_mat='stone_blocks'),
                dict(shape='arch', u=hw, z=g + 4.6, w=1.0, h=1.9, depth=0.3, kind='window', grid=(0.25, 0.3),
                     frame='#3a3028', surround=trim)], ground=g, dirt=0.35, maxe=1.5)
    cs(a, b, 0.2, gmin - 1, eave)
    for u in (0.35, 2.3, 2 * hw - 2.3, 2 * hw - 0.35):
        W.fbox(B, u - 0.28, u + 0.28, g + 0.7, eave - 0.6, 0, 0.14, 'plaster', trim)
        W.fbox(B, u - 0.36, u + 0.36, eave - 0.6, eave - 0.35, 0, 0.22, 'plaster', trim)
    W.fbox(B, 0, 2 * hw, gmin - 1, g + 0.7, 0, 0.1, 'plaster_worn', '#c9c2b2')
    # baroque wavy gable
    half = [(hw, 8.0), (hw, 9.1), (4.3, 9.3), (3.6, 9.8), (3.2, 10.7), (3.0, 11.6), (3.05, 11.9), (2.35, 11.95),
            (2.3, 12.2), (1.8, 12.9), (1.45, 13.8), (1.5, 14.05), (1.0, 14.1), (0.95, 14.5), (0.55, 15.0),
            (0.0, 15.2)]
    outline = [(hw - x, g + z) for x, z in half[::1]]
    outline = [(hw + x, g + z) for x, z in half] + [(hw - x, g + z) for x, z in half[::-1][1:]]
    facade(B, a, b, eave, eave + 8, 'plaster', white,
           [dict(shape='round', u=hw, z=g + 11.0, w=0.75, h=0.75, depth=0.2, kind='window', sill=False, mull=0,
                 surround=trim, frame='#3a3028'),
            dict(shape='arch', u=hw - 2.0, z=g + 9.0, w=0.7, h=1.4, depth=0.18, kind='niche', surround=trim, sw=0.09),
            dict(shape='arch', u=hw + 2.0, z=g + 9.0, w=0.7, h=1.4, depth=0.18, kind='niche', surround=trim, sw=0.09)],
           outline=outline, ground=g - 8, dirt=0.3, thick=0.6, maxe=1.3)
    path = [W(u, z, -0.3) for u, z in outline]
    for d in (-0.3, 0.3):
        B.tube([p + W.N * d for p in path], 0.1, 'plaster', trim, seg=6)
    B.tube(path, 0.16, 'roof_tile', '#a04d3a', seg=6)
    for z, hh in ((8.0, 0.3), (11.75, 0.22)):
        hwz = hw + 0.15 if z < 10 else 3.15
        W.fbox(B, hw - hwz, hw + hwz, g + z, g + z + hh, -0.05, 0.3, 'plaster', trim)
        W.fbox(B, hw - hwz - 0.05, hw + hwz + 0.05, g + z + hh, g + z + hh + 0.05, -0.6, 0.36, 'roof_tile', '#a04d3a')
    for u, z in ((0.25, 9.1), (2 * hw - 0.25, 9.1), (hw - 3.0, 12.0), (hw + 3.0, 12.0)):
        p = W(u, 0, -0.3)
        CH.pinnacle(B, p.x, p.y, g + z, 0.6)
    p = W(hw, 0, -0.3)
    U.cross(B, (p.x, p.y, g + 15.2), 1.0, 0.55, '#3a3632', Lc.ang + math.pi / 2, 0.06)
    # nave roof
    ov = hw + 0.4
    ez = eave - 0.4 * (ridge - eave) / hw + 0.12
    for sg in (1, -1):
        e0, e1 = Lc.p3(0.25, sg * ov, ez), Lc.p3(15.3, sg * ov, ez)
        r0, r1 = Lc.p3(0.25, 0, ridge), Lc.p3(15.3, 0, ridge)
        q = [e0, e1, r1, r0] if sg > 0 else [e1, e0, r0, r1]
        U.roof_plane(B, q, 'roof_tile', '#a85038', 0.12, '#cfc7b2', '#8a3a2c')
        lib.gutter(B, e0 + Vector((0, 0, -0.15)), e1 + Vector((0, 0, -0.15)), '#6a3a30', 0.07)
    B.tube([Lc.p3(0.25, 0, ridge + 0.03), Lc.p3(15.3, 0, ridge + 0.03)], 0.12, 'roof_tile', '#8a3c2a', seg=6)
    facade(B, Lc(15, hw), Lc(15, -hw), eave, ridge, 'plaster', white,
           outline=[(0, eave), (2 * hw, eave), (hw, ridge)], ground=g - 8, maxe=2)
    # wall between nave and the narrower chancel (no see-through slot below the eave)
    a, b = Lc(15, hw), Lc(15, -hw)
    facade(B, a, b, gmin - 1, eave + 0.02, 'plaster', white, ground=g, dirt=0.3, maxe=1.6)
    cs(a, b, 0.2, gmin - 1, eave)
    # lower chancel with polygonal end and hipped roof
    ch = [Lc(15, 3.8), Lc(19.5, 3.8), Lc(21.6, 1.9), Lc(21.6, -1.9), Lc(19.5, -3.8), Lc(15, -3.8)]
    ce = g + 6.6
    for i in range(5):
        a, b = ch[i], ch[i + 1]
        W = Wall(a, b)
        ops = [dict(shape='arch', u=W.L / 2, z=g + 2.9, w=0.95, h=2.3, depth=0.3, kind='window', grid=(0.25, 0.3),
                    frame='#3a3028', surround=trim)] if i in (0, 1, 3, 4) and W.L > 2 else []
        facade(B, a, b, gmin - 1, ce, 'plaster', white, ops, ground=g, dirt=0.4, maxe=1.6)
        W.fbox(B, -0.02, W.L + 0.02, gmin - 1, g + 0.7, 0, 0.08, 'plaster_worn', '#c9c2b2')
        cs(a, b, 0.2, gmin - 1, ce)
    sweep(B, ch, ce - 0.4, CH.cornice_prof(0.45, 0.25), 'plaster', trim)
    apex0, apex1 = Lc.p3(15, 0, g + 11.3), Lc.p3(18.8, 0, g + 11.3)
    ev = [Lc.p3(s, t, ce - 0.05) for s, t in ((15, 4.2), (19.7, 4.2), (22.0, 2.1), (22.0, -2.1), (19.7, -4.2), (15, -4.2))]
    for q in ([ev[0], ev[1], apex1, apex0], [ev[1], ev[2], apex1], [ev[2], ev[3], apex1], [ev[3], ev[4], apex1],
              [ev[4], ev[5], apex0, apex1]):
        if (q[1] - q[0]).cross(q[2] - q[0]).z < 0:
            q = [q[1], q[0]] + q[:1:-1]
        U.roof_plane(B, q, 'roof_tile', '#a85038', 0.1, '#cfc7b2', '#8a3a2c')
    # small turret on the ridge
    c = Lc(11.5, 0)
    for k in range(4):
        a = Lc.ang + math.pi / 4 + k * math.pi / 2
        B.box(c[0] + 0.48 * math.cos(a), c[1] + 0.48 * math.sin(a), ridge - 0.5, ridge + 1.6, 0.14, 0.14, 'metal',
              '#5a3430', a)
    B.box(c[0], c[1], ridge - 0.6, ridge + 0.35, 0.95, 0.95, 'metal', '#5a3430', Lc.ang)
    revolve(B, c, [(0.95, ridge + 1.55), (0.6, ridge + 1.85), (0.3, ridge + 2.0), (0.45, ridge + 2.35),
                   (0.12, ridge + 2.75), (0.03, ridge + 3.4)], 'metal', '#5a3430', 8, False, Lc.ang + math.pi / 8)
    U.cross(B, (c[0], c[1], ridge + 3.35), 0.7, 0.4, '#2b2a28', Lc.ang + math.pi / 2, 0.04)


def st_anne_wall(B):
    """white wall with red tile coping on the embankment, with stairs towards the crossing"""
    poly = lib.ccw(lib.osm_ways()[373731582]['pts'])
    gate = Vector((343.6, 15.5))
    for i in range(len(poly)):
        a, b = Vector(poly[i]), Vector(poly[(i + 1) % len(poly)])
        e = b - a
        L = e.length
        d = e / L
        iv = [(0.0, L)]
        u = (gate - a).dot(d)
        if 0 < u < L and abs((gate - a).x * d.y - (gate - a).y * d.x) < 2.0:
            iv = [(0.0, u - 1.6), (u + 1.6, L)]
            o = Vector((d.y, -d.x))
            p = a + d * u
            g = lib.ground(*(p - o * 0.8))
            low = lib.ground(*(p + o * 5.0))
            if g - low > 0.3:
                n = max(1, int(round((g - low) / 0.17)))
                foot = p + o * (0.3 * n + 1.2)
                U.stairs(B, tuple(foot), tuple(-o), 2.8, low, g, n, 0.3, 'stone_blocks', '#c6c0b2')
                top_in, top = p - o * 0.5, p + o * 1.2
                land = p + o * 0.6
                B.box(land.x, land.y, low - 0.3, g, 1.2, 2.8, 'stone_blocks', '#c6c0b2', math.atan2(o.y, o.x), 0.02)
                U.ramp([(top_in.x, top_in.y, g), (top.x, top.y, g),
                        (foot.x, foot.y, low + 0.5 * (g - low) / n)], 2.8)
                for sg in (-1.55, 1.55):
                    p0, p1 = top + d * sg, foot + d * sg
                    pw = p + d * sg
                    B.beam((pw.x, pw.y, g + 0.75), (p0.x, p0.y, g + 0.75), 0.25, 0.14, 'stone_blocks', '#d8d2c4')
                    for t in (0.3, 0.7):
                        q = pw.lerp(p0, t)
                        revolve(B, (q.x, q.y), [(0.06, g), (0.09, g + 0.3), (0.04, g + 0.6), (0.06, g + 0.7)],
                                'stone_blocks', '#d8d2c4', 8)
                    cs(tuple(pw), tuple(p0), 0.15, low - 0.3, g + 0.8)
                    B.beam((p0.x, p0.y, g + 0.75), (p1.x, p1.y, low + 0.75), 0.25, 0.14, 'stone_blocks', '#d8d2c4')
                    for k in range(int((p1 - p0).length / 0.35) + 1):
                        q = p0.lerp(p1, min(1.0, (k + 0.5) * 0.35 / (p1 - p0).length))
                        z = g + (low - g) * min(1.0, (k + 0.5) * 0.35 / (p1 - p0).length)
                        revolve(B, (q.x, q.y), [(0.06, z), (0.09, z + 0.3), (0.04, z + 0.6), (0.06, z + 0.7)],
                                'stone_blocks', '#d8d2c4', 8)
                    cs(tuple(p0), tuple(p1), 0.15, low - 0.3, g + 0.8)
        for s0, s1 in iv:
            m = max(1, int(math.ceil((s1 - s0) / 3.0)))
            for k in range(m):
                p, q = a + d * (s0 + (s1 - s0) * k / m), a + d * (s0 + (s1 - s0) * (k + 1) / m)
                gs = [lib.ground(*p), lib.ground(*q)]
                top = sum(gs) / 2 + 1.35
                facade(B, tuple(p), tuple(q), min(gs) - 1.0, top, 'plaster', '#eee9dc', ground=min(gs), dirt=0.45,
                       thick=0.4, maxe=1.4)
                nr = Vector((d.y, -d.x))
                pt, qt = p - nr * 0.2, q - nr * 0.2
                for sg in (1, -1):
                    f = [(*(pt + nr * sg * 0.34), top), (*(qt + nr * sg * 0.34), top), (*qt, top + 0.25), (*pt, top + 0.25)]
                    if sg < 0:
                        f = [f[1], f[0], f[3], f[2]]
                    B.face([Vector(v) for v in f], 'roof_tile', '#a04d3a')
                B.tube([(*pt, top + 0.25), (*qt, top + 0.25)], 0.06, 'roof_tile', '#8a3c2a', seg=6)
                cs(tuple(pt), tuple(qt), 0.25, min(gs) - 0.5, top + 0.25)


def block(B, wid, col, eave_h, storeys, roof='flat', roofcol='#8a8d90', win_step=3.0, plinth='#8a8580',
          sign=None, sign_side=None, shopfront=False, door_col='#7a4a2e', rise=3.0, rmat='roof_metal', band=None,
          frame='#ecebe6'):
    pts = lib.ccw(lib.osm_ways()[wid]['pts'])
    g = lib.ground_avg(pts)
    gmin = lib.ground_min(pts)
    top = g + eave_h
    n = len(pts)
    lens = [math.dist(pts[i], pts[(i + 1) % n]) for i in range(n)]
    if sign_side is None:
        front = max(range(n), key=lambda i: lens[i])
    else:
        sv = Vector((math.cos(sign_side), math.sin(sign_side)))
        front = max(range(n), key=lambda i: Wall(pts[i], pts[(i + 1) % n]).N.xy.dot(sv) * min(lens[i], 20))
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        W = Wall(a, b)
        ops = []
        if W.L > 2.5:
            m = max(1, int(W.L / win_step))
            for k in range(m):
                u = W.L * (k + 0.5) / m
                for st in range(storeys):
                    z = g + 1.0 + st * 3.1
                    if i == front and st == 0 and k == m // 2:
                        ops.append(dict(u=u, z=g + 0.15, w=min(2.2, W.L - 0.5), h=2.5, kind='door', leaf=door_col,
                                        frame=door_col, glazed=True))
                    elif shopfront:
                        if i == front:
                            ops.append(dict(u=u, z=g + 0.35, w=W.L / m - 0.5, h=2.5, frame='#c9cbcc', sill=False,
                                            mull=2, transom=0.25))
                    else:
                        ops.append(dict(u=u, z=z, w=1.3, h=1.55, frame=frame, transom=0.3, surround=band))
        facade(B, a, b, gmin - 1, top, 'plaster', col, ops, ground=g, dirt=0.25, maxe=3.0)
        W.fbox(B, -0.02, W.L + 0.02, gmin - 1, g + 0.6, 0, 0.04, 'plaster_worn', plinth) if i != front else None
        cs(a, b, 0.2, gmin - 1, top)
        if i == front and sign:
            name, bg, fg, h = sign
            U.signboard(B, W, name, W.L / 2, g + eave_h - h * 0.75, min(W.L - 0.6, len(name) * h * 0.55 + 1.5), h, bg, fg,
                        0.12)
        if roof == 'flat':
            W.fbox(B, -0.12, W.L + 0.12, top - 0.05, top + 0.35, -0.2, 0.12, 'metal', roofcol)
    cp(pts, top - 0.1, top + 0.5)
    r = lib.Rect.fit(pts)
    if roof == 'flat':
        B.face([(p[0], p[1], top + 0.1) for p in pts], 'concrete', '#6e6c68')
        for k in (-0.4, 0.3):
            x, nn = r.pt(r.hu * k, 0)
            B.box(x, nn, top + 0.1, top + 0.75, 1.4, 0.9, 'metal', '#b9bdc0', r.ang, 0.04)
    else:
        if abs(lib.area(pts)) / (4 * r.hu * r.hv) < 0.8:
            B.face([(p[0], p[1], top + 0.05) for p in pts], rmat, roofcol)
            r = lib.Rect(r.cx, r.cn, r.ang, r.hu * 0.9, r.hv * 0.55)
        if roof == 'hip':
            lib.hip_roof(B, r, top, rise, 0.55, rmat, roofcol, '#c9c2b2', 0.12, '#6a6c6e')
        else:
            lib.gable_roof(B, r, top, rise, 0.55, 0.3, rmat, roofcol, '#c9c2b2', 0.12, 'plaster', col, '#6a6c6e')
        for k in (-0.45, 0.4):
            x, nn = r.pt(r.hu * k, r.hv * 0.15)
            lib.chimney(B, x, nn, top + rise * 0.4, top + rise + 0.6, 0.8, 0.55, 'brick_red', None, r.ang)


def mast(B, x, n, h):
    g = lib.ground(x, n)
    legs = []
    for k in range(3):
        a = k * 2.094
        p0 = Vector((x + 0.8 * math.cos(a), n + 0.8 * math.sin(a), g))
        p1 = Vector((x + 0.18 * math.cos(a), n + 0.18 * math.sin(a), g + h))
        legs.append((p0, p1))
        B.tube([p0, p1], 0.035, 'metal', '#b9bdc0', seg=5)
    for j in range(int(h / 1.1)):
        t0, t1 = j / int(h / 1.1), (j + 1) / int(h / 1.1)
        for k in range(3):
            a, b = legs[k], legs[(k + 1) % 3]
            B.tube([a[0].lerp(a[1], t0), b[0].lerp(b[1], t1)], 0.012, 'metal', '#a8acaf', seg=4, caps=False)
            B.tube([a[0].lerp(a[1], t1), b[0].lerp(b[1], t1)], 0.012, 'metal', '#a8acaf', seg=4, caps=False)
    B.cyl((x, n, g + h), (x, n, g + h + 1.6), 0.02, 'metal', '#c4232e', 5)


def flag(B, x, n):
    g = lib.ground(x, n)
    B.cyl((x, n, g - 0.2), (x, n, g + 6.5), 0.045, 'metal', '#d5d8da', 8)
    for k, col in enumerate(('#e9e7e2', '#c4232e')):
        zt = g + 6.4 - k * 0.4
        q = [Vector((x + 0.05, n, zt - 0.4)), Vector((x + 1.15, n - 0.5, zt - 0.62)), Vector((x + 1.15, n - 0.5, zt - 0.22)),
             Vector((x + 0.05, n, zt))]
        B.face(q, 'paint', col)
        B.face(q[::-1], 'paint', col)


def shrine_chapel(B, x, n, face):
    g = lib.ground(x, n)
    B.box(x, n, g - 0.3, g + 0.4, 1.6, 1.6, 'limestone', '#cfc8b8', face, 0.04)
    B.box(x, n, g + 0.4, g + 1.7, 1.0, 1.0, 'plaster', '#ece8dc', face, 0.03)
    B.box(x, n, g + 1.7, g + 1.86, 1.2, 1.2, 'plaster', '#f2eee4', face, 0.03)
    u = Vector((math.cos(face), math.sin(face), 0))
    w = Vector((-u.y, u.x, 0))
    c = Vector((x, n, 0))
    for i, j in ((-.38, -.38), (.38, -.38), (.38, .38), (-.38, .38)):
        p = c + u * i + w * j
        B.box(p.x, p.y, g + 1.86, g + 2.9, 0.16, 0.16, 'plaster', '#ece8dc', face, 0.02)
    p = c - u * 0.32
    B.box(p.x, p.y, g + 1.86, g + 2.9, 0.08, 0.7, 'plaster', '#8fa8c4', face)
    CH.figure(B, x, n, g + 1.86, face, '#c8c4bc', 0.85)
    B.box(x, n, g + 2.9, g + 3.05, 1.2, 1.2, 'plaster', '#f2eee4', face, 0.03)
    revolve(B, (x, n), [(0.95, g + 3.05), (0.06, g + 3.8)], 'roof_tile', '#a04d3a', 4, False, face + math.pi / 4)
    U.cross(B, (x, n, g + 3.75), 0.6, 0.35, '#2b2a28', face + math.pi / 2, 0.04)
    cc((x, n), 0.9, g, g + 3.5)


def roadside_cross(B, x, n, face):
    g = lib.ground(x, n)
    B.box(x, n, g - 0.3, g + 0.35, 0.8, 0.8, 'concrete', '#a8a49a', face, 0.03)
    B.box(x, n, g + 0.3, g + 4.2, 0.18, 0.18, 'wood_planks', '#6e4c30', face, 0.02)
    B.box(x, n, g + 3.05, g + 3.25, 0.16, 1.5, 'wood_planks', '#6e4c30', face, 0.02)
    u = Vector((math.cos(face), math.sin(face), 0))
    p = Vector((x, n, g + 2.75)) + u * 0.12
    B.tube([p, p + Vector((0, 0, 0.6))], 0.05, 'metal', '#c9c6bc', seg=8)
    B.tube([p + Vector((-u.y * 0.28, u.x * 0.28, 0.5)), p + Vector((u.y * 0.28, -u.x * 0.28, 0.5))], 0.03, 'metal',
           '#c9c6bc', seg=6)
    w = Vector((-u.y, u.x, 0))
    c = Vector((x, n, 0))
    cor = [c + u * i + w * j for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for a, b in zip(cor, cor[1:] + cor[:1]):
        for z in (0.35, 0.65):
            B.beam((a.x, a.y, g + z), (b.x, b.y, g + z), 0.04, 0.08, 'wood_planks', '#8a6a48')
        for k in range(9):
            p = a.lerp(b, k / 9)
            B.box(p.x, p.y, g - 0.1, g + 0.8, 0.07, 0.03, 'wood_planks', '#e8e4d8', math.atan2(b.y - a.y, b.x - a.x))
    cc((x, n), 1.1, g, g + 1)


def wojtostwo(B):
    """'Dom Wojtostwo' (listed). No photo available: whitewashed masonry, steep hipped roof, buttressed corners."""
    CH.house(B, 359226836, '#e6e0d0', '#6a463a', 3.6, 3.6, 'roof_tile_old', hip=True, plinth='#a89e8c',
             mat='plaster', step=2.8, frame='#5a3a28')
    pts = lib.ccw(lib.osm_ways()[359226836]['pts'])
    r = lib.Rect.fit(pts)
    g = lib.ground_avg(pts)
    for u in (-r.hu + 0.35, r.hu - 0.35):
        for v in (-r.hv, r.hv):
            s = 1 if v > 0 else -1
            a, b = r.pt(u - 0.3, v + s * 0.55), r.pt(u + 0.3, v + s * 0.55)
            c, d = r.pt(u + 0.3, v), r.pt(u - 0.3, v)
            low = [(*p, g - 0.6) for p in (a, b, c, d)]
            top = [(*a, g + 0.4), (*b, g + 0.4), (*c, g + 2.6), (*d, g + 2.6)]
            for i in range(4):
                j = (i + 1) % 4
                f = [Vector(low[i]), Vector(low[j]), Vector(top[j]), Vector(top[i])]
                B.face(f if s < 0 else f[::-1], 'plaster_worn', '#d8d0bc')
            B.face([Vector(p) for p in top][::(1 if s < 0 else -1)], 'plaster', '#cfc6b0')


def build():
    import facades_common
    skip = facades_common.suppression()['landmarks']     # described from Street View in data/facades instead
    skip = skip | {428425697, 428425698}                 # school complex: blender/public_sites.py
    out = []
    B = lib.Builder()
    if 428444088 not in skip:
        osp(B)
        out.append(B.to_object('lm_osp'))
    B = lib.Builder()
    st_anne(B)
    st_anne_wall(B)
    out.append(B.to_object('lm_st_anne'))
    B = lib.Builder()
    # town hall, police
    if 428444207 not in skip:
        block(B, 428444207, '#e9e2cf', 6.6, 2, 'hip', '#6a5248', 2.7, sign=('URZĄD GMINY RAKÓW', '#f4f2ea', '#22303c', 0.5),
              sign_side=math.radians(-52), rise=2.2, band='#cfc8b4')
        flag(B, 318.0, 134.5)
        flag(B, 320.0, 136.0)
    if 428444303 not in skip:
        block(B, 428444303, '#c4c2bc', 7.6, 2, 'flat', '#8a8d90', 2.8, sign=('POLICJA', '#1a4a9a', '#ffffff', 0.7),
              sign_side=math.radians(-40), band='#e8e6e0')
        mast(B, 300.0, 180.0, 18.0)
    if not {428444207, 428444303} <= skip:
        out.append(B.to_object('lm_civic_urzad'))
    B = lib.Builder()
    wojtostwo(B)
    out.append(B.to_object('lm_wojtostwo'))
    B = lib.Builder()
    if 428425697 not in skip:
        block(B, 428425697, '#e8ddb0', 7.4, 2, 'hip', '#c3cbd2', 3.0, sign=('ZESPÓŁ SZKOLNO-PRZEDSZKOLNY', '#f4f2ea', '#2a3a2a', 0.55),
              sign_side=math.radians(-145), rise=3.2, band='#f0ead4')
        block(B, 428425698, '#d79a62', 6.2, 2, 'hip', '#c3cbd2', 4.2, rise=2.8)
        flag(B, 672.0, 668.0)
        out.append(B.to_object('lm_civic_school'))
    # the supermarkets (437294654 Dino, 1428970080 Biedronka) are modelled in blender/markets.py
    B = lib.Builder()
    roadside_cross(B, 858.0, -402.0, -math.pi / 2)
    out.append(B.to_object('lm_civic_shrines'))
    return out

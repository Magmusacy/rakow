"""Bridges over the Czarna: Koscielna and DW756. Geometry follows game/world/map.json `decks`."""
import json, math
from mathutils import Vector
import lib
import landmarks_util as U
from landmarks_util import Wall, sweep, cs

FALLBACK = [
    dict(name='most na Koscielnej', width=12.2, road_w=6.8, thickness=0.8,
         profile=[[-158.72, 23.59, 2.13], [-188.0, -19.28, 2.25]]),
    dict(name='most DW756', width=9.2, road_w=6.6, thickness=0.8,
         profile=[[182.28, -302.49, 3.17], [213.92, -247.25, 2.88]]),
]


def decks():
    try:
        d = json.load(open(lib.ROOT + '/game/world/map.json'))['decks']
        if d:
            return d
    except (OSError, KeyError, ValueError):
        pass
    return FALLBACK


class Deck:
    def __init__(self, d):
        self.p = [Vector(q) for q in d['profile']]
        self.s = [0.0]
        for a, b in zip(self.p, self.p[1:]):
            self.s.append(self.s[-1] + (b.xy - a.xy).length)
        self.L = self.s[-1]
        self.w, self.rw, self.t = d['width'], d['road_w'], d.get('thickness', 0.8)
        e = (self.p[-1] - self.p[0]).xy.normalized()
        self.d = Vector((e.x, e.y, 0))
        self.r = Vector((e.y, -e.x, 0))

    def at(self, s):
        s = max(-30.0, min(self.L + 30.0, s))
        i = 0
        while i < len(self.s) - 2 and self.s[i + 1] < s:
            i += 1
        t = (s - self.s[i]) / max(1e-6, self.s[i + 1] - self.s[i])
        return self.p[i].lerp(self.p[i + 1], t)

    def q(self, s, v, z=0.0):
        """point at station s, lateral offset v (right of travel), height z above road surface"""
        return self.at(s) + self.r * v + Vector((0, 0, z))

    def stations(self, s0, s1, step):
        n = max(1, int(math.ceil((s1 - s0) / step)))
        return [s0 + (s1 - s0) * i / n for i in range(n + 1)]

    def strip(self, B, v0, v1, z0, z1, mat, col, s0=0.0, s1=None, step=3.0, bottom=True):
        """rectangular-section bar following the deck"""
        S = self.stations(s0, self.L if s1 is None else s1, step)
        for a, b in zip(S, S[1:]):
            c = [[self.q(s, v0, z0), self.q(s, v1, z0), self.q(s, v1, z1), self.q(s, v0, z1)] for s in (a, b)]
            p, n = c
            B.face((p[3], p[2], n[2], n[3]), mat, col)   # top
            if bottom:
                B.face((p[0], n[0], n[1], p[1]), mat, col)
            B.face((p[1], n[1], n[2], p[2]), mat, col)   # right
            B.face((p[0], p[3], n[3], n[0]), mat, col)   # left
        for s, rev in ((S[0], False), (S[-1], True)):
            f = [self.q(s, v0, z0), self.q(s, v1, z0), self.q(s, v1, z1), self.q(s, v0, z1)]
            B.face(f[::-1] if rev else f, mat, col)


def w_beam(B, D, v, face, s0, s1):
    """corrugated guard-rail beam; `face` = +1/-1 lateral direction the ridges point to (towards traffic)"""
    prof = [(0.0, 0.42), (0.05, 0.47), (0.005, 0.56), (0.05, 0.66), (0.0, 0.73)]
    S = D.stations(s0, s1, 2.0)
    for a, b in zip(S, S[1:]):
        for (o0, z0), (o1, z1) in zip(prof, prof[1:]):
            q = [D.q(a, v + face * o0, z0), D.q(b, v + face * o0, z0), D.q(b, v + face * o1, z1),
                 D.q(a, v + face * o1, z1)]
            B.face(q, 'metal', '#aeb3b6')
            B.face(q[::-1], 'metal', '#8d9295')


def guardrail(B, D, v, face, s0, s1):
    w_beam(B, D, v, face, s0, s1)
    for s in D.stations(s0, s1, 2.0):
        p = D.q(s, v - face * 0.07)
        B.box(p.x, p.y, p.z - 0.15, p.z + 0.74, 0.07, 0.11, 'metal', '#8f9497', math.atan2(D.d.y, D.d.x))
    S = D.stations(s0, s1, 4.0)
    for a, b in zip(S, S[1:]):
        cs(D.q(a, v).xy, D.q(b, v).xy, 0.1, D.at(a).z - 0.2, D.at(a).z + 0.75)


def pedestrian_rail(B, D, v, col, s0, s1, bars=True, base=0.14):
    h = 1.1
    for s in D.stations(s0, s1, 2.0):
        p = D.q(s, v)
        B.box(p.x, p.y, p.z + base - 0.2, p.z + base + h + 0.03, 0.07, 0.07, 'metal', col, math.atan2(D.d.y, D.d.x),
              0.008)
    S = D.stations(s0, s1, 2.0)
    for a, b in zip(S, S[1:]):
        B.beam(D.q(a, v, base + h), D.q(b, v, base + h), 0.08, 0.05, 'metal', col, 0.01)
        if bars:
            B.beam(D.q(a, v, base + h - 0.14), D.q(b, v, base + h - 0.14), 0.035, 0.03, 'metal', col)
            B.beam(D.q(a, v, base + 0.14), D.q(b, v, base + 0.14), 0.04, 0.035, 'metal', col)
            n = int((b - a) / 0.14)
            for i in range(1, n):
                s = a + (b - a) * i / n
                B.tube([D.q(s, v, base + 0.14), D.q(s, v, base + h - 0.14)], 0.011, 'metal', col, seg=4, caps=False)
        else:
            for z in (h * 0.55, h * 0.18):
                B.tube([D.q(a, v, base + z), D.q(b, v, base + z)], 0.035, 'metal', col, seg=8, caps=False)
        cs(D.q(a, v).xy, D.q(b, v).xy, 0.08, D.at(a).z - 0.2, D.at(a).z + base + h)


def substructure(B, D, piers):
    hw = D.w / 2
    conc, dark = '#b9b6ae', '#8f8c84'
    # girders and cross-beams under the slab
    for k in range(4):
        v = -hw + 1.3 + k * (D.w - 2.6) / 3
        D.strip(B, v - 0.22, v + 0.22, -D.t - 0.55, -D.t + 0.02, 'concrete', dark, step=4.0)
    ang = math.atan2(D.d.y, D.d.x)
    for t in piers:
        s = D.L * t
        c = D.at(s)
        g = lib.ground(c.x, c.y)
        cap = c.z - D.t - 0.55
        B.beam(D.q(s, -hw + 0.7, -D.t - 0.8), D.q(s, hw - 0.7, -D.t - 0.8), 1.25, 0.5, 'concrete', conc, 0.04)
        half = hw - 1.6
        pts = [(half * -1, -0.45), (half, -0.45), (half + 0.42, -0.2), (half + 0.55, 0.0), (half + 0.42, 0.2),
               (half, 0.45), (-half, 0.45), (-half - 0.42, 0.2), (-half - 0.55, 0.0), (-half - 0.42, -0.2)]
        poly = [(c.x + D.r.x * v + D.d.x * u, c.y + D.r.y * v + D.d.y * u) for v, u in pts]
        # shaft in three stacked pieces, so that the damp waterline band never shares a surface with it
        B.prism(poly, min(g - 1.2, -3.0), -1.75, 'concrete', conc, top=False)
        B.prism(poly, -1.75, -1.15, 'concrete', '#6d6a5c', top=False)
        B.prism(poly, -1.15, cap - 0.3, 'concrete', conc, top=True)
        lib_poly = lib.ccw(poly)
        U.cp(lib_poly, min(g - 1.2, -3.0), cap)
    for s, sg in ((0.0, 1), (D.L, -1)):
        # abutment: seat block, wing walls
        c = D.at(s)
        inner = s + sg * 1.6
        g = min(lib.ground(*D.q(inner, -hw).xy), lib.ground(*D.q(inner, hw).xy), lib.ground(*D.at(inner).xy))
        a, b = sorted((s - sg * 0.7, s + sg * 1.1))
        D.strip(B, -hw + 0.15, hw - 0.15, min(g - 1.0, c.z - 2.2) - c.z, -D.t + 0.03, 'concrete', conc, a, b,
                step=2.0)
        for v in (-hw + 0.3, hw - 0.3):
            p0, p1 = D.q(s - sg * 0.2, v), D.q(s - sg * 4.0, v * 1.05)
            low = min(lib.ground(p0.x, p0.y), lib.ground(p1.x, p1.y)) - 0.8
            d = (p1 - p0)
            side = Vector((-d.y, d.x, 0)).normalized() * 0.22
            top0, top1 = c.z - 0.1, c.z - 0.25
            q = [Vector((p0.x, p0.y, low)) - side, Vector((p1.x, p1.y, low)) - side,
                 Vector((p1.x, p1.y, low)) + side, Vector((p0.x, p0.y, low)) + side]
            t = [Vector((q[0].x, q[0].y, top0)), Vector((q[1].x, q[1].y, top1)), Vector((q[2].x, q[2].y, top1)),
                 Vector((q[3].x, q[3].y, top0))]
            for i, j in ((0, 1), (1, 2), (2, 3), (3, 0)):
                f = (q[i], q[j], t[j], t[i])
                B.face(f, 'concrete', conc)
                B.face(f[::-1], 'concrete', conc)
            B.face(t, 'concrete', conc)
            B.face(t[::-1], 'concrete', conc)


def pole_lamp(B, x, n, ang):
    g = lib.ground(x, n)
    d = Vector((math.cos(ang), math.sin(ang), 0))
    B.cyl((x, n, g - 0.5), (x, n, g + 9.0), 0.17, 'concrete', '#a8a49a', 8, r2=0.11)
    top = Vector((x, n, g + 8.6))
    B.tube([top, top + d * 0.9 + Vector((0, 0, 0.45)), top + d * 1.4 + Vector((0, 0, 0.42))], 0.035, 'metal',
           '#8f9497', seg=6)
    p = top + d * 1.55 + Vector((0, 0, 0.4))
    B.box(p.x, p.y, p.z - 0.07, p.z + 0.07, 0.5, 0.22, 'metal', '#9aa0a3', ang, 0.03)
    U.cc((x, n), 0.2, g - 0.5, g + 9)


def bridge_sign(B, D, s, v, txt):
    p = D.q(s, v)
    g = min(p.z, lib.ground(p.x, p.y))
    B.cyl((p.x, p.y, g - 0.2), (p.x, p.y, p.z + 2.6), 0.035, 'metal', '#9ea2a5', 8)
    W = Wall((p - D.r * 0.55).xy, (p + D.r * 0.55).xy)
    if W.N.dot(D.d) > 0:
        W = Wall((p + D.r * 0.55).xy, (p - D.r * 0.55).xy)
    z = p.z + 2.3
    W.slab(B, [(0.0, z - 0.34), (1.1, z - 0.34), (1.1, z + 0.34), (0.0, z + 0.34)], 0.035, 0.055, 'paint', '#1d5c9e',
           back=True)
    U.text(B, W, txt, 0.55, z + 0.1, 0.26, '#ffffff', 0.062, maxw=0.95)
    U.text(B, W, 'rzeka', 0.55, z - 0.17, 0.17, '#ffffff', 0.062)


def koscielna(B, D):
    hw = D.w / 2
    # slab: slightly below the road mesh, sidewalks 2 cm above the road plane (paving comes from roads.glb)
    D.strip(B, -D.rw / 2, D.rw / 2, -D.t, -0.04, 'concrete', '#a5a29a')
    for sg in (-1, 1):
        a, b = sorted((sg * D.rw / 2, sg * (hw - 0.3)))
        D.strip(B, a, b, -D.t, 0.02, 'concrete', '#a5a29a')
        a, b = sorted((sg * (hw - 0.3), sg * (hw + 0.06)))
        D.strip(B, a, b, -D.t - 0.04, 0.2, 'concrete', '#cfccc4')       # edge beam
        a, b = sorted((sg * (hw - 0.02), sg * (hw + 0.12)))
        D.strip(B, a, b, 0.02, 0.14, 'concrete', '#d8d5cc')             # drip moulding
        guardrail(B, D, sg * (D.rw / 2 + 0.32), -sg, -4.0, D.L + 4.0)
        pedestrian_rail(B, D, sg * (hw - 0.16), '#7a352c', -1.0, D.L + 1.0, True, 0.18)
    substructure(B, D, (0.34, 0.66))
    p = D.q(-7.0, -hw - 0.8)
    pole_lamp(B, p.x, p.y, math.atan2(D.r.y, D.r.x))
    # A-frame concrete pole
    for sg in (-1, 1):
        a = D.q(D.L + 9, hw + 1.6 + sg * 0.75)
        b = D.q(D.L + 9, hw + 1.6 + sg * 0.1)
        g = lib.ground(a.x, a.y)
        B.cyl((a.x, a.y, g - 0.5), (b.x, b.y, g + 10.0), 0.16, 'concrete', '#a8a49a', 8, r2=0.11)
    bridge_sign(B, D, D.L + 3.0, hw + 0.6, 'Czarna')


def dw756(B, D):
    hw = D.w / 2
    D.strip(B, -D.rw / 2, D.rw / 2, -D.t, -0.04, 'concrete', '#a5a29a')
    for sg in (-1, 1):
        a, b = sorted((sg * D.rw / 2, sg * (hw - 0.05)))
        D.strip(B, a, b, -D.t, 0.06, 'concrete', '#b5b2aa')
        a, b = sorted((sg * (D.rw / 2 + 0.02), sg * (D.rw / 2 + 0.2)))
        D.strip(B, a, b, 0.02, 0.13, 'concrete', '#c9c6bd', bottom=False)    # kerb
        a, b = sorted((sg * (D.rw / 2 + 0.2), sg * (hw - 0.28)))
        D.strip(B, a, b, 0.03, 0.09, 'paving', '#b07260', bottom=False)      # reddish pavement
        a, b = sorted((sg * (hw - 0.28), sg * (hw + 0.1)))
        D.strip(B, a, b, -D.t - 0.04, 0.2, 'concrete', '#cfccc4')
        guardrail(B, D, sg * (D.rw / 2 + 0.3), -sg, -8.0, D.L + 8.0)
        pedestrian_rail(B, D, sg * (hw - 0.14), '#b9bec2', -1.0, D.L + 1.0, False, 0.18)
    substructure(B, D, (0.34, 0.66))
    bridge_sign(B, D, -4.0, hw + 0.4, 'Czarna')
    bridge_sign(B, D, D.L + 4.0, -hw - 0.4, 'Czarna')


def build():
    out = []
    for d in decks():
        D = Deck(d)
        B = lib.Builder()
        if 'DW756' in d['name']:
            dw756(B, D)
            out.append(B.to_object('lm_bridge_dw756'))
        else:
            koscielna(B, D)
            out.append(B.to_object('lm_bridge_koscielna'))
    return out

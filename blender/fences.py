""".venv/bin/python blender/fences.py : tools/place_fences.json -> game/world/fences.glb + data/build/colliders_fences.json"""
import json, math, os, sys, random
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, f'{ROOT}/tools']
from fences_glb import Builder
from place_common import ground

J = json.load(open(f'{ROOT}/tools/place_fences.json'))
import facades_common                                   # surveyed houses / fences replace the generated ones
J = facades_common.filter_fences(J)
B = Builder()
COL = []
random.seed(5)

def shade(c, k):
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(v * k))) for v in (r, g, b))

def pieces(pts, step):
    """dzieli lamana na przesla dlugosci ~step: (a, b, ga, gb)."""
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        if L < .25: continue
        m = max(1, round(L / step))
        for i in range(m):
            p = (a[0] + (b[0] - a[0]) * i / m, a[1] + (b[1] - a[1]) * i / m)
            q = (a[0] + (b[0] - a[0]) * (i + 1) / m, a[1] + (b[1] - a[1]) * (i + 1) / m)
            yield p, q, float(ground(*p)), float(ground(*q))

class Frame:
    """uklad przesla: u (m wzdluz), z (nad gruntem), d (w bok); gora idzie za spadkiem terenu."""
    def __init__(self, a, b, ga, gb):
        self.a, self.L = a, math.dist(a, b)
        self.d = ((b[0] - a[0]) / self.L, (b[1] - a[1]) / self.L)
        self.ga, self.gb = ga, gb
        self.ang = math.atan2(self.d[1], self.d[0])
    def __call__(self, u, z, d=0.0):
        return (self.a[0] + self.d[0] * u - self.d[1] * d, self.a[1] + self.d[1] * u + self.d[0] * d,
                self.ga + (self.gb - self.ga) * u / self.L + z)
    def box(self, u0, u1, z0, z1, d0, d1, mat, col, skip=('bottom',)):
        self_c = [self(u0, z0, d0), self(u1, z0, d0), self(u1, z0, d1), self(u0, z0, d1),
                  self(u0, z1, d0), self(u1, z1, d0), self(u1, z1, d1), self(u0, z1, d1)]
        B.hexa(self_c, mat, col, skip)
    def strip(self, u0, u1, z0, z1, mat, col, d=0.0, two=True):
        q = [self(u0, z0, d), self(u1, z0, d), self(u1, z1, d), self(u0, z1, d)]
        B.face(q, mat, col)
        if two: B.face(q[::-1], mat, col)

def post(p, g, h, s, mat, col, ang=0.0, cap=None):
    B.box(p[0], p[1], g - .35, g + h, s, s, mat, col, ang, ('bottom',) if near(p) == 0 else ('bottom', 'f', 'b'))
    if cap and near(p) == 0:
        B.box(p[0], p[1], g + h, g + h + .06, s * 1.35, s * 1.35, cap[0], cap[1], ang)

def near(p):
    """poziom szczegolu: 0 = przy Podole/rynku, 1 = dalej."""
    return 0 if math.hypot(p[0] - 10, p[1] - 30) < 230 else 1

def run(r):
    t, h, col, var, pts = r['type'], r['h'], r['col'], r['var'], r['p']
    step = dict(panel=2.45, mesh=2.6, bars=2.3, picket=2.3, hedge=2.0, wall=3.2, sheet=2.4, rail=1.5)[t]
    last = None
    for a, b, ga, gb in pieces(pts, step):
        B.at(*a)
        F = Frame(a, b, ga, gb); L = F.L; lod = near(a)
        k = random.uniform(.92, 1.06); c = shade(col, k)
        if t == 'panel':
            post(a, ga, h + .05, .15, 'concrete', shade('#a19e97', k), F.ang)
            n = 4 if lod == 0 else 2
            for i in range(n):
                z0, z1 = h * i / n, h * (i + 1) / n - .012
                if i == n - 1 and var == 0 and lod == 0:          # azurowa gora: rowne tralki pod daszkiem
                    F.box(.07, L - .07, z0, z0 + .06, -.028, .028, 'concrete_panel', c, ('bottom', 'l', 'r'))
                    for s in range(6):
                        u = .07 + (L - .14) * (s + .5) / 6
                        F.box(u - .055, u + .055, z0 + .06, z1 - .07, -.022, .022, 'concrete_panel', c, ('bottom', 'top'))
                    F.box(.07, L - .07, z1 - .07, z1, -.03, .03, 'concrete_panel', c, ('l', 'r'))
                else:
                    F.box(.07, L - .07, z0 - (.25 if i == 0 else 0), z1, -.028 - .006 * (var == 1 and i % 2), .028 + .006 * (var == 1 and i % 2),
                          'concrete_panel', c, ('bottom', 'l', 'r'))
        elif t == 'mesh':
            post(a, ga, h + .08, .07, 'concrete' if var == 0 else 'metal', '#96938b' if var == 0 else '#5b615c', F.ang)
            for z in (.08, h * .52, h - .03):
                F.strip(0, L, z, z + .022, 'metal', c)
            sp = .33 if lod == 0 else 1.3
            nv = int(L / sp)
            for i in range(1, nv):
                u = L * i / nv
                F.strip(u, u + .011, .08, h, 'metal', c)
        elif t == 'bars':
            F.box(0, L, -.35, .42, -.1, .1, 'concrete', shade(['#b9b2a4', '#8f8a82', '#c9bfa8'][var], k), ('bottom',))
            post(a, ga, h + .06, .26, ['plaster', 'concrete', 'brick_red'][var], ['#d8d0bd', '#aaa69c', '#ffffff'][var], F.ang,
                 ('concrete', '#8b877e'))
            for z in (.55, h - .2):
                B.beam(F(.13, z), F(L - .13, z), .025, .04, 'metal', col)
            sp = .18 if lod == 0 else .45
            nv = max(1, int((L - .3) / sp))
            for i in range(nv + 1):                      # prety jako plaskowniki z grotem (dwustronne)
                u = .16 + (L - .32) * i / nv
                top = h - .04 - (0 if var != 2 else .14 * math.sin(math.pi * i / nv))
                if lod == 0:
                    q = [F(u - .011, .42), F(u + .011, .42), F(u + .011, top), F(u, top + .075), F(u - .011, top)]
                    B.face(q, 'metal', col); B.face(q[::-1], 'metal', col)
                else:
                    F.strip(u - .013, u + .013, .42, top, 'metal', col)
        elif t == 'picket':
            post(a, ga, h + .1, .11, 'wood_planks', shade(col, .8), F.ang)
            base = .07
            if var == 2:                                     # na murku
                F.box(0, L, -.35, .48, -.11, .11, 'concrete', '#b8a89c', ('bottom',)); base = .5
            for z in (base + .2, h - .25):
                F.box(.05, L - .05, z, z + .07, -.04, -.012, 'wood_planks', shade(col, .85), ('bottom', 'l', 'r'))
            sp = .18 if lod == 0 else .42
            nv = max(1, int((L - .12) / sp)); w = .11 if lod == 0 else .28
            for i in range(nv):
                u = .08 + (L - .12) * i / nv
                z = h + .03 * math.sin(i * 2.3 + a[0]) - (.06 if var == 1 and i % 2 else 0)
                cc = shade(col, random.uniform(.85, 1.12))
                F.strip(u, u + w, base, z, 'wood_planks', cc, -.01, False)
                F.strip(u + w, u, base, z, 'wood_planks', cc, .01, False)
        elif t == 'sheet':                                   # blaszane przesla (var 1: romby)
            post(a, ga, h + .06, .09, 'metal', shade(col, .7), F.ang)
            F.strip(.04, L - .04, .1, h, 'metal', c)
            for z in (.08, h - .06):
                F.box(.03, L - .03, z, z + .07, -.022, .022, 'metal', shade(col, .82), ('bottom', 'l', 'r'))
            if var == 0:
                for i in range(1, int(L / .22)):
                    u = i * .22
                    F.strip(u, u + .05, .15, h - .06, 'metal', shade(col, 1.18), -.012, False)
                    F.strip(u + .05, u, .15, h - .06, 'metal', shade(col, 1.18), .012, False)
            else:
                um, zm, w, hh = L / 2, h * .55, min(.55, L * .3), h * .3
                for d_ in (-.014, .014):
                    q = [(um - w, zm), (um, zm - hh), (um + w, zm), (um, zm + hh)]
                    for p0, p1 in zip(q, q[1:] + q[:1]):
                        B.beam(F(p0[0], p0[1], d_), F(p1[0], p1[1], d_), .012, .05, 'metal', '#8e9396')
        elif t == 'rail':
            post(a, ga, h, .05, 'metal', col, F.ang)
            for z in (h - .05, h * .55):
                B.beam(F(0, z), F(L, z), .035, .035, 'metal', col)
            for i in range(1, 6):
                F.strip(L * i / 6, L * i / 6 + .016, .08, h * .55, 'metal', col)
        elif t == 'wall' and var == 1:                       # mur z czerwonej cegly ze slupkami
            F.box(0, L, -.5, h, -.13, .13, 'brick_red', c, ('bottom',))
            F.box(0, L, h, h + .07, -.17, .17, 'concrete', '#8b877e', ('bottom',))
            post(a, ga, h + .14, .38, 'brick_red', c, F.ang, ('concrete', '#8b877e'))
        elif t == 'wall':
            F.box(0, L, -.7, h, -.17, .17, 'plaster', c, ('bottom',))
            F.box(-.02, L + .02, h, h + .09, -.25, .25, 'roof_tile', '#8a4438', ('bottom',))
        elif t == 'hedge':
            post(a, ga, .9, .05, 'metal', '#565a55', F.ang)          # siatka w zywoplocie
        last = (b, gb)
        H = h if t != 'wall' else h + .09

        COL.append({'t': 'seg', 'a': [round(a[0], 2), round(a[1], 2)], 'b': [round(b[0], 2), round(b[1], 2)],
                    'r': .17 if t == 'wall' else .35 if t == 'hedge' else .1, 'h0': round(min(ga, gb) - .3, 2), 'h1': round(max(ga, gb) + H, 2)})
    if last:
        p, g = last; B.at(*p)
        if t == 'panel': post(p, g, h + .05, .15, 'concrete', '#a19e97')
        elif t == 'mesh': post(p, g, h + .08, .07, 'metal', '#5b615c')
        elif t == 'bars': post(p, g, h + .06, .26, ['plaster', 'concrete', 'brick_red'][var], ['#d8d0bd', '#aaa69c', '#ffffff'][var], 0, ('concrete', '#8b877e'))
        elif t == 'picket': post(p, g, h + .1, .11, 'wood_planks', shade(col, .8))
        elif t == 'sheet': post(p, g, h + .06, .09, 'metal', shade(col, .7))
        elif t == 'rail': post(p, g, h, .05, 'metal', col)

def gate(q):
    a, b, h, col = q['a'], q['b'], q['h'], q['col']
    if math.dist(a, b) < .5: return
    ga, gb = float(ground(*a)), float(ground(*b)); B.at(*a)
    F = Frame(a, b, ga, gb); L = F.L
    lod = near(a)
    for p, g in ((a, ga), (b, gb)):
        post(p, g, h + .12, .16 if q.get('wicket') else .22, 'concrete', '#a39e93', F.ang,
             ('concrete', '#7f7b73') if lod == 0 else None)
    leaves = [(.14, L - .14)] if q.get('wicket') else [(.16, L / 2 - .02), (L / 2 + .02, L - .16)]
    for u0, u1 in leaves:
        if q['style'] == 'sheet':                                # blacha + zebra
            F.strip(u0, u1, .12, h, 'metal', col)
            n = max(2, int((u1 - u0) / (.3 if lod == 0 else .6)))
            for i in range(n + 1):
                x0 = u0 + (u1 - u0 - .05) * i / n
                F.strip(x0, x0 + .05, .12, h, 'metal', shade(col, 1.2), -.014, False)
                if lod == 0:
                    F.strip(x0 + .05, x0, .12, h, 'metal', shade(col, 1.2), .014, False)
            for z in (.1, h - .06):
                F.strip(u0, u1, z, z + .07, 'metal', shade(col, .8), -.018, False)
        else:
            for z in (.1, h - .14):
                F.strip(u0, u1, z, z + .05, 'metal', col)
            n = max(1, int((u1 - u0) / (.16 if lod == 0 else .34)))
            for i in range(n + 1):
                u = u0 + (u1 - u0 - .018) * i / n
                F.strip(u, u + .018, .1, h + .1 * math.sin(math.pi * i / n), 'metal', col)
    COL.append({'t': 'seg', 'a': [round(a[0], 2), round(a[1], 2)], 'b': [round(b[0], 2), round(b[1], 2)], 'r': .08,
                'h0': round(min(ga, gb) - .3, 2), 'h1': round(max(ga, gb) + h, 2)})

STAT = {}
for r in J['runs']:
    t0 = B.tris; run(r); STAT[r['type']] = STAT.get(r['type'], 0) + B.tris - t0
t0 = B.tris
for q in J['gates']:
    gate(q)
STAT['bramy'] = B.tris - t0
print(STAT)

meshes, size = B.write(f'{ROOT}/game/world/fences.glb', 'fences')
json.dump(COL, open(f'{ROOT}/data/build/colliders_fences.json', 'w'), separators=(',', ':'))
print('fences.glb: siatki %d, trojkaty %d, %.2f MB, kolizje %d' % (meshes, B.tris, size / 1e6, len(COL)))

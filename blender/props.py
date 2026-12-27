""".venv/bin/python blender/props.py : tools/place_props.json -> game/world/props.glb + data/build/colliders_props.json"""
import json, math, os, sys, random
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, f'{ROOT}/tools']
from fences_glb import Builder
from place_common import ground

J = json.load(open(f'{ROOT}/tools/place_props.json'))
import facades_common                                   # surveyed poles and clearings (data/facades)
J = facades_common.filter_props(J)
B = Builder()
COL = []
random.seed(9)

def cyl_col(x, n, r, g, h):
    COL.append({'t': 'cyl', 'c': [round(x, 2), round(n, 2)], 'r': r, 'h0': round(g - .3, 2), 'h1': round(g + h, 2)})

def seg_col(a, b, r, g, h):
    COL.append({'t': 'seg', 'a': [round(a[0], 2), round(a[1], 2)], 'b': [round(b[0], 2), round(b[1], 2)], 'r': r,
                'h0': round(g - .3, 2), 'h1': round(g + h, 2)})

def off(x, n, ang, d):
    return (x + math.cos(ang) * d, n + math.sin(ang) * d)

# ---------------------------------------------------------------- slupy
def pole(o, x, n, g):
    top, ang, kind = o['top'], o['ang'], o['kind']          # ang = kierunek poprzeczki
    along = ang - math.pi / 2
    if kind == 'zn':
        col = '#a29d91'
        for s in (-1, 1):
            B.beam((*off(x, n, along, s * .23), g - .3), (*off(x, n, along, s * .1), g + top + .15), .09, .13, 'concrete', col)
        z = .7
        while z < top - .2:
            w = .23 - .13 * z / top
            B.beam((*off(x, n, along, -w), g + z), (*off(x, n, along, w), g + z), .06, .07, 'concrete', col)
            z += .75
    else:
        mat, col, r = ('concrete', '#aaa59a', (.17, .1)) if kind == 'wir' else ('wood_planks', '#5e4a36', (.14, .09))
        if o.get('a'):                                      # A-frame: two legs across the line, meeting at the top
            for s in (-1, 1):
                B.tube([(*off(x, n, along, s * .9), g - .3), (*off(x, n, along, s * .09), g + top + .1)], [r[0] * .85, r[1] * .85], mat, col, 7, True)
            w = .9 - .81 * .45
            B.beam((*off(x, n, along, -w), g + top * .45), (*off(x, n, along, w), g + top * .45), .1, .12, mat, col)
            for s in (-1, 1):
                cyl_col(*off(x, n, along, s * .7), .16, g, 2.0)
        else:
            B.tube([(x, n, g - .3), (x, n, g + top + .1)], list(r), mat, col, 7, True)
    mv = top > 10
    hw = .85 if mv else .52
    B.beam((*off(x, n, ang, -hw), g + top - .2 if not mv else g + top + .05), (*off(x, n, ang, hw), g + top - .2 if not mv else g + top + .05),
           .06, .07, 'metal', '#54565a')
    for u, z in (((-.75, .22), (0, .5), (.75, .22)) if mv else ((-.45, -.12), (-.18, -.1), (.18, -.1), (.45, -.12))):
        p = off(x, n, ang, u)
        B.tube([(*p, g + top + z - .1), (*p, g + top + z + .02)], [.035, .045], 'metal', '#d9dbd4', 4, True)
    if o.get('brace') and kind != 'wood' and random.random() < .6:
        B.beam((*off(x, n, along, 1.6), g - .2), (*off(x, n, along, .15), g + top * .68), .1, .12, 'concrete', '#9c978c')
        cyl_col(*off(x, n, along, 1.3), .12, g, 2.0)
    if o.get('lamp') is not None:
        a = o['lamp']; z = g + top - 1.0
        p1, p2 = off(x, n, a, .12), off(x, n, a, 1.15)
        B.beam((*p1, z), (*p2, z + .35), .045, .045, 'metal', '#8d9196')
        head = off(x, n, a, 1.4)
        B.box(*head, z + .26, z + .42, .56, .24, 'metal', '#a9adb0', a, ())
        B.box(*head, z + .24, z + .26, .4, .16, 'paint', '#cfd2c8', a, ('top',))
    cyl_col(x, n, .26 if kind == 'zn' else .17, g, top)

def lamp(o, x, n, g):
    a = o['ang']
    B.tube([(x, n, g - .2), (x, n, g + 6.4)], [.1, .065], 'metal', '#83878c', 8)
    B.tube([(x, n, g + 6.4), (*off(x, n, a, .18), g + 6.85), (*off(x, n, a, .65), g + 7.05), (*off(x, n, a, 1.0), g + 7.05)], .045, 'metal', '#83878c', 6)
    h = off(x, n, a, 1.25)
    B.cyl(*h, g + 6.95, g + 7.1, .3, 'metal', '#70757a', 12)
    B.cyl(*h, g + 6.93, g + 6.95, .22, 'paint', '#d5d8cc', 12, cap=False)
    cyl_col(x, n, .11, g, 6.5)

# ---------------------------------------------------------------- litery i znaki
FONT = {  # odcinki w polu 4 x 6
    'A': '00-04 04-26 26-44 44-40 02-42', 'B': '00-06 06-36 36-45 45-44 44-33 33-03 33-42 42-41 41-30 30-00', 'C': '45-36 36-16 16-05 05-01 01-10 10-30 30-41',
    'D': '00-06 06-26 26-44 44-42 42-20 20-00', 'E': '46-06 06-00 00-40 03-33', 'G': '45-36 36-16 16-05 05-01 01-10 10-30 30-41 41-43 43-23',
    'H': '00-06 40-46 03-43', 'I': '20-26', 'J': '46-41 41-30 30-10 10-01', 'K': '00-06 03-46 13-40', 'L': '06-00 00-40', 'Ł': '06-00 00-40 02-34',
    'M': '00-06 06-23 23-46 46-40', 'N': '00-06 06-40 40-46', 'O': '01-05 05-16 16-36 36-45 45-41 41-30 30-10 10-01',
    'P': '00-06 06-36 36-45 45-44 44-33 33-03', 'R': '00-06 06-36 36-45 45-44 44-33 33-03 23-40',
    'S': '45-36 36-16 16-05 05-04 04-13 13-33 33-42 42-41 41-30 30-10 10-01', 'T': '06-46 26-20', 'U': '06-01 01-10 10-30 30-41 41-46',
    'W': '06-10 10-23 23-30 30-46', 'Y': '06-23 46-23 23-20', 'Z': '06-46 46-00 00-40', ' ': '',
    '1': '15-26 26-20', '4': '30-36 36-02 02-42', '6': '46-16 16-05 05-01 01-10 10-30 30-41 41-42 42-33 33-03', '7': '06-46 46-10', '2': '05-16 16-36 36-45 45-44 44-00 00-40', '3': '06-46 46-23 23-42 42-41 41-30 30-10 10-01', '5': '46-06 06-03 03-33 33-42 42-41 41-30 30-10 10-01', '8': '16-05 05-04 04-13 13-33 33-44 44-45 45-36 36-16 13-02 02-01 01-10 10-30 30-41 41-42 42-33', '9': '10-30 30-41 41-45 45-36 36-16 16-05 05-04 04-13 13-33 33-44', '0': '01-05 05-16 16-36 36-45 45-41 41-30 30-10 10-01',
}
class Plane:
    def __init__(self, x, n, z, f):
        self.x, self.n, self.z, self.f = x, n, z, (math.cos(f), math.sin(f))
    def p(self, u, z, d):
        fx, fn = self.f
        return (self.x - fn * u + fx * d, self.n + fx * u + fn * d, self.z + z)
    def poly(self, pts, col, d, mat='paint'):
        B.face([self.p(u, z, d) for u, z in pts], mat, col)
    def rect(self, u0, z0, u1, z1, col, d):
        self.poly([(u0, z0), (u1, z0), (u1, z1), (u0, z1)], col, d)
    def line(self, a, b, w, col, d):
        du, dz = b[0] - a[0], b[1] - a[1]; l = math.hypot(du, dz) or 1
        px, pz = -dz / l * w / 2, du / l * w / 2; ex, ez = du / l * w / 2, dz / l * w / 2
        self.poly([(a[0] - ex - px, a[1] - ez - pz), (b[0] + ex - px, b[1] + ez - pz), (b[0] + ex + px, b[1] + ez + pz),
                   (a[0] - ex + px, a[1] - ez + pz)], col, d)
    def text(self, s, u, z, h, col, d):
        k = h / 6; adv = k * 5.3
        u0 = u - adv * len(s) / 2 + k * .65
        for i, ch in enumerate(s):
            acc = ch in 'ÓŃŚĆŹ'
            base = {'Ó': 'O', 'Ń': 'N', 'Ś': 'S', 'Ć': 'C', 'Ź': 'Z', 'Ż': 'Z', 'Ą': 'A', 'Ę': 'E'}.get(ch, ch)
            x0 = u0 + i * adv; y0 = z - h / 2
            if ch in 'ĄĘ':
                self.line((x0 + 4 * k, y0), (x0 + 3.2 * k, y0 - 1.1 * k), k, col, d)
                self.line((x0 + 3.2 * k, y0 - 1.1 * k), (x0 + 4.3 * k, y0 - 1.3 * k), k * .8, col, d)
            if ch == 'Ż':
                self.line((x0 + 1.6 * k, y0 + 7.2 * k), (x0 + 2.4 * k, y0 + 7.2 * k), k, col, d)
            for st in FONT[base].split():
                a, b = st.split('-')
                self.line((u0 + i * adv + int(a[0]) * k, z - h / 2 + int(a[1]) * k), (u0 + i * adv + int(b[0]) * k, z - h / 2 + int(b[1]) * k),
                          k * 1.05, col, d)
            if acc:
                self.line((u0 + i * adv + 1.6 * k, z + h / 2 + .9 * k), (u0 + i * adv + 3 * k, z + h / 2 + 2 * k), k, col, d)

def ngon(n, r, rot=0.0, cz=0.0):
    return [(r * math.cos(rot + 2 * math.pi * i / n), cz + r * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]

WHITE, RED, BLUE, YEL, BLK, GRN = '#e9e9e4', '#b3161c', '#1553a4', '#f1c40f', '#161616', '#17703c'

BACK, RAIL = '#454c55', '#343a41'     # plain matt galvanised back, thin mounting rails (cool grey: the sun is warm)

def board(pl, pts, col):
    """tarcza: lico + szary tyl."""
    pl.poly(pts, col, .045)
    pl.poly(pts[::-1], BACK, .035, 'rubber')      # rubber = the matt plain material: no sheen against the low sun

def lamp_street(o, x, n, g):
    """grey steel street lamp (Sienienskiego, 2024): tapered pole, short arm towards the road, flat oval LED head;
    "curved": the arm bends over smoothly, otherwise it is a straight strut with a brace. Signs can hang on the pole"""
    a, top, grey = o['ang'], o['top'], '#8a8f94'
    B.tube([(x, n, g - .2), (x, n, g + 2.0), (x, n, g + top - .45)], [.095, .085, .055], 'metal', grey, 8, True)
    if o.get('curved'):
        arm = [(0, -.45), (.05, -.2), (.18, -.02), (.42, .11), (.75, .19), (1.1, .2)]
    else:
        arm = [(0, -.45), (0, -.3), (1.05, .2)]
        B.beam((x, n, g + top - .02), (*off(x, n, a, .55), g + top - .05), .025, .025, 'metal', grey)
        B.tube([(x, n, g + top - .45), (x, n, g + top)], .05, 'metal', grey, 6, True)
    B.tube([(*off(x, n, a, u), g + top + z) for u, z in arm], .04, 'metal', grey, 6, True)
    u1, z1 = arm[-1]
    for u, z, r, h, c in ((.3, .0, .2, .07, '#777c82'), (.3, -.035, .15, .04, '#d6d9d2'), (.3, .065, .13, .035, '#777c82')):
        B.tube([(*off(x, n, a, u1 + u - .24), g + top + z1 + z - .005), (*off(x, n, a, u1 + u + .24), g + top + z1 + z + .015)],
               [h * .9, h], 'metal', c, 4, True)
        ring = [(u1 + u + r * 1.45 * math.cos(t), r * .8 * math.sin(t)) for t in [i * math.pi / 6 for i in range(12)]]
        side = a + math.pi / 2
        pts3 = [(*off(*off(x, n, a, pu), side, pv), g + top + z1 + z + .02) for pu, pv in ring]
        for i in range(12):
            B.beam(pts3[i], pts3[(i + 1) % 12], .05, h, 'metal', c)
        for i in range(1, 6):                                   # close the oval
            B.beam(pts3[i], pts3[12 - i], (r * .8 * 2) / 6, h, 'metal', c)
    cyl_col(x, n, .11, g, top)
    for q in o.get('signs') or []:
        sign(dict(sign=q['sign'], ang=math.radians(90 - q.get('face', 0))), x, n, g, q.get('z', 2.3), post=False)

def sign(o, x, n, g, hz=2.25, post=True):
    s, f = o['sign'], o['ang']
    hz, post = o.get('hz', hz), o.get('post', post)
    h = hz + (.95 if s.startswith('town') else .45)
    if post:
        B.tube([(x, n, g - .2), (x, n, g + h)], .032, 'metal', '#9a9ea2', 5, True)
        cyl_col(x, n, .05, g, 2.2)
    else:                                                     # hung on a thicker pole: the plate stands clear of it
        x, n = off(x, n, f, .09)
    pl = Plane(x, n, g + hz, f)
    for dz in ((-.14, .14) if not s.startswith('town') else (.2, .5, -.3)):
        pl.poly([(.2, dz - .009), (-.2, dz - .009), (-.2, dz + .009), (.2, dz + .009)], RAIL, .02, 'rubber')
    if s == 'stop':
        o8 = ngon(8, .45, math.pi / 8); board(pl, o8, WHITE); pl.poly(ngon(8, .41, math.pi / 8), RED, .056); pl.text('STOP', 0, 0, .25, WHITE, .066)
    elif s == 'yield':
        tri = [(0, -.45), (.52, .42), (-.52, .42)]; board(pl, tri, RED); pl.poly([(0, -.27), (.34, .31), (-.34, .31)], YEL, .056)
    elif s == 'crossing':
        board(pl, [(-.38, -.38), (.38, -.38), (.38, .38), (-.38, .38)], BLUE)
        pl.poly([(-.32, -.26), (.32, -.26), (0, .31)], WHITE, .056)
        pl.poly(ngon(8, .042, cz=.14), BLK, .066)
        pl.line((0, .09), (-.015, -.06), .06, BLK, .066)
        for a, b in (((-.015, -.05), (-.1, -.19)), ((-.015, -.05), (.07, -.19)), ((-.005, .06), (-.09, -.02)), ((0, .06), (.09, .0))):
            pl.line(a, b, .033, BLK, .066)
        for u in (-.17, -.05, .07):
            pl.line((u, -.22), (u + .07, -.22), .018, BLK, .066)
    elif s.startswith('town'):
        board(pl, [(-.62, .05), (.62, .05), (.62, .65), (-.62, .65)], GRN)
        for u0, z0, u1, z1 in ((-.595, .072, .595, .1), (-.595, .6, .595, .628), (-.595, .1, -.567, .6), (.567, .1, .595, .6)):
            pl.rect(u0, z0, u1, z1, WHITE, .062)
        pl.text('RAKÓW', 0, .35, .23, WHITE, .064)
        board(pl, [(-.62, -.6), (.62, -.6), (.62, .0), (-.62, .0)], WHITE)
        sky = [(-.5, -.48), (-.5, -.3), (-.4, -.3), (-.4, -.2), (-.28, -.2), (-.28, -.36), (-.18, -.36), (-.1, -.24), (-.02, -.36), (.04, -.36),
               (.04, -.12), (.1, -.06), (.16, -.12), (.16, -.34), (.3, -.34), (.3, -.22), (.5, -.22), (.5, -.48)]
        for (u0, z0), (u1, z1) in zip(sky[1:-1], sky[2:-1]):
            if u1 > u0:
                pl.poly([(u0, -.48), (u1, -.48), (u1, z1), (u0, z0)], BLK, .056)
        if s == 'town_out':
            pl.line((-.56, .1), (.56, .6), .07, RED, .075); pl.line((-.56, -.55), (.56, -.05), .07, RED, .075)
    elif s.startswith('limit'):
        board(pl, ngon(20, .4), RED); pl.poly(ngon(20, .31), WHITE, .056); pl.text(s[5:] or '40', 0, 0, .27, BLK, .066)
    elif s in ('curve_right', 'curve_left', 'children'):
        board(pl, [(-.52, -.4), (.52, -.4), (0, .48)], RED); pl.poly([(-.4, -.33), (.4, -.33), (0, .34)], YEL, .056)
        if s == 'children':
            for cu, sc in ((-.1, 1.0), (.11, .8)):
                pl.poly([(cu + .035 * sc * math.cos(t), -.27 + .28 * sc + .035 * sc * math.sin(t)) for t in [i * math.pi / 4 for i in range(8)]], BLK, .066)
                pl.line((cu, -.27 + .24 * sc), (cu, -.27 + .12 * sc), .045 * sc, BLK, .066)
                pl.line((cu, -.27 + .12 * sc), (cu - .06 * sc, -.27), .03, BLK, .066); pl.line((cu, -.27 + .12 * sc), (cu + .06 * sc, -.27), .03, BLK, .066)
        else:
            d = 1 if s == 'curve_right' else -1
            path = [(-.05 * d, -.26), (-.05 * d, -.1), (-.02 * d, 0), (.07 * d, .07), (.13 * d, .09)]
            for p0, p1 in zip(path, path[1:]):
                pl.line(p0, p1, .055, BLK, .066)
            pl.poly([(.19 * d, .1), (.09 * d, .17), (.1 * d, .01)][::d], BLK, .066)
    elif s == 'school':                                       # T-27 plate under a crossing sign: child on yellow
        board(pl, [(-.3, -.3), (.3, -.3), (.3, .3), (-.3, .3)], YEL)
        pl.poly([(.035 * math.cos(t), .14 + .035 * math.sin(t)) for t in [i * math.pi / 4 for i in range(8)]], BLK, .056)
        for p0, p1 in (((0, .09), (.02, -.03)), ((.02, -.03), (-.09, -.18)), ((.02, -.03), (.1, -.17)), ((.0, .07), (-.1, .02)), ((0, .06), (.11, .09))):
            pl.line(p0, p1, .04, BLK, .066)
    elif s == 'priority':
        board(pl, ngon(4, .46), WHITE); pl.poly(ngon(4, .41), BLK, .055); pl.poly(ngon(4, .38), WHITE, .064); pl.poly(ngon(4, .29), YEL, .073)
    elif s == 'bus':
        board(pl, [(-.36, -.36), (.36, -.36), (.36, .36), (-.36, .36)], BLUE)
        pl.rect(-.26, -.12, .26, .17, WHITE, .056)
        for i in range(4):
            pl.rect(-.22 + i * .115, .03, -.13 + i * .115, .12, BLUE, .066)
        for u in (-.15, .15):
            pl.poly(ngon(10, .065, cz=-.14) if False else [(u + .065 * math.cos(a), -.14 + .065 * math.sin(a)) for a in [i * math.pi / 5 for i in range(10)]], WHITE, .066)

def dirsign(o, x, n, g):
    f = o['ang']; names = o['names']
    W = max(len(t) for t, _ in names) * .17 + .55
    u = (-math.sin(f), math.cos(f))
    for sgn in (-1, 1):
        px, pn = x + u[0] * sgn * (W / 2 - .2), n + u[1] * sgn * (W / 2 - .2)
        B.tube([(px, pn, g - .2), (px, pn, g + 1.75 + len(names) * .42)], .032, 'metal', '#9a9ea2', 5, True)
        cyl_col(px, pn, .05, g, 2.2)
    pl = Plane(x, n, g, f)
    for k, (txt, arrow) in enumerate(names):          # arrow: -1 w lewo, 1 w prawo, 0 prosto
        z = 1.75 + (len(names) - 1 - k) * .42
        board(pl, [(-W / 2, z), (W / 2, z), (W / 2, z + .38), (-W / 2, z + .38)], GRN)
        for u0, z0, u1, z1 in ((-W / 2 + .02, z + .02, W / 2 - .02, z + .04), (-W / 2 + .02, z + .34, W / 2 - .02, z + .36)):
            pl.rect(u0, z0, u1, z1, WHITE, .058)
        side = -1 if arrow < 0 else 1
        pl.text(txt, -side * .14, z + .185, .19, WHITE, .064)
        a = side * (W / 2 - .17)
        if arrow == 0:
            pl.line((a, z + .08), (a, z + .28), .035, WHITE, .066)
            pl.line((a - .07, z + .21), (a, z + .3), .035, WHITE, .066); pl.line((a + .07, z + .21), (a, z + .3), .035, WHITE, .066)
        else:
            pl.line((a - .09, z + .19), (a + .09, z + .19), .035, WHITE, .066)
            pl.line((a + side * .02, z + .27), (a + side * .1, z + .19), .035, WHITE, .066)
            pl.line((a + side * .02, z + .11), (a + side * .1, z + .19), .035, WHITE, .066)

def treebed(o, x, n, g):
    a = o['ang']; ca, sa = math.cos(a), math.sin(a)
    q = [(x + ca * i - sa * j, n + sa * i + ca * j) for i, j in ((-.85, -.85), (.85, -.85), (.85, .85), (-.85, .85))]
    for p0, p1 in zip(q, q[1:] + q[:1]):
        B.beam((*p0, g + .05), (*p1, g + .05), .14, .16, 'concrete', '#b9b5ac')
    B.face([(*p, g + .045) for p in q], 'g_dirt', '#8a7a66')

def bollard(o, x, n, g):
    B.tube([(x, n, g - .1), (x, n, g + .78)], .06, 'metal', '#3f4447', 6, True)
    B.tube([(x, n, g + .78), (x, n, g + .84)], .062, 'paint', '#c8cacb', 6, True)
    B.tube([(x, n, g + .84), (x, n, g + .9)], .058, 'metal', '#3f4447', 6, True)
    cyl_col(x, n, .08, g, .9)

# ---------------------------------------------------------------- reszta
def shelter(o, x, n, g):
    a = o['ang']; t = a + math.pi / 2                       # a = przod (ku drodze), t = wzdluz
    def q(u, d, z): return (x + math.cos(t) * u + math.cos(a) * d, n + math.sin(t) * u + math.sin(a) * d, g + z)
    for u in (-1.6, 0, 1.6):
        for d in (-.65, .65):
            if u == 0 and d > 0: continue
            B.beam(q(u, d, -.2), q(u, d, 2.35), .08, .08, 'metal', '#4a4f55')
    B.box(x, n, g + 2.35, g + 2.45, 3.6, 1.7, 'metal', '#6c3a34', t, ())
    for u0, u1 in ((-1.55, -.04), (.04, 1.55)):
        pts = [q(u0, -.65, .35), q(u1, -.65, .35), q(u1, -.65, 2.0), q(u0, -.65, 2.0)]
        B.face(pts, 'glass', None); B.face(pts[::-1], 'glass', None)
    for u in (-1.6, 1.6):
        pts = [q(u, -.65, .35), q(u, .2, .35), q(u, .2, 2.0), q(u, -.65, 2.0)]
        B.face(pts, 'glass', None); B.face(pts[::-1], 'glass', None)
    B.box(*q(0, -.42, 0)[:2], g + .42, g + .48, 2.6, .34, 'wood_planks', '#8a6a45', t, ())
    seg_col(q(-1.6, -.65, 0)[:2], q(1.6, -.65, 0)[:2], .08, g, 2.3)
    for u in (-1.6, 1.6):
        seg_col(q(u, -.65, 0)[:2], q(u, .2, 0)[:2], .08, g, 2.3)

def hydrant(o, x, n, g):
    B.cyl(x, n, g - .1, g + .62, .085, 'paint', '#a81a1a', 8)
    B.cyl(x, n, g + .62, g + .74, .11, 'paint', '#8c1414', 8, r2=.05)
    B.beam((x - .15, n, g + .48), (x + .15, n, g + .48), .09, .09, 'paint', '#a81a1a', True)
    B.cyl(x, n, g - .05, g + .05, .13, 'metal', '#4a4a48', 8)
    cyl_col(x, n, .12, g, .75)

def bench(o, x, n, g):
    a = o['ang']; t = a + math.pi / 2
    def q(u, d, z): return (x + math.cos(t) * u + math.cos(a) * d, n + math.sin(t) * u + math.sin(a) * d, g + z)
    for u in (-.75, .75):
        B.beam(q(u, .16, 0), q(u, .16, .43), .06, .06, 'metal', '#242528')
        B.beam(q(u, -.18, 0), q(u, -.3, .9), .06, .06, 'metal', '#242528')
    for d in (-.14, .0, .14):
        B.beam(q(-.85, d, .45), q(.85, d, .45), .11, .035, 'wood_planks', '#8c5f38', True)
    for z in (.63, .8):
        B.beam(q(-.85, -.19 - (z - .45) * .25, z), q(.85, -.19 - (z - .45) * .25, z), .03, .12, 'wood_planks', '#8c5f38', True)
    seg_col(q(-.85, 0, 0)[:2], q(.85, 0, 0)[:2], .25, g, .9)

def bin_(o, x, n, g):
    B.cyl(x, n, g, g + .85, .22, 'concrete', '#8f8c84', 10, r2=.26)
    B.cyl(x, n, g + .85, g + .9, .28, 'metal', '#33373a', 10)
    cyl_col(x, n, .28, g, .9)

def wheelie(o, x, n, g):
    a, c = o['ang'], o['col']
    B.box(x, n, g + .06, g + 1.0, .56, .62, 'paint', c, a)
    B.box(x, n, g + 1.0, g + 1.09, .62, .7, 'paint', c, a, ())
    for s in (-.3, .3):
        p = off(x, n, a, s)
        B.box(*off(*p, a + math.pi / 2, .26), g, g + .2, .06, .2, 'paint', '#111111', a)
    cyl_col(x, n, .34, g, 1.05)

def manhole(o, x, n, g):
    h = o['h']
    B.face([(x + .33 * math.cos(2 * math.pi * i / 10), n + .33 * math.sin(2 * math.pi * i / 10), h) for i in range(10)], 'paint', '#3b3632')
    B.face([(x + .24 * math.cos(2 * math.pi * i / 10), n + .24 * math.sin(2 * math.pi * i / 10), h + .004) for i in range(10)], 'paint', '#4f4a43')

def marker(o, x, n, g):
    a = o['ang']
    B.box(x, n, g - .1, g + .78, .12, .1, 'paint', '#dcdcd6', a)
    B.box(x, n, g + .78, g + .92, .13, .11, 'paint', '#1a1a1a', a, ())
    B.box(x, n, g + .92, g + 1.0, .12, .1, 'paint', '#dcdcd6', a)
    cyl_col(x, n, .08, g, 1.0)

def barrier(o, x, n, g):
    p = o['p']
    for a, b in zip(p, p[1:]):
        ga, gb = float(ground(*a)), float(ground(*b)); B.at(*a)
        B.box(a[0], a[1], ga - .3, ga + .72, .09, .06, 'metal', '#8f9498', math.atan2(b[1] - a[1], b[0] - a[0]))
        for z, w in ((.52, .11), (.66, .11)):
            B.beam((a[0], a[1], ga + z), (b[0], b[1], gb + z), .045, w, 'metal', '#a8adb0')
        seg_col(a, b, .08, min(ga, gb), .9)

def bale(o, x, n, g):
    a = o['ang']; u = (math.cos(a), math.sin(a))
    path = [(x + u[0] * s, n + u[1] * s, g + .6) for s in (-.66, -.58, .58, .66)]
    c = '#dfe2dc' if random.random() < .8 else '#c9d3c4'
    B.tube(path, [.48, .65, .65, .48], 'paint', c, 12, True)
    B.face([(path[0][0] - u[1] * .48 * math.cos(t), path[0][1] + u[0] * .48 * math.cos(t), g + .6 + .48 * math.sin(t))
            for t in [2 * math.pi * i / 12 for i in range(12)]], 'paint', c)
    cyl_col(x, n, .7, g, 1.3)

def transformer(o, x, n, g):
    a = o['ang']
    B.box(x, n, g + o['top'] - 3.2, g + o['top'] - 2.1, .9, .7, 'metal', '#7d8588', a, ())
    for s in (-.22, 0, .22):
        p = off(x, n, a, s)
        B.cyl(*p, g + o['top'] - 2.1, g + o['top'] - 1.85, .05, 'paint', '#d9dbd4', 6)

def twigs(o, x, n, g):
    """bezlistny krzak: wachlarz cienkich, lamanych galazek."""
    R, H = o['r'], o['hgt']
    def twig(a, b, w):
        B.beam(a, b, w, w, 'wood_planks', random.choice(['#6b5a4a', '#7d6b58', '#54463a']))
    for i in range(40):
        a = random.uniform(0, 6.283); r = R * random.uniform(.35, 1.0); h = H * random.uniform(.55, 1.0)
        p0 = (x + random.uniform(-.15, .15), n + random.uniform(-.15, .15), g - .05)
        p1 = (x + math.cos(a) * r * .45, n + math.sin(a) * r * .45, g + h * .6)
        p2 = (x + math.cos(a) * r, n + math.sin(a) * r, g + h)
        twig(p0, p1, .032); twig(p1, p2, .018)
        for k in range(2):
            b = random.uniform(0, 6.283); t = random.uniform(.2, .8)
            q = tuple(p1[j] + (p2[j] - p1[j]) * t for j in range(3))
            twig(q, (q[0] + math.cos(b) * .22, q[1] + math.sin(b) * .22, q[2] + random.uniform(-.05, .2)), .012)

FN = dict(lamp_curved=lamp_street, lamp_grey=lamp_street, twigs=twigs, dirsign=dirsign, treebed=treebed, bollard=bollard, pole=pole, pole_wood=pole, lamp=lamp, sign=sign, shelter=shelter, hydrant=hydrant, bench=bench, bin=bin_, wheelie=wheelie,
          manhole=manhole, marker=marker, barrier=barrier, bale=bale, transformer=transformer)
STAT = {}
for o in J['items']:
    B.at(o['x'], o['n']); t0 = B.tris
    FN[o['t']](o, o['x'], o['n'], float(ground(o['x'], o['n'])))
    STAT[o['t']] = STAT.get(o['t'], 0) + B.tris - t0
meshes, size = B.write(f'{ROOT}/game/world/props.glb', 'props')
json.dump(COL, open(f'{ROOT}/data/build/colliders_props.json', 'w'), separators=(',', ':'))
print(STAT)
print('props.glb: siatki %d, trojkaty %d, %.2f MB, kolizje %d' % (meshes, B.tris, size / 1e6, len(COL)))

"""The two dogs of Podole 10 -> game/assets/dogs.glb (rigged, painted, fur cards).

Run:  tools/lock.sh blender /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/dogs.py
Geometry is written in the game's model space: x = dog's left, y = up, z = forward (metres), standing rest pose.
No clips are baked: the poses and gaits live in game/js/gameplay/dog_pose.js and drive these bones at runtime.
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'game/assets/dogs.glb')


def V(*a):
    return np.array(a, dtype=np.float64)


def mirror(p):
    return V(-p[0], p[1], p[2])


def bl(p):
    return Vector((p[0], -p[2], p[1]))


def smooth01(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def rgb(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def mix(c, col, w):
    w = np.clip(w, 0, 1)[:, None]
    return c * (1 - w) + np.asarray(col)[None, :] * w


def to_linear(c):
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


# ------------------------------------------------------------------ value noise in 3D
_RND = np.random.RandomState(7).rand(64, 64, 64)


def noise(p, cell):
    q = p / cell
    i = np.floor(q).astype(int)
    f = q - i
    f = f * f * (3 - 2 * f)
    out = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out = out + w * _RND[(i[:, 0] + dx) % 64, (i[:, 1] + dy) % 64, (i[:, 2] + dz) % 64]
    return out * 2 - 1


# ------------------------------------------------------------------ anatomy
# joints (head of each bone), standing
def joints(d):
    J = {'root': (V(0, 0, 0), None)}

    def add(n, p, parent):
        J[n] = (np.array(p, float), parent)

    add('hips', d['hips'], 'root')
    add('spine1', d['spine1'], 'hips')
    add('spine2', d['spine2'], 'spine1')
    add('chest', d['chest'], 'spine2')
    add('neck1', d['neck1'], 'chest')
    add('neck2', d['neck2'], 'neck1')
    add('head', d['head'], 'neck2')
    add('headEnd', d['nose'], 'head')
    add('jaw', d['jaw'], 'head')
    add('jawEnd', d['jawEnd'], 'jaw')
    for s, m in (('L', lambda p: np.array(p, float)), ('R', lambda p: mirror(p))):
        add('lid' + s, m(d['eye']), 'head')
        add('ear%s1' % s, m(d['ear'][0]), 'head')
        add('ear%s2' % s, m(d['ear'][1]), 'ear%s1' % s)
        add('ear%sEnd' % s, m(d['ear'][2]), 'ear%s2' % s)
        add('scap' + s, m(d['scap']), 'chest')
        add('hum' + s, m(d['shoulder']), 'scap' + s)
        add('fore' + s, m(d['elbow']), 'hum' + s)
        add('past' + s, m(d['wrist']), 'fore' + s)
        add('paw' + s, m(d['ballF']), 'past' + s)
        add('paw%sEnd' % s, m(d['ballF'] + V(0, -.3 * d['ballF'][1], d['toe'])), 'paw' + s)
        add('thigh' + s, m(d['hipj']), 'hips')
        add('shin' + s, m(d['knee']), 'thigh' + s)
        add('meta' + s, m(d['hock']), 'shin' + s)
        add('foot' + s, m(d['ballH']), 'meta' + s)
        add('foot%sEnd' % s, m(d['ballH'] + V(0, -.3 * d['ballH'][1], d['toe'])), 'foot' + s)
    prev = 'hips'
    for i, p in enumerate(d['tail'][:-1]):
        add('tail%d' % (i + 1), p, prev)
        prev = 'tail%d' % (i + 1)
    add('tailEnd', d['tail'][-1], prev)
    return J


class Prim:
    """tapered capsule or ellipsoid; `bone` gets the skin weight, `tag` drives the paint"""

    def __init__(self, tag, bone, a, ra, b=None, rb=None, sx=1.0, radii=None, soft=1.0):
        self.tag, self.bone, self.a, self.ra = tag, bone, np.array(a, float), ra
        self.b = None if b is None else np.array(b, float)
        self.rb = ra if rb is None else rb
        self.sx = sx
        self.radii = None if radii is None else np.array(radii, float)
        self.soft = soft

    def dist(self, p):
        if self.radii is not None:
            q = (p - self.a) / self.radii
            return (np.linalg.norm(q, axis=1) - 1) * self.radii.min()
        a, b = self.a, self.b
        q = p.copy()
        q[:, 0] = a[0] + (q[:, 0] - a[0]) / self.sx
        ab = b - a
        t = np.clip(((q - a) @ ab) / (ab @ ab), 0, 1)
        return np.linalg.norm(q - a - t[:, None] * ab, axis=1) - (self.ra + (self.rb - self.ra) * t)

    def mesh(self, bm):
        tmp = bmesh.new()
        if self.radii is not None:
            bmesh.ops.create_icosphere(tmp, subdivisions=3, radius=1)
            for v in tmp.verts:
                v.co = bl(self.a + np.array((v.co.x, v.co.z, -v.co.y)) * self.radii)
        else:
            for c, r in ((self.a, self.ra), (self.b, self.rb)):
                res = bmesh.ops.create_icosphere(tmp, subdivisions=3, radius=r)
                for v in res['verts']:
                    p = np.array((v.co.x * self.sx, v.co.z, -v.co.y)) + c
                    v.co = bl(p)
            hull = bmesh.ops.convex_hull(tmp, input=tmp.verts[:])
            bmesh.ops.delete(tmp, geom=[g for g in hull['geom_interior'] if isinstance(g, bmesh.types.BMVert)], context='VERTS')
        me = bpy.data.meshes.new('p')
        tmp.to_mesh(me)
        tmp.free()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)


def anatomy(d):
    J = joints(d)
    P = []
    j = lambda n: J[n][0]
    t = d['torso']  # (ry at hips, at middle, at chest, width factor)
    s = d['s']

    def cap(tag, bone, a, ra, b, rb, **k):
        P.append(Prim(tag, bone, a, ra, b, rb, **k))

    def ell(tag, bone, c, radii, **k):
        P.append(Prim(tag, bone, c, 0, radii=radii, **k))

    for q in d['prims']:
        kind = q[0]
        if kind == 'c':
            _, tag, bone, a, ra, b, rb, sx = q
            cap(tag, bone, a, ra, b, rb, sx=sx)
        else:
            _, tag, bone, c, radii = q
            ell(tag, bone, c, radii)
    for side in 'LR':
        k = d['leg']  # radii
        sh, el, wr, ball = j('hum' + side), j('fore' + side), j('past' + side), j('paw' + side)
        cap('shoulder', 'scap' + side, j('scap' + side), k['scap'], sh, k['sh'], sx=.62)
        cap('arm', 'hum' + side, sh, k['sh'] * .9, el, k['el'], sx=.8)
        cap('fore', 'fore' + side, el, k['el'], wr, k['wr'])
        cap('fore', 'past' + side, wr, k['wr'], ball, k['wr'])
        ell('paw', 'paw' + side, ball + V(0, -.12 * ball[1], d['toe'] * .42), k['paw'])
        for tx in (-.55, .0, .55):
            ell('paw', 'paw' + side, ball + V(tx * k['paw'][0], -.3 * ball[1], d['toe'] * .9), k['paw'] * .42)
        hp, kn, hk, bh = j('thigh' + side), j('shin' + side), j('meta' + side), j('foot' + side)
        cap('thigh', 'thigh' + side, hp, k['hip'], kn, k['knee'], sx=.66)
        cap('shin', 'shin' + side, kn, k['knee'] * .92, hk, k['hock'])
        cap('meta', 'meta' + side, hk, k['hock'], bh, k['wr'] * .95)
        ell('paw', 'foot' + side, bh + V(0, -.12 * bh[1], d['toe'] * .42), k['paw'] * .94)
        for tx in (-.55, .0, .55):
            ell('paw', 'foot' + side, bh + V(tx * k['paw'][0], -.3 * bh[1], d['toe'] * .9), k['paw'] * .4)
    tl = d['tail']
    for i in range(len(tl) - 1):
        cap('tail', 'tail%d' % (i + 1), tl[i], d['tailr'][i], tl[i + 1], d['tailr'][i + 1])
    return J, P


def grow_head(d, k):
    """the whole head, its parts and features, scaled about the head joint"""
    h = d['head']
    at = lambda p: tuple(h + (np.array(p, float) - h) * k)
    head = ('head', 'jaw')
    for key in ('prims', 'jawprims'):
        d[key] = [(q[0], q[1], q[2], at(q[3]), tuple(v * k for v in q[4]) if q[0] == 'e' else q[4] * k) + ((at(q[5]), q[6] * k, q[7]) if q[0] == 'c' else ())
                  if q[2] in head else q for q in d[key]]
    for key in ('nose', 'jaw', 'jawEnd', 'eye'):
        d[key] = np.array(at(d[key]))
    d['ear'] = [np.array(at(p)) for p in d['ear']]
    d['nosee'] = (np.array(at(d['nosee'][0])), d['nosee'][1] * k)
    return d


def lower_head(d, by):
    """a shorter neck: head and everything on it moved, the top of the neck with it"""
    move = lambda p: tuple(np.array(p, float) + by)
    for key in ('prims', 'jawprims'):
        out = []
        for q in d[key]:
            if q[2] in ('head', 'jaw'):
                q = q[:3] + (move(q[3]), q[4]) if q[0] == 'e' else q[:3] + (move(q[3]), q[4], move(q[5]), q[6], q[7])
            elif q[2] == 'neck2':
                q = q[:5] + (move(q[5]),) + q[6:]
            out.append(q)
        d[key] = out
    for key in ('head', 'nose', 'jaw', 'jawEnd', 'eye'):
        d[key] = d[key] + by
    d['neck2'] = d['neck2'] + by * .5
    d['ear'] = [p + by for p in d['ear']]
    d['nosee'] = (d['nosee'][0] + by, d['nosee'][1])
    return d


def small_spec():
    k = 1.0
    d = dict(
        name='dog_small', s=1.0,
        hips=V(0, .268, -.19), spine1=V(0, .285, -.10), spine2=V(0, .282, .01), chest=V(0, .278, .11),
        neck1=V(0, .315, .175), neck2=V(0, .372, .212), head=V(0, .425, .238), nose=V(0, .428, .382),
        jaw=V(0, .421, .278), jawEnd=V(0, .408, .352),
        eye=V(.0265, .4665, .316),
        ear=[V(.030, .492, .257), V(.068, .512, .273), V(.080, .447, .301)],
        scap=V(.045, .325, .125), shoulder=V(.066, .228, .178), elbow=V(.068, .150, .120), wrist=V(.064, .058, .140),
        ballF=V(.064, .022, .162), toe=.032,
        hipj=V(.058, .248, -.200), knee=V(.078, .160, -.130), hock=V(.068, .078, -.232), ballH=V(.068, .022, -.200),
        leg=dict(scap=.042, sh=.047, el=.040, wr=.028, paw=V(.030, .020, .034), hip=.074, knee=.041, hock=.025),
        tail=[V(0, .285, -.255), V(0, .262, -.325), V(0, .228, -.385), V(0, .19, -.44), V(0, .155, -.495)],
        tailr=[.033, .030, .028, .024, .012], torso=None)
    d['prims'] = [
        # trunk: long and low, deep chest, tucked loin
        ('c', 'body', 'hips', (0, .268, -.205), .078, (0, .283, -.11), .070, .93),
        ('c', 'body', 'spine1', (0, .283, -.11), .070, (0, .272, .0), .082, .92),
        ('c', 'body', 'spine2', (0, .272, .0), .084, (0, .262, .085), .094, .90),
        ('c', 'chest', 'chest', (0, .262, .085), .094, (0, .272, .14), .082, .90),
        ('e', 'chest', 'chest', (0, .262, .168), (.066, .078, .055)),
        ('e', 'body', 'hips', (0, .278, -.205), (.082, .072, .085)),
        # neck with ruff
        ('c', 'neck', 'neck1', (0, .285, .14), .078, (0, .385, .208), .060, .95),
        ('c', 'neck', 'neck2', (0, .37, .208), .060, (0, .438, .248), .050, 1.0),
        ('e', 'ruff', 'neck1', (0, .325, .190), (.084, .082, .064)),
        # head
        ('e', 'skull', 'head', (0, .462, .264), (.060, .050, .060)),
        ('e', 'skull', 'head', (0, .473, .285), (.048, .040, .046)),
        ('e', 'cheek', 'head', (.031, .444, .284), (.038, .034, .041)),
        ('e', 'cheek', 'head', (-.031, .444, .284), (.038, .034, .041)),
        ('c', 'muzzle', 'head', (0, .446, .303), .034, (0, .434, .360), .0235, 1.13),
        ('c', 'bridge', 'head', (0, .466, .312), .019, (0, .446, .360), .0150, 1.0),
        ('e', 'muzzle', 'head', (.012, .431, .344), (.019, .016, .027)),
        ('e', 'muzzle', 'head', (-.012, .431, .344), (.019, .016, .027)),
    ]
    d['jawprims'] = [('c', 'jaw', 'jaw', (0, .421, .288), .0190, (0, .4185, .345), .0100, 1.2)]
    d['nosee'] = (V(0, .4400, .379), V(.0122, .0098, .0092))
    d['eyer'] = .0073
    d['earw'] = (.049, .058, .015)
    d['sigma'] = .011
    d['voxel'] = .0052
    d['tris'] = 10500
    d['jit'] = .011
    d['cards'] = 1620
    for i, q in enumerate(d['prims']):
        if q[1] in ('body', 'chest'):
            d['prims'][i] = q[:3] + (q[3], tuple(v * 1.07 for v in q[4])) if q[0] == 'e' else q[:4] + (q[4] * 1.09, q[5], q[6] * 1.09, q[7])
    grow_head(d, 1.19)
    return lower_head(d, V(0, -.039, -.016))


def big_spec():
    d = dict(
        name='dog_big', s=1.7,
        hips=V(0, .515, -.335), spine1=V(0, .54, -.175), spine2=V(0, .53, .015), chest=V(0, .52, .185),
        neck1=V(0, .585, .30), neck2=V(0, .675, .365), head=V(0, .755, .41), nose=V(0, .745, .665),
        jaw=V(0, .725, .48), jawEnd=V(0, .700, .628),
        eye=V(.042, .806, .535),
        ear=[V(.074, .834, .438), V(.128, .852, .450), V(.150, .762, .492)],
        scap=V(.075, .595, .215), shoulder=V(.118, .425, .30), elbow=V(.122, .295, .205), wrist=V(.112, .115, .235),
        ballF=V(.112, .040, .270), toe=.055,
        hipj=V(.102, .48, -.36), knee=V(.135, .31, -.235), hock=V(.118, .155, -.425), ballH=V(.118, .040, -.365),
        leg=dict(scap=.072, sh=.082, el=.055, wr=.039, paw=V(.047, .034, .060), hip=.115, knee=.064, hock=.040),
        tail=[V(0, .54, -.455), V(0, .475, -.565), V(0, .39, -.65), V(0, .31, -.73), V(0, .25, -.82)],
        tailr=[.060, .058, .052, .042, .020], torso=None)
    d['prims'] = [
        ('c', 'body', 'hips', (0, .515, -.36), .135, (0, .535, -.20), .130, .95),
        ('c', 'body', 'spine1', (0, .535, -.20), .130, (0, .515, .00), .157, .93),
        ('c', 'body', 'spine2', (0, .515, .00), .160, (0, .49, .14), .185, .90),
        ('c', 'chest', 'chest', (0, .49, .14), .185, (0, .51, .235), .160, .92),
        ('e', 'chest', 'chest', (0, .485, .29), (.135, .150, .105)),
        ('e', 'body', 'hips', (0, .535, -.36), (.150, .135, .155)),
        ('c', 'neck', 'neck1', (0, .545, .245), .135, (0, .70, .375), .100, .98),
        ('c', 'neck', 'neck2', (0, .67, .365), .100, (0, .775, .435), .086, 1.0),
        ('e', 'ruff', 'neck1', (0, .61, .325), (.125, .125, .095)),
        ('e', 'skull', 'head', (0, .805, .458), (.108, .088, .100)),
        ('e', 'skull', 'head', (0, .822, .495), (.082, .066, .072)),
        ('e', 'cheek', 'head', (.050, .768, .495), (.058, .056, .072)),
        ('e', 'cheek', 'head', (-.050, .768, .495), (.058, .056, .072)),
        ('c', 'muzzle', 'head', (0, .768, .52), .058, (0, .744, .634), .038, 1.05),
        ('c', 'bridge', 'head', (0, .806, .535), .032, (0, .764, .636), .024, 1.0),
        ('e', 'muzzle', 'head', (.024, .740, .60), (.033, .030, .048)),
        ('e', 'muzzle', 'head', (-.024, .740, .60), (.033, .030, .048)),
    ]
    d['jawprims'] = [('c', 'jaw', 'jaw', (0, .722, .495), .037, (0, .712, .614), .021, 1.25)]
    d['nosee'] = (V(0, .757, .661), V(.0255, .0205, .0200))
    d['eyer'] = .0140
    d['earw'] = (.056, .050, .011)
    d['sigma'] = .020
    d['voxel'] = .0095
    d['tris'] = 10500
    d['cards'] = 1290
    d['jit'] = .020
    for i, q in enumerate(d['prims']):
        if q[1] in ('body', 'chest', 'neck', 'ruff'):
            d['prims'][i] = q[:3] + (q[3], tuple(v * 1.05 for v in q[4])) if q[0] == 'e' else q[:4] + (q[4] * 1.07, q[5], q[6] * 1.07, q[7])
    d['leg']['paw'] = d['leg']['paw'] * 1.1
    return grow_head(d, 1.09)


# ------------------------------------------------------------------ paint
def tag_weights(P, p, sharp):
    D = np.stack([pr.dist(p) for pr in P], 1)
    m = D.min(1, keepdims=True)
    E = np.exp(-(D - m) / sharp)
    tags = sorted({pr.tag for pr in P})
    W = {t: E[:, [i for i, pr in enumerate(P) if pr.tag == t]].max(1) for t in tags}
    tot = sum(W.values())
    return {t: W[t] / tot for t in W}


def paint_small(d, P, p, n):
    """golden ginger, cream chest / muzzle sides / backs of thighs, pale paws"""
    N = len(p)
    g = lambda t: W.get(t, np.zeros(N))
    W = tag_weights(P, p, .006)
    # the face rules below are written for a head at `ref` of unit size; bring head points back into that frame
    h, ref = d['head'], V(0, .425, .238)
    headw = sum((W[t] for t in ('skull', 'cheek', 'muzzle', 'bridge', 'jaw') if t in W), np.zeros(N))
    p = p + (ref + (p - h) / 1.19 - p) * np.clip(headw * 1.5, 0, 1)[:, None]
    eye = ref + (d['eye'] - h) / 1.19
    wob = noise(p, .028) * .5 + noise(p, .011) * .35
    x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    c = np.tile(rgb('#c99a6c'), (N, 1))
    c = mix(c, rgb('#dcb688'), smooth01(-.1, .6, noise(p, .06)))
    c = mix(c, rgb('#b4845a'), smooth01(.02, .09, y - .31 + wob * .02) * (z < .14) * .85)  # warmer back
    # pale underside and lower flanks
    cream = rgb('#efd9b4')
    c = mix(c, rgb('#e3bb85'), smooth01(.25, .19, y + wob * .02) * (g('body') + g('chest') + g('arm')))
    # chest bib and front of the neck
    front = smooth01(-.15, .55, n[:, 2] - n[:, 1] * .25)
    bib = front * smooth01(.405, .36, y + wob * .02) * smooth01(.10, .15, z + wob * .02) * smooth01(.075, .035, x + wob * .02)
    c = mix(c, rgb('#e9c48c'), bib * .8)
    c = mix(c, cream, bib * smooth01(.045, .02, x + wob * .025) * .8)
    # legs: lighter below, cream-white paws
    low = g('fore') + g('meta') + g('paw') + g('shin')
    c = mix(c, rgb('#dfb277'), low * smooth01(.13, .06, y + wob * .02))
    c = mix(c, rgb('#e6d3b2'), (g('paw') + g('fore') + g('meta')) * smooth01(.058, .030, y + wob * .012) * .85)
    toes = smooth01(.0032, .0008, np.minimum(np.abs(np.abs(x - d['ballF'][0]) - .0085), 1)) * (y < .032)
    c = mix(c, rgb('#8a6444'), toes * g('paw') * .75)
    # backs of the thighs and underside of the tail
    hind = smooth01(-.205, -.255, z + wob * .025) * smooth01(.31, .25, y) * smooth01(-.05, .03, x - .02) * (g('thigh') + g('body') + g('shin') + g('meta'))
    c = mix(c, rgb('#f3e5cd'), hind * 1.6)
    c = mix(c, cream, g('tail') * smooth01(.0, -.7, n[:, 1] + wob * .5) * .8)
    # ---- face
    head = g('skull') + g('cheek') + g('muzzle') + g('bridge') + g('jaw')
    c = mix(c, rgb('#c6925c'), head * .8)
    ex, ey, ez = eye
    # muzzle sides, chin, lips and cheeks cream; blaze up the bridge stays golden-pale
    side = smooth01(.446, .428, y + wob * .008) * smooth01(.29, .33, z)
    c = mix(c, rgb('#ecd0a0'), side * (g('muzzle') + g('cheek') + g('jaw') + g('bridge')) * 1.2)
    c = mix(c, rgb('#e2ae6a'), smooth01(.33, .37, z) * head * .85)
    c = mix(c, rgb('#ecd4a8'), smooth01(.33, .37, z) * head * smooth01(.450, .434, y + wob * .006))
    under = np.sqrt((x - ex * .95) ** 2 + (y - (ey - .022)) ** 2) - .014
    c = mix(c, rgb('#ecd2a6'), smooth01(.012, -.004, under + wob * .006) * head * (z > .28) * .8)
    brow = np.sqrt((x - ex * .9) ** 2 + ((y - (ey + .019)) * 1.5) ** 2)
    c = mix(c, rgb('#e2b377'), smooth01(.016, .006, brow) * head * .7)
    # dark rim round the eye and at the inner corner
    r = np.sqrt((x - ex) ** 2 + (y - ey) ** 2 + ((z - ez) * .5) ** 2)
    c = mix(c, rgb('#5a3418'), smooth01(.011, .0076, r) * (z > .29) * .85)
    tear = np.sqrt((x - ex * .62) ** 2 * 3 + (y - (ey - .009)) ** 2)
    c = mix(c, rgb('#7a4a26'), smooth01(.010, .004, tear) * (z > .30) * .6)
    # mouth line and lips
    lip = smooth01(.0026, .0006, np.abs(y - (.4245 - (z - .30) * .02))) * smooth01(.305, .33, z) * (g('muzzle') + g('jaw') + g('cheek'))
    c = mix(c, rgb('#6e4430'), lip * .8)
    c = mix(c, rgb('#3a2620'), smooth01(.375, .39, z) * smooth01(.426, .42, y) * head * .6)
    return c


def paint_big(d, P, p, n):
    """black-brown saddle, tan-rust legs, flanks and face, dark muzzle greying on top"""
    N = len(p)
    W = tag_weights(P, p, .011)
    g = lambda t: W.get(t, np.zeros(N))
    wob = noise(p, .07) * .55 + noise(p, .025) * .35
    x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    tan, rust, dark, black = rgb('#82603f'), rgb('#57402d'), rgb('#32251a'), rgb('#17130f')
    c = np.tile(rust, (N, 1))
    c = mix(c, tan, smooth01(-.2, .7, noise(p, .10)))
    # saddle: back, upper flanks, neck top
    sad = smooth01(.46, .56, y + wob * .07) * smooth01(.33, .24, z + wob * .06)
    c = mix(c, dark, smooth01(.40, .52, y + wob * .08) * (g('body') + g('chest') + g('ruff') * .5) * .85)
    c = mix(c, black, sad * (1 - g('thigh') * .7))
    neck = g('neck') + g('ruff')
    c = mix(c, dark, neck * .75)
    c = mix(c, black, neck * smooth01(.62, .72, y + wob * .05))
    c = mix(c, tan, (g('chest') + neck) * smooth01(.0, .7, n[:, 2] - n[:, 1] * .4) * smooth01(.66, .57, y + wob * .05))
    c = mix(c, rgb('#a58766'), smooth01(.40, .33, y + wob * .04) * (g('chest') + g('body')) * .8)
    # legs tan, paws paler
    legs = g('arm') + g('fore') + g('shin') + g('meta') + g('paw') + g('shoulder') * .4
    c = mix(c, tan, legs)
    c = mix(c, rgb('#a58764'), (g('fore') + g('meta') + g('paw')) * smooth01(.20, .08, y + wob * .04))
    c = mix(c, rgb('#d8c4a2'), g('paw') * smooth01(.045, .02, y + wob * .01) * .7)
    c = mix(c, dark, (g('thigh') + g('shoulder')) * smooth01(.42, .52, y + wob * .06) * .8)
    c = mix(c, black, g('tail') * smooth01(-.5, .4, n[:, 1] + n[:, 2] * -.3 + wob * .6))
    # ---- face
    head = g('skull') + g('cheek') + g('muzzle') + g('bridge') + g('jaw')
    ex, ey, ez = d['eye']
    c = mix(c, rgb('#594028'), head)
    c = mix(c, black, g('skull') * smooth01(.845, .875, y + wob * .02) * .85)
    c = mix(c, dark, smooth01(.052, .018, x + wob * .01) * smooth01(.79, .83, y) * head * .8)  # dark centre of the forehead
    c = mix(c, tan, (g('cheek') + g('skull') * .5) * smooth01(.80, .76, y + wob * .02))
    # tan "eyebrow" dots
    brow = np.sqrt((x - ex * 1.0) ** 2 + ((y - (ey + .036)) * 1.3) ** 2)
    c = mix(c, rgb('#c08a4c'), smooth01(.030, .012, brow + wob * .008) * head * (z > .47))
    mask = smooth01(.565, .60, z + wob * .012)  # dark muzzle
    c = mix(c, black, mask * head * .93)
    # greyed, paler whisker pads and stripe up the nose bridge
    pad = np.sqrt(((x - .034) * 1.1) ** 2 + (y - .745) ** 2 + ((z - .60) * .65) ** 2)
    c = mix(c, rgb('#a8957c'), smooth01(.048, .018, pad + wob * .016) * head * (.75 + noise(p, .006) * .5))
    stripe = smooth01(.022, .006, x + wob * .008) * smooth01(.56, .59, z) * smooth01(.77, .79, y)
    c = mix(c, rgb('#8f7860'), stripe * head * .8)
    chin = smooth01(.725, .70, y) * smooth01(.54, .60, z) * head
    c = mix(c, rgb('#8c7c68'), chin * (.6 + noise(p, .008) * .6))
    r = np.sqrt((x - ex) ** 2 + (y - ey) ** 2 + ((z - ez) * .5) ** 2)
    c = mix(c, black, smooth01(.026, .016, r) * (z > .48) * .9)
    lip = smooth01(.008, .002, np.abs(y - (.722 - (z - .5) * .03))) * smooth01(.51, .55, z) * (g('muzzle') + g('jaw') + g('cheek'))
    c = mix(c, black, lip)
    # grizzled guard hairs
    c = mix(c, rgb('#8a6a48'), smooth01(.3, .9, noise(p, .018)) * .18 * (1 - head * .5))
    return c


def flow(J, P, p, n):
    """direction the hair lies in"""
    D = np.stack([pr.dist(p) for pr in P], 1)
    near = D.argmin(1)
    f = np.tile(V(0, -.45, -1.0), (len(p), 1))
    for i, pr in enumerate(P):
        m = near == i
        if not m.any():
            continue
        if pr.tag in ('arm', 'fore', 'shin', 'meta', 'thigh'):
            f[m] = (pr.b - pr.a) / np.linalg.norm(pr.b - pr.a) + V(0, 0, -.25)
        elif pr.tag == 'paw':
            f[m] = V(0, -.3, 1)
        elif pr.tag == 'tail':
            f[m] = (pr.b - pr.a) / np.linalg.norm(pr.b - pr.a)
        elif pr.tag in ('neck', 'ruff', 'chest'):
            f[m] = V(0, -1, -.35)
        elif pr.tag in ('skull', 'cheek', 'muzzle', 'bridge', 'jaw'):
            v = p[m] - (J['headEnd'][0] + V(0, .01, 0))
            f[m] = v / np.linalg.norm(v, axis=1, keepdims=True)
    f = f - n * (f * n).sum(1, keepdims=True)
    return f / np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-6), near


# ------------------------------------------------------------------ meshes
def obj_from_prims(name, prims, voxel, smooth_it):
    bm = bmesh.new()
    for pr in prims:
        pr.mesh(bm)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    m = ob.modifiers.new('r', 'REMESH')
    m.mode = 'VOXEL'
    m.voxel_size = voxel
    bpy.ops.object.modifier_apply(modifier=m.name)
    m = ob.modifiers.new('s', 'SMOOTH')
    m.factor = .5
    m.iterations = smooth_it
    bpy.ops.object.modifier_apply(modifier=m.name)
    return ob


def decimate(ob, target, keep=None):
    me = ob.data
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    if n <= target:
        return
    bpy.context.view_layer.objects.active = ob
    m = ob.modifiers.new('d', 'DECIMATE')
    m.ratio = target / n
    m.use_collapse_triangulate = True
    if keep is not None:
        g = ob.vertex_groups.new(name='keep')
        for i, w in enumerate(keep):
            g.add([i], float(w), 'REPLACE')
        m.vertex_group = 'keep'
        m.vertex_group_factor = 2.5
        m.invert_vertex_group = True
    bpy.ops.object.modifier_apply(modifier=m.name)
    ob.vertex_groups.clear()


def verts(ob):
    a = np.empty(len(ob.data.vertices) * 3)
    ob.data.vertices.foreach_get('co', a)
    a = a.reshape(-1, 3)
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)


def set_verts(ob, p):
    a = np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)
    ob.data.vertices.foreach_set('co', a.ravel())
    ob.data.update()


def normals(ob):
    a = np.array([v.normal for v in ob.data.vertices])
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)


def triangles(ob):
    ob.data.calc_loop_triangles()
    return np.array([t.vertices for t in ob.data.loop_triangles]), np.array([t.loops for t in ob.data.loop_triangles])


class Part:
    """numpy mesh: positions, triangles, per-corner uv, normals, colours, weights"""

    def __init__(self, pos, tri, uv=None, nrm=None, col=None, weights=None, mat='dog_body'):
        self.pos = np.asarray(pos, float)
        self.tri = np.asarray(tri, int)
        self.uv = uv  # (ntri,3,2)
        self.nrm = nrm if nrm is not None else calc_normals(self.pos, self.tri)
        self.col = col if col is not None else np.ones((len(self.pos), 3))
        self.w = weights  # list of dict bone->w
        self.mat = mat


def calc_normals(p, tri):
    fn = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
    n = np.zeros_like(p)
    for k in range(3):
        np.add.at(n, tri[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def skin(prims, p, sigma, neighbours=None, iters=3):
    bones = sorted({pr.bone for pr in prims})
    D = np.stack([pr.dist(p) for pr in prims], 1)
    D -= D.min(1, keepdims=True)
    E = np.exp(-D / sigma)
    W = np.stack([E[:, [i for i, pr in enumerate(prims) if pr.bone == b]].max(1) for b in bones], 1)
    W /= W.sum(1, keepdims=True)
    if neighbours is not None:
        a, b = neighbours
        for _ in range(iters):
            S = W.copy()
            c = np.ones(len(W))
            np.add.at(S, a, W[b])
            np.add.at(c, a, 1)
            np.add.at(S, b, W[a])
            np.add.at(c, b, 1)
            W = S / c[:, None]
    order = np.argsort(-W, axis=1)[:, :4]
    out = []
    for i, row in enumerate(order):
        w = {bones[j]: W[i, j] for j in row if W[i, j] > .015}
        t = sum(w.values())
        out.append({k: v / t for k, v in w.items()})
    return out


def raster(size, pos, nrm, tri, uv):
    """texel -> (ys, xs, pos, nrm) for every covered texel"""
    ys_, xs_, P_, N_ = [], [], [], []
    for t in range(len(tri)):
        q = uv[t] * size
        x0, y0 = np.floor(q.min(0)).astype(int)
        x1, y1 = np.ceil(q.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, size - 1), min(y1, size - 1)
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        xs, ys = xs.ravel(), ys.ravel()
        (ax, ay), (bx, by), (cx, cy) = q
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        a = ((by - cy) * (xs + .5 - cx) + (cx - bx) * (ys + .5 - cy)) / den
        b = ((cy - ay) * (xs + .5 - cx) + (ax - cx) * (ys + .5 - cy)) / den
        c = 1 - a - b
        m = (a >= -.04) & (b >= -.04) & (c >= -.04)
        if not m.any():
            continue
        bc = np.stack([a[m], b[m], c[m]], 1)
        ys_.append(ys[m])
        xs_.append(xs[m])
        P_.append(bc @ pos[tri[t]])
        N_.append(bc @ nrm[tri[t]])
    return np.concatenate(ys_), np.concatenate(xs_), np.concatenate(P_), np.concatenate(N_)


def dilate(img, mask, it=6):
    for _ in range(it):
        acc = np.zeros_like(img)
        cnt = np.zeros(mask.shape)
        for ax, s in ((0, 1), (0, -1), (1, 1), (1, -1)):
            m = np.roll(mask, s, ax)
            acc += np.roll(img, s, ax) * m[..., None]
            cnt += m
        new = (~mask) & (cnt > 0)
        img[new] = acc[new] / cnt[new][:, None]
        mask = mask | new
    img[~mask] = img[mask].mean(0)
    return img


def bake(size, part, d, J, P, paint):
    ys, xs, p, n = raster(size, part.pos, part.nrm, part.tri, part.uv)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    col = np.zeros((len(p), 3))
    for i in range(0, len(p), 200000):
        col[i:i + 200000] = paint(d, P, p[i:i + 200000], n[i:i + 200000])
    img = np.zeros((size, size, 3))
    mask = np.zeros((size, size), bool)
    img[ys, xs] = col
    mask[ys, xs] = True
    # hair strokes: short bright/dark lines along the lie of the coat, drawn in uv space
    rnd = np.random.RandomState(3)
    pos, tri, uv = part.pos, part.tri, part.uv
    a3, e1, e2 = pos[tri[:, 0]], pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]]
    fn = np.cross(e1, e2)
    area = np.linalg.norm(fn, axis=1)
    fn = fn / np.maximum(area[:, None], 1e-12)
    ns = 42000
    t = rnd.choice(len(tri), ns, p=area / area.sum())
    r1, r2 = np.sqrt(rnd.rand(ns)), rnd.rand(ns)
    b0, b1, b2 = 1 - r1, r1 * (1 - r2), r1 * r2
    sp = a3[t] + e1[t] * b1[:, None] + e2[t] * b2[:, None]
    f, _ = flow(J, P, sp, fn[t])
    s = d['s']
    ln = (.011 + .012 * rnd.rand(ns)) * s ** .8
    headish = smooth01(d['head'][2], d['head'][2] + .06 * s, sp[:, 2]) * (sp[:, 1] > d['neck2'][1])
    ln *= 1 - .65 * headish
    g11, g12, g22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
    det = np.maximum(g11 * g22 - g12 * g12, 1e-18)
    d1, d2 = (e1[t] * f).sum(1), (e2[t] * f).sum(1)
    k1 = (g22[t] * d1 - g12[t] * d2) / det[t]
    k2 = (g11[t] * d2 - g12[t] * d1) / det[t]
    du = (uv[t, 1] - uv[t, 0]) * k1[:, None] + (uv[t, 2] - uv[t, 0]) * k2[:, None]
    u0 = uv[t, 0] * b0[:, None] + uv[t, 1] * b1[:, None] + uv[t, 2] * b2[:, None]
    gain = np.where(rnd.rand(ns) < .55, 1 + .28 * rnd.rand(ns), 1 - .30 * rnd.rand(ns))
    base = img.copy()
    for k in range(14):
        q = ((u0 + du * (ln * (k / 13 - .5))[:, None]) * size).astype(int)
        m = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < size) & (q[:, 1] < size)
        x, y = q[m, 0], q[m, 1]
        fade = math.sin(math.pi * (k + 1) / 15)
        img[y, x] = np.clip(base[y, x] * (1 + (gain[m] - 1) * fade)[:, None], 0, 1)
    return dilate(img, mask)


def save_image(name, a):
    h, w = a.shape[:2]
    if a.shape[2] == 3:
        a = np.concatenate([a, np.ones((h, w, 1))], 2)
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(a, dtype=np.float32).ravel())
    img.pack()
    return img


def atlas(w=512, h=256):
    """four hair clumps side by side; v = 0 at the root"""
    rnd = np.random.RandomState(11)
    a = np.zeros((h, w))
    lum = np.zeros((h, w))
    cw = w // 4
    for k in range(4):
        for s in range(46):
            x0 = cw * k + cw * (.5 + (rnd.rand() - .5) * .62)
            lean = (rnd.rand() - .5) * cw * .42 + (x0 - cw * k - cw * .5) * -.25
            curl = (rnd.rand() - .5) * cw * .22
            length = h * (.5 + .5 * rnd.rand())
            width = 1.3 + 1.9 * rnd.rand()
            val = .78 + .3 * rnd.rand()
            for j in range(int(length)):
                t = j / length
                x = x0 + lean * t + curl * math.sin(t * math.pi)
                r = width * (1 - t * .85)
                lo, hi = max(int(x - r - 1), cw * k + 2), min(int(x + r + 2), cw * (k + 1) - 2)
                if hi <= lo:
                    continue
                cov = np.clip(r + .5 - np.abs(np.arange(lo, hi) + .5 - x), 0, 1)
                m = cov > a[j, lo:hi]
                lum[j, lo:hi][m] = val * (.92 + .14 * t)
                a[j, lo:hi][m] = cov[m]
    lum[a == 0] = .9
    return np.dstack([lum, lum, lum, a]).clip(0, 1)


# ------------------------------------------------------------------ extra parts
def uv_sphere(c, r, nu=12, nv=8, axis=None):
    pos, tri = [], []
    for j in range(nv + 1):
        a = math.pi * j / nv
        for i in range(nu):
            b = 2 * math.pi * i / nu
            pos.append((c[0] + r[0] * math.sin(a) * math.cos(b), c[1] + r[1] * math.cos(a), c[2] + r[2] * math.sin(a) * math.sin(b)))
    for j in range(nv):
        for i in range(nu):
            a, b, e, f = j * nu + i, j * nu + (i + 1) % nu, (j + 1) * nu + i, (j + 1) * nu + (i + 1) % nu
            if j:
                tri.append((a, b, f))
            if j < nv - 1:
                tri.append((a, f, e))
    return np.array(pos), np.array(tri)


def eye_parts(d, side, centre):
    """eyeball (brown iris, black pupil, catchlight) and the upper lid that closes over it"""
    r = d['eyer']
    s = 1 if side == 'L' else -1
    fwd = V(s * .42, .02, 1.0)
    fwd /= np.linalg.norm(fwd)
    right = np.cross(V(0, 1, 0), fwd)
    right /= np.linalg.norm(right)
    up = np.cross(fwd, right)
    # polar grid around the view axis
    rings = [0, .2, .36, .52, .66, .9, 1.2, 1.55]
    n = 14
    pos, col, tri = [], [], []
    for k, a in enumerate(rings):
        for i in range(n):
            b = 2 * math.pi * i / n
            q = centre + r * (math.cos(a) * fwd + math.sin(a) * (math.cos(b) * right + math.sin(b) * up))
            pos.append(q)
            c = rgb('#070403') if a <= .36 else rgb('#38190a') if a <= .66 else rgb('#1d0f08') if a <= .9 else rgb('#3a2416')
            col.append(c)
    for k in range(len(rings) - 1):
        for i in range(n):
            a, b, e, f = k * n + i, k * n + (i + 1) % n, (k + 1) * n + i, (k + 1) * n + (i + 1) % n
            tri += [(a, e, f), (a, f, b)]
    pos, tri = np.array(pos), np.array(tri)
    ball = Part(pos, tri, col=np.array(col), mat='dog_gloss', weights=[{'head': 1.0}] * len(pos))
    ball.nrm = (pos - centre) / r
    # catchlight
    gd = fwd + up * .42 + right * (.28)
    gd /= np.linalg.norm(gd)
    gp, gt = uv_sphere(centre + gd * r * .97, (r * .11,) * 3, 6, 4)
    glint = Part(gp, gt, col=np.tile(V(.85, .88, .92), (len(gp), 1)), mat='dog_gloss', weights=[{'head': 1.0}] * len(gp))
    return [ball, glint]


def lid_part(d, side, centre, colour, upper=True):
    """spherical band hidden above the eye; rotating bone lid* about x swings it down over the ball"""
    r = d['eyer'] * 1.24
    s = 1 if side == 'L' else -1
    yaw = math.atan2(s * .42, 1.0)
    nu, nv = 10, 5
    pos, tri, col = [], [], []
    for j in range(nv + 1):
        el = (.44 + 1.36 * j / nv) if upper else -(.56 + .9 * j / nv)  # elevation above the view axis, radians
        for i in range(nu + 1):
            az = yaw + (i / nu - .5) * 2.3
            pos.append(centre + r * V(math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)))
            col.append(colour * (.18 if j == 0 else .6 if j == 1 else 1.0))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            b, e, f = a + 1, a + nu + 1, a + nu + 2
            tri += [(a, b, f), (a, f, e)] if upper else [(a, f, b), (a, e, f)]
    pos, tri = np.array(pos), np.array(tri)
    p = Part(pos, tri, col=np.array(col), mat='dog_skin', weights=[{('lid' + side) if upper else 'head': 1.0}] * len(pos))
    p.nrm = (pos - centre) / r
    return p


def ear_part(d, J, side, outer, inner, nu=10, nv=7):
    """a folded flap: base on the skull, breaking forward and down at the middle joint"""
    a, b, c = J['ear%s1' % side][0], J['ear%s2' % side][0], J['ear%sEnd' % side][0]
    s = 1 if side == 'L' else -1
    w0, w1, th = d['earw']
    ctrl = b * 2 - (a + c) * .5
    pos, tri, col, wts, edge = [], [], [], [], []
    path = lambda u: a * (1 - u) ** 2 + ctrl * 2 * u * (1 - u) + c * u * u
    small = d['name'] == 'dog_small'
    if small:
        # Załamanie ucha, krótkie zaokrąglenie na grzbiecie i opadający płatek.
        def path(u):
            t = np.clip((u - .30) / .22, 0, 1)
            k = t*t*(3-2*t)
            return (a + (b-a)*u/.41)*(1-k) + (b + (c-b)*(u-.41)/.59)*k
    across0 = V(-.12 * s, .16, 1.0) if small else V(-.25 * s, -.30, 1.0)
    across0 /= np.linalg.norm(across0)
    outward = V(s * .55, .60, .55)
    outward /= np.linalg.norm(outward)
    for layer in (0, 1):
        base = len(pos)
        for j in range(nu + 1):
            u = j / nu
            p = path(u)
            tg = path(min(u + .02, 1)) - path(max(u - .02, 0))
            tg /= np.linalg.norm(tg)
            across = across0 - tg * (across0 @ tg)
            across /= np.linalg.norm(across)
            nrm = np.cross(tg, across)
            if nrm @ outward < 0:
                nrm = -nrm
            width = (w0 * (1 - u) + w1 * u) * (1.0 if u < .4 else max(.14, 1 - (u - .4) / .6 * .9))
            if small:
                width *= (1 + .53 * u) * (1 - .29 * math.exp(-((u-.39)/.14)**2))
            for i in range(nv):
                v = i / (nv - 1) * 2 - 1
                q = p + across * v * width - nrm * (v * v) * width * .30
                q = q + nrm * (th * (1 - u * .5) if layer == 0 else 0.0)
                pos.append(q)
                col.append(outer(u, v, q) if layer == 0 else inner(u, v, q))
                k = float(smooth01(.35, .65, np.float64(u)))
                h = float(smooth01(.0, .18, np.float64(u)))
                wts.append({'head': 1 - h, 'ear%s1' % side: h * (1 - k), 'ear%s2' % side: h * k})
                if layer == 0 and (i in (0, nv - 1) or j >= nu - 1):
                    edge.append((q, tg, across * (v if abs(v) > .5 else 0), nrm, u, wts[-1], col[-1]))
        for j in range(nu):
            for i in range(nv - 1):
                q0 = base + j * nv + i
                q1, q2, q3 = q0 + 1, q0 + nv, q0 + nv + 1
                quad = [(q0, q1, q3), (q0, q3, q2)]
                pa = np.array(pos)
                fn = np.cross(pa[q1] - pa[q0], pa[q3] - pa[q0])
                flip = (fn @ outward < 0) == (layer == 0)
                tri += [t[::-1] for t in quad] if flip else quad
    if small:
        # Zamknięty brzeg między zewnętrzną i wewnętrzną warstwą.
        off = (nu + 1) * nv
        rim = list(range(0, off, nv)) + list(range(off-nv+1, off)) + list(range(off-nv-1, nv-2, -nv))
        for i, j in zip(rim, rim[1:]):
            tri.extend([(i,j,j+off),(j+off,i+off,i)])
    part = Part(np.array(pos), np.array(tri), col=np.array(col), mat='dog_skin', weights=wts)
    return part, edge


class Cards:
    def __init__(self):
        self.pos, self.tri, self.uv, self.nrm, self.col, self.w = [], [], [], [], [], []
        self.rnd = np.random.RandomState(5)

    def add(self, root, along, nrm, length, width, lift, colour, weights, segs=2):
        rnd = self.rnd
        along = along / np.linalg.norm(along)
        side = np.cross(nrm, along)
        side /= max(np.linalg.norm(side), 1e-6)
        k = rnd.randint(4)
        base = len(self.pos)
        for j in range(segs + 1):
            t = j / segs
            # leaves the skin at `lift` and droops back towards it
            off = along * length * t + nrm * length * (lift * t - lift * .45 * t * t) - nrm * length * .05
            for e, s in enumerate((-.5, .5)):
                self.pos.append(root + off + side * width * s * (1 - .25 * t))
                self.nrm.append(nrm)
                self.col.append(np.clip(colour * (.96 + .17 * t), 0, 1))
                self.w.append(weights)
        for j in range(segs):
            a = base + j * 2
            u0, u1 = k / 4 + .004, (k + 1) / 4 - .004
            v0, v1 = j / segs, (j + 1) / segs
            for t, uv in (((a, a + 1, a + 3), ((u0, v0), (u1, v0), (u1, v1))), ((a, a + 3, a + 2), ((u0, v0), (u1, v1), (u0, v1)))):
                p0, p1, p2 = (self.pos[i] for i in t)
                if np.cross(p1 - p0, p2 - p0) @ nrm < 0:
                    t, uv = t[::-1], uv[::-1]
                self.tri.append(t)
                self.uv.append(uv)

    def part(self):
        p = Part(np.array(self.pos), np.array(self.tri), uv=np.array(self.uv), col=np.array(self.col), weights=self.w, mat='dog_fur')
        p.nrm = np.array(self.nrm)
        return p


# ------------------------------------------------------------------ one dog
def build(d, paint, atlas_img):
    J, P = anatomy(d)
    name = d['name']
    small = name == 'dog_small'
    s = d['s']
    ob = obj_from_prims(name + '_b', P, d['voxel'], 6)
    p = verts(ob)
    headc = d['head'] + V(0, .03 * s, .07 * s)
    keep = smooth01(.20 * s ** .9, .09 * s ** .9, np.linalg.norm(p - headc, axis=1))
    # eye sockets: press the skin back around each eye
    bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
    eyes = {}
    r = d['eyer']
    for side in 'LR':
        e = d['eye'] if side == 'L' else mirror(d['eye'])
        fwd = V((1 if side == 'L' else -1) * .42, 0, 1)
        fwd /= np.linalg.norm(fwd)
        hit = bvh.ray_cast(bl(e + fwd * .08 * s), -bl(fwd))[0]
        surf = np.array((hit.x, hit.z, -hit.y))
        centre = surf - fwd * r * .62
        eyes[side] = centre
        v = p - centre
        lateral = v - fwd * (v @ fwd)[:, None]
        rho = np.sqrt((lateral[:, 0] ** 2 + lateral[:, 2] ** 2) * .75 + (lateral[:, 1] * 1.3) ** 2)  # almond
        depth = v @ fwd
        near = (np.linalg.norm(v, axis=1) < r * 3.0) & (depth > 0)
        push = near * smooth01(r * 1.5, r * .85, rho)
        target = centre + lateral + fwd * np.minimum(depth, r * .30)[:, None]
        p = p + (target - p) * push[:, None]
        J['lid' + side] = (centre, 'head')
    set_verts(ob, p)
    d = dict(d, eye=eyes['L'])
    decimate(ob, d['tris'], keep)

    # uv
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=.004)
    bpy.ops.object.mode_set(mode='OBJECT')
    p = verts(ob)
    tri, loops = triangles(ob)
    uvs = np.array([l.uv for l in ob.data.uv_layers.active.data])
    body = Part(p, tri, uv=uvs[loops], nrm=normals(ob))
    e = np.array([ed.vertices for ed in ob.data.edges])
    body.w = skin(P, p, d['sigma'], (e[:, 0], e[:, 1]))
    bpy.data.objects.remove(ob)

    # lower jaw: its own piece, so that the mouth can open
    JP = [Prim(q[1], q[2], q[3], q[4], q[5], q[6], sx=q[7]) for q in d['jawprims']]
    jo = obj_from_prims(name + '_j', JP, d['voxel'] * .8, 4)
    decimate(jo, 420)
    bpy.context.view_layer.objects.active = jo
    bpy.ops.object.select_all(action='DESELECT')
    jo.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=.01)
    bpy.ops.object.mode_set(mode='OBJECT')
    jp = verts(jo)
    jt, jl = triangles(jo)
    juv = np.array([l.uv for l in jo.data.uv_layers.active.data])[jl]
    jaw = Part(jp, jt, uv=juv * .0, nrm=normals(jo), weights=[{'jaw': 1.0}] * len(jp), mat='dog_skin')
    bpy.data.objects.remove(jo)

    allP = P + JP
    pf = lambda dd, _, q, n: paint(d, allP, q, n)
    tex = bake(1024, body, d, J, allP, pf)
    jaw.col = paint(d, allP, jaw.pos, jaw.nrm)
    top = (jaw.nrm[:, 1] > .5) & (jaw.pos[:, 2] > d['jaw'][2] + .02 * s)
    jaw.col[top] = rgb('#5e2b2b')
    jaw.uv = None

    parts = [jaw]
    # tongue
    jz, je = d['jaw'], d['jawEnd']
    tp, tt = uv_sphere((0, (jz[1] + je[1]) / 2 + .004 * s, (jz[2] + je[2]) / 2 - .002 * s), (.0125 * s, .0042 * s, .036 * s), 10, 6)
    parts.append(Part(tp, tt, col=np.tile(rgb('#b4565c'), (len(tp), 1)), mat='dog_skin', weights=[{'jaw': 1.0}] * len(tp)))
    # nose leather with nostrils
    nc, nr = d['nosee']
    npos, ntri = uv_sphere(nc, nr, 20, 14)
    q = (npos - nc) / nr
    npos = npos + V(1, 0, 0) * (q[:, 0] * nr[0] * .14 * smooth01(.0, .8, q[:, 1]))[:, None]  # wider on top
    ncol = np.tile(rgb('#141012') if small else rgb('#100d0d'), (len(npos), 1))
    for sx in (-1, 1):
        dist = np.linalg.norm((q - V(sx * .55, -.05, .78)) * V(1.2, 1.7, 1), axis=1)
        k = smooth01(.55, .2, dist)
        npos = npos - q * nr * (k * .38)[:, None]
        ncol = ncol * (1 - .8 * k)[:, None]
    ncol *= (1 + .35 * noise(npos, .003 * s))[:, None]
    parts.append(Part(npos, ntri, col=ncol, mat='dog_gloss', weights=[{'head': 1.0}] * len(npos)))
    for side in 'LR':
        parts += eye_parts(d, side, eyes[side])
        sx = 1 if side == 'L' else -1
        lc = paint(d, allP, np.array([eyes[side] + V(sx * .002, d['eyer'] * 1.5, d['eyer'])]), np.array([V(0, .3, 1)]))[0]
        parts.append(lid_part(d, side, eyes[side], lc * .9))
        parts.append(lid_part(d, side, eyes[side], lc * .9, upper=False))

    cards = Cards()
    rnd = np.random.RandomState(17)

    # ears with their fringe
    for side in 'LR':
        if small:
            outer = lambda u, v, q: np.clip(rgb('#bd8c5e') * (1 + .16 * noise(q[None], .006)[0] + .12 * noise(q[None], .016)[0]) + (rgb('#e2bc8c') - rgb('#bd8c5e')) * (1 - u) * .6, 0, 1)
            inner = lambda u, v, q: rgb('#8a5229') * (1 - abs(v)) + rgb('#d9a468') * abs(v)
        else:
            outer = lambda u, v, q: rgb('#5a3418') * (1 - u) + rgb('#2a1a10') * u
            inner = lambda u, v, q: rgb('#8a623e') * (1 - abs(v)) + rgb('#4a2c18') * abs(v)
        part, edge = ear_part(d, J, side, outer, inner)
        parts.append(part)
        sx = 1 if side == 'L' else -1
        fringe = 310 if small else 80
        for i in range(fringe):
            q, tg, ac, nrm, u, w, col = edge[rnd.randint(len(edge))]
            if small:
                up = i < fringe * .45 and u < .7
                # long pale tufts: standing up from the crest of the fold, trailing from the rim
                if up and .18 < u < .6:
                    dirv = V(sx * (.2 + .5 * rnd.rand()), .9 + .5 * rnd.rand(), -.2 + .6 * (rnd.rand() - .5))
                    ln = .012 + .020 * rnd.rand() * (1.4 if side == 'R' else 1.0)
                else:
                    dirv = tg * .8 + ac * .9 + V(sx * .3, -.3, -.2) + (rnd.rand(3) - .5) * .7
                    ln = .011 + .016 * rnd.rand()
                c = rgb('#f6d5aa') if rnd.rand() < (.85 if up else .38) else rgb('#c89a6c') if rnd.rand() < .65 else rgb('#a87850')
                cards.add(q, dirv, nrm, ln, .0045 + .0035 * rnd.rand(), .06, c, w)
            else:
                dirv = tg + ac * .6 + (rnd.rand(3) - .5) * .5
                cards.add(q, dirv, nrm, .028 + .02 * rnd.rand(), .018, .15, col * 1.05, w)
        for i in range(130 if not small else 80):  # hair over the flap itself
            idx = rnd.randint(len(part.pos) // 2)
            q = part.pos[idx]
            n = part.nrm[idx]
            if n @ V(sx * .5, .6, .6) < 0:
                n = -n
            tg = J['ear%sEnd' % side][0] - J['ear%s1' % side][0]
            cards.add(q, tg / np.linalg.norm(tg) + (rnd.rand(3) - .5) * .7, n, (.018 + .014 * rnd.rand()) * s * (.6 if small else 1), .012 * s * (.6 if small else 1), .12, part.col[idx] * (.92 + .2 * rnd.rand()), part.w[idx])

    # body coat
    pos, tr = body.pos, body.tri
    fn = np.cross(pos[tr[:, 1]] - pos[tr[:, 0]], pos[tr[:, 2]] - pos[tr[:, 0]])
    area = np.linalg.norm(fn, axis=1)
    cen = pos[tr].mean(1)
    fnn = fn / np.maximum(area[:, None], 1e-12)
    _, near = flow(J, P, cen, fnn)
    tags = np.array([P[i].tag for i in near])
    if small:
        table = dict(body=(.038, 1.2, .24), chest=(.048, 1.6, .26), neck=(.062, 1.8, .30), ruff=(.070, 2.0, .34), skull=(.013, 1.2, .30),
                     cheek=(.028, 1.8, .36), muzzle=(.005, .35, .15), bridge=(.004, .2, .1), shoulder=(.028, 1.0, .2), arm=(.028, 1.0, .25),
                     fore=(.022, 1.2, .24), paw=(.009, .7, .18), thigh=(.048, 1.4, .30), shin=(.026, 1.0, .24), meta=(.014, .7, .2), tail=(.085, 3.4, .42))
    else:
        table = dict(body=(.052, 1.1, .22), chest=(.068, 1.3, .27), neck=(.075, 1.6, .30), ruff=(.082, 1.8, .34), skull=(.022, 1.2, .28),
                     cheek=(.034, 1.2, .34), muzzle=(.008, .4, .15), bridge=(.007, .25, .1), shoulder=(.048, 1.0, .2), arm=(.040, .9, .22),
                     fore=(.036, 1.5, .24), paw=(.015, .6, .18), thigh=(.066, 1.2, .28), shin=(.050, 1.4, .26), meta=(.030, 1.1, .22), tail=(.130, 3.0, .4))
    dens = np.array([table[t][1] for t in tags]) * area
    n = d['cards']
    pick = rnd.choice(len(tr), n, p=dens / dens.sum())
    r1, r2 = np.sqrt(rnd.rand(n)), rnd.rand(n)
    bary = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    roots = (pos[tr[pick]] * bary[:, :, None]).sum(1)
    rn = (body.nrm[tr[pick]] * bary[:, :, None]).sum(1)
    rn /= np.linalg.norm(rn, axis=1, keepdims=True)
    f, _ = flow(J, P, roots, rn)
    col = paint(d, allP, roots, rn)
    for i in range(n):
        ln, _, lift = table[tags[pick[i]]]
        q = roots[i]
        # keep the eyes, the nose and the mouth clear
        if min(np.linalg.norm(q - eyes['L']), np.linalg.norm(q - eyes['R'])) < r * 2.6 + ln * .6:
            continue
        if np.linalg.norm(q - nc) < nr[0] * 2.3:
            continue
        ln *= .7 + .6 * rnd.rand()
        jit = (rnd.rand(3) - .5) * .55
        wv = body.w[tr[pick[i]][int(np.argmax(bary[i]))]]
        tail = tags[pick[i]] == 'tail'
        if small:
            ln *= .83 if tail else .67
            cards.add(q, f[i] + jit*.38, rn[i], ln, .32*ln + .002, lift*.58, col[i], wv, segs=3)
        else:
            cards.add(q, f[i] + jit, rn[i], ln, (.55 if tail else .52) * ln + .005 * s, lift * .85, col[i], wv)

    parts.append(cards.part())
    return J, body, parts, tex, d


# ------------------------------------------------------------------ Blender objects and export
def material(name, image=None, alpha=False, rough=.85):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = rough
    if image:
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = image
        nt.links.new(t.outputs['Color'], bsdf.inputs['Base Color'])
        if alpha:
            nt.links.new(t.outputs['Alpha'], bsdf.inputs['Alpha'])
    return m


def make_object(name, parts, mat, rig):
    pos = np.concatenate([p.pos for p in parts])
    nrm = np.concatenate([p.nrm for p in parts])
    col = np.concatenate([p.col for p in parts])
    off = np.cumsum([0] + [len(p.pos) for p in parts])
    tri = np.concatenate([p.tri + o for p, o in zip(parts, off)])
    me = bpy.data.meshes.new(name)
    me.from_pydata([bl(q) for q in pos], [], [tuple(int(i) for i in t) for t in tri])
    me.update()
    if len(me.polygons) != len(tri):
        raise RuntimeError('lost faces in ' + name)
    uv = np.concatenate([p.uv if p.uv is not None else np.zeros((len(p.tri), 3, 2)) for p in parts])
    if any(p.uv is not None for p in parts):
        layer = me.uv_layers.new(name='UVMap')
        layer.data.foreach_set('uv', uv.reshape(-1, 2).astype(np.float32).ravel())
    else:
        ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
        lin = np.concatenate([to_linear(col), np.ones((len(col), 1))], 1)
        ca.data.foreach_set('color', lin.astype(np.float32).ravel())
        me.color_attributes.active_color_index = 0
        me.color_attributes.render_color_index = 0
    if mat.name == 'dog_fur':
        ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
        lin = np.concatenate([to_linear(col), np.ones((len(col), 1))], 1)
        ca.data.foreach_set('color', lin.astype(np.float32).ravel())
        me.color_attributes.active_color_index = 0
        me.color_attributes.render_color_index = 0
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.normals_split_custom_set_from_vertices([bl(q).normalized() for q in nrm])
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    weights = [w for p in parts for w in p.w]
    groups = {}
    for i, w in enumerate(weights):
        for b, v in w.items():
            if v > 0:
                if b not in groups:
                    groups[b] = ob.vertex_groups.new(name=rig.name + ':' + b if False else b)
                groups[b].add([i], float(v), 'REPLACE')
    ob.parent = rig
    ob.modifiers.new('arm', 'ARMATURE').object = rig
    return ob


def make_rig(name, J):
    arm = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, arm)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    for b, (p, parent) in J.items():
        eb = arm.edit_bones.new(b)
        eb.head = bl(p)
        eb.tail = bl(p + V(0, .03, 0))
        if parent:
            eb.parent = arm.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    return rig


def main():
    bpy.ops.wm.read_homefile(use_empty=True)
    fur = save_image('dog_hair', atlas())
    total = 0
    for spec, paint in ((big_spec(), paint_big), (small_spec(), paint_small)):
        J, body, parts, tex, d = build(spec, paint, fur)
        name = d['name']
        rig = make_rig(name, J)
        img = save_image(name + '_coat', tex)
        groups = {'body': [body], 'skin': [p for p in parts if p.mat == 'dog_skin'], 'gloss': [p for p in parts if p.mat == 'dog_gloss'],
                  'fur': [p for p in parts if p.mat == 'dog_fur']}
        mats = {'body': material(name + '_body', img), 'skin': material('dog_skin'), 'gloss': material('dog_gloss', rough=.2),
                'fur': material('dog_fur', fur, alpha=True)}
        for k, ps in groups.items():
            for p in ps:
                if k in ('skin', 'gloss'):
                    p.uv = None
            make_object(name + '_' + k, ps, mats[k], rig)
            n = sum(len(p.tri) for p in ps)
            total += n
            print('DOGS', name, k, n, 'tris', sum(len(p.pos) for p in ps), 'verts')
    bpy.ops.export_scene.gltf(
        filepath=OUT, export_format='GLB', export_yup=True, export_apply=False, export_image_format='WEBP',
        export_image_quality=82, export_animations=False, export_skins=True, export_morph=False,
        export_texcoords=True, export_normals=True, export_tangents=False, export_extras=False,
        export_cameras=False, export_lights=False, export_def_bones=False, export_influence_nb=4,
        export_vertex_color='ACTIVE', export_active_vertex_color_when_no_material=True)
    print('DOGS total tris', total, 'bytes', os.path.getsize(OUT))


main()

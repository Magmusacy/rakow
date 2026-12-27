"""Procedural + CMU-mocap animation for the MPFB game_engine rig.

Character space (Blender): front = -Y, the character's left = +X, up = +Z.
Every bone is driven by a world-space "delta" rotation D (posed = D @ rest); legs and arms use
analytic two-bone IK, so planted feet move exactly at the recorded speed (no foot sliding).
"""
import math
import os
from math import pi, sin, cos, radians as rad

from mathutils import Vector as V, Quaternion as Q, Matrix

FPS = 30
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
FWD = V((0, -1, 0))
I = Q()


def rx(a):  # +a = lean/pitch: top goes forward (-Y), toes go down
    return Q(X, a)


def ry(a):  # +a = left side drops
    return Q(Y, a)


def rz(a):  # +a = turn to the character's left
    return Q(Z, a)


def rot(yaw=0.0, pitch=0.0, roll=0.0):
    return rz(yaw) @ ry(roll) @ rx(pitch)


def frame_q(a, h):
    a = a.normalized()
    h = (h - a * h.dot(a)).normalized()
    return Matrix((a, h, a.cross(h))).transposed()


def align(a0, h0, a1, h1):
    """rotation taking frame (a0,h0) to (a1,h1)"""
    return (frame_q(a1, h1) @ frame_q(a0, h0).transposed()).to_quaternion()


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    if isinstance(a, Q):
        return a.slerp(b, t)
    if isinstance(a, V):
        return a.lerp(b, t)
    return a + (b - a) * t


SIDES = ('l', 'r')
SGN = {'l': 1.0, 'r': -1.0}
FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')


class Rig:
    def __init__(self, arm):
        self.arm = arm
        self.bones = [b for b in arm.data.bones]
        order = []

        def walk(b):
            order.append(b)
            for c in b.children:
                walk(c)

        for b in self.bones:
            if not b.parent:
                walk(b)
        self.order = order
        self.head = {b.name: b.head_local.copy() for b in order}
        self.R = {b.name: b.matrix_local.to_quaternion() for b in order}
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in order}
        h = self.head
        self.leg = {}
        self.armd = {}
        for s in SIDES:
            thigh, calf, foot, ball = h['thigh_' + s], h['calf_' + s], h['foot_' + s], h['ball_' + s]
            u, l = calf - thigh, foot - calf
            self.leg[s] = dict(a=u.length, b=l.length, u=u.normalized(), l=l.normalized(),
                               h=u.cross(-FWD).normalized(), ankle=foot.copy(), ball=ball.copy())
            sh, el, wr = h['upperarm_' + s], h['lowerarm_' + s], h['hand_' + s]
            u, l = el - sh, wr - el
            fdir = (h['middle_01_' + s] - wr).normalized()
            across = (h['index_01_' + s] - h['pinky_01_' + s]).normalized()
            palm = fdir.cross(across).normalized()
            thumb = h['thumb_02_' + s] - wr
            if palm.dot(thumb - fdir * thumb.dot(fdir)) < 0:
                palm = -palm
            self.armd[s] = dict(a=u.length, b=l.length, u=u.normalized(), l=l.normalized(),
                                h=u.cross(FWD).normalized(), fdir=fdir, palm=palm, across=across)
        self.pelvis = h['pelvis'].copy()
        self.hip_h = h['thigh_l'].z
        self.ankle_h = h['foot_l'].z
        self.leg_len = self.leg['l']['a'] + self.leg['l']['b']
        self.arm_len = self.armd['l']['a'] + self.armd['l']['b']
        self.shoulder_w = abs(h['upperarm_l'].x)
        self.foot_x = abs(h['foot_l'].x)

    # ---------------------------------------------------------------- solver
    def solve(self, f):
        """f: frame spec -> (dict bone->delta quaternion, pelvis head position)"""
        D = {}
        P = {}
        head = self.head
        D['Root'] = I.copy()
        P['Root'] = head['Root']
        pel = f.get('pelvis', self.pelvis)
        D['pelvis'] = f.get('pelvis_rot', I)
        P['pelvis'] = pel

        def place(n):
            p = self.parent[n]
            P[n] = P[p] + D[p] @ (head[n] - head[p])

        ch = f.get('chest_rot', I)
        for n, t in (('spine_01', .3), ('spine_02', .65), ('spine_03', 1.0)):
            place(n)
            D[n] = D['pelvis'].slerp(ch, t)
        hr = f.get('head_rot', I)
        place('neck_01')
        D['neck_01'] = D['spine_03'].slerp(hr, .45)
        place('head')
        D['head'] = hr
        for s in SIDES:
            g = SGN[s]
            cl = 'clavicle_' + s
            place(cl)
            sh_up = f.get('shrug_' + s, 0.0)
            sh_fw = f.get('clavfwd_' + s, 0.0)
            D[cl] = D['spine_03'] @ Q(Y, -g * sh_up) @ Q(Z, -g * sh_fw)
            # ----- arm
            ua, la, ha = 'upperarm_' + s, 'lowerarm_' + s, 'hand_' + s
            ad = self.armd[s]
            place(ua)
            S = P[ua]
            if ('wrist_' + s) in f or ('wrist_off_' + s) in f:
                T = f['wrist_' + s] if ('wrist_' + s) in f else S + f['wrist_off_' + s]
                pole = f.get('elbow_' + s, V((g * .5, .8, -.4)))
                elbow, T2 = two_bone(S, T, ad['a'], ad['b'], pole)
                u_new, l_new = (elbow - S).normalized(), (T2 - elbow).normalized()
                perp = pole - (T2 - S).normalized() * pole.dot((T2 - S).normalized())
                h_new = u_new.cross(l_new)
                h_ref = perp.cross(T2 - S)
                h_new = h_new.normalized() if h_new.length > .05 else h_ref.normalized()
            else:
                # FK in chest space: flexion (+ forward), abduction (+ away from body), elbow bend
                flex = f.get('arm_' + s, 0.0)
                abd = f.get('abd_' + s, rad(8))
                bend = f.get('elb_' + s, rad(15))
                inr = f.get('armin_' + s, rad(12))  # forearm crossing inward
                base = D['spine_03'] @ Q(X, -flex) @ Q(Y, -g * abd)
                u_new = base @ V((0, 0, -1))
                h_new = base @ (rz(-g * inr) @ V((-1, 0, 0)))
                l_new = Q(h_new, bend) @ u_new
            D[ua] = align(ad['u'], ad['h'], u_new, h_new)
            place(la)
            D[la] = align(ad['l'], ad['h'], l_new, h_new)
            place(ha)
            if ('fingers_' + s) in f:
                D[ha] = align(ad['fdir'], ad['palm'], f['fingers_' + s], f['palm_' + s])
                # spread part of the wrist twist into the forearm so the skin does not collapse
                rel = D[ha] @ ad['palm']
                cur = D[la] @ ad['palm']
                ax = l_new
                a = cur - ax * cur.dot(ax)
                b = rel - ax * rel.dot(ax)
                if a.length > 1e-3 and b.length > 1e-3:
                    ang = a.angle(b)
                    if a.cross(b).dot(ax) < 0:
                        ang = -ang
                    D[la] = Q(ax, ang * .55) @ D[la]
            else:
                tw = f.get('twist_' + s, 0.0)
                D[la] = Q(l_new, -g * tw * .5) @ D[la]
                wf = f.get('wflex_' + s, rad(4))
                # flexion turns the fingers toward the palm
                palm_now = Q(l_new, -g * tw) @ align(ad['l'], ad['h'], l_new, h_new) @ ad['palm']
                fd_now = Q(l_new, -g * tw) @ align(ad['l'], ad['h'], l_new, h_new) @ ad['fdir']
                wq = Q(fd_now.cross(palm_now).normalized(), wf)
                D[ha] = wq @ Q(l_new, -g * tw * .5) @ D[la]
            curl = f.get('curl_' + s, rad(18))
            # ----- fingers: curl toward palm around the knuckle axis
            for i, fin in enumerate(FINGERS):
                prev = ha
                for k in (1, 2, 3):
                    n = '%s_%02d_%s' % (fin, k, s)
                    place(n)
                    if fin == 'thumb':
                        amt = curl * (.15 if k == 1 else .4)
                    else:
                        # relaxed hand: the little finger curls more than the index
                        amt = curl * (.72 + .2 * (i - 1)) * (.8 if k == 1 else 1.05 if k == 2 else .75)
                    nxt = '%s_%02d_%s' % (fin, k + 1, s)
                    d0 = (head[nxt] - head[n]) if k < 3 else (head[n] - head['%s_%02d_%s' % (fin, k - 1, s)])
                    ax = d0.normalized().cross(ad['palm']).normalized()
                    D[n] = D[prev] @ Q(ax, amt)
                    if k == 1 and fin != 'thumb':
                        # the rest pose fans the fingers out: close the hand a little
                        mid = (head['middle_02_' + s] - head['middle_01_' + s]).normalized()
                        d = d0.normalized()
                        fan = d.rotation_difference(mid)
                        D[n] = D[n] @ Q().slerp(fan, .65)
                    prev = n
        # ----- legs
        for s in SIDES:
            g = SGN[s]
            th, ca, fo, ba = 'thigh_' + s, 'calf_' + s, 'foot_' + s, 'ball_' + s
            ld = self.leg[s]
            place(th)
            H = P[th]
            A = f.get('ankle_' + s, ld['ankle'])
            yaw = f.get('footyaw_' + s, g * rad(5))
            pole = f.get('knee_' + s, rz(yaw * .7) @ FWD)
            knee, A2 = two_bone(H, A, ld['a'], ld['b'], pole)
            u_new, l_new = (knee - H).normalized(), (A2 - knee).normalized()
            n_ = (A2 - H).normalized()
            perp = (pole - n_ * pole.dot(n_)).normalized()
            h_new = perp.cross(n_).normalized()
            D[th] = align(ld['u'], ld['h'], u_new, h_new)
            place(ca)
            D[ca] = align(ld['l'], ld['h'], l_new, h_new)
            place(fo)
            D[fo] = rz(yaw) @ rx(f.get('footpitch_' + s, 0.0))
            place(ba)
            D[ba] = D[fo] @ rx(-f.get('toe_' + s, 0.0))
        self.lastP = P
        return D, pel

    def basis(self, D, pel):
        out = {}
        for b in self.order:
            n = b.name
            p = self.parent[n]
            dp = D[p] if p else I
            R = self.R[n]
            out[n] = R.conjugated() @ dp.conjugated() @ D.get(n, dp) @ R
        loc = self.R['pelvis'].conjugated() @ (pel - self.pelvis)
        return out, loc


def two_bone(S, T, a, b, pole):
    d = T - S
    L = d.length
    n = d.normalized()
    L = min(max(L, abs(a - b) + 1e-3), (a + b) * .9995)
    ca = (a * a + L * L - b * b) / (2 * a * L)
    sa = math.sqrt(max(0.0, 1 - ca * ca))
    perp = (pole - n * pole.dot(n)).normalized()
    return S + n * (a * ca) + perp * (a * sa), S + n * L


# ------------------------------------------------------------------ foot model
def foot_rest(rig, s):
    A = rig.leg[s]['ankle']
    B = rig.leg[s]['ball']
    heel = V((A.x, A.y + .05, 0))
    ball = V((B.x, B.y, 0))
    return A, heel, ball


def foot_contact(rig, s, pitch, yaw, ground_offset, track_x=None):
    """ankle position for a foot touching the ground, rolled by pitch around heel/ball"""
    A, heel, ball = foot_rest(rig, s)
    piv = heel if pitch < 0 else ball
    a = piv + rz(yaw) @ (rx(pitch) @ (A - piv))
    a = a + ground_offset
    if track_x is not None:
        a.x += track_x - A.x
    return a


def hermite(p0, p1, m0, m1, t):
    t2, t3 = t * t, t * t * t
    return p0 * (2 * t3 - 3 * t2 + 1) + m0 * (t3 - 2 * t2 + t) + p1 * (-2 * t3 + 3 * t2) + m1 * (t3 - t2)


def curve(keys, t):
    """periodic-free piecewise smooth interpolation of [(t,v),...] with catmull-rom slopes"""
    if t <= keys[0][0]:
        return keys[0][1]
    for i in range(len(keys) - 1):
        t0, v0 = keys[i]
        t1, v1 = keys[i + 1]
        if t <= t1:
            def slope(j):
                a, b = max(j - 1, 0), min(j + 1, len(keys) - 1)
                return (keys[b][1] - keys[a][1]) / (keys[b][0] - keys[a][0])
            h = t1 - t0
            return hermite(v0, v1, slope(i) * h, slope(i + 1) * h, (t - t0) / h)
    return keys[-1][1]


class Gait:
    def __init__(self, rig, speed, period, duty, strike=rad(-18), toeoff=rad(38), lift=.07,
                 heel_kick=0.0, direction=V((0, -1, 0)), width=.09, centre=0.0, run=False):
        self.rig = rig
        self.v = speed
        self.T = period
        self.duty = duty
        self.strike = strike
        self.toeoff = toeoff
        self.lift = lift
        self.kick = heel_kick
        self.dir = direction.normalized()  # travel direction
        self.width = width
        self.centre = centre
        self.run = run

    def pitch(self, u):
        if self.run:
            return curve([(0, self.strike), (.22, 0), (.45, 0), (1, self.toeoff)], u)
        return curve([(0, self.strike), (.17, 0), (.36, 0), (.6, 0), (.8, self.toeoff * .28), (1, self.toeoff)], u)

    def foot(self, s, phi):
        """returns ankle, pitch, toe, grounded"""
        rig = self.rig
        g = SGN[s]
        yaw = g * rad(5)
        travel = self.v * self.duty * self.T
        back = -self.dir
        start = back * (-travel / 2 + self.centre)
        tx = g * self.width
        if phi < self.duty:
            u = phi / self.duty
            off = start + back * (travel * u)
            p = self.pitch(u)
            a = foot_contact(rig, s, p, yaw, off, tx)
            return a, p, max(0.0, p) if p > 0 else 0.0, True
        u = (phi - self.duty) / (1 - self.duty)
        a0 = foot_contact(rig, s, self.pitch(1.0), yaw, start + back * travel, tx)
        a1 = foot_contact(rig, s, self.pitch(0.0), yaw, start, tx)
        swing_T = (1 - self.duty) * self.T
        m = back * (self.v * swing_T)
        flat = hermite(a0, a1, m * .8, m * .8, u)
        # vertical: separate curve so the foot never dips below the ground
        z = a0.z + (a1.z - a0.z) * smooth(u)
        z += self.lift * sin(pi * min(1, u * 1.0)) ** 1.0
        if self.kick:
            z += self.kick * sin(pi * min(1.0, u / .75)) ** 2
        flat.z = z
        if self.dir.x:
            # crossover-free side step: trailing foot passes a little in front
            flat.y += -0.02 * sin(pi * u)
        p = curve([(0, self.toeoff), (.35, self.toeoff * .45), (.75, self.strike * .6), (1, self.strike)], u)
        toe = self.toeoff * max(0.0, 1 - u * 4)
        return flat, p, toe, False

    def contacts(self):
        return [0.0, 0.5 * self.T]

    def frames(self):
        n = max(8, round(self.T * FPS))
        self.T = n / FPS
        return n


def clamp_pelvis(rig, frames):
    """lower the pelvis where a leg would over-extend, smoothing the correction"""
    n = len(frames)
    need = []
    for f in frames:
        drop = 0.0
        for s in SIDES:
            hip_off = rig.head['thigh_' + s] - rig.pelvis
            H = f['pelvis'] + f.get('pelvis_rot', I) @ hip_off
            A = f['ankle_' + s]
            L = rig.leg_len * f.get('maxleg', .995)
            dx = V((H.x - A.x, H.y - A.y, 0)).length
            zmax = A.z + math.sqrt(max(0.01, L * L - dx * dx))
            drop = max(drop, H.z - zmax)
        need.append(drop)
    sm = need[:]
    for _ in range(3):
        sm = [max(need[i], (sm[i - 1] + 2 * sm[i] + sm[(i + 1) % n]) / 4) for i in range(n)]
    for _ in range(2):
        sm = [(sm[i - 1] + 2 * sm[i] + sm[(i + 1) % n]) / 4 for i in range(n)]
    for f, d, raw in zip(frames, sm, need):
        f['pelvis'] = f['pelvis'] - V((0, 0, max(d, raw * .9)))


# ------------------------------------------------------------------ mocap (upper body only)
def load_bvh(path):
    """minimal BVH parser -> (frame_time, [ {joint: world position (Z-up, metres-ish)} ])"""
    toks = open(path).read().split()
    joints, stack = [], []
    i = 0
    name = None
    while toks[i] != 'MOTION':
        t = toks[i]
        if t in ('ROOT', 'JOINT'):
            name = toks[i + 1]
            joints.append(dict(name=name, parent=stack[-1] if stack else None, ch=[], off=None))
            i += 2
            continue
        if t == 'End':
            name = None
            i += 3
            depth = 1
            while depth:
                if toks[i] == '{':
                    depth += 1
                elif toks[i] == '}':
                    depth -= 1
                i += 1
            continue
        if t == '{':
            stack.append(len(joints) - 1)
        elif t == '}':
            stack.pop()
        elif t == 'OFFSET':
            joints[stack[-1]]['off'] = V((float(toks[i + 1]), float(toks[i + 2]), float(toks[i + 3])))
            i += 3
        elif t == 'CHANNELS':
            n = int(toks[i + 1])
            joints[stack[-1]]['ch'] = toks[i + 2:i + 2 + n]
            i += 1 + n
        i += 1
    nfr = int(toks[i + 2])
    ft = float(toks[i + 5])
    data = iter(map(float, toks[i + 6:]))
    conv = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))  # BVH Y-up -> Z-up
    frames = []
    for _ in range(nfr):
        W, pos = [], {}
        for j in joints:
            loc = j['off'].copy()
            R = Matrix.Identity(3)
            for c in j['ch']:
                val = next(data)
                if c.endswith('position'):
                    loc['XYZ'.index(c[0])] = val
                else:
                    R = R @ Matrix.Rotation(rad(val), 3, c[0])
            if j['parent'] is None:
                W.append((loc, R))
            else:
                pp, pr = W[j['parent']]
                W.append((pp + pr @ loc, pr @ R))
            pos[j['name']] = conv @ W[-1][0]
        frames.append(pos)
    return ft, frames


class Mocap:
    """one gait cycle from a CMU clip, turned into upper-body parameters on a 0..1 phase"""

    def __init__(self, path):
        ft, fr = load_bvh(path)
        self.ft = ft
        hips = [f['Hips'] for f in fr]
        travel = hips[-1] - hips[0]
        travel.z = 0
        yawfix = travel.normalized().rotation_difference(FWD)
        if travel.normalized().dot(FWD) < -0.99:
            yawfix = rz(pi)
        fr = [{k: yawfix @ v for k, v in f.items()} for f in fr]
        # heel strikes of the left leg = local maxima of (left ankle ahead of hips)
        sig = [-(f['LeftFoot'].y - f['Hips'].y) for f in fr]
        w = max(3, int(.12 / ft))
        peaks = [i for i in range(w, len(sig) - w)
                 if sig[i] == max(sig[i - w:i + w + 1]) and sig[i] > 0]
        if len(peaks) < 2:
            raise RuntimeError('no gait cycle in ' + path)
        k = min(range(len(peaks) - 1), key=lambda j: abs(j - (len(peaks) - 2) / 2))
        a, b = peaks[k], peaks[k + 1]
        self.period = (b - a) * ft
        self.cycle = fr[a:b + 1]
        self.n = b - a

    def params(self, phi):
        """directions of the upper body at phase phi, loop-blended"""
        x = (phi % 1.0) * self.n
        i = int(x)
        t = x - i
        a, b = self.cycle[i], self.cycle[i + 1]
        cur = {k: a[k].lerp(b[k], t) for k in a}
        P = self._feat(cur)
        # distribute the start/end mismatch over the cycle so the loop is seamless
        f0, f1 = self._feat(self.cycle[0]), self._feat(self.cycle[-1])
        u = phi % 1.0
        for k in P:
            if isinstance(P[k], V):
                P[k] = P[k] + (f0[k] - f1[k]) * (u - .5)
            else:
                P[k] = P[k] + (f0[k] - f1[k]) * (u - .5)
        return P

    def _feat(self, p):
        side = p['LeftUpLeg'] - p['RightUpLeg']
        sh = p['LeftArm'] - p['RightArm']
        up = p['Neck1'] - p['Hips'] if 'Neck1' in p else p['Neck'] - p['Hips']
        out = dict(
            pel_yaw=math.atan2(side.y, side.x), pel_roll=-math.atan2(side.z, side.x),
            ch_yaw=math.atan2(sh.y, sh.x), ch_roll=-math.atan2(sh.z, sh.x),
            lean=math.atan2(-up.y, up.z), tilt=math.atan2(up.x, up.z),
        )
        inv = rz(out['ch_yaw']).conjugated()
        for s, pre in (('l', 'Left'), ('r', 'Right')):
            out['u_' + s] = inv @ (p[pre + 'ForeArm'] - p[pre + 'Arm']).normalized()
            out['f_' + s] = inv @ (p[pre + 'Hand'] - p[pre + 'ForeArm']).normalized()
        return out


def mocap_arms(m, f, s, chest, amp=1.0, abd_extra=0.0):
    """apply mocap arm directions to the FK arm parameters (robust against proportion differences)"""
    g = SGN[s]
    u, fa = m['u_' + s], m['f_' + s]
    flex = math.atan2(-u.y, -u.z)
    abd = math.asin(max(-1, min(1, g * u.x)))
    bend = u.angle(fa)
    f['arm_' + s] = flex * amp
    f['abd_' + s] = max(rad(5), min(rad(20), abd)) + abd_extra
    f['elb_' + s] = bend


class Cycle:
    """one gait cycle of a CMU clip (frames a..b), in place, forward = -Y, phase 0 = left heel strike.
    Positions are scaled to the target leg length; the seam mismatch is spread over the cycle."""

    def __init__(self, path, a, b, leg_len):
        ft, fr = load_bvh(path)
        fr = fr[a:b + 1]
        travel = fr[-1]['Hips'] - fr[0]['Hips']
        travel.z = 0
        yaw = travel.normalized().rotation_difference(FWD)
        if travel.normalized().dot(FWD) < -0.99:
            yaw = rz(pi)
        n = len(fr) - 1
        leg = sum((f['LeftLeg'] - f['LeftUpLeg']).length + (f['LeftFoot'] - f['LeftLeg']).length for f in fr) / len(fr)
        k = leg_len / leg
        out = []
        for i, f in enumerate(fr):
            line = fr[0]['Hips'] + (fr[-1]['Hips'] - fr[0]['Hips']) * (i / n)
            line.z = 0
            out.append({j: (yaw @ (p - line)) * k for j, p in f.items()})
        for j in out[0]:
            d = out[-1][j] - out[0][j]
            for i in range(n + 1):
                out[i][j] = out[i][j] - d * (i / n - .5)
        self.n = n
        self.period = n * ft
        self.speed = travel.length * k / self.period
        ground = min(min(f['LeftToeBase'].z, f['RightToeBase'].z) for f in out)
        for f in out:
            for j in f:
                f[j].z -= ground
        self.fr = out[:n]
        # left heel strike = left ankle furthest ahead of the hips
        sig = [f['LeftFoot'].y - f['Hips'].y for f in self.fr]
        self.shift = sig.index(min(sig)) / n

    def at(self, phi):
        x = ((phi + self.shift) % 1.0) * self.n
        i = int(x) % self.n
        t = x - int(x)
        a, b = self.fr[i], self.fr[(i + 1) % self.n]
        return {k: a[k].lerp(b[k], t) for k in a}

    def smoothed(self, phi, r=.012):
        s = [self.at(phi + d) for d in (-2 * r, -r, 0, r, 2 * r)]
        w = (1, 4, 6, 4, 1)
        return {k: sum((s[i][k] * w[i] for i in range(5)), V()) / 16 for k in s[0]}

    def stance(self, side, speed_frac=.45):
        """(start, length) of the ground contact of one foot, as fractions of the cycle"""
        toe, ank = side + 'ToeBase', side + 'Foot'
        m = 100
        v = self.speed
        h = 1.0 / m
        low = min(self.at(i * h)[toe].z for i in range(m))
        on = []
        for i in range(m):
            p0, p1, p = self.at((i - 1) * h), self.at((i + 1) * h), self.at(i * h)
            sp = []
            for j in (toe, ank):
                d = (p1[j] - p0[j]) / (2 * h * self.period)
                d.y -= v  # in place -> world
                sp.append(d.length)
            on.append(min(sp) < speed_frac * v + .12 and p[toe].z < low + .11)
        best = (0, 0)
        for i in range(m):
            if on[i] and not on[i - 1]:
                k = 0
                while on[(i + k) % m] and k < m:
                    k += 1
                if k > best[1]:
                    best = (i, k)
        return best[0] * h, best[1] * h


def yaw_roll(side):
    return math.atan2(side.y, side.x), -math.atan2(side.z, math.hypot(side.x, side.y))

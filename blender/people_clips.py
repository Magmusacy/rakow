"""Animation clips for the village people. Each clip -> (frame specs, meta)."""
import math
from math import pi, sin, cos, radians as rad

from mathutils import Vector as V, Quaternion as Q

from people_anim import (FPS, I, X, Y, Z, FWD, SIDES, SGN, rx, ry, rz, rot, mix, smooth, curve,
                         Gait, Mocap, mocap_arms, clamp_pelvis, foot_contact,
                         Cycle, yaw_roll, hermite)

PLAYER_CLIPS = ['idle', 'walk', 'walk_back', 'run', 'sprint', 'strafe_l', 'strafe_r', 'jump_start', 'fall',
                'land', 'turn_l', 'turn_r', 'drive_idle', 'drive_left', 'drive_right', 'enter_car',
                'exit_car', 'wave', 'sit_bench']
PED_CLIPS = ['idle', 'walk', 'talk', 'sit_bench', 'wave']

# steering wheel used by the driving poses (character space: x left, y forward, z up)
WHEEL = dict(center=(0.0, 0.40, 0.84), radius=0.19, tilt_deg=24.0)


class Clips:
    def __init__(self, rig, style, mocap_dir):
        self.r = rig
        self.st = style
        self.mocap_dir = mocap_dir
        self._mc = {}
        r = rig
        self.k = r.hip_h / 0.96  # size factor
        self.sw = style.get('stance', .115) * self.k

    def mc(self, name):
        if name not in self._mc:
            self._mc[name] = Mocap('%s/%s.bvh' % (self.mocap_dir, name))
        return self._mc[name]

    # ------------------------------------------------------------ base pose
    def stand(self, t=0.0):
        r, st, k = self.r, self.st, self.k
        stoop = st.get('stoop', 0.0)
        f = {}
        f['pelvis'] = r.pelvis + V((0, 0, -.012 * k - stoop * .03))
        f['pelvis_rot'] = rx(stoop * .15)
        f['chest_rot'] = rx(stoop * .8)
        f['head_rot'] = rx(stoop * .3)
        for s in SIDES:
            g = SGN[s]
            a = r.leg[s]['ankle']
            f['ankle_' + s] = V((g * self.sw, a.y + .005, a.z))
            f['footyaw_' + s] = g * rad(8)
            f['footpitch_' + s] = 0.0
            f['toe_' + s] = 0.0
            f['arm_' + s] = rad(3) - stoop * .1
            f['abd_' + s] = st.get('abd', rad(9))
            f['elb_' + s] = rad(16) + stoop * .3
            f['curl_' + s] = rad(23 if s == 'l' else 19)
            f['twist_' + s] = 0.0
            f['wflex_' + s] = rad(6)
            f['shrug_' + s] = -.07  # hanging arms pull the shoulders down
        return f

    def breathe(self, f, t, amp=1.0):
        b = sin(2 * pi * t / 4.0)
        f['chest_rot'] = f['chest_rot'] @ rx(-.016 * amp * b)
        f['head_rot'] = f['head_rot'] @ rx(.008 * amp * b)
        for s in SIDES:
            f['shrug_' + s] += .025 * amp * (b * .5 + .5)

    # ------------------------------------------------------------ idle family
    def idle_frame(self, t, L=8.0):
        f = self.stand()
        w = sin(2 * pi * t / L)
        w = math.copysign(abs(w) ** .6, w)  # linger on each leg
        k = self.k
        f['pelvis'] = f['pelvis'] + V((.036 * w * k, .006 * sin(4 * pi * t / L), -.006 * abs(w)))
        f['pelvis_rot'] = f['pelvis_rot'] @ ry(-.045 * w) @ rz(.02 * w)
        f['chest_rot'] = f['chest_rot'] @ ry(.03 * w) @ rz(-.015 * w)
        f['head_rot'] = f['head_rot'] @ rot(.2 * sin(2 * pi * t / L + 1.3) + .07 * sin(6 * pi * t / L),
                                            .035 * sin(4 * pi * t / L + .5), .02 * w)
        self.breathe(f, t)
        for s in SIDES:
            f['arm_' + s] += .025 * sin(2 * pi * t / L + (1 if s == 'l' else 2.2))
            f['curl_' + s] += .06 * sin(4 * pi * t / L + (0 if s == 'l' else 2))
        if self.st.get('bag'):
            f['arm_r'], f['abd_r'], f['elb_r'], f['curl_r'] = rad(2), rad(12), rad(8), rad(70)
        return f

    def clip_idle(self):
        L = 8.0
        fr = [self.idle_frame(i / FPS, L) for i in range(int(L * FPS))]
        clamp_pelvis(self.r, fr)
        return fr, dict(loop=True, speed=0)

    def clip_talk(self):
        L = 6.0
        fr = []
        for i in range(int(L * FPS)):
            t = i / FPS
            f = self.idle_frame(t * 8.0 / L)
            p = 2 * pi * t / L
            gest = smooth(.5 + .8 * sin(p * 2 + .4))
            gest2 = smooth(.5 + .9 * sin(p * 3 + 2.5)) * .6
            f['arm_r'] = rad(10) + rad(26) * gest + rad(5) * sin(p * 7)
            f['elb_r'] = rad(35) + rad(55) * gest + rad(10) * sin(p * 6 + 1)
            f['abd_r'] = rad(12) + rad(6) * gest
            f['armin_r'] = rad(10) + rad(20) * sin(p * 4)
            f['twist_r'] = -rad(70) * gest
            f['curl_r'] = rad(20) + rad(20) * sin(p * 5)
            if not self.st.get('no_left_gesture'):
                f['arm_l'] = rad(6) + rad(20) * gest2
                f['elb_l'] = rad(22) + rad(55) * gest2 + rad(6) * sin(p * 8)
                f['twist_l'] = -rad(60) * gest2
            if self.st.get('bag'):
                f['arm_r'], f['abd_r'], f['elb_r'], f['curl_r'], f['twist_r'] = rad(2), rad(12), rad(8), rad(70), 0
                f['arm_l'] = rad(8) + rad(30) * gest
                f['elb_l'] = rad(30) + rad(60) * gest
                f['twist_l'] = -rad(70) * gest
            f['head_rot'] = f['head_rot'] @ rot(.08 * sin(p * 2 + 1), .05 * sin(p * 9) * gest, .05 * sin(p * 3))
            fr.append(f)
        clamp_pelvis(self.r, fr)
        return fr, dict(loop=True, speed=0)

    def clip_wave(self):
        L = 2.8
        fr = []
        n = int(L * FPS)
        r = self.r
        h = 'l' if self.st.get('bag') else 'r'
        g = -SGN[h]  # mirror factor relative to the right-hand authoring
        M = lambda x, y, z: V((x * g, y, z))
        for i in range(n + 1):
            t = i / FPS
            f = self.idle_frame(t * 0.6)
            e = smooth(t / .55) * (1 - smooth((t - (L - .65)) / .65))
            sh = math.sin(2 * pi * 1.9 * max(0, t - .45))
            stoop = self.st.get('stoop', 0)
            f['chest_rot'] = f['chest_rot'] @ ry(.04 * e * g)
            f['head_rot'] = f['head_rot'] @ rot(-.12 * e * g, -.05 * e, .06 * e * g)
            # upper arm out to the side, forearm up, swinging from the elbow
            S = r.head['upperarm_' + h]
            a, b = r.armd[h]['a'], r.armd[h]['b']
            u = M(-.9, -.32, -.22 - stoop * .2).normalized()
            fore = M(-.02 - .42 * sh, -.18, .95).normalized()
            el = S + u * a
            tgt = el + fore * b
            rest = S + M(-.055, -.03, -(a + b) * .985)
            f['wrist_off_' + h] = rest.lerp(tgt, e) - S + M(-.12, -.05, 0) * sin(pi * e)
            pole = M(-.3, .6, -.6).lerp(u, e)
            f['elbow_' + h] = pole
            f['fingers_' + h] = V((0, 0, -1)).lerp(fore + M(-.25 * sh, 0, 0), e).normalized()
            f['palm_' + h] = M(1, 0, 0).lerp(FWD, e).normalized()
            f['curl_' + h] = mix(f['curl_' + h], rad(6), e)
            fr.append(f)
        clamp_pelvis(self.r, fr)
        return fr, dict(loop=False, speed=0)

    # ------------------------------------------------------------ locomotion
    def gait_clip(self, g, n, lean=0.0, mocap=None, arm_amp=1.0, bob=.02, sway=.022, pel_yaw=.09,
                  pel_roll=.06, z_off=-.012, arms=None, head_pitch=0.0):
        r, st, k = self.r, self.st, self.k
        stoop = st.get('stoop', 0)
        fr = []
        T = n / FPS
        mc = self.mc(mocap) if mocap else None
        means = {}
        if mc:
            samples = [mc.params(j / 40) for j in range(40)]
            for key in ('pel_yaw', 'pel_roll', 'ch_yaw', 'ch_roll', 'lean', 'tilt'):
                means[key] = sum(s[key] for s in samples) / 40
        for i in range(n):
            phi = i / n
            f = self.stand()
            run = g.run
            if run:
                z = z_off - bob * cos(4 * pi * (phi - g.duty / 2))
            else:
                z = z_off + bob * cos(4 * pi * (phi - g.duty / 2))
            side = sway * cos(2 * pi * (phi - g.duty / 2))
            f['pelvis'] = r.pelvis + V((side * k, -sin(lean) * .03, z * k - stoop * .03))
            yaw = -pel_yaw * cos(2 * pi * phi)
            roll = -pel_roll * cos(2 * pi * (phi - g.duty / 2))
            cyaw = -yaw * .9
            croll = -roll * .5
            lean_dev = .02 * cos(4 * pi * phi)
            tilt = 0.0
            if mc:
                m = mc.params(phi)
                yaw = .5 * yaw + .5 * (m['pel_yaw'] - means['pel_yaw'])
                roll = .5 * roll + .5 * (m['pel_roll'] - means['pel_roll'])
                cyaw = m['ch_yaw'] - means['ch_yaw']
                croll = (m['ch_roll'] - means['ch_roll']) * .7
                lean_dev = (m['lean'] - means['lean']) * .7
                tilt = (m['tilt'] - means['tilt']) * .4
            f['pelvis_rot'] = rz(yaw) @ ry(roll) @ rx(lean * .4 + stoop * .15)
            f['chest_rot'] = rz(cyaw) @ ry(croll + tilt) @ rx(lean + lean_dev + stoop * .8)
            f['head_rot'] = rz(cyaw * .15) @ rx(lean * .25 + head_pitch + lean_dev * .3 + stoop * .3)
            for s in SIDES:
                ph = (phi + (0 if s == 'l' else .5)) % 1.0
                a, p, toe, _ = g.foot(s, ph)
                f['ankle_' + s] = a
                f['footpitch_' + s] = p
                f['toe_' + s] = max(0.0, toe)
                f['footyaw_' + s] = SGN[s] * rad(6)
                if arms:
                    arms(f, s, phi)
                if mc:
                    mocap_arms(mc.params(phi), f, s, f['chest_rot'], amp=arm_amp,
                               abd_extra=st.get('abd', rad(9)) - rad(9))
            if st.get('bag'):
                f['arm_r'] = rad(3) + .05 * cos(2 * pi * phi)
                f['abd_r'], f['elb_r'], f['curl_r'] = rad(12), rad(9), rad(70)
            fr.append(f)
        clamp_pelvis(r, fr)
        return fr

    # ------------------------------------------------------------ motion capture
    def mocap_gait(self, src, speed, lean, duty=None, run=False, arm_amp=1.0, stride_scale=1.0, lift=1.0,
                   period=None, width_min=.065, head_pitch=0.0, arm_shift=0.0, elbow_add=0.0):
        """retarget a CMU cycle (file, first frame, last frame) to this rig. Upper body, hip motion and the
        swing arc come from the capture; during stance the foot rolls heel -> flat -> toe exactly at -speed."""
        r, st, k = self.r, self.st, self.k
        stoop = st.get('stoop', 0)
        c = Cycle('%s/%s.bvh' % (self.mocap_dir, src[0]), src[1], src[2], r.leg_len)
        T = period or c.period * (.5 + .5 * math.sqrt(k))
        n = max(8, round(T * FPS))
        T = n / FPS
        M = 60
        S = [c.smoothed(j / M) for j in range(M)]
        mean = lambda fn: sum(fn(p) for p in S) / M
        up_of = lambda p: p['Neck1'] - p['Hips']
        side_of = lambda p: p['LeftUpLeg'] - p['RightUpLeg']
        sh_of = lambda p: p['LeftArm'] - p['RightArm']
        lean_of = lambda p: math.atan2(-up_of(p).y, up_of(p).z)
        hipz, hipx, hipy = mean(lambda p: p['Hips'].z), mean(lambda p: p['Hips'].x), mean(lambda p: p['Hips'].y)
        lean0 = mean(lean_of)
        head0 = mean(lambda p: math.atan2(-(p['Head'] - p['Neck1']).y, (p['Head'] - p['Neck1']).z))
        pyaw0, proll0 = mean(lambda p: yaw_roll(side_of(p))[0]), mean(lambda p: yaw_roll(side_of(p))[1])
        cyaw0, croll0 = mean(lambda p: yaw_roll(sh_of(p))[0]), mean(lambda p: yaw_roll(sh_of(p))[1])

        feet = {}
        for s, side in (('l', 'Left'), ('r', 'Right')):
            g = SGN[s]
            a0, d_c = c.stance(side)
            d = duty or min(.66 if not run else .42, max(.56 if not run else .24, d_c))
            start = 0.0 if s == 'l' else .5
            ank = [c.smoothed(a0 + u * d_c)[side + 'Foot'] for u in (0, .25, .5, .75, 1)]
            raw_pitch = lambda p: math.atan2(-(p[side + 'ToeBase'].z - p[side + 'Foot'].z),
                                             -(p[side + 'ToeBase'].y - p[side + 'Foot'].y))
            flat = sorted(raw_pitch(c.at(a0 + u * d_c)) for u in (.3, .35, .4, .45, .5, .55, .6))[3]
            strike_m = min(rad(2), max(rad(-24), raw_pitch(c.at(a0)) - flat))
            off_m = min(rad(62), max(rad(20), raw_pitch(c.at(a0 + d_c)) - flat))
            strike = (rad(-6) if run else rad(-17)) * (1.0 if speed > .9 else .65) + strike_m * .25
            toeoff = off_m if run else .5 * off_m + .5 * rad(42)
            if speed < 1.0:
                toeoff *= .75
            travel = speed * d * T
            mid_y = sum(p.y for p in ank) / len(ank) - hipy
            ycentre = max(-.09, min(.07, mid_y * .7))
            xm = sum(p.x for p in ank) / len(ank) - hipx
            tx = g * min(.12, max(width_min * k, st.get('walk_width', abs(xm)) * (.8 if run else 1.0)))
            feet[s] = dict(side=side, d=d, start=start, a0=a0, d_c=d_c, flat=flat, strike=strike,
                           toeoff=toeoff, travel=travel, ycentre=ycentre, tx=tx)

        def pitch_st(ft, u):
            sk, off = ft['strike'], ft['toeoff']
            if run:
                return curve([(0, sk), (.2, 0), (.42, 0), (.7, off * .35), (1, off)], u)
            return curve([(0, sk), (.16, 0), (.34, 0), (.55, 0), (.7, off * .12), (.85, off * .45), (1, off)], u)

        def contact(s, ft, u):
            p = pitch_st(ft, u)
            off = V((0, -ft['travel'] / 2 + ft['ycentre'] + ft['travel'] * u, 0))
            return foot_contact(r, s, p, 0.0, off, ft['tx']), p

        def mocap_ankle(ft, phi_c):
            a = c.smoothed(phi_c)[ft['side'] + 'Foot']
            return V((0, (a.y - hipy) * stride_scale, a.z))

        def foot(s, phi):
            ft = feet[s]
            rel = (phi - ft['start']) % 1.0
            d = ft['d']
            if rel < d:
                u = rel / d
                a, p = contact(s, ft, u)
                return a, p, max(0.0, p)
            u = (rel - d) / (1 - d)
            a1, p1 = contact(s, ft, 1.0)
            a0, p0 = contact(s, ft, 0.0)
            # swing: capture arc, corrected so that it starts and ends on the contact model
            sw = 1 - ft['d_c']
            m = mocap_ankle(ft, ft['a0'] + ft['d_c'] + u * sw)
            m0 = mocap_ankle(ft, ft['a0'] + ft['d_c'])
            m1 = mocap_ankle(ft, ft['a0'] + ft['d_c'] + sw)
            e0, e1 = a1 - m0, a0 - m1
            w = smooth(u)
            pos = m + e0 * (1 - w) + e1 * w
            vel = speed * (1 - d) * T  # leave and meet the ground at ground speed
            herm = hermite(a1, a0, V((0, vel, 0)), V((0, vel, 0)), u)
            edge = (1 - min(1.0, u / .22)) ** 2 + (1 - min(1.0, (1 - u) / .22)) ** 2
            pos.y = pos.y + (herm.y - pos.y) * min(1.0, edge)
            pos.x = a1.x + (a0.x - a1.x) * w
            zbase = a1.z + (a0.z - a1.z) * w
            pos.z = max(pos.z, zbase + (.018 if not run else .05) * math.sin(pi * u) ** 1.3)
            pos.z = zbase + (pos.z - zbase) * (1 + (lift - 1) * math.sin(pi * u))
            p = curve([(0, p1), (.3, p1 * .55), (.62, p0 * .15), (.85, p0 * 1.1), (1, p0)], u)
            return pos, p, p1 * max(0.0, 1 - u * 3.5)

        fr = []
        for i in range(n):
            phi = i / n
            m = c.smoothed(feet['l']['a0'] + phi) if False else c.smoothed(phi - feet['l']['start'] + feet['l']['a0'])
            f = self.stand()
            h = m['Hips']
            f['pelvis'] = r.pelvis + V(((h.x - hipx) * (1.0 if not run else .6), -math.sin(lean) * .03,
                                        (h.z - hipz) - (.012 * k if not run else .045 * k) - stoop * .03))
            pyaw, proll = yaw_roll(side_of(m))
            cyaw, croll = yaw_roll(sh_of(m))
            yaw, roll = pyaw - pyaw0, proll - proll0
            cy, cr = (cyaw - cyaw0), (croll - croll0) * .7
            dev = (lean_of(m) - lean0) * .8
            f['pelvis_rot'] = rz(yaw) @ ry(roll) @ rx(lean * .4 + stoop * .15)
            f['chest_rot'] = rz(cy) @ ry(cr) @ rx(lean + dev + stoop * .8)
            hd = m['Head'] - m['Neck1']
            f['head_rot'] = rz(cy * .1) @ rx(lean * .25 + head_pitch + stoop * .3 +
                                              (math.atan2(-hd.y, hd.z) - head0) * .3)
            for s in SIDES:
                a, p, toe = foot(s, phi)
                f['ankle_' + s] = a
                f['footpitch_' + s] = p
                f['toe_' + s] = max(0.0, toe)
                f['footyaw_' + s] = SGN[s] * rad(7)
                f['knee_' + s] = V((SGN[s] * .06, -1, 0)).normalized()
                # arms: directions of the captured upper arm and forearm in the chest frame
                side = feet[s]['side']
                inv = rz(cyaw).conjugated()
                u = inv @ (m[side + 'ForeArm'] - m[side + 'Arm']).normalized()
                fa = inv @ (m[side + 'Hand'] - m[side + 'ForeArm']).normalized()
                f['arm_' + s] = math.atan2(-u.y, -u.z) * arm_amp + arm_shift - lean * (.3 if run else 0)
                abd = math.asin(max(-1, min(1, SGN[s] * u.x)))
                f['abd_' + s] = max(rad(6), min(rad(18), abd)) + st.get('abd', rad(9)) - rad(9)
                f['elb_' + s] = max(rad(8), min(rad(125), u.angle(fa) * (min(1.0, arm_amp) if not run else 1.0) + elbow_add))
                f['wflex_' + s] = rad(5)
                f['armin_' + s] = rad(3)
                if run:
                    f['curl_' + s] = rad(52)
                    f['armin_' + s] = rad(9)
                    f['abd_' + s] += rad(3)
                    f['shrug_' + s] = 0.0
            if st.get('bag'):
                f['arm_r'] = rad(3) + .05 * cos(2 * pi * phi)
                f['abd_r'], f['elb_r'], f['curl_r'] = rad(12), rad(9), rad(70)
            fr.append(f)
        clamp_pelvis(r, fr)
        duty = (feet['l']['d'] + feet['r']['d']) / 2
        return fr, dict(loop=True, speed=speed, contacts=[0.0, T / 2], duty=round(duty, 3))

    def walk_arms(self, amp, base_elb=rad(18), flex_amp=rad(18), elb_amp=rad(16)):
        def arms(f, s, phi):
            ph = phi + (0 if s == 'l' else .5)
            sw = -cos(2 * pi * ph)  # forward when the opposite foot leads
            f['arm_' + s] = rad(2) + flex_amp * amp * sw
            f['elb_' + s] = base_elb + elb_amp * amp * (.5 - .5 * cos(2 * pi * (ph - .57)))
            f['wflex_' + s] = rad(6) + rad(8) * sin(2 * pi * ph - 1.2)
        return arms

    def clip_walk(self):
        st = self.st
        v = st.get('walk_speed', 1.4)
        src = st.get('mocap_walk', ['07_01', 55, 186])
        return self.mocap_gait(src, v, rad(3), duty=st.get('duty'), arm_amp=st.get('arm_amp', 1.0),
                               period=st.get('walk_period'), head_pitch=st.get('head_pitch', 0))

    def clip_walk_back(self):
        v, n = 1.1, 32
        g = Gait(self.r, v, n / FPS, .62, strike=rad(20), toeoff=rad(-9), lift=.07,
                 direction=V((0, 1, 0)), width=.1 * self.k, centre=.02)
        fr = self.gait_clip(g, n, lean=rad(4), arms=self.walk_arms(-.55), bob=.014, pel_yaw=-.05,
                            z_off=-.035)
        return fr, dict(loop=True, speed=v, contacts=[0.0, n / FPS / 2])

    def clip_run(self):
        return self.mocap_gait(['09_02', 7, 96], 3.5, rad(8), run=True, arm_amp=.95, duty=.32,
                               elbow_add=rad(8), arm_shift=rad(12))

    def clip_sprint(self):
        # CMU has no flat-out sprint: the fastest capture, with a longer stride, quicker cadence and arm drive
        return self.mocap_gait(['16_46', 46, 127], 6.0, rad(16), run=True, arm_amp=1.15, duty=.25, arm_shift=rad(18),
                               stride_scale=1.3, lift=1.45, period=.6, elbow_add=rad(12), head_pitch=rad(-5))

    def strafe(self, sgn):
        v, n = 1.7, 18
        g = Gait(self.r, v, n / FPS, .44, strike=rad(8), toeoff=rad(16), lift=.075,
                 direction=V((sgn, 0, 0)), width=.19 * self.k)

        def arms(f, s, phi):
            ph = phi + (0 if s == 'l' else .5)
            f['arm_' + s] = rad(6) + rad(7) * sin(2 * pi * ph)
            f['abd_' + s] = rad(15) + rad(5) * sin(4 * pi * phi)
            f['elb_' + s] = rad(38) + rad(8) * sin(4 * pi * phi + 1)

        fr = self.gait_clip(g, n, lean=rad(6), arms=arms, bob=.018, sway=0.0, pel_yaw=.03,
                            pel_roll=.02, z_off=-.06)
        for f in fr:
            f['chest_rot'] = ry(sgn * .04) @ f['chest_rot']
        return fr, dict(loop=True, speed=v, contacts=[0.0, n / FPS / 2], direction='left' if sgn > 0 else 'right')

    def clip_strafe_l(self):
        return self.strafe(1)

    def clip_strafe_r(self):
        return self.strafe(-1)

    def turn(self, sgn):
        r = self.r
        n, duty, omega = 24, .62, 1.9
        T = n / FPS
        fr = []
        for i in range(n):
            phi = i / n
            f = self.stand()
            for s in SIDES:
                ph = (phi + (0 if (s == 'l') == (sgn > 0) else .5)) % 1.0
                base = f['ankle_' + s]
                half = omega * duty * T / 2
                if ph < duty:
                    ang = sgn * (half - omega * ph * T)
                    lift = 0.0
                else:
                    u = (ph - duty) / (1 - duty)
                    ang = sgn * (-half + 2 * half * smooth(u))
                    lift = sin(pi * u)
                p = rz(ang) @ V((base.x, base.y, 0))
                f['ankle_' + s] = V((p.x, p.y, base.z + .065 * lift))
                f['footyaw_' + s] = f['footyaw_' + s] + ang
                f['footpitch_' + s] = rad(14) * lift
            f['pelvis'] = f['pelvis'] + V((.02 * sgn * sin(2 * pi * phi + pi * .35), 0, -.02 + .008 * cos(4 * pi * phi)))
            f['pelvis_rot'] = f['pelvis_rot'] @ rz(sgn * .09)
            f['chest_rot'] = f['chest_rot'] @ rz(sgn * .15)
            f['head_rot'] = f['head_rot'] @ rz(sgn * .28)
            for s in SIDES:
                f['abd_' + s] += rad(3)
                f['arm_' + s] += SGN[s] * sgn * rad(5) * sin(2 * pi * phi)
                f['elb_' + s] += rad(6)
            fr.append(f)
        clamp_pelvis(r, fr)
        # left turn = character rotates counter-clockwise seen from above
        return fr, dict(loop=True, speed=0, turnRate=omega, contacts=[0.0, T / 2])

    def clip_turn_l(self):
        return self.turn(1)

    def clip_turn_r(self):
        return self.turn(-1)

    # ------------------------------------------------------------ keyframed
    def keyed(self, keys, dur):
        """keys: [(time, frame dict)] -> per-frame interpolation with eased catmull-rom feel"""
        fr = []
        n = int(round(dur * FPS))

        def tangent(j, name):
            if j == 0 or j == len(keys) - 1:
                return None
            a, b = keys[j - 1], keys[j + 1]
            va, v, vb = a[1][name], keys[j][1][name], b[1][name]
            if isinstance(v, Q):
                return None
            m = (vb - va) * (1.0 / (b[0] - a[0]))
            if isinstance(v, float):
                if (vb - v) * (v - va) <= 0:
                    return 0.0
            return m

        for i in range(n + 1):
            t = i / FPS
            j = 0
            while j < len(keys) - 2 and t > keys[j + 1][0]:
                j += 1
            t0, a = keys[j]
            t1, b = keys[j + 1]
            h = t1 - t0
            u = min(1.0, max(0.0, (t - t0) / h))
            f = {}
            for name in a:
                va, vb = a[name], b[name]
                if isinstance(va, Q):
                    f[name] = va.slerp(vb, smooth(u))
                    continue
                zero = va * 0.0
                m0 = tangent(j, name)
                m1 = tangent(j + 1, name)
                m0 = zero if m0 is None else m0 * h
                m1 = zero if m1 is None else m1 * h
                u2, u3 = u * u, u * u * u
                f[name] = (va * (2 * u3 - 3 * u2 + 1) + m0 * (u3 - 2 * u2 + u) +
                           vb * (-2 * u3 + 3 * u2) + m1 * (u3 - u2))
            fr.append(f)
        return fr

    def pose(self, **kw):
        f = self.stand()
        for s in SIDES:
            f['armin_' + s] = rad(12)
        r = self.r
        for key, val in kw.items():
            if key == 'pz':
                f['pelvis'] = f['pelvis'] + V((0, 0, val))
            elif key.endswith('_b'):  # apply to both sides
                for s in SIDES:
                    f[key[:-2] + '_' + s] = val
            else:
                f[key] = val
        return f

    def clip_jump_start(self):
        r = self.r
        st = self.pose()
        crouch = self.pose(pz=-.24 * self.k, chest_rot=rx(.42), pelvis_rot=rx(.22), head_rot=rx(.05),
                           arm_b=rad(-36), elb_b=rad(32), abd_b=rad(14))
        up = self.pose(pz=.035, chest_rot=rx(.06), head_rot=rx(-.08), arm_b=rad(48), elb_b=rad(70),
                       abd_b=rad(20), footpitch_b=rad(40), toe_b=rad(35))
        for s in SIDES:
            up['ankle_' + s] = foot_contact(r, s, rad(40), 0, V((0, 0, 0)), SGN[s] * self.sw)
        fr = self.keyed([(0, st), (.16, crouch), (.34, up)], .34)
        return fr, dict(loop=False, speed=0, takeoff=.3)

    def air_pose(self, t):
        a = sin(2 * pi * t / 1.2)
        f = self.pose(pz=.0, chest_rot=rx(.13), pelvis_rot=rx(.04), head_rot=rx(.1),
                      arm_b=rad(-2) + .08 * a, elb_b=rad(32) - .08 * a, abd_b=rad(30) + .06 * a,
                      curl_b=rad(18))
        r = self.r
        al, ar = r.leg['l']['ankle'], r.leg['r']['ankle']
        f['ankle_l'] = V((self.sw, al.y - .17, al.z + .26 + .025 * a))
        f['ankle_r'] = V((-self.sw, ar.y + .08, al.z + .13 - .02 * a))
        f['footpitch_l'], f['footpitch_r'] = rad(8), rad(32)
        return f

    def clip_fall(self):
        fr = [self.air_pose(i / FPS) for i in range(36)]
        return fr, dict(loop=True, speed=0)

    def clip_land(self):
        air = self.air_pose(0)
        hit = self.pose(pz=-.11 * self.k, chest_rot=rx(.2), pelvis_rot=rx(.1), arm_b=rad(20), elb_b=rad(40), abd_b=rad(28))
        low = self.pose(pz=-.27 * self.k, chest_rot=rx(.45), pelvis_rot=rx(.25), head_rot=rx(.08), arm_b=rad(34),
                        elb_b=rad(55), abd_b=rad(22))
        rise = self.pose(pz=-.07, chest_rot=rx(.12), arm_b=rad(8), elb_b=rad(24))
        fr = self.keyed([(0, air), (.07, hit), (.18, low), (.38, rise), (.6, self.pose())], .6)
        return fr, dict(loop=False, speed=0, contacts=[0.07])

    # ------------------------------------------------------------ sitting
    def seated(self, hip_z, pelvis_back, recline, chest, ankle_y, ankle_z, knee_w, ankle_w):
        r = self.r
        f = self.pose()
        hz = r.head['thigh_l'].z - r.pelvis.z
        f['pelvis'] = V((0, pelvis_back, hip_z - hz))
        f['pelvis_rot'] = rx(recline)
        f['chest_rot'] = rx(chest)
        f['head_rot'] = rx(.03)
        for s in SIDES:
            g = SGN[s]
            f['ankle_' + s] = V((g * ankle_w, ankle_y, ankle_z))
            f['knee_' + s] = V((g * knee_w, -.5, 1.0)).normalized()
            f['footyaw_' + s] = g * rad(9)
        return f

    def clip_sit_bench(self):
        r, st = self.r, self.st
        stoop = st.get('stoop', 0)
        fr = []
        L = 8.0
        rest_y = r.leg['l']['ankle'].y
        for i in range(int(L * FPS)):
            t = i / FPS
            f = self.seated(.555, .04, rad(-9), rad(1) + stoop * .9, rest_y - .40 * self.k, r.ankle_h,
                            .13, st.get('sit_w', .13))
            f['ankle_r'] = f['ankle_r'] + V((0, .07, 0))
            f['head_rot'] = rot(.3 * sin(2 * pi * t / L) + .1 * sin(6 * pi * t / L + 2), .06 + .03 * sin(4 * pi * t / L), 0)
            self.breathe(f, t)
            H = V((0, .04, .555))
            for s in SIDES:
                g = SGN[s]
                knee_y = -.34 * self.k
                f['wrist_' + s] = V((g * .13, knee_y * .72 + .015 * sin(2 * pi * t / L + g), .66))
                f['elbow_' + s] = V((g * .8, .6, -.1))
                f['fingers_' + s] = V((-g * .25, -1, -.18)).normalized()
                f['palm_' + s] = V((0, -.1, -1)).normalized()
                f['curl_' + s] = rad(20)
            if st.get('bag'):
                # bag hangs from the hand beside the bench, same hand orientation as when standing
                D0, _ = r.solve(self.idle_frame(0.0))
                f['wrist_r'] = V((-.36 * self.k, -.16, .66))
                f['elbow_r'] = V((-.7, .7, 0))
                f['fingers_r'] = D0['hand_r'] @ r.armd['r']['fdir']
                f['palm_r'] = D0['hand_r'] @ r.armd['r']['palm']
                f['curl_r'] = rad(70)
            fr.append(f)
        return fr, dict(loop=True, speed=0, seatHeight=.45)

    def drive_frame(self, wheel_angle=0.0, t=0.0):
        r = self.r
        f = self.seated(.50, .03, rad(-16), rad(-9), -.63, .20, .17, .14)
        f['head_rot'] = rot(wheel_angle * .12, .03, -wheel_angle * .04)
        self.breathe(f, t, .6)
        C = V((0, -WHEEL['center'][1], WHEEL['center'][2]))
        R = WHEEL['radius']
        ti = rad(WHEEL['tilt_deg'])
        up = V((0, -sin(ti), cos(ti)))
        for s in SIDES:
            g = SGN[s]
            # clock angle measured from 12 o'clock, positive towards the driver's left
            th = g * rad(62) + wheel_angle
            rim = C + X * (R * sin(th)) + up * (R * cos(th))
            out = (rim - C).normalized()
            tang = X * cos(th) - up * sin(th)  # increasing theta
            tang = tang * (-g)  # towards 12 o'clock from this hand
            fing = (V((0, -1, 0)) * .75 + tang * .55 - out * .1).normalized()
            palm = (-out * .9 + V((0, -.2, 0))).normalized()
            f['wrist_' + s] = rim + out * .028 + V((0, .070, -.008))
            f['elbow_' + s] = V((g * .7, .3, -.65))
            f['fingers_' + s] = fing
            f['palm_' + s] = palm
            f['curl_' + s] = rad(62)
        return f

    def clip_drive_idle(self):
        L = 4.0
        fr = []
        for i in range(int(L * FPS)):
            t = i / FPS
            f = self.drive_frame(0, t)
            f['head_rot'] = f['head_rot'] @ rot(.05 * sin(2 * pi * t / L), 0, 0)
            fr.append(f)
        return fr, dict(loop=True, speed=0, hipHeight=.5)

    def clip_drive_left(self):
        return [self.drive_frame(rad(65), i / FPS) for i in range(120)], dict(loop=True, speed=0, wheelAngleDeg=65)

    def clip_drive_right(self):
        return [self.drive_frame(rad(-65), i / FPS) for i in range(120)], dict(loop=True, speed=0, wheelAngleDeg=-65)

    def car_keys(self):
        r = self.r
        al = r.leg['l']['ankle']
        sit = self.drive_frame(0, 0)
        hz = r.head['thigh_l'].z - r.pelvis.z
        ox = .78  # standing spot: to the driver's left of the seat

        def hands(f, lw=None, rw=None):
            """give every key the same IK hand channels"""
            D, pel = r.solve(f)
            for s in SIDES:
                wr = r.lastP['hand_' + s].copy()
                f['wrist_' + s] = wr
                f['elbow_' + s] = V((SGN[s] * .5, .8, -.4))
                f['fingers_' + s] = D['hand_' + s] @ r.armd[s]['fdir']
                f['palm_' + s] = D['hand_' + s] @ r.armd[s]['palm']
                f.setdefault('knee_' + s, V((SGN[s] * .1, -1, 0)).normalized())
            if lw:
                f['wrist_l'] = lw
            if rw:
                f['wrist_r'] = rw
            return f

        def stand_at(x, y):
            f = self.pose()
            f['pelvis'] = f['pelvis'] + V((x, y, 0))
            for s in SIDES:
                f['ankle_' + s] = f['ankle_' + s] + V((x, y, 0))
            return f

        k0 = hands(stand_at(ox, .10))
        # reach for the door handle
        k1f = stand_at(ox, .08)
        k1f['chest_rot'] = rz(rad(-14)) @ rx(.12)
        k1f['head_rot'] = rz(rad(-22)) @ rx(.15)
        k1 = hands(k1f, rw=V((ox - .42, -.28, .98)))
        # right foot goes in, hips start to move over the sill
        k2f = self.pose()
        k2f['pelvis'] = V((.50, .05, .84 - hz))
        k2f['pelvis_rot'] = rz(rad(8)) @ rx(.16)
        k2f['chest_rot'] = rz(rad(4)) @ rx(.48)
        k2f['head_rot'] = rx(.3)
        k2f['ankle_r'] = V((.10, -.40, .36))
        k2f['ankle_l'] = V((ox - .08, .06, al.z))
        k2f['knee_r'] = V((0, -.6, .8)).normalized()
        k2f['footpitch_r'] = rad(12)
        k2 = hands(k2f, lw=V((.62, -.20, 1.12)), rw=V((.02, -.34, .92)))
        # sitting down, head ducked under the roof
        k3f = self.pose()
        k3f['pelvis'] = V((.14, .05, .57 - hz))
        k3f['pelvis_rot'] = rx(-.05)
        k3f['chest_rot'] = rz(rad(3)) @ ry(-.08) @ rx(.34)
        k3f['head_rot'] = rx(.22)
        k3f['ankle_r'] = V((-.12, -.60, .22))
        k3f['ankle_l'] = V((ox - .22, -.06, al.z + .06))
        k3f['knee_r'] = V((-.15, -.4, 1)).normalized()
        k3f['knee_l'] = V((.5, -.6, .7)).normalized()
        k3 = hands(k3f, lw=V((.48, -.22, 1.0)), rw=V((-.10, -.38, .86)))
        # left leg swings in
        k4f = self.drive_frame(0, 0)
        k4f['chest_rot'] = rx(.04)
        k4f['ankle_l'] = V((.36, -.42, .40))
        k4f['knee_l'] = V((.3, -.4, .9)).normalized()
        k4 = dict(k4f)
        k4['wrist_l'] = V((.42, -.26, .92))
        k5 = dict(sit)
        for f in (k0, k1, k2, k3, k4, k5):
            for name, val in (('shrug_l', 0.0), ('shrug_r', 0.0)):
                f.setdefault(name, val)
        keys = set(k0) & set(k1) & set(k2) & set(k3) & set(k4) & set(k5)
        return [(t, {n: f[n] for n in keys}) for t, f in
                ((0, k0), (.35, k1), (.85, k2), (1.35, k3), (1.75, k4), (2.2, k5))], ox

    def clip_enter_car(self):
        keys, ox = self.car_keys()
        fr = self.keyed(keys, 2.2)
        return fr, dict(loop=False, speed=0, startOffset=[ox, 0, -.10])

    def clip_exit_car(self):
        keys, ox = self.car_keys()
        fr = self.keyed(keys, 2.2)[::-1]
        return fr, dict(loop=False, speed=0, endOffset=[ox, 0, -.10])

    def build(self, name):
        return getattr(self, 'clip_' + name)()

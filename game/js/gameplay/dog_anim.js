// Postures, idle actions and gaits of the two dogs, as pure pose data for dog_pose.js.
import { clamp, lerp, v3 } from './physics.js';
import { standPose, copyPose, solve, LEGS } from './dog_pose.js';
import { invRotate } from './physics.js';

const set = (p, o) => { for (const k in o) p[k] = LEGS.includes(k) ? { ...p[k], ...o[k] } : o[k]; return p; };
const smooth01 = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
// 0 -> 1 -> 0 envelope of an action lasting `dur` seconds
export const bell = (t, dur, fade = 0.35) => smooth01(0, fade, t) * (1 - smooth01(dur - fade, dur, t));

// elbow and knee directions are written above as seen in model space; solve() wants them relative to the trunk
function carried(sk, poses) {
  for (const p of Object.values(poses)) {
    const { q } = solve(sk, p);
    for (const leg of LEGS) { const v = invRotate(q[leg[0] === 'f' ? 'chest' : 'hips'], v3(...p[leg].pole)); p[leg] = { ...p[leg], pole: [v.x, v.y, v.z] }; }
  }
  return poses;
}

function mirrored(p) {
  const flip = (l) => ({ ...l, p: [-l.p[0], l.p[1], l.p[2]], a: -l.a, pole: [-l.pole[0], l.pole[1], l.pole[2]] });
  const turn = (v) => [v[0], -v[1], -v[2]];
  return { ...p, h: [-p.h[0], p.h[1], p.h[2]], rot: turn(p.rot), sp: turn(p.sp), nk: turn(p.nk), hd: turn(p.hd),
    ear: [p.ear[1], p.ear[0]], tail: [p.tail[0], -p.tail[1], p.tail[2]], fl: flip(p.fr), fr: flip(p.fl), hl: flip(p.hr), hr: flip(p.hl) };
}

export function smallPoses(sk) {
  const base = () => standPose(sk);
  // sphinx with the rump rolled onto one hip and swung out to the dog's right, as by the bins
  const lie = set(base(), {
    h: [-0.070, 0.087, -0.150], rot: [0.02, 0.42, -0.36], sp: [0.16, -0.48, 0.24], nk: [-0.08, -0.34, 0.04], hd: [-0.06, -0.32, 0.03], lid: 0.34,
    tail: [0.34, -0.85, 0.08], ear: [0, 0],
    fl: { p: [0.050, 0.018, 0.275], m: 1.45, pole: [0.25, 0.15, -1] },
    fr: { p: [-0.064, 0.018, 0.265], m: 1.45, pole: [-0.25, 0.15, -1] },
    hl: { p: [-0.135, 0.020, 0.042], m: 1.50, a: -0.75, pole: [0.9, 0.35, 0.2] },
    hr: { p: [-0.226, 0.020, -0.012], m: 1.50, a: -0.45, pole: [-0.8, 0.45, 0.6] },
  });
  // chin flat on the paving, eyes on the viewer
  const chin = set(copyPose(lie), {
    h: [-0.070, 0.108, -0.145], rot: [-0.06, 0.42, -0.30], sp: [-0.16, -0.48, 0.20], nk: [-1.18, -0.48, 0], hd: [0.94, -0.42, 0.06], lid: 0.30,
    ear: [-0.15, -0.15],
    fl: { p: [0.105, 0.018, 0.238], m: 1.45, pole: [0.8, 0.2, -0.7] },
    fr: { p: [-0.110, 0.018, 0.222], m: 1.45, pole: [-0.6, 0.2, -0.8] },
  });
  // looking back over the shoulder
  const profile = set(copyPose(lie), { nk: [0.16, -1.35, 0], hd: [-0.08, -0.80, 0.08], lid: 0.12 });
  const sit = set(base(), {
    h: [0, 0.088, -0.070], rot: [0.46, 0, 0], sp: [0.16, 0, 0], nk: [-0.36, 0, 0], hd: [-0.30, 0, 0], tail: [0.28, 0.5, 0.06], lid: 0.32,
    fl: { p: [0.058, 0.022, 0.185], m: 0.42, pole: [0.1, 0, -1] }, fr: { p: [-0.058, 0.022, 0.185], m: 0.42, pole: [-0.1, 0, -1] },
    hl: { p: [0.095, 0.020, 0.005], m: 1.52, a: 0.2, pole: [0.5, 0.5, 0.7] }, hr: { p: [-0.095, 0.020, 0.005], m: 1.52, a: -0.2, pole: [-0.5, 0.5, 0.7] },
  });
  const stand = set(base(), { nk: [0.05, 0, 0], tail: [0.55, 0, 0.22] });
  return carried(sk, { lie, chin, profile, sit, stand });
}

export function bigPoses(sk) {
  const base = () => standPose(sk);
  // curled on its side, head on the ground by the hind paws
  const sleep = set(base(), {
    h: [-0.022, 0.180, -0.320], rot: [0.04, -0.655, 0.694], sp: [-0.959, 1.224, 0.354], nk: [-1.975, -0.202, 0.452], hd: [0.597, 0.707, -1.202],
    lid: 1, ear: [-0.1, -0.1], tail: [0.34, -1.3, 0.1],
    fl: { p: [0.330, 0.075, 0.170], m: 1.40, a: -0.35, pole: [0.3, 0.4, -1] },
    fr: { p: [0.240, 0.038, 0.070], m: 1.45, a: 0.15, pole: [-0.6, 0.3, -0.6] },
    hl: { p: [0.330, 0.075, -0.020], m: 1.20, a: 0.45, pole: [0.3, 0.45, 1] },
    hr: { p: [0.220, 0.038, -0.170], m: 1.35, a: 0.75, pole: [0.5, -0.2, 0.9] },
  });
  // head up, still lying: rolled onto one hip
  const lie = set(base(), {
    h: [-0.04, 0.170, -0.290], rot: [0.0, -0.12, 0.45], sp: [0.08, 0.22, -0.35], nk: [0.10, 0.10, -0.05], hd: [-0.12, 0.05, 0],
    tail: [0.34, -0.9, 0.05],
    fl: { p: [0.125, 0.038, 0.495], m: 1.45, pole: [0.3, 0.2, -1] },
    fr: { p: [-0.125, 0.038, 0.475], m: 1.45, pole: [-0.3, 0.2, -1] },
    hl: { p: [0.265, 0.040, -0.150], m: 1.45, a: 0.35, pole: [0.4, 0.3, 0.9] },
    hr: { p: [0.085, 0.040, -0.130], m: 1.48, a: 0.55, pole: [0.2, 0.2, 1] },
  });
  const stand = set(base(), { nk: [-0.12, 0, 0], tail: [0.15, 0, 0.18] });
  // play bow: the long stretch after getting up
  const bow = set(base(), {
    h: [0, 0.505, -0.325], rot: [-0.34, 0, 0], sp: [-0.28, 0, 0], nk: [0.45, 0, 0], hd: [0.2, 0, 0], jaw: 0.1, lid: 0.5, tail: [0.9, 0, 0.2],
    fl: { p: [0.115, 0.040, 0.530], m: 1.45, pole: [0.15, 0.1, -1] }, fr: { p: [-0.115, 0.040, 0.530], m: 1.45, pole: [-0.15, 0.1, -1] },
  });
  // written with the face to the dog's left; the kennel's viewer sees the other side
  return carried(sk, { sleep: mirrored(sleep), lie: mirrored(lie), stand, bow });
}

// ---------------------------------------------------------------- idle actions: additive over the posture
export const ACTIONS = {
  earFlick: { dur: 0.45, run(p, t, d, r) { const i = r < 0.5 ? 0 : 1; p.ear[i] += Math.sin(t * 34) * 0.55 * bell(t, d, 0.1); } },
  blink: { dur: 0.22, run(p, t, d) { p.lid = Math.max(p.lid, bell(t, d, 0.1)); } },
  sigh: { dur: 3.2, run(p, t, d) { const k = Math.sin(Math.PI * clamp(t / d, 0, 1)); p.puff += 0.045 * k; p.nk[0] += 0.05 * k - 0.07 * bell(t - 1.6, 1.6, 0.6); } },
  shiftHead: { dur: 4, run(p, t, d, r) { const k = bell(t, d, 1.1); p.nk[1] += (r - 0.5) * 0.5 * k; p.hd[2] += (r < 0.5 ? 0.25 : -0.25) * k; p.nk[0] += 0.14 * bell(t, 2.2, 0.8); } },
  peek: { dur: 3, run(p, t, d) { const k = bell(t, d, 0.6); p.lid = lerp(p.lid, 0.15, k); p.ear[0] += 0.3 * k; p.ear[1] += 0.3 * k; } },
  lookAround: { dur: 7, run(p, t, d, r) {
    const k = bell(t, d, 1.0), s = r < 0.5 ? 1 : -1;
    p.lid = lerp(p.lid, 0.05, smooth01(0, 0.5, t) * (1 - smooth01(d - 1.4, d - 0.4, t)));
    p.nk[1] += s * (0.55 * bell(t - 0.8, 2.8, 0.9) - 0.5 * bell(t - 3.4, 2.8, 0.9));
    p.hd[1] += s * (0.3 * bell(t - 0.9, 2.6, 0.7) - 0.28 * bell(t - 3.5, 2.6, 0.7));
    p.ear[0] += 0.35 * k; p.ear[1] += 0.35 * k;
  } },
  tailThump: { dur: 2.2, run(p, t, d) { const k = bell(t, d, 0.3), s = Math.max(0, Math.sin(t * 11)); p.tail[0] += 0.38 * s * k; p.tail[2] += 0.2 * s * k; } },
  wag: { dur: 3, run(p, t, d) { const k = bell(t, d, 0.4); p.tail[1] += Math.sin(t * 13) * 0.55 * k; p.tail[0] += 0.2 * k; } },
  tilt: { dur: 2.6, run(p, t, d, r) { p.hd[2] += (r < 0.5 ? 0.42 : -0.42) * bell(t, d, 0.55); p.ear[0] += 0.3 * bell(t, d); p.ear[1] += 0.3 * bell(t, d); } },
  yawn: { dur: 2.6, run(p, t, d) {
    const k = smooth01(0.1, 0.9, t) * (1 - smooth01(1.8, 2.4, t));
    p.jaw += 0.85 * k; p.lid = Math.max(p.lid, 0.9 * k); p.hd[0] += 0.32 * k; p.nk[0] += 0.12 * k; p.ear[0] -= 0.45 * k; p.ear[1] -= 0.45 * k;
  } },
  pant: { dur: 6, run(p, t, d) { const k = bell(t, d, 0.5); p.jaw += (0.30 + 0.07 * Math.sin(t * 21)) * k; p.puff += 0.012 * Math.sin(t * 21) * k; } },
  bark: { dur: 0.6, run(p, t, d) { const k = bell(t - 0.08, 0.34, 0.09); p.jaw += 0.5 * k; p.hd[0] += 0.16 * k; p.puff += 0.02 * k; p.ear[0] += 0.2 * k; p.ear[1] += 0.2 * k; } },
};

// sitting: the right hind paw comes up behind the ear and drums; `at` is the head joint of the sitting pose
export function scratch(sk, pose, t, dur, at) {
  const k = bell(t, dur, 0.55), beat = Math.sin(t * 38) * bell(t - 0.6, dur - 1.2, 0.2);
  const g = pose.hr, to = [at.x - 0.062, at.y - 0.130 + beat * 0.018, at.z - 0.105 + beat * 0.022];
  g.p = g.p.map((v, i) => lerp(v, to[i], k));
  g.m = lerp(g.m, 2.5, k); g.a = lerp(g.a, -0.1, k);
  g.pole = [lerp(g.pole[0], -1, k), lerp(g.pole[1], -0.1, k), lerp(g.pole[2], 0.35, k)];
  pose.nk[2] += 0.40 * k; pose.hd[2] += (0.45 + beat * 0.05) * k; pose.hd[1] -= 0.25 * k; pose.nk[1] -= 0.2 * k;
  pose.sp[2] += 0.22 * k; pose.lid = Math.max(pose.lid, 0.65 * k); pose.ear[1] += beat * 0.2 * k;
  return pose;
}

// ---------------------------------------------------------------- walking and trotting
export const GAITS = {
  small: { walk: { v: 0.55, cycle: 0.56, duty: 0.64, lift: 0.035, phase: { hl: 0, fl: 0.25, hr: 0.5, fr: 0.75 } },
    trot: { v: 1.2, cycle: 0.33, duty: 0.46, lift: 0.055, phase: { hl: 0, fr: 0.02, hr: 0.5, fl: 0.52 } } },
  big: { walk: { v: 0.68, cycle: 0.80, duty: 0.63, lift: 0.06, phase: { hl: 0, fl: 0.25, hr: 0.5, fr: 0.75 } },
    trot: { v: 1.6, cycle: 0.47, duty: 0.46, lift: 0.09, phase: { hl: 0, fr: 0.02, hr: 0.5, fl: 0.52 } } },
};

const toWorld = (root, p) => { const s = Math.sin(root.yaw), c = Math.cos(root.yaw); return v3(root.x + p.x * c + p.z * s, p.y, root.z - p.x * s + p.z * c); };
const toModel = (root, p) => { const s = Math.sin(root.yaw), c = Math.cos(root.yaw), x = p.x - root.x, z = p.z - root.z; return v3(x * c - z * s, p.y, x * s + z * c); };

// Paws stand on fixed world points while the body travels over them, so they cannot skate.
export class Gait {
  constructor(sk, kind) { this.sk = sk; this.set = GAITS[kind]; this.feet = null; this.t = 0; this.name = 'walk'; }
  home(leg) { return this.sk.legs[leg].ball; }
  atHome(root) { return !this.feet || LEGS.every((l) => { const f = this.feet[l], h = toWorld(root, this.home(l)); return !f.air && Math.hypot(f.plant.x - h.x, f.plant.z - h.z) < 0.02; }); }
  start(root) { this.t = 0; this.feet = {}; for (const leg of LEGS) { const w = toWorld(root, this.home(leg)); this.feet[leg] = { plant: w, from: w, air: false, at: w }; } }
  stop() { this.feet = null; }
  // root: {x, z, yaw} after this step; returns the pose with the legs walking
  step(dt, root, speed, yawRate, pose) {
    if (!this.feet) this.start(root);
    const g = this.set[this.name], slow = clamp(speed / g.v, 0.35, 1.25), cycle = g.cycle / Math.sqrt(slow);
    const moving = speed > 0.02 || Math.abs(yawRate) > 0.05 || !this.atHome(root);
    this.t += dt / cycle;
    for (const leg of LEGS) {
      const f = this.feet[leg], ph = (this.t + 1 - g.phase[leg]) % 1, air = ph >= g.duty && (moving || f.air);
      if (air) {
        if (!f.air) { f.from = f.plant; f.air = true; }
        const u = (ph - g.duty) / (1 - g.duty), rest = (1 - u) * (1 - g.duty) * cycle, ahead = speed * (rest + g.duty * cycle * 0.5);
        const yaw = root.yaw + yawRate * (rest + g.duty * cycle * 0.5);
        const land = toWorld({ x: root.x + Math.sin(yaw) * ahead, z: root.z + Math.cos(yaw) * ahead, yaw }, this.home(leg));
        const s = u * u * (3 - 2 * u);
        f.at = v3(lerp(f.from.x, land.x, s), this.home(leg).y + Math.sin(Math.PI * u) * g.lift, lerp(f.from.z, land.z, s));
      } else {
        if (f.air) { f.air = false; f.plant = v3(f.at.x, this.home(leg).y, f.at.z); }
        f.at = f.plant;
      }
      const m = toModel(root, f.at), l = this.sk.legs[leg];
      // the pastern rolls over the planted paw as the body passes it
      const roll = clamp((m.z - l.ball.z) / this.sk.H * 1.5, -0.7, 0.7);
      pose[leg] = { p: [m.x, m.y, m.z], m: l.m + roll + (air ? (leg[0] === 'f' ? 0.9 : 0.35) * Math.sin(Math.PI * clamp((ph - g.duty) / (1 - g.duty), 0, 1)) : 0),
        a: 0, pole: [l.pole.x, l.pole.y, l.pole.z], t: 0 };
    }
    const bounce = this.name === 'trot' ? 0.045 : 0.018, w = clamp(speed / g.v, 0, 1);
    pose.h[1] += -0.07 * this.sk.H * w + Math.abs(Math.sin(this.t * Math.PI * 2)) * bounce * this.sk.H * w;
    pose.sp[1] += Math.sin(this.t * Math.PI * 2) * 0.09 * w;
    pose.nk[0] += Math.sin(this.t * Math.PI * 4) * 0.04 * w;
    return pose;
  }
  // true once every paw is back on the ground
  get planted() { return !this.feet || LEGS.every((l) => !this.feet[l].air); }
}

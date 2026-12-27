// Pure pose maths of the two dogs (no three.js, node tests). Model space: x = dog's left, y = up, z = forward;
// y = 0 is the ground under the dog. A pose is a tree of plain numbers, so poses blend by interpolation;
// solve() turns it into a world rotation (relative to the rest pose) and a position for every bone, legs by two-bone IK.
import { clamp, lerp, v3, add, sub, dot, cross, len, norm, rotate } from './physics.js';
import { solveTwoBone } from './ik.js';

export const LEGS = ['fl', 'fr', 'hl', 'hr'];
const CHAIN = { fl: ['humL', 'foreL', 'pastL', 'pawL', 'pawLEnd'], fr: ['humR', 'foreR', 'pastR', 'pawR', 'pawREnd'],
  hl: ['thighL', 'shinL', 'metaL', 'footL', 'footLEnd'], hr: ['thighR', 'shinR', 'metaR', 'footR', 'footREnd'] };
const MAX_STRETCH = 0.996;

export const qmul = (a, b) => ({ x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y, y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
  z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w, w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z });
const qx = (a) => ({ x: Math.sin(a / 2), y: 0, z: 0, w: Math.cos(a / 2) });
const qy = (a) => ({ x: 0, y: Math.sin(a / 2), z: 0, w: Math.cos(a / 2) });
const qz = (a) => ({ x: 0, y: 0, z: Math.sin(a / 2), w: Math.cos(a / 2) });
// pitch: nose up is positive; yaw: to the dog's left; roll: left side up
export const qEuler = (pitch, yaw, roll) => qmul(qmul(qy(yaw), qx(-pitch)), qz(roll));

// orthonormal frame with y along `dir` and x as close to `side` as possible, as matrix columns
function frame(dir, side) {
  const y = norm(dir);
  let x = sub(side, v3(y.x * dot(side, y), y.y * dot(side, y), y.z * dot(side, y)));
  if (len(x) < 1e-5) x = cross(y, Math.abs(y.z) < 0.9 ? v3(0, 0, 1) : v3(1, 0, 0));
  x = norm(x);
  return [x, y, cross(x, y)];
}
// rotation that carries frame a onto frame b
function between(a, b) {
  const m = [0, 0, 0, 0, 0, 0, 0, 0, 0], k = ['x', 'y', 'z'];
  for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) m[r * 3 + c] = b[0][k[r]] * a[0][k[c]] + b[1][k[r]] * a[1][k[c]] + b[2][k[r]] * a[2][k[c]];
  const tr = m[0] + m[4] + m[8];
  if (tr > 0) { const s = Math.sqrt(tr + 1) * 2; return { w: s / 4, x: (m[7] - m[5]) / s, y: (m[2] - m[6]) / s, z: (m[3] - m[1]) / s }; }
  if (m[0] > m[4] && m[0] > m[8]) { const s = Math.sqrt(1 + m[0] - m[4] - m[8]) * 2; return { w: (m[7] - m[5]) / s, x: s / 4, y: (m[1] + m[3]) / s, z: (m[2] + m[6]) / s }; }
  if (m[4] > m[8]) { const s = Math.sqrt(1 + m[4] - m[0] - m[8]) * 2; return { w: (m[2] - m[6]) / s, x: (m[1] + m[3]) / s, y: s / 4, z: (m[5] + m[7]) / s }; }
  const s = Math.sqrt(1 + m[8] - m[0] - m[4]) * 2;
  return { w: (m[3] - m[1]) / s, x: (m[2] + m[6]) / s, y: (m[5] + m[7]) / s, z: s / 4 };
}

// rest: { boneName: {x,y,z} } from the skeleton's bind pose
export function makeSkeleton(rest) {
  const H = rest.hips.y, legs = {};
  for (const leg of LEGS) {
    const [a, b, c, d, e] = CHAIN[leg].map((n) => rest[n]);
    const reach = norm(sub(c, a)), k = sub(b, a), t = dot(k, reach);
    const pole = norm(sub(k, v3(reach.x * t, reach.y * t, reach.z * t)));
    const past = sub(d, c);
    legs[leg] = { l1: len(sub(b, a)), l2: len(sub(c, b)), l3: len(past), l4: len(sub(e, d)), pole,
      side: norm(cross(pole, reach)), m: Math.atan2(past.z, -past.y), ball: d, toe: sub(e, d) };
  }
  return { rest, H, legs };
}

export const standPose = (sk) => {
  const r = sk.rest, p = { h: [r.hips.x, r.hips.y, r.hips.z], rot: [0, 0, 0], sp: [0, 0, 0], nk: [0, 0, 0], hd: [0, 0, 0],
    jaw: 0, lid: 0, ear: [0, 0], tail: [0, 0, 0], puff: 0 };
  for (const leg of LEGS) { const l = sk.legs[leg]; p[leg] = { p: [l.ball.x, l.ball.y, l.ball.z], m: l.m, a: 0, pole: [l.pole.x, l.pole.y, l.pole.z], t: 0 }; }
  return p;
};

export const copyPose = (p) => structuredCloneLite(p);
function structuredCloneLite(v) {
  if (typeof v === 'number') return v;
  if (Array.isArray(v)) return v.map(structuredCloneLite);
  const o = {};
  for (const k in v) o[k] = structuredCloneLite(v[k]);
  return o;
}
export function mixPose(a, b, t) {
  if (typeof a === 'number') return a + (b - a) * t;
  if (Array.isArray(a)) return a.map((v, i) => mixPose(v, b[i], t));
  const o = {};
  for (const k in a) o[k] = mixPose(a[k], b[k], t);
  return o;
}
const ease = (t) => t * t * (3 - 2 * t);
// Blend between two postures. A paw that has to travel is picked up and put down inside its own time window
// instead of being dragged over the ground; `order` staggers the legs.
export function transition(a, b, t, order = ['fl', 'fr', 'hl', 'hr'], out = null) {
  const e = ease(clamp(t, 0, 1)), p = mixPose(a, b, e);
  order.forEach((leg, i) => {
    const from = a[leg].p, to = b[leg].p, d = Math.hypot(to[0] - from[0], to[2] - from[2]);
    if (d < 0.035) return;
    const start = 0.04 + i * 0.14, u = clamp((t - start) / 0.5, 0, 1), s = ease(u);
    p[leg].p = [lerp(from[0], to[0], s), lerp(from[1], to[1], s) + Math.sin(Math.PI * u) * Math.min(leg[0] === 'f' ? 0.08 : 0.025, d * 0.32), lerp(from[2], to[2], s)];
  });
  if (out) Object.assign(out, p);
  return p;
}

export function solve(sk, pose) {
  const r = sk.rest, q = {}, x = {};
  const put = (name, parent, rot) => {
    q[name] = rot;
    x[name] = add(x[parent], rotate(q[parent], sub(r[name], r[parent])));
  };
  const child = (name, parent, e) => put(name, parent, e ? qmul(q[parent], qEuler(e[0], e[1], e[2])) : q[parent]);
  q.hips = qEuler(...pose.rot); x.hips = v3(...pose.h); q.root = { x: 0, y: 0, z: 0, w: 1 }; x.root = v3();
  const third = pose.sp.map((v) => v / 3), half = pose.nk.map((v) => v / 2);
  child('spine1', 'hips', third); child('spine2', 'spine1', third); child('chest', 'spine2', third);
  child('neck1', 'chest', half); child('neck2', 'neck1', half); child('head', 'neck2', pose.hd);
  child('headEnd', 'head');
  child('jaw', 'head', [-pose.jaw, 0, 0]); child('jawEnd', 'jaw');
  for (const [s, i, m] of [['L', 0, 1], ['R', 1, -1]]) {
    child('lid' + s, 'head', [-pose.lid * 1.05, 0, 0]);
    const perk = pose.ear[i];
    child(`ear${s}1`, 'head', [perk * 0.25, 0, m * perk * 0.55]);
    child(`ear${s}2`, `ear${s}1`, [perk * 0.15, 0, m * perk * 0.45]);
    child(`ear${s}End`, `ear${s}2`);
  }
  const [tp, ty, tc] = pose.tail;
  put('tail1', 'hips', qmul(q.hips, qmul(qy(ty * 0.4), qx(tp))));
  for (let i = 2; i <= 4; i++) put('tail' + i, 'tail' + (i - 1), qmul(q['tail' + (i - 1)], qmul(qy(ty * 0.2), qx(tc / 3))));
  child('tailEnd', 'tail4');
  const miss = {};
  for (const leg of LEGS) {
    const front = leg[0] === 'f', L = leg.endsWith('l') ? 'L' : 'R', c = CHAIN[leg], l = sk.legs[leg], g = pose[leg];
    if (front) child('scap' + L, 'chest');
    const base = front ? 'scap' + L : 'hips';
    x[c[0]] = add(x[base], rotate(q[base], sub(r[c[0]], r[base])));
    const ball = v3(...g.p), dir = v3(Math.sin(g.a) * Math.sin(g.m), -Math.cos(g.m), Math.cos(g.a) * Math.sin(g.m));
    const ankle = add(ball, dir, -l.l3);
    // the bend direction is carried by the trunk, so that it does not flip when the dog rolls over
    const pole = rotate(q[front ? 'chest' : 'hips'], v3(...g.pole));
    const ik = solveTwoBone(x[c[0]], ankle, l.l1, l.l2, pole, MAX_STRETCH);
    x[c[1]] = ik.mid; x[c[2]] = ik.end; x[c[3]] = add(ik.end, dir, l.l3);
    miss[leg] = len(sub(x[c[3]], ball));
    const reach = norm(sub(ik.end, x[c[0]]));
    let side = norm(cross(ik.pole, reach));
    const rest = (i, s) => frame(sub(r[c[i + 1]], r[c[i]]), s);
    const upper = norm(sub(x[c[1]], x[c[0]])), lower = norm(sub(x[c[2]], x[c[1]]));
    q[c[0]] = between(rest(0, l.side), frame(upper, side));
    q[c[1]] = between(rest(1, l.side), frame(lower, side));
    q[c[2]] = between(rest(2, l.side), frame(dir, side));
    // the paw lies along the ground, heading with the pastern; its sole follows the roll of the leg
    const flat = norm(v3(side.z * -1, 0, side.x));
    const fwd = dot(flat, v3(Math.sin(g.a), 0, Math.cos(g.a))) < 0 ? v3(-flat.x, 0, -flat.z) : flat;
    const toeLen = Math.hypot(l.toe.x, l.toe.z), drop = l.toe.y;
    const toe = v3(fwd.x * toeLen, drop + Math.sin(g.t) * toeLen, fwd.z * toeLen);
    q[c[3]] = between(rest(3, l.side), frame(toe, side));
    x[c[4]] = add(x[c[3]], rotate(q[c[3]], sub(r[c[4]], r[c[3]])));
    q[c[4]] = q[c[3]];
  }
  return { q, x, miss };
}

// Flesh radius around the joints that may touch the ground, in units of hip height: used by the tests.
export const RADII = { hips: 0.25, spine1: 0.22, chest: 0.27, neck1: 0.18, head: 0.14, headEnd: 0.03, jawEnd: 0.02,
  humL: 0.1, humR: 0.1, foreL: 0.07, foreR: 0.07, pastL: 0.05, pastR: 0.05, pawL: 0.04, pawR: 0.04,
  thighL: 0.16, thighR: 0.16, shinL: 0.09, shinR: 0.09, metaL: 0.05, metaR: 0.05, footL: 0.04, footR: 0.04,
  tail2: 0.06, tail3: 0.05, tail4: 0.03 };
// Lifts the whole body just enough that no listed joint is inside the ground (overlays and blends can dip).
export function restOnGround(sk, pose) {
  let s = solve(sk, pose), lift = 0, lastNeck = pose.nk[0];
  for (const n of ['hips', 'chest', 'head', 'headEnd', 'jawEnd']) lift = Math.max(lift, RADII[n] * sk.H * 0.8 - s.x[n].y);
  if (lift > 1e-4) {
    const p = copyPose(pose);
    const low = (n) => RADII[n] * sk.H * 0.8 - s.x[n].y;
    const body = Math.max(low('hips'), low('chest'));
    if (body > 1e-4) p.h[1] += body;
    const nose = Math.max(low('head'), low('headEnd'), low('jawEnd')) - Math.max(0, body);
    if (nose > 1e-4) p.nk[0] += Math.min(0.7, nose / (sk.H * 0.7));
    lastNeck = p.nk[0];
    s = solve(sk, p);
  }
  // a lowered tail lies on the ground instead of passing through it
  const floor = 0.05 * sk.H, tip = () => Math.min(s.x.tail3.y, s.x.tail4.y, s.x.tailEnd.y);
  for (let i = 0; i < 5 && tip() < floor; i++) {
    const p = { ...pose, h: [s.x.hips.x, s.x.hips.y, s.x.hips.z], tail: [pose.tail[0] + (i + 1) * 0.16, pose.tail[1], pose.tail[2]], nk: [...pose.nk] };
    if (lift > 1e-4) p.nk[0] = lastNeck;
    s = solve(sk, p);
  }
  return s;
}

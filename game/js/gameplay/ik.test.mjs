import test from 'node:test';
import assert from 'node:assert/strict';
import { solveTwoBone, pelvisOffset, spring, inertialWeight, gait, inStance, Foot, REACH } from './ik.js';
import { v3, sub, len, add, rotate } from './physics.js';

const A = 0.43, B = 0.43;
const hip = v3(0, 0.92, 0);
const finite = (v) => Number.isFinite(v.x) && Number.isFinite(v.y) && Number.isFinite(v.z);

test('two-bone IK reaches the target with both bone lengths intact', () => {
  for (const t of [v3(0, 0.1, 0.2), v3(0.1, 0.3, -0.3), v3(-0.2, 0.5, 0.4)]) {
    const r = solveTwoBone(hip, t, A, B, v3(0, 0, 1));
    assert.ok(len(sub(r.end, t)) < 1e-9);
    assert.ok(Math.abs(len(sub(r.mid, hip)) - A) < 1e-9 && Math.abs(len(sub(r.end, r.mid)) - B) < 1e-9);
  }
});

test('two-bone IK never over-extends', () => {
  const r = solveTwoBone(hip, v3(0, -5, 3), A, B, v3(0, 0, 1));
  assert.ok(r.clamped);
  assert.ok(len(sub(r.end, hip)) <= (A + B) * REACH + 1e-9);
});

test('knee stays on the pole side while the foot moves past the hip', () => {
  let prev = null;
  for (let z = -0.55; z <= 0.55; z += 0.01) {
    const r = solveTwoBone(hip, v3(0, 0.15, z), A, B, v3(0, 0, 1));
    const n = sub(r.end, hip), k = sub(r.mid, hip), t = (k.x * n.x + k.y * n.y + k.z * n.z) / (len(n) ** 2);
    assert.ok(k.z - n.z * t > 0, 'knee bends forwards');
    if (prev) assert.ok(len(sub(r.mid, prev)) < 0.03, 'no flips');
    prev = r.mid;
  }
});

test('singular inputs give finite results', () => {
  for (const [t, p] of [[hip, v3(0, 0, 1)], [v3(0, 0, 0), v3(0, 1, 0)], [v3(0, 0.9, 0), v3(0, 0, 0)], [v3(0, 3, 0), v3(0, 1, 0)]]) {
    const r = solveTwoBone(hip, t, A, B, p);
    assert.ok(finite(r.mid) && finite(r.end));
  }
});

test('pelvis comes down to the lower foot and keeps the legs short of full stretch', () => {
  const hips = [v3(0.1, 0.92, 0), v3(-0.1, 0.92, 0)];
  const dy = pelvisOffset(hips, [v3(0.1, 0.08, 0.3), v3(-0.1, -0.1, -0.3)], [A + B, A + B], -0.18);
  assert.ok(dy <= -0.18);
  assert.ok(Math.hypot(0.92 + dy + 0.1, 0.3) <= (A + B) * 0.979);
});

test('spring is frame-rate independent', () => {
  const a = { x: 0, v: 0 }, b = { x: 0, v: 0 };
  for (let i = 0; i < 6; i++) spring(a, 1, 0.1, 1 / 30);
  for (let i = 0; i < 24; i++) spring(b, 1, 0.1, 1 / 120);
  assert.ok(Math.abs(a.x - b.x) < 1e-9);
  assert.equal(inertialWeight(0, 0.3), 1);
  assert.equal(inertialWeight(0.3, 0.3), 0);
});

const CLIPS = [
  { name: 'walk', speed: 1.4, duration: 1.0667, duty: 0.6 },
  { name: 'run', speed: 3.5, duration: 0.7333, duty: 0.32 },
  { name: 'sprint', speed: 6, duration: 0.6, duty: 0.25 },
];

test('gait weights blend continuously and cadence grows with speed', () => {
  let prev = null, cadence = 0;
  for (let v = 0; v <= 6.6; v += 0.02) {
    const g = gait(v, CLIPS), sum = Object.values(g.weights).reduce((a, b) => a + b, 0);
    assert.ok(Math.abs(sum - 1) < 1e-9);
    const c = v / g.stride;
    assert.ok(c >= cadence - 0.02, `cadence at ${v.toFixed(2)}`);
    cadence = c;
    if (prev && v > 0.1) for (const k in g.weights) assert.ok(Math.abs(g.weights[k] - prev[k]) < 0.12, `${k} jumps at ${v.toFixed(2)}`);
    prev = g.weights;
  }
  assert.ok(inStance(0.01, 0, 0.6) && inStance(0.51, 1, 0.6) && !inStance(0.8, 0, 0.6));
});

// A synthetic walk like the clips: heel strike, flat, roll over the ball. The stance foot of the clip moves back
// 6 % slower than the body, which would skate by several centimetres without the lock.
const HEEL = v3(0, -0.08, -0.06), BALL = v3(0, -0.08, 0.13);
function walk(speed, ground, frames = 600, dt = 1 / 60) {
  const duty = speed < 2 ? 0.6 : speed < 4.5 ? 0.32 : 0.25, stride = speed < 2 ? speed * 1.07 : speed < 4.5 ? speed * 0.73 : speed * 0.6;
  const feet = [new Foot(0), new Foot(1)];
  let z = 0, phase = 0, drift = 0, gap = 0, hover = 0;
  const marks = [null, null];
  for (let i = 0; i < frames; i++) {
    z += speed * dt;
    phase = (phase + (speed * dt) / stride) % 1;
    const rootY = ground(0, z);
    feet.forEach((foot, side) => {
      const u = (phase - side * 0.5 + 1) % 1, stance = inStance(phase, side, duty), travel = stride * duty;
      const k = Math.min(1, u / duty), sw = Math.max(0, (u - duty) / (1 - duty));
      const pitch = k < 0.2 ? -0.25 * (1 - k / 0.2) : k > 0.7 ? 0.6 * ((k - 0.7) / 0.3) : 0;
      const q = { x: Math.sin(pitch / 2), y: 0, z: 0, w: Math.cos(pitch / 2) };
      const pivot = pitch < 0 ? HEEL : BALL;
      const rel = stance ? travel / 2 - 0.94 * travel * k : -travel / 2 + travel * sw * sw * (3 - 2 * sw);
      const flat = v3((side ? -1 : 1) * 0.09, rootY + 0.08 + (stance ? 0 : 0.12 * Math.sin(Math.PI * sw)), z + rel);
      // rolled about the pivot exactly as the clip does it
      const ankle = sub(add(flat, pivot), rotate(q, pivot));
      const out = foot.update({ ankle, heel: rotate(q, HEEL), ball: rotate(q, BALL), stance, yaw: 0, rootY, dt, ground, vx: 0, vz: speed, other: feet[1 - side] });
      const sole = [HEEL, BALL].map((p) => add(out.ankle, rotate(out.q, rotate(q, p))));
      for (const p of sole) gap = Math.min(gap, p.y - ground(p.x, p.z));
      if (out.contact && i > 60) {
        hover = Math.max(hover, Math.min(...sole.map((p) => p.y - ground(p.x, p.z))));
        // drift of the point of the sole that touches the ground
        const w = pitch > 0.02 ? 1 : pitch < -0.02 ? 0 : null;
        if (w === null) { marks[side] = null; return; }
        const p = sole[w];
        if (marks[side]?.w === w) drift = Math.max(drift, Math.hypot(p.x - marks[side].x, p.z - marks[side].z));
        else marks[side] = { x: p.x, z: p.z, w };
      } else marks[side] = null;
    });
  }
  return { drift, gap, hover };
}

for (const speed of [1.4, 3.5, 6]) {
  test(`planted foot drifts less than 1 cm at ${speed} m/s`, () => {
    const r = walk(speed, () => 0);
    assert.ok(r.drift < 0.01, `drift ${r.drift}`);
  });
}

test('soles stay within 2 cm of the ground on slopes', () => {
  for (const slope of [-0.3, -0.12, 0.12, 0.3]) {
    const r = walk(1.4, (x, z) => z * slope);
    assert.ok(r.gap > -0.02, `sinks ${r.gap} at ${slope}`);
    assert.ok(r.hover < 0.02, `floats ${r.hover} at ${slope}`);
  }
});

test('soles stay within 2 cm of the ground on stairs', () => {
  for (const up of [1, -1]) {
    const r = walk(1.4, (x, z) => up * Math.floor(z / 0.32) * 0.16);
    assert.ok(r.gap > -0.02, `sinks ${r.gap}`);
    assert.ok(r.hover < 0.02, `floats ${r.hover}`);
  }
});

test('a standing character that turns takes steps one foot at a time', () => {
  const feet = [new Foot(0), new Foot(1)], ground = () => 0;
  let yaw = 0, stepped = 0;
  for (let i = 0; i < 180; i++) {
    yaw = Math.min(Math.PI / 2, i * 0.03);
    feet.forEach((foot, side) => {
      const sx = side ? -0.12 : 0.12, ankle = v3(sx * Math.cos(yaw), 0.08, -sx * Math.sin(yaw));
      const r = (p) => v3(p.x * Math.cos(yaw) + p.z * Math.sin(yaw), p.y, -p.x * Math.sin(yaw) + p.z * Math.cos(yaw));
      const had = !!foot.step;
      foot.update({ ankle, heel: r(HEEL), ball: r(BALL), stance: true, standing: true, yaw, rootY: 0, dt: 1 / 60, ground, other: feet[1 - side] });
      if (!had && foot.step) stepped++;
    });
    assert.ok(!(feet[0].step && feet[1].step), 'never both feet in the air');
  }
  assert.ok(stepped >= 2);
  assert.ok(feet.every((f) => Math.abs(f.yawOff) < 0.6 && Math.hypot(f.off.x, f.off.z) < 0.14));
});

test('an overstretched planted foot steps after the body instead of teleporting', () => {
  const foot = new Foot(0), dt = 1 / 60, ground = () => 0;
  let prev = null, jump = 0, last = 0, x = 0;
  for (let i = 0; i < 60; i++) {
    // the clip still says stance while the animated ankle runs ahead with the body
    x += 1.4 * dt;
    const r = foot.update({ankle: {x, y: .09, z: 0}, heel: {x: -.06, y: -.09, z: 0}, ball: {x: .12, y: -.09, z: 0}, stance: true, yaw: 0, rootY: 0, dt, ground});
    if (prev !== null) jump = Math.max(jump, Math.abs(r.ankle.x - prev));
    prev = r.ankle.x; last = x - r.ankle.x;
  }
  assert.ok(jump < .07, `largest jump in one frame ${jump}`);
  assert.ok(last < .46, `foot follows the body, left ${last} behind`);
});

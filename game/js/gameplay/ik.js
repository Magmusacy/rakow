// Pure maths of the locomotion system (no three.js, node tests): two-bone IK, foot planting, gait blending.
// Vectors are {x,y,z}, quaternions {x,y,z,w}, Y is up, yaw: forward = (sin yaw, 0, cos yaw).

import { clamp, lerp, wrapAngle, smooth, v3, add, sub, dot, cross, len, norm, rotate } from './physics.js';

export const REACH = 0.985; // hard limit of leg extension
export const SOFT_REACH = 0.978; // the pelvis comes down so that legs stay within this

// Knee (or elbow) and end of a two-bone chain reaching from `root` towards `target`. `pole` is the direction
// the joint bends to. Never extends past `maxStretch` of the chain length and never returns NaN.
export function solveTwoBone(root, target, a, b, pole, maxStretch = REACH) {
  let d = sub(target, root), L = len(d);
  if (!(L > 1e-6)) { d = v3(0, -1, 0); L = 1; }
  const n = v3(d.x / L, d.y / L, d.z / L);
  const reach = clamp(Math.hypot(target.x - root.x, target.y - root.y, target.z - root.z), Math.abs(a - b) + 1e-3, (a + b) * maxStretch);
  let p = sub(pole, v3(n.x * dot(pole, n), n.y * dot(pole, n), n.z * dot(pole, n)));
  if (len(p) < 1e-5) p = cross(n, Math.abs(n.x) < 0.9 ? v3(1, 0, 0) : v3(0, 0, 1));
  p = norm(p);
  const ca = clamp((a * a + reach * reach - b * b) / (2 * a * reach), -1, 1), sa = Math.sqrt(1 - ca * ca);
  return {
    mid: v3(root.x + n.x * a * ca + p.x * a * sa, root.y + n.y * a * ca + p.y * a * sa, root.z + n.z * a * ca + p.z * a * sa),
    end: add(root, n, reach),
    pole: p,
    clamped: L > (a + b) * maxStretch + 1e-6,
  };
}

// How far the hips must move vertically (<= 0 to lower) so that the lower ground and both ankle targets are reachable.
export function pelvisOffset(hips, targets, lengths, groundDelta = 0) {
  let dy = clamp(groundDelta, -0.4, 0.3);
  for (let i = 0; i < hips.length; i++) {
    const L = lengths[i] * SOFT_REACH, h = hips[i], t = targets[i];
    const flat = Math.hypot(h.x - t.x, h.z - t.z);
    const top = t.y + Math.sqrt(Math.max(0.04, L * L - flat * flat));
    dy = Math.min(dy, top - h.y);
  }
  return Math.max(dy, -0.45);
}

// Critically damped spring, exact for any step (frame-rate independent). state = {x, v}.
export function spring(state, target, halflife, dt) {
  const y = (2 * 0.69314718) / Math.max(halflife, 1e-4), j0 = state.x - target, j1 = state.v + j0 * y, e = Math.exp(-y * dt);
  state.x = e * (j0 + j1 * dt) + target;
  state.v = e * (state.v - j1 * y * dt);
  return state.x;
}

// Weight of the old pose during an inertialised transition (1 -> 0, zero velocity and acceleration at both ends).
export function inertialWeight(t, duration) {
  const u = clamp(t / duration, 0, 1);
  return 1 - u * u * u * (u * (u * 6 - 15) + 10);
}

// --- gait -------------------------------------------------------------------------------------------
// clips: [{name, speed, duration, duty}] ordered by speed, all starting with the left heel strike at phase 0.
// Returns the pose weights, the distance covered per cycle and the stance share at this ground speed. The blended
// pose moves its stance foot back at exactly `speed` when the phase advances by speed*dt/stride.
export function gait(speed, clips) {
  const weights = {}, first = clips[0];
  for (const c of clips) weights[c.name] = 0;
  weights.idle = 0;
  if (speed <= 0.02) { weights.idle = 1; return { weights, stride: first.speed * first.duration * 0.25, duty: 1 }; }
  if (speed <= first.speed) {
    // shorter, slower steps: the walk fades into the standing pose
    const w = clamp(Math.sqrt(speed / first.speed), 0, 1);
    weights[first.name] = w;
    weights.idle = 1 - w;
    return { weights, stride: w * first.speed * first.duration, duty: first.duty };
  }
  let i = 0;
  while (i < clips.length - 2 && speed > clips[i + 1].speed) i++;
  const a = clips[i], b = clips[i + 1] ?? a;
  let k = a === b ? 0 : clamp((speed - a.speed) / (b.speed - a.speed), 0, 1);
  // change from a walk to a run over a narrow band, a mixture of the two is neither
  if (a.duty > 0.5 && b.duty < 0.5) k = clamp((speed - a.speed - 0.35 * (b.speed - a.speed)) / (0.5 * (b.speed - a.speed)), 0, 1);
  weights[a.name] += 1 - k;
  weights[b.name] += k;
  // cadence between the two, stride follows from the speed
  const cad = lerp(1 / a.duration, 1 / b.duration, k) * clamp(speed / lerp(a.speed, b.speed, k), 0.75, 1.3) ** 0.5;
  return { weights, stride: speed / cad, duty: lerp(a.duty, b.duty, k) };
}

export const inStance = (phase, side, duty) => duty >= 1 || (((phase - side * 0.5 + 1.01) % 1) < duty + 0.01);

// --- foot planting ----------------------------------------------------------------------------------
const yawRot = (v, a) => { const c = Math.cos(a), s = Math.sin(a); return v3(v.x * c + v.z * s, v.y, -v.x * s + v.z * c); };

// quaternion turning +Y onto the unit normal n
export function alignUp(n) {
  const w = 1 + n.y, l = Math.hypot(n.z, -n.x, w) || 1;
  return { x: n.z / l, y: 0, z: -n.x / l, w: w / l };
}

export class Foot {
  constructor(side) {
    this.side = side; // 0 left, 1 right
    this.reset();
  }

  reset() {
    this.locked = false;
    this.lock = null; // world xz of the point of the sole in contact
    this.off = { x: 0, z: 0 };
    this.yawOff = 0;
    this.yaw = 0;
    this.w = 0;
    this.step = null;
    this.gs = null; // smoothed ground height under the swinging foot
    this.n = v3(0, 1, 0);
    this.planted = false;
  }

  // f: { ankle (animated, world), heel, ball (points of the sole relative to the ankle, world axes),
  //      stance, yaw (of the body), rootY, dt, ground(x, z), vx, vz, lift (extra swing clearance),
  //      standing (turn and settle steps allowed), other (the other Foot) }
  // returns { ankle, q (world rotation to apply on top of the animated foot), yaw, contact }
  update(f) {
    const { ankle, heel, ball, dt, ground, rootY } = f;
    // ball contact when the heel is off the ground, heel contact when the toes are up
    const w = clamp(0.5 + (heel.y - ball.y) / 0.025, 0, 1);
    const cv = v3(lerp(heel.x, ball.x, w), lerp(heel.y, ball.y, w), lerp(heel.z, ball.z, w));
    this.planted = false;
    let stance = f.stance, lift = 0, x, z, yo;

    if (f.standing && this.locked && !this.step && !f.other?.step) {
      const at = this.place(cv, heel, ball, w, f.yaw);
      const d = Math.hypot(at.x - ankle.x, at.z - ankle.z);
      if (d > 0.13 || Math.abs(this.yawOff) > 0.55) this.step = { t: 0, x: at.x - ankle.x, z: at.z - ankle.z, yaw: this.yawOff };
    }
    if (this.step) {
      const s = this.step;
      s.t += dt / 0.26;
      const u = clamp(s.t, 0, 1), k = u * u * (3 - 2 * u);
      this.locked = false;
      this.off.x = s.x * (1 - k);
      this.off.z = s.z * (1 - k);
      this.yawOff = s.yaw * (1 - k);
      lift = 0.07 * Math.sin(Math.PI * u);
      // a catch-up step that ends in mid swing must not plant the foot for a single frame
      stance = u >= 1 && f.stance;
      if (u >= 1) this.step = null;
    }

    if (stance && !this.locked && !this.step) {
      const r = yawRot(cv, this.yawOff);
      this.lock = { x: ankle.x + this.off.x + r.x, z: ankle.z + this.off.z + r.z };
      this.yaw = wrapAngle(f.yaw + this.yawOff);
      this.w = w;
      this.locked = true;
      this.planted = true;
    } else if (!stance && this.locked) this.locked = false;

    if (this.locked) {
      // roll from heel to toe: the contact point walks along the planted sole
      const roll = yawRot(sub(ball, heel), this.yawOff);
      this.lock.x += roll.x * (w - this.w);
      this.lock.z += roll.z * (w - this.w);
      this.w = w;
      this.yawOff = clamp(wrapAngle(this.yaw - f.yaw), -1.1, 1.1);
      const at = this.place(cv, heel, ball, w, f.yaw);
      x = at.x; z = at.z;
      this.off.x = x - ankle.x;
      this.off.z = z - ankle.z;
      // the body has left the plant behind: let go and catch up with a short step
      if (Math.hypot(this.off.x, this.off.z) > 0.4) {
        this.locked = false;
        this.step = { t: 0, x: this.off.x, z: this.off.z, yaw: this.yawOff };
      }
    } else {
      if (!this.step) {
        const k = Math.exp(-dt * 14);
        this.off.x *= k; this.off.z *= k; this.yawOff *= k;
      }
      x = ankle.x + this.off.x; z = ankle.z + this.off.z;
    }
    yo = this.yawOff;

    const h = yawRot(heel, yo), b = yawRot(ball, yo), c = yawRot(cv, yo);
    // ground under the sole: height at the contact point, slope along and across the foot
    const hx = x + h.x, hz = z + h.z, bx = x + b.x, bz = z + b.z;
    const gh = ground(hx, hz), gb = ground(bx, bz);
    let fx = b.x - h.x, fz = b.z - h.z;
    const fl = Math.hypot(fx, fz) || 1;
    fx /= fl; fz /= fl;
    const mx = (hx + bx) / 2, mz = (hz + bz) / 2;
    const gl = ground(mx + fz * 0.05, mz - fx * 0.05), gr = ground(mx - fz * 0.05, mz + fx * 0.05);
    // a step edge is not a slope
    const along = Math.abs(gb - gh) > 0.11 ? 0 : clamp((gb - gh) / fl, -0.7, 0.7);
    const across = Math.abs(gl - gr) > 0.07 ? 0 : clamp((gl - gr) / 0.1, -0.5, 0.5);
    const n = norm(v3(-along * fx - across * fz, 1, -along * fz + across * fx));
    const kn = smooth(this.locked ? 30 : 12, dt);
    this.n = norm(v3(lerp(this.n.x, n.x, kn), lerp(this.n.y, n.y, kn), lerp(this.n.z, n.z, kn)));
    const q = alignUp(this.n);

    const gc = ground(x + c.x, z + c.z);
    if (this.locked) {
      // the tilt of the ground must not carry the planted point away from its lock
      const rc = rotate(q, c);
      x += c.x - rc.x;
      z += c.z - rc.z;
      this.off.x = x - ankle.x;
      this.off.z = z - ankle.z;
    }
    const above = ankle.y + cv.y - rootY; // height of the sole above flat ground in the clip
    let y;
    if (this.locked) {
      y = gc + Math.max(0, above) - rotate(q, c).y;
      this.gs = gc;
    } else {
      // look ahead so the foot is already up when it reaches a step
      const ahead = Math.max(ground(x, z), ground(x + (f.vx ?? 0) * 0.1, z + (f.vz ?? 0) * 0.1));
      this.gs = this.gs === null || Math.abs(this.gs - ahead) > 0.8 ? ahead : lerp(this.gs, ahead, smooth(ahead > this.gs ? 28 : 14, dt));
      y = ankle.y - rootY + this.gs + lift + (f.lift ?? 0);
    }
    // neither end of the sole may go through the ground
    const rh = rotate(q, h), rb = rotate(q, b);
    const under = Math.max(ground(x + rh.x, z + rh.z) - (y + rh.y), ground(x + rb.x, z + rb.z) - (y + rb.y), 0);
    y += under;
    return { ankle: v3(x, y, z), q, yaw: yo, contact: this.locked, ground: gc };
  }

  // ankle position that keeps the contact point on the lock
  place(cv, heel, ball, w, yaw) {
    const r = yawRot(cv, clamp(wrapAngle(this.yaw - yaw), -1.1, 1.1));
    this.yawOff = clamp(wrapAngle(this.yaw - yaw), -1.1, 1.1);
    return { x: this.lock.x - r.x, z: this.lock.z - r.z };
  }
}

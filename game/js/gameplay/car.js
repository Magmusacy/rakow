// Audi A4 B6 Avant 1.9 TDI (130 PS), front-wheel drive, 5-speed automatic.
// Rigid body with 4 ray suspensions, a slip-angle tyre model and OBB wall response. No three.js.
//
// state.position / state.quaternion = car.glb origin (between the axles, ground level at rest).
// Body frame: +X left (driver), +Y up, +Z front.
// state.wheels[FL, FR, RL, RR]: spin (rad about body +X), steer (rad about +Y),
// offsetY (suspension travel relative to the model's rest pose, up positive).

import { boxes, room } from './bounds.js';
import {
  STEP, G, clamp, lerp, v3, add, sub, dot, cross, norm, rotate, invRotate, integrateQuat, quatFromYaw,
  SURFACES, groundHeight, groundNormal, surfaceId, waterDepth, approach,
} from './physics.js';

export const SPEC = {
  label: 'Audi', height: 1.48, axleOffset: 0, power: 1, response: 1, spring: 1, bumpStop: .19, rollLimit: .085,
  mass: 1500, wheelbase: 2.65, track: 1.53, cgHeight: 0.55, frontShare: 0.58,
  inertia: { x: 2300, y: 2600, z: 620 },
  wheelRadius: 0.316, halfLength: 2.27, halfWidth: 0.89,
  ratios: [3.67, 2.0, 1.41, 1.0, 0.74], reverse: 3.4, final: 3.2, efficiency: 0.83,
  idle: 850, maxRpm: 4800, reverseTorque: 0.36,
  brakeForce: 16500, brakeFront: 0.64, handbrakeGrip: 0.82, handbrakeYawDamping: 2,
  drag: 0.4, maxLock: 0.61,
  steerAccel: 5.2, // lateral acceleration full lock asks for at speed (m/s^2)
  stallDepth: 0.6, // water over the wheel contact that kills the engine
};

const TORQUE = [[800, 170], [1200, 230], [1500, 285], [1900, 310], [2500, 302], [3000, 276], [3500, 250], [4000, 229], [4500, 180], [4800, 130]];
export function engineTorque(rpm) {
  if (rpm <= TORQUE[0][0]) return TORQUE[0][1];
  for (let i = 1; i < TORQUE.length; i++) {
    if (rpm <= TORQUE[i][0]) {
      const [a, ta] = TORQUE[i - 1], [b, tb] = TORQUE[i];
      return lerp(ta, tb, (rpm - a) / (b - a));
    }
  }
  return TORQUE[TORQUE.length - 1][1];
}

// Ustawienia podwozia dobrane do wymiarów modeli. Moc względem krzywej momentu Audi.
export const VEHICLES = {
  audi: SPEC,
  estate: {
    ...SPEC, label: 'Volvo', mass: 1570, wheelbase: 2.74, axleOffset: .01, frontShare: .60,
    inertia: {x: 2650, y: 3010, z: 680}, wheelRadius: .31, halfLength: 2.30, halfWidth: .875,
    power: .72, final: 3.46, response: 1.23, maxLock: .68, steerAccel: 4.6, spring: .88, bumpStop: .219, rollLimit: .102,
    brakeForce: 14600, drag: .45,
  },
  van: {
    ...SPEC, label: 'Volkswagena T4', mass: 2060, wheelbase: 3.20, axleOffset: .08, track: 1.64,
    height: 1.94, cgHeight: .73, frontShare: .54, inertia: {x: 4520, y: 4740, z: 1380},
    wheelRadius: .345, halfLength: 2.60, halfWidth: .93, power: .65, final: 4.1,
    response: .68, maxLock: .55, steerAccel: 3.75, spring: .83, bumpStop: .268, rollLimit: .123, brakeForce: 15400, drag: .92,
  },
};

const SAMPLES = [-0.3, -0.24, -0.16, -0.08, 0, 0.08, 0.16, 0.24, 0.3];
const UP = v3(0, 1, 0);
const ROLL_ARM = 0.3; // extra leverage of cornering forces about the centre of gravity

function chassis(spec) {
  const A = spec.wheelbase * (1 - spec.frontShare); // CG to front axle
  const B = spec.wheelbase - A;
  const ORIGIN = v3(0, -spec.cgHeight, (A - B) / 2 - spec.axleOffset); // model origin relative to CG
  const WHEELS = ['FL', 'FR', 'RL', 'RR'].map((name, i) => {
    const front = i < 2;
    const load = (spec.mass * G * (front ? spec.frontShare : 1 - spec.frontShare)) / 2;
    const sprung = load / G;
    const k = sprung * (2 * Math.PI * spec.spring * (front ? 1.5 : 1.55)) ** 2;
    const crit = 2 * Math.sqrt(k * sprung);
    const rest = load / k;
    return {
      name, front, k, rest, load,
      bump: crit * 0.32, rebound: crit * 0.5,
      // Wheel centre at full droop, relative to the CG.
      local: v3((i % 2 ? -1 : 1) * (spec.track / 2), spec.wheelRadius - spec.cgHeight - rest, front ? A : -B),
    };
  });

  // Chassis points that may touch the ground (underbody and roof).
  const HULL = [
    [0.8, -0.34, 2.1], [-0.8, -0.34, 2.1], [0.8, -0.3, -2.3], [-0.8, -0.3, -2.3],
    [0.75, -0.36, 0], [-0.75, -0.36, 0], [0.62, 0.88, 0.4], [-0.62, 0.88, 0.4],
    [0.62, 0.9, -1.8], [-0.62, 0.9, -1.8], [0.85, 0.3, 1.9], [-0.85, 0.3, 1.9],
  ].map(([x, y, z]) => v3(x * spec.halfWidth / SPEC.halfWidth,
      y + (y > .5 ? spec.height - SPEC.height : 0) - (spec.cgHeight - SPEC.cgHeight),
      z * spec.halfLength / SPEC.halfLength));
  return {axles: WHEELS, hull: HULL, origin: ORIGIN};
}

export class CarSim {
  constructor(world, colliders = world.colliders, kind = 'audi') {
    this.kind = kind;
    this.spec = VEHICLES[kind];
    Object.assign(this, chassis(this.spec));
    this.world = world;
    this.colliders = colliders;
    this.people = []; // [{x, z, r, id, dodge}]
    this.knocked = new Map(); // id -> time of the last hit
    this.events = []; // 'water' and 'stuck', drained by Gameplay
    this.limit = world.limit ?? 900;
    this.state = {
      kind,
      position: v3(), quaternion: quatFromYaw(0), velocity: v3(), heading: 0,
      speed: 0, speedKmh: 0, rpm: this.spec.idle, gear: 1, gearLabel: 'D', throttle: 0, brake: 0,
      handbrake: false, steer: 0, steerInput: 0, load: 0, slip: 0, shifting: false,
      engineOn: true, onGround: true, water: 0, surface: 0, rough: 0, time: 0,
      impacts: [], stuck: null,
      wheels: this.axles.map((w) => ({
        name: w.name, spin: 0, steer: 0, compression: w.rest, offsetY: 0, contact: true,
        slip: 0, surface: 0, omega: 0, load: w.load, position: v3(),
      })),
    };
    this.reset(0, 0, 0);
  }

  reset(x, z, heading) {
    const h = groundHeight(this.world, x, z);
    const n = groundNormal(this.world, x, z);
    // Yaw, then tilt onto the ground plane.
    const yaw = quatFromYaw(heading);
    const axis = cross(UP, n);
    const w = 1 + n.y;
    const l = Math.hypot(axis.x, axis.y, axis.z, w);
    const t = { x: axis.x / l, y: axis.y / l, z: axis.z / l, w: w / l };
    const q = {
      w: t.w * yaw.w - t.x * yaw.x - t.y * yaw.y - t.z * yaw.z,
      x: t.w * yaw.x + t.x * yaw.w + t.y * yaw.z - t.z * yaw.y,
      y: t.w * yaw.y - t.x * yaw.z + t.y * yaw.w + t.z * yaw.x,
      z: t.w * yaw.z + t.x * yaw.y - t.y * yaw.x + t.z * yaw.w,
    };
    this.q = q;
    const off = rotate(q, this.origin);
    this.p = v3(x - off.x, h - off.y + 0.005, z - off.z); // CG
    this.v = v3();
    this.w = v3(); // angular velocity, world
    this.prevComp = this.axles.map(() => null);
    this.stick = this.axles.map(() => ({ x: 0, y: 0 }));
    this.gear = 1;
    this.shiftTimer = 0;
    this.holdTimer = 0;
    this.steerAngle = 0;
    this.rpm = this.spec.idle;
    this.stalled = false;
    this.wading = false;
    this.flippedFor = 0;
    const s = this.state;
    s.stuck = null;
    s.gear = 1; s.rpm = this.spec.idle; s.steer = 0; s.speed = 0; s.speedKmh = 0; s.slip = 0;
    s.impacts.length = 0;
    this.publish();
  }

  step(dt, controls = {}) {
    const n = Math.max(1, Math.ceil(dt / STEP - 1e-6));
    for (let i = 0; i < n; i++) this.substep(dt / n, controls);
    this.publish();
  }

  publish() {
    const s = this.state;
    const off = rotate(this.q, this.origin);
    s.position.x = this.p.x + off.x; s.position.y = this.p.y + off.y; s.position.z = this.p.z + off.z;
    Object.assign(s.quaternion, this.q);
    Object.assign(s.velocity, this.v);
    const f = rotate(this.q, v3(0, 0, 1));
    s.heading = Math.atan2(f.x, f.z);
    s.speed = dot(this.v, f);
    s.speedKmh = Math.abs(s.speed) * 3.6;
    s.rpm = this.rpm;
    s.gear = this.gear;
    s.gearLabel = this.gear < 0 ? 'R' : `D${this.gear}`;
  }

  // Gearbox logic. Returns { drive, brake, engineBrake }.
  powertrain(dt, ctl, vf) {
    const s = this.state;
    let gas = clamp(ctl.throttle ?? 0, 0, 1);
    let brk = clamp(ctl.brake ?? 0, 0, 1);
    // S from standstill selects reverse, W selects drive again.
    const wantSwap = this.gear > 0 ? brk > 0.1 && gas < 0.1 && vf < 0.4 : gas > 0.1 && brk < 0.1 && vf > -0.4;
    this.holdTimer = wantSwap ? this.holdTimer + dt : 0;
    if (this.holdTimer > (Math.abs(vf) < 0.4 ? 0.3 : 1e9)) {
      this.gear = this.gear > 0 ? -1 : 1;
      this.holdTimer = 0;
    }
    if (this.gear < 0) [gas, brk] = [brk, gas];
    // Pressing the go pedal while still rolling the other way brakes first.
    if (vf * this.gear < -0.5 && gas > 0) { brk = Math.max(brk, gas); gas = 0; }

    const r = this.spec.wheelRadius;
    const ratio = (g) => (g < 0 ? this.spec.reverse : this.spec.ratios[g - 1]) * this.spec.final;
    const rpmAt = (g) => (Math.abs(vf) / r) * ratio(g) * (30 / Math.PI);
    let wheelRpm = rpmAt(this.gear);
    this.shiftTimer = Math.max(0, this.shiftTimer - dt);
    if (this.gear > 0 && this.shiftTimer === 0) {
      const up = lerp(2150, 4200, gas ** 1.5), down = lerp(1100, 1800, gas);
      let next = this.gear;
      if (this.gear < this.spec.ratios.length && wheelRpm > up && gas >= 0) next++;
      else if (this.gear > 1 && (wheelRpm < down || (gas > 0.9 && rpmAt(this.gear - 1) < 3600))) next--;
      if (next !== this.gear) {
        this.gear = next;
        this.shiftTimer = 0.45;
        wheelRpm = rpmAt(next);
      }
    }
    s.shifting = this.shiftTimer > 0.2;

    const stall = this.spec.idle + gas * 1450 * clamp(1 - wheelRpm / 2400, 0, 1);
    const running = s.engineOn && !this.stalled;
    const target = running ? clamp(Math.max(wheelRpm, stall), this.spec.idle, this.spec.maxRpm) : 0;
    this.rpm += (target - this.rpm) * clamp(dt * 9, 0, 1);

    let drive = 0, engineBrake = 0;
    if (running) {
      const mult = Math.abs(this.gear) === 1 ? 1 + 0.45 * clamp(1 - wheelRpm / Math.max(this.rpm, 1), 0, 1) : 1;
      let torque = engineTorque(this.rpm) * this.spec.power * gas * mult;
      if (wheelRpm >= this.spec.maxRpm) torque = 0;
      if (s.shifting) torque *= 0.3;
      if (this.gear < 0) torque *= this.spec.reverseTorque * clamp((7.5 - Math.abs(vf)) / 3, 0, 1);
      drive = Math.sign(this.gear) * torque * ratio(this.gear) * this.spec.efficiency / r;
      if (gas < 0.05 && Math.abs(vf) > 1.5) {
        engineBrake = (16 + 0.013 * (this.rpm - this.spec.idle)) * ratio(this.gear) / r;
      }
    }
    s.throttle = gas;
    s.brake = brk;
    s.load = gas;
    return { drive, brake: brk * this.spec.brakeForce, engineBrake, gas };
  }

  substep(dt, ctl) {
    const s = this.state, world = this.world;
    s.time += dt;
    const q = this.q;
    const fwd = rotate(q, v3(0, 0, 1));
    const left = rotate(q, v3(1, 0, 0));
    const up = rotate(q, UP);
    const vf = dot(this.v, fwd);
    const vl = dot(this.v, left);
    const speed = Math.hypot(this.v.x, this.v.z);
    const handbrake = !!ctl.handbrake;
    s.handbrake = handbrake;
    const power = this.powertrain(dt, ctl, vf);

    // Steering: less lock at speed, extra lock for counter-steering a slide.
    const input = clamp(ctl.steer ?? 0, -1, 1);
    s.steerInput = input;
    let lock = Math.min(this.spec.maxLock, Math.atan((this.spec.wheelbase * this.spec.steerAccel) / Math.max(speed * speed, 1)) + 0.02);
    const beta = speed > 3 ? Math.atan2(vl, Math.abs(vf)) : 0; // positive: drifting left
    // (Ordinary cornering has a little sideslip of the same sign, so only a real slide counts.)
    if (input * beta < 0 && Math.abs(beta) > 0.18) lock = Math.min(this.spec.maxLock, lock + Math.abs(beta) - 0.1);
    const goal = input * lock;
    const returning = Math.abs(goal) < Math.abs(this.steerAngle) || goal * this.steerAngle < 0;
    this.steerAngle = approach(this.steerAngle, goal, this.spec.response * (returning ? 2.6 : 0.45 + 1.45 * (lock / this.spec.maxLock)) * dt);
    s.steer = this.steerAngle;

    const force = v3(0, -this.spec.mass * G, 0);
    const torque = v3();
    const apply = (f, at) => {
      force.x += f.x; force.y += f.y; force.z += f.z;
      const t = cross(sub(at, this.p), f);
      torque.x += t.x; torque.y += t.y; torque.z += t.z;
    };

    // Suspension pass: compressions first so the anti-roll bars see both sides.
    const contacts = this.axles.map((w, i) => {
      const D = add(this.p, rotate(q, w.local));
      const R = this.spec.wheelRadius;
      const flat = norm(v3(fwd.x, 0, fwd.z));
      const yRef = D.y + R;
      let h = -Infinity;
      for (const o of SAMPLES) {
        const gh = groundHeight(world, D.x + flat.x * o, D.z + flat.z * o, yRef) - (R - Math.sqrt(R * R - o * o));
        if (gh > h) h = gh;
      }
      let comp = up.y > 0.3 ? (h + R - D.y) / up.y : 0;
      comp = clamp(comp, 0, 0.3);
      const prev = this.prevComp[i] ?? comp;
      this.prevComp[i] = comp;
      return { D, h, comp, rate: clamp((comp - prev) / dt, -2.5, 2.5) };
    });

    let grounded = 0, maxSlip = 0, rough = 0, wet = 0;
    for (let i = 0; i < 4; i++) {
      const w = this.axles[i], c = contacts[i], ws = s.wheels[i];
      ws.compression = c.comp;
      ws.offsetY = c.comp - w.rest;
      ws.contact = c.comp > 0;
      ws.steer = w.front ? -this.steerAngle : 0;
      ws.position.x = c.D.x; ws.position.y = c.h; ws.position.z = c.D.z;
      if (!ws.contact) {
        ws.load = 0; ws.slip = 0;
        this.stick[i].x = this.stick[i].y = 0;
        if (w.front && power.gas > 0) ws.omega = approach(ws.omega, Math.sign(this.gear) * 60, 80 * dt);
        if (handbrake && !w.front) ws.omega = 0;
        ws.spin += ws.omega * dt;
        continue;
      }
      grounded++;
      const n = groundNormal(world, c.D.x, c.D.z, c.D.y + this.spec.wheelRadius);
      if (n.y < 0.85) Object.assign(n, norm(v3(n.x, Math.hypot(n.x, n.z) / 0.62, n.z)));
      const other = contacts[i ^ 1];
      let N = w.k * c.comp + (c.rate > 0 ? w.bump : w.rebound) * c.rate + (w.front ? 3500 : 2500) * (c.comp - other.comp);
      if (c.comp > this.spec.bumpStop) N += 220000 * (c.comp - this.spec.bumpStop);
      N = clamp(N, 0, w.load * 5);
      ws.load = N;
      const P = v3(c.D.x, c.h, c.D.z);
      apply(v3(n.x * N, n.y * N, n.z * N), P);

      // Tyre frame on the ground plane: t forward, side = left.
      const angle = ws.steer;
      let t = add(v3(fwd.x * Math.cos(angle), fwd.y * Math.cos(angle), fwd.z * Math.cos(angle)), left, Math.sin(angle));
      t = norm(add(t, n, -dot(t, n)));
      const side = cross(n, t);
      const vp = add(this.v, cross(this.w, sub(P, this.p)));
      const u = dot(vp, t), v = dot(vp, side);
      const sid = surfaceId(world, c.D.x, c.D.z);
      const surf = SURFACES[sid];
      const depth = waterDepth(world, c.D.x, c.D.z, c.h);
      wet = Math.max(wet, depth);
      ws.surface = sid;
      rough = Math.max(rough, surf.rough);
      const mu = surf.mu * (depth > 0.05 ? 0.75 : 1) * (w.front ? 0.97 : 1.07);
      const Fmax = mu * N;
      const m = clamp(N / G, 60, 700);
      const slow = Math.hypot(u, v) < 0.7;

      let drive = w.front ? power.drive / 2 : 0;
      const brakeCap = power.brake * (w.front ? this.spec.brakeFront : 1 - this.spec.brakeFront) / 2;
      let resist = brakeCap + surf.crr * N + (w.front ? power.engineBrake / 2 : 0);
      const locked = handbrake && !w.front;
      // Auto-hold: nothing pressed and (nearly) stopped means the brakes stay on.
      const hold = locked || power.brake > 0 || (power.gas < 0.02 && Math.abs(vf) < 0.6);

      // Traction control, looser on loose ground.
      let spinExcess = 0;
      const tc = Fmax * (surf.mu > 0.8 ? 0.93 : 0.88);
      if (Math.abs(drive) > tc) {
        spinExcess = (Math.abs(drive) - tc) / (Fmax + 1);
        drive = Math.sign(drive) * tc;
      }

      let fx, fy;
      const stick = this.stick[i];
      const K = m * 640, C = 2 * Math.sqrt(K * m) * 0.9;
      if (slow) {
        stick.y += v * dt;
        fy = -(K * stick.y + C * v);
        if (Math.abs(fy) > Fmax) { fy = Math.sign(fy) * Fmax; stick.y = -(fy + C * v) / K; }
      } else {
        stick.y = 0;
        const x = Math.abs(Math.atan2(v, Math.max(Math.abs(u), 2.5))) / surf.peak;
        const curve = x < 1 ? Math.sin((x * Math.PI) / 2) : lerp(1, surf.slide, clamp((x - 1) / 3, 0, 1));
        fy = -Math.sign(v) * Math.min(Fmax * curve, (Math.abs(v) * m) / dt * 0.5);
      }
      if (slow && hold && drive === 0) {
        const cap = Math.min(Fmax, locked ? Fmax * 0.95 : power.brake > 0 ? brakeCap + 800 : w.load * 0.6);
        stick.x += u * dt;
        fx = -(K * stick.x + C * u);
        if (Math.abs(fx) > cap) { fx = Math.sign(fx) * cap; stick.x = -(fx + C * u) / K; }
      } else {
        stick.x = 0;
        fx = drive - clamp((u * m) / dt * 0.8, -resist, resist);
        fx = clamp(fx, -Fmax, Fmax); // ABS
      }

      if (locked && !slow) {
        const vm = Math.hypot(u, v) || 1;
        const F = Fmax * surf.slide * this.spec.handbrakeGrip;
        fx = (-u / vm) * F * 0.75;
        fy = (-v / vm) * F * 0.75;
      } else if (!slow) {
        // Friction circle: longitudinal force eats into cornering grip.
        const room = Math.sqrt(Math.max(0, Fmax * Fmax - (0.82 * fx) ** 2));
        fy = clamp(fy, -room, room);
      }

      // Apply above the contact patch to keep roll and pitch moderate.
      apply(v3(t.x * fx, t.y * fx, t.z * fx), add(P, up, 0.08));
      // Past the suspension roll limit the leverage fades to nothing, so the car cannot trip over.
      const lean = clamp((Math.abs(dot(left, n)) - this.spec.rollLimit) / 0.05, 0, 1);
      apply(v3(side.x * fy, side.y * fy, side.z * fy), add(P, up, lerp(-ROLL_ARM, this.spec.cgHeight * 0.8, lean)));

      const sideSlip = slow ? 0 : clamp((Math.abs(Math.atan2(v, Math.abs(u) + 0.5)) - surf.peak * 0.9) / 0.25, 0, 1);
      const lockSlip = locked && !slow ? clamp(Math.hypot(u, v) / 6, 0, 1) : 0;
      const brakeSlip = !slow && brakeCap > Fmax * 0.9 ? 0.5 : 0;
      ws.slip = Math.max(sideSlip, lockSlip, brakeSlip, clamp(spinExcess * 2, 0, 1));
      maxSlip = Math.max(maxSlip, ws.slip);
      ws.omega = locked ? 0 : u / this.spec.wheelRadius + (spinExcess > 0 && w.front ? Math.sign(drive) * spinExcess * 25 : 0);
      ws.spin += ws.omega * dt;
    }

    s.onGround = grounded > 0;
    s.slip = maxSlip;
    s.surface = s.wheels[0].surface;
    s.rough = grounded ? rough : 0;
    s.water = wet;

    // Aerodynamic drag and water.
    const vm = Math.hypot(this.v.x, this.v.y, this.v.z);
    let dragK = this.spec.drag * vm;
    if (wet > 0.25) dragK += (wet - 0.25) * (260 * vm + 1800);
    dragK = Math.min(dragK, this.spec.mass / dt * 0.5);
    force.x -= this.v.x * dragK; force.y -= this.v.y * dragK; force.z -= this.v.z * dragK;

    // Underbody / roof against the ground.
    for (const local of this.hull) {
      const P = add(this.p, rotate(q, local));
      const depth = groundHeight(world, P.x, P.z, P.y + 0.5) - P.y;
      if (depth <= 0) continue;
      const vp = add(this.v, cross(this.w, sub(P, this.p)));
      const N = Math.max(0, 90000 * Math.min(depth, 0.3) - 7000 * vp.y);
      const slide = Math.hypot(vp.x, vp.z);
      const F = slide > 0.01 ? Math.min(0.35 * N, (slide * this.spec.mass) / dt / 12) / slide : 0;
      apply(v3(-vp.x * F, N, -vp.z * F), P);
      if (depth > 0.3) { this.p.y += depth - 0.3; this.v.y = Math.max(this.v.y, 0); }
    }

    // Integrate.
    this.v.x += (force.x / this.spec.mass) * dt;
    this.v.y += (force.y / this.spec.mass) * dt;
    this.v.z += (force.z / this.spec.mass) * dt;
    const tb = invRotate(q, torque);
    const wb = invRotate(q, this.w);
    wb.x += (tb.x / this.spec.inertia.x) * dt;
    wb.y += (tb.y / this.spec.inertia.y) * dt;
    wb.z += (tb.z / this.spec.inertia.z) * dt;

    // Mild stability help: damp yaw beyond what the steering asks for.
    if (grounded >= 3 && !handbrake && speed > 3) {
      const limit = (SURFACES[s.surface].mu * G) / speed;
      const want = clamp((-vf * Math.tan(this.steerAngle)) / this.spec.wheelbase, -limit, limit);
      const excess = wb.y - want;
      if (Math.abs(wb.y) > Math.abs(want)) wb.y -= excess * Math.min(1, 3 * SURFACES[s.surface].mu * dt);
    }
    // A handbrake turn should swing the tail round, not spin like a top.
    if (handbrake && grounded) {
      // Only once the tail is well out, so the slide still starts eagerly.
      const angle = Math.abs(Math.atan2(vl, vf));
      wb.y *= 1 - this.spec.handbrakeYawDamping * clamp((angle - 0.4) / 0.6, 0, 1) * dt;
    }
    const damp = 1 - (grounded ? 0.4 : 0.15) * dt;
    wb.x *= damp; wb.z *= damp;
    this.w = rotate(q, wb);

    for (const k of ['x', 'y', 'z']) {
      this.v[k] = clamp(this.v[k], -75, 75);
      this.w[k] = clamp(this.w[k], -5, 5);
    }
    // Rest damping removes residual creep and shiver.
    if (grounded === 4 && power.gas < 0.02 && Math.hypot(this.v.x, this.v.y, this.v.z) < 0.04 && Math.hypot(this.w.x, this.w.y, this.w.z) < 0.04) {
      const d = Math.max(0, 1 - 6 * dt);
      this.v.x *= d; this.v.z *= d; this.w.y *= d;
    }

    this.p.x += this.v.x * dt;
    this.p.y += this.v.y * dt;
    this.p.z += this.v.z * dt;
    integrateQuat(q, this.w, dt);

    this.collide(dt);
    this.hitPeople();
    this.keepOnMap();
    this.watch(dt, wet);

    if (![this.p.x, this.p.y, this.p.z, this.v.x, this.v.y, this.v.z, q.w, this.w.x].every(Number.isFinite)) {
      const g = this.lastGood ?? { x: 0, z: 0, heading: 0 };
      this.reset(g.x, g.z, g.heading);
    } else if (grounded === 4 && up.y > 0.8 && wet < 0.3) {
      this.lastGood = { x: s.position.x, z: s.position.z, heading: s.heading };
    }
  }

  // Pedestrians never slow the car down by themselves. Whoever is hit flies off (see knockdown.js) and
  // costs the car about one percent of its speed. `dodge`: children, dogs; they always jump clear.
  hitPeople() {
    if (!this.people.length) return;
    const origin = add(this.p, rotate(this.q, this.origin)), fwd = rotate(this.q, v3(0, 0, 1));
    const l = Math.hypot(fwd.x, fwd.z) || 1, fx = fwd.x / l, fz = fwd.z / l; // left axis is (fz, -fx)
    for (const person of this.people) {
      if (person.dodge) continue;
      const dx = person.x - origin.x, dz = person.z - origin.z;
      if (dx * dx + dz * dz > 16 || Math.abs((person.y ?? this.p.y) - this.p.y) > 2.5) continue;
      const u = dx * fz - dz * fx, v = dx * fx + dz * fz;
      const du = u - clamp(u, -this.spec.halfWidth, this.spec.halfWidth), dv = v - clamp(v, -this.spec.halfLength, this.spec.halfLength);
      if (Math.hypot(du, dv) > (person.r ?? 0.3)) continue;
      const id = person.id ?? person, s = this.state;
      if (s.time - (this.knocked.get(id) ?? -9) < 0.6) continue;
      // speed of the body panel at the person, along the way out of the car
      const rx = person.x - this.p.x, rz = person.z - this.p.z, vx = this.v.x + this.w.y * rz, vz = this.v.z - this.w.y * rx;
      if (Math.hypot(vx, vz) < 0.6 || vx * rx + vz * rz < 0) continue;
      this.knocked.set(id, s.time);
      this.v.x *= 0.99; this.v.z *= 0.99;
      this.events.push({ type: 'knock', id, x: person.x, z: person.z, vx, vz, speed: Math.hypot(vx, vz) });
    }
  }

  // Soft wall at the edge of the detailed map.
  keepOnMap() {
    const off = rotate(this.q, this.origin);
    for (const axis of ['x', 'z']) {
      for (const side of [-1, 1]) {
        const left = room(boxes(this.world, this.limit), this.p.x + off.x, this.p.z + off.z, axis, side);
        if (left > 60) continue;
        const allowed = Math.sqrt(2 * 12 * Math.max(0, left));
        if (this.v[axis] * side > allowed) this.v[axis] = allowed * side;
        if (left < 0) this.p[axis] += left * side;
      }
    }
  }

  // Splash, drowned engine and lying on the roof.
  watch(dt, wet) {
    const s = this.state;
    const at = { x: s.position.x, y: s.position.y, z: s.position.z, depth: wet, speed: Math.hypot(this.v.x, this.v.z) };
    if (wet > 0.25 && !this.wading) { this.wading = true; this.events.push({ type: 'water', stalled: false, ...at }); }
    else if (wet < 0.1) this.wading = false;
    if (wet > this.spec.stallDepth && !this.stalled) {
      this.stalled = true;
      s.stuck = 'water';
      this.events.push({ type: 'water', stalled: true, ...at }, { type: 'stuck', reason: 'water' });
    }
    const upY = 1 - 2 * (this.q.x ** 2 + this.q.z ** 2);
    this.flippedFor = upY < 0.3 ? this.flippedFor + dt : 0;
    if (this.flippedFor > 2 && !s.stuck) {
      s.stuck = 'flipped';
      this.events.push({ type: 'stuck', reason: 'flipped' });
    } else if (s.stuck === 'flipped' && upY > 0.6) s.stuck = null;
  }

  collide(dt) {
    if (!this.colliders) return;
    const fwd = rotate(this.q, v3(0, 0, 1));
    const off = rotate(this.q, this.origin);
    const origin = add(this.p, off);
    const pose = { x: origin.x, z: origin.z, heading: Math.atan2(fwd.x, fwd.z) };
    const contacts = this.colliders.resolveObb(pose, this.spec.halfLength, this.spec.halfWidth, origin.y + 0.3, origin.y + this.spec.height - .08);
    if (!contacts.length) return;

    const invM = 1 / this.spec.mass, invI = 1 / this.spec.inertia.y;
    const list = contacts.map((c) => {
      const rx = c.px - this.p.x, rz = c.pz - this.p.z;
      const vn = (this.v.x + this.w.y * rz) * c.nx + (this.v.z - this.w.y * rx) * c.nz;
      return { c, rx, rz, vn, target: vn < -1.5 ? -0.18 * vn : 0, jn: 0, jt: 0 };
    });
    let hardest = null;
    for (const k of list) if (-k.vn > (hardest ? -hardest.vn : 0.8)) hardest = k;

    for (let iter = 0; iter < 8; iter++) {
      for (const k of list) {
        const { nx, nz } = k.c;
        const impulse = (dx, dz, amount) => {
          this.v.x += dx * amount * invM;
          this.v.z += dz * amount * invM;
          this.w.y += (k.rz * dx - k.rx * dz) * amount * invI;
        };
        let vx = this.v.x + this.w.y * k.rz, vz = this.v.z - this.w.y * k.rx;
        const rn = k.rz * nx - k.rx * nz;
        let j = (k.target - (vx * nx + vz * nz)) / (invM + rn * rn * invI);
        const jn = Math.max(0, k.jn + j);
        impulse(nx, nz, jn - k.jn);
        k.jn = jn;
        // Friction along the wall.
        const tx = -nz, tz = nx;
        vx = this.v.x + this.w.y * k.rz; vz = this.v.z - this.w.y * k.rx;
        const rt = k.rz * tx - k.rx * tz;
        j = -(vx * tx + vz * tz) / (invM + rt * rt * invI);
        const jt = clamp(k.jt + j, -0.25 * k.jn, 0.25 * k.jn);
        impulse(tx, tz, jt - k.jt);
        k.jt = jt;
      }
    }

    // Remove the overlap: smallest translation satisfying every contact.
    let cx = 0, cz = 0;
    for (let iter = 0; iter < 4; iter++) {
      for (const c of contacts) {
        const need = c.depth - (cx * c.nx + cz * c.nz);
        if (need > 0) { cx += c.nx * need; cz += c.nz * need; }
      }
    }
    const l = Math.hypot(cx, cz);
    if (l > 0.6) { cx *= 0.6 / l; cz *= 0.6 / l; }
    this.p.x += cx;
    this.p.z += cz;

    if (hardest) {
      const s = this.state;
      const last = s.impacts[s.impacts.length - 1];
      if (!last || s.time - last.time > 0.12) {
        s.impacts.push({ speed: -hardest.vn, x: hardest.c.px, y: origin.y + 0.6, z: hardest.c.pz, nx: hardest.c.nx, nz: hardest.c.nz, time: s.time });
        if (s.impacts.length > 8) s.impacts.shift();
      }
    }
  }
}

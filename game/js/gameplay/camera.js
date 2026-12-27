// Third/first person camera on foot, chase / close / hood / interior views in the car.
// Works on any object with three's camera surface (position, up, lookAt, fov), so node can test it.

import { clamp, lerp, v3, add, sub, rotate, smooth, wrapAngle, groundHeight, SURFACES } from './physics.js';

export const CAR_VIEWS = ['chase', 'close', 'hood', 'interior'];
export const FOOT_VIEWS = ['third', 'first'];
const EYE_INTERIOR = v3(0.37, 1.17, -0.30);
const EYE_HOOD = v3(0, 1.3, 0.75);
const BLEND = 0.55;
const LENS = 0.25; // radius of the ball the camera is swept as
const CORE = 0.16; // the lens never gets closer than this to anything solid (near plane corners reach 0.12)
// Outdoors / in the shop: the third-person camera orbits between LOW and HIGH, further looking only tilts
// the view. Indoors the boom hangs above the shelves (1.8 m), so aisles never push it around.
const OUT = { low: -0.25, high: 1.3, pivot: 1.55, length: 8, shoulder: 0.45 };
const SHOP = { low: 0.1, high: 0.36, pivot: 2.06, length: 2.3, shoulder: 0.2 };
const DOORWAY = { low: 0, high: 0.12, pivot: 1.5, length: 1.25, shoulder: 0.1 };
const blendRig = (a, b, k) => Object.fromEntries(Object.keys(a).map((n) => [n, lerp(a[n], b[n], k)]));
const vanBox = {u: 1.02, v: 2.65, h: 2.0};
const carBox = car => car?.kind === 'van' ? vanBox : CAR_BOX;
const CAR_BOX = { u: 0.92, v: 2.32, h: 1.55 };
// Extra pitch tried when the chosen angle is blocked, gentlest first. Never sideways: a camera that turns
// away from the mouse by itself feels broken.
const DODGES = [[0, 0.35], [0, 0.65], [0, 1.0]];
// Rays beside the boom: something about to swing in front of the lens shortens it before it gets there.
const WHISKERS = [[0.16, 0.15], [-0.16, 0.15], [0.38, 0.6], [-0.38, 0.6]];

// Position of a point in the car's own flat frame: [sideways, along].
function carFrame(car, p) {
  const fx = Math.sin(car.heading), fz = Math.cos(car.heading);
  const dx = p.x - car.position.x, dz = p.z - car.position.z;
  return [dx * fz - dz * fx, dx * fx + dz * fz];
}

// Ray against the car's body grown by r. A ray that starts inside is not stopped.
function boxHit(car, from, dir, max, r) {
  const [u, v] = carFrame(car, from);
  const [du, dv] = carFrame(car, v3(car.position.x + dir.x, 0, car.position.z + dir.z));
  let t0 = 0, t1 = max;
  for (const [p, d, lo, hi] of [[u, du, -carBox(car).u - r, carBox(car).u + r], [v, dv, -carBox(car).v - r, carBox(car).v + r], [from.y - car.position.y, dir.y, -r, carBox(car).h + r]]) {
    if (Math.abs(d) < 1e-9) { if (p < lo || p > hi) return max; continue; }
    const a = (lo - p) / d, b = (hi - p) / d;
    t0 = Math.max(t0, Math.min(a, b));
    t1 = Math.min(t1, Math.max(a, b));
  }
  return t0 > 0 && t0 <= t1 ? t0 : max;
}

export class CameraRig {
  constructor(camera, world, colliders = world.colliders) {
    this.camera = camera;
    this.world = world;
    this.colliders = colliders;
    this.yaw = 0; // horizontal look direction: (sin yaw, cos yaw)
    this.pitch = 0.18; // positive looks down
    this.carYaw = 0;
    this.carPitch = 0.17;
    this.follow = null;
    this.footView = 'third';
    this.carView = 'chase';
    this.footDistance = 3.4;
    this.carDistance = 5.9;
    this.distance = 3.4;
    this.idle = 10;
    this.pivot = null;
    this.accel = 0;
    this.lastSpeed = 0;
    this.shake = 0;
    this.time = 0;
    this.blend = 1;
    this.key = '';
    this.position = v3();
    this.target = v3();
    this.hideDriver = false;
    this.avoid = { want: [0, 0], off: [0, 0], close: 0, lift: 0, drop: 0, side: 0, hold: 0, bad: 0, fine: 0, retry: 0 };
    this.shop = 0; // 0 outdoors .. 1 indoors
    this.doorway = 0;
    if (camera.near !== undefined) camera.near = 0.08;
  }

  setYaw(yaw) { this.yaw = yaw; }

  cycle(mode) {
    if (mode === 'car') this.carView = CAR_VIEWS[(CAR_VIEWS.indexOf(this.carView) + 1) % CAR_VIEWS.length];
    else this.footView = FOOT_VIEWS[(FOOT_VIEWS.indexOf(this.footView) + 1) % FOOT_VIEWS.length];
  }

  impact(speed) { this.shake = Math.min(1, this.shake + speed * 0.06); }

  get view() { return this.key.split(':')[1] ?? this.footView; }

  // How far the lens can travel from `from` along `dir`: walls, props, the car body and the ground.
  sweep(from, dir, length, car, radius = LENS) {
    let free = length;
    const roof = this.world.ceilingAt?.(from.x, from.z); // indoors the boom ends under the ceiling
    if (roof != null && from.y < roof && dir.y > 0) length = free = Math.min(length, Math.max(0, roof - 0.2 - from.y) / dir.y);
    if (this.colliders) free = this.colliders.spherecast(from.x, from.y, from.z, dir.x, dir.y, dir.z, length, radius);
    if (car) free = Math.min(free, boxHit(car, from, dir, free, radius));
    for (let i = 1; i <= 10; i++) {
      const t = (i / 10) * free;
      if (t < 0.6) continue;
      const x = from.x + dir.x * t, y = from.y + dir.y * t, z = from.z + dir.z * t;
      // Only the terrain counts here; let the final clamp handle grazing angles.
      if (y < groundHeight(this.world, x, z, from.y) - 0.4) { free = Math.max(Math.min(1.3, free), t - length / 10); break; }
    }
    return free;
  }

  // Height to add so the lens looks over low things right next to it (bins, fences, the car).
  lensLift(cam, eye, car) {
    let top = cam.y;
    if (this.colliders) {
      const R = 1.0;
      for (const it of this.colliders.query(cam.x - R, cam.z - R, cam.x + R, cam.z + R)) {
        if (it.h1 > eye + 0.35 || it.h1 + 0.55 <= top || it.h0 > cam.y + 0.5) continue;
        if (this.colliders.near(it, cam.x, cam.z, R)) top = it.h1 + 0.55;
      }
    }
    if (car) {
      const [u, v] = carFrame(car, cam);
      if (Math.abs(u) < carBox(car).u + 0.5 && Math.abs(v) < carBox(car).v + 0.5) top = Math.max(top, car.position.y + carBox(car).h + 0.55);
    }
    return top - cam.y;
  }

  // Share of the target points the lens can see.
  visible(cam, points, car) {
    let seen = 0;
    for (const p of points) {
      const dir = sub(p, cam), len = Math.hypot(dir.x, dir.y, dir.z) || 1e-6;
      const d = v3(dir.x / len, dir.y / len, dir.z / len);
      if (this.colliders && this.colliders.raycast(cam.x, cam.y, cam.z, d.x, d.y, d.z, len) < len - 0.3) continue;
      if (car && boxHit(car, cam, d, len, 0) < len - 0.3) continue;
      seen++;
    }
    return seen / points.length;
  }

  // Third person placement around `pivot`. Keeps the lens out of everything, pulls in quickly, returns
  // slowly, and rises over things that would hide the target. The view always points where the mouse says.
  orbit(dt, o) {
    const s = this.avoid;
    if (o.shoulder) {
      const right = v3(-Math.cos(o.yaw), 0, Math.sin(o.yaw)), h = o.pivot;
      const room = (r) => this.colliders ? Math.max(0, Math.min(o.shoulder, this.colliders.spherecast(h.x, h.y, h.z, right.x, 0, right.z, o.shoulder, r))) : o.shoulder;
      s.side = Math.min(lerp(s.side, room(LENS), smooth(7, dt)), room(CORE));
    } else s.side = 0;
    const at = (dy, dp, radius) => {
      const yaw = o.yaw + dy, pitch = clamp(o.pitch + dp, -1.25, 1.35), cp = Math.cos(pitch);
      const dir = v3(Math.sin(yaw) * cp, -Math.sin(pitch), Math.cos(yaw) * cp);
      const head = add(o.pivot, v3(-Math.cos(yaw), 0, Math.sin(yaw)), s.side);
      return { head, dir, d: this.sweep(head, v3(-dir.x, -dir.y, -dir.z), o.length, o.obstacle, radius), yaw };
    };
    if (!o.steady) {
      const rate = (c) => {
        const cam = this.ground(add(c.head, c.dir, -c.d), c.head.y, o.clearance);
        cam.y += this.lensLift(cam, o.pivot.y, o.obstacle);
        const vis = this.visible(cam, o.points, o.sightCar);
        return { good: c.d >= Math.min(o.length, 1.1) && vis >= 0.6, score: vis * 2 + c.d / o.length };
      };
      const base = rate(at(0, s.close));
      if (base.good) { s.bad = 0; s.fine += dt; if (s.fine > 0.6) s.want = [0, 0]; }
      else {
        s.fine = 0; s.bad += dt; s.retry -= dt;
        const held = s.want[0] || s.want[1];
        if (s.bad > 0.25 && s.retry <= 0 && !(held && rate(at(...s.want)).good)) {
          let best = [0, 0], score = base.score;
          for (const c of DODGES) {
            const r = rate(at(...c));
            if (r.good) { best = c; break; }
            if (r.score > score + 0.15) { best = c; score = r.score; }
          }
          s.want = best;
          s.retry = 0.4;
        }
      }
    } else s.want = [0, 0];
    for (let i = 0; i < 2; i++) s.off[i] = lerp(s.off[i], s.want[i], smooth(s.want[i] ? 4 : 2, dt));
    // Rise a little when squeezed, so the target is looked down on rather than through.
    const raw = at(s.off[0], s.off[1]).d;
    s.close = lerp(s.close, o.steady ? 0 : clamp((2.4 - raw) * 0.3, 0, 0.5), smooth(3, dt));
    const f = at(s.off[0], s.off[1] + s.close);
    let want = f.d;
    if (o.whiskers) for (const [dy, slack] of WHISKERS) want = Math.min(want, at(s.off[0] + dy, s.off[1] + s.close).d + slack);
    if (want < this.distance - 0.01) { this.distance = lerp(this.distance, want, smooth(13, dt)); s.hold = 0.3; }
    else if ((s.hold -= dt) <= 0) this.distance = lerp(this.distance, want, smooth(2.5, dt));
    this.distance = Math.min(this.distance, at(s.off[0], s.off[1] + s.close, CORE).d);
    const cam = this.ground(add(f.head, f.dir, -this.distance), f.head.y, o.clearance);
    const lift = o.steady ? 0 : this.lensLift(cam, o.pivot.y, o.obstacle);
    s.lift = lerp(s.lift, lift, smooth(lift > s.lift ? 14 : 2.5, dt));
    cam.y += s.lift;
    let cap = Infinity;
    const roof = this.world.ceilingAt?.(cam.x, cam.z);
    if (roof != null && o.pivot.y < roof) cap = roof - 0.2;
    const opening = this.world.doorCeiling?.(cam, o.pivot);
    if (opening != null && o.pivot.y < opening + 0.6) cap = Math.min(cap, opening);
    const drop = Math.max(0, cam.y - cap);
    s.drop = lerp(s.drop, drop, smooth(drop > s.drop ? 16 : 3, dt));
    cam.y -= s.drop;
    if (roof != null) cam.y = Math.min(cam.y, roof - 0.15);
    // Keep looking through the head even when the lens was lifted or clamped.
    const to = sub(f.head, cam), l = Math.hypot(to.x, to.y, to.z);
    const target = l > 0.3 ? add(f.head, v3(to.x / l, to.y / l, to.z / l), o.ahead) : add(f.head, f.dir, o.ahead);
    if (o.tilt) {
      const v = sub(target, cam), flat = Math.hypot(v.x, v.z), len = Math.hypot(flat, v.y);
      const el = clamp(Math.atan2(v.y, flat) - o.tilt, -1.4, 1.4), k = (len * Math.cos(el)) / (flat || 1);
      Object.assign(target, add(cam, v3(v.x * k, len * Math.sin(el), v.z * k)));
    }
    return { cam, target, yaw: f.yaw };
  }

  ground(p, yRef, clearance = 0.28) {
    const h = groundHeight(this.world, p.x, p.z, yRef);
    if (p.y < h + clearance) p.y = h + clearance;
    const roof = this.world.ceilingAt?.(p.x, p.z);
    if (roof != null && yRef < roof && p.y > roof - 0.2) p.y = roof - 0.2;
    const w = this.world.waterAt?.(p.x, p.z);
    if (w && Number.isFinite(w.h) && p.y < w.h + 0.2 && h < w.h) p.y = w.h + 0.2;
    const level = this.world.waterLevel?.(p.x, p.z); // over the bank beside the river too
    if (Number.isFinite(level) && h < level && p.y < level + 0.35) p.y = level + 0.35;
    return p;
  }

  update(dt, mode, target, input) {
    this.time += dt;
    const look = input?.consumeLook?.() ?? { x: 0, y: 0 };
    const wheel = input?.consumeWheel?.() ?? 0;
    const inCar = mode === 'car';
    this.idle = look.x || look.y ? 0 : this.idle + dt;
    const view = inCar ? this.carView : this.footView;
    const key = `${inCar ? 'car' : 'foot'}:${view}`;
    if (this.key && key !== this.key) {
      this.from = { position: { ...this.position }, target: { ...this.target }, fov: this.camera.fov };
      this.blend = 0;
      this.fromInside = /first|interior/.test(this.key);
      if (inCar && this.key.startsWith('foot')) {
        // Start behind the car whatever the on-foot camera was looking at.
        this.follow = target.car.state.heading;
        this.carYaw = 0;
        this.carPitch = 0.17;
      }
      if (view === 'hood' || view === 'interior') this.carYaw = 0;
      if (!inCar && this.key.startsWith('car')) {
        this.yaw = wrapAngle(this.follow + this.carYaw);
        this.pivot = null;
      }
    }
    if (key !== this.key || view === 'first') Object.assign(this.avoid, { want: [0, 0], off: [0, 0], close: 0, lift: 0, drop: 0, side: 0, hold: 0, bad: 0, fine: 0, retry: 0 });
    this.key = key;
    const inside = view === 'first' || view === 'interior';
    this.squeezed = false;
    const fov = inCar ? this.updateCar(dt, view, target.car.state, look, wheel, input) : this.updateFoot(dt, view, target, look, wheel);
    // Leaving the seat: the head stays hidden until the lens is well clear of it.
    const leaving = this.fromInside && this.blend < 0.7;
    this.hideDriver = inside || leaving || this.squeezed;
    this.apply(dt, fov, inCar ? target.car.state : null, view);
  }

  updateFoot(dt, view, target, look, wheel) {
    const p = target.player.state;
    const pos = p.render?.position ?? p.position;
    this.yaw = wrapAngle(this.yaw - look.x * 0.0023);
    this.pitch = clamp(this.pitch + look.y * 0.0021, -1.25, 1.3);
    this.footDistance = clamp(this.footDistance + wheel * 0.35, 1.5, 8);
    const cp = Math.cos(this.pitch);
    const dir = v3(Math.sin(this.yaw) * cp, -Math.sin(this.pitch), Math.cos(this.yaw) * cp);
    const pet = p.petting || 0;
    const eyeH = p.swimming ? 1.5 : 1.66 - pet * .68;

    if (view === 'first') {
      const fwd = v3(Math.sin(p.yaw) * 0.1, 0, Math.cos(p.yaw) * 0.1);
      Object.assign(this.position, add(add(pos, v3(0, eyeH, 0)), fwd));
      Object.assign(this.target, add(this.position, dir, 4));
      this.target.y -= pet * 2.6;
      return 72;
    }

    const indoors = this.world.ceilingAt?.(pos.x, pos.z) != null;
    this.shop = lerp(this.shop, indoors ? 1 : 0, smooth(4, dt));
    this.doorway = lerp(this.doorway, this.world.doorNear?.(pos.x, pos.z) ?? 0, smooth(9, dt));
    const rig = blendRig(blendRig(OUT, SHOP, this.shop), DOORWAY, this.doorway);
    const want = add(pos, v3(0, rig.pivot - pet * .8 * (rig.pivot / OUT.pivot), 0));
    if (!this.pivot || Math.hypot(want.x - this.pivot.x, want.y - this.pivot.y, want.z - this.pivot.z) > 4) this.pivot = { ...want };
    this.pivot.x = lerp(this.pivot.x, want.x, smooth(22, dt));
    this.pivot.z = lerp(this.pivot.z, want.z, smooth(22, dt));
    this.pivot.y = lerp(this.pivot.y, want.y, smooth(9, dt));

    // Getting in or out: unless the mouse is in use, watch from the driver's side.
    const car = target.car?.state;
    if (car && target.player.seq && this.idle > 0.3) {
      this.yaw = wrapAngle(this.yaw + wrapAngle(car.heading - Math.PI / 2 + 0.45 - this.yaw) * smooth(3.5, dt));
      this.pitch = lerp(this.pitch, 0.32, smooth(3, dt));
    }
    const chest = [add(pos, v3(0, 1.6, 0)), add(pos, v3(0, 1.0, 0)), add(pos, v3(0, 0.45, 0))];
    const pitch = clamp(this.pitch, rig.low, rig.high);
    const view3 = this.orbit(dt, {
      pivot: this.pivot, yaw: this.yaw, pitch, tilt: this.pitch - pitch, length: Math.min(this.footDistance, rig.length), shoulder: rig.shoulder + pet * .55, ahead: 2.5,
      obstacle: car, sightCar: p.seated || p.attached ? null : car, points: chest, clearance: 0.28, whiskers: true, steady: this.shop > .5 || this.doorway > .3,
    });
    Object.assign(this.position, view3.cam);
    Object.assign(this.target, view3.target);
    this.squeezed = this.distance < (this.wasSqueezed ? 0.78 : 0.55); // squeezed against a wall: better gone than filling the lens
    this.wasSqueezed = this.squeezed;
    return 58;
  }

  updateCar(dt, view, car, look, wheel, input) {
    const pos = car.render?.position ?? car.position;
    const quat = car.render?.quaternion ?? car.quaternion;
    const speed = car.speed;
    this.follow ??= car.heading;
    this.carYaw = wrapAngle(this.carYaw - look.x * 0.0023);
    this.carPitch = clamp(this.carPitch + look.y * 0.0019, -0.35, 1.1);
    if (this.idle > 1.6 && Math.abs(speed) > 2.5) {
      this.carYaw *= 1 - smooth(2.4, dt);
      this.carPitch = lerp(this.carPitch, 0.17, smooth(1.5, dt));
    }
    const back = input?.held?.('lookback') ? Math.PI : 0;
    this.carDistance = clamp(this.carDistance + wheel * 0.45, 4.2, 11);
    const raw = dt > 0 ? (speed - this.lastSpeed) / dt : 0;
    this.lastSpeed = speed;
    this.accel = lerp(this.accel, clamp(raw, -12, 8), smooth(3, dt));

    if (view === 'hood' || view === 'interior') {
      const eye = car.kind === 'van' ? (view === 'hood' ? v3(0, 1.52, 1.83) : v3(.37, 1.46, .87))
        : view === 'hood' ? EYE_HOOD : car.kind === 'estate' ? v3(.37, 1.18, -.19) : EYE_INTERIOR;
      const yaw = this.carYaw + back;
      const pitch = this.carPitch - (view === 'hood' ? 0.12 : 0.05);
      const local = v3(Math.sin(yaw) * Math.cos(pitch), -Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch));
      Object.assign(this.position, add(pos, rotate(quat, eye)));
      Object.assign(this.target, add(this.position, rotate(quat, local), 6));
      this.follow = car.heading;
      return (view === 'hood' ? 66 : 72) + clamp(Math.abs(speed) / 55, 0, 1) * 10;
    }

    // Spring towards the car's heading, leaning into the direction of travel during slides.
    let heading = car.heading;
    if (speed > 4) {
      const v = car.velocity;
      heading += wrapAngle(Math.atan2(v.x, v.z) - car.heading) * 0.45;
    }
    this.follow = wrapAngle(this.follow + wrapAngle(heading - this.follow) * smooth(Math.abs(speed) > 1 ? 4.5 : 1.5, dt));
    const yaw = this.follow + this.carYaw + back;
    const head = add(pos, v3(0, car.kind === 'van' ? 1.97 : 1.45, 0));
    const length = (view === 'close' ? this.carDistance * 0.74 : this.carDistance) + clamp(this.accel * 0.05, -0.45, 0.35) + Math.abs(speed) * 0.008;
    const fx = Math.sin(car.heading), fz = Math.cos(car.heading);
    const points = [[1.5, 0], [0.8, 1.8], [0.8, -1.8], [0.8, 0]].map(([y, v]) => add(pos, v3(fx * v, y, fz * v)));
    const placed = this.orbit(dt, { pivot: head, yaw, pitch: this.carPitch, length, shoulder: 0, ahead: 3, obstacle: null, sightCar: null, points, clearance: 0.35 });
    Object.assign(this.position, placed.cam);
    Object.assign(this.target, placed.target);
    this.yaw = wrapAngle(yaw);
    return 58 + clamp(Math.abs(speed) / 55, 0, 1) * 18;
  }

  apply(dt, fov, car, view) {
    const cam = this.camera;
    let p = { ...this.position }, t = { ...this.target };
    if (this.blend < 1 && this.from) {
      this.blend = Math.min(1, this.blend + dt / BLEND);
      const k = this.blend * this.blend * (3 - 2 * this.blend);
      for (const a of ['x', 'y', 'z']) {
        p[a] = lerp(this.from.position[a], p[a], k);
        t[a] = lerp(this.from.target[a], t[a], k);
      }
      fov = lerp(this.from.fov ?? fov, fov, k);
    }

    let amp = 0;
    this.shake *= Math.exp(-5 * dt);
    if (car) {
      const v = Math.abs(car.speed);
      const rough = car.onGround ? car.rough ?? SURFACES[car.surface ?? 1].rough : 0;
      amp = (rough * Math.min(v, 22) * 0.0006 + Math.max(0, v - 22) * 0.00022) * (view === 'interior' ? 0.2 : view === 'hood' ? 0.5 : 1);
    }
    amp += this.shake * 0.05;
    const s = this.time;
    const sx = (Math.sin(s * 47.3) + Math.sin(s * 31.7 + 1.3)) * 0.5 * amp;
    const sy = (Math.sin(s * 53.9 + 2.1) + Math.sin(s * 23.2)) * 0.5 * amp;

    let up = v3(0, 1, 0);
    if (car && (view === 'hood' || view === 'interior')) up = rotate(car.render?.quaternion ?? car.quaternion, up);
    cam.up?.set(up.x, up.y, up.z);
    cam.position.set(p.x + sx, p.y + sy, p.z - sx);
    cam.lookAt(t.x + sx * 0.3, t.y + sy * 0.3, t.z);
    if (Math.abs((cam.fov ?? fov) - fov) > 0.05) {
      cam.fov = lerp(cam.fov, fov, this.blend < 1 ? 1 : smooth(6, dt));
      cam.updateProjectionMatrix?.();
    }
  }
}

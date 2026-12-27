// On-foot character: capsule walk/jog/sprint, jumping, wading and swimming, car entry/exit.
// state.position = feet. state.yaw: forward = (sin yaw, 0, cos yaw), matching a model facing +Z.
// state.anim = { clip, speed (playback rate), blend (crossfade s), yaw, lean, side, phase (0..1 of one-shots) }
// Clips: idle walk jog sprint jump fall land wade swim open_door enter_car sit_drive exit_car close_door.

import { boxes, clampTo, inside } from './bounds.js';
import { STEP, G, clamp, lerp, v3, wrapAngle, approach, smooth, rotate, add, groundHeight, groundNormal, surfaceId } from './physics.js';
import { SPEC } from './car.js';

export const PLAYER = {
  radius: 0.3, height: 1.8, walk: 1.4, jog: 3.5, sprint: 6, jumpSpeed: 4.45,
  stepUp: 0.35, coyote: 0.12, buffer: 0.12, wadeDepth: 0.25, swimDepth: 1.3,
};

// Car-local points (+X is the driver side, +Z forward), y relative to the car origin.
export const SEAT = v3(0.37, 0, -0.14);
// Where the driver waits while the door swings: behind the reach of its leaf.
export const DOOR_STAND = v3(1.5, 0, -0.75);
// Feet position at the start of enter_car / end of exit_car. The clips carry this offset from the
// seat themselves (manifest startOffset / endOffset), so the model root sits on SEAT while they play.
export const CLIP_START = v3(SEAT.x + 0.78, 0, SEAT.z - 0.1);
const CAR_R = 0.3;

const DURATION = { openIn: 0.55, stepIn: 0.45, sit: 1.6, closeIn: 0.55, openOut: 0.45, stand: 1.6, stepOut: 0.5, closeOut: 0.55 };

const VAN_STAND = v3(1.59, 0, .62);
const SEATS = {audi: SEAT, estate: v3(.37, .04, -.03), van: v3(.37, .27, 1.01)};
const standFor = car => car?.kind === 'van' ? VAN_STAND : DOOR_STAND;

export class PlayerSim {
  constructor(world, colliders = world.colliders) {
    this.world = world;
    this.colliders = colliders;
    this.car = null; // CarSim acting as an obstacle and vehicle
    this.people = []; // [{x, z, r}] pedestrians in the way
    this.limit = world.limit ?? 900;
    this.events = [];
    this.externalSteps = false; // true: 'step' comes from the foot plants of the animation (locomotion.js)
    this.state = {
      position: v3(), velocity: v3(), yaw: 0, speed: 0, grounded: true, inWater: false, swimming: false,
      surface: 0, action: null, seated: false, attached: false, doorAngle: 0,
      anim: { clip: 'idle', speed: 1, blend: 0.2, yaw: 0, lean: 0, side: 0, phase: 0, duration: 0 },
    };
    this.reset(0, 0, 0);
  }

  reset(x, z, yaw = 0) {
    const s = this.state;
    Object.assign(s.position, { x, y: groundHeight(this.world, x, z), z });
    Object.assign(s.velocity, { x: 0, y: 0, z: 0 });
    s.yaw = yaw; s.speed = 0; s.grounded = true; s.action = null; s.seated = false; s.attached = false; s.doorAngle = 0;
    this.coyote = 0; this.buffer = 0; this.landTimer = 0; this.stride = 0; this.seq = null; this.moved = 0;
  }

  emit(type, data) { this.events.push({ type, ...data }); }

  step(dt, cmd = {}) {
    const n = Math.max(1, Math.ceil(dt / STEP - 1e-6));
    for (let i = 0; i < n; i++) {
      if (this.seq) this.sequence(dt / n);
      else if (this.state.seated) this.follow();
      else this.locomote(dt / n, i === 0 ? cmd : { ...cmd, jump: false });
    }
  }

  // Keep a circle out of the car's footprint.
  pushOutOfCar(p) {
    const car = this.car?.state;
    if (!car || p.y > car.position.y + this.spec.height - .03 || p.y + PLAYER.height < car.position.y) return false;
    const fx = Math.sin(car.heading), fz = Math.cos(car.heading);
    const dx = p.x - car.position.x, dz = p.z - car.position.z;
    let u = dx * fz - dz * fx, v = dx * fx + dz * fz;
    const hu = this.spec.halfWidth + CAR_R, hv = this.spec.halfLength + CAR_R;
    if (Math.abs(u) >= hu || Math.abs(v) >= hv) return false;
    if (hu - Math.abs(u) < hv - Math.abs(v)) u = Math.sign(u || 1) * hu;
    else v = Math.sign(v || 1) * hv;
    p.x = car.position.x + fz * u + fx * v;
    p.z = car.position.z - fx * u + fz * v;
    return true;
  }

  // Try to move horizontally; returns false when a ledge is too tall.
  tryMove(nx, nz) {
    const s = this.state, p = s.position;
    const res = this.colliders
      ? this.colliders.resolveCircle(nx, nz, PLAYER.radius, p.y + PLAYER.stepUp, p.y + PLAYER.height)
      : { x: nx, z: nz };
    const q = { x: res.x, y: p.y, z: res.z };
    this.pushOutOfCar(q);
    for (const other of this.people) {
      const dx = q.x - other.x, dz = q.z - other.z, d = Math.hypot(dx, dz), min = PLAYER.radius + (other.r ?? 0.3);
      if (d < min && d > 1e-6) { q.x = other.x + (dx / d) * min; q.z = other.z + (dz / d) * min; }
    }
    const kept = boxes(this.world, this.limit);
    if (!inside(kept, q.x, q.z)) Object.assign(q, clampTo(kept, q.x, q.z));
    const h = groundHeight(this.world, q.x, q.z, p.y + PLAYER.stepUp);
    const rise = h - p.y;
    if (rise > (s.grounded ? PLAYER.stepUp : 0.05) && !s.swimming) return false;
    // Too steep to walk up.
    if (s.grounded && rise > 0.0005 && groundNormal(this.world, q.x, q.z, p.y + PLAYER.stepUp).y < 0.62) {
      if (rise / (Math.hypot(q.x - p.x, q.z - p.z) || 1) > 1.25) return false;
    }
    p.x = q.x; p.z = q.z;
    return true;
  }

  locomote(dt, cmd) {
    const s = this.state, p = s.position, vel = s.velocity;
    const ground = groundHeight(this.world, p.x, p.z, p.y + PLAYER.stepUp);
    const water = this.world.waterAt?.(p.x, p.z);
    const depth = water && Number.isFinite(water.h) ? water.h - ground : 0;
    s.inWater = depth > 0.05 && p.y < water.h;
    s.swimming = s.inWater && depth > PLAYER.swimDepth;

    let dx = cmd.dirX ?? 0, dz = cmd.dirZ ?? 0;
    let mag = Math.hypot(dx, dz);
    if (mag > 1e-3) { dx /= mag; dz /= mag; mag = Math.min(mag, 1); } else mag = 0;
    let top = cmd.sprint ? PLAYER.sprint : cmd.walk || mag < 0.55 ? PLAYER.walk : PLAYER.jog;
    if (s.swimming) top = cmd.sprint ? 1.6 : 1.1;
    else if (s.inWater && depth > PLAYER.wadeDepth) top *= lerp(0.7, 0.3, clamp((depth - PLAYER.wadeDepth) / 1, 0, 1));
    if (this.landTimer > 0.1) top *= 0.6;
    if (mag && s.grounded && !s.swimming) {
      const grade = (groundHeight(this.world, p.x + dx * 0.5, p.z + dz * 0.5, p.y + PLAYER.stepUp) - p.y) / 0.5;
      top *= clamp(1 - grade * 0.7, 0.5, 1.12);
    }

    const accel = s.swimming ? 4 : s.grounded ? (mag ? 9 : 12) : 2.5;
    if (mag || s.grounded || s.swimming) {
      const tx = mag ? dx * top : 0, tz = mag ? dz * top : 0;
      const ex = tx - vel.x, ez = tz - vel.z, e = Math.hypot(ex, ez);
      const k = e > 0 ? Math.min(1, (accel * dt) / e) : 0;
      vel.x += ex * k; vel.z += ez * k;
    }

    let turn = 0;
    if (mag) {
      turn = wrapAngle(Math.atan2(dx, dz) - s.yaw);
      s.yaw = wrapAngle(s.yaw + turn * smooth(s.grounded ? 12 : 4, dt));
    }

    this.buffer = cmd.jump ? PLAYER.buffer : Math.max(0, this.buffer - dt);
    this.coyote = s.grounded ? PLAYER.coyote : Math.max(0, this.coyote - dt);
    this.landTimer = Math.max(0, this.landTimer - dt);
    if (this.buffer > 0 && this.coyote > 0 && !s.swimming) {
      vel.y = PLAYER.jumpSpeed * (s.inWater ? 0.7 : 1);
      s.grounded = false;
      this.buffer = this.coyote = 0;
      this.emit('jump', { surface: s.surface });
    }

    const ox = p.x, oz = p.z;
    const mx = p.x + vel.x * dt, mz = p.z + vel.z * dt;
    if (!this.tryMove(mx, mz) && !this.tryMove(mx, p.z)) this.tryMove(p.x, mz);
    // Lose the velocity that walls absorbed.
    const rx = (p.x - ox) / dt, rz = (p.z - oz) / dt;
    if (Math.hypot(rx - vel.x, rz - vel.z) > 0.5) { vel.x = clamp(rx, -8, 8); vel.z = clamp(rz, -8, 8); }
    // How fast the body really travels: a wall can eat every step while the velocity keeps building up.
    this.moved = lerp(this.moved ?? 0, Math.min(10, Math.hypot(rx, rz)), smooth(12, dt));

    const h = groundHeight(this.world, p.x, p.z, p.y + PLAYER.stepUp);
    const float = water && water.h - h > PLAYER.swimDepth ? water.h - PLAYER.swimDepth - 0.02 : null;
    if (s.grounded) {
      if (float !== null && p.y - float < PLAYER.stepUp) { p.y = approach(p.y, float, 2 * dt); vel.y = 0; }
      else if (p.y - h <= PLAYER.stepUp) { p.y = h; vel.y = 0; }
      else s.grounded = false;
    }
    if (!s.grounded) {
      vel.y -= G * dt;
      p.y += vel.y * dt;
      const floor = float !== null ? float : h;
      if (p.y <= floor && vel.y <= 0) {
        const impact = -vel.y;
        p.y = floor; vel.y = 0; s.grounded = true;
        if (impact > 1.5) {
          this.landTimer = impact > 6 ? 0.45 : 0.2;
          this.emit('land', { speed: impact, surface: surfaceId(this.world, p.x, p.z), water: float !== null });
        }
      } else if (p.y < h) p.y = h;
    }

    s.surface = s.inWater ? 6 : surfaceId(this.world, p.x, p.z);
    s.speed = Math.min(Math.hypot(vel.x, vel.z), this.moved);

    if (this.externalSteps && !s.swimming) this.stride = 0;
    else if (s.grounded && s.speed > 0.4) {
      const stride = s.speed < 2.2 ? 0.72 : s.speed < 4.6 ? 1.15 : 1.6;
      this.stride += (s.speed * dt) / stride;
      if (this.stride >= 1) {
        this.stride -= 1;
        this.emit('step', { surface: s.surface, speed: s.speed, x: p.x, z: p.z, swimming: s.swimming });
      }
    } else this.stride = 0.6;

    this.animate(dt, turn);
  }

  animate(dt, turn) {
    const s = this.state, a = s.anim, v = s.speed;
    let clip, rate = 1, blend = 0.2;
    if (s.swimming) { clip = 'swim'; rate = 0.6 + v * 0.4; blend = 0.35; }
    else if (!s.grounded) { clip = s.velocity.y > 1 ? 'jump' : 'fall'; blend = 0.12; }
    else if (this.landTimer > 0 && v < 2) { clip = 'land'; blend = 0.06; }
    else if (v < 0.15) clip = 'idle';
    else if (s.inWater && s.position.y < (this.world.waterAt(s.position.x, s.position.z)?.h ?? 0) - 0.4) { clip = 'wade'; rate = v / 1; }
    else if (v < 2.3) { clip = 'walk'; rate = v / PLAYER.walk; }
    else if (v < 4.7) { clip = 'jog'; rate = v / PLAYER.jog; }
    else { clip = 'sprint'; rate = v / PLAYER.sprint; }
    a.clip = clip; a.speed = clamp(rate, 0.5, 1.6); a.blend = blend; a.yaw = s.yaw;
    a.lean = lerp(a.lean, clamp(turn * v * 0.06, -0.25, 0.25), smooth(8, dt));
    a.side = turn; a.phase = 0; a.duration = 0;
  }

  // --- car entry and exit -------------------------------------------------

  get spec() { return this.car?.spec ?? SPEC; }
  get seat() { return SEATS[this.car?.kind] ?? SEAT; }
  get stand() { return standFor(this.car); }
  get clipStart() { return v3(this.seat.x + .78, 0, this.seat.z - .1); }

  carPoint(local, vehicle = this.car) {
    const car = vehicle.state;
    return add(car.position, rotate(car.quaternion, local));
  }

  // True when the player can reach the driver's door from here.
  canEnter(vehicle = this.car) {
    if (!vehicle || this.seq || this.state.swimming) return false;
    const car = vehicle.state, spec = vehicle.spec ?? SPEC, p = this.state.position;
    if (Math.abs(car.position.y - p.y) > 1.2) return false;
    // Under a roof only a car under the same roof counts: no getting in through the shop wall.
    const roof = this.world.ceilingAt;
    if (roof && (roof(p.x, p.z) == null) !== (roof(car.position.x, car.position.z) == null)) return false;
    const d = this.doorPoint(vehicle);
    // Close to the driver's door, or touching the car anywhere.
    const fx = Math.sin(car.heading), fz = Math.cos(car.heading);
    const dx = p.x - car.position.x, dz = p.z - car.position.z;
    const gap = Math.hypot(Math.max(0, Math.abs(dx * fz - dz * fx) - spec.halfWidth), Math.max(0, Math.abs(dx * fx + dz * fz) - spec.halfLength));
    return Math.hypot(d.x - p.x, d.z - p.z) < 2.6 || gap < 1.3;
  }

  doorPoint(vehicle) { return this.carPoint(standFor(vehicle), vehicle); }

  startEnter() {
    if (!this.canEnter()) return false;
    const car = this.car.state, p = this.state.position;
    const fx = Math.sin(car.heading), fz = Math.cos(car.heading);
    const dx = p.x - car.position.x, dz = p.z - car.position.z;
    const u = dx * fz - dz * fx, v = dx * fx + dz * fz;
    const path = [];
    // Walk round the nose or the boot when standing on the wrong side.
    if (u < this.spec.halfWidth) {
      const end = Math.sign(v || 1) * (this.spec.halfLength + 0.55);
      if (u < -this.spec.halfWidth * 0.3) path.push(v3(-this.stand.x, 0, end));
      path.push(v3(this.stand.x, 0, end));
    }
    path.push(this.stand);
    this.state.action = 'enter';
    this.seq = { phase: 'approach', t: 0, path };
    return true;
  }

  // Free spot next to the car: driver door first, then the other sides.
  exitSpot() {
    const car = this.car.state;
    const options = [this.stand, v3(-this.stand.x, 0, this.stand.z), v3(0, 0, -this.spec.halfLength - 0.6), v3(0, 0, this.spec.halfLength + 0.6)];
    for (const local of options) {
      const w = this.carPoint(local);
      const h = groundHeight(this.world, w.x, w.z, car.position.y + 0.6);
      if (Math.abs(h - car.position.y) > 1.2) continue;
      const r = this.colliders?.resolveCircle(w.x, w.z, PLAYER.radius, h + PLAYER.stepUp, h + PLAYER.height);
      if (r?.hit) continue;
      // The way from the seat to the spot must not cross a wall.
      const seat = this.carPoint(this.seat);
      const dist = Math.hypot(w.x - seat.x, w.z - seat.z);
      if (this.colliders && this.colliders.raycast(seat.x, car.position.y + 0.9, seat.z, w.x - seat.x, 0, w.z - seat.z, dist) < dist) continue;
      return local;
    }
    return null;
  }

  startExit() {
    if (!this.state.seated || this.seq) return false;
    const spot = this.exitSpot();
    if (!spot) return false;
    this.state.action = 'exit';
    this.seq = { phase: 'openOut', t: 0, spot };
    this.emit('door', { action: 'open' });
    return true;
  }

  sitNow() {
    const s = this.state;
    this.seq = null; s.action = null; s.seated = s.attached = true; s.doorAngle = 0; s.speed = 0;
    this.follow();
    Object.assign(s.anim, { clip: 'sit_drive', speed: 1, blend: 0.25, lean: 0, phase: 0, duration: 0 });
  }

  // Keep the seated driver glued to the car.
  follow() {
    const w = this.carPoint(this.seat);
    Object.assign(this.state.position, w);
    this.state.yaw = this.state.anim.yaw = this.car.state.heading;
  }

  sequence(dt) {
    const s = this.state, seq = this.seq, p = s.position, car = this.car.state;
    seq.t += dt;
    if (seq.phase === 'approach') {
      const target = this.carPoint(seq.path[0]);
      const dx = target.x - p.x, dz = target.z - p.z, d = Math.hypot(dx, dz);
      const last = seq.path.length === 1;
      if (d < (last ? 0.12 : 0.3) || seq.t > 4) {
        if (!last && seq.t <= 4) { seq.path.shift(); return; }
        seq.phase = 'openIn'; seq.t = 0; seq.from = { ...p };
        s.velocity.x = s.velocity.z = 0;
        this.emit('door', { action: 'open' });
        return;
      }
      const t = seq.t;
      this.locomote(dt, { dirX: (dx / d) * Math.min(1, 0.4 + d), dirZ: (dz / d) * Math.min(1, 0.4 + d), walk: d < 1 });
      seq.t = t;
      return;
    }
    const k = clamp(seq.t / DURATION[seq.phase], 0, 1);
    const ease = k * k * (3 - 2 * k);
    s.speed = 0;
    s.anim.phase = k;
    s.anim.blend = 0.15;
    s.anim.speed = 1;
    const facing = wrapAngle(car.heading - Math.PI / 2); // towards the car from the driver side
    const next = (phase) => { seq.phase = phase; seq.t = 0; };
    const onGround = (local) => {
      const w = this.carPoint(local);
      w.y = groundHeight(this.world, w.x, w.z, car.position.y + 0.6);
      return w;
    };
    const glide = (to, yaw) => {
      p.x = lerp(seq.from.x, to.x, ease); p.y = lerp(seq.from.y, to.y, ease); p.z = lerp(seq.from.z, to.z, ease);
      s.yaw = wrapAngle(seq.fromYaw + wrapAngle(yaw - seq.fromYaw) * ease);
    };
    const play = (clip, blend) => Object.assign(s.anim, { clip, blend, duration: DURATION[seq.phase] });

    if (seq.phase === 'openIn') {
      const d = this.carPoint(this.stand);
      p.x = lerp(p.x, d.x, smooth(10, dt)); p.z = lerp(p.z, d.z, smooth(10, dt));
      s.yaw = wrapAngle(s.yaw + wrapAngle(facing - s.yaw) * smooth(10, dt));
      play('open_door', 0.15);
      s.doorAngle = ease;
      if (k >= 1) { seq.from = { ...p }; seq.fromYaw = s.yaw; next('stepIn'); }
    } else if (seq.phase === 'stepIn') {
      glide(onGround(this.clipStart), car.heading);
      play('walk', 0.15);
      s.anim.speed = 0.8;
      s.doorAngle = 1;
      if (k >= 1) next('sit');
    } else if (seq.phase === 'sit') {
      // The clip itself moves the body from CLIP_START onto the seat: no cross-fade, root on the seat.
      this.follow();
      s.attached = true;
      play('enter_car', 0);
      s.doorAngle = 1;
      if (k >= 1) { s.seated = true; next('closeIn'); }
    } else if (seq.phase === 'closeIn') {
      this.follow();
      play('sit_drive', 0.2);
      s.doorAngle = 1 - ease;
      if (k >= 1) { this.emit('door', { action: 'close' }); this.emit('entered', {}); this.sitNow(); }
    } else if (seq.phase === 'openOut') {
      this.follow();
      play('sit_drive', 0.2);
      s.doorAngle = ease;
      if (k >= 1) {
        s.seated = false;
        // The animated way out only exists through the driver's door.
        if (seq.spot === this.stand) next('stand');
        else {
          Object.assign(p, onGround(seq.spot));
          s.attached = false;
          next('closeOut');
          play('idle', 0);
        }
      }
    } else if (seq.phase === 'stand') {
      this.follow();
      play('exit_car', 0.15);
      s.doorAngle = 1;
      if (k >= 1) {
        s.attached = false;
        Object.assign(p, onGround(this.clipStart));
        seq.from = { ...p }; seq.fromYaw = s.yaw;
        next('stepOut');
        play('idle', 0);
        s.anim.phase = 0;
      }
    } else if (seq.phase === 'stepOut') {
      glide(onGround(this.stand), car.heading);
      play('walk', seq.t < 0.05 ? 0 : 0.15);
      s.anim.speed = 0.8;
      s.doorAngle = 1;
      if (k >= 1) next('closeOut');
    } else if (seq.phase === 'closeOut') {
      play('close_door', seq.t < 0.05 ? 0 : 0.15);
      s.doorAngle = 1 - ease;
      if (k >= 1) {
        this.emit('door', { action: 'close' });
        this.emit('exited', {});
        this.seq = null; s.action = null; s.grounded = true; s.doorAngle = 0;
        s.velocity.x = s.velocity.y = s.velocity.z = 0;
      }
    }
    s.anim.yaw = s.yaw;
  }
}

// What the two dogs do (pure, node tests): posture changes, idle actions, noticing the player, getting out of the
// car's way and going back. Each tick returns a pose; position and heading live on the object.
import { clamp, lerp, wrapAngle, smooth, v3 } from './physics.js';
import { copyPose, transition, solve, LEGS } from './dog_pose.js';
import { ACTIONS, Gait, GAITS, bigPoses, smallPoses, scratch } from './dog_anim.js';

const EDGES = {
  small: { 'chin-lie': 1.5, 'lie-profile': 1.3, 'chin-profile': 1.9, 'lie-sit': 1.2, 'sit-stand': 1.0, 'lie-stand': 1.3 },
  big: { 'sleep-lie': 2.6, 'lie-stand': 2.0, 'stand-bow': 1.4 },
};
// what comes up while resting in a posture: [weight, action or '>posture', seconds to stay after it]
const IDLE = {
  small: {
    lie: [[3, 'earFlick'], [2, 'tilt'], [2, 'lookAround'], [2, 'tailThump'], [1.5, 'pant'], [1, 'yawn'], [1, 'sigh'], [3, '>chin'], [3, '>profile'], [1.6, '>sit'], [0.6, '>stand']],
    chin: [[3, 'earFlick'], [2, 'sigh'], [1.5, 'tailThump'], [3, '>lie'], [1, '>profile'], [0.6, 'yawn']],
    profile: [[3, 'earFlick'], [1, 'pant'], [4, '>lie'], [1.5, '>chin'], [1, 'yawn']],
    sit: [[4, 'scratch'], [2, 'yawn'], [1.5, 'tilt'], [1.5, 'lookAround'], [4, '>lie'], [1, '>stand']],
    stand: [[2, 'wag'], [1, 'yawn'], [1, 'lookAround'], [5, '>lie'], [2, '>sit']],
  },
  big: {
    sleep: [[5, 'earFlick'], [3, 'sigh'], [2, 'shiftHead'], [1, 'tailThump'], [1.2, 'peek'], [0.9, '>lie'], [0.35, '>stand']],
    lie: [[2, 'earFlick'], [3, 'lookAround'], [2, 'pant'], [1.5, 'yawn'], [1, 'tailThump'], [4, '>sleep'], [0.8, '>stand']],
    stand: [[3, '>bow'], [1, 'lookAround'], [2, '>lie'], [1, 'yawn']],
    bow: [[1, '>stand']],
  },
};
const PAUSE = { sleep: [3, 11], chin: [2.5, 8], lie: [1.5, 6], profile: [2.5, 6], sit: [1, 3.5], stand: [1, 3], bow: [1.6, 2.4] };
const LOOK = { sleep: 0, chin: 0.35, lie: 1, profile: 0.8, sit: 1, stand: 0.9, bow: 0 };
export const SPECIES = {
  small: { radius: 0.3, turn: 4.5, half: 0.22, notice: 5.5 },
  big: { radius: 0.45, turn: 2.6, half: 0.4, notice: 3.8 },
};

export function route(kind, from, to) {
  if (from === to) return [];
  const queue = [[from]], seen = new Set([from]);
  while (queue.length) {
    const path = queue.shift(), at = path[path.length - 1];
    for (const e in EDGES[kind]) {
      const [a, b] = e.split('-'), next = a === at ? b : b === at ? a : null;
      if (!next || seen.has(next)) continue;
      if (next === to) return [...path.slice(1), next];
      seen.add(next); queue.push([...path, next]);
    }
  }
  return [];
}
const duration = (kind, a, b) => EDGES[kind][`${a}-${b}`] ?? EDGES[kind][`${b}-${a}`];

export class DogBrain {
  constructor(kind, sk, home, seed = 1, start) {
    this.kind = kind; this.sk = sk; this.spec = SPECIES[kind];
    this.poses = kind === 'big' ? bigPoses(sk) : smallPoses(sk);
    this.seed = seed;
    this.home = { ...home }; this.x = home.x; this.z = home.z; this.yaw = home.yaw;
    this.posture = start ?? (kind === 'big' ? 'sleep' : 'lie');
    this.queue = []; this.trans = null; this.action = null; this.wait = this.range(PAUSE[this.posture]);
    this.gait = new Gait(sk, kind); this.speed = 0; this.yawRate = 0; this.walking = false;
    this.goal = null; this.task = 'rest'; this.taskTime = 0; this.calm = 0; this.lookW = 0; this.lookYaw = 0; this.lookPitch = 0;
    this.blink = this.range([1, 5]); this.clock = this.rnd() * 20; this.visitCool = 4; this.barkCool = 10; this.alertFor = 0;
    this.petWeight = 0;
    this.events = [];
  }
  rnd() { this.seed = (this.seed * 16807) % 2147483647; return this.seed / 2147483647; }
  range([a, b]) { return a + this.rnd() * (b - a); }

  want(posture, urgency = 1) {
    const at = this.trans ? this.trans.to : this.posture;
    if (this.queue.length ? this.queue[this.queue.length - 1] === posture : at === posture) { this.urgency = urgency; return; }
    this.queue = route(this.kind, at, posture); this.urgency = urgency;
  }
  act(name) {
    const dur = name === 'scratch' ? this.range([2.6, 4.2]) : ACTIONS[name].dur;
    this.action = { name, t: 0, dur, r: this.rnd() };
  }
  get settled() { return !this.trans && !this.queue.length; }

  // -------------------------------------------------------- decisions
  idle(dt) {
    if (!this.settled || this.action || this.walking || (this.wait -= dt) > 0) return;
    const list = IDLE[this.kind][this.posture];
    let total = 0; for (const [w] of list) total += w;
    let k = this.rnd() * total, pick = list[0][1];
    for (const [w, name] of list) if ((k -= w) <= 0) { pick = name; break; }
    if (pick[0] === '>') this.want(pick.slice(1)); else this.act(pick);
    this.wait = this.range(PAUSE[pick[0] === '>' ? pick.slice(1) : this.posture]);
  }

  // is the car about to pass where the dog is (or where it rests)?
  threat(car) {
    if (!car) return null;
    const speed = Math.hypot(car.vx, car.vz);
    if (speed < 0.35) return null;
    const ux = car.vx / speed, uz = car.vz / speed, dx = this.x - car.x, dz = this.z - car.z;
    const ahead = dx * ux + dz * uz, side = dx * -uz + dz * ux, reach = 4.5 + speed * 2.6;
    const width = 1.0 + this.spec.radius + 0.45;
    if (ahead < -2.6 || ahead > reach || Math.abs(side) > width) return null;
    return { ux, uz, side, ahead, speed, car };
  }

  escape(th, env) {
    const sign = th.side >= 0 ? 1 : -1, nx = -th.uz * sign, nz = th.ux * sign;
    const candidates = [];
    for (const [s, out] of [[1, 2.5], [1, 3.2], [-1, 2.6], [1, 1.9], [-1, 3.3]]) {
      for (const fwd of [0, 1.4, -1.4]) {
        const x = th.car.x + th.ux * (th.ahead + fwd) + nx * s * out, z = th.car.z + th.uz * (th.ahead + fwd) + nz * s * out;
        candidates.push({ x, z });
      }
    }
    return candidates.find((c) => this.reachable(c, env)) ?? candidates[0];
  }
  reachable(to, env) {
    if (!env.free) return true;
    const d = Math.hypot(to.x - this.x, to.z - this.z), n = Math.max(1, Math.ceil(d / 0.35));
    for (let i = 1; i <= n; i++) if (!env.free(this.x + (to.x - this.x) * i / n, this.z + (to.z - this.z) * i / n, this.spec.half * 0.8)) return false;
    return true;
  }

  // The car does not brake for dogs: with the bumper a moment away the dog springs aside in one hop.
  spring(dt, env) {
    const car = env.car, v = car ? Math.hypot(car.vx, car.vz) : 0;
    this.hop = 0;
    if (!this.leap && v > 0.35) {
      const ux = car.vx / v, uz = car.vz / v, dx = this.x - car.x, dz = this.z - car.z, ahead = dx * ux + dz * uz, side = dx * -uz + dz * ux;
      const clear = 0.98 + this.spec.radius + this.spec.half * 0.5, room = 2.45 + this.spec.half;
      if (ahead > -room && ahead < room + v * 0.4 && Math.abs(side) < clear) {
        const near = side >= 0 ? 1 : -1, dist = (s) => clear + 0.35 - side * s, spot = (s) => ({ x: this.x - uz * s * dist(s), z: this.z + ux * s * dist(s) });
        const s = env.free && !env.free(spot(near).x, spot(near).z, this.spec.half * 0.8) && env.free(spot(-near).x, spot(-near).z, this.spec.half * 0.8) ? -near : near;
        this.leap = { t: 0, x: this.x, z: this.z, to: spot(s) };
        this.gait.stop(); this.speed = 0; this.act('bark');
      }
    }
    if (!this.leap) return;
    const l = this.leap, k = Math.min(1, (l.t += dt) / 0.3);
    this.x = l.x + (l.to.x - l.x) * k; this.z = l.z + (l.to.z - l.z) * k; this.hop = 0.55 * Math.sin(Math.PI * k);
    if (k >= 1) { this.leap = null; this.goal = null; this.task = 'flee'; this.taskTime = this.calm = 0; this.goal = { x: this.x, z: this.z }; this.gait.stop(); }
  }

  think(dt, env) {
    this.taskTime += dt; this.visitCool -= dt; this.barkCool -= dt;
    const p = env.player, pd = p ? Math.hypot(p.x - this.x, p.z - this.z) : 1e9, th = this.threat(env.car);
    this.playerDist = pd;
    if (th && this.task !== 'flee') { this.task = 'flee'; this.taskTime = 0; this.goal = this.escape(th, env); this.action = null; this.calm = 0; }
    if (this.task === 'flee') {
      if (th) { this.calm = 0; if (this.arrived(0.25) || this.taskTime > 1.2) { const g = this.escape(th, env); if (this.arrived(0.25)) this.goal = g; this.taskTime = 0; } }
      else this.calm += dt;
      this.want('stand', 2.6);
      const carNear = env.car && Math.hypot(env.car.x - this.home.x, env.car.z - this.home.z) < 4.2;
      if (this.calm > 2.5 && !carNear) { this.task = 'return'; this.taskTime = 0; this.goal = { x: this.home.x, z: this.home.z }; }
      return;
    }
    if (this.task === 'return') {
      this.want('stand', 1.3);
      if (this.arrived(0.07)) {
        this.goal = null;
        if (this.speed < 0.02 && Math.abs(wrapAngle(this.home.yaw - this.yaw)) < 0.05) { this.task = 'rest'; this.want(this.kind === 'big' ? 'lie' : 'lie'); this.wait = this.range([2, 5]); }
      } else this.goal = { x: this.home.x, z: this.home.z };
      return;
    }
    const near = p && p.onFoot && pd < this.spec.notice;
    this.alertFor = near ? this.alertFor + dt : Math.max(0, this.alertFor - dt * 2);
    if (this.kind === 'big') {
      // one eye first, then the head; after a while it has seen enough
      if (near && this.posture === 'sleep' && this.settled) {
        if (this.alertFor < 0.3 && !this.action) this.act('peek');
        if (this.alertFor > 1.4 && this.taskTime > 18) { this.action = null; this.want('lie'); this.taskTime = 0; this.wait = this.range([5, 9]); }
      }
      return;
    }
    if (this.task === 'visit') {
      const far = !near || pd > this.spec.notice;
      const tether = Math.hypot((p?.x ?? this.x) - this.home.x, (p?.z ?? this.z) - this.home.z);
      if (far || this.taskTime > 14) { this.task = 'return'; this.taskTime = 0; this.goal = { x: this.home.x, z: this.home.z }; this.visitCool = 25; return; }
      this.want('stand');
      // stops at arm's length, never further from home than its yard
      if (pd > 1.25) {
        const k = Math.min(1, 3.6 / Math.max(tether, 1e-3));
        const gx = this.home.x + (p.x - this.home.x) * k, gz = this.home.z + (p.z - this.home.z) * k;
        const bx = gx - p.x, bz = gz - p.z, bd = Math.hypot(bx, bz), stop = Math.max(0, 1.1 - bd) / Math.max(Math.hypot(this.x - p.x, this.z - p.z), 1e-3);
        const goal = { x: gx + (this.x - p.x) * stop, z: gz + (this.z - p.z) * stop };
        this.goal = this.reachable(goal, env) ? goal : null;
      } else { this.goal = null; if (!this.action && this.settled) { this.wait -= dt; if (this.wait < 0) { this.act(this.rnd() < 0.55 ? 'wag' : this.rnd() < 0.5 ? 'tilt' : 'pant'); this.wait = this.range([0.2, 1.4]); } } }
      return;
    }
    if (!near) return;
    if (this.posture !== 'sit' && this.posture !== 'stand') this.want('lie', 1.5);
    if (this.alertFor > 0.4 && !this.action && this.settled && this.rnd() < dt * 1.5) this.act('wag');
    if (this.alertFor > 2.2 && this.visitCool <= 0 && pd < 4.2 && pd > 1.6) {
      this.task = 'visit'; this.taskTime = 0; this.action = null; this.want('stand', 1.4);
      if (this.barkCool <= 0) { this.events.push('bark'); this.act('bark'); this.barkCool = 70; }
    }
  }
  arrived(tol) { return !this.goal || Math.hypot(this.goal.x - this.x, this.goal.z - this.z) < tol; }

  // -------------------------------------------------------- body
  move(dt, env) {
    const standing = this.posture === 'stand' && this.settled;
    let want = 0, turnTo = null;
    if (standing && this.goal && !this.arrived(this.task === 'return' ? 0.05 : 0.14)) {
      const dx = this.goal.x - this.x, dz = this.goal.z - this.z, d = Math.hypot(dx, dz);
      turnTo = Math.atan2(dx, dz);
      const g = GAITS[this.kind], run = this.task === 'flee' || d > 2.2;
      const name = run ? 'trot' : 'walk';
      if (this.gait.name !== name && this.gait.planted) this.gait.name = name;
      const err = Math.abs(wrapAngle(turnTo - this.yaw));
      want = Math.min(g[this.gait.name].v * (this.task === 'flee' ? 1.25 : 1), 0.12 + d * 1.6) * clamp(1 - (err - 0.3) / 1.0, 0, 1);
    } else if (standing && this.task === 'return' && !this.goal) turnTo = this.home.yaw;
    else if (standing && this.task === 'visit' && env.player) turnTo = Math.atan2(env.player.x - this.x, env.player.z - this.z);
    let rate = 0;
    if (turnTo !== null) { const err = wrapAngle(turnTo - this.yaw); if (Math.abs(err) > 0.02 && (want > 0 || Math.abs(err) > (this.task === 'visit' ? 0.6 : 0.04))) rate = clamp(err * 5, -this.spec.turn, this.spec.turn); }
    this.yawRate += (rate - this.yawRate) * smooth(12, dt);
    this.yaw = wrapAngle(this.yaw + this.yawRate * dt);
    this.speed += clamp(want - this.speed, -4 * dt, 2.5 * dt);
    if (this.speed > 1e-3) {
      let x = this.x + Math.sin(this.yaw) * this.speed * dt, z = this.z + Math.cos(this.yaw) * this.speed * dt;
      if (env.push) ({ x, z } = env.push(x, z, this.spec.half * 0.8));
      this.x = x; this.z = z;
    }
    this.walking = standing && (this.speed > 0.015 || Math.abs(this.yawRate) > 0.08 || (this.gait.feet !== null && !this.gait.atHome(this)));
    if (!this.walking) { this.gait.stop(); this.speed = standing ? this.speed : 0; if (!standing) this.yawRate = 0; }
  }

  basePose(dt) {
    if (this.walking || this.gait.feet) { /* postures wait until the paws are down */ } else if (!this.trans && this.queue.length) {
      const to = this.queue.shift(); this.trans = { from: this.posture, to, t: 0, dur: duration(this.kind, this.posture, to) };
      this.action = this.action?.name === 'bark' ? this.action : null;
    }
    if (!this.trans) return copyPose(this.poses[this.posture]);
    const tr = this.trans;
    tr.t += dt * (this.urgency ?? 1) / tr.dur;
    if (tr.t >= 1) { this.posture = tr.to; this.trans = null; this.wait = Math.max(this.wait, 0.6); return copyPose(this.poses[this.posture]); }
    const up = tr.to === 'stand' || tr.to === 'sit';
    return copyPose(transition(this.poses[tr.from], this.poses[tr.to], tr.t, up ? ['fl', 'fr', 'hl', 'hr'] : ['hl', 'hr', 'fr', 'fl']));
  }

  update(dt, env = {}) {
    dt = clamp(dt, 0, 0.1);
    this.clock += dt;
    const pet = env.pet && env.player?.onFoot && this.task !== 'flee' && !this.threat(env.car);
    this.petWeight += ((pet ? 1 : 0) - this.petWeight) * smooth(7, dt);
    if (pet) {
      this.action = null;
      this.speed = this.yawRate = 0;
      this.walking = false;
      this.gait.stop();
      this.wait = Math.max(1, this.wait);
    } else {
      this.spring(dt, env);
      if (!this.leap) this.think(dt, env);
      if (this.task === 'rest') this.idle(dt);
      this.move(dt, env);
    }
    const pose = this.basePose(dt);
    if (this.walking) this.gait.step(dt, this, this.speed, this.yawRate, pose);

    if (this.action) {
      const a = this.action; a.t += dt;
      if (a.name === 'scratch') { if (this.posture === 'sit' && !this.trans) scratch(this.sk, pose, a.t, a.dur, solve(this.sk, pose).x.head); }
      else ACTIONS[a.name].run(pose, a.t, a.dur, a.r);
      if (a.t >= a.dur) this.action = null;
    }
    const at = this.trans ? this.trans.to : this.posture;
    // breathing: slow and deep asleep, quicker on its feet
    const hz = at === 'sleep' ? 0.27 : this.walking ? 1.2 : 0.55;
    this.breath = (this.breath ?? this.rnd()) + dt * hz;
    const b = Math.sin(this.breath * Math.PI * 2);
    pose.puff += (at === 'sleep' ? 0.032 : 0.018) * (0.5 + 0.5 * b);
    pose.nk[0] += b * (at === 'sleep' ? 0.006 : 0.012);
    if ((this.blink -= dt) < 0) { if (this.blink < -0.16) this.blink = this.range([2, 6]); if (pose.lid < 0.5) pose.lid = 1; }
    // the dog is never quite still
    const s = this.clock;
    if (at !== 'sleep' && at !== 'chin') { pose.hd[2] += Math.sin(s * 0.47 + this.spec.half * 20) * 0.035; pose.hd[1] += Math.sin(s * 0.31) * 0.04; }
    if (this.task === 'visit') { pose.tail[0] += 0.35; pose.tail[1] += Math.sin(s * 14) * 0.6; pose.ear[0] += 0.2; pose.ear[1] += 0.2; }
    else if (this.kind === 'small' && this.alertFor > 0.5 && this.task === 'rest') { pose.tail[1] += Math.sin(s * 9) * 0.28; pose.ear[0] += 0.25; pose.ear[1] += 0.25; }
    this.look(dt, pose, env, at);
    if (this.petWeight > .005) {
      const w = this.petWeight;
      pose.tail[1] = lerp(pose.tail[1], Math.sin(s * 16) * .79, w);
      pose.tail[0] += .28 * w;
      pose.hd[2] += .16 * w * Math.sin(s * 4);
      pose.lid = Math.max(pose.lid, w * .85);
    }
    return pose;
  }

  // turn neck and head towards the player, within what a dog's neck does
  look(dt, pose, env, at) {
    const p = env.player;
    let w = 0, yaw = 0, pitch = 0;
    const busy = this.action && ['lookAround', 'yawn', 'shiftHead', 'scratch'].includes(this.action.name);
    if (p && p.onFoot && !busy && this.task !== 'flee' && this.playerDist < this.spec.notice && !(this.kind === 'big' && at === 'sleep')) {
      const s = solve(this.sk, pose), head = s.x.head, nose = s.x.headEnd;
      const c = Math.cos(this.yaw), sn = Math.sin(this.yaw), dx = p.x - this.x, dz = p.z - this.z;
      const t = v3(dx * c - dz * sn - head.x, (p.y ?? 1.55) - head.y, dx * sn + dz * c - head.z);
      const chest = s.q.chest, fwd = Math.atan2(2 * (chest.x * chest.z + chest.w * chest.y), 1 - 2 * (chest.x ** 2 + chest.y ** 2));
      const rel = wrapAngle(Math.atan2(t.x, t.z) - fwd);
      if (Math.abs(rel) < 2.3) {
        w = LOOK[at] ?? 0;
        const have = Math.atan2(nose.x - head.x, nose.z - head.z), target = fwd + clamp(rel, -1.35, 1.35);
        yaw = wrapAngle(target - have);
        pitch = clamp(Math.atan2(t.y, Math.hypot(t.x, t.z)) - Math.atan2(nose.y - head.y, Math.hypot(nose.x - head.x, nose.z - head.z)), -0.5, 0.75);
      }
    }
    this.lookW += (w - this.lookW) * smooth(3.5, dt);
    if (w > 0) { this.lookYaw += wrapAngle(yaw - this.lookYaw) * smooth(6, dt); this.lookPitch += (pitch - this.lookPitch) * smooth(6, dt); }
    const k = this.lookW;
    pose.nk[1] += this.lookYaw * 0.55 * k; pose.hd[1] += this.lookYaw * 0.45 * k;
    pose.nk[0] += this.lookPitch * 0.4 * k; pose.hd[0] += this.lookPitch * 0.6 * k;
  }

  // circles for the car and the walking player: {x, z, r}
  circles() {
    const s = Math.sin(this.yaw), c = Math.cos(this.yaw), h = this.spec.half;
    return [1, -1].map((k) => ({ x: this.x + s * h * k, z: this.z + c * h * k, r: this.spec.radius * 0.75 }));
  }
}

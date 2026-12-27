// Potrącony przechodzień: szmaciana lalka, leżenie, wstawanie, otrzepanie spodni, komentarz i powrót na miejsce.
// Nikt tu nie ginie: lot jest kreskówkowy, bez krwi i ran. Fizyka: gameplay/ragdoll.js.
import * as THREE from 'three/webgpu';
import {Ragdoll} from './gameplay/ragdoll.js';
import {Chain} from './locomotion.js';
import {rotateWorld} from './mission_actor.js';

const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), Q = () => new THREE.Quaternion();
const ease = t => { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); };
const BONE = {hip_l: 'thigh_l', hip_r: 'thigh_r', sh_l: 'upperarm_l', sh_r: 'upperarm_r', el_l: 'lowerarm_l', el_r: 'lowerarm_r', ha_l: 'hand_l', ha_r: 'hand_r', kn_l: 'calf_l', kn_r: 'calf_r', fo_l: 'foot_l', fo_r: 'foot_r'};
const HEAD = .13; // środek głowy nad kością „head”
const m4 = new THREE.Matrix4(), q1 = Q(), q2 = Q();
const basis = (left, up, front) => Q().setFromRotationMatrix(m4.makeBasis(left, up, front));
const setWorld = (bone, q) => { bone.quaternion.copy(bone.parent.getWorldQuaternion(q1).invert().multiply(q)); bone.updateWorldMatrix(false, true); };

export class Knockdown {
  // c: Character; env: {ground, push, water}; home() -> {x, z, yaw}; say(rodzaj) -> długość; sound(nazwa, siła, punkt)
  constructor(c, {env, home, say, sound, random}) {
    this.c = c; this.root = c.root; this.env = env; this.home = home; this.say = say; this.sound = sound; this.random = random;
    this.b = n => (this.bones ??= {})[n] ??= c.root.getObjectByName(n);
    this.all = []; c.root.getObjectByName('pelvis').traverse(o => { if (o.isBone) this.all.push(o); });
    this.saved = this.all.map(() => Q()); this.pelvis = this.b('pelvis'); this.phase = null; this.t = 0;
  }
  get flying() { return this.phase === 'fly' && this.t < .45; }
  get position() { return this.doll && this.phase !== 'back' && this.phase !== 'dust' && this.phase !== 'talk' ? this.doll.hips() : this.root.position; }

  hit(vx, vz) {
    const again = this.phase === 'fly' || this.phase === 'lie';
    if (!again || !this.doll) this.capture();
    this.doll.launch(vx, vz); this.phase = 'fly'; this.t = 0; this.heard = 0; this.shout = again ? -1 : .12; this.sound?.('hit_light', 1, this.root.position);
  }
  capture() {
    const {root, b} = this; root.updateWorldMatrix(true, false); this.c.live = 2; root.updateMatrixWorld(true);
    const pose = {}, up = V(0, 1, 0);
    for (const [k, n] of Object.entries(BONE)) pose[k] = b(n).getWorldPosition(V());
    const head = b('head'); this.headUp = up.clone().applyQuaternion(root.getWorldQuaternion(q1)); pose.head = head.getWorldPosition(V()).addScaledVector(this.headUp, HEAD);
    this.doll = new Ragdoll(pose, this.env, this.random);
    const f = this.axes(); this.q0 = {}; this.d0 = {}; for (const n of ['pelvis', 'spine_03', 'head', 'hand_l', 'hand_r', 'foot_l', 'foot_r', ...Object.values(BONE)]) this.q0[n] = b(n).getWorldQuaternion(Q());
    this.low0 = f.low.clone().invert(); this.high0 = f.high.clone().invert();
    const h = this.doll.hips(); this.off0 = this.pelvis.getWorldPosition(V()).sub(V(h.x, h.y, h.z));
    this.dirs(this.d0);
    this.yaw = root.rotation.y;
  }
  axes() {
    const p = this.doll.p, {up, front} = this.doll.frame(), u = V(up.x, up.y, up.z);
    const make = (a, b) => { const l = V(a.x - b.x, a.y - b.y, a.z - b.z); l.addScaledVector(u, -l.dot(u)).normalize(); return basis(l, u, V().crossVectors(l, u)); };
    return {low: make(p.hip_l, p.hip_r), high: make(p.sh_l, p.sh_r), front, up};
  }
  dirs(out) {
    const p = this.doll.p, d = (a, b) => V(p[b].x - p[a].x, p[b].y - p[a].y, p[b].z - p[a].z).normalize();
    for (const s of ['l', 'r']) { out['upperarm_' + s] = d('sh_' + s, 'el_' + s); out['lowerarm_' + s] = d('el_' + s, 'ha_' + s); out['thigh_' + s] = d('hip_' + s, 'kn_' + s); out['calf_' + s] = d('kn_' + s, 'fo_' + s); }
    out.head = V(p.head.x - (p.sh_l.x + p.sh_r.x) / 2, p.head.y - (p.sh_l.y + p.sh_r.y) / 2, p.head.z - (p.sh_l.z + p.sh_r.z) / 2).normalize();
    return out;
  }
  // kości postaci za punktami lalki
  pose() {
    const {doll, root, b} = this, h = doll.hips(), a = this.axes(), low = a.low.multiply(this.low0), high = a.high.multiply(this.high0), now = this.dirs({});
    root.position.set(h.x, h.y - .9, h.z); root.updateWorldMatrix(true, true);
    setWorld(this.pelvis, low.clone().multiply(this.q0.pelvis));
    this.pelvis.position.copy(this.pelvis.parent.worldToLocal(V(h.x, h.y, h.z).add(this.off0.clone().applyQuaternion(low)))); this.pelvis.updateWorldMatrix(false, true);
    setWorld(b('spine_03'), high.clone().multiply(this.q0.spine_03));
    const limb = (n, base) => { const turn = Q().setFromUnitVectors(this.d0[n].clone().applyQuaternion(base), now[n]).multiply(base); setWorld(b(n), turn.clone().multiply(this.q0[n])); return turn; };
    limb('head', high);
    for (const s of ['_l', '_r']) { const arm = limb('lowerarm' + s, limb('upperarm' + s, high)); setWorld(b('hand' + s), arm.multiply(this.q0['hand' + s])); const leg = limb('calf' + s, limb('thigh' + s, low)); setWorld(b('foot' + s), leg.multiply(this.q0['foot' + s])); }
  }
  // wstaje tam, gdzie leży: korzeń postaci przenosi się pod biodra, poza zostaje
  getUp() {
    const {root, pelvis, doll} = this, h = doll.hips(), {front, up} = doll.frame(), s = front.y > 0 ? -1 : 1;
    const wq = pelvis.getWorldQuaternion(Q()), wp = pelvis.getWorldPosition(V()), free = this.env.push(h.x, h.z, .34, h.y);
    this.yaw = Math.hypot(up.x, up.z) > .2 ? Math.atan2(up.x * s, up.z * s) : this.yaw;
    root.position.set(free.x, this.env.ground(free.x, free.z, h.y), free.z); root.rotation.set(0, this.yaw, 0); root.updateWorldMatrix(true, true);
    setWorld(pelvis, wq); pelvis.position.copy(pelvis.parent.worldToLocal(wp));
    this.all.forEach((o, i) => this.saved[i].copy(o.quaternion)); this.hip = pelvis.position.clone();
    this.c.mix.stopAllAction(); this.c.cur = null; this.c.clip('sit_bench'); this.stood = false;
  }
  arms(list) {
    this.chains ??= ['l', 'r'].map(s => new Chain(this.b('upperarm_' + s), this.b('lowerarm_' + s), this.b('hand_' + s)));
    const fwd = V(Math.sin(this.yaw), 0, Math.cos(this.yaw)), left = V(Math.cos(this.yaw), 0, -Math.sin(this.yaw));
    list.forEach((t, i) => { if (!t || t.w < .01) return; const c = this.chains[i]; c.a.updateWorldMatrix(true, true); c.read(); c.solve(c.C.clone().lerp(t.p, t.w), left.clone().multiplyScalar(i ? -.7 : .7).addScaledVector(fwd, -.6).add(V(0, -.25, 0)), .98); });
  }

  // zwraca false, gdy postać wróciła na swoje miejsce
  update(dt, look) {
    const {c, root, doll, env} = this; this.t += dt; c.live = 2;
    if (this.phase === 'fly') {
      if (this.shout > 0 && (this.shout -= dt) <= 0) this.say('krzyk');
      doll.update(dt); this.pose();
      for (const v of doll.hits.splice(0)) if (this.t - this.heard > .16) { this.heard = this.t; this.sound?.('thud', Math.min(1, v / 7), root.position); }
      if (doll.settled) this.next('lie');
    } else if (this.phase === 'lie') {
      doll.update(dt); this.pose(); if (this.t > .75) { this.getUp(); this.next('rise'); }
    } else if (this.phase === 'rise') {
      if (this.t > .7 && !this.stood) { this.stood = true; c.clip('idle', .75); }
      c.mix.update(dt); const k = ease(this.t / .95);
      this.all.forEach((o, i) => o.quaternion.copy(q2.copy(this.saved[i]).slerp(o.quaternion, k))); this.pelvis.position.lerpVectors(this.hip, this.pelvis.position.clone(), k);
      if (this.t > 1.55) this.next('dust');
    } else if (this.phase === 'dust') { // otrzepywanie ud na zmianę, plecy pochylone
      c.mix.update(dt); root.updateWorldMatrix(true, true); const w = ease(this.t / .3) * ease((2.1 - this.t) / .35), side = V(Math.cos(this.yaw), 0, -Math.sin(this.yaw)), fwd = V(Math.sin(this.yaw), 0, Math.cos(this.yaw));
      for (const n of ['spine_01', 'spine_02', 'spine_03']) rotateWorld(this.b(n), Q().setFromAxisAngle(side, .17 * w));
      this.arms(['l', 'r'].map((s, i) => { const u = (this.t * 2.6 + i * .5) % 1, hip = this.b('thigh_' + s).getWorldPosition(V()), knee = this.b('calf_' + s).getWorldPosition(V()); return {p: hip.lerp(knee, .12 + .72 * Math.min(1, u * 1.7)).addScaledVector(fwd, .13 + .09 * Math.max(0, u - .6)), w}; }));
      if (this.t > 2.1) { this.speech = this.say('komentarz') || 2; this.next('talk'); }
    } else if (this.phase === 'talk') { // wygraża w stronę auta
      if (look) { const d = Math.atan2(look.x - root.position.x, look.z - root.position.z) - this.yaw; this.yaw += Math.atan2(Math.sin(d), Math.cos(d)) * (1 - Math.exp(-dt * 5)); }
      root.rotation.y = this.yaw; c.clip('idle', .3); c.mix.update(dt); root.updateWorldMatrix(true, true);
      const w = ease(this.t / .35) * ease((this.speech + .3 - this.t) / .35), fwd = V(Math.sin(this.yaw), 0, Math.cos(this.yaw)), sh = this.b('upperarm_r').getWorldPosition(V());
      this.arms([null, {p: sh.addScaledVector(fwd, .30 + .05 * Math.sin(this.t * 17)).add(V(0, .24 + .05 * Math.sin(this.t * 17 + 1), 0)), w}]);
      if (this.t > this.speech + .4) this.next('back');
    } else if (this.phase === 'back') {
      const to = this.home(), dx = to.x - root.position.x, dz = to.z - root.position.z, d = Math.hypot(dx, dz), v = 1.35, want = d > .12 ? Math.atan2(dx, dz) : to.yaw;
      const e = Math.atan2(Math.sin(want - this.yaw), Math.cos(want - this.yaw)); this.yaw += e * (1 - Math.exp(-dt * 6)); root.rotation.y = this.yaw;
      if (d > .12) {
        const s = Math.min(d, v * dt * Math.max(.15, Math.cos(e))), x = root.position.x + dx / d * s, z = root.position.z + dz / d * s, p = this.ghost > 0 ? {x, z} : env.push(x, z, .3, root.position.y + .6);
        // kosz albo ławka na drodze: po chwili przepychania przechodzi przez przeszkodę
        this.ghost = (this.ghost || 0) - dt; this.jam = Math.hypot(p.x - root.position.x, p.z - root.position.z) < s * .5 ? (this.jam || 0) + dt : 0; if (this.jam > .5) { this.ghost = 1.6; this.jam = 0; }
        root.position.set(p.x, env.ground(p.x, p.z, root.position.y + .6), p.z); c.clip('walk', .25, v / (c.man.clips?.walk?.speed || 1.1));
      } else c.clip('idle', .25);
      c.mix.update(dt);
      if ((d <= .12 && Math.abs(e) < .1) || this.t > 60) { this.phase = null; return false; }
    }
    return true;
  }
  next(phase) { this.phase = phase; this.t = 0; }
}

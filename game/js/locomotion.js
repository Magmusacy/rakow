// Ruch postaci: mieszanie chodu, truchtu i sprintu w jednej fazie kroku, przejścia inercyjne, IK nóg (stopy trzymają
// się ziemi i nie ślizgają się), pochylanie, patrzenie w stronę kamery, dłonie na klamce, kierownicy i bramie.
// Czysta matematyka (i testy) w gameplay/ik.js.
import * as THREE from 'three/webgpu';
import {Foot, solveTwoBone, pelvisOffset, spring, inertialWeight, gait, inStance} from './gameplay/ik.js';

const V = () => new THREE.Vector3(), Q = () => new THREE.Quaternion();
const UP = new THREE.Vector3(0, 1, 0), IDENT = new THREE.Quaternion();
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), wrap = a => Math.atan2(Math.sin(a), Math.cos(a));
const LOCO = new Set(['idle', 'walk', 'jog', 'sprint', 'wade']);

const _p = V(), _a = V(), _b = V(), _c = V(), _d = V(), _e = V(), _q = Q(), _q2 = Q(), _q3 = Q(), _m = new THREE.Matrix4(), _m2 = new THREE.Matrix4();

// obrót kości o kwaternion w układzie świata
function rotateWorld(bone, q) {
  bone.parent.getWorldQuaternion(_q2);
  bone.quaternion.premultiply(_q3.copy(_q2).invert().multiply(q).multiply(_q2));
}
// obrót przenoszący (kierunek a, biegun p) na (kierunek b, biegun r)
function frameRotation(a, p, b, r, out) {
  const basis = (d, pole, m) => { const x = _d.copy(d).normalize(), y = _e.copy(pole).addScaledVector(x, -pole.dot(x)).normalize(); return m.makeBasis(x, y, _c.crossVectors(x, y)); };
  basis(a, p, _m); basis(b, r, _m2);
  return out.setFromRotationMatrix(_m2.multiply(_m.transpose()));
}

// dwukostny łańcuch: biodro-kolano-stopa albo bark-łokieć-dłoń
export class Chain {
  constructor(a, b, c) { this.a = a; this.b = b; this.c = c; this.A = V(); this.B = V(); this.C = V(); }
  read() { this.a.getWorldPosition(this.A); this.b.getWorldPosition(this.B); this.c.getWorldPosition(this.C); this.la = this.A.distanceTo(this.B); this.lb = this.B.distanceTo(this.C); }
  // przesuwa koniec do `target`; bend: kierunek zgięcia; zwraca false, gdy cel był poza zasięgiem
  solve(target, bend, stretch) {
    const r = solveTwoBone(this.A, target, this.la, this.lb, bend, stretch);
    const pole = V().subVectors(this.B, this.A), axis = V().subVectors(this.C, this.A).normalize();
    pole.addScaledVector(axis, -pole.dot(axis));
    if (pole.lengthSq() < 1e-6) pole.copy(bend);
    rotateWorld(this.a, frameRotation(V().subVectors(this.B, this.A), pole, V().subVectors(r.mid, this.A), _b.copy(r.pole), _q));
    this.b.getWorldPosition(this.B); this.c.getWorldPosition(this.C);
    rotateWorld(this.b, _q.setFromUnitVectors(_a.subVectors(this.C, this.B).normalize(), _b.subVectors(r.end, this.B).normalize()));
    return !r.clamped;
  }
}

export class Locomotor {
  // character: {root, mix, act, man}; lite: tylko stopy (przechodnie)
  constructor(character, world, {lite = false} = {}) {
    this.c = character; this.world = world; this.lite = lite;
    this.walkAt = world.walkAt || ((x, z, ref) => world.heightAt(x, z, ref));
    const root = character.root, bone = n => root.getObjectByName(n);
    this.bones = []; root.traverse(o => { if (o.isBone) this.bones.push(o); });
    this.pelvis = bone('pelvis'); this.spine = ['spine_01', 'spine_02', 'spine_03'].map(bone); this.neck = bone('neck_01'); this.head = bone('head');
    this.legs = ['l', 'r'].map((s, i) => ({chain: new Chain(bone('thigh_' + s), bone('calf_' + s), bone('foot_' + s)), ball: bone('ball_' + s), foot: new Foot(i), q: Q(), ankle: V(), heel: V(), toe: V()}));
    this.arms = lite ? [] : ['l', 'r'].map(s => ({chain: new Chain(bone('upperarm_' + s), bone('lowerarm_' + s), bone('hand_' + s)), w: 0, target: V(), side: s === 'l' ? 1 : -1}));
    this.ok = !!(this.pelvis && this.legs.every(l => l.chain.a && l.chain.b && l.chain.c && l.ball));
    this.raw = new Float32Array(this.bones.length * 4); this.rawP = V(); this.has = false;
    this.ikW = 0; this.phase = 0; this.t = 0;
    if (this.ok) this.soles();
  }

  // punkty podeszwy (pięta i palce) w układzie kości stopy, z postawy stojącej
  soles() {
    // klatka zerowa postawy stojącej nałożona ręcznie: mieszacz może akurat grać chód
    const {root, act} = this.c, keep = root.position.clone(), keepR = root.rotation.clone(), idle = (act.idle || act.walk).getClip();
    const saved = this.bones.map(b => [b.quaternion.clone(), b.position.clone()]);
    for (const t of idle.tracks) { const [name, prop] = t.name.split('.'), node = root.getObjectByName(name); if (node && (prop === 'quaternion' || prop === 'position')) node[prop].fromArray(t.values, 0); }
    root.position.set(0, 0, 0); root.quaternion.identity(); root.updateWorldMatrix(false, true);
    for (const l of this.legs) {
      const foot = l.chain.c, a = foot.getWorldPosition(V()), b = l.ball.getWorldPosition(V()), f = V().subVectors(b, a).setY(0).normalize();
      const inv = foot.matrixWorld.clone().invert(), s = root.scale.x;
      l.heelLocal = V().copy(a).addScaledVector(f, -.065 * s).setY(0).applyMatrix4(inv);
      l.toeLocal = V().copy(b).addScaledVector(f, .035 * s).setY(0).applyMatrix4(inv);
    }
    this.bones.forEach((b, i) => { b.quaternion.copy(saved[i][0]); b.position.copy(saved[i][1]); });
    root.position.copy(keep); root.rotation.copy(keepR);
  }

  // przed mixer.update: kości wracają do tego, co sam mieszacz ostatnio zapisał
  restore() {
    if (!this.has) return;
    this.bones.forEach((b, i) => b.quaternion.fromArray(this.raw, i * 4));
    this.pelvis.position.copy(this.rawP);
    this.has = false;
  }

  capture() {
    this.bones.forEach((b, i) => b.quaternion.toArray(this.raw, i * 4));
    this.rawP.copy(this.pelvis.position);
    this.has = true;
  }

  // IK nóg na aktualnej pozie. stance: [lewa, prawa]; rootY: poziom, na którym stoi animacja
  feet(dt, {stance, standing = false, yaw, rootY, ground, vx = 0, vz = 0, weight = 1, lift = 0, extra = 0}) {
    const planted = [];
    const fwd = _p.set(Math.sin(yaw), 0, Math.cos(yaw)).clone();
    for (let i = 0; i < 2; i++) {
      const l = this.legs[i], {chain} = l;
      chain.read(); chain.c.getWorldQuaternion(l.q); l.ankle.copy(chain.C);
      l.heel.copy(l.heelLocal).applyMatrix4(chain.c.matrixWorld).sub(chain.C);
      l.toe.copy(l.toeLocal).applyMatrix4(chain.c.matrixWorld).sub(chain.C);
      l.plan = l.foot.update({ankle: l.ankle, heel: l.heel, ball: l.toe, stance: stance[i], standing, yaw, rootY, dt, ground, vx, vz, lift, other: this.legs[1 - i].foot});
      if (l.foot.planted) planted.push(i);
      l.target = V().copy(l.ankle).lerp(l.plan.ankle, weight);
    }
    const delta = Math.min(this.legs[0].plan.ground, this.legs[1].plan.ground) - rootY;
    const need = pelvisOffset(this.legs.map(l => l.chain.A), this.legs.map(l => l.target), this.legs.map(l => l.chain.la + l.chain.lb), delta) * weight;
    this.drop ??= {x: need, v: 0};
    // w dół szybko (inaczej noga nie sięga), w górę łagodnie
    spring(this.drop, need, need < this.drop.x ? .035 : .1, dt);
    const dy = Math.min(this.drop.x, need + .02) + extra;
    if (Math.abs(dy) > 1e-5) { this.pelvis.getWorldPosition(_a); _a.y += dy; this.pelvis.position.copy(this.pelvis.parent.worldToLocal(_a)); }
    for (let i = 0; i < 2; i++) {
      const l = this.legs[i];
      l.chain.read();
      // kierunek kolana z animacji, lekko dociągnięty do przodu: kolana nie schodzą się do środka
      const mid = _a.addVectors(l.chain.A, l.chain.C).multiplyScalar(.5), bend = V().subVectors(l.chain.B, mid).addScaledVector(fwd, .06);
      l.chain.solve(l.target, bend);
      // stopa: obrót z animacji, poprawiony o nachylenie podłoża i zablokowany kierunek
      _q.setFromAxisAngle(UP, l.plan.yaw * weight).premultiply(_q2.copy(IDENT).slerp(_q3.copy(l.plan.q), weight));
      l.chain.c.parent.getWorldQuaternion(_q2);
      l.chain.c.quaternion.copy(_q2.invert().multiply(_q).multiply(l.q));
      l.chain.c.updateWorldMatrix(false, true);
    }
    return planted;
  }

  release() { for (const l of this.legs) l.foot.reset(); this.drop = null; }

  // ---------- przechodnie: po zwykłej animacji chodu tylko stopy
  walker(dt, {yaw, speed, ground, duty = .6}) {
    if (!this.ok) return;
    const a = this.c.cur; if (!a) return;
    this.c.root.updateWorldMatrix(false, true);
    const phase = (a.time / a.getClip().duration) % 1, moving = speed > .05;
    this.feet(dt, {stance: [0, 1].map(i => !moving || inStance(phase, i, duty)), standing: !moving, yaw, rootY: this.c.root.position.y, ground, vx: Math.sin(yaw) * speed, vz: Math.cos(yaw) * speed});
  }

  // ---------- gracz
  // s: stan PlayerSim; o: {dt, position, camYaw, attachedQuat, wheel: {node, q, angle, radius}, handle: Vector3, onStep}
  update(o) {
    const {s, dt} = o, {root, mix, act, man} = this.c, anim = s.anim || {};
    if (!this.ok || dt <= 0) return;
    this.t += dt;
    if (!this.init) {
      this.init = true; this.y = {x: o.position.y, v: 0}; this.yaw = s.yaw; this.speed = 0; this.vx = this.vz = 0; this.clipKey = null;
      this.lean = {f: {x: 0, v: 0}, s: {x: 0, v: 0}}; this.look = {x: 0, v: 0}; this.comp = {x: 0, v: 0}; this.armLag = {x: 0, v: 0}; this.tired = 0; this.stepT = 0; this.impact = 0;
      this.off = this.bones.map(() => Q()); this.offP = V(); this.out = this.bones.map(() => Q()); this.outP = V(); this.blend = null;
      this.clips = [['walk', 'walk'], ['run', 'jog'], ['sprint', 'sprint']].filter(([n]) => act[n]).map(([name]) => ({name, speed: man.clips[name].speed, duration: man.clips[name].duration, duty: man.clips[name].duty ?? .6}));
      for (const n in act) { act[n].stop(); }
    }

    const clip = anim.clip || 'idle';
    // miękkie lądowanie to samo ugięcie kolan, twarde ma jeszcze własny klip
    const loco = LOCO.has(clip) || (clip === 'land' && this.impact < 5.5);
    const key = loco ? 'loco' : clip;
    const moved = Math.hypot(o.position.x - (this.px ?? o.position.x), o.position.z - (this.pz ?? o.position.z));
    const teleport = moved > 1.5;
    this.px = o.position.x; this.pz = o.position.z;
    if (teleport) { this.release(); this.blend = null; this.y.x = o.position.y; this.yaw = s.yaw; }

    this.restore();
    if (key !== this.clipKey) {
      // nowa poza wchodzi od razu, a różnica względem poprzedniej gaśnie
      const dur = anim.blend === 0 || this.clipKey === null || teleport ? 0 : key === 'loco' ? .28 : Math.max(.18, anim.blend ?? .2);
      this.blend = dur ? {t: 0, dur, fresh: true} : null;
      for (const n in act) act[n].stop();
      if (!loco) {
        const names = o.clipNames(clip), n = names.find(k => act[k]);
        this.single = n ? act[n] : null; this.singleName = n;
        if (this.single) { const once = o.once.has(n); this.single.reset().setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat, once ? 1 : Infinity).setEffectiveWeight(1).play(); this.single.clampWhenFinished = once; }
      } else {
        for (const c of this.clips) act[c.name].reset().play();
        act.idle.reset().play();
      }
      this.clipKey = key;
    }

    // prędkość i faza kroku
    const speed = s.grounded && loco ? s.speed : 0;
    this.speed += (speed - this.speed) * (1 - Math.exp(-dt * 14));
    if (this.speed < .03 && !speed) this.speed = 0;
    let duty = 1;
    if (loco) {
      const g = gait(this.speed, this.clips);
      duty = g.duty;
      if (this.speed > 0) this.phase = (this.phase + this.speed * dt / g.stride) % 1;
      for (const c of this.clips) { const a = act[c.name]; a.timeScale = 0; a.time = this.phase * c.duration; a.setEffectiveWeight(g.weights[c.name]); }
      act.idle.timeScale = 1; act.idle.setEffectiveWeight(g.weights.idle);
      this.weights = g.weights;
    } else if (this.single) {
      const sp = man.clips?.[this.singleName]?.speed;
      this.single.timeScale = sp ? clamp(s.speed / sp, .35, 2.2) : anim.duration && o.once.has(this.singleName) ? this.single.getClip().duration / anim.duration : 1;
    }
    mix.update(dt);
    this.capture();

    // przejście inercyjne
    if (this.blend) {
      const b = this.blend;
      if (b.fresh) { this.bones.forEach((bone, i) => this.off[i].copy(this.out[i]).multiply(_q.copy(bone.quaternion).invert())); this.offP.copy(this.outP).sub(this.pelvis.position); b.fresh = false; }
      else b.t += dt;
      const k = inertialWeight(b.t, b.dur);
      this.bones.forEach((bone, i) => bone.quaternion.premultiply(_q.copy(IDENT).slerp(this.off[i], k)));
      this.pelvis.position.addScaledVector(this.offP, k);
      if (b.t >= b.dur) this.blend = null;
    }
    this.bones.forEach((bone, i) => this.out[i].copy(bone.quaternion));
    this.outP.copy(this.pelvis.position);

    // korzeń: wysokość i obrót wygładzone (stopnie, krawężniki, gwałtowne zwroty)
    const attached = !!(s.attached ?? s.seated), seq = !!s.action;
    const prevYaw = this.yaw;
    if (attached || seq || teleport) { this.yaw = s.yaw; this.y.x = o.position.y; this.y.v = 0; }
    else {
      this.yaw = wrap(this.yaw + wrap(s.yaw - this.yaw) * (1 - Math.exp(-dt * (this.speed > .3 ? 11 : 9))));
      if (s.grounded) { const top = o.position.y + clamp(this.walkAt(o.position.x, o.position.z, o.position.y + .4) - this.world.heightAt(o.position.x, o.position.z, o.position.y + .4), 0, .3); spring(this.y, top, .06, dt); this.y.x = clamp(this.y.x, top - .3, top + .3); }
      else { this.y.x = o.position.y; this.y.v = 0; }
    }
    const yawRate = wrap(this.yaw - prevYaw) / dt;
    root.position.set(o.position.x, this.y.x, o.position.z);
    root.rotation.set(0, this.yaw, 0);
    if (attached && o.attachedQuat) root.quaternion.copy(o.attachedQuat);
    root.updateWorldMatrix(true, true);

    const fx = Math.sin(this.yaw), fz = Math.cos(this.yaw), free = !attached && !seq;
    // pochylenie w przyspieszeniu i w zakrętach
    const vx = fx * this.speed, vz = fz * this.speed, ax = (vx - this.vx) / dt, az = (vz - this.vz) / dt;
    this.vx = vx; this.vz = vz;
    const along = ax * fx + az * fz;
    spring(this.lean.f, free && s.grounded ? clamp(along * .016, -.11, .14) : 0, .11, dt);
    spring(this.lean.s, free && s.grounded ? clamp(yawRate * this.speed * .022, -.17, .17) : 0, .13, dt);
    if (loco) {
      for (const [bone, k] of [[this.pelvis, .5], [this.spine[0], .5]]) {
        rotateWorld(bone, _q.setFromAxisAngle(_a.set(fz, 0, -fx), this.lean.f.x * k));
        rotateWorld(bone, _q.setFromAxisAngle(_a.set(fx, 0, fz), -this.lean.s.x * k));
        bone.updateWorldMatrix(false, true);
      }
    }

    // ugięcie po lądowaniu
    spring(this.comp, 0, .085, dt);
    let petWeight = 0, depth = 0;
    if (this.pet) {
      const gesture = this.pet, h = gesture.point();
      gesture.t += dt;
      const distance = Math.hypot(h.x - o.position.x, h.z - o.position.z);
      if (!free || !s.grounded || teleport || gesture.t >= 2.6 || distance > 1.28 || gesture.dog.brain.task === 'flee') this.pet = null;
      else {
        if (s.speed > .55) gesture.t = Math.max(gesture.t, 2.16);
        const u = clamp(Math.min(gesture.t, 2.6 - gesture.t) / .48, 0, 1);
        petWeight = u * u * (3 - 2 * u);
        depth = clamp(.83 - (h.y - o.position.y), .13, .47);
        gesture.target = h.addScaledVector(V().set(fx, 0, fz), -.065 + .068 * Math.sin(gesture.t * 9));
        gesture.weight = petWeight;
      }
    }
    s.petting = petWeight;
    const squat = clamp(this.comp.x, -.34, .03) - depth * petWeight;

    // nogi
    const water = s.inWater ? this.world.waterAt?.(o.position.x, o.position.z) : null;
    const wantIK = !attached && s.grounded && !s.swimming && (loco || clip === 'land' || clip === 'open_door' || clip === 'close_door');
    this.ikW += ((wantIK ? 1 : 0) - this.ikW) * (1 - Math.exp(-dt * (wantIK ? 18 : 12)));
    if (this.ikW > .02) {
      const ref = o.position.y + .4, ground = (x, z) => { const h = this.walkAt(x, z, ref); return Number.isFinite(h) ? h : o.position.y; };
      const stance = [0, 1].map(i => !loco || this.speed < .05 || inStance(this.phase, i, duty));
      const depth = water ? Math.max(0, water.h - o.position.y) : 0;
      const planted = this.feet(dt, {stance, standing: this.speed < .05, yaw: this.yaw, rootY: this.y.x, ground, vx, vz, weight: this.ikW, lift: Math.min(.14, depth * .35) * Math.min(1, this.speed), extra: squat});
      this.stepT += dt;
      if (planted.length && loco && this.speed > .4 && this.stepT > .16) { this.stepT = 0; o.onStep?.(); }
    } else {
      if (this.legs[0].foot.locked || this.drop) this.release();
      if (squat < -.001 && !attached) { this.pelvis.getWorldPosition(_a); _a.y += squat; this.pelvis.position.copy(this.pelvis.parent.worldToLocal(_a)); }
    }

    // tułów i głowa: oddech, spojrzenie za kamerą, bezwładne ręce
    this.tired += ((this.speed > 4.5 ? 1 : 0) - this.tired) * (1 - Math.exp(-dt * (this.speed > 4.5 ? .25 : .12)));
    this.breath = (this.breath || 0) + dt * (1.5 + this.tired * 1.8);
    if (petWeight) for (const bone of this.spine) {
      rotateWorld(bone, _q.setFromAxisAngle(_a.set(fz, 0, -fx), .39 * petWeight));
      bone.updateWorldMatrix(false, true);
    }
    const chest = this.spine[1];
    if (chest && !attached) rotateWorld(chest, _q.setFromAxisAngle(_a.set(Math.cos(this.yaw), 0, -Math.sin(this.yaw)), Math.sin(this.breath * 2) * (.006 + .018 * this.tired)));
    let look = 0;
    if (!this.pet && free && loco && o.camYaw !== undefined && this.speed < 4.5) { const d = wrap(o.camYaw - this.yaw); if (Math.abs(d) < 2.3) look = clamp(d, -1.05, 1.05) * (this.speed > 2.2 ? .5 : 1); }
    spring(this.look, look, .16, dt);
    if (Math.abs(this.look.x) > .002) for (const [bone, k] of [[this.spine[2], .14], [this.neck, .3], [this.head, .42]]) if (bone) { rotateWorld(bone, _q.setFromAxisAngle(UP, this.look.x * k)); bone.updateWorldMatrix(false, true); }
    spring(this.armLag, free ? clamp(-yawRate * .05, -.22, .22) : 0, .1, dt);
    if (Math.abs(this.armLag.x) > .003) for (const arm of this.arms) rotateWorld(arm.chain.a, _q.setFromAxisAngle(UP, this.armLag.x));

    this.hands(o);
  }

  // Lądowanie: ugięcie kolan proporcjonalne do prędkości uderzenia.
  land(speed) { this.impact = speed; if (this.comp) this.comp.v -= Math.min(7, speed) * .55; }

  // Sięgnięcie ręką do punktu (brama): trwa `time` sekund.
  touch(point, time = .9) { this.reach = {p: V().copy(point), t: 0, time}; }

  hands(o) {
    const {s, dt} = o, anim = s.anim || {}, targets = [null, null], fwd = _p.set(Math.sin(this.yaw), 0, Math.cos(this.yaw)).clone(), right = V().set(-fwd.z, 0, fwd.x);
    // ręka po tej stronie, po której jest cel
    const pick = p => (_a.copy(p).sub(this.c.root.position).dot(right) > 0 ? 1 : 0);
    if (this.pet) targets[1] = {p: this.pet.target, w: this.pet.weight,
      bend: right.clone().multiplyScalar(.7).addScaledVector(fwd, -.65).addScaledVector(UP, -.3)};
    if (o.wheel && anim.clip === 'sit_drive' && s.seated) {
      const w = o.wheel; w.node.updateWorldMatrix(true, false);
      // kąt dłoni idzie za kierownicą do pewnej granicy, potem ręce się nie krzyżują
      const turn = clamp(w.angle, -.9, .9);
      for (let i = 0; i < 2; i++) {
        const side = i ? -1 : 1, a = side * 1.21 + turn - w.angle; // w układzie obróconej kierownicy
        const p = V().copy(w.up).multiplyScalar(Math.cos(a) * w.radius).addScaledVector(w.left, Math.sin(a) * w.radius).applyMatrix4(w.node.matrixWorld);
        targets[i] = {p: p.addScaledVector(fwd, -.067), w: 1, grip: true, bend: V().set(0, -1, 0).addScaledVector(right, -side * .6).addScaledVector(fwd, -.3)};
      }
    } else if (o.handle && (anim.clip === 'open_door' || anim.clip === 'close_door')) {
      const k = anim.phase || 0, w = anim.clip === 'open_door' ? Math.min(1, k * 2.4) * (1 - Math.max(0, k - .8) * 2) : Math.sin(Math.PI * Math.min(1, k * 1.15));
      const i = pick(o.handle);
      targets[i] = {p: o.handle, w: clamp(w, 0, 1), bend: V().set(0, -1, 0).addScaledVector(right, (i ? 1 : -1) * .5).addScaledVector(fwd, -.4)};
    }
    if (this.reach) {
      const r = this.reach; r.t += dt;
      if (r.t >= r.time || this.speed > 1.8 || s.action || s.seated) this.reach = null;
      else { const i = pick(r.p); targets[i] ||= {p: r.p, w: Math.sin(Math.PI * r.t / r.time) ** .7, bend: V().set(0, -1, 0).addScaledVector(right, (i ? 1 : -1) * .5).addScaledVector(fwd, -.4)}; }
    }
    // kierownica jest dalej, niż zakłada klip siedzenia: tułów pochyla się tyle, ile brakuje rękom
    let need = 0;
    for (let i = 0; i < 2; i++) if (targets[i]?.grip) { const {chain} = this.arms[i]; chain.a.updateWorldMatrix(true, true); chain.read(); need = Math.max(need, (chain.A.distanceTo(targets[i].p) - (chain.la + chain.lb) * .95) / .4); }
    this.reachLean ??= {x: 0, v: 0};
    spring(this.reachLean, clamp(need, 0, .42), .09, dt);
    if (this.reachLean.x > .005) {
      const axis = V().set(Math.cos(this.yaw), 0, -Math.sin(this.yaw));
      for (const [bone, k] of [[this.spine[0], .6], [this.spine[1], .4], [this.neck, -.8]]) { rotateWorld(bone, _q.setFromAxisAngle(axis, this.reachLean.x * k)); bone.updateWorldMatrix(false, true); }
    }
    for (let i = 0; i < 2; i++) {
      const arm = this.arms[i], t = targets[i];
      if (t) { arm.target.copy(t.p); arm.bend = t.bend; }
      arm.w += ((t ? t.w : 0) - arm.w) * (1 - Math.exp(-dt * 14));
      if (arm.w < .01 || !arm.bend) continue;
      arm.chain.a.updateWorldMatrix(true, true); arm.chain.read();
      // do celu dalej niż ręka nie sięgamy wcale zamiast celować wyprostowaną w pustkę
      const reach = arm.chain.la + arm.chain.lb, far = arm.chain.A.distanceTo(arm.target);
      const w = arm.w * clamp((reach * 1.75 - far) / (reach * .4), 0, 1);
      if (w > .01) arm.chain.solve(_a.copy(arm.chain.C).lerp(arm.target, w).clone(), arm.bend, .98);
    }
  }
}

// Nawierzchnie (chodniki, bruk, jezdnie) leżą nad gruntem, którym liczy się fizyka, miejscami o kilkanaście cm.
// Stopy stają na tym, co widać: wyższe z heightAt i siatki nawierzchni, o ile różnica jest mała jak krawężnik.
const PAVED = /^(asphalt|asphalt_worn|concrete_ground|sett|paving|paving_slabs|cobble|g_track|concrete)_\d+$/;
export function surfaceProbe(world) {
  const meshes = [], v = V();
  world.scene.updateMatrixWorld();
  world.scene.traverse(o => { if (o.isMesh && PAVED.test(o.name)) { o.geometry.computeBoundingBox(); meshes.push({o, box: o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld), cells: null}); } });
  // trójkąty kafla w kratkach 2 m, budowane przy pierwszym wejściu na kafel
  const build = m => {
    const g = m.o.geometry, p = g.attributes.position, ix = g.index, n = ix ? ix.count : p.count, pts = new Float32Array(p.count * 3);
    for (let i = 0; i < p.count; i++) v.fromBufferAttribute(p, i).applyMatrix4(m.o.matrixWorld).toArray(pts, i * 3);
    m.cells = new Map();
    for (let t = 0; t < n; t += 3) {
      const a = [0, 1, 2].map(k => (ix ? ix.getX(t + k) : t + k) * 3), xs = a.map(i => pts[i]), zs = a.map(i => pts[i + 2]);
      const tri = [pts[a[0]], pts[a[0] + 1], pts[a[0] + 2], pts[a[1]], pts[a[1] + 1], pts[a[1] + 2], pts[a[2]], pts[a[2] + 1], pts[a[2] + 2]];
      for (let i = Math.floor(Math.min(...xs) / 2); i <= Math.floor(Math.max(...xs) / 2); i++) for (let k = Math.floor(Math.min(...zs) / 2); k <= Math.floor(Math.max(...zs) / 2); k++) { const key = i * 4096 + k; (m.cells.get(key) || m.cells.set(key, []).get(key)).push(tri); }
    }
  };
  return (x, z, ref) => {
    const h = world.heightAt(x, z, ref);
    let top = h;
    for (const m of meshes) {
      const b = m.box;
      if (x < b.min.x || x > b.max.x || z < b.min.z || z > b.max.z || b.min.y > h + .3 || b.max.y < h) continue;
      if (!m.cells) build(m);
      for (const t of m.cells.get(Math.floor(x / 2) * 4096 + Math.floor(z / 2)) || []) {
        const d = (t[5] - t[8]) * (t[0] - t[6]) + (t[6] - t[3]) * (t[2] - t[8]);
        if (Math.abs(d) < 1e-8) continue;
        const u = ((t[5] - t[8]) * (x - t[6]) + (t[6] - t[3]) * (z - t[8])) / d, w = ((t[8] - t[2]) * (x - t[6]) + (t[0] - t[6]) * (z - t[8])) / d;
        if (u < -1e-4 || w < -1e-4 || u + w > 1.0001) continue;
        const y = u * t[1] + w * t[4] + (1 - u - w) * t[7];
        if (y > top && y < h + .3) top = y;
      }
    }
    return top;
  };
}

// Wymiary kierownicy w jej własnym układzie (przy kołach na wprost): oś obrotu to lokalne Z.
export function wheelGrip(node, car) {
  const box = new THREE.Box3(), v = V();
  node.updateWorldMatrix(true, true);
  const inv = node.matrixWorld.clone().invert();
  node.traverse(m => { const p = m.geometry?.attributes.position; if (!p) return; const to = inv.clone().multiply(m.matrixWorld); for (let i = 0; i < p.count; i++) box.expandByPoint(v.fromBufferAttribute(p, i).applyMatrix4(to)); });
  if (box.isEmpty()) return null;
  const size = box.getSize(V()), q = node.getWorldQuaternion(Q()).invert();
  const up = V().set(0, 1, 0).applyQuaternion(car.getWorldQuaternion(Q())).applyQuaternion(q).setZ(0).normalize();
  const left = V().set(1, 0, 0).applyQuaternion(car.getWorldQuaternion(Q())).applyQuaternion(q).setZ(0).normalize();
  const sgn = Math.sign(V().set(0, 0, 1).cross(up).dot(left)) || 1;
  return {node, up, left, sgn, radius: Math.max(size.x, size.y) / 2 * .91, angle: 0};
}

// Zewnętrzna klamka drzwi kierowcy w układzie węzła drzwi (liczona przy zamkniętych drzwiach).
export function doorHandle(door, car) {
  const box = new THREE.Box3().setFromObject(door), inv = car.matrixWorld.clone().invert();
  if (box.isEmpty()) return null;
  box.applyMatrix4(inv);
  const world = V().set(box.max.x - .04, .93, box.min.z + .16).applyMatrix4(car.matrixWorld);
  return door.worldToLocal(world);
}

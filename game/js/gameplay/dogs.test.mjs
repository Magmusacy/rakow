import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { len, sub, v3 } from './physics.js';
import { makeSkeleton, solve, transition, restOnGround, LEGS, RADII } from './dog_pose.js';
import { ACTIONS, Gait, GAITS } from './dog_anim.js';
import { DogBrain, route } from './dog_brain.js';

// bind-pose joint positions straight from the shipped model
function rests() {
  const b = readFileSync(new URL('../../assets/dogs.glb', import.meta.url)), j = JSON.parse(b.subarray(20, 20 + b.readUInt32LE(12)).toString());
  const out = {};
  const walk = (i, at, into) => {
    const n = j.nodes[i];
    if (n.mesh !== undefined) return;
    const t = n.translation || [0, 0, 0], p = at.map((v, k) => v + t[k]);
    into[n.name.replace(/_\d+$/, '')] = v3(...p);
    for (const c of n.children || []) walk(c, p, into);
  };
  for (const i of j.scenes[0].nodes) { const n = j.nodes[i]; if (n.name.startsWith('dog_')) { out[n.name] = {}; for (const c of n.children) walk(c, [0, 0, 0], out[n.name]); out[n.name].root ??= v3(); } }
  return out;
}
const R = rests(), SK = { small: makeSkeleton(R.dog_small), big: makeSkeleton(R.dog_big) };
const brain = (kind, seed = 5, start) => new DogBrain(kind, SK[kind], { x: 0, z: 0, yaw: 0 }, seed, start);
const world = (b, p) => { const s = Math.sin(b.yaw), c = Math.cos(b.yaw); return v3(b.x + p.x * c + p.z * s, p.y, b.z - p.x * s + p.z * c); };
const bones = [['thighL', 'shinL'], ['shinL', 'metaL'], ['metaR', 'footR'], ['humL', 'foreL'], ['foreR', 'pastR'], ['neck1', 'neck2'], ['chest', 'neck1'], ['tail1', 'tail2']];

test('the rest pose of each skeleton solves back onto itself', () => {
  for (const [kind, sk] of Object.entries(SK)) {
    const b = brain(kind), pose = b.poses.stand;
    pose.nk = [0, 0, 0]; pose.tail = [0, 0, 0];
    const s = solve(sk, pose);
    for (const n of ['hips', 'head', 'headEnd', 'foreL', 'pawL', 'shinR', 'footR', 'tail4']) assert.ok(len(sub(s.x[n], sk.rest[n])) < 0.004, `${kind} ${n} ${len(sub(s.x[n], sk.rest[n]))}`);
  }
});

test('every posture: paws reach their marks, bones keep their length, nothing sinks into the ground', () => {
  for (const kind of ['small', 'big']) {
    const b = brain(kind), sk = SK[kind];
    for (const [name, pose] of Object.entries(b.poses)) {
      const s = restOnGround(sk, pose);
      for (const leg of LEGS) assert.ok(s.miss[leg] < 0.02, `${kind} ${name} ${leg} misses by ${s.miss[leg].toFixed(3)}`);
      for (const [a, c] of bones) assert.ok(Math.abs(len(sub(s.x[a], s.x[c])) - len(sub(sk.rest[a], sk.rest[c]))) < 1e-6, `${kind} ${name} ${a}-${c}`);
      for (const n of Object.keys(RADII)) assert.ok(s.x[n].y > -0.012, `${kind} ${name} ${n} at ${s.x[n].y.toFixed(3)}`);
    }
  }
});

test('transitions and idle actions stay continuous and above ground', () => {
  for (const kind of ['small', 'big']) {
    const sk = SK[kind], poses = brain(kind).poses, names = Object.keys(poses);
    for (const a of names) for (const c of names) {
      if (route(kind, a, c).length !== 1) continue;
      let prev = null;
      for (let i = 0; i <= 90; i++) {
        const s = restOnGround(sk, transition(poses[a], poses[c], i / 90));
        for (const n of ['head', 'foreL', 'foreR', 'shinL', 'shinR', 'pawL', 'pawR', 'footL', 'footR', 'chest', 'hips']) {
          assert.ok(s.x[n].y > -0.02, `${kind} ${a}>${c} ${n} under ground ${s.x[n].y.toFixed(3)}`);
          if (prev) assert.ok(len(sub(s.x[n], prev[n])) < 0.075 * (kind === 'big' ? 1.6 : 1), `${kind} ${a}>${c} ${n} jumps ${len(sub(s.x[n], prev[n])).toFixed(3)} at ${i}`);
        }
        prev = s.x;
      }
    }
  }
});

test('each posture can be reached from every other', () => {
  for (const kind of ['small', 'big']) for (const a of Object.keys(brain(kind).poses)) for (const c of Object.keys(brain(kind).poses)) assert.ok(a === c || route(kind, a, c).length, `${kind} ${a}>${c}`);
});

test('actions finish where they started', () => {
  const b = brain('small');
  for (const [name, a] of Object.entries(ACTIONS)) {
    const p = structuredClone(b.poses.lie);
    a.run(p, a.dur, a.dur, 0.7);
    for (const k of ['nk', 'hd', 'tail']) p[k].forEach((v, i) => assert.ok(Math.abs(v - b.poses.lie[k][i]) < 0.03, `${name} ${k}`));
    assert.ok(Math.abs(p.jaw - b.poses.lie.jaw) < 0.02, name);
  }
});

test('walking and trotting plant the paws: a paw on the ground does not slide', () => {
  for (const kind of ['small', 'big']) for (const name of ['walk', 'trot']) {
    const sk = SK[kind], gait = new Gait(sk, kind), v = GAITS[kind][name].v, root = { x: 0, z: 0, yaw: 0.4 }, dt = 1 / 60;
    gait.name = name;
    const planted = {}; let slid = 0, steps = 0, worst = 0;
    for (let i = 0; i < 300; i++) {
      root.yaw += 0.4 * dt; root.x += Math.sin(root.yaw) * v * dt; root.z += Math.cos(root.yaw) * v * dt;
      const pose = gait.step(dt, root, v, 0.4, structuredClone(brain(kind).poses.stand));
      const s = solve(sk, pose);
      for (const leg of LEGS) {
        const paw = { fl: 'pawL', fr: 'pawR', hl: 'footL', hr: 'footR' }[leg];
        if (i > 60) worst = Math.max(worst, s.miss[leg]);
        if (gait.feet[leg].air) { if (planted[leg]) { steps++; delete planted[leg]; } continue; }
        const at = world(root, s.x[paw]);
        if (planted[leg] && i > 60) slid = Math.max(slid, Math.hypot(at.x - planted[leg].x, at.z - planted[leg].z));
        planted[leg] ??= at;
      }
    }
    assert.ok(steps > 8, `${kind} ${name} takes steps`);
    assert.ok(worst < 0.035, `${kind} ${name} leg out of reach ${worst.toFixed(3)}`);
    assert.ok(slid < 0.04, `${kind} ${name} slides ${slid.toFixed(3)}`);
  }
});

test('a resting dog keeps doing things and the two are not in step', () => {
  const seen = (kind, seed) => { const b = brain(kind, seed), log = []; let last = ''; for (let i = 0; i < 60 * 240; i++) { b.update(1 / 30, {}); const k = b.posture + ':' + (b.action?.name ?? ''); if (k !== last) log.push(k); last = k; } return { b, log }; };
  const small = seen('small', 3), big = seen('big', 9);
  for (const k of ['chin:', 'profile:', 'sit:scratch', 'lie:wag'].slice(0, 3)) assert.ok(small.log.some((l) => l.startsWith(k)), 'small ' + k);
  assert.ok(big.log.filter((l) => l.startsWith('sleep')).length > 10);
  assert.ok(Math.hypot(small.b.x, small.b.z) < 0.01, 'stays put without a reason to move');
});

test('the small dog notices the player, comes over, stays at arm length and goes back', () => {
  const b = brain('small'); let closest = 9;
  const player = { x: 0.5, z: 3, y: 1.6, onFoot: true };
  for (let i = 0; i < 30 * 12; i++) { b.update(1 / 30, { player }); closest = Math.min(closest, Math.hypot(b.x - player.x, b.z - player.z)); }
  assert.equal(b.task, 'visit');
  assert.ok(closest < 1.5 && closest > 0.8, `closest ${closest}`);
  for (let i = 0; i < 30 * 25; i++) b.update(1 / 30, { player: { x: 40, z: 40, onFoot: true } });
  assert.ok(Math.hypot(b.x, b.z) < 0.15, `home again ${b.x} ${b.z}`);
  assert.equal(b.task, 'rest');
});

test('the big dog raises its head for a close player and settles again', () => {
  const b = brain('big'); let woke = false;
  for (let i = 0; i < 30 * 30; i++) { b.taskTime = Math.max(b.taskTime, i < 2 ? 30 : 0); b.update(1 / 30, { player: { x: 1, z: 2.2, y: 1.6, onFoot: true } }); if (b.posture === 'lie') woke = true; }
  assert.ok(woke);
  for (let i = 0; i < 30 * 200; i++) b.update(1 / 30, {});
  assert.equal(b.task, 'rest');
  assert.ok(Math.hypot(b.x, b.z) < 0.01);
});

test('dogs in the way of the car get up, clear its path and come back; the car never touches them', () => {
  for (const kind of ['small', 'big']) for (const offset of [0, 0.5, -0.5]) for (const speed of [1.5, 3]) {
    const b = brain(kind, 11), car = { x: offset, z: -12, vx: 0, vz: speed };
    let closest = 9;
    for (let i = 0; i < 30 * 16; i++) {
      car.z += speed / 30;
      b.update(1 / 30, { car });
      const dx = Math.abs(b.x - car.x), dz = Math.abs(b.z - car.z);
      closest = Math.min(closest, Math.hypot(Math.max(0, dx - 0.89), Math.max(0, dz - 2.27)));
    }
    assert.ok(closest > 0.15, `${kind} offset ${offset} speed ${speed}: ${closest.toFixed(2)}`);
    for (let i = 0; i < 30 * 40; i++) b.update(1 / 30, { car: { x: 60, z: 60, vx: 0, vz: 0 } });
    assert.ok(Math.hypot(b.x, b.z) < 0.2, `${kind} returns ${b.x.toFixed(2)} ${b.z.toFixed(2)}`);
  }
});

test('a fast car does not brake for dogs: they spring aside in time, wherever they lie', () => {
  for (const kind of ['small', 'big']) for (const offset of [0, 0.4, -0.7, 0.9]) for (const speed of [6, 14, 25]) {
    const b = brain(kind, 5), car = { x: offset, z: -40, vx: 0, vz: speed };
    let closest = 9, jump = 0, step = 0, px = b.x, pz = b.z;
    for (let i = 0; i < 60 * 80 / speed; i++) {
      car.z += speed / 60;
      b.update(1 / 60, { car });
      step = Math.max(step, Math.hypot(b.x - px, b.z - pz)); px = b.x; pz = b.z;
      closest = Math.min(closest, Math.hypot(Math.max(0, Math.abs(b.x - car.x) - 0.89), Math.max(0, Math.abs(b.z - car.z) - 2.27)));
      jump = Math.max(jump, b.hop);
    }
    assert.ok(closest > 0.1, `${kind} offset ${offset} speed ${speed}: ${closest.toFixed(2)}`);
    assert.ok(step < 0.25, `teleport ${step}`);
  }
});

test('both dogs stay for petting, wag and resume normal behaviour', () => {
  for (const kind of ['small','big']) {
    const dog = brain(kind), env = {player:{x:.8,y:1.55,z:0,onFoot:true}, pet:true};
    const tail = [];
    for (let i=0;i<100;i++) tail.push(dog.update(1/60,env).tail[1]);
    assert.ok(Math.max(...tail) - Math.min(...tail) > 1);
    assert.ok(dog.petWeight > .99 && dog.speed === 0);
    env.pet = false;
    for (let i=0;i<60;i++) dog.update(1/60,env);
    assert.ok(dog.petWeight < .01);
  }
});

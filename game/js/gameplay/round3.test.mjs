import test from 'node:test';
import assert from 'node:assert/strict';
import { Gameplay } from './index.js';
import { CarSim } from './car.js';
import { Colliders } from './collide.js';
import { BINDINGS } from './input.js';
import { CameraRig } from './camera.js';
import { STEP, wrapAngle, rotate } from './physics.js';

const flat = (over = {}) => ({ heightAt: () => 0, surfaceAt: () => 1, waterAt: () => null, ...over });
const fakeInput = () => {
  const held = new Set(), queue = new Set();
  const look = { x: 0, y: 0 };
  return {
    look,
    held: (a) => held.has(a), pressed: (a) => queue.has(a),
    set: (...a) => { held.clear(); a.forEach((x) => held.add(x)); },
    tap: (a) => queue.add(a),
    axes: () => {
      const k = (a) => (held.has(a) ? 1 : 0);
      return { moveX: k('right') - k('left'), moveY: k('forward') - k('back'), throttle: k('forward'), brake: k('back'), steer: k('right') - k('left') };
    },
    update() {}, endFrame() { queue.clear(); }, consumeLook: () => ({ x: 0, y: 0 }), consumeWheel: () => 0,
  };
};
const fakeCamera = () => {
  const vec = () => ({ x: 0, y: 0, z: 0, set(x, y, z) { this.x = x; this.y = y; this.z = z; } });
  return { position: vec(), up: vec(), fov: 60, near: 0.1, lookAt() {}, updateProjectionMatrix() {} };
};
const make = ({ world = flat(), list = [], spawn = { x: 4, z: 0, heading: 0, car: { x: 0, z: 0, heading: 0 } } } = {}) => {
  const input = fakeInput();
  const game = new Gameplay({ world, colliders: new Colliders(list), input, camera: fakeCamera(), spawn });
  const events = [];
  for (const n of ['edge', 'water', 'stuck', 'yield', 'gate', 'reset']) game.on(n, (e) => events.push({ n, ...e }));
  return { game, input, events };
};
const run = (game, seconds, each, fps = 60) => {
  for (let i = 0; i < Math.round(seconds * fps); i++) { game.update(1 / fps); each?.(i / fps); }
};
const drive = (game) => { game.player.sitNow(); run(game, 0.3); };
const launch = (game, kmh, gear = 3) => {
  const h = game.car.state.heading;
  game.car.v = { x: (Math.sin(h) * kmh) / 3.6, y: 0, z: (Math.cos(h) * kmh) / 3.6 };
  game.car.gear = gear;
};


// Data coords are x,n with z = -n.
const box = (x0, z0, x1, z1, h1) => ({ t: 'poly', p: [[x0, -z0], [x1, -z0], [x1, -z1], [x0, -z1]], h0: 0, h1 });
const gap = (p, x0, z0, x1, z1, h1) => Math.hypot(Math.max(x0 - p.x, 0, p.x - x1), Math.max(p.y - h1, 0), Math.max(z0 - p.z, 0, p.z - z1));
const rig = (list) => {
  const colliders = new Colliders(list);
  return { colliders, camera: new CameraRig(fakeCamera(), flat(), colliders) };
};
const walker = (x = 0, z = 0) => ({ player: { state: { position: { x, y: 0, z }, yaw: 0 } } });
const settle = (camera, target, mode = 'foot', seconds = 2, each) => {
  for (let i = 0; i < seconds * 60; i++) { camera.update(1 / 60, mode, target, fakeInput()); each?.(); }
};
const sees = (colliders, camera, p) => {
  const a = camera.position, d = { x: p.x - a.x, y: p.y - a.y, z: p.z - a.z }, l = Math.hypot(d.x, d.y, d.z);
  return colliders.raycast(a.x, a.y, a.z, d.x, d.y, d.z, l) >= l - 0.3;
};

test('spherecast stops a radius short of walls, and never starts stuck', () => {
  const c = new Colliders([box(-2, -3, 2, -2, 3)]);
  const d = c.spherecast(0, 1.5, 0, 0, 0, -1, 6, 0.25);
  assert.ok(d > 1.6 && d <= 1.76, `d ${d}`);
  // Grazing past a corner that a thin ray would miss.
  assert.ok(c.spherecast(2.15, 1.5, 0, 0, 0, -1, 6, 0.25) < 2.1);
  assert.ok(c.spherecast(0, 1.5, -1.9, 0, 0, -1, 6, 0.25) < 0.2);
});

test('camera: keeps 0.25 m off a wall behind the player and still sees them', () => {
  const { camera, colliders } = rig([box(-4, -2.4, 4, -1.4, 6)]);
  camera.setYaw(0); // camera sits towards -z, into the wall
  settle(camera, walker());
  assert.ok(gap(camera.position, -4, -2.4, 4, -1.4, 6) >= 0.22, JSON.stringify(camera.position));
  assert.ok(sees(colliders, camera, { x: 0, y: 1.4, z: 0 }));
});

test('camera: looks over wheelie bins instead of sitting beside them', () => {
  const bins = [{ t: 'cyl', c: [0, 3], r: 0.38, h0: 0, h1: 1.1 }, { t: 'cyl', c: [-0.8, 3], r: 0.38, h0: 0, h1: 1.1 }];
  const { camera } = rig(bins);
  camera.setYaw(0); camera.pitch = -0.1;
  settle(camera, walker());
  const p = camera.position;
  for (const [x, z] of [[0, -3], [-0.8, -3]]) {
    const flatGap = Math.hypot(p.x - x, p.z - z) - 0.38;
    assert.ok(flatGap > 0.9 || p.y > 1.45, `camera beside a bin: ${flatGap.toFixed(2)} m, height ${p.y.toFixed(2)}`);
  }
});

test('camera: a low wall between camera and car is cleared', () => {
  const { camera, colliders } = rig([box(-4, -3.4, 4, -3, 2.1)]);
  const car = new CarSim(flat(), new Colliders([]));
  car.reset(0, 0, 0);
  settle(camera, { car }, 'car', 3);
  assert.ok(sees(colliders, camera, { x: 0, y: 0.8, z: -0.5 }), JSON.stringify(camera.position));
});

test('camera: pulls in at once, returns slowly, holds still when nothing moves', () => {
  const { camera, colliders } = rig([]);
  const p = walker();
  camera.setYaw(0);
  settle(camera, p);
  const far = camera.distance;
  colliders.setDynamic('w', box(-4, -2.4, 4, -1.4, 6));
  camera.update(1 / 60, 'foot', p, fakeInput());
  assert.ok(camera.position.z > -1.25, `still behind the wall: ${camera.position.z}`);
  settle(camera, p);
  let last = { ...camera.position }, most = 0;
  settle(camera, p, 'foot', 2, () => {
    most = Math.max(most, Math.hypot(camera.position.x - last.x, camera.position.y - last.y, camera.position.z - last.z));
    last = { ...camera.position };
  });
  assert.ok(most < 0.01, `jitter ${most}`);
  colliders.setDynamic('w', null);
  const near = camera.distance;
  camera.update(1 / 60, 'foot', p, fakeInput());
  assert.ok(camera.distance < near + 0.2, `snapped back out: ${near} -> ${camera.distance}`);
  settle(camera, p, 'foot', 3);
  assert.ok(camera.distance > far - 0.2, `never returned: ${camera.distance}`);
});

test('camera: getting into the car never puts the lens against the body', () => {
  const { game } = make({ spawn: { x: 2.2, z: -0.5, heading: -Math.PI / 2, car: { x: 0, z: 0, heading: 0 } } });
  game.camera.setYaw(0); // behind the car, as in the critic's shot
  run(game, 0.5);
  assert.ok(game.player.startEnter());
  let worst = Infinity;
  run(game, 3, () => {
    if (game.mode !== 'enter') return;
    const p = game.camera.position, c = game.car.state.position;
    worst = Math.min(worst, Math.hypot(Math.max(Math.abs(p.x - c.x) - 0.92, 0), Math.max(p.y - c.y - 1.55, 0), Math.max(Math.abs(p.z - c.z) - 2.3, 0)));
  });
  assert.ok(worst > 0.35, `camera ${worst.toFixed(2)} m from the car`);
});

test('E opens the gate ahead while the car is rolling', () => {
  const world = flat({ gates: [{ id: 'g', x: 0, z: 9, axis: [1, 0], openAngle: Math.PI / 2, width: 3.4 }] });
  const { game, input } = make({ world, spawn: { x: 4, z: 0, heading: 0, car: { x: 0, z: -2, heading: 0 } } });
  drive(game);
  launch(game, 15, 1);
  run(game, 0.1);
  assert.ok(Math.abs(game.car.state.speed) > 2, `speed ${game.car.state.speed}`);
  input.tap('use');
  run(game, 0.1);
  assert.equal(game.gates.list[0].target, 1);
  assert.equal(game.mode, 'car');
});

test('running into a wall settles into idle, sliding along it keeps moving', () => {
  const { game, input } = make({ list: [box(-10, 3, 10, 4, 3)], spawn: { x: 0, z: 0, heading: 0, car: { x: 20, z: 0, heading: 0 } } });
  game.camera.setYaw(0);
  input.set('forward', 'sprint');
  run(game, 2);
  const s = game.player.state;
  assert.equal(s.anim.clip, 'idle', `clip ${s.anim.clip} speed ${s.speed}`);
  assert.ok(s.speed < 0.15);
  let flips = 0, last = s.anim.clip;
  run(game, 1, () => { if (s.anim.clip !== last) flips++; last = s.anim.clip; });
  assert.equal(flips, 0);
  game.camera.setYaw(0.8); // now glancing
  run(game, 1);
  assert.notEqual(s.anim.clip, 'idle');
});

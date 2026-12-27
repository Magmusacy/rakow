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


test('looking up keeps the camera out of the head and tilts the view instead', () => {
  for (const pitch of [-0.5, -0.8, -1.25]) {
    const { camera } = rig([]);
    let target = null;
    camera.camera.lookAt = (x, y, z) => { target = { x, y, z }; };
    camera.setYaw(0); camera.pitch = pitch;
    settle(camera, walker());
    const p = camera.position, head = { x: 0, y: 1.55, z: 0 };
    assert.ok(Math.hypot(p.x - head.x, p.y - head.y, p.z - head.z) >= 1.2, `pitch ${pitch}: ${camera.distance}`);
    assert.ok(p.y >= 0.27, `under ground ${p.y}`);
    assert.ok(!camera.hideDriver);
    const el = Math.atan2(target.y - p.y, Math.hypot(target.x - p.x, target.z - p.z));
    assert.ok(Math.abs(el + pitch) < 0.12, `pitch ${pitch}: looking ${el}`);
  }
});

test('E at speed brakes to a stop and gets out', () => {
  for (const kmh of [30, -12]) {
    const { game, input } = make();
    drive(game);
    launch(game, kmh, kmh < 0 ? -1 : 2);
    run(game, 0.1);
    input.tap('use');
    run(game, 0.1);
    assert.match(game.prompt, /Zatrzymuję/);
    run(game, 7);
    assert.equal(game.mode, 'foot', `${kmh} km/h: ${game.mode}, speed ${game.car.state.speed}`);
  }
});

test('gas cancels the stop, also when it was held while pressing E', () => {
  const { game, input } = make();
  drive(game);
  launch(game, 40, 2);
  input.set('forward');
  run(game, 0.1);
  input.tap('use');
  run(game, 0.5);
  assert.match(game.prompt, /Zatrzymuję/);
  input.set();
  run(game, 0.2);
  input.set('forward');
  run(game, 0.2);
  assert.doesNotMatch(game.prompt, /Zatrzymuję/);
  run(game, 2);
  assert.equal(game.mode, 'car');
});

test('first drive hints show once, one after another', () => {
  const { game, input } = make();
  const seen = [];
  drive(game);
  run(game, 14, () => { if (game.prompt && seen.at(-1) !== game.prompt) seen.push(game.prompt); });
  assert.deepEqual(seen.filter((p) => !p.startsWith('E —')), ['W — gaz, S — hamulec, A/D — skręt', 'Tab — mapa']);
  input.tap('use'); run(game, 6);
  assert.equal(game.mode, 'foot');
  game.player.sitNow(); run(game, 1);
  assert.doesNotMatch(game.prompt, /gaz/);
});

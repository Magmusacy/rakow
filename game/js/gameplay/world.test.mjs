import test from 'node:test';
import assert from 'node:assert/strict';
import { Colliders } from './collide.js';
import { Gameplay } from './index.js';
import { Gates } from './gates.js';
import { STEP } from './physics.js';

const flat = (over = {}) => ({ heightAt: () => 0, surfaceAt: () => 1, waterAt: () => null, ...over });
const fakeInput = () => {
  const held = new Set(), queue = new Set();
  return {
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
const run = (game, seconds, fps = 60) => {
  for (let i = 0; i < Math.round(seconds * fps); i++) game.update(1 / fps);
};

test('spatial hash handles 15000 items quickly', () => {
  let seed = 11;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const list = [];
  for (let i = 0; i < 15000; i++) {
    const x = rnd() * 1800 - 900, n = rnd() * 1800 - 900;
    list.push(i % 2 ? { t: 'cyl', c: [x, n], r: 0.3, h0: 0, h1: 5 } : { t: 'poly', p: [[x, n], [x + 8, n], [x + 8, n + 6], [x, n + 6]], h0: 0, h1: 6 });
  }
  let t = performance.now();
  const c = new Colliders(list);
  const build = performance.now() - t;
  t = performance.now();
  for (let i = 0; i < 2000; i++) {
    const x = rnd() * 1800 - 900, z = rnd() * 1800 - 900;
    c.resolveCircle(x, z, 0.3, 0.3, 1.8);
    c.resolveObb({ x, z, heading: rnd() * 6 }, 2.27, 0.89, 0.3, 1.4);
    c.raycast(x, 1.5, z, rnd() - 0.5, 0, rnd() - 0.5, 8);
  }
  const each = (performance.now() - t) / 2000;
  console.log(`build ${build.toFixed(0)} ms, query set ${(each * 1000).toFixed(1)} us`);
  assert.ok(build < 1000 && each < 0.3);
});

test('raycast, setDynamic and coordinate flip', () => {
  const c = new Colliders([{ t: 'poly', p: [[-1, 10], [1, 10], [1, 11], [-1, 11]], h0: 0, h1: 3 }]);
  assert.ok(Math.abs(c.raycast(0, 1, 0, 0, 0, -1, 50) - 10) < 1e-6); // n = 10 is z = -10
  assert.equal(c.raycast(0, 1, 0, 0, 0, 1, 50), 50);
  assert.equal(c.raycast(0, 5, 0, 0, 0, -1, 50), 50);
  assert.ok(c.raycast(0, 5, 0, 0, -0.2, -1, 50) < 11); // through the roof
  c.setDynamic('x', { t: 'cyl', c: [0, 5], r: 1, h0: 0, h1: 2 });
  assert.ok(Math.abs(c.raycast(0, 1, 0, 0, 0, -1, 50) - 4) < 1e-6);
  c.setDynamic('x', null);
  assert.ok(c.raycast(0, 1, 0, 0, 0, -1, 50) > 9);
});

test('gate: E on foot, opens by itself for the car', () => {
  const input = fakeInput();
  const gate = { id: 'p10', x: 0, z: 10, axis: Math.PI / 2, openAngle: 1.75 };
  const game = new Gameplay({ world: flat({ gates: [gate] }), colliders: new Colliders([]), input, camera: fakeCamera(), spawn: { x: 0, z: 8, car: { x: 0, z: -2, heading: 0 } } });
  const seen = [];
  game.on('gate', (e) => seen.push(e.action));
  run(game, 0.5);
  assert.match(game.prompt, /bramę/);
  input.tap('use');
  run(game, 3);
  assert.equal(gate.t, 1);
  input.tap('use');
  run(game, 3);
  assert.equal(gate.t, 0);
  assert.deepEqual(seen, ['open', 'close']);

  // It opens by itself for the car, which drives through without touching it.
  game.player.sitNow();
  run(game, 0.2);
  input.set('forward');
  run(game, 5);
  assert.equal(gate.target, 1);
  assert.ok(game.car.state.position.z > 14, `drove through, z ${game.car.state.position.z}`);
});

test('gate opens for a car pressed against it at any angle, forwards or in reverse', () => {
  for (const reverse of [false, true]) for (const angle of [0, 0.4, -0.4, 0.75, -0.75]) for (const openAngle of [1.65, -1.65]) {
    const input = fakeInput();
    const gate = { id: 'g', x: 0, z: 0, axis: Math.PI / 2, width: 3.9, openAngle };
    const game = new Gameplay({ world: flat({ gates: [gate] }), colliders: new Colliders([]), input, camera: fakeCamera(),
      spawn: { x: 40, z: 40, car: { x: -Math.sin(angle) * 6, z: -Math.cos(angle) * 6, heading: angle + (reverse ? Math.PI : 0) } } });
    game.player.sitNow();
    run(game, 0.3);
    input.set(reverse ? 'back' : 'forward');
    run(game, 1.6);
    input.set();
    run(game, 6);
    assert.equal(gate.t, 1, `reverse ${reverse}, angle ${angle}, swing ${openAngle}`);
  }
});

test('full loop: enter, drive, exit, events and audio state, any frame rate', () => {
  for (const fps of [30, 60, 144]) {
    const input = fakeInput();
    const game = new Gameplay({ world: flat(), colliders: [], input, camera: fakeCamera(), spawn: { x: 2, z: 0, heading: 0, car: { x: 0, z: 0, heading: 0 } } });
    const events = {};
    for (const name of ['door', 'step', 'jump', 'land', 'horn', 'engine', 'mode']) game.on(name, () => (events[name] = (events[name] ?? 0) + 1));
    input.tap('jump');
    run(game, 1.5, fps);
    assert.ok(events.jump === 1 && events.land === 1, `jump at ${fps}`);
    input.tap('use');
    run(game, 8, fps);
    assert.equal(game.mode, 'car');
    input.set('forward');
    run(game, 4, fps);
    assert.ok(game.audioState.engine.rpm > 900 && game.audioState.speed > 5);
    assert.ok(Math.abs(game.player.state.position.z - game.car.state.position.z) < 0.5);
    input.set('back');
    run(game, 1.3, fps);
    input.set('jump');
    run(game, 3, fps);
    input.tap('use');
    run(game, 4, fps);
    assert.equal(game.mode, 'foot', `exit at ${fps}, speed ${game.car.state.speed}`);
    assert.ok(events.door >= 4 && events.engine === 2);
    const cam = game.camera.position;
    assert.ok(Number.isFinite(cam.x + cam.y + cam.z) && cam.y > 0.2);
  }
});

test('camera stays in front of walls and above ground', () => {
  const input = fakeInput();
  const wall = { t: 'seg', a: [-5, 1], b: [5, 1], r: 0.2, h0: 0, h1: 4 }; // z = -1, behind the player
  const game = new Gameplay({ world: flat(), colliders: [wall], input, camera: fakeCamera(), spawn: { x: 0, z: 0, car: { x: 20, z: 0, heading: 0 } } });
  run(game, 1);
  assert.ok(game.camera.position.z > -0.8, `z ${game.camera.position.z}`);
  input.consumeLook = () => ({ x: 0, y: -60 });
  run(game, 1);
  assert.ok(game.camera.position.y >= 0.27, `y ${game.camera.position.y}`);
});

test('gate opens away from a car standing in the swing of its leaves', () => {
  const make = () => new Gates([{ id: 'g', x: 0, z: 0, axis: Math.PI / 2, width: 4 }]);
  const run = (blockers) => { const g = make(); g.toggle(g.list[0], true); for (let i = 0; i < 240; i++) g.update(1 / 60, blockers); return g.list[0]; };
  const free = run([]);
  assert.equal(free.t, 1);
  const side = Math.sign(free.leaves[0].hinge[1] - make().leafSegment(free.leaves[0], free.leaves[0].angle)[1][1]);
  for (const s of [1, -1]) assert.equal(run([[-0.6, 1.4 * s, 0.9], [0.6, 1.4 * s, 0.9]]).t, 1, `car on side ${s}`);
  assert.ok(side !== 0);
});

test('gate jammed half way by an arriving car backs off and opens the other way', () => {
  for (const s of [1, -1]) {
    const g = new Gates([{ id: 'g', x: 0, z: 0, axis: Math.PI / 2, width: 4 }]), car = [[-0.6, 1.2 * s, 0.9], [0.6, 1.2 * s, 0.9]];
    g.toggle(g.list[0], true);
    for (let i = 0; i < 40; i++) g.update(1 / 60, []);
    for (let i = 0; i < 480; i++) g.update(1 / 60, car);
    assert.equal(g.list[0].t, 1, `car on side ${s}`);
  }
});

test('switching vehicles keeps parked cars solid and respects the checkout lock', () => {
  const input = fakeInput(), g = new Gameplay({world: flat(), input, camera: fakeCamera()});
  const audi = g.car, van = g.addVehicle('van', {x: 12, z: 0, heading: 0});
  g.player.reset(13.6, .6, 0);
  g.carLock = 'Najpierw zapłać';
  input.tap('use'); run(g, .1);
  assert.equal(g.car, audi);
  g.carLock = null;
  input.tap('use'); run(g, 5);
  assert.equal(g.car, van);
  assert.equal(g.mode, 'car');
  assert.equal(g.colliders.byId.has('yard:van'), false);
  assert.equal(g.colliders.byId.has('yard:audi'), true);
  input.set('forward'); run(g, 1);
  input.set(); input.tap('use'); run(g, 5);
  assert.equal(g.mode, 'foot');
  g.player.reset(4.5, -.75, 0);
  input.tap('use'); run(g, 5);
  assert.equal(g.car, audi);
  assert.equal(g.colliders.byId.has('yard:audi'), false);
  const p = van.state.position;
  assert.ok(g.colliders.query(p.x,p.z,p.x,p.z).some(it => it.id === 'yard:van'));
});

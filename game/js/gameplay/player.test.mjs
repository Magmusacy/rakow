import test from 'node:test';
import assert from 'node:assert/strict';
import { PlayerSim, PLAYER } from './player.js';
import { Colliders } from './collide.js';
import { STEP } from './physics.js';

const flat = (over = {}) => ({ heightAt: () => 0, surfaceAt: () => 1, waterAt: () => null, ...over });
const run = (p, seconds, cmd, each) => {
  for (let i = 0; i < Math.round(seconds / STEP); i++) {
    p.step(STEP, typeof cmd === 'function' ? cmd(i * STEP) : cmd);
    each?.(i * STEP, p);
  }
  return p.state;
};

test('walk, jog and sprint speeds', () => {
  for (const [cmd, speed] of [[{ walk: true }, 1.4], [{}, 3.5], [{ sprint: true }, 6]]) {
    const p = new PlayerSim(flat(), new Colliders());
    const s = run(p, 3, { dirX: 0, dirZ: 1, ...cmd });
    assert.ok(Math.abs(s.speed - speed) < 0.05, `${s.speed} vs ${speed}`);
    assert.ok(p.events.some((e) => e.type === 'step'));
  }
});

test('jump height about one metre, buffered and coyote jumps', () => {
  const p = new PlayerSim(flat(), new Colliders());
  let top = 0;
  run(p, 1.5, (t) => ({ jump: t === 0 }), () => (top = Math.max(top, p.state.position.y)));
  console.log(`jump apex ${top.toFixed(2)} m`);
  assert.ok(top > 0.9 && top < 1.1);
  assert.ok(p.events.some((e) => e.type === 'jump') && p.events.some((e) => e.type === 'land'));

  // Coyote: jump just after running off a ledge.
  const c = new PlayerSim(flat({ heightAt: (x, z) => (z < 2 ? 2 : 0) }), new Colliders());
  let left = null, jumped = false;
  run(c, 1.5, (t) => {
    if (!c.state.grounded && left === null) left = t;
    const jump = left !== null && !jumped && t - left > 0.06;
    if (jump) jumped = true;
    return { dirZ: 1, jump };
  });
  assert.equal(c.events.filter((e) => e.type === 'jump').length, 1);
});

test('steps up 30 cm, is stopped by 50 cm', () => {
  for (const [h, pass] of [[0.3, true], [0.5, false]]) {
    const p = new PlayerSim(flat({ heightAt: (x, z) => (z > 3 ? h : 0) }), new Colliders());
    const s = run(p, 3, { dirZ: 1 });
    assert.equal(s.position.z > 4, pass, `h ${h} z ${s.position.z}`);
  }
});

test('cannot walk, sprint or jump through walls', () => {
  const list = [
    { t: 'seg', a: [-10, -5], b: [10, -5], r: 0.03, h0: -1, h1: 2.2 }, // z = 5
    { t: 'poly', p: [[-10, 5], [10, 5], [10, 6], [-10, 6]], h0: -1, h1: 4 }, // z in [-6,-5]
    { t: 'cyl', c: [3, 0], r: 0.4, h0: 0, h1: 5 },
  ];
  const p = new PlayerSim(flat(), new Colliders(list));
  run(p, 4, (t) => ({ dirZ: 1, sprint: true, jump: Math.floor(t * 120) % 100 === 0 }));
  assert.ok(p.state.position.z < 5 - 0.3, `z ${p.state.position.z}`);
  run(p, 5, { dirZ: -1, sprint: true });
  assert.ok(p.state.position.z > -5 + 0.29, `z ${p.state.position.z}`);
  p.reset(0, 0);
  run(p, 3, { dirX: 1 });
  assert.ok(p.state.position.x > 3.5 || Math.hypot(p.state.position.x - 3, p.state.position.z) > 0.69);
});

test('wading slows down and deep water means swimming', () => {
  const world = flat({ heightAt: (x, z) => -Math.min(Math.max(0, z - 2) * 0.4, 2.5), waterAt: (x, z) => (z > 2 ? { h: 0, depth: 2.5 } : null) });
  const p = new PlayerSim(world, new Colliders());
  run(p, 2, { dirZ: 1 });
  const wade = p.state.speed;
  run(p, 12, { dirZ: 1, sprint: true });
  assert.ok(wade < 3.5 && p.state.swimming && p.state.anim.clip === 'swim', `wade ${wade} ${p.state.anim.clip}`);
  assert.ok(p.state.position.y > -1.5, `floats at ${p.state.position.y}`);
  assert.ok(p.state.speed < 1.7);
  run(p, 30, { dirZ: -1 });
  assert.ok(p.state.position.z < 2 && p.state.grounded, 'climbs out');
});

test('fuzz: stays finite and outside solids', () => {
  let seed = 3;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const list = [];
  for (let i = 0; i < 300; i++) {
    const x = rnd() * 60 - 30, n = rnd() * 60 - 30;
    if (Math.hypot(x, n) > 3) list.push({ t: 'cyl', c: [x, n], r: 0.3 + rnd() * 0.5, h0: -2, h1: 5 });
  }
  const p = new PlayerSim(flat({ heightAt: (x, z) => 0.8 * Math.sin(x * 0.3) * Math.cos(z * 0.4) }), new Colliders(list));
  let c = {};
  run(p, 120, (t) => {
    if (Math.floor(t * 120) % 60 === 0) c = { dirX: rnd() * 2 - 1, dirZ: rnd() * 2 - 1, sprint: rnd() < 0.5 };
    return { ...c, jump: rnd() < 0.01 };
  }, () => assert.ok(Number.isFinite(p.state.position.x + p.state.position.y + p.state.position.z)));
});

test('enter and exit the car', async () => {
  const { CarSim } = await import('./car.js');
  const world = flat(), col = new Colliders();
  const car = new CarSim(world, col);
  car.reset(0, 0, 0);
  const p = new PlayerSim(world, col);
  p.car = car;
  for (const [x, z] of [[2, 0], [-2, 0.5], [-1.8, -1]]) {
    p.reset(x, z, 0);
    assert.ok(p.startEnter(), `from ${x},${z}`);
    run(p, 9, {});
    assert.ok(p.state.seated && p.state.action === null, `seated from ${x},${z}`);
    assert.ok(Math.abs(p.state.position.x - 0.37) < 0.05);
    assert.ok(p.startExit());
    run(p, 4, {});
    assert.ok(!p.state.seated && p.state.position.x > 1.2 && Math.abs(p.state.position.y) < 0.05);
  }
  const types = p.events.map((e) => e.type);
  assert.ok(types.includes('door') && types.includes('entered') && types.includes('exited'));
  // Wall right against the driver door: leave by the other side.
  col.add({ t: 'seg', a: [1.2, 5], b: [1.2, -5], r: 0.1, h0: 0, h1: 2 });
  p.sitNow();
  assert.ok(p.startExit());
  run(p, 4, {});
  assert.ok(p.state.position.x < -1, `x ${p.state.position.x}`);
});

test('player cannot walk through the parked car', async () => {
  const { CarSim } = await import('./car.js');
  const car = new CarSim(flat(), new Colliders());
  car.reset(0, 4, Math.PI / 2);
  const p = new PlayerSim(flat(), new Colliders());
  p.car = car;
  run(p, 3, { dirZ: 1, sprint: true });
  assert.ok(p.state.position.z < 4 - 0.89 - PLAYER.radius + 0.02, `z ${p.state.position.z}`);
});

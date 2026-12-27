import test from 'node:test';
import assert from 'node:assert/strict';
import { Gameplay } from './index.js';
import { CarSim } from './car.js';
import { Colliders } from './collide.js';
import { BINDINGS } from './input.js';
import { SEAT } from './player.js';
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

test('camera: on-foot yaw does not leak into the car views', () => {
  const { game, input } = make({ spawn: { x: 1.4, z: -0.3, heading: 0, car: { x: 0, z: 0, heading: 0 } } });
  game.camera.setYaw(1.6);
  run(game, 0.5);
  input.tap('use');
  run(game, 9);
  assert.equal(game.mode, 'car');
  assert.ok(Math.abs(game.camera.carYaw) < 0.01, `carYaw ${game.camera.carYaw}`);
  for (const view of ['close', 'hood', 'interior']) {
    game.camera.carYaw = 1.2;
    input.tap('camera');
    run(game, 0.1);
    assert.equal(game.camera.view, view);
    if (view !== 'close') assert.ok(Math.abs(game.camera.carYaw) < 0.01, `${view} carYaw ${game.camera.carYaw}`);
  }
});

// Door hinge of car.glb (car local x, z); the leaf reaches about 1.2 m back and opens about 60 degrees.
const inDoorArc = (u, v) => {
  const du = u - 0.845, dv = 0.88 - v;
  return Math.hypot(du, dv) < 1.19 + 0.25 && dv > 0 && Math.atan2(du, dv) < 1.15 && du > 0;
};

test('entering and exiting: root stays on the seat for the clip, door never sweeps the player', () => {
  const { game, input } = make({ spawn: { x: 1.4, z: -0.3, heading: 0, car: { x: 0, z: 0, heading: 0 } } });
  const P = game.player;
  run(game, 0.3);
  const seen = { enter_car: [], exit_car: [] };
  let previous = { ...P.state.position }, previousClip = '';
  const watch = () => {
    const s = P.state, a = s.anim, c = game.car.state;
    const u = s.position.x - c.position.x, v = s.position.z - c.position.z;
    const moving = s.doorAngle > 0.03 && s.doorAngle < 0.97;
    if (moving && !s.attached) assert.ok(!inDoorArc(u, v), `door sweeps player at ${u.toFixed(2)},${v.toFixed(2)} (${s.action})`);
    if (moving && s.attached) assert.equal(a.clip, 'sit_drive');
    if (a.clip === 'enter_car' || a.clip === 'exit_car') {
      const seat = P.carPoint(SEAT);
      assert.ok(Math.hypot(s.position.x - seat.x, s.position.z - seat.z) < 0.03, `${a.clip} root off the seat`);
      assert.ok(Math.abs(wrapAngle(s.yaw - c.heading)) < 0.02);
      assert.ok(a.duration >= 1.4 && a.duration <= 2.2, `duration ${a.duration}`);
      seen[a.clip].push(a.phase);
    }
    // The root may only jump when the clip takes over the offset, and then without a cross-fade.
    if (Math.hypot(s.position.x - previous.x, s.position.z - previous.z) > 0.2) assert.equal(a.blend, 0, `jump with blend ${a.blend}: ${previousClip} -> ${a.clip}`);
    previous = { ...s.position };
    previousClip = a.clip;
  };
  input.tap('use');
  run(game, 9, watch);
  assert.equal(game.mode, 'car');
  input.tap('use');
  run(game, 7, watch);
  assert.equal(game.mode, 'foot');
  for (const clip of ['enter_car', 'exit_car']) assert.ok(seen[clip].length > 60 && Math.max(...seen[clip]) > 0.97, `${clip} ${seen[clip].length}`);
});

test('pedestrians: the car keeps its speed, a hit is reported once, and they are asked to step aside', () => {
  for (const kmh of [8, 30, 60]) {
    const free = make(), { game, input, events } = make(), knocks = [];
    game.on('knock', (e) => knocks.push(e));
    game.setPeople([{ id: 'p1', x: 0.2, z: 30, r: 0.3 }, { id: 'kid', x: -0.2, z: 34, r: 0.3, dodge: true }]);
    for (const g of [free, { game, input }]) { drive(g.game); launch(g.game, kmh); g.input.set('forward'); }
    run(free.game, 6); run(game, 6);
    const a = free.game.car.state, b = game.car.state;
    assert.ok(b.position.z > 36, 'drove through');
    assert.ok(b.speed > a.speed * 0.97, `${kmh}: ${b.speed} instead of ${a.speed}`);
    assert.equal(knocks.length, 1);
    assert.ok(knocks[0].id === 'p1' && knocks[0].vz > 1 && Math.abs(knocks[0].speed - Math.hypot(knocks[0].vx, knocks[0].vz)) < 1e-9);
    const y = events.filter((e) => e.n === 'yield');
    assert.ok(y.some((e) => e.id === 'p1' && e.dx > 0.5) && y.some((e) => e.id === 'kid'));
    assert.ok(y.length < 25, `yield spam ${y.length}`);
  }
});

test('pedestrians: a parked car is not shoved by them and they block the player', () => {
  const { game, input } = make({ spawn: { x: 5, z: 0, heading: 0, car: { x: 0, z: 0, heading: 0 } } });
  run(game, 1);
  const x0 = game.car.state.position.x;
  game.setPeople([{ x: 1.0, z: 0, r: 0.3 }, { x: 5, z: 3, r: 0.3 }]);
  input.set('forward');
  run(game, 3);
  assert.ok(Math.abs(game.car.state.position.x - x0) < 0.02);
  const p = game.player.state.position;
  assert.ok(Math.hypot(p.x - 5, p.z - 3) > 0.59, `walked into a person ${p.x} ${p.z}`);
});

test('map edge: warns beyond 880 and stops car and player by 900', () => {
  for (const [heading, axis, sign] of [[Math.PI / 2, 'x', 1], [-Math.PI / 2, 'x', -1], [0, 'z', 1]]) {
    const at = { x: 0, z: 0, [axis]: 850 * sign };
    const { game, input, events } = make({ spawn: { x: at.x + 3, z: at.z + 3, heading, car: { ...at, heading } } });
    drive(game);
    launch(game, 80, 4);
    input.set('forward');
    let far = 0;
    run(game, 10, () => (far = Math.max(far, Math.abs(game.car.state.position[axis]))));
    assert.ok(far > 885 && far <= 900.05, `car reached ${far}`);
    assert.ok(events.some((e) => e.n === 'edge' && e.inside), 'edge event');
    assert.equal(events.filter((e) => e.n === 'edge' && e.inside).length, 1);
    assert.match(game.prompt, /R: wróć na drogę/i);
  }
  const { game, input, events } = make({ spawn: { x: 875, z: 0, heading: Math.PI / 2, car: { x: 0, z: 0, heading: 0 } } });
  game.camera.setYaw(Math.PI / 2);
  input.set('forward', 'sprint');
  run(game, 8);
  assert.ok(game.player.state.position.x <= 900.01 && game.player.state.position.x > 885);
  assert.ok(events.some((e) => e.n === 'edge' && e.inside));
  game.camera.setYaw(-Math.PI / 2);
  run(game, 5);
  assert.ok(events.some((e) => e.n === 'edge' && !e.inside));
});

// River across the road at z 20..40, 1.2 m deep.
const river = () => flat({
  heightAt: (x, z) => -1.2 * Math.min(1, Math.max(0, Math.min(z - 16, 44 - z) / 4)),
  waterAt: (x, z) => (z > 16 && z < 44 ? { h: 0, depth: 1.2 } : null),
  map: { roads: [{ kind: 'asphalt', w: 5, p: [[-60, 30, 0], [-60, -5, 0], [-60, -40, 0]] }, { kind: 'asphalt', w: 5, p: [[-10, 2, 0], [10, 2, 0]] }] },
});

test('river: deep water stalls the car; R returns car and nearby player to the road', () => {
  const { game, input, events } = make({ world: river() });
  drive(game);
  input.set('forward');
  run(game, 12);
  const c = game.car.state;
  assert.equal(c.stuck, 'water');
  assert.ok(c.position.z < 40 && !c.engineOn && c.rpm < 100, `z ${c.position.z} rpm ${c.rpm}`);
  assert.ok(events.some((e) => e.n === 'water' && !e.stalled) && events.some((e) => e.n === 'water' && e.stalled));
  assert.match(game.prompt, /R/);
  input.set();
  input.tap('reset');
  run(game, 1.5);
  assert.equal(c.stuck, null);
  assert.ok(Math.abs(c.position.z - -2) < 2.5 && c.engineOn, `on the road: ${c.position.x} ${c.position.z}`);
  assert.equal(game.mode, 'car');

  // The driver climbed out into the river.
  const b = make({ world: river() });
  drive(b.game);
  b.input.set('forward');
  run(b.game, 12);
  b.input.set();
  b.input.tap('use');
  run(b.game, 7);
  assert.equal(b.game.mode, 'foot');
  b.input.tap('reset');
  run(b.game, 1);
  const p = b.game.player.state.position, car = b.game.car.state.position;
  assert.ok(car.z < 5 && Math.hypot(p.x - car.x, p.z - car.z) < 3.5 && !b.game.player.state.inWater, `player ${p.x} ${p.z}, car ${car.x} ${car.z}`);
});

test('upside down for over two seconds is reported as flipped and R rights the car', () => {
  const { game, input, events } = make();
  drive(game);
  game.car.q = { x: 0, y: 0, z: 1, w: 0 };
  game.car.p.y = 1.0;
  run(game, 1.2);
  assert.equal(game.car.state.stuck, null);
  run(game, 1.8);
  assert.equal(game.car.state.stuck, 'flipped');
  assert.equal(events.filter((e) => e.n === 'stuck').length, 1);
  input.tap('reset');
  run(game, 1);
  assert.equal(game.car.state.stuck, null);
  assert.ok(rotate(game.car.state.quaternion, { x: 0, y: 1, z: 0 }).y > 0.95);
});

test('H ignores the wicket, opens the main gate and closes it again when clear', () => {
  const gates = [
    { id: 'main', x: 0, z: 10, axis: Math.PI / 2, width: 4.2 },
    { id: 'furtka', x: 2.8, z: 9, axis: Math.PI / 2, width: 1.0, leaves: [{ hinge: [3.3, 9], tip: [2.3, 9] }] },
  ];
  const { game, input } = make({ world: flat({ gates }), spawn: { x: 5, z: 0, car: { x: 1, z: 2, heading: 0 } } });
  drive(game);
  input.tap('horn');
  run(game, 3);
  assert.equal(gates[0].target, 1);
  assert.equal(gates[1].target, 0, 'wicket stays shut');
  input.tap('horn');
  run(game, 3);
  assert.equal(gates[0].t, 0, 'closed again');
  input.tap('horn');
  run(game, 3);
  assert.equal(gates[0].t, 1);
  // Standing in the gateway: the horn must not close it.
  game.car.reset(0, 10, 0);
  run(game, 0.5);
  input.tap('horn');
  run(game, 1);
  assert.equal(gates[0].target, 1);
  assert.equal(gates[1].target, 0);
});

test('handling: handbrake turn at 60 km/h rotates 90 to 150 degrees', () => {
  for (const sid of [1, 3]) {
    const car = new CarSim(flat({ surfaceAt: () => sid }), new Colliders());
    car.v = { x: 0, y: 0, z: 60 / 3.6 };
    car.gear = 3;
    let turned = 0, last = 0;
    for (let i = 0; i < 5 / STEP; i++) {
      car.step(STEP, { steer: 1, handbrake: true });
      turned += wrapAngle(car.state.heading - last);
      last = car.state.heading;
    }
    const deg = Math.abs(turned) * 57.3;
    console.log(`handbrake turn on surface ${sid}: ${deg.toFixed(0)} deg`);
    assert.ok(deg > 90 && deg < 150, `surface ${sid}: ${deg}`);
  }
});

test('handling: reverse is gentle, full lock at 30 km/h is calm, body rolls', () => {
  const car = new CarSim(flat(), new Colliders());
  const go = (s, controls, each) => { for (let i = 0; i < s / STEP; i++) { car.step(STEP, typeof controls === 'function' ? controls() : controls); each?.(); } };
  go(1, {});
  let engaged = null, t = 0;
  go(2.4, { brake: 1 }, () => { t += STEP; if (engaged === null && car.state.gear < 0) engaged = t; else if (engaged !== null && t - engaged < 1.1) car.after = car.state.speedKmh; });
  console.log(`reverse after 1.1 s: ${car.after.toFixed(1)} km/h`);
  assert.ok(car.after > 5 && car.after < 11, `${car.after}`);
  car.reset(0, 0, 0);
  go(1, {});
  car.v = { x: 0, y: 0, z: 30 / 3.6 };
  car.gear = 2;
  let lat = 0, roll = 0, k = 0;
  go(3, () => ({ steer: 1, throttle: car.state.speedKmh < 30 ? 0.5 : 0 }), () => {
    if (++k < 120) return;
    lat = Math.max(lat, Math.abs(car.w.y * car.state.speed) / 9.81);
    roll = Math.max(roll, Math.abs(Math.asin(rotate(car.q, { x: 1, y: 0, z: 0 }).y)) * 57.3);
  });
  const radius = Math.abs(car.state.speed / car.w.y);
  console.log(`30 km/h full lock: ${lat.toFixed(2)} g, radius ${radius.toFixed(1)} m, roll ${roll.toFixed(1)} deg`);
  assert.ok(lat > 0.45 && lat < 0.7, `lat ${lat}`);
  assert.ok(roll > 4 && roll < 6, `roll ${roll}`);
  assert.ok(radius < 14);
});

test('help and pause keys are left to the host', () => {
  const used = Object.values(BINDINGS).flat();
  for (const code of ['F1', 'Escape', 'KeyP']) assert.ok(!used.includes(code));
});

test('handling: full lock and swerves at motorway speed never roll the car', () => {
  for (const kmh of [60, 100, 150, 190]) {
    for (const controls of [() => ({ steer: 1, throttle: 0.3 }), (t) => ({ steer: Math.floor(t / 0.7) % 2 ? -1 : 1, throttle: 0.3 }), (t) => ({ steer: -1, handbrake: t > 1 })]) {
      const car = new CarSim(flat(), new Colliders());
      for (let i = 0; i < 1 / STEP; i++) car.step(STEP, {});
      car.v = { x: 0, y: 0, z: kmh / 3.6 };
      car.gear = 5;
      let up = 1;
      for (let i = 0; i < 6 / STEP; i++) {
        car.step(STEP, controls(i * STEP));
        up = Math.min(up, rotate(car.q, { x: 0, y: 1, z: 0 }).y);
      }
      assert.ok(up > 0.97, `${kmh} km/h: up.y ${up}`);
    }
  }
});

test('a gate opened from a moving car swings away from it; from standstill it swings as designed', () => {
  for (const speed of [9, 0]) {
    // openAngle +1.65 with this axis swings towards -z, where the car comes from.
    const gate = { id: 'rear', x: 0, z: 0, axis: Math.PI / 2, width: 3.5, openAngle: 1.65 };
    const { game, input } = make({ world: flat({ gates: [gate] }), spawn: { x: 5, z: -20, car: { x: 0, z: -12, heading: 0 } } });
    drive(game);
    if (speed) { launch(game, speed * 3.6, 2); run(game, 1 / 60); }
    input.tap('horn');
    let hits = 0;
    game.on('impact', () => hits++);
    // Like the autopilot: brake while the leaves are still on the move, then drive through.
    run(game, 9, () => {
      const c = game.car.state;
      const wait = gate.t < 0.8 && -c.position.z < 8;
      input.set(...(wait ? (c.speed > 0.3 ? ['back'] : []) : c.speed < 5 ? ['forward'] : []));
    });
    const tipZ = gate.leaves[0].hinge[1] - game.gates.leafSegment(gate.leaves[0], gate.leaves[0].angle)[1][1];
    assert.equal(Math.sign(tipZ), speed ? -1 : 1, `speed ${speed}: swung the wrong way`);
    assert.equal(hits, 0, `speed ${speed}: hits`);
    assert.ok(game.car.state.position.z > 5, `speed ${speed}: z ${game.car.state.position.z}`);
  }
});

const roads = () => ({ ...flat(), map: { roads: [{ kind: 'asphalt', w: 5, p: [[-400, 0, 0], [0, 0, 0], [400, 0, 0]] }] } });

test('R at the edge of the map brings a healthy car back to the nearest road', () => {
  const { game, input } = make({ world: roads(), spawn: { x: 300, z: 880, heading: 0, car: { x: 300, z: 885, heading: 0 } } });
  drive(game);
  assert.equal(game.edge, true);
  input.tap('reset');
  run(game, 1);
  const c = game.car.state;
  assert.ok(Math.abs(c.position.z) < 3 && Math.abs(c.position.x - 300) < 15, `${c.position.x} ${c.position.z}`);
  assert.equal(game.edge, false);
  assert.equal(game.mode, 'car');
  assert.match(game.prompt, /wróciło na drogę/);

  // Never back to the very rim of the map.
  const b = make({ world: roads(), spawn: { x: 890, z: 5, heading: 0, car: { x: 884, z: 5, heading: 0 } } });
  b.game.world.map.roads[0].p[2][0] = 890;
  drive(b.game);
  b.input.tap('reset');
  run(b.game, 1);
  assert.ok(b.game.car.state.position.x < 780, `x ${b.game.car.state.position.x}`);
});

test('R twice returns to the start; on foot R fetches a car left far away', () => {
  const { game, input } = make({ world: roads(), spawn: { x: 54, z: 20, heading: 0, car: { x: 50, z: 20, heading: 0 } } });
  drive(game);
  game.car.reset(-300, 500, 1);
  run(game, 0.2);
  input.tap('reset');
  run(game, 1);
  assert.ok(Math.abs(game.car.state.position.z) < 3);
  input.tap('reset');
  run(game, 1);
  assert.ok(Math.hypot(game.car.state.position.x - 50, game.car.state.position.z - 20) < 1);

  const b = make({ world: roads(), spawn: { x: 100, z: 10, heading: 0, car: { x: -380, z: 600, heading: 0 } } });
  run(b.game, 0.2);
  const before = { ...b.game.player.state.position };
  b.input.tap('reset');
  run(b.game, 1);
  const c = b.game.car.state.position, p = b.game.player.state.position;
  assert.ok(Math.hypot(c.x - p.x, c.z - p.z) < 15, `car ${c.x} ${c.z}`);
  assert.ok(Math.hypot(p.x - before.x, p.z - before.z) < 0.5);
});

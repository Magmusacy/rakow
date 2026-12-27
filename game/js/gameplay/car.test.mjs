import test from 'node:test';
import assert from 'node:assert/strict';
import { CarSim, SPEC } from './car.js';
import { Colliders } from './collide.js';
import { STEP, rotate } from './physics.js';

const flat = (over = {}) => ({ limit: 1e9, heightAt: () => 0, surfaceAt: () => 1, waterAt: () => null, ...over });
const make = (world = flat(), list = [], heading = 0, x = 0, z = 0) => {
  const car = new CarSim(world, new Colliders(list));
  car.reset(x, z, heading);
  return car;
};
const run = (car, seconds, controls, each) => {
  for (let i = 0; i < Math.round(seconds / STEP); i++) {
    car.step(STEP, typeof controls === 'function' ? controls(i * STEP, car) : controls);
    if (each && each(i * STEP, car) === false) break;
  }
  return car.state;
};

test('0-100 km/h and top speed', () => {
  const car = make();
  run(car, 1, {});
  let t100 = null;
  run(car, 90, { throttle: 1 }, (t, c) => {
    if (t100 === null && c.state.speedKmh >= 100) t100 = t;
  });
  console.log(`0-100: ${t100?.toFixed(2)} s, top: ${car.state.speedKmh.toFixed(1)} km/h, gear ${car.state.gear}, rpm ${car.state.rpm.toFixed(0)}`);
  assert.ok(t100 > 10 && t100 < 11, `0-100 = ${t100}`);
  assert.ok(car.state.speedKmh > 190 && car.state.speedKmh < 215, `top = ${car.state.speedKmh}`);
  assert.ok(Math.abs(car.state.position.x) < 1, 'tracks straight');
});

test('100-0 braking distance', () => {
  const car = make();
  run(car, 30, { throttle: 1 }, (t, c) => c.state.speedKmh < 101);
  const z0 = car.state.position.z;
  run(car, 8, { brake: 1 }, (t, c) => c.state.speed > 0.05);
  const d = car.state.position.z - z0;
  console.log(`100-0: ${d.toFixed(1)} m`);
  assert.ok(d > 36 && d < 46, `distance = ${d}`);
});

test('rests without jitter for 20 s', () => {
  const car = make();
  run(car, 3, {});
  const p = { ...car.state.position };
  let maxV = 0;
  run(car, 20, {}, (t, c) => { maxV = Math.max(maxV, Math.hypot(c.v.x, c.v.y, c.v.z)); });
  assert.ok(maxV < 0.005, `maxV = ${maxV}`);
  assert.ok(Math.hypot(car.state.position.x - p.x, car.state.position.y - p.y, car.state.position.z - p.z) < 0.003);
  assert.ok(Math.abs(car.state.position.y) < 0.03, `ride height ${car.state.position.y}`);
});

test('holds a 20 percent slope, facing up, down and sideways', () => {
  const world = flat({ heightAt: (x, z) => 0.2 * z });
  for (const heading of [0, Math.PI, Math.PI / 2]) {
    for (const controls of [{}, { handbrake: true }, { brake: 1 }]) {
      if (controls.brake && heading !== 0) continue; // S from standstill would select reverse
      const car = make(world, [], heading);
      run(car, 2, controls.brake ? { handbrake: true } : controls);
      const p = { ...car.state.position };
      run(car, 15, controls.brake ? { handbrake: true } : controls);
      const moved = Math.hypot(car.state.position.x - p.x, car.state.position.z - p.z);
      assert.ok(moved < 0.05, `heading ${heading} ${JSON.stringify(controls)} moved ${moved}`);
    }
  }
});

test('climbs a 20 percent grass slope from rest', () => {
  const car = make(flat({ heightAt: (x, z) => 0.2 * Math.max(0, z - 3), surfaceAt: () => 0 }));
  run(car, 1, {});
  run(car, 8, { throttle: 1 });
  assert.ok(car.state.position.z > 25, `z = ${car.state.position.z}`);
});

test('climbs a 25 percent embankment from rest on grass and gravel', () => {
  for (const sid of [0, 3]) {
    const car = make(flat({ heightAt: (x, z) => 0.25 * Math.min(Math.max(0, z - 3), 12), surfaceAt: () => sid }));
    run(car, 1, {});
    run(car, 9, { throttle: 1 });
    assert.ok(car.state.position.z > 18, `surface ${sid}: z = ${car.state.position.z}`);
  }
});

test('takes a 25 cm step at village speed', () => {
  for (const target of [8, 30]) {
    const car = make(flat({ heightAt: (x, z) => (z > 12 ? 0.25 : 0) }));
    let maxY = 0, maxTilt = 1;
    run(car, 12, (t, c) => ({ throttle: c.state.speedKmh < target ? 0.5 : 0 }), (t, c) => {
      maxY = Math.max(maxY, c.state.position.y);
      maxTilt = Math.min(maxTilt, rotate(c.q, { x: 0, y: 1, z: 0 }).y);
      return c.state.position.z < 30;
    });
    console.log(`step @${target} km/h: maxY ${maxY.toFixed(2)}, min up.y ${maxTilt.toFixed(3)}, z ${car.state.position.z.toFixed(1)}`);
    assert.ok(car.state.position.z > 20, `z = ${car.state.position.z}`);
    assert.ok(maxY < 0.6 && maxTilt > 0.93, `maxY ${maxY} tilt ${maxTilt}`);
  }
});

test('wall at 100 km/h: no penetration, thin and thick', () => {
  const walls = [
    { t: 'seg', a: [-20, -80], b: [20, -80], r: 0.05, h0: -1, h1: 3 }, // z = +80
    { t: 'poly', p: [[-20, -80], [20, -80], [20, -81], [-20, -81]], h0: -1, h1: 3 },
  ];
  for (const wall of walls) {
    for (const angle of [0, 0.5, -1.0]) {
      const car = make(flat(), [wall], angle, -80 * Math.tan(angle) * 0.5, 80 - 140 * Math.cos(angle));
      car.colliders.setDynamic('none', null);
      car.reset(-Math.sin(angle) * 40, 80 - Math.cos(angle) * 40, angle);
      car.v = { x: Math.sin(angle) * 27.8, y: 0, z: Math.cos(angle) * 27.8 };
      car.gear = 4;
      let deepest = 0, after = 0;
      run(car, 4, { throttle: 1 }, (t, c) => {
        const s = c.state, f = [Math.sin(s.heading), Math.cos(s.heading)];
        for (const a of [-1, 1]) for (const b of [-1, 1]) {
          const x = s.position.x + f[1] * a * SPEC.halfWidth + f[0] * b * SPEC.halfLength;
          const z = s.position.z - f[0] * a * SPEC.halfWidth + f[1] * b * SPEC.halfLength;
          if (Math.abs(x) < 19) deepest = Math.max(deepest, z - 79.95);
        }
        if (s.impacts.length) after++;
      });
      console.log(`wall ${wall.t} angle ${angle}: deepest ${(deepest * 100).toFixed(1)} cm, impact ${car.state.impacts[0]?.speed.toFixed(1)} m/s, end z ${car.state.position.z.toFixed(1)}`);
      assert.ok(after > 0, 'hit registered');
      assert.ok(deepest < 0.08, `penetration ${deepest}`);
      assert.ok(car.state.position.z < 80, 'never passed the wall');
    }
  }
});

test('does not tunnel through a fence post or tree', () => {
  const car = make(flat(), [{ t: 'cyl', c: [0, -30], r: 0.08, h0: 0, h1: 2 }]);
  car.v = { x: 0, y: 0, z: 55 };
  car.gear = 5;
  car.p.z += 5;
  run(car, 2, { throttle: 1 }, (t, c) => c.state.position.z < 40);
  assert.ok(car.state.impacts.length > 0);
});

test('reverse with S from standstill, forward again with W', () => {
  const car = make();
  run(car, 1, {});
  run(car, 4, { brake: 1 });
  assert.equal(car.state.gear, -1);
  assert.ok(car.state.speed < -3, `speed ${car.state.speed}`);
  run(car, 6, { throttle: 1 });
  assert.ok(car.state.gear > 0 && car.state.speed > 3);
});

test('steering turns the right way and 4 m lane corners are manageable', () => {
  const car = make();
  run(car, 4, (t, c) => ({ throttle: c.state.speedKmh < 40 ? 0.6 : 0.1 }));
  run(car, 1.5, (t, c) => ({ throttle: c.state.speedKmh < 40 ? 0.6 : 0.1, steer: 1 }));
  // Heading 0 faces +Z; right is -X.
  assert.ok(car.state.position.x < -1, `x = ${car.state.position.x}`);
  const yawRate = car.w.y;
  const radius = Math.abs(car.state.speed / yawRate);
  console.log(`40 km/h full lock: radius ${radius.toFixed(1)} m, speed ${car.state.speedKmh.toFixed(1)}, slip ${car.state.slip.toFixed(2)}`);
  assert.ok(yawRate < 0 && radius < 22);
  const slow = make();
  run(slow, 6, (t, c) => ({ throttle: c.state.speedKmh < 10 ? 0.4 : 0, steer: 1 }));
  const r2 = Math.abs(slow.state.speed / slow.w.y);
  console.log(`10 km/h full lock radius ${r2.toFixed(1)} m`);
  assert.ok(r2 < 6.5);
});

test('handbrake slides on gravel and the car recovers', () => {
  const car = make(flat({ surfaceAt: () => 3 }));
  run(car, 6, { throttle: 1 });
  let maxBeta = 0, maxSlip = 0;
  run(car, 1.2, { steer: 0.7, handbrake: true }, (t, c) => {
    const f = c.state.heading, v = c.state.velocity;
    maxBeta = Math.max(maxBeta, Math.abs(Math.atan2(Math.sin(Math.atan2(v.x, v.z) - f), Math.cos(Math.atan2(v.x, v.z) - f))));
    maxSlip = Math.max(maxSlip, c.state.slip);
  });
  console.log(`handbrake: body slip ${(maxBeta * 57.3).toFixed(0)} deg, slip ${maxSlip.toFixed(2)}`);
  assert.ok(maxBeta > 0.25 && maxSlip > 0.6);
  run(car, 4, { throttle: 0.3 });
  assert.ok(Math.abs(car.w.y) < 0.15, `still spinning ${car.w.y}`);
});

test('fuzz: random input over rough ground and clutter stays finite and bounded', () => {
  let seed = 7;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const list = [];
  for (let i = 0; i < 400; i++) {
    const x = rnd() * 120 - 60, n = rnd() * 120 - 60;
    if (Math.hypot(x, n) < 8) continue;
    if (i % 3 === 0) list.push({ t: 'cyl', c: [x, n], r: 0.1 + rnd(), h0: -2, h1: 4 });
    else if (i % 3 === 1) list.push({ t: 'seg', a: [x, n], b: [x + rnd() * 8 - 4, n + rnd() * 8 - 4], r: 0.08, h0: -2, h1: 3 });
    else list.push({ t: 'poly', p: [[x, n], [x + 3, n], [x + 3, n + 2], [x, n + 2]], h0: -2, h1: 3 });
  }
  list.push({ t: 'poly', p: [[-60, 60], [60, 60], [60, 62], [-60, 62]] }, { t: 'poly', p: [[-60, -60], [60, -60], [60, -62], [-60, -62]] });
  list.push({ t: 'seg', a: [-60, -61], b: [-60, 61], r: 0.3 }, { t: 'seg', a: [60, -61], b: [60, 61], r: 0.3 });
  const world = flat({
    heightAt: (x, z) => 0.6 * Math.sin(x * 0.21) * Math.cos(z * 0.17) + 0.15 * Math.sin(x * 1.7) + (x > 20 && x < 24 ? -1.2 : 0),
    surfaceAt: (x, z) => Math.abs(Math.floor(x / 9) + Math.floor(z / 9)) % 10,
    waterAt: (x) => (x > 20 && x < 24 ? { h: -0.2, depth: 1 } : null),
  });
  const car = make(world, list);
  let c = {}, maxSpeed = 0, maxY = 0;
  run(car, 240, (t) => {
    if (Math.floor(t / STEP) % 90 === 0) {
      c = { throttle: rnd() < 0.7 ? 1 : 0, brake: rnd() < 0.15 ? 1 : 0, steer: rnd() * 2 - 1, handbrake: rnd() < 0.1 };
    }
    return c;
  }, (t, car) => {
    const p = car.state.position;
    assert.ok(Number.isFinite(p.x + p.y + p.z + car.state.rpm + car.state.quaternion.w), `NaN at ${t}`);
    maxSpeed = Math.max(maxSpeed, Math.hypot(car.v.x, car.v.y, car.v.z));
    maxY = Math.max(maxY, Math.abs(p.y));
    assert.ok(Math.abs(p.x) < 61 && Math.abs(p.z) < 61, `escaped at ${t}: ${p.x} ${p.z}`);
  });
  console.log(`fuzz: max speed ${maxSpeed.toFixed(1)} m/s, max |y| ${maxY.toFixed(2)}`);
  assert.ok(maxSpeed < 50 && maxY < 6);
});

test('yard fleet: distinct acceleration, lock, steering rate and braking on the same road', () => {
  const results = ['audi', 'estate', 'van'].map(kind => {
    const car = new CarSim(flat(), new Colliders(), kind);
    run(car, 1, {});
    const speed = run(car, 3, {throttle: 1}).speed;
    while (car.state.speed < 12 && car.state.time < 20) car.step(STEP, {throttle: 1});
    const z = car.state.position.z;
    run(car, 4, {brake: 1}, (_, c) => c.state.speed > .2);
    const stop = car.state.position.z - z;
    car.reset(0,0,0);
    const response = run(car,.18,{steer: 1}).steer;
    const lock = run(car,1,{steer: 1}).steer;
    const radius = car.spec.wheelbase / Math.tan(lock);
    return {kind, speed, stop, response, radius};
  });
  const [a,v,t] = results;
  assert.ok(a.speed > v.speed && v.speed > t.speed, JSON.stringify(results));
  assert.ok(t.stop > v.stop && v.stop > a.stop, JSON.stringify(results));
  assert.ok(v.response > a.response && a.response > t.response);
  assert.ok(v.radius < a.radius && t.radius > a.radius * 1.3);
});

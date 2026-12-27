import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as L from '../dino_layout.js';
import { Colliders } from './collide.js';
import { PlayerSim, PLAYER } from './player.js';
import { CameraRig } from './camera.js';

const read = (f) => JSON.parse(readFileSync(new URL('../../world/' + f, import.meta.url)));
const spots = read('dino_spots.json');
const inPoly = (x, n, p) => { let r = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > n) !== (p[j][1] > n) && x < ((p[j][0] - p[i][0]) * (n - p[i][1])) / (p[j][1] - p[i][1]) + p[i][0]) r = !r; return r; };
const decks = L.decks();
// flat ground under the shop, the floor deck on top (the threshold ramp is flat enough to take its mean)
const world = {
  heightAt(x, z) { for (const d of decks) if (inPoly(x, -z, d.poly)) return d === decks[0] ? L.FL : L.FL - 0.08; return L.F; },
  surfaceAt: () => 1, waterAt: () => null, gates: [], ceilingAt: L.ceilingAt,
};
const scene = () => new Colliders([...read('colliders.json'), ...L.colliders()]);
const at = (u, v) => { const [x, n] = L.toWorld(u, v); return { x, z: -n }; };

// Walk in a straight line towards each point; fails when the way is blocked.
function walk(player, points) {
  for (const [u, v] of points) {
    const goal = at(u, v);
    let i = 0;
    for (; i < 1500; i++) {
      const p = player.state.position, dx = goal.x - p.x, dz = goal.z - p.z;
      if (Math.hypot(dx, dz) < 0.35) break;
      player.step(1 / 60, { dirX: dx, dirZ: dz });
    }
    const [pu, pv] = L.toLocal(player.state.position.x, -player.state.position.z);
    assert.ok(i < 1500, `stuck at u ${pu.toFixed(2)} v ${pv.toFixed(2)} on the way to ${u}, ${v}`);
  }
}
const spawn = (colliders, u, v) => { const p = new PlayerSim(world, colliders); const q = at(u, v); p.reset(q.x, q.z, 0); return p; };

test('door: opens for someone on either side, closes a while after they leave', () => {
  for (const v of [-1.8, 1.8]) {
    const door = L.newDoor(), near = [{ ...at(2.4, v), y: L.FL }];
    assert.ok(L.doorBlocks(door));
    for (let i = 0; i < 60; i++) L.doorStep(door, 1 / 60, near);
    assert.equal(door.open, 1);
    assert.ok(!L.doorBlocks(door));
    for (let i = 0; i < 60; i++) L.doorStep(door, 1 / 60, []);
    assert.equal(door.open, 1, 'stays open for a moment');
    for (let i = 0; i < 120; i++) L.doorStep(door, 1 / 60, []);
    assert.equal(door.open, 0);
  }
  const door = L.newDoor();
  for (let i = 0; i < 60; i++) L.doorStep(door, 1 / 60, [{ ...at(12, -3), y: L.FL }]);
  assert.equal(door.open, 0, 'someone walking past does not open it');
});

test('car park -> door -> beer -> till -> exit on foot', () => {
  const colliders = scene(), p = spawn(colliders, 2.4, -6);
  const local = (s) => L.toLocal(s.x, s.n);
  walk(p, [[2.4, -1.4], [2.4, 1.0], [2.4, 7.1], [11.8, 7.2], [25, 7.0], [25.6, 2.0], local(spots.beer), [25.6, 2.0], [25, 4.6], [11.8, 4.5], [8, 4.4], [7.8, 2.75], local(spots.till), [3.2, 2.75], [2.4, 1.0], [2.4, -3]]);
  assert.ok(Math.abs(p.state.position.y - L.F) < 0.2);
});

test('the closed door and the walls hold: nothing leaves the shop by pushing', () => {
  const colliders = scene();
  colliders.setDynamic('dino_door', L.doorCollider());
  const starts = [[2.4, 2], [2, 10], [6, 6], [12, 1.6], [28, 10], [32.5, 1.5], [32, 9], [34.5, 3]];
  for (const [u, v] of starts) for (let a = 0; a < 16; a++) {
    const p = spawn(colliders, u, v);
    for (let i = 0; i < 900; i++) p.step(1 / 60, { dirX: Math.cos((a / 8) * Math.PI), dirZ: Math.sin((a / 8) * Math.PI), sprint: true, jump: i % 50 === 0 });
    const [pu, pv] = L.toLocal(p.state.position.x, -p.state.position.z);
    assert.ok(pu > 0 && pu < 36 && pv > 0.1 && pv < 12.1, `escaped from ${u},${v} dir ${a}: u ${pu.toFixed(2)} v ${pv.toFixed(2)}`);
  }
});

test('the car does not fit through the doorway while the door is shut', () => {
  const colliders = scene();
  colliders.setDynamic('dino_door', L.doorCollider());
  const q = at(2.4, -0.4), [x, n] = L.toWorld(2.4, 2), [x0, n0] = L.toWorld(2.4, 0);
  const hits = colliders.resolveObb({ x: q.x, z: q.z, heading: Math.atan2(x - x0, -(n - n0)) }, 2.3, 0.9, L.F + 0.3, L.F + 1.4);
  assert.ok(hits.length > 0);
});

test('passages between fixtures and walls are at least 1.4 m', () => {
  const rects = L.FIXTURES.map(([kind, u0, u1, v0, v1]) => ({ kind, u0, u1, v0, v1 }));
  const walls = [{ kind: 'w', u0: -9, u1: L.HALL.u0, v0: 0, v1: 13 }, { kind: 'w', u0: L.HALL.u1, u1: 99, v0: 0, v1: 13 }, { kind: 'w', u0: 0, u1: 40, v0: -9, v1: L.HALL.v0 }, { kind: 'w', u0: 0, u1: 40, v0: L.HALL.v1, v1: 99 }];
  const all = [...rects, ...walls];
  const touch = (p, q) => p.u0 <= q.u1 + 0.05 && q.u0 <= p.u1 + 0.05 && p.v0 <= q.v1 + 0.05 && q.v0 <= p.v1 + 0.05;
  for (const a of rects) for (const b of all) {
    if (a === b) continue;
    const du = Math.max(a.u0 - b.u1, b.u0 - a.u1), dv = Math.max(a.v0 - b.v1, b.v0 - a.v1);
    const gap = Math.hypot(Math.max(0, du), Math.max(0, dv));
    if (rects.some((c) => c !== a && c !== b && touch(c, a) && touch(c, b))) continue; // the space between them is filled
    assert.ok(gap < 2 * PLAYER.radius || gap >= 1.4 - 1e-6, `${a.kind} ${a.u0},${a.v0} and ${b.kind} ${b.u0},${b.v0}: gap ${gap.toFixed(2)}`);
  }
});

test('indoors the camera stays under the ceiling and inside the walls', () => {
  const colliders = scene();
  colliders.setDynamic('dino_door', L.doorCollider());
  for (const [u, v] of [[2.4, 2], [12, 1.6], [28, 1.5], [1, 11], [34, 3]]) for (let yaw = 0; yaw < 6.28; yaw += 0.7) for (const pitch of [-0.5, 0.18, 1.3]) {
    const camera = { fov: 58, position: { set(x, y, z) { Object.assign(this, { x, y, z }); } }, lookAt() {}, updateProjectionMatrix() {} };
    const rig = new CameraRig(camera, world, colliders);
    rig.yaw = yaw; rig.pitch = pitch;
    const p = spawn(colliders, u, v);
    p.state.render = { position: p.state.position, yaw: 0 };
    for (let i = 0; i < 90; i++) rig.update(1 / 60, 'foot', { player: p }, null);
    assert.ok(camera.position.y <= L.FL + L.CEIL - 0.15, `camera above the ceiling at ${u},${v} yaw ${yaw}`);
    const [cu, cv] = L.toLocal(camera.position.x, -camera.position.z);
    assert.ok(cu > 0.2 && cu < 36 && cv > 0.2 && cv < 12.1, `camera outside at ${u},${v} yaw ${yaw.toFixed(1)} pitch ${pitch}: u ${cu.toFixed(2)} v ${cv.toFixed(2)}`);
  }
});

test('E indoors never offers a car parked outside against the wall', () => {
  const p = spawn(scene(), 12, 0.6);
  const park = (u, v) => { const q = at(u, v); const h = Math.atan2(L.T[0], -L.T[1]); p.car = { state: { position: { x: q.x, y: p.state.position.y, z: q.z }, heading: h, quaternion: { x: 0, y: Math.sin(h / 2), z: 0, w: Math.cos(h / 2) } } }; };
  park(12, -1.3);
  assert.equal(p.canEnter(), false, 'through the wall');
  const out = at(12, -2.6); p.reset(out.x, out.z, 0); park(12, -1.3);
  assert.equal(p.canEnter(), true, 'standing next to it outside');
});

test('camera passes under the lintel from either side without lowering the entire shop ceiling', () => {
  for (const sign of [-1,1]) {
    const cam = at(2.4, sign * 2), head = at(2.4, -sign);
    assert.ok(L.doorCeiling(cam, head) < L.FL + L.DOOR.h - .15);
    assert.equal(L.doorCeiling(at(2.4, 3), at(2.4, 5)), null);
    assert.equal(L.doorCeiling(at(8, .2), at(8, 2)), null);
  }
});

test('in the shop the view never turns by itself, and the lens never leaps', () => {
  const colliders = scene(), wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
  const shop = { ...world, doorCeiling: L.doorCeiling, doorNear: L.doorNear };
  const look = { x: 0, y: 0 }, input = { consumeLook: () => look, consumeWheel: () => 0 };
  for (const route of [[[2.4, -4], [2.4, 1.4], [3.7, 2.7], [7.9, 2.75]], [[7.9, 2.75], [3.7, 2.7], [2.4, 1.4], [2.4, -4]], [[11.8, 4.4], [24.8, 4.4], [24.8, 7], [11.8, 7]], [[24.8, 7], [25.6, 2], [28, 1.4]]]) {
    const camera = { fov: 58, position: { set(x, y, z) { Object.assign(this, { x, y, z }); } }, lookAt(x, y, z) { this.t = { x, y, z }; }, updateProjectionMatrix() {} };
    const rig = new CameraRig(camera, shop, colliders), p = spawn(colliders, ...route[0]);
    let last = null, frame = 0, hidden = 0;
    const tick = () => {
      look.x = Math.cos(frame++ / 40) * 14;
      p.state.render = { position: { ...p.state.position }, yaw: 0 };
      rig.update(1 / 60, 'foot', { player: p }, input);
      const c = camera.position, q = p.state.position, now = { x: c.x - q.x, y: c.y - q.y, z: c.z - q.z };
      const off = wrap(Math.atan2(camera.t.x - c.x, camera.t.z - c.z) - rig.yaw);
      const [u, v] = L.toLocal(q.x, -q.z), where = `u ${u.toFixed(1)} v ${v.toFixed(1)}`;
      assert.ok(Math.abs(off) < 0.05, `view turned ${(off * 57.3).toFixed(0)} deg away from the mouse at ${where}`);
      if (last && frame > 60) assert.ok(Math.hypot(now.x - last.x, now.y - last.y, now.z - last.z) < 0.75, `lens leapt at ${where}`);
      if (rig.hideDriver) hidden++;
      last = now;
    };
    for (let i = 0; i < 60; i++) tick();
    for (const [u, v] of route.slice(1)) {
      const goal = at(u, v);
      for (let i = 0; i < 900; i++) {
        const s = p.state.position, dx = goal.x - s.x, dz = goal.z - s.z;
        if (Math.hypot(dx, dz) < 0.35) break;
        p.step(1 / 60, { dirX: dx, dirZ: dz }); tick();
      }
    }
    assert.ok(hidden < frame * 0.06, `player hidden in ${hidden} of ${frame} frames`);
  }
});

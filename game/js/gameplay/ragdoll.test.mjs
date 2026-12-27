import test from 'node:test';
import assert from 'node:assert/strict';
import {Ragdoll} from './ragdoll.js';

const pose = () => { const o = {head: {x: 0, y: 1.62, z: .03}}; for (const [s, k] of [['l', 1], ['r', -1]]) Object.assign(o, {['hip_' + s]: {x: .11 * k, y: .93, z: 0}, ['sh_' + s]: {x: .19 * k, y: 1.42, z: 0}, ['el_' + s]: {x: .24 * k, y: 1.18, z: -.02}, ['ha_' + s]: {x: .25 * k, y: .94, z: .04}, ['kn_' + s]: {x: .11 * k, y: .52, z: .02}, ['fo_' + s]: {x: .11 * k, y: .08, z: 0}}); return o; };
const random = () => { let s = 7; return () => (s = s * 16807 % 2147483647) / 2147483647; };
const env = {ground: () => 0, push: (x, z) => ({x, z})};
const run = (doll, t, each) => { for (let i = 0; i < t * 60; i++) { doll.update(1 / 60); each?.(i / 60); } };
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);

test('ragdoll: leci wysoko i daleko, im szybciej tym dalej, po czym się uspokaja', () => {
  let last = 0;
  for (const kmh of [10, 30, 60, 100]) {
    const d = new Ragdoll(pose(), env, random()); d.launch(0, kmh / 3.6); run(d, 7);
    const c = d.center();
    assert.ok(c.z > last && c.z < 60, `${kmh} km/h: ${c.z.toFixed(1)} m`); last = c.z;
    assert.ok(d.peak < 6 && d.peak > (kmh > 25 ? 1.7 : 1), `${kmh}: szczyt ${d.peak.toFixed(2)}`);
    assert.ok(d.settled, 'leży'); assert.ok(c.y < .5, `tułów na ziemi ${c.y}`);
  }
});

test('ragdoll: kości się nie rozciągają, nic nie wpada pod ziemię, bez NaN', () => {
  const d = new Ragdoll(pose(), env, random()); d.launch(12, 9); let worst = 0, low = 9;
  run(d, 6, () => { for (const [a, b, len] of d.bones) worst = Math.max(worst, Math.abs(dist(d.p[a], d.p[b]) - len) / len); for (const p of Object.values(d.p)) { assert.ok(Number.isFinite(p.x + p.y + p.z)); low = Math.min(low, p.y); } });
  assert.ok(worst < .3, `rozciągnięcie ${worst.toFixed(2)}`); assert.ok(low > .03, `najniżej ${low}`);
});

test('ragdoll: ściana zatrzymuje ciało, woda je unosi', () => {
  const wall = {ground: () => 0, push: (x, z, r) => ({x, z: Math.min(z, 4 - r)})}, d = new Ragdoll(pose(), wall, random()); d.launch(0, 15);
  run(d, 6, () => { for (const p of Object.values(d.p)) assert.ok(p.z < 4.01); });
  const w = new Ragdoll(pose(), {ground: () => -2, water: () => 0}, random()); w.launch(0, 5); run(w, 6);
  assert.ok(w.wet && w.center().y > -.6, `unosi się ${w.center().y}`);
});

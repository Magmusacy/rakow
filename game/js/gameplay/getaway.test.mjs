import test from 'node:test';
import assert from 'node:assert/strict';
import {Getaway, path, along, right, dodge, freeSpot} from './getaway.js';

const store = () => { const d = {}; return {getItem: k => d[k] ?? null, setItem: (k, v) => { d[k] = v; }}; };

test('zielone Audi: kolejność stanów, zapis i powtórka', () => {
  const s = store(), g = new Getaway(s);
  assert.equal(g.to('scene'), false); assert.ok(g.fresh);
  for (const k of ['arriving', 'parked', 'scene', 'fled', 'away', 'parked']) assert.ok(g.to(k), k);
  assert.equal(g.times, 1); assert.equal(new Getaway(s).fresh, false);
  s.setItem('rakow.cmentarz', '{zepsute'); assert.equal(new Getaway(s).times, 0);
});

test('zielone Audi: trasa jest ciągła i omija auto gracza', () => {
  const l = path(right([[0, 0], [40, 0], [80, 10]], 1));
  for (let i = 1; i < l.p.length; i++) assert.ok(l.s[i] - l.s[i - 1] < 1.3);
  assert.ok(along(l, 20)[1] < -.8);                     // jazda na wschód, prawa strona to południe
  for (const car of [[40, -1.5], [40, -.5]]) {
    const d = dodge(l, car), near = Math.min(...d.p.map(q => Math.hypot(q[0] - car[0], q[1] - car[1])));
    assert.ok(near > 2.4, String(near)); assert.deepEqual(d.p[0], l.p[0]); assert.deepEqual(d.p.at(-1), l.p.at(-1));
  }
  assert.equal(dodge(l, [40, 30]), l);
  assert.equal(freeSpot([[0, 0], [9, 0], [18, 0]], [1, 0]), 1);
});

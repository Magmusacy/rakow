import test from 'node:test';
import assert from 'node:assert/strict';
import { Gates } from './gates.js';

const gate = () => ({ id: 's', x: 0, z: 0, axis: Math.PI / 2, width: 5, openAngle: 1, leaves: [{ hinge: [-2.5, 0], tip: [2.5, 0], sign: 1, slide: [5.2, 0] }] });
const run = (g, gates) => { for (let i = 0; i < 400; i++) gates.update(1 / 60); return g; };

test('a sliding leaf clears the opening and comes back', () => {
  const dynamic = new Map(), gates = new Gates([gate()], { setDynamic: (id, s) => dynamic.set(id, s), remove() {} });
  const g = gates.list[0];
  gates.toggle(g, true);
  run(g, gates);
  assert.deepEqual(dynamic.get('gate:s:0').a, [2.7, -0]);
  assert.equal(gates.hits(g, g.dir * g.openAngle, [[0, 0, 1]]), false);
  gates.toggle(g, false);
  run(g, gates);
  assert.deepEqual(dynamic.get('gate:s:0').a, [-2.5, -0]);
});

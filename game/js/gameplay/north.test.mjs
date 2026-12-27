// Obszar północny: granice jako suma prostokątów i ciągłość terenu na styku siatek.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { boxes, clampTo, covers, inside, room } from './bounds.js';

const world = (p) => new URL(`../../world/${p}`, import.meta.url);
const meta = JSON.parse(readFileSync(world('north/meta.json')));
const extra = meta.play.map(([x0, n0, x1, n1]) => [x0, -n1, x1, -n0]);
const list = boxes({ limit: 868, extra });

test('union limit: the old square alone behaves like before', () => {
  const plain = boxes({ limit: 900 });
  assert.equal(room(plain, 850, 0, 'x', 1), 50);
  assert.equal(room(plain, -850, 0, 'x', -1), 50);
  assert.equal(room(plain, 905, 0, 'x', 1), -5);
  assert.ok(!covers(plain, 881, 0, 20) && covers(plain, 879, 0, 20));
});

test('union limit: the road from the old square to Kraztrans has no wall', () => {
  const route = [[700, 850], [736, 896], [765, 927], [765, 945], [797, 1000], [842, 1079], [898, 1186], [925, 1185]];
  for (const [x, n] of route) assert.ok(inside(list, x, -n), `${x},${n}`);
  assert.ok(room(list, 736, -860, 'z', -1) > 400, 'northwards over the old edge');
  assert.ok(room(list, 898, -1186, 'x', 1) > 100, 'east of x = 868 in the yard');
  assert.equal(room(list, 920, -900, 'x', 1), -20); // poza granicą: ujemny zapas, z powrotem na zachód
  assert.deepEqual(clampTo(list, 1100, -1000), { x: 1068, z: -1000 });
  assert.ok(!inside(list, 0, -1000) && !inside(list, 1000, 0));
});

const grid = (file, w) => {
  const b = readFileSync(world(file));
  const u = new Uint16Array(b.buffer, b.byteOffset, b.length / 2);
  return (c, r) => u[r * (w + 1) + c] / 1000 - 10;
};

test('terrain: both height grids agree along the seam n = 900', () => {
  assert.ok(existsSync(world('north/height.bin')));
  const [x0, n0, x1, n1] = meta.rect;
  assert.equal(n0, 900);
  const old = grid('height.bin', 1800), north = grid('north/height.bin', x1 - x0);
  const patch = new Map(meta.patch);
  for (let x = x0; x <= 900; x++) {
    const i = x + 900, a = patch.has(i) ? patch.get(i) / 1000 - 10 : old(i, 0), b = north(x - x0, n1 - n0);
    assert.ok(Math.abs(a - b) < 0.002, `x ${x}: ${a} / ${b}`);
  }
});

test('terrain: no step in the heights along the road over the seam', () => {
  const [x0, , x1, n1] = meta.rect;
  const old = grid('height.bin', 1800), north = grid('north/height.bin', x1 - x0);
  const patch = new Map(meta.patch);
  const at = (x, n) => {
    if (n > 900) return north(x - x0, n1 - n);
    const i = (900 - n) * 1801 + x + 900;
    return patch.has(i) ? patch.get(i) / 1000 - 10 : old(x + 900, 900 - n);
  };
  const line = [[721, 875], [727.6, 885], [735.4, 896], [741, 909], [744.6, 922]];
  for (let k = 1; k < line.length; k++) {
    const [ax, an] = line[k - 1], [bx, bn] = line[k];
    const steps = Math.ceil(Math.hypot(bx - ax, bn - an));
    const h = (t) => at(Math.round(ax + ((bx - ax) * t) / steps), Math.round(an + ((bn - an) * t) / steps));
    for (let t = 0; t < steps; t++) assert.ok(Math.abs(h(t + 1) - h(t)) < 0.25, `segment ${k} step ${t}`);
  }
});

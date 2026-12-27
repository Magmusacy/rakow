import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {Backseat} from './backseat.js';
import {Sausage} from './sausage.js';

const lines = JSON.parse(readFileSync(new URL('../../../tools/voice_lines.json', import.meta.url)));
const drive = (b, seconds, s, each) => { const out = []; for (let i = 0; i < seconds * 30; i++) { each?.(i / 30); const id = b.update(1 / 30, s); if (id) { out.push(id); assert.ok(lines[id], 'brak kwestii ' + id); b.spoke(3); } } return out; };

test('wójt komentuje styl jazdy i się nie powtarza', () => {
  const fast = drive(new Backseat(() => .4), 60, {kmh: 75});
  assert.ok(fast.length >= 3 && fast.every(l => l.startsWith('r_fast')), fast.join());
  assert.equal(new Set(fast.slice(0, 3)).size, 3);
  assert.ok(drive(new Backseat(), 20, {kmh: 110})[0].startsWith('r_mad'));
  assert.ok(drive(new Backseat(), 20, {kmh: 9})[0].startsWith('r_slow'));
  assert.ok(drive(new Backseat(), 20, {kmh: -15})[0].startsWith('r_back'));
  assert.ok(drive(new Backseat(), 20, {kmh: 40, offroad: true})[0].startsWith('r_off'));
  assert.equal(drive(new Backseat(), 40, {kmh: 0}).length, 0, 'na postoju cisza');
});

test('potrącenie ma pierwszeństwo i przerywa inne zdanie', () => {
  const b = new Backseat(() => .1), said = drive(b, 4, {kmh: 75}, t => { if (Math.abs(t - 2) < .01) b.event('hit'); });
  assert.ok(said[0].startsWith('r_fast') && said[1].startsWith('r_hit'), said.join());
});

test('spokojna jazda: kilka komentarzy, bez gadania bez przerwy', () => {
  const n = drive(new Backseat(), 90, {kmh: 42}).length; assert.ok(n >= 2 && n <= 5, String(n));
});

test('kiełbasa: surowa, idealna albo zwęglona zależnie od obu stron', () => {
  const cook = (a, b) => { const s = new Sausage(); s.put(); for (let t = 0; t < a; t += .05) s.update(.05); assert.equal(s.press(), 'flip'); for (let t = 0; t < b; t += .05) s.update(.05); assert.equal(s.press(), 'take'); assert.equal(s.press(), null); return s.verdict; };
  assert.equal(cook(6.5, 6.5), 'ok'); assert.equal(cook(3, 6.5), 'raw'); assert.equal(cook(6.5, 3), 'raw'); assert.equal(cook(12, 6), 'burn');
});

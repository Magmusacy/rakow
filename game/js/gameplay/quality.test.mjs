import test from 'node:test';
import assert from 'node:assert/strict';
import {guess, advise, Pace} from './quality.js';

test('jakość: zalecenie po sprzęcie', () => {
  const pc = {memory: 8, cores: 8, webgpu: true}, on = (gpu, o) => guess({...pc, gpu, ...o});
  for (const [gpu, want] of [
    ['ANGLE (Apple, ANGLE Metal Renderer: Apple M3 Pro, Unspecified Version)', 'wysoka'], ['ANGLE (Apple, ANGLE Metal Renderer: Apple M1 Max, Unspecified Version)', 'wysoka'],
    ['ANGLE (Apple, ANGLE Metal Renderer: Apple M1, Unspecified Version)', 'średnia'], ['Apple GPU', 'średnia'],
    ['ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x2504) Direct3D11 vs_5_0 ps_5_0, D3D11)', 'wysoka'], ['ANGLE (NVIDIA, NVIDIA GeForce GTX 1050 Direct3D11)', 'średnia'], ['ANGLE (NVIDIA, NVIDIA GeForce MX150 Direct3D11)', 'niska'],
    ['ANGLE (AMD, AMD Radeon RX 6700 XT Direct3D11)', 'wysoka'], ['ANGLE (AMD, AMD Radeon RX 580 Direct3D11)', 'średnia'], ['ANGLE (AMD, AMD Radeon(TM) Graphics Direct3D11)', 'niska'],
    ['ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11)', 'niska'], ['ANGLE (Google, Vulkan (SwiftShader Device))', 'telefon'], ['', 'średnia']]) assert.equal(on(gpu), want, gpu);
  assert.equal(on('NVIDIA GeForce RTX 3060', {webgpu: false}), 'średnia'); assert.equal(on('NVIDIA GeForce RTX 3060', {memory: 4}), 'niska');
  assert.equal(on('Apple GPU', {touch: true}), 'telefon');
});

test('jakość: pomiar w grze obniża zalecenie, limit 30 kl./s nie', () => {
  assert.equal(advise('wysoka', 'wysoka'), 'średnia'); assert.equal(advise('niska', 'wysoka'), 'niska'); assert.equal(advise('wysoka', null), 'wysoka'); assert.equal(advise('wysoka', 'telefon'), 'wysoka');
  const run = (...a) => { const p = new Pace(); return Array.from({length: 9}, () => p.add(...a)).find(Boolean) ?? null; };
  assert.equal(run(30, 6, .72), 'heavy'); assert.equal(run(30, 6, .9), null); assert.equal(run(33.3, .5, .72), null); assert.equal(run(16.7, 1, 1), 'fine');
});

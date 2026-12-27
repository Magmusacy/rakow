// Wersja publikowana trzyma zasoby w kilku paczkach pack/*.bin (spis: <script id="packs"> w index.html), modele i dane
// dodatkowo spakowane gzipem (tools/build.mjs). Reszta gry prosi o zwykłe ścieżki i nic o tym nie wie.
const get = window.fetch.bind(window), spis = document.getElementById('packs'), PACKS = spis ? JSON.parse(spis.textContent) : null, open = new Map(), root = new URL('.', document.baseURI).href;
const pull = async (input, init) => { // zerwane połączenie lub błąd serwera: jeszcze dwie próby z krótką przerwą
  let r, err; for (let k = 0; k < 3; k++) { if (k) await new Promise(f => setTimeout(f, 350 * k)); try { err = null; r = await get(input, init); if (r.ok || r.status === 404) break; } catch (e) { err = e; if (init?.signal?.aborted) break; } }
  if (err) throw err; return r; };
import {LEVELS, guess, advise} from './gameplay/quality.js';
// licznik pobierania dla paska postępu: paczki startowe (oznaczone w spisie) liczone w bajtach
export const meter = {on: null};
// telefon (ekran dotykowy) dostaje małe tekstury z osobnych paczek; wybór jakości: główny plik main.js
export const TOUCH = matchMedia('(pointer: coarse)').matches && navigator.maxTouchPoints > 0 && Math.min(screen.width, screen.height) < 1100;
// zalecana jakość: nazwa karty z krótko żyjącego WebGL, poprawiona tym, co zmierzyła poprzednia gra (rakow.ciezka)
const card = () => { try { const g = document.createElement('canvas').getContext('webgl'), e = g.getExtension('WEBGL_debug_renderer_info'), n = g.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : g.RENDERER); g.getExtension('WEBGL_lose_context')?.loseContext(); return '' + n; } catch { return ''; } };
export const HEAVY = (() => { try { return localStorage.getItem('rakow.ciezka'); } catch { return null; } })();
export const BEST = advise(guess({touch: TOUCH, gpu: card(), memory: navigator.deviceMemory, cores: navigator.hardwareConcurrency, webgpu: !!navigator.gpu}), HEAVY);
export const quality = () => { const h = new URLSearchParams(location.hash.slice(1).replace(/;/g, '&')).get('q'); let s = null; try { s = localStorage.getItem('rakow.q'); } catch {} return [h, s].find(k => LEVELS.includes(k)) || BEST; };
const TEL = quality() === 'telefon', START = PACKS?.[TEL ? '#tel' : '#start'] ?? null; let got = 0; const total = START ? START.reduce((a, s) => a + s[1], 0) : 0, names = new Set(START?.map(s => s[0]));
const body = async (r, name) => { if (!names.has(name) || !r.body) return r.arrayBuffer(); const parts = [], rd = r.body.getReader(); let n = 0; for (;;) { const {done, value} = await rd.read(); if (done) break; parts.push(value); n += value.length; got += value.length; meter.on?.(got, total); } const o = new Uint8Array(n); let i = 0; for (const p of parts) { o.set(p, i); i += p.length; } return o.buffer; };
// dźwięki i dalsze dzielnice nie zabierają łącza przed startem (z bezpiecznikiem, gdyby coś na nie czekało)
let openGate; const gate = new Promise(r => { openGate = r; }); export const ready = () => openGate(); if (START) setTimeout(ready, 60000);
const pack = name => { if (!open.has(name)) { const p = (names.has(name) || !START ? Promise.resolve() : gate).then(() => pull(root + name)).then(r => { if (!r.ok) throw new Error(name + ' ' + r.status); return body(r, name); }); p.catch(() => open.delete(name)); open.set(name, p); } return open.get(name); };
const TYPES = {json: 'application/json', jpg: 'image/jpeg', png: 'image/png', webp: 'image/webp', mp3: 'audio/mpeg', wav: 'audio/wav'};
const unzip = (b, type) => { const h = new Uint8Array(b, 0, Math.min(2, b.byteLength)), headers = type ? {'content-type': type} : {}; return h[0] === 0x1f && h[1] === 0x8b ? new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip')), {status: 200, headers}) : new Response(b, {status: 200, headers}); };
export const release = () => open.clear(); // po wczytaniu gry paczki nie muszą zajmować pamięci
window.fetch = async (input, init) => {
  const url = typeof input === 'string' ? input : input.url || String(input);
  if (PACKS) { const full = new URL(url, document.baseURI).href.split(/[?#]/)[0], key = full.startsWith(root) && decodeURI(full.slice(root.length)), e = key && ((TEL && PACKS[key.replace('assets/', 'assets/tel/')]) || PACKS[key]); if (e) return unzip((await pack(e[0])).slice(e[1], e[1] + e[2]), TYPES[url.split('.').pop()]); }
  const r = await pull(input, init); return !r.ok || !/\.(glb|bin)(\?|$)/.test(url) ? r : unzip(await r.arrayBuffer());
};

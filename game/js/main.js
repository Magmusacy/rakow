// Raków: składanie świata i główna pętla
import {release, ready, meter, quality, TOUCH, BEST, HEAVY} from './unpack.js';
import {LEVELS, Pace} from './gameplay/quality.js';
import {later} from './stages.js';
import * as THREE from 'three/webgpu';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js';
import {makeEnv, sunDir, uFog, SUN_COLOR} from './env.js';
import {Materials} from './materials.js';
import {Terrain} from './terrain.js';
import {Vegetation, Grass, uWind, uBody} from './veg.js';
import {waterMaterial} from './water.js';
import {Post} from './post.js';
import * as Ext from './extras.js';
import {setupNorth, villageVisibility} from './north.js';

const $ = i => document.getElementById(i), H = new URLSearchParams(location.hash.slice(1).replace(/;/g, '&')), DEV = H.has('dev') || H.has('shot');
const fail = m => { $('err').hidden = false; $('err').textContent = m; console.error(m); };
addEventListener('error', e => DEV && fail(e.message + ' ' + (e.filename || '') + ':' + e.lineno)); addEventListener('unhandledrejection', e => DEV && fail('' + (e.reason?.stack || e.reason)));
const Q = {
  // telefon: wybierany sam na ekranach dotykowych; tex = największy bok tekstury (pamięć), quick = mniej ludzi i aut
  telefon: {mpx: .75, dpr: 1, shadow: 1024, cascades: 2, shadowFar: 70, ao: false, aoScale: .5, aoSamples: 8, shafts: false, blur: 3, sharpen: false, grass: .16, veg: .4, ground: 512, aniso: 2, tex: 512, orto: 1024},
  niska: {mpx: 1.6, dpr: .75, shadow: 1024, cascades: 2, shadowFar: 120, ao: false, aoScale: .5, aoSamples: 8, shafts: false, blur: 5, sharpen: true, grass: .35, veg: .6, ground: 512, aniso: 2},
  średnia: {mpx: 2.4, dpr: 1, shadow: 1536, cascades: 3, shadowFar: 190, ao: true, aoScale: .5, aoSamples: 8, shafts: true, blur: 7, sharpen: true, grass: .65, veg: .8, ground: 1024, aniso: 4},
  wysoka: {mpx: 3.7, dpr: 1.25, shadow: 2048, cascades: 4, shadowFar: 300, ao: true, aoScale: .5, aoSamples: 12, shafts: true, blur: 9, sharpen: true, grass: 1, veg: 1, ground: 1024, aniso: 8}};
let qn = quality(); if (!Q[qn]) qn = 'wysoka'; const q = Q[qn];
// wybór jakości: wszystkie poziomy naraz; zalecana kasuje własny wybór, więc gra dalej dobiera ją sama
const ABOUT = {telefon: 'najlżejsza', niska: 'starszy laptop', średnia: 'zwykły komputer', wysoka: 'mocny komputer'};
for (const k of LEVELS) { const b = document.createElement('button'); b.type = 'button'; b.dataset.q = k; b.setAttribute('aria-pressed', k === qn); b.innerHTML = `${k[0].toUpperCase() + k.slice(1)}<small>${ABOUT[k]}</small>${k === BEST ? '<em>zalecana</em>' : ''}`;
  b.onclick = () => { if (k === qn) return; try { if (k === BEST) localStorage.removeItem('rakow.q'); else localStorage.setItem('rakow.q', k); } catch {} if (H.has('q')) { H.delete('q'); history.replaceState(null, '', '#' + H); } $('play').disabled = true; $('play').textContent = 'Zmieniam jakość…'; location.reload(); }; $('jakosc').lastElementChild.appendChild(b); }
$('jakosc').firstElementChild.textContent = HEAVY && LEVELS.indexOf(HEAVY) === LEVELS.indexOf(BEST) + 1 ? `Jakość obrazu. Poziom „${HEAVY}” ostatnio przycinał` : 'Jakość obrazu';

// mniejsze tekstury na telefonie: wszystkie obrazy (materiały, postacie, auta, rośliny) przechodzą przez createImageBitmap
if (q.tex) { const make = window.createImageBitmap.bind(window); window.createImageBitmap = async (src, ...o) => { const b = await make(src, ...o), m = Math.max(b.width, b.height), full = o.some(x => x?.full); if (!(src instanceof Blob) || full || m <= q.tex) return b;
  const k = q.tex / m, {imageOrientation, ...rest} = o.find(x => typeof x === 'object') ?? {}, s = await make(b, {...rest, resizeWidth: Math.max(1, Math.round(b.width * k)), resizeHeight: Math.max(1, Math.round(b.height * k)), resizeQuality: 'medium'}); b.close(); return s; }; }
const A = 'assets/', W = 'world/'; const steps = []; let done = 0;
const track = (p, w = 1) => { steps.push(w); return p.then(r => { done += w; $('bar').firstElementChild.style.width = 55 * done / steps.reduce((a, b) => a + b, 0) + '%'; return r; }); };
// pobieranie w wersji spakowanej: ile megabajtów z ilu
meter.on = (got, total) => { if (!window.WORLD?.ready && total > 3e6) $('play').textContent = got < total ? `Zwożę wieś… ${(got / 1e6).toFixed(0)} z ${(total / 1e6).toFixed(0)} MB` : 'Rozpalam grill…'; };
const mark = t => { (window.STAGE ??= []).push(t + '@' + (performance.now() | 0)); };
const optional = async (name, f) => { try { return await f(); } catch (e) { console.warn('pominięto', name, e); if (DEV) (window.MISSING ??= []).push(name + ': ' + e.message); return null; } };

async function boot() {
  if (!navigator.gpu) console.warn('brak WebGPU, próbuję WebGL2');
  const canvas = $('c'), renderer = new THREE.WebGPURenderer({canvas, antialias: false, powerPreference: 'high-performance', trackTimestamp: H.has('prof')}); mark('start'); await renderer.init(); mark('renderer');
  // potoki GPU tworzone w tle: bez tego pierwsza klatka na świeżej przeglądarce zamraża stronę na kilkadziesiąt sekund.
  // three pomija rysowanie obiektów, których potok jeszcze nie jest gotowy; mapy otoczenia liczą się raz, więc zostają synchroniczne
  const gpu = {made: 0, wait: 0}, B = renderer.backend, make = B.createRenderPipeline.bind(B), gl2 = B.isWebGLBackend ? B.gl : null;
  B.createRenderPipeline = (ro, promises) => { if (promises || /PMREM|Equirect|Cube/i.test((ro.material.name || '') + ro.material.type)) return make(ro, promises); const own = []; make(ro, own); gpu.made++; gpu.wait++; let timer = 0; const gone = gl2 ? [new Promise(f => { timer = setInterval(() => { if (!gl2.isProgram(B.get(ro.pipeline)?.programGPU)) f(); }, 400); })] : []; Promise.race([Promise.allSettled(own), ...gone]).then(() => { clearInterval(timer); gpu.wait--; }); };
  // WebGL2: shader usunięty w trakcie kompilacji nigdy nie zgłasza gotowości; start czekał wtedy pełne dwie minuty
  if (gl2) { const ask = gl2.getProgramParameter.bind(gl2); gl2.getProgramParameter = (p, k) => k === 0x91b1 && !gl2.isProgram(p) ? false : ask(p, k); }
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; renderer.toneMapping = THREE.NoToneMapping;
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(58, 1, .12, 9000);
  // rozdzielczość: budżet pikseli na jakość, a res.k schodzi (do 72%), gdy karta nie nadąża, i ostrożnie wraca, gdy ma zapas
  const pace = new Pace(), judge = (m, sd) => { // płynność w trakcie gry, po doczytaniu dzielnic; zapis dla następnego startu
    if (!window.LATE || !$('start').classList.contains('gone') || document.hidden || qn === 'telefon') return; const v = pace.add(m, sd, res.k);
    try { if (v === 'heavy') localStorage.setItem('rakow.ciezka', qn); if (v === 'fine' && LEVELS.indexOf(localStorage.getItem('rakow.ciezka')) <= LEVELS.indexOf(qn)) localStorage.removeItem('rakow.ciezka'); } catch {} };
  const res = {k: 1, top: 1, t: 0, sq: 0, n: 0, good: 0}; const adapt = ms => { if (ms > 120 || H.get('dpr') || H.get('shot') || !world.ready) return; res.t += ms; res.sq += ms * ms; if (++res.n < 90) return; const m = res.t / res.n; judge(m, Math.sqrt(Math.max(0, res.sq / res.n - m * m))); res.t = res.sq = res.n = 0;
    if (m > 21 && res.k > .72) { if (res.good < 0) res.top = res.k * .9; res.k = Math.max(.72, res.k * (m > 30 ? .78 : .88)); res.good = 0; size(); } else if (m < 17.5 && res.k < res.top - .02) { if (++res.good > 3) { res.k = Math.min(res.top, res.k * 1.1); res.good = -4; size(); } } else if (res.good < 0) res.good++; };
  const size = () => { const w = innerWidth, h = innerHeight, d = Math.min(q.dpr, Math.sqrt(q.mpx * 1e6 / (w * h))) * res.k; renderer.setPixelRatio(+H.get('dpr') || d); renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); env?.csm.updateFrustums(); };
  let env = await track(makeEnv(A, scene, camera, q)); mark('env'); const mats = await new Materials(A, q.aniso).init(), gl = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const staticVillage = [];
  const glb = async (f, o) => { const g = await gl.loadAsync(A + f); mats.apply(g.scene, o); g.scene.traverse(m => { m.matrixAutoUpdate = false; m.updateMatrix(); }); g.scene.updateMatrixWorld(true); scene.add(g.scene); if (f !== 'podole10_gate.glb') staticVillage.push(g.scene); if (f.startsWith('facades_')) g.scene.traverse(m => { if (m.isMesh && /^facades_d_/.test(m.name || m.parent?.name)) { m.geometry.computeBoundingSphere(); const b = m.geometry.boundingSphere.clone().applyMatrix4(m.matrixWorld); details.push({m, c: b.center, r: b.radius + DETAIL}); } }); return g; };
  // drobne części fasad (firanki, kraty, balustrady) rysujemy tylko z bliska
  const DETAIL = 100, details = [], cull = p => { for (const d of details) d.m.visible = d.c.distanceToSquared(p) < d.r * d.r; };
  const terrain = new Terrain(); await track(terrain.load(A, W, q), 6); scene.add(terrain.group); mark('teren');
  const world = window.WORLD = {limit: 868, details, res, THREE, scene, camera, renderer, terrain, env, mats, heightAt: (x, z) => terrain.heightAt(x, z), surfaceAt: (x, z) => terrain.surfaceAt(x, z), waterAt: () => null, gates: [], decks: []};
  const json = async f => { const r = await fetch(W + f); if (!r.ok) throw Error(f + ' ' + r.status); return r.json(); };
  world.map = await track(optional('map', () => json('map.json'))) || {roads: [], decks: []}; const colliders = await optional('colliders', () => json('colliders.json')) || [];
  const grass = new Grass(terrain, q); scene.add(grass.group); const veg = new Vegetation(q); scene.add(veg.group);
  // nawierzchnie leżące na terenie (także obszaru północnego)
  const drawRoads = root => { mats.apply(root, {cast: false}); root.traverse(m => { if (m.isMesh) { const k = m.material = m.material.clone(); k.transparent = true; k.depthWrite = false; k.polygonOffset = true; k.polygonOffsetFactor = -2; k.polygonOffsetUnits = -4; const {vertexColor} = TSL; k.opacityNode = vertexColor().a; m.renderOrder = -5 + (m.name.includes('paint') ? 1 : 0); } }); };
  const all = await optional('village', () => json('village.json')) || [], tiles = all.filter(t => later(t) < 0), rest = all.filter(t => later(t) >= 0).sort((a, b) => later(a) - later(b));
  await Promise.all([
    track(optional('roads', async () => { const g = await gl.loadAsync(W + 'roads.glb'); drawRoads(g.scene); staticVillage.push(g.scene); scene.add(g.scene); world.roads = g.scene; }), 2),
    track(optional('water', async () => { const g = await gl.loadAsync(W + 'water.glb'), m = waterMaterial(env.airColor, env.skyColor); g.scene.traverse(o => { if (o.isMesh) { o.material = m; o.renderOrder = 2; } }); scene.add(g.scene); world.water = g.scene; })),
    track(optional('podole10', () => glb('podole10.glb')), 2), track(optional('gate', async () => { world.gateScene = (await glb('podole10_gate.glb')).scene; })), track(optional('landmarks', () => glb('landmarks.glb')), 2),
    track(optional('fences', async () => { const g = await gl.loadAsync(W + 'fences.glb'); mats.apply(g.scene); staticVillage.push(g.scene); scene.add(g.scene); })), track(optional('props', async () => { const g = await gl.loadAsync(W + 'props.glb'); mats.apply(g.scene); staticVillage.push(g.scene); scene.add(g.scene); })),
    ...tiles.map(t => track(optional(t, () => glb(t)))), track(optional('veg', () => veg.load(A, W, mats, H.get('veg') || 'veg')), 5)]);
  const cullVillage = villageVisibility(staticVillage, q);
  // dalsze dzielnice: po jednej, siatki odsłaniane po kilka na klatkę, żeby wysyłka na kartę nie szarpała
  const fresh = []; world.reveal = () => { for (let i = 0, v = 0; fresh.length && i < 3 && v < 60000; i++) { const m = fresh.shift(); m.visible = true; v += m.geometry.attributes.position.count; } };
  const streamRest = async () => { const t0 = performance.now(); for (const t of rest) { await optional(t, async () => { const g = await glb(t), list = []; g.scene.traverse(m => { if (m.isMesh) { list.push(m); m.visible = false; } }); cullVillage.add(g.scene); fresh.push(...list); while (fresh.length) await new Promise(r => setTimeout(r, 50)); }); } mats.ready().then(() => { window.LATE = {pliki: rest.length, ms: Math.round(performance.now() - t0)}; release(); }); };
  const north = await optional('północ', () => setupNorth({scene, terrain, world, mats, gl, A, W, q, colliders, drawRoads, optional}));
  mark('zasoby'); let game = null; game = await track(optional('gra', () => Ext.setup(world, north?.colliders ?? colliders, {A, W, $, H, q, gl})), 4);
  if (!game) throw new Error('Brakuje części plików gry. Odśwież stronę.');
  await track(mats.ready(), 3);
  const dogs = await optional('psy', async () => (await import('./dogs.js')).makeDogs({world, game, gl, A, W, camera}));
  mark('tekstury'); const post = new Post(renderer, scene, camera, q); world.post = post; for (const o of game.movers) post.moving(o); size(); addEventListener('resize', size);
  const cam = H.get('shot'); let free = null; if (cam) { const [x, y, z, yaw, pitch, fov] = cam.split(',').map(Number); free = {x, y, z, yaw, pitch}; if (fov) { camera.fov = fov; camera.updateProjectionMatrix(); } }
  const put = () => { const f = free; camera.position.set(f.x, f.y < 0 ? f.y : world.heightAt(f.x, f.z) + f.y, f.z); const a = f.yaw * Math.PI / 180, p = f.pitch * Math.PI / 180; camera.lookAt(camera.position.x + Math.sin(a) * Math.cos(p), camera.position.y + Math.sin(p), camera.position.z - Math.cos(a) * Math.cos(p)); };
  world.view = (x, y, n, yaw, pitch = 0, fov = 58) => { free = {x, y, z: -n, yaw, pitch}; camera.fov = fov; camera.updateProjectionMatrix(); world.settle = 0; }; world.unview = () => { free = null; };
  const t0 = performance.now(); let last = t0, frames = 0, ft = 0; const step = now => {
    const dt = Math.min((now - last) / 1000, .1); adapt(now - last); last = now; if (free) put(); else game?.update(dt); if (free) game?.idle?.(dt); dogs?.update(dt);
    camera.updateMatrixWorld(); const p = camera.position; env.follow(p); terrain.update(p); const tv = performance.now(); veg.update(camera); world.vegMs = Math.max((world.vegMs || 0) * .995, performance.now() - tv); if (frames % 10 === 0) { cull(p); cullVillage(p); } if (frames % 30 === 0) game?.parked?.(p); const b = game?.body || p; uBody.value.set(b.x, b.y + 1.1, b.z, free ? 0 : 1); grass.update(p, b, game?.pushRadius || .6, camera); north?.update(p, b, game?.pushRadius || .6, camera);
    post.u.blur.value = free ? 0 : THREE.MathUtils.clamp(.4 * THREE.MathUtils.smoothstep(Math.abs(game?.game?.car?.state.speed || 0) * (game?.game?.mode === 'car' ? 1 : 0), 9, 30) * (1 / 60) / Math.max(dt, .008), 0, .5); post.render(); world.reveal(); if (frames < 2) mark('klatka' + frames); frames++; world.settle = (world.settle || 0) + 1; ft = ft * .95 + (now - (step.p || now)) * .05; step.p = now;
    if (DEV && frames % 20 === 0) { $('fps').hidden = false; const i = renderer.info.render; $('fps').textContent = `${(1000 / ft).toFixed(0)} fps  ${ft.toFixed(1)} ms  ${i.drawCalls} dc  ${(i.triangles / 1e6).toFixed(2)} M tri\n${p.x.toFixed(1)}, ${p.y.toFixed(1)}, n ${(-p.z).toFixed(1)}`; world.ms = ft; } };
  if (!free) game?.intro?.(); else $('start').style.display = $('by').style.display = 'none';
  renderer.setAnimationLoop(step);
  $('play').textContent = 'Dmucham w węgle…'; const g0 = performance.now(); for (let calm = 0; calm < 4 && performance.now() - g0 < 120000;) { await new Promise(r => setTimeout(r, 60)); if (frames < 2) continue; calm = gpu.wait ? 0 : calm + 1; $('bar').firstElementChild.style.width = 55 + 45 * (gpu.made - gpu.wait) / Math.max(gpu.made, 1) + '%'; } mark('potoki ' + gpu.made);
  $('veil').style.opacity = 0; $('play').disabled = false; $('play').textContent = 'Wchodzę w to'; $('bar').style.opacity = 0; $('play').focus();
  $('play').onclick = () => { $('start').classList.add('gone'); if (TOUCH) document.documentElement.requestFullscreen?.().then(() => screen.orientation?.lock?.('landscape')).catch(() => {}); canvas.focus(); game?.start?.(); }; world.ready = true; ready(); streamRest(); world.loadMs = performance.now(); if (H.has('go')) $('play').click();
}
import * as TSL from 'three/tsl';
boot().catch(e => fail('Nie udało się uruchomić gry.\n' + (e.stack || e)));

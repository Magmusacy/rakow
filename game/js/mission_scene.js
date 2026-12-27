// Misja „Grill u wójta” w świecie: wójt i kasjerka, przerywniki, głosy, czteropak, znaczniki, HUD i mapa.
// Logika (stany, cele, trasa) w mission.js.
import * as THREE from 'three/webgpu';
import {uniform} from 'three/tsl';
import {Locomotor} from './locomotion.js';
import {Mission, route, drivingRoute} from './mission.js';
import {Actor, ease, clamp} from './mission_actor.js';
import {sunDir} from './env.js';
import {setupGrill} from './grill_scene.js';
import {setupCemetery} from './cemetery_scene.js';

const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), Q = () => new THREE.Quaternion();
const rad = Math.PI / 180, yawOf = compass => Math.PI - compass * rad, dirOf = yaw => V(Math.sin(yaw), 0, Math.cos(yaw));
const NAMES = {wojt: 'Wójt gminy Raków', gracz: 'Ty', kasjerka: 'Kasjerka'};
// środek rynku, na wschód od fontanny; wójt patrzy na południowy zachód (boki twarzy w słońcu)
const WOJT = {x: 47, n: 189, facing: 212};
// obrys budynku Dino (blender/markets.py)
const DINO = [[398, 415], [390.1, 405.5], [424.8, 376.9], [432.6, 386.4]];
// zapas, gdyby nie było world/dino_spots.json: przed wejściem
const SPOTS = {door: {x: 431.4, n: 389.4, yaw: 219.6}, beer: {x: 431.9, n: 393.5, yaw: 219.6}, till: {x: 433.6, n: 390.6, yaw: 219.6}, cashier: {x: 432.6, n: 389.3, yaw: 39.6}, parking: {x: 421.6, n: 411.5, yaw: 39.6}};
const inPoly = (x, n, p) => { let r = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > n) !== (p[j][1] > n) && x < (p[j][0] - p[i][0]) * (n - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) r = !r; return r; };

// przerywniki: [mówca, kwestia | zdarzenie, ujęcie]
const SCRIPTS = {
  intro: [['walk', 3.4, 'approach'], ['line', 'a1', 'otsW'], ['five', 2.0, 'five'], ['line', 'a2', 'otsP'], ['line', 'a3', 'otsW'], ['line', 'a4', 'cuW'], ['line', 'a5', 'cuP'], ['line', 'a6', 'two'], ['line', 'a7', 'cuW'], ['line', 'a8', 'otsP'], ['line', 'a9', 'wide']],
  outro: [['walk', 2.6, 'approach'], ['line', 'b1', 'otsW'], ['line', 'b2', 'otsP'], ['give', 2.2, 'two'], ['line', 'b3', 'cuW'], ['five', 2.0, 'five'], ['line', 'b4', 'otsW'], ['line', 'b5', 'otsP'], ['line', 'b6', 'two'], ['line', 'b7', 'wide']],
  pay: [['line', 't1', 'kOts'], ['line', 't2', 'kBack'], ['line', 't3', 'kOts'], ['line', 't4', 'kSide'], ['line', 't5', 'kBack'], ['beep', .7, 'kSide'], ['line', 't6', 'kOts']],
};
// ujęcia: [przód (od gracza do rozmówcy), bok (ku słońcu), wysokość] kamery i celu względem środka pary, kąt, dojazd
const SHOTS = {
  approach: {cam: [-3.6, 2.5, 1.75], to: [-2.5, 2.3, 1.65], at: [-.25, 0, 1.2], fov: 42},
  five: {cam: [-.12, 1.55, 1.66], to: [0, 1.28, 1.64], at: [0, 0, 1.55], fov: 34},
  otsW: {cam: [-1.55, .78, 1.76], to: [-1.42, .72, 1.74], at: [.38, -.02, 1.55], fov: 32},
  otsP: {cam: [1.5, .8, 1.78], to: [1.38, .74, 1.76], at: [-.38, -.02, 1.62], fov: 32},
  cuW: {cam: [-.62, .95, 1.6], to: [-.52, .88, 1.6], at: [.4, 0, 1.54], fov: 30},
  cuP: {cam: [.62, .95, 1.72], to: [.52, .88, 1.72], at: [-.4, 0, 1.64], fov: 30},
  two: {cam: [.1, 2.9, 1.5], to: [-.1, 2.65, 1.48], at: [0, 0, 1.22], fov: 40},
  wide: {cam: [-1.4, 3.6, 1.9], to: [-2.6, 7.2, 3.9], at: [0, 0, 1.15], fov: 46},
  kOts: {cam: [-1.6, .7, 1.95], to: [-1.45, .66, 1.93], at: [.85, 0, 1.45], fov: 34},
  kBack: {cam: [1.15, .9, 1.9], to: [1.1, .84, 1.88], at: [-.8, 0, 1.4], fov: 42},
  kSide: {cam: [-.55, 1.95, 2.15], to: [-.45, 1.8, 2.08], at: [.05, 0, 1.15], fov: 44},
};

const CSS = `
#keys:not([hidden])~#subs,#keys:not([hidden])~#skip{display:none}
#cine{position:fixed;inset:0;pointer-events:none;z-index:4}#cine i{position:absolute;left:0;right:0;height:11vh;background:#000;transition:transform .5s ease}#cine i:first-child{top:0;transform:translateY(-100%)}#cine i:nth-child(2){bottom:0;transform:translateY(100%)}#cine.on i{transform:none}
#subs{position:fixed;left:50%;transform:translateX(-50%);bottom:12.5vh;width:min(760px,88vw);text-align:center;font-size:21px;line-height:1.35;font-weight:500;text-shadow:0 1px 3px #000,0 0 14px #000c;z-index:6;pointer-events:none}#subs b{display:block;font-size:14px;font-weight:650;color:#ffd58a;margin-bottom:2px}
body:not(.cine) #subs{bottom:74px}
#skip{position:fixed;right:28px;bottom:3.4vh;font-size:14px;z-index:6;opacity:0;pointer-events:none;background:none;color:#fff6e6;padding:4px 8px;font-weight:500}#cine.on~#skip{opacity:.85;pointer-events:auto}
#fade{position:fixed;inset:0;background:#000;opacity:0;pointer-events:none;z-index:5}
#quest{position:fixed;left:28px;top:40px;max-width:min(360px,52vw);padding:10px 14px 11px;border-left:3px solid #ffd58a;background:#12100c80;border-radius:0 8px 8px 0;text-shadow:0 1px 6px #000a;pointer-events:none;z-index:2;font-size:16px;line-height:1.3;transition:opacity .4s}#quest small{display:block;font-size:12px;letter-spacing:.04em;color:#ffd58a;margin-bottom:2px}#quest em{font-style:normal;opacity:.75;font-size:14px;margin-left:8px;font-variant-numeric:tabular-nums}
#done{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;background:radial-gradient(#12100cb0,#12100c20 70%,#0000);z-index:7;pointer-events:none;opacity:0;transition:opacity .7s;text-align:center}#done.on{opacity:1}#done h2{margin:0;font-size:clamp(44px,8vw,96px);letter-spacing:-.035em;color:#fff3dc;text-shadow:0 4px 30px #000b}#done p{margin:8px 0 0;font-size:20px;text-shadow:0 1px 8px #000}
#tag{position:fixed;transform:translate(-50%,-100%);font-size:13px;font-weight:600;white-space:nowrap;text-shadow:0 1px 6px #000,0 0 3px #000;pointer-events:none;z-index:2}
body.cine .hud,body.cine #reset,body.cine #quest,body.cine #tag,body.bigmap #quest,body.bigmap #tag{display:none!important}
@media(max-width:700px){#quest{left:14px;top:146px}#subs{font-size:17px}}`;

export async function setupMission({world, G, game, input, camera, gl, A, W, pman, Character, snd, loco, P, playerGltf, C, $}) {
  if (!P || !loco?.ok || !playerGltf) return null;
  const {scene} = world, style = document.createElement('style'); style.textContent = CSS; document.head.appendChild(style);
  const el = (id, tag = 'div', html = '') => { const e = document.createElement(tag); e.id = id; e.innerHTML = html; document.body.appendChild(e); return e; };
  const cine = el('cine', 'div', '<i></i><i></i>'), skipBtn = el('skip', 'button', '<kbd>spacja</kbd> pomiń'), fade = el('fade'), subs = el('subs'), quest = el('quest'), done = el('done'), tag = el('tag');
  quest.hidden = true; tag.hidden = true;

  const data = async f => { try { const r = await fetch(f); return r.ok ? await r.json() : null; } catch { return null; } };
  const [wg, kg, spotsFile, voice] = await Promise.all([gl.loadAsync(A + 'people/wojt.glb'), gl.loadAsync(A + 'people/kasjerka.glb'), data(W + 'dino_spots.json'), data(A + 'voice/voice.json')]);
  const spots = {...SPOTS, ...(spotsFile || {})};
  const m = new Mission(); let started = false;

  const sun = sunDir;
  const groundAt = (x, z, y) => (world.walkAt || world.heightAt)(x, z, y ?? world.heightAt(x, z) + .6);
  const make = (gltf, key, x, n, yaw, h) => {
    const c = new Character(gltf, pman.characters[key], scene), a = new Actor(c, new Locomotor(c, world), gltf);
    const y = Number.isFinite(h) ? h : groundAt(x, -n);
    c.root.position.set(x, y, -n); c.root.rotation.set(0, yaw, 0); c.clip('idle'); c.mix.update(.01); a.base = y; a.yaw = a.home = yaw; a.buildFace();
    // jak przechodnie: poza kadrem i poza kaskadą cienia nie są rysowani
    const sphere = new THREE.Sphere(V(0, .9, 0), 1.4); c.root.traverse(o => { if (o.isSkinnedMesh) { o.frustumCulled = true; o.boundingSphere = sphere; } });
    return a;
  };
  const wojt = make(wg, 'wojt', WOJT.x, WOJT.n, yawOf(WOJT.facing)), kasia = make(kg, 'kasjerka', spots.cashier.x, spots.cashier.n, yawOf(spots.cashier.yaw), spots.cashier.h);
  const player = new Actor(P, loco, playerGltf); player.buildFace();
  const actors = {wojt, gracz: player, kasjerka: kasia};

  // czteropak: kopia tego z półki Dino (początek w uchwycie); poza sklepem bez własnego świecenia
  const shelf = scene.getObjectByName('beer_pickup'), beerGlow = uniform(.45); if (!shelf) return null;
  const beer = shelf.clone(true); beer.name = 'czteropak'; beer.visible = false; scene.add(beer);
  { const cache = new Map(); beer.traverse(o => { if (!o.isMesh) return; let mat = cache.get(o.material); if (!mat) { mat = o.material.clone(); if (o.material.colorNode) { const c = o.material.colorNode; mat.emissiveNode = c.rgb.mul(beerGlow); } else mat.emissive.set(0x3a2c16); cache.set(o.material, mat); } o.material = mat; o.castShadow = true; }); }
  const beerState = {gift: false};
  world.dino?.light?.(kasia.root, .42);

  // znacznik celu: żółty grot nad miejscem, widoczny z daleka
  const marker = new THREE.Group(), mm = new THREE.MeshBasicNodeMaterial({color: 0xffc23d, depthTest: false, transparent: true, opacity: .95});
  { const tip = new THREE.Mesh(new THREE.ConeGeometry(.17, .34, 4), mm); tip.rotation.x = Math.PI; const gem = new THREE.Mesh(new THREE.OctahedronGeometry(.1), mm); gem.position.y = .3; for (const o of [tip, gem]) { o.renderOrder = 50; o.castShadow = false; marker.add(o); } }
  marker.visible = false; scene.add(marker);

  // ---------- głosy
  let mode = 'mowa'; try { if (localStorage.getItem('rakow.voice') === 'bla') mode = 'bla'; } catch {}
  const buffers = new Map(); let playing = null;
  const audio = () => snd?.ctx && snd.graph ? snd : null;
  const buffer = async (id, md) => {
    const k = md + '_' + id; if (!buffers.has(k)) buffers.set(k, fetch(A + 'voice/' + k + '.mp3').then(r => r.arrayBuffer()).then(b => new (window.OfflineAudioContext || window.webkitOfflineAudioContext)(1, 1, 24000).decodeAudioData(b)).catch(e => { console.warn('głos', k, e.message); return null; }));
    return buffers.get(k);
  };
  const preload = () => { for (const id in voice?.lines || {}) buffer(id, mode); };
  preload();
  const sound = (buf, gain = 1, offset = 0) => { const s = audio(); if (!s || !buf || offset >= buf.duration) return null; const src = s.ctx.createBufferSource(), g = s.ctx.createGain(); src.buffer = buf; g.gain.value = gain; src.connect(g); g.connect(s.graph.master); src.start(0, offset); return src; };
  const hush = () => { try { playing?.src?.stop(); } catch {} if (playing) playing.src = null; };
  const say = (id, progress = 0, paused = false) => {
    hush(); const line = voice?.lines?.[id]; if (!line) { playing = null; return 2.5; }
    const d = line[mode] || line.mowa, me = playing = {id, who: line.who, t: progress * d.dur, paused, dur: d.dur, env: d.env, src: null, buf: null};
    subs.innerHTML = `<b>${NAMES[line.who]}</b>${line.text}`;
    buffer(id, mode).then(b => { me.buf = b; if (playing === me && !me.paused) me.src = sound(b, 1.7, me.t); });
    return d.dur;
  };
  const mouthOf = who => { if (!playing || playing.who !== who || playing.t >= playing.dur) return 0; return (+playing.env[Math.floor(playing.t * voice.fps)] || 0) / 9; };
  // klaśnięcie, pisk kasy i brzęk puszek liczone na miejscu
  const synth = (seconds, f) => { const s = audio(); if (!s) return null; const sr = s.ctx.sampleRate, b = s.ctx.createBuffer(1, sr * seconds | 0, sr), d = b.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = f(i / sr); return b; };
  let lp = 0;
  const clap = () => sound(synth(.28, t => { lp += (Math.random() * 2 - 1 - lp) * .45; return lp * (Math.exp(-t * 55) + .22 * Math.exp(-t * 14) * (t > .012)) * 1.5; }), 1);
  const beep = () => sound(synth(.34, t => (t < .11 || (t > .17 && t < .3)) ? Math.sin(t * 2 * Math.PI * 1850) * .22 : 0), 1);
  const clink = () => sound(synth(.3, t => (Math.sin(t * 2 * Math.PI * 2450) + Math.sin(t * 2 * Math.PI * 3720) * .6) * Math.exp(-t * 26) * .14), 1);

  // ---------- menu pauzy
  const row = $('keys')?.querySelector('.row');
  const button = (text, fn) => { const b = document.createElement('button'); b.className = 'b'; b.textContent = text; b.onclick = () => fn(b); row?.appendChild(b); return b; };
  const label = () => 'Głosy: ' + (mode === 'mowa' ? 'mowa' : 'bla bla');
  button(label(), b => {
    mode = mode === 'mowa' ? 'bla' : 'mowa';
    try { localStorage.setItem('rakow.voice', mode); } catch {}
    b.textContent = label(); preload();
    if (!playing) return;
    // Obie wersje mają różną długość. Zachowaj miejsce w wypowiedzi i pauzę po niej.
    const {id, t, dur, paused} = playing;
    const length = say(id, Math.min(1, t / dur), paused);
    playing.t += Math.max(0, t - dur);
    if (cut) { cut.st = playing.t; cut.dur = length + .22; }
    else call = length + .8 - playing.t;
  });
  const quit = button('Porzuć misję', () => { abort(); m.abandon(); act2?.abort(); side?.abort(); $('resume')?.click(); });

  // ---------- przerywniki
  let act2 = null, side = null, cut = null, doneT = 0, skipWanted = false, call = 0;
  skipBtn.onclick = () => { if (cut) skipWanted = true; else if (side?.cut) side.skip(); else act2?.skip(); };
  addEventListener('keydown', e => { if (e.code === 'Enter' && cut && $('keys').hidden) skipWanted = true; });
  const ps = () => game.player.state;
  const setPlayer = (pos, yaw, speed, anim = speed > .1 ? 'walk' : 'idle') => {
    const s = ps(); Object.assign(s.position, {x: pos.x, y: pos.y, z: pos.z}); s.render = {position: s.position, yaw}; s.yaw = yaw; s.speed = speed; s.grounded = true; s.swimming = s.inWater = false; s.action = null;
    Object.assign(s.anim, {clip: anim, yaw, speed: 1, blend: .2, phase: 0, lean: 0});
  };
  const fadeTo = v => { fade.style.opacity = v; };

  // para: gracz i rozmówca; f: od gracza do rozmówcy, r: w bok ku słońcu
  const pairOf = (other, gap) => {
    const front = dirOf(other.home), at = other.root.position.clone(), meet = at.clone().addScaledVector(front, gap);
    meet.y = groundAt(meet.x, meet.z, at.y + .6);
    const f = front.clone().negate(), r = V(-f.z, 0, f.x); if (r.dot(sun) < 0) r.negate();
    return {other, at, meet, f, r, gap, mid: at.clone().add(meet).multiplyScalar(.5), yaw: Math.atan2(f.x, f.z)};
  };
  const clearView = (from, to) => { const d = to.clone().sub(from), L = d.length(); if (!game.colliders?.raycast || L < .1) return true; d.divideScalar(L); return game.colliders.raycast(from.x, from.y, from.z, d.x, d.y, d.z, L) >= L - .15; };
  const place = (p, o) => p.mid.clone().addScaledVector(p.f, o[0]).addScaledVector(p.r, o[1] * p.side).add(V(0, o[2], 0));
  const frameShot = (p, name, k) => {
    const s = SHOTS[name], u = ease(k);
    if (cut.shot !== name) { // strona kamery: słoneczna, chyba że coś zasłania
      cut.shot = name; p.side = 1;
      if (p.fixed) { p.side = 1; } else {
      const look = place(p, s.at), ok = side => { p.side = side; return clearView(place(p, s.cam), look) && clearView(place(p, s.to), look); };
      p.side = ok(1) ? 1 : ok(-1) ? -1 : 1; }
    }
    const cam = place(p, s.cam).lerp(place(p, s.to), u), at = place(p, s.at);
    // bliżej, jeśli ściana między celem a kamerą
    if (!p.fixed && !clearView(at, cam)) { const d = cam.clone().sub(at), L = d.length(); d.divideScalar(L); const hit = game.colliders.raycast(at.x, at.y, at.z, d.x, d.y, d.z, L); cam.copy(at).addScaledVector(d, Math.max(.5, hit - .2)); }
    camera.up.set(0, 1, 0); camera.position.copy(cam); camera.lookAt(at);
    const aspect = camera.aspect || 1.78, fov = aspect < 1.5 ? 2 * Math.atan(Math.tan(s.fov * rad / 2) * 1.6 / Math.max(aspect, .6)) / rad : s.fov;
    if (Math.abs(camera.fov - fov) > .01) { camera.fov = fov; camera.updateProjectionMatrix(); }
    cut.look = at;
  };

  const begin = kind => {
    call = 0; doneT = 0; done.classList.remove('on');
    const p = kind === 'pay' ? (() => {
      const meet = V(spots.till.x, 0, -spots.till.n), at = kasia.root.position.clone(); meet.y = Number.isFinite(spots.till.h) ? spots.till.h : groundAt(meet.x, meet.z, at.y + .6);
      const f = at.clone().sub(meet).setY(0), gap = f.length(); f.normalize(); const r = V(-f.z, 0, f.x);
      { const T = world.dino?.layout?.T; if (T && r.x * T[0] - r.z * T[1] < 0) r.negate(); }
      return {fixed: true, other: kasia, at, meet, f, r, gap, mid: at.clone().add(meet).multiplyScalar(.5), yaw: Math.atan2(f.x, f.z)};
    })() : pairOf(wojt, .86);
    const list = SCRIPTS[kind];
    cut = {kind, p, list, i: -1, t: 0, st: 0, dur: 0, fadeIn: .35, step: null, shot: null, from: ps().position ? V().copy(ps().position) : p.meet.clone()};
    cut.start = list[0][0] === 'walk' ? p.meet.clone().addScaledVector(p.f, -2.7) : p.meet.clone();
    cut.start.y = kind === 'pay' ? p.meet.y : groundAt(cut.start.x, cut.start.z, p.meet.y + .6);
    loco.noLook = true; input.clear?.(); skipWanted = false; game.prompt = ''; subs.innerHTML = '';
    fadeTo(1); document.body.classList.add('cine'); cine.classList.add('on'); tag.hidden = true;
    setPlayer(cut.start, p.yaw, 0);
    next();
  };
  const next = () => {
    cut.i++; const s = cut.list[cut.i];
    if (!s) return finish(false);
    cut.step = s[0]; cut.st = 0; cut.clapped = false; cut.given = cut.given || false;
    if (s[0] === 'line') { cut.dur = say(s[1]) + .22; }
    else { cut.dur = s[1]; if (s[0] !== 'walk') { hush(); playing = null; subs.innerHTML = ''; } if (s[0] === 'beep') beep(); }
    cut.shotName = s[2];
  };
  const finish = skipped => {
    const {kind, p} = cut;
    hush(); playing = null; subs.innerHTML = '';
    const stand = kind === 'pay' ? p.meet : p.mid.clone().addScaledVector(p.f, -.62);
    stand.y = kind === 'pay' ? p.meet.y : groundAt(stand.x, stand.z, p.meet.y + .6);
    game.player.reset(stand.x, stand.z, p.yaw); ps().position.y = stand.y; ps().grounded = true; game.snapshot?.(); game.publish?.(1);
    document.body.classList.remove('cine'); cine.classList.remove('on'); loco.noLook = false;
    // kamera za plecami, łagodnie z ostatniego ujęcia
    const rig = game.camera;
    rig.yaw = p.yaw + (kind === 'pay' ? Math.PI : .42); rig.pitch = .2; rig.pivot = null; rig.footDistance = 3.4; rig.distance = 3.4; rig.key = 'foot:' + rig.footView;
    if (skipped) { rig.blend = 1; rig.from = null; fadeTo(1); setTimeout(() => fadeTo(0), 60); }
    else { rig.from = {position: {x: camera.position.x, y: camera.position.y, z: camera.position.z}, target: {x: cut.look.x, y: cut.look.y, z: cut.look.z}, fov: camera.fov}; rig.blend = 0; rig.fromInside = false; fadeTo(0); }
    input.clear?.(); cut = null;
    if (kind === 'intro') m.introDone();
    if (kind === 'pay') { if (skipped) beep(); m.payDone(); }
    if (kind === 'outro') { m.outroDone(); doneT = 4; done.innerHTML = '<h2>Piwo uratowane</h2><p>Teraz na grilla. Wójt jedzie z tobą.</p>'; done.classList.add('on'); clink(); }
  };
  const abort = () => {
    call = 0; hush(); playing = null; subs.innerHTML = '';
    if (!cut) return;
    document.body.classList.remove('cine'); cine.classList.remove('on'); loco.noLook = false; fadeTo(0);
    game.player.reset(cut.p.meet.x, cut.p.meet.z, cut.p.yaw); cut = null;
  };

  // gracz w przerywniku: podejście, stanie, pół kroku w tył po piątce
  const drivePlayer = dt => {
    const {p} = cut, pos = V();
    if (cut.step === 'walk') {
      const k = clamp(cut.st / (cut.dur - .5), 0, 1), u = k < .15 ? k * k / .3 : k > .85 ? 1 - (1 - k) * (1 - k) / .3 : (k - .075) / .85;
      pos.lerpVectors(cut.start, p.meet, clamp(u, 0, 1)); pos.y = groundAt(pos.x, pos.z, p.meet.y + .6);
      const v = cut.pos ? Math.hypot(pos.x - cut.pos.x, pos.z - cut.pos.z) / Math.max(dt, 1e-3) : 0;
      setPlayer(pos, p.yaw, Math.min(1.5, v));
    } else {
      const close = cut.step === 'five' || cut.step === 'give' || cut.i < cut.list.findIndex(s => s[0] === 'five');
      const want = cut.kind === 'pay' || close ? 0 : -.2;
      cut.back = (cut.back || 0) + (want - (cut.back || 0)) * (1 - Math.exp(-dt * 4));
      pos.copy(p.meet).addScaledVector(p.f, cut.back);
      setPlayer(pos, p.yaw, 0);
    }
    cut.pos = pos.clone();
  };

  // piątka: dłonie spotykają się płasko w połowie drogi
  const highFive = (p, t) => {
    const raise = ease(t / .5), strike = ease((t - .55) / .17), lower = ease((t - 1.3) / .6), w = raise * (1 - lower);
    const K = p.meet.clone().add(p.other.root.position).multiplyScalar(.5); K.y = (p.meet.y + p.other.root.position.y) / 2 + 1.6;
    const up = V(0, 1, 0);
    for (const [a, dir] of [[player, p.f], [p.other, p.f.clone().negate()]]) {
      const palm = a.palm(1), fingers = up.clone().addScaledVector(dir, -.04).normalize(), normal = dir.clone().addScaledVector(fingers, -dir.dot(fingers)).normalize();
      // nadgarstek tak, by środek dłoni (płaszczyzna skóry) trafił w punkt styku
      const hit = K.clone().addScaledVector(fingers, -palm * .78).addScaledVector(normal, -.015);
      const wind = hit.clone().addScaledVector(dir, -.2).add(V(0, .06, 0));
      const target = wind.lerp(hit, strike);
      const right = V(-1, 0, 0).applyQuaternion(a.root.quaternion);
      a.arm(1, target, w, {fingers, normal}, V(0, -1, 0).addScaledVector(right, 1.1));
      a.fingers(1, 'flat', w);
    }
    if (!cut.clapped && t >= .72) { cut.clapped = true; clap(); cut.contact = contact(p); }
  };
  // odległość środków dłoni (do testów)
  const contact = p => { const c = a => { const h = a.hands[1], w = h.hand.getWorldPosition(V()), k = h.middle.getWorldPosition(V()), n = h.normal.clone().applyQuaternion(h.hand.getWorldQuaternion(Q())); return w.lerp(k, .78).addScaledVector(n, .014); }; player.root.updateMatrixWorld(true); p.other.root.updateMatrixWorld(true); return c(player).distanceTo(c(p.other)); };

  const gesture = (a, w, t, i = 1) => {
    if (w < .01) return;
    const side = i ? -1 : 1, fwd = a.yawDir(), right = V(fwd.z, 0, -fwd.x).multiplyScalar(side), sh = a.loco.arms[i].chain.a.getWorldPosition(V());
    const env = mouthOf(a === wojt ? 'wojt' : a === kasia ? 'kasjerka' : 'gracz');
    const target = sh.addScaledVector(fwd, .3).addScaledVector(right, .1 + .04 * Math.sin(t * 2.3)).add(V(0, -.24 + .07 * env + .03 * Math.sin(t * 3.1), 0));
    const fingers = fwd.clone().add(V(0, .25, 0)).normalize(), normal = V(0, 1, 0).addScaledVector(right, -.5).normalize();
    a.arm(i, target, w, {fingers, normal});
    a.fingers(i, 'flat', w * .7);
  };

  // czteropak: w dłoni (wisi na uchwycie), na fotelu pasażera, w ręce wójta albo nigdzie
  const holdBeer = (dt, a, i, w = 1) => {
    const fwd = a.yawDir(), side = i ? -1 : 1, right = V(fwd.z, 0, -fwd.x).multiplyScalar(side), sh = a.loco.arms[i].chain.a.getWorldPosition(V());
    const target = sh.addScaledVector(right, .1).addScaledVector(fwd, .09).add(V(0, -.47, 0));
    a.arm(i, target, w, {fingers: V(0, -1, 0).addScaledVector(fwd, .15).normalize(), normal: right.clone().negate()}, V(0, -.3, 0).addScaledVector(fwd, -1).addScaledVector(right, .5));
    a.fingers(i, 'curl', w);
  };
  // miejsce na ladzie kasy (0,89 m nad posadzką; początek czteropaka w uchwycie, 23 cm nad spodem)
  const counter = p => p.meet.clone().addScaledVector(p.f, .72).add(V(0, .895 + (shelf.userData.GRIP || .232), 0));
  const atHand = (a, i) => {
    const h = a.hands[i]; a.root.updateMatrixWorld(true);
    const grip = h.hand.getWorldPosition(V()).lerp(h.middle.getWorldPosition(V()), .9).addScaledVector(h.normal.clone().applyQuaternion(h.hand.getWorldQuaternion(Q())), .012);
    beer.position.copy(grip); beer.rotation.set(0, a.root.rotation.y + Math.PI / 2, 0);
  };
  const seatBeer = () => {
    const car = G.activeCar ?? C, seat = game.player.seat;
    car.updateMatrixWorld(true);
    beer.position.copy(car.localToWorld(V(-.37, seat.y + .72, seat.z + .1)));
    beer.quaternion.copy(car.quaternion);
  };

  // ---------- klatka przed symulacją: true, gdy przerywnik prowadzi
  const before = dt => {
    if (!cut && act2?.cut) return act2.before(dt);
    if (!cut && side?.cut) return side.before(dt);
    if (!cut) {
      game.interact = null; const near = (x, n, r) => Math.hypot(ps().position.x - x, -ps().position.z - n) < r;
      game.carLock = m.canEnterCar() ? null : 'Najpierw zapłać za piwo';
      if (game.mode === 'foot') {
        const w = wojt.root.position;
        if (near(w.x, -w.z, 2.4) && !wojt.down) {
          if (m.state === 'offer') game.interact = {prompt: 'E — porozmawiaj z wójtem', use: () => { if (m.talk()) begin('intro'); }};
          else if (m.state === 'done') game.interact = {prompt: 'E — jeszcze raz po piwo dla wójta', use: () => { if (m.talk()) begin('intro'); }};
          else if (m.state === 'return') game.interact = {prompt: 'E — oddaj piwo', use: () => { if (m.deliver({onFoot: true})) begin('outro'); }};
        }
        if (m.state === 'go' && near(spots.beer.x, spots.beer.n, 1.6)) game.interact = {prompt: 'E — weź piwo', use: () => { if (m.pickBeer({onFoot: true})) { clink(); beerState.grab = 0; } }};
        if (m.state === 'unpaid' && near(spots.till.x, spots.till.n, 1.7)) game.interact = {prompt: 'E — zapłać', use: () => { if (m.startPay({onFoot: true})) begin('pay'); }};
      }
      if (act2?.before(dt)) return true;
      return !!side?.before(dt);
    }
    input.update(); input.consumeLook(); input.consumeWheel();
    const skip = skipWanted || (cut.i >= 0 && cut.t > .5 && input.pressed('jump'));
    input.endFrame(); skipWanted = false; game.prompt = ''; game.camera.hideDriver = false;
    if (skip) { finish(true); return false; }
    cut.t += dt; cut.st += dt; if (playing) playing.t += dt;
    if (cut.st >= cut.dur) { next(); if (!cut) return false; }
    if (cut.fadeIn > 0 && (cut.fadeIn -= dt) <= 0) fadeTo(0);
    drivePlayer(dt);
    frameShot(cut.p, cut.shotName, cut.shotName === 'wide' ? cut.st / cut.dur : cut.st / Math.max(cut.dur, 1.5));
    return true;
  };

  // ---------- NPC: własny mieszacz, stopy na ziemi, obrót w stronę gracza
  const npc = (a, dt, visible) => {
    if (a.down && act2.stepDown(a, dt)) return;
    if (a.away) { a.away = a.riding = false; a.home = yawOf(WOJT.facing); a.yaw = a.home; a.root.position.set(WOJT.x, a.base = groundAt(WOJT.x, -WOJT.n), -WOJT.n); }
    a.root.visible = visible; if (!visible || dt <= 0) return;
    const speaking = playing && playing.who === (a === wojt ? 'wojt' : 'kasjerka') && playing.t < playing.dur;
    const pp = ps().position, d = Math.hypot(pp.x - a.root.position.x, pp.z - a.root.position.z);
    a.wave = (a.wave ?? 2) - dt;
    let clip = speaking ? 'talk' : 'idle';
    if (!cut && a === wojt && (m.state === 'offer' || m.state === 'return') && d > 4 && d < 30 && game.mode === 'foot') { if (a.wave < -2.8) a.wave = 6; if (a.wave < 0) clip = 'wave'; }
    let yaw = a.home; if (!cut && d < 6 && a === wojt) yaw = Math.atan2(pp.x - a.root.position.x, pp.z - a.root.position.z); if (clip === 'wave') yaw = Math.atan2(pp.x - a.root.position.x, pp.z - a.root.position.z);
    const turn = Math.atan2(Math.sin(yaw - a.yaw), Math.cos(yaw - a.yaw)); a.yaw += turn * (1 - Math.exp(-dt * 4));
    a.root.rotation.set(0, a.yaw, 0);
    a.loco.restore(); a.c.clip(clip, .4); a.c.mix.update(dt); a.loco.capture();
    a.root.updateWorldMatrix(true, true);
    if (a === wojt) a.loco.walker(dt, {yaw: a.yaw, speed: 0, ground: (x, z) => groundAt(x, z, a.base + .5)});
    a.root.updateWorldMatrix(true, true);
  };

  let routeT = 9, path = null, obj = null, objKey = '', t = 0, gw = 0, gp = 0, carry = 0;
  const context = () => {
    const p = game.mode === 'foot' ? ps().position : game.car.state.position, x = p.x, n = -p.z;
    return {x, n, atSquare: Math.hypot(x - WOJT.x, n - WOJT.n) < 44, atGlade: !!act2?.atGlade(x, n), onFoot: game.mode === 'foot', inCar: game.mode !== 'foot', inShop: game.mode === 'foot' && inPoly(x, n, DINO), atDino: Math.hypot(x - spots.door.x, n - spots.door.n) < 45};
  };
  const targetPos = k => act2?.has(k) ? act2.target(k) : k === 'wojt' ? {x: wojt.root.position.x, n: -wojt.root.position.z, y: wojt.base + 2.25} : {x: spots[k].x, n: spots[k].n, y: (Number.isFinite(spots[k].h) ? spots[k].h : groundAt(spots[k].x, -spots[k].n)) + (k === 'beer' ? 1.75 : k === 'parking' ? 2.4 : 2.1)};

  // ---------- klatka po animacji
  const after = dt => {
    t += dt;
    const ctx = context(), cam = camera.position;
    const dWojt = Math.hypot(cam.x - wojt.root.position.x, cam.z - wojt.root.position.z), dShop = Math.hypot(cam.x - kasia.root.position.x, cam.z - kasia.root.position.z);
    const owned = !!act2?.owns(); if (owned) wojt.away = true; else npc(wojt, dt, dWojt < 160); act2?.after(dt); side?.after(dt); npc(kasia, dt, dShop < 45);
    // na półce leży, dopóki gracz go nie weźmie (dino.js nie przywraca widoczności zabranego)
    const onShelf = m.state === 'offer' || m.state === 'go' || m.state === 'done' || m.state === 'intro'; shelf.userData.taken = !onShelf; if (!onShelf) shelf.visible = false;
    if (!cut) m.drive(game.mode !== 'foot');
    if (!cut && m.shop(ctx.inShop) === 'callback') { call = say('leave') + .8; }
    if (!cut && call > 0) { call -= dt; if (playing) playing.t += dt; if (call <= 0 || m.state !== 'unpaid') { hush(); playing = null; subs.innerHTML = ''; call = 0; } }

    // gesty i spojrzenia
    const speaking = playing && playing.t < playing.dur ? playing.who : null;
    if (cut) {
      const o = cut.p.other, oname = o === wojt ? 'wojt' : 'kasjerka';
      gw += ((speaking === oname ? 1 : 0) - gw) * (1 - Math.exp(-dt * 6)); gp += ((speaking === 'gracz' ? 1 : 0) - gp) * (1 - Math.exp(-dt * 6));
      const holding = m.beer === 'hand' && (cut.kind === 'pay' || (cut.kind === 'outro' && !cut.given));
      // przy kasie: czteropak ląduje na ladzie, po zapłacie wraca do ręki
      const paid = cut.kind === 'pay' && cut.list[cut.i]?.[1] === 't6';
      cut.put = cut.kind === 'pay' ? clamp((cut.put || 0) + (paid ? -dt : dt) / .7, 0, 1) : 0;
      if (cut.step === 'five') highFive(cut.p, cut.st);
      else if (cut.step === 'give') {
        // przekazanie: obie ręce spotykają się w połowie drogi, czteropak przechodzi do wójta
        const H = cut.p.meet.clone().add(o.root.position).multiplyScalar(.5); H.y += 1.3;
        const reach = ease(cut.st / .8) * (1 - ease((cut.st - 1.35) / .7));
        if (!cut.given) holdBeer(dt, player, 1); else holdBeer(dt, o, 0, ease((cut.st - 1.1) / .8));
        for (const [a, i, dir] of [[player, 1, cut.p.f], [o, 0, cut.p.f.clone().negate()]]) { const wr = H.clone().addScaledVector(dir, -.075).add(V(0, i ? .02 : -.04, 0)); a.arm(i, wr, reach, {fingers: dir.clone().setY(-.35).normalize(), normal: V(0, i ? -1 : 1, 0)}); a.fingers(i, 'curl', reach * .7); }
        if (!cut.given && cut.st > 1.05) { cut.given = true; clink(); }
      } else {
        if (holding) {
          holdBeer(dt, player, 1);
          if (cut.put > 0) { // ręka sięga nad ladę; po odstawieniu i cofnięciu wraca na bok
            const spot = counter(cut.p), reach = paid ? Math.sin(Math.PI * cut.put) : Math.sin(Math.PI * Math.min(1, cut.put)) ;
            player.arm(1, spot.clone().add(V(0, .01, 0)), reach, null);
          }
        }
        if (cut.given) holdBeer(dt, o, 0);
        gesture(o, gw * (cut.kind === 'pay' ? .5 : 1), t, 1);
        if (!holding || cut.put > .99) gesture(player, gp * .85, t + 1, 1); else gesture(player, gp * .6, t + 1, 0);
      }
      // kontakt wzrokowy
      const a = player.headPos(), b = o.headPos();
      o.lookAt(a, cut.step === 'walk' ? .7 : .9); player.lookAt(b, .9);
      if (speaking === oname) o.nod(Math.sin(t * 5.1) * .035 * mouthOf(oname));
      if (speaking === 'gracz') player.nod(Math.sin(t * 5.6) * .04 * mouthOf('gracz'));
    } else {
      gw = gp = 0;
      const d = wojt.root.position.distanceTo(ps().position);
      if (d < 8 && game.mode === 'foot' && !owned && !wojt.down) wojt.lookAt(player.headPos(), .8);
      if (kasia.root.position.distanceTo(ps().position) < 6) kasia.lookAt(player.headPos(), .8);
      const holding = m.beer === 'hand' && game.mode === 'foot';
      carry += ((holding ? 1 : 0) - carry) * (1 - Math.exp(-dt * 9));
      if (game.mode === 'foot' && carry > .01) holdBeer(dt, player, 1, carry);
      // po misji wójt trzyma swój czteropak, dopóki gracz stoi obok
      if (m.state === 'done' && beerState.gift && d < 40) holdBeer(dt, wojt, 0);
    }

    // gdzie jest czteropak
    const giftNow = cut?.kind === 'outro' && cut.given;
    if (giftNow) beerState.gift = true;
    if (m.state !== 'done' && m.state !== 'outro') beerState.gift = false;
    let where = giftNow || (m.state === 'done' && beerState.gift && Math.hypot(ctx.x - WOJT.x, ctx.n - WOJT.n) < 40) ? 'wojt' : m.beer;
    beer.visible = !!where && !(where === 'seat' && !C);
    if (where === 'wojt') atHand(wojt, 0); else if (where === 'hand') atHand(player, 1); else if (where === 'seat' && C) seatBeer();
    if (where === 'hand' && cut?.kind === 'pay' && cut.put > 0) { // w połowie ruchu zostaje na ladzie
      if (cut.put > .5) { beer.position.copy(counter(cut.p)); beer.rotation.set(0, cut.p.yaw + .25, 0); }
    }
    beerGlow.value = ctx.inShop ? .45 : .02;
    if (where === 'hand' && !P.root.visible) beer.visible = false;

    // twarze
    wojt.animateFace(dt, mouthOf('wojt')); kasia.animateFace(dt, mouthOf('kasjerka')); player.animateFace(dt, mouthOf('gracz'));

    // cel: tekst, znacznik, trasa
    obj = cut || act2?.cut || side?.cut ? null : m.objective(ctx);
    const tp = obj ? targetPos(obj.target) : null, dist = tp ? Math.hypot(tp.x - ctx.x, tp.n - ctx.n) : 0;
    quest.hidden = !started || !obj || (!m.active && doneT > 0);
    if (obj) { const html = `<small>Misja · Grill u wójta</small>${obj.text}<em>${dist > 4 ? Math.round(dist) + ' m' : ''}</em>`; if (html !== objKey) { objKey = html; quest.innerHTML = html; } }
    marker.visible = !!tp && !(!m.active && dist < 3) && dist > 1.1;
    if (tp) { const k = Math.max(obj.target === 'beer' || obj.target === 'till' ? .55 : 1, Math.hypot(cam.x - tp.x, cam.z + tp.n) / 22); marker.position.set(tp.x, tp.y + .22 * (k - 1) + Math.sin(t * 2.6) * .07 * k, -tp.n); marker.scale.setScalar(k); marker.rotation.y = t * 1.6; }
    if ((routeT += dt) > .7) {
      routeT = 0;
      path = null;
      if (tp && m.active && dist > 12 && obj.target !== 'bus') {
        const roads = world.map.roads || [], from = [ctx.x, ctx.n], to = [tp.x, tp.n];
        if (!ctx.inCar) path = route(roads, from, to);
        else if (!(ctx.atSquare && obj.target === 'wojt')) path = drivingRoute(roads, from, to, obj.target === 'wojt');
      }
    }
    if (!tp) path = null;

    // podpis nad wójtem
    let show = false;
    if (!cut && !act2?.cut && !side?.cut && !m.aboard && dWojt < 14) { const v = wojt.headPos().add(V(0, .3, 0)).project(camera); if (v.z < 1 && Math.abs(v.x) < .95 && Math.abs(v.y) < .95) { show = true; tag.style.left = (v.x + 1) * innerWidth / 2 + 'px'; tag.style.top = (1 - v.y) * innerHeight / 2 - (marker.visible && obj?.target === 'wojt' ? 30 : 4) + 'px'; tag.textContent = NAMES.wojt; } }
    tag.hidden = !show || !started;
    if (doneT > 0 && ((doneT -= dt) <= 0)) done.classList.remove('on');
    quit.hidden = !m.active;
  };

  // ---------- mapa: trasa i cel; P(x, n) -> piksele bieżącego układu płótna, k: skala kreski
  // podpis zlecenia pod znacznikiem, tylko na dużej mapie
  const mapLabel = (c, text, x, y, k, color) => { c.save(); c.font = `700 ${19 * k}px system-ui, sans-serif`; const w = c.measureText(text).width / 2 + 8 * k; c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round'; c.lineWidth = 5 * k; c.strokeStyle = '#14180dee'; c.fillStyle = color; const tx = Math.min(c.canvas.width - w, Math.max(w, x)), ty = y + (y + 38 * k > c.canvas.height ? -24 : 24) * k; c.strokeText(text, tx, ty); c.fillText(text, tx, ty); c.restore(); };
  // na brzegu minimapy dwa cele w tym samym kierunku stają obok siebie, żeby było widać oba
  const apart = (clampTo, main, k, R) => (x, y) => { const p = clampTo(x, y); if (Math.hypot(p[0] - main[0], p[1] - main[1]) >= 20 * k || Math.hypot(p[0] - x, p[1] - y) < 1) return p; const a = Math.atan2(p[1] - R, p[0] - R), b = Math.atan2(main[1] - R, main[0] - R), r = Math.hypot(p[0] - R, p[1] - R), to = b + (Math.sin(a - b) < 0 ? -1 : 1) * 20 * k / r; return [R + Math.cos(to) * r, R + Math.sin(to) * r]; };
  const mapDraw = (c, at, k, clampTo) => {
    const tp = obj && targetPos(obj.target), main = tp && clampTo && clampTo(...at(tp.x, tp.n));
    side?.mapDraw(c, at, k, main ? apart(clampTo, main, k, c.canvas.width / 2) : clampTo);
    if (!tp) return;
    c.save(); c.lineJoin = c.lineCap = 'round';
    if (path) { c.beginPath(); path.forEach(([x, n], i) => c[i ? 'lineTo' : 'moveTo'](...at(x, n))); c.strokeStyle = '#1b1408'; c.lineWidth = 5.5 * k; c.stroke(); c.strokeStyle = '#ffc23d'; c.lineWidth = 3 * k; c.stroke(); }
    let [x, y] = at(tp.x, tp.n); if (clampTo) [x, y] = clampTo(x, y);
    c.beginPath(); c.moveTo(x, y - 9 * k); c.lineTo(x + 8 * k, y); c.lineTo(x, y + 9 * k); c.lineTo(x - 8 * k, y); c.closePath(); c.fillStyle = '#ffc23d'; c.strokeStyle = '#1b1408'; c.lineWidth = 2.5 * k; c.stroke(); c.fill();
    c.restore(); if (!clampTo) mapLabel(c, obj.text, x, y, k, '#ffc23d');
  };

  const blysk = el('blysk'); blysk.style.cssText = 'position:fixed;inset:0;background:#fff3d8;opacity:0;pointer-events:none;z-index:3';
  const clear = () => { hush(); playing = null; subs.innerHTML = ''; };
  const K = {world, G, game, input, camera, gl, A, scene, snd, P, C, m, marker, busy: () => !!cut || !!act2?.cut || call > 0, make, player, wojt, loco, cine, fadeTo, setPlayer, groundAt, sound, synth, NAMES, done, WOJT, mapLabel,
    flash: v => { blysk.style.opacity = v > .02 ? v : 0; },
    voice: {say, hush: clear, tick: dt => { if (playing) playing.t += dt; }, who: () => playing && playing.t < playing.dur ? playing.who : null, mouth: mouthOf}};
  act2 = await setupGrill(K).catch(e => { console.error('akt II', e); (window.MISSING ??= []).push('akt II: ' + e.message); return null; });
  side = await setupCemetery(K).catch(e => { console.error('cmentarz', e); (window.MISSING ??= []).push('cmentarz: ' + e.message); return null; });
  const pause = on => { if (!playing) return; playing.paused = on; if (on) hush(); else if (playing.buf && !playing.src) playing.src = sound(playing.buf, 1.7, playing.t); };
  return {
    before, after, mapDraw, pause, mission: m, spots, actors, beer,
    mapPoints: () => { const p = side?.points() || []; if (!obj) return p; const tp = targetPos(obj.target); return [[tp.x, tp.n], ...p]; },
    start: () => { started = true; side?.start(); },
    // przechodnie i gracz nie wchodzą w aktorów; w przerywniku nikt nie kręci się w kadrze
    people: () => [wojt, kasia].map((a, i) => { const p = a.down?.position || a.root.position; return {id: 1000 + i, x: p.x, z: p.z, y: p.y, r: .34, off: a.down?.flying || (a === wojt && act2?.owns())}; }).filter(o => !o.off).concat(act2?.people() || []),
    knock: e => { wojt.pid ??= 1000; return !cut && !!act2?.knock(e); }, act2,
    hides: (x, z) => !!cut && cut.kind !== 'pay' && Math.hypot(x - cut.p.mid.x, z - cut.p.mid.z) < 9,
    movers: [wojt.root, kasia.root, beer, ...(act2?.movers || []), ...(side?.movers || [])], side,
    get cut() { return !cut ? act2?.cut ?? side?.cut ?? null : {kind: cut.kind, i: cut.i, step: cut.step, shot: cut.shotName, t: cut.t, st: cut.st, contact: cut.contact}; },
    get marker() { return marker; },
    skip: () => { if (cut) skipWanted = true; else if (side?.cut) side.skip(); else act2?.skip(); }, voiceMode: () => mode,
  };
}

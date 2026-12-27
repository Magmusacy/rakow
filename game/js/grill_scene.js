// Akt II misji: jazda z wójtem, grill na polanie przy wale, wybuch, pościg za czarnym busem i mapa.
// Stany: mission.js (ride … map). Logika: gameplay/backseat.js, sausage.js. Rekwizyty: grill_props.js.
// Miejsca na polanie podane są lokalnie: u na wschód, v na północ od środka C.
import * as THREE from 'three/webgpu';
import {Backseat} from './gameplay/backseat.js';
import {Sausage, IDEAL} from './gameplay/sausage.js';
import {Knockdown} from './knockdown.js';
import {Dust} from './fx.js';
import {drivingRoute} from './mission.js';
import {ease, clamp, rotateWorld} from './mission_actor.js';
import * as R from './grill_props.js';

const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), Q = () => new THREE.Quaternion(), rad = Math.PI / 180;
const C = {x: 97, n: -76}, wrap = a => Math.atan2(Math.sin(a), Math.cos(a)), at = (u, v) => [C.x + u, C.n + v], yawTo = (a, b) => Math.atan2(b[0] - a[0], -(b[1] - a[1]));
const SPOT = {table: [-1.2, .8], seat: [-1.2, .15], grill: [2.3, -.7], cook: [2.3, -1.5], zdzisiek: [2.3, .12], halinka: [-1.85, 1.45], mietek: [-.55, 1.45], seba: [4.4, 1.5], wojt: [-3.35, .55], rudy: [.75, -1.1], audi: [-6, -7.6], sluzbowa: [17, -6.4], enter: [-5.4, -4.6], meet: [-2.3, -1.9]};
const GUESTS = {zdzisiek: ['Pan Zdzisiek', 'Mistrz karkówki'], halinka: ['Pani Halinka', 'Wie wszystko o wszystkich'], seba: ['Seba', 'Złota rączka, 30% skuteczności'], mietek: ['Pan Mietek', 'Wędkarz, był tu od rana'], rudy: ['Rudy', 'Zawodowy głodomór']};
const RONDO = {x: -431, n: 828.3, r: 20}, KENNEL = [20.9, -38.6];

const CSS = `
#karta{position:fixed;left:6vw;bottom:19vh;z-index:6;pointer-events:none;transform:translateX(-120%) skewX(-7deg);transition:transform .38s cubic-bezier(.2,1.25,.4,1);text-transform:uppercase}#karta.on{transform:skewX(-7deg)}
#karta b{display:block;font:400 clamp(40px,7vw,92px)/.95 Impact,Haettenschweiler,"Arial Narrow Bold",sans-serif;color:#fff3dc;text-shadow:0 4px 0 #2a0a02,0 0 30px #000a}#karta span{display:inline-block;margin-top:8px;padding:5px 14px;background:#f0500f;color:#fff;font:700 clamp(15px,1.9vw,23px)/1.2 system-ui,sans-serif}
#akcja{position:fixed;left:50%;bottom:3vh;transform:translateX(-50%);z-index:6;display:flex;gap:18px;font-size:17px;font-weight:600;text-shadow:0 1px 6px #000}#akcja[hidden]{display:none}#akcja button{background:#12100cb0;color:#fff6e6;font-size:16px;padding:8px 15px}
#wypiek{position:fixed;left:50%;top:14vh;transform:translateX(-50%);z-index:6;width:min(380px,70vw);font-size:14px;font-weight:650;text-shadow:0 1px 4px #000;pointer-events:none}#wypiek[hidden]{display:none}#wypiek div{position:relative;height:14px;border-radius:7px;margin:5px 0 10px;background:linear-gradient(90deg,#e8a39a 0 40%,#6fbf3f 40% 69%,#2a1a14 69%);box-shadow:0 0 0 2px #0008}#wypiek i{position:absolute;top:-5px;width:4px;height:24px;border-radius:2px;background:#fff;box-shadow:0 0 6px #000}
#papier{position:fixed;inset:0;z-index:5;display:flex;align-items:center;justify-content:center;background:#0b0805d8;overflow:hidden;opacity:0;pointer-events:none;transition:opacity .5s}#papier.on{opacity:1}#papier canvas{width:min(86vw,118vh);height:auto;box-shadow:0 20px 80px #000;transition:transform 1.5s cubic-bezier(.5,0,.2,1);transform:rotate(-1.5deg)}
#komorka{position:fixed;left:17%;top:50%;z-index:6;width:250px;height:470px;margin:-235px 0 0 -125px;border-radius:38px;background:linear-gradient(#1b2030,#0a0c12);box-shadow:0 0 0 7px #050608,0 24px 90px #000;text-align:center;padding:74px 20px;pointer-events:none}#komorka[hidden]{display:none}#komorka b{display:block;font-size:25px}#komorka span{opacity:.7}#komorka u{display:block;width:74px;height:74px;border-radius:50%;margin:140px auto 0;background:#36b24a;text-decoration:none;font-size:34px;line-height:72px}#komorka.dzwoni{animation:drga .09s linear infinite}@keyframes drga{50%{transform:translate(3px,-2px) rotate(.7deg)}}
.gosc{position:fixed;transform:translate(-50%,-100%);text-align:center;font-size:14px;font-weight:700;white-space:nowrap;text-shadow:0 1px 6px #000,0 0 3px #000;pointer-events:none;z-index:2}.gosc span{display:block;font-size:12px;font-weight:500;color:#ffd58a}body.cine .gosc,body.bigmap .gosc{display:none}
body:has(#subs:not(:empty)) #tip{opacity:0}body:has(#papier.on) #subs{background:#0b0805c9;border-radius:10px;padding:7px 14px 9px;width:max-content;max-width:88vw}
@media(max-height:520px){#wypiek{top:4vh}#karta{bottom:24vh}#komorka{transform:scale(.68)}}`;

export async function setupGrill(K) {
  const {world, G, game, input, camera, gl, A, scene, snd, P, m, make, player, wojt, voice, cine, fadeTo, setPlayer, groundAt, sound, synth, NAMES, done} = K;
  const files = await Promise.all(['zdzisiek', 'halinka', 'seba', 'mietek'].map(k => gl.loadAsync(A + 'people/' + k + '.glb'))), [yard, parked] = await Promise.all([gl.loadAsync(A + 'yard_cars.glb'), gl.loadAsync(A + 'parked.glb')]);
  const css = document.createElement('style'); css.textContent = CSS; document.head.appendChild(css);
  const el = (id, html = '', tag = 'div') => { const e = document.createElement(tag); e.id = id; e.innerHTML = html; document.body.appendChild(e); return e; };
  const card = el('karta'), hint = el('akcja'), gauge = el('wypiek'), paper = el('papier'), mobile = el('komorka', '<span>Połączenie przychodzące</span><b>Numer nieznany</b><u>✆</u>'); hint.hidden = gauge.hidden = mobile.hidden = true;
  Object.assign(NAMES, {zdzisiek: 'Pan Zdzisiek', halinka: 'Pani Halinka', seba: 'Seba', mietek: 'Pan Mietek', telefon: 'Numer nieznany'});
  const ps = () => game.player.state, car = () => game.car.state, spot = k => at(...SPOT[k]), pos = (x, n, ref) => V(x, groundAt(x, -n, ref), -n), local = (u, v, h = 0) => { const p = pos(...at(u, v)); p.y += h; return p; };

  // ---------- goście
  const yaw0 = {zdzisiek: 0, halinka: 0, mietek: 0, seba: yawTo(SPOT.seba, SPOT.table)}, guests = {};
  ['zdzisiek', 'halinka', 'seba', 'mietek'].forEach((k, i) => {
    const [x, n] = spot(k), a = guests[k] = make(files[i], k, x, n, yaw0[k]); a.key = k; a.sit = k === 'halinka' || k === 'mietek';
    a.hands.forEach((h, j) => h.joints.forEach((o, t) => { o.curl ??= player.hands[j].joints[t]?.curl; }));
  });
  wojt.key = 'wojt'; player.key = 'gracz'; const cast = {...guests, wojt, gracz: player};
  for (const a of Object.values(cast)) Object.assign(a, {want: a.home ?? 0, talkW: 0, duck: 0, ducked: 0, gaze: null});

  // ---------- polana
  const camp = new THREE.Group(); camp.name = 'polana'; scene.add(camp); const put = (o, u, v, yaw = 0, h = 0) => { o.position.copy(local(u, v, h)); o.rotation.y = yaw; camp.add(o); return o; };
  const table = put(R.table(), ...SPOT.table), grill = put(R.barrel(), ...SPOT.grill), radio = R.radio(); radio.position.set(.85, .77, -.12); radio.rotation.y = -.35; table.add(radio);
  put(R.rod(), -.1, 2.5, .6); put(R.toolbox(), 5.1, 1.1, .5); const bulbs = R.lights([[-5, 3.4], [5.4, 3.4], [5.4, -3.2], [-5, -3.2]], at, (x, n) => groundAt(x, -n)); camp.add(bulbs.root);
  const sausage = R.sausage(), fork = R.fork(), mug = R.mug(), smallTube = R.tube(), handset = R.phone(); for (const o of [sausage.root, fork, mug, smallTube, handset]) { o.visible = false; scene.add(o); }
  const puff = new Dust(scene, 420), cars = {};
  const paint = (root, body, rough = .3) => root.traverse(o => { if (!o.isMesh) return; const k = o.material.name.split('.')[0], mt = new THREE.MeshStandardNodeMaterial(), c = {body, glass_dark: [.012, .015, .02], wheel: [.02, .02, .022], trim: [.012, .012, .014], lamp_r: [.35, .01, .008], chrome: [.6, .62, .65], blue: [.6, .62, .65]}[k] || [.6, .6, .58]; mt.color.setRGB(...c); mt.roughness = k === 'body' ? rough : k === 'glass_dark' ? .07 : .55; mt.metalness = k === 'body' ? .35 : k === 'chrome' ? .9 : 0; mt.name = 'akt2_' + k; o.material = mt; o.castShadow = o.receiveShadow = true; });
  { const o = parked.scene.getObjectByName('sedan').clone(true); o.position.set(0, 0, 0); cars.official = new THREE.Group(); cars.official.add(o); paint(o, [.012, .012, .016], .2); scene.add(cars.official); }
  { const g = cars.van = new THREE.Group(), y = yard.scene.clone(true); for (const s of ['', '_door', '_FL', '_FR', '_RL', '_RR']) g.add(y.getObjectByName('van' + s)); paint(g, [.008, .008, .01], .35); g.wheels = g.children.slice(2); scene.add(g); g.visible = false; }
  const resetOfficial = () => { const o = cars.official; o.position.copy(local(...SPOT.sluzbowa)); o.rotation.set(0, -Math.PI / 2 + .1, 0); o.v = null; o.burnt = 0; o.traverse(c => { if (c.isMesh) { c.visible = true; if (c.material.name === 'akt2_body') { c.material.color.setRGB(.012, .012, .016); c.material.roughness = .2; } } }); };
  resetOfficial();
  const crates = Array.from({length: 10}, () => { const o = R.crate(); o.visible = false; scene.add(o); return {o, v: V(), w: V(), live: false}; }), tube = R.tube(); tube.visible = false; scene.add(tube); let tubeAt = null;

  // ---------- dźwięki robione na miejscu
  let lp = 0, lp2 = 0; const noise = k => { lp += ((Math.random() * 2 - 1) - lp) * k; return lp; };
  const bang = () => sound(synth(3.6, t => { const n = noise(.05 + .5 * Math.exp(-t * 16)); return Math.tanh((n * 5 * Math.exp(-t * 2) + Math.sin(2 * Math.PI * (34 + 50 * Math.exp(-t * 7)) * t) * 1.2 * Math.exp(-t * 2.6))) * .9; }), 1.3);
  const ringing = () => sound(synth(5, t => Math.sin(2 * Math.PI * 3150 * t) * .06 * Math.min(1, t * 6) * Math.exp(-t * .75)), 1);
  const alarm = (gain, f, delay) => setTimeout(() => sound(synth(5.5, t => Math.sign(Math.sin(2 * Math.PI * (f + 260 * (Math.floor(t * 4) % 2)) * t)) * .05 * (t < 5 ? 1 : 0)), gain), delay);
  const growl = () => sound(synth(1.9, t => { lp2 += ((((t * 74) % 1) * 2 - 1) - lp2) * .16; return lp2 * (.5 + .5 * Math.sin(2 * Math.PI * 23 * t)) * .5 * Math.min(1, t * 4) * Math.min(1, (1.9 - t) * 4); }), 1);
  const crackle = () => sound(synth(1.7, t => (Math.random() < .07 + .2 * Math.max(0, Math.sin(t * 9)) ? (Math.random() * 2 - 1) * .5 : (Math.random() - .5) * .07)), .9);
  const clang = () => sound(synth(1.3, t => [1, 2.76, 5.4, 8.1].reduce((s, k, i) => s + Math.sin(2 * Math.PI * 410 * k * t) * Math.exp(-t * (4 + i * 3)) / (i + 1), 0) * .3), 1.1);
  const munch = () => sound(synth(.5, t => noise(.5) * (Math.exp(-(((t - .06) / .03) ** 2)) + Math.exp(-(((t - .27) / .04) ** 2))) * .8), .8);
  const buzz = () => sound(synth(1, t => Math.sin(2 * Math.PI * 152 * t) * Math.sign(Math.sin(2 * Math.PI * 24 * t)) * .22), 1);
  const loop = (seconds, f) => { const b = synth(seconds, f); if (!b) return null; const s = snd.ctx.createBufferSource(), g = snd.ctx.createGain(); s.buffer = b; s.loop = true; g.gain.value = 0; s.connect(g); g.connect(snd.graph.master); s.start(); return g.gain; };
  // skwierczenie i wesoła melodyjka z małego radia (własna, ośmiotaktowa)
  let hiss = null, tune = null; const TUNE = [0, 4, 7, 4, 9, 7, 4, 2, 0, 4, 7, 12, 11, 7, 9, 5, 2, 5, 9, 5, 11, 9, 5, 4, 7, 7, 11, 9, 7, 4, 2, 0], BASS = [0, 0, 5, 5, 7, 7, 0, 7];
  const audioLoops = () => { if (hiss || !snd?.ctx || !snd.graph) return; let a = 0; hiss = loop(2.3, () => { const w = Math.random() * 2 - 1, o = w - a; a = w; return o * (.1 + (Math.random() < .004 ? .5 : 0)); });
    const L = .19; let b = 0; tune = loop(TUNE.length * L, t => { const i = Math.floor(t / L) % TUNE.length, u = t % L, f = 523 * 2 ** (TUNE[i] / 12), bf = 131 * 2 ** (BASS[i >> 2] / 12); const x = Math.sign(Math.sin(2 * Math.PI * f * t)) * Math.exp(-u * 9) * .5 + Math.sin(2 * Math.PI * bf * t) * .5 * (i % 2 ? .4 : 1) + (i % 4 === 2 ? (Math.random() - .5) * Math.exp(-u * 40) : 0); b += (x - b) * .45; return (x - b) * .6; }); };

  // ---------- stan sceny
  let cut = null, t = 0, slow = 1, slowTo = 1, talkT = 0, fire = 0, flash = 0, shake = 0, board = 0, skipWanted = false, cook = null, bites = 0, bite = 0, thrown = null, near = false, tuned = true, tubeShown = false;
  const seat = new Backseat(), talk = id => { talkT = voice.say(id) + .5; return talkT; };
  const dogs = () => world.dogs?.list.find(d => d.kind === 'small'); let dogHome = null;
  const placeDog = (x, n, yaw) => { const d = dogs(); if (!d) return; dogHome ??= {...d.brain.home}; Object.assign(d.brain, {x, z: -n, yaw, home: {x, z: -n, yaw}, task: 'rest', goal: null, speed: 0}); d.brain.gait.stop(); d.brain.want('sit', 3); d.y = groundAt(x, -n); d.posed = false; };
  const dogBack = () => { const d = dogs(); if (d && dogHome) { d.brain.home = dogHome; Object.assign(d.brain, dogHome, {task: 'rest', goal: null}); d.dig = 0; d.posed = false; dogHome = null; } };
  const party = () => m.state !== 'done' && m.act2, boom = () => ['chase', 'tube', 'map'].includes(m.state);

  // ---------- reżyseria: ujęcie to funkcja (postęp 0..1, czas) -> {p, a, f}
  const face = (k, o = {}) => u => { const a = cast[k], y = a.yaw ?? a.root.rotation.y, f = V(Math.sin(y), 0, Math.cos(y)), l = V(Math.cos(y), 0, -Math.sin(y)), h = a.headPos(), d = (o.d ?? 1.15) - .14 * u; return {p: h.clone().addScaledVector(f, d).addScaledVector(l, o.s ?? .45).add(V(0, o.h ?? .02, 0)), a: h.add(V(0, o.y ?? .02, 0)), f: o.f ?? 34}; };
  const still = (a, b, c, f = 40) => u => ({p: local(...a).lerp(local(...b), ease(u)), a: local(...c), f});
  const dogShot = (o = {}) => u => { const d = dogs(), h = d ? d.rig.joint('head') : {x: C.x, y: 1, z: -C.n}, y = d?.brain.yaw ?? 0; return {p: V(h.x + Math.sin(y + (o.s ?? .6)) * (1.25 - .2 * u), h.y + .16, h.z + Math.cos(y + (o.s ?? .6)) * (1.25 - .2 * u)), a: V(h.x, h.y - .03, h.z), f: 34}; };
  const S = {
    walk: still([-1.2, -5.6, 1.5], [-.6, -4.7, 1.6], [-3.6, -2.6, 1.25], 44), all: still([-6.6, -4.2, 2.2], [-4.4, -3.9, 1.85], [.4, .5, 1.0], 46), table: still([-1.1, -1.9, 1.75], [-1.15, -1.5, 1.6], [-1.2, 1.4, 1.02], 48),
    grillWide: still([.2, -2.9, 1.7], [.7, -2.6, 1.6], [2.2, -.3, 1.15], 44), before: still([-6.1, 2.2, 2.05], [-5.6, 2.0, 1.9], [7, -2.4, 1.2], 46), wreck: still([9.6, -3.4, 1.5], [10.4, -3.8, 1.35], [17, -6.4, 1.2], 50), van: () => ({p: V(cars.van.position.x + 5.5, cars.van.position.y + 1.3, cars.van.position.z - 5), a: cars.van.position.clone().add(V(0, 1, 0)), f: 48}),
    zdz: face('zdzisiek', {d: 1.35, s: -.5}), hal: face('halinka'), seb: face('seba', {d: 1.3, s: -.5}), mie: face('mietek', {s: -.45}), woj: face('wojt', {d: 1.35, s: -.55}), me: face('gracz', {d: 1.2, s: .5}), rudy: dogShot(), rudy2: dogShot({s: -.4}),
    raise: face('wojt', {d: 1.9, s: -.9, h: -.35, y: .1, f: 40}), low: face('wojt', {d: 1.0, s: -.3, h: -.2, f: 38}),
  };
  const L = (id, shot, extra) => ({id, shot, ...extra}), W = (dur, shot, extra) => ({dur, shot, ...extra});
  const look = (...who) => { for (const a of Object.values(cast)) a.gaze = who[0]; };
  const intro = (k, id, shot) => L(id, shot, {card: GUESTS[k], on: () => look(k)});
  const SCRIPT = {
    arrive: () => [W(3.2, S.walk, {walk: true}), W(1.6, S.all), intro('zdzisiek', 'g_1', S.zdz), intro('halinka', 'g_2', S.hal), intro('seba', 'g_3', S.seb), intro('mietek', 'g_4', S.mie), intro('rudy', 'g_5', S.rudy), L('g_6', S.zdz, {on: () => look('gracz')})],
    verdict: v => [W(.9, S.grillWide), L(`k_${v}1`, S.zdz, {on: () => look('gracz')}), L(`k_${v}2`, v === 'raw' ? S.mie : S.seb)],
    eat: () => [W(1.4, S.table), L('e_1', S.hal, {on: () => look('halinka')}), L('e_2', S.woj, {on: () => look('wojt')}), L('e_3', S.hal, {on: () => look('halinka')}), W(1.1, S.table), L('e_4', S.mie, {on: () => look('mietek')}), W(.9, S.table), L('e_5', S.seb, {on: () => look('seba')}), L('e_6', S.zdz, {on: () => look('zdzisiek')}), W(2.6, S.me)],
    toast: () => [L('x_1', S.raise, {on: () => { look('wojt'); placeDog(...at(.4, -1.3), yawTo([.4, -1.3], SPOT.sluzbowa)); cast.wojt.toast = 1; }}),
      W(2.0, S.rudy, {on: () => { growl(); crackle(); tuned = false; dogs()?.brain.want('stand', 3); look('rudy'); cast.wojt.toast = .4; }}), L('x_2', S.low), W(1.7, S.before, {on: () => { cast.wojt.toast = 0; }}),
      W(4.4, S.before, {on: explode}), W(2.7, u => { const s = sausage.root.position; return {p: s.clone().add(V(-.75, -.1, .55)), a: s, f: 42}; }, {on: () => { slowTo = slow = .2; flight = {p: local(-1.2, .55, 1.05), v: V(.5, 5.2, -.4)}; }}),
      W(2.2, S.wreck, {on: () => { slowTo = 1; flight = null; for (const [g, f, d] of [[.7, 620, 0], [.35, 780, 500], [.22, 540, 1100]]) alarm(g, f, d); for (const d of [300, 900, 1500]) setTimeout(() => snd?.play('dog', {position: local(-20, 30).toArray(), gain: .8}), d); }}),
      L('x_3', S.woj, {on: () => { for (const a of Object.values(cast)) a.duck = 0; look('official'); }}), W(1.6, S.seb, {on: () => look('seba')}), L('x_4', S.seb), L('x_5', S.hal, {on: () => { look('van'); startVan(); }}), W(2.4, S.van), L('x_6', S.zdz), L('x_7', S.woj, {on: () => look('gracz')})],
    map: () => [L('m_1', u => pair(u), {on: () => { look('tube'); }}), L('m_2', null, {on: () => sheet('all')}), L('m_3', null, {on: () => sheet('seal')}), L('m_4', null, {on: () => sheet('marks')}), L('m_5', S.woj, {on: () => { sheet(null); look('gracz'); }}),
      W(2.0, S.me, {on: () => { mobile.hidden = false; mobile.classList.add('dzwoni'); buzz(); setTimeout(buzz, 1100); }}), L('m_6', S.me, {on: () => mobile.classList.remove('dzwoni')}), W(.9, S.me, {on: () => { mobile.hidden = true; fadeTo(1); }}),
      W(2.6, dig, {on: () => { fadeTo(0); toYard(); }}), L('m_7', dig), W(1.5, dig2, {on: clang}), W(1.3, dig2, {on: clang}), W(5.2, dig2, {on: () => { fadeTo(1); done.innerHTML = '<h2>CIĄG DALSZY NASTĄPI</h2><p>Raków: Ostatni Grill</p>'; done.classList.add('on'); }})],
  };
  let flight = null; const pair = u => { const p = ps().position; return {p: V(p.x + 2.1, p.y + 1.6, p.z + 2.3 - .3 * u), a: V(p.x - .3, p.y + 1.3, p.z), f: 42}; };
  const kennel = () => pos(...KENNEL), dig = u => { const k = kennel(); return {p: k.clone().add(V(-2.5 + .5 * u, .75, 1.3)), a: k.add(V(0, .28, 0)), f: 38}; }, dig2 = u => { const k = kennel(); return {p: k.clone().add(V(-1.3 + .2 * u, .62, .75)), a: k.add(V(0, .12, 0)), f: 34}; };

  // ---------- stara mapa
  let old = null; const sheet = view => {
    if (!view) { paper.classList.remove('on'); return; }
    old ??= R.oldMap(world.map, [[47, 189, 'Rynek'], [C.x + 30, C.n - 30, 'Wał nad Czarną'], [12, -30, 'Podole 10']]); if (!old.canvas.parentNode) paper.appendChild(old.canvas);
    paper.classList.add('on'); const [x, y, k] = view === 'seal' ? [...old.seal, 2.5] : view === 'marks' ? [...old.marks[2], 1.9] : [.5, .5, 1];
    old.canvas.style.transform = `scale(${k}) translate(${((.5 - x) * 100 * (k > 1)).toFixed(1)}%,${((.5 - y) * 100 * (k > 1)).toFixed(1)}%) rotate(${view === 'all' ? -1.5 : 1}deg)`;
  };
  const toYard = () => { sheet(null); placeDog(KENNEL[0], KENNEL[1], -.9); dogs()?.brain.want('stand', 4); const k = kennel(); game.player.reset(k.x - 3.4, k.z + 2.2, yawTo([k.x - 3.4, -(k.z + 2.2)], KENNEL)); cut.yard = true; smallTube.visible = false; };

  // ---------- wybuch: nikomu nic się nie dzieje, auto podskakuje i opada osmalone
  function explode() {
    bang(); ringing(); flash = 1; shake = 1; fire = 26; slow = 1; slowTo = .28; const o = cars.official; o.v = V(.6, 8.2, .5); o.w = V(1.9, .5, 2.7);
    o.traverse(c => { if (!c.isMesh) return; if (c.material.name === 'akt2_body') { c.material.color.setRGB(.02, .017, .015); c.material.roughness = .95; } if (c.material.name === 'akt2_glass_dark') c.visible = false; });
    const p = o.position; for (let i = 0; i < 110; i++) { const a = Math.random() * 6.28, e = Math.random() * 1.4, s = 3 + Math.random() * 8; puff.spawn(p.x, p.y + .8, p.z, Math.cos(a) * Math.cos(e) * s, Math.sin(e) * s + 1.5, Math.sin(a) * Math.cos(e) * s, 1.1 + Math.random() * 2.4, Math.random() < .6 ? [5.5, 1.7, .25] : [2.4, .5, .06], .9); }
    for (let i = 0; i < 40; i++) { const a = Math.random() * 6.28, s = 2 + Math.random() * 5; puff.spawn(p.x, p.y + 1, p.z, Math.cos(a) * s, 2 + Math.random() * 5, Math.sin(a) * s, 1.6 + Math.random() * 2, [.05, .045, .04], .8); }
    for (const a of Object.values(cast)) a.duck = 1; look('official');
  }
  const burn = dt => {
    const o = cars.official;
    if (o.v) { o.position.addScaledVector(o.v, dt); o.v.y -= 9.8 * dt; o.rotation.x += o.w.x * dt; o.rotation.z += o.w.z * dt * .4; const y = groundAt(o.position.x, o.position.z); if (o.position.y < y && o.v.y < 0) { o.position.y = y; shake = Math.max(shake, .5); snd?.play('hit_heavy', {position: o.position.toArray(), gain: 1}); if (o.v.y < -4) { o.v.y *= -.22; o.w.multiplyScalar(.3); } else { o.v = null; } } }
    if (!o.v && boomDone()) { o.rotation.x += wrap(-o.rotation.x) * Math.min(1, dt * 9); o.rotation.z += wrap(-o.rotation.z) * Math.min(1, dt * 9); }
    if (fire > 0) { fire -= dt; o.burnt = (o.burnt || 0) + dt; while (o.burnt > .05) { o.burnt -= .05; const p = o.position, x = p.x + (Math.random() - .5) * 2.2, z = p.z + (Math.random() - .5) * 1.4; puff.spawn(x, p.y + .8, z, .3, 1.8 + Math.random(), .1, .5 + Math.random() * .6, [4.2, 1.1, .12], .75 * Math.min(1, fire / 6)); if (Math.random() < .6) puff.spawn(x, p.y + 1.8, z, .7, 2.6, .2, 1.4 + Math.random(), [.035, .032, .03], .6); } }
  };
  const boomDone = () => fire > 0;

  // ---------- czarny bus: trasa po ulicach, dodatkowe okrążenie ronda, zjazd na południowy zachód
  const path = (() => {
    let p = drivingRoute(world.map.roads, [84, -84], [-418, 812]).slice(1, -1).map(q => [...q]);
    const cut = p.findIndex(q => Math.hypot(q[0] - RONDO.x, q[1] - RONDO.n) < 26); if (cut > 0) p = p.slice(0, cut);
    for (let k = 0; k < 2; k++) p = p.flatMap((q, i) => i && i < p.length - 1 ? [[q[0] * .75 + p[i - 1][0] * .25, q[1] * .75 + p[i - 1][1] * .25], [q[0] * .75 + p[i + 1][0] * .25, q[1] * .75 + p[i + 1][1] * .25]] : [q]);
    // pas ruchu po prawej
    p = p.map((q, i) => { const a = p[Math.max(0, i - 1)], b = p[Math.min(p.length - 1, i + 1)], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [q[0] + (b[1] - a[1]) / l * .85, q[1] - (b[0] - a[0]) / l * .85]; });
    const e = p.at(-1), a0 = Math.atan2(e[1] - RONDO.n, e[0] - RONDO.x), a1 = 2.62, turn = ((a1 - a0) % 6.283 + 6.283) % 6.283 + 6.283; for (let i = 1; i <= 60; i++) { const a = a0 + turn * i / 60; p.push([RONDO.x + Math.cos(a) * RONDO.r, RONDO.n + Math.sin(a) * RONDO.r]); }
    const off = p.length; p.push([-452, 838], [-471, 854], [-490, 870.5]); const s = [0]; for (let i = 1; i < p.length; i++) s.push(s[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1])); return {p, s, len: s.at(-1), off: s[off], loop: s[off - 60]};
  })();
  const along = s => { s = clamp(s, 0, path.len - .01); let a = 0, b = path.s.length - 1; while (b - a > 1) { const c = a + b >> 1; if (path.s[c] <= s) a = c; else b = c; } const k = (s - path.s[a]) / (path.s[b] - path.s[a] || 1), p = path.p[a], q = path.p[b]; return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k]; };
  const van = {s: 0, v: 0, on: false, me: 0, next: 90, said: {}};
  function startVan() { Object.assign(van, {s: 4, v: 5, on: true, me: 0, next: 90, said: {}, far: 0, y: null}); cars.van.visible = true; for (const c of crates) { c.live = c.o.visible = false; } tube.visible = false; tubeAt = null; }
  const say1 = (k, id) => { if (van.said[k] || voice.who()) return; van.said[k] = true; talk(id); };
  const driveVan = dt => {
    const g = cars.van; if (!van.on) return;
    const me = game.mode === 'car' ? car().position : ps().position, chase = m.state === 'chase' && m.aboard;
    // postęp gracza na trasie
    let best = 1e9, bs = van.me; for (let s = Math.max(0, van.me - 40); s < van.me + 90; s += 3) { const q = along(s), d = Math.hypot(q[0] - me.x, q[1] + me.z); if (d < best) { best = d; bs = s; } } van.me = bs;
    const gap = van.s - van.me + Math.min(40, best * .5), mine = Math.abs(car().speed || 0), a = along(van.s), b = along(van.s + 7), c = along(van.s + 16), bend = Math.abs(wrap(yawTo(b, c) - yawTo(a, b)));
    let want = !chase ? (van.s < 42 ? 7 : 0) : clamp(mine + (27 - gap) * .55, gap > 140 ? 0 : gap > 95 ? 2.5 : 7, 25); want = Math.min(want, 25 - clamp(bend / .9, 0, 1) * 15); if (chase && gap < 13) want = Math.max(want, Math.min(24, mine + 3)); if (van.s > path.off) want = 24;
    van.v += clamp(want - van.v, -11 * dt, 7.5 * dt); van.s += van.v * dt;
    const p = along(van.s), f = along(van.s + 1.6), r = along(van.s - 1.6), y = groundAt(p[0], -p[1], (van.y ?? groundAt(p[0], -p[1])) + 1), yf = groundAt(f[0], -f[1], y + 1), yr = groundAt(r[0], -r[1], y + 1); van.y = van.y === null ? y : van.y + (y - van.y) * Math.min(1, dt * 14);
    const yaw = yawTo(r, f), roll = wrap(yaw - (van.yaw ?? yaw)) / Math.max(dt, .004); van.yaw = yaw; van.roll = (van.roll || 0) + (clamp(roll * van.v * .006, -.09, .09) - (van.roll || 0)) * Math.min(1, dt * 5);
    g.position.set(p[0], van.y, -p[1]); g.rotation.set(-Math.atan2(yf - yr, 3.2), yaw, van.roll, 'YXZ'); for (const w of g.wheels) w.rotation.x += van.v * dt / .345;
    if (van.v > 9 && Math.random() < dt * 22) puff.spawn(r[0], van.y + .2, -r[1], 0, .5, 0, .5 + Math.random() * .5, [.42, .36, .27], .3);
    if (!chase) return;
    // co jakiś czas z tyłu wypada skrzynka
    if (van.s > van.next && van.s < path.loop) { van.next += 105; const k = crates.find(k => !k.live) || crates[0]; k.live = k.o.visible = true; k.o.position.set(r[0], van.y + 1, -r[1]); k.v.set(Math.sin(yaw) * van.v * .45 + Math.random() - .5, 2.4, Math.cos(yaw) * van.v * .45); k.w.set(Math.random() * 6 - 3, Math.random() * 4 - 2, Math.random() * 6 - 3); say1('crate', 'p_2'); snd?.play('thud', {position: g.position.toArray(), gain: 1}); }
    if (van.s > 520) say1('bend', 'p_3'); if (van.s > path.loop - 170) say1('rondo', 'p_4');
    van.far = gap > 85 ? van.far + dt : 0; if (van.far > 5) { van.far = -25; if (!voice.who()) talk('p_far'); }
    if (!tubeAt && van.s > path.off + 9) { tubeAt = {x: p[0], n: p[1]}; tube.visible = true; tube.position.set(p[0], van.y + 1.1, -p[1]); tube.v = 2; clang(); }
    if (van.s >= path.len - 1) { van.on = false; g.visible = false; voice.hush(); talk('p_5'); m.step('chase'); }
  };
  const tumble = dt => {
    for (const k of crates) { if (!k.live) continue; const o = k.o, y = groundAt(o.position.x, o.position.z, o.position.y + .5), c = car().position, dx = o.position.x - c.x, dz = o.position.z - c.z, h = car().heading, fw = dx * Math.sin(h) + dz * Math.cos(h), sd = dx * Math.cos(h) - dz * Math.sin(h), v = car().speed || 0;
      if (Math.abs(v) > 1 && Math.abs(fw) < 2.5 && Math.abs(sd) < 1.15 && o.position.y < y + 1) { k.v.set(Math.sin(h) * v * 1.15 + (sd > 0 ? 2 : -2) * Math.cos(h), 2.5 + Math.abs(v) * .18, Math.cos(h) * v * 1.15 - (sd > 0 ? 2 : -2) * Math.sin(h)); k.w.set(Math.random() * 12 - 6, Math.random() * 8 - 4, Math.random() * 12 - 6); snd?.play('hit_light', {position: o.position.toArray(), gain: .9}); }
      k.v.y -= 9.8 * dt; o.position.addScaledVector(k.v, dt); o.rotation.x += k.w.x * dt; o.rotation.y += k.w.y * dt; o.rotation.z += k.w.z * dt;
      if (o.position.y < y) { o.position.y = y; if (k.v.y < -1.5) snd?.play('thud', {position: o.position.toArray(), gain: .5}); k.v.y *= -.3; const f = Math.exp(-dt * 3.2); k.v.x *= f; k.v.z *= f; k.w.multiplyScalar(Math.exp(-dt * 6)); for (const ax of ['x', 'z']) o.rotation[ax] += wrap(Math.round(o.rotation[ax] / (Math.PI / 2)) * Math.PI / 2 - o.rotation[ax]) * Math.min(1, dt * 6); } }
    if (tubeAt && tube.visible) { const y = groundAt(tube.position.x, tube.position.z, tube.position.y + .4) + .045; tube.v -= 9.8 * dt; tube.position.y += tube.v * dt; if (tube.position.y < y) { tube.position.y = y; tube.v *= -.35; } tube.rotation.y += Math.abs(tube.v) * dt * 2; }
  };

  // ---------- przerywniki
  const begin = (kind, list) => { voice.hush(); talkT = 0; input.clear?.(); skipWanted = false; game.prompt = ''; cut = {kind, list, i: -1, t: 0, st: 0, dur: 0, look: V()}; document.body.classList.add('cine'); cine.classList.add('on'); K.loco.noLook = true; next(); };
  const next = () => {
    cut.i++; const s = cut.list[cut.i]; card.classList.remove('on'); if (!s) return finish(false);
    cut.st = 0; cut.step = s; if (s.id) cut.dur = voice.say(s.id) + .25; else { cut.dur = s.dur; voice.hush(); } s.on?.(); if (s.card) { card.innerHTML = `<b>${s.card[0]}</b><span>${s.card[1]}</span>`; void card.offsetWidth; card.classList.add('on'); }
  };
  const release = (x, n, yaw, soft = true) => {
    game.player.reset(x, -n, yaw); ps().grounded = true; game.snapshot?.(); game.publish?.(1); const rig = game.camera; rig.yaw = yaw + .35; rig.pitch = .18; rig.pivot = null; rig.footDistance = rig.distance = 3.2; rig.key = 'foot:' + rig.footView;
    rig.blend = soft ? 0 : 1; rig.from = soft ? {position: {...camera.position}, target: {...cut.look}, fov: camera.fov} : null; rig.fromInside = false;
  };
  const clean = () => { voice.hush(); card.classList.remove('on'); hint.hidden = gauge.hidden = mobile.hidden = true; paper.classList.remove('on'); document.body.classList.remove('cine'); cine.classList.remove('on'); K.loco.noLook = false; slow = slowTo = 1; flight = null; cook = null; for (const a of Object.values(cast)) { a.duck = 0; a.toast = 0; a.gaze = null; } input.clear?.(); };
  const finish = skipped => {
    const kind = cut.kind; if (skipped) { fadeTo(1); setTimeout(() => fadeTo(0), 80); }
    if (kind === 'arrive') { release(...at(1.2, -2.3), yawTo([1.2, -2.3], SPOT.grill), !skipped); m.step('arrive'); }
    if (kind === 'verdict') { release(...at(1.4, -2.0), yawTo([1.4, -2], SPOT.table), !skipped); m.step('cook'); bites = 0; }
    if (kind === 'eat') { m.step('eat'); clean(); cut = null; begin('toast', SCRIPT.toast()); return; }
    // po wczytaniu zapisu auto bywa pod domem: na pościg ma stać przy polanie
    if (kind === 'toast') { const p = car().position; if (inGlade(p.x, -p.z) > 45) parkAudi(); if (!van.on) startVan(); if (!(fire > 0)) explode(); shake = flash = 0; tuned = false; sausage.root.visible = fork.visible = false; cars.official.v = null; { const p = local(...SPOT.sluzbowa); cars.official.position.copy(p); cars.official.rotation.set(0, -1.4, 0); } release(...at(-2.6, -2.2), yawTo([-2.6, -2.2], SPOT.audi), !skipped); m.step('toast'); }
    if (kind === 'map') { const k = KENNEL; release(k[0] - 3.2, k[1] - 2, yawTo([k[0] - 3.2, k[1] - 2], k), false); m.step('map'); dogBack(); setTimeout(() => { done.classList.remove('on'); fadeTo(0); }, 400); game.placeCar({x: 11.5, z: 30, heading: Math.PI}); game.snapshot?.(); resetWorld(); }
    clean(); cut = null;
  };
  const resetWorld = () => { fire = 0; resetOfficial(); cars.van.visible = tube.visible = false; van.on = false; tubeAt = null; tuned = true; for (const k of crates) k.live = k.o.visible = false; for (const o of [sausage.root, fork, mug, smallTube, handset]) o.visible = false; near = false; };
  const abort = () => { if (cut) { const p = ps().position; game.player.reset(p.x, p.z, ps().yaw); } clean(); cut = null; fadeTo(0); talkT = 0; dogBack(); resetWorld(); };

  // ---------- ruszt: własna, prosta kamera i E
  const startCook = () => { cook = new Sausage(); cook.put(); cook.t = 0; cook.turn = 0; cook.warn = {}; begin('cook', [{dur: 1e9, shot: () => ({p: local(1.72, -1.72, 1.62), a: local(2.32, -.52, 1.02), f: 38})}]); gauge.hidden = hint.hidden = false; look('grill'); };
  const press = () => {
    if (!cut) return;
    if (cut.kind === 'cook' && cook) { const r = cook.press(); if (r === 'flip') { cook.turn = 1; munch(); } if (r === 'take') { const v = cook.verdict; cut.v = v; gauge.hidden = hint.hidden = true; const c = cook; clean(); cook = c; cut = null; begin('verdict', SCRIPT.verdict(v)); } }
    else if (cut.kind === 'eat' && bite <= 0 && bites < 5) { bite = 1; }
  };
  const feed = () => { if (cut?.kind !== 'eat' || thrown || bites > 4 || cut.fed) return; cut.fed = true; const h = player.headPos(); thrown = {p: h.clone(), v: V(1.55, 1.9, .95), t: 0}; bites++; if (!cut.list.some(s => s.id === 'e_rudy')) cut.list.splice(cut.i + 1, 0, L('e_rudy', S.rudy2, {on: () => look('rudy')})); };
  addEventListener('keydown', e => { if (!cut || !$('keys').hidden) return; if (e.code === 'Enter') skipWanted = true; if (e.code === 'KeyG') feed(); });
  const $ = id => document.getElementById(id); hint.onclick = e => { const k = e.target.dataset?.k; if (k === 'e') press(); if (k === 'g') feed(); };

  const inGlade = (x, n) => Math.hypot(x - C.x, n - C.n);
  // ---------- klatka przed symulacją; true, gdy scena prowadzi kamerę
  const before = dt => {
    if (!m.act2 && !cut) return false;
    if (!cut) {
      const p = game.mode === 'foot' ? ps().position : car().position, x = p.x, n = -p.z, d = inGlade(x, n), onFoot = game.mode === 'foot', nearTo = (k, r) => Math.hypot(x - spot(k)[0], n - spot(k)[1]) < r;
      if (board > 0) { board -= dt; if (board <= 0) { m.aboard = true; fadeTo(0); seat.next.calm = seat.time + 14; talk(m.state === 'ride' ? 'r_start1' : 'p_1'); } }
      else if (game.mode === 'car' && !m.aboard && ((m.state === 'ride' && Math.hypot(x - K.WOJT.x, n - K.WOJT.n) < 62) || (m.state === 'chase' && d < 60))) { board = .45; fadeTo(1); if (m.state === 'chase' && !van.on) startVan(); }
      if (m.state === 'ride' && m.aboard && game.mode === 'car') {
        const v = car().speed * 3.6, id = voice.who() && seat.queue?.kind !== 'hit' ? null : seat.update(dt, {kmh: v, offroad: d > 60 && [0, 4, 9].includes(car().surface), wet: (world.waterAt(x, p.z) ?? -99) > p.y + .1});
        if (id && board <= 0) seat.spoke(talk(id)); if (d < 75 && !near && !voice.who()) { near = true; seat.spoke(talk('r_near')); }
        if (d < 18 || (d < 30 && Math.abs(v) < 25)) { arrive(); return true; }
      }
      game.interact = null; if (onFoot) {
        if (m.state === 'cook' && nearTo('cook', 1.9)) game.interact = {prompt: 'E — połóż kiełbasę na ruszcie', use: startCook};
        if (m.state === 'eat' && (nearTo('seat', 1.7) || nearTo('table', 1.9))) game.interact = {prompt: 'E — usiądź', use: () => { fadeTo(1); setTimeout(() => fadeTo(0), 220); bites = 0; thrown = null; begin('eat', SCRIPT.eat()); hint.hidden = false; }};
        if (m.state === 'tube' && tubeAt && Math.hypot(x - tube.position.x, n + tube.position.z) < 2) game.interact = {prompt: 'E — podnieś tubę', use: () => { tube.visible = false; smallTube.visible = true; m.step('tube'); const s = ps(), y = s.yaw; wojt.root.position.copy(pos(x + Math.sin(y + .5) * 1.25, n - Math.cos(y + .5) * 1.25)); wojt.yaw = wojt.want = y + .5 + Math.PI; m.aboard = false; cut = null; begin('map', SCRIPT.map()); cut.spot = pos(x, n); cut.yaw = y + .5; }};
      }
      return false;
    }
    input.update(); input.consumeLook(); input.consumeWheel(); const jump = input.pressed('jump'), use = input.pressed('use'); input.endFrame(); game.prompt = ''; game.camera.hideDriver = false;
    if (use) press(); if (!cut) return false;
    if ((skipWanted || (jump && cut.t > .5))) { skipWanted = false; if (cut.kind === 'cook') { if (cook) { cook.sides = [.7, .7]; } clean(); cut = null; m.step('cook'); fadeTo(1); setTimeout(() => fadeTo(0), 80); cut = {look: V()}; release(...at(1.4, -2.0), yawTo([1.4, -2], SPOT.table), false); cut = null; bites = 0; return false; } finish(true); return !!cut; }
    slow += (slowTo - slow) * (1 - Math.exp(-dt * 3)); cut.t += dt; cut.st += dt; voice.tick(dt); if (cut.st >= cut.dur) { next(); if (!cut) return false; }
    stage(dt); const s = cut.step, f = (s.shot || S.all)(clamp(cut.st / Math.max(cut.dur > 1e8 ? 4 : cut.dur, 1.5), 0, 1)); shake *= Math.exp(-dt * 1.7);
    camera.up.set(0, 1, 0); camera.position.copy(f.p).add(V((Math.random() - .5) * .16 * shake, (Math.random() - .5) * .16 * shake, 0)); camera.position.y = Math.max(camera.position.y, groundAt(camera.position.x, camera.position.z) + .22); camera.lookAt(f.a); cut.look.copy(f.a);
    const fov = camera.aspect < 1.5 ? 2 * Math.atan(Math.tan(f.f * rad / 2) * 1.6 / Math.max(camera.aspect, .6)) / rad : f.f; if (Math.abs(camera.fov - fov) > .01) { camera.fov = fov; camera.updateProjectionMatrix(); }
    return true;
  };
  const parkAudi = () => { const [x, n] = spot('audi'); game.placeCar({x, z: -n, heading: -Math.PI / 2}); };
  const arrive = () => { fadeTo(1); setTimeout(() => fadeTo(0), 420); voice.hush(); m.aboard = false; parkAudi(); const e = pos(...spot('enter')); game.player.reset(e.x, e.z, yawTo(SPOT.enter, SPOT.meet)); game.snapshot?.(); game.publish?.(1); m.step('ride'); placeDog(...spot('rudy'), yawTo(SPOT.rudy, SPOT.grill)); begin('arrive', SCRIPT.arrive()); };
  // gdzie w ujęciu stoi gracz
  const stage = dt => {
    const k = cut.kind;
    if (cut.step.walk) { const u = clamp(cut.st / (cut.dur - .3), 0, 1), a = pos(...spot('enter')).lerp(pos(...spot('meet')), u); a.y = groundAt(a.x, a.z); setPlayer(a, yawTo(SPOT.enter, SPOT.meet), u < 1 ? 1.35 : 0); wojt.walkU = u; return; }
    wojt.walkU = null; if (k === 'arrive') setPlayer(pos(...spot('meet')), yawTo(SPOT.meet, SPOT.table), 0);
    if (k === 'cook' || k === 'verdict') setPlayer(pos(...spot('cook')), Math.PI, 0);
    if (k === 'eat' || k === 'toast') { const up = k === 'toast' && fire > 0 && cut.i > 5; setPlayer(pos(...(up ? at(-2.2, -.7) : spot('seat'))), up ? yawTo([-2.2, -.7], SPOT.wojt) : Math.PI, 0, up ? 'idle' : 'sit_bench'); }
    if (k === 'map' && !cut.yard) setPlayer(cut.spot, cut.yaw, 0);
  };

  // ---------- postacie
  const target = k => k === 'rudy' ? (() => { const d = dogs(); return d ? V(d.brain.x, d.y + .4, d.brain.z) : local(0, 0, 1); })() : k === 'official' ? cars.official.position.clone().add(V(0, 1, 0)) : k === 'van' ? cars.van.position.clone().add(V(0, 1, 0)) : k === 'grill' ? local(...SPOT.grill, .95) : k === 'tube' ? smallTube.position.clone() : cast[k]?.headPos();
  const gesture = (a, w, time) => { if (w < .02) return; for (const i of a.sit ? [1] : [1, 0]) { const side = i ? -1 : 1, f = a.yawDir(), l = V(f.z, 0, -f.x).multiplyScalar(side), e = voice.mouth(a.key), sh = a.loco.arms[i].chain.a.getWorldPosition(V()), ph = time * 2.7 + i * 1.9; a.arm(i, sh.addScaledVector(f, .3 + .05 * Math.sin(ph * 1.3)).addScaledVector(l, .1 + .07 * Math.sin(ph)).add(V(0, -.2 + .13 * e + .05 * Math.sin(ph * 1.7), 0)), w * (i ? 1 : .55 + .45 * Math.sin(time * .8)), {fingers: f.clone().add(V(0, .3, 0)).normalize(), normal: V(0, 1, 0).addScaledVector(l, -.5).normalize()}); a.fingers(i, 'flat', w * .7); } };
  const grip = (o, a, i, rot) => { const h = a.hands[i]; a.root.updateMatrixWorld(true); o.position.copy(h.hand.getWorldPosition(V()).lerp(h.middle.getWorldPosition(V()), .8)).addScaledVector(h.normal.clone().applyQuaternion(h.hand.getWorldQuaternion(Q())), .028); o.rotation.set(...rot); };
  const env = {ground: (x, z, y) => groundAt(x, z, y + .35), push: (x, z, r, y) => world.colliders.resolveCircle(x, z, r, y - .1, y + .3), water: (x, z) => world.waterAt?.(x, z) ?? null};
  const knock = e => { const a = Object.values(cast).find(a => a.pid === e.id && a !== player); if (!a || cut) return false; a.down ??= new Knockdown(a.c, {env, random: Math.random, home: () => a.back, say: k => { const id = a === wojt ? (k === 'krzyk' ? 'w_lot' : 'w_down') : (k === 'krzyk' ? 'o' : 'u') + (a.key === 'halinka' ? 'k' : 'm') + (1 + Math.floor(Math.random() * 4)); return G.chatter?.say(id, () => a.headPos().add(V(0, .42, 0)), a) || 0; }, sound: (n, g, p) => snd?.play(n, {gain: g, position: p.toArray()})}); a.loco.restore(); a.back = {x: a.root.position.x, z: a.root.position.z, yaw: a.home}; a.down.hit(e.vx, e.vz); return true; };
  const stepDown = (a, dt) => { if (!a.down) return false; if (!cut && a.down.update(dt, car().position)) return true; const b = a.back; a.down = null; a.c.mix.stopAllAction(); a.c.cur = null; a.c.name = ''; a.root.position.set(b.x, groundAt(b.x, b.z), b.z); a.yaw = b.yaw; return false; };
  const actor = (a, dt, visible) => {
    a.root.visible = visible; if (!visible) return; if (stepDown(a, dt)) return;
    const speaking = voice.who() === a.key, moving = a === wojt && wojt.walkU != null && wojt.walkU < 1;
    let want = a.want; const g = cut && a.gaze && a.gaze !== a.key ? target(a.gaze) : null; if (!a.sit && g && a !== guests.zdzisiek) want = Math.atan2(g.x - a.root.position.x, g.z - a.root.position.z); if (a === guests.zdzisiek && g) want = clamp(wrap(Math.atan2(g.x - a.root.position.x, g.z - a.root.position.z)), -1.1, 1.1); if (moving) want = yawTo(SPOT.enter, SPOT.wojt);
    a.yaw += wrap(want - a.yaw) * (1 - Math.exp(-dt * 5)); a.root.rotation.set(0, a.yaw, 0);
    a.loco.restore(); a.c.clip(a.sit ? 'sit_bench' : moving ? 'walk' : speaking ? 'talk' : 'idle', .35, moving ? 1.1 : 1); a.c.mix.update(dt); a.loco.capture(); a.root.updateWorldMatrix(true, true);
    if (!a.sit && !a.riding) a.loco.walker(dt, {yaw: a.yaw, speed: moving ? 1.3 : 0, ground: (x, z) => groundAt(x, z, a.root.position.y + .5)}); a.root.updateWorldMatrix(true, true); pose(a, dt, speaking); a.animateFace(dt, voice.mouth(a.key));
  };
  // gesty, skulenie przy wybuchu, wzrok
  const pose = (a, dt, speaking) => {
    a.ducked += (a.duck - a.ducked) * (1 - Math.exp(-dt * (a.duck ? 14 : 3))); a.talkW += ((speaking && !a.ducked ? 1 : 0) - a.talkW) * (1 - Math.exp(-dt * 6));
    if (a.ducked > .02) { const f = a.yawDir(), l = V(f.z, 0, -f.x), q = Q().setFromAxisAngle(l, .34 * a.ducked); for (const n of ['spine_01', 'spine_02', 'spine_03']) rotateWorld(a.root.getObjectByName(n), q); for (const i of [0, 1]) { const h = a.headPos().addScaledVector(l, i ? -.12 : .12).addScaledVector(f, .08).add(V(0, .16, 0)); a.arm(i, h, a.ducked, null, V(0, -.3, 0).addScaledVector(l, i ? -1 : 1).addScaledVector(f, .4)); } return; }
    a.toastW = (a.toastW || 0) + ((a.toast || 0) - (a.toastW || 0)) * (1 - Math.exp(-dt * 5));
    if (a === guests.zdzisiek && !speaking && !cut) { const p = local(SPOT.grill[0] - .1 + .12 * Math.sin(t * .9), SPOT.grill[1] + .1, R.GRATE + .2); a.arm(1, p, .9, null); a.lookAt(local(...SPOT.grill, R.GRATE), .7); }
    if (a === wojt && a.toastW > .02) { const f = a.yawDir(), l = V(f.z, 0, -f.x), sh = a.loco.arms[1].chain.a.getWorldPosition(V()); a.arm(1, sh.addScaledVector(f, .34).addScaledVector(l, -.08).add(V(0, .04 + .22 * a.toastW, 0)), a.toastW, {fingers: f.clone().add(V(0, .15, 0)).normalize(), normal: l.clone()}); a.fingers(1, 'curl', a.toastW); } else gesture(a, a.talkW, t + a.key.length);
    const g = a.gaze && a.gaze !== a.key ? target(a.gaze) : !cut && a.root.position.distanceTo(ps().position) < 7 ? player.headPos() : null; if (g) a.lookAt(g, .9); if (speaking) a.nod(Math.sin(t * 5.3 + a.key.length) * .05 * voice.mouth(a.key));
  };
  // wójt na fotelu pasażera: miednica w lustrzanym miejscu miednicy kierowcy
  const rideAlong = dt => {
    const c = G.activeCar ?? K.C, a = wojt; a.root.visible = true; c.updateMatrixWorld(true); player.root.updateMatrixWorld(true); a.riding = true;
    a.loco.restore(); a.c.clip('sit_bench', 0.01); a.c.mix.update(dt); a.loco.capture(); a.root.quaternion.copy(c.quaternion); a.yaw = car().heading; a.root.updateWorldMatrix(true, true);
    const mine = game.mode === 'car' ? c.worldToLocal(player.pelvis.getWorldPosition(V())) : a.hip ?? V(.37, .62, -.1); if (game.mode === 'car') a.hip = mine.clone(); const to = c.localToWorld(V(-mine.x, mine.y, mine.z)), have = a.pelvis.getWorldPosition(V()); a.root.position.add(to.sub(have)); a.root.updateWorldMatrix(true, true);
    a.talkW += ((voice.who() === 'wojt' ? 1 : 0) - a.talkW) * (1 - Math.exp(-dt * 6)); const fast = Math.abs(car().speed) > 17, f = V(Math.sin(a.yaw), 0, Math.cos(a.yaw)), l = V(f.z, 0, -f.x), sh = a.loco.arms[1].chain.a.getWorldPosition(V());
    // przy ostrej jeździe trzyma się uchwytu nad drzwiami
    a.grab = (a.grab || 0) + ((fast ? 1 : 0) - (a.grab || 0)) * (1 - Math.exp(-dt * 4)); a.arm(1, sh.clone().addScaledVector(l, -.1).addScaledVector(f, .16).add(V(0, .2, 0)), a.grab, null); if (a.talkW > .02) { const s0 = a.loco.arms[0].chain.a.getWorldPosition(V()); a.arm(0, s0.addScaledVector(f, .32).add(V(0, -.12 + .1 * voice.mouth('wojt'), 0)), a.talkW, null); }
    if (voice.who() === 'wojt' && game.mode === 'car') a.lookAt(player.headPos(), .75);
  };

  const tags = Object.entries(GUESTS).map(([k, [a, b]]) => { const e = document.createElement('div'); e.className = 'gosc'; e.innerHTML = `${a}<span>${b}</span>`; e.hidden = true; document.body.appendChild(e); return {k, e}; });
  let smoke = 0;
  // ---------- klatka po animacji gracza
  const after = dt => {
    const real = dt; dt *= slow; t += dt; const cam = camera.position, live = party(), dist = Math.hypot(cam.x - C.x, cam.z + C.n), show = live && dist < 190;
    world.hush = cut && cut.kind !== 'map' ? {x: C.x + 8, z: -C.n, r: 60} : null;
    camp.visible = show; cars.official.visible = live && dist < 320;
    if (talkT > 0 && !cut) { voice.tick(real); if ((talkT -= real) <= 0) voice.hush(); }
    for (const a of Object.values(guests)) { const [x, n] = spot(a.key); if (!a.down) a.root.position.set(x, groundAt(x, -n), -n); a.pid = 1100 + Object.keys(guests).indexOf(a.key); actor(a, dt, show && dist < 130 && !cut?.yard); }
    wojt.riding = false; wojt.pid = 1000;
    if (live && m.aboard) rideAlong(dt);
    else if (owns()) {
      if (m.state !== 'map' && m.state !== 'tube') { const [x, n] = wojt.walkU != null ? [0, 1].map(i => at(SPOT.enter[0] + .9 + (SPOT.wojt[0] - SPOT.enter[0] - .9) * wojt.walkU, SPOT.enter[1] - .4 + (SPOT.wojt[1] - SPOT.enter[1] + .4) * wojt.walkU)[i]) : spot('wojt'); if (!wojt.down) wojt.root.position.set(x, groundAt(x, -n), -n); wojt.want = wojt.home = yawTo(SPOT.wojt, SPOT.table); }
      actor(wojt, dt, !cut?.yard);
    }
    // gracz w ujęciach
    if (cut) { player.yaw = ps().yaw; const sp = voice.who() === 'gracz'; player.root.updateWorldMatrix(true, true);
      const e = clamp(1 - Math.abs(bite * 2 - 1), 0, 1); if (bite > 0 && cut.kind === 'eat') { const was = bite; bite -= dt / 1.1; if (was > .5 && bite <= .5) { bites++; munch(); } }
      if (cut.kind === 'eat') { const f = player.yawDir(), l = V(f.z, 0, -f.x), sh = player.loco.arms[1].chain.a.getWorldPosition(V()), rest = sh.addScaledVector(f, .34).addScaledVector(l, .04).add(V(0, -.26, 0)), mouth = player.headPos().addScaledVector(f, .2).addScaledVector(l, -.17).add(V(0, -.1, 0)); player.arm(1, rest.lerp(mouth, ease(e)), 1, {fingers: f.clone().add(V(0, .5, 0)).normalize(), normal: l.clone()}); player.fingers(1, 'curl', 1); }
      if (cut.kind === 'cook' && cook) { const lift = Math.sin(Math.PI * clamp(cook.turn, 0, 1)); player.arm(1, local(2.46, -1.12, R.GRATE + .2 + .1 * lift), 1, null); player.fingers(1, 'curl', 1); fork.visible = true; grip(fork, player, 1, [0, 0, 0]); fork.quaternion.setFromUnitVectors(V(0, 1, 0), sausage.root.position.clone().add(V(0, .02, .05)).sub(fork.position).normalize()); }
      if (cut.kind === 'map' && !cut.yard) { const f = player.yawDir(), p = V(ps().position.x, ps().position.y + 1.18, ps().position.z).addScaledVector(f, .4); const l = V(f.z, 0, -f.x), ring = !mobile.hidden; if (ring) player.arm(1, player.headPos().addScaledVector(l, -.16).addScaledVector(f, .06).add(V(0, -.02, 0)), 1, null); else player.arm(1, p.clone().addScaledVector(l, -.14), 1, null); player.arm(0, p.clone().addScaledVector(l, .14), 1, null); smallTube.position.copy(p); smallTube.rotation.set(0, ps().yaw, 0); smallTube.visible = true; }
      player.duck = cut.kind === 'toast' ? guests.seba.duck : 0; if (player.duck || player.ducked > .02) pose(player, dt, sp); else { if (player.gaze && player.gaze !== 'gracz') { const g = target(player.gaze); if (g) player.lookAt(g, .85); } }
    }
    // kubek w ręce wójta
    mug.visible = owns() && !m.aboard && ['toast'].includes(m.state) && !!cut && (wojt.toastW || 0) > .1; if (mug.visible) grip(mug, wojt, 1, [0, wojt.yaw, 0]);
    // kiełbasa: ruszt, widelec, lot
    const eat = m.state === 'eat' || cut?.kind === 'verdict' || cut?.kind === 'eat', c = cook || {sides: [.7, .7]};
    if (cut?.kind === 'cook' && cook) {
      cook.update(dt); cook.t += dt; cook.turn = Math.max(0, cook.turn - dt / .6); const w = cook.warn, h = cook.heat;
      sausage.root.visible = true; sausage.root.position.copy(local(2.38, -.66, R.GRATE + .02 + .13 * Math.sin(Math.PI * cook.turn))); sausage.root.rotation.set(cook.turn * Math.PI, 1.35, 0); const [up, dn] = [cook.sides[1 - cook.down], cook.sides[cook.down]]; sausage.a.value = cook.turn > .5 ? dn : up; sausage.b.value = cook.turn > .5 ? up : dn;
      if (h > .62 && !w.flip && cook.flips === 0 && !voice.who()) { w.flip = 1; talk('k_flip'); } if (h > .95 && !w.smell && !voice.who()) { w.smell = 1; talk('k_smell'); } if (talkT > 0) { talkT -= real; if (talkT <= 0) voice.hush(); }
      const b = i => `<div><i style="left:${clamp(cook.sides[i] / 1.25 * 100, 0, 99).toFixed(1)}%"></i></div>`; gauge.innerHTML = 'Strona 1' + (cook.down === 0 ? ' · na żarze' : '') + b(0) + 'Strona 2' + (cook.down === 1 ? ' · na żarze' : '') + b(1); setHint(`<button data-k="e"><kbd>E</kbd> ${cook.next} kiełbasę</button>`);
      if (hiss) hiss.value = .55;
    } else if (flight) { flight.v.y -= 9.8 * dt; flight.p.addScaledVector(flight.v, dt); if (flight.p.y < groundAt(flight.p.x, flight.p.z) + .03) { flight.p.y = groundAt(flight.p.x, flight.p.z) + .03; flight.v.set(0, 0, 0); } sausage.root.visible = true; fork.visible = false; sausage.root.position.copy(flight.p); sausage.root.rotation.set(t * 5, t * 3, t * 9); sausage.root.scale.setScalar(1); }
    else { const on = eat && P.root.visible && bites < 5; sausage.root.visible = fork.visible = on; if (on) { if (!cut || cut.kind === 'verdict') { const f = player.yawDir(), l = V(f.z, 0, -f.x), sh = player.loco.arms[1].chain.a.getWorldPosition(V()); player.arm(1, sh.addScaledVector(f, .33).addScaledVector(l, -.02).add(V(0, -.2, 0)), 1, {fingers: f.clone().add(V(0, .4, 0)).normalize(), normal: l.clone()}); player.fingers(1, 'curl', 1); }
      grip(fork, player, 1, [0, 0, 0]); const f = player.yawDir(), dir = V(0, .75, 0).addScaledVector(f, .35).addScaledVector(V(f.z, 0, -f.x), .3).normalize(); fork.quaternion.setFromUnitVectors(V(0, 1, 0), dir); sausage.root.position.copy(fork.position).addScaledVector(dir, .27); sausage.root.quaternion.setFromAxisAngle(V(0, 1, 0), player.root.rotation.y + .25); sausage.a.value = c.sides[0]; sausage.b.value = c.sides[1]; sausage.root.scale.set(1 - bites * .17, 1, 1); } }
    if (cut?.kind !== 'eat' && !flight) sausage.root.scale.set(1, 1, 1);
    if (cut?.kind === 'eat') setHint(bites < 5 ? `<button data-k="e"><kbd>E</kbd> gryź</button>${cut.fed ? '' : '<button data-k="g"><kbd>G</kbd> rzuć kawałek Rudemu</button>'}` : '');
    // kęs dla Rudego
    if (thrown) { thrown.t += dt; const d = dogs(); if (d && thrown.t > .55) { d.brain.want('stand', 4); d.brain.act('wag'); munch(); thrown = null; } }
    // dym z rusztu, pożar, bus, skrzynki
    if (show && dist < 90 && (smoke += dt) > .16) { smoke = 0; const p = local(SPOT.grill[0] + (Math.random() - .5) * .6, SPOT.grill[1], R.GRATE + .1); puff.spawn(p.x, p.y, p.z, .25 + Math.random() * .15, .7 + Math.random() * .3, .08, .16 + Math.random() * .18, [.62, .62, .64], .2); }
    if (live) burn(dt); driveVan(dt); tumble(dt); puff.update(dt, car(), false);
    bulbs.glow.value = boom() ? .15 + .5 * (Math.sin(t * 31) > .2) * (Math.sin(t * 2.1) > .3) : .85 + .15 * Math.sin(t * 1.3);
    if (flash > .01) { flash *= Math.exp(-real * 4); } K.flash?.(flash);
    audioLoops(); if (hiss && cut?.kind !== 'cook') hiss.value = show ? .12 / (1 + (dist / 5) ** 2) : 0; if (tune) tune.value = show && tuned && !boom() ? .55 / (1 + (dist / 8) ** 2) * (voice.who() ? .35 : 1) : 0;
    // Rudy kopie przy budzie
    const d = dogs(); if (d) { d.dig = cut?.yard ? .46 + .16 * Math.sin(t * 17) : 0; if (cut?.yard) { smallTube.visible = cut.i >= 10; smallTube.position.copy(kennel()).add(V(-.42, .02, .16)); smallTube.rotation.set(.35, 1.0, .25); } if (cut?.yard && Math.random() < dt * 26) { const k = kennel(), y = d.brain.yaw; puff.spawn(k.x + Math.sin(y) * .35, k.y + .08, k.z + Math.cos(y) * .35, -Math.sin(y) * 2, 1.6, -Math.cos(y) * 2, .14 + Math.random() * .12, [.12, .075, .04], .9); } }
    if (live && !dogHome && ['cook', 'eat'].includes(m.state) && d) placeDog(...spot('rudy'), yawTo(SPOT.rudy, SPOT.grill)); if (!live && dogHome && !cut) dogBack();
    for (const {k, e} of tags) { let on = false; if (show && !cut && dist < 24) { const p = k === 'rudy' ? target('rudy')?.add(V(0, .3, 0)) : cast[k].headPos().add(V(0, .32, 0)); const v = p?.project(camera); if (v && v.z < 1 && Math.abs(v.x) < .95 && Math.abs(v.y) < .95) { on = true; e.style.left = (v.x + 1) * innerWidth / 2 + 'px'; e.style.top = (1 - v.y) * innerHeight / 2 + 'px'; } } e.hidden = !on; }
  };
  let hintText = null; const setHint = h => { if (h !== hintText) { hintText = h; hint.innerHTML = h; } hint.hidden = !h; };
  const owns = () => m.act2 && !(m.state === 'ride' && !m.aboard);
  game.on('knock', () => seat.event('hit')); game.on('impact', e => { if (e.speed > 2.2) seat.event('crash'); });
  const spots = k => { if (k === 'auto') { const p = car().position; return {x: p.x, n: -p.z, y: p.y + 2.1}; } if (k === 'bus') { const p = cars.van.position; return {x: p.x, n: -p.z, y: p.y + 2.7}; } if (k === 'tuba') { const p = tube.position; return {x: p.x, n: -p.z, y: p.y + .8}; } const [x, n] = k === 'polana' ? at(-5, -6.5) : spot(k === 'lawka' ? 'seat' : k), y = groundAt(x, -n); return {x, n, y: y + (k === 'polana' ? 2.4 : 1.75)}; };
  return {before, after, abort, owns, knock, target: spots, has: k => ['auto', 'bus', 'tuba', 'polana', 'grill', 'lawka'].includes(k), skip: () => { skipWanted = true; }, press, feed, atGlade: (x, n) => inGlade(x, n) < 60,
    stepDown, people: () => m.act2 && !cut ? Object.values(guests).map(a => ({a, id: a.pid})).concat(owns() && !m.aboard ? [{a: wojt, id: 1000}] : []).filter(o => o.id && !o.a.down?.flying).map(({a, id}) => { const p = a.down?.position || a.root.position; return {id, x: p.x, z: p.z, y: p.y, r: .32}; }) : [],
    hides: () => false, movers: [...Object.values(guests).map(a => a.root), cars.van, cars.official, sausage.root, fork, mug, smallTube, tube, ...crates.map(k => k.o)],
    get cut() { return cut && {kind: cut.kind, i: cut.i, step: cut.step?.id || 'akcja', shot: '', t: cut.t, st: cut.st, dur: cut.dur}; }, get cook() { return cook; }, van, path, tubeSpot: () => tubeAt, guests, C};
}

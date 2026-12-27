// Rozgrywka sprzężona ze światem: auto, gracz, przechodnie, bramy, dźwięk, HUD i minimapa
import * as THREE from 'three/webgpu';
import {vec3, vec4, float, uniform, positionWorld, normalView, positionViewDirection, dot, pow, max, mix, mx_noise_float, cameraPosition, length, smoothstep, positionLocal, sin, cos, cross, step, reflect, normalWorld, Fn, time} from 'three/tsl';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import {wires, Dust, fountain} from './fx.js';
import {Gameplay, Input, Colliders} from './gameplay/index.js';
import {inYard, markYardCars, yardVehicle} from './yard.js';
import {makeCrowd} from './crowd.js';
import {makeChatter} from './chatter.js';
import {Locomotor, wheelGrip, doorHandle, surfaceProbe} from './locomotion.js';
import {setupMission} from './mission_scene.js';
import {driverArms} from './arms.js';
import {installDino, setupDino} from './dino.js';

const inPoly = (x, n, p) => { let r = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > n) !== (p[j][1] > n) && x < (p[j][0] - p[i][0]) * (n - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) r = !r; return r; };
// wysokość jezdni mostu w punkcie (rzut na profil)
const deckHeight = (d, x, n) => { const P = d.profile; let best = 1e9, h = 0; for (let i = 0; i < P.length - 1; i++) { const [ax, an, ah] = P[i], [bx, bn, bh] = P[i + 1], dx = bx - ax, dn = bn - an, t = Math.min(1, Math.max(0, ((x - ax) * dx + (n - an) * dn) / (dx * dx + dn * dn))), q = (x - ax - dx * t) ** 2 + (n - an - dn * t) ** 2; if (q < best) { best = q; h = ah + (bh - ah) * t; } } const side = Math.sqrt(best); return h + (d.road_w && side > d.road_w / 2 ? d.sidewalk_h || 0 : 0); };

const CAR = {
  car_paint: {c: [.012, .034, .095], r: .19, m: .62, coat: 1}, car_glass: {c: [.010, .013, .015], r: .03, m: 0, o: .56}, car_chrome: {c: [.75, .75, .74], r: .12, m: 1}, car_rim: {c: [.52, .53, .54], r: .28, m: .9}, car_rim_dark: {c: [.08, .08, .085], r: .5, m: .6}, car_disc: {c: [.3, .29, .28], r: .35, m: .9},
  car_black: {c: [.014, .014, .015], r: .6, m: 0}, car_trim: {c: [.02, .02, .021], r: .5, m: 0}, car_gloss: {c: [.008, .008, .009], r: .12, m: 0}, car_rubber: {c: [.016, .016, .017], r: .88, m: 0}, car_interior: {c: [.03, .031, .034], r: .75, m: 0}, car_interior_light: {c: [.30, .28, .25], r: .85, m: 0}, car_interior_trim: {c: [.16, .16, .165], r: .4, m: .5}, car_fabric: {c: [.045, .047, .055], r: .95, m: 0},
  car_dial: {c: [.01, .01, .012], r: .4, m: 0}, car_dial_mark: {c: [.8, .8, .8], r: .5, m: 0, e: [.5, .1, .08]}, car_needle: {c: [.8, .1, .05], r: .5, m: 0, e: [.9, .12, .04]}, car_lens: {c: [.19, .23, .28], r: .038, m: .48}, car_slat: {c: [.19, .2, .22], r: .34, m: .45}, car_lamp_glass: {c: [.10, .11, .12], r: .018, m: 0, o: .065}};
export function carMaterials(root, paint) {
  const cache = {}, lamp = {spd: uniform(0), rpm: uniform(0), head: uniform(0), brake: uniform(0), rev: uniform(0), l: uniform(0), r: uniform(0)};
  root.traverse(o => { if (!o.isMesh) return; const nm = o.material.name.split('.')[0]; let host = ''; for (let p = o; p; p = p.parent) if (/^(lights_[a-z]+|blinker_[LR]|interior)$/.test(p.name)) { host = p.name; break; }
    const key = nm + host; if (!cache[key]) { const S = nm === 'car_chrome' && host === 'interior' ? {c: [.10, .105, .115], r: .16, m: 1} : CAR[nm]; /* lusterko w kabinie odbija ciemne wnętrze, a nie jasne niebo */ let m;
      if (nm === 'car_paint') { m = new THREE.MeshPhysicalNodeMaterial(); const c = paint || S.c, flake = mx_noise_float(positionLocal.mul(900)).mul(.10), f = pow(float(1).sub(max(dot(normalView, positionViewDirection), 0)), 1.6);
        // kurz przy progach i nadkolach
        const dust = smoothstep(.62, .22, positionLocal.y).mul(mx_noise_float(positionLocal.mul(5)).mul(.4).add(.6)).mul(.22);
        m.colorNode = vec4(mix(mix(vec3(...c).mul(.55), vec3(...c).mul(vec3(2.0, 2.4, 2.4)), f).mul(flake.add(1)), vec3(.24, .20, .145), dust), 1); m.roughnessNode = mix(float(S.r), float(.68), dust); m.metalnessNode = mix(float(.68), float(0), dust); m.clearcoat = 1; m.clearcoatRoughness = .025;
        // ostre odbicie nieba w lakierze bezbarwnym: linia horyzontu rysuje się na masce i błotnikach także w cieniu
        const reflectY = reflect(positionWorld.sub(cameraPosition).normalize(), normalWorld).y;
        m.emissiveNode = mix(vec3(.10, .17, .30), vec3(.30, .42, .62), smoothstep(.25, .85, reflectY)).mul(smoothstep(-.01, .05, reflectY)).mul(f.mul(f).mul(.34).add(.010)).mul(float(1).sub(dust)); }
      else { m = new THREE.MeshStandardNodeMaterial(); if (S) { m.color.setRGB(...S.c); m.roughness = S.r; m.metalness = S.m; if (S.o) { m.transparent = true; m.opacity = S.o; m.depthWrite = false; } if (S.e) m.emissive.setRGB(...S.e); else if (/interior|fabric/.test(nm)) m.emissive.setRGB(...S.c.map(c => c * .22)); } else if (o.material.map) { m.map = o.material.map; m.roughness = .5; } else { m.color.copy(o.material.color); m.roughness = o.material.roughness; m.metalness = o.material.metalness; } }
      if (nm === 'car_fog') m.envMapIntensity = .32;
      if (nm === 'car_lamp_glass') m.envMapIntensity = .6;
      if (nm === 'car_glass') { const f = pow(float(1).sub(max(dot(normalView, positionViewDirection), 0)), 3); m.opacityNode = mix(float(.70), float(.97), f); m.envMapIntensity = 1.8; } // szyba odbija niebo pod ostrym kątem i nie wygląda jak dziura
      // tylna lampa świeci przez soczewkę: jasny środek, pierścienie pryzmatów i ciemne żeberka
      const lensRings = () => { const d = vec3(positionLocal.x.abs().sub(.668), positionLocal.y.sub(.69), 0).length(); return smoothstep(.02, .15, d).oneMinus().add(cos(d.mul(2 * Math.PI / .024)).mul(.5).add(.5).mul(.38)).add(.04).mul(smoothstep(-.8, -.3, sin(positionLocal.y.mul(2 * Math.PI / .022))).mul(.7).add(.3)); };
      const E = (c, u, k) => { m.emissiveNode = vec3(...c).mul(u.mul(k)); };
      if (host === 'lights_head') E([1, .85, .60], lamp.head, nm === 'car_lens' ? 9 : 1.65); if (host === 'lights_brake') { m.color.setRGB(.25, .008, .008); E([1, .03, .015], lamp.brake, 7); m.emissiveNode = m.emissiveNode.mul(lensRings()); } if (host === 'lights_tail') { m.color.setRGB(.22, .008, .008); E([1, .008, .004], lamp.head.mul(.3).add(lamp.brake), 1.5); m.emissiveNode = m.emissiveNode.mul(lensRings()); }
      if (host === 'lights_reverse') E([1, .97, .9], lamp.rev, 5); if (host === 'blinker_L') E([1, .42, .03], lamp.l, 8); if (host === 'blinker_R') E([1, .42, .03], lamp.r, 8);
      if (nm === 'car_taillight' && !host.startsWith('lights')) m.color.setRGB(.25, .01, .01); 
      if (nm === 'car_needle') m.positionNode = Fn(() => { // wskazówki: obrót wokół środka tarczy (lewa obrotomierz, prawa prędkościomierz)
        const p = positionLocal, L = step(.375, p.x), on = step(.905, p.y).mul(step(p.x.sub(.375).abs(), .14)), c = vec3(mix(float(.303), float(.447), L), .933, .522), ax = vec3(0, .2149, -.9766), a = mix(lamp.spd.mul(-4.712).add(3.927 - 2.443), lamp.rpm.mul(-4.712).add(3.927 - 3.752), L).mul(on), d = p.sub(c); return c.add(d.mul(cos(a))).add(cross(ax, d).mul(sin(a))).add(ax.mul(dot(ax, d)).mul(float(1).sub(cos(a)))); })();
      m.name = nm; cache[key] = m; }
    o.material = cache[key]; o.castShadow = !cache[key].transparent; o.receiveShadow = true; });
  return lamp;
}

class Character {
  constructor(gltf, manifest, scene) {
    this.root = SkeletonUtils.clone(gltf.scene); scene.add(this.root); this.mix = new THREE.AnimationMixer(this.root); this.act = {}; this.man = manifest || {}; this.cur = null;
    for (const c of gltf.animations) this.act[c.name.replace(/^.*\|/, '')] = this.mix.clipAction(c);
    this.l0 = this.root.getObjectByName(this.man.lod0 || ''); this.l1 = this.root.getObjectByName(this.man.lod1 || ''); this.lod(0);
    this.root.traverse(o => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; o.frustumCulled = false; if (o.material.transparent || o.material.alphaTest) { o.material.transparent = false; o.material.alphaTest = .45; } } });
  }
  lod(k) { if (this.l0 && this.l1) { this.l0.visible = !k; this.l1.visible = !!k; } }
  clip(names, fade = .22, rate = 1, once = false) {
    const n = [].concat(names).find(n => this.act[n]); if (!n) return; const a = this.act[n]; a.timeScale = rate; if (this.cur === a) return;
    a.reset(); a.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat, once ? 1 : Infinity); a.clampWhenFinished = once; a.enabled = true; a.setEffectiveWeight(1); a.play(); if (this.cur) this.cur.crossFadeTo(a, fade, false); this.cur = a; this.name = n;
  }
}
const CLIPS = {idle: 'idle', walk: 'walk', jog: ['run', 'walk'], sprint: ['sprint', 'run'], jump: ['jump_start', 'idle'], fall: ['fall', 'idle'], land: ['land', 'idle'], wade: 'walk', swim: ['walk'], sit_bench: ['sit_bench', 'idle'], open_door: ['idle'], enter_car: ['enter_car', 'drive_idle'], sit_drive: ['drive_idle', 'idle'], exit_car: ['exit_car', 'idle'], close_door: ['idle']};
const ONCE = new Set(['jump_start', 'land', 'enter_car', 'exit_car']);

export async function setup(world, list, {A, W, $, H, q, gl}) {
  const {scene, camera, renderer, terrain} = world, ramps = await fetch(W + 'ramps.json').then(r => r.ok ? r.json() : []).catch(() => []), decks = [...(world.map.decks || []), ...ramps];
  installDino(world, list, decks); // Dino: meble, posadzka, sufit
  for (const d of decks) { const xs = d.poly.map(p => p[0]), ns = d.poly.map(p => p[1]); d.bb = [Math.min(...xs), Math.max(...xs), Math.min(...ns), Math.max(...ns)]; }
  world.heightAt = (x, z, yRef) => { const g = terrain.heightAt(x, z), n = -z; for (const d of decks) if (x > d.bb[0] && x < d.bb[1] && n > d.bb[2] && n < d.bb[3] && inPoly(x, n, d.poly)) { const h = deckHeight(d, x, n); if (yRef === undefined || yRef > h - 1.3) return h; } return g; };
  world.surfaceAt = (x, z) => { const n = -z; for (const d of decks) if (x > d.bb[0] && x < d.bb[1] && inPoly(x, n, d.poly)) return 1; return terrain.surfaceAt(x, z); };
  // poziom wody z siatki rzeki, w kratkach 2 m
  const wg = new Map(), wv = new THREE.Vector3(); world.water?.updateMatrixWorld(true); // w wydaniu siatka jest skwantowana, a skala siedzi w macierzy węzła
  world.water?.traverse(o => { if (!o.isMesh) return; const p = o.geometry.attributes.position; for (let i = 0; i < p.count; i++) { wv.fromBufferAttribute(p, i).applyMatrix4(o.matrixWorld); wg.set(((wv.x + 900) / 2 | 0) * 4096 + ((wv.z + 900) / 2 | 0), wv.y); } });
  // poziom wody dla kamery: także tuż przy brzegu, gdzie podłoże nie jest już oznaczone jako rzeka
  world.waterLevel = (x, z) => { const a = (x + 900) / 2 | 0, b = (z + 900) / 2 | 0; for (let r = 0; r < 3; r++) for (let i = -r; i <= r; i++) for (let j = -r; j <= r; j++) { const h = wg.get((a + i) * 4096 + b + j); if (h !== undefined) return h; } return null; };
  world.waterAt = (x, z) => { if (terrain.surfaceAt(x, z) !== 6) return null; const a = (x + 900) / 2 | 0, b = (z + 900) / 2 | 0; for (let r = 0; r < 4; r++) for (let i = -r; i <= r; i++) for (let j = -r; j <= r; j++) { const h = wg.get((a + i) * 4096 + b + j); if (h !== undefined) { const depth = h - terrain.heightAt(x, z); return depth > 0 ? {h, depth} : null; } } return null; };

  // bramy: punkt obrotu skrzydła jest w modelu, koniec skrzydła z jego gabarytu
  const gates = []; if (world.gateScene) { world.gateScene.updateMatrixWorld(true); const leaf = n => { const o = world.gateScene.getObjectByName(n); if (!o) return null; const h = new THREE.Vector3().setFromMatrixPosition(o.matrixWorld), v = new THREE.Vector3(), tip = h.clone(); let far = 0; o.traverse(m => { if (!m.isMesh) return; const p = m.geometry.attributes.position; for (let i = 0; i < p.count; i += 3) { v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld); const d = Math.hypot(v.x - h.x, v.z - h.z); if (d > far) { far = d; tip.copy(v); } } m.matrixAutoUpdate = true; }); o.matrixAutoUpdate = true; return {hinge: [h.x, h.z], tip: [tip.x, tip.z], node: o, y: h.y}; };
    for (const [id, names, toward] of [['podole10', ['gate_L', 'gate_R'], [12, 20]], ['furtka', ['wicket'], [12, 20]], ['tyl', ['rear_gate_L', 'rear_gate_R'], [12, 30]]]) { const L = names.map(leaf).filter(Boolean); if (!L.length) continue; const xs = [...L.map(l => l.hinge)]; if (L.length === 1) xs.push(L[0].tip); const x = (xs[0][0] + xs[1][0]) / 2, z = (xs[0][1] + xs[1][1]) / 2, dx = xs[1][0] - xs[0][0], dz = xs[1][1] - xs[0][1], a = Math.atan2(dx, dz), px = Math.sin(a + Math.PI / 2), pz = Math.cos(a + Math.PI / 2), s = (toward[0] - x) * px + (toward[1] - z) * pz > 0 ? 1 : -1; gates.push({id, x, z, axis: a, width: Math.hypot(dx, dz), openAngle: s * 1.65, h0: L[0].y - 1, h1: L[0].y + 2, leaves: L}); } }
  const parking = await fetch(W + 'parked.json').then(r => r.json()).catch(() => []);
  const yard = parking.filter(inYard), rigs = new Map();
  markYardCars(list, yard);
  world.gates = [...gates, ...(world.northGates ?? [])]; world.colliders = new Colliders(list);
  const sp = world.map.spawn || {}, S = (o, d) => o && 'x' in o ? {x: o.x, z: -o.n, heading: o.heading ?? d.heading} : d; const def = {x: 9.5, z: 24, heading: Math.PI * .85, car: {x: 12, z: 27, heading: Math.PI}};
  const h2 = (x, n, tx, tn) => Math.atan2(tx - x, -(tn - n)); const spawn = def; spawn.car = {x: 11.5, z: 30, heading: h2(11.5, -30, 12.5, -45)}; spawn.x = 14.6; spawn.z = 26.5; spawn.heading = h2(14.6, -26.5, 9, -33); if (H.get('at')) { const [x, n, hd, cx, cn, ch] = H.get('at').split(',').map(Number); Object.assign(spawn, {x, z: -n, heading: hd * Math.PI / 180, car: {x: cx ?? x + 3, z: -(cn ?? n), heading: (ch ?? hd) * Math.PI / 180}}); }
  const input = new Input(renderer.domElement), game = new Gameplay({world, colliders: world.colliders, input, camera, spawn}); const G = {game, input, pushRadius: .6, spawn}; world.G = G;

  const opt = async (n, f) => { try { return await f(); } catch (e) { console.warn('pominięto', n, e.message); (window.MISSING ??= []).push(n + ': ' + e.message); } };
  const [car, player, pman, snd] = await Promise.all([opt('auto', () => gl.loadAsync(A + 'car.glb')), opt('gracz', () => gl.loadAsync(A + 'people/player.glb')), opt('ludzie.json', async () => (await fetch(A + 'people/manifest.json')).json()),
    opt('dźwięk', async () => { const {GameAudio} = await import('./audio.js'); const a = new GameAudio(A + 'audio/'); G.audioLoad = a.load(() => {}).catch(e => console.warn('dźwięk', e)); return a; })]);
  G.snd = snd; // dogs.js: szczeknięcie
  let lamp, wheels = [], C = null, sw = null, door = null;
  if (car) { C = car.scene; lamp = carMaterials(C); scene.add(C); C.rotation.order = 'YXZ'; wheels = ['FL', 'FR', 'RL', 'RR'].map(k => { const w = C.getObjectByName('wheel_' + k); w.rotation.order = 'YXZ'; w.userData.y = w.position.y; return w; }); sw = C.getObjectByName('steering_wheel'); door = C.getObjectByName('door_FL'); const dg = C.getObjectByName('door_FL_glass'); if (dg && door && dg.parent !== door) { C.updateMatrixWorld(true); door.attach(dg); } if (sw) sw.userData.q = sw.quaternion.clone();
    const mk = x => { const s = new THREE.SpotLight(0xffe2b0, 0, 42, .52, .7, 1.4); s.position.set(x, .68, 2.05); s.target.position.set(x * 1.4, -.1, 14); C.add(s, s.target); return s; }; G.spots = [mk(.6), mk(-.6)]; }
  if (C) { const g = new THREE.PlaneGeometry(2.7, 5.5); g.rotateX(-Math.PI / 2); const m = new THREE.MeshBasicNodeMaterial({transparent: true, depthWrite: false, color: 0, userData: {onGround: true}}), p = positionLocal.xz, box = smoothstep(.55, -.25, length(max(p.abs().sub(vec3(.72, 2.0, 0).xy), 0))), tyre = [[.76, 1.33], [-.76, 1.33], [.76, -1.32], [-.76, -1.32]].reduce((a, [x, z]) => a.add(smoothstep(.34, .05, length(p.sub(vec3(x, z, 0).xy).mul(vec3(1.5, 1, 0).xy)))), float(0)); m.opacityNode = max(box.mul(.62), tyre.mul(.85).min(.85)); m.polygonOffset = true; m.polygonOffsetFactor = m.polygonOffsetUnits = -6; const s = new THREE.Mesh(g, m); s.position.y = .025; s.renderOrder = 1; s.castShadow = s.receiveShadow = false; C.add(s); }
  const P = player ? new Character(player, pman?.characters?.player, scene) : null;
  // ruch gracza (locomotion.js): kroki słychać wtedy, gdy stopa naprawdę dotyka ziemi
  world.walkAt = surfaceProbe(world);
  const loco = P ? new Locomotor(P, world) : null;
  const arms = P ? driverArms(P) : null;
  if (loco?.ok) { game.player.externalSteps = true; G.loco = loco; }
  const grip = sw ? wheelGrip(sw, C) : null, handle = door ? doorHandle(door, C) : null, handleW = new THREE.Vector3(), camDir = new THREE.Vector3();
  const footStep = () => { const s = game.player.state; game.player.emit('step', {surface: s.surface, speed: s.speed, x: s.position.x, z: s.position.z, swimming: false}); };
  game.on('land', e => loco?.land(e.speed || 0));
  game.on('gate', e => { if (!loco || game.mode !== 'foot') return; const g = world.gates.reduce((a, b) => (Math.hypot(b.x - e.x, b.z - e.z) < Math.hypot(a.x - e.x, a.z - e.z) ? b : a)), p = game.player.state.position, dx = Math.sin(g.axis), dz = Math.cos(g.axis), k = Math.max(-g.width / 2, Math.min(g.width / 2, (p.x - g.x) * dx + (p.z - g.z) * dz)), x = g.x + dx * k, z = g.z + dz * k; if (Math.hypot(x - p.x, z - p.z) < 1.4) loco.touch({x, y: p.y + 1.05, z}); });
  let dino = null, crowd = null, hornOn = false, hornT = 0; const events = []; const step = n => snd?.play('step_' + (['grass', 'asphalt', 'cobble', 'gravel', 'grass', 'dirt', 'water', 'asphalt', 'dirt', 'grass'][n] || 'grass'), {gain: .7});
  const at = () => { const p = game.mode === 'foot' ? game.player.state.render.position : game.car.state.render.position; return [p.x, p.y, p.z]; };
  game.on('step', e => step(e.surface ?? world.surfaceAt(at()[0], at()[2]))); game.on('jump', () => snd?.play('jump', {gain: .6})); game.on('land', () => snd?.play('land', {gain: .8})); game.on('impact', e => snd?.play((e.speed || e.strength || 0) > 6 ? 'hit_heavy' : 'hit_light', {position: at(), gain: 1})); game.on('door', e => snd?.play(e.action === 'close' ? 'door_close' : 'door_open', {position: at()})); game.on('gate', e => snd?.play(e.action === 'close' ? 'gate_close' : 'gate_open', {position: [e.x, G.body.y, e.z]})); game.on('horn', e => { hornOn = e.on; if (e.on) { snd?.play('horn', {position: at()}); hornT = .3; } });
  game.on('yield', e => crowd?.yieldTo(e)); game.on('knock', e => { if (crowd?.knock(e) || G.mission?.knock?.(e)) game.camera?.impact?.(Math.min(3, e.speed * .25)); });
  game.on('water', e => { if (!e.stalled) { snd?.play('step_water', {position: [e.x, e.y, e.z], gain: 2}); snd?.play('hit_light', {position: [e.x, e.y, e.z], gain: .5}); } });
  let muted = false, started = false, paused = false, wasLocked = false; game.on('mute', () => { muted = !muted; snd?.setMuted(muted); }); let bigMap = false; game.on('map', () => showMap(!bigMap));
  // pauza: Esc zwalnia mysz (przeglądarka zjada wtedy klawisz), F1 działa także bez przechwyconej myszy
  const pause = on => { if (!started || paused === on) return; paused = on; G.mission?.pause(on); $('keys').hidden = !on; input.clear?.(); if (on) document.exitPointerLock?.(); else { $('c').focus(); input.requestLock(); snd?.resume(); } if (on) $('resume').focus(); snd?.setMuted(on || muted); };
  const back = fn => () => { pause(false); game[fn](); $('c').focus(); }; $('reset').onclick = back('resetCar'); $('toroad').onclick = back('resetCar'); $('tohome').onclick = back('goHome');
  $('resume').onclick = () => pause(false); addEventListener('keydown', e => { if (e.code === 'F1' || (e.code === 'Escape' && !input.locked)) { e.preventDefault(); pause(!paused); } });
  document.addEventListener('pointerlockchange', () => { if (!document.pointerLockElement && started && !input.dragMode && wasLocked) pause(true); wasLocked = !!document.pointerLockElement; });

  // ---------- ludzie (crowd.js): ławki, grupki, spacerowicze; kolizje do sprawdzania wolnych miejsc
  const clear = (x, z) => { const h = world.heightAt(x, z) + .9; for (const c of near2(x, z)) { if (h < (c.h0 ?? -1e9) || h > (c.h1 ?? 1e9)) continue; const n = -z; if (c.t === 'cyl') { if (Math.hypot(x - c.c[0], n - c.c[1]) < c.r + .35) return false; } else if (c.t === 'seg') { const [a, b] = [c.a, c.b], dx = b[0] - a[0], dn = b[1] - a[1], k = Math.max(0, Math.min(1, ((x - a[0]) * dx + (n - a[1]) * dn) / (dx * dx + dn * dn || 1))); if (Math.hypot(x - a[0] - dx * k, n - a[1] - dn * k) < (c.r || 0) + .35) return false; } else if (c.p) { if (inPoly(x, n, c.p)) return false; for (let i = 0; i < c.p.length; i++) { const a = c.p[i], b = c.p[(i + 1) % c.p.length], dx = b[0] - a[0], dn = b[1] - a[1], k = Math.max(0, Math.min(1, ((x - a[0]) * dx + (n - a[1]) * dn) / (dx * dx + dn * dn || 1))); if (Math.hypot(x - a[0] - dx * k, n - a[1] - dn * k) < .35) return false; } } } return true; };
  const cells = new Map(); for (const c of list) { const P = c.p || (c.c ? [c.c] : [c.a, c.b]), xs = P.map(p => p[0]), ns = P.map(p => p[1]), m = 2 + (c.r || 0); for (let i = Math.floor((Math.min(...xs) - m) / 16); i <= Math.floor((Math.max(...xs) + m) / 16); i++) for (let k = Math.floor((Math.min(...ns) - m) / 16); k <= Math.floor((Math.max(...ns) + m) / 16); k++) { const q = i * 4096 + k; (cells.get(q) || cells.set(q, []).get(q)).push(c); } }
  const near2 = (x, z) => cells.get(Math.floor(x / 16) * 4096 + Math.floor(-z / 16)) || [];
  const chatter = G.chatter = await makeChatter({A, camera, snd}); chatter.preload('o'); chatter.preload('u');
  crowd = await makeCrowd({world, camera, game, gl, A, pman, Character, clear, opt, chatter, snd});
  const peds = crowd.peds; G.peds = peds; G.freeLanes = crowd.lanes;

  const wj = await opt('przewody', async () => { const r = await fetch(W + 'wires.json'); if (!r.ok) throw new Error(r.status); return r.json(); }); if (wj?.spans?.length) scene.add(wires(wj.spans));
  const dust = new Dust(scene);
  { const basin = scene.getObjectByName('fountain_water'); if (basin) { const J = scene.getObjectByName('fountain_jets'); if (J) J.visible = false; const b = new THREE.Box3().setFromObject(basin), c = b.getCenter(new THREE.Vector3()), r = Math.min(b.max.x - b.min.x, b.max.z - b.min.z) / 2; G.fountain = c.toArray(); scene.add(fountain([{x: c.x, y: b.max.y, z: c.z, h: 1.5, r: r * .45}, ...[0, 1, 2, 3, 4, 5].map(i => ({x: c.x + Math.cos(i * 1.047) * r * .85, y: b.max.y, z: c.z + Math.sin(i * 1.047) * r * .85, h: .8, r: r * .55, dir: i * 1.047 + Math.PI}))])); } }

  // ---------- zaparkowane auta: instancje, rysowane tylko w pobliżu
  let parked = null; await opt('parkingi', async () => {
    const [g, fleet] = await Promise.all([gl.loadAsync(A + 'parked.glb'), opt('auta Podola', () => gl.loadAsync(A + 'yard_cars.glb'))]); g.scene.updateMatrixWorld(true); const kinds = new Map(), M = new THREE.Matrix4(), T = new THREE.Vector3(), up = new THREE.Vector3(), fw = new THREE.Vector3(), rt = new THREE.Vector3(), tint = new THREE.Color();
    const mat = {body: {color: 0xffffff, roughness: .32, metalness: .25}, glass_dark: {color: 0x0b0e11, roughness: .08, transparent: true, opacity: .62, depthWrite: false}, trim: {color: 0x15161a, roughness: .7}, wheel: {color: 0x2a2b2e, roughness: .6}, lamp_r: {color: 0x7a0a08, roughness: .25}, lamp_w: {color: 0xc9ccd0, roughness: .2}}, mk = {}; for (const k in mat) mk[k] = new THREE.MeshStandardNodeMaterial(mat[k]);
    if (fleet) for (const e of yard) {
      const rig = yardVehicle(scene, game, fleet.scene, e, mk, sw, C?.children.find(m => m.material?.userData?.onGround));
      rigs.set(e.k, rig);
    }
    const L = parking.filter(e => !inYard(e) || !rigs.has(e.k));
    for (const k of new Set(L.map(e => e.k))) { const node = g.scene.getObjectByName(k); if (!node) continue; const items = L.filter(e => e.k === k), ims = []; node.traverse(m => { if (!m.isMesh) return; const nm = m.material.name.split('.')[0], geo = m.geometry.clone().applyMatrix4(m.matrixWorld), im = new THREE.InstancedMesh(geo, mk[nm] || mk.trim, items.length); im.count = 0; im.frustumCulled = false; im.castShadow = nm !== 'lamp_w' && nm !== 'lamp_r'; im.receiveShadow = true; if (nm === 'body') for (let i = 0; i < items.length; i++) im.setColorAt(i, tint.setRGB(...items[0].c)); scene.add(im); ims.push([im, nm]); });
      for (const e of items) { const x = e.x, z = -e.n, d = 1.3, hf = [Math.sin(e.yaw), Math.cos(e.yaw)]; fw.set(hf[0] * 2 * d, world.heightAt(x + hf[0] * d, z + hf[1] * d) - world.heightAt(x - hf[0] * d, z - hf[1] * d), hf[1] * 2 * d).normalize(); rt.set(hf[1] * 1.4, world.heightAt(x + hf[1] * .7, z - hf[0] * .7) - world.heightAt(x - hf[1] * .7, z + hf[0] * .7), -hf[0] * 1.4).normalize(); up.crossVectors(fw, rt).normalize(); rt.crossVectors(up, fw); e.m = M.makeBasis(rt, up, fw).setPosition(T.set(x, world.heightAt(x, z) + .02, z)).clone(); } kinds.set(k, {items, ims}); }
    parked = p => { for (const {items, ims} of kinds.values()) { let n = 0; for (const e of items) { if (Math.hypot(e.x - p.x, e.n + p.z) > 160) continue; for (const [im, nm] of ims) { im.setMatrixAt(n, e.m); if (nm === 'body') im.setColorAt(n, tint.setRGB(...e.c)); } n++; } for (const [im] of ims) { im.count = n; im.visible = n > 0; im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true; } } };
    parked(camera.position); });
  G.parked = p => parked?.(p);

  // ---------- minimapa
  const cv = $('map').firstElementChild, g2 = cv.getContext('2d'), base = new OffscreenCanvas(2000, 2300), b2 = base.getContext('2d');
  const paint = (b2, photo) => { const m = world.map, L = p => [p[0] + 900, 1400 - p[1]]; b2.fillStyle = '#4b5a33'; b2.fillRect(0, 0, 2000, 2300); try { b2.globalAlpha = photo; b2.drawImage(terrain.orto.image, 0, 500, 1800, 1800); const g = terrain.north; if (g) b2.drawImage(g.orto.image, g.area.x0 + 900, g.area.z0 + 1400, g.area.w, g.area.h); b2.globalAlpha = 1; } catch {} const poly = (p, f) => { b2.fillStyle = f; b2.beginPath(); p.forEach((q, i) => b2[i ? 'lineTo' : 'moveTo'](...L(q))); b2.fill(); };
    for (const w of m.water || []) if (w.p || w.poly) poly(w.p || w.poly, '#5f8fa8'); for (const r of m.rivers || []) if (r.p) { b2.strokeStyle = '#5f8fa8'; b2.lineWidth = r.w || 6; b2.beginPath(); r.p.forEach((q, i) => b2[i ? 'lineTo' : 'moveTo'](...L(q))); b2.stroke(); }
    b2.lineCap = b2.lineJoin = 'round'; for (const pass of [0, 1]) for (const r of m.roads || []) { b2.strokeStyle = pass ? (/track|dirt|path/.test(r.kind) ? '#cdb98f' : '#f4ead6') : '#0004'; b2.lineWidth = r.w + (pass ? 0 : 3); b2.beginPath(); r.p.forEach((q, i) => b2[i ? 'lineTo' : 'moveTo'](...L(q))); b2.stroke(); } for (const b of m.buildings || []) { const p = b.p || b.poly || b; if (Array.isArray(p) && p.length > 2) poly(p, '#8d5b48'); } };
  paint(b2, .55);
  const roadsNamed = (world.map.roads || []).filter(r => r.name); let hud = 0, street = '';
  // Duża mapa (Tab): północ u góry, nazwy miejsc i ulic, gracz, auto, strzałka północy i podziałka.
  const mapStyle = document.createElement('style'); mapStyle.textContent = 'body.bigmap #tip,body.bigmap #help,body.bigmap #street,body.bigmap #speed,body.bigmap #by{display:none!important}body.bigmap #map{left:3vw;bottom:4vh;top:4vh;right:3vw;width:94vw!important;height:92vh!important;border-radius:16px;z-index:5}'; document.head.appendChild(mapStyle);
  const PLACES = [['Podole 10', 23, -21, '#ffcf6b'], ['Rynek', 64, 178], ['Kościół Świętej Trójcy', -105, 181], ['Kościół św. Anny', 334, 12], ['OSP', 71, 16], ['Rondo', 765, 944], ['Orlen', 858, 1047], ['Kraztrans', 960, 1172, '#ffcf6b']];
  const STREETS = ['Kościelna', 'Klasztorna', 'Bardzka', 'Jana Sienieńskiego', 'Buźniczna', 'Tadeusza Kościuszki', 'Łagowska', 'Antoniowska', '400-lecia Rakowa', 'Podole', 'Ogrodowa', 'Młyńska'];
  let still = null, view = null;
  const showMap = on => { bigMap = on; document.body.classList.toggle('bigmap', on); if (!on) { cv.width = cv.height = 380; still = null; } };
  addEventListener('keydown', e => { if (bigMap && e.code === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); showMap(false); } }, true);
  document.addEventListener('pointerlockchange', () => { if (bigMap && !document.pointerLockElement) { showMap(false); wasLocked = false; } }); // Esc przy złapanej myszy: tylko zamknij mapę
  const icon = (c, x, y, a, k, isCar) => { c.save(); c.translate(x, y); c.rotate(a); c.scale(k, k); c.lineJoin = 'round'; c.lineWidth = 3; c.strokeStyle = isCar ? '#fff' : '#1b1408'; c.fillStyle = isCar ? '#2f74ff' : '#ffcf6b'; c.beginPath(); if (isCar) { c.roundRect(-9, -16, 18, 32, 6); } else { c.moveTo(0, -15); c.lineTo(11, 12); c.lineTo(0, 6); c.lineTo(-11, 12); c.closePath(); } c.stroke(); c.fill(); if (isCar) { c.fillStyle = '#dbe8ff'; c.fillRect(-6, -8, 12, 7); c.fillRect(-5, 7, 10, 4); } c.restore(); };
  const bigStill = (W, H, dpr, points) => {
    let x0 = -190, x1 = 390, n0 = -110, n1 = 260; for (const [x, n] of points) { x0 = Math.min(x0, x - 60); x1 = Math.max(x1, x + 60); n0 = Math.min(n0, n - 60); n1 = Math.max(n1, n + 60); }
    const s = Math.min(W / (x1 - x0), H / (n1 - n0)), cx = (x0 + x1) / 2, cn = (n0 + n1) / 2, P = (x, n) => [W / 2 + (x - cx) * s, H / 2 - (n - cn) * s];
    const out = new OffscreenCanvas(W, H), c = out.getContext('2d');
    c.save(); c.setTransform(s, 0, 0, s, W / 2 - (cx + 900) * s, H / 2 - (1400 - cn) * s); paint(c, .3); c.restore();
    const size = Math.max(12, Math.min(22, H / dpr * .022)) * dpr, taken = [];
    const free = (x, y, w, h) => !taken.some(t => Math.abs(t[0] - x) * 2 < t[2] + w && Math.abs(t[1] - y) * 2 < t[3] + h);
    const write = (text, x, y, a, px, color) => { c.save(); c.translate(x, y); c.rotate(a); c.font = `600 ${px}px system-ui, sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round'; c.lineWidth = px * .3; c.strokeStyle = '#14180dee'; c.strokeText(text, 0, 0); c.fillStyle = color; c.fillText(text, 0, 0); c.restore(); };
    const room = (text, x, y, a, px) => { c.font = `600 ${px}px system-ui, sans-serif`; const w = c.measureText(text).width, bw = Math.abs(Math.cos(a)) * w + Math.abs(Math.sin(a)) * px, bh = Math.abs(Math.sin(a)) * w + Math.abs(Math.cos(a)) * px; return x - bw / 2 > 4 && x + bw / 2 < W - 4 && y - bh / 2 > 4 && y + bh / 2 < H - 4 && free(x, y, bw, bh) ? [x, y, bw, bh] : null; };
    for (const [name, x, n, color] of PLACES) { const [px, py] = P(x, n), f = size * 1.12; c.fillStyle = color || '#fff'; c.strokeStyle = '#14180d'; c.lineWidth = 2 * dpr; c.beginPath(); c.arc(px, py, 4.5 * dpr, 0, 7); c.fill(); c.stroke(); for (const dy of [-f, f, -2 * f, 2 * f]) { const box = room(name, px, py + dy, 0, f); if (box) { taken.push(box); write(name, px, py + dy, 0, f, color || '#fff'); break; } } }
    // nazwy ulic wzdłuż ich przebiegu: pierwsze wolne miejsce od środka widocznej części
    for (const name of STREETS) {
      const spots = []; for (const r of roadsNamed) if (r.name === name) for (let i = 1; i < r.p.length; i++) { const a = P(r.p[i - 1][0], r.p[i - 1][1]), b = P(r.p[i][0], r.p[i][1]), L = Math.hypot(b[0] - a[0], b[1] - a[1]); for (let t = 0; t < L; t += 12 * dpr) spots.push([a[0] + (b[0] - a[0]) * t / L, a[1] + (b[1] - a[1]) * t / L, Math.atan2(b[1] - a[1], b[0] - a[0])]); }
      const seen = spots.filter(([x, y]) => x > 0 && x < W && y > 0 && y < H), mid = seen.length >> 1;
      for (let k = 0; k < seen.length; k += 3) { const [x, y, a0] = seen[mid + (k % 2 ? -1 : 1) * (k >> 1)] || seen[mid]; const a = a0 > Math.PI / 2 ? a0 - Math.PI : a0 < -Math.PI / 2 ? a0 + Math.PI : a0, box = room(name, x, y, a, size * .85); if (box) { taken.push(box); write(name, x, y, a, size * .85, '#f4ead6'); break; } }
    }
    for (const r of (world.map.rivers || []).slice().sort((a, b) => b.p.length - a.p.length)) { let done = false; for (let i = 4; i < r.p.length - 4 && !done; i += 2) { const [x, y] = P(r.p[i][0], r.p[i][1]), [ax, ay] = P(r.p[i - 3][0], r.p[i - 3][1]), [bx, by] = P(r.p[i + 3][0], r.p[i + 3][1]); let a = Math.atan2(by - ay, bx - ax); if (a > Math.PI / 2) a -= Math.PI; if (a < -Math.PI / 2) a += Math.PI; if (x < W * .15 || x > W * .6) continue; const box = room('Czarna', x, y, a, size); if (box) { taken.push(box); write('Czarna', x, y, a, size, '#bfe3f5'); done = true; } } if (done) break; }
    // północ, podziałka i legenda
    const u = size; write('N', W - 1.8 * u, 1.3 * u, 0, u * 1.2, '#fff'); c.fillStyle = '#fff'; c.strokeStyle = '#14180d'; c.lineWidth = 2 * dpr; c.beginPath(); c.moveTo(W - 1.8 * u, 2.2 * u); c.lineTo(W - 1.2 * u, 3.9 * u); c.lineTo(W - 1.8 * u, 3.4 * u); c.lineTo(W - 2.4 * u, 3.9 * u); c.closePath(); c.stroke(); c.fill();
    const bar = (100 * s > W * .3 ? 50 : 100), L = bar * s, bx = 1.2 * u, by = H - 1.2 * u; c.lineWidth = 6 * dpr; c.strokeStyle = '#14180d'; c.beginPath(); c.moveTo(bx, by); c.lineTo(bx + L, by); c.stroke(); c.lineWidth = 3 * dpr; c.strokeStyle = '#fff'; c.beginPath(); c.moveTo(bx, by - 5 * dpr); c.lineTo(bx, by); c.lineTo(bx + L, by); c.lineTo(bx + L, by - 5 * dpr); c.stroke(); write(bar + ' m', bx + L / 2, by - u * .7, 0, u * .8, '#fff');
    const legend = 'żółta strzałka: Ty  ·  niebieskie: auto  ·  Tab / Esc: zamknij'; c.font = `600 ${u * .8}px system-ui, sans-serif`; write(legend, W - c.measureText(legend).width / 2 - u, H - u, 0, u * .8, '#fff');
    return {out, P, k: size / 22};
  };
  const drawMap = (x, z, h) => {
    const car = game.car.state, cp = car.render?.position || car.position, ch = car.heading, walking = game.mode !== 'car';
    if (bigMap) {
      const dpr = Math.min(devicePixelRatio || 1, 2), W = Math.round($('map').clientWidth * dpr), H = Math.round($('map').clientHeight * dpr); if (!W || !H) return;
      const goal = G.mission?.mapPoints() || [], key = [W, H, Math.round(x / 100), Math.round(z / 100), Math.round(cp.x / 100), Math.round(cp.z / 100), goal.join()].join();
      if (!still || view !== key) { cv.width = W; cv.height = H; still = bigStill(W, H, dpr, [[x, -z], [cp.x, -cp.z], ...goal]); view = key; }
      g2.drawImage(still.out, 0, 0); const k = Math.max(.75, still.k) * 1.1;
      G.mission?.mapDraw(g2, still.P, k * dpr * .8); icon(g2, ...still.P(cp.x, -cp.z), Math.PI - ch, k, true); if (walking) icon(g2, ...still.P(x, -z), Math.PI - h, k, false);
      return;
    }
    const w = 380, s = 1.5; g2.save(); g2.clearRect(0, 0, w, w); g2.translate(w / 2, w / 2); g2.rotate(h - Math.PI); g2.scale(s, s); g2.translate(-(x + 900), -(z + 1400)); g2.drawImage(base, 0, 0); g2.restore();
    { const a = h - Math.PI, at = (px, pn) => { const dx = (px - x) * s, dz = (-pn - z) * s; return [w / 2 + dx * Math.cos(a) - dz * Math.sin(a), w / 2 + dx * Math.sin(a) + dz * Math.cos(a)]; }; G.mission?.mapDraw(g2, at, 2, (px, py) => { const dx = px - w / 2, dy = py - w / 2, f = Math.min(1, (w / 2 - 24) / (Math.hypot(dx, dy) || 1)); return [w / 2 + dx * f, w / 2 + dy * f]; }); }
    if (walking) { // auto zawsze widać: poza mapą trzyma się brzegu
      const dx = (cp.x - x) * s, dz = (cp.z - z) * s, a = h - Math.PI; let mx = dx * Math.cos(a) - dz * Math.sin(a), my = dx * Math.sin(a) + dz * Math.cos(a); const r = Math.hypot(mx, my), R = w / 2 - 26; if (r > R) { mx *= R / r; my *= R / r; }
      icon(g2, w / 2 + mx, w / 2 + my, h - ch, 1.1, true);
    }
    icon(g2, w / 2, w / 2, 0, 1, false);
  };

  const near = {p: {x: 0, z: 0}, forest: 0, wet: 0, river: 200, rpos: [0, 0, 0], vill: 0}; let slow = 9, sndErr = false, hb = null, thudT = 0; const comp = [0, 0, 0, 0];
  G.body = new THREE.Vector3(); const V = new THREE.Vector3();
  const audi = {root: C, grip, door, handle};
  const visuals = dt => {
    const cs = game.car.state, ps = game.player.state;
    const rig = rigs.get(game.car.kind) || audi;
    G.activeCar = rig.root;
    for (const other of rigs.values()) other.update();
    for (const spot of G.spots || []) {
      if (spot.parent !== rig.root) {
        rig.root.add(spot, spot.target);
        spot.position.z = game.car.spec.halfLength - .15;
        spot.position.y = game.car.kind === 'van' ? .92 : .68;
      }
      spot.intensity = cs.lights?.head ? 60 : 0;
    }
    if (C) { const cs = game.fleet[0].state; C.position.copy(cs.render.position); C.quaternion.copy(cs.render.quaternion); wheels.forEach((w, i) => { const s = cs.wheels[i]; w.position.y = w.userData.y + s.offsetY; w.rotation.set(s.spin, s.steer, 0); }); if (door) door.rotation.y = -(cs.doorAngle || 0) * 1.05; if (sw) { sw.quaternion.copy(sw.userData.q); sw.rotateZ(-(cs.steeringWheel || 0)); } const L = cs.lights || {}; lamp.spd.value += (Math.min(1, Math.abs(cs.speed || 0) * 3.6 / 240) - lamp.spd.value) * Math.min(1, dt * 8); lamp.rpm.value += ((game.mode === 'foot' ? 0 : Math.min(1, (cs.rpm || 0) / 6000)) - lamp.rpm.value) * Math.min(1, dt * 8); lamp.head.value = L.head ? 1 : 0; lamp.brake.value = L.brake ? 1 : 0; lamp.rev.value = L.reverse ? 1 : 0; lamp.l.value = L.blinkL ? 1 : 0; lamp.r.value = L.blinkR ? 1 : 0;  }
    if (loco?.ok) {
      const {grip, door, handle} = rig;
      camera.getWorldDirection(camDir); if (grip) grip.angle = -(cs.steeringWheel || 0) * grip.sgn; let h = null; if (handle) { door.updateWorldMatrix(true, false); h = handleW.copy(handle).applyMatrix4(door.matrixWorld); }
      loco.update({s: ps, dt, position: ps.render.position, camYaw: loco.noLook ? undefined : Math.atan2(camDir.x, camDir.z), attachedQuat: C ? cs.render.quaternion : null, wheel: grip, handle: h, once: ONCE, clipNames: c => [].concat(CLIPS[c] || 'idle'), onStep: footStep});
      arms.update(game.camera.hideDriver, ps.seated && game.camera.view === 'interior'); }
    else if (P) { const a = ps.anim || {}, n = CLIPS[a.clip] || 'idle', nm = [].concat(n).find(k => P.act[k]), sp = P.man.clips?.[nm]?.speed; P.clip(n, a.blend ?? .18, sp ? Math.min(2.2, Math.max(.35, ps.speed / sp)) : a.duration && ONCE.has(nm) ? P.act[nm].getClip().duration / a.duration : 1, ONCE.has(nm)); P.root.position.copy(ps.render.position); P.root.rotation.set(0, ps.yaw, 0); if ((ps.attached ?? ps.seated) && C) { P.root.quaternion.copy(cs.render.quaternion); } P.root.visible = !game.camera.hideDriver; P.mix.update(dt); }
    crowd.update(dt); chatter.update(dt, !!G.mission?.cut); dino?.update(dt);
    const b = game.mode === 'foot' ? ps.render.position : cs.render.position; G.body.copy(b); G.pushRadius = game.mode === 'foot' ? .7 : 2.1;
  };
  G.idle = dt => { visuals(dt); };
  // stan przeżywa podmianę wersji strony w trakcie gry
  const hot = window.claude?.hot; try { const d = hot?.data?.rakow; if (d) { game.car.reset(d.car[0], d.car[1], d.car[2]); game.player.reset(d.p[0], d.p[1], 0); game.snapshot(); } hot?.snapshot?.(() => ({rakow: {car: [game.car.state.position.x, game.car.state.position.z, game.car.state.heading], p: [game.player.state.position.x, game.player.state.position.z]}})); } catch {}
  let t = 0;
  G.intro = () => {}; G.start = () => { started = true; G.mission?.start(); snd?.resume(); input.requestLock(); for (const i of ['map', 'street', 'help', 'reset']) $(i).classList.remove('off'); setTimeout(() => $('help').classList.add('off'), 14000); };
  G.update = dt => {
    t += dt;
    if (!started) { // ujęcie powitalne: powolny przelot nad podwórkiem i wałem
      visuals(dt); const a = 2.55 + Math.sin(t * .05) * .35, r = 17, c = V.set(12, 0, 33); c.y = world.heightAt(12, 33) + 1.6; camera.position.set(c.x + Math.sin(a) * r, c.y + 3.6 + Math.sin(t * .07) * .6, c.z - Math.cos(a) * r); camera.position.y = Math.max(camera.position.y, world.heightAt(camera.position.x, camera.position.z) + 1.4); camera.lookAt(c.x - 3, c.y + 1.2, c.z); return; }
    if (paused) { visuals(0); return; }
    const cine = G.mission?.before(dt); // przerywnik misji zatrzymuje symulację i sam prowadzi kamerę
    if (!cine) { game.setPeople?.([...crowd.people(), ...(G.mission?.people() || [])]); game.update(dt); }
    visuals(dt); if (!cine) dust.update(dt, game.car.state, game.mode === 'car'); G.mission?.after(dt);
    if (cine) for (const o of peds) if (G.mission.hides(o.x, o.z)) o.c.root.visible = false;
    const b = G.body, drive = game.mode !== 'foot', heading = drive ? Math.atan2(2 * (game.car.state.render.quaternion.x * game.car.state.render.quaternion.z + game.car.state.render.quaternion.w * game.car.state.render.quaternion.y), 1 - 2 * (game.car.state.render.quaternion.x ** 2 + game.car.state.render.quaternion.y ** 2)) : game.player.state.yaw;
    if ((hud += dt) > .05) { hud = 0; $('speed').classList.toggle('off', !drive); $('kmh').textContent = Math.abs((game.car.state.speed || 0) * 3.6).toFixed(0); const g = game.car.state.gear; $('gear').textContent = g < 0 ? 'R' : g === 0 ? 'N' : 'bieg ' + g; drawMap(b.x, b.z, heading); const p = game.prompt || ''; $('tip').classList.toggle('off', !p); if (p && $('tip').dataset.p !== p) { $('tip').dataset.p = p; $('tip').textContent = p; } }
    if ((slow += dt) > .4) { slow = 0; let d = 18, nm = ''; for (const r of roadsNamed) for (const q of r.p) { const e = Math.hypot(q[0] - b.x, -q[1] - b.z); if (e < d) { d = e; nm = r.name; } } if (nm !== street) { street = nm; $('street').textContent = nm; } let f = 0, w = 0, rv = 200; near.vill = Math.max(0, 1 - Math.hypot(b.x - 70, b.z + 120) / 420); for (let k = 0; k < 40; k++) { const a = k * 2.4, R = 3 + k * 1.8, x = b.x + Math.cos(a) * R, z = b.z + Math.sin(a) * R, s = terrain.surfaceAt(x, z); if (s === 4) f++; if (s === 9) w++; if (s === 6 && R < rv) { rv = R; near.rpos = [x, b.y - 1, z]; } } near.forest = f / 24; near.wet = Math.min(1, w / 14); near.river = rv; }
    if (snd) { const s = game.audioState, cp = s.car.position, pp = s.player.position, f = v => Number.isFinite(v) ? v : 0; camera.getWorldDirection(V); try { snd.update(dt, {mode: drive ? 'drive' : 'foot', listener: {pos: camera.position.toArray(), fwd: V.toArray(), up: [0, 1, 0]},
      car: {pos: [f(cp.x), f(cp.y), f(cp.z)], rpm: f(s.engine.rpm) || 850, throttle: f(s.engine.throttle), engineOn: !!s.engine.running, speed: f(s.speed), surface: s.surfaceName, slip: Math.max(0, ...s.wheels.map(w => w.contact ? f(typeof w.slip === 'number' ? w.slip : Math.hypot(w.slip?.x || 0, w.slip?.y || 0)) : 0)), interior: s.view === 'interior', indicator: !!s.indicator},
      player: {pos: [f(pp.x), f(pp.y), f(pp.z)]}, env: {riverDist: near.river, riverPos: near.rpos, forest: Math.min(1, near.forest), wetland: near.wet, village: near.vill, time: 18.965 + t / 3600}}); } catch (e) { if (!sndErr) { sndErr = true; console.warn('dźwięk', e); } } }
    if (hornOn && (hornT -= dt) <= 0) { snd?.play('horn', {position: at()}); hornT = .3; }
    thudT -= dt; game.car.state.wheels.forEach((w, i) => { const v = (w.compression - comp[i]) / Math.max(dt, .004); comp[i] = w.compression; if (drive && t > 3 && thudT <= 0 && v > .9) { snd?.play('thud', {position: at(), gain: Math.min(1, v / 3)}); thudT = .22; } });
    if (game.car.state.handbrake !== hb) { if (hb !== null && drive) snd?.play(game.car.state.handbrake ? 'handbrake_on' : 'handbrake_off', {position: at()}); hb = game.car.state.handbrake; }
  };
  dino = await opt('dino', () => setupDino(world, game, G, {player: P?.root, snd, Character}));
  G.mission = await opt('misja', () => setupMission({world, G, game, input, camera, gl, A, W, pman, Character, snd, loco: loco?.ok ? loco : null, P, playerGltf: player, C, $}));
  G.movers = [...(dino?.moving || []), ...Array.from(rigs.values(), r => r.root), C, P?.root, ...peds.map(o => o.c.root), world.gateScene, ...(G.mission?.movers || [])].filter(Boolean);
  return G;
}

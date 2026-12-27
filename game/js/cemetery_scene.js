// Zlecenie poboczne: zielone Audi podjeżdża pod cmentarz, gracz zagaduje, handlarze prezerwatywami uciekają.
// Stan i trasy: gameplay/getaway.js. Obie osoby są zmyślone. Kwestie: tools/voice_lines.json (z_*).
import * as THREE from 'three/webgpu';
import {Getaway, path, along, right, dodge, freeSpot} from './gameplay/getaway.js';
import {ease, clamp, rotateWorld} from './mission_actor.js';
import {Dust} from './fx.js';

const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), rad = Math.PI / 180, wrap = a => Math.atan2(Math.sin(a), Math.cos(a)), yawTo = (a, b) => Math.atan2(b[0] - a[0], -(b[1] - a[1]));
// Bardzka od bramy cmentarza w stronę wsi; postój na trawie po prawej
const TRACK = [[-20, 678], [-8, 676], [3, 677], [16, 681], [32, 686], [44, 689], [60, 685], [77, 681.3], [86, 680.6]];
const HOME = [97, 667], PEOPLE = {jolka: 'Daria P.', bartek: 'Kochanek'};
const SEAT = {jolka: V(.37, .53, -.16), bartek: V(-.37, .53, -.16)}, WHEEL = V(.37, .9, .5);
const BUSY = ['intro', 'unpaid', 'paying', 'outro', 'eat', 'toast', 'chase', 'tube', 'map'];

export async function setupCemetery(K) {
  const {world, G, game, input, camera, gl, A, scene, snd, m, make, player, voice, cine, fadeTo, setPlayer, groundAt, sound, synth, NAMES, done} = K;
  const [model, ...files] = await Promise.all([A + 'audi_b5.glb', A + 'people/jolka.glb', A + 'people/bartek.glb'].map(f => gl.loadAsync(f)));
  Object.assign(NAMES, PEOPLE);
  const $ = id => document.getElementById(id), card = $('karta') || document.createElement('div'), go = new Getaway(), ps = () => game.player.state, mine = () => game.car.state.position;
  const quest = document.createElement('div'); quest.id = 'zlecenie'; quest.hidden = true; document.body.appendChild(quest);
  const css = document.createElement('style'); css.textContent = `#zlecenie{position:fixed;left:28px;top:112px;max-width:min(360px,52vw);padding:8px 14px 9px;border-left:3px solid #4fd1b5;background:#12100c80;border-radius:0 8px 8px 0;text-shadow:0 1px 6px #000a;pointer-events:none;z-index:2;font-size:15px;line-height:1.3}#zlecenie small{display:block;font-size:12px;letter-spacing:.04em;color:#7fe6cf;margin-bottom:2px}#zlecenie em{font-style:normal;opacity:.75;font-size:14px;margin-left:8px;font-variant-numeric:tabular-nums}body.cine #zlecenie,body.bigmap #zlecenie{display:none!important}`; document.head.appendChild(css);

  // ---------- auto
  const root = new THREE.Group(), body = new THREE.Group(), mats = {}, LOOK = {body: [.55, .2], glass_dark: [0, .06], lamp_w: [.6, .28], chrome: [.8, .2]};
  root.rotation.order = 'YXZ'; root.add(body); scene.add(root); root.visible = false;
  const part = s => { const o = model.scene.getObjectByName('audi' + s); o.rotation.order = 'YXZ'; return o; }, wheels = ['_FL', '_FR', '_RL', '_RR'].map(part), shell = part('');
  body.add(shell); root.add(...wheels); const rest = wheels.map(w => w.position.y);
  root.traverse(o => {
    if (!o.isMesh) return; const k = o.material.name.split('.')[0];
    if (!mats[k]) { const s = o.material, n = mats[k] = new THREE.MeshStandardNodeMaterial({color: s.color, roughness: LOOK[k]?.[1] ?? s.roughness, metalness: LOOK[k]?.[0] ?? s.metalness}); n.name = 'cm_' + k; if (k === 'glass_dark') Object.assign(n, {transparent: true, opacity: .24, depthWrite: false}); if (k === 'body') n.color.setRGB(.002, .042, .038); }
    o.material = mats[k]; o.receiveShadow = true; o.castShadow = k !== 'glass_dark'; if (k === 'glass_dark') o.renderOrder = 3;
  });
  const shadow = K.C?.children.find(c => c.material?.userData?.onGround)?.clone(); if (shadow) root.add(shadow);

  // ---------- załoga
  const crew = Object.fromEntries(Object.keys(SEAT).map((k, i) => { const a = make(files[i], k, HOME[0], HOME[1], 0); a.key = k; a.root.visible = false; a.talkW = a.grab = a.low = a.shy = 0; a.hands.forEach((h, j) => h.joints.forEach((o, t) => { o.curl ??= player.hands[j].joints[t]?.curl; })); return [k, a]; }));
  const cl = (x, y, z) => root.localToWorld(V(x, y, z)), turn = (o, axis, angle) => o && rotateWorld(o, new THREE.Quaternion().setFromAxisAngle(axis, angle));
  const ride = (a, dt) => {
    const on = a.root.visible = root.visible && camera.position.distanceTo(root.position) < 130; if (!on) return;
    const who = voice.who(), panic = cut?.panic || go.state === 'fled', yaw = root.rotation.y;
    a.loco.restore(); a.c.clip('sit_bench', .01); a.c.mix.update(dt); a.loco.capture(); a.root.quaternion.copy(root.quaternion).multiply(body.quaternion); a.yaw = yaw; a.root.updateWorldMatrix(true, true);
    const side = V(1, 0, 0).applyQuaternion(a.root.quaternion); // kolana wyżej, stopy w przód: siedzenie jest nisko
    for (const s of 'lr') { turn(a.root.getObjectByName('thigh_' + s), side, -.16); turn(a.root.getObjectByName('calf_' + s), side, -.72); }
    // nakryci: schyleni pod deskę, potem wyskakują; Daria chwilę po Bartku
    const down = cut?.step?.hide && cut.st < cut.step.hide + (a.key === 'jolka' ? .25 : 0) ? 1 : 0; a.low += (down - a.low) * (1 - Math.exp(-dt * (down ? 9 : 11)));
    if (a.low > .01) for (const n of ['spine_01', 'spine_02', 'spine_03']) turn(a.root.getObjectByName(n), side, .33 * a.low);
    a.root.updateWorldMatrix(true, true); a.root.position.add(body.localToWorld(SEAT[a.key].clone()).sub(a.pelvis.getWorldPosition(V())).add(V(0, -.1 * a.low, 0))); a.root.updateWorldMatrix(true, true);
    a.talkW += ((who === a.key ? 1 : 0) - a.talkW) * (1 - Math.exp(-dt * 6)); const e = voice.mouth(a.key), f = V(Math.sin(yaw), 0, Math.cos(yaw)), l = V(f.z, 0, -f.x), at = (x, y, z) => body.localToWorld(V(x, y, z));
    if (a.key === 'jolka') {
      const brake = cut?.step?.brake ? ease((cut.st - .35) / .4) : 0;
      a.arm(0, at(WHEEL.x + .16, WHEEL.y, WHEEL.z), 1, null); a.fingers(0, 'curl', .9);
      a.arm(1, at(WHEEL.x - .16, WHEEL.y, WHEEL.z).lerp(at(.03, .62, .1), brake), 1, null); a.fingers(1, 'curl', .9);
    } else {
      a.grab += ((panic ? 1 : 0) - a.grab) * (1 - Math.exp(-dt * 7)); // w panice trzyma się deski
      for (const i of [0, 1]) { const sh = a.loco.arms[i].chain.a.getWorldPosition(V()), talk = sh.clone().addScaledVector(f, .3).addScaledVector(l, i ? -.02 : .02).add(V(0, -.22 + .1 * e + .03 * Math.sin(t * 7 + i), 0)); a.arm(i, talk.lerp(at(i ? -.52 : -.24, .84, .42), a.grab), Math.max(a.talkW, a.grab), null); a.fingers(i, 'flat', .6); }
    }
    a.shy += ((cut?.step?.shy ? 1 : 0) - a.shy) * (1 - Math.exp(-dt * 6));
    if (a.shy > .01) { const h = a.headPos(); if (a.key === 'bartek') { a.arm(0, h.clone().addScaledVector(f, .15).add(V(0, -.05, 0)), a.shy, null); a.fingers(0, 'flat', a.shy); } else { a.arm(1, h.clone().addScaledVector(l, -.13).addScaledVector(f, .04).add(V(0, .06, 0)), a.shy, null); a.fingers(1, 'curl', a.shy * .6); } }
    const near = game.mode === 'foot' && ps().position && root.position.distanceTo(V().copy(ps().position)) < 9;
    const gaze = cut?.step?.glance || cut && a.key === 'bartek' && ['z_3', 'z_6', 'z_9'].includes(cut.step?.id) || cut && a.key === 'jolka' && ['z_10'].includes(cut.step?.id) ? crew[a.key === 'jolka' ? 'bartek' : 'jolka'].headPos() : near && !(panic && cut?.step?.id !== 'z_13') ? player.headPos() : null;
    const aside = a.shy > .3 && who !== a.key ? at(a.key === 'jolka' ? .25 : -1.6, .8, 1.6) : gaze; if (aside && a.low < .3) a.lookAt(aside, .85); if (who === a.key) a.nod(Math.sin(t * 5.4) * .05 * e); a.animateFace(dt, e);
  };

  // ---------- towar na desce i w bagażniku
  const puff = new Dust(scene, 200);
  // pudełka i saszetki: jeden atlas 1024 px (pudełko: przód i bok, saszetka); fetch, bo wersja publikowana trzyma pliki w paczkach
  const atlas = new THREE.Texture(await fetch(A + 'tex/bagaznik.webp').then(r => r.blob()).then(b => createImageBitmap(b))); atlas.colorSpace = THREE.SRGBColorSpace; atlas.flipY = false; atlas.anisotropy = 8; atlas.needsUpdate = true;
  const FRONT = [0, 0, 512, 1024], SIDE = [512, 0, 128, 1024], PLAIN = [200, 400, 60, 40], FOIL = [640, 0, 384, 420], HEM = [700, 600, 60, 60];
  // ściany w kolejności BoxGeometry: +x, -x, +y, -y, +z, -z
  const wrap6 = (w, h, d, faces) => { const g = new THREE.BoxGeometry(w, h, d), uv = g.attributes.uv; faces.forEach(([x, y, a, b], f) => { for (let i = f * 4; i < f * 4 + 4; i++) uv.setXY(i, (x + uv.getX(i) * a) / 1024, (y + (1 - uv.getY(i)) * b) / 1024); }); return g; };
  const card6 = new THREE.MeshStandardNodeMaterial({map: atlas, roughness: .45}), foil = new THREE.MeshStandardNodeMaterial({map: atlas, roughness: .28, metalness: .25});
  const boxGeo = wrap6(.1, .2, .034, [SIDE, SIDE, PLAIN, PLAIN, FRONT, FRONT]), foilGeo = wrap6(.085, .093, .008, [HEM, HEM, HEM, HEM, FOIL, FOIL]), COUNT = 10;
  const dash = [-.5, -.36, -.2, .02].map((x, i) => { const o = new THREE.Mesh(boxGeo, card6); o.castShadow = true; o.position.set(x, .996, .86 + .03 * (i % 2)); body.add(o); return o; });
  const loot = Array.from({length: COUNT * 2}, (_, i) => { const box = i < COUNT, o = new THREE.Mesh(box ? boxGeo : foilGeo, box ? card6 : foil); o.castShadow = true; o.visible = false; scene.add(o); return {o, v: V(), w: V(), live: false, half: box ? .019 : .006}; });
  let dropped = 0;
  const drop = () => { if (dropped >= COUNT) return; const y = root.rotation.y, r = () => Math.random() - .5; for (const k of [loot[dropped], loot[COUNT + dropped]]) { k.o.visible = k.live = true; k.o.position.copy(cl(r() * .8, .95, -2.2)); k.v.set(-Math.sin(y) * 1.2 + r() * 2.4, 2 + Math.random() * 1.6, -Math.cos(y) * 1.2 + r() * 2.4); k.w.set(r() * 16, r() * 8, r() * 16); } if (++dropped % 3 === 1) snd?.play('hit_light', {position: loot[dropped - 1].o.position.toArray(), gain: .5}); };
  const tumble = dt => { for (const k of loot) { if (!k.live) continue; k.v.y -= 9.8 * dt; k.o.position.addScaledVector(k.v, dt); k.o.rotation.x += k.w.x * dt; k.o.rotation.y += k.w.y * dt; k.o.rotation.z += k.w.z * dt; const y = groundAt(k.o.position.x, k.o.position.z, k.o.position.y + .5) + .055; if (k.o.position.y < y) { k.o.position.y = y; k.v.y = Math.abs(k.v.y) * .35; k.v.x *= .55; k.v.z *= .55; k.w.multiplyScalar(.45); if (k.v.length() < .35) { k.live = false; k.o.position.y += k.half - .055; k.o.rotation.set(-Math.PI / 2, 0, k.o.rotation.y); } } } };
  // silnik i pisk liczone na miejscu
  let lp = 0, ph = 0; const roar = () => { ph = 0; return sound(synth(7.5, s => { const up = s < 1.9 ? 95 + 40 * Math.sin(s * 9) : 70 + 62 * (((s - 1.9) / 1.75) % 1) + 6 * s, fade = s < 1.9 ? .8 : Math.exp(-(s - 1.9) * .55); ph += up / 24000; const saw = (ph % 1) * 2 - 1 + .5 * (((ph * 2) % 1) * 2 - 1); lp += (saw - lp) * .14; return lp * .42 * fade * Math.min(1, s * 8); }), .9); };
  const squeal = () => sound(synth(1.9, s => (Math.sin(2 * Math.PI * (930 + 70 * Math.sin(s * 23)) * s) * .5 + (Math.random() - .5) * .7) * .13 * Math.min(1, s * 9) * Math.min(1, (1.9 - s) * 5)), .8);

  // ---------- jazda
  let cut = null, t = 0, line = null, s = 0, v = 0, spin = 0, smoke = 0, roll = 0, lurch = 0, spot = HOME, started = false, wait = 0, stuck = 0, s0 = 0, skipWanted = false;
  const bardzka = () => { const r = (world.map.roads || []).filter(r => r.name === 'Bardzka').map(r => r.p.map(q => [q[0], q[1]])).find(p => p.some(q => Math.hypot(q[0] - 100, q[1] - 669) < 6)) || [[87, 682], [170, 596], [153, 441]]; return r[0][1] < r.at(-1)[1] ? r.reverse() : r; };
  const road = bardzka(), lane = path(right(road, 1.1)), verge = path(right(road, 3.75));
  const nearest = (l, p) => { let i = 0; l.p.forEach((q, k) => { if (Math.hypot(q[0] - p[0], q[1] - p[1]) < Math.hypot(l.p[i][0] - p[0], l.p[i][1] - p[1])) i = k; }); return l.s[i]; }, base = nearest(verge, HOME);
  const place = dt => {
    const a = along(line, s - 1.25), b = along(line, s + 1.35), p = along(line, s), ya = groundAt(a[0], -a[1]), yb = groundAt(b[0], -b[1]), end = s > line.len - 1.4 ? yawTo(along(line, line.len - 2.7), along(line, line.len)) : yawTo(a, b), start = s < 1.3 ? yawTo(along(line, 0), along(line, 2.6)) : end;
    const d = wrap(start - root.rotation.y); root.position.set(p[0], (ya + yb) / 2, -p[1]); root.rotation.set(-Math.atan2(yb - ya, 2.6), start, 0);
    if (dt) { roll += (clamp(d / dt * v * .006, -.07, .07) - roll) * Math.min(1, dt * 5); for (const [i, w] of wheels.entries()) { w.rotation.x += (i < 2 ? spin || v : v) * dt / .315; w.rotation.y = i < 2 ? clamp(d / dt * 2.6 / Math.max(v, 1), -.55, .55) : 0; } }
    root.updateMatrixWorld(true); collide();
  };
  const collide = () => { const on = root.visible && !cut && go.state !== 'fled', y = root.position.y, p = on && [[.87, 2.24], [-.87, 2.24], [-.87, -2.24], [.87, -2.24]].map(([x, z]) => { const q = cl(x, .5, z); return [q.x, -q.z]; }); game.colliders?.setDynamic('audi_b5', on ? {t: 'poly', p, h0: y - .2, h1: y + 1.44} : null); };
  const come = () => {
    const c = [mine().x, -mine().z], k = freeSpot([0, 14, 28, 42].map(d => along(verge, base + d)), c, 13), at = base + k * 14; spot = along(verge, at);
    const via = k ? Array.from({length: k * 2 + 1}, (_, i) => along(lane, base - 9 + 7 * i)) : [[90.6, 677.2]];
    line = dodge(path([...TRACK, ...via, along(verge, at - (k ? 1.5 : 3)), spot]), c, 3.2); stuck = 0; root.visible = true; roll = spin = 0;
    const p = ps().position, far = Math.hypot(p.x - TRACK[0][0], p.z + TRACK[0][1]) > 45; s = far ? 0 : line.len; v = far ? 7 : 0; root.rotation.y = 0; place(0); go.to(far ? 'arriving' : 'parked');
  };
  // trasa ucieczki zaczyna się 7 m za autem: najpierw omyłkowy wsteczny, potem w przód
  const flee = () => { const at = nearest(verge, spot), y = root.rotation.y, back = d => [spot[0] - Math.sin(y) * d, spot[1] + Math.cos(y) * d]; line = dodge(path([back(7), back(3.5), spot, along(verge, at + 3), along(lane, at + 11), ...Array.from({length: 60}, (_, i) => at + 18 + i * 7).filter(d => d < lane.len).map(d => along(lane, d))]), [mine().x, -mine().z], 3.2); s = s0 = nearest(line, spot); };
  const gone = () => { root.visible = false; v = spin = 0; collide(); };
  const drive = dt => {
    spin = 0; if (go.state === 'arriving') {
      const left = line.len - s, ahead = (p, w) => { const q = root.worldToLocal(V(p.x, root.position.y, p.z)); return q.z > 0 && q.z < 8 && Math.abs(q.x) < w; }, blocked = game.mode === 'foot' && ahead(ps().position, 1.6) || ahead(mine(), 1.95); stuck = blocked ? stuck + dt : 0;
      const want = blocked ? 0 : Math.min(8.5, Math.sqrt(2 * 2.2 * Math.max(0, left)) + .15); v += clamp(want - v, -(blocked ? 9 : 4) * dt, 2.5 * dt); if (blocked && (wait -= dt) <= 0) { snd?.play('horn', {position: root.position.toArray(), gain: .8}); wait = 3; }
      s += v * dt; place(dt); if (left < .12 || stuck > 7) { v = 0; spot = [root.position.x, -root.position.z]; go.to('parked'); snd?.play('handbrake_on', {position: root.position.toArray()}); }
    } else if (cut?.step?.burn) { spin = 24; v = 0; body.rotation.set(-.025 + .012 * Math.sin(t * 61), 0, .014 * Math.sin(t * 47)); place(dt); }
    else if (cut?.step?.rev) { // pełny gaz do tyłu, szarpnięcie i cisza
      const u = cut.st, was = v; v = u < .35 ? 0 : s > s0 - 5.6 && !cut.bumped ? Math.max(-5.5, v - 6 * dt) : 0;
      if (was < 0 && !v) { cut.bumped = u; snd?.play('thud', {position: root.position.toArray(), gain: 1}); snd?.play('engine_stop', {position: root.position.toArray()}); for (let i = 0; i < 3; i++) drop(); }
      s += v * dt; place(dt); spin = v < 0 ? -20 : 0; const k = cut.bumped ? u - cut.bumped : 0; lurch = cut.bumped ? -.07 * Math.exp(-k * 3.5) * Math.cos(k * 15) : .03 * clamp(-v / 4, 0, 1);
    } else if (cut?.step?.hop) { // żabka: trzy skoki na sprzęgle i znowu gaśnie
      const u = cut.st / .62, k = u % 1; v = u < 3 ? 2.1 * Math.max(0, Math.sin(k * Math.PI * 1.6)) * (k < .625) : 0; if (Math.floor(u) !== cut.hops && u < 3) { cut.hops = Math.floor(u); snd?.play('thud', {position: root.position.toArray(), gain: .7}); }
      s += v * dt; place(dt); lurch = u < 3 ? -.05 * Math.sin(k * Math.PI * 2) : 0;
    }
    else if (go.state === 'fled' || cut?.away) {
      if (!root.visible) return; v += clamp(21 - v, 0, (v < 6 ? 6.5 : 4.2) * dt); spin = v < 7 ? 24 : 0; s += v * dt; place(dt); if (s >= line.len - 2) gone();
    }
    if (!cut?.step?.burn) body.rotation.set(go.state === 'fled' || cut?.away ? -.03 * clamp(1 - v / 20, 0, 1) : cut?.step?.rev || cut?.step?.hop ? lurch : 0, 0, roll);
    if (spin && (smoke += dt) > .025) { smoke = 0; for (const x of [.75, -.75]) { const p = cl(x, .1, 1.1), y = root.rotation.y; puff.spawn(p.x, p.y, p.z, -Math.sin(y) * 2.6 + Math.random() - .5, .9 + Math.random(), -Math.cos(y) * 2.6 + Math.random() - .5, .35 + Math.random() * .4, Math.random() < .3 ? [.1, .075, .04] : [.6, .58, .54], .42); } }
    mats.reverse?.emissive.setHex(cut?.step?.rev ? 0xf4f6ff : 0);
    mats.lamp_r.emissive.setHex(go.state === 'arriving' && v < 4 ? 0xb00d04 : 0x240301);
  };

  // ---------- przerywnik
  const shot = (a, b, c, f) => u => ({p: cl(...a).lerp(cl(...b), ease(u)), a: cl(...c), f}), S = {
    walk: shot([4.3, 1.75, 4.6], [3.7, 1.6, 4.0], [.7, 1.0, -.1], 42), me: shot([-.35, 1.72, 2.7], [-.3, 1.7, 2.45], [1.35, 1.5, .1], 32),
    jolka: () => { const h = crew.jolka.headPos(), u = clamp(cut.st / cut.dur, 0, 1); return {p: cl(1.72 - .1 * u, 1.3, 1.05), a: h, f: 30}; }, bartek: () => ({p: cl(-.15, 1.42, 1.95), a: crew.bartek.headPos().add(V(0, -.05, 0)), f: 27}),
    shout: () => ({p: cl(.72, 1.42, 1.9), a: crew.jolka.headPos().add(V(0, -.05, 0)), f: 28}), both: u => ({p: cl(0, 1.42, 2.75 - .15 * u), a: cl(0, 1.05, 0), f: 36}), burn: shot([2.3, .5, 3.9], [2.1, .45, 3.6], [.2, .55, .6], 44),
    away: () => ({p: cut.eye, a: root.position.clone().add(V(0, .8, 0)).lerp(cut.eye.clone().addScaledVector(V(Math.sin(cut.yaw), -.05, Math.cos(cut.yaw)), 26), clamp((s - s0 - 24) / 30, 0, 1)), f: 48}),
    rev: () => ({p: cut.eye, a: root.position.clone().add(V(0, .7, 0)), f: 46}), end: u => { const p = V().copy(ps().position), y = ps().yaw; return {p: p.clone().add(V(Math.sin(y) * (1.9 - .15 * u) + Math.cos(y) * .5, 1.6, Math.cos(y) * (1.9 - .15 * u) - Math.sin(y) * .5)), a: p.add(V(0, 1.5, 0)), f: 36}; },
  };
  const L = (id, sh, x) => ({id, sh, ...x}), W = (dur, sh, x) => ({dur, sh, ...x});
  const SCRIPT = () => [W(1.7, S.walk, {walk: true, hide: 9}), W(2.1, S.both, {hide: 1.1}), L('z_11', S.both), L('z_1', S.me), L('z_2', S.jolka, {card: PEOPLE.jolka}), L('z_3', S.bartek, {card: PEOPLE.bartek}), W(2.2, S.both, {shy: true}), L('z_12', S.both, {shy: true}), L('z_4', S.me), W(1.5, S.both, {glance: true}), L('z_5', S.both, {glance: true}), L('z_13', S.shout, {on: () => { cut.panic = true; }}),
    W(1.7, S.burn, {burn: true, on: () => { snd?.play('engine_start', {position: root.position.toArray(), gain: .5}); roar(); squeal(); }}), L('z_6', S.both, {burn: true}), L('z_7', S.both, {burn: true, brake: true}),
    W(2.7, S.rev, {rev: true, on: () => { flee(); cut.fled = true; v = 0; cut.eye = cl(3.6, 1.25, 4.6); squeal(); }}), L('z_9', S.both),
    W(2.3, S.rev, {hop: true, on: () => { v = 0; cut.eye = cl(3.4, .8, 3.6); snd?.play('engine_start', {position: root.position.toArray(), gain: .5}); }}), L('z_10', S.both, {on: () => snd?.play('engine_stop', {position: root.position.toArray()})}),
    W(4.6, S.away, {on: () => { cut.away = true; cut.eye = cl(-1.5, 1.35, -5.8); cut.yaw = root.rotation.y; v = 1; snd?.play('handbrake_off', {position: root.position.toArray()}); roar(); squeal(); }}), L('z_8', S.end)];
  const next = () => { const p = cut; p.i++; const q = p.list[p.i]; card.classList.remove('on'); if (!q) return finish(false); p.st = 0; p.step = q; if (q.id) p.dur = voice.say(q.id) + .25; else { p.dur = q.dur; voice.hush(); } q.on?.(); if (q.card) { card.innerHTML = `<b>${q.card}</b>`; void card.offsetWidth; card.classList.add('on'); } };
  const begin = () => {
    if (!go.to('scene')) return; voice.hush(); input.clear?.(); skipWanted = false; game.prompt = ''; dropped = 0; for (const k of loot) k.live = k.o.visible = false;
    cut = {i: -1, t: 0, st: 0, dur: 0, look: V(), list: SCRIPT(), from: cl(2.9, 0, -1.5), stand: cl(1.62, 0, -.05), face: root.rotation.y - Math.PI / 2, turn: 0}; for (const k of ['from', 'stand']) cut[k].y = groundAt(cut[k].x, cut[k].z);
    document.body.classList.add('cine'); cine.classList.add('on'); K.loco.noLook = true; fadeTo(1); setTimeout(() => fadeTo(0), 160); collide(); next();
  };
  const clean = () => { voice.hush(); card.classList.remove('on'); document.body.classList.remove('cine'); cine.classList.remove('on'); K.loco.noLook = false; input.clear?.(); body.rotation.set(0, 0, 0); cut = null; };
  const finish = skipped => {
    if (!cut.fled) flee(); while (dropped < COUNT) { drop(); if (skipped) for (const o of [loot[dropped - 1], loot[COUNT + dropped - 1]]) { const p = along(line, 2 + dropped * 1.3); o.o.position.set(p[0] + Math.random() - .5, groundAt(p[0], -p[1]) + .3, -p[1] + Math.random() - .5); } }
    const at = cut.stand, yaw = skipped ? cut.face : ps().yaw, look = cut.look; if (skipped) { fadeTo(1); setTimeout(() => fadeTo(0), 80); s = Math.max(s, 70); v = Math.max(v, 18); }
    game.player.reset(at.x, at.z, yaw); ps().grounded = true; game.snapshot?.(); game.publish?.(1); const rig = game.camera; rig.yaw = yaw + .3; rig.pitch = .18; rig.pivot = null; rig.footDistance = rig.distance = 3.2; rig.key = 'foot:' + rig.footView; rig.blend = skipped ? 1 : 0; rig.from = skipped ? null : {position: {...camera.position}, target: {...look}, fov: camera.fov}; rig.fromInside = false;
    go.to('fled'); clean(); done.innerHTML = '<h2>UCIEKLI</h2><p>Zostało dziesięć paczek prezerwatyw i żadnych wyjaśnień.</p>'; done.classList.add('on'); setTimeout(() => done.classList.remove('on'), 3600);
  };
  // porzucenie misji albo wczytanie: auto znika, gracz zostaje przy drodze
  const abort = () => { if (!cut) return; const at = cut.stand, y = cut.face; go.to('fled'); clean(); gone(); fadeTo(0); game.player.reset(at.x, at.z, y); };
  addEventListener('keydown', e => { if (cut && e.code === 'Enter' && $('keys').hidden) skipWanted = true; });

  const free = () => started && !K.busy() && !BUSY.includes(m.state) && !m.aboard, away = () => { const p = game.mode === 'foot' ? ps().position : mine(); return Math.hypot(p.x - HOME[0], p.z + HOME[1]); };
  // klatka przed symulacją; true, gdy scena prowadzi kamerę
  const before = dt => {
    if (!cut) { if (go.state === 'parked' && game.mode === 'foot' && free()) { const p = ps().position, q = root.worldToLocal(V(p.x, root.position.y, p.z)); if (Math.abs(q.x) < 2.6 && Math.abs(q.z) < 3.4) game.interact = {prompt: 'E — zagadaj do kierowcy', use: begin}; } return false; }
    input.update(); input.consumeLook(); input.consumeWheel(); const jump = input.pressed('jump'); input.endFrame(); game.prompt = ''; game.camera.hideDriver = false;
    if (skipWanted || (jump && cut.t > .5)) { skipWanted = false; finish(true); return false; }
    cut.t += dt; cut.st += dt; voice.tick(dt); if (cut.st >= cut.dur) { next(); if (!cut) return false; }
    if (cut.step.walk) { const u = clamp(cut.st / (cut.dur - .2), 0, 1); setPlayer(cut.from.clone().lerp(cut.stand, u), u < .8 ? Math.atan2(cut.stand.x - cut.from.x, cut.stand.z - cut.from.z) : cut.face, u < 1 ? 1.3 : 0); }
    else { let y = cut.face; if (cut.away) { const w = wrap(Math.atan2(root.position.x - cut.stand.x, root.position.z - cut.stand.z) - y), to = root.visible ? w : cut.turn; cut.turn += (to - cut.turn) * (1 - Math.exp(-dt * 5)); y += cut.turn; } if (cut.fled) { cut.hopBack = Math.min(1, (cut.hopBack || 0) + dt * 2.2); } const h = ease(cut.hopBack || 0) * .7, p = cut.stand.clone().add(V(-Math.sin(cut.face) * h, 0, -Math.cos(cut.face) * h)); p.y = groundAt(p.x, p.z); setPlayer(p, y, cut.hopBack > 0 && cut.hopBack < 1 ? .6 : 0); }
    const f = cut.step.sh(clamp(cut.st / Math.max(cut.dur, 1.5), 0, 1)), jolt = cut.step.burn ? .012 : 0; camera.up.set(0, 1, 0); camera.position.copy(f.p).add(V((Math.random() - .5) * jolt, (Math.random() - .5) * jolt, 0)); camera.position.y = Math.max(camera.position.y, groundAt(camera.position.x, camera.position.z) + .22); camera.lookAt(f.a); cut.look.copy(f.a);
    const fov = camera.aspect < 1.5 ? 2 * Math.atan(Math.tan(f.f * rad / 2) * 1.6 / Math.max(camera.aspect, .6)) / rad : f.f; if (Math.abs(camera.fov - fov) > .01) { camera.fov = fov; camera.updateProjectionMatrix(); }
    return true;
  };

  const marker = K.marker.clone(true), teal = new THREE.MeshBasicNodeMaterial({color: 0x4fd1b5, depthTest: false, transparent: true, opacity: .95}); marker.traverse(o => { if (o.isMesh) o.material = teal; }); scene.add(marker);
  let hud = 9, html = ''; const shown = () => started && !cut && !K.busy(), // zlecenie jest zawsze: na mapie i w HUD, także po ukończeniu
    TEXT = 'Zbadaj dziwne zielone Audi przy cmentarzu', goal = () => root.visible && go.state !== 'fled' ? [root.position.x, -root.position.z] : HOME;
  // klatka po animacji gracza
  const after = dt => {
    t += dt; const d = away();
    if (go.state === 'away' && d < 110 && free()) come(); if (go.state === 'fled' && !root.visible && d > 260) { go.to('away'); for (const k of loot) k.o.visible = k.live = false; }
    if (['arriving', 'parked'].includes(go.state) && d > 330) { gone(); go.state = 'away'; }
    drive(dt); if (cut?.away && cut.st > .35 && dropped < COUNT && s - s0 > 2 + (dropped - 3) * 1.8) drop(); tumble(dt); puff.update(dt, game.car.state, false);
    if (cut) world.hush = {x: HOME[0], z: -HOME[1], r: 60};
    for (const a of Object.values(crew)) ride(a, dt);
    if (cut) { player.lookAt(cut.away ? root.position.clone().add(V(0, 1, 0)) : crew[voice.who() === 'bartek' ? 'bartek' : 'jolka'].headPos(), .9); if (voice.who() === 'gracz') player.nod(Math.sin(t * 5.6) * .04 * voice.mouth('gracz')); }
    marker.visible = shown() && root.visible && go.state === 'parked' && d < 160 && !(game.mode === 'foot' && camera.position.distanceTo(root.position) < 5); if (marker.visible) { const k = Math.max(1, camera.position.distanceTo(root.position) / 22); marker.position.copy(root.position).add(V(0, 2.1 + .22 * (k - 1) + Math.sin(t * 2.6) * .07 * k, 0)); marker.scale.setScalar(k); marker.rotation.y = t * 1.6; }
    if ((hud += dt) > .25) { hud = 0; const idle = m.state === 'offer' || m.state === 'done'; quest.hidden = !(shown() && (idle || d < 200)); if (!quest.hidden) { const [x, n] = goal(), p = game.mode === 'foot' ? ps().position : mine(), far = Math.round(Math.hypot(p.x - x, p.z + n)), h = `<small>Zlecenie · Zielone Audi</small>${go.state === 'parked' ? 'Podejdź do zielonego Audi i zagadaj' : go.state === 'fled' ? 'Audi uciekło. Odjedź kawałek, a wróci' : TEXT}<em>${far > 4 ? far + ' m' : ''}</em>`; if (h !== html) quest.innerHTML = html = h; const q = $('quest').getBoundingClientRect(); if (q.height) { quest.style.top = q.bottom + 8 + 'px'; quest.style.left = q.left + 'px'; } } }
  };
  const mapDraw = (c, at, k, clampTo) => { if (!started || cut) return; let [x, y] = at(...goal()); if (clampTo) [x, y] = clampTo(x, y); c.save(); c.beginPath(); c.arc(x, y, 6.5 * k, 0, 7); c.fillStyle = '#4fd1b5'; c.strokeStyle = '#0b231e'; c.lineWidth = 2.5 * k; c.fill(); c.stroke(); c.restore(); if (!clampTo) K.mapLabel(c, TEXT, x, y, k, '#7fe6cf'); };
  return {before, after, abort, mapDraw, start: () => { started = true; }, skip: () => { skipWanted = true; }, points: () => started && !cut ? [goal()] : [], movers: [root, ...Object.values(crew).map(a => a.root), ...loot.map(k => k.o)], crew, root, getaway: go,
    get line() { return line; }, get cut() { return cut && {kind: 'cmentarz', i: cut.i, step: cut.step?.id || 'akcja', shot: '', t: cut.t, st: cut.st, dur: cut.dur}; }};
}

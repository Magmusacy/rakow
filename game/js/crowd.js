// Ludzie we wsi: siedzący na ławkach, rozmawiające grupki i spacerowicze.
// Animowani tylko blisko (do 80 m), daleko uproszczone siatki, powyżej 160 m ukryci.
import * as THREE from 'three/webgpu';
import {Locomotor} from './locomotion.js';
import {Knockdown} from './knockdown.js';

// młodzież zawsze odskakuje przed autem
const YOUNG = /nastolatek|uczennica/, WOMEN = /babcia|kobieta|dziewczyna|mama|pani|uczennica/;

// korytarz wjazdu i wyjazdu z Podole 10 (data/build/route_podole.json): nikt tu nie staje
const ROUTE = [[-4.6, 9.4], [-0.5, 6.2], [3.35, 3.85], [6.6, .95], [9.3, -3.2], [12.4, -9.5], [14, -15], [13.4, -22], [12.4, -30], [11.8, -42], [10, -52.5], [8.2, -60], [6, -68.5]];
// ławki z blender/landmarks_rynek.py: [x, n, kąt w stopniach, ilu siedzi]
const BENCHES = [[48, 156, 160, 2], [58, 152, 170, 1], [84, 158, 190, 2], [80, 141, 100, 1], [25, 165, 140, 1], [34, 134.4, -38, 1]];
// stojący: [x, n, liczba osób, promień kręgu] — rynek, kościół, sklepy, przystanek, Podole
const GROUPS = [[57, 169, 3, .62], [73, 186, 2, .5], [66, 133, 2, .5], [-77, 168, 2, .5], [23, 243, 2, .5], [60, 255, 1, 0], [108, 204, 2, .5], [37.5, 131, 1, 0], [-30, 75, 2, .5]];
// na wale (korona drogi gruntowej, z dala od wyjazdu z podwórka)
const EMBANKMENT = [[58, -85], [79, -87], [100, -84], [122, -82], [143, -79], [164, -76], [185, -73], [206, -70], [226, -70]];
// mnożniki kolorów ubrań i włosów dla kolejnych kopii tej samej osoby
const CLOTH = [[1, 1, 1], [.55, .65, 1], [1, .62, .55], [.62, .9, .62], [.55, .55, .58], [1, .86, .55]], HAIR = [1, .62, .4, 1.18];

// LOD1 ma trzy części (ubranie, włosy, skóra); sklejone w jedną siatkę to jedno rysowanie na osobę
const SIZES = {position: 3, normal: 3, color: 3, skinIndex: 4, skinWeight: 4};
function mergeLod(scene, name, material) {
  const group = scene.getObjectByName(name), parts = []; group?.traverse(o => { if (o.isSkinnedMesh) parts.push(o); });
  if (!parts.length) return null;
  const count = parts.reduce((a, o) => a + o.geometry.attributes.position.count, 0), geo = new THREE.BufferGeometry(), index = [], ranges = [];
  for (const [attr, size] of Object.entries(SIZES)) { const data = attr === 'skinIndex' ? new Uint16Array(count * size) : new Float32Array(count * size); let at = 0; for (const o of parts) { const a = o.geometry.attributes[attr]; for (let i = 0; i < a.count; i++, at++) for (let c = 0; c < size; c++) data[at * size + c] = a.getComponent(i, c); } geo.setAttribute(attr, new THREE.BufferAttribute(data, size)); }
  let base = 0; for (const o of parts) { const n = o.geometry.attributes.position.count, ix = o.geometry.index; for (let i = 0; i < (ix ? ix.count : n); i++) index.push(base + (ix ? ix.getX(i) : i)); ranges.push([o.material.name.split('_').pop(), base, base + n]); base += n; }
  geo.setIndex(index); geo.userData.ranges = ranges;
  const mesh = new THREE.SkinnedMesh(geo, material); mesh.name = name; mesh.position.copy(parts[0].position); mesh.quaternion.copy(parts[0].quaternion); mesh.scale.copy(parts[0].scale);
  parts[0].parent === group ? group.parent.add(mesh) : parts[0].parent.add(mesh); mesh.bind(parts[0].skeleton, parts[0].bindMatrix); group.removeFromParent();
  return mesh;
}
const distLine = (x, n, L) => { let d = 1e9; for (let i = 0; i < L.length - 1; i++) { const [ax, an] = L[i], dx = L[i + 1][0] - ax, dn = L[i + 1][1] - an, t = Math.max(0, Math.min(1, ((x - ax) * dx + (n - an) * dn) / (dx * dx + dn * dn || 1))); d = Math.min(d, Math.hypot(x - ax - dx * t, n - an - dn * t)); } return d; };

export async function makeCrowd({world, camera, game, gl, A, pman, Character, clear, opt, chatter, snd}) {
  const {scene} = world, kinds = Object.entries(pman?.characters || {}).filter(([n, c]) => n !== 'player' && !c.special).map(([name, c]) => ({name, ...c, used: 0}));
  await Promise.all(kinds.map(k => opt(k.file, async () => { k.g = await gl.loadAsync(A + 'people/' + k.file); })));
  const ready = kinds.filter(k => k.g), peds = [], empty = {peds, update() {}, yieldTo() {}, knock() {}, people: () => [], lanes: 0};
  if (!ready.length) return empty;
  let seed = 11; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const roads = world.map.roads || [], streets = roads.filter(r => !/paving|dirt/.test(r.kind));
  const offRoad = (x, n) => streets.every(r => distLine(x, n, r.p) > r.w / 2 + .45);
  // obrysy budynków: wnętrze nie ma kolizji, więc sam test ścian nie wystarczy
  const houses = world.map.buildings || [], indoors = (x, n) => houses.some(b => { const p = b.p || b.poly || b; let r = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > n) !== (p[j][1] > n) && x < (p[j][0] - p[i][0]) * (n - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) r = !r; return r; });
  const good = (x, n) => offRoad(x, n) && distLine(x, n, ROUTE) > 3.2 && !indoors(x, n) && clear(x, -n);
  // najbliższe wolne miejsce: spiralnie do 10 m od zadanego punktu
  const snap = (x, n, ring) => { for (let R = 0; R <= 10; R += .5) for (let k = 0; k < (R ? 12 + R * 4 : 1); k++) { const a = k / (12 + R * 4) * Math.PI * 2, px = x + Math.cos(a) * R, pn = n + Math.sin(a) * R; if (good(px, pn) && (!ring || [0, 1, 2, 3].every(i => good(px + Math.cos(i * 1.57) * ring, pn + Math.sin(i * 1.57) * ring)))) return [px, pn]; } return null; };

  const far = new THREE.MeshStandardNodeMaterial({vertexColors: true, roughness: .8, metalness: 0, side: THREE.DoubleSide}); far.name = 'crowd_far';
  for (const k of ready) { mergeLod(k.g.scene, k.lod1, far); k.tints = new Map(); }
  // dalekie sylwetki dostają te same odcienie ubrań i włosów co bliskie, wpisane w kolory wierzchołków
  const farTint = (k, geo, i) => { if (!i) return geo; if (!k.tints.has(i)) { const g = geo.clone(), col = g.attributes.color; for (const [tag, a, b] of geo.userData.ranges) { const t = tag === 'lodhair' ? [HAIR[i % HAIR.length], HAIR[i % HAIR.length], HAIR[i % HAIR.length]] : tag === 'lodcloth' ? new THREE.Color(...CLOTH[i % CLOTH.length]).toArray() : null; if (t) for (let v = a; v < b; v++) col.setXYZ(v, col.getX(v) * t[0], col.getY(v) * t[1], col.getZ(v) * t[2]); } k.tints.set(i, g); } return k.tints.get(i); };
  const mats = new Map(), tinted = (m, i) => {
    const tag = m.name.split('_').pop(), hair = tag === 'hair' || tag === 'lodhair', cloth = !hair && !/^(skin|eyes|brows|lashes|shoes|sneakers|boots|cap|bag|lodskin)$/.test(tag);
    if (!i || !(hair || cloth)) return m;
    const key = m.uuid + i; if (!mats.has(key)) { const c = m.clone(), t = hair ? HAIR[i % HAIR.length] : null; c.color.multiply(t === null ? new THREE.Color(...CLOTH[i % CLOTH.length]) : new THREE.Color(t, t, t)); c.name = m.name; mats.set(key, c); }
    return mats.get(key); };
  const sphere = new THREE.Sphere(new THREE.Vector3(0, .9, 0), 1.3);
  let order = 0; const person = avoid => {
    let k; for (let j = 0; j < ready.length; j++) { k = ready[(order += 5) % ready.length]; if (!avoid.includes(k)) break; }
    avoid.push(k); const c = new Character(k.g, k, scene), i = k.used++, size = .96 + rnd() * .075;
    c.root.scale.setScalar(size); c.meshes = []; c.detail = [];
    c.root.traverse(o => { if (!o.isMesh) return; if (o.material === far) o.geometry = farTint(k, o.geometry, i); else o.material = tinted(o.material, i); o.frustumCulled = true; o.boundingSphere = sphere; o.receiveShadow = true; c.meshes.push(o); if (/_(lashes|brows)$/.test(o.material.name)) c.detail.push(o); });
    // nieruchome kości nie są przeliczane: tylko w klatkach, w których postać się ruszyła
    const full = c.root.updateMatrixWorld; c.live = 2; c.root.updateMatrixWorld = function (force) { if (c.live > 0) { c.live--; full.call(this, force); } };
    const p = {c, k, size, young: YOUNG.test(k.name), x: 0, z: 0, yaw: 0, y: 0, off: 0, dodge: 0, dx: 0, dz: 0, wait: 0, acc: 0, tick: peds.length, state: '', t: rnd() * 6, look: 0, head: c.root.getObjectByName('head'), saved: null, rate: .9 + rnd() * .2};
    peds.push(p); return p; };
  const play = (p, clip, rate = p.rate) => { const fresh = p.c.name !== clip; p.c.clip(clip, .35, rate); if (fresh && p.c.cur && clip !== 'wave') p.c.cur.time = rnd() * p.c.cur.getClip().duration; };
  const place = p => { p.c.root.position.set(p.x, p.y + (p.up || 0), p.z); p.c.root.rotation.set(0, p.yaw, 0); p.c.live = 1; };

  // ---------- siedzący (kąt ławki z planu to od razu obrót postaci w three.js)
  for (const [bx, bn, deg, count] of BENCHES) { const a = deg * Math.PI / 180, group = []; for (let j = 0; j < count; j++) { const p = person(group), s = count > 1 ? (j ? .46 : -.46) : 0, x = bx + Math.cos(a) * s + Math.sin(a) * .03, n = bn + Math.sin(a) * s - Math.cos(a) * .03; Object.assign(p, {sit: true, x, z: -n, yaw: a, y: world.heightAt(x, -n)}); p.c.root.scale.setScalar(Math.min(p.size, 1)); play(p, 'sit_bench'); place(p); } }
  // ---------- stojący i rozmawiający
  for (const [gx, gn, count, ring] of GROUPS) { const at = snap(gx, gn, ring); if (!at) continue; const group = [], members = [], turn = rnd() * 6.28;
    for (let j = 0; j < count; j++) { const p = person(group), a = turn + j / count * Math.PI * 2 + (rnd() - .5) * .35, x = at[0] + Math.cos(a) * ring, n = at[1] + Math.sin(a) * ring; Object.assign(p, {x, z: -n, hx: x, hz: -n, group: members, yaw: count > 1 ? Math.atan2(at[0] - x, n - at[1]) + (rnd() - .5) * .3 : rnd() * 6.28}); p.y = world.heightAt(x, p.z); members.push(p); play(p, j ? 'idle' : count > 1 ? 'talk' : 'idle'); place(p); } }
  // ---------- spacerowicze: pobocza ulic wolne od ścian, płotów i drzew, sprawdzone co 1 m
  const lanes = roads.filter(r => r.p.length > 4 && ['sett', 'asphalt', 'asphalt_worn', 'paving', 'cobble'].includes(r.kind) && Math.hypot(r.p[0][0] - 20, r.p[0][1] - 110) < 330);
  const free = []; for (const r of lanes) for (const sd of [1, -1]) for (const w of [r.w / 2 + .7, r.w / 2 + 1.3]) { let ok = true, len = 0; for (let i = 0; ok && i < r.p.length - 1; i++) { const a = r.p[i], b = r.p[i + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, m = Math.ceil(L); len += L; for (let s = 0; ok && s <= m; s++) { const f = s / m, x = a[0] + (b[0] - a[0]) * f - (b[1] - a[1]) / L * w * sd, n = a[1] + (b[1] - a[1]) * f + (b[0] - a[0]) / L * w * sd; ok = clear(x, -n) && distLine(x, n, ROUTE) > 3.2; } } if (ok && len > 25) { free.push({p: r.p, side: w * sd}); break; } }
  const walker = (lane, from) => { const p = person([]), v = (p.k.clips?.walk?.speed || 1.1) * p.size * (.9 + rnd() * .18); Object.assign(p, {walk: lane, t: from ?? rnd() * (lane.p.length - 1), dir: rnd() < .5 ? 1 : -1, v, fresh: true}); play(p, 'walk', v / ((p.k.clips?.walk?.speed || 1.1) * p.size)); };
  for (let i = 0; i < 6 && free.length; i++) walker(free[(i * 7 + (rnd() * 3 | 0)) % free.length]);
  walker({p: EMBANKMENT, side: 1.05}, 1.3); walker({p: EMBANKMENT, side: -1.05}, 5.6);
  // ---------- most na Kościelnej: para przy barierce i ktoś na chodniku
  const deck = (world.map.decks || [])[0]; if (deck?.profile?.length > 3) { const P = deck.profile, off = deck.road_w / 2 + 1.25, m = P.length >> 1, [ax, an] = P[m], [bx, bn] = P[m + 1], L = Math.hypot(bx - ax, bn - an) || 1, ux = (bx - ax) / L, un = (bn - an) / L, members = [], group = [];
    for (let j = 0; j < 2; j++) { const p = person(group), x = ax - un * off + ux * (j ? .55 : -.45), n = an + ux * off + un * (j ? .55 : -.45); Object.assign(p, {x, z: -n, hx: x, hz: -n, group: members, yaw: Math.atan2(ux * (j ? -1 : 1) - un * .6, -(un * (j ? -1 : 1) + ux * .6))}); p.y = world.heightAt(x, p.z); members.push(p); play(p, j ? 'idle' : 'talk'); place(p); }
    walker({p: P, side: -off}); }

  const frustum = new THREE.Frustum(), M = new THREE.Matrix4(), ball = new THREE.Sphere(new THREE.Vector3(), 1.6), up = new THREE.Vector3(), q = new THREE.Quaternion(); let frame = 0;
  // scena na polanie (grill_scene.js): przypadkowi spacerowicze nie wchodzą w kadr
  const hush = p => { const h = world.hush; return !!h && Math.hypot(p.x - h.x, p.z - h.z) < h.r; };
  const update = dt => {
    dt = Math.max(0, dt); frame++; // pierwsza klatka potrafi mieć ujemny krok
    frustum.setFromProjectionMatrix(M.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem);
    const body = game.mode === 'foot' ? game.player.state.render.position : game.car.state.render.position, reach = game.mode === 'foot' ? 1.1 : 3.2 + Math.abs(game.car.state.speed || 0) * .35;
    for (const p of peds) {
      const c = p.c, far = Math.hypot(camera.position.x - p.x, camera.position.z - p.z), to = Math.hypot(body.x - p.x, body.z - p.z);
      if (p.down) { if (!stepDown(p, dt, far)) continue; }
      p.off = (p.dodge -= dt) > 0 ? Math.min(1, p.off + dt * (p.young ? 4.5 : 1.6)) : Math.max(0, p.off - dt * .5);
      if (p.walk) {
        const r = p.walk.p, i = Math.min(p.t | 0, r.length - 2), a = r[i], b = r[i + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, f = p.t - i, ux = (b[0] - a[0]) / L, un = (b[1] - a[1]) / L;
        if (to < reach) p.wait = .8; p.wait -= dt; const go = p.wait <= 0;
        if (go) { p.t += p.dir * p.v * dt / L; if (p.t <= 0 || p.t >= r.length - 1.001) { p.dir *= -1; p.t = Math.min(Math.max(p.t, 0), r.length - 1.002); } }
        const tx = a[0] + (b[0] - a[0]) * f - un * p.walk.side + p.dx * p.off * 1.9, tz = -(a[1] + (b[1] - a[1]) * f + ux * p.walk.side) + p.dz * p.off * 1.9, k = p.fresh ? 1 : Math.min(1, dt * (p.young && p.off > 0 ? 25 : 6));
        let d = Math.atan2(ux * p.dir, -un * p.dir) - p.yaw; d = Math.atan2(Math.sin(d), Math.cos(d)); p.yaw += d * (p.fresh ? 1 : Math.min(1, dt * 5)); p.x += (tx - p.x) * k; p.z += (tz - p.z) * k; p.fresh = false; p.y = world.heightAt(p.x, p.z); place(p);
        play(p, go || (p.off > 0 && p.off < 1) ? 'walk' : (p.k.bag ? 'idle' : 'talk'), go ? p.v / ((p.k.clips?.walk?.speed || 1.1) * p.size) : p.rate);
      } else if (!p.sit) {
        // ustępują autu i wracają na swoje miejsce
        const x = p.hx + p.dx * p.off * 1.9, z = p.hz + p.dz * p.off * 1.9, moved = Math.hypot(x - p.x, z - p.z); if (moved > 1e-4) { p.x = x; p.z = z; p.y = world.heightAt(x, z); place(p); }
        if (far < 80 && (moved > .004 || (p.t -= dt) <= 0 || c.name === 'walk')) { if (moved > .004) play(p, 'walk', 1.2); else { p.t = 3.5 + rnd() * 6; const talking = p.group.length > 1 && !p.group.some(o => o !== p && o.c.name === 'talk'); play(p, talking || (p.group.length > 1 && rnd() < .25) ? 'talk' : 'idle'); } }
      }
      const d = far; c.root.visible = d < 160 && !hush(p); if (!c.root.visible) continue;
      c.lod(d > 17); if (c.detail) for (const m of c.detail) m.visible = d < 6; const shadow = d < 19; if (c.shadow !== shadow) { c.shadow = shadow; for (const m of c.meshes) m.castShadow = shadow && !/_(eyes|brows|lashes)$/.test(m.material.name); }
      p.acc += dt; ball.center.set(p.x, p.y + .9, p.z);
      const every = d < 20 ? 1 : d < 40 ? 2 : 4; if ((d > 80 && !p.walk) || (d > 8 && !frustum.intersectsSphere(ball)) || (frame + p.tick) % every) continue;
      if (p.saved) p.head.quaternion.copy(p.saved);
      // spacerowicze blisko kamery stawiają stopy na ziemi (IK), dalej gra sam klip
      const step = Math.min(p.acc, .25), feet = p.walk && d < 15;
      p.ik?.restore();
      c.mix.update(step); p.acc = 0; c.live = 1;
      // idący stają na nawierzchni, którą widać (bruk i chodnik leżą nad gruntem), więc całe ciało idzie o tyle w górę
      if (p.walk && world.walkAt) { const up = Math.min(.3, Math.max(0, world.walkAt(p.x, p.z, p.y + .6) - world.heightAt(p.x, p.z, p.y + .6))); p.up = p.up === undefined ? up : p.up + (up - p.up) * Math.min(1, step * 12); c.root.position.y = p.y + p.up; }
      if (feet) { p.ik ??= new Locomotor(c, world, {lite: true}); if (p.ik.ok) { p.ik.capture(); if (p.stale) p.ik.release(); p.stale = false; const walking = c.name === 'walk'; p.ik.walker(step, {yaw: p.yaw, speed: walking ? p.v : 0, duty: p.k.clips?.walk?.duty, ground: (x, z) => (world.walkAt || world.heightAt)(x, z, p.y + .6)}); } }
      else p.stale = true;
      // głowa odwraca się za przechodzącym obok graczem
      let want = 0; if (to < 5.5 && p.head) { let a = Math.atan2(body.x - p.x, body.z - p.z) - p.yaw; a = Math.atan2(Math.sin(a), Math.cos(a)); if (Math.abs(a) < 2) want = Math.max(-1, Math.min(1, a)); }
      p.look += (want - p.look) * Math.min(1, dt * every * 3);
      if (p.head && Math.abs(p.look) > .01) { p.saved = (p.saved || new THREE.Quaternion()).copy(p.head.quaternion); p.head.parent.getWorldQuaternion(q).invert(); up.set(0, 1, 0).applyQuaternion(q); p.head.quaternion.premultiply(q.setFromAxisAngle(up, p.look)); } else p.saved = null;
    }
  };
  // ---------- potrącenie: lot, wstawanie, komentarz, powrót (knockdown.js)
  const pushOut = (x, z, r, y) => game.colliders?.resolveCircle ? game.colliders.resolveCircle(x, z, r, y - .1, y + .3) : {x, z};
  const env = {ground: (x, z, y) => (world.walkAt || world.heightAt)(x, z, y + .35), push: pushOut, water: (x, z) => world.waterAt?.(x, z) ?? null};
  const last = {}; const pick = pre => { const ids = (chatter?.ids(pre) || []).filter(i => i !== last[pre]); return last[pre] = ids[Math.random() * ids.length | 0]; };
  const knock = e => {
    const p = peds[e.id]; if (!p) return false;
    if (!p.down) {
      if (p.saved) { p.head.quaternion.copy(p.saved); p.saved = null; } p.look = 0; p.ik?.restore(); p.stale = true;
      const sex = WOMEN.test(p.k.name) ? 'k' : 'm', over = () => (p.head || p.c.root).getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(0, .42, 0));
      p.down = new Knockdown(p.c, {env, random: Math.random,
        home: () => ({x: p.x, z: p.z, yaw: p.yaw}),
        say: kind => chatter?.say(pick((kind === 'krzyk' ? 'o' : 'u') + sex), over, p) || 0,
        sound: (n, g, at) => snd?.play(n, {gain: g, position: [at.x, at.y + .5, at.z]})});
    }
    p.down.hit(e.vx, e.vz); return true;
  };
  const stepDown = (p, dt, far) => {
    const at = game.car.state.position, c = p.c; c.root.visible = true; c.lod(far > 30);
    if (far > 140 && p.down.phase !== 'fly') { p.down = null; } else if (p.down.update(dt, at)) return false;
    p.down = null; p.off = p.dodge = 0; c.mix.stopAllAction(); c.cur = null; c.name = ''; p.t = p.walk ? p.t : 1; play(p, p.sit ? 'sit_bench' : p.walk ? 'walk' : 'idle'); place(p); return true;
  };
  // gdzie teraz jest ciało (dla auta i gracza); w pierwszej chwili lotu już poza zderzakiem
  const people = () => peds.map((p, i) => { const q = p.down?.position || p; return {id: i, x: q.x, z: q.z, y: p.down ? q.y : p.y, r: p.young ? .28 : .3, dodge: p.young, gone: !!p.down?.flying}; }).filter(p => !p.gone);
  const yieldTo = e => { const p = peds[e.id]; if (p?.young && !p.sit) { const free = k => clear((p.hx ?? p.x) + e.dx * k * 1.9, (p.hz ?? p.z) + e.dz * k * 1.9), k = p.off > .1 || free(1) || !free(-1) ? 1 : -1; if (p.off <= .1) { p.dx = e.dx * k; p.dz = e.dz * k; } p.dodge = 2.5; return; } /* pędzącego auta bez klaksonu nikt dorosły nie zauważy na czas */ if (p && !p.sit && !p.down && (e.horn || Math.abs(e.speed) < 5) && clear((p.hx ?? p.x) + e.dx * 1.9, (p.hz ?? p.z) + e.dz * 1.9)) { p.dx = e.dx; p.dz = e.dz; p.dodge = 2.5; } };
  return {peds, update, yieldTo, knock, people, lanes: free.length};
}

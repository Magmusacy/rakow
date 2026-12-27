// Roślinność: drzewa i krzewy (3 poziomy szczegółu z przełączaniem wg odległości) oraz trawa sadzona na GPU wokół kamery
import * as THREE from 'three/webgpu';
import {uniformArray, uint, normalViewGeometry, texture, uniform, attribute, vec2, vec3, vec4, float, Fn, positionLocal, positionWorld, normalLocal, normalWorld, uv, mix, clamp, max, min, pow, dot, sin, cos, fract, floor, hash, instanceIndex, smoothstep, time, cameraPosition, normalize, length, int, ivec2, textureLoad, abs, vertexColor, mod, varying, transformNormalToView, mx_noise_float, modelWorldMatrix, step, atan, select, luminance, If, Discard, screenCoordinate, interleavedGradientNoise, instancedBufferAttribute, normalMap, frontFacing, faceDirection, bool} from 'three/tsl';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {uSun, SUN_COLOR} from './env.js';
import {TINT} from './terrain.js';
export const uWind = uniform(1);

// podmuchy wędrujące nad terenem
const gust = Fn(([p]) => { const t = time.mul(.55); return mx_noise_float(vec3(p.x.mul(.035).sub(t), p.y.mul(.035).add(t.mul(.4)), t.mul(.35))).mul(.5).add(.5); });

// próg przezroczystości rozrzucony szumem; TRAA uśrednia go w miękką krawędź listowia
const feather = (lo, hi) => mix(float(lo), float(hi), fract(interleavedGradientNoise(screenCoordinate.xy).add(floor(time.mul(60)).mul(.618034))));

// Przejścia między poziomami szczegółu: w pasie ±7,5% wokół progu oba modele są narysowane w dopełniających się punktach,
// więc jeden płynnie przenika w drugi. Odległość liczy karta w każdej klatce, niezależnie od przeliczania list.
const BAND = .075, SLACK = 9, uEye = uniform(new THREE.Vector3());
const blend = (xz, rIn, rOut, still) => { const d = varying(length(uEye.xz.sub(xz))), a = varying(rIn), b = varying(rOut), n = fract(interleavedGradientNoise(screenCoordinate.xy.add(vec2(37, 17))).add(still ? 0 : floor(time.mul(60)).mul(.618034)));
  return a.lessThan(.5).or(n.lessThan(smoothstep(a.mul(1 - BAND), a.mul(1 + BAND), d))).and(n.greaterThanEqual(smoothstep(b.mul(1 - BAND), b.mul(1 + BAND), d))); };
const lodMask = still => { const l = attribute('lod', 'vec4'); return blend(l.xy, l.z, l.w, still); };

const TINTS = {leaf_juniper: [.60, .56, .62], // jałowiec przy Podolu 10 jest na zdjęciu ciemny, brunatnozielony
  leaf_thuja: [.25, .40, .60]};               // żywotniki (i żywopłoty z nich) są gęste i ciemnozielone, atlas jest oliwkowy
const DENSE = {leaf_thuja: .2};                // niższy próg alfa = pełniejsza korona bez dodatkowych trójkątów
function leafMaterial(d, n, {wind = 1, sss = 1, cut = .42, tint, calm = 0, deep} = {}) {
  const m = new THREE.MeshSSSNodeMaterial(); m.side = THREE.DoubleSide; m.metalness = 0;
  const c0 = texture(d, uv()), vc = vertexColor(), c = calm ? vec4(mix(c0.rgb, vec3(.20, .27, .10), smoothstep(.18, .42, c0.b).mul(calm)), c0.a) : c0; // calm: przygasza białe kwiatostany
  const base = tint ? instancedTint().mul(vec3(...tint)) : instancedTint();
  m.colorNode = vec4(c.rgb.mul(mix(float(.42), float(1.12), vc.r)).mul(base), 1); m.opacityNode = c.a; m.alphaTest = cut; m.alphaTestNode = feather(cut * .75, .92);
  m.roughnessNode = float(.62); { const t = n ? texture(n, uv()).xyz.mul(2).sub(1) : vec3(0, 0, 1); m.normalNode = normalize(normalViewGeometry.add(vec3(t.x.mul(.85), t.y.mul(.85), 0))); m.aoNode = mix(float(.55), float(1), smoothstep(.25, .8, vc.r)); } // normalne koron wygięte sferycznie: bez odwracania na tylnych ściankach
  m.thicknessColorNode = c.rgb.mul(vec3(...(deep ? tint : [1, 1, 1]))).mul(vec3(1.25, 1.35, .42)).mul(vc.r.mul(.7).add(.3)); m.thicknessDistortionNode = uniform(.25); m.thicknessAmbientNode = uniform(.0); m.thicknessAttenuationNode = uniform(.55 * sss); m.thicknessPowerNode = uniform(3.5); m.thicknessScaleNode = uniform(1.0);
  m.positionNode = swayed(wind, vc); m.maskNode = seeThrough().and(lodMask()); m.maskShadowNode = lodMask(true);
  return m;
}
// kołysanie: pień słabo, końcówki mocniej, liście drżą
const swayed = (k, vc) => Fn(() => { const p = positionLocal.toVar(), w = positionWorld.xz, g = gust(w).mul(uWind).mul(k), ph = vc.b.mul(6.283); const a = vc.g; const s = sin(time.mul(1.25).add(w.x.mul(.21)).add(p.y.mul(.18))); p.x.addAssign(g.mul(a).mul(a).mul(s.mul(.16).add(.12))); p.z.addAssign(g.mul(a).mul(a).mul(sin(time.mul(1.05).add(w.y.mul(.19))).mul(.13))); p.addAssign(vec3(sin(time.mul(5.1).add(ph)), sin(time.mul(6.3).add(ph.mul(1.7))), sin(time.mul(4.4).add(ph.mul(2.3)))).mul(g.mul(a).mul(.022))); return p; })();
const instancedTint = () => { const r = hash(floor(positionWorld.xz.mul(.13)).dot(vec2(7.1, 157.3)).add(50000)); return mix(vec3(.86, .92, .80), vec3(1.10, 1.03, .92), r); };

// liście tuż przy kamerze i na linii kamera-gracz znikają w rozsianych punktach, żeby nie zasłaniały widoku
export const uBody = uniform(new THREE.Vector4(0, -999, 0, 0));
const seeThrough = () => Fn(() => { const a = cameraPosition, ab = uBody.xyz.sub(a), ap = positionWorld.sub(a), k = clamp(ap.dot(ab).div(max(ab.dot(ab), .01)), 0, .92), d = length(ap.sub(ab.mul(k))), keep = smoothstep(.55, 1.5, d); return keep.greaterThan(fract(interleavedGradientNoise(screenCoordinate.xy).add(floor(time.mul(60)).mul(.618034))).mul(.98).add(.01)).or(uBody.w.lessThan(.5)); })();

// rośliny obszaru północnego dołożone do tych samych zestawów; stare, które weszłyby na nowe drogi i place, wypadają
async function withNorth(world, list, old, ob) {
  const get = f => fetch(world + 'north/' + f).then(r => (r.ok ? r : null)).catch(() => null);
  const [meta, nj, nb] = await Promise.all([get('meta.json').then(r => r?.json()), get(list + '.json').then(r => r?.json()), get(list + '.bin').then(r => r?.arrayBuffer())]);
  if (!meta || !nj) return [old, ob];
  const [x0, n0, x1, n1] = meta.rect, add = new Float32Array(nb), inPoly = (p, x, n) => p.reduce((c, a, i) => { const b = p[(i + 1) % p.length]; return (a[1] > n) !== (b[1] > n) && x < a[0] + (n - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) ? !c : c; }, false);
  // polana z grillem (grill_scene.js): prześwit od stołu do auta przy wale
  const glade = (x, n) => { const t = Math.max(-.35, Math.min(1.15, ((x - 97) * 17 + (n + 76) * -6.4) / 330)); return Math.hypot(x - 97 - 17 * t, n + 76 + 6.4 * t) < 7.5; };
  const gone = (x, n) => glade(x, n) || (x >= x0 && x <= x1 && n >= n0 && n <= n1) || (x > x0 && n > 860 && meta.clearOld.some(p => inPoly(p, x, n)));
  const keys = new Map();
  for (const [vj, data, filter] of [[old, ob, true], [nj, add, false]]) for (const e of vj.species) {
    const k = e.species + ' ' + e.variant, to = keys.get(k) ?? keys.set(k, {species: e.species, variant: e.variant, rows: []}).get(k);
    for (let i = e.offset; i < e.offset + e.count; i++) if (!filter || !gone(data[i * 5], data[i * 5 + 1])) to.rows.push(data.subarray(i * 5, i * 5 + 5));
  }
  const all = [...keys.values()], out = new Float32Array(all.reduce((n, e) => n + e.rows.length, 0) * 5); let offset = 0;
  const species = all.map(e => { const count = e.rows.length, entry = {species: e.species, variant: e.variant, offset, count}; e.rows.forEach(r => out.set(r, 5 * offset++)); return entry; }).filter(e => e.count);
  return [{...old, species}, out];
}

export class Vegetation {
  constructor(q) { this.q = q; this.group = new THREE.Group(); this.sets = []; this.last = new THREE.Vector3(1e9, 0, 0); this.M = new THREE.Matrix4(); this.Q = new THREE.Quaternion(); this.P = new THREE.Vector3(); this.S = new THREE.Vector3(); this.Y = new THREE.Vector3(0, 1, 0); }
  async load(base, world, mats, list = 'veg') {
    const dir = base + 'veg/', man = await (await fetch(dir + 'manifest.json')).json(), old = await (await fetch(world + list + '.json')).json(), ob = new Float32Array(await (await fetch(world + list + '.bin')).arrayBuffer());
    const [vj, vb] = await withNorth(world, list, old, ob);
    const loader = new GLTFLoader(), tl = new THREE.TextureLoader(), atl = new Map(), all = [];
    const tex = (f, srgb) => { if (!atl.has(f)) { const t = new THREE.Texture(); t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.flipY = false; t.anisotropy = 4; t.wrapS = t.wrapT = THREE.RepeatWrapping; all.push(fetch(dir + f).then(r => { if (!r.ok) throw Error(f); return r.blob(); }).then(b => createImageBitmap(b, {premultiplyAlpha: 'none', colorSpaceConversion: 'none'})).then(i => { t.image = i; t.needsUpdate = true; })); atl.set(f, t); } return atl.get(f); };
    const species = man.species; this.man = man;
    await Promise.all(vj.species.map(async e => {
      const sp = species[e.species]; if (!sp) { console.warn('brak gatunku', e.species); return; }
      const vs = sp.variants, keys = Object.keys(vs), v = vs[e.variant] || vs[keys[(+e.variant || 0) % keys.length]], g = await loader.loadAsync(dir + (v.file || sp.file)), data = vb.subarray(e.offset * 5, (e.offset + e.count) * 5);
      const set = {name: e.species, data, n: e.count, h: v.height || sp.height, lods: [], tree: sp.kind === 'tree' || v.height > 3};
      const parts = node => { const r = []; g.scene.updateMatrixWorld(true); const o = g.scene.getObjectByName(node); o?.traverse(m => { if (!m.isMesh) return; const geo = m.geometry.clone().applyMatrix4(m.matrixWorld); const nm = m.material.name.split('.')[0]; let mat;
        const mi = man.materials[nm]; if (mi?.alphaTest) { mat = atl['M' + nm] ??= leafMaterial(tex(mi.albedo, true), mi.normal ? tex(mi.normal, false) : null, {wind: set.tree ? 1 : 1.6, cut: DENSE[nm] ?? mi.alphaTest, tint: TINTS[nm], deep: nm in DENSE, calm: nm === 'leaf_robinia' ? .8 : nm === 'leaf_lilac' ? .45 : 0}); } else mat = this.bark(mats, nm, mi, tex);
        r.push([geo, mat]); }); return r; };
      const nodes = [v.lod0, v.lod1].filter(Boolean);
      nodes.slice(0, 2).forEach((nn, l) => set.lods.push(this.instanced(parts(nn), Math.min(e.count, l ? (set.tree ? 2600 : 3000) : (set.tree ? 260 : 1800)), (l < 1 && set.h >= 1.5) || set.tree)));
      if (v.impostor || sp.impostor) set.imp = this.impostor(v.impostor || sp.impostor, tex, e.count, TINTS['leaf_' + e.species], DENSE['leaf_' + e.species]);
      this.sets.push(set);
    }));
    await Promise.all(all); this.ready = true;
  }
  bark(mats, nm, mi, tex) { const k = 'bark:' + nm; if (mats.cache.has(k)) return mats.cache.get(k); const name = mats.lib[nm] ? nm : 'bark'; let m; const vc = vertexColor(); if (mats.lib[nm]) { m = mats.make(name, false); m.colorNode = vec4(m.colorNode.rgb.mul(vc.r.mul(.7).add(.3)), 1); } else { m = new THREE.MeshStandardNodeMaterial({roughness: .9}); const u = uv().div(mi?.size || 1); m.colorNode = vec4(mi ? texture(tex(mi.albedo, true), u).rgb.mul(vc.r.mul(.7).add(.3)) : vec3(.1, .08, .06), 1); } m.positionNode = swayed(1, vc); m.maskNode = seeThrough().and(lodMask()); m.maskShadowNode = lodMask(true); mats.cache.set(k, m); return m; }
  instanced(parts, cap, shadow) { return parts.map(([g, m]) => { const im = new THREE.InstancedMesh(g, m, cap); g.setAttribute('lod', new THREE.InstancedBufferAttribute(new Float32Array(cap * 4), 4).setUsage(THREE.DynamicDrawUsage)); im.count = 0; im.frustumCulled = false; im.castShadow = shadow; im.receiveShadow = true; im.instanceMatrix.setUsage(THREE.DynamicDrawUsage); im.matrixAutoUpdate = false; this.group.add(im); return im; }); }
  impostor(I, tex, count, tint = [1, 1, 1], cut) {
    // billboard z 8 ujęć; wybór klatki wg azymutu patrzenia, normalne z atlasu
    const d = tex(I.file || I.albedo, true), nT = tex(I.normal, false), F = I.frames || 8, W = I.frameWidth, H = I.frameHeight, y0 = I.centerY - I.frameHeight / 2;
    const g = new THREE.PlaneGeometry(1, 1); g.translate(0, .5, 0); const buf = new THREE.InstancedBufferAttribute(new Float32Array(count * 4), 4), buf2 = new THREE.InstancedBufferAttribute(new Float32Array(count), 1); buf.setUsage(THREE.DynamicDrawUsage); buf2.setUsage(THREE.DynamicDrawUsage);
    const A = instancedBufferAttribute(buf, 'vec4'), R = instancedBufferAttribute(buf2, 'float'), m = new THREE.MeshStandardNodeMaterial({roughness: .85, side: THREE.DoubleSide});
    const to = cameraPosition.xz.sub(A.xz), dir = normalize(to), right = vec3(dir.y, 0, dir.x.negate());
    m.positionNode = vec3(A.x, A.y, A.z).add(right.mul(positionLocal.x.mul(W).mul(A.w))).add(vec3(0, positionLocal.y.mul(H).add(y0).mul(A.w), 0));
    const ang = atan(dir.x, dir.y).sub(R).div(Math.PI * 2).add(2), fr = varying(floor(fract(ang).mul(F).add(.5)).mod(F)), vDir = varying(dir);
    const u = vec2(uv().x.add(fr.round()).div(F), float(1).sub(uv().y)), c = texture(d, u), n = texture(nT, u).xyz.mul(2).sub(1);
    m.colorNode = vec4(c.rgb.mul(vec3(...tint)).mul(mix(vec3(.88, .93, .82), vec3(1.08, 1.02, .93), hash(A.x.mul(13.7).add(A.z).add(50000)))), 1); m.opacityNode = c.a; const rIn = uniform(0), rOut = uniform(1e9); m.maskNode = blend(A.xz, rIn, rOut); m.alphaTest = cut ?? .35; m.alphaTestNode = feather(cut ?? .35, .95);
    const N = normalize(vec3(vDir.y.mul(n.x).add(vDir.x.mul(n.z)), n.y, vDir.x.negate().mul(n.x).add(vDir.y.mul(n.z)))); m.normalNode = transformNormalToView(N);
    // prześwit pod słońce
    const V = normalize(vec3(vDir.x, 0, vDir.y)); m.emissiveNode = c.rgb.mul(vec3(...(cut ? tint : [1, 1, 1]))).mul(vec3(1.3, 1.25, .5)).mul(vec3(SUN_COLOR.r, SUN_COLOR.g, SUN_COLOR.b)).mul(pow(max(dot(V.negate(), uSun), 0), 3).mul(.55));
    const mesh = new THREE.InstancedMesh(g, m, count); for (let i = 0; i < count; i++) mesh.setMatrixAt(i, new THREE.Matrix4()); mesh.count = 0; mesh.frustumCulled = false; mesh.castShadow = false; mesh.receiveShadow = false; this.group.add(mesh); return {mesh, buf, buf2, rIn, rOut};
  }
  update(cam, force) {
    const p = cam.position; uEye.value.copy(p); if (!this.ready) return; const {M, Q, P, S, Y} = this, L = this.q.veg, jump = force || p.distanceToSquared(this.last) > 900;
    // gatunki przeliczane po kolei, najwyżej ok. 1 ms na klatkę; po przeskoku kamery wszystkie naraz
    if (jump || (!this.todo?.length && p.distanceToSquared(this.last) >= 9)) { this.last.copy(p); this.todo = this.sets.slice(); }
    if (!this.todo?.length) return; const t0 = performance.now();
    while (this.todo.length && (jump || performance.now() - t0 < 1)) { const s = this.todo.pop();
      const r0 = s.tree ? 34 * L : 13 * L, r1 = s.tree ? 120 * L : 70 * L, max = s.tree ? 1e9 : 260 * L, two = s.lods.length > 1, near = r => r * (1 + BAND) + SLACK, far = r => r * (1 - BAND) - SLACK;
      // zakresy [od, do) poziomów; 0 = bez przejścia z bliska
      const R = two ? [[0, r0], [r0, s.imp ? r1 : max]] : [], ri = two ? r1 : 0, N = [0, 0], cap = s.lods.map(l => l[0]?.instanceMatrix.count ?? 0); let c = 0;
      for (let i = 0; i < s.n; i++) {
        const o = i * 5, x = s.data[o], z = -s.data[o + 1], dx = x - p.x, dz = z - p.z, d = Math.sqrt(dx * dx + dz * dz); if (d > near(max)) continue;
        const y = s.data[o + 2], sc = s.data[o + 3], rot = s.data[o + 4]; let made = false;
        for (let l = 0; l < R.length; l++) { const [a, b] = R[l]; if (d > near(b) || (a && d < far(a)) || N[l] >= cap[l]) continue;
          if (!made) { M.compose(P.set(x, y, z), Q.setFromAxisAngle(Y, rot), S.setScalar(sc)); made = true; }
          const k = N[l]++; for (const im of s.lods[l]) { M.toArray(im.instanceMatrix.array, k * 16); const q = im.geometry.attributes.lod.array, j = k * 4; q[j] = x; q[j + 1] = z; q[j + 2] = a; q[j + 3] = b; } }
        if (s.imp && (!ri || d > far(ri))) { const ia = s.imp.buf.array, j = c * 4; ia[j] = x; ia[j + 1] = y; ia[j + 2] = z; ia[j + 3] = sc; s.imp.buf2.array[c++] = rot; }
      }
      s.lods.forEach((ims, l) => ims.forEach(im => { im.count = N[l]; im.visible = im.count > 0; im.instanceMatrix.needsUpdate = im.geometry.attributes.lod.needsUpdate = true; }));
      if (s.imp) { s.imp.rIn.value = ri; s.imp.rOut.value = max; }
      if (s.imp) { s.imp.mesh.count = c; s.imp.mesh.visible = c > 0; s.imp.buf.needsUpdate = s.imp.buf2.needsUpdate = true; }
    }
  }
}

// ---------- trawa
function bladeGeometry(blades, seg, spread, seed) {
  let s = seed; const R = () => (s = (s * 16807) % 2147483647) / 2147483647, p = [], a = [], ix = [];
  for (let b = 0; b < blades; b++) { const an = R() * 6.283, r = Math.sqrt(R()) * spread, x = Math.cos(an) * r, z = Math.sin(an) * r, f = R() * 6.283, h = .55 + R() * .75, bend = .25 + R() * .7, rnd = R(), i0 = p.length / 3;
    for (let k = 0; k <= seg; k++) { const t = k / seg; if (k === seg) { p.push(x, t, z); a.push(f, h, bend, rnd); } else for (const e of [-1, 1]) { p.push(x, t, z); a.push(f, h * e, bend, rnd); } }
    for (let k = 0; k < seg - 1; k++) { const i = i0 + k * 2; ix.push(i, i + 1, i + 2, i + 2, i + 1, i + 3); } const i = i0 + (seg - 1) * 2; ix.push(i, i + 1, i + 2); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('blade', new THREE.Float32BufferAttribute(a, 4)); g.setIndex(ix); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e6); return g;
}
const within = (p, a) => step(a.x0, p.x).mul(step(p.x, a.x0 + a.w)).mul(step(a.z0, p.y)).mul(step(p.y, a.z0 + a.h));
export class Grass {
  constructor(terrain, q) {
    this.group = new THREE.Group(); this.eye = uniform(new THREE.Vector3()); this.push = uniform(new THREE.Vector4(0, -99, 0, 1));
    this.area = terrain.area; this.skip = terrain.north?.area ?? null; // obszar północny ma własną trawę
    const ring = [[.14, 12, 0, 12, 3, .15], [.30, 40, 10, 12, 2, .30], [.75, 110, 34, 14, 1, .7]];
    ring.forEach(([cell, r1, r0, blades, seg, spread], i) => { cell /= Math.sqrt(q.grass); this.group.add(this.ring(terrain, cell, r0, r1, bladeGeometry(blades, seg, spread, 77 + i), i)); });
  }
  ring(T, cell, r0, r1, geo, lvl) {
    // kafle K x K komórek na stałej siatce świata; update() wpisuje tylko te w kadrze i w zasięgu pierścienia
    const K = 24, MAX = 256, tiles = Array.from({length: MAX}, () => new THREE.Vector4()), uT = uniformArray(tiles, 'vec4');
    const m = new THREE.MeshSSSNodeMaterial(); m.side = THREE.DoubleSide; const B = attribute('blade', 'vec4');
    const {x0, z0, w: aw, h: ah} = T.area, corner = vec2(x0, z0), ht = T.heightTex, hAt = Fn(([xz]) => { const g = clamp(xz.sub(corner), vec2(0), vec2(aw - .01, ah - .01)), i = floor(g), f = g.sub(i), I = ivec2(i); const a = textureLoad(ht, I).r, b = textureLoad(ht, I.add(ivec2(1, 0))).r, c = textureLoad(ht, I.add(ivec2(0, 1))).r, d = textureLoad(ht, I.add(ivec2(1, 1))).r; return mix(mix(a, b, f.x), mix(c, d, f.x), f.y); });
    const info = Fn(() => {
      const id = int(instanceIndex), loc = id.mod(K * K), c = uT.element(id.div(K * K)).xy.add(vec2(float(loc.mod(K)), float(loc.div(K)))).toVar();
      const key = uint(c.x.add(32768)).add(uint(c.y.add(32768)).mul(uint(65536))), h1 = hash(key), h2 = hash(key.add(uint(77777)));
      return vec4(c.add(vec2(h1, h2)).mul(cell), h1, h2); })().toVar();
    const xz = info.xy, uvw = xz.sub(corner).div(vec2(aw, ah)), dry = texture(T.s1, uvw).level(0).b, dens = clamp(texture(T.s2, uvw).level(0).b.add(dry.mul(.42)), 0, 1), dist = length(xz.sub(this.eye.xz));
    const clump = mx_noise_float(xz.mul(.55)).mul(.5).add(.5), big = mx_noise_float(xz.mul(.09)).mul(.5).add(.5);
    const show = step(info.z.mul(.9).add(.05), dens.mul(2.6).add(.04)).mul(smoothstep(r1, r1 * .82, dist)).mul(r0 ? smoothstep(r0 * .82, r0, dist) : float(1)).mul(within(xz, T.area)).mul(T.north ? float(1).sub(within(xz, T.north.area)) : float(1));
    const tall = mix(float(.055), float(.46), smoothstep(.42, 1, dens)).mul(clump.mul(.8).add(.55)).mul(big.mul(.5).add(.75)).mul(info.w.mul(.5).add(.75));
    const t = positionLocal.y;
    m.positionNode = Fn(() => {
      const y0 = hAt(xz), a = B.x.add(info.w.mul(6.283)), H = tall.mul(abs(B.y)).mul(show), side = B.y.sign(), wd = max(float([.0038, .007, .02][lvl]), dist.mul(.00085)).mul(mix(float(1), float(1.25), dens)).mul(float(1).sub(t.mul(t).mul(.92)));
      const fx = cos(a), fz = sin(a), g = gust(xz).mul(uWind), lean = B.z.mul(t).mul(t).mul(.75).add(g.mul(t).mul(t).mul(.55)), fl = sin(time.mul(3.7).add(B.w.mul(6.28)).add(xz.x)).mul(g).mul(t).mul(.06);
      const p = vec3(xz.x.add(positionLocal.x).add(fx.mul(lean.add(fl)).mul(H)).add(g.mul(t).mul(H).mul(.35)).sub(fz.mul(wd).mul(side)), y0.add(H.mul(t).mul(float(1).sub(lean.mul(.28)))).sub(.012), xz.y.add(positionLocal.z).add(fz.mul(lean.add(fl)).mul(H)).add(fx.mul(wd).mul(side))).toVar();
      const away = p.xz.sub(this.push.xz), pd = length(away), k = smoothstep(this.push.w, this.push.w.mul(.35), pd).mul(t); p.xz.addAssign(away.div(max(pd, .01)).mul(k).mul(.22)); p.y.subAssign(k.mul(H).mul(.65)); return p; })();
    // kolor podłoża w miejscu kępy: nasada źdźbła zlewa się z ziemią, czubek ma własną barwę
    const W0 = texture(T.s0, uvw).level(1).rgb, W1 = texture(T.s1, uvw).level(1).rgb, W2 = texture(T.s2, uvw).level(1).rgb, ws = [W0.r, W0.g, W0.b, W1.r, W1.g, W1.b, W2.r, W2.g], sum = ws.reduce((x, y) => x.add(y), float(0)), base0 = clamp(float(1).sub(sum), 0, 1);
    const macro = clamp(texture(T.orto, uvw).level(1).rgb.div(vec3(.105, .115, .075)), .45, 2.1), soil = ws.reduce((x, w, i) => x.add(vec3(...TINT[i + 1]).mul(w)), vec3(...TINT[0]).mul(base0)).div(sum.add(base0)).mul(mix(vec3(1), macro, .38));
    const r = varying(B.w), vt = varying(t), vd = varying(clamp(W1.b.mul(1.1).add(info.w.mul(.32)).sub(.12), 0, 1)), vb = varying(big), vs = varying(soil);
    const green = mix(vec3(.062, .098, .020), vec3(.125, .175, .040), r), straw = mix(vec3(.25, .205, .110), vec3(.38, .32, .18), r);
    const tip = mix(green, straw, clamp(vd.add(smoothstep(.9, .98, r).mul(.3)), 0, 1)).mul(vb.mul(.25).add(.87));
    const short = varying(smoothstep(.26, .07, tall)); // krótka trawa: barwa bliżej podłoża i jaśniejsza, bo AO przyciemnia cienkie źdźbła
    const col = mix(vs.mul(mix(float(.9), float(1.5), short)), mix(vs.mul(mix(float(1.25), float(1.7), short)), tip, mix(float(.62), float(.4), short)), smoothstep(.0, .75, vt));
    m.colorNode = vec4(col, 1); m.roughness = .85; m.specularIntensity = .35; m.normalNode = transformNormalToView(normalize(vec3(cos(varying(B.x)).mul(.28), 1, sin(varying(B.x)).mul(.28)).add(uSun.mul(vec3(.55, 0, .55)))));
    m.thicknessColorNode = col.mul(mix(vec3(1.15, 1.45, .6), vec3(1.5, 1.45, .6), vd)); m.thicknessDistortionNode = uniform(.3); m.thicknessAmbientNode = uniform(0); m.thicknessAttenuationNode = uniform(.65); m.thicknessPowerNode = uniform(3); m.thicknessScaleNode = uniform(.8);
    const mesh = new THREE.Mesh(geo, m); mesh.count = 0; mesh.userData = {K, MAX, tiles, uT, cell, r0, r1}; mesh.frustumCulled = false; mesh.castShadow = false; mesh.receiveShadow = true; mesh.matrixAutoUpdate = false; return mesh;
  }
  update(cam, body, r, camera) {
    this.eye.value.copy(cam); this.push.value.set(body.x, body.y, body.z, r);
    if (camera) F.setFromProjectionMatrix(PV.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem);
    for (const m of this.group.children) {
      const {K, MAX, tiles, cell, r0, r1} = m.userData, s = K * cell, i0 = Math.floor((cam.x - r1) / s), i1 = Math.floor((cam.x + r1) / s), k0 = Math.floor((cam.z - r1) / s), k1 = Math.floor((cam.z + r1) / s); let n = 0;
      for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) {
        const x = i * s, z = k * s, a = this.area, b = this.skip; if (x > a.x0 + a.w || x + s < a.x0 || z > a.z0 + a.h || z + s < a.z0 || (b && x >= b.x0 && x + s <= b.x0 + b.w && z >= b.z0 && z + s <= b.z0 + b.h)) continue; const dx = Math.max(x - cam.x, 0, cam.x - x - s), dz = Math.max(z - cam.z, 0, cam.z - z - s); if (dx * dx + dz * dz > r1 * r1) continue;
        const fx = Math.max(Math.abs(x - cam.x), Math.abs(x + s - cam.x)), fz = Math.max(Math.abs(z - cam.z), Math.abs(z + s - cam.z)); if (r0 && fx * fx + fz * fz < r0 * r0 * .67) continue;
        BX.min.set(x - .7, cam.y - 40, z - .7); BX.max.set(x + s + .7, cam.y + 25, z + s + .7); if (camera && !F.intersectsBox(BX)) continue;
        if (n < MAX) tiles[n++].set(i * K, k * K, 0, 0);
      }
      m.count = n * K * K; m.visible = n > 0;
    }
  }
}
const F = new THREE.Frustum(), PV = new THREE.Matrix4(), BX = new THREE.Box3();

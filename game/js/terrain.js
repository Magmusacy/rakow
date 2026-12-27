// Teren: rzeczywisty NMT 1 m z LiDAR-u, kafle LOD, wielowarstwowa ziemia + kolor makro z ortofotomapy
import * as THREE from 'three/webgpu';
import {texture, uniform, vec2, vec3, vec4, float, positionWorld, positionLocal, Fn, If, mix, clamp, max, dFdx, dFdy, dot, normalize, transformNormalToView, mx_noise_float, smoothstep, length, cameraPosition, pow, int, ivec2, textureLoad, floor, fract, mat3, luminance} from 'three/tsl';
export const HALF = 900, N = 1801;
const SIZE = [2.6, 3, 3, 3, 2.6, 4, 2.4, 2, 3];
// docelowe średnie albedo (liniowe) warstw
export const TINT = [[.072, .100, .030], [.215, .165, .112], [.36, .315, .24], [.42, .355, .25], [.088, .070, .040], [.155, .118, .076], [.30, .25, .125], [.31, .29, .25], [.085, .070, .046]];
const LAYERS = ['g_grass', 'g_dirt', 'g_track', 'g_sand', 'g_forest', 'g_field', 'g_grass_dry', 'g_gravel', 'g_mud'];

const bitmap = async (url, o = {}) => createImageBitmap(await (await fetch(url)).blob(), {colorSpaceConversion: 'none', premultiplyAlpha: 'none', ...o});
async function layerArray(base, suffix, px, srgb, aniso) {
  const data = new Uint8Array(px * px * 4 * LAYERS.length), c = new OffscreenCanvas(px, px), g = c.getContext('2d', {willReadFrequently: true}), mean = [];
  const maps = await Promise.all(LAYERS.map(l => bitmap(`${base}tex/${l}${suffix}`)));
  maps.forEach((b, i) => { g.drawImage(b, 0, 0, px, px); const d = g.getImageData(0, 0, px, px).data; data.set(d, px * px * 4 * i); let r = 0, gg = 0, bb = 0, n = 0; for (let k = 0; k < d.length; k += 404) { r += (d[k] / 255) ** 2.2; gg += (d[k + 1] / 255) ** 2.2; bb += (d[k + 2] / 255) ** 2.2; n++; } mean.push([r / n, gg / n, bb / n]); });
  const t = new THREE.DataArrayTexture(data, px, px, LAYERS.length); t.format = THREE.RGBAFormat; t.type = THREE.UnsignedByteType; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.anisotropy = aniso; t.needsUpdate = true; t.mean = mean; t.lum = mean.map(m => .2126 * m[0] + .7152 * m[1] + .0722 * m[2]); return t;
}
const tex = async (url, srgb, aniso = 1) => { const t = new THREE.Texture(await bitmap(url, {full: true})); t.flipY = false; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = aniso; t.needsUpdate = true; return t; };

const shrink = (t, px) => { const c = new OffscreenCanvas(px, Math.round(px * t.image.height / t.image.width)); c.getContext('2d').drawImage(t.image, 0, 0, c.width, c.height); t.image.close?.(); t.image = c; t.needsUpdate = true; };
// wyzeruj kanał B (trawa) w podanych pikselach tekstury maski
function clearBlue(t, list) {
  const src = t.image, c = new OffscreenCanvas(src.width, src.height), g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(src, 0, 0);
  const W = src.width, xs = list.map(i => i % W), ys = list.map(i => i / W | 0), x = Math.min(...xs), y = Math.min(...ys), d = g.getImageData(x, y, Math.max(...xs) - x + 1, Math.max(...ys) - y + 1);
  for (const i of list) d.data[(((i / W | 0) - y) * d.width + (i % W) - x) * 4 + 2] = 0;
  g.putImageData(d, x, y); t.image = c; t.needsUpdate = true;
}

export class Terrain {
  // area: siatka 1 m w układzie three; druga instancja (this.north) to obszar północny z Orlenem i Kraztransem
  constructor(area = {x0: -HALF, z0: -HALF, w: 2 * HALF, h: 2 * HALF}) { this.group = new THREE.Group(); this.chunks = []; this.area = area; this.north = null; }
  covers(x, z) { const a = this.area; return x >= a.x0 && x <= a.x0 + a.w && z >= a.z0 && z <= a.z0 + a.h; }
  async load(base, world, q) {
    const u16 = async f => new Uint16Array(await (await fetch(world + f)).arrayBuffer());
    const [H, F, s0, s1, s2, orto, ortoFar, dA, nA, surf] = await Promise.all([u16('height.bin'), u16('far.bin'), tex(world + 'splat0.png', false, 4), tex(world + 'splat1.png', false, 4), tex(world + 'splat2.png', false, 4),
      tex(world + 'orto.jpg', true, 4), tex(world + 'orto_far.jpg', true, 4), layerArray(base, '_d.jpg', q.ground, true, q.aniso), layerArray(base, '_n.webp', q.ground, false, q.aniso), bitmap(world + 'surface.png', {full: true})]);
    this.h = new Float32Array(N * N); for (let i = 0; i < N * N; i++) this.h[i] = H[i] / 1000 - 10;
    const meta = await fetch(world + 'north/meta.json').then(r => (r.ok ? r.json() : null)).catch(() => null);
    // nowa droga zaczyna się jeszcze w starym kwadracie: kilka poprawek wysokości, typu podłoża i trawy
    for (const [i, v] of meta?.patch ?? []) this.h[i] = v / 1000 - 10;
    // Płytki wykop obok szopy na Podolu (blender/podole10.py, shed).
    for (const [x, z, depth] of [[7,41,.12],[7,40,.21],[8,39,.23],[8,38,.20],[9,37,.13]]) {
      this.h[(900 + z) * N + 900 + x] -= depth;
    }
    this.far = new Float32Array(801 * 801); for (let i = 0; i < this.far.length; i++) this.far[i] = F[i] / 100 - 100;
    const sc = new OffscreenCanvas(1800, 1800), sg = sc.getContext('2d', {willReadFrequently: true}); sg.drawImage(surf, 0, 0); const sd = sg.getImageData(0, 0, 1800, 1800).data; this.surf = new Uint8Array(1800 * 1800); for (let i = 0; i < this.surf.length; i++) this.surf[i] = sd[i * 4];
    for (const [i, v] of meta?.surfPatch ?? []) this.surf[i] = v;
    Object.assign(this, {s0, s1, s2, orto, ortoFar});
    if (meta?.grassPatch.length) for (const t of [s1, s2]) clearBlue(t, meta.grassPatch);
    if (q.tex) for (const [t, px] of [[s0, 1200], [s1, 1200], [s2, 1800], [orto, q.orto], [ortoFar, q.orto]]) shrink(t, px);
    this.textures();
    this.material = this.makeMaterial(dA, nA); this.build();
    if (meta) { this.north = await new Terrain().loadNorth(world + 'north/', meta, dA, nA); this.group.add(this.north.group); }
    this.buildFar(); return this;
  }
  async loadNorth(dir, meta, dA, nA) {
    const [x0, n0, x1, n1] = meta.rect; this.area = {x0, z0: -n1, w: x1 - x0, h: n1 - n0}; this.meta = meta;
    const [H, s0, s1, s2, orto, surf] = await Promise.all([fetch(dir + 'height.bin').then(r => r.arrayBuffer()).then(b => new Uint16Array(b)), tex(dir + 'splat0.png', false, 4), tex(dir + 'splat1.png', false, 4), tex(dir + 'splat2.png', false, 4), tex(dir + 'orto.jpg', true, 4), bitmap(dir + 'surface.png', {full: true})]);
    this.h = new Float32Array(H.length); for (let i = 0; i < H.length; i++) this.h[i] = H[i] / 1000 - 10;
    const {w, h} = this.area, c = new OffscreenCanvas(w, h), g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(surf, 0, 0); const d = g.getImageData(0, 0, w, h).data; this.surf = new Uint8Array(w * h); for (let i = 0; i < w * h; i++) this.surf[i] = d[i * 4];
    Object.assign(this, {s0, s1, s2, orto}); this.textures(); this.material = this.makeMaterial(dA, nA); this.build(); return this;
  }
  textures() {
    const nx = this.area.w + 1, ny = this.area.h + 1, h = this.h;
    this.heightTex = new THREE.DataTexture(h, nx, ny, THREE.RedFormat, THREE.FloatType); this.heightTex.minFilter = this.heightTex.magFilter = THREE.NearestFilter; this.heightTex.needsUpdate = true;
    const nd = new Uint8Array(nx * ny * 4);
    // na brzegu siatki różnica jednostronna: bez tego na styku obszarów widać linię w oświetleniu
    for (let r = 0; r < ny; r++) for (let c = 0; c < nx; c++) { const i = r * nx + c, l = c ? i - 1 : i, R = c < nx - 1 ? i + 1 : i, u = r ? i - nx : i, d = r < ny - 1 ? i + nx : i; let x = (h[l] - h[R]) / (R - l), z = (h[u] - h[d]) / ((d - u) / nx), k = 1 / Math.hypot(x, 1, z); nd[i * 4] = x * k * 127.5 + 128; nd[i * 4 + 1] = k * 255; nd[i * 4 + 2] = z * k * 127.5 + 128; nd[i * 4 + 3] = 255; }
    const nt = this.normalTex = new THREE.DataTexture(nd, nx, ny); nt.magFilter = THREE.LinearFilter; nt.minFilter = THREE.LinearMipmapLinearFilter; nt.generateMipmaps = true; nt.anisotropy = 4; nt.needsUpdate = true;
  }
  heightAt(x, z) {
    const g = this.covers(x, z) ? this : this.north?.covers(x, z) ? this.north : null; if (!g) return this.farAt(x, z);
    const {x0, z0, w, h: rows} = g.area, nx = w + 1; let fx = x - x0, fz = z - z0;
    const c = Math.min(fx | 0, w - 1), r = Math.min(fz | 0, rows - 1); fx -= c; fz -= r; const h = g.h, i = r * nx + c, a = h[i], b = h[i + 1], d = h[i + nx], e = h[i + nx + 1];
    return fx + fz < 1 ? a + (b - a) * fx + (d - a) * fz : e + (d - e) * (1 - fx) + (b - e) * (1 - fz);      // ta sama przekątna co siatka
  }
  farAt(x, z) { const fx = Math.min(Math.max((x + 4000) / 10, 0), 799.99), fz = Math.min(Math.max((z + 4000) / 10, 0), 799.99), c = fx | 0, r = fz | 0, u = fx - c, v = fz - r, F = this.far, i = r * 801 + c; return (F[i] * (1 - u) + F[i + 1] * u) * (1 - v) + (F[i + 801] * (1 - u) + F[i + 802] * u) * v; }
  surfaceAt(x, z) {
    for (const g of [this, this.north]) { if (!g) continue; const {x0, z0, w, h} = g.area, c = Math.floor(x - x0), r = Math.floor(z - z0); if (c >= 0 && r >= 0 && c < w && r < h) return g.surf[r * w + c]; }
    return 0;
  }
  makeMaterial(dA, nA) {
    const m = new THREE.MeshStandardNodeMaterial(); m.metalness = 0;
    const {x0, z0, w: aw, h: ah} = this.area, P = positionWorld, uvW = P.xz.sub(vec2(x0, z0)).div(vec2(aw, ah)), uvN = P.xz.sub(vec2(x0 - .5, z0 - .5)).div(vec2(aw + 1, ah + 1));
    // zwraca mat3: [kolor, normalna.xy + szorstkość, (gęstość trawy, dystans, wilgoć)]
    const ground = Fn(() => {
      const w0 = texture(this.s0, uvW).rgb, w1 = texture(this.s1, uvW).rgb, w2 = texture(this.s2, uvW).rgb;
      const px = dFdx(P.xz).toVar(), pz = dFdy(P.xz).toVar(), dist = length(P.sub(cameraPosition)).toVar();
      const nse = mx_noise_float(P.xz.mul(.9)).mul(.5).add(mx_noise_float(P.xz.mul(4.3)).mul(.35)).toVar();
      const warp = smoothstep(.35, .65, mx_noise_float(P.xz.mul(.11)).mul(.5).add(.5)).mul(.55).add(smoothstep(12, 60, dist).mul(.3)).toVar();
      const W = [w0.r, w0.g, w0.b, w1.r, w1.g, w1.b, w2.r, w2.g];
      const ws = [clamp(float(1).sub(W.reduce((a, b) => a.add(b), float(0))), 0, 1), ...W].map(w => w.toVar());
      // Podole 10 (x -45..60, z -45..85): ostre, poszarpane granice warstw zamiast miękkich plam
      const yard = smoothstep(-45, -38, P.x).mul(smoothstep(60, 53, P.x)).mul(smoothstep(-45, -38, P.z)).mul(smoothstep(85, 78, P.z)).toVar();
      const fine = mx_noise_float(P.xz.mul(2.3)).mul(.24).add(mx_noise_float(P.xz.mul(7.1)).mul(.14)).toVar();
      ws.forEach(w => w.assign(mix(w, smoothstep(.24, .74, w.add(fine)).add(w.mul(.2)), yard)));
      const col = vec3(0).toVar(), nr = vec3(0).toVar(), tot = float(1e-4).toVar();
      ws.forEach((w, i) => If(w.greaterThan(.015), () => {
        const s = 1 / SIZE[i], a = i * 1.1, ca = Math.cos(a), sa = Math.sin(a), rot = p => vec2(p.x.mul(ca).sub(p.y.mul(sa)), p.x.mul(sa).add(p.y.mul(ca)));
        const u1 = rot(P.xz).mul(s), u2 = P.xz.mul(s * .37).add(3.7);
        const c1 = texture(dA, u1).depth(int(i)).grad(rot(px).mul(s), rot(pz).mul(s)).rgb.toVar(), c2 = texture(dA, u2).depth(int(i)).grad(px.mul(s * .37), pz.mul(s * .37)).rgb;
        const n1 = texture(nA, u1).depth(int(i)).grad(rot(px).mul(s), rot(pz).mul(s)).rgb.toVar();
        const nxy = n1.xy.mul(2).sub(1), back = vec2(nxy.x.mul(ca).add(nxy.y.mul(sa)), nxy.y.mul(ca).sub(nxy.x.mul(sa)));
        // mieszanie wg jasności detalu daje poszarpane, naturalne granice
        const k = pow(clamp(w.mul(1.35).add(nse.mul(w.mul(float(1).sub(w)).mul(1.8))).add(luminance(c1).div(dA.lum[i]).sub(1).mul(w).mul(.25)), 0, 1.4), 2.2).toVar();
        col.addAssign(mix(c1, c2, warp).div(vec3(...dA.mean[i])).mul(vec3(...TINT[i])).mul(k)); nr.addAssign(vec3(back, n1.b).mul(k)); tot.addAssign(k);
      }));
      col.divAssign(tot); nr.divAssign(tot);
      const o = texture(this.orto, uvW).rgb, lo = luminance(o), oc = mix(vec3(lo), o, 1.2);
      // ortofotomapa niesie odcień miejsca, warstwy niosą charakter materiału
      const macro = clamp(oc.div(vec3(.105, .115, .075)), .45, 2.1);
      col.mulAssign(mix(vec3(1), macro, .38).mul(nse.mul(.16).add(1)));
      const lawn = smoothstep(5, 9, P.x).mul(smoothstep(23, 19, P.x)).mul(smoothstep(19, 23, P.z)).mul(smoothstep(50, 44, P.z));
      col.mulAssign(mix(vec3(1), vec3(1.48, 1.65, 1.15), lawn.mul(clamp(ws[0], 0, 1))));
      const wet = w2.g;
      return mat3(col.mul(float(1).sub(wet.mul(.35))), vec3(nr.xy, clamp(nr.z.mul(.9).add(.12).sub(wet.mul(.35)), .2, 1)), vec3(w2.b, dist, wet));
    })().toVar('groundEval');
    const a = ground.element(int(0)), b = ground.element(int(1));
    m.colorNode = vec4(a, 1); m.roughnessNode = b.z;
    const nT = texture(this.normalTex, uvN).xyz, nx = nT.x.mul(2).sub(1.0039), nz = nT.z.mul(2).sub(1.0039);
    m.normalNode = transformNormalToView(normalize(vec3(nx.add(b.x.mul(.8)), nT.y, nz.sub(b.y.mul(.8)))));
    return m;
  }
  build() {
    // kafle po 100 m; indeksy wspólne dla LOD, "spódniczki" na krawędziach
    this.lodStep = [1, 2, 5, 10]; this.index = this.lodStep.map(s => { const n = 100 / s, w = n + 3, ix = []; for (let r = 0; r < n + 2; r++) for (let c = 0; c < n + 2; c++) { const i = r * w + c; ix.push(i, i + w, i + 1, i + 1, i + w, i + w + 1); } return new THREE.BufferAttribute(w * w > 65535 ? new Uint32Array(ix) : new Uint16Array(ix), 1); });
    const {x0, z0, w: aw, h: ah} = this.area;
    for (let r = 0; r < ah / 100; r++) for (let c = 0; c < aw / 100; c++) { const ch = {r, c, cx: x0 + 50 + c * 100, cz: z0 + 50 + r * 100, geo: [], lod: -1, mesh: null}; ch.mesh = new THREE.Mesh(this.geo(ch, 3), this.material); ch.mesh.receiveShadow = true; ch.mesh.castShadow = false; ch.mesh.matrixAutoUpdate = false; ch.lod = 3; this.group.add(ch.mesh); this.chunks.push(ch); }
  }
  geo(ch, l) {
    if (ch.geo[l]) return ch.geo[l];
    const s = this.lodStep[l], n = 100 / s, w = n + 3, p = new Float32Array(w * w * 3), x0 = this.area.x0 + ch.c * 100, z0 = this.area.z0 + ch.r * 100, N = this.area.w + 1; let lo = 1e9, hi = -1e9;
    for (let r = 0; r < w; r++) for (let c = 0; c < w; c++) { const cc = Math.min(Math.max(c - 1, 0), n) * s, rr = Math.min(Math.max(r - 1, 0), n) * s, sk = c === 0 || r === 0 || c === w - 1 || r === w - 1, y = this.h[(ch.r * 100 + rr) * N + ch.c * 100 + cc] - (sk ? .4 + s * .35 : 0), i = (r * w + c) * 3; p[i] = x0 + cc; p[i + 1] = y; p[i + 2] = z0 + rr; lo = Math.min(lo, y); hi = Math.max(hi, y); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setIndex(this.index[l]); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(ch.cx, (lo + hi) / 2, ch.cz), 71 + (hi - lo)); g.boundingBox = new THREE.Box3(new THREE.Vector3(x0, lo, z0), new THREE.Vector3(x0 + 100, hi, z0 + 100)); ch.geo[l] = g; return g;
  }
  update(p) { this.north?.update(p); let budget = 3; for (const ch of this.chunks) { const d = Math.max(Math.abs(p.x - ch.cx), Math.abs(p.z - ch.cz)) - 50, l = d < 70 ? 0 : d < 200 ? 1 : d < 480 ? 2 : 3; if (l !== ch.lod && (ch.geo[l] || budget-- > 0)) { ch.mesh.geometry = this.geo(ch, l); ch.lod = l; } } }
  buildFar() {
    // pierścień 10 m poza obszarem szczegółowym, z "lasem" wyniesionym tam, gdzie ortofoto jest ciemnozielone
    const w = 401, p = new Float32Array(w * w * 3), ix = [];
    for (let r = 0; r < w; r++) for (let c = 0; c < w; c++) { const x = -4000 + c * 20, z = -4000 + r * 20, i = (r * w + c) * 3; p[i] = x; p[i + 2] = z; const e = Math.max(Math.abs(x), Math.abs(z)); const a = this.north?.area, in_ = a && x > a.x0 - 5 && x < a.x0 + a.w + 5 && z > a.z0 - 5 && z < a.z0 + a.h + 5; p[i + 1] = this.farAt(x, z) - (e < 905 || in_ ? 6 : 0); if (r < w - 1 && c < w - 1) { const cx = x + 10, cz = z + 10; const cut = a && cx > a.x0 + 20 && cx < a.x0 + a.w - 20 && cz > a.z0 + 20 && cz < a.z0 + a.h; if (Math.max(Math.abs(cx), Math.abs(cz)) > 880 && !cut) { const k = r * w + c; ix.push(k, k + w, k + 1, k + 1, k + w, k + w + 1); } } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setIndex(ix); g.computeVertexNormals();
    const m = new THREE.MeshStandardNodeMaterial({roughness: 1}); const u = positionWorld.xz.add(4000).div(8000), o = texture(this.ortoFar, u).rgb;
    m.colorNode = vec4(mix(vec3(luminance(o)), o, 1.25).mul(vec3(.92, .95, .72)).mul(mx_noise_float(positionWorld.xz.mul(.03)).mul(.25).add(1)), 1);
    this.farMesh = new THREE.Mesh(g, m); this.farMesh.matrixAutoUpdate = false; this.farMesh.receiveShadow = false; this.group.add(this.farMesh);
  }
}

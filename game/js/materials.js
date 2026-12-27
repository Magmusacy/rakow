// Wspólna biblioteka materiałów PBR; geometria z Blendera odwołuje się do nich po nazwie, UV w metrach, tint w kolorze wierzchołków.
import * as THREE from 'three/webgpu';
import {texture, uv, vec2, vec3, vec4, float, attribute, normalMap, mix, Fn, positionWorld, normalWorld, cameraPosition, normalize, dot, max, pow, step, fract, floor, sin, hash, smoothstep, vertexColor, clamp, positionView, mx_noise_float} from 'three/tsl';

export class Materials {
  constructor(base, aniso = 8) { this.base = base; this.aniso = aniso; this.cache = new Map(); this.tex = new Map(); this.pending = []; }
  async init() { this.lib = await (await fetch(this.base + 'tex/materials.json')).json(); return this; }
  load(file, srgb) {
    if (this.tex.has(file)) return this.tex.get(file);
    const t = new THREE.Texture(); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = this.aniso; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.flipY = true;
    const p = fetch(this.base + 'tex/' + file).then(r => r.blob()).then(b => createImageBitmap(b, {imageOrientation: 'flipY', colorSpaceConversion: 'none', premultiplyAlpha: 'none'})).then(i => { t.image = i; t.flipY = false; t.needsUpdate = true; });
    this.pending.push(p); this.tex.set(file, t); return t;
  }
  ready() { return Promise.all(this.pending); }
  get(name, hasColor = true) {
    name = name.split('.')[0]; const key = name + (hasColor ? '' : '#');
    if (this.cache.has(key)) return this.cache.get(key);
    const m = this.make(name, hasColor); m.name = name; this.cache.set(key, m); return m;
  }
  make(name, hasColor) {
    const col = hasColor ? vertexColor() : vec4(1);
    const L = this.lib[name];
    if (L) {
      const m = new THREE.MeshStandardNodeMaterial(); const u = uv().div(L.size);
      const d0 = texture(this.load((L.tex || name) + '_d.jpg', true), u);
      // jasne kamyki w asfalcie: przy szybkiej jeździe ciągnęły się w białe kreski, więc wszystko powyżej średniej jest ściśnięte
      const d = /^asphalt/.test(name) ? (() => { const q = dot(d0.rgb, vec3(.333)).div(float((L.mean[0] + L.mean[1] + L.mean[2]) / 3)); return vec4(d0.rgb.mul(max(q.sub(1), 0).mul(.22).add(1).div(max(q, 1))), 1); })() : d0, n = texture(this.load((L.tex || name) + '_n.webp', false), u);
      // plamy i zacieki w skali metrów: łamią powtarzalność
      const big = mx_noise_float(positionWorld.mul(vec3(.35, .22, .35))).mul(.5).add(mx_noise_float(positionWorld.mul(1.7)).mul(.22));
      const grime = float(1).add(big.mul(L.tint ? .16 : .12));
      m.colorNode = vec4((L.target ? d.rgb.div(vec3(...L.mean)).mul(vec3(...L.target)) : d.rgb).mul(col.rgb).mul(L.tint ? 1.18 : 1).mul(grime), 1);
      const nz = n.xy.mul(2).sub(1); m.normalNode = normalMap(vec3(n.xy, clamp(float(1).sub(dot(nz, nz)), 0, 1).sqrt().mul(.5).add(.5)), vec2(L.bump ?? (name.startsWith('plaster') ? .7 : 1)));
      m.roughnessNode = clamp(n.b.mul(name === 'roof_metal' ? .9 : 1.0).add(.04), name === 'roof_metal' ? .46 : .18, 1); m.metalnessNode = float(name === 'rust' ? .3 : 0);
      if (L.rough !== undefined) { m.roughnessNode = float(L.rough); m.metalnessNode = float(L.metal ?? 0); }   // lakierowana blachodachówka: połysk
      return m;
    }
    if (name === 'glass' || name === 'glass_lit') {
      const m = new THREE.MeshStandardNodeMaterial(); const id = floor(positionWorld.mul(vec3(.9, .45, .9))), r = hash(dot(id, vec3(17, 131, 59)).add(400000));
      const v = uv(); const curtain = smoothstep(.30, .34, fract(v.x.mul(.9).add(r)).sub(.5).abs()).mul(step(.35, r));
      m.colorNode = mix(vec3(.018, .02, .022), vec3(.34, .32, .28), curtain.mul(.55)); m.roughnessNode = float(.045); m.metalnessNode = float(0); m.envMapIntensity = 1.7;
      if (name === 'glass_lit') m.emissiveNode = vec3(1, .62, .28).mul(.85); return m;
    }
    const S = {paint: [.55, 0], metal: [.42, .55], rubber: [.9, 0], gold: [.3, 1], emissive: [.5, 0], roadpaint: [.7, 0], wire: [.6, .2]}[name] || [.8, 0];
    const m = new THREE.MeshStandardNodeMaterial({roughness: S[0], metalness: S[1]}); m.colorNode = vec4(col.rgb, 1);
    if (name === 'emissive') m.emissiveNode = col.rgb.mul(2.5);
    if (!['paint', 'metal', 'rubber', 'gold', 'emissive', 'roadpaint', 'wire'].includes(name)) console.warn('nieznany materiał', name);
    return m;
  }
  // podmienia materiały w wczytanym GLB
  apply(root, {cast = true, receive = true} = {}) {
    root.traverse(o => { if (!o.isMesh) return; const has = !!o.geometry.attributes.color; const f = m => m.map ? m : this.get(m.name || 'paint', has); o.material = Array.isArray(o.material) ? o.material.map(f) : f(o.material); o.castShadow = cast; o.receiveShadow = receive; });
    return root;
  }
}

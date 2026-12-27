// Łańcuch filmowy: AO, snopy światła, TRAA, rozmycie ruchu, bloom, kolor, winieta, ziarno
import * as THREE from 'three/webgpu';
import {pass, mrt, output, velocity, uniform, screenUV, vec2, vec3, vec4, float, Fn, Loop, mix, max, min, clamp, dot, pow, smoothstep, length, rtt, texture, int, fract, sin, time, renderOutput, viewportSize, interleavedGradientNoise, screenCoordinate, luminance, convertToTexture, step, positionWorld, abs, textureSize} from 'three/tsl';
import {traa} from 'three/addons/tsl/display/TRAANode.js';
import {ao} from 'three/addons/tsl/display/GTAONode.js';
import {bloom} from 'three/addons/tsl/display/BloomNode.js';
import {sharpen} from 'three/addons/tsl/display/SharpenNode.js';
import {sunDir} from './env.js';

export class Post {
  constructor(renderer, scene, camera, q) {
    this.camera = camera; const rp = this.pipeline = new THREE.RenderPipeline(renderer); rp.outputColorTransform = false;
    this.u = {exposure: uniform(1.15), blur: uniform(0), sun: uniform(new THREE.Vector3(.5, .5, 0)), shafts: uniform(.055), aspect: uniform(1.6), ao: uniform(1), grain: uniform(.014), sat: uniform(1.12), wb: uniform(new THREE.Vector3(.91, 1.005, 1.26)), fade: uniform(1)};
    const U = this.u, sp = this.scenePass = pass(scene, camera, {samples: 0}); 
    // Prędkość ekranowa nieruchomego świata wynika z samego ruchu kamery: trawa, liście i dalekie drzewa mają własne
    // przesunięcia wierzchołków, dla których wektory z three.js są błędne. Auto i ludzie dostają prawdziwe wektory (post.moving).
    this.now = uniform(new THREE.Matrix4()); this.prev = uniform(new THREE.Matrix4()); const at = M => { const sky = step(length(positionWorld), 1.05), c = M.mul(vec4(positionWorld, float(1).sub(sky))); /* tło three.js to kula o promieniu 1 w zerze świata: liczy się jako punkt w nieskończoności */ return c.xy.div(max(c.w, .05)); };
    sp.setMRT(mrt({output, velocity: at(this.now).sub(at(this.prev))})); this.own = mrt({velocity});
    sp.getTexture('velocity').format = THREE.RGFormat; sp.getTexture('velocity').type = THREE.HalfFloatType;
    const color = sp.getTextureNode('output'), depth = sp.getTextureNode('depth'), vel = sp.getTextureNode('velocity');
    let lit = color.rgb;
    if (q.ao) { const A = this.ao = ao(depth, null, camera); A.resolutionScale = q.aoScale; A.radius.value = .9; A.thickness.value = 1.2; A.distanceExponent.value = 1.4; A.scale.value = 1.15; A.samples.value = q.aoSamples; A.useTemporalFiltering = true;
      // Surowe AO jest ziarniste, a TRAA wygładza je tylko w bezruchu. Filtr 5x5 (tyle ma kafel szumu GTAO) z wagą głębi czyści je w obrębie jednej klatki.
      const raw = A.getTextureNode(), P = this.pInv = uniform(new THREE.Matrix4()), viewZ = p => { const c = P.mul(vec4(p.x.mul(2).sub(1), float(1).sub(p.y.mul(2)), depth.sample(p).r, 1)); return c.z.div(c.w).negate(); };
      const px = vec2(1).div(vec2(textureSize(raw, 0)));
      const clean = rtt(Fn(() => { const z = viewZ(screenUV).toVar(), acc = float(0).toVar(), sum = float(0).toVar();
        for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) { const p = clamp(screenUV.add(px.mul(vec2(i, j))), .001, .999), w = float(1).sub(clamp(abs(viewZ(p).sub(z)).div(z.mul(.04).add(.12)), 0, 1)).add(i || j ? 0 : .01); acc.addAssign(raw.sample(p).r.mul(w)); sum.addAssign(w); }
        return vec4(vec3(acc.div(sum)), 1); })(), null, null, {type: THREE.HalfFloatType}); clean.setResolutionScale?.(q.aoScale);
      const a = clean.sample(screenUV).r, lum = luminance(lit);
      const k = mix(a, float(1), smoothstep(.6, 3.2, lum).mul(.75));           // AO głównie w cieniu, nie w pełnym słońcu
      lit = lit.mul(mix(vec3(1), mix(vec3(k), pow(vec3(k), vec3(.82, 1.0, 1.12)), .5), U.ao)); }
    if (q.shafts) {
      // maska nieba wokół słońca rozmyta promieniście; ćwierć rozdzielczości
      const mask = rtt(Fn(() => { const d = depth.sample(screenUV).r, sky = step(.9999999, d).add(step(d, 1e-7)).min(1), p = screenUV.sub(U.sun.xy).mul(vec2(U.aspect, 1)); return vec4(vec3(min(luminance(color.sample(screenUV).rgb), 6).mul(sky).mul(smoothstep(.75, .0, length(p)))), 1); })(), null, null, {type: THREE.HalfFloatType}); mask.setResolutionScale?.(.25);
      const rays = rtt(Fn(() => { const n = 28, dl = U.sun.xy.sub(screenUV).mul(.92 / n), j = interleavedGradientNoise(screenCoordinate.xy), acc = float(0).toVar(), p = screenUV.add(dl.mul(j)).toVar(), w = float(1).toVar(); Loop(n, () => { acc.addAssign(mask.sample(clamp(p, .002, .998)).r.mul(w)); p.addAssign(dl); w.mulAssign(.955); }); return vec4(vec3(acc.div(n)), 1); })(), null, null, {type: THREE.HalfFloatType}); rays.setResolutionScale?.(.5);
      lit = lit.add(rays.sample(screenUV).r.mul(vec3(1, .72, .40)).mul(U.shafts).mul(U.sun.z));
    }
    const hdr = rtt(vec4(lit, 1), null, null, {type: THREE.HalfFloatType});
    const aa = this.traa = traa(hdr, depth, vel, camera); aa.depthThreshold = 1; /* test głębi zna tylko ruch kamery i odbierał autu wygładzanie; duchy usuwa przycinanie wariancji */ const aaT = convertToTexture(aa);
    // Rozmycie ruchu w dwóch przejściach bez losowych przesunięć: n próbek na całej drodze piksela, potem n próbek między nimi.
    // Razem n*n gładkich próbek, zero ziarna. Próbki z obiektów wolniejszych niż piksel (własne auto) odpadają, więc auto nie zostawia smugi.
    const smear = (src, span) => Fn(() => {
      const v0 = vel.sample(screenUV).xy.mul(vec2(.5, -.5)).mul(U.blur), l = length(v0), v = v0.mul(min(float(.035).div(max(l, 1e-5)), 1)).mul(span).toVar(), n = q.blur;
      const mid = src.sample(screenUV).rgb, acc = mid.mul(.001).toVar(), sum = float(.001).toVar();
      for (let i = 0; i < n; i++) { const p = clamp(screenUV.add(v.mul((i + .5) / n - .5)), .001, .999), w = smoothstep(.15, .5, length(vel.sample(p).xy.mul(vec2(.5, -.5)).mul(U.blur)).add(1e-5).div(l.add(1e-5))); acc.addAssign(src.sample(p).rgb.mul(w)); sum.addAssign(w); }
      return vec4(acc.div(sum), 1); })();
    const wide = rtt(smear(aaT, 1), null, null, {type: THREE.HalfFloatType}), mb = rtt(smear(wide, 1 / q.blur), null, null, {type: THREE.HalfFloatType});
    const glow = bloom(mb, .10, .6, 1.3); glow.smoothWidth.value = .6;
    const film = Fn(() => {
      let c = mb.sample(screenUV).rgb.add(glow.rgb).mul(U.exposure).mul(U.wb).toVar(); // wb: balans bieli, żeby biały tynk w niskim słońcu był biały, a jasna zieleń zielona
      const lum = luminance(c); c.assign(mix(vec3(lum), c, U.sat));
      // chłodniejsze cienie, cieplejsze światła
      const t = smoothstep(.0, .9, lum); c.mulAssign(mix(vec3(1.03, 1.0, .965), vec3(1.05, 1.0, .91), t));
      const p = screenUV.sub(.5).mul(vec2(U.aspect, 1)); c.mulAssign(float(1).sub(smoothstep(.42, 1.12, length(p)).mul(.42)));
      return vec4(c.mul(U.fade), 1); })();
    const ldr = renderOutput(film, THREE.AgXToneMapping, THREE.SRGBColorSpace);
    const look = Fn(() => { const c = ldr.rgb.toVar(); // AgX jest płaski: podnieś kontrast i nasycenie w przestrzeni wyświetlania
      const s = c.mul(c).mul(float(3).sub(c.mul(2))); c.assign(mix(c, s, .40)); const l = luminance(c); c.assign(mix(vec3(l), c, 1.16));
return vec4(clamp(c, 0, 1), 1); })();
    // Ziarno na samym końcu, po wyostrzeniu (inaczej wyostrzanie je wzmacnia), i coraz słabsze z prędkością
    const crisp = q.sharpen ? sharpen(convertToTexture(look), U.blur.mul(5).add(.9).min(2)) : look;
    rp.outputNode = Fn(() => { const c = crisp.rgb.toVar(), l = luminance(c), g = fract(sin(dot(screenCoordinate.xy.add(fract(time.mul(7.3)).mul(917)), vec2(12.9898, 78.233))).mul(43758.5453)).sub(.5);
      return vec4(clamp(c.add(g.mul(U.grain).mul(float(1).sub(l.mul(.6))).mul(float(1).sub(smoothstep(0, .15, U.blur)))), 0, 1), 1); })(); this._s = new THREE.Vector3();
  }
  moving(root) { root.traverse(o => { if (o.isMesh) for (const m of [].concat(o.material)) if (!m.userData.onGround) m.mrtNode = this.own; }); }
  update() {
    this.prev.value.copy(this.now.value); this.now.value.multiplyMatrices(this.camera.projectionMatrix, this.camera.matrixWorldInverse); if (!this.warm) { this.warm = true; this.prev.value.copy(this.now.value); }
    // Nagły skok kamery (spojrzenie w tył, reset auta) to cięcie, a nie ruch: w tej klatce nic się nie rozmywa
    { const e = this.camera.matrixWorld.elements, L = this.last ??= new Float32Array(16); if (Math.hypot(e[12] - L[12], e[13] - L[13], e[14] - L[14]) > 3 || e[8] * L[8] + e[9] * L[9] + e[10] * L[10] < .9) { this.prev.value.copy(this.now.value); this.u.blur.value = 0; } L.set(e); this.pInv?.value.copy(this.camera.projectionMatrixInverse); }
    const c = this.camera, v = this._s.copy(sunDir).multiplyScalar(1000).add(c.position).project(c), front = c.getWorldDirection(new THREE.Vector3()).dot(sunDir);
    this.u.sun.value.set(v.x * .5 + .5, .5 - v.y * .5, Math.max(0, Math.min(1, (front - .15) / .5))); this.u.aspect.value = c.aspect;
  }
  render() { this.update(); this.pipeline.render(); }
}

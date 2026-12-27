// Niebo, słońce, światło otoczenia i mgła powietrzna. Wieczór na początku lata, słońce nisko na WNW.
import * as THREE from 'three/webgpu';
import {Fn, texture, uniform, vec2, vec3, float, positionWorldDirection, positionWorld, cameraPosition, atan, asin, max, min, mix, pow, exp, dot, smoothstep, fog, clamp, normalize, sin, cos, time} from 'three/tsl';
import {CSMShadowNode} from 'three/addons/csm/CSMShadowNode.js';

export const SUN_AZ = 291, SUN_EL = 13.5;
const rad = Math.PI / 180;
export const sunDir = new THREE.Vector3(Math.sin(SUN_AZ * rad) * Math.cos(SUN_EL * rad), Math.sin(SUN_EL * rad), -Math.cos(SUN_AZ * rad) * Math.cos(SUN_EL * rad));
export const uSun = uniform(sunDir.clone());
export const SUN_COLOR = new THREE.Color(1.0, .66, .335);
export const uSkyGain = uniform(1.0);
export const uFog = {density: uniform(1 / 4200), low: uniform(1 / 1500), lowTop: uniform(4), sunGlow: uniform(1.0)};

const halfToFloat = THREE.DataUtils.fromHalfFloat;

export async function makeEnv(base, scene, camera, quality) {
  const meta = await (await fetch(base + 'sky.json')).json();
  const [skyTex, envBuf] = await Promise.all([
    new THREE.TextureLoader().loadAsync(base + 'sky.jpg'),
    fetch(base + 'sky_env.bin').then(r => r.arrayBuffer())]);
  skyTex.colorSpace = THREE.NoColorSpace; skyTex.wrapS = THREE.RepeatWrapping; skyTex.generateMipmaps = false; skyTex.minFilter = THREE.LinearFilter; skyTex.anisotropy = 1;

  // kierunek -> kolor nieba
  const skyColor = Fn(([d]) => {
    const az = atan(d.x, d.z.negate());                         // azymut od północy, zgodnie z zegarem
    const el = asin(clamp(d.y, -1, 1));
    const u = az.sub(SUN_AZ * rad).div(Math.PI * 2).add(meta.sun_u);
    const v = float(Math.PI / 2).sub(el).div(Math.PI).mul(meta.H / meta.rows);
    // atan ma nieciągłość; próbkuj z poziomem 0
    const c = pow(texture(skyTex, vec2(u, float(1).sub(min(v, .995)))).level(0).rgb, vec3(meta.G)).mul(meta.S);
    return c.mul(uSkyGain);
  });
  const hor = vec3(...meta.horizon);

  // kolor powietrza w danym kierunku (mgła zlewa się z niebem przy horyzoncie)
  const airColor = Fn(([d]) => {
    const flat = normalize(vec3(d.x, max(d.y, .015), d.z));
    const s = max(dot(d, uSun), 0);
    const warm = vec3(1.0, .70, .38);
    const base = mix(hor.mul(vec3(1.02, .93, .90)), hor.mul(vec3(1.38, 1.02, .68)), smoothstep(-.5, .9, dot(d, uSun)));
    return base.mul(.92).add(warm.mul(pow(s, 6).mul(.26).add(pow(s, 40).mul(.55))).mul(uFog.sunGlow)).mul(uSkyGain);
  });

  scene.backgroundNode = Fn(() => {
    const d = normalize(positionWorldDirection);
    const sky = skyColor(d);
    const s = dot(d, uSun);
    // tarcza słońca + poświata; przy ziemi domieszka powietrza
    const disc = smoothstep(.99990, .99996, s).mul(60).add(pow(max(s, 0), 900).mul(3)).add(pow(max(s, 0), 60).mul(.35));
    const haze = exp(max(d.y, 0).mul(-5.5)).mul(.8);
    // wieczorny pas: od złota przy słońcu do różu po przeciwnej stronie, gaśnie ku zenitowi
    const band = exp(max(d.y, 0).mul(-3.2)), side = smoothstep(-.6, .9, s), tint = mix(vec3(1.10, .93, .93), vec3(1.42, .98, .58), side);
    return mix(sky, airColor(d), haze).mul(mix(vec3(1), tint, band.mul(.85))).add(vec3(1, .8, .52).mul(disc));
  })();

  scene.fogNode = fog(airColor(normalize(positionWorld.sub(cameraPosition))), Fn(() => {
    const v = positionWorld.sub(cameraPosition), dist = v.length();
    // całka z gęstości malejącej z wysokością (mgiełka nad rzeką)
    const k = float(1 / 9), h0 = cameraPosition.y.sub(uFog.lowTop), dy = v.y;
    const t = clamp(dy.mul(k), -8, 8), integ = t.abs().lessThan(.01).select(float(1), float(1).sub(exp(t.negate())).div(t));
    const low = uFog.low.mul(exp(clamp(h0.mul(k).negate(), -6, 1))).mul(integ);
    return clamp(float(1).sub(exp(dist.mul(uFog.density.add(low)).negate())), 0, 1);
  })());

  // mapa otoczenia (obrócona tak, by słońce się zgadzało)
  const src = new Uint16Array(envBuf), W = 256, H = 128, out = new Uint16Array(W * H * 4);
  const shift = meta.sun_u - SUN_AZ / 360 + .25 - .5;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const sx = (Math.round(x + shift * W) % W + W) % W, s = (y * W + sx) * 4, o = ((H - 1 - y) * W + x) * 4;
    out[o] = src[s]; out[o + 1] = src[s + 1]; out[o + 2] = src[s + 2]; out[o + 3] = src[s + 3];
  }
  const env = new THREE.DataTexture(out, W, H, THREE.RGBAFormat, THREE.HalfFloatType);
  env.mapping = THREE.EquirectangularReflectionMapping; env.colorSpace = THREE.LinearSRGBColorSpace; env.magFilter = env.minFilter = THREE.LinearFilter; env.wrapS = THREE.RepeatWrapping; env.needsUpdate = true;
  scene.environment = env; scene.environmentIntensity = 1.15;
  // światło odbite od nagrzanej ziemi i ścian: ociepla i rozjaśnia cienie
  scene.add(new THREE.HemisphereLight(new THREE.Color(1.0, .86, .72), new THREE.Color(1.0, .66, .38), .48));

  const sun = new THREE.DirectionalLight(SUN_COLOR, 7.4);
  sun.position.copy(sunDir).multiplyScalar(300); sun.castShadow = true;
  const S = sun.shadow; S.mapSize.set(quality.shadow, quality.shadow); S.camera.near = 1; S.camera.far = 900; S.bias = -.00012; S.normalBias = .035; S.radius = 1.6;
  const csm = new CSMShadowNode(sun, {cascades: quality.cascades, maxFar: quality.shadowFar, mode: 'custom', lightMargin: 260,
    customSplitsCallback: (n, near, far, breaks) => { const b = {4: [.045, .15, .42, 1], 3: [.07, .28, 1], 2: [.15, 1]}[n]; for (const v of b) breaks.push(v); }});
  csm.fade = true; S.shadowNode = csm;
  scene.add(sun, sun.target);
  // najbliższa kaskada cieni co klatkę, dalsze na zmianę (przez pierwsze klatki wszystkie)
  let fr = 0; const stagger = () => { fr++; const L = csm.lights; for (let i = 1; i < L.length; i++) { const sh = L[i].shadow; sh.autoUpdate = fr < 30; if ((fr + i) % (i < 3 ? 2 : 4) === 0) sh.needsUpdate = true; } };
  return {sun, csm, meta, env, skyColor, airColor, follow(p) { sun.target.position.set(p.x, p.y, p.z); sun.position.copy(sunDir).multiplyScalar(300).add(sun.target.position); sun.target.updateMatrixWorld(); sun.updateMatrixWorld(); stagger(); }};
}

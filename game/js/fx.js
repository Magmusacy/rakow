// Drobne efekty: przewody między słupami, kurz i krople spod kół, woda w fontannie
import * as THREE from 'three/webgpu';
import {vec2, vec3, vec4, float, attribute, uv, positionLocal, positionWorld, cameraPosition, length, smoothstep, mix, time, fract, sin, cos, cross, normalize, max, cameraViewMatrix, mx_noise_float, instanceIndex, hash, varying, uniform, transformNormalToView, instancedBufferAttribute} from 'three/tsl';

// spans: [{a:[x,n,h], b:[x,n,h], sag}]; przewód to wąska wstęga zwrócona do kamery, nie cieńsza niż piksel
export function wires(spans) {
  const P = [], D = [], S = [], I = [], N = 12;
  for (const {a, b, sag = .5} of spans) { const base = P.length / 3, at = t => [a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t - sag * 4 * t * (1 - t), -(a[1] + (b[1] - a[1]) * t)];
    for (let i = 0; i <= N; i++) { const t = i / N, p = at(t), q = at(Math.min(1, t + .01)), r = at(Math.max(0, t - .01)); for (const s of [-1, 1]) { P.push(...p); D.push(q[0] - r[0], q[1] - r[1], q[2] - r[2]); S.push(s); } if (i < N) { const k = base + i * 2; I.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); } } }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('along', new THREE.Float32BufferAttribute(D, 3)); g.setAttribute('edge', new THREE.Float32BufferAttribute(S, 1)); g.setIndex(I);
  const m = new THREE.MeshBasicNodeMaterial({side: THREE.DoubleSide, transparent: true, depthWrite: false}), to = cameraPosition.sub(positionLocal), d = length(to), w = max(float(.008), d.mul(.00042));
  m.positionNode = positionLocal.add(normalize(cross(attribute('along', 'vec3'), to)).mul(attribute('edge', 'float')).mul(w)); m.colorNode = vec4(.022, .022, .024, varying(float(.008).div(w).clamp(.28, 1)).mul(smoothstep(420, 160, length(cameraPosition.sub(positionWorld)))));
  const o = new THREE.Mesh(g, m); o.frustumCulled = false; return o;
}

export class Dust {
  constructor(scene, n = 180) {
    this.n = n; this.i = 0; this.life = new Float32Array(n); this.vel = new Float32Array(n * 3); const g = new THREE.PlaneGeometry(1, 1);
    this.pos = new THREE.InstancedBufferAttribute(new Float32Array(n * 4), 4); this.col = new THREE.InstancedBufferAttribute(new Float32Array(n * 4), 4); this.pos.setUsage(THREE.DynamicDrawUsage); this.col.setUsage(THREE.DynamicDrawUsage); g.setAttribute('ip', this.pos); g.setAttribute('ic', this.col);
    const m = new THREE.MeshBasicNodeMaterial({transparent: true, depthWrite: false}), ip = attribute('ip', 'vec4'), right = vec3(cameraViewMatrix[0].x, cameraViewMatrix[1].x, cameraViewMatrix[2].x), up = vec3(cameraViewMatrix[0].y, cameraViewMatrix[1].y, cameraViewMatrix[2].y);
    m.positionNode = ip.xyz.add(right.mul(positionLocal.x.mul(ip.w))).add(up.mul(positionLocal.y.mul(ip.w))); const c = varying(attribute('ic', 'vec4')), q = uv().sub(.5), noise = mx_noise_float(vec3(q.mul(4), varying(hash(instanceIndex)).mul(40))).mul(.5).add(.6);
    m.colorNode = vec4(c.rgb, c.a.mul(smoothstep(.5, .05, length(q))).mul(noise)); this.mesh = new THREE.InstancedMesh(g, m, n); const M = new THREE.Matrix4(); for (let i = 0; i < n; i++) this.mesh.setMatrixAt(i, M); this.mesh.frustumCulled = false; this.mesh.castShadow = this.mesh.receiveShadow = false; scene.add(this.mesh); this.acc = 0;
  }
  spawn(x, y, z, vx, vy, vz, size, rgb, a) { const i = this.i = (this.i + 1) % this.n; this.life[i] = 1; this.pos.array.set([x, y, z, size], i * 4); this.col.array.set([...rgb, a], i * 4); this.vel.set([vx, vy, vz], i * 3); }
  update(dt, car, on) {
    const v = Math.abs(car.speed), s = car.surface; this.acc += dt;
    if (on && this.acc > .035) { this.acc = 0; for (const w of car.wheels.slice(2).concat(car.wheels.slice(0, 2))) { if (!w.load || !w.position) continue; const id = w.surface, loose = [2, 5, 9].includes(id) ? 0 : id === 3 || id === 8 ? 1 : .0, slip = w.slip || 0, k = Math.min(1, v / 16) * loose + (slip > .35 ? slip * .8 * (v > 1 ? 1 : 0) : 0); if (k < .08 || Math.random() > k + .2) continue; const c = id === 1 || id === 7 ? [.55, .54, .53] : [.52, .42, .29]; this.spawn(w.position.x, w.position.y - .2, w.position.z, (Math.random() - .5) * .9, .45 + Math.random() * .5, (Math.random() - .5) * .9, .5, c, .20 * k); } }
    for (let i = 0; i < this.n; i++) { if (this.life[i] <= 0) continue; this.life[i] -= dt / 1.9; const p = i * 4, q = i * 3, L = Math.max(0, this.life[i]); for (let a = 0; a < 3; a++) this.pos.array[p + a] += this.vel[q + a] * dt; this.pos.array[p + 3] += dt * 1.35; this.col.array[p + 3] *= 1 - dt * 1.7; if (!L) this.col.array[p + 3] = 0; }
    this.pos.needsUpdate = this.col.needsUpdate = true;
  }
}

// fontanna na rynku: osiem cienkich, przezroczystych łuków z dysz w posadzce ku cokołowi; jets[0] = środek lustra wody, jets[1] wyznacza promień niecki
export function fountain(jets) {
  // osiem niemal pionowych strumieni (jak na zdjęciach): zwarte przy dyszy, wyżej rozpadają się na krople; każda kropla leci po paraboli
  const c = jets[0], R = Math.hypot(jets[1].x - c.x, jets[1].z - c.z) / .85, G = new THREE.Group(), N = 8, K = 170, n = N * K, A = new Float32Array(n * 4), B = new Float32Array(n * 4);
  for (let k = 0; k < N; k++) { const a = Math.PI / 8 + k * Math.PI / 4, H = k % 2 ? 1.15 : 1.4, vy = Math.sqrt(2 * 9.81 * H), T = 2 * vy / 9.81, lean = R * .13 / T;
    for (let i = 0; i < K; i++) { const o = (k * K + i) * 4, s = Math.random() * Math.PI * 2, q = Math.sqrt(Math.random()) * .13;
      A.set([c.x + Math.cos(a) * R * .764, c.z - Math.sin(a) * R * .764, Math.random(), T], o); B.set([-Math.cos(a) * lean + Math.cos(s) * q, Math.sin(a) * lean + Math.sin(s) * q, vy * (.93 + Math.random() * .07), .6 + Math.random() * .8], o); }
    const lamp = new THREE.Mesh(new THREE.CylinderGeometry(.075, .075, .02, 16), new THREE.MeshBasicNodeMaterial({color: new THREE.Color(...(k % 4 === 1 ? [3.2, 2.1, .6] : [.35, 2.6, 2.2]))})); lamp.position.set(c.x + Math.cos(a) * R * .764, c.y + .02, c.z - Math.sin(a) * R * .764); G.add(lamp); }
  const at = instancedBufferAttribute(new THREE.InstancedBufferAttribute(A, 4)), v = instancedBufferAttribute(new THREE.InstancedBufferAttribute(B, 4)), t = fract(time.div(at.w).add(at.z)).mul(at.w), age = t.div(at.w);
  const M = new THREE.SpriteNodeMaterial({transparent: true, depthWrite: false});
  M.positionNode = vec3(at.x.add(v.x.mul(t)), float(c.y + .04).add(v.z.mul(t)).sub(t.mul(t).mul(4.905)).max(c.y + .015), at.y.add(v.y.mul(t)));
  M.scaleNode = vec2(mix(float(.012), float(.020), age).mul(v.w), mix(float(.11), float(.028), smoothstep(0, .45, age)).mul(v.w));
  const q = uv().sub(.5).length(); M.colorNode = vec4(vec3(1.15, 1.08, .98), smoothstep(.5, .1, q).mul(mix(float(.62), float(.40), age)));
  const drops = new THREE.Sprite(M); drops.count = n; drops.frustumCulled = false; G.add(drops);
  // lustro wody: model ma materiał szyby (z firankami), tu dostaje przezroczystą, lekko pofalowaną wodę
  const W = new THREE.MeshStandardNodeMaterial({transparent: true, depthWrite: false, roughness: .04, metalness: 0});
  W.colorNode = vec4(.035, .06, .07, .42); W.envMapIntensity = 1.6;
  const wave = (s, sp) => mx_noise_float(vec3(positionWorld.x.mul(s), positionWorld.z.mul(s), time.mul(sp)));
  W.normalNode = transformNormalToView(vec3(wave(5, .9).mul(.06), 1, wave(6.5, 1.1).mul(.06)).normalize());
  let done = false; const first = G.children[0]; first.frustumCulled = false;
  first.onBeforeRender = (r, scene) => { if (done) return; const w = scene.getObjectByName('fountain_water'); if (w) { w.traverse(o => { if (o.isMesh) o.material = W; }); done = true; } };
  return G;
}

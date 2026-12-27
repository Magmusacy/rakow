// Runtime side of game/assets/north_sites.glb (blender/north_sites.py): the sliding yard gate of Kraztrans, per-vehicle
// distance switching of the instanced vehicles (nodes veh_<lod>_<model>_<part>) and the worn look of the two paved yards.
import * as THREE from 'three/webgpu';
import {float, max, mx_noise_float, positionWorld, step, texture, vec2, vec4} from 'three/tsl';

const NEAR = 40; // m: full-detail vehicles around the camera
const FAR = m => (/^car_/.test(m) ? 220 : 320); // beyond this a vehicle is a few pixels and is not drawn
const YARD = {x0: 895, n1: 1225, w: 100, h: 85}; // area of the tyre-mark mask, metres
const LOOP = [[-6, 0], [3, 1], [12, 2.6], [34, 3], [44, 1], [47, -8], [45, -16], [34, -18.6], [18, -18.8], [13.5, -14], [12.8, -6], [10, -1], [3, 0], [-6, -0.4]];

export function setupSites(root, world, roads) {
  const sets = [];
  for (const o of root.children) {
    const {lod, model, pos} = o.userData;
    if (pos === undefined) continue;
    const meshes = [];
    o.traverse(m => {
      if (!m.isInstancedMesh) return;
      m.frustumCulled = false;
      if (lod === 1) m.castShadow = false; // far vehicles: no shadow pass
      meshes.push({m, matrix: m.instanceMatrix.array.slice(), color: m.instanceColor?.array.slice()});
    });
    sets.push({lod, far: FAR(model), pos, meshes, shown: null});
  }
  const fill = p => {
    for (const s of sets) {
      const keep = [];
      s.pos.forEach(([x, z], i) => {
        const d = Math.hypot(p.x - x, p.z - z);
        if (s.lod === 0 ? d < NEAR : d >= NEAR && d < s.far) keep.push(i);
      });
      const key = keep.join();
      if (key === s.shown) continue;
      s.shown = key;
      for (const {m, matrix, color} of s.meshes) {
        keep.forEach((i, k) => {
          m.instanceMatrix.array.set(matrix.subarray(i * 16, i * 16 + 16), k * 16);
          if (color) m.instanceColor.array.set(color.subarray(i * 3, i * 3 + 3), k * 3);
        });
        m.count = keep.length;
        m.visible = keep.length > 0;
        m.instanceMatrix.needsUpdate = true;
        if (color) m.instanceColor.needsUpdate = true;
      }
    }
  };
  if (roads) weather(roads);

  const leaf = root.getObjectByName('kraz_gate'), gate = leaf?.userData.gate;
  if (gate) (world.northGates ??= []).push({...gate, leaves: gate.leaves.map(l => ({...l, node: leaf}))});
  let last = null;
  return {
    update(camera) {
      const p = camera.position;
      if (last && Math.hypot(p.x - last.x, p.z - last.z) < 2) return;
      last = {x: p.x, z: p.z};
      fill(p);
    },
  };
}

// Grey, stained concrete with tyre marks instead of the almost white default: only the north road meshes are changed.
function weather(roads) {
  const marks = tyreMask();
  const x = positionWorld.x, n = positionWorld.z.negate();
  const uv = vec2(x.sub(YARD.x0).div(YARD.w), n.sub(YARD.n1 - YARD.h).div(YARD.h));
  const inside = step(YARD.x0, x).mul(step(x, YARD.x0 + YARD.w)).mul(step(YARD.n1 - YARD.h, n)).mul(step(n, YARD.n1));
  const mask = texture(marks, uv).r.oneMinus().mul(inside).oneMinus();
  const blotch = mx_noise_float(positionWorld.mul(0.16)).mul(0.22).add(mx_noise_float(positionWorld.mul(0.9)).mul(0.1)).add(1);
  const oil = max(mx_noise_float(positionWorld.mul(0.55)).sub(0.38), 0).mul(0.9).oneMinus();
  roads.traverse(o => {
    const kind = /^(concrete_ground|paving)/.exec(o.name)?.[1];
    if (!o.isMesh || !kind) return;
    const m = o.material;
    const tone = float(kind === 'paving' ? 0.51 : 0.34).mul(blotch).mul(oil).mul(kind === 'paving' ? float(1) : mask);
    m.colorNode = vec4(m.colorNode.rgb.mul(tone), 1);
    m.roughnessNode = float(0.97);
    m.envMapIntensity = 0.5;
    m.needsUpdate = true;
  });
}

function tyreMask() {
  const S = 10, c = document.createElement('canvas');
  c.width = YARD.w * S;
  c.height = YARD.h * S;
  const g = c.getContext('2d');
  g.fillStyle = '#fff';
  g.fillRect(0, 0, c.width, c.height);
  // yard frame of blender/north_site_build.py: a into the yard, b north along the front wall
  const at = (a, b) => [(911.55 + 0.9397 * a + 0.342 * b - YARD.x0) * S, (YARD.n1 - (1185.4 - 0.342 * a + 0.9397 * b)) * S];
  let seed = 39;
  const rnd = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
  const track = (pts, alpha) => {
    for (const side of [-0.95, 0.95]) {
      g.strokeStyle = `rgba(0,0,0,${alpha})`;
      g.lineWidth = 0.45 * S;
      g.lineJoin = 'round';
      g.beginPath();
      pts.forEach(([a, b], i) => {
        const [pa, pb] = pts[Math.min(i + 1, pts.length - 1)], [qa, qb] = pts[Math.max(i - 1, 0)];
        const l = Math.hypot(pa - qa, pb - qb) || 1;
        g[i ? 'lineTo' : 'moveTo'](...at(a - (side * (pb - qb)) / l, b + (side * (pa - qa)) / l));
      });
      g.stroke();
    }
  };
  for (let k = 0; k < 5; k++) track(LOOP.map(([a, b]) => [a + (rnd() - 0.5) * 1.6, b + (rnd() - 0.5) * 1.6]), 0.1);
  for (let a = 4; a < 42; a += 3.6) {
    for (const [b0, b1] of [[1, -7], [-18, -27], [2, 11]]) track([[a + rnd(), b0], [a + rnd() * 0.6, (b0 + b1) / 2], [a, b1]], 0.13);
  }
  for (let i = 0; i < 160; i++) {
    const [px, py] = at(rnd() * 55, rnd() * 56 - 28), r = (0.3 + rnd() * rnd() * 2.2) * S;
    const grad = g.createRadialGradient(px, py, 0, px, py, r);
    grad.addColorStop(0, `rgba(0,0,0,${0.12 + rnd() * 0.3})`);
    grad.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = grad;
    g.fillRect(px - r, py - r, 2 * r, 2 * r);
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.NoColorSpace;
  return t;
}

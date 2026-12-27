// Shared math and constants for the gameplay simulation. No three.js here (node tests).
// Axes: three.js world (X east, Y up, Z south). Heading/yaw = rotation about +Y,
// forward = (sin h, 0, cos h), body +X = LEFT side (driver side), +Z = front.

export const STEP = 1 / 120;
export const G = 9.81;

export const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
export const lerp = (a, b, t) => a + (b - a) * t;
export const smooth = (rate, dt) => 1 - Math.exp(-rate * dt);
export const wrapAngle = (a) => Math.atan2(Math.sin(a), Math.cos(a));
export const approach = (v, target, d) => (v < target ? Math.min(v + d, target) : Math.max(v - d, target));

export const v3 = (x = 0, y = 0, z = 0) => ({ x, y, z });
export const dot = (a, b) => a.x * b.x + a.y * b.y + a.z * b.z;
export const add = (a, b, s = 1) => v3(a.x + b.x * s, a.y + b.y * s, a.z + b.z * s);
export const sub = (a, b) => v3(a.x - b.x, a.y - b.y, a.z - b.z);
export const cross = (a, b) => v3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
export const len = (a) => Math.hypot(a.x, a.y, a.z);
export const norm = (a) => {
  const l = len(a) || 1;
  return v3(a.x / l, a.y / l, a.z / l);
};

// Rotate vector by quaternion {x,y,z,w}; invRotate applies the conjugate.
export function rotate(q, v) {
  const tx = 2 * (q.y * v.z - q.z * v.y);
  const ty = 2 * (q.z * v.x - q.x * v.z);
  const tz = 2 * (q.x * v.y - q.y * v.x);
  return v3(
    v.x + q.w * tx + q.y * tz - q.z * ty,
    v.y + q.w * ty + q.z * tx - q.x * tz,
    v.z + q.w * tz + q.x * ty - q.y * tx,
  );
}
export const invRotate = (q, v) => rotate({ x: -q.x, y: -q.y, z: -q.z, w: q.w }, v);
export const quatFromYaw = (h) => ({ x: 0, y: Math.sin(h / 2), z: 0, w: Math.cos(h / 2) });
export function integrateQuat(q, w, dt) {
  const hx = w.x * dt * 0.5, hy = w.y * dt * 0.5, hz = w.z * dt * 0.5;
  const x = q.x + hx * q.w + hy * q.z - hz * q.y;
  const y = q.y + hy * q.w + hz * q.x - hx * q.z;
  const z = q.z + hz * q.w + hx * q.y - hy * q.x;
  const s = q.w - hx * q.x - hy * q.y - hz * q.z;
  const l = Math.hypot(x, y, z, s) || 1;
  q.x = x / l; q.y = y / l; q.z = z / l; q.w = s / l;
}
export function slerpQuat(a, b, t) {
  const s = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w < 0 ? -1 : 1;
  const x = lerp(a.x, b.x * s, t), y = lerp(a.y, b.y * s, t), z = lerp(a.z, b.z * s, t), w = lerp(a.w, b.w * s, t);
  const l = Math.hypot(x, y, z, w) || 1;
  return { x: x / l, y: y / l, z: z / l, w: w / l };
}

// Surface ids follow game/world/surface.png.
export const SURFACE_NAMES = ['grass', 'asphalt', 'cobble', 'gravel', 'forest', 'field', 'water', 'concrete', 'sand', 'marsh'];
// mu: peak grip, crr: rolling resistance, peak: slip angle (rad) of max lateral force,
// slide: fraction of peak grip left when fully sliding, rough: visual/camera rumble.
export const SURFACES = [
  { mu: 0.68, crr: 0.045, peak: 0.19, slide: 0.82, rough: 0.5 },
  { mu: 1.02, crr: 0.012, peak: 0.13, slide: 0.85, rough: 0.05 },
  { mu: 0.88, crr: 0.02, peak: 0.14, slide: 0.84, rough: 0.6 },
  { mu: 0.7, crr: 0.028, peak: 0.2, slide: 0.9, rough: 0.45 },
  { mu: 0.55, crr: 0.065, peak: 0.2, slide: 0.85, rough: 0.7 },
  { mu: 0.5, crr: 0.09, peak: 0.22, slide: 0.85, rough: 0.8 },
  { mu: 0.4, crr: 0.12, peak: 0.22, slide: 0.85, rough: 0.3 },
  { mu: 0.96, crr: 0.014, peak: 0.13, slide: 0.85, rough: 0.12 },
  { mu: 0.5, crr: 0.11, peak: 0.24, slide: 0.95, rough: 0.35 },
  { mu: 0.38, crr: 0.14, peak: 0.24, slide: 0.9, rough: 0.5 },
];

// Ground queries with safe fallbacks. yRef lets the host pick a bridge deck vs. the ground below it.
export function groundHeight(world, x, z, yRef) {
  const h = world.heightAt(x, z, yRef);
  return Number.isFinite(h) ? h : 0;
}
export function groundNormal(world, x, z, yRef) {
  const e = 0.4;
  const hx = groundHeight(world, x + e, z, yRef) - groundHeight(world, x - e, z, yRef);
  const hz = groundHeight(world, x, z + e, yRef) - groundHeight(world, x, z - e, yRef);
  return norm(v3(-hx, 2 * e, -hz));
}
export const surfaceId = (world, x, z) => {
  const id = world.surfaceAt ? world.surfaceAt(x, z) : 0;
  return SURFACES[id] ? id : 0;
};
// Depth of water above a point at height y.
export function waterDepth(world, x, z, y) {
  const w = world.waterAt ? world.waterAt(x, z) : null;
  return w && Number.isFinite(w.h) ? Math.max(0, w.h - y) : 0;
}

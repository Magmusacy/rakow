// Nearest drivable spot on the map's road axes (world.map.roads[].p = [x, n, h]).

import { wrapAngle, groundHeight, waterDepth } from './physics.js';
import { SPEC } from './car.js';
import { boxes, covers, inside } from './bounds.js';

const SKIP = new Set(['path', 'footway', 'steps']);

// Returns { x, z, heading } in the right-hand lane, free of obstacles and water, or null.
export function nearestRoad(world, colliders, from, limit = world.limit ?? 900, spec = SPEC) {
  const found = [];
  for (const road of world.map?.roads ?? []) {
    if (SKIP.has(road.hw ?? road.kind) || (road.w ?? 4) < 2.4) continue;
    for (let i = 0; i + 1 < road.p.length; i++) {
      const ax = road.p[i][0], az = -road.p[i][1], bx = road.p[i + 1][0], bz = -road.p[i + 1][1];
      const dx = bx - ax, dz = bz - az, len = Math.hypot(dx, dz);
      if (len < 0.01) continue;
      const t0 = Math.min(1, Math.max(0, ((from.x - ax) * dx + (from.z - az) * dz) / (len * len)));
      // The closest point and a few further along, in case the closest one is occupied or flooded.
      for (const shift of [0, 4, -4, 10, -10]) {
        const t = Math.min(1, Math.max(0, t0 + shift / len));
        const x = ax + dx * t, z = az + dz * t;
        found.push({ x, z, d: Math.hypot(x - from.x, z - from.z), dx: dx / len, dz: dz / len, w: road.w ?? 4 });
      }
    }
  }
  found.sort((a, b) => a.d - b.d);
  for (const c of found) {
    let heading = Math.atan2(c.dx, c.dz);
    if (Math.abs(wrapAngle(heading - from.heading)) > Math.PI / 2) heading = wrapAngle(heading + Math.PI);
    const lane = c.w > 4.4 ? c.w / 4 - 0.4 : 0;
    const x = c.x - Math.cos(heading) * lane, z = c.z + Math.sin(heading) * lane;
    const square = Math.abs(x) <= limit - 25 && Math.abs(z) <= limit - 25;
    if (!square && !(world.extra && covers(boxes(world), x, z, 6) && inside(world.extra, x, z))) continue;
    const y = groundHeight(world, x, z);
    if (waterDepth(world, x, z, y) > 0.2) continue;
    if (colliders?.resolveObb({ x, z, heading }, spec.halfLength, spec.halfWidth, y + 0.3, y + spec.height - .08).length) continue;
    return { x, z, heading };
  }
  return null;
}

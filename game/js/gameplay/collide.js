// Static + dynamic 2.5D collision world with a spatial hash. Items come in data coords (x, n);
// everything here works in three.js world coords (x, z = -n).

const CELL = 4;
const key = (ix, iz) => (ix + 8192) * 16384 + (iz + 8192);

function prepare(item, id) {
  const it = { t: item.t, id: id ?? item.id, h0: item.h0 ?? -1e9, h1: item.h1 ?? 1e9, stamp: 0, cells: [] };
  if (item.t === 'cyl') {
    it.cx = item.c[0]; it.cz = -item.c[1]; it.r = item.r;
    it.minx = it.cx - it.r; it.maxx = it.cx + it.r; it.minz = it.cz - it.r; it.maxz = it.cz + it.r;
  } else {
    let pts;
    if (item.t === 'seg') {
      it.ax = item.a[0]; it.az = -item.a[1]; it.bx = item.b[0]; it.bz = -item.b[1]; it.r = item.r ?? 0.05;
      const dx = it.bx - it.ax, dz = it.bz - it.az, l = Math.hypot(dx, dz) || 1e-9;
      const ux = (dx / l) * it.r, uz = (dz / l) * it.r;
      // Rectangle used for ray casts.
      pts = [
        [it.ax - ux - uz, it.az - uz + ux], [it.bx + ux - uz, it.bz + uz + ux],
        [it.bx + ux + uz, it.bz + uz - ux], [it.ax - ux + uz, it.az - uz - ux],
      ];
    } else {
      pts = item.p.map(([x, n]) => [x, -n]);
      const f = pts[0], l = pts[pts.length - 1];
      if (pts.length > 3 && f[0] === l[0] && f[1] === l[1]) pts.pop();
      it.r = 0;
    }
    it.pts = pts;
    it.minx = Math.min(...pts.map((p) => p[0])); it.maxx = Math.max(...pts.map((p) => p[0]));
    it.minz = Math.min(...pts.map((p) => p[1])); it.maxz = Math.max(...pts.map((p) => p[1]));
  }
  return it;
}

function inPoly(pts, x, z) {
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const a = pts[i], b = pts[j];
    if (a[1] > z !== b[1] > z && x < ((b[0] - a[0]) * (z - a[1])) / (b[1] - a[1]) + a[0]) inside = !inside;
  }
  return inside;
}

function closestOnSeg(ax, az, bx, bz, x, z) {
  const dx = bx - ax, dz = bz - az;
  const l2 = dx * dx + dz * dz;
  let t = l2 > 0 ? ((x - ax) * dx + (z - az) * dz) / l2 : 0;
  t = t < 0 ? 0 : t > 1 ? 1 : t;
  return [ax + dx * t, az + dz * t, t];
}

function closestOnPoly(pts, x, z) {
  let best = null, bd = Infinity;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const c = closestOnSeg(pts[j][0], pts[j][1], pts[i][0], pts[i][1], x, z);
    const d = (c[0] - x) ** 2 + (c[1] - z) ** 2;
    if (d < bd) { bd = d; best = c; }
  }
  return [best[0], best[1], Math.sqrt(bd)];
}

// Push needed to move a circle (x,z,r) out of one item: [nx, nz, depth] or null.
function circleContact(it, x, z, r) {
  if (it.t === 'poly') {
    const [cx, cz, d] = closestOnPoly(it.pts, x, z);
    const inside = inPoly(it.pts, x, z);
    if (!inside && d >= r) return null;
    if (d < 1e-6) return [1, 0, r];
    const s = inside ? -1 : 1;
    return [((x - cx) / d) * s, ((z - cz) / d) * s, inside ? d + r : r - d];
  }
  let cx = it.cx, cz = it.cz;
  if (it.t === 'seg') [cx, cz] = closestOnSeg(it.ax, it.az, it.bx, it.bz, x, z);
  const dx = x - cx, dz = z - cz, d = Math.hypot(dx, dz), R = r + it.r;
  if (d >= R) return null;
  if (d < 1e-6) {
    if (it.t === 'seg') {
      const sx = it.bx - it.ax, sz = it.bz - it.az, l = Math.hypot(sx, sz) || 1;
      return [-sz / l, sx / l, R];
    }
    return [1, 0, R];
  }
  return [dx / d, dz / d, R - d];
}

export class Colliders {
  constructor(list = []) {
    this.grid = new Map();
    this.byId = new Map();
    this.stamp = 0;
    this.count = 0;
    for (const item of list) this.add(item);
  }

  add(item, id) {
    const it = prepare(item, id);
    if (!Number.isFinite(it.minx + it.maxx + it.minz + it.maxz)) return null;
    for (let ix = Math.floor(it.minx / CELL); ix <= Math.floor(it.maxx / CELL); ix++) {
      for (let iz = Math.floor(it.minz / CELL); iz <= Math.floor(it.maxz / CELL); iz++) {
        const k = key(ix, iz);
        let cell = this.grid.get(k);
        if (!cell) this.grid.set(k, (cell = []));
        cell.push(it);
        it.cells.push(cell);
      }
    }
    if (it.id !== undefined) {
      let group = this.byId.get(it.id);
      if (!group) this.byId.set(it.id, (group = []));
      group.push(it);
    }
    this.count++;
    return it;
  }

  remove(id) {
    for (const it of this.byId.get(id) ?? []) {
      for (const cell of it.cells) cell.splice(cell.indexOf(it), 1);
      this.count--;
    }
    this.byId.delete(id);
  }

  // Replace (or with null remove) every item carrying this id.
  setDynamic(id, item) {
    this.remove(id);
    if (item) this.add(item, id);
  }

  query(minx, minz, maxx, maxz, yMin = -1e9, yMax = 1e9) {
    const out = [];
    const stamp = ++this.stamp;
    for (let ix = Math.floor(minx / CELL); ix <= Math.floor(maxx / CELL); ix++) {
      for (let iz = Math.floor(minz / CELL); iz <= Math.floor(maxz / CELL); iz++) {
        const cell = this.grid.get(key(ix, iz));
        if (!cell) continue;
        for (const it of cell) {
          if (it.stamp === stamp) continue;
          it.stamp = stamp;
          if (it.h1 <= yMin || it.h0 >= yMax) continue;
          if (it.maxx < minx || it.minx > maxx || it.maxz < minz || it.minz > maxz) continue;
          out.push(it);
        }
      }
    }
    return out;
  }

  resolveCircle(x, z, r, yMin, yMax) {
    let hit = false, nx = 0, nz = 0;
    for (let iter = 0; iter < 4; iter++) {
      let moved = false;
      for (const it of this.query(x - r, z - r, x + r, z + r, yMin, yMax)) {
        if (it.ghost) continue;
        const c = circleContact(it, x, z, r);
        if (!c) continue;
        x += c[0] * c[2]; z += c[1] * c[2];
        nx += c[0]; nz += c[1];
        hit = moved = true;
      }
      if (!moved) break;
    }
    const l = Math.hypot(nx, nz) || 1;
    return { x, z, hit, nx: nx / l, nz: nz / l };
  }

  // Contacts of an oriented box (pose {x,z,heading}, half length along heading, half width).
  // Normals point from the obstacle into the box.
  resolveObb(pose, halfL, halfW, yMin, yMax) {
    const fx = Math.sin(pose.heading), fz = Math.cos(pose.heading);
    const lx = fz, lz = -fx; // left axis
    const ex = Math.abs(fx) * halfL + Math.abs(lx) * halfW;
    const ez = Math.abs(fz) * halfL + Math.abs(lz) * halfW;
    const items = this.query(pose.x - ex, pose.z - ez, pose.x + ex, pose.z + ez, yMin, yMax).filter((it) => !it.ghost);
    const out = [];
    if (!items.length) return out;
    // Perimeter probe points (u = left, v = forward).
    const probes = [];
    for (const v of [-1, -0.5, 0, 0.5, 1]) for (const u of [-1, 1]) probes.push([u * halfW, v * halfL]);
    probes.push([0, halfL], [0, -halfL]);
    const P = probes.map(([u, v]) => [pose.x + lx * u + fx * v, pose.z + lz * u + fz * v]);
    const push = (px, pz, nx, nz, depth) => out.push({ px, pz, nx, nz, depth });

    // An obstacle point (circle of radius r) against the box.
    const pointVsBox = (x, z, r) => {
      const dx = x - pose.x, dz = z - pose.z;
      const u = dx * lx + dz * lz, v = dx * fx + dz * fz;
      const du = halfW - Math.abs(u), dv = halfL - Math.abs(v);
      if (du > 0 && dv > 0) {
        if (du < dv) {
          const s = u > 0 ? -1 : 1;
          push(x, z, lx * s, lz * s, du + r);
        } else {
          const s = v > 0 ? -1 : 1;
          push(x, z, fx * s, fz * s, dv + r);
        }
        return;
      }
      if (r <= 0) return;
      const cu = Math.max(-halfW, Math.min(halfW, u)), cv = Math.max(-halfL, Math.min(halfL, v));
      const d = Math.hypot(u - cu, v - cv);
      if (d >= r || d < 1e-9) return;
      const qx = pose.x + lx * cu + fx * cv, qz = pose.z + lz * cu + fz * cv;
      push(qx, qz, (qx - x) / d, (qz - z) / d, r - d);
    };

    for (const it of items) {
      if (it.t === 'cyl') {
        pointVsBox(it.cx, it.cz, it.r);
      } else if (it.t === 'seg') {
        const sx = it.bx - it.ax, sz = it.bz - it.az, l = Math.hypot(sx, sz) || 1e-9;
        let mx = -sz / l, mz = sx / l;
        if ((pose.x - it.ax) * mx + (pose.z - it.az) * mz < 0) { mx = -mx; mz = -mz; }
        for (const [px, pz] of P) {
          const t = ((px - it.ax) * sx + (pz - it.az) * sz) / (l * l);
          const signed = (px - it.ax) * mx + (pz - it.az) * mz;
          if (t >= 0 && t <= 1) {
            // Deeper than the box is wide means the wall belongs to someone else's side.
            if (signed < it.r && signed > -halfW * 2) push(px, pz, mx, mz, it.r - signed);
          } else {
            const qx = t < 0 ? it.ax : it.bx, qz = t < 0 ? it.az : it.bz;
            const d = Math.hypot(px - qx, pz - qz);
            if (d < it.r && d > 1e-9) push(px, pz, (px - qx) / d, (pz - qz) / d, it.r - d);
          }
        }
        pointVsBox(it.ax, it.az, it.r);
        pointVsBox(it.bx, it.bz, it.r);
      } else {
        for (const [px, pz] of P) {
          if (px < it.minx || px > it.maxx || pz < it.minz || pz > it.maxz || !inPoly(it.pts, px, pz)) continue;
          const [cx, cz, d] = closestOnPoly(it.pts, px, pz);
          if (d > 1e-6) push(px, pz, (cx - px) / d, (cz - pz) / d, d);
        }
        for (const [vx, vz] of it.pts) pointVsBox(vx, vz, 0);
      }
    }
    return out;
  }

  // First fraction (0..1] along a pose sweep where the box touches something, else null.
  sweepBox(from, to, halfL, halfW, yMin, yMax) {
    const dist = Math.hypot(to.x - from.x, to.z - from.z) + Math.abs(to.heading - from.heading) * halfL;
    const n = Math.max(1, Math.ceil(dist / (halfW * 0.5)));
    for (let i = 1; i <= n; i++) {
      const t = i / n;
      const pose = {
        x: from.x + (to.x - from.x) * t,
        z: from.z + (to.z - from.z) * t,
        heading: from.heading + (to.heading - from.heading) * t,
      };
      const contacts = this.resolveObb(pose, halfL, halfW, yMin, yMax);
      if (contacts.length) return { t, pose, contacts };
    }
    return null;
  }

  // Distance along a ray to the first solid, or max. Direction need not be normalised.
  raycast(ox, oy, oz, dx, dy, dz, max) {
    const dl = Math.hypot(dx, dy, dz);
    if (!dl) return max;
    dx /= dl; dy /= dl; dz /= dl;
    let best = max;
    const test = (it) => {
      let yEnter = -Infinity, yExit = Infinity;
      if (Math.abs(dy) > 1e-9) {
        const a = (it.h0 - oy) / dy, b = (it.h1 - oy) / dy;
        yEnter = Math.min(a, b); yExit = Math.max(a, b);
      } else if (oy < it.h0 || oy > it.h1) return;
      const hit = (t0, t1) => {
        const s = Math.max(t0, yEnter, 0), e = Math.min(t1, yExit);
        if (s <= e && s < best) best = s;
      };
      if (it.t === 'cyl') {
        const a = dx * dx + dz * dz;
        const px = ox - it.cx, pz = oz - it.cz;
        if (a < 1e-12) {
          if (px * px + pz * pz <= it.r * it.r) hit(0, Infinity);
          return;
        }
        const b = px * dx + pz * dz, c = px * px + pz * pz - it.r * it.r;
        const disc = b * b - a * c;
        if (disc >= 0) hit((-b - Math.sqrt(disc)) / a, (-b + Math.sqrt(disc)) / a);
        return;
      }
      const ts = inPoly(it.pts, ox, oz) ? [0] : [];
      for (let i = 0, j = it.pts.length - 1; i < it.pts.length; j = i++) {
        const a = it.pts[j], b = it.pts[i];
        const sx = b[0] - a[0], sz = b[1] - a[1];
        const den = dx * sz - dz * sx;
        if (Math.abs(den) < 1e-12) continue;
        const t = ((a[0] - ox) * sz - (a[1] - oz) * sx) / den;
        const s = ((a[0] - ox) * dz - (a[1] - oz) * dx) / den;
        if (t > 0 && s >= 0 && s <= 1) ts.push(t);
      }
      ts.sort((a, b) => a - b);
      for (let i = 0; i < ts.length; i += 2) hit(ts[i], ts[i + 1] ?? Infinity);
    };
    // Walk the ray in cell-sized chunks.
    const seen = new Set();
    for (let t = 0; t < best; t += CELL) {
      const t1 = Math.min(best, t + CELL);
      const ax = ox + dx * t, az = oz + dz * t, bx = ox + dx * t1, bz = oz + dz * t1;
      for (const it of this.query(Math.min(ax, bx), Math.min(az, bz), Math.max(ax, bx), Math.max(az, bz))) {
        if (seen.has(it)) continue;
        seen.add(it);
        test(it);
      }
    }
    return best;
  }

  // Is this item within r of the point (in plan)?
  near(it, x, z, r) { return !!circleContact(it, x, z, r); }

  // How far a ball of this radius travels before touching something. An item the ball already
  // touches at the start still stops it from going closer, so it can never slip through.
  spherecast(ox, oy, oz, dx, dy, dz, max, radius) {
    const dl = Math.hypot(dx, dy, dz);
    if (!dl) return max;
    dx /= dl; dy /= dl; dz /= dl;
    const ex = ox + dx * max, ez = oz + dz * max;
    const items = this.query(Math.min(ox, ex) - radius, Math.min(oz, ez) - radius, Math.max(ox, ex) + radius, Math.max(oz, ez) + radius,
      Math.min(oy, oy + dy * max) - radius, Math.max(oy, oy + dy * max) + radius);
    if (!items.length) return max;
    // Distance from a point to an item's surface, ignoring items above or below it.
    const clearance = (it, x, y, z, r) => {
      if (y <= it.h0 - r || y >= it.h1 + r) return Infinity;
      const c = circleContact(it, x, z, radius + 0.01);
      return c ? radius + 0.01 - c[2] : Infinity;
    };
    const limits = items.map((it) => Math.max(0.01, Math.min(radius, clearance(it, ox, oy, oz, radius) - 0.02)));
    const touching = (t) => {
      const x = ox + dx * t, y = oy + dy * t, z = oz + dz * t;
      return items.some((it, i) => clearance(it, x, y, z, limits[i]) < limits[i]);
    };
    const step = Math.max(0.05, radius * 0.6);
    for (let prev = 0, t = step; ; prev = t, t += step) {
      const at = Math.min(t, max);
      if (touching(at)) {
        let lo = prev, hi = at;
        for (let k = 0; k < 5; k++) { const mid = (lo + hi) / 2; if (touching(mid)) hi = mid; else lo = mid; }
        return lo;
      }
      if (at >= max) return max;
    }
  }
}

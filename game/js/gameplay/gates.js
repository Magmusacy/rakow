// Swinging and sliding gates. A gate from world.gates:
// { id, x, z (three.js world coords, middle of the opening), axis: heading of the closed gate line
//   (number, direction (sin a, cos a)) or [ax, az], width=4.2, openAngle=1.75 (rad, sign = swing side),
//   h0, h1, leaves?: [{ hinge:[x,z], tip:[x,z], sign?, node?, slide?:[dx,dz] }], colliderIds?: [] }
// A leaf with `slide` moves by slide * |angle| instead of turning; give such a gate openAngle 1.
// Leaf angle (rad about +Y, 0 = closed) is published in gate.leaves[i].angle and applied to leaf.node.
// Closed leaves live in the collider grid as dynamic segments "gate:<id>:<i>".

import { clamp } from './physics.js';

const OPEN_TIME = 2.4;

export class Gates {
  constructor(list = [], colliders = null) {
    this.colliders = colliders;
    this.events = [];
    this.list = list.map((g, n) => this.prepare(g, n));
  }

  prepare(g, n) {
    g.id ??= `g${n}`;
    g.openAngle ??= 1.75;
    g.h0 ??= -50; g.h1 ??= 400;
    const a = Array.isArray(g.axis) ? Math.atan2(g.axis[0], g.axis[1]) : g.axis ?? 0;
    const ax = Math.sin(a), az = Math.cos(a), half = (g.width ?? 4.2) / 2;
    g.vehicle ??= (g.width ?? 4.2) >= 2.2; // a wicket is for people only
    if (!g.leaves?.length || !g.leaves[0].hinge) {
      const nodes = g.leaves ?? [];
      g.leaves = [-1, 1].map((s, i) => ({
        hinge: [g.x + ax * half * s, g.z + az * half * s],
        tip: [g.x + ax * 0.02 * s, g.z + az * 0.02 * s],
        node: nodes[i]?.node ?? (nodes[i]?.isObject3D ? nodes[i] : undefined),
      }));
    }
    g.leaves.forEach((leaf, i) => {
      leaf.sign ??= i === 0 ? 1 : -1;
      leaf.angle = 0;
      if (leaf.node) leaf.baseRotation = leaf.node.rotation.y;
      if (leaf.node && leaf.slide) leaf.basePosition = leaf.node.position.clone();
    });
    // Static closed-gate colliders are replaced by the moving ones.
    for (const id of g.colliderIds ?? []) this.colliders?.remove(id);
    g.t = 0; g.target = 0; g.dir = 1;
    this.sync(g);
    return g;
  }

  leafSegment(leaf, angle) {
    const [hx, hz] = leaf.hinge;
    if (leaf.slide) {
      const k = Math.abs(angle), [sx, sz] = leaf.slide;
      return [[hx + sx * k, hz + sz * k], [leaf.tip[0] + sx * k, leaf.tip[1] + sz * k]];
    }
    const dx = leaf.tip[0] - hx, dz = leaf.tip[1] - hz;
    const c = Math.cos(angle), s = Math.sin(angle);
    // Rotation about +Y.
    return [[hx, hz], [hx + dx * c + dz * s, hz - dx * s + dz * c]];
  }

  sync(g) {
    const eased = g.t * g.t * (3 - 2 * g.t);
    g.leaves.forEach((leaf, i) => {
      leaf.angle = leaf.sign * g.dir * g.openAngle * eased;
      if (leaf.node && leaf.slide) {
        const k = Math.abs(leaf.angle);
        leaf.node.position.set(leaf.basePosition.x + leaf.slide[0] * k, leaf.basePosition.y, leaf.basePosition.z + leaf.slide[1] * k);
        leaf.node.updateMatrix?.(); // the loader switches matrixAutoUpdate off
      } else if (leaf.node) leaf.node.rotation.y = leaf.baseRotation + leaf.angle;
      const [a, b] = this.leafSegment(leaf, leaf.angle);
      // A leaf that is not shut never holds a car: it could wedge it between the posts.
      // It stays in the grid as a ghost, which only the camera feels.
      this.colliders?.setDynamic(`gate:${g.id}:${i}`, { ghost: g.t > 0, t: 'seg', a: [a[0], -a[1]], b: [b[0], -b[1]], r: 0.05, h0: g.h0, h1: g.h1 });
    });
  }

  // approaching: state of a car still rolling towards the gate; the leaves then swing away from it.
  toggle(g, open = g.target === 0, approaching = null) {
    const target = open ? 1 : 0;
    if (g.target === target) return;
    if (g.t === 0) g.prefer = approaching && this.swingsTowards(g, approaching.position) ? -1 : 1;
    g.target = target;
    this.events.push({ type: 'gate', id: g.id, action: open ? 'open' : 'close', x: g.x, z: g.z });
  }

  // Is (x, z) on the side of the gate that the designed swing moves into?
  swingsTowards(g, at) {
    const leaf = g.leaves[0];
    const [hinge, tip] = this.leafSegment(leaf, 0);
    const moved = this.leafSegment(leaf, leaf.sign * g.openAngle * 0.5)[1];
    const nx = -(tip[1] - hinge[1]), nz = tip[0] - hinge[0];
    return (nx * (moved[0] - tip[0]) + nz * (moved[1] - tip[1])) * (nx * (at.x - g.x) + nz * (at.z - g.z)) > 0;
  }

  // Closest gate whose middle is within range of (x, z).
  nearest(x, z, range) {
    let best = null, bd = range;
    for (const g of this.list) {
      const d = Math.hypot(g.x - x, g.z - z);
      if (d < bd) { bd = d; best = g; }
    }
    return best;
  }

  // Nothing in the opening or in the way of the closing leaves.
  clear(g, blockers) {
    return !this.hits(g, 0, blockers) && !this.sweepBlocked(g, g.dir, blockers);
  }

  // Does a blocker stand anywhere in the sweep of the opening leaves?
  sweepBlocked(g, dir, blockers) {
    for (let k = 1; k <= 8; k++) if (this.hits(g, dir * g.openAngle * (k / 8), blockers)) return true;
    return false;
  }

  hits(g, angle, blockers) {
    return g.leaves.some((leaf) => {
      const [a, b] = this.leafSegment(leaf, leaf.sign * angle);
      const dx = b[0] - a[0], dz = b[1] - a[1], l2 = dx * dx + dz * dz || 1;
      return blockers.some(([x, z, r]) => {
        const k = clamp(((x - a[0]) * dx + (z - a[1]) * dz) / l2, 0.1, 1);
        return Math.hypot(x - a[0] - dx * k, z - a[1] - dz * k) < r;
      });
    });
  }

  // blockers: circles [x, z, r] that stop a moving leaf.
  update(dt, blockers = []) {
    for (const g of this.list) {
      if (g.t === g.target && !g.retreat) continue;
      // A car already in the way: swing to the other side instead of jamming on the bonnet.
      if (g.t === 0) g.retreat = false;
      if (g.t === 0) {
        const want = g.prefer ?? 1;
        g.dir = this.sweepBlocked(g, want, blockers) && !this.sweepBlocked(g, -want, blockers) ? -want : want;
      }
      const t = clamp(g.t + (g.retreat ? -1 : Math.sign(g.target - g.t)) * (dt / OPEN_TIME), 0, 1);
      const blocked = this.hits(g, g.dir * g.openAngle * t * t * (3 - 2 * t), blockers);
      if (blocked && !g.retreat) {
        // Jammed while opening: after a moment back off, so the next try goes the other way.
        g.jam = (g.jam ?? 0) + dt;
        if (g.jam > 0.4 && g.target === 1 && !this.sweepBlocked(g, -g.dir, blockers)) { g.retreat = true; g.jam = 0; continue; }
        // Blocked both ways: an opening gate still opens, whatever stands there.
        if (g.jam < 0.8 || g.target !== 1) continue;
      } else g.jam = 0;
      g.t = t;
      this.sync(g);
    }
  }
}

// Granice jazdy: kwadrat ±limit plus prostokąty z world.extra ([x0, z0, x1, z1] w układzie three).
export const boxes = (world, limit = world.limit ?? 900) => [[-limit, -limit, limit, limit], ...(world.extra ?? [])];
const has = (b, x, z, m = 0) => x >= b[0] + m && x <= b[2] - m && z >= b[1] + m && z <= b[3] - m;

export const inside = (list, x, z) => list.some((b) => has(b, x, z));

// Najbliższy punkt sumy prostokątów.
export function clampTo(list, x, z) {
  let best = null, bd = Infinity;
  for (const b of list) {
    const cx = Math.min(Math.max(x, b[0]), b[2]), cz = Math.min(Math.max(z, b[1]), b[3]);
    const d = (cx - x) ** 2 + (cz - z) ** 2;
    if (d < bd) { bd = d; best = { x: cx, z: cz }; }
  }
  return best;
}

// Ile da się jeszcze przejechać wzdłuż osi (axis 'x' | 'z', side ±1); ujemne = już poza granicą.
export function room(list, x, z, axis, side) {
  const a = axis === 'x' ? 0 : 1, at = a ? z : x, other = a ? x : z;
  if (!inside(list, x, z)) {
    const q = clampTo(list, x, z), back = (q[axis] - at) * side;
    return q[axis] === at ? Infinity : back;
  }
  let reach = at;
  for (let grown = true; grown; ) {
    grown = false;
    for (const b of list) {
      if (other < b[1 - a] || other > b[3 - a] || reach < b[a] - 1e-6 || reach > b[a + 2] + 1e-6) continue;
      const end = side > 0 ? b[a + 2] : b[a];
      if ((end - reach) * side > 1e-6) { reach = end; grown = true; }
    }
  }
  return (reach - at) * side;
}

// Czy punkt leży co najmniej m metrów od granicy sumy.
export const covers = (list, x, z, m) => [[m, 0], [-m, 0], [0, m], [0, -m]].every(([dx, dz]) => inside(list, x + dx, z + dz));

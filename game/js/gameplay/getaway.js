// Zlecenie poboczne „Zielone Audi przy cmentarzu”: stan i trasy. Bez three.js, testy w getaway.test.mjs.
// away -> arriving -> parked -> scene -> fled -> away (gracz odszedł, można powtórzyć)
const KEY = 'rakow.cmentarz', NEXT = {away: ['arriving', 'parked'], arriving: ['parked'], parked: ['scene'], scene: ['fled'], fled: ['away']};

export class Getaway {
  constructor(storage = globalThis.localStorage) {
    this.storage = storage; this.state = 'away'; this.times = 0;
    try { this.times = JSON.parse(storage?.getItem(KEY) || 'null')?.n | 0; } catch {}
  }
  to(state) {
    if (!NEXT[this.state].includes(state)) return false;
    this.state = state;
    if (state === 'fled') { this.times++; try { this.storage?.setItem(KEY, JSON.stringify({n: this.times})); } catch {} }
    return true;
  }
  get fresh() { return this.times === 0; }
}

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

// Linia łamana przesunięta o `off` metrów w prawo od kierunku jazdy.
export const right = (p, off) => p.map((q, i) => {
  const a = p[Math.max(0, i - 1)], b = p[Math.min(p.length - 1, i + 1)], l = dist(a, b) || 1;
  return [q[0] + (b[1] - a[1]) / l * off, q[1] - (b[0] - a[0]) / l * off];
});

// Gładka trasa co ok. `step` m przez podane punkty (Catmull-Rom), z długością łuku.
export function path(points, step = 1) {
  const p = [];
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[Math.max(0, i - 1)], b = points[i], c = points[i + 1], d = points[Math.min(points.length - 1, i + 2)], n = Math.max(1, Math.ceil(dist(b, c) / step));
    for (let k = 0; k < n; k++) {
      const t = k / n, f = j => .5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3);
      p.push([f(0), f(1)]);
    }
  }
  p.push([...points.at(-1)]);
  return measure(p);
}
const measure = p => { const s = [0]; for (let i = 1; i < p.length; i++) s.push(s[i - 1] + dist(p[i], p[i - 1])); return {p, s, len: s.at(-1)}; };

export function along({p, s, len}, at) {
  at = Math.min(len, Math.max(0, at)); let a = 0, b = s.length - 1;
  while (b - a > 1) { const c = a + b >> 1; if (s[c] <= at) a = c; else b = c; }
  const k = (at - s[a]) / (s[b] - s[a] || 1); return [p[a][0] + (p[b][0] - p[a][0]) * k, p[a][1] + (p[b][1] - p[a][1]) * k];
}

// Ominięcie stojącej przeszkody (auta gracza): trasa wybrzusza się w bok, końce zostają na miejscu.
export function dodge(line, spot, gap = 2.7) {
  let i = 0; line.p.forEach((q, k) => { if (dist(q, spot) < dist(line.p[i], spot)) i = k; });
  const near = dist(line.p[i], spot); if (near >= gap) return line;
  const a = line.p[Math.max(0, i - 1)], b = line.p[Math.min(line.p.length - 1, i + 1)], l = dist(a, b) || 1, r = [(b[1] - a[1]) / l, -(b[0] - a[0]) / l];
  const side = (spot[0] - line.p[i][0]) * r[0] + (spot[1] - line.p[i][1]) * r[1], push = -(side >= 0 ? 1 : -1) * (gap - near);
  return measure(line.p.map((q, k) => { const w = Math.exp(-(((line.s[k] - line.s[i]) / 7) ** 2)) * Math.min(1, line.s[k] / 5, (line.len - line.s[k]) / 5); return [q[0] + r[0] * push * w, q[1] + r[1] * push * w]; }));
}

// Pierwsze miejsce postoju, którego nie zajmuje auto gracza.
export const freeSpot = (spots, taken, gap = 8) => { const i = spots.findIndex(s => dist(s, taken) >= gap); return i < 0 ? 0 : i; };

// Szmaciana lalka: 13 punktów (Verlet) połączonych kośćmi. Czysta matematyka, bez three.js.
// Punkty: biodra, barki, głowa, łokcie, dłonie, kolana, stopy; l = lewa strona postaci.
export const POINTS = ['hip_l', 'hip_r', 'sh_l', 'sh_r', 'head', 'el_l', 'el_r', 'ha_l', 'ha_r', 'kn_l', 'kn_r', 'fo_l', 'fo_r'];
const RADIUS = {hip_l: .11, hip_r: .11, sh_l: .09, sh_r: .09, head: .11, el_l: .045, el_r: .045, ha_l: .045, ha_r: .045, kn_l: .06, kn_r: .06, fo_l: .06, fo_r: .06};
const BONES = [['hip_l', 'hip_r'], ['sh_l', 'sh_r'], ['hip_l', 'sh_l'], ['hip_r', 'sh_r'], ['hip_l', 'sh_r'], ['hip_r', 'sh_l'], ['head', 'sh_l'], ['head', 'sh_r'],
  ['sh_l', 'el_l'], ['sh_r', 'el_r'], ['el_l', 'ha_l'], ['el_r', 'ha_r'], ['hip_l', 'kn_l'], ['hip_r', 'kn_r'], ['kn_l', 'fo_l'], ['kn_r', 'fo_r']];
// najmniejsze odległości, jako część długości w pozycji stojącej: stawy nie składają się na płasko
const LIMITS = [['head', 'hip_l', .8], ['head', 'hip_r', .8], ['hip_l', 'fo_l', .42], ['hip_r', 'fo_r', .42], ['sh_l', 'ha_l', .35], ['sh_r', 'ha_r', .35], ['sh_l', 'kn_l', .42], ['sh_r', 'kn_r', .42]];
const G = 9.81, STEP = 1 / 120;
const sub = (a, b) => ({x: a.x - b.x, y: a.y - b.y, z: a.z - b.z});
const cross = (a, b) => ({x: a.y * b.z - a.z * b.y, y: a.z * b.x - a.x * b.z, z: a.x * b.y - a.y * b.x});
const unit = a => { const l = Math.hypot(a.x, a.y, a.z) || 1; return {x: a.x / l, y: a.y / l, z: a.z / l}; };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

export class Ragdoll {
  // pose: {nazwa: {x, y, z}}; env: ground(x, z, y), push(x, z, r, y) -> {x, z}, water(x, z) -> poziom | null
  constructor(pose, env, random = Math.random) {
    this.env = env; this.random = random; this.p = {}; this.o = {};
    for (const n of POINTS) { this.p[n] = {...pose[n]}; this.o[n] = {...pose[n]}; }
    const len = (a, b) => Math.hypot(...Object.values(sub(pose[a], pose[b])));
    this.bones = BONES.map(([a, b]) => [a, b, len(a, b)]);
    const leg = len('hip_l', 'kn_l') + len('kn_l', 'fo_l'), arm = len('sh_l', 'el_l') + len('el_l', 'ha_l'), trunk = len('hip_l', 'sh_l');
    const full = {fo: leg, ha: arm, kn: trunk + len('hip_l', 'kn_l'), he: trunk + .22};
    this.limits = LIMITS.map(([a, b, k]) => [a, b, k * full[(a === 'head' ? a : b).slice(0, 2)]]);
    this.time = 0; this.rest = 0; this.acc = 0; this.hits = []; this.peak = -1e9; this.wet = false;
  }

  // Zderzenie z autem jadącym z prędkością (vx, vz): wysoki, przesadzony lot z fikołkiem.
  launch(vx, vz) {
    const s = Math.hypot(vx, vz), d = s > .01 ? {x: vx / s, y: 0, z: vz / s} : {x: 0, y: 0, z: 1}, c = this.center();
    const out = Math.min(1.2 + s * .95, 21), up = clamp(1.3 + s * .5, 1.6, 8.6), spin = clamp(1.5 + s * .55, 2, 9.5), twist = (this.random() - .5) * Math.min(7, s);
    // nogi podcięte w kierunku jazdy, głowa leci w stronę auta
    const w = {x: -d.z * spin, y: twist, z: d.x * spin};
    for (const n of POINTS) {
      const r = sub(this.p[n], c), t = cross(w, r), k = /^(ha|fo|el)/.test(n) ? Math.min(2.2, s * .25) : 0, j = () => (this.random() - .5) * 2 * k;
      this.kick(n, d.x * out + t.x + j(), up + t.y + j(), d.z * out + t.z + j());
    }
    this.time = this.rest = 0; this.peak = -1e9;
  }
  kick(n, x, y, z) { const p = this.p[n]; this.o[n] = {x: p.x - x * STEP, y: p.y - y * STEP, z: p.z - z * STEP}; }
  center() { const {hip_l: a, hip_r: b, sh_l: c, sh_r: d} = this.p; return {x: (a.x + b.x + c.x + d.x) / 4, y: (a.y + b.y + c.y + d.y) / 4, z: (a.z + b.z + c.z + d.z) / 4}; }
  hips() { const {hip_l: a, hip_r: b} = this.p; return {x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, z: (a.z + b.z) / 2}; }
  // osie tułowia: lewo, góra (ku głowie), przód (klatka piersiowa)
  frame() {
    const {hip_l: a, hip_r: b, sh_l: c, sh_r: d} = this.p;
    const left = unit({x: a.x + c.x - b.x - d.x, y: a.y + c.y - b.y - d.y, z: a.z + c.z - b.z - d.z}), up = unit({x: c.x + d.x - a.x - b.x, y: c.y + d.y - a.y - b.y, z: c.z + d.z - a.z - b.z});
    return {left, up, front: unit(cross(left, up))};
  }
  speed() { let s = 0; for (const n of ['hip_l', 'hip_r', 'sh_l', 'sh_r', 'head']) s = Math.max(s, Math.hypot(...Object.values(sub(this.p[n], this.o[n]))) / STEP); return s; }

  update(dt) {
    this.acc = Math.min(this.acc + dt, .12);
    while (this.acc >= STEP) { this.acc -= STEP; this.step(); }
  }
  step() {
    const {p, o, env} = this; this.time += STEP;
    for (const n of POINTS) {
      const a = p[n], b = o[n], level = env.water?.(a.x, a.z) ?? null, under = level !== null && a.y < level;
      if (under) this.wet = true;
      const k = under ? .965 : .9992, vx = (a.x - b.x) * k, vy = (a.y - b.y) * k, vz = (a.z - b.z) * k;
      o[n] = {x: a.x, y: a.y, z: a.z};
      a.x += vx; a.y += vy + (under ? 2.4 * Math.min(1, (level - a.y) * 4) : -G) * STEP * STEP; a.z += vz;
    }
    const {front: f} = this.frame();
    for (let i = 0; i < 10; i++) {
      for (const [a, b, len] of this.bones) this.pull(a, b, len);
      for (const [a, b, len] of this.limits) { const d = sub(p[b], p[a]); if (d.x * d.x + d.y * d.y + d.z * d.z < len * len) this.pull(a, b, len); }
      // kolano zgina się tylko do przodu
      for (const s of ['l', 'r']) {
        const h = p['hip_' + s], k = p['kn_' + s], t = p['fo_' + s], e = (k.x - (h.x + t.x) / 2) * f.x + (k.y - (h.y + t.y) / 2) * f.y + (k.z - (h.z + t.z) / 2) * f.z;
        if (e < 0) for (const [q, w] of [[k, -.4], [h, .2], [t, .2]]) { q.x += f.x * e * w; q.y += f.y * e * w; q.z += f.z * e * w; }
      }
    }
    for (const n of POINTS) this.touch(n);
    this.peak = Math.max(this.peak, this.center().y);
    this.rest = this.speed() < .45 ? this.rest + STEP : 0;
  }
  pull(a, b, len) {
    const A = this.p[a], B = this.p[b], d = sub(B, A), l = Math.hypot(d.x, d.y, d.z) || 1e-6, k = (l - len) / l * .5;
    A.x += d.x * k; A.y += d.y * k; A.z += d.z * k; B.x -= d.x * k; B.y -= d.y * k; B.z -= d.z * k;
  }
  touch(n) {
    const a = this.p[n], b = this.o[n], r = RADIUS[n], floor = this.env.ground(a.x, a.z, a.y) + r;
    if (a.y < floor) {
      const vy = (a.y - b.y) / STEP, body = /^(hip|sh)/.test(n);
      if (vy < -2.5 && body) this.hits.push(-vy);
      a.y = floor;
      const mu = 1 - (body ? .045 : .07); // ślizg po ziemi gaśnie w ułamku sekundy
      b.x = a.x - (a.x - b.x) * mu; b.z = a.z - (a.z - b.z) * mu;
      b.y = a.y + (vy < -1.2 ? vy * (body ? .42 : .25) * STEP : 0);
    }
    const q = this.env.push?.(a.x, a.z, r, a.y);
    if (q && (Math.abs(q.x - a.x) > 1e-6 || Math.abs(q.z - a.z) > 1e-6)) {
      // odbicie od ściany: składowa w ścianę wraca osłabiona
      const nx = q.x - a.x, nz = q.z - a.z, l = Math.hypot(nx, nz), ux = nx / l, uz = nz / l, vx = a.x - b.x, vz = a.z - b.z, v = vx * ux + vz * uz;
      a.x = q.x; a.z = q.z; const keep = v < 0 ? 1.3 * v : 0;
      b.x = a.x - (vx - ux * keep); b.z = a.z - (vz - uz * keep);
    }
  }
  get settled() { return this.rest > .3 || this.time > 6.5; }
}

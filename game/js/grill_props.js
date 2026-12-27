// Rekwizyty aktu II robione na miejscu z prostych brył: stół, ruszt, lampki, radio, kiełbasa, skrzynki, tuba, stara mapa.
import * as THREE from 'three/webgpu';
import {float, mix, mx_noise_float, normalLocal, positionLocal, smoothstep, time, uniform, vec3, vec4} from 'three/tsl';
import {wires} from './fx.js';

const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
const mats = {}; const mat = (name, color, rough = .7, metal = 0, extra) => mats[name] ??= Object.assign(new THREE.MeshStandardNodeMaterial({color, roughness: rough, metalness: metal}), {name: 'grill_' + name}, extra);
const wood = (name, a, b) => { if (mats[name]) return mats[name]; const m = mat(name, 0xffffff, .72), p = positionLocal; const g = mx_noise_float(vec3(p.x.mul(3), p.y.mul(40), p.z.mul(40))).mul(.5).add(.5); m.colorNode = vec4(mix(vec3(...new THREE.Color(a).toArray()), vec3(...new THREE.Color(b).toArray()), g), 1); return m; };
export const mesh = (g, m, x = 0, y = 0, z = 0, parent, rot) => { const o = new THREE.Mesh(g, m); o.position.set(x, y, z); if (rot) o.rotation.set(...rot); o.castShadow = o.receiveShadow = true; parent?.add(o); return o; };
const box = (w, h, d) => new THREE.BoxGeometry(w, h, d), cyl = (a, b, h, n = 20, open = false, from = 0, len = Math.PI * 2) => new THREE.CylinderGeometry(a, b, h, n, 1, open, from, len);
const picture = (w, h, draw, srgb = true) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); const t = new THREE.CanvasTexture(c); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t; };

export function table() {
  const g = new THREE.Group(), w = wood('deska', 0xb87333, 0x8c4f1e), steel = mat('stal', 0x2f3336, .45, .8);
  for (let i = 0; i < 4; i++) mesh(box(2.2, .028, .17), w, 0, .75, -.265 + i * .177, g);
  for (const z of [-.62, .62]) for (let i = 0; i < 2; i++) mesh(box(2.2, .03, .125), w, 0, .435, z - .066 + i * .132, g);
  for (const x of [-.85, .85]) { for (const z of [-.62, 0, .62]) { const t = z ? .43 : .74, s = z ? .11 : .27; for (const k of [-1, 1]) mesh(box(.035, t, .035), steel, x, t / 2, z + k * s, g); mesh(box(.04, .035, s * 2 + .05), steel, x, t - .02, z, g); } }
  // obrus w kratę
  const cloth = mat('obrus', 0xffffff, .9); cloth.map ??= picture(256, 256, (c, W) => { c.fillStyle = '#f7f1e6'; c.fillRect(0, 0, W, W); c.fillStyle = '#c4202299'; for (let i = 0; i < 8; i += 2) { c.fillRect(i * 32, 0, 32, W); c.fillRect(0, i * 32, W, 32); } });
  mesh(box(1.5, .006, .74), cloth, 0, .768, 0, g);
  const glass = mat('sloik', 0x9fbf7a, .12, 0, {transparent: true, opacity: .55}), green = mat('ogorek', 0x5d7a24, .5), white = mat('talerz', 0xf4f1ea, .35), bread = mat('chleb', 0xb06f2c, .85), red = mat('keczup', 0xb51a12, .35), must = mat('musztarda', 0xd9a20e, .4), cap = mat('nakretka', 0xd8d8d2, .4);
  for (const [x, z] of [[-.7, -.2], [.6, -.2], [0, .2], [-.6, .2]]) { mesh(cyl(.115, .075, .014, 28), white, x, .778, z, g); mesh(cyl(.085, .08, .004, 24), white, x, .787, z, g); }
  mesh(cyl(.055, .055, .15), glass, .22, .846, -.08, g); mesh(cyl(.057, .057, .018), cap, .22, .93, -.08, g); for (let i = 0; i < 5; i++) mesh(new THREE.CapsuleGeometry(.014, .07, 4, 8), green, .22 + Math.cos(i * 1.26) * .028, .832, -.08 + Math.sin(i * 1.26) * .028, g, [.1, 0, .12]);
  for (const [m, x] of [[red, .36], [must, .43]]) { mesh(cyl(.026, .03, .13, 14), m, x, .836, .02, g); mesh(cyl(.006, .02, .04, 10), m, x, .92, .02, g); }
  mesh(box(.3, .02, .17), w, -.25, .782, -.02, g); for (let i = 0; i < 5; i++) mesh(cyl(.055, .055, .016, 16), bread, -.35 + i * .045, .83, -.02, g, [0, 0, 1.25]);
  return g;
}

export function mug() { const g = new THREE.Group(); mesh(cyl(.038, .034, .105, 18), mat('kufel', 0xe8b13a, .12, 0, {transparent: true, opacity: .8}), 0, 0, 0, g); mesh(cyl(.039, .039, .022, 18), mat('piana', 0xfffaf0, .9), 0, .06, 0, g); mesh(new THREE.TorusGeometry(.03, .006, 8, 16), mats.kufel, .045, 0, 0, g); return g; }

// ruszt z przeciętej beczki; żar świeci, ruszt na wysokości .92 m
export const GRATE = .92;
export function barrel() {
  const g = new THREE.Group(), rust = mat('beczka', 0x3a2219, .82, .45, {side: THREE.DoubleSide}), steel = mat('pret', 0x55585a, .4, .85);
  const n = mx_noise_float(positionLocal.mul(9)).mul(.5).add(.5); rust.colorNode ??= vec4(mix(vec3(.018, .016, .015), vec3(.17, .06, .022), smoothstep(.45, .8, n)), 1);
  mesh(cyl(.3, .3, 1.0, 32, true, Math.PI, Math.PI), rust, 0, GRATE - .02, 0, g, [0, 0, Math.PI / 2]);
  for (const x of [-.5, .5]) mesh(new THREE.CircleGeometry(.3, 24, Math.PI, Math.PI), rust, x, GRATE - .02, 0, g, [0, Math.PI / 2, 0]);
  for (const x of [-.42, .42]) for (const z of [-.2, .2]) mesh(cyl(.016, .016, .72, 10), steel, x, .35, z * 1.15, g, [z * -.35, 0, 0]);
  for (let i = 0; i < 24; i++) mesh(cyl(.0035, .0035, .58, 6), steel, -.47 + i * .041, GRATE, 0, g, [Math.PI / 2, 0, 0]);
  for (const z of [-.285, .285]) mesh(cyl(.007, .007, 1.02, 8), steel, 0, GRATE, z, g, [0, 0, Math.PI / 2]);
  const coal = new THREE.MeshStandardNodeMaterial({roughness: 1}); coal.name = 'grill_zar'; const c = mx_noise_float(positionLocal.mul(26)).mul(.5).add(.5), pulse = mx_noise_float(vec3(positionLocal.x.mul(6), positionLocal.z.mul(6), time.mul(.7))).mul(.5).add(.6);
  coal.colorNode = vec4(mix(vec3(.02), vec3(.16, .15, .14), smoothstep(.5, .8, c)), 1); coal.emissiveNode = vec3(3.6, .62, .06).mul(smoothstep(.52, .3, c)).mul(pulse);
  const bed = new THREE.PlaneGeometry(.94, .44, 60, 28); { const p = bed.attributes.position; for (let i = 0; i < p.count; i++) p.setZ(i, Math.sin(p.getX(i) * 71) * Math.cos(p.getY(i) * 63) * .016); bed.computeVertexNormals(); }
  mesh(bed, coal, 0, GRATE - .15, 0, g, [-Math.PI / 2, 0, 0]);
  const meat = mat('karkowka', 0x6e2f17, .55); for (const [x, z, r] of [[-.33, -.12, .3], [-.3, .13, -.4], [-.12, -.02, 1.2]]) { const m = mesh(new THREE.SphereGeometry(.085, 16, 10), meat, x, GRATE + .016, z, g, [0, r, 0]); m.scale.set(1, .2, .72); }
  for (const z of [-.17, .17]) { const s = sausage(); s.a.value = .7; s.b.value = .68; s.root.position.set(.37, GRATE + .02, z); s.root.rotation.y = 1.45; g.add(s.root); }
  return g;
}

// a, b: wypieczenie górnej i dolnej strony; nacięcia na skórce
export function sausage() {
  const a = uniform(0), b = uniform(0), root = new THREE.Group(), pts = []; for (let i = 0; i <= 10; i++) { const t = i / 10 - .5; pts.push(V(t * .2, 0, Math.cos(t * 2.4) * .03 - .025)); }
  const geo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 40, .0165, 14), m = new THREE.MeshStandardNodeMaterial({roughness: .34});
  const side = smoothstep(-.25, .25, normalLocal.y), k = mix(b, a, side).add(mx_noise_float(positionLocal.mul(70)).mul(.09)), cuts = smoothstep(.5, .9, positionLocal.x.mul(210).sin()).mul(.22);
  const raw = vec3(.62, .24, .19), gold = vec3(.42, .115, .035), black = vec3(.018, .013, .011);
  m.colorNode = vec4(mix(mix(raw, gold, smoothstep(.1, .62, k.add(cuts))), black, smoothstep(.78, 1.12, k.add(cuts.mul(.6)))), 1); m.roughnessNode = mix(float(.3), float(.95), smoothstep(.85, 1.1, k)); m.name = 'grill_kielbasa';
  mesh(geo, m, 0, 0, 0, root); for (const s of [0, 10]) { const e = mesh(new THREE.SphereGeometry(.0166, 12, 8), m, 0, 0, 0, root); e.position.copy(pts[s]); }
  return {root, a, b};
}
export function fork() { const g = new THREE.Group(), s = mat('widelec', 0xc9ccd0, .25, .9), w = wood('trzonek', 0x7a4a22, 0x4d2c12); mesh(cyl(.009, .011, .11, 10), w, 0, 0, 0, g); mesh(cyl(.003, .003, .17, 8), s, 0, .14, 0, g); for (const x of [-.009, .009]) mesh(cyl(.0017, .0017, .06, 6), s, x, .25, 0, g); return g; }

export function radio() {
  const g = new THREE.Group(), body = mat('radio', 0x9c2a1c, .4), dark = mat('siatka', 0x151515, .8), chrome = mat('chrom', 0xcfd2d4, .2, .95);
  mesh(box(.34, .19, .09), body, 0, .095, 0, g); mesh(box(.32, .17, .012), dark, 0, .095, .043, g); for (const x of [-.095, .095]) { mesh(new THREE.TorusGeometry(.055, .006, 8, 24), chrome, x, .085, .05, g); mesh(new THREE.SphereGeometry(.02, 12, 8), chrome, x, .085, .046, g); }
  mesh(cyl(.0025, .0025, .42, 6), chrome, .13, .38, -.03, g, [0, 0, -.35]); mesh(box(.2, .012, .012), chrome, 0, .235, 0, g); return g;
}

// girlanda: cztery słupki i żarówki na zwisającym przewodzie; ground(u, v) -> wysokość świata, at(u, v) -> [x, n]
export function lights(posts, at, ground) {
  const g = new THREE.Group(), w = wood('slupek', 0x6d4a2a, 0x4a3018), tops = posts.map(([u, v]) => { const [x, n] = at(u, v), y = ground(x, n); mesh(cyl(.035, .045, 2.9, 10), w, x, y + 1.45, -n, g); return [x, n, y + 2.8]; });
  const spans = tops.map((a, i) => ({a, b: tops[(i + 1) % tops.length], sag: .42})); spans.push({a: tops[0], b: tops[2], sag: .5}, {a: tops[1], b: tops[3], sag: .55}); g.add(wires(spans));
  const glow = uniform(1), colors = [[1, .72, .32], [1, .35, .16], [.45, .85, 1], [.55, 1, .4], [1, .85, .3]], bulbs = colors.map(c => { const m = new THREE.MeshBasicNodeMaterial(); m.colorNode = vec4(vec3(...c).mul(glow).mul(3.4), 1); return m; }), geo = new THREE.SphereGeometry(.034, 10, 8);
  let k = 0; for (const {a, b, sag} of spans) { const n = Math.round(Math.hypot(b[0] - a[0], b[1] - a[1]) / .62); for (let i = 1; i < n; i++) { const t = i / n, o = mesh(geo, bulbs[k++ % 5], a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t - sag * 4 * t * (1 - t) - .05, -(a[1] + (b[1] - a[1]) * t), g); o.castShadow = false; o.scale.y = 1.3; } }
  return {root: g, glow};
}

export function crate() { const g = new THREE.Group(), w = wood('skrzynka', 0xa98250, 0x76562f); for (const y of [.07, .2, .33]) { for (const z of [-.2, .2]) mesh(box(.58, .1, .018), w, 0, y, z, g); for (const x of [-.28, .28]) mesh(box(.018, .1, .4), w, x, y, 0, g); } mesh(box(.56, .015, .4), w, 0, .02, 0, g); return g; }
export function tube() { const g = new THREE.Group(), m = mat('tuba', 0x8d7a45, .32, .9), d = mat('tuba2', 0x5b4a22, .4, .9); mesh(cyl(.042, .042, .52, 24), m, 0, 0, 0, g, [0, 0, Math.PI / 2]); for (const x of [-.26, -.12, .12, .26]) mesh(cyl(.047, .047, .03, 24), d, x, 0, 0, g, [0, 0, Math.PI / 2]); return g; }
export function phone() { const g = new THREE.Group(); mesh(box(.072, .148, .009), mat('telefon', 0x0c0d10, .2, .3), 0, 0, 0, g); const s = new THREE.MeshBasicNodeMaterial(); s.colorNode = vec4(.55, .9, 1.5, 1); mesh(new THREE.PlaneGeometry(.064, .136), s, 0, 0, .0051, g).castShadow = false; return g; }
export function rod() { const g = new THREE.Group(); mesh(cyl(.002, .012, 2.7, 8), mat('wedka', 0x20302a, .4), 0, 1.3, 0, g, [.32, 0, 0]); mesh(cyl(.13, .1, .24, 20, true), mat('wiadro', 0x2f6fa8, .5, 0, {side: THREE.DoubleSide}), .3, .12, .1, g); return g; }
export function toolbox() { const g = new THREE.Group(), r = mat('skrzynia', 0xb3261b, .4, .4); mesh(box(.46, .17, .2), r, 0, .085, 0, g); mesh(box(.47, .05, .21), r, 0, .2, 0, g); mesh(cyl(.01, .01, .24, 8), mat('raczka', 0x222222, .5), 0, .27, 0, g, [0, 0, Math.PI / 2]); return g; }

// stara mapa z pieczęcią Akademii: z prawdziwego układu dróg i Czarnej, trzy krzyżyki
export function oldMap(map, marks) {
  const W = 1200, H = 820, c = document.createElement('canvas'); c.width = W; c.height = H; const g = c.getContext('2d'), X = [-330, 480], N = [-190, 360], P = (x, n) => [90 + (x - X[0]) / (X[1] - X[0]) * (W - 180), H - 80 - (n - N[0]) / (N[1] - N[0]) * (H - 160)];
  let s = 5; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647;
  const bg = g.createRadialGradient(W / 2, H / 2, 120, W / 2, H / 2, W * .62); bg.addColorStop(0, '#ecd9a8'); bg.addColorStop(.75, '#d8bc80'); bg.addColorStop(1, '#8f6a35'); g.fillStyle = bg; g.fillRect(0, 0, W, H);
  for (let i = 0; i < 900; i++) { g.fillStyle = `rgba(92,58,20,${rnd() * .07})`; g.beginPath(); g.arc(rnd() * W, rnd() * H, rnd() * 16, 0, 7); g.fill(); }
  g.strokeStyle = '#6b451d55'; g.lineWidth = 2; for (const x of [W / 3, W * 2 / 3]) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x + 4, H); g.stroke(); } g.beginPath(); g.moveTo(0, H / 2); g.lineTo(W, H / 2 + 3); g.stroke();
  g.save(); g.beginPath(); g.rect(46, 46, W - 92, H - 92); g.clip(); g.lineCap = g.lineJoin = 'round';
  const line = (p, w, col) => { g.beginPath(); p.forEach((q, i) => { const [x, y] = P(q[0], q[1]); g[i ? 'lineTo' : 'moveTo'](x + (rnd() - .5) * 1.4, y + (rnd() - .5) * 1.4); }); g.lineWidth = w; g.strokeStyle = col; g.stroke(); };
  for (const r of map.rivers || []) { line(r.p, Math.max(5, r.w * 1.9), '#3f5f63'); line(r.p, Math.max(2, r.w * 1.3), '#a9b79c'); }
  for (const r of map.roads || []) if ((r.w || 3) > 3.4) { line(r.p, 5, '#5a3714'); line(r.p, 2.6, '#e6cf98'); }
  g.fillStyle = '#6b3d18'; let k = 0; for (const b of map.buildings || []) { const p = b.p || b.poly || b; if (!p?.length || k++ % 3) continue; const [x, y] = P(p[0][0], p[0][1]); g.fillRect(x - 3, y - 3, 6, 5); g.beginPath(); g.moveTo(x - 4, y - 3); g.lineTo(x, y - 7); g.lineTo(x + 4, y - 3); g.fill(); }
  g.restore(); g.strokeStyle = '#4c2c0e'; g.lineWidth = 5; g.strokeRect(40, 40, W - 80, H - 80); g.lineWidth = 1.5; g.strokeRect(50, 50, W - 100, H - 100);
  g.fillStyle = '#43240a'; g.textAlign = 'center'; g.font = 'italic 700 64px Georgia,serif'; g.fillText('Raków', W / 2, 122); g.font = 'italic 24px Georgia,serif'; g.fillText('Anno Domini 1638', W / 2, 154);
  g.lineWidth = 9; for (const [x, n, name] of marks) { const [a, b] = P(x, n); g.strokeStyle = '#a3140c'; g.beginPath(); g.moveTo(a - 17, b - 17); g.lineTo(a + 17, b + 17); g.moveTo(a + 17, b - 17); g.lineTo(a - 17, b + 17); g.stroke(); g.font = 'italic 700 27px Georgia,serif'; g.lineWidth = 6; g.strokeStyle = '#ead6a2'; g.strokeText(name, a, b + 48); g.fillStyle = '#7c1009'; g.fillText(name, a, b + 48); g.lineWidth = 9; }
  // pieczęć lakowa z rakiem
  const sx = W - 190, sy = H - 185; g.save(); g.translate(sx, sy); g.fillStyle = '#7d0f0b'; g.beginPath(); for (let i = 0; i <= 40; i++) { const a = i / 40 * Math.PI * 2, r = 96 + Math.sin(a * 5) * 5 + Math.sin(a * 9 + 1) * 4; g[i ? 'lineTo' : 'moveTo'](Math.cos(a) * r, Math.sin(a) * r); } g.fill(); g.fillStyle = '#a81a13'; g.beginPath(); g.arc(-3, -4, 80, 0, 7); g.fill();
  g.strokeStyle = g.fillStyle = '#5c0805'; g.font = '700 15px Georgia,serif'; const T = 'ACADEMIA · RACOVIENSIS · '; for (let i = 0; i < T.length; i++) { g.save(); g.rotate(i / T.length * Math.PI * 2 - 2.4); g.fillText(T[i], 0, -62); g.restore(); }
  g.lineWidth = 5; g.beginPath(); g.ellipse(0, 6, 13, 24, 0, 0, 7); g.fill(); for (let i = 0; i < 4; i++) { g.beginPath(); g.ellipse(0, 30 + i * 7, 10 - i * 1.5, 4, 0, 0, 7); g.fill(); }
  for (const q of [-1, 1]) { g.beginPath(); g.moveTo(q * 9, -10); g.quadraticCurveTo(q * 32, -14, q * 25, -36); g.stroke(); g.beginPath(); g.ellipse(q * 24, -41, 7, 13, q * .4, 0, 7); g.fill(); for (let i = 0; i < 3; i++) { g.lineWidth = 3; g.beginPath(); g.moveTo(q * 11, 2 + i * 8); g.lineTo(q * 30, 6 + i * 11); g.stroke(); } g.lineWidth = 2; g.beginPath(); g.moveTo(q * 4, -17); g.quadraticCurveTo(q * 10, -40, q * 5, -50); g.stroke(); g.lineWidth = 5; }
  g.restore(); return {canvas: c, seal: [sx / W, sy / H], marks: marks.map(([x, n]) => { const [a, b] = P(x, n); return [a / W, b / H]; })};
}

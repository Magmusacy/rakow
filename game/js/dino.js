// Dino w Rakowie: sala sprzedaży, przesuwne drzwi, czteropak do misji i światło we wnętrzu.
// Plan i kolizje: dino_layout.js. Towary i etykiety: dino_goods.js.
// Układ lokalny grupy: x = u (wzdłuż frontu), y nad posadzką, z = -v (na zewnątrz, w stronę parkingu).
// Wnętrze nie liczy świateł sceny (MeshBasic): jasność wynika z normalnej i wysokości, więc słońce nie przecieka.
import * as THREE from 'three/webgpu';
import {attribute, uv, vec3, vec4, float, texture, normalWorld, positionWorld, uniform, dot, max, mix, smoothstep, vertexColor, cameraPosition} from 'three/tsl';
import * as L from './dino_layout.js';
import {makeAtlas, Stock, CELL_SCALE, cellUV} from './dino_goods.js';
import {buildEntrance} from './dino_entrance.js';

const {HALL, DOOR, FL, F, CEIL} = L;
const GAIN = uniform(1.11), WARM = [1.05, 1.0, .89], WB = [.91, 1.005, 1.26];       // WB: balans bieli filmu (post.js), tu odwrócony, żeby biel była biała
const lit = albedo => {
  const n = normalWorld, up = max(n.y, 0), down = max(n.y.negate(), 0);
  const k = float(.76).add(up.mul(.22)).sub(down.mul(.1)).add(n.x.mul(.07)).add(n.z.mul(.04)), floor = mix(float(.74), float(1), max(smoothstep(0, .7, positionWorld.y.sub(FL)), up));
  // lekkie przyciemnienie ścian pod sufitem, żeby sala nie była płaska
  const cove = float(1).sub(smoothstep(2.2, CEIL, positionWorld.y.sub(FL)).mul(float(1).sub(up).sub(down).max(0)).mul(.1));
  const c = albedo.mul(k).mul(floor).mul(cove).mul(GAIN).mul(vec3(...WARM)), l = dot(c, vec3(.2126, .7152, .0722));
  return vec4(mix(vec3(l), c, 1.12).div(vec3(...WB)), 1);
};
const basic = (name, albedo, o = {}) => { const m = new THREE.MeshBasicNodeMaterial(o); m.name = name; m.colorNode = lit(albedo); return m; };
const glow = (name, col) => { const m = new THREE.MeshBasicNodeMaterial({color: col}); m.name = name; m.colorNode = vec3(...new THREE.Color(col).toArray()).mul(2.1).div(vec3(...WB)); return m; };

// Miękkie odbicie świetlówek w posadzce: promień od kamery odbity od płytki trafia w sufit, a rzędy lamp są liczone ze wzoru.
export const LAMP_ROWS = [1.7, 4.35, 7.05, 10.05];
const reflection = () => {
  const P = positionWorld, h = cameraPosition.y.sub(FL).max(.6), away = P.xz.sub(cameraPosition.xz), hit = P.xz.add(away.mul(float(CEIL).div(h)));
  const dx = hit.x.sub(L.D[0]), dn = hit.y.negate().sub(L.D[1]), u = dx.mul(L.T[0]).add(dn.mul(L.T[1])), v = dx.mul(L.N[0]).add(dn.mul(L.N[1])).negate();
  const row = LAMP_ROWS.map(r => v.sub(r).abs()).reduce((a, b) => a.min(b)), along = u.sub(1.95).div(2.6).add(.5).fract().sub(.5).abs().mul(2.6);
  const lamp = smoothstep(.6, 0, row).mul(smoothstep(1.15, .5, along)).mul(smoothstep(0, .6, u)).mul(smoothstep(0, .6, float(HALL.u1).sub(u))).mul(smoothstep(0, .4, v)).mul(smoothstep(0, .4, float(HALL.v1).sub(v)));
  const graze = float(1).sub(h.div(away.length().pow(2).add(h.mul(h)).sqrt())).max(0);
  return vec3(1, .95, .84).mul(lamp).mul(graze.mul(graze).mul(.34).add(.07));
};

// --- zbieracz płaskich brył: kolory w wierzchołkach, współrzędne (u, y, v) ----------------
class Geo {
  constructor() { this.p = []; this.n = []; this.c = []; this.t = []; this.i = []; }
  quad(pts, col, uvs) {                                   // pts w (u,y,v), przeciwnie do zegara patrząc z widocznej strony
    const k = this.p.length / 3, q = pts.map(([u, y, v]) => new THREE.Vector3(u, y, -v)), nrm = new THREE.Vector3().subVectors(q[1], q[0]).cross(new THREE.Vector3().subVectors(q[3], q[0])).normalize(), c = new THREE.Color(col);
    q.forEach((v, j) => { this.p.push(v.x, v.y, v.z); this.n.push(nrm.x, nrm.y, nrm.z); this.c.push(c.r, c.g, c.b); this.t.push(...(uvs ? uvs[j] : [0, 0])); });
    this.i.push(k, k + 1, k + 2, k, k + 2, k + 3);
  }
  // ściany boczne: -v (ku parkingowi), +v, -u, +u, góra, spód
  box(u0, u1, y0, y1, v0, v1, col, skip = '') {
    if (!skip.includes('f')) this.quad([[u0, y0, v0], [u1, y0, v0], [u1, y1, v0], [u0, y1, v0]], col);
    if (!skip.includes('b')) this.quad([[u1, y0, v1], [u0, y0, v1], [u0, y1, v1], [u1, y1, v1]], col);
    if (!skip.includes('l')) this.quad([[u0, y0, v1], [u0, y0, v0], [u0, y1, v0], [u0, y1, v1]], col);
    if (!skip.includes('r')) this.quad([[u1, y0, v0], [u1, y0, v1], [u1, y1, v1], [u1, y1, v0]], col);
    if (!skip.includes('t')) this.quad([[u0, y1, v0], [u1, y1, v0], [u1, y1, v1], [u0, y1, v1]], col);
    if (!skip.includes('d')) this.quad([[u0, y0, v1], [u1, y0, v1], [u1, y0, v0], [u0, y0, v0]], col);
  }
  mesh(material, parent, name) {
    const g = new THREE.BufferGeometry(); for (const [k, a, s] of [['position', this.p, 3], ['normal', this.n, 3], ['color', this.c, 3], ['uv', this.t, 2]]) g.setAttribute(k, new THREE.Float32BufferAttribute(a, s)); g.setIndex(this.i);
    const m = new THREE.Mesh(g, material); m.name = name; m.castShadow = m.receiveShadow = false; parent.add(m); return m;
  }
  get tris() { return this.i.length / 3; }
}
const canvasTex = (w, h, draw, repeat) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d')); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; };

// --- tablice, cenówki, plakaty (jeden atlas 2048 x 1024, komórki 512 x 128) --------------
function makeSigns() {
  const rect = {}; let n = 0, price = 0;
  const map = canvasTex(2048, 1024, g => {
    const cell = (name, draw) => { const i = n++, x = (i % 4) * 512, y = Math.floor(i / 4) * 128; g.save(); g.translate(x, y); draw(); g.restore(); rect[name] = [x, y, 512, 128]; };
    const text = (s, x, y, px, col, w = 490, weight = 800) => { g.fillStyle = col; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `${weight} ${px}px "Arial Narrow", Arial, sans-serif`; g.fillText(s, x, y, w); };
    const board = (name, label, bg, stripe, ink = '#fff') => cell(name, () => { g.fillStyle = bg; g.fillRect(0, 0, 512, 128); g.fillStyle = stripe; g.fillRect(0, 108, 512, 20); g.strokeStyle = '#ffffffaa'; g.lineWidth = 6; g.strokeRect(6, 6, 500, 98); text(label, 256, 58, 68, ink, 470); });
    board('piwo', 'PIWO', '#7a1712', '#e9b62a'); board('pieczywo', 'PIECZYWO', '#8a4a14', '#e9b62a'); board('owoce', 'OWOCE I WARZYWA', '#1f7a3e', '#c8d84a'); board('mieso', 'MIĘSO I WĘDLINY', '#b3201c', '#f4f4f4'); board('nabial', 'NABIAŁ', '#1a5aa0', '#f4f4f4'); board('kasa1', 'KASA 1', '#c8262b', '#1f9a4a'); board('kasa2', 'KASA 2', '#c8262b', '#1f9a4a'); board('wyjscie', 'WYJŚCIE →', '#1f7a3e', '#f4f4f4'); board('wyjscie2', '← WYJŚCIE', '#1f7a3e', '#f4f4f4'); board('mrozonki', 'MROŻONKI', '#2a7ac0', '#f4f4f4'); board('napoje', 'NAPOJE I WODA', '#14707a', '#f4f4f4'); board('slodycze', 'SŁODYCZE · KAWA · HERBATA', '#8a2a6a', '#f4f4f4'); board('zaplecze', 'ZAPLECZE – TYLKO PERSONEL', '#3a3d40', '#c8262b'); board('zimne', 'PIWO Z PÓŁKI · 3,49', '#e9b62a', '#7a1712', '#3a1204');
    cell('prices', () => { const P = ['2,49', '3,99', '1,79', '5,49', '3,49', '8,99', '4,29', '12,99']; P.forEach((p, i) => { const x = (i % 4) * 128, y = Math.floor(i / 4) * 64; g.fillStyle = i % 3 ? '#fff' : '#ffe23a'; g.fillRect(x + 4, y + 4, 120, 56); g.fillStyle = '#c8262b'; g.fillRect(x + 4, y + 4, 120, 10); text(p + ' zł', x + 64, y + 38, 36, '#14161a', 112); }); }); price = n - 1;
    cell('dino', () => { g.fillStyle = '#f6efd9'; g.fillRect(0, 0, 512, 128); g.fillStyle = '#d8262b'; g.fillRect(0, 100, 512, 14); g.fillStyle = '#1f9a4a'; g.fillRect(0, 114, 512, 14); text('Dzień dobry! Zapraszamy', 256, 54, 46, '#1f5a2a'); });
    cell('promo', () => { g.fillStyle = '#ffe23a'; g.fillRect(0, 0, 512, 128); text('PROMOCJA TYGODNIA', 256, 46, 52, '#c8262b'); text('2 + 1 gratis', 256, 96, 40, '#14161a'); });
    cell('price_beer', () => { g.fillStyle = '#ffe23a'; g.fillRect(0, 0, 512, 128); g.fillStyle = '#c8262b'; g.fillRect(0, 0, 512, 16); text('RAK JASNY 4-PAK   11,99 zł', 256, 72, 50, '#14161a'); });
  });
  const uvs = (name, sx = 0, sy = 0, sw = 1, sh = 1) => { const [x, y, w, h] = rect[name], u0 = (x + w * sx + 1) / 2048, u1 = (x + w * (sx + sw) - 1) / 2048, v1 = 1 - (y + h * sy + 1) / 1024, v0 = 1 - (y + h * (sy + sh) - 1) / 1024; return [[u0, v0], [u1, v0], [u1, v1], [u0, v1]]; };
  return {map, uvs, price: i => uvs('prices', (i % 4) / 4, (i >> 2 & 1) / 2, .25, .5)};
}

// płaski napis: środek (u, y, v), szerokość, wysokość, kierunek patrzenia tablicy: '-v' | '+v' | '-u' | '+u'
function plate(S, uvs, u, y, v, w, h, face) {
  const [du, dv] = {'-v': [1, 0], '+v': [-1, 0], '-u': [0, -1], '+u': [0, 1]}[face];
  const a = [u - du * w / 2, v - dv * w / 2], b = [u + du * w / 2, v + dv * w / 2];
  S.quad([[a[0], y - h / 2, a[1]], [b[0], y - h / 2, b[1]], [b[0], y + h / 2, b[1]], [a[0], y + h / 2, a[1]]], '#ffffff', uvs);
}
const ROT = {'-v': 0, '+v': Math.PI, '-u': -Math.PI / 2, '+u': Math.PI / 2};   // obrót towaru przodem w daną stronę

// ------------------------------------------------------------------------------------------
export function buildInterior() {
  const root = new THREE.Group(); root.name = 'dino_inside';
  const G = new Geo(), S = new Geo(), Gl = new Geo(), E = new Geo(), Shell = new Geo(), Floor = new Geo(), stock = new Stock();
  const atlas = makeAtlas(), signs = makeSigns(), C = atlas.cells;
  let seed = 1234; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647, pick = a => a[Math.floor(rnd() * a.length)];

  // ---- rodziny towarów: (komórka) => kształt i rozmiar [sz. , wys., gł.]
  const fam = {
    beer: () => ['bottle', pick(C.beer), .068, .26, .068], beercan: () => ['can', pick(C.beercan), .068, .165, .068], drink: () => ['bottle', pick(C.drink), .09, .31, .09], water: () => ['bottle', pick(C.drink.slice(0, 3)), .095, .32, .095],
    carton: () => ['carton', pick(C.carton), .085, .25, .085], box: () => ['box', pick(C.box), .17, .26, .07], small: () => ['box', pick(C.box), .11, .16, .08], bag: () => ['bag', pick(C.bag), .2, .27, .11], jar: () => ['jar', pick(C.jar), .09, .15, .09],
    tin: () => ['can', pick(C.tin), .09, .115, .09], cup: () => ['cup', pick(C.cup), .09, .1, .09], dairy: () => ['box', pick(C.dairy), .12, .085, .09],
  };
  // rząd półki: od a do b wzdłuż osi, po kilka jednakowych sztuk obok siebie
  const row = (kinds, along, a, b, y, at, face, maxH = .34, double = false) => {
    if (!kinds.length) return;
    let p = a + .02;
    while (p < b - .06) {
      const kind = pick(kinds), [shape, cell, w, h, d] = fam[kind](), count = 2 + Math.floor(rnd() * 3);
      for (let i = 0; i < count && p + w < b; i++) {
        const c = p + w / 2, back = {'-v': [0, 1], '+v': [0, -1], '-u': [1, 0], '+u': [-1, 0]}[face], put = (dep, hh) => along === 'u' ? stock.add(shape, cell, c, y, -(at + back[1] * dep), w, hh, d, ROT[face] + (rnd() - .5) * .12) : stock.add(shape, cell, at + back[0] * dep, y, -c, w, hh, d, ROT[face] + (rnd() - .5) * .12);
        put(d / 2, Math.min(h, maxH)); if (double && i % 2 === 0) put(d * 1.65, Math.min(h, maxH));
        p += w + .012;
      }
      p += .03;
    }
  };
  // cenówki na krawędzi półki
  const tags = (along, a, b, y, at, face) => { for (let p = a + .2; p < b - .1; p += .42 + rnd() * .2) along === 'u' ? plate(S, signs.price(Math.floor(rnd() * 8)), p, y, at, .11, .05, face) : plate(S, signs.price(Math.floor(rnd() * 8)), at, y, p, .11, .05, face); };
  // regał jednostronny wzdłuż u: plecy przy vBack, front przy vFront
  const shelving = (u0, u1, vBack, vFront, h, levels, {back = '#c9ccd0', strip = '#c8262b', face} = {}) => {
    const dir = Math.sign(vFront - vBack), b = vBack + dir * .04, lo = Math.min(vBack, b), hi = Math.max(vBack, b);
    face ??= dir > 0 ? '+v' : '-v';
    G.box(u0, u1, 0, h, lo, hi, back);
    G.box(u0, u1, 0, .11, Math.min(b, vFront), Math.max(b, vFront), '#55585c', 'd');
    for (let u = u0; u <= u1 + .01; u += (u1 - u0) / Math.ceil((u1 - u0) / 1.25)) G.box(u - .015, u + .015, 0, h, Math.min(b, b + dir * .05), Math.max(b, b + dir * .05), '#8d9094', 'd');
    levels.forEach(([y], i) => { if (i) G.box(u0, u1, y - .03, y, Math.min(b, vFront), Math.max(b, vFront), '#e6e7e4'); const e = vFront + dir * .004; G.box(u0, u1, y - .055, y, Math.min(vFront, e), Math.max(vFront, e), strip, 'lr'); tags('u', u0, u1, y - .028, e + dir * .002, face); });
    levels.forEach(([y, kinds], i) => row(kinds, 'u', u0, u1, y, vFront - dir * .015, face, (levels[i + 1]?.[0] ?? y + .42) - y - .05, true));
  };

  // ==================================================================== skorupa
  const W = '#e9e8e3', W2 = '#e2e1dc';
  // posadzka: płytki × tekstura cieni kontaktowych przy meblach i ścianach (32 px na metr)
  const FW = 36, FD = 12.1, shadows = canvasTex(FW * 32, Math.round(FD * 32), g => {
    const W = FW * 32, H = Math.round(FD * 32), out = 2000; g.fillStyle = '#fff'; g.fillRect(0, 0, W, H); g.shadowOffsetX = out; g.fillStyle = '#000';
    // dwa przejścia: szeroki cień i ciemniejsza linia styku przy samych meblach
    for (const [blur, alpha] of [[26, .6], [7, .55]]) { g.shadowBlur = blur; g.shadowColor = `rgba(46,36,24,${alpha})`;
      for (const [, a, b, c, d] of L.FIXTURES) g.fillRect(a * 32 - out, c * 32, (b - a) * 32, (d - c) * 32);
      for (const [, u, v] of L.PEOPLE) { g.beginPath(); g.arc(u * 32 - out, v * 32, 8, 0, 7); g.fill(); } }
    g.shadowBlur = 16; g.shadowColor = 'rgba(40,32,22,.55)';
    g.lineWidth = 40; g.strokeStyle = '#000'; g.strokeRect(HALL.u0 * 32 - 20 - out, HALL.v0 * 32 - 20, (HALL.u1 - HALL.u0) * 32 + 40, (HALL.v1 - HALL.v0) * 32 + 40);
  });
  Floor.quad([[.1, 0, 0], [HALL.u1, 0, 0], [HALL.u1, 0, HALL.v1], [.1, 0, HALL.v1]], '#ffffff', [[.1, 0], [HALL.u1, 0], [HALL.u1, HALL.v1], [.1, HALL.v1]]);
  // ściany i sufit (rzucają cień, więc słońce nie świeci postaciom przez dach)
  const wallU = (v, u0, u1, y0, y1, toward, col = W) => toward > 0 ? Shell.quad([[u1, y0, v], [u0, y0, v], [u0, y1, v], [u1, y1, v]], col) : Shell.quad([[u0, y0, v], [u1, y0, v], [u1, y1, v], [u0, y1, v]], col);
  const wallV = (u, v0, v1, y0, y1, toward, col = W2) => toward > 0 ? Shell.quad([[u, y0, v0], [u, y0, v1], [u, y1, v1], [u, y1, v0]], col) : Shell.quad([[u, y0, v1], [u, y0, v0], [u, y1, v0], [u, y1, v1]], col);
  const rel = z => +(F + z - FL).toFixed(3), GL = [.47, 5.23, rel(2.77)], WIN = [[7.38, 9.95], [11.37, 13.96], [15.35, 18.07], [19.32, 21.85], [23.29, 26.14], [27.2, 29.69], [31.1, 33.74]], wy0 = rel(2.0), wy1 = rel(2.86);
  // ściana frontowa (v = .25, widok od środka): przeszklenie wejścia i pasmo okien
  wallU(HALL.v0, HALL.u0, GL[0], 0, CEIL, 1); wallU(HALL.v0, GL[0], GL[1], GL[2], CEIL, 1); wallU(HALL.v0, GL[1], HALL.u1, 0, wy0, 1); wallU(HALL.v0, GL[1], HALL.u1, wy1, CEIL, 1);
  [[GL[1], WIN[0][0]], ...WIN.slice(1).map((w, i) => [WIN[i][1], w[0]]), [WIN.at(-1)[1], HALL.u1]].forEach(([a, b]) => wallU(HALL.v0, a, b, wy0, wy1, 1));
  const jambU = (u0, u1, y0, y1, d0) => { G.quad([[u0, y0, d0], [u0, y0, HALL.v0], [u0, y1, HALL.v0], [u0, y1, d0]], '#d8d7d2'); G.quad([[u1, y0, HALL.v0], [u1, y0, d0], [u1, y1, d0], [u1, y1, HALL.v0]], '#d8d7d2'); G.quad([[u0, y1, d0], [u0, y1, HALL.v0], [u1, y1, HALL.v0], [u1, y1, d0]], '#d0cfca'); if (y0 > 0) G.quad([[u0, y0, HALL.v0], [u0, y0, d0], [u1, y0, d0], [u1, y0, HALL.v0]], '#f2f1ec'); };
  for (const [a, b] of WIN) jambU(a, b, wy0, wy1, .14);
  jambU(GL[0], GL[1], 0, GL[2], 0);
  // szczyt południowo-wschodni (u = .25): przeszklone boczne drzwi
  const sgo = [.24, 2.95, rel(2.72)];
  wallV(HALL.u0, HALL.v0, sgo[1], sgo[2], CEIL, 1); wallV(HALL.u0, sgo[1], HALL.v1, 0, CEIL, 1);
  G.quad([[0, 0, sgo[1]], [HALL.u0, 0, sgo[1]], [HALL.u0, sgo[2], sgo[1]], [0, sgo[2], sgo[1]]], '#d8d7d2'); G.quad([[0, sgo[2], .25], [0, sgo[2], sgo[1]], [HALL.u0, sgo[2], sgo[1]], [HALL.u0, sgo[2], .25]], '#d0cfca');
  wallU(HALL.v1, HALL.u0, HALL.u1, 0, CEIL, -1); wallV(HALL.u1, HALL.v0, HALL.v1, 0, CEIL, -1);
  Shell.quad([[0, CEIL, 0], [0, CEIL, HALL.v1], [HALL.u1, CEIL, HALL.v1], [HALL.u1, CEIL, 0]], '#c9cac6', [[0, 0], [0, HALL.v1 / 1.2], [HALL.u1 / 1.2, HALL.v1 / 1.2], [HALL.u1 / 1.2, 0]]);
  // świetlówki, nawiewy
  for (const v of LAMP_ROWS) for (let u = 1.2; u < HALL.u1 - 1.6; u += 2.6) { E.box(u, u + 1.5, CEIL - .035, CEIL - .006, v - .09, v + .09, '#fff8ea', 't'); G.box(u - .04, u + 1.54, CEIL - .02, CEIL, v - .13, v + .13, '#b8bbbd', 't'); }
  for (let u = 5; u < HALL.u1; u += 7.5) G.box(u, u + .6, CEIL - .03, CEIL, 5.55, 6.15, '#9da1a4', 't');
  // czerwony i zielony pas na ścianach
  const band = (y0, y1, col) => { G.box(HALL.u0, HALL.u1, y0, y1, HALL.v1 - .012, HALL.v1, col, 'btdlr'); G.box(HALL.u1 - .012, HALL.u1, y0, y1, HALL.v0, HALL.v1, col, 'fbtdr'); G.box(HALL.u0, HALL.u0 + .012, y0, y1, 3.0, HALL.v1, col, 'fbtdl'); G.box(GL[1], HALL.u1, y0 + .1, y1 + .1, HALL.v0, HALL.v0 + .012, col, 'ftdlr'); };
  band(2.45, 2.62, '#c8262b'); band(2.36, 2.43, '#1f9a4a');

  // ==================================================================== wejście i kasy
  plate(S, signs.uvs('wyjscie2'), 2.4, 2.8, .262, 1.3, .32, '+v');
  plate(S, signs.uvs('dino'), HALL.u0 + .02, 2.0, 4.8, 2.2, .55, '+u');
  // stos koszyków
  for (let i = 0; i < 6; i++) { const y = .04 + i * .085, c = i % 2 ? '#c8262b' : '#1f8a44'; G.box(.28, .72, y, y + .02, 3.15, 3.85, c); for (const [a, b, d, e] of [[.28, .72, 3.15, 3.17], [.28, .72, 3.83, 3.85], [.28, .3, 3.17, 3.83], [.7, .72, 3.17, 3.83]]) G.box(a, b, y + .02, y + .2, d, e, c, 'd'); }
  G.box(.3, .7, .72, .745, 3.47, 3.53, '#1d1f22');
  // dwie kasy: lada z taśmą, skaner, ekran, terminal, krzesło
  [[1.25, 1.95, 'kasa1', .75], [3.55, 4.25, 'kasa2', 4.65]].forEach(([v0, v1, sign, seat], k) => {
    const u0 = 4.4, u1 = 7.2, m = (v0 + v1) / 2;
    G.box(u0, u1, 0, .08, v0 + .05, v1 - .05, '#3a3d40', 'd'); G.box(u0, u1, .08, .84, v0, v1, '#e4e5e2'); G.box(u0 - .002, u1 + .002, .55, .68, v0 - .004, v1 + .004, '#c8262b', 'td'); G.box(u0 - .002, u1 + .002, .5, .545, v0 - .005, v1 + .005, '#1f9a4a', 'td');
    G.box(u0, u1, .84, .88, v0 - .02, v1 + .02, '#b9bcbf');
    G.box(5.95, u1 - .06, .88, .892, v0 + .08, v1 - .08, '#17181a', 'd');                      // taśma
    for (let u = 6.05; u < u1 - .1; u += .09) G.box(u, u + .006, .892, .8935, v0 + .08, v1 - .08, '#2e3033', 'd');
    G.box(5.5, 5.86, .88, .888, v0 + .12, v1 - .12, '#2a2d30', 'd'); G.box(5.66, 5.69, .888, .89, v0 + .16, v1 - .16, '#e0302a', 'd');   // skaner
    G.box(4.45, 5.3, .88, .9, v0 + .03, v0 + .07, '#8d9094', 'd'); G.box(4.45, 5.3, .88, .9, v1 - .07, v1 - .03, '#8d9094', 'd');
    // ekran kasjera (zwrócony do niego) i wyświetlacz dla klienta
    const inward = seat < m ? -1 : 1, sv = m + inward * .12;
    G.box(5.38, 5.42, .88, 1.14, sv - .02, sv + .02, '#55585c', 'd'); G.box(5.22, 5.6, 1.1, 1.38, sv - .025, sv + .025, '#1d1f22');
    const scr = inward < 0 ? '-v' : '+v'; plate(S, signs.price(k + 2), 5.41, 1.24, sv + inward * .028, .32, .2, scr);
    G.box(5.04, 5.14, .88, 1.02, v0 + (inward < 0 ? v1 - v0 - .16 : .06), v0 + (inward < 0 ? v1 - v0 - .06 : .16), '#2a2d30', 'd');     // terminal po stronie klienta
    // krzesło kasjera
    const cv = k ? 4.72 : .62; G.box(5.78, 5.82, 0, .46, cv - .02, cv + .02, '#55585c'); G.box(5.61, 5.99, .46, .52, cv - .18, cv + .18, '#23262a'); G.box(5.61, 5.99, .52, .92, cv + (k ? .14 : -.18), cv + (k ? .18 : -.14), '#23262a');
    // towar na taśmie
    for (let u = 6.15, i = 0; u < 7.0; u += .26, i++) { const [shape, cell, w, h, d] = fam[['beer', 'box', 'carton', 'tin'][(i + k) % 4]](); stock.add(shape, cell, u, .892, -(m + (i % 2 ? .08 : -.06)), w, h, d, ROT['+v']); }
    // numer kasy na słupku
    G.box(7.06, 7.1, .88, 2.2, m - .02, m + .02, '#b9bcbf'); G.box(7.04, 7.12, 2.2, 2.52, m - .29, m + .29, '#c8262b');
    plate(S, signs.uvs(sign), 7.123, 2.36, m, .56, .2, '+u'); plate(S, signs.uvs(sign), 7.037, 2.36, m, .56, .2, '-u'); E.box(7.05, 7.11, 2.52, 2.6, m - .05, m + .05, '#38e05a');
    // półeczka z gumami i batonami przy końcu taśmy
    G.box(7.2, 7.42, 0, .9, v0 + .08, v1 - .08, '#8d9094', 'd'); for (const y of [.35, .62, .9]) for (let v = v0 + .13; v < v1 - .12; v += .085) stock.add('box', pick(C.box), 7.33, y, -v, .075, .12, .07, ROT['+u']);
  });

  // ==================================================================== owoce i warzywa
  const crate = (u0, u1, y, v0, v1, kind, cell, sz, tiltBack = 0) => {
    const wood = '#a97e46';
    G.box(u0, u1, y - .02, y, v0, v1, wood);
    for (const [a, b, c, d] of [[u0, u1, v0, v0 + .025], [u0, u1, v1 - .025, v1], [u0, u0 + .025, v0 + .025, v1 - .025], [u1 - .025, u1, v0 + .025, v1 - .025]]) { G.box(a, b, y, y + .06, c, d, wood, 'd'); G.box(a, b, y + .09, y + .14, c, d, '#bb9058'); }
    const long = kind === 'bend' || kind === 'rod', sx = long ? sz * (cell === C.cabbage[0] ? 1 : 4.2) : sz, step = long ? [sx * .8, sz * 1.25] : [sz * 1.02, sz * 1.02];
    for (let lay = 0; lay < 2; lay++) for (let u = u0 + .03 + step[0] / 2 + lay * step[0] / 2; u < u1 - step[0] / 2; u += step[0]) for (let v = v0 + .03 + step[1] / 2 + lay * step[1] / 2; v < v1 - step[1] / 2; v += step[1]) {
      if (lay && rnd() < .3) continue;
      stock.add(kind, cell, u + (rnd() - .5) * .012, y + .005 + lay * sz * .72 + tiltBack * (v - v0), -(v + (rnd() - .5) * .012), sx, sz * (.9 + rnd() * .15), sz, long ? (rnd() - .5) * .35 : rnd() * 6.3);
    }
  };
  const [APPLE, APPLE2] = C.apple, [PEPR, PEPY] = C.pepper;
  const piles = [['ball', APPLE, .085], ['ball', C.orange[0], .09], ['ball', C.tomato[0], .08], ['ball', C.potato[0], .085], ['ball', APPLE2, .085], ['ball', C.onion[0], .08], ['ball', C.cabbage[0], .2], ['ball', C.lemon[0], .07], ['bend', C.banana[0], .05], ['rod', C.cucumber[0], .055], ['rod', C.carrot[0], .045], ['ball', PEPR, .095], ['ball', PEPY, .095]];
  let pi = 0; const pile = () => piles[pi++ % piles.length];
  for (const [v0, v1] of [[2.6, 3.6], [5.2, 6.3], [8.0, 9.1]]) {
    const u0 = 8.6, u1 = 11.0, m = (v0 + v1) / 2;
    G.box(u0 + .06, u1 - .06, 0, .62, v0 + .08, v1 - .08, '#2f6b3a', 'd'); G.box(u0, u1, .62, .68, v0, v1, '#8a6436');
    G.box(u0 + .1, u1 - .1, .68, .94, m - .03, m + .03, '#8a6436', 'd');
    for (let u = u0; u < u1 - .1; u += .8) { const [k1, c1, s1] = pile(), [k2, c2, s2] = pile(); crate(u + .02, u + .78, .7, v0 + .02, m - .04, k1, c1, s1); crate(u + .02, u + .78, .7, m + .04, v1 - .02, k2, c2, s2); }
    for (const [u, f] of [[9.3, '-v'], [10.3, '+v']]) { G.box(u - .005, u + .005, .94, 1.12, m - .005, m + .005, '#55585c'); plate(S, signs.price(Math.floor(rnd() * 8)), u, 1.16, m, .24, .12, f); }
  }
  // skrzynki przy ścianie frontowej, na trzech poziomach
  G.box(8.6, 11.2, 0, .34, .29, .8, '#2f6b3a', 'd');
  for (let u = 8.62; u < 11.1; u += .66) { let [k, c, s] = pile(); crate(u, u + .62, .42, .5, .9, k, c, s, .12); [k, c, s] = pile(); crate(u, u + .62, .88, .28, .66, k, c, s, .12); }
  G.box(8.6, 11.2, .8, .86, .25, .68, '#8a6436');
  for (const u of [8.6, 9.9, 11.17]) G.box(u, u + .03, 0, .86, .28, .32, '#8a6436');
  plate(S, signs.uvs('owoce'), 9.8, 2.35, 4.4, 2.2, .46, '-u'); plate(S, signs.uvs('owoce'), 9.82, 2.35, 4.4, 2.2, .46, '+u');
  plate(S, signs.uvs('owoce'), 10, 2.05, HALL.v0 + .02, 2.4, .42, '+v');

  // ==================================================================== pieczywo (szczyt przy wejściu)
  G.box(HALL.u0, .29, 0, 1.95, 6.2, 12.05, '#7a5328', 'l');
  for (const v of [6.2, 7.65, 9.1, 10.55, 12.0]) G.box(.29, .92, 0, 1.9, v, v + .04, '#8a6030', 'd');
  G.box(.29, .95, 0, .32, 6.24, 12.0, '#6a4520', 'd');
  [.36, .76, 1.16, 1.56].forEach((y, lvl) => {
    G.box(.29, .95, y - .035, y, 6.24, 12.0, '#a97e46'); G.box(.93, .95, y, y + .07, 6.24, 12.0, '#bb9058', 'd'); tags('v', 6.3, 11.9, y - .02, .956, '+u');
    for (let v = 6.34; v < 11.9;) {
      const t = Math.floor((v - 6.3) / .72 + lvl) % 4;
      if (t === 0) { stock.add('ball', pick(C.bread), .6, y, -(v + .1), .3, .17, .19, (rnd() - .5) * .2); v += .25; }
      else if (t === 1) { for (const du of [.45, .62, .79]) stock.add('ball', C.bun[0], du, y + (du === .62 ? .02 : 0), -(v + .06 + rnd() * .02), .12, .08, .12, rnd() * 6); v += .14; }
      else if (t === 2) { stock.add('rod', C.baguette[0], .62, y + .005, -(v + .04), .55, .075, .075, (rnd() - .5) * .1); stock.add('rod', C.baguette[0], .62, y + .06, -(v + .075), .55, .07, .07, (rnd() - .5) * .1); v += .11; }
      else { stock.add('ball', C.bread[1], .6, y, -(v + .14), .26, .2, .27, rnd()); v += .3; }
    }
  });
  plate(S, signs.uvs('pieczywo'), .31, 2.15, 9.1, 2.8, .5, '+u');

  // ==================================================================== regały przy ścianie i gondole
  shelving(12.6, 24.6, .25, .8, 1.78, [[.14, ['bag', 'bag', 'box']], [.54, ['box', 'small']], [.94, ['small', 'jar', 'box']], [1.34, ['small', 'tin', 'jar']]]);
  const gondolas = [
    [[2.55, 3.45], [['bag', 'box'], ['box'], ['small', 'box']], [['jar', 'tin'], ['jar'], ['tin', 'small']]],
    [[5.25, 6.15], [['bag'], ['bag', 'small'], ['small']], [['box', 'bag'], ['box'], ['small', 'box']]],
    [[7.95, 8.85], [['drink'], ['drink'], ['carton']], [['drink', 'water'], ['carton'], ['jar', 'tin']]],
  ];
  for (const [[v0, v1], sideA, sideB] of gondolas) {
    const m = (v0 + v1) / 2, lv = k => [[.14, k[0]], [.6, k[1]], [1.06, k[2]]];
    shelving(12.75, 23.85, m, v0, 1.56, lv(sideA)); shelving(12.75, 23.85, m, v1, 1.56, lv(sideB));
    // czoła regału
    for (const [u, f, d] of [[12.75, '-u', -1], [23.85, '+u', 1]]) {
      G.box(Math.min(u, u + d * .02), Math.max(u, u + d * .02), 0, 1.6, v0, v1, '#c8262b'); G.box(Math.min(u, u + d * .15), Math.max(u, u + d * .15), 0, .11, v0 + .04, v1 - .04, '#55585c', 'd');
      for (const y of [.12, .52, .92, 1.28]) { if (y > .2) G.box(Math.min(u, u + d * .15), Math.max(u, u + d * .15), y - .02, y, v0 + .03, v1 - .03, '#e6e7e4'); row([d < 0 ? 'bag' : 'box', 'small'], 'v', v0 + .04, v1 - .04, y, u + d * .145, f, .3); }
      plate(S, signs.price(u < 18 ? 3 : 6), u + d * .024, 1.52, m, .2, .11, f);
    }
  }
  // ---- chemia i karma przy tylnej ścianie, plakaty przy wejściu
  shelving(.98, 7.58, HALL.v1, 11.32, 1.78, [[.14, ['bag', 'box']], [.6, ['box', 'tin']], [1.06, ['jar', 'small', 'box']], [1.42, ['small', 'box']]], {strip: '#1a5aa0'});
  plate(S, signs.uvs('promo'), HALL.u0 + .02, 1.55, 3.9, 1.7, .42, '+u');
  // ---- woda w zgrzewkach
  shelving(32.45, 35.55, .25, .9, 1.55, [[.14, ['water']], [.56, ['water', 'drink']], [1.02, ['drink']]], {strip: '#14707a'});
  plate(S, signs.uvs('napoje'), 34, 2.05, HALL.v0 + .03, 2.4, .42, '+v');
  plate(S, signs.uvs('slodycze'), 18.5, 2.05, HALL.v0 + .03, 3.6, .4, '+v');

  // ==================================================================== PIWO
  const BU0 = 24.6, BU1 = 32.4;
  shelving(BU0, 28.45, .25, .85, 1.78, [[.14, ['beer']], [.55, ['beer']], [1.0, []], [1.45, ['beer', 'beercan']]], {back: '#5a1c14', strip: '#e9b62a'});
  shelving(28.45, BU1, .25, .85, 1.78, [[.14, ['beer']], [.55, ['beer']], [1.0, ['beercan']], [1.45, ['beer']]], {back: '#5a1c14', strip: '#e9b62a'});
  // półka na wysokości pasa: puszki i czteropaki; przy u = 28 wolne miejsce na czteropak do misji
  const fourpack = (u, y, v, cell) => { for (const du of [-.035, .035]) for (const dv of [-.035, .035]) stock.add('can', cell, u + du, y, -(v + dv), .068, .165, .068, 0); G.box(u - .072, u + .072, y + .075, y + .17, v - .072, v + .072, '#c8a060', 't'); G.box(u - .072, u + .072, y + .168, y + .172, v - .022, v + .022, '#a8823c', 'd'); };
  for (let u = 24.75; u < 27.6; u += .19) fourpack(u, 1.0, .75, C.beercan[Math.floor((u - 24.6) / .76) % C.beercan.length]);
  row(['beercan'], 'u', 28.34, 28.45, 1.0, .835, '+v', .17, true);
  plate(S, signs.uvs('price_beer'), 28, .945, .868, .4, .1, '+v');
  plate(S, signs.uvs('piwo'), 28.3, 2.08, HALL.v0 + .034, 3.0, .56, '+v');
  // wisząca tablica nad działem, czytelna z obu stron alejki
  for (const [f, du] of [['-u', -.012], ['+u', .012]]) plate(S, signs.uvs('piwo'), 25.2 + du, 2.55, 2.0, 1.9, .46, f);
  G.box(25.19, 25.21, 2.32, 2.78, 1.04, 2.96, '#3a3d40', 'lr'); for (const v of [1.15, 2.85]) G.box(25.195, 25.205, 2.78, CEIL, v - .005, v + .005, '#55585c');
  // skrzynki z butelkami: na palecie i pod ścianą
  const beerCrate = (u0, y, v0, col, full) => {
    const u1 = u0 + .4, v1 = v0 + .3;
    G.box(u0, u1, y, y + .04, v0, v1, col);
    for (const [a, b, c, d] of [[u0, u1, v0, v0 + .02], [u0, u1, v1 - .02, v1], [u0, u0 + .02, v0 + .02, v1 - .02], [u1 - .02, u1, v0 + .02, v1 - .02]]) { G.box(a, b, y + .04, y + .12, c, d, col, 'd'); G.box(a, b, y + .19, y + .24, c, d, col); }
    for (const a of [u0, u1 - .03]) for (const c of [v0, v1 - .03]) G.box(a, a + .03, y + .12, y + .19, c, c + .03, col, 'td');
    plate(S, signs.uvs('piwo', .28, .08, .44, .7), (u0 + u1) / 2, y + .085, v1 + .001, .16, .07, '+v');
    if (full) { const cell = pick(C.beer); for (let i = 0; i < 5; i++) for (let j = 0; j < 4; j++) stock.add('bottle', cell, u0 + .05 + i * .075, y + .04, -(v0 + .042 + j * .072), .065, .25, .065, 0); }
  };
  G.box(27.0, 28.2, 0, .03, 3.6, 4.5, '#b08c52', 'd'); for (const u of [27.0, 27.54, 28.08]) G.box(u, u + .12, .03, .1, 3.6, 4.5, '#8a6a38'); G.box(27.0, 28.2, .1, .14, 3.6, 4.5, '#b08c52');
  const cc = ['#b3201c', '#1f5a2a', '#1a3a7a'];
  for (let i = 0; i < 2; i++) for (let j = 0; j < 2; j++) { const u = 27.15 + i * .5, v = 3.7 + j * .38; beerCrate(u, .14, v, cc[(i + j) % 3], false); beerCrate(u, .38, v, cc[(i + 2 * j) % 3], false); beerCrate(u, .62, v, cc[(i * 2 + j) % 3], true); }
  plate(S, signs.uvs('zimne'), 27.6, 1.14, 4.05, .9, .24, '+v'); plate(S, signs.uvs('zimne'), 27.6, 1.14, 4.045, .9, .24, '-v'); G.box(27.59, 27.61, .62, 1.02, 4.04, 4.05, '#55585c');

  // ==================================================================== lodówki (nabiał) wzdłuż tylnej ściany
  {
    const u0 = 7.6, u1 = 31.0, vb = HALL.v1, vf = 11.28;
    G.box(u0, u1, 0, .22, vf, vb, '#8d9094', 'd'); G.box(u0, u1, 2.08, 2.34, vf - .02, vb, '#e8eaea'); G.box(u0, u1, .22, 2.08, vb - .04, vb, '#eef4f6', 'b');
    for (let u = u0 + 1.2; u < u1; u += 2.4) plate(S, signs.uvs('nabial'), Math.min(u, u1 - .7), 2.21, vf - .025, 1.0, .2, '-v');
    for (const u of [u0, u1 - .04]) G.box(u, u + .04, .22, 2.08, vf, vb - .04, '#e8eaea');
    const lv = [[.24, ['carton', 'drink']], [.68, ['carton', 'cup']], [1.1, ['cup', 'dairy']], [1.5, ['dairy', 'jar', 'cup']]];
    lv.forEach(([y, kinds], i) => { if (i) G.box(u0, u1, y - .02, y, vf + .06, vb - .04, '#d5dadd'); tags('u', u0, u1, y - .012, vf + .056, '-v'); row(kinds, 'u', u0 + .05, u1 - .05, y, vf + .09, '-v', (lv[i + 1]?.[0] ?? 2.0) - y - .05, false); });
    for (let u = u0, i = 0; u < u1 - .1; u += .78, i++) {
      const b = Math.min(u + .78, u1);
      for (const [a, c, y0, y1] of [[u, u + .035, .22, 2.08], [b - .035, b, .22, 2.08], [u + .035, b - .035, .22, .27], [u + .035, b - .035, 2.02, 2.08]]) G.box(a, c, y0, y1, vf - .03, vf, '#b9bcbf');
      G.box(b - .09, b - .065, .9, 1.45, vf - .07, vf - .045, '#2a2d30');
      Gl.quad([[u + .035, .27, vf - .012], [b - .035, .27, vf - .012], [b - .035, 2.02, vf - .012], [u + .035, 2.02, vf - .012]], '#dff2ff');
      E.box(u + .04, u + .06, .3, 2.0, vf + .02, vf + .035, '#eef8ff', 'b');
    }
  }
  // ==================================================================== zamrażarki skrzyniowe
  for (const v0 of [4.5, 7.2]) {
    const u0 = 29.6, u1 = 31.4, v1 = v0 + 1.0;
    G.box(u0, u1, 0, .1, v0 + .04, v1 - .04, '#55585c', 'd'); for (const [a, b, c, d] of [[u0, u1, v0, v0 + .07], [u0, u1, v1 - .07, v1], [u0, u0 + .07, v0 + .07, v1 - .07], [u1 - .07, u1, v0 + .07, v1 - .07]]) { G.box(a, b, .1, .82, c, d, '#eef1f2', 'd'); G.box(a, b, .82, .87, c, d, '#2a7ac0'); }
    G.box(u0 + .07, u1 - .07, .1, .56, v0 + .07, v1 - .07, '#cfe0e8', 'd');
    for (let u = u0 + .2; u < u1 - .15; u += .24) for (let v = v0 + .22; v < v1 - .15; v += .2) stock.add('bag', pick(C.bag), u, .6 + rnd() * .05, -(v + .09), .2, .22, .1, (rnd() - .5) * .4);
    Gl.quad([[u0 + .07, .862, v0 + .07], [u1 - .07, .862, v0 + .07], [u1 - .07, .862, v1 - .07], [u0 + .07, .862, v1 - .07]], '#dff2ff'); G.box(u0 + .89, u0 + .92, .862, .875, v0 + .07, v1 - .07, '#8d9094');
  }
  plate(S, signs.uvs('mrozonki'), 29.55, 1.9, 6.35, 1.7, .4, '-u'); for (const v of [5.6, 7.1]) G.box(29.555, 29.565, 2.1, CEIL, v - .005, v + .005, '#55585c');
  // ==================================================================== palety promocyjne
  for (const [u0, u1, v0, v1, kinds] of [[26.3, 27.5, 6.8, 7.7, ['box', 'bag']], [4.4, 5.6, 8.0, 9.0, ['box', 'small']]]) {
    G.box(u0, u1, 0, .03, v0, v1, '#b08c52', 'd'); for (const u of [u0, u0 + .54, u1 - .12]) G.box(u, u + .12, .03, .1, v0, v1, '#8a6a38'); G.box(u0, u1, .1, .14, v0, v1, '#b08c52');
    [[.14, 0], [.42, .08], [.7, .18]].forEach(([y, in_]) => { G.box(u0 + in_, u1 - in_, y, y + .015, v0 + in_, v1 - in_, '#c8a060', 'd'); for (const [f, at] of [['-v', v0 + in_ + .03], ['+v', v1 - in_ - .03]]) row(kinds, 'u', u0 + in_, u1 - in_, y + .015, at, f, .26); for (const [f, at] of [['-u', u0 + in_ + .03], ['+u', u1 - in_ - .03]]) row(kinds, 'v', v0 + in_ + .12, v1 - in_ - .12, y + .015, at, f, .26); });
    const um = (u0 + u1) / 2, vm = (v0 + v1) / 2; G.box(um - .008, um + .008, .9, 1.25, vm - .008, vm + .008, '#55585c'); plate(S, signs.uvs('promo'), um, 1.32, vm - .01, .8, .2, '-v'); plate(S, signs.uvs('promo'), um, 1.32, vm + .01, .8, .2, '+v');
  }
  // ==================================================================== lada mięsna i wędliny (tył sali)
  {
    const u0 = 33.2, v0 = 5.6, v1 = HALL.v1;
    G.box(u0 + .06, u0 + .95, 0, .72, v0, v1, '#f0f0ec', 'd'); G.box(u0 + .04, u0 + .06, .3, .5, v0, v1, '#c8262b', 'r'); G.box(u0, u0 + .95, .72, .8, v0 - .02, v1, '#b9bcbf');
    for (let v = v0; v <= v1 - .5; v += 1.29) { G.box(u0 + .02, u0 + .05, .8, 1.28, v, v + .03, '#8d9094'); }
    Gl.quad([[u0 + .02, .8, v1], [u0 + .02, .8, v0], [u0 + .14, 1.3, v0], [u0 + .14, 1.3, v1]], '#dff2ff'); G.box(u0 + .14, u0 + .72, 1.28, 1.31, v0, v1, '#c9ccd0');
    E.box(u0 + .3, u0 + .36, 1.262, 1.278, v0 + .1, v1 - .1, '#ffe8e0', 't');
    const meats = [['salami', 'rod'], ['ham', 'ball'], ['sausage', 'bend'], ['steak', 'ball'], ['dairy', 'box']];
    for (let v = v0 + .08, i = 0; v < v1 - .55; v += .6, i++) {
      const [cat, shape] = meats[i % meats.length];
      G.box(u0 + .16, u0 + .88, .8, .83, v, v + .54, i % 2 ? '#e8eaea' : '#2e3033', 'd'); plate(S, signs.price(i), u0 + .155, .9, v + .27, .14, .07, '-u');
      for (let a = 0; a < 3; a++) for (let b = 0; b < 4; b++) {
        const u = u0 + .27 + a * .22, vv = v + .08 + b * .125, cell = cat === 'dairy' ? pick(C.dairy) : C[cat][0];
        if (shape === 'box') stock.add('box', cell, u, .83 + (a === 1 ? .02 : 0), -vv, .15, .08, .1, -Math.PI / 2);
        else if (shape === 'ball') stock.add('ball', cell, u, .83, -vv, .18, cat === 'ham' ? .13 : .05, .12, rnd() - .5);
        else stock.add(shape, cell, u, .83, -vv, .2, .07, .07, (rnd() - .5) * .3);
      }
    }
    // waga
    G.box(u0 + .3, u0 + .62, 1.31, 1.38, v0 + 1.4, v0 + 1.75, '#e8eaea'); G.box(u0 + .56, u0 + .6, 1.38, 1.62, v0 + 1.45, v0 + 1.7, '#2a2d30');
    // ściana z wędzonkami za ladą
    G.box(35.55, HALL.u1, .9, 2.0, v0, v1, '#f4f4f0', 'r'); G.box(35.3, 35.55, 0, .9, v0, v1, '#b9bcbf', 'd'); G.box(35.4, 35.44, 1.9, 1.93, v0 + .2, v1 - .2, '#8d9094');
    for (let v = v0 + .35; v < v1 - .3; v += .22) { const long = rnd() < .5; stock.add('rod', long ? C.sausage[0] : C.salami[0], 35.42, long ? 1.6 : 1.55, -v, long ? .5 : .36, long ? .07 : .11, long ? .07 : .11, 0, Math.PI / 2); G.box(35.415, 35.425, 1.8, 1.9, v - .004, v + .004, '#55585c'); }
    plate(S, signs.uvs('mieso'), HALL.u1 - .02, 2.2, 8.8, 3.6, .5, '-u');
  }
  // drzwi na zaplecze
  G.box(HALL.u1 - .02, HALL.u1, 0, 2.1, 2.2, 3.4, '#8d9499', 'r'); G.box(HALL.u1 - .05, HALL.u1 - .02, .95, 1.1, 3.2, 3.3, '#2a2d30'); plate(S, signs.uvs('zaplecze'), HALL.u1 - .03, 1.6, 2.8, 1.0, .25, '-u');

  // ==================================================================== strefa wejścia
  const Po = new Geo(), posterMap = buildEntrance({G, P: Po, stock, C, rnd, plate, price: (i, u, y, v, face) => plate(S, signs.price(i), u, y, v, .3, .12, face)});

  // ==================================================================== materiały i siatki
  // większe beżowoszare płytki (0,9 m)
  const tile = canvasTex(256, 256, g => { g.fillStyle = '#978f82'; g.fillRect(0, 0, 256, 256); let s = 3; const r = () => (s = s * 16807 % 2147483647) / 2147483647; for (let i = 0; i < 4; i++) { const x = (i % 2) * 128, y = (i >> 1) * 128; g.fillStyle = ['#c9c1b1', '#c3bbac', '#c6beae', '#ccc5b6'][i]; g.fillRect(x + 1, y + 1, 126, 126); for (let k = 0; k < 260; k++) { g.fillStyle = ['#b7ae9e', '#d8d2c4', '#c0b6a3'][k % 3]; g.globalAlpha = .55; g.fillRect(x + 2 + r() * 122, y + 2 + r() * 122, 1 + r() * 3, 1 + r() * 2); } g.globalAlpha = 1; } }, true);
  const grid = canvasTex(128, 128, g => { g.fillStyle = '#f2f2ee'; g.fillRect(0, 0, 128, 128); g.strokeStyle = '#b4b6b4'; g.lineWidth = 2; for (const p of [1, 65]) { g.beginPath(); g.moveTo(p, 0); g.lineTo(p, 128); g.moveTo(0, p); g.lineTo(128, p); g.stroke(); } }, true);
  G.mesh(basic('dino_solid', vertexColor().rgb), root, 'dino_fixtures');
  const contact = texture(shadows, vec3(uv().x.div(FW), float(1).sub(uv().y.div(FD)), 0).xy).rgb;
  const floorMat = basic('dino_floor', texture(tile, uv().div(1.8)).rgb.mul(contact));
  floorMat.colorNode = floorMat.colorNode.add(vec4(reflection().mul(contact.r), 0));
  Floor.mesh(floorMat, root, 'dino_floor');
  const ceil = new Geo(); ceil.p = Shell.p.slice(-12); ceil.n = Shell.n.slice(-12); ceil.c = Shell.c.slice(-12); ceil.t = Shell.t.slice(-8); ceil.i = [0, 1, 2, 0, 2, 3];
  Shell.p.length -= 12; Shell.n.length -= 12; Shell.c.length -= 12; Shell.t.length -= 8; Shell.i.length -= 6;
  Shell.mesh(basic('dino_wall', vertexColor().rgb), root, 'dino_walls').castShadow = true;
  ceil.mesh(basic('dino_ceiling', texture(grid, uv()).rgb.mul(.92)), root, 'dino_ceiling').castShadow = true;
  const signMat = new THREE.MeshBasicNodeMaterial(); signMat.name = 'dino_signs'; signMat.colorNode = vec4(texture(signs.map, uv()).rgb.mul(1.15).div(vec3(...WB)), 1);
  S.mesh(signMat, root, 'dino_signs');
  const lamp = new THREE.MeshBasicNodeMaterial(); lamp.name = 'dino_lamps'; lamp.colorNode = vertexColor().rgb.mul(1.9).div(vec3(...WB)); E.mesh(lamp, root, 'dino_lamps');
  const glass = new THREE.MeshBasicNodeMaterial({transparent: true, depthWrite: false, side: THREE.DoubleSide}); glass.name = 'dino_glass'; glass.colorNode = vertexColor().rgb; glass.opacityNode = float(.07); Gl.mesh(glass, root, 'dino_glass_panes');
  const posterMat = new THREE.MeshBasicNodeMaterial(); posterMat.name = 'dino_posters'; posterMat.colorNode = vec4(texture(posterMap, uv()).rgb.div(vec3(...WB)), 1);
  Po.mesh(posterMat, root, 'dino_posters');
  const uvCell = uv().mul(vec3(...CELL_SCALE, 0).xy).add(attribute('aCell', 'vec2'));
  const goods = basic('dino_goods', texture(atlas.map, uvCell).rgb);
  let tris = stock.build(goods, root);
  tris += [G, S, Gl, E, Shell, Floor, ceil, Po].reduce((a, b) => a + b.tris, 0);
  root.userData = {tris, items: stock.count};
  return {root, atlas};
}

// --- czteropak do misji: osobny węzeł, początek w uchwycie kartonu -----------------------
export function makeBeer(atlas) {
  const g = new THREE.Group(); g.name = 'beer_pickup';
  const mat = new THREE.MeshStandardNodeMaterial({roughness: .45, metalness: .1}); const c = texture(atlas.map, uv()); mat.colorNode = c; mat.emissiveNode = c.rgb.mul(.45);
  const place = (geo, cell, sx, sy, sz, x, y, z) => { const a = geo.attributes.uv; for (let i = 0; i < a.count; i++) a.setXY(i, ...cellUV(cell, Math.min(1, Math.max(0, a.getX(i))), Math.min(1, Math.max(0, a.getY(i))))); geo.scale(sx, sy, sz); geo.translate(x, y, z); const m = new THREE.Mesh(geo, mat); m.castShadow = false; g.add(m); };
  const H = .165, GRIP = .232, cell = atlas.cells.beercan[0];
  for (const x of [-.035, .035]) for (const z of [-.035, .035]) { const can = new THREE.CylinderGeometry(.5, .5, 1, 14, 1); can.rotateY(Math.PI); can.translate(0, .5, 0); place(can, cell, .066, H, .066, x, -GRIP, z); }
  const wrap = atlas.cells.wrap[0];
  for (const z of [-.0705, .0705]) { const p = new THREE.PlaneGeometry(1, 1); if (z < 0) p.rotateY(Math.PI); place(p, wrap, .14, .11, 1, 0, -GRIP + .105, z); }
  const card = new THREE.MeshStandardNodeMaterial({color: '#b98f50', roughness: .8}); card.emissive.set('#b98f50').multiplyScalar(.4);
  for (const [w, h, d, x, y] of [[.142, .006, .14, 0, -GRIP + .162], [.008, .07, .03, -.045, -.035], [.008, .07, .03, .045, -.035], [.098, .014, .03, 0, 0]]) { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), card); m.position.set(x, y, 0); g.add(m); }
  g.userData.GRIP = GRIP;
  return g;
}

// --- przesuwne drzwi --------------------------------------------------------------------
function makeLeaf(name, glassMat) {
  const g = new THREE.Group(); g.name = name;
  const alu = new THREE.MeshStandardNodeMaterial({color: '#8d9094', roughness: .42, metalness: .55}), w = (DOOR.u1 - DOOR.u0) / 2 - .006, h = DOOR.h;
  const bar = (bw, bh, x, y, bd = .05) => { const m = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bd), alu); m.position.set(x, y, 0); m.castShadow = false; g.add(m); };
  bar(.055, h, -w / 2 + .028, h / 2); bar(.055, h, w / 2 - .028, h / 2); bar(w, .11, 0, .055); bar(w, .08, 0, h - .04); bar(w, .03, 0, 1.05, .056);
  // Pasy bezpieczeństwa na szkle przesuwają się razem ze skrzydłami.
  for (const [y, color] of [[1.12, '#b32320'], [1.15, '#f4c335']]) {
    const band = new THREE.Mesh(new THREE.BoxGeometry(w-.11,.024,.012), new THREE.MeshBasicNodeMaterial({color}));
    band.position.y = y;
    g.add(band);
  }
  const inner = new THREE.MeshBasicNodeMaterial({transparent: true, depthWrite: false, side: THREE.BackSide, color: '#cfe4ee', opacity: .08});
  for (const m of [glassMat, inner]) { if (!m) continue; const geo = new THREE.PlaneGeometry(w - .08, h - .12); geo.setAttribute('color', new THREE.Float32BufferAttribute(new Array(16).fill(1), 4)); const p = new THREE.Mesh(geo, m); p.position.set(0, h / 2, 0); p.renderOrder = 1; g.add(p); }
  return g;
}

// --- cichy szum przesuwanych skrzydeł i gong wejścia, liczone na żywo (bez plików) ---------
function doorSound(snd, kind, gain) {
  const ctx = snd?.ctx, out = snd?.graph?.sfx; if (!ctx || !out || ctx.state !== 'running' || gain <= .02) return;
  const t = ctx.currentTime, env = ctx.createGain(); env.connect(out); env.gain.setValueAtTime(0, t);
  if (kind === 'slide') {
    const n = Math.ceil(ctx.sampleRate * L.SENSOR.travel), buf = ctx.createBuffer(1, n, ctx.sampleRate), d = buf.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
    const src = ctx.createBufferSource(), f = ctx.createBiquadFilter(); src.buffer = buf; f.type = 'bandpass'; f.Q.value = .8; f.frequency.setValueAtTime(700, t); f.frequency.linearRampToValueAtTime(1250, t + L.SENSOR.travel);
    env.gain.linearRampToValueAtTime(.09 * gain, t + .12); env.gain.linearRampToValueAtTime(0, t + L.SENSOR.travel); src.connect(f); f.connect(env); src.start(t);
  } else [[659.3, 0], [523.3, .28]].forEach(([freq, at]) => { const o = ctx.createOscillator(), g = ctx.createGain(); o.frequency.value = freq; g.gain.setValueAtTime(0, t + at); g.gain.linearRampToValueAtTime(.11 * gain, t + at + .02); g.gain.exponentialRampToValueAtTime(.0008, t + at + 1.0); o.connect(g); g.connect(out); env.disconnect(); o.start(t + at); o.stop(t + at + 1.05); });
}

// --- klienci i pracownik: modele przechodniów, stoją przy półkach i oddychają ---------------
function makePeople({Character, peds, scene, light}) {
  const yawOf = {'-v': [L.N[0], L.N[1]], '+v': [-L.N[0], -L.N[1]], '+u': L.T, '-u': [-L.T[0], -L.T[1]]};
  return L.PEOPLE.map(([model, u, v, face], i) => {
    const k = peds?.find(p => p.k.name === model)?.k; if (!k || !Character) return null;
    const c = new Character(k.g, k, scene), [x, n] = L.toWorld(u, v), [dx, dn] = yawOf[face];
    c.root.name = 'dino_person_' + model; c.root.position.set(x, FL, -n); c.root.rotation.y = Math.atan2(dx, -dn);
    c.root.traverse(o => { if (o.isMesh) o.castShadow = false; });
    if (model === 'ped_robotnik') c.root.traverse(o => { if (!o.isMesh || !/workwear/.test(o.material.name)) return; const m = o.material.clone(); m.color.multiply(new THREE.Color('#3fae5a')); o.material = m; });
    c.facing = c.root.rotation.y;
    c.shopTime = i * 4.7;
    light(c.root, .36); c.clip('idle'); c.mix.update(i * 1.7 + .3);
    return c;
  }).filter(Boolean);
}

// --------------------------------------------------------------------------- gra
// Przed zbudowaniem świata kolizji i pokładów: meble, posadzka, sufit.
export function installDino(world, list, decks) { list.push(...L.colliders()); decks.push(...L.decks()); world.ceilingAt = L.ceilingAt; world.doorCeiling = L.doorCeiling; world.doorNear = L.doorNear; }

export function setupDino(world, game, G, {player, snd, Character}) {
  const {scene, camera} = world, dino = world.dino = {layout: L};
  const frame = () => { const g = new THREE.Group(); g.position.set(L.D[0], FL, -L.D[1]); g.rotation.y = Math.atan2(L.T[1], L.T[0]); return g; };
  const root = frame(); root.name = 'dino'; scene.add(root);
  const inside = buildInterior(); root.add(inside.root);
  const beer = makeBeer(inside.atlas); beer.position.set(28.0, 1.0 + beer.userData.GRIP, -.785); beer.rotation.y = Math.PI; root.add(beer);
  // zastępcza ściana za szybą, gdy wnętrze z daleka nie jest rysowane
  const proxy = new THREE.Group(); { const P = new Geo(); P.quad([[5.4, 0, 1.3], [.3, 0, 1.3], [.3, 2.6, 1.3], [5.4, 2.6, 1.3]].reverse(), '#8f8c82'); P.quad([[1.5, 0, .25], [1.5, 0, 3.2], [1.5, 2.6, 3.2], [1.5, 2.6, .25]].reverse(), '#8f8c82'); P.mesh(basic('dino_proxy', vertexColor().rgb, {side: THREE.DoubleSide}), proxy, 'dino_proxy'); } root.add(proxy);
  // próg: klin od chodnika do posadzki
  { const P = new Geo(), y = F + .02 - FL, a = DOOR.u0 - .15, b = DOOR.u1 + .15; P.quad([[a, y, -.95], [b, y, -.95], [b, 0, -.1], [a, 0, -.1]], '#8f8b84'); P.quad([[a, 0, -.1], [b, 0, -.1], [b, 0, .26], [a, 0, .26]], '#77756f'); P.quad([[a, y - .1, -.95], [a, y, -.95], [a, 0, -.1], [a, y - .1, -.1]], '#77756f'); P.quad([[b, y - .1, -.1], [b, 0, -.1], [b, y, -.95], [b, y - .1, -.95]], '#77756f'); const m = new THREE.MeshStandardNodeMaterial({vertexColors: true, roughness: .85, side: THREE.DoubleSide}); P.mesh(m, root, 'dino_threshold').receiveShadow = true; }
  // skrzydła drzwi (szyba taka sama jak w reszcie przeszklenia)
  let pane = null; scene.traverse(o => { if (!pane && o.isMesh && o.material.name === 'mk_glass') pane = o.material; });
  const half = (DOOR.u1 - DOOR.u0) / 2, leaves = [['dino_door_l', DOOR.u0 + half / 2, -1], ['dino_door_r', DOOR.u1 - half / 2, 1]].map(([name, u, s]) => { const g = makeLeaf(name, pane); g.position.set(u, 0, -.055); root.add(g); return {g, u, s}; });
  // cień kontaktowy pod postacią we wnętrzu
  const blob = new THREE.Mesh(new THREE.CircleGeometry(.42, 20).rotateX(-Math.PI / 2), (() => { const m = new THREE.MeshBasicNodeMaterial({transparent: true, depthWrite: false, color: 0}); m.opacityNode = smoothstep(.5, .05, uv().sub(vec3(.5, .5, 0).xy).length()).mul(.42); return m; })()); blob.visible = false; blob.name = 'dino_blob'; scene.add(blob);

  // postacie we wnętrzu: słońce zasłania dach, więc dostają własne światło (emissive z mapy)
  const glowOf = root => { const list = [], cache = new Map(); root?.traverse(o => { if (!o.isMesh) return; const f = m => { if (cache.has(m)) return cache.get(m); const c = m.clone(); c.emissiveMap = c.map; c.emissive.copy(c.color).multiply(new THREE.Color('#fff5e7')); c.emissiveIntensity = 0; cache.set(m, c); list.push(c); return c; }; o.material = Array.isArray(o.material) ? o.material.map(f) : f(o.material); }); return k => { for (const m of list) m.emissiveIntensity = k; }; };
  const playerGlow = glowOf(player);
  dino.light = (obj, k = .42) => glowOf(obj)(k);           // np. kasjer(ka) z misji
  dino.moving = leaves.map(l => l.g); dino.beer = beer; dino.inside = inside.root; dino.stats = inside.root.userData;

  const people = makePeople({Character, peds: G.peds, scene, light: dino.light});
  for (const c of people) {
    const shade = blob.clone();
    shade.position.set(0, .014, 0);
    shade.scale.set(.78, 1, .72);
    c.root.add(shade);
  }
  dino.people = people; dino.moving.push(...people.map(c => c.root));

  const door = dino.door = L.newDoor(); let closed = false, indoor = 0, opened = 0, way = 0;
  const setDoor = () => { for (const l of leaves) l.g.position.x = l.u + l.s * half * .96 * (door.open * door.open * (3 - 2 * door.open)); const block = L.doorBlocks(door); if (block !== closed) { closed = block; world.colliders.setDynamic('dino_door', block ? L.doorCollider() : null); } };
  setDoor();
  const show = () => {
    const [u, v] = L.toLocal(camera.position.x, -camera.position.z), d = Math.hypot(u - 18, v - 6);
    inside.root.visible = d < 30 || (d < 55 && (v < 0 || u < 0)); proxy.visible = !inside.root.visible; beer.visible = beer.userData.taken ? beer.visible : inside.root.visible;
  };
  dino.update = dt => {
    const walkers = [];
    if (game.mode !== 'car') walkers.push(game.player.state.position);
    for (const p of G.peds || []) if (Math.abs(p.x - 431) < 6 && Math.abs(p.z + 388) < 6) walkers.push({x: p.x, z: p.z});
    L.doorStep(door, dt, walkers); setDoor(); show();
    // szum przy każdym ruchu skrzydeł, gong przy otwarciu z zamkniętych
    const move = Math.sign(door.open - opened); if (move && move !== way) { const [x, n] = L.toWorld((DOOR.u0 + DOOR.u1) / 2, 0), loud = Math.max(0, 1 - Math.hypot(camera.position.x - x, -camera.position.z - n) / 14); doorSound(snd, 'slide', loud); if (move > 0 && opened === 0) doorSound(snd, 'chime', loud); } way = move; opened = door.open;
    for (const c of people) { const d = Math.hypot(camera.position.x - c.root.position.x, camera.position.z - c.root.position.z); c.root.visible = inside.root.visible; c.lod(d > 6); if (inside.root.visible && d < 25) {
      // Klienci przenoszą wzrok między produktami i odwracają się ku mijającej ich osobie.
      c.shopTime += dt;
      const p = game.player.state.position, dx = p.x - c.root.position.x, dz = p.z - c.root.position.z;
      const a = Math.atan2(dx, dz) - c.facing;
      const turn = Math.hypot(dx,dz) < 1.65 ? Math.sin(a)*.58 : Math.sin(c.shopTime*.82)*.24;
      c.root.rotation.y += (c.facing + turn - c.root.rotation.y) * Math.min(1,dt*3);
      c.mix.update(dt);
    } }
    const p = game.player.state.render.position, inHall = game.mode === 'foot' && L.insideHall(p.x, p.z);
    indoor += ((inHall ? 1 : 0) - indoor) * Math.min(1, dt * 5); playerGlow(.42 * indoor);
    blob.visible = inHall; if (inHall) blob.position.set(p.x, p.y + .012, p.z);
  };
  show();
  return dino;
}

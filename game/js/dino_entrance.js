// Strefa wejścia Dino: wózki, kosz, maty, stojaki z gazetkami, grill z węglem, kwiaty i plakaty (treści zmyślone).
// Układ lokalny i kolizje jak w dino_layout.js; bryły i towary trafiają do tych samych siatek co reszta sali.
import * as THREE from 'three/webgpu';

const CW = 512, CH = 384;
// plakaty i okładki gazetek: jeden canvas 3 x 2
function makePosters() {
  const c = document.createElement('canvas'); c.width = CW * 3; c.height = CH * 2; const g = c.getContext('2d'), rect = {}; let n = 0;
  const text = (s, x, y, px, col, w = 470) => { g.fillStyle = col; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `800 ${px}px "Arial Narrow", Arial, sans-serif`; g.fillText(s, x, y, w); };
  const oval = (col, x, y, rx, ry, rot = 0) => { g.fillStyle = col; g.beginPath(); g.ellipse(x, y, rx, ry, rot, 0, 7); g.fill(); };
  const poster = (name, bg, draw) => { const i = n++; g.save(); g.translate((i % 3) * CW, Math.floor(i / 3) * CH); g.fillStyle = bg; g.fillRect(0, 0, CW, CH); g.strokeStyle = '#ffffff'; g.lineWidth = 12; g.strokeRect(12, 12, CW - 24, CH - 24); draw(); g.restore(); rect[name] = [(i % 3) * CW, Math.floor(i / 3) * CH]; };
  poster('grill', '#8a1a12', () => { text('CZAS NA GRILLA', 256, 68, 62, '#ffd23a'); for (let i = 0; i < 4; i++) { oval('#c8642a', 150 + i * 70, 190, 26, 78, .5); oval('#e8a050', 144 + i * 70, 176, 7, 50, .5); } text('kiełbasa śląska  14,99 zł/kg', 256, 316, 40, '#ffffff'); });
  poster('bread', '#f0dfb8', () => { text('ŚWIEŻE PIECZYWO', 256, 70, 60, '#6a3a0c'); oval('#b8701e', 256, 196, 150, 70); for (const x of [180, 240, 300]) oval('#e0a850', x, 180, 14, 46, .6); text('codziennie od 6:00', 256, 314, 46, '#8a1a12'); });
  poster('fest', '#1d5a8a', () => { text('FESTYN NAD CZARNĄ', 256, 72, 54, '#ffffff'); for (let i = 0; i < 7; i++) oval(['#f2c21a', '#e8362a', '#4ac24a'][i % 3], 68 + i * 63, 140 + (i % 2) * 18, 20, 28); text('sobota, Rynek w Rakowie', 256, 238, 44, '#ffd23a'); text('muzyka · pierogi · loteria', 256, 308, 38, '#ffffff'); });
  poster('job', '#1f7a3e', () => { text('DOŁĄCZ DO ZESPOŁU', 256, 82, 52, '#ffffff'); text('sprzedawca-kasjer', 256, 190, 56, '#ffe23a'); text('zapytaj przy kasie', 256, 292, 44, '#ffffff'); });
  for (const [name, bg, a, b] of [['paper1', '#ffe23a', '#c8262b', 'masło 5,49'], ['paper2', '#f4f4f0', '#1f7a3e', 'pomidory 6,99']]) poster(name, bg, () => { g.fillStyle = a; g.fillRect(24, 24, 464, 110); text('GAZETKA', 256, 80, 84, '#ffffff'); oval(a, 160, 232, 82, 70); oval('#e8a020', 340, 240, 90, 62); text(b, 256, 340, 50, '#14161a'); });
  const map = new THREE.CanvasTexture(c); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8;
  const uvs = name => { const [x, y] = rect[name], u0 = (x + 2) / c.width, u1 = (x + CW - 2) / c.width, v1 = 1 - (y + 2) / c.height, v0 = 1 - (y + CH - 2) / c.height; return [[u0, v0], [u1, v0], [u1, v1], [u0, v1]]; };
  return {map, uvs};
}

export function buildEntrance({G, P, stock, C, rnd, plate, price}) {
  const posters = makePosters(), show = (name, u, y, v, w, face) => plate(P, posters.uvs(name), u, y, v, w, w * .75, face);
  const DARK = '#2a2d30', STEEL = '#a9adb2', WOOD = '#8a6436';

  // wózki wsunięte jeden w drugi (kosz z drutu, czerwona rączka, kółka), przy bocznej ścianie
  for (let i = 0; i < 5; i++) {
    const v0 = 3.96 + i * .33, v1 = v0 + .84, u0 = .36, u1 = .96, y0 = .5, y1 = .9, bar = (a, b, c, d, e, f, col = STEEL) => G.box(a, b, c, d, e, f, col, 'd');
    for (const y of [y0, .7, y1]) { bar(u0, u0 + .012, y, y + .012, v0, v1); bar(u1 - .012, u1, y, y + .012, v0, v1); bar(u0, u1, y, y + .012, v1 - .012, v1); }
    for (let v = v0 + .1; v < v1; v += .12) { bar(u0, u0 + .006, y0, y1, v, v + .006); bar(u1 - .006, u1, y0, y1, v, v + .006); }
    for (let u = u0 + .1; u < u1 - .05; u += .1) bar(u, u + .006, y0, y0 + .006, v0 + .05, v1);
    for (const u of [u0 + .04, u1 - .06]) { bar(u, u + .02, .11, y0, v0 + .12, v0 + .14); bar(u, u + .02, .11, y0, v1 - .16, v1 - .14); bar(u, u + .02, .14, .16, v0 + .12, v1 - .14); G.box(u - .005, u + .025, 0, .11, v0 + .08, v0 + .18, DARK); G.box(u - .005, u + .025, 0, .11, v1 - .2, v1 - .1, DARK); bar(u, u + .02, y1, 1.02, v0, v0 + .02); }
    G.box(u0, u1, 1.0, 1.045, v0 - .03, v0 + .012, '#c8262b');
  }
  // Prowadnice i blokady wózków przy ścianie.
  for (const u of [.31,1.015]) {
    G.box(u,u+.034,.14,.18,3.98,6.14,STEEL);
    for (const v of [4,6.07]) G.box(u,u+.034,.005,.14,v,v+.045,DARK);
  }
  for (let i=0;i<5;i++) {
    const v = 3.96 + i*.33;
    G.box(.78,.89,.965,1.064,v-.065,v+.036,DARK);
    G.box(.8,.87,1.01,1.024,v-.068,v-.065,STEEL);
  }
  // Dwustronny czujnik nad progiem.
  G.box(2.26,2.56,2.03,2.11,-.13,.28,DARK);
  G.box(2.37,2.45,2.05,2.075,-.132,.282,'#86c752');
  // kosz na śmieci
  G.box(.27, .68, 0, .82, 2.62, 3.06, '#1f6b3a', 'd'); G.box(.25, .7, .82, .9, 2.6, 3.08, '#3a3d40'); G.box(.681, .684, .5, .68, 2.72, 2.96, '#0e0f10', 'fbtdl');
  // maty: przy drzwiach i przy wyjściu z kas
  for (const [u0, u1, v0, v1] of [[1.5, 3.32, .3, 1.55], [3.1, 4.25, 2.15, 3.35]]) { G.box(u0, u1, 0, .006, v0, v1, '#8a1f1c', 'd'); G.box(u0 + .08, u1 - .08, .006, .009, v0 + .08, v1 - .08, '#34373a', 'd'); for (let v = v0 + .16; v < v1 - .14; v += .09) G.box(u0 + .14, u1 - .14, .009, .011, v, v + .025, '#26282b', 'd'); }
  // stojaki z gazetkami
  for (const u0 of [3.66, 7.46]) {
    const u1 = u0 + .68;
    for (const u of [u0, u1 - .03]) G.box(u, u + .03, 0, 1.3, .3, .34, DARK, 'd');
    G.box(u0, u1, 1.3, 1.34, .28, .36, '#c8262b');
    [.28, .62, .96].forEach((y, i) => { G.box(u0, u1, y - .02, y, .28, .6, STEEL); G.box(u0, u1, y, y + .05, .585, .6, STEEL, 'd'); for (let k = 0; k < 3; k++) G.box(u0 + .05 + k * .21, u0 + .23 + k * .21, y, y + .03 + rnd() * .03, .38, .56, '#e8e4d8', 'd'); for (let k = 0; k < 3; k++) show((i + k) % 2 ? 'paper1' : 'paper2', u0 + .14 + k * .21, y + .15, .575, .19, '+v'); });
  }
  // grill kulisty i worki z węglem na niskim podeście
  G.box(4.4, 6.3, 0, .1, 5.02, 5.68, WOOD, 'd');
  for (let i = 0; i < 3; i++) for (let j = 0; j < 3 - i; j++) stock.add('bag', C.coal[0], 4.62 + j * .4 + i * .2, .1 + i * .25, -5.35, .38, .34, .2, Math.PI + (rnd() - .5) * .2);
  for (const du of [-.18, .18]) for (const dv of [-.17, .17]) G.box(5.9 + du - .012, 5.9 + du + .012, .1, .6, 5.35 + dv - .012, 5.35 + dv + .012, DARK, 'd');
  stock.add('ball', C.black[0], 5.9, .5, -5.35, .6, .34, .6); stock.add('ball', C.black[0], 5.9, .74, -5.35, .58, .26, .58);
  G.box(5.86, 5.94, .98, 1.03, 5.31, 5.39, '#c8262b');
  G.box(5.19, 5.21, .5, 1.1, 5.02, 5.04, DARK); for (const [face, v] of [['-v', 5.015], ['+v', 5.045]]) show('grill', 5.2, 1.32, v, .6, face);
  // kwiaciarnia: trzy stopnie z wiadrami
  [[8.0, 8.34, .12], [8.34, 8.68, .34], [8.68, 9.0, .56]].forEach(([v0, v1, h], step) => {
    G.box(5.6, 7.2, 0, h, v0, v1, '#2f6b3a', 'd'); G.box(5.6, 7.2, h, h + .025, v0, v1, '#bb9058', 'd');
    for (let u = 5.8, k = 0; u < 7.1; u += .31, k++) {
      const v = (v0 + v1) / 2, petal = C.petal[(k + step * 2) % C.petal.length];
      stock.add('cup', C.black[0], u, h + .025, -v, .22, .24, .22);
      for (let f = 0; f < 7; f++) { const a = f * .9 + k, r = f ? .07 : 0, x = u + Math.cos(a) * r, z = v + Math.sin(a) * r, top = h + .42 + rnd() * .12; stock.add('rod', C.stem[0], x, (h + .2 + top) / 2, -z, top - h - .2, .012, .012, 0, Math.PI / 2); stock.add('ball', petal, x, top - .02, -z, .085, .065, .085, rnd() * 6); }
    }
  });
  for (const [face, v] of [['-v', 7.985], ['+v', 9.015]]) price(3, 6.4, .06, v, face);
  // plakaty na pustych ścianach
  show('fest', .265, 1.72, 5.45, .9, '+u');
  show('job', 6.0, 1.34, .265, .86, '+v');
  show('bread', 2.2, 2.02, 12.035, .8, '-v'); show('grill', 4.3, 2.02, 12.035, .8, '-v'); show('fest', 6.4, 2.02, 12.035, .8, '-v');
  return posters.map;
}

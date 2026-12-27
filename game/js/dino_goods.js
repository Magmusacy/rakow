// Towary w Dino: atlas etykiet (zmyślone marki, rysowane na canvasie) i kształty opakowań, owoców i wypieków.
// Jeden kształt = jeden InstancedMesh; wariant to komórka atlasu w atrybucie aCell.
import * as THREE from 'three/webgpu';

const COLS = 16, ROWS = 8, CW = 128, CH = 256, PAD = .012;
export const cellUV = (i, u, v) => [(i % COLS + PAD + u * (1 - 2 * PAD)) / COLS, 1 - (Math.floor(i / COLS) + 1 - PAD - v * (1 - 2 * PAD)) / ROWS];

// --- etykiety -------------------------------------------------------------
export function makeAtlas() {
  const c = document.createElement('canvas'); c.width = COLS * CW; c.height = ROWS * CH; const g = c.getContext('2d');
  const cells = {}; let n = 0;
  const cell = (cat, draw) => { const i = n++; if (i >= COLS * ROWS) throw new Error('atlas Dino pełny'); g.save(); g.translate((i % COLS) * CW, Math.floor(i / COLS) * CH); g.beginPath(); g.rect(0, 0, CW, CH); g.clip(); draw(); g.restore(); (cells[cat] ??= []).push(i); return i; };
  const fill = (col, x, y, w, h) => { g.fillStyle = col; g.fillRect(x, y, w, h); };
  const text = (s, y, px, col, w = 100, x = 64, font = '800') => { g.fillStyle = col; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `${font} ${px}px "Arial Narrow", Arial, sans-serif`; g.fillText(s, x, y, w); };
  const oval = (col, x, y, rx, ry, rot = 0) => { g.fillStyle = col; g.beginPath(); g.ellipse(x, y, rx, ry, rot, 0, 7); g.fill(); };
  const shine = () => { const q = g.createLinearGradient(0, 0, CW, 0); for (const [t, a] of [[0, .28], [.3, 0], [.4, -.0], [.62, 0], [1, .28]]) q.addColorStop(t, `rgba(0,0,0,${a})`); g.fillStyle = q; g.fillRect(0, 0, CW, CH); fill('rgba(255,255,255,.22)', 38, 0, 7, CH); };
  // butelka: kapsel, szyjka i szkło, etykieta
  const bottle = (cat, glass, cap, paper, ink, accent, name, sub) => cell(cat, () => { fill(glass, 0, 0, CW, CH); fill(cap, 0, 0, CW, 16); fill(paper, 0, 52, CW, 26); text(name.split(' ')[0], 65, 17, ink, 84); fill(paper, 0, 118, CW, 92); fill(accent, 0, 118, CW, 9); fill(accent, 0, 201, CW, 9); const w = name.split(' '); w.forEach((s, k) => text(s, 147 + k * 23 - (w.length - 1) * 6, 27, ink, 92)); text(sub, 188, 14, accent, 80); shine(); });
  const can = (cat, body, ink, accent, name, sub) => cell(cat, () => { fill(body, 0, 0, CW, CH); fill(accent, 0, 160, CW, 56); oval(accent, 64, 66, 24, 24); oval(body, 64, 66, 15, 15); const w = name.split(' '); w.forEach((s, k) => text(s, 112 + k * 28 - (w.length - 1) * 8, 32, ink, 96)); text(sub, 188, 18, body, 88); fill('#c9cdd0', 0, 0, CW, 17); fill('#b4b8bb', 0, 242, CW, 14); shine(); });
  // karton, pudełko: przód na całej komórce
  const box = (cat, bg, ink, accent, name, sub, art) => cell(cat, () => { fill(bg, 0, 0, CW, CH); fill(accent, 0, 0, CW, 34); text(sub, 18, 17, '#fff', 112); const w = name.split(' '); w.forEach((s, k) => text(s, 66 + k * 34, 36, ink, 112)); art?.(); fill(accent, 0, 232, CW, 24); });
  const bag = (cat, bg, ink, accent, name, sub, art) => cell(cat, () => { fill(bg, 0, 0, CW, CH); fill('#d8dadc', 0, 0, CW, 14); fill('#d8dadc', 0, 242, CW, 14); oval(accent, 64, 82, 60, 44, -.15); const w = name.split(' '); w.forEach((s, k) => text(s, 82 + k * 30 - (w.length - 1) * 15, 32, ink, 104)); text(sub, 142, 18, ink, 110); art?.(); for (let x = 4; x < CW; x += 10) { fill('rgba(0,0,0,.12)', x, 0, 3, 14); fill('rgba(0,0,0,.12)', x, 242, 3, 14); } shine(); });
  const dots = (cols, y, r, seed = 1) => () => { let s = seed * 9973; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647; for (let i = 0; i < 26; i++) oval(cols[i % cols.length], 14 + rnd() * 100, y + rnd() * 56, r * (.7 + rnd() * .6), r * (.5 + rnd() * .5), rnd() * 3); };

  const BEERS = [['RAK JASNY', '#f0e6c8', '#7a1712', '#c23326'], ['CZARNA RZEKA', '#182430', '#f2e9d0', '#c9a24a'], ['ZŁOTY KŁOS', '#e7b32e', '#3a2408', '#7b4a10'], ['MŁYNARZ', '#e9e4d6', '#1d4a2c', '#1d6b3c'], ['BAKAŁARZ', '#7a1420', '#f4e8cf', '#d8ad4e'], ['STARY WÓJT', '#efe1bd', '#2c1c10', '#8b5a1d'], ['ARIAŃSKIE', '#1d3d6e', '#f1ead8', '#d9b257'], ['NOCNY PUSZCZYK', '#20201f', '#f5c542', '#d96c1e']];
  BEERS.forEach(([name, paper, ink, accent], i) => { bottle('beer', i % 3 === 1 ? '#244a26' : '#4a2710', accent, paper, ink, accent, name, ['pils', 'lager', 'pszeniczne', 'porter'][i % 4] + ' · 0,5 l'); can('beercan', paper, ink, accent, name, '0,5 l · 5,2%'); });
  for (const [name, glass, cap, paper, ink, sub] of [['ŹRÓDLANKA', '#bfe0ee', '#1f62c4', '#f4f8fb', '#1456a8', 'niegazowana 1,5 l'], ['BĄBELEK', '#a9d8d0', '#14976b', '#eef7f2', '#0d6b4a', 'gazowana 1,5 l'], ['KRYNICZKA', '#cfe4f2', '#c8322a', '#ffffff', '#c8322a', 'źródlana 1,5 l'], ['ORANŻKA', '#e8791a', '#f4f4f4', '#ffd23a', '#9a3608', 'pomarańczowa'], ['KOLEŚ COLA', '#2a120c', '#c8322a', '#c8322a', '#fff', '2 l'], ['CYTRYNKA', '#d9e24a', '#2f8f3a', '#f6f7d8', '#356a10', 'lemoniada'], ['MALINKA', '#b8203c', '#f4f4f4', '#f7dbe0', '#8a0f28', 'napój 1,5 l'], ['TYMBARKOWY SAD', '#d8a21c', '#3c7a28', '#f3efdc', '#2f6b22', 'sok jabłkowy']]) bottle('drink', glass, cap, paper, ink, cap, name === 'TYMBARKOWY SAD' ? 'ZIELONY SAD' : name, sub);
  for (const [name, bg, ink, ac, sub, art] of [['MLEKO ŁĄCKIE', '#f4f7fa', '#1553a0', '#2a6fc4', '3,2% 1 l', dots(['#fff', '#cfe0f0'], 150, 17)], ['MLEKO LEKKIE', '#f4f7fa', '#1f7a3e', '#2e9a50', '1,5% 1 l', dots(['#e6f2e6'], 150, 17, 2)], ['SOK JABŁKO', '#eef4d2', '#2c6b1c', '#5a9a28', '100% 1 l', dots(['#8fbf2e', '#d8432e'], 156, 15, 3)], ['SOK POMARAŃCZ', '#fff1d0', '#c25400', '#e8791a', '100% 1 l', dots(['#f29a1f'], 156, 17, 4)], ['SOK PORZECZKA', '#f0e2f0', '#5a1a62', '#7a2a80', 'nektar 1 l', dots(['#4a1650', '#7a2a80'], 156, 11, 5)], ['KEFIR', '#eaf6f6', '#117a86', '#1c96a4', '400 g', dots(['#cfeaec'], 140, 15, 6)], ['MAŚLANKA', '#fbf3df', '#9a6a10', '#c8962a', '1 l', dots(['#f4e2b0'], 140, 15, 7)], ['ŚMIETANKA', '#fdfbf4', '#a0262a', '#c8322a', '30% 0,5 l', dots(['#f2e8da'], 150, 15, 8)]]) box('carton', bg, ink, ac, name, sub, art);
  for (const [name, bg, ink, ac, sub, art] of [['PŁATKI ZBOŻOWE', '#f2c230', '#7a2a0c', '#c8322a', 'chrupiące 500 g', dots(['#b87a24', '#e8b050'], 150, 11)], ['CHOCO KULKI', '#5a2c14', '#ffd66a', '#e8791a', 'czekoladowe', dots(['#2a1206', '#8a4a1c'], 150, 12, 2)], ['MUSLI SADOWE', '#ddeacb', '#2f5a18', '#4f8a28', 'z owocami', dots(['#c8322a', '#d9a24a', '#7a3a8a'], 150, 10, 3)], ['MAKARON ŚWIDERKI', '#1d4f9a', '#ffe58a', '#c8322a', '500 g', dots(['#f2c84a'], 150, 9, 4)], ['HERBATA CZARNA', '#8a1a1c', '#f6e6c0', '#c9a24a', '100 torebek', dots(['#3a5a1c', '#5a7a2c'], 150, 13, 5)], ['HERBATA MIĘTOWA', '#1f6b46', '#eaf6e4', '#8cc06a', '40 torebek', dots(['#9ad06a', '#4a9a3a'], 150, 14, 6)], ['KAWA PORANNA', '#2c1a10', '#f0d9b0', '#9a5a24', 'mielona 450 g', dots(['#6a3a1a', '#4a2610'], 150, 10, 7)], ['HERBATNIKI', '#e8d3a0', '#7a3a10', '#b85a1c', 'maślane', dots(['#c8923e', '#dcae5a'], 150, 18, 8)], ['WAFELKI', '#c8322a', '#fff0c0', '#7a1712', 'orzechowe', dots(['#d9a24a'], 150, 15, 9)], ['KASZA GRYCZANA', '#efe7d2', '#5a4018', '#8a6a2a', '4 x 100 g', dots(['#8a6030', '#a87a3a'], 150, 7, 10)], ['RYŻ BIAŁY', '#f4f4f2', '#1a4a8a', '#2a6fc4', '1 kg', dots(['#e8e4d8', '#d8d2c0'], 150, 7, 11)], ['PROSZEK BIELIK', '#eef4fb', '#0f4aa0', '#e8362a', 'do prania 3 kg', dots(['#7ab8f0', '#bfe0ff'], 150, 20, 12)]]) box('box', bg, ink, ac, name, sub, art);
  for (const [name, bg, ink, ac, sub, art] of [['CHRUPKI PAPRYKA', '#c8322a', '#fff', '#8a1410', 'chipsy 150 g', dots(['#f2c040', '#e8a828'], 168, 17)], ['CHIPSY SÓL', '#1f5fa8', '#fff', '#e8b62a', '150 g', dots(['#f2d060'], 168, 17, 2)], ['CHIPSY CEBULKA', '#3f8f45', '#fff', '#1f5a28', '150 g', dots(['#f2d060', '#d8e890'], 168, 17, 3)], ['PALUSZKI', '#e9b62a', '#4a2408', '#c8652a', 'z solą 200 g', dots(['#a8601c'], 168, 9, 4)], ['CUKIER', '#f4f4f0', '#c8322a', '#cfe0f2', 'biały 1 kg'], ['MĄKA PSZENNA', '#efe6cc', '#5a3a10', '#e8c46a', 'typ 450 · 1 kg', dots(['#d9a83a'], 176, 8, 5)], ['ŻELKI MIŚKI', '#7a3a9a', '#fff', '#e8508a', '200 g', dots(['#f2c22a', '#e8362a', '#4ac24a', '#ff8a2a'], 168, 12, 6)], ['KRÓWKI', '#d99a2a', '#3a1c04', '#f6e0a0', 'ciągutki', dots(['#8a5a1c', '#f2dca0'], 168, 13, 7)], ['KARMA MRUCZEK', '#e8782a', '#fff', '#5a2a08', 'dla kota', dots(['#7a4a22'], 168, 10, 8)], ['PIEROGI RUSKIE', '#e8f2f8', '#1a4a8a', '#8ac0e0', 'mrożone 450 g', dots(['#f2e2b8', '#e8d29a'], 168, 17, 9)], ['FRYTKI', '#c8322a', '#ffe070', '#8a1410', 'mrożone 750 g', dots(['#f2c040'], 168, 9, 10)], ['WARZYWA NA ZUPĘ', '#2e7d43', '#fff', '#a8d060', 'mrożone', dots(['#e8782a', '#6ab04a', '#f2e2a0'], 168, 11, 11)]]) bag('bag', bg, ink, ac, name, sub, art);
  for (const [name, content, lid, paper, ink] of [['DŻEM TRUSKAWKA', '#8a1020', '#c8322a', '#f6ecd8', '#8a1020'], ['OGÓRKI KISZONE', '#6a7a28', '#2e6b2a', '#f0eed8', '#2e5a1a'], ['MIÓD Z PASIEKI', '#d8920e', '#e8b62a', '#fdf2cc', '#6a3a04'], ['BURACZKI', '#5a0e2a', '#e8e4da', '#f4e8ea', '#5a0e2a'], ['SOS POMIDOR', '#b82a12', '#2e7d43', '#fff2e0', '#a01c0a'], ['MUSZTARDA', '#c8a21c', '#1d1d1f', '#fff8d8', '#4a3a04'], ['KAPUSTA', '#c8c27a', '#1f5fa8', '#f4f6ea', '#3a5a1a'], ['POWIDŁA', '#3a0e3a', '#c9a24a', '#f2e6f2', '#4a144a']]) cell('jar', () => { fill(content, 0, 0, CW, CH); fill(lid, 0, 0, CW, 40); fill(paper, 0, 100, CW, 104); name.split(' ').forEach((s, k) => text(s, 132 + k * 34, 27, ink, 96)); shine(); });
  for (const [name, paper, ink, ac] of [['FASOLKA', '#c8462a', '#fff', '#f2c040'], ['GROSZEK', '#3f8f45', '#fff', '#d8e890'], ['KUKURYDZA', '#f2c230', '#5a3a08', '#3f8f45'], ['TUŃCZYK', '#1d4f8a', '#fff', '#e8782a'], ['GULASZ', '#6a2a1a', '#f6e0b0', '#c8322a'], ['PASZTET', '#e8d9b0', '#6a2a10', '#c8652a']]) can('tin', paper, ink, ac, name, '400 g');
  for (const [name, bg, ink, ac] of [['JOGURT TRUSKAWKA', '#f8dbe2', '#a0143a', '#e0486a'], ['JOGURT NATURALNY', '#f6f8fa', '#1a5aa0', '#4a90d0'], ['SEREK WIEJSKI', '#fff6da', '#3a6a18', '#7ab038'], ['SEREK WANILIA', '#fdf0c4', '#7a4a08', '#e8b62a'], ['ŚMIETANA 18%', '#eef6fb', '#14508a', '#c8322a'], ['DESER KAKAO', '#e8d2bc', '#4a2008', '#8a4a1c']]) cell('cup', () => { fill(bg, 0, 0, CW, CH); fill(ac, 0, 0, CW, 30); name.split(' ').forEach((s, k) => text(s, 100 + k * 46, 38, ink, 108)); oval(ac, 64, 210, 34, 22); });
  for (const [name, bg, ink, ac] of [['MASŁO EXTRA', '#f4d44a', '#1a3a7a', '#1a5aa0'], ['SER GOUDA', '#f6c842', '#7a1712', '#c8322a'], ['SER SALAMI', '#e8b83a', '#1d4a1c', '#2e7d43'], ['TWARÓG', '#f4f6f8', '#1a4a8a', '#3a8ad0'], ['MARGARYNA', '#8ac0e0', '#0f3a6a', '#fff'], ['PARÓWKI', '#d9685a', '#fff', '#8a2a20']]) box('dairy', bg, ink, ac, name, '200 g');
  // owoce, warzywa, pieczywo, mięso: barwa i faktura
  const skin = (cat, base, spots, r = 3, streak) => cell(cat, () => { fill(base, 0, 0, CW, CH); let s = 7 + n * 131; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647; for (let i = 0; i < 180; i++) oval(spots[i % spots.length], rnd() * CW, rnd() * CH, r * (.5 + rnd()), r * (.5 + rnd()) * (streak ? 7 : 1)); const q = g.createLinearGradient(0, 0, 0, CH); q.addColorStop(0, 'rgba(255,255,255,.14)'); q.addColorStop(1, 'rgba(0,0,0,.22)'); g.fillStyle = q; g.fillRect(0, 0, CW, CH); });
  skin('apple', '#b41e22', ['#d8452a', '#e8a83a', '#8a0e18'], 5, true); skin('apple', '#8fb52a', ['#a8c83a', '#d8d05a', '#7a9a1c'], 4, true);
  skin('orange', '#ee8a12', ['#f8a02a', '#d8700a'], 2); skin('tomato', '#cc2416', ['#e03a20', '#b0180e'], 8); skin('potato', '#b8915a', ['#a07a46', '#cba86c', '#7a5a30'], 3);
  skin('onion', '#c8862c', ['#e0a848', '#a86a1c'], 2, true); skin('cabbage', '#a8c878', ['#c8dc9c', '#88ac58', '#e4ecc4'], 7, true); skin('lemon', '#f2d21c', ['#f8e24a', '#d8b80a'], 2);
  skin('banana', '#f0cc2a', ['#f8dc52', '#caa41a', '#8a6a12'], 2, true); skin('cucumber', '#2e6a22', ['#4a8a30', '#1c4a14', '#8ab060'], 2, true); skin('carrot', '#e8701a', ['#f08a30', '#c85808'], 2); skin('pepper', '#c81e14', ['#e0341e'], 9); skin('pepper', '#f0b80c', ['#f8cc28'], 9);
  skin('bread', '#a4611e', ['#c07c2c', '#7a420e', '#d89a48'], 5); skin('bread', '#7a4618', ['#985a22', '#5a300c'], 4); skin('bun', '#c88632', ['#dca250', '#a86a1e', '#f0d49a'], 4); skin('baguette', '#bc7a28', ['#d89c48', '#96580e'], 3);
  skin('salami', '#7a2418', ['#a83a28', '#e8c8b0', '#5a140c'], 3); skin('ham', '#d87a70', ['#e89a90', '#c25a52', '#f4d8d0'], 7); skin('sausage', '#9a4222', ['#b85a30', '#742a10'], 4); skin('steak', '#a81e24', ['#c83a3a', '#f0d0c8', '#80101a'], 6, true);
  // strefa wejścia: worki z węglem, czarna emalia grilla, płatki i łodygi kwiatów
  cell('coal', () => { fill('#b08a52', 0, 0, CW, CH); fill('#1c1a18', 0, 70, CW, 116); oval('#e8791a', 64, 112, 26, 20); text('ŻAR', 66, 44, '#1c1a18', 96); text('WĘGIEL DRZEWNY', 150, 17, '#f4e8cf', 116); text('2,5 kg', 170, 18, '#e8b62a', 80); fill('rgba(0,0,0,.18)', 0, 0, CW, 14); shine(); });
  cell('black', () => { fill('#1e2022', 0, 0, CW, CH); fill('rgba(255,255,255,.16)', 30, 0, 12, CH); });
  for (const [a, b] of [['#c8202c', '#8a0a18'], ['#e8508a', '#f8a0c0'], ['#f2c21a', '#d88a0a'], ['#f4f2ea', '#d8d4c0'], ['#8a4ab0', '#b88ad0']]) cell('petal', () => { fill(a, 0, 0, CW, CH); let s = 11; const r = () => (s = s * 16807 % 2147483647) / 2147483647; for (let i = 0; i < 90; i++) oval(b, r() * CW, r() * CH, 6, 16, r() * 3); oval('#5a3a08', 64, 250, 40, 14); });
  cell('stem', () => { fill('#3a6a24', 0, 0, CW, CH); for (let x = 6; x < CW; x += 18) fill('#5a9030', x, 0, 6, CH); });
  cell('white', () => fill('#ffffff', 0, 0, CW, CH));
  cell('wrap', () => { fill('#c8a060', 0, 0, CW, CH); fill('#7a1712', 0, 60, CW, 120); text('RAK', 100, 46, '#f4e8cf'); text('JASNY', 140, 34, '#f4e8cf'); text('4 × 0,5 l', 215, 24, '#3a2408'); });
  const map = new THREE.CanvasTexture(c); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8;
  return {map, cells};
}

// --- kształty (wysokość 1, szerokość 1, podstawa w y = 0, przód +Z) ---------
const build = (pos, uv, idx) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals(); return g; };
function lathe(profile, seg) {
  const pos = [], uv = [], idx = [];
  for (const [r, y] of profile) for (let i = 0; i <= seg; i++) { const a = Math.PI + i / seg * Math.PI * 2; pos.push(Math.sin(a) * r, y, Math.cos(a) * r); uv.push(i / seg, y); }
  for (let j = 0; j < profile.length - 1; j++) for (let i = 0; i < seg; i++) { const a = j * (seg + 1) + i, b = a + seg + 1; if (profile[j][0] > 0) idx.push(a, a + 1, b); if (profile[j + 1][0] > 0) idx.push(a + 1, b + 1, b); }
  return build(pos, uv, idx);
}
function faces(list) {                                    // [[p0,p1,p2,(p3)], [uv...]]
  const pos = [], uv = [], idx = [];
  for (const [p, t] of list) { const k = pos.length / 3; p.forEach(q => pos.push(...q)); t.forEach(q => uv.push(...q)); for (let i = 1; i < p.length - 1; i++) idx.push(k, k + i, k + i + 1); }
  return build(pos, uv, idx);
}
const FRONT = [[0, 0], [1, 0], [1, 1], [0, 1]], SIDE = [[0, .02], [.1, .02], [.1, .98], [0, .98]], TOP = [[.02, .9], [.98, .9], [.98, .99], [.02, .99]];
const boxGeo = (top = 1) => faces([
  [[[-.5, 0, .5], [.5, 0, .5], [.5, top, .5], [-.5, top, .5]], FRONT], [[[.5, 0, -.5], [-.5, 0, -.5], [-.5, top, -.5], [.5, top, -.5]], FRONT],
  [[[.5, 0, .5], [.5, 0, -.5], [.5, top, -.5], [.5, top, .5]], SIDE], [[[-.5, 0, -.5], [-.5, 0, .5], [-.5, top, .5], [-.5, top, -.5]], SIDE],
  ...(top === 1 ? [[[[-.5, 1, .5], [.5, 1, .5], [.5, 1, -.5], [-.5, 1, -.5]], TOP]] : [
    [[[-.5, top, .5], [.5, top, .5], [.5, 1, 0], [-.5, 1, 0]], TOP], [[[.5, top, -.5], [-.5, top, -.5], [-.5, 1, 0], [.5, 1, 0]], TOP],
    [[[.5, top, .5], [.5, top, -.5], [.5, 1, 0]], [[0, .9], [.1, .9], [.05, 1]]], [[[-.5, top, -.5], [-.5, top, .5], [-.5, 1, 0]], [[0, .9], [.1, .9], [.05, 1]]]])]);
function bagGeo() {                                       // poduszka: wypukły przód i tył, zgrzane końce
  const pos = [], uv = [], idx = [], nx = 3, ny = 4;
  for (const side of [1, -1]) { const k = pos.length / 3;
    for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++) { const a = i / nx, b = j / ny, bulge = Math.sin(Math.PI * (.08 + a * .84)) * Math.sin(Math.PI * b) ** .6; pos.push(side * (a - .5) * (1 - .08 * Math.sin(Math.PI * b)), b, side * (.04 + .46 * bulge)); uv.push(a, b); }
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const a = k + j * (nx + 1) + i, b = a + nx + 1; idx.push(a, a + 1, b + 1, a, b + 1, b); } }
  return build(pos, uv, idx);
}
function longGeo(bend) {                                  // banan, ogórek, marchew, kiełbasa, bagietka: oś wzdłuż X
  const pos = [], uv = [], idx = [], n = 5, seg = 5;
  for (let j = 0; j <= n; j++) { const t = j / n, x = t - .5, r = .5 * Math.max(.18, Math.sin(Math.PI * (.06 + t * .88)) ** .55), y = .5 + bend * (4 * x * x - .33);
    for (let i = 0; i <= seg; i++) { const a = i / seg * Math.PI * 2; pos.push(x, y + Math.cos(a) * r, Math.sin(a) * r); uv.push(i / seg, t); } }
  for (let j = 0; j < n; j++) for (let i = 0; i < seg; i++) { const a = j * (seg + 1) + i, b = a + seg + 1; idx.push(a, a + 1, b, a + 1, b + 1, b); }
  return build(pos, uv, idx);
}
function ballGeo() { const g = new THREE.SphereGeometry(.5, 7, 4); g.translate(0, .5, 0); const p = g.attributes.position, uv = new Float32Array(p.count * 2); for (let i = 0; i < p.count; i++) { uv[i * 2] = p.getX(i) + .5; uv[i * 2 + 1] = p.getY(i); } g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); return g; }

export const SHAPES = () => ({
  bottle: lathe([[.48, 0], [.5, .6], [.2, .8], [.19, .95], [.22, 1], [0, 1]], 6),
  can: lathe([[.46, 0], [.5, .94], [.4, 1], [0, 1]], 7),
  jar: lathe([[.48, 0], [.5, .78], [.42, .86], [.43, 1], [0, 1]], 6),
  cup: lathe([[.38, 0], [.53, 1], [0, .97]], 6),
  box: boxGeo(), carton: boxGeo(.84), bag: bagGeo(), ball: ballGeo(), bend: longGeo(.55), rod: longGeo(.04),
});

// Pojemnik na instancje: add(kształt, komórka, x, y, z, sx, sy, sz, obrót), potem build(material, grupa).
export class Stock {
  constructor() { this.items = {}; this.count = 0; }
  add(shape, cell, x, y, z, sx, sy, sz = sx, rot = 0, tilt = 0) { (this.items[shape] ??= []).push([cell, x, y, z, sx, sy, sz, rot, tilt]); this.count++; }
  build(material, parent) {
    const shapes = SHAPES(), o = new THREE.Object3D(); let tris = 0; o.rotation.order = 'YXZ';
    for (const [name, list] of Object.entries(this.items)) {
      const geo = shapes[name], cellAttr = new Float32Array(list.length * 2), mesh = new THREE.InstancedMesh(geo, material, list.length);
      list.forEach(([cell, x, y, z, sx, sy, sz, rot, tilt], i) => { o.position.set(x, y, z); o.scale.set(sx, sy, sz); o.rotation.set(0, rot, tilt); o.updateMatrix(); mesh.setMatrixAt(i, o.matrix); const [u, v] = cellUV(cell, 0, 0); cellAttr[i * 2] = u; cellAttr[i * 2 + 1] = v; });
      geo.setAttribute('aCell', new THREE.InstancedBufferAttribute(cellAttr, 2)); mesh.name = 'dino_goods_' + name; mesh.castShadow = mesh.receiveShadow = false; mesh.computeBoundingSphere(); parent.add(mesh);
      tris += (geo.index ? geo.index.count : geo.attributes.position.count) / 3 * list.length;
    }
    return tris;
  }
}
// uv kształtu (0..1) -> fragment atlasu z pominięciem marginesu; aCell to lewy dolny róg komórki
export const CELL_SCALE = [(1 - 2 * PAD) / COLS, (1 - 2 * PAD) / ROWS];

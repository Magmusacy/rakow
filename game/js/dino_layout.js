// Dino w Rakowie: plan sali sprzedaży bez three.js, wspólny dla gry (dino.js) i testów.
// Układ lokalny: u wzdłuż ściany od parkingu (od narożnika przy wejściu w stronę rampy dostaw), v w głąb budynku, y nad podłogą.
// Ściany zewnętrzne i ich kolizje stawia blender/markets.py; tu są meble, podłoga, sufit i drzwi.

export const D = [432.6, 386.4], A = [398.0, 415.0];          // narożniki przy wejściu i przy rampie (x, n), jak w markets.py
const LEN = Math.hypot(A[0] - D[0], A[1] - D[1]);
export const T = [(A[0] - D[0]) / LEN, (A[1] - D[1]) / LEN];  // +u
export const N = [T[1], -T[0]];                               // na zewnątrz, w stronę parkingu (-v)
export const F = 8.42;                                        // D_FLOOR z markets.py
export const FL = 8.64;                                       // posadzka: nad gruntem pod budynkiem (do 8.57) i leżącym na nim brukiem
export const CEIL = 3.05;                                     // sufit podwieszany nad posadzką
export const HALL = {u0: .25, u1: 35.6, v0: .25, v1: 12.05};  // sala sprzedaży; dalej ścianka i zaplecze
export const BACK = {u0: 35.8, u1: 44.6};
export const DOOR = {u0: 1.45, u1: 3.37, h: 2.22 + F - FL};   // przesuwne drzwi od parkingu

export const toWorld = (u, v) => [D[0] + T[0] * u - N[0] * v, D[1] + T[1] * u - N[1] * v];   // [x, n]
export const toLocal = (x, n) => { const dx = x - D[0], dn = n - D[1]; return [dx * T[0] + dn * T[1], -(dx * N[0] + dn * N[1])]; };
export const insideHall = (x, z) => { const [u, v] = toLocal(x, -z); return u > 0 && u < LEN - .2 && v > .1 && v < 12.3; };
// Dolna krawędź nadproża jest o metr niżej niż podwieszany sufit.
// Ogranicz wysokość obiektywu również w trakcie przejścia przez otwarte drzwi.
export function doorCeiling(cam, head) {
  if (Math.abs(cam.x - D[0]) > 12 || Math.abs(cam.z + D[1]) > 12) return null;
  const [u,v] = toLocal(cam.x, -cam.z), [a,b] = toLocal(head.x, -head.z);
  const t = Math.abs(b-v) < .001 ? 0 : Math.max(0, Math.min(1, -v / (b-v)));
  const x = u + t * (a-u), dist = Math.abs(v + t * (b-v));
  if (x < DOOR.u0 - .28 || x > DOOR.u1 + .28 || dist > 1.4) return null;
  return FL + DOOR.h - .19 + Math.max(0, dist - .24) * .96;
}
// 1 w drzwiach, 0 z dala od nich (z obu stron): kamera skraca się tu zawczasu i schodzi pod nadproże.
export function doorNear(x, z) {
  if (Math.abs(x - D[0]) > 12 || Math.abs(z + D[1]) > 12) return 0;
  const [u, v] = toLocal(x, -z), d = Math.hypot(Math.max(0, DOOR.u0 - u, u - DOOR.u1), v), k = Math.max(0, Math.min(1, (2.6 - d) / 1.6));
  return k * k * (3 - 2 * k);
}
export const ceilingAt = (x, z) => { const [u, v] = toLocal(x, -z); return u > 0 && u < LEN && v > -.05 && v < 12.3 ? FL + CEIL : null; };

// Meble: [rodzaj, u0, u1, v0, v1, wysokość kolizji]. Przejścia mają co najmniej 1,4 m; przy ścianach nie ma szczelin, w których można utknąć.
export const FIXTURES = [
  ['till', 4.4, 7.2, .25, 1.95, 1.05], ['till', 4.4, 7.2, 3.55, 5.0, 1.05],
  ['baskets', .25, .75, 3.1, 3.9, 1.0],
  ['bread', .25, .95, 6.2, 12.05, 1.9],
  ['vegwall', 8.6, 11.2, .25, .9, 1.2],
  ['produce', 8.6, 11.0, 2.6, 3.6, 1.05], ['produce', 8.6, 11.0, 5.2, 6.3, 1.05], ['produce', 8.6, 11.0, 8.0, 9.1, 1.05],
  ['wall', 12.6, 24.6, .25, .8, 1.78],
  ['beer', 24.6, 32.4, .25, .85, 1.78],
  ['water', 32.4, 35.6, .25, .9, 1.55],
  ['gondola', 12.6, 24.0, 2.55, 3.45, 1.6], ['gondola', 12.6, 24.0, 5.25, 6.15, 1.6], ['gondola', 12.6, 24.0, 7.95, 8.85, 1.6],
  ['chem', .95, 7.6, 11.3, 12.05, 1.78],
  ['fridge', 7.6, 31.0, 11.25, 12.05, 2.1],
  ['beerpallet', 27.0, 28.2, 3.6, 4.5, 1.15],
  ['promo', 26.3, 27.5, 6.8, 7.7, 1.2], ['promo', 4.4, 5.6, 8.0, 9.0, 1.2],
  ['freezer', 29.6, 31.4, 4.5, 5.5, .95], ['freezer', 29.6, 31.4, 7.2, 8.2, .95],
  ['meat', 33.2, 35.6, 5.6, 12.05, 1.35],
  // strefa wejścia (dino_entrance.js)
  ['bin', .25, .7, 2.6, 3.1, .95],
  ['trolleys', .25, 1.1, 3.9, 6.2, 1.1],
  ['leaflets', 3.6, 4.4, .25, .65, 1.35],
  ['leaflets', 7.4, 8.2, .25, .65, 1.35],
  ['grill', 4.4, 6.3, 5.0, 5.7, 1.1],
  ['flowers', 5.6, 7.2, 8.0, 9.0, 1.2],
];

// Ludzie w sklepie: [model, u, v, twarzą w stronę]. Kasjera stawia misja.
export const PEOPLE = [
  ['ped_babcia', 1.45, 8.6, '-u'],
  ['ped_pan', 17.8, 10.75, '+v'],
  ['ped_robotnik', 26.9, 6.35, '+v'],           // pracownik w fartuchu przy palecie
];

const rectPoly = (u0, u1, v0, v1) => [toWorld(u0, v0), toWorld(u1, v0), toWorld(u1, v1), toWorld(u0, v1)].map(p => [+p[0].toFixed(3), +p[1].toFixed(3)]);
const block = (u0, u1, v0, v1, h) => ({t: 'poly', p: rectPoly(u0, u1, v0, v1), h0: F - 1, h1: FL + h});
// Kolizje sięgają co najmniej na wysokość skoku: inaczej ląduje się w środku lady i wypycha przez ścianę.
const JUMP = 1.45;
// Kolizje mebli i ścianki działowej (zaplecze jest zamknięte).
export const colliders = () => [...FIXTURES.map(([, u0, u1, v0, v1, h]) => block(u0, u1, v0, v1, Math.max(JUMP, h))), ...PEOPLE.map(([, u, v]) => block(u - .22, u + .22, v - .22, v + .22, JUMP)), block(HALL.u1, BACK.u0, .2, 12.1, CEIL)];
export const doorCollider = () => ({t: 'seg', a: toWorld(DOOR.u0, .06), b: toWorld(DOOR.u1, .06), r: .06, h0: F - .5, h1: FL + 2.6});

// Posadzka jako pokład dla world.heightAt oraz próg przed drzwiami (łagodny wjazd z chodnika).
export const decks = () => [
  {poly: rectPoly(.02, LEN - .2, -.02, 12.2), profile: [[...toWorld(0, 6), FL], [...toWorld(LEN, 6), FL]]},
  {poly: rectPoly(DOOR.u0 - .15, DOOR.u1 + .15, -.95, 0), profile: [[...toWorld(2.41, -.95), F + .02], [...toWorld(2.41, -.05), FL]]},
];

// Drzwi automatyczne: otwierają się, gdy ktoś pieszo jest blisko (z obu stron), zamykają chwilę po odejściu.
export const SENSOR = {open: 2.3, keep: 2.8, hold: 1.2, travel: .75};
export const newDoor = () => ({open: 0, hold: 0});
export function doorStep(door, dt, walkers) {             // walkers: [{x, z, y}] w układzie three.js
  const [x, n] = toWorld((DOOR.u0 + DOOR.u1) / 2, 0), r = door.hold > 0 ? SENSOR.keep : SENSOR.open;
  const near = walkers.some(p => Math.hypot(p.x - x, -p.z - n) < r && Math.abs((p.y ?? FL) - FL) < 1.5);
  door.hold = near ? SENSOR.hold : Math.max(0, door.hold - dt);
  door.open = Math.min(1, Math.max(0, door.open + (door.hold > 0 ? dt : -dt) / SENSOR.travel));
  return door.open;
}
export const doorBlocks = door => door.open < .7;

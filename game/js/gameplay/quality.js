// Zalecana jakość: najpierw zgadywana po sprzęcie, potem poprawiana zmierzoną płynnością. Testy w quality.test.mjs.
export const LEVELS = ['telefon', 'niska', 'średnia', 'wysoka'];
const lower = (a, b) => LEVELS[Math.min(LEVELS.indexOf(a), LEVELS.indexOf(b))];

// gpu: nazwa karty z przeglądarki, memory: GB (Chrome podaje najwyżej 8, Safari nic), webgpu: czy jest szybsza ścieżka
export function guess({touch, gpu = '', memory, cores = 4, webgpu}) {
  if (touch || /swiftshader|llvmpipe|softpipe|basic render|software/i.test(gpu)) return 'telefon';
  const m = +(/apple m(\d+)/i.exec(gpu)?.[1] || 0); let q;
  if (m) q = m >= 3 || /apple m\d+ (pro|max|ultra)/i.test(gpu) ? 'wysoka' : 'średnia';
  else if (/apple/i.test(gpu)) q = 'średnia';
  else if (/rtx|gtx 1[06][678]0|rx ?[5-9]\d{3}|arc.{0,6} [ab]\d{3}/i.test(gpu)) q = 'wysoka';
  else if (/gtx|quadro|rx ?\d{3}|radeon pro|radeon.*\d{3}m\b|intel.*arc/i.test(gpu)) q = 'średnia';
  else if (/intel|iris|uhd|radeon|vega|geforce|adreno|mali/i.test(gpu)) q = 'niska';
  else q = cores >= 8 && (memory ?? 8) >= 8 ? 'średnia' : 'niska';
  if (!webgpu) q = lower(q, 'średnia');
  return memory && memory <= 4 ? lower(q, 'niska') : q;
}

// heavy: najniższa jakość, która na tym sprzęcie przycinała
export const advise = (first, heavy) => LEVELS.indexOf(heavy) > 0 ? lower(first, LEVELS[LEVELS.indexOf(heavy) - 1]) : first;

// Ocena płynności z kolejnych okien po 90 klatek. ms: średnia klatka, spread: odchylenie, k: skala rozdzielczości (najmniej .72).
// Równe 30 kl./s to limit przeglądarki (oszczędzanie baterii), więc nie świadczy o karcie.
export class Pace {
  constructor() { this.bad = this.good = 0; }
  add(ms, spread, k) {
    if (Math.abs(ms - 33.4) < 1 && spread < 3) return null;
    this.bad = ms > 24 && k < .73 ? this.bad + 1 : 0; this.good = ms < 18.5 && k > .85 ? this.good + 1 : 0;
    return this.bad === 5 ? 'heavy' : this.good === 8 ? 'fine' : null;
  }
}

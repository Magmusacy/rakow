// Kiełbasa na ruszcie: dwie strony, każda dochodzi osobno. 0 surowa, .5–.86 idealna, powyżej zwęglona.
export const IDEAL = [.5, .86];
export class Sausage {
  constructor() { this.sides = [0, 0]; this.down = 0; this.on = false; this.flips = 0; this.done = false; }
  put() { this.on = true; }
  update(dt) { if (this.on) { this.sides[this.down] = Math.min(1.25, this.sides[this.down] + dt * .1); this.sides[1 - this.down] = Math.min(1.25, this.sides[1 - this.down] + dt * .008); } }
  get heat() { return this.sides[this.down]; }
  // E: najpierw obrót, potem (gdy druga strona swoje poleżała) zdjęcie z rusztu
  press() {
    if (!this.on || this.done) return null;
    if (this.flips === 0 || this.sides[this.down] < .22) { if (this.flips && this.sides[this.down] < .06) return null; this.flips++; this.down = 1 - this.down; return 'flip'; }
    this.on = false; this.done = true; return 'take';
  }
  get next() { return this.flips === 0 || this.sides[this.down] < .22 ? 'obróć' : 'zdejmij'; }
  get verdict() {
    const [a, b] = this.sides;
    return Math.max(a, b) > IDEAL[1] ? 'burn' : Math.min(a, b) < IDEAL[0] ? 'raw' : 'ok';
  }
}

// Wójt na fotelu pasażera: wybiera komentarz do tego, jak jedzie gracz. Sama logika, bez dźwięku i three.js.
const POOL = {hit: 3, crash: 3, wet: 1, mad: 2, fast: 3, off: 2, back: 1, slow: 2, calm: 3};
// ważność i przerwa (s), zanim ta sama sprawa zostanie skomentowana znowu
const RULE = {hit: [9, 5], crash: [8, 7], wet: [7, 20], mad: [6, 14], fast: [5, 16], back: [4, 30], off: [4, 18], slow: [2, 25], calm: [1, 24]};

export class Backseat {
  constructor(random = Math.random) { this.random = random; this.time = 0; this.busy = 0; this.next = {calm: 12}; this.held = {}; this.used = {}; this.queue = null; }
  // zdarzenie z gry: 'hit' (potrącenie) albo 'crash' (stłuczka)
  event(kind) { if (this.time >= (this.next[kind] ?? 0)) this.queue = !this.queue || RULE[kind][0] > RULE[this.queue.kind][0] ? {kind, until: this.time + 2.5} : this.queue; }
  spoke(seconds) { this.busy = this.time + seconds + 1.2; }
  // s: {kmh (ze znakiem), offroad, wet}; zwraca id kwestii albo null
  update(dt, s) {
    this.time += dt; const v = Math.abs(s.kmh);
    const now = {wet: s.wet, mad: v > 92, fast: v > 62, off: s.offroad && v > 12, back: s.kmh < -9, slow: v > 2 && v < 14, calm: v > 25 && v < 58 && !s.offroad};
    for (const k in now) this.held[k] = now[k] ? (this.held[k] || 0) + dt : 0;
    if (this.queue && this.time > this.queue.until) this.queue = null;
    // potrącenie przerywa nawet trwające zdanie
    if (this.time < this.busy && this.queue?.kind !== 'hit') return null;
    const wait = {wet: .3, mad: .5, fast: 1, off: 2.2, back: 2.5, slow: 7, calm: 9}; let best = this.queue?.kind || null;
    if (!best) for (const k in now) if (this.held[k] > wait[k] && this.time >= (this.next[k] ?? 0) && (!best || RULE[k][0] > RULE[best][0])) best = k;
    if (!best) return null;
    this.queue = null; this.next[best] = this.time + RULE[best][1];
    // bez powtórek, dopóki są nieużyte
    let left = this.used[best]; if (!left?.length) left = this.used[best] = Array.from({length: POOL[best]}, (_, i) => i + 1).filter(i => POOL[best] === 1 || i !== this.last?.[best]);
    const i = left.splice(Math.floor(this.random() * left.length), 1)[0]; (this.last ??= {})[best] = i;
    return `r_${best}${i}`;
  }
}

// Misja „Grill u wójta”: maszyna stanów, cele i trasa po drogach. Bez three.js, testy w gameplay/mission.test.mjs.
// Sceny, postacie i HUD: mission_scene.js.
//
// Akt I:  offer -> intro -> go -> unpaid -> paying -> return -> outro
// Akt II: ride (wójt w aucie) -> arrive -> cook -> eat -> toast -> chase -> tube -> map -> done (i od nowa rozmową z wójtem)
// Akt II w świecie: grill_scene.js.

const KEY = 'rakow.mission';
// stan zapisany po przerwaniu w trakcie: przerywniki i niezapłacone piwo cofają się do ostatniego pewnego kroku
const RESUME = { offer: 'offer', intro: 'offer', go: 'go', unpaid: 'go', paying: 'go', return: 'return', outro: 'return',
  ride: 'ride', arrive: 'ride', cook: 'cook', eat: 'cook', toast: 'cook', chase: 'chase', tube: 'chase', map: 'chase', done: 'done' };
// następny krok aktu II
const ACT2 = { ride: 'arrive', arrive: 'cook', cook: 'eat', eat: 'toast', toast: 'chase', chase: 'tube', tube: 'map', map: 'done' };

export class Mission {
  constructor(storage = globalThis.localStorage) {
    this.storage = storage;
    this.state = 'offer';
    this.completed = 0;
    this.beer = null; // null | 'hand' | 'seat'
    this.aboard = false; // wójt siedzi w aucie
    this.inShop = false;
    try {
      const d = JSON.parse(storage?.getItem(KEY) || 'null');
      if (d && RESUME[d.s]) { this.state = RESUME[d.s]; this.completed = d.n | 0; }
    } catch {}
    if (this.state === 'return') this.beer = 'hand';
  }

  to(state) {
    this.state = state;
    try { this.storage?.setItem(KEY, JSON.stringify({ s: state, n: this.completed })); } catch {}
    return true;
  }

  get active() { return this.state !== 'offer' && this.state !== 'done'; }

  talk() {
    if (this.state !== 'offer' && this.state !== 'done') return false;
    this.beer = null;
    return this.to('intro');
  }

  introDone() { return this.state === 'intro' && this.to('go'); }

  pickBeer(ctx) {
    if (this.state !== 'go' || !ctx.onFoot) return false;
    this.beer = 'hand';
    return this.to('unpaid');
  }

  startPay(ctx) { return this.state === 'unpaid' && !!ctx.onFoot && this.to('paying'); }

  payDone() { return this.state === 'paying' && this.to('return'); }

  // Wejście i wyjście ze sklepu. 'callback': wychodzi z niezapłaconym piwem.
  shop(inside) {
    const left = this.inShop && !inside;
    this.inShop = inside;
    return left && this.state === 'unpaid' ? 'callback' : null;
  }

  // Niezapłacone piwo do auta nie wsiada.
  canEnterCar() { return this.state !== 'unpaid' && this.state !== 'paying'; }

  drive(inCar) {
    if (this.state !== 'return') return;
    this.beer = inCar ? 'seat' : 'hand';
  }

  deliver(ctx) { return this.state === 'return' && !!ctx.onFoot && this.to('outro'); }

  outroDone() {
    if (this.state !== 'outro') return false;
    this.beer = null;
    this.aboard = false;
    return this.to('ride');
  }

  get act2() { return this.state in ACT2; }

  // Krok dalej w akcie II; `from` pilnuje kolejności.
  step(from) {
    if (this.state !== from || !ACT2[from]) return false;
    if (from === 'map') this.completed++;
    if (from === 'toast') this.aboard = false;
    return this.to(ACT2[from]);
  }

  abandon() {
    this.beer = null;
    this.aboard = false;
    this.to('offer');
  }

  // { text, target } albo null; target: 'wojt' | 'parking' | 'door' | 'beer' | 'till'
  objective(ctx) {
    switch (this.state) {
      case 'offer': case 'done': return { text: 'Pomóż wójtowi z piwem', target: 'wojt' };
      case 'go':
        if (ctx.inShop) return { text: 'Znajdź piwo i weź czteropak', target: 'beer' };
        if (ctx.atDino && !ctx.inCar) return { text: 'Wejdź do Dino', target: 'door' };
        return ctx.inCar ? { text: 'Jedź do Dino po piwo', target: 'parking' } : { text: 'Jedź do Dino po piwo (auto albo piechotą)', target: 'parking' };
      case 'unpaid': return { text: ctx.inShop ? 'Zapłać przy kasie' : 'Wróć do kasy i zapłać', target: 'till' };
      case 'return':
        if (ctx.inCar && ctx.atSquare) return { text: 'Zaparkuj i podejdź do wójta', target: 'wojt' };
        return { text: ctx.inCar ? 'Zawieź piwo wójtowi na rynek' : 'Zanieś piwo wójtowi na rynek', target: 'wojt' };
      case 'ride':
        if (!this.aboard) return { text: ctx.atSquare ? 'Wsiądź do auta, wójt jedzie z tobą' : 'Wróć autem po wójta na rynek', target: ctx.atSquare ? 'auto' : 'wojt' };
        return ctx.inCar ? { text: 'Zawieź wójta na grilla nad Czarną', target: 'polana' } : { text: 'Wracaj do auta, wójt czeka', target: 'auto' };
      case 'cook': return { text: 'Usmaż kiełbasę', target: 'grill' };
      case 'eat': return { text: 'Usiądź z kiełbasą przy stole', target: 'lawka' };
      case 'chase': return this.aboard ? { text: ctx.inCar ? 'Goń czarnego busa!' : 'Do auta! Ucieka!', target: ctx.inCar ? 'bus' : 'auto' } : { text: ctx.atGlade ? 'Do auta! Czarny bus ucieka!' : 'Wróć na polanę nad Czarną', target: ctx.atGlade ? 'auto' : 'polana' };
      case 'tube': return { text: 'Sprawdź, co wypadło z busa', target: 'tuba' };
      default: return null;
    }
  }
}

// Trasa po drogach z `from` do `to` ([x, n]). Punkty dróg bliższe niż `join` metrów to skrzyżowanie.
export function route(roads, from, to, join = 2.5) {
  let graph = cache.get(roads);
  if (!graph) cache.set(roads, (graph = build(roads, join)));
  const { nodes, links } = graph;
  const nearest = (p) => {
    let best = -1, bd = Infinity;
    nodes.forEach((q, i) => { const d = Math.hypot(q[0] - p[0], q[1] - p[1]); if (d < bd) { bd = d; best = i; } });
    return best;
  };
  const a = nearest(from), b = nearest(to);
  if (a < 0 || Math.hypot(to[0] - from[0], to[1] - from[1]) < 25) return [from, to];
  const dist = new Float64Array(nodes.length).fill(Infinity), prev = new Int32Array(nodes.length).fill(-1), open = new Set([a]);
  dist[a] = 0;
  while (open.size) {
    let u = -1;
    for (const i of open) if (u < 0 || dist[i] < dist[u]) u = i;
    open.delete(u);
    if (u === b) break;
    for (const [v, w] of links[u]) if (dist[u] + w < dist[v]) { dist[v] = dist[u] + w; prev[v] = u; open.add(v); }
  }
  if (a !== b && prev[b] < 0) return [from, to];
  const path = [to];
  for (let i = b; i >= 0; i = prev[i]) path.push(nodes[i]);
  path.push(from);
  return path.reverse();
}

// Trasa samochodem kończy się przy jezdni. Na placu są słupki i przejścia dla pieszych.
const carriageways = new WeakMap();
export function drivingRoute(roads, from, to, stopAtKerb = false) {
  let wide = carriageways.get(roads);
  if (!wide) {
    wide = roads.filter(r => (r.w ?? Infinity) >= 2.4);
    carriageways.set(roads, wide);
  }
  const path = route(wide, from, to);
  return stopAtKerb ? path.slice(0, -1) : path;
}

const cache = new WeakMap();
function build(roads, join) {
  const nodes = [], links = [], grid = new Map();
  const node = (x, n) => {
    const i = Math.floor(x / join), k = Math.floor(n / join);
    for (let a = i - 1; a <= i + 1; a++) for (let b = k - 1; b <= k + 1; b++) for (const j of grid.get(a + ',' + b) || []) if (Math.hypot(nodes[j][0] - x, nodes[j][1] - n) < join) return j;
    const j = nodes.push([x, n]) - 1;
    links.push([]);
    (grid.get(i + ',' + k) || grid.set(i + ',' + k, []).get(i + ',' + k)).push(j);
    return j;
  };
  for (const r of roads) {
    let last = null;
    for (let s = 0; s < r.p.length - 1; s++) {
      const [ax, an] = r.p[s], [bx, bn] = r.p[s + 1], m = Math.max(1, Math.ceil(Math.hypot(bx - ax, bn - an) / 8));
      for (let t = s ? 1 : 0; t <= m; t++) {
        const j = node(ax + ((bx - ax) * t) / m, an + ((bn - an) * t) / m);
        if (last !== null && last !== j) {
          const w = Math.hypot(nodes[j][0] - nodes[last][0], nodes[j][1] - nodes[last][1]);
          links[last].push([j, w]);
          links[j].push([last, w]);
        }
        last = j;
      }
    }
  }
  return { nodes, links };
}

// Autopilot w stronie gry: jedzie po punktach [x,n] naciskając klawisze jak gracz. Zwraca ślad, uderzenia i czas.
(async () => {
  const G = WORLD.G, g = G.game, k = g.input.keys, R = window.ROUTE, dt = 1 / 60, log = {hits: [], trace: [], minH: 1e9, maxPitch: 0, gates: 0}; G.start?.();
  const c = g.car.state; g.on('impact', e => log.hits.push([+c.position.x.toFixed(1), +(-c.position.z).toFixed(1), +e.speed.toFixed(1)])); g.on('gate', () => log.gates++);
  const [a, b] = R; g.car.reset(a[0], -a[1], Math.atan2(b[0] - a[0], -(b[1] - a[1]))); g.player.reset(a[0] + 2, -a[1], 0); g.snapshot();
  const tick = () => { g.update(dt); }, press = x => { g.input.queue.add(x); };
  for (let i = 0; i < 30; i++) tick(); const d0 = g.player.carPoint({x: 1.38, y: 0, z: -.12}); g.player.reset(d0.x, d0.z, 0); for (let i = 0; i < 20; i++) tick(); log.prompt = g.prompt; press('use'); for (let i = 0; i < 360 && g.mode !== 'car'; i++) tick(); log.entered = g.mode;
  let i = 1, t = 0, stuck = 0; const vmax = window.VMAX || 5;
  while (i < R.length && t < (window.TMAX || 120)) {
    const x = c.position.x, n = -c.position.z, [tx, tn] = R[i], d = Math.hypot(tx - x, tn - n); if (d < (window.NEAR || 2.4)) { i++; continue; }
    let e = Math.atan2(tx - x, -(tn - n)) - c.heading; e = Math.atan2(Math.sin(e), Math.cos(e)); const v = Math.abs(c.speed); let bend = 0; for (let j = i; j < Math.min(R.length - 1, i + 4); j++) { const p = j ? R[j - 1] : [x, n], q = R[j], r = R[j + 1], a1 = Math.atan2(q[0] - p[0], q[1] - p[1]), a2 = Math.atan2(r[0] - q[0], r[1] - q[1]); bend = Math.max(bend, Math.abs(Math.atan2(Math.sin(a2 - a1), Math.cos(a2 - a1)))); } const want = Math.abs(e) > .5 || bend > .6 ? Math.min(vmax, 3.4) : bend > .3 ? Math.min(vmax, 6) : vmax;
    k.delete('KeyA'); k.delete('KeyD'); k.delete('KeyW'); k.delete('KeyS'); if (e > .06) k.add('KeyA'); if (e < -.06) k.add('KeyD'); const ga = g.gateAhead(); if (ga) { press('horn'); } const wait = g.gates.list.some(q => q.target !== 0 && Math.abs(q.leaves[0].angle) < q.openAngle * .75 && Math.hypot(q.x - x, q.z + n) < 8); if (wait) { if (v > .3) k.add('KeyS'); } else if (v < want) k.add('KeyW'); else if (v > want * 1.3) k.add('KeyS');
    tick(); t += dt; stuck = v < .15 && !wait ? stuck + dt : 0; if (stuck > 8) { log.stuck = [+x.toFixed(1), +n.toFixed(1), i]; break; } if (Math.round(t * 60) % 60 === 0) log.trace.push([+x.toFixed(1), +n.toFixed(1), +c.position.y.toFixed(2), +(v * 3.6).toFixed(0)]);
  }
  for (const q of ['KeyA', 'KeyD', 'KeyW', 'KeyS']) k.delete(q); log.done = i >= R.length; log.t = +t.toFixed(1); log.water = c.water; return log;
})()

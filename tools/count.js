// ile trójkątów i wywołań rysowania daje każdy element (razem z cieniami): różnica po ukryciu
(async () => {
  const W = WORLD, r = W.renderer, frame = () => new Promise(f => requestAnimationFrame(() => requestAnimationFrame(f)));
  const get = async () => { await frame(); await frame(); const i = r.info.render; return [i.drawCalls, i.triangles / 1e6]; };
  const out = {}, all = await get(); out.razem = [all[0], +all[1].toFixed(2)];
  const name = o => { let n = o.name; if (!n || n === 'Scene' || n === 'AuxScene') { const m = []; o.traverse(c => c.isMesh && m.length < 1 && m.push(c.name || c.material?.name || c.type)); n = (o.name || o.type) + ':' + (m[0] || ''); } return n; };
  for (const [i, o] of W.scene.children.entries()) { if (!o.visible || o.isLight) continue; o.visible = false; const a = await get(); o.visible = true; const d = [all[0] - a[0], +(all[1] - a[1]).toFixed(2)]; if (d[0] > 8 || d[1] > .05) out[i + ' ' + name(o)] = d; }
  return Object.fromEntries(Object.entries(out).sort((a, b) => b[1][1] - a[1][1]));
})()

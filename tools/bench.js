// średni czas klatki GPU+CPU bez limitu odświeżania; wariantami wyłącza kolejne elementy
(async () => {
  const W = WORLD, r = W.renderer, q = r.backend.device.queue, out = {}; const run = async (n = 24) => { for (let i = 0; i < 6; i++) W.post.render(); await q.onSubmittedWorkDone(); const t = performance.now(); let cpu = 0; for (let i = 0; i < n; i++) { const a = performance.now(); W.post.render(); cpu += performance.now() - a; if (i % 2) await q.onSubmittedWorkDone(); } await q.onSubmittedWorkDone(); return [+((performance.now() - t) / n).toFixed(1), +(cpu / n).toFixed(1)]; };
  const hide = async (name, f, g) => { f(); out[name] = await run(); g(); };
  out.all = await run(); const gr = W.scene.children.find(c => c.children?.some(m => m.geometry?.attributes?.blade)), vg = W.veg?.group;
  if (gr) await hide('bez trawy', () => gr.visible = false, () => gr.visible = true); if (vg) await hide('bez drzew', () => vg.visible = false, () => vg.visible = true);
  const L = []; W.scene.traverse(o => o.isDirectionalLight && L.push(o)); await hide('bez cieni', () => r.shadowMap.autoUpdate = false, () => r.shadowMap.autoUpdate = true); return out;
})()

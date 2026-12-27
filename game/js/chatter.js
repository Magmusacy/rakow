// Odzywki przechodniów: głos z odległości, dymek z napisem nad głową, ruch ust z obwiedni.
// Te same pliki i przełącznik (mowa / bla bla) co w misji: assets/voice/voice.json.
import * as THREE from 'three/webgpu';

export async function makeChatter({A, camera, snd}) {
  const voice = await fetch(A + 'voice/voice.json').then(r => r.ok ? r.json() : null).catch(() => null);
  const box = document.createElement('div'); box.id = 'dymki'; box.style.cssText = 'position:fixed;inset:0;pointer-events:none;overflow:hidden;z-index:4'; document.body.appendChild(box);
  const buffers = new Map(), live = new Set(), v = new THREE.Vector3();
  const mode = () => { try { return localStorage.getItem('rakow.voice') === 'bla' ? 'bla' : 'mowa'; } catch { return 'mowa'; } };
  const buffer = k => { if (!buffers.has(k)) buffers.set(k, fetch(A + 'voice/' + k + '.mp3').then(r => r.arrayBuffer()).then(b => new (window.OfflineAudioContext || window.webkitOfflineAudioContext)(1, 1, 24000).decodeAudioData(b)).catch(() => null)); return buffers.get(k); };
  const loud = p => 1 / (1 + (camera.position.distanceTo(p) / 9) ** 1.6);
  const drop = l => { live.delete(l); l.el.remove(); try { l.src?.stop(); } catch {} };
  return {
    ids: prefix => Object.keys(voice?.lines || {}).filter(id => id.startsWith(prefix)),
    preload(prefix) { for (const id of this.ids(prefix)) buffer(mode() + '_' + id); },
    // at() zwraca punkt nad głową; owner: nowa odzywka tej samej osoby zastępuje starą
    say(id, at, owner = null) {
      const line = voice?.lines?.[id]; if (!line) return 0;
      for (const l of live) if (owner !== null && l.owner === owner) drop(l);
      const md = mode(), d = line[md] || line.mowa, el = document.createElement('div');
      el.textContent = line.text; el.style.cssText = 'position:absolute;left:0;top:0;max-width:min(300px,60vw);padding:7px 13px;border-radius:14px;background:#fffdf6;color:#1d1a15;font:600 15px/1.3 system-ui,sans-serif;text-align:center;box-shadow:0 3px 14px #0006;visibility:hidden';
      box.appendChild(el); const me = {el, at, owner, t: 0, dur: d.dur, env: d.env, src: null, gain: null}; live.add(me);
      buffer(md + '_' + id).then(b => { if (!b || !live.has(me) || !snd?.ctx || !snd.graph) return; const src = snd.ctx.createBufferSource(), g = snd.ctx.createGain(); src.buffer = b; g.gain.value = 1.7 * loud(at()); src.connect(g); g.connect(snd.graph.master); src.start(0, Math.min(me.t, b.duration - .01)); me.src = src; me.gain = g; });
      return d.dur;
    },
    mouth(owner) { for (const l of live) if (l.owner === owner && l.t < l.dur) return (+l.env[Math.floor(l.t * voice.fps)] || 0) / 9; return 0; },
    update(dt, hidden = false) {
      const placed = [];
      for (const l of live) {
        l.t += dt; if (l.t > l.dur + .7) { drop(l); continue; }
        const p = l.at(), far = camera.position.distanceTo(p); if (l.gain) l.gain.gain.value = 1.7 * loud(p);
        v.copy(p).project(camera); const on = !hidden && v.z < 1 && far < 45 && Math.abs(v.x) < 1.15 && Math.abs(v.y) < 1.2;
        l.el.style.visibility = on ? 'visible' : 'hidden'; if (!on) continue;
        const w = innerWidth, x = Math.max(90, Math.min(w - 90, (v.x + 1) / 2 * w));
        let y = Math.max(64, (1 - v.y) / 2 * innerHeight); const W = l.el.offsetWidth, H = l.el.offsetHeight + 6;
        for (const q of placed) if (Math.abs(q.x - x) < (q.W + W) / 2 && Math.abs(q.y - y) < Math.max(H, q.H)) y = q.y + (y > q.y ? H : -q.H); // dymki jeden nad drugim
        placed.push({x, y, W, H});
        l.el.style.transform = `translate(${x}px,${y}px) translate(-50%,-100%) scale(${Math.max(.72, Math.min(1, 14 / far)).toFixed(3)})`;
      }
    },
  };
}

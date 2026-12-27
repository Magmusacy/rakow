// Village sound engine on plain Web Audio. See game/test_audio.html for a playground.
//
// const audio = new GameAudio('assets/audio/');
// await audio.load(p => ...);          // safe before any user gesture
// onclick = () => audio.resume();      // must be called from a user gesture
// audio.update(dt, state);             // every frame (ignored until resumed)
// audio.play('step_gravel', { position, gain, rate });

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const lerp = (a, b, t) => a + (b - a) * t;
const rand = (a, b) => a + Math.random() * (b - a);

const CHURCH = [-105, 30, -181]; // Kościół Św. Trójcy, three.js coordinates

// Short names the game may use.
const ALIASES = {
  collision_light: 'hit_light',
  collision_heavy: 'hit_heavy',
  crash: 'hit_heavy',
  suspension: 'thud',
  handbrake: 'handbrake_on',
  splash: 'step_water',
};
const CAR_SOUNDS = new Set([
  'hit_light', 'hit_heavy', 'thud', 'door_open', 'door_close', 'handbrake_on', 'handbrake_off',
  'tick', 'tock', 'horn',
]);

/**
 * Pure mixing rule for everything that follows the car. tools/audio_sim.py calls this
 * same function (through node) to render its offline drive.
 * car: { rpm, load (0..1, smoothed throttle), boost (0..1), speed (m/s), surface, slip, interior }
 */
export function carMix(mix, bands, car) {
  const e = mix.engine;
  const rpm = clamp(car.rpm || e.idleRpm, 500, e.maxRpm);
  const load = clamp(car.load);
  let i = 0;
  while (i < bands.length - 2 && rpm > bands[i + 1]) i++;
  const x = clamp(Math.log(rpm / bands[i]) / Math.log(bands[i + 1] / bands[i]));
  const loud = e.rpmGain[0] + e.rpmGain[1] * clamp((rpm - e.idleRpm) / (e.maxRpm - e.idleRpm));
  const base = (car.interior ? e.interior : e.exterior) * loud * (0.85 + 0.3 * load);
  const engine = bands.map((band, k) => {
    const w = k === i ? Math.cos((x * Math.PI) / 2) : k === i + 1 ? Math.sin((x * Math.PI) / 2) : 0;
    return {
      rate: rpm / band, // never clamped: clamping would break the phase lock
      on: base * w * Math.sin((load * Math.PI) / 2),
      off: base * w * Math.cos((load * Math.PI) / 2),
    };
  });

  const speed = Math.abs(car.speed || 0);
  const t = mix.tyre;
  const surface = t.loop[car.surface] ? car.surface : 'asphalt';
  const s = speed / t.refSpeed;
  const roll = speed < 0.15 ? 0 : Math.pow(clamp(s, 0, 1.4), 0.75);
  const scale = car.interior ? t.interiorScale : 1;
  const tyre = {
    loop: t.loop[surface],
    gain: t.gain[surface] * roll * scale,
    rate: clamp(0.62 + 0.45 * s, 0.6, 1.35),
    lowpass: surface === 'dirt' ? 2200 : surface === 'water' ? 3000 : 16000,
  };
  const road = car.interior ? t.interiorRoad * Math.pow(clamp(s, 0, 1.4), 0.6) : 0;
  const wind = mix.wind.gain * clamp(speed / mix.wind.refSpeed, 0, 1.3) ** 2 * (car.interior ? mix.wind.interiorScale : 1);
  const hard = surface === 'asphalt' || surface === 'cobble';
  const slip = clamp((Math.abs(car.slip || 0) - mix.skid.threshold) / 0.45) * clamp((speed - 1) / 4);
  const skid = hard ? mix.skid.gain * slip * (car.interior ? 0.6 : 1) : 0;
  if (!hard) tyre.gain *= 1 + 1.2 * slip; // loose ground roars instead of squealing
  const turbo = e.turbo * Math.pow(clamp(car.boost), 1.6) * (car.interior ? 0.6 : 1);
  return {
    engine,
    tyre,
    road,
    wind,
    skid,
    turbo: { gain: turbo, rate: 0.62 + 0.62 * clamp(car.boost) },
    filter: { lowpass: car.interior ? e.intLowpass : e.extLowpass, boomDb: car.interior ? e.intBoomDb : 1.5 },
  };
}

/** Inverse-distance gain and air-absorption cutoff for a spatial source. */
export function distanceMix(d, ref = 3, rolloff = 1) {
  return {
    gain: ref / (ref + rolloff * Math.max(0, d - ref)),
    lowpass: clamp(19000 / (1 + d / 45), 700, 19000),
  };
}

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

export class GameAudio {
  /** options.context: inject an (Offline)AudioContext, used for offline rendering tests. */
  constructor(basePath = 'assets/audio/', options = {}) {
    this.base = basePath.endsWith('/') ? basePath : basePath + '/';
    this.ctx = null;
    this.injected = options.context || null;
    this.buffers = new Map();
    this.manifest = null;
    this.muted = false;
    this.volume = 1;
    this.listener = { pos: [0, 1.7, 0], fwd: [0, 0, -1], up: [0, 1, 0] };
    this.state = null;
    this.graph = null;
    this.engine = null;
    this.last = {};
    this.smooth = { load: 0, boost: 0 };
    this.timers = {};
    this.errors = [];
  }

  async load(onProgress) {
    const res = await fetch(this.base + 'manifest.json');
    if (!res.ok) throw new Error(`audio manifest: HTTP ${res.status}`);
    this.manifest = await res.json();
    const names = Object.keys(this.manifest.sounds);
    const Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    const decoder = new Offline(2, 1, 44100); // decoding needs no user gesture
    let done = 0;
    const queue = [...names];
    const worker = async () => {
      for (let name = queue.shift(); name; name = queue.shift()) {
        for (let attempt = 1; attempt <= 3; attempt++) {
          try {
            const r = await fetch(this.base + this.manifest.sounds[name].file);
            if (!r.ok) throw new Error(`HTTP ${r.status}`);
            this.buffers.set(name, await decoder.decodeAudioData(await r.arrayBuffer()));
            break;
          } catch (err) {
            if (attempt < 3) await new Promise((done) => setTimeout(done, 250 * attempt));
            else {
              this.errors.push(`${name}: ${err.message || err}`);
              console.warn('audio: cannot load', name, err);
            }
          }
        }
        onProgress?.(++done / names.length);
      }
    };
    await Promise.all(Array.from({ length: 6 }, worker));
    if (this.ctx) this._build();
  }

  /** Call from a user gesture (click / key). Safe to call repeatedly. */
  resume() {
    if (!this.ctx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      this.ctx = this.injected || new Ctx({ latencyHint: 'interactive' });
    }
    this._build();
    if (!this.injected && this.ctx.state === 'suspended') return this.ctx.resume();
    return Promise.resolve();
  }

  setMuted(b) {
    this.muted = !!b;
    this._applyVolume();
  }

  setVolume(v) {
    this.volume = clamp(v);
    this._applyVolume();
  }

  _applyVolume() {
    if (this.graph) this._to(this.graph.master.gain, this.muted ? 0 : this.volume, 0.03);
  }

  _to(param, value, tau = 0.05) {
    param.setTargetAtTime(value, this.ctx.currentTime, tau);
  }

  _gain(value, to) {
    const g = this.ctx.createGain();
    g.gain.value = value;
    if (to) g.connect(to);
    return g;
  }

  _filter(type, freq, to, gain = 0, q = 0.7) {
    const f = this.ctx.createBiquadFilter();
    f.type = type;
    f.frequency.value = freq;
    f.Q.value = q;
    f.gain.value = gain;
    if (to) f.connect(to);
    return f;
  }

  _panner(to) {
    const p = this.ctx.createPanner();
    p.panningModel = 'HRTF';
    p.distanceModel = 'linear';
    p.rolloffFactor = 0; // direction only; distance is handled by distanceMix
    p.connect(to);
    return p;
  }

  _place(panner, pos) {
    if (panner.positionX) {
      panner.positionX.value = pos[0];
      panner.positionY.value = pos[1];
      panner.positionZ.value = pos[2];
    } else panner.setPosition(...pos);
  }

  _impulse(seconds, decay, cutoff, earlies) {
    const sr = this.ctx.sampleRate;
    const buf = this.ctx.createBuffer(2, Math.ceil(seconds * sr), sr);
    for (let c = 0; c < 2; c++) {
      const d = buf.getChannelData(c);
      let y = 0;
      const a = 1 - Math.exp((-2 * Math.PI * cutoff) / sr);
      for (let i = Math.floor(0.008 * sr); i < d.length; i++) {
        y += a * (Math.random() * 2 - 1 - y);
        d[i] = y * Math.exp((-i / sr) * decay) * 0.5;
      }
      for (const [t, g] of earlies) d[Math.floor((t + c * 0.0017) * sr)] += g;
    }
    return buf;
  }

  _build() {
    if (this.graph || !this.ctx || !this.manifest || this.buffers.size === 0) return;
    const ctx = this.ctx;
    const limiter = ctx.createDynamicsCompressor();
    limiter.threshold.value = -5;
    limiter.knee.value = 3;
    limiter.ratio.value = 20;
    limiter.attack.value = 0.003;
    limiter.release.value = 0.2;
    limiter.connect(ctx.destination);
    const master = this._gain(this.muted ? 0 : this.volume, limiter);
    const sfx = this._gain(1, master);
    const ambGain = this._gain(1, master);
    const ambLow = this._filter('lowpass', 19000, ambGain);

    const street = ctx.createConvolver();
    street.buffer = this._impulse(0.9, 6.5, 4200, [[0.011, 0.5], [0.023, 0.35], [0.041, 0.25], [0.068, 0.14]]);
    const open = ctx.createConvolver();
    open.buffer = this._impulse(1.8, 3.2, 1600, [[0.12, 0.12], [0.31, 0.07]]);
    const streetSend = this._gain(0.25, street);
    const openSend = this._gain(0.1, open);
    street.connect(master);
    open.connect(master);
    const send = this._gain(1);
    send.connect(streetSend);
    send.connect(openSend);

    this.graph = { master, sfx, ambGain, ambLow, streetSend, openSend, send };
    this._buildCar();
    this._buildAmbience();
  }

  _loop(name, to, when) {
    const buf = this.buffers.get(name);
    if (!buf) return null;
    const meta = this.manifest.sounds[name];
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.loop = true;
    src.loopStart = meta.loopStart || 0;
    src.loopEnd = meta.loopEnd || buf.duration;
    const gain = this._gain(0, to);
    src.connect(gain);
    src.start(when ?? this.ctx.currentTime, src.loopStart);
    return { src, gain };
  }

  _buildCar() {
    const g = this.graph;
    // car bus -> (HRTF panner outside) or (direct inside)
    const outside = this._gain(1);
    const air = this._filter('lowpass', 19000, outside);
    const panner = this._panner(g.sfx);
    outside.connect(panner);
    const inside = this._gain(0, g.sfx);
    const bus = this._gain(1, air);
    bus.connect(inside);
    const carSend = this._gain(0.22, g.send);
    outside.connect(carSend);

    const low = this._filter('lowpass', 9000, bus);
    const boom = this._filter('peaking', this.manifest.mix.engine.intBoomHz, low, 1.5, 1.1);
    const engineIn = this._gain(0, boom); // engine on/off envelope

    const tyreLow = this._filter('lowpass', 16000, bus);
    const tyres = {};
    for (const name of new Set(Object.values(this.manifest.mix.tyre.loop))) tyres[name] = this._loop(name, tyreLow);
    g.car = {
      panner, air, outside, inside, low, boom, engineIn, tyreLow, bus, tyres,
      turbo: this._loop('turbo', low),
      road: this._loop('road_interior', g.sfx),
      wind: this._loop('wind_drive', g.sfx),
      skid: this._loop('skid', bus),
    };
  }

  _engineLoops(rpm) {
    // all loops start together and share a rate law, so their firing phase stays aligned
    const when = this.ctx.currentTime + 0.02;
    return this.manifest.engineLoops.map((n, k) => {
      const make = (side) => {
        const loop = this._loop(`eng_${n}_${side}`, this.graph.car.engineIn, when);
        if (loop) loop.src.playbackRate.value = (rpm || 850) / this.manifest.engineBands[k];
        return loop;
      };
      return { on: make('on'), off: make('off') };
    });
  }

  _buildAmbience() {
    const g = this.graph;
    const river = this.ctx.createStereoPanner();
    river.connect(g.ambLow);
    const riverLow = this._filter('lowpass', 8000, river);
    g.amb = {
      birds: this._loop('amb_birds', g.ambLow),
      crickets: this._loop('amb_crickets', g.ambLow),
      frogs: this._loop('amb_frogs', g.ambLow),
      river: this._loop('amb_river', riverLow),
      forest: this._loop('amb_forest', g.ambLow),
      leaves: this._loop('amb_leaves', g.ambLow),
    };
    g.riverPan = river;
    g.riverLow = riverLow;
    const tractorPan = this._panner(g.ambLow);
    g.tractor = this._loop('tractor', tractorPan);
    g.tractorPan = tractorPan;
    const t = this.ctx.currentTime;
    this.timers = {
      blackbird: t + rand(2, 8), sparrow: t + rand(1, 6), swallow: t + rand(4, 12), dog: t + rand(12, 30),
      rooster: t + rand(30, 70), stork: t + rand(20, 60), bell: t + rand(25, 60), tractor: t + rand(20, 60),
    };
  }

  /**
   * Play a one-shot by group ('step_gravel', 'horn', 'door_close', ...) or sound name.
   * position: [x,y,z]; car sounds default to the car, footsteps to the player.
   */
  play(name, { position, gain = 1, rate = 1, delay = 0 } = {}) {
    if (!this.graph || !this.ctx) return null;
    name = ALIASES[name] || name;
    const group = this.manifest.groups[name];
    let pick = name;
    if (group) {
      let i = Math.floor(Math.random() * group.length);
      if (group.length > 1 && group[i] === this.last[name]) i = (i + 1) % group.length;
      pick = this.last[name] = group[i];
    }
    const buf = this.buffers.get(pick);
    if (!buf) return null;
    const isStep = name.startsWith('step_');
    if (isStep) {
      rate *= rand(0.94, 1.06);
      gain *= rand(0.8, 1.1);
    }
    const g = this.graph;
    const car = this.state?.car;
    const isCar = CAR_SOUNDS.has(name);
    let inCabin = false;
    if (!position) {
      if (isCar && car) {
        position = car.pos;
        inCabin = this.state.mode === 'drive' && car.interior;
      } else if (isStep || name === 'jump' || name === 'land') position = this.state?.player?.pos;
    }

    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.playbackRate.value = rate;
    const vol = this._gain(gain);
    src.connect(vol);
    const own = isStep || name === 'jump' || name === 'land';
    if (inCabin || !position) {
      vol.connect(g.sfx);
    } else if (own && dist(position, this.listener.pos) < 9) {
      // the player's own feet: keep them centred and steady under a third-person camera
      vol.gain.value = gain * 0.8;
      vol.connect(g.sfx);
      vol.connect(g.send);
    } else {
      const d = dist(position, this.listener.pos);
      const m = distanceMix(d, name === 'bell' ? 60 : isCar ? 6 : 4, name === 'bell' ? 0.6 : 1);
      vol.gain.value = gain * m.gain;
      const low = this._filter('lowpass', m.lowpass);
      const pan = this._panner(g.sfx);
      this._place(pan, position);
      vol.connect(low);
      low.connect(pan);
      low.connect(g.send);
      src.onended = () => {
        low.disconnect();
        pan.disconnect();
      };
    }
    src.start(this.ctx.currentTime + delay);
    if (name === 'step_water' || name === 'jump' || name === 'land') this._rustle(gain * 0.5, delay);
    else if (isStep && Math.random() < 0.35) this._rustle(gain * 0.6, delay + 0.08);
    return src;
  }

  _rustle(gain, delay) {
    const list = this.manifest.groups.cloth;
    const buf = list && this.buffers.get(list[Math.floor(Math.random() * list.length)]);
    if (!buf) return;
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    const vol = this._gain(gain, this.graph.sfx);
    src.connect(vol);
    src.start(this.ctx.currentTime + delay);
  }

  update(dt, state) {
    this.state = state;
    if (state?.listener) this.listener = state.listener;
    if (!this.graph) {
      this._build();
      if (!this.graph) return;
    }
    if (!this.injected && this.ctx.state !== 'running') return;
    dt = clamp(dt || 0.016, 0.001, 0.25);
    this._updateListener();
    if (state.car) this._updateCar(dt, state);
    this._updateAmbience(state);
  }

  _updateListener() {
    const L = this.ctx.listener;
    const { pos, fwd, up } = this.listener;
    if (L.positionX) {
      const t = this.ctx.currentTime;
      const set = (p, v) => p.setTargetAtTime(v, t, 0.02);
      set(L.positionX, pos[0]); set(L.positionY, pos[1]); set(L.positionZ, pos[2]);
      set(L.forwardX, fwd[0]); set(L.forwardY, fwd[1]); set(L.forwardZ, fwd[2]);
      set(L.upX, up[0]); set(L.upY, up[1]); set(L.upZ, up[2]);
    } else {
      L.setPosition(...pos);
      L.setOrientation(...fwd, ...up);
    }
  }

  _engineShot(name, car, interior) {
    const e = this.manifest.mix.engine;
    const gain = e.startGain * (interior ? e.interior / e.exterior : 1);
    // inside: no position, so the sample plays directly
    this.play(name, interior ? { gain } : { position: car.pos, gain });
  }

  _updateCar(dt, state) {
    const car = state.car;
    const c = this.graph.car;
    const t = this.ctx.currentTime;
    const mixDef = this.manifest.mix;
    const interior = state.mode === 'drive' && !!car.interior;

    // throttle -> combustion load (fast), load -> turbo boost (spool lag)
    this.smooth.load += (clamp(car.throttle || 0) - this.smooth.load) * (1 - Math.exp(-dt / 0.08));
    const target = this.smooth.load * clamp(((car.rpm || 850) - 1300) / 1400);
    this.smooth.boost += (target - this.smooth.boost) * (1 - Math.exp(-dt / (target > this.smooth.boost ? 0.45 : 0.18)));

    if (car.engineOn && !this.engine) {
      this.engine = { loops: this._engineLoops(car.rpm), since: t };
      this._engineShot('engine_start', car, interior);
      c.engineIn.gain.cancelScheduledValues(t);
      c.engineIn.gain.setValueAtTime(0, t);
      c.engineIn.gain.setValueAtTime(0, t + 2.6);
      c.engineIn.gain.linearRampToValueAtTime(1, t + 3.3);
    } else if (!car.engineOn && this.engine) {
      const loops = this.engine.loops;
      this.engine = null;
      c.engineIn.gain.cancelScheduledValues(t);
      c.engineIn.gain.setTargetAtTime(0, t, 0.06);
      for (const l of loops) for (const s of [l.on, l.off]) s?.src.stop(t + 0.6);
      this._engineShot('engine_stop', car, interior);
    } else if (this.engine && this.smooth.load > 0.15 && t - this.engine.since < 2.6 && t - this.engine.since > 1.2) {
      // driver pulls away before the start-up sample has ended
      c.engineIn.gain.cancelScheduledValues(t);
      this._to(c.engineIn.gain, 1, 0.1);
    }

    const m = carMix(mixDef, this.manifest.engineBands, {
      rpm: car.rpm, load: this.smooth.load, boost: car.engineOn ? this.smooth.boost : 0,
      speed: car.speed, surface: car.surface, slip: car.slip, interior,
    });
    if (this.engine) {
      this.engine.loops.forEach((l, k) => {
        for (const side of ['on', 'off']) {
          if (!l[side]) continue;
          this._to(l[side].src.playbackRate, m.engine[k].rate, 0.03);
          this._to(l[side].gain.gain, m.engine[k][side], 0.04);
        }
      });
    }
    for (const [name, loop] of Object.entries(c.tyres)) {
      if (!loop) continue;
      const active = name === m.tyre.loop;
      this._to(loop.gain.gain, active ? m.tyre.gain : 0, 0.07);
      if (active) this._to(loop.src.playbackRate, m.tyre.rate, 0.1);
    }
    this._to(c.tyreLow.frequency, m.tyre.lowpass, 0.1);
    const set = (loop, v, tau) => loop && this._to(loop.gain.gain, v, tau);
    set(c.road, m.road, 0.15);
    set(c.wind, state.mode === 'drive' ? m.wind : 0, 0.2);
    set(c.skid, m.skid, 0.05);
    if (c.skid) this._to(c.skid.src.playbackRate, 0.9 + 0.2 * clamp(Math.abs(car.speed) / 20), 0.1);
    set(c.turbo, m.turbo.gain, 0.08);
    if (c.turbo) this._to(c.turbo.src.playbackRate, m.turbo.rate, 0.08);
    this._to(c.low.frequency, m.filter.lowpass, 0.12);
    this._to(c.boom.gain, m.filter.boomDb, 0.12);

    const d = dist(car.pos, this.listener.pos);
    const far = distanceMix(d, 6, 1);
    this._to(c.air.frequency, interior ? 19000 : far.lowpass, 0.1);
    this._to(c.outside.gain, interior ? 0 : far.gain, 0.08);
    this._to(c.inside.gain, interior ? 1 : 0, 0.08);
    this._place(c.panner, car.pos);

    // indicator relay
    if (car.indicator) {
      if (!this.blink) this.blink = { next: t, n: 0 };
      if (t >= this.blink.next) {
        const opts = interior ? {} : { position: car.pos, gain: 0.5 };
        this.play(this.blink.n++ % 2 ? 'tock' : 'tick', opts);
        this.blink.next = Math.max(this.blink.next + 0.36, t + 0.2);
      }
    } else this.blink = null;
  }

  _around(minD, maxD, minH, maxH) {
    const a = rand(0, Math.PI * 2);
    const r = rand(minD, maxD);
    const p = this.listener.pos;
    return [p[0] + Math.cos(a) * r, p[1] + rand(minH, maxH), p[2] + Math.sin(a) * r];
  }

  _updateAmbience(state) {
    const g = this.graph;
    const t = this.ctx.currentTime;
    const env = state.env || {};
    const mix = this.manifest.mix.amb;
    const village = clamp(env.village ?? 0.5);
    const forest = clamp(env.forest ?? 0);
    const wetland = clamp(env.wetland ?? 0);
    const interior = state.mode === 'drive' && !!state.car?.interior;
    const near = clamp(1 - (env.riverDist ?? 1e9) / mix.riverRange);
    const gust = 0.75 + 0.25 * Math.sin(t * 0.37) * Math.sin(t * 0.113 + 1.3);
    const set = (loop, v) => loop && this._to(loop.gain.gain, v, 0.6);

    set(g.amb.birds, mix.birds * (1 - 0.25 * forest));
    set(g.amb.crickets, mix.crickets * (0.35 + 0.65 * (1 - village)) * (1 - 0.6 * forest));
    set(g.amb.frogs, mix.frogs * Math.max(wetland, 0.35 * near));
    set(g.amb.river, mix.river * near * near);
    set(g.amb.forest, mix.forest * forest * gust);
    set(g.amb.leaves, mix.leaves * (0.45 + 0.55 * forest) * gust);
    this._to(g.riverLow.frequency, lerp(1600, 9000, near), 0.4);
    if (env.riverPos) {
      const { pos, fwd, up } = this.listener;
      const right = [fwd[1] * up[2] - fwd[2] * up[1], fwd[2] * up[0] - fwd[0] * up[2], fwd[0] * up[1] - fwd[1] * up[0]];
      const v = [env.riverPos[0] - pos[0], env.riverPos[1] - pos[1], env.riverPos[2] - pos[2]];
      const len = Math.hypot(...v) || 1;
      const side = (v[0] * right[0] + v[1] * right[1] + v[2] * right[2]) / (len * (Math.hypot(...right) || 1));
      this._to(g.riverPan.pan, clamp(side * 0.7, -0.7, 0.7), 0.2);
    }
    this._to(g.ambGain.gain, interior ? mix.interiorScale : 1, 0.25);
    this._to(g.ambLow.frequency, interior ? 1300 : 19000, 0.25);
    this._to(g.streetSend.gain, 0.32 * village * (1 - forest), 0.5);
    this._to(g.openSend.gain, 0.16 * (1 - 0.6 * village), 0.5);

    // scattered one-shots around the listener
    const due = (key, lo, hi, chance, fire) => {
      if (t < this.timers[key]) return;
      this.timers[key] = t + rand(lo, hi);
      if (Math.random() < chance) fire();
    };
    const shot = (name, position, gain) => {
      if (interior) gain *= mix.interiorScale;
      this.play(name, { position, gain, rate: rand(0.96, 1.04) });
    };
    due('blackbird', 7, 18, 0.9, () => shot('blackbird', this._around(8, 35, 2, 9), 1.8));
    due('sparrow', 4, 12, 0.3 + 0.7 * village, () => shot('sparrow', this._around(4, 18, 0, 5), 1.6));
    due('swallow', 8, 20, 0.4 + 0.5 * (1 - forest), () => shot('swallow', this._around(8, 30, 6, 18), 1.7));
    due('dog', 18, 55, village, () => shot('dog', this._around(30, 120, -1, 0), 2.5));
    due('rooster', 45, 120, village, () => shot('rooster', this._around(30, 100, 0, 1), 2.2));
    due('stork', 50, 140, Math.max(wetland, near), () => shot('stork', this._around(20, 60, 5, 10), 1.4));
    // church bell: the hours when env.time is given in hours, otherwise now and then
    const hour = typeof env.time === 'number' ? Math.floor(env.time) : null;
    if (hour !== null && this.hour !== undefined && hour !== this.hour) {
      const n = hour % 12 || 12;
      for (let i = 0; i < n; i++) this.play('bell', { position: CHURCH, delay: i * 2.1, gain: 1.2 });
      this.timers.bell = t + 200;
    }
    if (hour !== null) this.hour = hour;
    due('bell', 180, 320, 1, () => {
      for (let i = 0; i < 3; i++) this.play('bell', { position: CHURCH, delay: i * 2.1, gain: 1.2 });
    });

    // a tractor working somewhere out in the fields, now and then
    if (g.tractor) {
      if (t >= this.timers.tractor) {
        this.tractorOn = !this.tractorOn;
        this.timers.tractor = t + (this.tractorOn ? rand(30, 70) : rand(60, 160));
        if (this.tractorOn) this.tractorPos = this._around(140, 220, 0, 2);
      }
      if (this.tractorPos) {
        this._place(g.tractorPan, this.tractorPos);
        const m = distanceMix(dist(this.tractorPos, this.listener.pos), 50, 0.8);
        g.tractor.gain.gain.setTargetAtTime(this.tractorOn ? 0.5 * m.gain : 0, t, 4);
      }
    }
  }
}

// Keyboard (layout independent), mouse look, gamepad and touch.
// Per frame: input.update(); read held()/pressed()/axes(); consumeLook()/consumeWheel(); input.endFrame().

import { clamp } from './physics.js';

export const BINDINGS = {
  forward: ['KeyW', 'ArrowUp'], back: ['KeyS', 'ArrowDown'], left: ['KeyA', 'ArrowLeft'], right: ['KeyD', 'ArrowRight'],
  sprint: ['ShiftLeft', 'ShiftRight'], jump: ['Space'], use: ['KeyE', 'KeyF'], camera: ['KeyC'], reset: ['KeyR'],
  horn: ['KeyH'], lights: ['KeyL'], blinkL: ['KeyQ'], blinkR: ['KeyZ'], mute: ['KeyM'], map: ['Tab', 'KeyN'],
  walk: ['KeyV'], lookback: ['KeyB'],
};
const GAME_KEYS = new Set(Object.values(BINDINGS).flat());
// Standard gamepad mapping: button index -> action.
const PAD = { 0: 'jump', 3: 'use', 2: 'horn', 1: 'sprint', 5: 'camera', 4: 'lookback', 8: 'map', 9: 'reset', 12: 'lights', 14: 'blinkL', 15: 'blinkR', 10: 'sprint' };

const dead = (v, d = 0.14) => (Math.abs(v) < d ? 0 : (v - Math.sign(v) * d) / (1 - d));

export class Input {
  constructor(element = globalThis.document?.body, { touch } = {}) {
    this.element = element;
    this.keys = new Set();
    this.virtual = new Set(); // held by touch buttons
    this.padHeld = new Set();
    this.queue = new Set();
    this.look = { x: 0, y: 0 };
    this.wheel = 0;
    this.pad = { lx: 0, ly: 0, rx: 0, ry: 0, lt: 0, rt: 0 };
    this.stick = { x: 0, y: 0 };
    this.locked = false;
    this.dragMode = false;
    this.enabled = true;
    this.lastUpdate = 0;
    this.cleanup = [];
    if (!globalThis.window || !element) return;

    const on = (target, type, fn, opts) => {
      target.addEventListener(type, fn, opts);
      this.cleanup.push(() => target.removeEventListener(type, fn, opts));
    };
    const typing = (e) => /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName ?? '');
    on(window, 'keydown', (e) => {
      if (!this.enabled || typing(e) || e.metaKey || e.ctrlKey) return;
      if (GAME_KEYS.has(e.code)) e.preventDefault();
      if (!e.repeat) for (const [action, codes] of Object.entries(BINDINGS)) if (codes.includes(e.code)) this.queue.add(action);
      this.keys.add(e.code);
    });
    on(window, 'keyup', (e) => this.keys.delete(e.code));
    on(window, 'blur', () => this.clear());
    on(document, 'visibilitychange', () => document.hidden && this.clear());

    let dragging = null;
    on(element, 'mousedown', (e) => {
      dragging = { x: e.clientX, y: e.clientY };
      if (!this.locked && !this.dragMode) this.requestLock();
    });
    on(window, 'mouseup', () => (dragging = null));
    on(window, 'mousemove', (e) => {
      if (this.locked) {
        this.look.x += clamp(e.movementX, -300, 300);
        this.look.y += clamp(e.movementY, -300, 300);
      } else if (dragging && e.buttons) {
        this.look.x += (e.clientX - dragging.x) * 1.6;
        this.look.y += (e.clientY - dragging.y) * 1.6;
        dragging = { x: e.clientX, y: e.clientY };
      }
    });
    on(document, 'pointerlockchange', () => {
      this.locked = document.pointerLockElement === element;
      if (!this.locked) this.clear();
    });
    on(document, 'pointerlockerror', () => (this.dragMode = true));
    on(element, 'wheel', (e) => { this.wheel += Math.sign(e.deltaY); e.preventDefault(); }, { passive: false });
    on(element, 'contextmenu', (e) => e.preventDefault());

    if (touch ?? (window.matchMedia?.('(pointer: coarse)').matches && navigator.maxTouchPoints > 0)) this.buildTouch(on);
  }

  // Pointer lock is refused in some sandboxed frames; click-and-drag then takes over.
  requestLock() {
    const el = this.element;
    if (!el.requestPointerLock) { this.dragMode = true; return; }
    try {
      el.requestPointerLock()?.catch?.((err) => {
        // Re-locking right after Esc fails temporarily; only a real refusal switches to drag.
        if (err?.name === 'SecurityError' && !this.everLocked) this.dragMode = true;
        if (err?.name === 'NotSupportedError') this.dragMode = true;
      });
    } catch {
      this.dragMode = true;
    }
  }

// Ekran dotykowy: pieszo drążek, w aucie strzałki i pedały; reszta ekranu obraca kamerę.
  // Wygląd i układ HUD na telefonie są w index.html (body.dotyk).
  buildTouch(on) {
    this.dragMode = true; // bez przechwytywania myszy
    document.body.classList.add('dotyk');
    const root = document.createElement('div');
    root.id = 'dotyk';
    const group = (name) => { const g = document.createElement('div'); g.className = name; root.appendChild(g); return g; };
    const foot = group('na-nogach'), car = group('w-aucie'), both = group('zawsze');

    const base = document.createElement('div'), knob = document.createElement('i');
    base.className = 'drazek'; base.appendChild(knob); foot.appendChild(base);
    let stickId = null;
    const move = (e) => {
      if (e.pointerId !== stickId) return;
      const r = base.getBoundingClientRect();
      let x = (e.clientX - r.left - r.width / 2) / 50, y = (e.clientY - r.top - r.height / 2) / 50;
      const l = Math.hypot(x, y);
      if (l > 1) { x /= l; y /= l; }
      this.stick.x = x; this.stick.y = -y;
      knob.style.transform = `translate(${x * 42}px,${y * 42}px)`;
    };
    on(base, 'pointerdown', (e) => { stickId = e.pointerId; base.setPointerCapture?.(e.pointerId); move(e); });
    on(base, 'pointermove', move);
    const release = () => { stickId = null; this.stick.x = this.stick.y = 0; knob.style.transform = ''; };
    on(base, 'pointerup', release);
    on(base, 'pointercancel', release);

    const button = (parent, cls, label, action) => {
      const b = document.createElement('div');
      b.className = 'przycisk ' + cls; b.textContent = label; parent.appendChild(b);
      on(b, 'pointerdown', (e) => { b.setPointerCapture?.(e.pointerId); this.virtual.add(action); this.queue.add(action); b.classList.add('wcisniety'); });
      const up = () => { this.virtual.delete(action); b.classList.remove('wcisniety'); };
      on(b, 'pointerup', up);
      on(b, 'pointercancel', up);
    };
    button(foot, 'glowny', 'SKOK', 'jump'); button(foot, 'drugi', 'BIEG', 'sprint');
    button(car, 'lewo', '◀', 'left'); button(car, 'prawo', '▶', 'right');
    button(car, 'gaz', 'GAZ', 'forward'); button(car, 'hamulec', 'HAM.', 'back');
    button(car, 'klakson', 'BIP', 'horn'); button(car, 'reczny', 'RĘCZNY', 'jump'); button(car, 'reset', 'R', 'reset');
    button(both, 'uzyj', 'E', 'use'); button(both, 'kamera', 'KAM', 'camera'); button(both, 'mapa', 'MAPA', 'map');
    const stop = document.createElement('div');
    stop.className = 'przycisk pauza'; stop.textContent = 'II'; both.appendChild(stop);
    on(stop, 'pointerup', () => window.dispatchEvent(new KeyboardEvent('keydown', { code: 'F1' })));

    let lookId = null, last = null;
    on(this.element, 'pointerdown', (e) => {
      if (e.pointerType !== 'touch' || lookId !== null) return;
      lookId = e.pointerId; last = { x: e.clientX, y: e.clientY };
    });
    on(this.element, 'pointermove', (e) => {
      if (e.pointerId !== lookId) return;
      this.look.x += (e.clientX - last.x) * 2.2;
      this.look.y += (e.clientY - last.y) * 2.2;
      last = { x: e.clientX, y: e.clientY };
    });
    const drop = (e) => { if (e.pointerId === lookId) lookId = null; };
    on(this.element, 'pointerup', drop);
    on(this.element, 'pointercancel', drop);
    this.element.style.touchAction = 'none';
    document.body.appendChild(root);
    this.touchRoot = root;
    this.touchMode('foot', '');
    this.cleanup.push(() => root.remove());
  }

  // właściwy zestaw przycisków; E świeci, gdy jest co zrobić
  touchMode(mode, prompt) {
    if (!this.touchRoot) return;
    const kind = mode === 'car' ? 'auto' : 'pieszo', key = kind + (prompt ? ' jest' : '');
    if (key === this.touchKey) return;
    if (kind !== this.touchKind) { this.virtual.clear(); this.stick.x = this.stick.y = 0; }
    this.touchKind = kind; this.touchKey = key; this.touchRoot.className = key;
  }

  update() {
    const now = globalThis.performance?.now() ?? 0;
    const dt = Math.min(0.05, (now - this.lastUpdate) / 1000 || 0);
    this.lastUpdate = now;
    let gp = null;
    for (const p of globalThis.navigator?.getGamepads?.() ?? []) if (p?.connected && p.mapping === 'standard') { gp = p; break; }
    const held = new Set();
    const pad = this.pad;
    pad.lx = pad.ly = pad.rx = pad.ry = pad.lt = pad.rt = 0;
    if (gp) {
      pad.lx = dead(gp.axes[0]); pad.ly = -dead(gp.axes[1]);
      pad.rx = dead(gp.axes[2]); pad.ry = dead(gp.axes[3]);
      pad.lt = gp.buttons[6]?.value ?? 0; pad.rt = gp.buttons[7]?.value ?? 0;
      for (const [i, action] of Object.entries(PAD)) if (gp.buttons[i]?.pressed) held.add(action);
      for (const a of held) if (!this.padHeld.has(a)) this.queue.add(a);
      this.look.x += pad.rx * 1100 * dt;
      this.look.y += pad.ry * 700 * dt;
    }
    this.padHeld = held;
  }

  held(action) {
    return this.virtual.has(action) || this.padHeld.has(action) || (BINDINGS[action]?.some((c) => this.keys.has(c)) ?? false);
  }

  pressed(action) { return this.queue.has(action); }

  // moveX right+, moveY forward+ (on foot); throttle/brake/steer (in the car).
  axes() {
    const k = (a) => (this.held(a) ? 1 : 0);
    const { pad, stick } = this;
    const moveX = clamp(k('right') - k('left') + pad.lx + stick.x, -1, 1);
    const moveY = clamp(k('forward') - k('back') + pad.ly + stick.y, -1, 1);
    const stickGas = Math.abs(stick.y) > 0.15 ? stick.y : 0;
    return {
      moveX,
      moveY,
      throttle: clamp(Math.max(k('forward'), pad.rt, stickGas), 0, 1),
      brake: clamp(Math.max(k('back'), pad.lt, -stickGas), 0, 1),
      steer: clamp(k('right') - k('left') + pad.lx * Math.abs(pad.lx) + stick.x, -1, 1),
    };
  }

  consumeLook() {
    const l = { x: this.look.x, y: this.look.y };
    this.look.x = this.look.y = 0;
    return l;
  }
  consumeWheel() {
    const w = this.wheel;
    this.wheel = 0;
    return w;
  }
  endFrame() { this.queue.clear(); }
  clear() {
    this.keys.clear(); this.virtual.clear(); this.queue.clear();
    this.stick.x = this.stick.y = 0;
  }
  dispose() {
    this.clear();
    for (const fn of this.cleanup) fn();
    this.cleanup.length = 0;
  }
}

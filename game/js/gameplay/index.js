// Gameplay facade: fixed-step simulation of player, car and gates, camera, events and audio state.
//
// const input = new Input(renderer.domElement);
// const game = new Gameplay({ world, input, camera, spawn: { x, z, heading, car: { x, z, heading } } });
// each frame: game.update(dt), then place visuals from
//   game.car.state.render.{position,quaternion}   car.glb root (+Z front)
//   game.car.state.wheels[FL,FR,RL,RR]            node.position.y = rest + offsetY; rotation 'YXZ' (spin, steer, 0)
//   game.car.state.doorAngle (0..1), .steeringWheel (rad), .lights {head,brake,reverse,blinkL,blinkR}
//   game.player.state.render.position, .yaw, .anim, .seated; hide the driver when game.camera.hideDriver
//   game.prompt (Polish HUD hint), game.gates.list[].leaves[i].angle
// Events: step jump land impact door gate horn mode engine map mute reset blocked
//   edge {inside, x, z}        passed 880 m from the centre (or came back); movement ends at 900 m
//   water {stalled, depth, speed, x, y, z}  splash, and again with stalled: true when the engine drowns
//   stuck {reason: 'water' | 'flipped'}    also car.state.stuck; R brings the car to the nearest road
//   yield {id, x, z, dx, dz, distance, speed}  a pedestrian should step aside towards (dx, dz)
// Pedestrians: call game.setPeople([{id, x, z, r}]) every frame (three.js coords).
// HUD state: game.prompt, game.edge (bool), game.car.state.stuck.
// Input's one-shot actions are cleared inside update(): use the 'map' and 'mute' events.
//
// world.colliders: Colliders instance or plain item list. world.heightAt(x, z, yRef) gets the height of
// the querying body as yRef so bridge decks can be told apart from the river bed below them.

import { boxes, covers } from './bounds.js';
import { STEP, v3, add, rotate, lerp, clamp, slerpQuat, wrapAngle, SURFACE_NAMES, waterDepth } from './physics.js';
import { Colliders } from './collide.js';
import { CarSim } from './car.js';
import { PlayerSim } from './player.js';
import { nearestRoad } from './roads.js';
import { CameraRig } from './camera.js';
import { Gates } from './gates.js';

export { Colliders, CarSim, PlayerSim, CameraRig, Gates };
export { Input } from './input.js';

export class Gameplay {
  // camera: a THREE.Camera (or an existing CameraRig). spawn: { x, z, heading, car: { x, z, heading } }.
  constructor({ world, colliders = world.colliders, input, camera, spawn = {} }) {
    this.world = world;
    this.colliders = Array.isArray(colliders) ? new Colliders(colliders) : colliders ?? new Colliders([]);
    this.input = input;
    this.listeners = new Map();
    this.gates = new Gates(world.gates ?? [], this.colliders);
    this.car = new CarSim(world, this.colliders);
    this.player = new PlayerSim(world, this.colliders);
    this.player.car = this.car;
    this.camera = camera instanceof CameraRig ? camera : new CameraRig(camera, world, this.colliders);

    const x = spawn.x ?? 0, z = spawn.z ?? 0, heading = spawn.heading ?? 0;
    const car = spawn.car ?? { x: x + 3 * Math.cos(heading), z: z - 3 * Math.sin(heading), heading };
    this.car.reset(car.x, car.z, car.heading ?? 0);
    this.car.state.engineOn = false;
    this.player.reset(x, z, heading);
    this.camera.setYaw(heading);

    this.home = { x, z, heading, car: { x: car.x, z: car.z, heading: car.heading ?? 0 } };
    this.car.home = this.home.car;
    this.fleet = [this.car];
    this.accumulator = 0;
    this.time = 0;
    this.mode = 'foot';
    this.prompt = '';
    this.horn = false;
    this.lights = false;
    this.indicator = 0; // -1 left, 1 right
    this.indicatorArmed = false;
    this.jumpQueued = false;
    this.impactTime = -1;
    this.hitTime = -1;
    this.walking = false;
    this.edge = false;
    this.people = [];
    this.asked = new Map();
    this.snapshot();
    this.publish(0);
  }

  on(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set());
    this.listeners.get(type).add(fn);
    return () => this.listeners.get(type).delete(fn);
  }
  emit(type, data = {}) {
    for (const fn of this.listeners.get(type) ?? []) fn(data);
  }

  // Pedestrians as circles {x, z, r, id}; the car and the walking player keep out of them.
  setPeople(list = []) {
    this.people = this.car.people = this.player.people = list;
  }

  snapshot() {
    this.prev = {
      car: { ...this.car.state.position },
      quat: { ...this.car.state.quaternion },
      player: { ...this.player.state.position },
    };
  }

  // Interpolated poses for rendering at any refresh rate: state.render.
  publish(alpha) {
    const mix = (a, b) => v3(lerp(a.x, b.x, alpha), lerp(a.y, b.y, alpha), lerp(a.z, b.z, alpha));
    const c = this.car.state, p = this.player.state;
    const q = slerpQuat(this.prev.quat, c.quaternion, alpha);
    c.render = { position: mix(this.prev.car, c.position), quaternion: q };
    // No interpolation across the deliberate jump between a clip's offset and the seat.
    const jumped = Math.hypot(p.position.x - this.prev.player.x, p.position.z - this.prev.player.z) > 0.2;
    let pos = jumped ? { ...p.position } : mix(this.prev.player, p.position);
    if (p.attached) pos = add(c.render.position, rotate(q, this.player.seat));
    p.render = { position: pos, yaw: p.yaw };
  }

  // Closed gate the car is facing (or backing towards).
  gateAhead(range = 13) {
    const c = this.car.state, dir = c.speed < -0.5 ? -1 : 1;
    const fx = Math.sin(c.heading) * dir, fz = Math.cos(c.heading) * dir;
    let best = null, bd = range;
    for (const g of this.gates.list) {
      if (g.target !== 0 || !g.vehicle) continue;
      const dx = g.x - c.position.x, dz = g.z - c.position.z, d = Math.hypot(dx, dz);
      if (d < bd && (dx * fx + dz * fz) / (d || 1) > 0.7) { best = g; bd = d; }
    }
    return best;
  }

  openFromCar(g) {
    const c = this.car.state;
    const close = Math.hypot(g.x - c.position.x, g.z - c.position.z) < 5.5;
    this.gates.toggle(g, true, close || Math.abs(c.speed) > 3 ? c : null);
  }

  // Gates open by themselves for the car: when it is near, or on its way there.
  autoGates() {
    const c = this.car.state;
    if (this.mode !== 'car' || Math.abs(c.speed) < 0.3) return;
    const dir = Math.sign(c.speed), fx = Math.sin(c.heading) * dir, fz = Math.cos(c.heading) * dir;
    for (const g of this.gates.list) {
      if (g.target !== 0 || !g.vehicle) continue;
      const dx = g.x - c.position.x, dz = g.z - c.position.z, d = Math.hypot(dx, dz), towards = (dx * fx + dz * fz) / (d || 1);
      if ((d < 5.5 && towards > 0) || (d < 12 && towards > 0.6)) this.openFromCar(g);
    }
  }

  // The horn opens the gate ahead, or shuts a nearby open one when nothing is in its way.
  hornGate(ahead) {
    if (ahead) { this.openFromCar(ahead); return; }
    const c = this.car.state, blockers = this.blockers();
    for (const g of this.gates.list) {
      if (g.vehicle && g.target === 1 && Math.hypot(g.x - c.position.x, g.z - c.position.z) < 10 && this.gates.clear(g, blockers)) {
        this.gates.toggle(g, false);
        return;
      }
    }
  }

  addVehicle(kind, home) {
    const car = new CarSim(this.world, this.colliders, kind);
    car.home = home;
    car.reset(home.x, home.z, home.heading);
    car.state.engineOn = false;
    this.fleet.push(car);
    this.park(car);
    return car;
  }

  // The selected vehicle has its own moving collision body. All others stay in the spatial grid.
  park(car) {
    const {position: pos, quaternion, heading} = car.state;
    const {halfWidth: w, halfLength: l, height} = car.spec;
    const c = Math.cos(heading), s = Math.sin(heading);
    const p = [[w,l], [-w,l], [-w,-l], [w,-l]].map(([u,v]) => [pos.x + u*c + v*s, -pos.z + u*s - v*c]);
    this.colliders.setDynamic('yard:' + car.kind, {t: 'poly', p, h0: pos.y - .2, h1: pos.y + height});
    car.state.render = {position: {...pos}, quaternion: {...quaternion}};
    car.state.lights = {};
  }

  selectCar(car) {
    if (car === this.car) return;
    this.park(this.car);
    this.colliders.setDynamic('yard:' + car.kind, null);
    this.player.car = this.car = car;
    car.people = this.people;
    this.home.car = car.home;
    this.impactTime = this.resetTime = -9;
    this.lights = false;
    this.notice = null;
    this.snapshot();
    this.publish(1);
  }

  doorDistance(car = this.car) {
    const d = this.player.doorPoint(car), p = this.player.state.position;
    return Math.hypot(d.x - p.x, d.z - p.z);
  }

  footTarget() {
    const p = this.player.state.position;
    const gate = this.gates.nearest(p.x, p.z, 3.2);
    let distance = gate ? Math.hypot(gate.x - p.x, gate.z - p.z) : Infinity;
    let target = gate ? {gate} : {};
    for (const car of this.fleet) {
      if (!this.player.canEnter(car)) continue;
      const d = this.doorDistance(car);
      if (d < distance) { target = {car}; distance = d; }
    }
    return target;
  }

  actions() {
    const input = this.input, c = this.car.state;
    const hit = (a) => input.pressed(a);
    if (this.mode === 'foot') {
      const t = this.footTarget();
      this.prompt = t.gate ? `E — ${t.gate.target ? 'zamknij' : 'otwórz'} bramę` : t.car ? `E — wsiądź do ${t.car.spec.label}` : this.driven || Math.hypot(c.position.x - this.player.state.position.x, c.position.z - this.player.state.position.z) > 25 ? '' : this.input?.touchRoot ? 'Podejdź do auta drążkiem i wciśnij E' : 'Podejdź do auta (WASD) i wciśnij E';
      // misja: własna czynność pod E (interact) i zakaz wsiadania z niezapłaconym piwem (carLock)
      const action = this.interact ?? this.petTarget?.();
      if (action) this.prompt = action.prompt;
      else if (t.car && this.carLock) this.prompt = this.carLock;
      if (hit('use')) {
        if (action) action.use();
        else if (t.gate) this.gates.toggle(t.gate);
        else if (t.car && !this.carLock) { this.selectCar(t.car); this.driven = true; this.player.startEnter(); }
      }
      if (hit('walk')) this.walking = !this.walking;
      if (hit('jump')) this.jumpQueued = true;
    } else if (this.mode === 'car') {
      const slow = Math.abs(c.speed) < 2;
      this.autoGates();
      const gate = this.gateAhead();
      this.prompt = gate ? 'E / H — otwórz bramę' : slow ? 'E — wysiądź' : '';
      if (hit('use')) {
        if (gate) this.openFromCar(gate);
        else if (!slow) this.stopping ??= { armed: false };
        else if (!this.player.startExit()) this.emit('blocked', { reason: 'exit' });
      }
      this.autoStop();
      if (hit('horn')) this.hornGate(gate);
      if (hit('lights')) this.lights = !this.lights;
      for (const [action, side] of [['blinkL', -1], ['blinkR', 1]]) {
        if (hit(action)) { this.indicator = this.indicator === side ? 0 : side; this.indicatorArmed = false; }
      }
    } else { this.prompt = ''; this.stopping = null; }
    const stuck = c.stuck && (this.mode === 'car' || Math.hypot(c.position.x - this.player.state.position.x, c.position.z - this.player.state.position.z) < 15);
    if (stuck) this.prompt = c.stuck === 'water' ? 'Auto zalane — R: wróć na drogę' : 'Auto na dachu — R: postaw na drodze';
    else if (this.edge) this.prompt = 'Koniec mapy — R: wróć na drogę';
    else if (this.stopping) this.prompt = 'Zatrzymuję auto… (W — anuluj)';
    else if (this.notice && this.time < this.notice.until) this.prompt = this.notice.text + (this.time - this.resetTime < 4 ? ' · R jeszcze raz: powrót na start' : '');
    else if (this.mode === 'car' && this.hints?.length && !this.gateAhead()) this.prompt = this.hints[0].text;


    if (hit('reset') && (this.mode === 'car' || this.mode === 'foot')) this.resetCar();
    if (hit('camera')) this.camera.cycle(this.mode === 'car' ? 'car' : 'foot');
    for (const a of ['map', 'mute']) if (hit(a)) this.emit(a);
    if (hit('mute')) { this.silent = !this.silent; this.notice = { text: this.silent ? 'Dźwięk wyłączony — M: włącz' : 'Dźwięk włączony', until: this.time + 2.5 }; }
  }

  // E at speed: brake to a stop, then get out. Pressing the gas calls it off.
  autoStop() {
    const s = this.stopping;
    if (!s) return;
    const a = this.input.axes(), gas = a.throttle > 0.1 || (this.car.gear < 0 && a.brake > 0.1);
    if (gas && s.armed) { this.stopping = null; return; }
    s.armed ||= !gas;
    if (Math.hypot(this.car.v.x, this.car.v.z) > 0.5) return;
    this.stopping = null;
    if (!this.player.startExit()) this.emit('blocked', { reason: 'exit' });
  }

  // Shown once, the first time behind the wheel.
  firstDrive() {
    const c = this.car.state;
    const gate = this.gates.list.find((g) => g.vehicle && g.target === 0 && Math.hypot(g.x - c.position.x, g.z - c.position.z) < 30
      && (g.x - c.position.x) * Math.sin(c.heading) + (g.z - c.position.z) * Math.cos(c.heading) > 0);
    return [
      ...(this.input?.touchRoot ? [] : [{ text: 'W — gaz, S — hamulec, A/D — skręt', left: 4.5 }]),
      ...(gate ? [{ text: 'Brama na wały jest przed tobą — otworzy się sama', left: 4.5, gate }] : []),
      ...(this.input?.touchRoot ? [] : [{ text: 'Tab — mapa', left: 3 }]),
    ];
  }

  // R: the car goes to the nearest road, always. On foot it is fetched to the road next to the player,
  // and a player in deep water or at the edge of the map is brought along.
  // R again within a few seconds: back to the start.
  resetCar() {
    if (this.mode !== 'car' && this.mode !== 'foot') return;
    if (this.time - (this.resetTime ?? -9) < 4) { this.goHome(); return; }
    const c = this.car.state, p = this.player.state, foot = this.mode === 'foot';
    const lost = foot && (this.edge || (p.inWater && waterDepth(this.world, p.position.x, p.position.z, p.position.y) > 0.6));
    const from = foot ? { x: p.position.x, z: p.position.z, heading: p.yaw } : { x: c.position.x, z: c.position.z, heading: c.heading };
    const g = nearestRoad(this.world, this.colliders, from, (this.world.limit ?? 900) - 100, this.car.spec) ?? this.car.lastGood ?? this.home.car;
    this.placeCar(g);
    if (lost) {
      const w = this.player.carPoint(this.player.exitSpot() ?? this.player.stand);
      this.player.reset(w.x, w.z, g.heading);
    }
    this.finishReset(foot ? 'Auto stoi na najbliższej drodze' : 'Auto wróciło na drogę');
    this.resetTime = this.time;
  }

  // Everything back to where the game began.
  goHome() {
    if (this.mode !== 'car' && this.mode !== 'foot') return;
    const home = this.home.car, spec = this.car.spec;
    const y = this.world.heightAt(home.x, home.z);
    const busy = this.colliders.resolveObb({...home}, spec.halfLength, spec.halfWidth, y + .3, y + spec.height).length > 0;
    this.placeCar(busy ? nearestRoad(this.world, this.colliders, home, undefined, spec) ?? this.car.lastGood ?? home : home);
    if (this.mode === 'foot') this.player.reset(this.home.x, this.home.z, this.home.heading);
    this.finishReset('Jesteś z powrotem na starcie');
    this.resetTime = -9;
  }

  placeCar(g) {
    this.stopping = null;
    this.car.reset(g.x, g.z, g.heading ?? 0);
    this.car.lastGood = { x: g.x, z: g.z, heading: g.heading ?? 0 };
    this.car.state.engineOn = this.mode === 'car';
  }

  finishReset(text) {
    if (this.mode === 'car') { this.player.follow(); this.camera.setYaw(this.car.state.heading); }
    this.updateEdge();
    this.snapshot();
    this.notice = { text, until: this.time + 4 };
    this.emit('reset');
  }

  // Pedestrians in the car's path are asked, not too often, to move sideways.
  askPeople(throttle) {
    if (!this.people.length || this.mode !== 'car') return;
    const c = this.car.state;
    const moving = Math.abs(c.speed) > 0.5;
    if (!moving && throttle < 0.1 && !this.horn) return;
    const dir = c.speed < -0.5 || c.gear < 0 ? -1 : 1;
    const fx = Math.sin(c.heading), fz = Math.cos(c.heading);
    const reach = this.horn ? 18 : 3 + Math.abs(c.speed) * 1.3;
    this.people.forEach((person, i) => {
      const dx = person.x - c.position.x, dz = person.z - c.position.z;
      const u = dx * fz - dz * fx, ahead = (dx * fx + dz * fz) * dir - this.car.spec.halfLength;
      if (ahead < -1 || ahead > reach || Math.abs(u) > this.car.spec.halfWidth + (person.r ?? 0.3) + 0.6) return;
      const id = person.id ?? i;
      if (this.time - (this.asked.get(id) ?? -9) < 0.6) return;
      this.asked.set(id, this.time);
      if (!person.dodge && this.time - (this.car.knocked.get(id) ?? -9) < 1) return;
      const side = u < 0 ? -1 : 1;
      this.emit('yield', { id, x: person.x, z: person.z, dx: fz * side, dz: -fx * side, distance: Math.max(0, ahead), speed: c.speed, horn: !!this.horn });
    });
  }

  updateEdge() {
    const body = this.mode === 'foot' ? this.player.state.position : this.car.state.position;
    const limit = this.world.limit ?? 900, margin = Math.max(1, limit - 880) + (this.edge ? 4 : 0);
    const inside = !covers(boxes(this.world, limit), body.x, body.z, margin);
    if (inside === this.edge) return;
    this.edge = inside;
    this.emit('edge', { inside, x: body.x, z: body.z });
  }

  controls() {
    if (this.mode !== 'car') return { handbrake: true };
    const a = this.input.axes();
    // In reverse the pedals swap over, so the throttle input is the brake.
    if (this.stopping) return this.car.gear < 0 ? { throttle: 1, brake: 0, steer: a.steer } : { throttle: 0, brake: 1, steer: a.steer };
    return { throttle: a.throttle, brake: a.brake, steer: a.steer, handbrake: this.input.held('jump') };
  }

  command() {
    if (this.mode !== 'foot') return {};
    const a = this.input.axes(), yaw = this.camera.yaw;
    const fx = Math.sin(yaw), fz = Math.cos(yaw);
    // Right of the view direction is (-cos, sin).
    const jump = this.jumpQueued;
    this.jumpQueued = false;
    return {
      dirX: fx * a.moveY - fz * a.moveX,
      dirZ: fz * a.moveY + fx * a.moveX,
      sprint: this.input.held('sprint'),
      walk: this.walking,
      jump,
    };
  }

  blockers() {
    const p = this.player.state;
    const out = p.seated ? [] : [[p.position.x, p.position.z, 0.35]];
    for (const o of this.people) out.push([o.x, o.z, o.r ?? 0.3]);
    for (const {state, spec} of this.fleet) {
      const fx = Math.sin(state.heading), fz = Math.cos(state.heading), end = spec.halfLength - .87;
      for (const k of [-end, 0, end]) out.push([state.position.x + fx * k, state.position.z + fz * k, spec.halfWidth + .06]);
    }
    return out;
  }

  update(dt) {
    dt = clamp(dt || 0, 0, 0.1);
    this.input.update();
    this.input.touchMode?.(this.mode, this.prompt);
    // the gate hint goes as soon as its gate starts to open
    if (this.mode === 'car' && this.hints?.length && ((this.hints[0].left -= dt) <= 0 || (this.hints[0].gate && this.hints[0].gate.target !== 0))) this.hints.shift();
    this.actions();
    this.accumulator += dt;
    while (this.accumulator >= STEP - 1e-9) {
      this.accumulator -= STEP;
      this.time += STEP;
      this.snapshot();
      this.car.state.engineOn = this.player.state.seated && this.mode !== 'exit' && !this.car.stalled;
      const controls = this.controls();
      this.car.step(STEP, controls);
      this.askPeople(controls.throttle ?? 0);
      if (this.player.state.seated && !this.player.seq) this.player.follow();
      else this.player.step(STEP, this.command());
      this.gates.update(STEP, this.blockers());
      this.updateMode();
      this.updateEdge();
      this.dispatch();
    }
    this.publish(clamp(this.accumulator / STEP, 0, 1));
    this.updateSignals();
    this.camera.update(dt, this.mode, { player: this.player, car: this.car }, this.input);
    this.input.endFrame();
  }

  updateMode() {
    const p = this.player.state;
    const mode = p.action ?? (p.seated ? 'car' : 'foot');
    if (mode === this.mode) return;
    this.mode = mode;
    this.emit('mode', { mode });
    if (mode === 'car') { this.emit('engine', { running: true }); this.hints ??= this.firstDrive(); }
    if (mode === 'exit') { this.emit('engine', { running: false }); this.indicator = 0; this.car.gear = 1; }
  }

  dispatch() {
    for (const e of this.player.events.splice(0)) {
      if (e.type === 'step' || e.type === 'jump' || e.type === 'land' || e.type === 'door') this.emit(e.type, e);
    }
    for (const e of this.gates.events.splice(0)) this.emit('gate', e);
    for (const e of this.car.events.splice(0)) this.emit(e.type, e);
    for (const i of this.car.state.impacts) {
      if (i.time <= this.impactTime) continue;
      this.impactTime = i.time;
      this.camera.impact(i.speed);
      this.emit('impact', i);
    }
  }

  updateSignals() {
    const c = this.car.state;
    const horn = this.mode === 'car' && this.input.held('horn');
    if (horn !== this.horn) { this.horn = horn; this.emit('horn', { on: horn }); }
    // Indicators cancel after the turn is finished.
    if (this.indicator) {
      const turned = -c.steer * this.indicator < -0.12;
      if (turned) this.indicatorArmed = true;
      else if (this.indicatorArmed && Math.abs(c.steer) < 0.03) { this.indicator = 0; this.indicatorArmed = false; }
    }
    const blinkOn = this.indicator !== 0 && Math.floor(this.time * 2.8) % 2 === 0;
    c.lights = {
      head: this.lights,
      brake: this.mode === 'car' && (c.brake > 0.05 || c.handbrake),
      reverse: this.mode === 'car' && c.gear < 0,
      blinkL: blinkOn && this.indicator < 0,
      blinkR: blinkOn && this.indicator > 0,
    };
    // Steering wheel turns about its own column; doorAngle drives door_FL (0..1).
    c.steeringWheel = c.steer * 13;
    c.doorAngle = this.player.state.doorAngle;
  }

  get audioState() {
    const c = this.car.state, p = this.player.state, cam = this.camera;
    const wheels = c.wheels.map((w) => ({ contact: w.contact, slip: w.slip, surface: w.surface, surfaceName: SURFACE_NAMES[w.surface], compression: w.compression }));
    return {
      mode: this.mode,
      view: cam.view,
      engine: { running: c.engineOn, rpm: c.rpm, throttle: c.throttle, load: c.load, gear: c.gear, shifting: c.shifting },
      speed: c.speed,
      slip: c.slip,
      surface: c.surface,
      surfaceName: SURFACE_NAMES[c.surface],
      wheels,
      water: c.water,
      brake: c.brake,
      handbrake: this.mode === 'car' && c.handbrake,
      horn: this.horn,
      indicator: this.indicator,
      blinkOn: !!(c.lights?.blinkL || c.lights?.blinkR),
      car: { position: c.render.position, velocity: c.velocity },
      player: { position: p.render.position, speed: p.speed, surface: p.surface, inWater: p.inWater, swimming: p.swimming, grounded: p.grounded },
      listener: { ...cam.position, yaw: wrapAngle(Math.atan2(cam.target.x - cam.position.x, cam.target.z - cam.position.z)) },
    };
  }
}

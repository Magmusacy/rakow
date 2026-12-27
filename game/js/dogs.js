// The two dogs of Podole 10: the big one asleep by the kennel, the small ginger one by the bins.
// Model: assets/dogs.glb (blender/dogs.py). Behaviour and poses: gameplay/dog_brain.js, dog_anim.js, dog_pose.js.
import * as THREE from 'three/webgpu';
import {DogRig} from './dog_rig.js';
import {DogBrain} from './gameplay/dog_brain.js';

// world/podole10_spots.json: x east, n north, h up, yaw = compass direction the place faces (0 north, clockwise)
const FALLBACK = {kennel: {x: 22.7, n: -37.5, yaw: 295}, bins: {x: 10, n: -24.3, yaw: 80}};
// how each dog lies relative to the way its place faces: curled along the kennel, rump away from the house;
// by the bins turned a little aside, so that the head looks back to the paving
const DOGS = [['big', 'dog_big', 'kennel', -70], ['small', 'dog_small', 'bins', -40]];
const FAR = 60, FUR = 24, SHADOW = 26;
// the yard's paving, grass and soil are laid a few centimetres over the ground the height probe knows
const LIFT = .033;

export async function makeDogs({world, game, gl, A, W, camera}) {
  const spots = await fetch(W + 'podole10_spots.json').then(r => r.ok ? r.json() : null).catch(() => null);
  const gltf = await gl.loadAsync(A + 'dogs.glb'), G = game.game, C = world.colliders;
  const surface = (x, z, ref) => { const h = world.walkAt ? world.walkAt(x, z, ref) : world.heightAt(x, z, ref); return Number.isFinite(h) ? h : world.heightAt(x, z, ref); };
  const push = (x, z, r, y) => C ? C.resolveCircle(x, z, r, y + .08, y + .6) : {x, z, hit: false};

  const list = DOGS.map(([kind, node, spot, turn], i) => {
    const s = spots?.[spot] ?? FALLBACK[spot], rig = new DogRig(gltf, node);
    // the small dog rests on the lawn with its front paws by the kerb
    const face = s.yaw * Math.PI / 180, fwd = kind === 'small' ? .035 : 1.16, x = s.x + Math.sin(face) * fwd, z = -(s.n + Math.cos(face) * fwd), yaw = Math.PI - (s.yaw + turn) * Math.PI / 180;
    const brain = new DogBrain(kind, rig.sk, {x, z, yaw}, 40 + i * 71);
    const y = surface(x, z, (s.h ?? world.heightAt(x, z)) + .5);
    world.scene.add(rig.root); rig.root.rotation.order = 'YXZ';
    return {kind, rig, brain, y, pitch: 0, acc: 0, shadow: true, posed: false, frame: i};
  });

  // the walking player steps around the dogs; from the car they jump away by themselves (dog_brain.js)
  const setPeople = G.setPeople.bind(G), circles = () => list.flatMap(d => d.brain.circles().map((c, i) => ({...c, dodge: true, id: 'dog-' + d.kind + i})));
  G.setPeople = people => setPeople(people.filter(p => !String(p.id).startsWith('dog-')).concat(circles()));

  // The target follows the skull while the dog tilts its head.
  G.petTarget = () => {
    const {position: p, grounded, swimming} = G.player.state;
    if (!game.loco || !grounded || swimming) return;
    if (game.loco.pet) return {prompt: '', use() {}};
    for (const d of list) {
      const b = d.brain;
      if (!d.posed || b.task === 'flee' || Math.abs(d.y - p.y) > .55 || Math.hypot(b.x - p.x, b.z - p.z) > 2) continue;
      const h = d.rig.joint('head'), dx = h.x - p.x, dz = h.z - p.z;
      const dist = Math.hypot(dx, dz);
      if (dist > 1.02 || C.raycast(p.x, p.y + .5, p.z, dx, 0, dz, dist) < dist - .05) continue;
      return {prompt: 'E — pogłaszcz psa', use() {
        G.player.state.yaw = Math.atan2(dx, dz);
        game.loco.pet = {dog: d, t: 0, point() {
          const head = d.rig.joint('head');
          head.y += d.kind === 'small' ? .125 : .16;
          return head;
        }};
      }};
    }
  };

  const frustum = new THREE.Frustum(), M = new THREE.Matrix4(), ball = new THREE.Sphere(), car = {x: 0, z: 0, vx: 0, vz: 0}, last = {x: null, z: 0};
  const env = d => ({
    player: null, car: null,
    free: (x, z, r) => !push(x, z, r, d.y).hit,
    push: (x, z, r) => push(x, z, r, d.y),
  });
  for (const d of list) d.env = env(d);

  // A car put down on top of a dog (reset, fetched home) finds the dog already beside it.
  const clearOfCar = (d, state) => {
    const p = state.position, h = state.heading, fx = Math.sin(h), fz = Math.cos(h), dx = d.brain.x - p.x, dz = d.brain.z - p.z;
    const along = dx * fx + dz * fz, side = dx * fz - dz * fx, hw = G.car.spec.halfWidth + .2, hl = G.car.spec.halfLength + .2;
    if (Math.abs(along) > hl || Math.abs(side) > hw) return;
    const k = (side >= 0 ? 1 : -1) * (hw + d.brain.spec.radius) - side;
    d.brain.x += fz * k; d.brain.z -= fx * k; d.brain.gait.stop();
  };

  const place = (d, dt) => {
    const b = d.brain, ref = d.y + .5, s = Math.sin(b.yaw), c = Math.cos(b.yaw), reach = b.spec.half + .1;
    const y = surface(b.x, b.z, ref), front = surface(b.x + s * reach, b.z + c * reach, ref), back = surface(b.x - s * reach, b.z - c * reach, ref);
    const k = d.posed ? Math.min(1, dt * 12) : 1;
    d.y += (y - d.y) * k;
    d.pitch += (THREE.MathUtils.clamp(-Math.atan2(front - back, reach * 2), -.3, .3) - d.pitch) * k;
    d.rig.root.position.set(b.x, d.y + LIFT + (d.kind === 'small' ? .018 : 0) + (b.hop || 0), b.z); d.rig.root.rotation.set(d.pitch + (d.dig || 0), b.yaw, 0); /* dig: kopanie, nos przy ziemi (grill_scene.js) */ d.rig.root.updateMatrixWorld(true);
  };

  const update = dt => {
    dt = Math.min(Math.max(dt, 0), .1);
    frustum.setFromProjectionMatrix(M.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem);
    const c = G.car.state, cp = c.position, onFoot = G.mode === 'foot', pp = G.player.state.position;
    if (last.x !== null && dt > 0) {
      const jump = Math.hypot(cp.x - last.x, cp.z - last.z);
      const k = Math.min(1, dt * 10);
      if (jump > 2) { car.vx = car.vz = 0; } else { car.vx += ((cp.x - last.x) / dt - car.vx) * k; car.vz += ((cp.z - last.z) / dt - car.vz) * k; }
    }
    last.x = car.x = cp.x; last.z = car.z = cp.z;
    for (const d of list) {
      const b = d.brain, e = d.env;
      e.pet = onFoot && game.loco?.pet?.dog === d;
      e.car = car; e.player = {x: pp.x, z: pp.z, y: pp.y + 1.55 - d.y, onFoot};
      const far = Math.hypot(camera.position.x - b.x, camera.position.z - b.z);
      clearOfCar(d, c);
      d.acc += dt;
      // out of sight of anyone the dog only thinks, and seldom
      ball.center.set(b.x, d.y + .4, b.z); ball.radius = 1.2;
      const seen = far < FAR && (far < 6 || frustum.intersectsSphere(ball));
      d.rig.root.visible = far < FAR;
      const every = seen ? (far < 22 ? 1 : 3) : far < FAR ? 6 : 12;
      if (++d.frame % every && d.posed) continue;
      let left = Math.min(d.acc, .4), pose = null; d.acc = 0;
      do { const step = Math.min(left, .05); pose = b.update(step, e); left -= step; } while (left > 1e-4);
      for (const ev of b.events.splice(0)) if (ev === 'bark') game.snd?.play('dog', {position: [b.x, d.y + .4, b.z], gain: .8, rate: 1.12});
      if (!seen && d.posed) continue;
      place(d, every * dt);
      d.rig.apply(pose); d.posed = true;
      for (const m of d.rig.fur) m.visible = far < FUR;
      const shadow = far < SHADOW; if (shadow !== d.shadow) { d.shadow = shadow; for (const m of d.rig.meshes) m.castShadow = shadow && m.material.name !== 'dog_fur'; }
    }
  };
  update(0);
  for (const d of list) game.movers.push(d.rig.root);
  return world.dogs = {list, update, spots: spots ? 'plik' : 'zapas'};
}

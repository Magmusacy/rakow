// Pojazdy z Podola. Pozycje i kolory pochodzą z tego samego pliku co parkingi.
import * as THREE from 'three/webgpu';
import {wheelGrip, doorHandle} from './locomotion.js';

export const inYard = e => (e.k === 'estate' || e.k === 'van') && e.x > 3 && e.x < 23 && e.n < -23 && e.n > -46;

// Znajdź obrys postojowy przed zbudowaniem indeksu kolizji.
export function markYardCars(list, cars) {
  for (const e of cars) {
    const poly = list.find(({p}) => p?.length === 4 &&
      Math.abs(p[0][0] + p[2][0] - 2*e.x) < .04 && Math.abs(p[0][1] + p[2][1] - 2*e.n) < .04);
    if (poly) poly.id = 'yard:' + e.k;
  }
}

export function yardVehicle(scene, game, model, e, templates, steering, shadow) {
  const root = new THREE.Group(), van = e.k === 'van';
  const node = suffix => model.getObjectByName(e.k + suffix);
  const door = node('_door'), wheels = ['_FL','_FR','_RL','_RR'].map(node);
  root.add(node(''), door, ...wheels);
  const mats = {...templates};
  for (const k of ['body','lamp_r']) mats[k] = templates[k].clone();
  mats.body.color.setRGB(...e.c);
  mats.glass_dark = templates.glass_dark.clone();
  mats.glass_dark.opacity = .44;
  const rest = wheels.map(w => w.position.y);
  root.traverse(m => {
    if (!m.isMesh) return;
    const k = m.material.name.split('.')[0];
    if (['headlight','reverse','left_signal','right_signal'].includes(k)) mats[k] ??= m.material.clone();
    m.material = mats[k] || m.material;
    m.receiveShadow = true;
    m.castShadow = k !== 'glass_dark';
  });
  const sw = steering?.clone();
  if (sw) {
    sw.traverse(m => { if (m.material?.name === 'car_chrome') m.visible = false; });
    root.add(sw);
    sw.position.set(.37, van ? 1.13 : .93, van ? 1.47 : .48);
  }
  if (shadow) {
    const patch = shadow.clone();
    if (van) patch.scale.set(1.13, 1, 1.17);
    root.add(patch);
  }
  scene.add(root);
  const grip = sw && wheelGrip(sw, root), handle = doorHandle(door, root);
  const sim = game.addVehicle(e.k, {x: e.x, z: -e.n, heading: e.yaw});
  function update() {
    const c = sim.state, l = c.lights || {};
    root.position.copy(c.render.position);
    root.quaternion.copy(c.render.quaternion);
    door.rotation.y = -(c.doorAngle || 0) * 1.05;
    wheels.forEach((w, i) => {
      const t = c.wheels[i];
      w.position.y = rest[i] + t.offsetY;
      w.rotation.set(t.spin, t.steer, 0, 'YXZ');
    });
    if (sw) sw.quaternion.copy(steering.userData.q).multiply(turn.setFromAxisAngle(axis, -(c.steeringWheel || 0)));
    mats.headlight.emissive.setHex(l.head ? 0xffefcc : 0);
    mats.left_signal.emissive.setHex(l.blinkL ? 0xff9500 : 0);
    mats.right_signal.emissive.setHex(l.blinkR ? 0xff9500 : 0);
    mats.reverse.emissive.setHex(l.reverse ? 0xf9fcff : 0);
    mats.lamp_r.emissive.setHex(l.brake ? 0xff1305 : l.head ? 0x7f0802 : 0);
  }
  const axis = new THREE.Vector3(0,0,1), turn = new THREE.Quaternion();
  update();
  return {root, grip, door, handle, update};
}

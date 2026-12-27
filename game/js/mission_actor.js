// Aktorzy misji: postać z gestami (IK rąk), dłonie, kontakt wzrokowy, mruganie i ruch ust.
// Wszystko nakładane po animacji z klipu (locomotor co klatkę przywraca surową pozę).
import * as THREE from 'three/webgpu';

const V = () => new THREE.Vector3(), Q = () => new THREE.Quaternion();
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const ease = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };
const FINGERS = ['thumb', 'index', 'middle', 'ring', 'pinky'];
const _q = Q(), _q2 = Q(), _a = V(), _b = V(), _c = V(), _m = new THREE.Matrix4(), _m2 = new THREE.Matrix4();

export function rotateWorld(bone, q) {
  bone.parent.getWorldQuaternion(_q2);
  bone.quaternion.premultiply(_q.copy(_q2).invert().multiply(q).multiply(_q2));
  bone.updateWorldMatrix(false, true);
}
const basis = (x, y, m) => { const a = _a.copy(x).normalize(), b = _b.copy(y).addScaledVector(a, -y.dot(a)).normalize(); return m.makeBasis(a, b, _c.crossVectors(a, b)); };

export class Actor {
  // character: {root, mix, act, man} z extras.js; loco: Locomotor z rękami; gltf: oryginał (poza spoczynkowa)
  constructor(character, loco, gltf) {
    this.c = character; this.loco = loco; this.root = character.root;
    const bone = n => this.root.getObjectByName(n);
    this.head = bone('head'); this.neck = bone('neck_01'); this.chest = bone('spine_03'); this.pelvis = bone('pelvis');
    gltf.scene.updateMatrixWorld(true);
    const bind = gltf.scene.getObjectByName('head').getWorldQuaternion(Q()).invert();
    this.headFwd = V().set(0, 0, 1).applyQuaternion(bind); this.headUp = V().set(0, 1, 0).applyQuaternion(bind);
    // uchwyt: palce zgięte jak na kierownicy (pierwsza klatka drive_idle), płaska dłoń: poza spoczynkowa
    const grip = gltf.animations.find(a => /drive_idle$/.test(a.name));
    this.hands = ['l', 'r'].map((s, i) => {
      const hand = bone('hand_' + s), fingers = bone('middle_01_' + s).position.clone(), across = bone('index_01_' + s).position.clone().sub(bone('pinky_01_' + s).position);
      const normal = i ? across.clone().cross(fingers) : fingers.clone().cross(across);
      const joints = [];
      for (const f of FINGERS) for (let k = 1; k <= 3; k++) {
        const name = `${f}_0${k}_${s}`, b = bone(name), rest = gltf.scene.getObjectByName(name);
        if (!b || !rest) continue;
        const tr = grip?.tracks.find(t => t.name === name + '.quaternion');
        joints.push({b, flat: rest.quaternion.clone(), curl: tr ? Q().fromArray(tr.values, 0) : null});
      }
      return {hand, fingers: fingers.normalize(), normal: normal.normalize(), middle: bone('middle_01_' + s), joints, side: i ? -1 : 1};
    });
    this.face = null;
  }

  yawDir(out = V()) { const y = this.root.rotation.y; return out.set(Math.sin(y), 0, Math.cos(y)); }
  headPos(out = V()) { return this.head.getWorldPosition(out); }
  // długość dłoni od nadgarstka do nasady środkowego palca (m)
  palm(i) { const h = this.hands[i]; h.hand.getWorldPosition(_a); return h.middle.getWorldPosition(_b).distanceTo(_a); }

  // Ramię i: nadgarstek do `wrist` z wagą w. frame: {fingers, normal} (świat) ustawia dłoń.
  arm(i, wrist, w, frame, bend) {
    if (w <= .001) return;
    const a = this.loco.arms[i], h = this.hands[i];
    a.chain.a.updateWorldMatrix(true, true); a.chain.read();
    const right = V().set(-1, 0, 0).applyQuaternion(this.root.quaternion);
    bend ??= V().set(0, -1, 0).addScaledVector(right, i ? .55 : -.55).addScaledVector(this.yawDir(), -.35);
    const k = ease(w);
    a.chain.solve(a.chain.C.clone().lerp(wrist, k), bend, .985);
    if (!frame) return;
    a.chain.c.updateWorldMatrix(true, false);
    basis(h.fingers, h.normal, _m); basis(frame.fingers, frame.normal, _m2);
    const world = Q().setFromRotationMatrix(_m2.multiply(_m.transpose()));
    h.hand.parent.getWorldQuaternion(_q2);
    h.hand.quaternion.slerp(_q2.invert().multiply(world), k);
    h.hand.updateWorldMatrix(false, true);
  }

  fingers(i, kind, w) {
    if (w <= .001) return;
    for (const j of this.hands[i].joints) if (j[kind]) j.b.quaternion.slerp(j[kind], Math.min(1, w));
  }

  // Głowa (z szyją) w stronę punktu; kąt ograniczony.
  lookAt(point, w) {
    if (w <= .001 || !this.head) return;
    for (const [bone, share] of [[this.neck, .4], [this.head, 1]]) {
      this.head.updateWorldMatrix(true, false);
      const fwd = this.headFwd.clone().applyQuaternion(this.head.getWorldQuaternion(_q)), want = point.clone().sub(this.headPos()).normalize();
      const angle = fwd.angleTo(want);
      if (angle < 1e-3) return;
      const k = Math.min(1, .85 / angle) * share * w;
      rotateWorld(bone, Q().identity().slerp(Q().setFromUnitVectors(fwd, want), k));
    }
  }

  nod(amount) { if (!this.head) return; const right = V().set(1, 0, 0).applyQuaternion(this.root.quaternion); rotateWorld(this.head, Q().setFromAxisAngle(right, amount)); }

  // ---------- twarz: morfy „mrugnięcie” i „usta” liczone z siatki (modele nie mają kości żuchwy)
  buildFace() {
    // updateMatrixWorld (a nie updateWorldMatrix): SkinnedMesh odświeża przy nim bindMatrixInverse
    this.root.updateMatrixWorld(true);
    const meshes = []; this.root.traverse(o => { if (o.isSkinnedMesh && /_(skin|lashes|eyes)$/.test(o.material.name)) meshes.push(o); });
    const skin = meshes.filter(m => /_skin$/.test(m.material.name)), eyes = meshes.find(m => /_eyes$/.test(m.material.name));
    if (!skin.length || !eyes) return;
    for (const m of meshes) m.skeleton.update();
    const hq = this.head.getWorldQuaternion(Q()), origin = this.headPos(), fwd = this.headFwd.clone().applyQuaternion(hq), up = this.headUp.clone().applyQuaternion(hq), lat = up.clone().cross(fwd).normalize();
    const world = (m, i, p, out) => { out.copy(p); m.applyBoneTransform(i, out); return out.applyMatrix4(m.matrixWorld); };
    const face = (m, i) => { const d = world(m, i, _a.fromBufferAttribute(m.geometry.attributes.position, i).clone(), V()).sub(origin); return {x: d.dot(lat), y: d.dot(up), z: d.dot(fwd)}; };
    const sides = [[], []];
    for (let i = 0; i < eyes.geometry.attributes.position.count; i++) { const p = face(eyes, i); sides[p.x > 0 ? 0 : 1].push(p); }
    if (!sides[0].length || !sides[1].length) return;
    const eye = sides.map(s => ({x: s.reduce((a, p) => a + p.x, 0) / s.length, y: s.reduce((a, p) => a + p.y, 0) / s.length, z: Math.max(...s.map(p => p.z))}));
    const eyeY = (eye[0].y + eye[1].y) / 2, eyeZ = (eye[0].z + eye[1].z) / 2;
    // czubek nosa: najdalej wysunięty punkt pod oczami
    let nose = {y: eyeY - .035, z: -1};
    for (const m of skin) for (let i = 0; i < m.geometry.attributes.position.count; i++) { const p = face(m, i); if (Math.abs(p.x) < .012 && p.y < eyeY - .015 && p.y > eyeY - .06 && p.z > nose.z) nose = p; }
    // linia ust: wgłębienie profilu między wargami (najdalej wysunięte punkty co 2 mm w osi twarzy)
    const prof = [];
    for (const m of skin) for (let i = 0; i < m.geometry.attributes.position.count; i++) { const p = face(m, i), k = Math.floor((nose.y - p.y) / .002); if (Math.abs(p.x) < .007 && k >= 6 && k < 24 && p.z > nose.z - .05) prof[k] = Math.max(prof[k] ?? -1, p.z); }
    let mouthY = nose.y - .033, mouthZ = nose.z - .019, deep = .0004;
    for (let k = 15; k < 21; k++) { /* wyżej jest rynienka pod nosem */ if (prof[k] === undefined) continue; const near = (a, b) => Math.max(-1, ...prof.slice(a, b).filter(z => z !== undefined)); const d = Math.min(near(Math.max(6, k - 5), k), near(k + 1, k + 6)) - prof[k]; if (d > deep) { deep = d; mouthY = nose.y - (k + .5) * .002; mouthZ = Math.min(near(Math.max(6, k - 5), k), near(k + 1, k + 6)); } }
    for (const m of meshes) {
      if (m === eyes) continue;
      const g = m.geometry = m.geometry.clone(), pos = g.attributes.position, n = pos.count, blink = new Float32Array(n * 3), talk = new Float32Array(n * 3), isSkin = /_skin$/.test(m.material.name);
      let touched = 0;
      for (let i = 0; i < n; i++) {
        const p = face(m, i);
        if (p.z < eyeZ - .065) continue;
        let db = null, dt = null;
        for (const e of eye) {
          const ux = Math.abs(p.x - e.x) / .020, dy = p.y - e.y;
          if (ux < 1 && dy > 0 && dy < .014 && p.z > e.z - .012) {
            const w = (1 - ux ** 4) * (dy < .009 ? 1 : (.014 - dy) / .005);
            db = up.clone().multiplyScalar(-(dy + .0025) * w).addScaledVector(fwd, Math.max(0, e.z + .0015 - p.z) * w);
          }
        }
        const below = mouthY - p.y;
        if (isSkin && below > 0 && below < .06 && Math.abs(p.x) < .045 && p.z > mouthZ - .045) {
          const w = (1 - (p.x / .045) ** 2) * (below < .028 ? Math.min(1, below / .006) : Math.max(0, (.05 - below) / .022));
          dt = up.clone().multiplyScalar(-.007 * w).addScaledVector(fwd, -.0015 * w);
        }
        if (!db && !dt) continue;
        touched++;
        const base = _a.fromBufferAttribute(pos, i).clone(), w0 = world(m, i, base, V());
        const J = new THREE.Matrix3(), col = [0, 1, 2].map(k => world(m, i, base.clone().setComponent(k, base.getComponent(k) + 1), V()).sub(w0));
        J.set(col[0].x, col[1].x, col[2].x, col[0].y, col[1].y, col[2].y, col[0].z, col[1].z, col[2].z).invert();
        if (db) db.applyMatrix3(J).toArray(blink, i * 3);
        if (dt) dt.applyMatrix3(J).toArray(talk, i * 3);
      }
      if (!touched) continue;
      g.morphAttributes.position = [new THREE.Float32BufferAttribute(blink, 3), new THREE.Float32BufferAttribute(talk, 3)];
      g.morphTargetsRelative = true;
      m.updateMorphTargets();
      (this.face ??= []).push(m);
    }
    // ciemny otwór ust tuż na linii warg (skóra się nie rozrywa), rośnie razem z otwarciem
    const at = origin.clone().addScaledVector(up, mouthY - .0015).addScaledVector(fwd, mouthZ - .0022);
    const dark = new THREE.Mesh(new THREE.SphereGeometry(1, 10, 6), new THREE.MeshStandardNodeMaterial({color: 0x2a0d0b, roughness: 1})); // Standard: dino.light ustawia emissive
    const s = this.head.getWorldScale(V()).x;
    this.head.add(dark); dark.position.copy(this.head.worldToLocal(at.clone()));
    dark.quaternion.copy(hq.clone().invert().multiply(Q().setFromRotationMatrix(new THREE.Matrix4().makeBasis(lat, up, fwd))));
    dark.visible = false; dark.userData.s = 1 / s;
    this.mouth = dark; this.open = 0; this.blinkT = 1 + Math.random() * 3; this.lids = 0;
  }

  // open: 0..1 z obwiedni głosu
  animateFace(dt, open) {
    if (!this.face) return;
    this.open += (open - this.open) * (1 - Math.exp(-dt * 28));
    this.blinkT -= dt;
    if (this.blinkT < -.16) this.blinkT = 1.6 + Math.random() * 3.4;
    this.lids = this.blinkT < 0 ? Math.sin(Math.PI * clamp(-this.blinkT / .16, 0, 1)) : 0;
    for (const m of this.face) { m.morphTargetInfluences[0] = this.lids; m.morphTargetInfluences[1] = this.open; }
    const d = this.mouth, k = d.userData.s;
    d.visible = this.open > .12;
    d.scale.set((.0105 + .003 * this.open) * k, (.0004 + .0042 * this.open) * k, .0032 * k);
  }
}

export {ease, clamp};

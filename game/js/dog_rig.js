// three.js side of one dog: the skinned meshes from assets/dogs.glb, their materials, and poses written into the bones.
import * as THREE from 'three/webgpu';
import {attribute, faceDirection, normalView, texture, uv, vec4} from 'three/tsl';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import {makeSkeleton, restOnGround} from './gameplay/dog_pose.js';

const materials = new Map();
function material(m) {
  if (materials.has(m.name)) return materials.get(m.name);
  let n;
  if (m.name.endsWith('_body')) { n = new THREE.MeshStandardNodeMaterial({roughness: .82, metalness: 0}); n.map = m.map; n.envMapIntensity = .8; }
  else if (m.name === 'dog_fur') {
    n = new THREE.MeshStandardNodeMaterial({roughness: .8, metalness: 0, side: THREE.DoubleSide, alphaTest: .42});
    m.map.anisotropy = 4;
    const t = texture(m.map, uv()); n.colorNode = vec4(t.rgb.mul(attribute('color').rgb).mul(1.08), t.a);
    // hair is lit like the skin it grows from, from whichever side it is seen
    n.normalNode = normalView.mul(faceDirection);
  } else n = new THREE.MeshStandardNodeMaterial({roughness: m.name === 'dog_gloss' ? .24 : .8, metalness: 0, vertexColors: true, side: THREE.DoubleSide});
  n.name = m.name; materials.set(m.name, n); return n;
}

export class DogRig {
  constructor(gltf, name) {
    // the file holds both dogs side by side; clone the whole thing and keep one, so that skeletons stay bound
    const scene = SkeletonUtils.clone(gltf.scene); this.root = new THREE.Group(); this.root.name = name;
    const node = scene.getObjectByName(name); if (!node) throw new Error('brak psa ' + name);
    this.root.add(node); this.root.updateMatrixWorld(true);
    this.bones = []; const rest = {}, v = new THREE.Vector3();
    node.traverse(o => { if (!o.isBone) return; const key = o.name.replace(/_\d+$/, ''); o.getWorldPosition(v); rest[key] = {x: v.x, y: v.y, z: v.z}; this.bones.push({o, key, rest: o.getWorldQuaternion(new THREE.Quaternion()), world: new THREE.Quaternion()}); });
    this.byObject = new Map(this.bones.map(b => [b.o, b]));
    this.sk = makeSkeleton(rest);
    this.meshes = []; this.fur = [];
    node.traverse(o => { if (!o.isMesh) return; o.material = material(o.material); o.castShadow = o.material.name !== 'dog_fur'; o.receiveShadow = true; this.meshes.push(o); if (o.material.name === 'dog_fur') this.fur.push(o); });
    this.baseQuat = node.getWorldQuaternion(new THREE.Quaternion()); this.node = node;
    for (const m of this.meshes) { m.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, rest.hips.y, 0), rest.hips.y * 3.2); m.frustumCulled = true; }
  }
  apply(pose) {
    const s = restOnGround(this.sk, pose), q = new THREE.Quaternion();
    for (const b of this.bones) {
      const d = s.q[b.key]; if (!d) continue;
      b.world.set(d.x, d.y, d.z, d.w).multiply(b.rest);
      const parent = this.byObject.get(b.o.parent);
      b.o.quaternion.copy(q.copy(parent ? parent.world : this.baseQuat).invert().multiply(b.world));
      if (b.key === 'hips') { const p = b.o.parent; p.updateWorldMatrix(true, false); const local = new THREE.Vector3(s.x.hips.x, s.x.hips.y, s.x.hips.z).applyMatrix4(this.root.matrixWorld); b.o.position.copy(p.worldToLocal(local)); }
      // breathing: the rib cage swells, what grows out of it does not
      if (b.key === 'spine2') b.o.scale.setScalar(1 + pose.puff);
      else if (b.key === 'neck1' || b.key === 'scapL' || b.key === 'scapR') b.o.scale.setScalar(1 / (1 + pose.puff));
    }
    this.solved = s;
  }
  // world position of a joint of the last pose
  joint(name, out = new THREE.Vector3()) { const p = this.solved.x[name]; return out.set(p.x, p.y, p.z).applyMatrix4(this.root.matrixWorld); }
}

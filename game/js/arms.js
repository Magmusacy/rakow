// Ręce kierowcy w widoku z kabiny: te same siatki i ten sam szkielet co gracz, obcięte do rąk od barków po palce,
// więc ani głowa, ani tułów nie wchodzą w kamerę.
import * as THREE from 'three/webgpu';

const ARM = /^(upperarm|lowerarm|hand|thumb|index|middle|ring|pinky)/;

export function driverArms(character) {
  const body = [];
  (character.l0 || character.root).traverse(o => { if (o.isSkinnedMesh) body.push(o); });
  const arms = body.map(src => {
    const g = src.geometry, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, n = g.attributes.position.count;
    const arm = src.skeleton.bones.map(b => ARM.test(b.name)), keep = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      let w = 0;
      for (let k = 0; k < 4; k++) if (arm[si.getComponent(i, k)]) w += sw.getComponent(i, k);
      keep[i] = w > .5 ? 1 : 0;
    }
    const ix = g.index ? g.index.array : Array.from({length: n}, (_, i) => i), out = [];
    for (let i = 0; i < ix.length; i += 3) if (keep[ix[i]] && keep[ix[i + 1]] && keep[ix[i + 2]]) out.push(ix[i], ix[i + 1], ix[i + 2]);
    if (!out.length) return null;
    const cut = new THREE.BufferGeometry();
    for (const name in g.attributes) cut.setAttribute(name, g.attributes[name]);
    cut.setIndex(out);
    const mesh = new THREE.SkinnedMesh(cut, src.material);
    mesh.name = 'driver_arms'; mesh.frustumCulled = false; mesh.receiveShadow = true; mesh.visible = false;
    mesh.position.copy(src.position); mesh.quaternion.copy(src.quaternion); mesh.scale.copy(src.scale);
    mesh.bind(src.skeleton, src.bindMatrix);
    src.parent.add(mesh);
    return mesh;
  }).filter(Boolean);
  let only = false;
  return {
    // hidden: kamera chowa gracza; inCabin: siedzi za kierownicą i patrzy z kabiny
    update(hidden, inCabin) {
      const on = hidden && inCabin && arms.length > 0;
      character.root.visible = !hidden || on;
      if (on === only) return;
      only = on;
      for (const m of body) m.visible = !on;
      for (const m of arms) m.visible = on;
    },
  };
}

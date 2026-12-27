// Obszar północny: rondo DW756/DW764, Orlen, Kraztrans (dane z tools/north_build.py i blender/north_sites.py).
import * as THREE from 'three/webgpu';
import {Grass} from './veg.js';
import {setupSites} from './north_sites.js';

const FAR = 750; // powyżej tej odległości drobna geometria obszaru nie jest rysowana

export async function setupNorth({scene, terrain, world, mats, gl, A, W, q, colliders, drawRoads, optional}) {
  const meta = terrain.north?.meta; if (!meta) return null;
  const json = async f => (await fetch(W + 'north/' + f)).json();
  const [map, own] = await Promise.all([json('map.json'), json('colliders.json')]);
  world.map.roads = [...world.map.roads, ...map.roads];
  world.map.buildings = [...(world.map.buildings ?? []), ...map.buildings];
  // granice jazdy: prostokąty [x0, n0, x1, n1] -> układ three
  world.extra = meta.play.map(([x0, n0, x1, n1]) => [x0, -n1, x1, -n0]);
  // stare pnie drzew, które weszłyby w nowe drogi, znikają razem z drzewami (veg.js)
  const [x0, n0, x1, n1] = meta.rect, inPoly = (p, x, n) => p.reduce((c, a, i) => { const b = p[(i + 1) % p.length]; return (a[1] > n) !== (b[1] > n) && x < a[0] + (n - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) ? !c : c; }, false);
  const gone = c => c.t === 'cyl' && ((c.c[0] >= x0 && c.c[0] <= x1 && c.c[1] >= n0 && c.c[1] <= n1) || (c.c[0] > x0 && c.c[1] > 860 && meta.clearOld.some(p => inPoly(p, c.c[0], c.c[1]))));
  const merged = [...colliders.filter(c => !gone(c)), ...own];

  const group = new THREE.Group(); scene.add(group);
  const grass = new Grass(terrain.north, q); group.add(grass.group);
  const add = async (url, then) => { const g = await gl.loadAsync(url); g.scene.traverse(m => { m.matrixAutoUpdate = false; m.updateMatrix(); }); then(g.scene); g.scene.updateMatrixWorld(true); group.add(g.scene); return g.scene; };
  const [roadsRoot, , sitesRoot] = await Promise.all([
    optional('północ: drogi', () => add(W + 'north/roads.glb', drawRoads)),
    optional('północ: barierki', () => add(W + 'north/structures.glb', s => mats.apply(s))),
    optional('północ: obiekty', () => add(A + 'north_sites.glb', s => mats.apply(s))),
  ]);
  const sites = sitesRoot && setupSites(sitesRoot, world, roadsRoot);
  const centre = new THREE.Vector3((x0 + x1) / 2, 0, -(n0 + n1) / 2), hx = (x1 - x0) / 2, hz = (n1 - n0) / 2;
  return {
    colliders: merged, group,
    update(p, body, push, camera) {
      group.visible = Math.hypot(Math.max(Math.abs(p.x - centre.x) - hx, 0), Math.max(Math.abs(p.z - centre.z) - hz, 0)) < FAR;
      if (group.visible) { grass.update(p, body, push, camera); sites?.update(camera); }
    },
  };
}

// Przy spojrzeniu z ronda w stronę Rakowa kamera obejmuje prawie całą wieś.
// Dla nieruchomych siatek liczymy odległość od najbliższej ściany ich obrysu.
export function villageVisibility(roots, quality) {
  const entries = [];
  const add = (root, late) => {
    root.updateMatrixWorld(true);
    root.traverse(m => {
      if (!m.isMesh || m.isInstancedMesh || (!m.visible && !late) || /^facades_d_/.test(m.name || m.parent?.name)) return;
      if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
      const bounds = m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld);
      const size = bounds.max.y - bounds.min.y;
      entries.push({m, bounds, shadow: m.castShadow, range: size > 16 ? 700 : 460});
    });
  };
  roots.forEach(r => add(r));
  let active = false;
  const near = new THREE.Vector3();
  const cull = p => {
    const north = p.z < -840 && p.x > 500;
    if (!active && !north) return;
    active = north;
    for (const {m, bounds, shadow, range} of entries) {
      const d = bounds.clampPoint(p, near).distanceToSquared(p);
      m.visible = !north || d < range ** 2;
      if (shadow) m.castShadow = !north || d < (quality.shadowFar + 55) ** 2;
    }
  };
  cull.add = root => add(root, true); // doczytane później
  return cull;
}

"""water.glb: siatki wody (UV.x w poprzek, UV.y metry z pradem; COLOR r=glebokosc/2, g=nurt, b=brzeg/5)."""
import numpy as np
import shapely
from scipy import ndimage
from world_common import *
from world_mesh import grid_tris
from world_gltf import write_glb


def build(R):
    T = R['T']
    meshes = []
    for k, b in enumerate(R['bodies']):
        g = b['geom'].buffer(0.8, quad_segs=3).intersection(shapely.box(-900, -900, 900, 900))
        core = b['geom'].buffer(-1.0, quad_segs=3).intersection(g)
        P, I = grid_tris(core, 2.0)
        P2, I2 = grid_tris(g.difference(core), 1.0)          # pas brzegowy gesciej: gladki zanik w shaderze
        I = np.concatenate([I, I2 + len(P)]) if len(P) else I2
        P = np.concatenate([P, P2]) if len(P) else P2
        if len(I) == 0:
            continue
        lv = R['level_at'](b, P)
        u, v, sp = R['flow_at'](b, P)
        r, c = rc(P[:, 0], P[:, 1])
        gr = ndimage.map_coordinates(T, [r, c], order=1, mode='nearest')
        d = np.maximum(R['sd_fn'](P), 0)                     # metry od linii wody (ta sama, co ksztalt brzegu)
        col = np.stack([np.clip((lv - gr) / 2, 0, 1), np.full(len(P), sp), np.clip(d / 5, 0, 1), np.ones(len(P))], 1)
        pos = np.stack([P[:, 0], lv, -P[:, 1]], 1)
        nrm = np.tile([0.0, 1.0, 0.0], (len(P), 1))
        meshes.append((f'water_{k}', 'water', pos, nrm, np.stack([u, v], 1), col, I))
    write_glb(f'{OUT}/water.glb', meshes)
    return sum(len(m[6]) for m in meshes)

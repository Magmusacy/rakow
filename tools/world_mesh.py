"""Triangulacja poligonow na siatce: przeciecie z komorkami + earcut, spawanie wierzcholkow."""
import numpy as np
import shapely
import mapbox_earcut as earcut


def polys_of(g):
    if g.is_empty:
        return []
    if g.geom_type == 'Polygon':
        return [g]
    out = []
    for p in getattr(g, 'geoms', []):
        out += polys_of(p)
    return out


def grid_tris(geom, cell):
    """-> (P Nx2, I Mx3) CCW w ukladzie (x, n)."""
    P, index, tris = [], {}, []
    polys = []
    for p in polys_of(geom):
        if p.area < 0.02:
            continue
        x0, y0, x1, y1 = p.bounds
        # duze poligony tniemy najpierw na bloki (szybkosc)
        B = cell * 24
        for bx in np.arange(np.floor(x0 / B) * B, x1, B):
            for by in np.arange(np.floor(y0 / B) * B, y1, B):
                q = p if (x1 - x0 <= B and y1 - y0 <= B) else shapely.intersection(p, shapely.box(bx, by, bx + B, by + B))
                if q.is_empty:
                    continue
                qx0, qy0, qx1, qy1 = q.bounds
                xs = np.arange(np.floor(qx0 / cell), np.ceil(qx1 / cell)) * cell
                ys = np.arange(np.floor(qy0 / cell), np.ceil(qy1 / cell)) * cell
                X, Y = np.meshgrid(xs, ys)
                X, Y = X.ravel(), Y.ravel()
                cells = shapely.box(X, Y, X + cell, Y + cell)
                shapely.prepare(q)
                hit = shapely.intersects(q, cells)
                full = np.zeros(len(cells), bool)
                full[hit] = shapely.contains(q, cells[hit])
                for i in np.flatnonzero(full):
                    polys.append(np.array([[X[i], Y[i]], [X[i] + cell, Y[i]], [X[i] + cell, Y[i] + cell], [X[i], Y[i] + cell]]))
                part = shapely.intersection(q, cells[hit & ~full])
                for g in part:
                    polys.extend(polys_of(g))
                if x1 - x0 <= B and y1 - y0 <= B:
                    break
            if x1 - x0 <= B and y1 - y0 <= B:
                break

    def vid(v):
        k = (int(round(v[0] * 500)), int(round(v[1] * 500)))
        i = index.get(k)
        if i is None:
            i = index[k] = len(P)
            P.append(v)
        return i

    for q in polys:
        if isinstance(q, np.ndarray):
            a, b, c, d = [vid(v) for v in q]
            tris.append((a, b, c)); tris.append((a, c, d))
            continue
        rings = [np.asarray(q.exterior.coords)[:-1]] + [np.asarray(i.coords)[:-1] for i in q.interiors]
        verts = np.vstack(rings)
        ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        t = earcut.triangulate_float64(verts, ends).reshape(-1, 3)
        ids = [vid(v) for v in verts]
        for a, b, c in t:
            i, j, k = ids[a], ids[b], ids[c]
            if i != j and j != k and i != k:
                tris.append((i, j, k))
    if not tris:
        return np.zeros((0, 2)), np.zeros((0, 3), int)
    P = np.array(P, float)
    I = np.array(tris)
    a, b, c = P[I[:, 0]], P[I[:, 1]], P[I[:, 2]]
    cr = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    I = np.where((cr < 0)[:, None], I[:, [0, 2, 1]], I)
    I = I[np.abs(cr) > 1e-5]
    used, inv = np.unique(I, return_inverse=True)
    return P[used], inv.reshape(-1, 3)

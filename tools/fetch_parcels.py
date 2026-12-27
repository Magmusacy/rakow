"""Granice dzialek (ULDK GUGiK) wokol Podole 10 oraz wzdluz Podola i Buzniczej. Tylko geometria i identyfikator dzialki.
Wynik: data/build/parcels.geojson (wspolrzedne lokalne x, n)."""

import requests, json, os
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from shapely import wkt
from shapely.geometry import Point, LineString, mapping
from shapely.ops import transform

R = os.path.join(os.path.dirname(__file__), "../data/raw")
B = os.path.join(os.path.dirname(__file__), "../data/build")
E0, N0 = 644200, 313800
CENTER, RADIUS = (23, -21), 80


def by_xy(p):
    for i in range(3):
        try:
            r = requests.get(
                "https://uldk.gugik.gov.pl/", params=dict(request="GetParcelByXY", xy=f"{E0 + p[0]},{N0 + p[1]},2180", result="geom_wkt,id"), timeout=15
            )
            lines = r.text.strip().split("\n")
            if lines[0].strip() == "0" and len(lines) > 1:
                g, pid = lines[1].rsplit("|", 1)
                g = wkt.loads(g.split(";", 1)[-1])
                return pid, transform(lambda x, y: (np.asarray(x) - E0, np.asarray(y) - N0), g)
            return None
        except Exception:
            pass
    return None


def street_points():
    """Punkty probne co 8 m, do 14 m po obu stronach ulic Podole i Buznicza (OSM)."""
    import pyproj

    tr = pyproj.Transformer.from_crs(4326, 2180, always_xy=True)
    pts = []
    for el in json.load(open(f"{R}/osm.json"))["elements"]:
        name = el.get("tags", {}).get("name", "")
        if el["type"] == "way" and "highway" in el.get("tags", {}) and ("Podole" in name or "Buźnicz" in name):
            E, N = tr.transform([g["lon"] for g in el["geometry"]], [g["lat"] for g in el["geometry"]])
            line = LineString(np.c_[np.array(E) - E0, np.array(N) - N0])
            for d in np.arange(0, line.length, 8):
                p, q = line.interpolate(d), line.interpolate(min(d + 1, line.length))
                v = np.array([q.x - p.x, q.y - p.y])
                v /= np.linalg.norm(v) or 1
                for off in (-14, -7, 7, 14):
                    pts.append((p.x - v[1] * off, p.y + v[0] * off))
    return pts


def collect(points, parcels):
    """Odpytuje tylko punkty nie pokryte jeszcze znanymi dzialkami."""
    todo = list(points)
    while todo:
        batch, rest = [], []
        for p in todo:
            if any(g.contains(Point(p)) for g in parcels.values()):
                continue
            (batch if len(batch) < 4 and all(np.hypot(p[0] - q[0], p[1] - q[1]) > 15 for q in batch) else rest).append(p)
        with ThreadPoolExecutor(4) as ex:
            for r in ex.map(by_xy, batch):
                if r:
                    parcels[r[0]] = r[1]
        todo = rest


if __name__ == "__main__":
    os.makedirs(B, exist_ok=True)
    parcels = {}
    grid = [
        (CENTER[0] + dx, CENTER[1] + dy) for dx in range(-RADIUS, RADIUS + 1, 4) for dy in range(-RADIUS, RADIUS + 1, 4) if dx * dx + dy * dy <= RADIUS * RADIUS
    ]
    collect(sorted(grid, key=lambda p: np.hypot(p[0] - 23, p[1] + 21)), parcels)
    print("wokol Podole 10:", len(parcels))
    collect(street_points(), parcels)
    print("razem:", len(parcels))
    feats = []
    for pid, g in sorted(parcels.items()):
        g2 = transform(lambda x, y: (np.round(x, 2), np.round(y, 2)), g)
        feats.append(dict(type="Feature", properties=dict(id=pid, dist_podole10=round(g.distance(Point(CENTER)), 1)), geometry=mapping(g2)))
    json.dump(dict(type="FeatureCollection", features=feats), open(f"{B}/parcels.geojson", "w"))
    hit = [f["properties"]["id"] for f in feats if f["properties"]["dist_podole10"] == 0]
    print("dzialka pod (23,-21):", hit, [round(parcels[i].area) for i in hit])

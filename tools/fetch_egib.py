"""Budynki z ewidencji (EGiB, WFS KIEG) w obszarze gry -> data/build/egib_buildings.geojson (lokalne x, n)."""

import requests, json, os
import xml.etree.ElementTree as ET

B = os.path.join(os.path.dirname(__file__), "../data/build")
E0, N0, R = 644200, 313800, 900
U = "https://mapy.geoportal.gov.pl/wss/service/PZGIK/EGIB/WFS/UslugaZbiorcza"
MS, GML = "{http://mapserver.gis.umn.edu/mapserver}", "{http://www.opengis.net/gml/3.2}"


def ring(el):
    v = [float(t) for t in el.find(f".//{GML}posList").text.split()]
    # EPSG:2180 w GML: (northing, easting)
    return [[round(v[i + 1] - E0, 2), round(v[i] - N0, 2)] for i in range(0, len(v), 2)]


def page(start):
    bbox = f"{N0 - R},{E0 - R},{N0 + R},{E0 + R},urn:ogc:def:crs:EPSG::2180"
    for i in range(4):
        try:
            r = requests.get(
                U,
                params=dict(
                    SERVICE="WFS",
                    VERSION="2.0.0",
                    REQUEST="GetFeature",
                    TYPENAMES="ms:budynki",
                    SRSNAME="urn:ogc:def:crs:EPSG::2180",
                    BBOX=bbox,
                    COUNT=1000,
                    STARTINDEX=start,
                ),
                timeout=60,
            )
            return ET.fromstring(r.content).findall(f".//{MS}budynki")
        except Exception as e:
            print("retry", start, repr(e)[:100])
    raise SystemExit("EGiB WFS niedostepny")


if __name__ == "__main__":
    feats, seen, start = [], set(), 0
    while True:
        items = page(start)
        fresh = 0
        for it in items:
            props = {c.tag.replace(MS, ""): (c.text or "").strip() for c in it if c.tag.startswith(MS) and c.tag != f"{MS}geom"}
            if props.get("ID_BUDYNKU") in seen:
                continue
            seen.add(props.get("ID_BUDYNKU"))
            fresh += 1
            polys = []
            for p in it.iter(f"{GML}Polygon"):
                polys.append([ring(p.find(f"{GML}exterior"))] + [ring(h) for h in p.findall(f"{GML}interior")])
            geom = dict(type="Polygon", coordinates=polys[0]) if len(polys) == 1 else dict(type="MultiPolygon", coordinates=polys)
            feats.append(dict(type="Feature", properties=props, geometry=geom))
        print(start, len(items), fresh, flush=True)
        if fresh == 0:
            break
        start += len(items)
    os.makedirs(B, exist_ok=True)
    json.dump(dict(type="FeatureCollection", features=feats), open(f"{B}/egib_buildings.geojson", "w"), ensure_ascii=False)
    print("budynki", len(feats), sorted({k for f in feats for k in f["properties"]}))

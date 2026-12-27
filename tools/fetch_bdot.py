"""BDOT10k powiatu kieleckiego (2604, schemat 2021) przyciete do obszaru gry -> data/build/bdot/<KLASA>.geojson (lokalne x, n).
Zrodlo: https://opendata.geoportal.gov.pl/bdot10k/schemat2021/26/2604_GML.zip -> data/raw/bdot/"""

import zipfile, json, os, re, requests
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from shapely.geometry import shape, mapping, box
from shapely.validation import make_valid

R = os.path.join(os.path.dirname(__file__), "../data/raw/bdot")
B = os.path.join(os.path.dirname(__file__), "../data/build/bdot")
ZIP = f"{R}/2604_GML.zip"
E0, N0, HALF = 644200, 313800, 900
GML = "{http://www.opengis.net/gml/3.2}"
AREA = box(-HALF, -HALF, HALF, HALF)


def coords(el):
    out = []
    for c in el.iter():
        if c.tag in (f"{GML}posList", f"{GML}pos"):
            v = [float(t) for t in c.text.split()]
            dim = int(c.get("srsDimension", 2))
            for i in range(0, len(v), dim):
                a, b = v[i], v[i + 1]
                e, nn = (b, a) if a < 500000 else (a, b)  # GML 2180: (northing, easting)
                p = [round(e - E0, 2), round(nn - N0, 2)]
                if not out or out[-1] != p:
                    out.append(p)
    return out


def geometry(feat):
    patches = list(feat.iter(f"{GML}Polygon")) or list(feat.iter(f"{GML}PolygonPatch"))
    polys = [[coords(p.find(f"{GML}exterior"))] + [coords(h) for h in p.findall(f"{GML}interior")] for p in patches]
    if polys:
        polys = [[r for r in p if len(r) >= 4] for p in polys]
        polys = [p for p in polys if p]
        return dict(type="MultiPolygon", coordinates=polys) if polys else None
    lines = [coords(l) for tag in ("LineString", "Curve") for l in feat.iter(f"{GML}{tag}")]
    lines = [l for l in lines if len(l) >= 2]
    if lines:
        return dict(type="MultiLineString", coordinates=lines)
    for p in feat.iter(f"{GML}Point"):
        return dict(type="Point", coordinates=coords(p)[0])


def layer(name):
    cls = re.search(r"__OT_(\w+)\.xml", name).group(1)
    feats = []
    with zipfile.ZipFile(ZIP) as z, z.open(name) as f:
        context = ET.iterparse(f, events=("start", "end"))
        _, root = next(context)
        depth = 0
        for ev, el in context:
            if ev == "start":
                depth += 1
                continue
            depth -= 1
            if depth != 1:  # obiekt = dziecko gml:featureMember
                if depth == 0:
                    root.clear()
                continue
            g = geometry(el)
            if not g:
                continue
            s = shape(g)
            if not s.intersects(AREA):
                continue
            if not s.is_valid:
                s = make_valid(s)
            s = s.intersection(AREA)
            if s.is_empty:
                continue
            props = {}
            for c in el.iter():
                tag = c.tag.split("}")
                if not tag[0].endswith("opengis.net/gml/3.2") and len(c) == 0 and c.text and c.text.strip():
                    k = tag[1]
                    props[k] = c.text.strip() if k not in props else f"{props[k]};{c.text.strip()}"
            for k in ("przestrzenNazw", "wersja", "poczatekWersjiObiektu", "lokalnyId", "oznaczenieZmiany"):
                props.pop(k, None)
            feats.append(dict(type="Feature", properties=props, geometry=mapping(s)))
    if feats:
        json.dump(dict(type="FeatureCollection", features=feats), open(f"{B}/{cls}.geojson", "w"), ensure_ascii=False, separators=(",", ":"))
    return cls, len(feats)


if __name__ == "__main__":
    os.makedirs(B, exist_ok=True)
    if not os.path.exists(ZIP) or not zipfile.is_zipfile(ZIP):
        os.makedirs(R, exist_ok=True)
        with requests.get("https://opendata.geoportal.gov.pl/bdot10k/schemat2021/26/2604_GML.zip", stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(ZIP, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
    with zipfile.ZipFile(ZIP) as z:
        names = sorted((n for n in z.namelist() if "__OT_" in n), key=lambda n: -z.getinfo(n).file_size)
    with ProcessPoolExecutor(3) as ex:
        for cls, n in ex.map(layer, names):
            if n:
                print(cls, n, flush=True)

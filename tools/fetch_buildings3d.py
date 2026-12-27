"""Modele 3D budynkow GUGiK (CityGML, powiat kielecki 2604), LoD1 i LoD2 -> data/build/buildings_lod{1,2}.json.
Pobranie: https://integracja.gugik.gov.pl/Budynki3D/pobierz.php?plik=powiaty/[lod1/]2604_gml.zip
Zrodlo jest w KRON86; do h dodawane jest KRON2EVRF, zeby pasowalo do dtm.npy (EVRF2007)."""

import zipfile, json, os, requests
import xml.etree.ElementTree as ET

R = os.path.join(os.path.dirname(__file__), "../data/raw/bud3d")
B = os.path.join(os.path.dirname(__file__), "../data/build")
E0, N0, H0, HALF = 644200, 313800, 220.0, 900
KRON2EVRF = 0.20  # EVRF2007 - KRON86 w Rakowie; zmierzone na NMT obu ukladow (mediana 0.22, teoretycznie ok. 0.17)
GML = "{http://www.opengis.net/gml}"
BLD = "{http://www.opengis.net/citygml/building/2.0}"
GEN = "{http://www.opengis.net/citygml/generics/2.0}"


def download(lod):
    p = f"{R}/lod{lod}.zip"
    if os.path.exists(p) and zipfile.is_zipfile(p):
        return p
    sub = "lod1/" if lod == 1 else ""
    os.makedirs(R, exist_ok=True)
    with requests.get(f"https://integracja.gugik.gov.pl/Budynki3D/pobierz.php?plik=powiaty/{sub}2604_gml.zip", stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(p, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return p


def ring(lr):
    pos = lr.find(f"{GML}posList")
    if pos is not None:
        v = [float(t) for t in pos.text.split()]
    else:
        v = [float(t) for p in lr.findall(f"{GML}pos") for t in p.text.split()]
    return [[round(v[i] - E0, 2), round(v[i + 1] - N0, 2), round(v[i + 2] - H0 + KRON2EVRF, 2)] for i in range(0, len(v), 3)]


def surfaces(el, kind):
    for poly in el.iter(f"{GML}Polygon"):
        yield dict(type=kind, rings=[ring(lr) for lr in poly.iter(f"{GML}LinearRing")])


def building(b):
    out = []
    bounded = b.findall(f".//{BLD}boundedBy")
    for bb in bounded:
        for s in bb:
            out += surfaces(s, s.tag.split("}")[1].replace("Surface", "").lower())
    if not out:  # LoD1: sama bryla
        out = list(surfaces(b, "solid"))
    attrs = {a.get("name"): a.findtext(f"{GEN}value") for a in b.findall(f"{GEN}stringAttribute")}
    rt = b.findtext(f"{BLD}roofType")
    if rt:
        attrs["roofType"] = rt
    keep = ("buildingId", "zrodloDach", "aktZrodla", "wersjaId", "roofType")
    return dict(id=b.get(f"{GML}id"), attrs={k: v for k, v in attrs.items() if k in keep}, surfaces=out)


def extract(lod):
    res = []
    with zipfile.ZipFile(download(lod)) as z:
        for name in z.namelist():
            if not name.lower().endswith(".gml"):
                continue
            with z.open(name) as f:
                for _, el in ET.iterparse(f):
                    if el.tag != f"{BLD}Building":
                        continue
                    b = building(el)
                    pts = [p for s in b["surfaces"] for r in s["rings"] for p in r]
                    if (
                        pts
                        and min(p[0] for p in pts) < HALF
                        and max(p[0] for p in pts) > -HALF
                        and min(p[1] for p in pts) < HALF
                        and max(p[1] for p in pts) > -HALF
                    ):
                        res.append(b)
                    el.clear()
    os.makedirs(B, exist_ok=True)
    json.dump(res, open(f"{B}/buildings_lod{lod}.json", "w"), separators=(",", ":"))
    kinds = {}
    for b in res:
        for s in b["surfaces"]:
            kinds[s["type"]] = kinds.get(s["type"], 0) + 1
    print(f"LoD{lod}: {len(res)} budynkow, powierzchnie {kinds}")


if __name__ == "__main__":
    for lod in (1, 2):
        extract(lod)

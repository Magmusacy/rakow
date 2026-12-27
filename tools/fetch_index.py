"""Skorowidze GUGiK (WFS): jakie arkusze LAZ / NMT / NMPT pokrywaja obszar gry. Wynik: data/raw/index/*.json"""

import requests, re, os, json
from concurrent.futures import ThreadPoolExecutor

O = os.path.join(os.path.dirname(__file__), "../data/raw/index")
B = "https://mapy.geoportal.gov.pl/wss/service/PZGIK/"
E0, N0, R = 644200, 313800, 900
SERVICES = {
    "lidar_evrf": ("DanePomiaroweLidarEVRF2007", "SkorowidzDanychPomiarowychLIDAR", range(2018, 2027)),
    "lidar_kron": ("DanePomiaroweLidarKRON86", "SkorowidzDanychPomiarowychLIDAR", range(2010, 2020)),
    "nmt_evrf": ("NumerycznyModelTerenuEVRF2007", "SkorowidzNMT", range(2018, 2027)),
    "nmpt_evrf": ("NumerycznyModelPokryciaTerenuEVRF2007", "SkorowidzNMPT", range(2018, 2027)),
}


def query(key, year):
    service, layer, _ = SERVICES[key]
    params = dict(
        SERVICE="WFS",
        VERSION="2.0.0",
        REQUEST="GetFeature",
        TYPENAMES=f"gugik:{layer}{year}",
        # EPSG:2180 w WFS 2.0: kolejnosc osi (northing, easting)
        BBOX=f"{N0 - R},{E0 - R},{N0 + R},{E0 + R},urn:ogc:def:crs:EPSG::2180",
    )
    for attempt in range(4):
        try:
            r = requests.get(B + service + "/WFS/Skorowidze", params=params, timeout=25)
            if r.ok and "FeatureCollection" in r.text:
                out = []
                for member in re.findall(r"<wfs:member>(.*?)</wfs:member>", r.text, re.S):
                    d = {k: v for k, v in re.findall(r"<gugik:(\w+)>([^<]*)</gugik:\1>", member)}
                    d["year"] = year
                    out.append(d)
                return out
            err = f"{r.status_code} {r.text[:200]}"
        except Exception as e:
            err = repr(e)[:200]
    print(key, year, "FAIL", err)
    return []


if __name__ == "__main__":
    os.makedirs(O, exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        for key, (_, _, years) in SERVICES.items():
            rows = sum(ex.map(lambda y: query(key, y), years), [])
            json.dump(rows, open(f"{O}/{key}.json", "w"), indent=1, ensure_ascii=False)
            print("==", key, len(rows))
            for d in rows:
                print(
                    " ",
                    d.get("godlo"),
                    d.get("akt_data"),
                    d.get("char_przestrz"),
                    d.get("char_przestrz", ""),
                    d.get("uklad_h"),
                    d.get("format"),
                    d.get("mb") or d.get("full_mb"),
                    d.get("url_do_pobrania"),
                )

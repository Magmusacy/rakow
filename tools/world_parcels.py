"""Granice dzialek (EGiB, WFS KIEG, tylko geometria) w obszarze gry -> data/build/world_cache/parcels_all.json.
Jednorazowe pobranie; world_ground.py uzywa ich do struktury ogrodow i pol."""
import json, os
from fetch_egib import requests, ET, U, MS, GML, E0, N0, R, B, ring

def main():
    bbox = f'{N0-R},{E0-R},{N0+R},{E0+R},urn:ogc:def:crs:EPSG::2180'
    out, seen, start = [], set(), 0
    while True:
        r = requests.get(U, params=dict(SERVICE='WFS', VERSION='2.0.0', REQUEST='GetFeature', TYPENAMES='ms:dzialki',
                         SRSNAME='urn:ogc:def:crs:EPSG::2180', BBOX=bbox, COUNT=1000, STARTINDEX=start), timeout=90)
        items = ET.fromstring(r.content).findall(f'.//{MS}dzialki')
        fresh = 0
        for it in items:
            rings = [ring(p.find(f'{GML}exterior')) for p in it.iter(f'{GML}Polygon')]
            key = json.dumps(rings[:1])
            if rings and key not in seen:
                seen.add(key); fresh += 1
                out += rings
        print(start, len(items), fresh, flush=True)
        if not fresh:
            break
        start += len(items)
    json.dump(out, open(f'{B}/world_cache/parcels_all.json', 'w'), separators=(',', ':'))
    print('dzialki', len(out))

if __name__ == '__main__':
    main()

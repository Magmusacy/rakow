"""EGiB i BDOT10k dla obszaru polnocnego (uzywa funkcji z fetch_egib / fetch_bdot, nie zmienia ich plikow)."""
import json, zipfile
from concurrent.futures import ProcessPoolExecutor
from shapely.geometry import shape, box
from north_common import *
import fetch_egib as G
import fetch_bdot as B

AREA = box(X0 - 60, N0 - 60, X1 + 60, N1 + 60)
os.makedirs(f'{BUILD}/bdot', exist_ok=True)
B.AREA, B.B = AREA, f'{BUILD}/bdot'

def egib():
    x0, n0, x1, n1 = AREA.bounds
    G.R = None
    feats, seen, start = [], set(), 0
    def page(s):
        bbox = f'{G.N0 + n0},{G.E0 + x0},{G.N0 + n1},{G.E0 + x1},urn:ogc:def:crs:EPSG::2180'
        r = G.requests.get(G.U, params=dict(SERVICE='WFS', VERSION='2.0.0', REQUEST='GetFeature', TYPENAMES='ms:budynki',
                           SRSNAME='urn:ogc:def:crs:EPSG::2180', BBOX=bbox, COUNT=1000, STARTINDEX=s), timeout=60)
        return G.ET.fromstring(r.content).findall(f'.//{G.MS}budynki')
    while True:
        items = page(start)
        fresh = 0
        for it in items:
            props = {c.tag.replace(G.MS, ''): (c.text or '').strip() for c in it if c.tag.startswith(G.MS) and c.tag != f'{G.MS}geom'}
            if props.get('ID_BUDYNKU') in seen:
                continue
            seen.add(props.get('ID_BUDYNKU')); fresh += 1
            rings = [G.ring(p.find(f'{G.GML}exterior')) for p in it.iter(f'{G.GML}Polygon')]
            feats.append(dict(p=rings[0], rodzaj=props.get('RODZAJ'), id=props.get('ID_BUDYNKU')))
        if fresh == 0:
            break
        start += len(items)
    json.dump(feats, open(f'{BUILD}/egib.json', 'w'))
    print('egib', len(feats))

if __name__ == '__main__':
    egib()
    with zipfile.ZipFile(B.ZIP) as z:
        names = [n for n in z.namelist() if any(f'__OT_{k}.xml' in n for k in ('BUBD_A', 'SKJZ_L', 'SKRP_L', 'PTLZ_A', 'PTTR_A', 'PTUT_A', 'OIPR_P', 'OIPR_L', 'PTWP_A', 'SWRM_L', 'PTNZ_A', 'PTPL_A', 'PTGN_A', 'PTZB_A'))]
    import multiprocessing as mp
    for n in names:
        print(B.layer(n))

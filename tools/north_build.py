"""Obszar polnocny (rondo DW756/DW764, Orlen, Kraztrans) -> game/world/north/. Nie zmienia zadnego pliku starego obszaru.

Uruchom po zmianie data/north_sites.json:  .venv/bin/python tools/north_build.py
Wejscie: data/build/north/{dtm,canopy05}.npy, orto_region.jpg, data/raw/north/osm_north.json, game/world/height.bin."""
import json, math, os, sys, gzip
import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Polygon, Point, box
from shapely.ops import unary_union

from north_common import *
from world_mesh import grid_tris, polys_of
from world_gltf import write_glb
import world_vectors as V
from pyproj import Transformer

EXT_N0 = 860                      # pas starego obszaru, ktorego moze dotknac nowa droga
CENTRE = (764.6, 944.3)           # srodek ronda (orto)
R_ISL, R_APRON, R_OUT = 15.2, 17.3, 22.3


# ------------------------------------------------------------------ dane
def osm_ways():
    T = Transformer.from_crs(4326, 2180, always_xy=True)
    out = {}
    for e in json.load(open(f'{RAW}/osm_north.json'))['elements']:
        if e['type'] == 'way' and 'highway' in e.get('tags', {}):
            E, N = T.transform([p['lon'] for p in e['geometry']], [p['lat'] for p in e['geometry']])
            out[e['id']] = (np.stack([np.array(E) - E0_, np.array(N) - N0_], 1), e['tags'])
    return out


def chain(W, ids):
    p = W[ids[0]][0]
    for i in ids[1:]:
        q = W[i][0]
        if np.hypot(*(q[0] - p[-1])) > np.hypot(*(q[-1] - p[-1])):
            q = q[::-1]
        p = np.vstack([p, q[1:]])
    return p


def densify(p, step=1.0):
    p = np.asarray(p, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    s = np.linspace(0, d[-1], max(int(d[-1] / step) + 1, 2))
    return np.stack([np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])], 1)


def smooth(p, it=6):
    q = p.copy()
    for _ in range(it):
        q[1:-1] = 0.25 * q[:-2] + 0.5 * q[1:-1] + 0.25 * q[2:]
    return q


def shift(p, table):
    """przesuniecie osi w prawo o table = [(metry wzdluz, m)], zmierzone na orto."""
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    o = np.interp(d, *np.array(table, float).T)
    return p + np.stack([t[:, 1], -t[:, 0]], 1) * o[:, None]


def offset(p, o):
    """linia rownolegla, o > 0 w prawo od kierunku p."""
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    return p + np.stack([t[:, 1], -t[:, 0]], 1) * o


def lines_of(g):
    if g.is_empty:
        return []
    if g.geom_type == 'LineString':
        return [g]
    out = []
    for p in getattr(g, 'geoms', []):
        out += lines_of(p)
    return out


def vnoise(P, scale, seed):
    g = np.random.default_rng(seed).random((256, 256))
    return ndimage.map_coordinates(g, [(P[:, 1] / scale) % 256, (P[:, 0] / scale) % 256], order=3, mode='grid-wrap')


def P_(pts):
    return Polygon(pts).buffer(0)


# ------------------------------------------------------------------ geometria drog
def roads():
    W = osm_ways()
    old = json.load(open(f'{ROOT}/game/world/map.json'))
    R = []

    def road(key, p, w, mat='asphalt', name='', hw='primary', s=1.0, it=6):
        R.append(dict(key=key, p=smooth(densify(p, s), it), w=w, mat=mat, name=name, hw=hw))

    # DW756 od konca starej nawierzchni (720.7, 875.4) do ronda i dalej
    south = np.vstack([(720.73, 875.45), (727.6, 884.9), (735.4, 895.6)])
    road('756s', south, 7.0, name='Łagowska', it=2)
    road('756s_w', np.vstack([(735.4, 895.6), W[437344800][0][::-1][1:]]) if False else np.vstack([(735.4, 895.6), (741.0, 909.0), (744.6, 922.0), (748.0, 931.0), (750.5, 936.0)]), 5.0, name='Łagowska')
    road('756s_e', np.vstack([(735.4, 895.6), (747.0, 909.5), (754.5, 919.0), (759.0, 925.0)]), 5.0, name='Łagowska')
    north = chain(W, [1089930416, 1225529636, 437349032])
    north = densify(north[np.r_[True, np.hypot(*np.diff(north, axis=0).T) > 0.3]], 1.0)
    north = shift(north, [(0, 0.3), (40, 0.5), (80, 1.2), (100, 1.5), (130, 1.0), (180, -0.1), (2000, 0.0)])
    north = north[north[:, 1] < N1 + 25]
    road('756n', north, 6.6, name='Łagowska')
    road('756n_w', np.vstack([north[0], (788.0, 990.0), (781.0, 979.5), (775.3, 970.3), (769.0, 963.3), (764.5, 958.0)]), 5.0, name='Łagowska')
    road('756n_e', np.vstack([north[0], (791.0, 976.0), (787.5, 964.0), (783.0, 951.0), (780.0, 945.0)]), 5.0, name='Łagowska')
    # DW764 zachod
    west = chain(W, [213540479, 901119100, 901119101, 1225529639])
    west = west[::-1] if west[0, 0] < west[-1, 0] else west            # od ronda na zachod
    west = west[west[:, 0] > X0 - 25]
    i = np.argmin(np.hypot(*(west - (712.5, 970.0)).T))
    west = np.vstack([(712.5, 970.2), west[(west[:, 0] < 711.0)]])
    road('764w', west, 6.6, name='', it=10)
    road('764w_n', [(712.5, 970.2), (724.0, 967.0), (735.0, 964.8), (748.0, 964.3), (755.0, 962.0)], 5.0)
    road('764w_s', [(712.5, 970.2), (726.0, 962.5), (737.0, 955.5), (744.0, 949.0), (748.0, 944.0)], 5.0)
    # DW764 poludniowy wschod: dalej przechodzi w stary odcinek (odejmowany nizej)
    road('764e_n', [(783.0, 945.0), (783.6, 938.0), (788.0, 930.0), (795.0, 922.0), (803.5, 912.0), (812.0, 902.0), (818.0, 893.0)], 5.2)
    road('764e_s', [(768.0, 924.0), (776.0, 923.3), (784.0, 920.5), (793.0, 915.0), (802.0, 908.5), (810.5, 900.0), (816.0, 892.0)], 5.2)

    # drogi gruntowe z OSM (poza placami Orlenu i Kraztransu, te sa w north_sites.json)
    for wid in (451583374, 1007154059, 1007154060, 1007154061, 1007155391, 1393069705, 437355342, 437345804,
                437300937, 437355343, 1122104453, 1456164439, 1185098017, 1229262303):
        if wid not in W:
            continue
        p, t = W[wid]
        p = densify(p, 1.5)
        p = p[(p[:, 0] > X0) & (p[:, 0] < X1) & (p[:, 1] > N0) & (p[:, 1] < N1)]
        if len(p) > 3:
            road(f'g{wid}', p, 4.0 if t.get('highway') == 'residential' else 2.8, mat='g_track', name=t.get('name', ''), hw='track', s=1.2, it=4)
    # sciezka rowerowa po wschodniej stronie (orto)
    path = [(748.5, 893.5), (756.0, 900.0), (760.5, 904.5), (766.6, 909.2), (774.6, 910.8), (778.8, 915.2), (782.2, 922.5),
            (791.0, 931.8), (798.0, 938.0), (798.6, 944.0), (796.8, 952.0), (796.8, 964.0), (798.2, 974.0), (800.4, 982.0),
            (803.8, 989.0), (807.0, 996.0), (810.2, 1005.0), (815.0, 1013.6), (821.6, 1028.0), (826.5, 1035.0),
            (832.9, 1046.4), (838.6, 1059.0), (845.0, 1075.7), (854.0, 1087.0), (866.7, 1102.5), (870.8, 1111.0),
            (873.0, 1116.0), (886.7, 1131.7), (895.0, 1156.0), (899.0, 1163.0), (904.0, 1174.0), (909.2, 1189.0),
            (910.8, 1197.5), (915.0, 1209.0), (916.0, 1214.0)]
    # wzdluz DW756 sciezka biegnie 7.2-10.5 m na wschod od osi (przy Orlenie blizej: slupy i pylon)
    ax = LineString(north)
    path = densify(path, 2.0)
    for i, q in enumerate(path):
        if 1000 < q[1] < 1225:
            s0 = ax.project(Point(q))
            a, b = np.array(ax.interpolate(s0).coords[0]), np.array(ax.interpolate(s0 + 1).coords[0])
            t = (b - a) / np.linalg.norm(b - a)
            right = np.array([t[1], -t[0]])
            off = float((q - a) @ right)
            k = smooth_step((q[1] - 1000) / 25.0)
            path[i] = q + right * (np.clip(off, 7.2, 7.4 if 1030 < q[1] < 1072 else 10.5) - off) * k
    road('cycle', path, 2.5, name='', hw='cycleway', s=1.0, it=10)
    return R


def surfaces(R, sites):
    """-> slownik poligonow (shapely) wg materialu + pomocnicze."""
    c = Point(CENTRE)
    ring = c.buffer(R_OUT, 96).difference(c.buffer(R_APRON, 96))
    apron = c.buffer(R_APRON, 96).difference(c.buffer(R_ISL, 96))
    line = {r['key']: LineString(r['p']) for r in R}
    main = [line[r['key']].buffer(r['w'] / 2, quad_segs=6) for r in R if r['mat'] == 'asphalt' and r['hw'] == 'primary']
    main = unary_union(main + [ring])
    main = main.buffer(4.0, quad_segs=6).buffer(-4.0, quad_segs=6)
    # wyspy rozdzielajace (obrys zmierzony na orto)
    islands = [P_([(751.0, 926.3), (755.2, 923.4), (746.3, 910.0), (742.2, 903.5), (742.6, 910.6)]),
               P_([(724.0, 966.2), (738.0, 962.6), (749.6, 961.7), (743.4, 953.0), (736.0, 957.6)]),
               P_([(775.2, 965.4), (781.0, 973.5), (787.0, 983.6), (786.6, 972.0), (783.4, 958.4)]),
               P_([(778.3, 925.9), (784.0, 931.0), (789.0, 926.5), (796.0, 918.5), (786.0, 922.6)])]
    islands = [i.buffer(-0.5).buffer(0.5, quad_segs=4) for i in islands]
    isl = unary_union(islands)
    main = main.difference(c.buffer(R_APRON, 96)).difference(isl)
    # wjazdy
    e_kraz_gate = sites.get('gate') or [[911.2, 1181.0], [914.6, 1192.6]]
    if isinstance(e_kraz_gate, dict):          # tez: {leaves: [{hinge, tip}]} w ukladzie three (x, z = -n)
        leaf = e_kraz_gate['leaves'][0]
        e_kraz_gate = [[leaf['hinge'][0], -leaf['hinge'][1]], [leaf['tip'][0], -leaf['tip'][1]]]
    g0, g1 = np.array(e_kraz_gate[0], float), np.array(e_kraz_gate[1], float)
    if g0[1] > g1[1]:
        g0, g1 = g1, g0
    axis = line['756n']

    def apron_to(a, b, flare=2.5, back=0.0):
        """plyta od krawedzi DW756 do odcinka a-b (np. brama)."""
        pts = []
        for q, sg in ((a, -1), (b, 1)):
            s = axis.project(Point(q)) + sg * flare
            pts.append(np.array(axis.interpolate(s).coords[0]))
        d = (b - a) / np.linalg.norm(b - a)
        out = np.array([d[1], -d[0]])                  # od bramy w strone drogi
        if np.dot(pts[0] - a, out) < 0:
            out = -out
        return P_([pts[0], pts[1], b - out * back, a - out * back])

    kraz = apron_to(g0, g1, 4.5)
    drive = dict(
        asphalt=[kraz,
                 P_([(815.0, 1028.0), (822.5, 1047.5), (829.0, 1042.6), (835.5, 1038.6), (831.5, 1029.0), (826.0, 1030.0)])],
        concrete_ground=[P_([(837.0, 1060.0), (843.5, 1077.0), (855.0, 1072.5), (849.0, 1057.5)]),
                         P_([(887.5, 1158.0), (890.8, 1168.6), (901.0, 1165.6), (898.2, 1154.6)]),
                         P_([(902.0, 1201.0), (905.0, 1211.0), (916.0, 1208.0), (913.0, 1197.0)])],
        g_track=[P_([(875.0, 1138.0), (879.6, 1153.5), (892.0, 1150.5), (888.0, 1134.5)]),
                 # zatoczki i zjazdy po zachodniej stronie (orto)
                 P_([(790.0, 1003.0), (799.0, 1018.5), (805.0, 1016.0), (796.0, 1001.0)]),
                 P_([(812.0, 1037.0), (818.5, 1050.0), (824.5, 1047.0), (818.0, 1034.5)]),
                 P_([(842.0, 1087.0), (851.0, 1103.0), (855.5, 1101.0), (847.0, 1084.5)]),
                 P_([(857.0, 1112.0), (868.0, 1138.0), (874.0, 1135.0), (864.0, 1110.0)]),
                 P_([(872.0, 1146.0), (878.0, 1163.0), (884.5, 1160.0), (878.0, 1142.0)]),
                 P_([(884.0, 1183.0), (890.0, 1200.0), (897.0, 1198.0), (890.0, 1180.0)])])
    # szutrowy plac miedzy Orlenem a Kraztransem
    lot = P_([(881.7, 1156.7), (897.5, 1160.0), (921.7, 1147.5), (914.0, 1121.0), (888.0, 1131.0), (880.0, 1143.0)])

    old_surf, old_car, _ = V.build_surfaces()
    old_car = old_car.intersection(box(400, 700, X1 + 40, 901))
    site_ground = {}
    for g in sites.get('ground', []):
        m = {'gravel': 'g_track', 'sand': 'sand', 'grass': 'grass', 'concrete': 'concrete_ground'}.get(g.get('mat'), g.get('mat', 'concrete_ground'))
        site_ground.setdefault(m, []).append(P_(g['poly']))
    frame = box(X0, EXT_N0, X1, N1)
    surf, taken = {}, unary_union([old_car, isl])

    def take(k, geom):
        nonlocal taken
        g = geom.intersection(frame).difference(taken).buffer(0)
        surf[k] = unary_union([surf.get(k, Polygon()), g])
        taken = unary_union([taken, g])

    take('asphalt', main)
    path = line['cycle'].buffer(1.25, quad_segs=4)
    take('asphalt', unary_union(drive['asphalt']))
    take('cycle', path)
    take('concrete_ground', unary_union(drive['concrete_ground']))
    take('g_track', unary_union(drive['g_track']))
    for k in ('asphalt', 'concrete_ground', 'paving', 'sett'):
        if k in site_ground:
            take(k, unary_union(site_ground[k]))
    take('g_track', unary_union([lot] + site_ground.get('g_track', [])))
    # parking ciezarowek na wschod od Orlenu (orto); wielokaty z north_sites.json maja pierwszenstwo
    truck = P_([(946.5, 1112.5), (1007.5, 1090.0), (992.5, 1032.5), (967.5, 1027.5), (937.5, 1040.0), (906.0, 1052.0), (900.0, 1068.0), (916.0, 1084.0), (935.0, 1100.0)])
    take('concrete_ground', truck)
    take('g_track', unary_union([line[r['key']].buffer(r['w'] / 2) for r in R if r['mat'] == 'g_track']).difference(c.buffer(R_OUT)))
    return dict(surf=surf, islands=isl, ring=ring, apron=apron.difference(old_car), drive=drive, gate=(g0, g1), lot=lot,
                old_car=old_car, main=main, line=line, site_sand=unary_union(site_ground.get('sand', [Polygon()])),
                site_grass=unary_union(site_ground.get('grass', [Polygon()])))


# ------------------------------------------------------------------ teren
# siatka robocza: wiersz 0 = n=N1, kolumna 0 = x=X0, co 1 m, do n=EXT_N0
EH = N1 - EXT_N0 + 1


def mask_nodes(geom, ss=4):
    """pokrycie wezlow 1 m poligonem (rasteryzacja z nadprobkowaniem)."""
    im = Image.new('L', ((NX - 1) * ss + 1, (EH - 1) * ss + 1), 0)
    d = ImageDraw.Draw(im)
    for p in polys_of(geom):
        ring = lambda r: [((x - X0) * ss, (N1 - n) * ss) for x, n in np.asarray(r.coords)]
        m = Image.new('L', im.size, 0)
        md = ImageDraw.Draw(m)
        md.polygon(ring(p.exterior), fill=255)
        for i in p.interiors:
            md.polygon(ring(i), fill=0)
        im.paste(255, (0, 0), m)
    return np.asarray(im)[::ss, ::ss] > 0


def smooth_step(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def terrain(G):
    dtm = np.load(f'{BUILD}/dtm.npy').astype(float)
    old = old_grid()
    cache = np.load(f'{ROOT}/data/build/world_cache/terrain.npz')
    oldD = cache['D'].astype(float)
    ns = np.arange(N1, EXT_N0 - 1, -1)
    xs = np.arange(X0, X1 + 1)
    E = np.zeros((EH, NX))
    E[:NY] = dtm
    row_old = 900 - ns                                       # wiersz w siatce starej dla n <= 900
    have_old = (ns <= 900)
    cols = xs + 900
    inold = cols <= 1800
    # pas starego obszaru: stare wysokosci
    OT = np.full((EH, NX), np.nan)
    OD = np.full((EH, NX), np.nan)
    OT[np.ix_(have_old, inold)] = old[np.ix_(row_old[have_old], cols[inold])]
    OD[np.ix_(have_old, inold)] = oldD[np.ix_(row_old[have_old], cols[inold])]
    delta = np.zeros(NX)
    seam = OT[ns == 900][0]
    delta[inold] = seam[inold] - dtm[-1][inold]
    delta[~inold] = (seam[inold][-1] - dtm[-1][inold][-1]) * np.clip(1 - (xs[~inold] - 900) / 20, 0, 1)
    w = 1 - smooth_step((ns - 900) / 18.0)
    E += np.where((ns >= 900)[:, None], delta[None, :] * w[:, None], 0)
    E = np.where(np.isfinite(OT), OT, E)
    if (~inold).any():                                       # x > 900 pod n = 900: tylko dla ciaglosci filtrow
        below = ns < 900
        E[np.ix_(below, ~inold)] = dtm[-1][~inold]

    surf = G['surf']
    car = unary_union([surf.get(k, Polygon()) for k in ('asphalt', 'cycle', 'concrete_ground', 'paving', 'sett', 'g_track')] + [G['apron'], G['islands']])
    hard = unary_union([G['main'], surf.get('asphalt', Polygon()), surf.get('cycle', Polygon()), G['apron'], G['islands']])

    def normalized(mask, sigma):
        m = mask.astype(float)
        a, b = ndimage.gaussian_filter(E * m, sigma), ndimage.gaussian_filter(m, sigma)
        return np.where(b > 1e-4, a / np.maximum(b, 1e-4), E), b

    # profil: srednia z samej jezdni (rowy nie zaniżaja krawedzi); poza jezdniami lekko wygladzony teren
    mh = mask_nodes(hard)
    Dr, cov = normalized(mh, 3.0)
    Dr2, _ = normalized(mh, 1.2)
    Dr = np.where(mh, 0.5 * Dr + 0.5 * Dr2, Dr)
    Ds = ndimage.gaussian_filter(E, 1.6)
    a = np.clip(cov / 0.08, 0, 1)
    D = Ds * (1 - a) + Dr * a
    wo = smooth_step((ns - 874) / 24.0)[:, None]             # przy starych drogach: stary profil
    D = np.where(np.isfinite(OD), np.nan_to_num(OD) * (1 - wo) + D * wo, D)

    mc = mask_nodes(car)
    dist = ndimage.distance_transform_edt(~mc)
    inside = ndimage.distance_transform_edt(mc)
    t = smooth_step((dist - 1.2) / 2.6)
    T = np.where(dist < 3.8, (D - 0.035) * (1 - t) + E * t, E)
    T = np.where(inside > 1.2, D - 0.05, T)
    # nie ruszamy gruntu pod stara nawierzchnia
    oc = ndimage.distance_transform_edt(~mask_nodes(G['old_car']))
    T = np.where(np.isfinite(OT) & (oc < 1.6), np.nan_to_num(OT), T)
    carve = ditch(G, ns, xs, mc)
    T = T - carve
    G['carve'] = carve
    q = lambda a: np.clip(np.round((a + 10) * 1000), 0, 65535).astype('<u2')
    hb = q(T)
    # wiersz szwu: ten sam w obu siatkach
    region = hb[:NY]
    region.tofile(f'{OUT}/height.bin')
    Tq = hb.astype(float) / 1000 - 10
    patch = np.isfinite(OT) & (np.abs(np.nan_to_num(OT) - Tq) > 0.0015)
    rr, cc = np.nonzero(patch)
    pidx = [[int((900 - ns[r]) * 1801 + cols[c]), int(hb[r, c])] for r, c in zip(rr, cc)]
    np.save(f'{BUILD}/height_final.npy', Tq[:NY].astype(np.float32))
    return Tq, D, pidx, dist


def ditch(G, ns, xs, mc):
    """trapezowy row po wschodniej stronie DW756 (przy Kraztransie ok. 1.1 m glebokosci), przerwany pod wjazdami."""
    ax = densify(G['line']['756n'].coords, 0.25)
    tg = np.gradient(ax, axis=0)
    tg /= np.linalg.norm(tg, axis=1)[:, None]
    right = np.stack([tg[:, 1], -tg[:, 0]], 1)
    tree = cKDTree(ax)
    path = densify(G['line']['cycle'].coords, 0.25)
    _, i = tree.query(path)
    off = ((path - ax[i]) * right[i]).sum(1)
    keep = (path[:, 1] > 1000) & (off > 4) & (off < 14)
    order = np.argsort(i[keep])
    po = np.interp(np.arange(len(ax)), i[keep][order], off[keep][order])     # odleglosc sciezki od osi wzdluz stacji
    X, N = np.meshgrid(xs, ns)
    P = np.c_[X.ravel(), N.ravel()]
    _, j = tree.query(P)
    u = ((P - ax[j]) * right[j]).sum(1).reshape(X.shape)
    outer = po[j].reshape(X.shape) - 1.6
    inner = 4.0
    width = outer - inner
    t = np.clip((u - inner) / np.maximum(width, 0.1), 0, 1)
    depth = 1.24 * np.clip((width - 0.55) / 2.35, 0, 1) * np.clip(np.sin(np.pi * t) * 1.17, 0, 1)
    ends = smooth_step((N - 1080) / 12) * smooth_step((1232 - N) / 12)
    drives = unary_union([p for v in G['drive'].values() for p in v] + [G['lot']])
    away = ndimage.distance_transform_edt(~mask_nodes(drives))
    G['ditch_mid'] = (ax, right, po)
    return depth * ends * smooth_step((away - 0.4) / 2.0) * ~mc


def sample(A, x, n):
    r = ndimage.map_coordinates(A, [np.atleast_1d(N1 - np.asarray(n, float)), np.atleast_1d(np.asarray(x, float) - X0)], order=1, mode="nearest")
    return r if np.ndim(x) else r[0]


# ------------------------------------------------------------------ nawierzchnie (roads.glb)
class Mesh:
    def __init__(self, D, R):
        self.D = D
        gy, gx = np.gradient(D)
        self.gx, self.gn = gx, -gy
        self.parts = {}
        pts, tg, s, fam, hw = [], [], [], [], []
        ang = np.linspace(0, 2 * math.pi, 180)
        roads_ = R + [dict(key='ring', p=np.array(CENTRE) + (R_APRON + R_OUT) / 2 * np.stack([np.cos(ang), np.sin(ang)], 1),
                           w=R_OUT - R_APRON, mat='asphalt')]
        for k, r in enumerate(roads_):
            p = r['p']
            d = np.gradient(p, axis=0)
            d /= np.linalg.norm(d, axis=1)[:, None] + 1e-9
            pts.append(p)
            tg.append(d)
            s.append(np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))] + (k * 7.3) % 11)
            fam += [r['mat']] * len(p)
            hw.append(np.full(len(p), r['w'] / 2))
        self.pts, self.tg, self.s, self.hw = np.vstack(pts), np.vstack(tg), np.concatenate(s), np.concatenate(hw)
        fam = np.array(fam)
        self.fam = {m: (np.flatnonzero(fam == m), cKDTree(self.pts[fam == m])) for m in ('asphalt', 'g_track')}

    def y(self, P):
        return sample(self.D, P[:, 0], P[:, 1])

    def nrm(self, P):
        gx, gn = sample(self.gx, P[:, 0], P[:, 1]), sample(self.gn, P[:, 0], P[:, 1])
        n = np.stack([-gx, np.ones(len(P)), gn], 1)
        return n / np.linalg.norm(n, axis=1)[:, None]

    def raw(self, name, mat, P, y, nrm, uv, col, I):
        self.parts.setdefault((name, mat), []).append((np.stack([P[:, 0], y, -P[:, 1]], 1), nrm, uv, col, I))

    def add(self, mat, geom, col, lift=0.0, uv='road', cell=1.5, tag=''):
        P, I = grid_tris(geom, cell)
        if not len(I):
            return
        U = P.copy()
        if uv == 'road':
            idx, tree = self.fam['g_track' if mat == 'g_track' else 'asphalt']
            _, i = tree.query(P)
            i = idx[i]
            rel = P - self.pts[i]
            t = self.tg[i]
            U = np.stack([rel[:, 1] * t[:, 0] - rel[:, 0] * t[:, 1], self.s[i] + (rel * t).sum(1)], 1)
            if mat == 'asphalt':
                U = U * 1.35                     # drobniejsze ziarno
        self.raw(mat + ('_' + tag if tag else ''), mat, P, self.y(P) + lift, self.nrm(P), U, col(P), I)

    def walls(self, mat, lines, y0, y1, col, top=0.0, inward=None):
        for ln in lines:
            if ln.length < 0.3:
                continue
            p = densify(np.asarray(ln.coords), 1.0)
            d = np.gradient(p, axis=0)
            d /= np.linalg.norm(d, axis=1)[:, None] + 1e-9
            nr = np.stack([-d[:, 1], d[:, 0]], 1)
            if inward is not None:
                q = p + nr * 0.12
                if shapely.contains_xy(inward, q[:, 0], q[:, 1]).mean() < 0.5:
                    nr = -nr
            h, s, n = self.y(p), np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))], len(p)

            def strip(a, ya, b, yb, nv, va, vb):
                P = np.vstack([a, b])
                y = np.r_[ya, yb]
                uv = np.stack([np.r_[s, s], np.r_[np.full(n, va), np.full(n, vb)]], 1)
                I = np.array([t for i in range(n - 1) for t in ((i, i + 1, n + i + 1), (i, n + i + 1, n + i))])
                v = np.stack([P[:, 0], y, -P[:, 1]], 1)
                fn = np.cross(v[I[:, 1]] - v[I[:, 0]], v[I[:, 2]] - v[I[:, 0]])
                if (fn * nv[0]).sum() < 0:
                    I = I[:, [0, 2, 1]]
                self.raw(mat + '_kerb', mat, P, y, np.vstack([nv, nv]), uv, np.tile(col, (2 * n, 1)), I)
            outn = np.stack([-nr[:, 0], np.zeros(n), nr[:, 1]], 1)
            strip(p, h + y0, p, h + y1, outn, 0, y1 - y0)
            if top > 0:
                strip(p, h + y1, p + nr * top, h + y1 + 0.004, np.tile([0.0, 1.0, 0.0], (n, 1)), 0, top)

    def save(self, path):
        out = []
        for (name, mat), lst in sorted(self.parts.items()):
            off, I = 0, []
            for p, n, uv, c, i in lst:
                I.append(i + off)
                off += len(p)
            out.append((name, mat, *[np.vstack([x[j] for x in lst]) for j in range(4)], np.vstack(I)))
        write_glb(path, out)
        return sum(len(m[6]) for m in out)


def tint(base, amp=0.1, seed=0, alpha=None, patches=0.0):
    def f(P):
        n = vnoise(P, 9.0, seed) * 0.6 + vnoise(P, 2.3, seed + 1) * 0.4
        c = np.array(base)[None, :] * (1 + (n - 0.5) * 2 * amp)[:, None]
        if patches:
            q = vnoise(P, 4.0, seed + 7)
            c *= np.where(q > 0.68, 1 - patches, np.where(q < 0.27, 1 + patches * 0.6, 1.0))[:, None]
        a = np.ones(len(P)) if alpha is None else alpha(P)
        return np.concatenate([np.clip(c, 0, 1), a[:, None]], 1)
    return f


def flat(rgba):
    return lambda P: np.tile(rgba, (len(P), 1))


def road_mesh(M, G, R):
    surf, line, c = G['surf'], G['line'], Point(CENTRE)
    asph = surf['asphalt']
    whole = unary_union([asph, G['old_car'].intersection(box(X0, EXT_N0, X1, 901))])
    sh = whole.buffer(-0.12, quad_segs=2)
    shapely.prepare(sh)
    ea = lambda P: np.where(shapely.contains_xy(sh, P[:, 0], P[:, 1]), 1.0, 0.35)
    outer = whole.buffer(-0.45, quad_segs=2).simplify(0.06)
    def grey(P, f=tint((0.86, 0.86, 0.87), 0.07, 11, ea, 0.05)):
        c = f(P)
        c[:, :3] = np.clip(c[:, :3] * (1 + 0.32 * smooth_step((P[:, 1] - 885) / 45))[:, None], 0, 1.22)
        return c
    M.add('asphalt', asph.intersection(outer), grey, cell=1.5)
    M.add('asphalt', asph.difference(outer), grey, cell=3.0)
    cyc = surf['cycle']
    M.add('asphalt', cyc, tint((0.62, 0.62, 0.65), 0.07, 14), 0.004, tag='cycle')
    for k, base in (('concrete_ground', (0.74, 0.72, 0.68)), ('paving', (0.75, 0.73, 0.7)), ('sett', (0.85, 0.84, 0.82))):
        if k in surf:
            M.add(k, surf[k], tint(base, 0.09, 30, None, 0.07), 0.0, 'planar')
    # szuter: koleiny na drogach, rowno na placach
    tracks = unary_union([line[r['key']] for r in R if r['mat'] == 'g_track'])
    pts = np.vstack([densify(np.asarray(l.coords), 0.3) for l in lines_of(tracks)])
    tree = cKDTree(pts)
    gt = surf['g_track']
    tr = unary_union([line[r['key']].buffer(r['w'] / 2) for r in R if r['mat'] == 'g_track'])
    edge = gt.buffer(-0.35)
    shapely.prepare(edge)

    def ruts(P):
        d, _ = tree.query(P)
        k = np.interp(d, [0.0, 0.3, 0.8, 1.2, 2.0], [0.15, 0.55, 1.0, 0.95, 0.7])
        col = tint((0.99, 0.94, 0.86), 0.12, 40)(P)
        col[:, 3] = np.where(shapely.contains_xy(edge, P[:, 0], P[:, 1]), k, k * 0.35)
        return col
    M.add('g_track', gt.intersection(tr), ruts, 0.0, cell=0.9)
    M.add('g_track', gt.difference(tr).intersection(edge), tint((0.9, 0.86, 0.8), 0.14, 41, None, 0.08), 0.0, 'planar', 1.6, 'lot')
    M.add('g_track', gt.difference(tr).difference(edge), tint((0.9, 0.86, 0.8), 0.14, 41, lambda P: np.full(len(P), 0.45)), 0.0, 'planar', 0.8, 'lot')
    # piaszczyste pobocza DW756 / DW764 (poszarpane)
    paved = unary_union([G['main'], asph, cyc, G['old_car']])
    verge = G['main'].buffer(0.75).difference(paved.buffer(-0.02)).difference(unary_union([G['islands'], c.buffer(R_APRON)])).intersection(box(X0, 901, X1, N1))
    mt = G['main'].boundary
    vp = cKDTree(np.vstack([densify(np.asarray(l.coords), 0.3) for l in lines_of(mt)]))

    def va(P):
        d, _ = vp.query(P)
        return np.clip(1.15 - d / 0.65 + (vnoise(P, 0.8, 61) - 0.5) * 0.9, 0, 1) * 0.9
    M.add('g_track', verge, tint((0.93, 0.87, 0.76), 0.12, 60, va), 0.004, 'planar', 1.0, 'paint')

    # pierscien najazdowy z kostki, krawezniki, wyspy
    grey = np.array([0.8, 0.79, 0.76, 1.0])
    M.add('sett', G['apron'], tint((0.9, 0.87, 0.82), 0.12, 50, None, 0.08), 0.055, 'planar', 0.8)
    M.walls('concrete', [LineString(c.buffer(R_APRON, 96).exterior.coords)], -0.04, 0.07, grey, 0.22, c.buffer(R_APRON - 0.3, 96))
    M.walls('concrete', [LineString(c.buffer(R_ISL, 96).exterior.coords)], -0.04, 0.17, grey, 0.2, c.buffer(R_ISL - 0.3, 96))
    for isl in polys_of(G['islands']):
        M.add('paving', isl, tint((0.86, 0.8, 0.73), 0.09, 51), 0.075, 'planar', 0.9)
        M.walls('concrete', [LineString(isl.exterior.coords)], -0.04, 0.09, grey, 0.18, isl)
    markings(M, G, R, paved)
    drain(M, G)


def markings(M, G, R, paved):
    white = flat(np.array([0.82, 0.81, 0.78, 0.92]))
    line, c, isl = G['line'], Point(CENTRE), G['islands']
    road = unary_union([G['surf']['asphalt']]).difference(isl.buffer(0.05))

    def paint(geom, lift=0.007, col=white, on=road):
        M.add('roadpaint', geom.intersection(on), col, lift, 'planar', 2.0, 'paint')

    def stripe(ln, width, dash=None, gap=0.0, start=0.5):
        if ln.length < 0.4:
            return Polygon()
        segs = [(0, ln.length)] if dash is None else [(s, min(s + dash, ln.length)) for s in np.arange(start, ln.length, dash + gap)]
        out = []
        for a, b in segs:
            if b - a > 0.2:
                pts = [ln.interpolate(s) for s in np.linspace(a, b, max(int(b - a) + 2, 2))]
                out.append(LineString(pts).buffer(width / 2, cap_style='flat'))
        return unary_union(out) if out else Polygon()

    keep = unary_union([c.buffer(R_OUT + 0.6), isl.buffer(0.6)])
    north = line['756n']
    drives = unary_union([p for v in G['drive'].values() for p in v]).buffer(0.6)
    # os: podwojna ciagla, przy wjazdach przerywana z jednej strony
    part = north.difference(keep.buffer(4))
    for ln in lines_of(part):
        for off in (-0.13, 0.13):
            o = LineString(offset(densify(ln.coords), off))
            if off > 0:
                paint(stripe(LineString(o).difference(drives.buffer(5)) if False else o, 0.11))
            else:
                paint(stripe(o, 0.11, 6.0, 1.5))
    main_edges = [('756n', 6.6), ('764w', 6.6), ('756s', 7.0)]
    others = {k: line[k].buffer(2.6) for k in line if k.startswith(('756', '764'))}
    for key, w in [(k, 5.0) for k in ('756s_w', '756s_e', '756n_w', '756n_e', '764w_n', '764w_s')] + [('764e_n', 5.2), ('764e_s', 5.2)] + main_edges:
        p = densify(line[key].coords)
        for side in (1, -1):
            o = LineString(offset(p, side * (w / 2 - 0.25)))
            family = key[:4]
            cut = unary_union([keep] + [v.buffer(-0.5) for k, v in others.items() if k != key and (k[:4] == family or k.startswith(family[:3]))])
            o = o.difference(cut)
            for ln in lines_of(o):
                solid = ln.difference(drives)
                for q in lines_of(solid):
                    paint(stripe(q, 0.12))
                for q in lines_of(ln.intersection(drives)):
                    paint(stripe(q, 0.12, 1.0, 1.0))
    for ln in lines_of(line['764w'].difference(keep.buffer(3))):
        paint(stripe(ln, 0.12, 4.0, 8.0))
    # rondo: krawedzie, linia przerywana na wlotach
    arms = unary_union([v.buffer(0.0) for k, v in others.items() if k[-2:] in ('_w', '_e', '_n', '_s')])
    for rad in (R_APRON + 0.25, R_OUT - 0.22):
        ring = LineString(c.buffer(rad, 128).exterior.coords)
        if rad > 20:
            for q in lines_of(ring.difference(arms)):
                paint(stripe(q, 0.14))
            for q in lines_of(ring.intersection(arms)):
                paint(stripe(q, 0.3, 0.5, 0.5, 0.2))
        else:
            paint(stripe(ring, 0.14))
    # obwodki wysp i zakreskowane kliny przed nimi
    for p in polys_of(isl):
        paint(LineString(p.buffer(0.32).exterior.coords).buffer(0.07))
    for tip, to in (((742.0, 902.5), (735.8, 894.0)), ((724.0, 966.3), (713.0, 969.6)), ((787.2, 984.2), (793.6, 995.5)), ((796.6, 918.0), (806.0, 906.0))):
        tip, to = np.array(tip), np.array(to)
        d = to - tip
        L = np.linalg.norm(d)
        d /= L
        n = np.array([-d[1], d[0]])
        wedge = P_([tip + n * 1.5, to + n * 0.1, to - n * 0.1, tip - n * 1.5])
        paint(LineString(wedge.exterior.coords).buffer(0.07))
        bars = [LineString([tip + d * s - n * 2.4 - d * 1.6, tip + d * s + n * 2.4 + d * 1.6]).buffer(0.2, cap_style='flat') for s in np.arange(0.6, L, 1.5)]
        paint(unary_union(bars).intersection(wedge))

    # przejscia rowerowe (czerwone) i przy bramie (biale kwadraty)
    red = flat(np.array([0.33, 0.07, 0.05, 0.85]))

    def crossing(a, b, width, on, redfill=True):
        a, b = np.array(a, float), np.array(b, float)
        d = (b - a) / np.linalg.norm(b - a)
        n = np.array([-d[1], d[0]])
        if redfill:
            paint(LineString([a, b]).buffer(width / 2, cap_style='flat'), 0.009, red, on)
        for side in (-1, 1):
            o = LineString([a + n * side * width / 2, b + n * side * width / 2])
            paint(stripe(o, 0.45, 0.55, 0.55, 0.1), 0.011, white, on)
    on = unary_union([road, G['surf']['cycle']])
    crossing((773.6, 911.2), (783.0, 923.4), 2.6, on)                           # sciezka przez wlot DW764
    s = north.project(Point(912.5, 1213.0))
    mid, a1 = np.array(north.interpolate(s).coords[0]), np.array(north.interpolate(s + 1).coords[0])
    t = a1 - mid
    nr = np.array([t[1], -t[0]]) / np.linalg.norm(t)
    crossing(mid - nr * 3.3, mid + nr * 3.3, 3.0, on)
    g0, g1 = G['gate']
    path = line['cycle']
    hit = path.intersection(G['drive']['asphalt'][0])
    for q in lines_of(hit):
        a, b = np.array(q.coords[0]), np.array(q.coords[-1])
        d = (b - a) / np.linalg.norm(b - a)
        n = np.array([-d[1], d[0]])
        for side in (-1.25, 1.25):
            paint(stripe(LineString([a + n * side, b + n * side]), 0.42, 0.55, 0.6, 0.15), 0.011)
    # rowery na sciezce
    for s in np.arange(30, path.length - 4, 46.0):
        p0, p1 = np.array(path.interpolate(s).coords[0]), np.array(path.interpolate(s + 1).coords[0])
        t = (p1 - p0) / np.linalg.norm(p1 - p0)
        n = np.array([-t[1], t[0]])
        at = lambda u, v: p0 + n * u + t * v
        parts = [Point(at(0, -0.55)).buffer(0.34).difference(Point(at(0, -0.55)).buffer(0.25)),
                 Point(at(0, 0.55)).buffer(0.34).difference(Point(at(0, 0.55)).buffer(0.25)),
                 LineString([at(0, -0.55), at(0.3, -0.1), at(0.3, 0.4), at(0, 0.55)]).buffer(0.045),
                 LineString([at(0.3, -0.1), at(0, 0.1), at(0.3, 0.4)]).buffer(0.045)]
        paint(unary_union(parts), 0.011, white, G['surf']['cycle'])


def drain(M, G):
    """szczelinowe odwodnienie w poprzek wjazdu przed brama: ciemne ramy i stalowe plaskowniki."""
    g0, g1 = G['gate']
    d = (g1 - g0) / np.linalg.norm(g1 - g0)
    n = np.array([d[1], -d[0]])
    if n[0] > 0:
        n = -n                                   # w strone drogi (na zachod)
    L = np.linalg.norm(g1 - g0)
    base = P_([g0 + n * 0.25, g1 + n * 0.25, g1 + n * 1.55, g0 + n * 1.55])
    M.add('paint', base, flat(np.array([0.015, 0.014, 0.012, 1.0])), 0.010, 'planar', 2.0, 'paint')
    bars = [LineString([g0 + d * s + n * 0.3, g0 + d * s + n * 1.5]).buffer(0.035, cap_style='flat') for s in np.arange(0.12, L - 0.05, 0.19)]
    bars += [LineString([g0 + n * o, g1 + n * o]).buffer(0.05, cap_style='flat') for o in (0.28, 0.9, 1.52)]
    M.add('metal', unary_union(bars), flat(np.array([0.22, 0.21, 0.2, 1.0])), 0.022, 'planar', 2.0, 'paint')


# ------------------------------------------------------------------ rastry ziemi
def raster05(geom):
    """maska 1000 x 1200 (0.5 m), wiersz 0 = polnoc."""
    im = Image.new('L', (W * 2, H * 2), 0)
    d = ImageDraw.Draw(im)
    for p in polys_of(geom):
        ring = lambda r: [((x - X0) * 2 - 0.5, (N1 - n) * 2 - 0.5) for x, n in np.asarray(r.coords)]
        m = Image.new('L', im.size, 0)
        md = ImageDraw.Draw(m)
        md.polygon(ring(p.exterior), fill=255)
        for i in p.interiors:
            md.polygon(ring(i), fill=0)
        im.paste(255, (0, 0), m)
    return np.asarray(im) > 0


def ground(G, clear, buildings):
    import cv2
    o = np.asarray(Image.open(f'{BUILD}/orto_region.jpg').convert('RGB'))
    img = cv2.resize(o, (W * 2, H * 2), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(cv2.medianBlur(img, 3), cv2.COLOR_RGB2HSV)
    hu, sa, va = [hsv[..., i].astype(np.float32) for i in range(3)]
    canopy = np.load(f'{BUILD}/canopy05.npy')
    soft = lambda m, s=1.0: ndimage.gaussian_filter(m.astype(np.float32), s)
    surf = G['surf']
    hard_g = unary_union([surf.get(k, Polygon()) for k in ('asphalt', 'cycle', 'concrete_ground', 'paving', 'sett')] + [G['apron'], G['islands']])
    hard = raster05(hard_g)
    gravel = raster05(surf['g_track'])
    island = raster05(Point(CENTRE).buffer(R_ISL - 0.2, 96))
    cl = raster05(clear)
    bld = raster05(unary_union(buildings) if buildings else Polygon())
    forest = soft(canopy > 2.5, 4) * soft(canopy > 2.5, 1)
    forest = np.clip(forest * 1.4, 0, 1)
    sand = soft((sa < 62) & (va > 150) & (canopy < 0.5), 0.8)
    dirt = soft((hu > 7) & (hu < 24) & (sa >= 62) & (va > 140) & (canopy < 0.5), 0.8)
    dry = soft((hu >= 17) & (hu < 34) & (sa > 40) & (va > 115) & (canopy < 0.5), 1.5)
    dry = np.maximum(dry * (1 - sand), island * (0.35 + 0.45 * np.clip(soft(np.random.default_rng(5).random(hard.shape), 3) * 6 - 2.5, 0, 1)))
    forest *= ~island
    sand *= ~island
    dirt *= ~island
    d_hard = ndimage.distance_transform_edt(~hard) * 0.5
    gy, gx = (np.arange(H * 2) + 0.5) / 2, (np.arange(W * 2) + 0.5) / 2
    NX_, NN_ = np.meshgrid(X0 + gx, N1 - gy)
    carve = sample(G['carve'], NX_.ravel(), NN_.ravel()).reshape(NX_.shape)
    noise = ndimage.gaussian_filter(np.random.default_rng(9).random(hard.shape), 2.0)
    noise = np.clip((noise - 0.5) * 7 + 0.5, 0, 1)
    sand = sand * (d_hard < 9)                       # jasne laki dalej od drog to sucha trawa, nie piach
    dry = np.maximum(dry, np.clip(1 - d_hard / 9, 0, 1) * noise * 0.65)
    dirt = np.maximum(dirt * np.where(d_hard < 7, 1.0, 0.4), np.clip(carve / 0.8, 0, 1) * (0.2 + 0.6 * noise))
    verge = np.clip(1 - (d_hard - 0.3) / 0.6, 0, 1) * ~hard * ~island
    # Zielony pas przy drogach. Zachowaj szutrowe wjazdy i pas ziemi na dnie rowu.
    shoulder = np.clip((6.0 - d_hard) / 2.5, 0, 1) * ~(hard | gravel | bld | island)
    sand *= 1 - .96 * shoulder
    dirt *= 1 - .78 * shoulder * np.clip(1.3 - carve, 0, 1)
    dry *= 1 - .64 * shoulder
    track = np.maximum(sand * 0.7, verge * 0.13)
    w_dirt, w_track, w_sand = dirt * (1 - track), np.maximum(track, gravel * 0.9), sand * 0.35
    w_forest = forest * (1 - np.maximum(track, gravel))
    w_dry = dry * (1 - w_forest) * (1 - track) * 0.85
    w_grav = np.maximum(soft(gravel | hard, 0.7), 0) * 0.55
    w_track = w_track * (1 - w_grav)
    total = w_dirt + w_track + w_sand + w_forest + w_dry + w_grav
    k = 1 / np.maximum(total, 1)
    u8 = lambda a: np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)
    dens = np.where(d_hard < 3.2, 128, 225).astype(np.float32)
    dens = np.where(w_forest > 0.4, 60, dens)
    dens *= np.clip(1 - np.maximum(track, soft(dirt, 1)) * 1.3, 0, 1)
    dens = np.maximum(dens, 192 * shoulder)
    dens[island] = 215
    dens *= 1 - soft(hard | gravel | cl | bld, 0.6).clip(0, 1)
    dens[hard | gravel | cl | bld] = 0
    z = np.zeros_like(w_dirt)
    # przy n = 900 maski przechodza plynnie w stare (16 m), poza nowymi nawierzchniami
    fade = 1 - smooth_step((np.arange(H * 2)[::-1] * 0.5 + 0.25) / 16.0)
    fade = fade[:, None] * ~(hard | gravel)
    fade = fade * np.clip((900 - (X0 + (np.arange(W * 2) + 0.5) / 2)) / 8 + 1, 0, 1)[None, :]

    def blend(name, rgb):
        old = np.asarray(Image.open(f'{ROOT}/game/world/{name}.png').convert('RGB'))[0]        # wiersz n = 899.75
        cols = ((X0 + np.arange(W * 2) * 0.5 + 0.25 + 900) * 2).astype(int).clip(0, old.shape[0] - 1)
        out = rgb * (1 - fade[..., None]) + old[cols][None, :, :] * fade[..., None]
        Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).save(f'{OUT}/{name}.png', optimize=True)
    blend('splat0', np.dstack([u8(w_dirt * k), u8(w_track * k), u8(w_sand * k)]).astype(np.float32))
    blend('splat1', np.dstack([u8(w_forest * k), u8(z), u8(w_dry * k)]).astype(np.float32))
    blend('splat2', np.dstack([u8(w_grav * k), u8(z), np.clip(dens, 0, 255).astype(np.uint8)]).astype(np.float32))
    # kolor makro: bez nawierzchni, dachow i cieni koron (wypelnione z otoczenia)
    bad = hard | gravel | cl | bld
    f = img.astype(np.float32)
    f[canopy > 2] = f[canopy > 2] * 0.55 + np.array([78, 92, 56]) * 0.45
    m = (~bad).astype(np.float32)
    a = ndimage.gaussian_filter(f * m[..., None], (3, 3, 0))
    b = ndimage.gaussian_filter(m, 3)
    a2 = ndimage.gaussian_filter(f * m[..., None], (16, 16, 0))
    b2 = ndimage.gaussian_filter(m, 16)
    macro = np.where((b > 0.15)[..., None], a / np.maximum(b, 1e-3)[..., None], a2 / np.maximum(b2, 1e-3)[..., None])
    tint_grass = (.46 * shoulder)[..., None]
    macro = macro * (1 - tint_grass) + np.array([101, 127, 66]) * tint_grass
    mac = np.asarray(Image.fromarray(np.clip(macro, 0, 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)).astype(np.float32)
    oimg = Image.open(f'{ROOT}/game/world/orto.jpg').convert('RGB')
    sc = oimg.width / 1800
    row = np.asarray(oimg.crop((0, 0, oimg.width, max(1, int(sc)))).resize((1800, 1)))[0]
    fd = (1 - smooth_step((np.arange(H)[::-1] + 0.5) / 20.0))[:, None] * np.clip((900 - (X0 + np.arange(W) + 0.5)) / 8 + 1, 0, 1)[None, :]
    cols = (X0 + np.arange(W) + 900).clip(0, 1799)
    mac = mac * (1 - fd[..., None]) + row[cols][None] * fd[..., None]
    Image.fromarray(np.clip(mac + 0.5, 0, 255).astype(np.uint8)).save(f'{OUT}/orto.jpg', quality=86)
    # typ podloza co 1 m
    code = np.zeros((H * 2, W * 2), np.uint8)
    code[w_forest > 0.5] = 4
    code[sand > 0.6] = 8
    code[gravel] = 3
    for key, v in (('asphalt', 1), ('cycle', 1), ('concrete_ground', 7), ('paving', 2), ('sett', 2)):
        if key in surf:
            code[raster05(surf[key])] = v
    code[raster05(unary_union([G['apron'], G['islands']]))] = 2
    Image.fromarray(code[1::2, 1::2]).save(f'{OUT}/surface.png', optimize=True)
    return code, forest


def old_patch(G):
    """pas n 860..900 starego obszaru pod nowymi nawierzchniami: bez trawy 3D, wlasciwy typ podloza."""
    surf = G['surf']
    paved = unary_union([surf['asphalt'], surf['cycle']]).intersection(box(X0, EXT_N0, 900, 900))
    loose = unary_union([surf['g_track']]).intersection(box(X0, EXT_N0, 900, 900))
    out_s, out_g = [], []
    for geom, code in ((paved, 1), (loose, 3)):
        if geom.is_empty:
            continue
        g = geom.buffer(0.3)
        xs, ns = np.meshgrid(np.arange(X0 + 0.5, 900), np.arange(899.5, EXT_N0, -1))
        hit = shapely.contains_xy(geom, xs.ravel(), ns.ravel())
        out_s += [[int(int(900 - n) * 1800 + int(x + 900)), code] for x, n in zip(xs.ravel()[hit], ns.ravel()[hit])]
        xs, ns = np.meshgrid(np.arange(X0 + 0.25, 900, 0.5), np.arange(899.75, EXT_N0, -0.5))
        hit = shapely.contains_xy(g, xs.ravel(), ns.ravel())
        out_g += [int(int((900 - n) * 2) * 3600 + int((x + 900) * 2)) for x, n in zip(xs.ravel()[hit], ns.ravel()[hit])]
    return out_s, out_g


# ------------------------------------------------------------------ rosliny
def plants(G, clear, buildings, T, forest):
    import cv2
    man = json.load(open(f'{ROOT}/game/assets/veg/manifest.json'))['species']
    canopy = np.load(f'{BUILD}/canopy05.npy')
    o = np.asarray(Image.open(f'{BUILD}/orto_region.jpg').convert('RGB'))
    img = cv2.resize(o, (W * 2, H * 2), interpolation=cv2.INTER_AREA)
    val = cv2.blur(cv2.cvtColor(img, cv2.COLOR_RGB2HSV)[..., 2].astype(np.float32), (5, 5))
    paved = unary_union([G['main'], G['old_car'], G['surf']['cycle'], G['surf']['concrete_ground'], G['surf']['asphalt'], G['apron'], G['islands']])
    loose = G['surf']['g_track']
    no_tree = unary_union([paved.buffer(2.6), loose.buffer(1.4), clear.buffer(0.8), unary_union(buildings).buffer(2.5) if buildings else Polygon(),
                           Point(CENTRE).buffer(R_OUT + 3)])
    block = raster05(no_tree)
    rng = np.random.default_rng(17)
    sm = ndimage.gaussian_filter(canopy, 1.0)
    peaks = (sm == ndimage.maximum_filter(sm, 7)) & (sm > 1.3) & ~block
    ys, xs_ = np.nonzero(peaks)
    order = np.argsort(-sm[ys, xs_])
    D_road = ndimage.distance_transform_edt(~raster05(paved)) * 0.5
    cells = {}
    items = []                                       # (sp, vn, x, n, scale, rot)

    def free(x, n, r):
        cx, cn = int(x // 8), int(n // 8)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for a, b in cells.get((cx + i, cn + j), ()):
                    if (a - x) ** 2 + (b - n) ** 2 < r * r:
                        return False
        return True

    def add(sp, vn, x, n, h, record=True):
        v = man[sp]['variants'][vn]
        s = float(np.clip(h / v['height'], 0.35, 1.35))
        items.append((sp, vn, float(x), float(n), s, float(rng.uniform(0, 6.283))))
        if record:
            cells.setdefault((int(x // 8), int(n // 8)), []).append((x, n))

    for k in order:
        r, c = ys[k], xs_[k]
        x, n = X0 + (c + 0.5) / 2 + rng.uniform(-.3, .3), N1 - (r + 0.5) / 2 + rng.uniform(-.3, .3)
        h = float(canopy[max(r - 2, 0):r + 3, max(c - 2, 0):c + 3].max())
        deep = D_road[r, c] > 45 and forest[r, c] > 0.7
        rmin = 6.6 if deep else 4.4 if forest[r, c] > 0.5 else 2.8
        if h < 4:
            rmin = 2.2
        if D_road[r, c] > 130 and forest[r, c] > 0.7:
            rmin = 9.0
        if not free(x, n, rmin):
            continue
        if D_road[r, c] > 25 and float(vnoise(np.array([[x, n]]), 13.0, 77)[0]) < 0.36:
            continue
        h *= float(rng.uniform(0.75, 1.3))
        dark, u = val[r, c] < 92, rng.random()
        if h < 3.8:
            sp, vn = ('osier', 'b') if u < .18 else ('pine', 'young') if u < .62 else ('birch', 'b') if u < .9 else ('osier', 'a')
            h *= 1.15
        elif h < 10:
            sp, vn = ('pine', 'young') if (dark and u < .7) or u < .3 else ('birch', 'b') if u < .75 else ('alder', 'b')
        elif dark:
            sp, vn = ('pine', ('a', 'b')[int(rng.integers(2))]) if u < .62 else ('spruce', 'a') if u < .85 else ('birch', 'a')
        else:
            sp, vn = ('birch', ('a', 'b')[int(rng.integers(2))]) if u < .5 else ('alder', 'a') if u < .72 else ('pine', 'a')
        add(sp, vn, x, n, h * 1.05)
    ntree = len(items)
    # trawa wysoka i chwasty: rowy, skraje placow, wyspa ronda
    low = unary_union([paved.buffer(0.9), loose.buffer(0.5), clear.buffer(0.3), unary_union(buildings).buffer(0.5) if buildings else Polygon()])
    shapely.prepare(low)
    band = paved.buffer(12).difference(low).intersection(box(X0 + 1, 901, X1 - 1, N1 - 1))

    def scatter(area, count, kinds):
        x0, n0, x1, n1 = area.bounds
        shapely.prepare(area)
        pts = np.c_[rng.uniform(x0, x1, count * 40), rng.uniform(n0, n1, count * 40)]
        pts = pts[shapely.contains_xy(area, pts[:, 0], pts[:, 1])][:count]
        for x, n in pts:
            sp, vn, h0, h1 = kinds[int(rng.integers(len(kinds)))]
            add(sp, vn, x, n, float(rng.uniform(h0, h1)), False)

    scatter(band, 1100, [('grass', 'meadow', .45, .9), ('grass', 'lush', .3, .5), ('grass', 'dry', .2, .4), ('herbs', 'dock', .25, .45),
                         ('grass', 'meadow', .4, .8), ('herbs', 'nettle', .4, .9)])
    ax, right, po = G['ditch_mid']
    mid = ax + right * ((4.0 + po - 1.6) / 2)[:, None]
    for q in mid[sample(G['carve'], mid[:, 0], mid[:, 1]) > 0.35][::3]:
        for _ in range(2):
            x, n = q + rng.uniform(-0.9, 0.9, 2)
            sp, vn, h0, h1 = [('grass', 'meadow', .45, .8), ('grass', 'lush', .3, .55), ('grass', 'dry', .2, .4), ('herbs', 'nettle', .3, .65)][int(rng.integers(4))]
            add(sp, vn, x, n, float(rng.uniform(h0, h1)), False)
    scatter(Point(CENTRE).buffer(R_ISL - 0.8, 64), 260, [('grass', 'dry', .18, .34), ('grass', 'dry', .2, .3), ('grass', 'meadow', .25, .5)])
    keys = sorted({(i[0], i[1]) for i in items})
    data, spec, off = [], [], 0
    for sp, vn in keys:
        rows = [i for i in items if i[0] == sp and i[1] == vn]
        x, n = np.array([r[2] for r in rows]), np.array([r[3] for r in rows])
        h = sample(T, x, n) - 0.04
        data.append(np.stack([x, n, h, [r[4] for r in rows], [r[5] for r in rows]], 1).astype('<f4'))
        spec.append(dict(species=sp, variant=vn, offset=off, count=len(rows)))
        off += len(rows)
    np.concatenate(data).tofile(f'{OUT}/veg.bin')
    json.dump(dict(record=['x', 'n', 'h', 'scale', 'rot'], species=spec), open(f'{OUT}/veg.json', 'w'), separators=(',', ':'))
    # pnie przy drogach
    col = []
    for sp, vn, x, n, s, rot in items[:ntree]:
        v = man[sp]['variants'][vn]
        r_, c_ = int((N1 - n) * 2), int((x - X0) * 2)
        if v['height'] * s < 2.8 or v.get('trunkRadius', 0) <= 0 or D_road[min(max(r_, 0), H * 2 - 1), min(max(c_, 0), W * 2 - 1)] > 45:
            continue
        g = float(sample(T, x, n))
        col.append(dict(t='cyl', c=[round(x, 2), round(n, 2)], r=round(max(.07, v['trunkRadius'] * s), 2), h0=round(g - .4, 2),
                        h1=round(g + min(v['height'] * s, 4), 2)))
    print('rosliny', len(items), 'drzewa', ntree, 'pnie', len(col))
    return col


# ------------------------------------------------------------------ barierki, bariery, przepusty, budynki
class Solid:
    def __init__(self):
        self.parts = {}

    def add(self, mat, pos, nrm, uv, rgb, I):
        col = np.tile(np.r_[rgb, 1.0], (len(pos), 1))
        self.parts.setdefault(mat, []).append((pos, nrm, uv, col, I))

    def tube(self, mat, pts, rad, rgb, sides=6):
        """pts: (x, n, h) Nx3."""
        P = np.stack([pts[:, 0], pts[:, 2], -pts[:, 1]], 1)
        t = np.gradient(P, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None] + 1e-9
        up = np.where(np.abs(t[:, 1:2]) > 0.95, np.array([1.0, 0, 0]), np.array([0, 1.0, 0]))
        a = np.cross(up, t)
        a /= np.linalg.norm(a, axis=1)[:, None]
        b = np.cross(t, a)
        ang = np.linspace(0, 2 * math.pi, sides + 1)
        N = a[:, None, :] * np.cos(ang)[None, :, None] + b[:, None, :] * np.sin(ang)[None, :, None]
        V_ = P[:, None, :] + N * rad
        m, k = len(P), sides + 1
        I = []
        for i in range(m - 1):
            for j in range(sides):
                q = i * k + j
                I += [(q, q + 1, q + k + 1), (q, q + k + 1, q + k)]
        uv = np.stack(np.meshgrid(np.arange(k) / k, np.arange(m) * 1.0), -1).reshape(-1, 2)
        self.add(mat, V_.reshape(-1, 3), N.reshape(-1, 3), uv, rgb, np.array(I))

    def box(self, mat, c, ex, ey, ez, rgb):
        """prostopadloscian: srodek (x,y,z) three i polosie."""
        c, ax = np.array(c, float), [np.array(e, float) for e in (ex, ey, ez)]
        for i in range(3):
            for sg in (-1, 1):
                nv = ax[i] * sg
                u, v = ax[(i + 1) % 3], ax[(i + 2) % 3]
                P = np.array([c + nv + u * a + v * b for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
                nn = nv / np.linalg.norm(nv)
                I = np.array([(0, 1, 2), (0, 2, 3)])
                if np.dot(np.cross(P[1] - P[0], P[2] - P[0]), nn) < 0:
                    I = I[:, [0, 2, 1]]
                uv = np.array([(0, 0), (2 * np.linalg.norm(u), 0), (2 * np.linalg.norm(u), 2 * np.linalg.norm(v)), (0, 2 * np.linalg.norm(v))])
                self.add(mat, P, np.tile(nn, (4, 1)), uv, rgb, I)

    def quad(self, mat, pts, rgb, uvs=None):
        P = np.array(pts, float)
        nn = np.cross(P[1] - P[0], P[2] - P[0])
        nn /= np.linalg.norm(nn)
        I = np.array([(0, 1, 2), (0, 2, 3)][:len(P) - 2])
        uv = np.array(uvs if uvs is not None else [(0, 0), (1, 0), (1, 1), (0, 1)])[:len(P)]
        self.add(mat, P, np.tile(nn, (len(P), 1)), uv, rgb, I)

    def save(self, path):
        out = []
        for mat, lst in sorted(self.parts.items()):
            off, I = 0, []
            for p, n, uv, c, i in lst:
                I.append(i + off)
                off += len(p)
            out.append((mat, mat, *[np.vstack([x[j] for x in lst]) for j in range(4)], np.vstack(I)))
        write_glb(path, out)


def structures(G, T, D, buildings):
    S, col = Solid(), []
    line, path = G['line'], G['line']['cycle']
    hT = lambda p: sample(T, p[:, 0], p[:, 1])
    drives = unary_union([p for v in G['drive'].values() for p in v] + [G['lot']])
    carriage = unary_union([G['main'], G['old_car'], G['surf']['cycle'], G['surf']['asphalt']])
    zinc = (0.42, 0.43, 0.44)

    def seg(a, b, r, h0, h1):
        col.append(dict(t='seg', a=[round(float(a[0]), 2), round(float(a[1]), 2)], b=[round(float(b[0]), 2), round(float(b[1]), 2)], r=r,
                        h0=round(float(h0), 2), h1=round(float(h1), 2)))

    def guard(ln):
        for part in lines_of(ln.difference(drives.buffer(2.0)).difference(carriage.buffer(1.1))):
            if part.length < 6:
                continue
            p = densify(np.asarray(part.coords), 2.0)
            h = hT(p)
            for i in range(len(p)):
                S.box('metal', (p[i, 0], h[i] + 0.36, -p[i, 1]), (0.04, 0, 0), (0, 0.4, 0), (0, 0, 0.06), zinc)
            for dy, ex in ((0.66, 0.045), (0.56, 0.015), (0.46, 0.045)):
                S.tube('metal', np.c_[p, h + dy], 0.05, zinc, 4)
            for i in range(len(p) - 1):
                seg(p[i], p[i + 1], 0.12, min(h[i], h[i + 1]) - 0.3, max(h[i], h[i + 1]) + 0.8)

    sw = densify(line['756s_w'].coords, 1.0)
    se = densify(line['756s_e'].coords, 1.0)
    old = densify(line['756s'].coords, 1.0)
    guard(LineString(np.vstack([offset(old, -4.7)[3:-2], offset(sw, -3.8)[2:-4]])))
    guard(LineString(offset(se, 3.8)[6:-5]))
    ang = np.radians(np.linspace(192, 160, 16))                 # zewnetrzny luk ronda od strony placu z autami
    guard(LineString(np.array(CENTRE) + 24.2 * np.stack([np.cos(ang), np.sin(ang)], 1)))
    guard(LineString(offset(densify(line['764e_n'].coords, 1.0), -3.9)[12:]))
    ang = np.radians(np.linspace(150, 95, 16))                  # i od strony polnocno-zachodniej
    guard(LineString(np.array(CENTRE) + 24.4 * np.stack([np.cos(ang), np.sin(ang)], 1)))

    # pomaranczowe barierki miedzy rowem a sciezka (Street View przy Lagowskiej 39)
    orange = (0.82, 0.30, 0.015)
    p = densify(path.coords, 0.5)
    rail = LineString(offset(p, -1.75)).intersection(box(X0, 1048, X1, 1213))
    for part in lines_of(rail.difference(drives.buffer(2.4))):
        L = part.length
        if L < 2.2:
            continue
        n = int(L // 2.15)
        for k in range(n):
            a = np.array(part.interpolate(k * 2.15).coords[0])
            b = np.array(part.interpolate(k * 2.15 + 2.0).coords[0])
            d = b - a
            h = hT(np.array([a, b]))
            u = np.linspace(0, 1, 2)
            at = lambda s, y: np.r_[a + d * s, h[0] + (h[1] - h[0]) * s + y]
            loop = np.array([at(0.0, -0.15), at(0.0, 0.93), at(0.04, 1.03), at(0.1, 1.07), at(0.9, 1.07), at(0.96, 1.03), at(1.0, 0.93), at(1.0, -0.15)])
            S.tube('paint', loop, 0.03, orange)
            S.tube('paint', np.array([at(0.0, 0.5), at(1.0, 0.5)]), 0.025, orange)
        ends = [np.array(part.interpolate(s).coords[0]) for s in np.arange(0, n * 2.15 + 0.01, 4.3)]
        for a, b in zip(ends, ends[1:]):
            h = hT(np.array([a, b]))
            seg(a, b, 0.06, h.min() - 0.3, h.max() + 1.1)

    # przepusty: rura 0.38 m pod zjazdami, widac tylko koniec wystajacy ze skarpy
    ax, right, po = G['ditch_mid']
    mid = ax + right * ((4.0 + po - 1.6) / 2)[:, None]
    deep = sample(G['carve'], mid[:, 0], mid[:, 1]) > 0.55
    conc = (0.42, 0.41, 0.38)
    drives_b = drives.buffer(3.6)
    ends = []
    for k in range(1, len(mid)):
        if deep[k] != deep[k - 1] and drives_b.contains(Point(mid[k])):
            d = mid[k] - mid[k - 1] if deep[k] else mid[k - 1] - mid[k]
            d = d / np.linalg.norm(d)
            q = mid[k]
            if ends and np.hypot(*(q - ends[-1])) < 1.5:
                continue
            ends.append(q)
            y = float(sample(T, *(q + d * 0.10))) + 0.135
            n2 = np.array([-d[1], d[0]])
            ring = lambda rad, along: np.array([np.r_[q + d * along + n2 * rad * math.cos(a), y + rad * math.sin(a)] for a in np.linspace(0, 2 * math.pi, 13)])
            to3 = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)
            o0, o1, i0, i1 = to3(ring(0.19, -0.9)), to3(ring(0.19, 0.12)), to3(ring(0.145, -0.9)), to3(ring(0.145, 0.12))
            for m in range(12):
                for a_, b_, c_, d_, rgb in ((o0[m], o0[m + 1], o1[m + 1], o1[m], conc), (o1[m], o1[m + 1], i1[m + 1], i1[m], conc),
                                            (i1[m], i1[m + 1], i0[m + 1], i0[m], (0.035, 0.03, 0.025))):
                    S.quad('concrete', [a_, b_, c_, d_], rgb)
                    S.quad('concrete', [d_, c_, b_, a_], rgb)
    print('przepusty', len(ends))

    # budynki spoza zakresu modeli recznych: prosta bryla z dachem dwuspadowym
    for b in buildings:
        r = np.array(b.minimum_rotated_rectangle.exterior.coords)[:4]
        e0, e1 = r[1] - r[0], r[2] - r[1]
        if np.linalg.norm(e0) < np.linalg.norm(e1):
            r = np.roll(r, -1, axis=0)
            e0, e1 = r[1] - r[0], r[2] - r[1]
        g = hT(r)
        h0, eave, ridge = float(g.min()) - 0.8, float(g.max()) + 3.4, float(g.max()) + 3.4 + min(np.linalg.norm(e1) * 0.22, 2.6)
        p3 = lambda q, y: (q[0], y, -q[1])
        mid0, mid1 = (r[0] + r[3]) / 2, (r[1] + r[2]) / 2
        wall, roof = (0.72, 0.68, 0.6), (0.2, 0.22, 0.25)
        for i in range(4):
            a, c = r[i], r[(i + 1) % 4]
            L = np.linalg.norm(c - a)
            S.quad('plaster', [p3(c, h0), p3(a, h0), p3(a, eave), p3(c, eave)], wall, [(0, 0), (L, 0), (L, eave - h0), (0, eave - h0)])
            S.quad('plaster', [p3(a, h0), p3(c, h0), p3(c, eave), p3(a, eave)], wall, [(0, 0), (L, 0), (L, eave - h0), (0, eave - h0)])
        over = (e0 / np.linalg.norm(e0)) * 0.3
        half = np.linalg.norm(e1) / 2
        for a, c, m0, m1 in ((r[0], r[1], mid0, mid1), (r[2], r[3], mid1, mid0)):
            d = (c - a) / np.linalg.norm(c - a)
            out = (a - m0) / np.linalg.norm(a - m0)
            q = [p3(a + out * .35 - d * .3, eave - .12), p3(c + out * .35 + d * .3, eave - .12), p3(m1 + d * .3, ridge), p3(m0 - d * .3, ridge)]
            L = np.linalg.norm(c - a)
            for quad in (q, q[::-1]):
                S.quad('roof_metal', quad, roof, [(0, 0), (L, 0), (L, half + .4), (0, half + .4)])
        for a, c, m in ((r[1], r[2], mid1), (r[3], r[0], mid0)):
            for tri in ([p3(a, eave), p3(c, eave), p3(m, ridge)], [p3(c, eave), p3(a, eave), p3(m, ridge)]):
                S.quad('plaster', tri, wall)
        ring = [[round(float(x), 2), round(float(n), 2)] for x, n in r]
        col.append(dict(t='poly', p=ring, h0=round(h0, 2), h1=round(ridge, 2)))
    S.save(f'{OUT}/structures.glb')
    return col


# ------------------------------------------------------------------ calosc
def main():
    os.makedirs(OUT, exist_ok=True)
    sp = f'{ROOT}/data/north_sites.json'
    sites = json.load(open(sp)) if os.path.exists(sp) else {}
    ring = lambda f: f if isinstance(f[0], (list, tuple)) and isinstance(f[0][0], (int, float)) else (f.get('p') or f.get('poly'))
    foot = [P_(ring(f) if not isinstance(f, dict) else (f.get('p') or f.get('poly'))) for f in sites.get('footprints', [])]
    clear = unary_union([P_(c.get('p') or c.get('poly') if isinstance(c, dict) else c) for c in sites.get('clear_plants', [])]
                        + [P_(g['poly']) for g in sites.get('ground', []) if g.get('mat') != 'grass'] or [Polygon()])
    # dopoki agent obiektow nie poda swoich wielokatow: place Orlenu i Kraztransu z orto, tylko na potrzeby roslin
    if not sites.get('ground'):
        clear = unary_union([clear, P_([(912, 1166), (905, 1210), (935, 1220), (990, 1200), (1035, 1160), (1030, 1130), (968, 1125), (912, 1166)]),
                             P_([(822, 1033), (850, 1085), (905, 1100), (975, 1080), (990, 1010), (905, 985), (870, 995)])])
    egib = json.load(open(f'{BUILD}/egib.json'))
    skip = set(sites.get('exclude_buildings', []))
    egib = [b for b in egib if b['id'] not in skip]
    claimed = unary_union(foot + [clear])
    generic = []
    for b in egib:
        g = P_(b['p'])
        c = g.centroid
        if c.y > 960 and c.x > X0 and c.x < X1 + 30 and c.y < N1 + 40 and g.intersection(claimed.buffer(3)).area < 0.1 * g.area and b['rodzaj'] != 'i':
            generic.append(g)
    print('budynki ogolne', [(round(g.centroid.x), round(g.centroid.y)) for g in generic], 'obiektow', len(foot))

    R = roads()
    G = surfaces(R, sites)
    T, D, pidx, dist = terrain(G)
    M = Mesh(D, R)
    road_mesh(M, G, R)
    print('roads tris', M.save(f'{OUT}/roads.glb'))
    code, forest = ground(G, clear, foot + generic)
    surfp, grassp = old_patch(G)
    col = plants(G, unary_union([clear, G['lot']]), foot + generic, T, forest)
    col += structures(G, T, D, generic)
    sc = sites.get('colliders') or []
    if isinstance(sc, str):
        sc = json.load(open(f'{ROOT}/{sc}')) if os.path.exists(f'{ROOT}/{sc}') else []
    col += sc
    print('kolidery obiektow', len(sc))
    json.dump(col, open(f'{OUT}/colliders.json', 'w'), separators=(',', ':'))

    road_list = []
    for r in R:
        p = densify(r['p'], 6.0)
        p = p[(p[:, 0] > X0) & (p[:, 0] < X1) & (p[:, 1] < N1)]
        if len(p) < 2 or r['hw'] == 'cycleway':
            continue
        h = sample(D, p[:, 0], p[:, 1])
        road_list.append(dict(name=r['name'], kind=r['mat'], w=r['w'], hw=r['hw'], p=[[round(float(a), 2), round(float(b), 2), round(float(c), 2)] for (a, b), c in zip(p, h)]))
    ang = np.linspace(0, 2 * math.pi, 40)
    rr = (R_APRON + R_OUT) / 2
    p = np.array(CENTRE) + rr * np.stack([np.cos(ang), np.sin(ang)], 1)
    road_list.append(dict(name='', kind='asphalt', w=5.0, hw='primary', p=[[round(float(a), 2), round(float(b), 2), round(float(sample(D, a, b)), 2)] for a, b in p]))
    json.dump(dict(roads=road_list, buildings=[[[round(float(x), 1), round(float(n), 1)] for x, n in np.asarray(g.exterior.coords)] for g in foot + generic]),
              open(f'{OUT}/map.json', 'w'), separators=(',', ':'))
    # dokad nie wolno siegac starym roslinom i pniom
    cl = unary_union([G['main'].buffer(2.6), G['surf']['asphalt'].buffer(2.0), G['surf']['cycle'].buffer(2.0), G['surf']['g_track'].buffer(1.2)]).intersection(box(X0, EXT_N0, 900, 900)).simplify(0.4)
    meta = dict(rect=[X0, N0, X1, N1], play=[[520, 840, 900, 1368], [520, 932, 1068, 1368]],
                patch=pidx, surfPatch=surfp, grassPatch=grassp,
                clearOld=[[[round(float(x), 1), round(float(n), 1)] for x, n in np.asarray(q.exterior.coords)] for q in polys_of(cl)])
    json.dump(meta, open(f'{OUT}/meta.json', 'w'), separators=(',', ':'))
    print('patch', len(pidx), len(surfp), len(grassp))


if __name__ == '__main__':
    main()

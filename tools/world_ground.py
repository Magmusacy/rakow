"""splat0-2.png, surface.png, orto.jpg, orto_far.jpg, map.json."""
import json, math, os
import numpy as np
import cv2
import shapely
from PIL import Image
from scipy import ndimage
from shapely.geometry import LineString, Polygon, Point, MultiLineString
from shapely.ops import unary_union
from world_common import *
import world_vectors as V
from world_terrain import raster, deck_zone

N = 3600
EMPTY = Polygon()


def polys(pred):
    out = [Polygon(w['p']).buffer(0) for w in V.S if not w.get('node') and not w.get('rel') and len(w['p']) >= 4
           and pred(w['tags']) and np.allclose(w['p'][0], w['p'][-1])]
    rel = {}
    for w in V.S:
        if w.get('rel') and pred(w['tags']) and w.get('role') != 'inner':
            rel.setdefault(w['id'], []).append(LineString(w['p']))
    for v in rel.values():
        out += list(shapely.ops.polygonize(unary_union(v)))
    return unary_union(out) if out else EMPTY


def atomic(path, write):
    """write beside the target and rename: a game loading during a build never reads half a file"""
    t = os.path.join(os.path.dirname(path), '.tmp-' + os.path.basename(path))
    write(t)
    os.replace(t, path)


def M(g):
    return raster(g, 0.5)


def build(R):
    o = ortho20()
    img = cv2.resize(np.ascontiguousarray(o), (N, N), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    H, S_, Vv = [hsv[..., i].astype(np.float32) for i in range(3)]
    H = cv2.medianBlur(H, 5); S_ = cv2.medianBlur(S_, 5)
    Vm = cv2.medianBlur(Vv, 5)
    gray = img.astype(np.float32).mean(2)
    var = cv2.blur(gray * gray, (7, 7)) - cv2.blur(gray, (7, 7)) ** 2
    tex = np.sqrt(np.maximum(var, 0))

    shadow = (Vm < 122) & (H > 82) & (H < 135)
    canopy = (Vm < 140) & (cv2.blur(tex, (9, 9)) > 9) & ((H > 40) | (S_ < 40))
    canopy = cv2.morphologyEx(canopy.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3))) > 0
    dry = (H >= 8) & (H < 34) & (S_ > 22) & (Vm > 128)
    brown = (H < 26) & (S_ > 22) & (Vm > 80) & (Vm <= 165)
    pale = (S_ <= 40) & (Vm > 182)
    sandy = (H >= 8) & (H < 28) & (S_ > 36) & (Vm > 188)

    surf = R['surf']
    car = R['car']
    paved = M(unary_union([surf[k] for k in ('asphalt', 'asphalt_worn', 'sett', 'concrete_ground', 'paving', 'paving_slabs',
                                             'walk', 'walk_red', 'plaza')]))
    bld = M(unary_union(V.FOOTPRINTS))
    wm = M(unary_union([b['geom'] for b in R['bodies']]))
    forest = M(polys(lambda t: t.get('landuse') == 'forest' or t.get('natural') == 'wood'))
    farm = M(polys(lambda t: t.get('landuse') in ('farmland',)))
    meadow = M(polys(lambda t: t.get('landuse') == 'meadow' or t.get('natural') in ('grassland', 'heath')))
    resid = M(polys(lambda t: t.get('landuse') in ('residential', 'grass', 'allotments', 'cemetery', 'orchard', 'flowerbed',
                                                   'religious') or t.get('leisure') in ('park', 'playground', 'pitch')))
    wet = M(polys(lambda t: t.get('natural') == 'wetland')) & ~wm
    scrub = M(polys(lambda t: t.get('natural') == 'scrub'))
    sandarea = M(polys(lambda t: t.get('natural') == 'sand' or t.get('landuse') in ('quarry', 'construction')))
    indus = M(polys(lambda t: t.get('landuse') in ('industrial', 'commercial', 'retail', 'construction')))

    emb = [LineString(w['p']) for w in V.S if not w.get('node') and w['tags'].get('man_made') == 'embankment']
    dike = M(unary_union([l.buffer(11) for l in emb]))
    river = [LineString(c['p']) for c in R['courses'] if c['kind'] == 'river']
    banks = M(unary_union([l.buffer(19) for l in river]))
    near_bld = cv2.dilate(bld.astype(np.uint8), np.ones((21, 21))) > 0
    built = resid | near_bld | indus

    names = ['dirt', 'track', 'sand', 'forest', 'field', 'dry', 'gravel', 'mud']
    W = {k: np.zeros((N, N), np.float32) for k in names}
    blade = np.full((N, N), 205.0, np.float32)

    def put(mask, blade_v=None, **kw):
        """nadpisuje wagi w masce (baza = 0 => bujna trawa)."""
        for k in names:
            W[k][mask] = kw.get(k, 0.0)
        if blade_v is not None:
            blade[mask] = blade_v

    nz = lambda seed, res: cv2.resize(np.random.default_rng(seed).random((res, res)).astype(np.float32), (N, N),
                                      interpolation=cv2.INTER_CUBIC)
    # wysokosc traw (255 = 1.0): laki/waly 0.55-0.9, niekoszone brzegi ogrodow 0.25-0.45, trawniki nisko
    blade[:] = 185
    blade[resid | near_bld] = 45
    blade[(resid | near_bld) & (nz(11, 300) > 0.56)] = 90
    blade[meadow] = 255
    blade[scrub] = 235
    # sucha skoszona trawa: laki i nieuzytki wg koloru
    put(dry & ~built, 175, dry=0.85)
    put(dry & (dike | banks), 190, dry=1.0)
    put(~dry & dike & ~canopy & (S_ < 60) & (Vm > 135), 165, dry=0.55)
    # podworka i ogrody
    put(brown & built & ~canopy, 40, dirt=0.75)
    put(dry & built, 60, dirt=0.45, dry=0.4)
    put(pale & built, 0, gravel=0.85, dirt=0.1)
    put(pale & ~built, 10, sand=0.45, gravel=0.4)
    put(sandy & (sandarea | ~built) & ~dike & ~banks, 0, sand=0.95)
    put(pale & indus, 0, gravel=0.9)
    # pola
    put(farm & (dry | brown), 0, field=0.75, dry=0.25)
    blade[farm & ~(dry | brown)] = 70
    put(forest, 45, forest=0.95)
    put(forest & dry & ~canopy, 90, forest=0.35, sand=0.2 , dry=0.4)
    put(canopy & ~forest & ~built, 120, forest=0.6)
    blade[forest & banks] = 140   # zarosla w miedzywalu
    put(wet, 245, mud=0.3)
    pools = wet & (Vm < 125) & (tex < 6) & ((H < 28) | (H > 88))
    put(pools, 40, mud=1.0)
    k = 1600 / 560
    delta = M(Polygon([(px / k + 320, -370 - py / k) for px, py in
                       [(720, 760), (850, 740), (970, 800), (1035, 950), (940, 1100), (830, 1180), (700, 1210), (690, 1080),
                        (730, 950), (780, 880)]])) & (tex < 22) & (S_ < 90) & ((H < 34) | (Vm > 150))
    put(delta, 10, mud=0.55, sand=0.35)

    flood_tint = plots_and_floodplain(img, W, blade, put, dict(bld=bld, paved=paved, wm=wm, forest=forest, indus=indus, farm=farm, resid=resid,
                                      sand=sandarea, dike=dike, river=river))
    # pobocza nawierzchni
    carm = M(car)
    edge = (cv2.dilate(carm.astype(np.uint8), np.ones((3, 3))) > 0) & ~paved & ~wm
    W['dirt'][edge] = np.maximum(W['dirt'][edge], 0.3)
    W['gravel'][edge] *= 0.35
    W['gravel'][edge] = np.maximum(W['gravel'][edge], 0.06)
    blade[edge] = np.minimum(blade[edge], 80)
    blade[cv2.dilate(carm.astype(np.uint8), np.ones((3, 3))) > 0] = 0
    blade *= 0.82 + 0.3 * nz(13, 400)

    # poszarpane piaszczyste pobocza ulic lokalnych (poza oknem Podole 10)
    streets = [r['line'].buffer(r['w'] / 2 + 1.5) for r in V.ROADS if r['kind'] in ('asphalt', 'asphalt_worn')
               and r['hw'] not in ('primary', 'secondary')]
    dist = cv2.distanceTransform((~carm).astype(np.uint8), cv2.DIST_L2, 3) * 0.5
    jit = cv2.resize(np.random.default_rng(21).random((1200, 1200)).astype(np.float32), (N, N), interpolation=cv2.INTER_CUBIC)
    ragged = M(unary_union(streets)) & (dist > 0) & (dist < (jit - 0.25) * 2.4) & ~paved & ~wm & ~bld
    ragged[int((900 - 45) * 2):int((900 + 85) * 2), int((900 - 45) * 2):int((900 + 60) * 2)] = False
    put(ragged, 0, sand=0.45, dirt=0.35)

    def line_mask(lines, width):
        return M(unary_union([l.buffer(width / 2, quad_segs=3) for l in lines])) if lines else np.zeros((N, N), bool)

    # polne drogi: dwie koleiny, trawa posrodku
    dirt_tracks = [r['line'] for r in V.ROADS if r['kind'] == 'dirt' and r['w'] >= 2 and r['id'] not in (1, 1111529436)]
    paths = [r['line'] for r in V.ROADS if r['kind'] == 'dirt' and r['w'] < 2]
    ruts = []
    for l in dirt_tracks:
        for off in (0.75, -0.75):
            ruts.append(l.simplify(0.2).offset_curve(off))
    put(line_mask(dirt_tracks, 3.0) & ~carm, 80, dry=0.5, dirt=0.15)
    put(line_mask(ruts, 0.7) & ~carm, 0, dirt=0.8, sand=0.15)
    put(line_mask(paths, 1.1) & ~carm, 10, dirt=0.75)
    # droga szutrowa i jej pobocza (pod siatka z przezroczystymi brzegami)
    gr = [r['line'] for r in V.ROADS if r['kind'] == 'g_track']
    gm = M(surf['g_track'])
    put(line_mask(gr, 4.4) & ~paved & ~wm, 75, dry=0.4, dirt=0.15)
    put(gm, 0, track=0.55, gravel=0.15, dirt=0.15)
    mid = line_mask(gr, 0.75) & gm
    put(mid, 80, dry=0.8, track=0.1)

    # Podole 10: ostre, poszarpane szumem granice dwoch klas (udeptana ziemia / trawa), zwir platami,
    # trawa w kepach tylko na obrzezach, dwie koleiny od bramy do tylnej bramy.
    fbm = lambda seed: (nz(seed, 1800) * 0.25 + nz(seed + 1, 900) * 0.3 + nz(seed + 2, 420) * 0.45)
    fine = lambda seed: nz(seed, 2400) * 0.45 + nz(seed + 1, 1400) * 0.55
    wx, wy = (fbm(20) - 0.5) * 4, (fbm(30) - 0.5) * 4          # przemieszczenie w pikselach (0.5 m)
    r0, r1, c0, c1 = int((900 - 30) * 2), int((900 + 75) * 2), int((900 - 35) * 2), int((900 + 45) * 2)
    win = np.zeros((N, N), bool); win[r0:r1, c0:c1] = True
    gx, gy = np.meshgrid(np.arange(c0, c1, dtype=np.float32), np.arange(r0, r1, dtype=np.float32))
    mx, my = gx + wx[r0:r1, c0:c1], gy + wy[r0:r1, c0:c1]
    warp = lambda a: cv2.remap(a, mx, my, cv2.INTER_LINEAR)
    bare = sum(W[k] for k in ('dirt', 'track', 'sand', 'gravel', 'mud')).astype(np.float32)
    bare[r0:r1, c0:c1] = warp(cv2.GaussianBlur(bare, (0, 0), 1.0))
    yard = np.zeros((N, N), np.float32)
    yard[M(Polygon([(9, -12), (16, -15.5), (17, -24), (21.5, -30), (20.5, -41), (15, -45.5), (8.5, -44), (7.5, -34),
                    (9.5, -24)]))] = 1
    yard[M(Polygon([(3.5, -9), (6.5, -8), (10, -18), (8, -23), (2, -19)]))] = 1
    yard[r0:r1, c0:c1] = warp(cv2.GaussianBlur(yard, (0, 0), 1.0))
    edge_n = (fine(62) - 0.5) * 1.5 + (fbm(60) - 0.5) * 0.7
    bare[int((900 + 46) * 2):] = 0                              # za tylna brama tylko trawa i koleiny
    isbare = (np.maximum(bare, yard) + edge_n > 0.5).astype(np.uint8)
    # bez cetek: zasklepiamy male dziury i usuwamy drobne wyspy, zostaje poszarpany brzeg
    el = lambda k: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    isbare = cv2.morphologyEx(cv2.morphologyEx(isbare, cv2.MORPH_CLOSE, el(9)), cv2.MORPH_OPEN, el(5))
    isbare = (isbare > 0) & win & ~bld & ~paved
    grass = win & ~isbare & ~bld & ~paved & ~wm
    put(grass, None, dirt=0.0)
    W['dry'][grass & (fbm(40) > 0.57)] = 0.5
    blade[grass] = 45
    put(isbare, 0, dirt=0.9, gravel=0.05)
    grav = ((fbm(50) + (fine(64) - 0.5) * 0.3 > 0.57) & (yard > 0.5) & isbare).astype(np.uint8)
    put(cv2.morphologyEx(grav, cv2.MORPH_OPEN, el(5)) > 0, 0, gravel=0.35, dirt=0.6)      # zwir: kilka zwartych plam
    inner = cv2.distanceTransform(isbare.astype(np.uint8), cv2.DIST_L2, 5) * 0.5
    route = V.LineString(V.EXIT_PATH)
    route_b = shapely.ops.substring(route, 8, 60)
    # ubita jasna ziemia, zwir, wilgotne ciemne plamy i trawa wchodzaca od brzegow (szum w kilku skalach)
    put(isbare & (fbm(80) + (fine(81) - 0.5) * 0.45 > 0.55), 0, sand=0.42, dirt=0.5, gravel=0.08)
    along = M(route_b.buffer(2.1)) & ~M(route_b.buffer(0.35))
    put(isbare & along & (nz(84, 1100) * 0.6 + fine(85) * 0.4 > 0.52), 0, gravel=0.55, sand=0.2, dirt=0.25)
    # wilgotne plamy: miekkie przejscie i przesuniete wspolrzedne, bez kanciastych laten
    damp = nz(82, 520) * 0.65 + fine(83) * 0.35
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    damp = cv2.remap(damp, xx + (nz(86, 1500) - 0.5) * 9, yy + (nz(87, 1500) - 0.5) * 9, cv2.INTER_LINEAR)
    a = cv2.GaussianBlur(np.clip((damp - 0.555) / 0.13, 0, 1).astype(np.float32), (0, 0), 1.0) * isbare
    for k in names:
        W[k] += (a * {'forest': 0.45, 'mud': 0.3, 'dirt': 0.25}.get(k, 0.0) - a * W[k]).astype(W[k].dtype)
    reach = 0.35 + np.clip(nz(66, 700) - 0.3, 0, 1) * 3.2 + (fine(67) - 0.5) * 1.3
    put(isbare & (inner < reach * 0.55), 90, dry=0.15)          # gesta trawa od brzegu
    put(isbare & (inner >= reach * 0.55) & (inner < reach) & (fine(68) > 0.52), 70, dirt=0.45, dry=0.2)
    # obrzeze siatki podjazdu: pyl i zwir o nieregularnym zasiegu (szum w trzech skalach), bez schodkow
    drive = M(shapely.ops.substring(route, 0, 38).buffer(3.0))
    ddist = cv2.distanceTransform((~M(shapely.ops.substring(route, 0, 38).buffer(0.3))).astype(np.uint8), cv2.DIST_L2, 5) * 0.5
    reach = 1.2 + (fine(70) - 0.5) * 1.3 + (fbm(72) - 0.5) * 1.6 + (nz(74, 700) - 0.5) * 0.8
    put(drive & (ddist < reach) & isbare, 0, gravel=0.3, dirt=0.65)
    front = shapely.ops.substring(route, 0, 47)                  # brama -> podworko
    back = shapely.ops.substring(route, 30, route.length)
    for part in (front, back):
        for off in (0.86, -0.86):
            put(line_mask([part.offset_curve(off)], 0.62) & ~bld & ~paved, 0, dirt=1.0)
    put(line_mask([back], 0.7) & isbare & (fine(69) > 0.4), 0, gravel=0.45, dirt=0.5)      # zwir miedzy koleinami
    mid = line_mask([back], 0.6) & ~bld & ~isbare & (fine(68) > 0.42)
    put(mid, 70, dry=0.45)
    way = next(r['line'] for r in V.ROADS if r['id'] == 1111529436)
    put(line_mask([way], 2.6) & ~bld & ~paved & (edge_n > -0.15), 0, gravel=0.7, dirt=0.25)
    # trawa za krawieznikiem po stronie NW ulicy Podole
    street = next(r['line'] for r in V.ROADS if r['id'] == 225855160)
    if street.coords[0][1] > street.coords[-1][1]:
        street = V.LineString(street.coords[::-1])
    verge = M(street.offset_curve(2.9).buffer(0.55).intersection(shapely.box(-20, 10.5, 30, 60))) & ~bld & ~paved
    put(verge, 120, dry=0.2)

    under = M(unary_union([LineString(d['p']).buffer(d['width'] / 2 + 2.5, cap_style='flat') for d in V.DECKS]))
    under &= M(deck_zone())
    put(under & ~wm, 0, forest=0.75, mud=0.25)   # pod mostem mokra, ciemna ziemia, nie nawierzchnia
    paved = paved & ~under
    put(paved, 0, gravel=0.8, dirt=0.2)
    put(bld, 0, dirt=0.7, gravel=0.2)
    # brzeg wg tej samej linii wody co rzezba terenu: mokre ciemne bloto, dalej trawa
    sd = cv2.resize(R['sd'].astype(np.float32), (N, N), interpolation=cv2.INTER_LINEAR)
    wet_n = sd + (nz(90, 1400) - 0.5) * 0.7
    shore = (wet_n > -0.75) & (sd <= 0.25) & ~paved & ~bld
    put(sd > 0.25, 0, mud=1.0)
    put(shore, 25, mud=0.55, forest=0.45)
    blade[cv2.dilate(bld.astype(np.uint8), np.ones((3, 3))) > 0] = 0

    # row przy moscie na Koscielnej: trawiaste dno i skarpy
    ditch_p = next(Polygon(q['p']) for q in V.S if q['id'] == V.DRY_DITCH and not q.get('node'))
    ditch = M(ditch_p.buffer(2.5)) & ~paved & ~wm & ~bld
    put(ditch, 110, dry=0.15)
    put(M(ditch_p.buffer(-0.9)) & ditch & (nz(63, 1400) > 0.55), 90, mud=0.3, dry=0.2)

    # miekkie krawedzie + lekkie poszarpanie (w oknie Podole prawie bez rozmycia)
    for k in names:
        crisp = cv2.GaussianBlur(W[k][r0:r1, c0:c1], (0, 0), 0.45)
        W[k] = cv2.GaussianBlur(W[k], (0, 0), 0.9)
        W[k][r0:r1, c0:c1] = crisp
    tot = sum(W.values())
    scale = np.where(tot > 1, 1 / np.maximum(tot, 1e-6), 1)
    for k in names:
        W[k] = np.clip(W[k] * scale * 255, 0, 255)
        W[k] = (np.round(W[k] / 6) * 6).clip(0, 255).astype(np.uint8)
    blade = cv2.GaussianBlur(blade, (0, 0), 0.7)
    blade[paved | wm | bld] = 0
    blade = (np.round(blade / 15) * 15).clip(0, 255).astype(np.uint8)
    for i, chans in enumerate([(W['dirt'], W['track'], W['sand']), (W['forest'], W['field'], W['dry']), (W['gravel'], W['mud'], blade)]):
        atomic(f'{OUT}/splat{i}.png', lambda t: Image.fromarray(np.stack(chans, 2)).save(t, optimize=False, compress_level=9))

    surface_png(R, forest, farm, wet, wm, W)
    red = ((H < 9) | (H > 168)) & (S_ > 60)
    near = cv2.dilate(bld.astype(np.uint8), np.ones((31, 31))) > 0
    junk = ((red | (Vm > 212) | ((S_ < 25) & (Vm > 185))) & near) | (tex > 34) & near
    ortho_maps(R, img, shadow | junk, canopy, forest, paved, bld, wm, pale, flood_tint)
    map_json(R)


def plots_and_floodplain(img, W, blade, put, m):
    """ogrody i pola wg granic dzialek; laki nad Czarna zielone, suche tylko platami na skarpach walow.
    Okno Podole 10 (x -45..60, n -85..45) pozostaje bez zmian. Zwraca (kolor, waga) dla orto."""
    nz = lambda seed, res: cv2.resize(np.random.default_rng(seed).random((res, res)).astype(np.float32), (N, N),
                                      interpolation=cv2.INTER_CUBIC)
    bld, paved, wm, forest = m['bld'], m['paved'], m['wm'], m['forest']
    lock = np.zeros((N, N), bool)
    lock[int((900 - 45) * 2):int((900 + 85) * 2), int((900 - 45) * 2):int((900 + 60) * 2)] = True
    land = ~lock & ~paved & ~wm & ~bld & ~forest
    col = np.zeros((N, N, 3), np.uint8)
    cw = np.zeros((N, N), np.float32)
    def paint(mask, rgb):
        col[mask] = rgb
        cw[mask] = 1
    LAWN, MEADOW, FIELD, BED, YARD, STUB = (84, 108, 56), (100, 114, 62), (116, 96, 74), (100, 90, 64), (116, 108, 92), (126, 118, 78)

    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    if not os.path.exists(f'{CACHE}/parcels_all.json'):
        import world_parcels
        world_parcels.main()
    parcels = json.load(open(f'{CACHE}/parcels_all.json'))
    lab = np.zeros((N, N), np.int32)
    rings = [np.array(r, float) for r in parcels]
    pix = [np.round(np.stack([(r[:, 0] + 900) * 2, (900 - r[:, 1]) * 2], 1) * 16).astype(np.int32) for r in rings]
    for i, p in enumerate(pix):
        cv2.fillPoly(lab, [p], i + 1, lineType=cv2.LINE_8, shift=4)
    ind = m['indus'] | m['sand']
    open_land = land & ~ind
    # domyslnie (drogi, dzialki bez danych): zielona darn
    put(open_land, 90)
    paint(open_land, MEADOW)
    rng = np.random.default_rng(77)
    boxes = ndimage.find_objects(lab, len(rings))
    # Street View shows mown grass along the streets and inside built-up plots (the parcel imagery reads brown there
    # because it was flown over bare ground); soil is kept for real fields, and zone files add their own "dirt" patches
    streets = [r['line'].buffer(r['w'] / 2 + 12) for r in V.ROADS
               if r['kind'] in ('asphalt', 'asphalt_worn', 'sett', 'concrete_ground') and r['hw'] not in ('footway', 'path', 'cycleway', 'track')]
    roadside = M(unary_union(streets))
    near = cv2.dilate(bld.astype(np.uint8), np.ones((9, 9))) > 0
    far_b = cv2.distanceTransform((~bld).astype(np.uint8), cv2.DIST_L2, 3) * 0.5
    Y, X = np.mgrid[0:N, 0:N].astype(np.float32)
    for i, sl in enumerate(boxes):
        if sl is None:
            continue
        inside = lab[sl] == i + 1
        mask = inside & open_land[sl]
        if mask.sum() < 30:
            continue
        med = np.median(hsv[sl][mask], axis=0)
        brown = med[0] < 24 and med[1] > 30 and med[2] < 172
        tan = med[0] < 32 and med[1] > 30
        r = rng.random()
        def set_(sub, bl, rgb, **kw):
            for k in W:
                W[k][sl][sub] = kw.get(k, 0.0)
            blade[sl][sub] = bl
            col[sl][sub] = rgb
        # os dluzsza dzialki: grzadki i zagony wzdluz niej
        ring = rings[i]
        seg = np.diff(ring, axis=0)
        e = seg[np.argmax(np.hypot(*seg.T))]
        t = e / (np.linalg.norm(e) + 1e-9)
        across = X[sl] * t[1] + Y[sl] * t[0]          # w pikselach (wiersz = -n)
        # a real field: mapped as farmland, or open country well away from houses
        real = m['farm'][sl][mask].mean() > 0.5 or (m['resid'][sl][mask].mean() < 0.2 and np.median(far_b[sl][mask]) > 60 and roadside[sl][mask].mean() < 0.1)
        away = mask & ~roadside[sl] & (far_b[sl] > 15)
        if (inside & bld[sl]).any():
            set_(mask, 40, LAWN)
            back = mask & (far_b[sl] > 9) & ~roadside[sl]
            if r < 0.3:
                set_(back, 120, MEADOW)
            yard = mask & near[sl] & ~roadside[sl]
            set_(yard, 12, YARD, dirt=0.3, gravel=0.2)
        elif real and (brown or (tan and r < 0.4)):
            set_(mask, 60, MEADOW)
            set_(away, 0, FIELD, field=0.9)
            set_(away & (np.mod(across, 7.0) < 1.0), 8, FIELD, field=0.6, dirt=0.2)
        elif real and tan and r < 0.6:
            set_(mask, 60, MEADOW)
            set_(away, 35, STUB, dry=0.45, field=0.2)
        else:
            set_(mask, 85 + int(r * 70), MEADOW if r < 0.8 else LAWN)
    # miedze na granicach dzialek
    b = np.zeros((N, N), bool)
    b[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    b[1:] |= lab[1:] != lab[:-1]
    put(b & open_land, 165, dry=0.3, dirt=0.12)

    # miedzywale i waly: zielona laka, turzyce przy wodzie, sucha wysoka trawa tylko platami na skarpach
    corridor = M(unary_union([l.buffer(55) for l in m['river']]))
    near_house = cv2.dilate(bld.astype(np.uint8), np.ones((41, 41))) > 0
    fz = ((corridor & ~near_house) | m['dike']) & ~lock & ~paved & ~wm & ~bld
    meadow = fz & ~forest
    put(meadow, 100)
    paint(meadow, (92, 112, 58))
    blade[meadow & (nz(14, 150) > 0.55)] = 140
    dw = cv2.distanceTransform((~wm).astype(np.uint8), cv2.DIST_L2, 3) * 0.5
    sedge = meadow & (dw < 3.0) & (nz(15, 600) > 0.35)
    put(sedge, 205, mud=0.2)
    paint(sedge, (80, 98, 50))
    patch = nz(16, 260) * 0.7 + nz(17, 700) * 0.3
    slope = m['dike'] & meadow
    if slope.any():
        dryp = slope & (patch > np.quantile(patch[slope], 0.72))
        put(dryp, 185, dry=0.85)
        paint(dryp, (140, 126, 82))
    put(fz & forest, 120, forest=0.3)
    paint(fz & forest, (78, 94, 54))
    return col, cv2.GaussianBlur(cw, (0, 0), 1.0)


def surface_png(R, forest, farm, wet, wm, W):
    s = np.zeros((N, N), np.uint8)
    s[forest] = 4
    s[farm & (W['field'] > 90)] = 5
    s[wet] = 9
    s[W['sand'] > 150] = 8
    s[(W['gravel'] > 120) | (W['track'] > 90) | (W['dirt'] > 120)] = 3
    surf = R['surf']
    for keys, v in ((('g_track',), 3), (('concrete_ground', 'paving_slabs', 'plaza'), 7), (('paving', 'walk', 'walk_red', 'sett'), 2),
                    (('asphalt', 'asphalt_worn'), 1)):
        s[M(unary_union([surf[k] for k in keys]))] = v
    s[M(V.LineString(V.EXIT_PATH).buffer(1.5)) & ((s == 0) | (s == 5))] = 3
    s[wm] = 6
    decks = unary_union([LineString(d['p']).buffer(d['width'] / 2, cap_style='flat') for d in V.DECKS])
    s[M(decks) & wm] = 2
    s[M(decks.intersection(R['car']))] = 1
    atomic(f'{OUT}/surface.png', lambda t: Image.fromarray(s[1::2, 1::2]).save(t, compress_level=9))


def grade(a):
    """usuniecie mgielki i lekkie ocieplenie."""
    a = (a.astype(np.float32) - np.array([25, 26, 33], np.float32)) * np.array([1.0, 1.04, 1.0], np.float32)
    lum = a @ np.array([0.3, 0.59, 0.11], np.float32)
    a = lum[..., None] + (a - lum[..., None]) * 1.18
    return np.clip(a, 0, 255).astype(np.uint8)


def ortho_maps(R, img, shadow, canopy, forest, paved, bld, wm, pale, plots):
    n = 2048
    small = cv2.resize(img, (n, n), interpolation=cv2.INTER_AREA).astype(np.float32)
    bad = shadow | (canopy & ~forest) | paved | (cv2.dilate(bld.astype(np.uint8), np.ones((9, 9))) > 0) | wm
    bad = cv2.dilate(bad.astype(np.uint8), np.ones((5, 5)))
    good = 1.0 - (cv2.resize(bad.astype(np.float32), (n, n), interpolation=cv2.INTER_AREA) > 0.2)
    good = good.astype(np.float32)
    fill = np.zeros_like(small)
    have = np.zeros((n, n), np.float32)
    for sig in (2.5, 7, 20, 60):
        num = cv2.GaussianBlur(small * good[..., None], (0, 0), sig)
        den = cv2.GaussianBlur(good, (0, 0), sig)
        w = np.clip(den / 0.12, 0, 1) * (1 - have)
        fill += num / np.maximum(den, 1e-5)[..., None] * w[..., None]
        have += w
    fill += np.median(small[good > 0], axis=0) * (1 - have)[..., None]
    soft = cv2.GaussianBlur(good, (0, 0), 1.5)[..., None]
    out = small * soft + fill * (1 - soft)
    # las: korony -> kolor dna lasu z lekka zmiennoscia korony
    fm = cv2.GaussianBlur(cv2.resize(forest.astype(np.float32), (n, n)), (0, 0), 3)[..., None]
    lum = cv2.GaussianBlur(small.mean(2), (0, 0), 3)[..., None]
    floor = np.array([104, 108, 98], np.float32) * np.clip(0.55 + lum / 210, 0.7, 1.3)
    out = out * (1 - fm) + floor * fm
    out = cv2.GaussianBlur(out, (0, 0), 1.2)
    out = grade(out).astype(np.float32)
    col, w = plots                                     # kolor dzialek: proste granice, bez plam
    col = cv2.resize(col, (n, n), interpolation=cv2.INTER_NEAREST).astype(np.float32)
    w = cv2.resize(w, (n, n), interpolation=cv2.INTER_LINEAR)[..., None] * 0.82
    var = cv2.GaussianBlur(out.mean(2), (0, 0), 2)
    col *= np.clip(var / (cv2.GaussianBlur(var, (0, 0), 25) + 1), 0.85, 1.15)[..., None]
    out = out * (1 - w) + col * w
    # Podole 10: plaskie tlo bez jasnych plam z orto (strukture daja warstwy splat); row przy moscie zielony
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    X, Nn = xx * 1800 / n - 900, 900 - yy * 1800 / n
    fw = (np.clip(np.minimum(X + 35, 45 - X) / 8, 0, 1) * np.clip(np.minimum(Nn + 75, 2 - Nn) / 8, 0, 1))[..., None] * 0.85
    out = out * (1 - fw) + np.array([96, 98, 78], np.float32) * fw
    wet = np.zeros((n, n), np.float32)
    for d_ in V.DECKS:
        g = LineString(d_['p']).buffer(d_['width'] / 2 + 2.5, cap_style='flat').intersection(deck_zone())
        for q in getattr(g, 'geoms', [g]):
            if not q.is_empty:
                cv2.fillPoly(wet, [np.round((np.asarray(q.exterior.coords) + (900, -900)) * (n / 1800, -n / 1800)).astype(np.int32)], 1.0)
    wet = cv2.GaussianBlur(wet, (0, 0), 1.2)[..., None]
    out = out * (1 - wet) + np.array([30, 27, 20], np.float32) * wet
    ditch = next(Polygon(q['p']) for q in V.S if q['id'] == V.DRY_DITCH and not q.get('node')).buffer(3.0)
    dm = np.zeros((n, n), np.float32)
    cv2.fillPoly(dm, [np.round((np.asarray(ditch.exterior.coords) + (900, -900)) * (n / 1800, -n / 1800)).astype(np.int32)], 1.0)
    dm = cv2.GaussianBlur(dm, (0, 0), 1.5)[..., None]
    out = out * (1 - dm) + np.array([92, 108, 68], np.float32) * dm
    atomic(f'{OUT}/orto.jpg', lambda t: Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(t, quality=88))
    far = np.asarray(Image.open(f'{RAW}/orto_far.jpg').convert('RGB').resize((n, n), Image.LANCZOS))
    atomic(f'{OUT}/orto_far.jpg', lambda t: Image.fromarray(grade(far)).save(t, quality=82))


def map_json(R):
    rd = lambda a, d=2: np.round(a, d).tolist()
    roads = []
    for r, h in zip(V.ROADS, R['prof']):
        ln = LineString(np.c_[r['p'], h]) if len(h) > 1 else None
        if ln is None:
            continue
        s = np.asarray(ln.simplify(0.2).coords)
        # simplify liczy w XY, wysokosc dogeszczamy co ~8 m
        out = [s[0]]
        for a, b in zip(s, s[1:]):
            k = int(math.hypot(*(b - a)[:2]) // 8) + 1
            for t in np.linspace(0, 1, k + 1)[1:]:
                q = a + (b - a) * t
                proj = ln.project(Point(q[:2]))
                out.append([q[0], q[1], ln.interpolate(proj).z])
        roads.append(dict(name=r['name'], kind=r['kind'], hw=r['hw'], w=r['w'], ref=r['ref'], oneway=r['oneway'],
                          bridge=r['bridge'], p=rd(np.array(out))))
    for ro in V.ROUNDABOUTS:
        a = np.linspace(0, 2 * math.pi, 65)
        rad = (ro['r_in'] + ro['r_out']) / 2
        p = np.array(ro['c']) + rad * np.stack([np.cos(a), np.sin(a)], 1)
        r_, c_ = rc(p[:, 0], p[:, 1])
        h = ndimage.map_coordinates(R['D'], [r_, c_], order=1)
        roads.append(dict(name='rondo', kind='asphalt', hw='primary', w=ro['r_out'] - ro['r_in'], ref='764', oneway=True,
                          bridge=False, p=rd(np.c_[p, h])))
    decks = []
    for d in V.DECKS:
        i = next(k for k, x in enumerate(V.ROADS) if x['id'] == d['road'])
        h = R['prof'][i]
        p = V.ROADS[i]['p']
        poly = LineString(p).buffer(d['width'] / 2, cap_style='flat', join_style='mitre').simplify(0.15)
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        ss = np.linspace(0, s[-1], max(int(s[-1] / 3) + 2, 2))
        prof = np.c_[np.interp(ss, s, p[:, 0]), np.interp(ss, s, p[:, 1]), np.interp(ss, s, h)]
        rows = []
        for q in prof:
            r_, c_ = rc(q[0], q[1])
            rows.append(round(float(ndimage.map_coordinates(R['dtm'], [[r_], [c_]], order=1)[0]), 2))
        decks.append(dict(name=d['name'], poly=rd(np.asarray(poly.exterior.coords)[:-1]), profile=rd(prof, 3),
                          width=round(d['width'], 2), road_w=d['w'], sidewalk=list(d['sw']), sidewalk_h=0.11,
                          thickness=0.8, ground=rows))
    rivers = [dict(kind=c['kind'], w=c['width'], p=rd(np.c_[c['p'], c['level']][::4])) for c in R['courses']]
    water = [rd(np.asarray(g.exterior.coords), 1) for b in R['bodies'] for g in [b['geom']] if g.geom_type == 'Polygon']
    buildings = [rd(np.asarray(b.exterior.coords)[:-1], 1) for b in (V.EGIB or V.BUILDINGS) if b.geom_type == 'Polygon'
                 and max(map(abs, b.bounds)) < 900]
    poi = [('Podole 10', 23, -21), ('Brama Podole 10', 3.35, 3.85), ('Kościół Św. Trójcy', -105, 181), ('Rynek (Plac Wolności)', 64, 178),
           ('Fontanna', *V.FOUNTAIN), ('Rondo południowe', *V.ROUNDABOUTS[0]['c']), ('Rondo północne', *V.ROUNDABOUTS[1]['c']),
           ('Skrzyżowanie DW756', 362, 24)]
    for d in V.DECKS:
        c = d['p'][len(d['p']) // 2]
        if np.abs(c).max() < 900:
            poi.append((d['name'].replace('Koscielnej', 'Kościelnej'), c[0], c[1]))
    for w in V.S:
        t = w['tags']
        if w.get('node') and t.get('name') and np.abs(w['p'][0]).max() < 900 and ('shop' in t or 'amenity' in t or 'historic' in t):
            poi.append((t['name'], *w['p'][0]))
    js = dict(roads=roads, rivers=rivers, water=water, buildings=buildings, decks=decks,
              poi=[dict(name=a, x=round(float(x), 1), n=round(float(n), 1)) for a, x, n in poi],
              roundabouts=V.ROUNDABOUTS, fountain=list(V.FOUNTAIN),
              spawn=dict(x=2.0, n=14.0, heading_to=[3.35, 3.85]))
    json.dump(js, open(f'{OUT}/map.json', 'w'), separators=(',', ':'), ensure_ascii=False)

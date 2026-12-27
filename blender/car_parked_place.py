"""Place parked vehicles: cars read off the ortho -> game/world/parked.json + data/build/colliders_parked.json.
Run: .venv/bin/python blender/car_parked_place.py [overlay_dir]"""
import json, math, os, sys, random
import numpy as np
from PIL import Image, ImageDraw

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = lambda p: json.load(open(os.path.join(R, p)))
random.seed(7)

SIZE = {"hatch": (4.06, 1.72, 1.49), "sedan": (4.63, 1.79, 1.47), "estate": (4.68, 1.78, 1.52), "suv": (4.53, 1.87, 1.73),
        "van": (5.28, 2.00, 2.37), "tractor": (3.49, 2.08, 2.61)}          # length, body width, height

# crop = (centre x, centre n, half size) of a 1400 px view; entries (px, py, nose compass bearing[, kind])
SITES = [
    ("rynek NE", (90, 215, 30), [(265, 275, 25), (330, 320, 25), (385, 375, 25), (465, 460, 25), (555, 590, 25), (640, 655, 25), (715, 695, 25), (760, 765, 25),
                                 (840, 830, 25), (905, 905, 25), (950, 930, 20, "van"), (1025, 975, 30), (590, 868, 128), (690, 845, 128)]),
    ("rynek E", (115, 175, 30), [(625, 215, 35), (650, 320, 35), (720, 390, 35), (805, 445, 35), (990, 620, 25), (1040, 775, 45), (1095, 815, 45), (1210, 870, 50), (1100, 1180, 50), (1195, 1118, 50)]),
    ("rynek SE", (100, 128, 32), [(865, 630, 130), (940, 555, 130), (985, 515, 130), (1030, 460, 130), (680, 815, 130), (450, 1050, 130)]),
    ("rynek NW", (10, 215, 35), [(1030, 440, 295), (985, 485, 295), (935, 560, 295), (885, 670, 295), (805, 765, 295), (780, 815, 295), (675, 975, 295), (545, 1215, 270, "van"), (455, 1290, 300)]),
    ("rynek N shops", (40, 255, 40), [(945, 785, 25), (1008, 822, 25), (1062, 866, 25), (670, 855, 105), (160, 210, 120), (1240, 1085, 35)]),
    ("rynek SW", (62, 180, 80), [(252, 943, 200, "van"), (271, 968, 200), (635, 1260, 40)]),
    ("church", (-110, 150, 50), [(345, 705, 25), (383, 723, 25), (421, 741, 25), (497, 777, 25), (535, 795, 25), (611, 831, 25), (245, 960, 290), (260, 1005, 290)]),
    ("OSP", (72, 20, 35), [(760, 350, 320, "van"), (720, 265, 320), (940, 975, 35, "van"), (1290, 860, 15)]),
    ("urzad", (330, 140, 50), [(122, 368, 130), (148, 402, 130), (172, 436, 130), (835, 340, 75, "van"), (812, 272, 70), (695, 885, 155), (765, 842, 155), (835, 800, 155)]),
    ("school", (660, 710, 60), [(690, 150, 30), (730, 178, 30), (780, 152, 30), (808, 172, 30), (830, 200, 30), (856, 218, 30), (880, 285, 30), (912, 298, 30), (942, 296, 30),
                                (550, 312, 20), (1125, 465, 30), (1163, 478, 30), (1240, 535, 30), (1320, 585, 30), (1352, 603, 30)]),
    ("yards", (180, 110, 60), [(470, 310, 340), (955, 970, 10)]),
    ("yards S", (-40, -250, 70), [(750, 520, 40), (706, 578, 40), (665, 632, 40)]),
    ("yards N", (-45, -10, 55), [(1300, 45, 70), (1335, 145, 140), (1155, 182, 10)]),
    ("farm", (-40, -250, 70), [(905, 655, 40, "tractor")]),
]

KINDS = ["hatch"] * 26 + ["sedan"] * 22 + ["estate"] * 27 + ["suv"] * 15 + ["van"] * 5
COLORS = [((0.42, 0.44, 0.46), 24), ((0.66, 0.66, 0.64), 18), ((0.12, 0.13, 0.14), 17), ((0.016, 0.017, 0.020), 15),
          ((0.030, 0.060, 0.135), 11), ((0.20, 0.022, 0.020), 8), ((0.045, 0.095, 0.070), 6)]

M = J("game/world/map.json")
ROUTE = J("data/build/route_podole.json")["route"]
DTM = np.load(os.path.join(R, "data/build/dtm.npy"))


def ground(x, n):
    c, r = x + 900, 900 - n
    i, j = int(r), int(c)
    fr, fc = r - i, c - j
    a = DTM[i, j] * (1 - fc) + DTM[i, j + 1] * fc
    b = DTM[i + 1, j] * (1 - fc) + DTM[i + 1, j + 1] * fc
    return float(a * (1 - fr) + b * fr)


def seg_d(p, a, b):
    ax, ay = a[0], a[1]
    bx, by = b[0], b[1]
    dx, dy = bx - ax, by - ay
    t = 0 if dx == dy == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def inside(p, poly):
    x, y = p
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[j][0], poly[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


# obstacles
OBST = []
for f in ("village", "landmarks", "props", "fences", "podole", "veg"):
    p = f"data/build/colliders_{f}.json"
    if os.path.exists(os.path.join(R, p)):
        for o in J(p):
            if o["t"] == "poly":
                xs = [q[0] for q in o["p"]]
                ys = [q[1] for q in o["p"]]
                bb = (min(xs), min(ys), max(xs), max(ys))
            elif o["t"] == "seg":
                r = o.get("r", 0.1)
                bb = (min(o["a"][0], o["b"][0]) - r, min(o["a"][1], o["b"][1]) - r, max(o["a"][0], o["b"][0]) + r, max(o["a"][1], o["b"][1]) + r)
            else:
                bb = (o["c"][0] - o["r"], o["c"][1] - o["r"], o["c"][0] + o["r"], o["c"][1] + o["r"])
            OBST.append((bb, o, f))
for b in M["buildings"]:
    xs = [q[0] for q in b]
    ys = [q[1] for q in b]
    OBST.append(((min(xs), min(ys), max(xs), max(ys)), {"t": "poly", "p": b}, "egib"))

ROADS = []
for r in M["roads"]:
    hw, w = r["hw"], r.get("w", 4)
    if hw in ("footway", "path", "steps", "cycleway", "pedestrian"):
        clear = 0.9
    else:
        clear = 1.6 if w < 5 else min(w / 2, 3.6) + 0.05
    for a, b in zip(r["p"], r["p"][1:]):
        ROADS.append((a, b, clear))
WATER = M["water"]


def footprint(x, n, b, kind, pad):
    L, W, _ = SIZE[kind]
    fx, fn = math.sin(math.radians(b)), math.cos(math.radians(b))
    rx, rn = fn, -fx
    hl, hw = L / 2 + pad, W / 2 + pad
    pts = []
    nl, nw = int(2 * hl / 0.3) + 1, int(2 * hw / 0.3) + 1
    for i in range(nl + 1):
        for j in range(nw + 1):
            a, c = -hl + 2 * hl * i / nl, -hw + 2 * hw * j / nw
            pts.append((x + fx * a + rx * c, n + fn * a + rn * c))
    corners = [(x + fx * a + rx * c, n + fn * a + rn * c) for a, c in ((hl, hw), (hl, -hw), (-hl, -hw), (-hl, hw))]
    return pts, corners


def problem(x, n, b, kind, placed):
    pts, _ = footprint(x, n, b, kind, 0.15)
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
    for a, c, clear in ROADS:
        if min(a[0], c[0]) - clear > x1 or max(a[0], c[0]) + clear < x0 or min(a[1], c[1]) - clear > y1 or max(a[1], c[1]) + clear < y0:
            continue
        if any(seg_d(p, a, c) < clear for p in pts):
            return "road"
    if any(seg_d(p, a, c) < 25 for a, c in zip(ROUTE, ROUTE[1:]) for p in pts):
        return "route"
    g = ground(x, n)
    for bb, o, src in OBST:
        if bb[0] > x1 + 0.3 or bb[2] < x0 - 0.3 or bb[1] > y1 + 0.3 or bb[3] < y0 - 0.3:
            continue
        if o.get("h0", -1e9) > g + 1.8 or o.get("h1", 1e9) < g + 0.15:
            continue
        for p in pts:
            if o["t"] == "poly":
                if inside(p, o["p"]):
                    return src
            elif o["t"] == "seg":
                if seg_d(p, o["a"], o["b"]) < o.get("r", 0.1):
                    return src
            elif math.hypot(p[0] - o["c"][0], p[1] - o["c"][1]) < max(o["r"], 0.45):  # thin bollards must not slip between the 0.3 m samples
                return src
    for q in placed:
        if math.hypot(q["x"] - x, q["n"] - n) < 7:
            other = footprint(q["x"], q["n"], q["_b"], q["k"], 0.08)[1]
            if any(inside(p, other) for p in pts):
                return "car"
    if any(inside((x, n), w) for w in WATER):
        return "water"
    return None


def main():
    placed, dropped, moved = [], [], 0
    bag = []
    for site, (cx, cn, h), cars in SITES:
        for e in cars:
            px, py, bearing = e[:3]
            x0, n0 = cx - h + px * 2 * h / 1400, cn + h - py * 2 * h / 1400
            if len(e) > 3:
                kind = e[3]
            else:
                if not bag:
                    bag = random.sample([k for k in KINDS if k != "van"] + ["van"] * 2, 92)
                kind = bag.pop()
            b = bearing + random.uniform(-3, 3)
            found = None
            # nearest free spot (search rings up to 4 m)
            offs = sorted(((dx * 0.25, dy * 0.25) for dx in range(-16, 17) for dy in range(-16, 17) if dx * dx + dy * dy <= 256), key=lambda o: o[0] ** 2 + o[1] ** 2)
            why = problem(x0, n0, b, kind, placed)
            if why is None:
                found = (x0, n0)
            else:
                for dx, dy in offs[1:]:
                    if problem(x0 + dx, n0 + dy, b, kind, placed) is None:
                        found = (x0 + dx, n0 + dy)
                        moved += 1
                        break
            if not found:
                dropped.append((site, px, py, why))
                continue
            if kind == "tractor":
                col = (0.40, 0.035, 0.015)
            elif kind == "van" and random.random() < 0.75:
                col = (0.66, 0.66, 0.64)
            else:
                col = random.choices([c for c, _ in COLORS], [w for _, w in COLORS])[0]
            placed.append({"k": kind, "x": round(found[0], 2), "n": round(found[1], 2),
                           "yaw": round(math.atan2(math.sin(math.radians(b)), -math.cos(math.radians(b))), 4), "c": list(col), "_b": b, "_site": site})
    cols = []
    for q in placed:
        _, corners = footprint(q["x"], q["n"], q["_b"], q["k"], 0.0)
        g = ground(q["x"], q["n"])
        cols.append({"t": "poly", "p": [[round(a, 2), round(b, 2)] for a, b in corners], "h0": round(g - 0.5, 2), "h1": round(g + SIZE[q["k"]][2], 2)})
    json.dump(cols, open(os.path.join(R, "data/build/colliders_parked.json"), "w"), separators=(",", ":"))
    json.dump([{k: v for k, v in q.items() if not k.startswith("_")} for q in placed], open(os.path.join(R, "game/world/parked.json"), "w"), separators=(",", ":"))
    from collections import Counter
    print("placed", len(placed), "moved", moved, "dropped", len(dropped))
    print(Counter(q["_site"] for q in placed))
    print(Counter(q["k"] for q in placed))
    print(Counter((d[0], d[3]) for d in dropped))
    if len(sys.argv) > 1:
        overlay(placed, sys.argv[1])


def overlay(placed, out):
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(os.path.join(R, "data/raw/orto_std.jpg")).convert("RGB")
    for name, (cx, cn, h) in {"rynek": (58, 185, 85), "school": (660, 710, 60), "church": (-110, 150, 50), "urzad": (330, 140, 50), "osp": (72, 20, 35), "yards_s": (-40, -250, 70)}.items():
        W = 1600
        c = im.crop(tuple(int(v) for v in ((cx - h + 900) * 2, (900 - cn - h) * 2, (cx + h + 900) * 2, (900 - cn + h) * 2))).resize((W, W), Image.LANCZOS)
        d = ImageDraw.Draw(c)
        k = W / (2 * h)
        P = lambda x, n: ((x - cx + h) * k, (cn + h - n) * k)
        for r in M["roads"]:
            d.line([P(p[0], p[1]) for p in r["p"]], fill=(255, 220, 0), width=1)
        for b in M["buildings"]:
            d.line([P(*p) for p in b + b[:1]], fill=(120, 180, 255), width=1)
        for q in placed:
            _, cs = footprint(q["x"], q["n"], q["_b"], q["k"], 0.0)
            d.polygon([P(*p) for p in cs], outline=(255, 0, 0), width=3)
            fx, fn = math.sin(math.radians(q["_b"])), math.cos(math.radians(q["_b"]))
            d.line([P(q["x"], q["n"]), P(q["x"] + fx * 2.3, q["n"] + fn * 2.3)], fill=(0, 255, 0), width=3)
        c.save(os.path.join(out, f"ov_{name}.jpg"), quality=90)


main()

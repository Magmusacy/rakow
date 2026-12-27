"""Generic unbranded parked vehicles -> game/assets/parked.glb (nodes hatch, sedan, estate, suv, van, tractor).
Front = +Z in three.js (Blender -Y), wheels on y=0. Same surface kit as the hero car (car_geom).
Material names are the contract with game/js/extras.js: body (instance colour), glass_dark, trim, wheel, lamp_r, lamp_w.
Run: /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/car_parked.py [-- outdir]"""
import bpy, math, os, sys
from mathutils import Vector, Matrix

YARD = "--yard" in sys.argv
AUDI = "--audi" in sys.argv      # zielony sedan sprzed cmentarza -> game/assets/audi_b5.glb
RIG = YARD or AUDI               # osobne kola i materialy lamp
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from car_geom import *  # noqa
from car_parts import torus, cyl, text_mesh  # noqa

X = Vector((1, 0, 0))
Z = Vector((0, 0, 1))


def quad(acc, o, mat, pts, out):
    a, b, c, d = pts
    for t in ((a, b, c), (a, c, d)):
        n = (t[1] - t[0]).cross(t[2] - t[0])
        if n.length < 1e-10:
            continue
        n.normalize()
        if n.dot(out) < 0:
            n = -n
        acc.tri(o, mat, list(t), [n] * 3)


def grid_out(acc, o, mat, rows, out, crease=45):
    """smooth grid whose faces look toward `out`, mirrored to the other side"""
    a, b, c = rows[0][0], rows[0][1], rows[1][1]
    k = len(rows) // 2
    j = len(rows[0]) // 2
    a, b, c = rows[k][j - 1], rows[k][j], rows[k - 1][j]
    flip = (b - a).cross(c - a).dot(out) < 0
    tris = []
    for i in range(len(rows) - 1):
        for j in range(len(rows[0]) - 1):
            p, q, r, s = rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]
            tris += [(p, q, r), (p, r, s)]
    # one orientation for the whole grid, decided by the summed normal
    total = Vector((0, 0, 0))
    for t in tris:
        total += (t[1] - t[0]).cross(t[2] - t[0])
    flip = total.dot(out) < 0
    add_tris(acc, o, mat, tris, crease, flip)
    add_tris(acc, o, mat, [[mirror_x(p) for p in t] for t in tris], crease, not flip)


def superellipse(L, p, wk=0.85, n=300):
    pts = [(math.sin(math.pi / 2 * i / n) ** (2 / p), 1 - math.cos(math.pi / 2 * i / n) ** (2 / p)) for i in range(n + 1)]
    acc = [0.0]
    for i in range(1, n + 1):
        acc.append(acc[-1] + math.hypot((pts[i][0] - pts[i - 1][0]) * wk, (pts[i][1] - pts[i - 1][1]) * L))
    import bisect

    def f(r):
        d = max(0.0, min(1.0, r)) * acc[-1]
        i = min(n - 1, max(0, bisect.bisect_right(acc, d) - 1))
        t = (d - acc[i]) / (acc[i + 1] - acc[i] + 1e-12)
        return lerp(pts[i][0], pts[i + 1][0], t), lerp(pts[i][1], pts[i + 1][1], t)
    return acc[-1], f


# ------------------------------------------------------------------ wheels
def wheel(acc, o, s, x, R, wdt, style="alloy", seg=18):
    sg = 1 if x > 0 else -1
    c = V(s, x, R)
    ax = Vector((sg, 0, 0))
    h = wdt / 2
    rr = R * 0.66
    revolve(acc, o, "trim", c, ax, [(rr, -h * 0.9), (R * 0.82, -h), (R * 0.95, -h * 0.88), (R, -h * 0.6), (R - 0.008, -h * 0.3), (R, -h * 0.22), (R, h * 0.22),
                                    (R - 0.008, h * 0.3), (R, h * 0.6), (R * 0.95, h * 0.88), (R * 0.82, h), (rr * 1.04, h * 0.92), (rr, h * 0.8)], seg=seg, crease=45)
    # rim barrel and lip
    rim = "wheel" if style == "tractor" else "lamp_w"
    revolve(acc, o, rim, c, ax, [(rr, h * 0.8), (rr * 0.97, h * 0.93), (rr * 0.90, h * 0.90), (rr * 0.86, h * 0.45)], seg=seg, crease=35)
    revolve(acc, o, "wheel" if style != "tractor" else "lamp_w", c, ax, [(rr * 0.86, h * 0.45), (rr * 0.55, h * 0.30), (rr * 0.30, h * 0.40), (0.0, h * 0.40)], seg=seg, crease=40)
    P = lambda r, a, d: c + Vector((0, math.cos(a), math.sin(a))) * r + ax * d
    if style in ("alloy", "alloy5"):
        n, w0, w1 = (7, 0.30, 0.13) if style == "alloy" else (5, 0.52, 0.20)
        for k in range(n):
            a = 2 * math.pi * k / n
            front = [P(rr * 0.22, a - w0, h * 0.80), P(rr * 0.90, a - w1, h * 0.84), P(rr * 0.90, a + w1, h * 0.84), P(rr * 0.22, a + w0, h * 0.80)]
            back = [p - ax * (h * 0.42) for p in front]
            quad(acc, o, rim, front, ax)
            for i, j in ((0, 1), (2, 3)):
                mid = (front[i] + front[j]) / 2
                quad(acc, o, rim, [front[i], front[j], back[j], back[i]], mid - P(rr * 0.55, a, h * 0.6))
    elif style == "steel":       # steel wheel with hub cap slots
        revolve(acc, o, rim, c, ax, [(rr * 0.80, h * 0.50), (rr * 0.74, h * 0.80), (rr * 0.45, h * 0.86), (rr * 0.30, h * 0.80), (0.0, h * 0.84)], seg=seg, crease=40)
        for k in range(8):
            a = 2 * math.pi * k / 8
            quad(acc, o, "trim", [P(rr * 0.52, a - 0.17, h * 0.87), P(rr * 0.70, a - 0.14, h * 0.845), P(rr * 0.70, a + 0.14, h * 0.845), P(rr * 0.52, a + 0.17, h * 0.87)], ax)
    cyl(acc, o, "wheel" if style == "alloy" else rim, c + ax * (h * 0.82), ax, rr * 0.20, h * 0.30, seg=8)
    if style == "tractor":       # wheel bolts and a stiffening ring
        torus(acc, o, "wheel", c + ax * (h * 0.40), ax, rr * 0.52, rr * 0.035, seg=16, sub=4)
        for k in range(8):
            a = 2 * math.pi * k / 8
            cyl(acc, o, "trim", P(rr * 0.34, a, h * 0.45), ax, rr * 0.045, h * 0.16, seg=5, bevel=0.003)
    if style == "alloy":
        for k in range(5):
            a = 2 * math.pi * k / 5
            quad(acc, o, "trim", [P(rr * 0.13, a, h * 0.99) + Vector((0, y, z)) * rr * 0.035 for y, z in ((1, 0), (0, 1), (-1, 0), (0, -1))], ax)


def plate_text(acc, o, text, center, n, size):
    """flat low-resolution lettering"""
    cu = bpy.data.curves.new("t", "FONT")
    cu.body, cu.size, cu.align_x, cu.align_y, cu.resolution_u = text, size, "CENTER", "CENTER", 1
    cu.font = bpy.data.fonts.load("/System/Library/Fonts/Supplemental/Arial Bold.ttf", check_existing=True)
    ob = bpy.data.objects.new("t", cu)
    bpy.context.collection.objects.link(ob)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    right = Z.cross(n).normalized()
    me.calc_loop_triangles()
    for lt in me.loop_triangles:
        acc.tri(o, "trim", [center + right * me.vertices[i].co.x + Z * me.vertices[i].co.y for i in lt.vertices], [n] * 3)
    bpy.data.objects.remove(ob)


# ------------------------------------------------------------------ car body
class Car:
    def __init__(self, acc, name, d):
        self.acc, self.o, self.d = acc, name, d
        L2 = self.L2 = d["L"] / 2
        W2 = self.W2 = d["W"] / 2
        self.R = d["R"]
        self.arch = d["R"] + 0.055
        self.LF, pf = d.get("front", (0.45, 3.0))
        self.LR, pr = d.get("rear", (0.30, 4.0))
        self.F_LEN, self.F_TAB = superellipse(self.LF, pf)
        self.R_LEN, self.R_TAB = superellipse(self.LR, pr)
        self.M_LEN = d["L"] - self.LF - self.LR
        self.U_MAX = self.F_LEN + self.M_LEN + self.R_LEN
        self.S_FRONT = Spline([(z, L2 - b) for z, b in d["nose"]])
        self.S_REAR = Spline([(z, -L2 + b) for z, b in d["tail"]])
        self.W_MAX = Spline([(-L2 - 0.1, W2 - 0.04), (-L2 * 0.6, W2), (0, W2), (L2 * 0.6, W2 - 0.005), (L2 + 0.1, W2 - 0.05)])
        self.INSET = Spline([(0.15, 0.085), (0.26, 0.040), (0.38, 0.010), (0.55, 0.0), (0.72, 0.006), (0.92, 0.028), (1.15, 0.052), (1.5, 0.075)])
        self.Z_TOP = Spline(d["belt"])
        self.Z_BOT = Spline(d["bottom"])
        self.lower = Surf(self.lower_fn, (0.0, self.U_MAX), (0.12, 1.45), lambda p: Vector((p.x, p.y, 0)), res=(200, 40))

    def width(self, s, z):
        w = self.W_MAX(s) - self.INSET(z)
        zc = self.Z_TOP(s) - 0.085            # shoulder crease
        k = 1 - smoothstep(self.L2 - 0.5, self.L2 - 0.25, s)
        dz = z - zc
        h = 0.02
        w -= k * 0.34 * (dz if dz > h else (dz + h) ** 2 / (4 * h) if dz > -h else 0)
        for a in (self.d["fa"], self.d["ra"]):
            w += 0.018 * math.exp(-((math.hypot(s - a, z - self.R) - self.arch - 0.035) / 0.035) ** 2) * smoothstep(0.2, 0.36, z)
        return w

    def sx(self, u, z):
        if u < self.F_LEN:
            a, b = self.F_TAB(max(0.0, u) / self.F_LEN)
            s = self.S_FRONT(z) - self.LF * b
            return s, self.width(s, z) * a
        if u < self.F_LEN + self.M_LEN:
            t = (u - self.F_LEN) / self.M_LEN
            s = lerp(self.S_FRONT(z) - self.LF, self.S_REAR(z) + self.LR, t)
            return s, self.width(s, z)
        a, b = self.R_TAB((self.U_MAX - min(self.U_MAX, u)) / self.R_LEN)
        s = self.S_REAR(z) + self.LR * b
        return s, self.width(s, z) * a

    def lower_fn(self, u, z):
        if u < 0:
            return mirror_x(self.lower_fn(-u, z))
        s, x = self.sx(u, z)
        return V(s, x, z)

    def zu(self, table, u):
        z = 0.6
        for _ in range(5):
            z = table(self.sx(u, z)[0])
        return z

    def edge(self, u):
        return self.lower_fn(u, self.zu(self.Z_TOP, max(0, u)))

    def u_at(self, s, z):
        return self.lower.invert((1, 2), V(s, 0, z), urange=(self.F_LEN * 0.55, self.F_LEN + self.M_LEN + self.R_LEN * 0.45))[0]

    def LP(self, spec):
        k, a, z = spec
        if k == "F":
            if a <= 0:
                return (-0.03, z)
            return (self.lower.invert((0, 2), V(0, a, z), urange=(0, self.F_LEN * 0.94))[0], z)
        if k == "R":
            if a <= 0:
                return (self.U_MAX + 0.03, z)
            return (self.lower.invert((0, 2), V(0, a, z), urange=(self.U_MAX - self.R_LEN * 0.94, self.U_MAX))[0], z)
        return (self.u_at(a, z), z)

    def poly(self, specs, step=0.16):
        out = []
        for i, a in enumerate(specs):
            b = specs[(i + 1) % len(specs)]
            if a[0] == b[0]:
                k = max(1, int(math.hypot(b[1] - a[1], b[2] - a[2]) / step))
                out += [self.LP((a[0], lerp(a[1], b[1], j / k), lerp(a[2], b[2], j / k))) for j in range(k)]
            else:
                pa, pb = self.LP(a), self.LP(b)
                out += [(lerp(pa[0], pb[0], j / 3), lerp(pa[1], pb[1], j / 3)) for j in range(3)]
        return out

    def line(self, specs, w=0.012):
        pts = []
        for a, b in zip(specs, specs[1:]):
            if a[0] == b[0]:
                k = max(1, int(math.hypot(b[1] - a[1], b[2] - a[2]) / 0.2))
                pts += [self.LP((a[0], lerp(a[1], b[1], j / k), lerp(a[2], b[2], j / k))) for j in range(k)]
            else:
                pa, pb = self.LP(a), self.LP(b)
                pts += [(lerp(pa[0], pb[0], j / 3), lerp(pa[1], pb[1], j / 3)) for j in range(3)]
        pts.append(self.LP(specs[-1]))
        return strip_poly(pts, w)

    def pt(self, spec, off=0.0):
        u, z = self.LP(spec)
        u = max(0.0, min(self.U_MAX, u))
        return self.lower.fn(u, z) + self.lower.normal(u, z) * off

    def normal(self, spec):
        u, z = self.LP(spec)
        return self.lower.normal(max(0.0, min(self.U_MAX, u)), z)

    # -------------------------------------------------------- lower shell
    def build_lower(self):
        d, o = self.d, self.o
        L2, R, arch = self.L2, self.R, self.arch
        P = lambda mat, off=0.0: [(o, mat, off, False)]
        regs, rims = [], []
        for i, a in enumerate((d["fa"], d["ra"])):
            pts = [("S", a + arch + 0.005, 0.08)] + [("S", a + arch * math.cos(math.pi * k / 14), R + arch * math.sin(math.pi * k / 14)) for k in range(15)] + [("S", a - arch - 0.005, 0.08)]
            regs.append(([self.LP(p) for p in pts], None))
            rims.append((i, 0.035, "trim"))

        def framed(specs, mat, off, border=0.016):
            q = self.poly(specs)
            regs.append((strip_poly(q + [q[0]], border), P("trim", -0.008)))
            regs.append((q, P(mat, off)))

        for specs in d["lamp_w"]:
            framed(specs, "headlight" if RIG else "lamp_w", -0.012, 0.022)
        for specs, mat, off in d["front_parts"]:
            framed(specs, mat, off)
        for band in d.get("clear", ()):
            regs.append((self.poly(band), P("reverse" if RIG else "lamp_w", 0.010)))
        for specs in d["lamp_r"]:
            framed(specs, "lamp_r", 0.008, 0.012)
        for ln in d["seams"]:
            regs.append((self.line(ln), P("trim", -0.007)))
        if d.get("strip"):
            z = d["strip"]
            regs.append((self.line([("S", d["fa"] - arch - 0.07, z), ("S", d["ra"] + arch + 0.07, z)], 0.05), P("trim", 0.010)))
        zc = d.get("clad", 0.30)
        regs.append((self.poly([("F", 0, zc - 0.02), ("F", d["W"] * 0.30, zc - 0.015), ("S", d["fa"] + arch + 0.05, zc), ("S", 0, zc), ("S", d["ra"] - arch - 0.05, zc + 0.04),
                                ("R", d["W"] * 0.30, zc + 0.08), ("R", 0, zc + 0.08), ("R", 0, 0.02), ("S", -L2 + 0.4, 0.02), ("S", 0, 0.02), ("S", L2 - 0.4, 0.02), ("F", 0, 0.02)], 0.25), P("trim", 0.004)))
        regs.append((lambda u, v: True, P("body")))
        n = 56
        us = [self.U_MAX * i / n for i in range(n + 1)]
        outline = [(u, self.zu(self.Z_BOT, u)) for u in us] + [(u, self.zu(self.Z_TOP, u)) for u in reversed(us)]
        lines = [[(u, self.zu(self.Z_TOP, u) + dz) for u in us[9:-3]] for dz in (-0.11, -0.065)]
        mesh_surface(self.acc, self.lower, outline, regs, d.get("spacing", 0.128), rims=rims, lines=lines)

    # -------------------------------------------------------- greenhouse
    def build_green(self):
        d, o, acc = self.d, self.o, self.acc
        g = d["green"]
        Zt = self.Z_TOP
        cs, cb = g["cowl"]                     # corner s and how far the centre reaches ahead of it
        ucorner = self.u_at(cs, Zt(cs))
        e = self.edge(ucorner)
        cx, cz, cs = e.x, e.z, -e.y
        rs, rb = g["rear"]                     # rear base: corner s, how far the centre reaches back
        ur = self.u_at(rs, Zt(rs))
        e2 = self.edge(ur)
        rx, rz, rs = e2.x, e2.z, -e2.y
        cowl = lambda w: (cs + cb * (1 - w ** 2.4), cx * w, cz + 0.045 * (1 - w * w))
        back = lambda w: (rs - rb * (1 - w ** 3), rx * w, rz + 0.03 * (1 - w * w))
        hatchback = g.get("on_edge", True)      # tailgate glass rises straight from the body's top edge
        if hatchback:
            def back(w):
                p = self.edge(lerp(self.U_MAX, ur, w))
                return (-p.y, p.x, p.z)
        xr, zr = g["roof_x"], g["roof_z"]
        (fc, fk), (bk_c, bk_k) = g["roof_front"], g["roof_back"]
        belt_s = [cs] + g["pillars_belt"] + [rs]
        roof_s = [fk] + g["pillars_roof"] + [bk_k]
        belt, roof, tang = [], [], []
        N = 40
        nside = len(belt_s) - 1
        sxz = lambda p: (-p.y, p.x, p.z)
        for i in range(N):
            w = i / N
            belt.append(cowl(w))
            roof.append((fc - (fc - fk) * w ** 2.4, xr * 0.96 * w, zr - 0.012 - 0.03 * w * w))
            tang.append((-1.0, 0.0, 0.13))
        for j in range(nside):
            for i in range(N):
                t = i / N
                sb, sr = lerp(belt_s[j], belt_s[j + 1], t), lerp(roof_s[j], roof_s[j + 1], t)
                u = ucorner if (j == 0 and i == 0) else self.u_at(sb, Zt(sb))
                belt.append(sxz(self.edge(u)))
                q = 4 * ((sr - fk) / (bk_k - fk)) * (1 - (sr - fk) / (bk_k - fk))
                roof.append((sr, xr * (0.95 + 0.05 * q), zr - 0.042 + g.get("arc", 0.035) * q))
                tang.append((0.0, -1.0, 0.2))
        for i in range(N + 1):
            w = 1 - i / N
            belt.append(back(w))
            roof.append((bk_c + (bk_k - bk_c) * w ** 4, xr * 0.95 * w, zr - 0.042 - 0.02 * w * w + 0.005))
            tang.append((1.0, 0.0, 0.08))
        corners = [N, N + N * nside]

        def smooth(arr, rad, it):
            arr = [list(p) for p in arr]
            for _ in range(it):
                new = [p[:] for p in arr]
                for c in corners:
                    for i in range(max(1, c - rad), min(len(arr) - 1, c + rad)):
                        for k in range(3):
                            new[i][k] = arr[i][k] * 0.5 + (arr[i - 1][k] + arr[i + 1][k]) / 4
                arr = new
            return arr
        sm = d.get("soft", 1.0)
        belt, roof, tang = smooth(belt, round(7 * sm), round(25 * sm * sm)), smooth(roof, round(11 * sm), round(60 * sm * sm)), smooth(tang, round(16 * sm), round(120 * sm * sm))
        n = len(belt)

        def at(arr, fi):
            i = max(0, min(n - 2, int(fi)))
            t = fi - i
            return Vector(arr[i]).lerp(Vector(arr[i + 1]), t)

        def green(fi, v):
            B, Rf, T = at(belt, fi), at(roof, fi), at(tang, fi).normalized()
            out = Vector((-T.x, -T.y, 0))
            P1 = B + (Rf - B) * 0.36 + out * 0.022
            P2 = Rf - T * 0.075
            u = 1 - v
            q = B * u ** 3 + P1 * 3 * u * u * v + P2 * 3 * u * v * v + Rf * v ** 3
            return V(q.x, q.y, q.z)

        def gn(fi, v):
            du = green(min(n - 1, fi + 0.2), v) - green(max(0, fi - 0.2), v)
            dv = green(fi, min(1, v + 0.02)) - green(fi, max(0, v - 0.02))
            nn = du.cross(dv)
            p = green(fi, v)
            ref = Vector((p.x, p.y * 0.35, 0.3))
            if nn.length < 1e-12:
                return ref.normalized()
            nn.normalize()
            return nn if nn.dot(ref) > 0 else -nn

        # spans: (start, end, glazed, margin at start [m], margin at end [m]) along the loop
        spans = [(0, N, True, 0.0, 0.085)]
        for j in range(nside):
            spans.append((N + N * j, N + N * (j + 1), g["glass"][j], 0.05 if j == 0 else 0.04, 0.04 if j < nside - 1 else 0.035))
        spans.append((corners[1], n - 1, g["rear_glass"], g.get("d_pillar", 0.07), 0.0))
        V_BANDS = [0.0, 0.07, 0.13, 0.48, 0.84, 0.90, 1.0]
        for a, b, glazed, m0, m1 in spans:
            pts = [(Vector(belt[i]) + Vector(roof[i])) / 2 for i in range(a, b + 1)]
            cum = [0.0]
            for p, q in zip(pts, pts[1:]):
                cum.append(cum[-1] + (q - p).length)
            total = cum[-1]

            def fi_at(dist):
                for k in range(len(cum) - 1):
                    if cum[k + 1] >= dist:
                        return a + k + (dist - cum[k]) / (cum[k + 1] - cum[k] + 1e-12)
                return float(b)
            lo, hi = m0, total - m1
            ks = max(2, int((hi - lo) / 0.21))
            marks = sorted({0.0, total, lo, hi, min(lo + 0.025, hi), max(hi - 0.025, lo)} | {lerp(lo, hi, i / ks) for i in range(ks + 1)})
            marks = [m for k, m in enumerate(marks) if k == 0 or m - marks[k - 1] > 0.004]
            fis = [fi_at(m) for m in marks]
            cells = {}
            for i in range(len(marks) - 1):
                mid = (marks[i] + marks[i + 1]) / 2
                in_open = lo < mid < hi
                edge_i = (m0 > 0 and mid < lo + 0.025) or (m1 > 0 and mid > hi - 0.025)
                for j in range(len(V_BANDS) - 1):
                    vm = (V_BANDS[j] + V_BANDS[j + 1]) / 2
                    mat, off = "body", 0.0
                    if glazed and in_open and 0.07 < vm < 0.90:
                        if edge_i or vm < 0.13 or vm > 0.84:
                            mat, off = "trim", -0.004
                        else:
                            mat, off = "glass_dark", -0.010
                    elif g.get("black_pillars") and not in_open and 0 < a - N + 1 and a < corners[1] and 0.07 < vm < 0.90 and a != N:
                        mat = "trim"
                    cells.setdefault((mat, off), []).append((i, j))
            for (mat, off), lst in cells.items():
                tris, inner = [], []
                for i, j in lst:
                    q = []
                    for fi, v in ((fis[i], V_BANDS[j]), (fis[i + 1], V_BANDS[j]), (fis[i + 1], V_BANDS[j + 1]), (fis[i], V_BANDS[j + 1])):
                        nn = gn(fi, v)
                        q.append((green(fi, v) + nn * off, nn))
                    for t in ((0, 1, 2), (0, 2, 3)):
                        p = [q[k][0] for k in t]
                        ns = [q[k][1] for k in t]
                        for side in (1, -1):
                            f = (lambda x: x) if side > 0 else mirror_x
                            acc.tri(o, mat, [f(x) for x in p], [f(x) for x in ns])
                            if mat != "glass_dark":          # inner lining, seen through the glass
                                acc.tri(o, "trim", [f(x - y * 0.02) for x, y in zip(p, ns)], [-f(x) for x in ns])
        # roof skin and headliner
        idx = list(range(0, n, 4)) + ([n - 1] if (n - 1) % 4 else [])
        rows = []
        for i in idx:
            rp = Vector(roof[i])
            row = []
            for k in range(6):
                v = k / 5
                top = zr + 0.0 + g.get("crown", 0.0)
                zz = rp.z + max(0.0, top - rp.z) * math.sin(v * math.pi / 2) * smoothstep(0.0, xr * 0.8, abs(rp.y))
                row.append(V(rp.x, rp.y * (1 - v), zz))
            rows.append(row)
        grid_out(acc, o, "body", rows, Z)
        grid_out(acc, o, "trim", [[p - Z * 0.03 for p in r] for r in rows], -Z)
        self.roof_pts = roof
        self.green_fn = green
        self.N, self.nside = N, nside

        # hood and boot lid: ruled from the shell's top edge to the screen base
        def deck(u_list, base, wfun, lift):
            rows = []
            for u in u_list:
                E = self.edge(u)
                G = Vector(base(wfun(u)))
                G = V(G.x, G.y, G.z)
                row = []
                for k in range(7):
                    v = k / 6
                    p = E.lerp(G, v)
                    p.z += lift * math.sin(math.pi * v) * (1 - 0.6 * wfun(u) ** 2)
                    row.append(p)
                rows.append(row)
            grid_out(acc, o, "body", rows, Z, crease=35)
            return rows
        nh = 22
        rows = deck([ucorner * i / nh for i in range(nh + 1)], cowl, lambda u: (u / ucorner) ** 0.85, 0.022)
        U = self.U_MAX
        if not hatchback:
            deck([ur + (U - ur) * i / 12 for i in range(13)], back, lambda u: max(0.0, (U - u) / (U - ur)), 0.012)
        # hood shut lines
        line = [r[0].lerp(r[-1], 0.10) for r in rows[nh * 2 // 5:]]
        for side in (1, -1):
            f = (lambda x: x) if side > 0 else mirror_x
            sweep(acc, o, "trim", [f(p + Z * 0.012) for p in line], 0.0045, seg=4, caps=False)
            # wiper
            w0 = V(*[cowl(0.45 if side > 0 else 0.05)[k] for k in (0, 1, 2)])
            w1 = V(*[cowl(0.90 if side > 0 else 0.55)[k] for k in (0, 1, 2)])
            up = Vector((0, 0.05, 0.05))
            sweep(acc, o, "trim", [w0 * 1.0 + up * 0.4, w0.lerp(w1, 0.5) + up, w1 + up * 1.1], 0.009, seg=4)
        self.cabin = (cs, rs, cx, cz, roof_s)

    # -------------------------------------------------------- details
    def plate(self, spec, text, front):
        acc, o = self.acc, self.o
        c = self.pt(spec, 0.02)
        c.x = 0
        n = Vector((0, -1 if front else 1, 0))
        right = Z.cross(n).normalized()
        up = Z
        w, h = 0.52, 0.114

        def rect(x0, x1, hh, dist, mat):
            quad(acc, o, mat, [c + right * x0 - up * hh + n * dist, c + right * x1 - up * hh + n * dist, c + right * x1 + up * hh + n * dist, c + right * x0 + up * hh + n * dist], n)
        superbox(acc, o, "trim", c - n * 0.012, (w + 0.02, 0.03, h + 0.02), power=10, seg=12, rings=6)
        rect(-w / 2, w / 2, h / 2, 0.006, "lamp_w")
        rect(-w / 2, -w / 2 + 0.045, h / 2, 0.0072, "wheel")
        plate_text(acc, o, text, c + n * 0.0075 + right * 0.02, n, 0.082)

    def details(self):
        d, o, acc = self.d, self.o, self.acc
        cs, rs, cx, cz, roof_s = self.cabin
        W2, L2 = self.W2, self.L2
        fz, rz = d["plate_f"], d["plate_r"]
        self.plate(("F", 0.001, fz), d["plate"], True)
        self.plate(("R", 0.001, rz), d["plate"], False)
        for side in (1, -1):
            f = (lambda x: x) if side > 0 else mirror_x
            ms = cs - 0.10
            base = f(self.pt(("S", ms, self.Z_TOP(ms) - 0.03)))
            mx = side * (abs(base.x) + 0.13)
            superbox(acc, o, "trim" if d.get("black") else "body", V(ms, mx, base.z + 0.11), d.get("mirror_size", (0.21, 0.13, 0.135)), power=3.2, seg=12, rings=6)
            superbox(acc, o, "glass_dark", V(ms - 0.066, mx, base.z + 0.11), (0.17, 0.012, 0.10), power=4, seg=8, rings=4)
            sweep(acc, o, "trim", [V(ms - 0.01, side * (abs(base.x) - 0.03), base.z + 0.035), V(ms, mx - side * 0.07, base.z + 0.07)], 0.024, seg=6)
            for hs in d["handles"]:
                z = self.Z_TOP(hs) - 0.15
                p = self.pt(("S", hs, z), 0.012)
                superbox(acc, o, "trim", f(p - self.normal(("S", hs, z)) * 0.010), (0.018, 0.19, 0.052), power=4, seg=8, rings=4)
                superbox(acc, o, "trim" if d.get("black") else "body", f(p + self.normal(("S", hs, z)) * 0.004), (0.026, 0.135, 0.028), power=3, seg=8, rings=4)
            # side repeater and fuel flap
            (x0, z0), (x1, z1) = [(sp[1], sp[2]) for sp in (d["lamp_w"][0][0], d["lamp_w"][0][1])]
            x2, z2 = d["lamp_w"][0][-1][1], d["lamp_w"][0][-1][2]
            for k, t in enumerate((0.22, 0.68)):       # reflector bowls
                sp = ("F", lerp(x0, x1, t), (z0 + z2) / 2 if RIG else lerp((z0 + z2) / 2, z1 - 0.045, t))
                nn = self.normal(sp)
                torus(acc, o, "wheel", f(self.pt(sp, -0.009)), f(nn), 0.031 - 0.006 * k, 0.0055, seg=12, sub=4)
                cyl(acc, o, "trim" if k == 0 else "wheel", f(self.pt(sp, -0.011)), f(nn), 0.012, 0.008, seg=8, bevel=0.002)
            superbox(acc, o, "amber" if d.get("black") else "lamp_w", f(self.pt(("S", d["fa"] - 0.02, self.Z_TOP(d["fa"]) - 0.16), 0.004)), (0.016, 0.085, 0.035), power=3, seg=8, rings=4)
        if d.get("fuel"):
            s, z = d["fuel"]
            ring = [mirror_x(self.pt(("S", s + 0.085 * math.cos(a), z + 0.085 * math.sin(a)), 0.002)) for a in [2 * math.pi * k / 18 for k in range(18)]]
            sweep(acc, o, "trim", ring, 0.004, seg=4, closed=True)
        if d.get("rails"):
            zr = d["green"]["roof_z"]
            x = d["green"]["roof_x"] * 0.93
            a, b = roof_s[0] - 0.06, roof_s[-1] + 0.10
            for side in (1, -1):
                path = [V(a, side * x, zr - 0.045), V(a - 0.14, side * x, zr + 0.032)] + [V(lerp(a - 0.14, b + 0.14, i / 5), side * x, zr + 0.032) for i in range(1, 5)] + [V(b + 0.14, side * x, zr + 0.032), V(b, side * x, zr - 0.05)]
                sweep(acc, o, "wheel" if d["rails"] == "dark" else "lamp_w", path, 0.017, seg=6)
        if d.get("aerial"):
            s = roof_s[-1] + 0.15
            sweep(acc, o, "trim", [V(s, 0, d["green"]["roof_z"] - 0.02), V(s - 0.16, 0, d["green"]["roof_z"] + 0.19)], 0.006, seg=4)
        if d.get("rear_wiper"):
            z = self.Z_TOP(-L2 + 0.2) + 0.10
            p = self.green_fn((self.N * (self.nside + 1) + self.N), 0.2)
            sweep(acc, o, "trim", [p + Vector((0.02, 0.035, 0.03)), p + Vector((0.34, 0.03, 0.055))], 0.011, seg=5)
        # underside, arch liners, exhaust
        zb = 0.24
        quad(acc, o, "trim", [V(L2 - 0.15, -W2 * 0.55, zb), V(L2 - 0.15, W2 * 0.55, zb), V(-L2 + 0.15, W2 * 0.55, zb + 0.02), V(-L2 + 0.15, -W2 * 0.55, zb + 0.02)], -Z)
        R, arch = self.R, self.arch
        for a in (d["fa"], d["ra"]):
            for side in (1, -1):
                prev = None
                c = V(a, side * W2 * 0.56, R)
                for i in range(13):
                    ang = math.radians(-8 + 196 * i / 12)
                    p = V(a + (arch + 0.012) * math.cos(ang), side * W2 * 0.56, R + (arch + 0.012) * math.sin(ang))
                    q = V(a + (arch + 0.012) * math.cos(ang), side * (W2 - 0.045), R + (arch + 0.012) * math.sin(ang))
                    if prev:
                        quad(acc, o, "trim", [prev[0], p, q, prev[1]], c - (p + q) / 2)
                        quad(acc, o, "trim", [prev[0], p, c, c], Vector((side, 0, 0)))
                    prev = (p, q)
                suffix = ("F" if a > 0 else "R") + ("L" if side > 0 else "R")
                wheel(acc, o + "_" + suffix if RIG else o, a, side * (W2 - 0.11), R, d.get("tyre", 0.195), d.get("rim", "alloy"))
        sweep(acc, o, "wheel", [V(-L2 + 0.45, -0.42, 0.30), V(-L2 + 0.08, -0.46, d.get("exh", 0.29))], 0.030, seg=10, caps=False)
        self.interior()

    def interior(self):
        d, o, acc = self.d, self.o, self.acc
        cs, rs, cx, cz, roof_s = self.cabin
        W2 = self.W2
        floor = d.get("floor", 0.36)
        x = W2 - 0.11
        back = d.get("cabin_back", rs)
        front = cs - 0.02
        quad(acc, o, "trim", [V(front, -x, floor), V(front, x, floor), V(back, x, floor), V(back, -x, floor)], Z)
        n = 6
        for side in (1, -1):        # door cards from the floor to the window line, sill ledge included
            for i in range(n):
                a, b = lerp(front, back, i / n), lerp(front, back, (i + 1) / n)
                ea, eb = self.edge(self.u_at(a, self.Z_TOP(a))), self.edge(self.u_at(b, self.Z_TOP(b)))
                pa = [V(a, side * x, floor), V(a, side * x, ea.z - 0.04), Vector((side * ea.x, ea.y, ea.z - 0.003))]
                pb = [V(b, side * x, floor), V(b, side * x, eb.z - 0.04), Vector((side * eb.x, eb.y, eb.z - 0.003))]
                quad(acc, o, "trim", [pa[0], pb[0], pb[1], pa[1]], Vector((-side, 0, 0)))
                quad(acc, o, "trim", [pa[1], pb[1], pb[2], pa[2]], Z)
        for s in (front, back):
            zz = self.Z_TOP(s) - 0.04
            quad(acc, o, "trim", [V(s, -x, floor), V(s, x, floor), V(s, x, zz), V(s, -x, zz)], Vector((0, 1 if s == front else -1, 0)))
        superbox(acc, o, "trim", V(front - 0.14, 0, cz - 0.10), (2 * x, 0.34, 0.20), power=5, seg=10, rings=4)
        superbox(acc, o, "wheel", V(front - 0.25, 0.36, cz - 0.03), (0.30, 0.10, 0.09), power=3, seg=8, rings=4)
        if not YARD:
            torus(acc, o, "wheel", V(front - 0.42, 0.36, cz - 0.07), Vector((0, math.cos(0.45), math.sin(0.45))), 0.17, 0.018, seg=14, sub=5)
        for s0, rows in d.get("seats", [(cs - 1.15, "front"), (cs - 1.98, "rear")]):
            zb = d.get("seat_z", 0.56)
            for xs, wd in (((0.37, 0.48), (-0.37, 0.48)) if rows == "front" else ((0.0, 1.28),)):
                superbox(acc, o, d.get("seat_mat", "wheel"), V(s0 + 0.14, xs, zb), (wd, 0.46, 0.14), power=4, seg=8, rings=4)
                lean = Matrix.Rotation(math.radians(-14), 3, "X")
                superbox(acc, o, d.get("seat_mat", "wheel"), V(s0 - 0.15, xs, zb + 0.33), (wd * 0.96, 0.13, 0.60), power=3.5, rot=lean, seg=8, rings=4)
                for hx in ((0,) if wd < 1 else (-0.40, 0.40)):
                    superbox(acc, o, d.get("seat_mat", "wheel"), V(s0 - 0.24, xs + hx, zb + 0.73), (0.24, 0.10, 0.17), power=3, seg=8, rings=4)


# ------------------------------------------------------------------ tractor
def tractor(acc, o):
    for sg in (1, -1):
        wheel(acc, o, -0.85, sg * 0.82, 0.76, 0.42, "tractor", seg=28)
        wheel(acc, o, 1.25, sg * 0.74, 0.43, 0.24, "tractor", seg=20)
        for k in range(20):      # chevron tread lugs
            a = 2 * math.pi * k / 20
            pt = lambda da, x, r=0.775: V(-0.85 + r * math.cos(a + da), x, 0.76 + r * math.sin(a + da))
            for x0, x1, d0, d1 in ((0.62, 0.83, 0.16, 0.0), (0.81, 1.02, 0.0, 0.16)):
                quad(acc, o, "trim", [pt(d0, sg * x0), pt(d0 + 0.09, sg * x0), pt(d1 + 0.09, sg * x1), pt(d1, sg * x1)], V(math.cos(a), 0, math.sin(a)))
    B = lambda mat, s, x, z, sx, sy, sz, pw=6, seg=16: superbox(acc, o, mat, V(s, x, z), (sx, sy, sz), power=pw, seg=seg, rings=8)
    B("trim", 0.2, 0, 0.72, 0.52, 2.1, 0.42)
    B("body", 0.98, 0, 1.12, 0.62, 1.30, 0.52, 5, 32)
    B("trim", 1.64, 0, 1.10, 0.50, 0.05, 0.40)
    for k in range(7):
        B("wheel", 1.668, 0, 0.95 + k * 0.05, 0.42, 0.012, 0.016, 8, 10)
    B("trim", 1.55, 0, 0.62, 0.45, 0.30, 0.30)
    for k in range(5):
        B("trim", 0.75 + k * 0.16, 0.316, 1.14, 0.012, 0.05, 0.28, 4, 8)
        B("trim", 0.75 + k * 0.16, -0.316, 1.14, 0.012, 0.05, 0.28, 4, 8)
    sweep(acc, o, "trim", [V(1.25, -0.68, 0.43), V(1.25, 0, 0.55), V(1.25, 0.68, 0.43)], 0.07, seg=8)
    sweep(acc, o, "trim", [V(-0.85, -0.66, 0.76), V(-0.85, 0.66, 0.76)], 0.11, seg=10)
    for sg in (1, -1):
        B("lamp_w", 1.665, sg * 0.20, 1.27, 0.13, 0.05, 0.09, 4, 12)
        inner, outer = [], []
        for i in range(17):
            a = math.radians(15 + 150 * i / 16)
            row = lambda r, x: V(-0.85 + r * math.cos(a), sg * x, 0.76 + r * math.sin(a))
            inner.append([row(0.875, 0.56), row(0.89, 0.60), row(0.89, 1.00), row(0.855, 1.045)])
        tris = []
        for r0, r1 in zip(inner, inner[1:]):
            for j in range(3):
                tris += [(r0[j], r0[j + 1], r1[j + 1]), (r0[j], r1[j + 1], r1[j])]
        total = sum(((t[1] - t[0]).cross(t[2] - t[0]) for t in tris), Vector())
        flip = total.dot(Z) < 0
        add_tris(acc, o, "body", tris, 40, flip)
        add_tris(acc, o, "trim", [[p - Z * 0.02 for p in t] for t in tris], 40, not flip)
        B("lamp_r", -1.68, sg * 0.82, 1.12, 0.14, 0.05, 0.10, 4, 10)
        B("body", 1.25, sg * 0.74, 0.91, 0.27, 0.56, 0.05, 4, 16)
    # cab
    xb, zf, zt = 0.62, 1.22, 2.45
    front, rear = 0.34, -1.32
    B("body", -0.45, 0, 1.14, 1.20, 1.60, 0.16)
    corners = [(front, xb, front - 0.12), (front, -xb, front - 0.12), (rear, -xb, rear + 0.08), (rear, xb, rear + 0.08)]
    for i in range(4):
        s0, x0, s0t = corners[i]
        s1, x1, s1t = corners[(i + 1) % 4]
        a, b = V(s0, x0, zf), V(s1, x1, zf)
        c, d = V(s1t, x1 * 0.93, zt), V(s0t, x0 * 0.93, zt)
        mid = (a + b + c + d) / 4
        quad(acc, o, "glass_dark", [a, b, c, d], mid - V(-0.45, 0, 1.8))
        sweep(acc, o, "body", [a, d], 0.040, seg=10)
        sweep(acc, o, "trim", [a, b], 0.028, seg=8)
        sweep(acc, o, "trim", [d, c], 0.024, seg=8)
    B("body", -0.50, 0, 2.52, 1.36, 1.75, 0.17, 5, 40)
    for sg in (1, -1):
        sweep(acc, o, "trim", [V(-0.28, sg * 0.635, 1.22), V(-0.33, sg * 0.585, 2.44)], 0.026, seg=8)
        B("lamp_w", 0.36, sg * 0.45, 2.50, 0.12, 0.05, 0.08, 4, 10)
        B("lamp_r", -1.36, sg * 0.45, 2.50, 0.12, 0.05, 0.08, 4, 10)
        sweep(acc, o, "trim", [V(0.30, sg * 0.63, 1.9), V(0.40, sg * 0.86, 1.92)], 0.014, seg=5)
        B("trim", 0.42, sg * 0.90, 1.92, 0.13, 0.04, 0.24, 4, 10)
        sweep(acc, o, "trim", [V(-0.05, sg * 0.66, 0.55), V(-0.05, sg * 0.66, 1.05)], 0.02, seg=6)
        B("trim", -0.02, sg * 0.70, 0.60, 0.22, 0.30, 0.03, 4, 10)
    sweep(acc, o, "trim", [V(0.55, 0.22, 1.30), V(0.55, 0.24, 1.9), V(0.55, 0.24, 2.35), V(0.47, 0.24, 2.55)], 0.045, seg=10)
    sweep(acc, o, "trim", [V(-1.45, -0.45, 0.62), V(-1.75, 0.0, 0.55), V(-1.45, 0.45, 0.62)], 0.045, seg=8)
    B("wheel", -0.80, 0, 1.45, 0.44, 0.44, 0.12, 4, 14)
    B("wheel", -1.02, 0, 1.70, 0.42, 0.10, 0.45, 4, 14)
    torus(acc, o, "wheel", V(-0.12, 0, 1.68), Vector((0, math.cos(0.7), math.sin(0.7))), 0.19, 0.020, seg=20, sub=6)
    sweep(acc, o, "trim", [V(-0.12, 0, 1.68), V(0.12, 0, 1.25)], 0.028, seg=8)


# ------------------------------------------------------------------ specs
def F(x0, x1, z0, z1):
    return [("F", x0, z0), ("F", x1, z0), ("F", x1, z1), ("F", x0, z1)]


def Rq(x0, x1, z0, z1):
    return [("R", x0, z0), ("R", x1, z0), ("R", x1, z1), ("R", x0, z1)]


CARS = {
    # small 5-door hatchback
    "hatch": dict(L=3.98, W=1.69, R=0.30, fa=1.22, ra=-1.27, plate="TKI 4C82", front=(0.50, 2.9), rear=(0.30, 3.6),
        nose=[(0.15, 0.12), (0.36, 0.01), (0.55, 0.0), (0.66, 0.02), (0.80, 0.11), (1.0, 0.3)],
        tail=[(0.15, 0.14), (0.35, 0.03), (0.55, 0.0), (0.75, 0.015), (1.02, 0.07), (1.3, 0.2)],
        belt=[(-2.0, 1.04), (-1.2, 1.02), (0.0, 0.96), (0.9, 0.93), (1.45, 0.86), (1.99, 0.76)],
        bottom=[(-2.0, 0.34), (-1.6, 0.23), (0, 0.19), (1.6, 0.21), (2.0, 0.24)],
        green=dict(cowl=(0.90, 0.20), rear=(-1.80, 0.11), roof_front=(0.20, 0.06), roof_back=(-1.62, -1.50), roof_x=0.62, roof_z=1.47,
                   pillars_belt=[-0.14, -1.10], pillars_roof=[-0.24, -1.05], glass=[True, True, True], rear_glass=True, black_pillars=True, d_pillar=0.08),
        lamp_w=[[("F", 0.34, 0.66), ("F", 0.60, 0.67), ("S", 1.73, 0.76), ("S", 1.66, 0.74), ("F", 0.62, 0.59), ("F", 0.36, 0.59)]],
        front_parts=[(F(0.0, 0.29, 0.585, 0.655), "trim", -0.03), (F(0.0, 0.50, 0.30, 0.43), "trim", -0.04)],
        lamp_r=[[("R", 0.53, 1.00), ("R", 0.70, 0.99), ("S", -1.84, 0.97), ("S", -1.88, 0.76), ("R", 0.68, 0.73), ("R", 0.55, 0.75)]],
        clear=[[("R", 0.56, 0.84), ("R", 0.69, 0.84), ("R", 0.69, 0.79), ("R", 0.56, 0.79)]],
        seams=[[("S", 0.86, 0.29), ("S", 0.88, 0.60), ("S", 0.84, 0.93)], [("S", -0.16, 0.29), ("S", -0.17, 0.96)],
               [("S", -0.78, 0.32), ("S", -0.95, 0.66), ("S", -1.16, 0.86), ("S", -1.17, 1.01)],
               [("R", 0.49, 1.03), ("R", 0.49, 0.68), ("R", 0.0, 0.66)], [("S", -1.62, 0.64), ("R", 0.6, 0.62), ("R", 0, 0.62)], [("S", 1.62, 0.56), ("S", 1.80, 0.60)]],
        handles=[0.0, -0.92], strip=0.50, plate_f=0.50, plate_r=0.88, fuel=(-1.66, 0.86), rear_wiper=True, aerial=True),
    # older three-box sedan
    "sedan": dict(L=4.55, W=1.76, R=0.31, fa=1.36, ra=-1.34, plate="TKI 17PW", front=(0.42, 3.2), rear=(0.34, 3.4),
        nose=[(0.15, 0.11), (0.36, 0.01), (0.55, 0.0), (0.68, 0.015), (0.82, 0.09), (1.0, 0.25)],
        tail=[(0.15, 0.16), (0.35, 0.04), (0.55, 0.0), (0.80, 0.02), (1.02, 0.05), (1.3, 0.2)],
        belt=[(-2.3, 1.02), (-1.6, 1.035), (-0.8, 1.0), (0.0, 0.955), (1.0, 0.93), (1.7, 0.85), (2.3, 0.76)],
        bottom=[(-2.3, 0.36), (-1.8, 0.23), (0, 0.19), (1.8, 0.21), (2.3, 0.25)],
        green=dict(cowl=(0.98, 0.18), rear=(-1.50, 0.16), roof_front=(0.28, 0.14), roof_back=(-0.98, -0.88), roof_x=0.63, roof_z=1.45,
                   pillars_belt=[-0.12], pillars_roof=[-0.20], glass=[True, True], rear_glass=True, on_edge=False, black_pillars=False, d_pillar=0.11),
        lamp_w=[[("F", 0.36, 0.68), ("F", 0.66, 0.70), ("S", 2.02, 0.74), ("S", 2.02, 0.63), ("F", 0.64, 0.57), ("F", 0.36, 0.57)]],
        front_parts=[(F(0.0, 0.31, 0.57, 0.69), "trim", -0.03), (F(0.0, 0.55, 0.29, 0.41), "trim", -0.04)],
        lamp_r=[[("R", 0.36, 0.95), ("R", 0.68, 0.96), ("S", -2.06, 0.95), ("S", -2.08, 0.78), ("R", 0.68, 0.77), ("R", 0.36, 0.77)]],
        clear=[[("R", 0.38, 0.84), ("R", 0.54, 0.84), ("R", 0.54, 0.79), ("R", 0.38, 0.79)]],
        seams=[[("S", 0.93, 0.29), ("S", 0.96, 0.62), ("S", 0.92, 0.93)], [("S", -0.14, 0.29), ("S", -0.15, 0.95)],
               [("S", -0.86, 0.32), ("S", -0.98, 0.65), ("S", -1.20, 0.85), ("S", -1.24, 1.01)],
               [("S", -1.92, 0.72), ("R", 0.6, 0.70), ("R", 0, 0.70)], [("S", 1.82, 0.58), ("S", 2.05, 0.60)]],
        handles=[0.05, -0.92], strip=0.54, seats=[(-0.17, "front"), (-0.77, "rear")], seat_z=0.50, plate_f=0.46, plate_r=0.84, fuel=(-1.72, 0.86), aerial=True),
    # compact estate
    "estate": dict(L=4.60, W=1.75, R=0.31, fa=1.38, ra=-1.36, plate="TKI 8M35", front=(0.46, 3.0), rear=(0.30, 4.0),
        nose=[(0.15, 0.11), (0.36, 0.01), (0.55, 0.0), (0.66, 0.02), (0.80, 0.10), (1.0, 0.3)],
        tail=[(0.15, 0.13), (0.35, 0.03), (0.55, 0.0), (0.80, 0.015), (1.04, 0.05), (1.3, 0.16)],
        belt=[(-2.3, 1.04), (-1.5, 1.03), (0.0, 0.96), (1.05, 0.92), (1.7, 0.85), (2.3, 0.75)],
        bottom=[(-2.3, 0.35), (-1.8, 0.23), (0, 0.19), (1.8, 0.21), (2.3, 0.25)],
        green=dict(cowl=(1.02, 0.20), rear=(-2.14, 0.08), roof_front=(0.26, 0.10), roof_back=(-1.94, -1.82), roof_x=0.62, roof_z=1.47,
                   pillars_belt=[-0.14, -1.14], pillars_roof=[-0.24, -1.12], glass=[True, True, True], rear_glass=True, black_pillars=True, d_pillar=0.09),
        lamp_w=[[("F", 0.36, 0.67), ("F", 0.64, 0.68), ("S", 2.03, 0.745), ("S", 1.96, 0.70), ("F", 0.62, 0.58), ("F", 0.38, 0.58)]],
        front_parts=[(F(0.0, 0.31, 0.57, 0.68), "trim", -0.03), (F(0.0, 0.54, 0.29, 0.42), "trim", -0.04)],
        lamp_r=[[("R", 0.55, 1.01), ("R", 0.70, 1.00), ("S", -2.14, 0.98), ("S", -2.16, 0.74), ("R", 0.69, 0.72), ("R", 0.55, 0.73)]],
        clear=[[("R", 0.57, 0.85), ("R", 0.70, 0.85), ("R", 0.70, 0.80), ("R", 0.57, 0.80)]],
        seams=[[("S", 0.95, 0.29), ("S", 0.98, 0.62), ("S", 0.94, 0.92)], [("S", -0.16, 0.29), ("S", -0.17, 0.96)],
               [("S", -0.86, 0.32), ("S", -1.00, 0.66), ("S", -1.22, 0.86), ("S", -1.24, 1.01)],
               [("R", 0.51, 1.04), ("R", 0.51, 0.68), ("R", 0.0, 0.66)], [("S", -1.95, 0.64), ("R", 0.6, 0.62), ("R", 0, 0.62)], [("S", 1.84, 0.58), ("S", 2.07, 0.60)]],
        handles=[0.02, -0.95], strip=0.52, plate_f=0.46, plate_r=0.86, fuel=(-1.80, 0.86), rails="light", rear_wiper=True),
    # SUV
    "suv": dict(L=4.45, W=1.84, R=0.355, fa=1.35, ra=-1.32, plate="TKI 52RS", front=(0.45, 3.2), rear=(0.26, 4.2), tyre=0.23,
        nose=[(0.2, 0.14), (0.45, 0.01), (0.70, 0.0), (0.85, 0.03), (0.98, 0.14), (1.2, 0.35)],
        tail=[(0.2, 0.15), (0.45, 0.02), (0.65, 0.0), (0.95, 0.02), (1.22, 0.07), (1.4, 0.16)],
        belt=[(-2.22, 1.19), (-1.4, 1.20), (0.0, 1.12), (1.05, 1.09), (1.65, 1.02), (2.22, 0.92)],
        bottom=[(-2.22, 0.46), (-1.8, 0.32), (0, 0.27), (1.8, 0.30), (2.22, 0.36)],
        green=dict(cowl=(0.98, 0.20), rear=(-2.08, 0.08), roof_front=(0.32, 0.16), roof_back=(-1.86, -1.74), roof_x=0.66, roof_z=1.69,
                   pillars_belt=[-0.14, -1.12], pillars_roof=[-0.22, -1.10], glass=[True, True, True], rear_glass=True, black_pillars=True, d_pillar=0.10),
        lamp_w=[[("F", 0.40, 0.84), ("F", 0.68, 0.86), ("S", 1.93, 0.92), ("S", 1.90, 0.84), ("F", 0.68, 0.74), ("F", 0.42, 0.74)]],
        front_parts=[(F(0.0, 0.35, 0.72, 0.85), "trim", -0.03), (F(0.0, 0.58, 0.40, 0.57), "trim", -0.045)],
        lamp_r=[[("R", 0.60, 1.17), ("R", 0.75, 1.16), ("S", -2.06, 1.14), ("S", -2.08, 0.88), ("R", 0.74, 0.86), ("R", 0.61, 0.87)]],
        clear=[[("R", 0.62, 1.00), ("R", 0.75, 1.00), ("R", 0.75, 0.95), ("R", 0.62, 0.95)]],
        seams=[[("S", 0.90, 0.40), ("S", 0.92, 0.75), ("S", 0.89, 1.09)], [("S", -0.16, 0.40), ("S", -0.17, 1.12)],
               [("S", -0.78, 0.44), ("S", -0.95, 0.80), ("S", -1.18, 1.00), ("S", -1.20, 1.17)],
               [("R", 0.55, 1.19), ("R", 0.55, 0.80), ("R", 0.0, 0.78)], [("S", -1.85, 0.74), ("R", 0.6, 0.73), ("R", 0, 0.73)], [("S", 1.82, 0.68), ("S", 2.02, 0.70)]],
        handles=[0.0, -0.95], clad=0.50, plate_f=0.60, plate_r=0.99, fuel=(-1.78, 1.0), rails="light", rear_wiper=True, aerial=True, seat_z=0.70, floor=0.46),
    # delivery panel van
    "van": dict(L=5.20, W=1.97, R=0.345, fa=1.72, ra=-1.55, plate="TKI 9D06", front=(0.62, 3.0), rear=(0.16, 5.5), tyre=0.22, rim="steel", spacing=0.17,
        nose=[(0.2, 0.14), (0.45, 0.01), (0.65, 0.0), (0.90, 0.05), (1.15, 0.22), (1.35, 0.42)],
        tail=[(0.2, 0.08), (0.45, 0.0), (1.0, 0.0), (1.4, 0.015), (1.6, 0.03)],
        belt=[(-2.6, 1.40), (-1.0, 1.38), (0.9, 1.34), (1.9, 1.24), (2.3, 1.12), (2.6, 0.95)],
        bottom=[(-2.6, 0.44), (-2.2, 0.34), (0, 0.31), (2.2, 0.32), (2.6, 0.36)],
        green=dict(cowl=(1.88, 0.24), rear=(-2.56, 0.04), roof_front=(1.22, 1.08), roof_back=(-2.56, -2.52), roof_x=0.86, roof_z=2.35, arc=0.05,
                   pillars_belt=[0.62, -0.75], pillars_roof=[0.55, -0.76], glass=[True, False, False], rear_glass=False, black_pillars=False, d_pillar=0.1),
        lamp_w=[[("F", 0.44, 0.92), ("F", 0.74, 0.95), ("S", 2.20, 1.08), ("S", 2.16, 0.96), ("F", 0.74, 0.78), ("F", 0.46, 0.78)]],
        front_parts=[(F(0.0, 0.39, 0.76, 0.93), "trim", -0.03), (F(0.0, 0.62, 0.42, 0.60), "trim", -0.04)],
        lamp_r=[[("R", 0.80, 1.34), ("R", 0.91, 1.34), ("R", 0.91, 0.82), ("R", 0.80, 0.82)]],
        clear=[[("R", 0.81, 1.02), ("R", 0.90, 1.02), ("R", 0.90, 0.95), ("R", 0.81, 0.95)]],
        seams=[[("S", 1.62, 0.44), ("S", 1.72, 1.0), ("S", 1.76, 1.28)], [("S", 0.66, 0.44), ("S", 0.66, 1.36)], [("S", -0.72, 0.44), ("S", -0.72, 1.39)], [("S", -0.74, 1.12), ("S", -2.2, 1.14)],
               [("R", 0.004, 0.55), ("R", 0.004, 1.36)], [("R", 0.76, 0.56), ("R", 0.76, 1.36)]],
        handles=[0.92, 0.45], strip=0.62, soft=0.4, clad=0.60, plate_f=0.66, plate_r=0.72, fuel=(1.30, 0.95), mirror_size=(0.20, 0.12, 0.30),
        seats=[(0.95, "front")], seat_z=0.86, floor=0.55, cabin_back=0.55),
}

MATS = {"body": ((0.80, 0.80, 0.80), 0.25, 0.32), "glass_dark": ((0.012, 0.016, 0.020), 0.0, 0.06), "trim": ((0.010, 0.011, 0.013), 0.0, 0.70),
        "wheel": ((0.024, 0.026, 0.029), 0.0, 0.60), "lamp_r": ((0.20, 0.003, 0.002), 0.0, 0.25), "lamp_w": ((0.58, 0.60, 0.63), 0.0, 0.20)}


def make(name, data, mats):
    idx, verts, faces, fm, normals = {}, [], [], [], []
    used = []
    for (a, b, c), m in zip(data["f"], data["m"]):
        f = []
        for i in (a, b, c):
            v = data["v"][i]
            k = (round(v.x, 4), round(v.y, 4), round(v.z, 4))
            if k not in idx:
                idx[k] = len(verts)
                verts.append(v)
            f.append(idx[k])
        if len(set(f)) < 3:
            continue
        m = "trim" if m == "car_black" else m       # car_geom's wall material
        if m not in used:
            used.append(m)
        faces.append(f)
        fm.append(used.index(m))
        normals += [data["n"][a], data["n"][b], data["n"][c]]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for m in used:
        me.materials.append(mats[m])
    me.polygons.foreach_set("material_index", fm)
    me.polygons.foreach_set("use_smooth", [True] * len(faces))
    me.update()
    me.normals_split_custom_set([tuple(n.normalized()) for n in normals])
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def yard_spec(name):
    d = dict(CARS[name], plate="TKI RAK1")
    if name == "van":
        # T4 blaszak: pełne blachy z boku i z tyłu, szyby tylko w kabinie.
        d.update(W=1.86, fa=1.68, ra=-1.52, front=(0.43, 4.5), rear=(0.15, 6),
                 seats=[(.95, "front")], cabin_back=.55,
                 mirror_size=(.19, .11, .23), rear_wiper=False,
                 lamp_r=[Rq(.73, .86, .77, 1.16)], clear=[Rq(.73, .86, .88, .97)],
                 lamp_w=[F(.43, .76, .77, .98)],
                 front_parts=[(F(0, .43, .77, .98), "trim", -.012), (F(0, .49, .43, .55), "trim", -.02)])
        d["green"] = dict(d["green"], glass=[True, False, False], rear_glass=False, roof_z=2.22, roof_x=.81,
                          roof_front=(1.03, .93), roof_back=(-2.42, -2.37), black_pillars=False)
        d["seams"] = d["seams"][:4] + d["seams"][5:]
    else:
        d.update(rails="dark", rear=(.22, 5), front=(.38, 3.5), strip=.57,
                 lamp_w=[F(.31, .70, .56, .718)],
                 front_parts=[(F(0,.285,.55,.72), "trim", -.01), (F(0,.48,.29,.4), "trim", -.02)])
        d["green"] = dict(d["green"], roof_x=.68, roof_z=1.505, roof_back=(-2.13,-2.05), d_pillar=.13)
    return d


def yard_details(car):
    acc, o = car.acc, car.o
    van = o == "van"
    forward = Vector((0, -1, 0))
    def face(x, z, offset=.012):
        p = car.pt(("F", abs(x), z), offset)
        return mirror_x(p) if x < 0 else p
    def line(points, radius=.006, mat="chrome"):
        sweep(acc, o, mat, points, radius, seg=7)
    def badge(center, normal, radius):
        cyl(acc, o, "trim", center, normal, radius, .022, seg=32)
        torus(acc, o, "chrome", center + normal * .013, normal, radius, .006, seg=32)
        if van:
            for path in (((-.49,.76),(0,-.04),(.49,.76)), ((-.87,.27),(-.39,-.66),(0,-.14),(.39,-.66),(.87,.27))):
                line([center + normal*.016 + X*x*radius + Z*z*radius for x,z in path], .0065)
        else:
            superbox(acc, o, "blue", center + normal*.017, (.092,.012,.030), power=8, seg=12, rings=5)
    for side in (-1, 1):
        signal = "left_signal" if side > 0 else "right_signal"
        if van:
            quad(acc, o, signal, [face(side*x,z) for x,z in ((.73,.77),(.836,.78),(.836,.968),(.73,.98))], forward)
        else:
            quad(acc, o, signal, [face(side*x,z) for x,z in ((.65,.56),(.701,.57),(.701,.71),(.65,.713))], forward)
            # Tall wraparound clusters follow the D-pillars up to the roof.
            k = car.N * (car.nside + 1)
            def corner(t, u):
                v = car.green_fn(k + u, t)
                return Vector((side*(v.x+.009), v.y+.012, v.z))
            for a,b,mat in ((.005,.35,"lamp_r"),(.35,.47,"clear_lens"),(.47,.94,"lamp_r")):
                for j in range(-2, 6):
                    q = [corner(t,u) for t,u in ((a,j),(b,j),(b,j+1),(a,j+1))]
                    quad(acc, o, mat, q, Vector((side,1,0)))
        f = lambda p: mirror_x(p) if side < 0 else p
        rear = ((.735,.86,1.05,1.15) if van else (.56,.695,.93,1.0))
        quad(acc, o, signal, [f(car.pt(q,.017)) for q in Rq(*rear)], -forward)
        for z in ([.79,.835,.88,.925,.97] if van else [.55,.72]):
            line([face(side*t*(.43 if van else .285), z) for t in (0,.25,.5,.75,1)], .009, "wheel" if van else "chrome")
        if not van:
            for i in range(1,9):
                line([face(side*i*.034,z) for z in (.55,.635,.72)], .004)
            line([face(side*.285,z) for z in (.55,.635,.72)], .01)
            line([f(car.pt(("R", x, .53),.018)) for x in (0,.25,.55,.72)],.035,"trim")
    if not van:
        line([face(i*.035,.635+i*.010,.024) for i in range(-8,9)],.012)
    badge(face(.0001,.876 if van else .635,.032), forward, .08 if van else .052)
    if van:
        badge(car.pt(("R",.0001,1.10),.018), -forward, .074)
        # Flatten the commercial body below the window line, leaving the wheels round.
        for v in {id(v): v for v in acc.o[o]["v"]}.values():
            if v.z > .69:
                v.z = .69 + (v.z-.69)*.815


def audi_spec():
    """Sedan z konca lat 90. wg zdjecia auta: ciemna morska zielen, srebrne piecioramienne felgi, czarne lusterka i klamki."""
    d = dict(CARS["sedan"], L=4.48, W=1.735, fa=1.37, ra=-1.25, R=0.315, plate="TKI ZN1CZ", front=(0.40, 3.1), rear=(0.36, 3.2),
             rim="alloy5", black=True, seat_mat="fabric", seats=[(-0.20, "front"), (-1.0, "rear")], seat_z=0.42, floor=0.30, aerial=False,
             lamp_w=[[("F", 0.33, 0.70), ("F", 0.62, 0.715), ("S", 2.00, 0.75), ("S", 2.01, 0.62), ("F", 0.62, 0.565), ("F", 0.33, 0.555)]],
             front_parts=[(F(0.0, 0.27, 0.55, 0.70), "trim", -0.02), (F(0.0, 0.58, 0.28, 0.40), "trim", -0.04)],
             lamp_r=[[("R", 0.33, 0.93), ("R", 0.68, 0.94), ("S", -1.98, 0.935), ("S", -2.02, 0.75), ("R", 0.68, 0.74), ("R", 0.36, 0.74)]],
             clear=[Rq(0.36, 0.50, 0.77, 0.82)], fuel=(-1.62, 0.84), strip=0.55)
    d["green"] = dict(d["green"], roof_z=1.44, roof_x=0.62, roof_front=(0.30, 0.15), roof_back=(-1.02, -0.90), rear=(-1.56, 0.15), crown=0.015)
    return d


def audi_details(car):
    acc, o = car.acc, car.o
    fwd = Vector((0, -1, 0))
    def at(spec, off):
        side, x, z = spec
        p = car.pt((side, max(abs(x), .0001), z), off)
        return mirror_x(p) if x < 0 else p
    def rings(end, z, r):
        for k in range(4):
            c = at((end, (k - 1.5) * r * 1.5, z), .022)
            torus(acc, o, "chrome", c, fwd if end == "F" else -fwd, r, .0055, seg=24, sub=6)
    # atrapa: chromowana ramka, poziome listwy i cztery kolka
    edge = [(-.27, .55), (-.29, .705), (.29, .705), (.27, .55)]
    loop = [at(("F", lerp(a[0], b[0], t / 6), lerp(a[1], b[1], t / 6)), .010) for a, b in zip(edge, edge[1:] + edge[:1]) for t in range(6)]
    sweep(acc, o, "chrome", loop, .008, seg=6, closed=True)
    for z in (.58, .61, .64, .67):
        sweep(acc, o, "wheel", [at(("F", x, z), .004) for x in (-.27, -.14, 0, .14, .27)], .004, seg=5)
    rings("F", .627, .036)
    rings("R", .90, .026)
    for side in (1, -1):
        sig = "left_signal" if side > 0 else "right_signal"
        quad(acc, o, sig, [at(("F", side * x, z), .014) for x, z in ((.575, .575), (.625, .58), (.625, .705), (.575, .70))], fwd)
        quad(acc, o, sig, [at(("R", side * x, z), .018) for x, z in ((.36, .845), (.50, .845), (.50, .915), (.36, .915))], -fwd)
        # czarna listwa zderzaka
        for end in "FR":
            sweep(acc, o, "trim", [at((end, side * x, .50 if end == "F" else .56), .005) for x in (0, .25, .45, .62)], .020, seg=6)


def split_door(data, van):
    # Clip driver side triangles against the sill, pillars and window frame.
    # Interpolate normals so the paint stays seamless with the door closed.
    back, front, sill, top, belt = (0.66, 1.74, 0.44, 1.805, 1.19) if van else (-0.17, 0.95, 0.29, 1.37, 0.95)
    def planes(v):
        x, y, z = v
        return (x - (0.76 if van else 0.59), -y - back, z - sill, top - z, front + y,
                front + y - (z - belt) * (1.14 if van else 1.56))
    def empty():
        return dict(v=[], f=[], m=[], n=[])
    body, door = empty(), empty()
    def emit(target, poly):
        start = len(target["v"])
        for v, n in poly:
            target["v"].append(v)
            target["n"].append(n)
        for i in range(1, len(poly) - 1):
            target["f"].append((start, start + i, start + i + 1))
            target["m"].append(mat)
    for face, mat in zip(data["f"], data["m"]):
        poly = [(data["v"][i], data["n"][i]) for i in face]
        for j in range(6):
            inside, outside = [], []
            a, na = poly[-1]
            da = planes(a)[j]
            for b, nb in poly:
                db = planes(b)[j]
                if (da >= 0) != (db >= 0):
                    t = da / (da - db)
                    edge = (a.lerp(b, t), na.lerp(nb, t))
                    inside.append(edge)
                    outside.append(edge)
                (inside if db >= 0 else outside).append((b, nb))
                a, na, da = b, nb, db
            emit(body, outside)
            poly = inside
            if len(poly) < 3:
                break
        if len(poly) >= 3:
            emit(door, poly)
    return body, door, Vector((0.895 if van else 0.84, -front, sill))


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {}
    if RIG:
        MATS.update(headlight=((.44,.50,.53),.22,.19), reverse=((.62,.65,.66),.12,.16),
                    left_signal=((.77,.17,.01),.05,.2), right_signal=((.77,.17,.01),.05,.2), chrome=((.65,.67,.68),.7,.18), blue=((.01,.04,.16),.2,.25),
                    amber=((1,.25,.01),.05,.2), clear_lens=((.7,.69,.66),.1,.19), fabric=((.42,.42,.40),0,.9))
    if AUDI:
        MATS.update(body=((.004,.075,.066),.45,.22), lamp_w=((.62,.63,.65),.55,.28))
    for name, (col, met, rough) in MATS.items():
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (*col, 1)
        b.inputs["Metallic"].default_value = met
        b.inputs["Roughness"].default_value = rough
        if AUDI and name == "glass_dark":
            b.inputs["Alpha"].default_value = .35
        m.use_backface_culling = True
        mats[name] = m
    obs = []
    for name in ("audi",) if AUDI else ("estate", "van") if YARD else ("hatch", "sedan", "estate", "suv", "van", "tractor"):
        acc = Acc()
        if name == "tractor":
            tractor(acc, name)
        else:
            car = Car(acc, name, audi_spec() if AUDI else yard_spec(name) if YARD else CARS[name])
            car.build_lower()
            car.build_green()
            car.details()
        if RIG:
            spec, hinge = car.d, None
            if AUDI:
                audi_details(car)
            else:
                yard_details(car)
                acc.o[name], acc.o[name + "_door"], hinge = split_door(acc.o[name], name == "van")
            for part, data in acc.o.items():
                if part == name:
                    continue
                node = make(part, data, mats)
                if AUDI:
                    obs.append(node)
                axle = spec["fa"] if part[-2] == "F" else spec["ra"]
                pivot = hinge if part.endswith("_door") else V(axle, (1 if part.endswith("L") else -1) * (spec["W"]/2 - 0.11), spec["R"])
                node.data.transform(Matrix.Translation(-pivot))
                node.location = pivot
        o = make(name, acc.o[name], mats)
        obs.append(o)
        o.data.calc_loop_triangles()
        bb = [(min(v.co[i] for v in o.data.vertices), max(v.co[i] for v in o.data.vertices)) for i in range(3)]
        print("VEH", name, len(o.data.loop_triangles), "size x %.2f len %.2f h %.2f z0 %.3f" % (bb[0][1] - bb[0][0], bb[1][1] - bb[1][0], bb[2][1], bb[2][0]))
    out = os.path.join(ROOT, "game", "assets", "audi_b5.glb" if AUDI else "yard_cars.glb" if YARD else "parked.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True, export_normals=True,
                              export_animations=False, export_cameras=False, export_lights=False, export_texcoords=False)
    print("SIZE", os.path.getsize(out))
    if not YARD and sys.argv[-1].startswith("/"):
        render(obs, mats, sys.argv[-1])


def render(obs, mats, outdir):
    cols = [(0.38, 0.018, 0.012), (0.55, 0.57, 0.59), (0.020, 0.052, 0.16), (0.035, 0.11, 0.065), (0.80, 0.80, 0.79), (0.40, 0.035, 0.015)]
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.compute_device_type = "METAL"
    pr.get_devices()
    for dv in pr.devices:
        dv.use = True
    sc.cycles.device = "GPU"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = True
    for m in mats.values():     # back faces transparent, as the game culls them
        nt = m.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        geo, tr, mix = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
        nt.links.new(bsdf.outputs[0], mix.inputs[1])
        nt.links.new(tr.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
    for i, o in enumerate(obs):
        b = mats["body"].copy()
        next(n for n in b.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (*cols[i % len(cols)], 1)
        for k, m in enumerate(o.data.materials):
            if m.name == "body" and not AUDI:
                o.data.materials[k] = b
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    tex = nt.nodes.new("ShaderNodeTexEnvironment")
    tex.image = bpy.data.images.load(bpy.utils.resource_path("LOCAL") + "/datafiles/studiolights/world/forest.exr")
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    nt.links.new(tex.outputs["Color"], bg.inputs["Color"])
    bpy.ops.mesh.primitive_plane_add(size=80)
    g = bpy.data.materials.new("g")
    g.use_nodes = True
    next(n for n in g.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (0.2, 0.19, 0.18, 1)
    bpy.context.object.data.materials.append(g)
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = 640, 420
    sc.render.image_settings.file_format = "JPEG"
    views = os.environ.get("VIEWS", "f,r,s").split(",")
    VIEW = {"b": ((-1.4, 9.0, 2.4), 62), "f": ((5.2, -6.6, 2.0), 50), "r": ((-5.6, 6.2, 2.1), 50), "s": ((9.6, 0, 1.1), 55)}
    only = os.environ.get("ONLY")
    for o in obs:
        if AUDI and "_" in o.name or only and o.name not in only.split(","):
            continue
        for x in obs:
            x.hide_render = x is not o and not AUDI
        for v in views:
            pos, lens = VIEW[v]
            cam.location = pos
            cam.rotation_euler = (Vector((0, 0, 0.75 if o.name not in ("van", "tractor") else 1.15)) - cam.location).to_track_quat("-Z", "Y").to_euler()
            cam.data.lens = lens if o.name not in ("van",) else lens * 0.86
            sc.render.filepath = os.path.join(outdir, f"{o.name}_{v}.jpg")
            bpy.ops.render.render(write_still=True)


main()

"""Podglad perspektywiczny terenu w Blenderze (bez budynkow agenta: szare bryly obrysow).
Uzycie: .venv/bin/python tools/world_render.py  [widok ...]
Krok 1 (venv): wypieka teksture gruntu z splat + orto tak jak shader gry. Krok 2: Blender renderuje."""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f'{ROOT}/game/world'
TEX = f'{ROOT}/game/assets/tex'
TMP = f'{ROOT}/data/build/world_cache'
# nazwa: (kamera x, n, wysokosc nad gruntem), (cel x, n, wys.), ogniskowa
VIEWS = {
    'podole_brama': ((8.5, 21, 2.6), (-4, 2, 0.3), 24),
    'podole_podworko': ((14, -46, 9), (6, -14, 0), 22),
    'podole_wyjazd': ((28, -98, 17), (8, -34, 0), 30),
    'podole_gora': ((10, -70, 110), (10, -20, 0), 40),
    'most': ((-235, -62, 22), (-160, 25, 0), 30),
    'rynek': ((-6, 118, 22), (60, 190, 0), 26),
    'dw756': ((318, -10, 20), (366, 34, 0), 28),
    'wal': ((48, -86, 3.0), (-10, -62, 1.0), 26),
}
HALF_PATCH = 160
TINT = {'g_grass': (.072, .100, .030), 'g_dirt': (.215, .165, .112), 'g_track': (.33, .29, .225), 'g_sand': (.42, .355, .25),
        'g_forest': (.088, .070, .040), 'g_field': (.155, .118, .076), 'g_grass_dry': (.30, .25, .125),
        'g_gravel': (.31, .29, .25), 'g_mud': (.085, .070, .046)}


def bake(name, cx, cn, px=2048):
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    half = HALF_PATCH
    xs = cx - half + (np.arange(px) + 0.5) * (2 * half / px)
    ns = cn + half - (np.arange(px) + 0.5) * (2 * half / px)
    X, N = np.meshgrid(xs, ns)
    splat = [np.asarray(Image.open(f'{OUT}/splat{i}.png')) for i in range(3)]
    c, r = np.clip(((X + 900) * 2).astype(int), 0, 3599), np.clip(((900 - N) * 2).astype(int), 0, 3599)
    W = [splat[0][r, c, 0], splat[0][r, c, 1], splat[0][r, c, 2], splat[1][r, c, 0], splat[1][r, c, 1], splat[1][r, c, 2],
         splat[2][r, c, 0], splat[2][r, c, 1]]
    W = [w.astype(np.float32) / 255 for w in W]
    W = [np.clip(1 - sum(W), 0, 1)] + W
    names = list(TINT)
    size = {'g_field': 4, 'g_gravel': 2}
    col = np.zeros((px, px, 3), np.float32)
    tot = np.full((px, px, 1), 1e-4, np.float32)
    for w, nm in zip(W, names):
        t = (np.asarray(Image.open(f'{TEX}/{nm}_d.jpg').convert('RGB').resize((512, 512))).astype(np.float32) / 255) ** 2.2
        s = 512 / size.get(nm, 3)
        smp = t[((900 - N) * s).astype(int) % 512, ((X + 900) * s).astype(int) % 512]
        k = (np.clip(w * 1.35, 0, 1.4) ** 2.2)[..., None]
        col += smp / t.reshape(-1, 3).mean(0) * np.array(TINT[nm], np.float32) * k
        tot += k
    col /= tot
    orto = np.asarray(Image.open(f'{OUT}/orto.jpg').convert('RGB')).astype(np.float32) / 255
    oc = orto[np.clip(((900 - N) / 1800 * 2048).astype(int), 0, 2047), np.clip(((X + 900) / 1800 * 2048).astype(int), 0, 2047)] ** 2.2
    lum = (oc @ np.array([.2126, .7152, .0722], np.float32))[..., None]
    oc = lum + (oc - lum) * 1.2
    macro = np.clip(oc / np.array([.105, .115, .075], np.float32), .45, 2.1)
    col *= 1 + (macro - 1) * .38
    Image.fromarray((np.clip(col, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)).save(f'{TMP}/bake_{name}.png')


def main(views):
    for v in views:
        cam, tgt, _ = VIEWS[v]
        bake(v, tgt[0], tgt[1])
    procs = []
    for v in views:
        procs.append(subprocess.Popen(['/Applications/Blender.app/Contents/MacOS/Blender', '-b', '--factory-startup', '-P', __file__,
                                       '--', v], stdout=open(f'{TMP}/render_{v}.log', 'w'), stderr=subprocess.STDOUT))
        if len(procs) >= 3:
            procs.pop(0).wait()
    for p in procs:
        p.wait()


def blender(view):
    import bpy, numpy as np, math
    from mathutils import Vector
    cam_, tgt_, lens = VIEWS[view]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    H = np.fromfile(f'{OUT}/height.bin', '<u2').reshape(1801, 1801).astype(np.float32) / 1000 - 10
    hat = lambda x, n: float(H[int(round(900 - n)), int(round(x + 900))])
    half = HALF_PATCH
    cx, cn = tgt_[0], tgt_[1]

    def mat(name, img=None, size=1.0, color=(1, 1, 1), rough=0.85, vcol=False, alpha=False, vmul=True):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes['Principled BSDF']
        b.inputs['Roughness'].default_value = rough
        b.inputs['Base Color'].default_value = (*color, 1)
        src = None
        if img:
            tx = nt.nodes.new('ShaderNodeTexImage')
            tx.image = bpy.data.images.load(img)
            uv = nt.nodes.new('ShaderNodeUVMap')
            mp = nt.nodes.new('ShaderNodeMapping')
            mp.inputs['Scale'].default_value = (1 / size, 1 / size, 1)
            nt.links.new(uv.outputs[0], mp.inputs[0])
            nt.links.new(mp.outputs[0], tx.inputs[0])
            src = tx.outputs[0]
        if vcol:
            at = nt.nodes.new('ShaderNodeAttribute')
            at.attribute_name = 'Color'
            if vmul:
                mx = nt.nodes.new('ShaderNodeMix')
                mx.data_type = 'RGBA'
                mx.blend_type = 'MULTIPLY'
                mx.inputs[0].default_value = 1
                if src:
                    nt.links.new(src, mx.inputs[6])
                else:
                    mx.inputs[6].default_value = (*color, 1)
                nt.links.new(at.outputs['Color'], mx.inputs[7])
                src = mx.outputs[2]
            if alpha:
                nt.links.new(at.outputs['Alpha'], b.inputs['Alpha'])
        if src:
            nt.links.new(src, b.inputs['Base Color'])
        return m

    def mesh(name, co, faces, material, uv=None, col=None):
        me = bpy.data.meshes.new(name)
        me.from_pydata(co.tolist(), [], faces)
        li = np.array([v for f in faces for v in f])
        if uv is not None:
            me.uv_layers.new(name='UVMap').data.foreach_set('uv', uv[li].astype(np.float32).ravel())
        if col is not None:
            a = me.color_attributes.new('Color', 'FLOAT_COLOR', 'CORNER')
            a.data.foreach_set('color', col[li].astype(np.float32).ravel())
        me.materials.append(material)
        o = bpy.data.objects.new(name, me)
        sc.collection.objects.link(o)
        return o

    # teren
    n = 2 * half + 1
    xs = np.clip(cx - half + np.arange(n), -900, 900).round()
    ns = np.clip(cn + half - np.arange(n), -900, 900).round()
    X, N = np.meshgrid(xs, ns)
    Z = H[(900 - N).astype(int), (X + 900).astype(int)]
    co = np.stack([X, N, Z], 2).reshape(-1, 3)
    uv = np.stack([(X - (cx - half)) / (2 * half), (N - (cn - half)) / (2 * half)], 2).reshape(-1, 2)
    faces = []
    for r in range(n - 1):
        for c in range(n - 1):
            i = r * n + c
            faces.append((i, i + n, i + 1)); faces.append((i + 1, i + n, i + n + 1))
    mesh('teren', co, faces, mat('teren', f'{TMP}/bake_{view}.png'), uv)
    # nawierzchnie i woda
    sys.path.insert(0, f'{ROOT}/tools')
    from world_gltf import read_glb
    lib = json.load(open(f'{TEX}/materials.json'))
    mats = {}
    for file in ('roads.glb', 'water.glb'):
        for name, mn, pos, col, I, uvr in read_glb(f'{OUT}/{file}'):
            P = np.stack([pos[:, 0], -pos[:, 2], pos[:, 1]], 1)
            m = (np.abs(P[:, 0] - cx) < half) & (np.abs(P[:, 1] - cn) < half)
            sel = I[m[I].any(1)]
            if not len(sel):
                continue
            if mn not in mats:
                if mn == 'water':
                    mats[mn] = mat('water', color=(0.035, 0.03, 0.015), rough=0.06)
                elif mn == 'roadpaint':
                    mats[mn] = mat(mn, color=(0.75, 0.74, 0.7), rough=0.7)
                else:
                    mats[mn] = mat(mn, f'{TEX}/{mn}_d.jpg', lib[mn]['size'], vcol=True, alpha=True)
            used, inv = np.unique(sel, return_inverse=True)
            uvv = None if uvr is None else uvr[used].astype(np.float64) * [1, 1]
            mesh(name, P[used].astype(float), inv.reshape(-1, 3).tolist(), mats[mn], uvv,
                 None if (col is None or mn == 'water') else col[used])
    # bryly budynkow (tylko kontekst)
    mp = json.load(open(f'{OUT}/map.json'))
    gm = mat('bud', color=(0.45, 0.42, 0.38))
    rm = mat('dach', color=(0.18, 0.07, 0.05))
    for k, b in enumerate(mp['buildings']):
        p = np.array(b)
        if np.abs(p.mean(0) - [cx, cn]).max() > half - 5:
            continue
        base = min(hat(*q) for q in p)
        top = base + 3.2 + (k * 7 % 5) * 0.35
        if np.hypot(*(p.mean(0) - [cam_[0], cam_[1]])) < 9:
            continue
        m = len(p)
        co = np.array([[x, y, base - 0.5] for x, y in p] + [[x, y, top] for x, y in p])
        mesh(f'b{k}', co, [(i, (i + 1) % m, (i + 1) % m + m, i + m) for i in range(m)], gm)
        mesh(f'd{k}', co, [tuple(range(m, 2 * m))], rm)
    for d in mp['decks']:
        p = np.array(d['profile'])
        if np.abs(p[:, :2].mean(0) - [cx, cn]).max() > half:
            continue
        t = np.gradient(p[:, :2], axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        nr = np.stack([-t[:, 1], t[:, 0]], 1) * d['width'] / 2
        k = len(p)
        co = np.vstack([np.c_[p[:, :2] + s * nr, p[:, 2] + z] for s, z in ((1, -0.06), (-1, -0.06), (1, -0.8), (-1, -0.8))])
        f = []
        for i in range(k - 1):
            for a, b in ((0, 1), (2, 0), (1, 3), (3, 2)):
                f.append((a * k + i, a * k + i + 1, b * k + i + 1, b * k + i))
        mesh('deck', co, f, gm)

    sun = bpy.data.lights.new('s', 'SUN')
    sun.energy = 4.2
    sun.color = (1.0, 0.76, 0.5)
    sun.angle = math.radians(0.6)
    so = bpy.data.objects.new('s', sun)
    sc.collection.objects.link(so)
    so.rotation_euler = (math.radians(68), 0, math.radians(-70))
    w = bpy.data.worlds.new('w')
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes['Background']
    bg.inputs[0].default_value = (0.35, 0.5, 0.8, 1)
    bg.inputs[1].default_value = 0.7
    cam = bpy.data.cameras.new('c')
    cam.lens = lens
    cam.clip_end = 3000
    co_ = bpy.data.objects.new('c', cam)
    sc.collection.objects.link(co_)
    co_.location = (cam_[0], cam_[1], hat(cam_[0], cam_[1]) + cam_[2])
    t = Vector((tgt_[0], tgt_[1], hat(tgt_[0], tgt_[1]) + tgt_[2]))
    co_.rotation_euler = (t - co_.location).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = co_
    sc.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = 'GPU'
    except Exception as e:
        print(e)
    sc.cycles.samples = 24
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 86
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.exposure = 0.15
    sc.render.filepath = f'{ROOT}/docs/ref/render_terrain_{view}.jpg'
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    if '--' in sys.argv:
        blender(sys.argv[sys.argv.index('--') + 1])
    else:
        main(sys.argv[1:] or list(VIEWS))

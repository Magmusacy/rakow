"""Dalekie masy lasu: impostor kepy drzew zlozony z gotowych impostorow (PIL, bez Blendera).
Gatunek 'forest' nie ma siatek LOD, wiec veg.js rysuje go zawsze jako impostor (2 trojkaty na ~48 m lasu).
Wywolywany z veg_manifest.py: build(species, OUT)."""
import json, struct, random
import numpy as np
from PIL import Image

W, H, FW, FH, F = 48.0, 24.0, 384, 192, 4      # metry kepy, piksele klatki, liczba klatek
PPM = FW / W

def build(species, OUT):
    cache = {}
    def src(sp, vn, k, key):
        v = species[sp]['variants'][vn]['impostor']; f = f"{OUT}/{v['albedo' if key == 'd' else 'normal']}"
        im = cache.get(f)
        if im is None: im = cache[f] = Image.open(f).convert('RGBA')
        fw = im.width // v['frames']; k %= v['frames']
        return im.crop((k * fw, 0, (k + 1) * fw, im.height))
    out = {}
    for vn, mix in (('mix', (('pine', 'a', .3), ('spruce', 'a', .3), ('alder', 'b', .25), ('birch', 'a', .15))),
                    ('pine', (('pine', 'a', .45), ('pine', 'b', .25), ('spruce', 'a', .3)))):
        R = random.Random(len(vn) * 97)
        d = Image.new('RGBA', (FW * F, FH), (30, 46, 22, 0)); nm = Image.new('RGBA', (FW * F, FH), (128, 160, 220, 255))
        def paste(frame, spn, vnn, cx, base, h, shade, widen=1.15):
            k = R.randrange(8)
            a = src(spn, vnn, k, 'd'); n = src(spn, vnn, k, 'n'); bb = a.getchannel('A').point(lambda v: 255 if v > 40 else 0).getbbox()
            a, n = a.crop(bb), n.resize(src(spn, vnn, k, 'd').size).crop(bb)
            hp = max(4, int(h * PPM)); wp = max(3, int(a.width / a.height * hp * widen))
            a, n = a.resize((wp, hp), Image.LANCZOS), n.resize((wp, hp), Image.LANCZOS)
            al = np.asarray(a.getchannel('A'), np.float32)
            al = np.clip(al * 1.5, 0, 255).astype(np.uint8)      # masa lasu: mniej przeswitow
            rgb = np.clip(np.asarray(a.convert('RGB'), np.float32) * shade, 0, 255).astype(np.uint8)
            tile = Image.fromarray(np.dstack([rgb, al]), 'RGBA')
            x0 = int(frame * FW + cx * PPM - wp / 2); y0 = int(FH - base * PPM - hp)
            # obciecie do wlasnej klatki
            l = max(0, frame * FW - x0); r = min(wp, (frame + 1) * FW - x0)
            if r <= l: return
            tile = tile.crop((l, 0, r, hp)); d.alpha_composite(tile, (x0 + l, max(0, y0)), (0, max(0, -y0)))
            nm.paste(n.crop((l, 0, r, hp)).convert('RGB'), (x0 + l, y0), Image.fromarray(al[:, l:r]).point(lambda v: 255 if v > 90 else 0))
        for f in range(F):
            for row, (base, shade, hm) in enumerate(((3.0, .74, 1.0), (1.8, .84, .97), (.8, .94, .9), (0, 1.02, .82))):
                x = 3.0 + R.uniform(-1, 1) + (row % 2) * 1.6
                while x < W - 2.5:
                    u, acc = R.random(), 0
                    for spn, vnn, p in mix:
                        acc += p
                        if u <= acc: break
                    edge = min(1.0, .62 + .38 * min(x, W - x) / 10)
                    paste(f, spn, vnn, x, base, R.uniform(14.5, 20.5) * hm * edge, shade * R.uniform(.9, 1.08))
                    x += R.uniform(2.6, 4.4)
            x = 1.5
            while x < W - 1.5:      # podszyt zakrywa pnie
                sp2, v2, h2 = R.choice((('spruce', 'a', 6.5), ('alder', 'b', 5.5), ('spruce', 'a', 4.5)))
                paste(f, sp2, v2, x, 0, h2 * R.uniform(.75, 1.25), R.uniform(.82, .98), 1.5)
                x += R.uniform(1.8, 3.0)
        names = {'albedo': f'imp_forest_{vn}_d.webp', 'normal': f'imp_forest_{vn}_n.webp'}
        d.save(f"{OUT}/{names['albedo']}", quality=78, method=6, exact=True)
        nm.convert('RGB').save(f"{OUT}/{names['normal']}", quality=60, method=6)
        out[vn] = {'height': H, 'crownRadius': W / 2, 'trunkRadius': 0, 'materials': [],
                   'impostor': dict(names, frames=F, frameWidth=W, frameHeight=H, centerY=H / 2)}
    # pusty glb: loader wymaga pliku
    js = json.dumps({'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': []}]}).encode(); js += b' ' * (-len(js) % 4)
    open(f'{OUT}/forest.glb', 'wb').write(struct.pack('<4sIIII', b'glTF', 2, 20 + len(js), len(js), 0x4E4F534A) + js)
    species['forest'] = {'file': 'forest.glb', 'kind': 'tree', 'variants': out}

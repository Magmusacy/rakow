"""Wycinek ortofoto z siatka metrow i obrysami budynkow planu:  .venv/bin/python tools/orto_crop.py X N BOK_M out.jpg
Czerwone = obrysy z planu (id), zielone = opisy z data/facades/*.json, zolte = osie drog. Siatka co 5 m, etykiety co 10 m (x, n)."""
import glob, json, os, sys
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cx, cn, W = map(float, sys.argv[1:4]); out = sys.argv[4]; PX = 1500; k = PX / W; x0, n1 = cx - W / 2, cn + W / 2
im = Image.new('RGB', (PX, PX))
for i in range(4):
    for j in range(4):
        tx, tn = -900 + 450 * i, -900 + 450 * j
        if tx + 450 < x0 or tx > x0 + W or tn + 450 < n1 - W or tn > n1: continue
        t = Image.open(f'{R}/data/raw/orto_{i}{j}.jpg'); s = t.size[0] / 450
        a, b, c, d = max(x0, tx), min(x0 + W, tx + 450), max(n1 - W, tn), min(n1, tn + 450)
        q = t.crop((int((a - tx) * s), int((tn + 450 - d) * s), int((b - tx) * s), int((tn + 450 - c) * s))).convert('RGB')
        im.paste(q.resize((max(1, round((b - a) * k)), max(1, round((d - c) * k))), 3), (round((a - x0) * k), round((n1 - d) * k)))
D = ImageDraw.Draw(im); P = lambda p: ((p[0] - x0) * k, (n1 - p[1]) * k)
g = int(x0 // 5) * 5
while g < x0 + W: D.line([P((g, n1)), P((g, n1 - W))], fill=(255, 255, 255) if g % 10 == 0 else (150, 150, 150)); g % 10 == 0 and D.text((P((g, n1))[0] + 2, 2), str(g), fill='white'); g += 5
g = int((n1 - W) // 5) * 5
while g < n1: D.line([P((x0, g)), P((x0 + W, g))], fill=(255, 255, 255) if g % 10 == 0 else (150, 150, 150)); g % 10 == 0 and D.text((2, P((x0, g))[1] + 1), str(g), fill='white'); g += 5
for b in json.load(open(f'{R}/data/build/village_plan.json'))['b']:
    if abs(b['cx'] - cx) < W and abs(b['cn'] - cn) < W:
        D.line([P(p) for p in b['ring'] + b['ring'][:1]], fill='red', width=2); D.text(P((b['cx'] - 3, b['cn'])), b['id'], fill='yellow')
for f in glob.glob(f'{R}/data/facades/*.json'):
    for b in json.load(open(f)).get('buildings', []): D.line([P(p) for p in b['ring'] + b['ring'][:1]], fill='lime', width=3); D.text(P(b['ring'][0]), b['id'], fill='lime')
for r in json.load(open(f'{R}/game/world/map.json'))['roads']: D.line([P(p) for p in r['p']], fill='yellow')
im.save(out, quality=90); print(out, f'{k:.1f} px/m, lewy gorny rog x={x0} n={n1}')

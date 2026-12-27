"""compose the renders of people_render.py into docs/ref/render_people_*.jpg (run with .venv python)"""
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.environ.get('PEOPLE_TMP', os.path.join(ROOT, 'data/build/people/render'))
OUT = os.path.join(ROOT, 'docs/ref')


def turn(names, out):
    rows = []
    for n in names:
        tiles = [Image.open(f'{TMP}/{n}_turn{i}.png') for i in range(4)] + [Image.open(f'{TMP}/{n}_lod.png')]
        faces = [Image.open(f'{TMP}/{n}_face{i}.png') for i in range(4)]
        row = Image.new('RGB', (480 * 5 + 960, 960), (30, 30, 30))
        for i, t in enumerate(tiles):
            row.paste(t, (480 * i, 0))
        for i, t in enumerate(faces):
            row.paste(t, (2400 + 480 * (i % 2), 480 * (i // 2)))
        ImageDraw.Draw(row).text((8, 8), n + '  (last full figure = LOD1)', fill='white')
        rows.append(row)
    S = Image.new('RGB', (rows[0].width, 960 * len(rows)))
    for i, r in enumerate(rows):
        S.paste(r, (0, 960 * i))
    S.save(f'{OUT}/{out}', quality=88)


def anim(name, clips, out, views=(0, 1)):
    W, Ht = 270, 380
    S = Image.new('RGB', (W * 8, Ht * len(clips) * len(views)), (30, 30, 30))
    y = 0
    for c in clips:
        for v in views:
            for i in range(8):
                S.paste(Image.open(f'{TMP}/{name}_{c}_{v}_{i}.png'), (W * i, y))
            ImageDraw.Draw(S).text((6, y + 4), f'{name} {c}', fill='white')
            y += Ht
    S.save(f'{OUT}/{out}', quality=85)


if __name__ == '__main__':
    if sys.argv[1] == 'turn':
        turn(sys.argv[3].split(','), sys.argv[2])
    else:
        anim(sys.argv[3], sys.argv[4].split(','), sys.argv[2])

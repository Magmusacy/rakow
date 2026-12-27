"""Procedural tintable surfaces -> game/assets/tex + materials.json (same conventions as tools/make_stone.py):
roof_gloss = lacquered metal tile (rows every 35 cm, waves every 19 cm), paving_blocks = rectangular concrete blocks."""
import json, os
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'game/assets/tex')
N = 1024
rng = np.random.default_rng(35)


def noise(sigma):
    a = ndi.gaussian_filter(rng.standard_normal((N, N)), sigma, mode='wrap')
    return a / a.std()


def save(name, lum, height, size, gloss, **extra):
    Image.fromarray((np.repeat(np.clip(lum, 0, 1)[..., None], 3, 2) * 255).astype('uint8')).save(f'{OUT}/{name}_d.jpg', quality=90)
    px = size / N
    gx = np.clip((np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * px), -1.2, 1.2)
    gy = np.clip((np.roll(height, 1, 0) - np.roll(height, -1, 0)) / (2 * px), -1.2, 1.2)      # image up = +Y
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    Image.fromarray((np.stack([n[..., 0] * .5 + .5, n[..., 1] * .5 + .5, np.full(lum.shape, gloss)], -1) * 255).astype('uint8')).save(f'{OUT}/{name}_n.webp', quality=92)
    a = np.asarray(Image.open(f'{OUT}/{name}_d.jpg').resize((64, 64), Image.BOX)).astype(float) / 255
    m = json.load(open(OUT + '/materials.json'))
    m[name] = dict(size=size, tint=True, src='procedural tools/make_surfaces.py', mean=[round(float(v), 4) for v in (a ** 2.2).mean((0, 1))], **extra)
    json.dump(m, open(OUT + '/materials.json', 'w'), indent=1)
    print(name, m[name])


yy, xx = np.mgrid[0:N, 0:N] / N                          # 0..1 across the tile, yy = down the image = down the slope

# metal tile: 6 rows x 11 waves in 2.1 m
ROWS, WAVES, SIZE = 6, 11, 2.1
t = (yy * ROWS) % 1.0                                    # 0 right under the step above, 1 at the lower edge of the tile
wave = (0.5 + 0.5 * np.cos(2 * np.pi * xx * WAVES)) ** 1.4
drop = np.clip((1 - t) / 0.05, 0, 1)                     # the pressed step: the sheet falls back over 17 mm
height = (0.026 * wave * (0.55 + 0.45 * t) + 0.020 * t) * (0.25 + 0.75 * drop)
lum = 0.82 * (1 - 0.42 * np.exp(-(t / 0.09) ** 2)) * (1 - 0.16 * (1 - wave)) * (1 + 0.10 * np.exp(-((t - 0.9) / 0.07) ** 2) * wave)
save('roof_gloss', lum * (1 + 0.012 * noise(2)), height, SIZE, 0.26, rough=0.24, metal=0.3, bump=1.5)

# rectangular paving blocks: rows of 20 cm, lengths 20/30/40 cm, 1.8 m tile
SIZE, ROWS = 1.8, 9
tone, edge = np.zeros((N, N)), np.zeros((N, N))
for r in range(ROWS):
    while True:
        lens = []
        while sum(lens) < 18:
            lens.append(int(rng.choice([2, 3, 4], p=[.25, .5, .25])))
        if sum(lens) == 18:
            break
    cuts = np.cumsum([0] + lens) * 0.1
    x = (xx[0] * SIZE + rng.uniform(0, SIZE)) % SIZE
    k = np.searchsorted(cuts, x, 'right') - 1
    ex = np.minimum(x - cuts[k], cuts[k + 1] - x)
    rows = slice(round(r * N / ROWS), round((r + 1) * N / ROWS))
    y = (yy[rows, 0] * SIZE) - r * SIZE / ROWS
    ey = np.minimum(y, SIZE / ROWS - y)
    edge[rows] = np.minimum(ex[None, :], ey[:, None])
    tone[rows] = rng.uniform(.9, 1.08, len(lens))[k][None, :]
block = np.clip((edge - 0.002) / 0.004, 0, 1)
height = 0.006 * np.clip((edge - 0.002) / 0.008, 0, 1) + 0.0006 * noise(2)
lum = 0.82 * (block * tone * (1 + .035 * noise(1) + .025 * noise(5)) + (1 - block) * 0.66)
save('paving_blocks', lum, height, SIZE, 0.82)

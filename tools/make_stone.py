"""Procedural rubble masonry of irregular white limestone -> game/assets/tex/stone_white_{d.jpg,n.webp} and its entry in
materials.json (same conventions as tools/fetch_textures.py: neutral albedo for vertex tint, normal XY + roughness)."""
import json, os
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = R + '/game/assets/tex'
N, SIZE = 1024, 2.0                                     # pixels, metres per tile
rng = np.random.default_rng(20)


def noise(sigma):
    a = ndi.gaussian_filter(rng.standard_normal((N, N)), sigma, mode='wrap')
    return a / a.std()


rows, cols = 22, 16                                     # stones about 12 x 9 cm
pts = np.array([((c + (r % 2) * .5 + rng.uniform(-.38, .38)) / cols % 1, (r + rng.uniform(-.36, .36)) / rows % 1) for r in range(rows) for c in range(cols)])
tree = cKDTree(np.concatenate([pts + (i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]) * SIZE)
yy, xx = np.mgrid[0:N, 0:N] / N * SIZE
q = np.stack([xx + 0.013 * noise(9) + 0.004 * noise(3), yy + 0.013 * noise(9) + 0.004 * noise(3)], -1)   # broken outlines
d, i = tree.query(q.reshape(-1, 2), 2)
edge = ((d[:, 1] - d[:, 0]) / 2).reshape(N, N)          # distance to the joint, metres
idx = (i[:, 0] % len(pts)).reshape(N, N)
tone = rng.uniform(.82, 1.1, len(pts))[idx]
tilt = rng.uniform(-1, 1, (len(pts), 2))[idx]
cen = pts[idx] * SIZE
dx, dy = ((xx - cen[..., 0] + 1) % 2 - 1), ((yy - cen[..., 1] + 1) % 2 - 1)
stone = np.clip((edge - 0.004) / 0.005, 0, 1)
height = stone * (0.012 + 0.018 * np.clip(edge / 0.035, 0, 1) ** .6 + 0.05 * (tilt[..., 0] * dx + tilt[..., 1] * dy)
                  + 0.004 * noise(7) + 0.0015 * noise(2)) + (1 - stone) * 0.0015 * noise(2)
lum = stone * tone * (1 + .05 * noise(14) + .035 * noise(3) + .03 * noise(1)) + (1 - stone) * (.68 + .05 * noise(1.5))
lum *= 1 - .14 * np.exp(-((edge - 0.006) / 0.006) ** 2)  # shadowed joint
lum = np.clip((lum / lum.mean() - 1) * 0.75 * 0.78 + 0.78, 0, 1)
Image.fromarray((np.repeat(lum[..., None], 3, 2) * 255).astype('uint8')).save(f'{OUT}/stone_white_d.jpg', quality=88)
px = SIZE / N
gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * px)
gy = (np.roll(height, 1, 0) - np.roll(height, -1, 0)) / (2 * px)          # image up = +Y (OpenGL)
n = np.stack([-gx * 0.85, -gy * 0.85, np.ones_like(gx)], -1)
n /= np.linalg.norm(n, axis=-1, keepdims=True)
rough = np.clip(.88 + .04 * noise(4), 0, 1)
Image.fromarray((np.stack([n[..., 0] * .5 + .5, n[..., 1] * .5 + .5, rough], -1) * 255).astype('uint8')).save(f'{OUT}/stone_white_n.webp', quality=90)
m = json.load(open(OUT + '/materials.json'))
a = np.asarray(Image.open(f'{OUT}/stone_white_d.jpg').resize((64, 64), Image.BOX)).astype(float) / 255
m['stone_white'] = {'size': SIZE, 'tint': True, 'src': 'procedural tools/make_stone.py', 'mean': [round(float(v), 4) for v in (a ** 2.2).mean((0, 1))]}
json.dump(m, open(OUT + '/materials.json', 'w'), indent=1)
print('stone_white', m['stone_white'])

# horizontal clapboard siding, tintable: 10 boards of 20 cm per 2 m tile
M_, S_ = 512, 2.0
y = (np.arange(M_) / M_ * S_) % 0.2 / 0.2               # 0 at the top edge of a board in image space
hgt = np.tile((0.012 * y)[:, None], (1, M_))            # each board leans out towards its lower edge
line = np.tile(np.where(y < 0.09, 0.62, 1.0)[:, None], (1, M_))          # shadow under the board above
g2 = ndi.gaussian_filter(rng.standard_normal((M_, M_)), (0.8, 14), mode='wrap')
lum2 = np.clip(0.8 * line * (1 + 0.02 * g2 / g2.std()), 0, 1)
Image.fromarray((np.repeat(lum2[..., None], 3, 2) * 255).astype('uint8')).save(f'{OUT}/siding_d.jpg', quality=88)
px2 = S_ / M_
gy2 = np.clip((np.roll(hgt, 1, 0) - np.roll(hgt, -1, 0)) / (2 * px2), -0.6, 0.6)
nn = np.stack([np.zeros_like(gy2), -gy2, np.ones_like(gy2)], -1)
nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
Image.fromarray((np.stack([nn[..., 0] * .5 + .5, nn[..., 1] * .5 + .5, np.full((M_, M_), .7)], -1) * 255).astype('uint8')).save(f'{OUT}/siding_n.webp', quality=90)
m = json.load(open(OUT + '/materials.json'))
a = np.asarray(Image.open(f'{OUT}/siding_d.jpg').resize((64, 64), Image.BOX)).astype(float) / 255
m['siding'] = {'size': S_, 'tint': True, 'src': 'procedural tools/make_stone.py', 'mean': [round(float(v), 4) for v in (a ** 2.2).mean((0, 1))]}
json.dump(m, open(OUT + '/materials.json', 'w'), indent=1)
print('siding', m['siding'])

def save_tex(name, lum, height, size, rough):
    N_ = lum.shape[0]
    Image.fromarray((np.repeat(np.clip(lum, 0, 1)[..., None], 3, 2) * 255).astype('uint8')).save(f'{OUT}/{name}_d.jpg', quality=88)
    px = size / N_
    gx = np.clip((np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * px), -1, 1)
    gy = np.clip((np.roll(height, 1, 0) - np.roll(height, -1, 0)) / (2 * px), -1, 1)
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    Image.fromarray((np.stack([n[..., 0] * .5 + .5, n[..., 1] * .5 + .5, np.full((N_, N_), rough)], -1) * 255).astype('uint8')).save(f'{OUT}/{name}_n.webp', quality=90)
    m = json.load(open(OUT + '/materials.json'))
    a = np.asarray(Image.open(f'{OUT}/{name}_d.jpg').resize((64, 64), Image.BOX)).astype(float) / 255
    m[name] = {'size': size, 'tint': True, 'src': 'procedural tools/make_stone.py', 'mean': [round(float(v), 4) for v in (a ** 2.2).mean((0, 1))]}
    json.dump(m, open(OUT + '/materials.json', 'w'), indent=1)
    print(name, m[name])


def soft(M_, sigma):
    a = ndi.gaussian_filter(rng.standard_normal((M_, M_)), sigma, mode='wrap')
    return a / a.std()


# aerated concrete blocks 60 x 24 cm, thin joints, running bond; 2.4 m tile
M_, S_ = 512, 2.4
y, x = np.mgrid[0:M_, 0:M_] / M_ * S_
row = np.floor(y / 0.24).astype(int)
xx = x + (row % 2) * 0.3
jx = np.minimum(xx % 0.6, 0.6 - xx % 0.6)
jy = np.minimum(y % 0.24, 0.24 - y % 0.24)
joint = (np.minimum(jx, jy) < 0.006).astype(float)
tone = rng.uniform(0.92, 1.06, (10, 5))[row % 10, np.floor(xx / 0.6).astype(int) % 4]
lum = 0.82 * tone * (1 + 0.035 * soft(M_, 1.0) + 0.02 * soft(M_, 8)) * (1 - 0.24 * joint)
save_tex('block_aerated', lum, -0.006 * joint + 0.0008 * soft(M_, 1.0), S_, 0.92)

# old plaster fallen off in patches, showing the rubble stone behind; 2 m tile
M_, S_ = 512, 2.0
stone = np.asarray(Image.open(f'{OUT}/stone_white_d.jpg').convert('L').resize((M_, M_))).astype(float) / 255
field = soft(M_, 48) + 0.3 * soft(M_, 9) + 0.1 * soft(M_, 2)
bare = (field > np.quantile(field, 0.84)).astype(float)
lum = np.where(bare > 0.5, stone * 0.72, 0.86 * (1 + 0.035 * soft(M_, 12) + 0.015 * soft(M_, 1.5)))
lip = ndi.gaussian_filter(bare, 1.2, mode='wrap')
lum *= 1 - 0.18 * np.clip(lip * (1 - lip) * 4, 0, 1)
save_tex('plaster_peeled', lum, -0.014 * ndi.gaussian_filter(bare, 0.8, mode='wrap') + bare * 0.012 * (stone - 0.75), S_, 0.93)

# old wavy fibre-cement roofing ("eternit"): 11 waves and two overlapping courses in a 2 m tile, weathered and mottled
M_, S_ = 512, 2.0
y, x = np.mgrid[0:M_, 0:M_] / M_
wave = np.cos(2 * np.pi * 11 * x)                       # u runs along the eave, image rows run down the slope
course = (y * 2) % 1.0                                  # 0 at the top of a sheet, 1 at its exposed lower edge
edge = np.exp(-((1 - course) / 0.02) ** 2) + np.exp(-(course / 0.012) ** 2)
under = np.clip(1 - course / 0.09, 0, 1)                # shadow of the sheet above
sheet_i = (np.floor(x * 2 + np.floor(y * 2) * 0.5).astype(int) % 2) + 2 * np.floor(y * 2).astype(int)
tone = rng.uniform(0.9, 1.08, 4)[sheet_i % 4]
blotch = np.clip(soft(M_, 20) * 0.6 + soft(M_, 5) * 0.4, -2, 2)
lichen = np.clip((soft(M_, 3) + 0.8 * soft(M_, 14) - 1.9) * 1.5, 0, 1)
lum = 0.83 * tone * (1 + 0.085 * wave) * (1 - 0.1 * np.clip(-wave, 0, 1)) * (1 + 0.16 * blotch + 0.06 * soft(M_, 1.0)) * (1 - 0.46 * under) * (1 - 0.25 * edge)
lum = lum + lichen * (0.95 - lum) * 0.55
save_tex('roof_eternit', lum, 0.024 * wave + 0.012 * (course - 0.5), S_, 0.95)

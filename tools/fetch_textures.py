"""Poly Haven (CC0) -> game/assets/tex/<nazwa>_d.jpg (albedo sRGB) + <nazwa>_n.webp (R,G = normal XY (OpenGL), B = roughness).
Materiał w grze: nazwa z MAP. Rozmiar rzeczywisty kafla (m) trafia do game/assets/tex/materials.json"""

import requests, io, json, os, sys
import numpy as np
from PIL import Image
from concurrent.futures import ThreadPoolExecutor

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = R + "/game/assets/tex"
os.makedirs(OUT, exist_ok=True)
# nazwa: (slug, px, metry na kafel, tint_ok = czy kolor z vertex color mnozy (albedo zneutralizowane do jasnej szarosci))
MAP = {
    "plaster": ("plastered_wall_04", 1024, 2.5, 1),
    "plaster_worn": ("worn_plaster_wall", 1024, 3, 1),
    "plaster_cracked": ("worn_cracked_plaster", 1024, 3, 1),
    "brick_red": ("red_brick_03", 1024, 2, 0),
    "brick_white": ("whitewashed_brick", 1024, 2, 1),
    "block_wall": ("concrete_block_wall", 1024, 2.5, 0),
    "limestone": ("old_stone_wall", 1024, 3, 0),
    "stone_blocks": ("large_sandstone_blocks_01", 1024, 4, 1),
    "concrete": ("concrete_wall_008", 1024, 3, 1),
    "concrete_panel": ("precast_concrete_wall", 1024, 2.5, 1),
    "roof_tile": ("clay_roof_tiles_03", 1024, 2.75, 1),        # rows 34 cm, pans 21 cm
    "roof_tile_old": ("roof_09", 1024, 2, 1),
    "roof_metal": ("box_profile_metal_sheet", 1024, 2, 1),
    "roof_corrugated": ("corrugated_iron_02", 1024, 2, 1),
    "rust": ("rusty_metal_02", 1024, 1.5, 0),
    "wood_planks": ("weathered_planks", 1024, 2, 1),
    "wood_painted": ("wood_peeling_paint_weathered", 1024, 2, 1),
    "wood_clean": ("fine_grained_wood", 1024, 1, 1),
    "asphalt": ("tarred_gravel", 2048, 3, 0),
    "asphalt_worn": ("asphalt_04", 2048, 4, 0),
    "concrete_ground": ("concrete_floor_worn_001", 1024, 4, 1),
    "sett": ("cobblestone_square", 1024, 2.2, 0),
    "paving": ("brick_pavement_02", 1024, 2, 1),
    "paving_slabs": ("concrete_pavers_02", 1024, 2.5, 1),
    "cobble": ("cobblestone_floor_08", 1024, 2.5, 0),
    "g_grass": ("leafy_grass", 2048, 3, 0),
    "g_grass_dry": ("withered_grass", 2048, 3, 0),
    "g_sparse": ("sparse_grass", 2048, 3, 0),
    "g_dirt": ("dirt_floor", 1024, 3, 0),
    "g_track": ("gravel_ground_01", 2048, 3, 0),
    "g_gravel": ("gravel_floor_02", 1024, 2, 0),
    "g_forest": ("forest_ground_04", 1024, 3, 0),
    "g_mud": ("brown_mud_leaves_01", 1024, 3, 0),
    "g_field": ("farm_soil", 1024, 4, 0),
    "g_sand": ("sand_01", 1024, 3, 0),
    "bark_pine": ("pine_bark", 1024, 1, 0),
    "bark": ("bark_brown_02", 1024, 1, 0),
    "bark_willow": ("bark_willow", 1024, 1, 0),
}


def im(u):
    r = requests.get(u, timeout=40)
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content))


def one(k):
    slug, px, m, t = MAP[k]
    if os.path.exists(f"{OUT}/{k}_n.webp"):
        return k, "cached"
    try:
        f = requests.get(f"https://api.polyhaven.com/files/{slug}", timeout=20).json()
        q = "2k" if px > 1024 else "1k"
        d = im(f["Diffuse"][q]["jpg"]["url"]).convert("RGB").resize((px, px), Image.LANCZOS)
        n = im(f["nor_gl"][q]["jpg"]["url"]).convert("RGB").resize((px, px), Image.LANCZOS)
        r = im((f.get("Rough") or f["arm"])[q]["jpg"]["url"]).convert("RGB").resize((px, px), Image.LANCZOS)
        a = np.asarray(d).astype(np.float32) / 255
        if t:  # neutralizacja: luminancja znormalizowana do sredniej ~0.78
            l = a @ np.array([0.3, 0.59, 0.11], np.float32)
            l = l / l.mean() * 0.78
            c = a - l.mean()
            a = np.repeat(np.clip(l, 0, 1)[..., None], 3, 2)
        Image.fromarray((a * 255).astype("uint8")).save(f"{OUT}/{k}_d.jpg", quality=86)
        N = np.asarray(n).copy()
        N[..., 2] = np.asarray(r)[..., 1 if "Rough" not in f else 0]
        Image.fromarray(N).save(f"{OUT}/{k}_n.webp", quality=88)
        return k, "ok"
    except Exception as e:
        return k, "FAIL " + slug + " " + repr(e)[:120]


with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(one, MAP))
print([r for r in res if r[1] not in ("ok", "cached")] or "all ok", len(res))
TARGET = {
    "asphalt": (0.122, 0.123, 0.123),
    "asphalt_worn": (0.226, 0.224, 0.218),
    "g_track": (0.36, 0.315, 0.24),
    "sett": (0.225, 0.208, 0.182),
    "cobble": (0.24, 0.225, 0.20),
}


def mean(k):
    a = np.asarray(Image.open(f"{OUT}/{k}_d.jpg").resize((64, 64), Image.BOX)).astype(float) / 255
    return [round(float(x), 4) for x in (a**2.2).mean((0, 1))]


# materials made locally (tools/make_stone.py) keep their entries
kept = {k: v for k, v in (json.load(open(OUT + "/materials.json")) if os.path.exists(OUT + "/materials.json") else {}).items() if str(v.get("src", "")).startswith("procedural")}
json.dump(
    {**kept, **{k: {"size": v[2], "tint": bool(v[3]), "src": v[0], "mean": mean(k), **({"target": TARGET[k]} if k in TARGET else {})} for k, v in MAP.items()}},
    open(OUT + "/materials.json", "w"),
    indent=1,
)
W = 8
S = 180
sh = Image.new("RGB", (W * S, ((len(MAP) + W - 1) // W) * S))
for i, k in enumerate(MAP):
    if os.path.exists(f"{OUT}/{k}_d.jpg"):
        sh.paste(Image.open(f"{OUT}/{k}_d.jpg").resize((S, S)), (i % W * S, i // W * S))
sh.save(R + "/data/build/tex_sheet.jpg")
print(sum(os.path.getsize(OUT + "/" + f) for f in os.listdir(OUT)) / 1e6, "MB")

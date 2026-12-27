"""Pobiera arkusze GUGiK wg skorowidzow (data/raw/index): NMT 1 m, NMPT 1 m, LAZ 4 p/m2 (nalot 2023, EVRF2007).
LAZ: tylko arkusze przecinajace obszar (sprawdzane zapytaniem Range o naglowek). Wznawia przerwane pobrania (curl -C -)."""

import requests, json, os, subprocess, struct
from concurrent.futures import ThreadPoolExecutor

R = os.path.join(os.path.dirname(__file__), "../data/raw")
AREA = (644200 - 900, 313800 - 900, 644200 + 900, 313800 + 900)


def urls(name, batch):
    return [x["url_do_pobrania"] for x in json.load(open(f"{R}/index/{name}.json")) if f"/{batch}/" in x["url_do_pobrania"]]


def laz_hits(u):
    h = requests.get(u, headers={"Range": "bytes=0-374"}, timeout=30).content
    maxx, minx, maxy, miny = struct.unpack("<4d", h[179:211])
    hit = minx < AREA[2] and maxx > AREA[0] and miny < AREA[3] and maxy > AREA[1]
    print(u.rsplit("/", 1)[1], "local x", minx - 644200, maxx - 644200, "n", miny - 313800, maxy - 313800, "USE" if hit else "skip", flush=True)
    return hit


def get(job):
    u, sub = job
    os.makedirs(f"{R}/{sub}", exist_ok=True)
    p = f"{R}/{sub}/{u.rsplit('/', 1)[1]}"
    size = int(requests.head(u, timeout=60).headers["content-length"])
    for _ in range(20):
        if os.path.exists(p) and os.path.getsize(p) == size:
            return f"ok {p}"
        subprocess.run(["curl", "-s", "-C", "-", "--speed-limit", "2000", "--speed-time", "30", "-o", p, u])
    return f"FAIL {p}"


if __name__ == "__main__":
    jobs = [(u, "nmt") for u in urls("nmt_evrf", 77656)] + [(u, "nmpt") for u in urls("nmpt_evrf", 77655)]
    jobs += [(u, "laz") for u in urls("lidar_evrf", 77654) if laz_hits(u)]
    # najpierw arkusze pokrywajace centrum wsi (Podole, rynek, most)
    first = ["C-c-3-4-3", "C-c-3-4-1", "C-c-3-4-4", "C-c-3-3-4", "C-c-3-4-2", "A-a-1-2-1"]
    jobs.sort(key=lambda j: next((i for i, k in enumerate(first) if k in j[0]), len(first)))
    with ThreadPoolExecutor(6) as ex:
        for r in ex.map(get, jobs):
            print(r, flush=True)

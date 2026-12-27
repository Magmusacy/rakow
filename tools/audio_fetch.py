#!/usr/bin/env python3
"""Download the source recordings used by tools/audio_build.py into data/raw/audio/.

Every source is CC0 / public domain / CC BY. Metadata (title, URL, author, licence)
is stored in data/raw/audio/sources.json and copied into docs/CREDITS.md by the build.
Already downloaded files are skipped.
"""
import html
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "audio"
UA = {"User-Agent": "village-game-audio/1.0 (asset fetch script)"}

BSB = """
big-diesel-engine-s0967 car-interior-80km-h-s0505 car-on-a-road-s1286
bike-on-gravel-mtb-1-s1284 screeching-tires-4-s2371 footsteps-on-gravels-4-s3216
steps-on-gravels-s0510 footsteps-shoe-on-concrete-s0514 fast-steps-on-concrete-s1318
steps-in-the-grass-slow-s1253 steps-in-the-short-grass-s0854 steps-on-a-wooden-floor-1-s1515
step-shoe-on-stone-staircase-s0606 jumping-on-concrete-1-s1835 jumping-on-grass-1-s1839
jumping-on-dirt-road-1-s1837 jumping-on-wooden-pontoon-1-s1841 splash-small-1-s1529
splash-small-2-s1530 splash-small-3-s1531 splash-small-4-s1532
splash-small-5-s1533 splash-small-6-s1534 synthetic-coat-rubbed-s1104
common-blackbird-30-s3503 common-blackbird-13-s3486 common-blackbird-3-s3476
swallows-1-s1015 evening-birds-s1859 countryside-3-s1911
frogs-1-s0997 pond-in-a-field-s0691 field-cricket-s1020
forest-wind-in-the-trees-s0904 wind-in-a-tree-s0659 barking-dog-s0916
song-of-rooster-s0283 cock-song-1-s0440 tractor-2-s0133
church-bell-s0135 brooklet-s0864 grinding-metal-gate-s0683
creaking-metallic-door-s0616 grinding-metal-barrier-closure-1-s2358 car-door-2-s1276
recent-car-horn-1-s0257 handbrake-activated-1-s3100 handbrake-released-1-s3104
car-turn-signals-2-s3107 car-trunk-1-s1512
""".split()

# key: (Wikimedia Commons file title, author, licence, file extension)
COMMONS = {
    "passat": (
        "Volkswagen Passat B5 1.9 TDI (remapped, 185 hp) - engine and exhaust sound (YouTube 12P7SQ 48k4).opus",
        "tomeko0o3769 (YouTube)",
        "CC BY 3.0",
    ),
    "sparrow1": ("House Sparrow 202279702.wav", "*ngoomie", "CC0"),
    "sparrow2": ("Joseph Sardin - Passer domesticus tschilp call.oga", "Joseph Sardin", "CC0"),
}


def get(url, tries=5):
    for attempt in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(8 * (attempt + 1))


def fetch_bsb(meta, slug):
    if "-s" not in slug:
        return
    num = slug[-4:]
    wav = RAW / f"bsb{num}.wav"
    if wav.exists() and f"bsb{num}" in meta:
        return
    page = get(f"https://bigsoundbank.com/{slug}.html").decode("utf-8", "replace")
    if "CC0 (public domain)" not in page:
        raise RuntimeError(f"{slug}: CC0 marker missing on the sound page")
    title = html.unescape(re.search(r"<title>(.*?) — ", page, re.S).group(1))
    wav.write_bytes(get(f"https://bigsoundbank.com/UPLOAD/bwf-en/{num}.wav"))
    meta[f"bsb{num}"] = dict(
        title=title,
        url=f"https://bigsoundbank.com/{slug}.html",
        author="Joseph Sardin (BigSoundBank)",
        licence="CC0 1.0",
    )
    time.sleep(1)


def fetch_commons(meta, key, title, author, licence):
    ext = title.rsplit(".", 1)[1]
    src = RAW / f"{key}.{ext}"
    page = "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(title.replace(" ", "_"))
    if not src.exists():
        src.write_bytes(
            get("https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(title))
        )
        time.sleep(3)
    meta[key] = dict(title=title, url=page, author=author, licence=licence)
    if ext != "wav":
        out = RAW / (f"{key}.wav" if ext == "opus" else f"{key}_c.wav")
    else:
        out = RAW / f"{key}_c.wav"
    if not out.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", "44100", str(out)], check=True)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / "sources.json"
    meta = json.loads(path.read_text()) if path.exists() else {}
    for slug in BSB:
        fetch_bsb(meta, slug)
        path.write_text(json.dumps(meta, indent=1))
    for key, value in COMMONS.items():
        fetch_commons(meta, key, *value)
    path.write_text(json.dumps(meta, indent=1))
    print("sources:", len(meta))


if __name__ == "__main__":
    main()

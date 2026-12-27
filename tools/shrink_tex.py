"""Re-encode large normal/roughness WebP maps in the publish build. Usage: shrink_tex.py DIR"""
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image


def shrink(f):
    old = f.stat().st_size
    if old < 400_000:
        return 0
    buf = io.BytesIO()
    Image.open(f).save(buf, "WEBP", quality=80, method=5)
    if buf.tell() > old * 0.85:
        return 0
    f.write_bytes(buf.getvalue())
    return old - buf.tell()


with ThreadPoolExecutor(6) as ex:
    saved = sum(ex.map(shrink, Path(sys.argv[1]).glob("*_n.webp")))
print("normalne: mniej o %.1f MB" % (saved / 1e6))

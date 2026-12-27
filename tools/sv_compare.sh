#!/bin/sh
# Street View photo next to the same view of the game:
#   sh tools/sv_compare.sh <photo.jpg> "<View.shot() string>" [out.jpg]
# The result goes to the scratchpad (default next to the photo, *_cmp.jpg). Never into game/ or docs/.
# SHOT_OPTS adds options of tools/shot.mjs (e.g. SHOT_OPTS="--q=wysoka").
cd "$(dirname "$0")/.." || exit 1
[ $# -ge 2 ] || { sed -n 2,6p "$0"; exit 1; }
photo=$1; shot=$2; out=${3:-${photo%.*}_cmp.jpg}
case "$(cd "$(dirname "$out")" && pwd)/" in "$PWD"/game/*|"$PWD"/docs/*) echo "refusing to write a photo into game/ or docs/"; exit 1;; esac
size=$(.venv/bin/python -c 'import sys;from PIL import Image;print("%dx%d"%Image.open(sys.argv[1]).size)' "$photo") || exit 1
tmp=$(mktemp -d /private/tmp/rakow_cmp.XXXXXX) || exit 1
sh tools/lock.sh gpu node tools/shot.mjs "$tmp/r" "$shot" --size="$size" $SHOT_OPTS || exit 1
.venv/bin/python - "$photo" "$tmp/r_0.jpg" "$out" <<'PY'
import sys
from PIL import Image, ImageDraw
a, b = (Image.open(p).convert('RGB') for p in sys.argv[1:3])
b = b.resize(a.size)
w, h = a.size
im = Image.new('RGB', (w * 2 + 8, h), (255, 0, 255))
im.paste(a, (0, 0)); im.paste(b, (w + 8, 0))
d = ImageDraw.Draw(im)
for x, t in ((8, 'PHOTO'), (w + 16, 'GAME')):
    d.rectangle((x - 4, h - 22, x + 60, h - 4), fill=(0, 0, 0)); d.text((x, h - 18), t, fill=(255, 255, 255))
im.save(sys.argv[3], quality=90)
print(sys.argv[3])
PY
rm -rf "$tmp"

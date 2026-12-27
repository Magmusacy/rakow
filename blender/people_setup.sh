#!/bin/bash
# Recreates the isolated Blender profile (MPFB extension + CC0 asset packs) and the mocap file used by people.py.
# Does not touch the user's own Blender profile.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export BLENDER_USER_RESOURCES="$ROOT/data/raw/blender_user"
BLENDER=${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}
DL="$ROOT/data/raw/people_dl"
mkdir -p "$DL" "$ROOT/data/raw/mocap_cmu" "$BLENDER_USER_RESOURCES"
curl -sfL -o "$DL/mpfb.zip" 'https://extensions.blender.org/download/sha256:c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad/add-on-mpfb-v2.0.18.zip'
echo "c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad  $DL/mpfb.zip" | shasum -a 256 -c
"$BLENDER" --command extension install-file -r user_default --enable "$DL/mpfb.zip"
DATA="$BLENDER_USER_RESOURCES/extensions/.user/user_default/mpfb/data"
mkdir -p "$DATA"
for p in makehuman_system_assets shirts01 skirts01 dress01 shoes01 hats01 pants01; do
  curl -sfL --retry 3 -o "$DL/$p.zip" "https://files.makehumancommunity.org/asset_packs/$p/${p}_cc0.zip"
  unzip -oq "$DL/$p.zip" -d "$DATA"
done
for c in 07/07_01 08/08_04 09/09_02 16/16_46 35/35_01 91/91_22 91/91_29; do
  curl -sfL -o "$ROOT/data/raw/mocap_cmu/${c#*/}.bvh" "https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/master/data/0$c.bvh"
done

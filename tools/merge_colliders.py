"""Scala data/build/colliders_*.json do game/world/colliders.json (współrzędne do 1 cm)."""
import glob, json, os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rnd(v): return [rnd(x) for x in v] if isinstance(v, list) else round(v, 2) if isinstance(v, float) else v
out = []
for f in sorted(glob.glob(R + '/data/build/colliders_*.json')):
    d = json.load(open(f)); d = d if isinstance(d, list) else d.get('items', [])
    out += [{k: rnd(v) for k, v in c.items()} for c in d]; print(os.path.basename(f), len(d))
tmp = R + f'/game/world/colliders.json.{os.getpid()}.tmp'          # replaced in one step: a game loading mid-build never sees half a file
with open(tmp, 'w') as f: json.dump(out, f, separators=(',', ':'))
os.replace(tmp, R + '/game/world/colliders.json'); print('razem', len(out))

# schody: gra dolicza je do wysokości podłoża tak samo jak mosty
import json as _j, pathlib as _p
_b = _p.Path(__file__).resolve().parent.parent / 'data/build'
_srcs = sorted(_b.glob('ramps_*.json'))
if _srcs:
    (_b.parent.parent / 'game/world/ramps.json').write_text(_j.dumps([r for f in _srcs for r in _j.loads(f.read_text())], separators=(',', ':')))

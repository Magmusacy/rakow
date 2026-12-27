"""sh tools/facades_build.sh [zone]  -- rebuild what the surveys changed (see tools/facades_build.sh)"""
import hashlib, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
import facades_common as C

PY = C.P('.venv/bin/python')
CACHE = C.P('data/build/facades_cache')
STATE = os.path.join(CACHE, 'build.json')
BLENDER = '/Applications/Blender.app/Contents/MacOS/Blender'


def sha(*files):
    h = hashlib.sha1()
    for f in files:
        h.update(open(f, 'rb').read() if os.path.exists(f) else b'-')
    return h.hexdigest()


def digest(o):
    return hashlib.sha1(json.dumps(o, sort_keys=True, default=sorted).encode()).hexdigest()


def run(label, cmd):
    t = time.time()
    r = subprocess.run(cmd, cwd=C.ROOT, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    return label, r.returncode, out, time.time() - t


def main():
    t0 = time.time()
    force = '--force' in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith('-')]
    os.makedirs(CACHE, exist_ok=True)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    zones = C.zone_files()
    for z in only:
        if z not in zones:
            sys.exit(f'no data/facades/{z}.json (zones: {", ".join(zones)})')
    ok = True
    import roof_finish
    roof_finish.apply()                                          # metal-tile finishes survive a regenerated zone
    import walks                                                # surveyed sidewalk changes need the roads rebuilt
    rkey = digest(walks.key()) + sha(C.P('tools/walks.py'), C.P('tools/world_ground.py'), C.P('tools/world_terrain.py'), C.P('tools/world_roads.py'), C.P('tools/world_vectors.py'), C.P('tools/facades_common.py'))
    if state.get('roads') != rkey:
        label, code, out, dt = run('roads', [PY, 'tools/roads_only.py'])
        print(f'roads ({dt:.1f}s): ' + ' | '.join(l for l in out.splitlines() if l.startswith(('walk', 'roads'))))
        if code:
            print(out[-2000:])
            print('FAILED: roads')
            ok = False
        else:
            state['roads'] = rkey
    engine = sha(*[C.P('blender', f) for f in ('facades.py', 'facades_kit.py', 'facades_house.py', 'facades_fence.py', 'facades_struct.py', 'village.py')],
                 C.P('tools/facades_common.py'), C.P('game/assets/tex/materials.json'), C.P('game/world/roads.glb'), C.P('game/world/height.bin'))
    s = C.suppression()
    jobs, keys = [], {}
    for z, f in zones.items():
        k = 'zone:' + z
        keys[k] = sha(f) + engine
        have = all(os.path.exists(os.path.join(CACHE, z + e)) for e in ('.colliders.json', '.tiles.pkl'))
        if (force and (not only or z in only)) or state.get(k) != keys[k] or not have or z in only:
            jobs.append((k, [PY, 'blender/facades.py', z, '--no-merge']))
    # the old generators are rebuilt only when what they must leave out has changed
    plan = C.P('data/build/village_plan.json')
    keys['village'] = digest([sorted(s['ids']), sorted(s['landmarks']), s['rings']]) + sha(plan, C.P('blender/village.py'), C.P('game/world/height.bin'))
    if state.get('village') != keys['village']:
        jobs.append(('village', [PY, 'blender/village.py']))
    keys['fences'] = digest([s['rings'], s['clear_fences'], [l['p'] for l in s['lines'] + s['hedges']], s['gates']]) + sha(
        C.P('tools/place_fences.json'), C.P('blender/fences.py'), C.P('game/world/height.bin'))
    if state.get('fences') != keys['fences']:
        jobs.append(('fences', [PY, 'blender/fences.py']))
    keys['props'] = digest([s['poles'], s['clear_props'], s['clear_poles'], s['gates'], s['rings'], [g['poly'] for g in s['ground'] if g.get('mat') == 'grass']]) + sha(
        C.P('tools/place_props.json'), C.P('blender/props.py'), C.P('tools/facades_common.py'), C.P('game/world/height.bin'))
    if state.get('props') != keys['props']:
        jobs.append(('props', [PY, 'blender/props.py']))
    keys['landmarks'] = digest(sorted(s['landmarks']))
    if state.get('landmarks', digest([])) != keys['landmarks']:
        jobs.append(('landmarks', ['sh', 'tools/lock.sh', 'blender', BLENDER, '-b', '-P', 'blender/landmarks.py']))
    with ThreadPoolExecutor(4) as ex:
        for label, code, out, dt in ex.map(lambda j: run(*j), jobs):
            failed = code != 0 or (label == 'landmarks' and 'glb MB' not in out)
            lines = out.splitlines()
            if label.startswith('zone:') or failed:
                print(out)
            else:
                keep = [l for l in lines if l.startswith(('TOTAL', 'surveyed', 'fences.glb', 'glb MB', 'props.glb'))]
                print(f'{label} ({dt:.1f}s): ' + ' | '.join(keep))
            if failed:
                ok = False
                print(f'FAILED: {label}')
            else:
                state[label] = keys[label]
    for label, cmd in (('apply', [PY, 'tools/facades_apply.py']),):
        label, code, out, dt = run(label, cmd)
        print(out)
        ok &= code == 0
    sys.path.insert(0, C.P('blender'))
    import facades
    facades.merge_and_register()
    label, code, out, dt = run('colliders', [PY, 'tools/merge_colliders.py'])
    print(out.splitlines()[-1] if code == 0 else out)
    ok &= code == 0
    json.dump(state, open(STATE, 'w'))
    owners = {}
    for z, d in C.zones().items():                             # two surveyors describing the same house
        for b in d.get('buildings') or []:
            for n in b.get('replaces') or []:
                owners.setdefault(n, []).append(f'{z}/{b.get("id")}')
    for n, o in owners.items():
        if len({x.split('/')[0] for x in o}) > 1:
            print(f'warn  {n} is replaced by descriptions in two zones: {", ".join(o)}')
    print(f'done in {time.time() - t0:.1f}s' + ('' if ok else '  (WITH FAILURES)'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()

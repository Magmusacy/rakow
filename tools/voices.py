"""Głosy do misji: mowa (systemowa Zosia; męskie głosy przez obniżenie tonu i formantów) oraz „bla bla”.

.venv/bin/python tools/voices.py   ->  game/assets/voice/{mowa,bla}_<id>.mp3 i voice.json (tekst, mówca,
długość i obwiednia głośności 30 Hz, która w grze porusza ustami). Tekst: tools/voice_lines.json.

.venv/bin/python tools/voices.py --check   ->  tylko kontrola istniejących plików
"""
import argparse
import json
import os
import random
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'game/assets/voice')
FFMPEG = '/opt/homebrew/bin/ffmpeg'
SR = 24000
FPS = 30

# formant: współczynnik przesunięcia formantów; pitch: końcowy współczynnik tonu; tempo: mówienia
SPEAKERS = {
    'wojt': dict(formant=.80, pitch=.56, tempo=1.07, eq='equalizer=f=130:t=q:w=1:g=3,equalizer=f=2600:t=q:w=1.2:g=2.5', f0=108),
    'gracz': dict(formant=.86, pitch=.66, tempo=1.14, eq='equalizer=f=180:t=q:w=1:g=2,equalizer=f=3000:t=q:w=1.2:g=3', f0=138),
    'zdzisiek': dict(formant=.76, pitch=.50, tempo=1.02, eq='equalizer=f=110:t=q:w=1:g=4,equalizer=f=2400:t=q:w=1.2:g=3', f0=92),
    'mietek': dict(formant=.88, pitch=.60, tempo=.92, eq='equalizer=f=900:t=q:w=1:g=3,equalizer=f=3000:t=q:w=1.2:g=2', f0=128),
    'seba': dict(formant=.90, pitch=.74, tempo=1.25, eq='equalizer=f=3200:t=q:w=1.2:g=3', f0=152),
    'halinka': dict(formant=1.06, pitch=1.10, tempo=1.18, eq='equalizer=f=3400:t=q:w=1.2:g=3', f0=236),
    'jolka': dict(formant=.98, pitch=.96, tempo=1.22, eq='equalizer=f=2900:t=q:w=1.2:g=3', f0=212),
    'bartek': dict(formant=.88, pitch=.70, tempo=1.22, eq='equalizer=f=2900:t=q:w=1.2:g=3', f0=146),
    'telefon': dict(formant=.70, pitch=.46, tempo=.90, eq='highpass=f=380,lowpass=f=2600,tremolo=f=38:d=.45', f0=84),
    'chlop': dict(formant=.83, pitch=.62, tempo=1.16, eq='equalizer=f=160:t=q:w=1:g=2,equalizer=f=2800:t=q:w=1.2:g=3', f0=122),
    'baba': dict(formant=.95, pitch=.90, tempo=1.12, eq='equalizer=f=3000:t=q:w=1.2:g=2', f0=200),
    'kasjerka': dict(formant=1.0, pitch=1.0, tempo=1.03, eq='equalizer=f=3200:t=q:w=1.2:g=1.5', f0=215),
}
# akustyka: otwarty rynek (ciche, późne odbicie) i sklep (krótkie, gęste)
ROOMS = {'rynek': 'aecho=0.95:0.9:74|131:0.07|0.04', 'sklep': 'aecho=0.95:0.9:19|33|52:0.16|0.11|0.07'}


def decode(path, filters=None):
    cmd = [FFMPEG, '-v', 'error', '-i', path] + (['-af', filters] if filters else []) + ['-f', 'f32le', '-ac', '1', '-ar', str(SR), '-']
    return np.frombuffer(subprocess.run(cmd, check=True, capture_output=True).stdout, np.float32).copy()


def encode(x, path, filters):
    cmd = [FFMPEG, '-v', 'error', '-y', '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-i', '-', '-af', filters,
           '-ar', str(SR), '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '48k', path]
    subprocess.run(cmd, check=True, input=x.astype(np.float32).tobytes())


def trim(x, floor=.008):
    loud = np.flatnonzero(np.abs(x) > floor)
    if not len(loud):
        return x
    return x[max(0, loud[0] - int(.03 * SR)):loud[-1] + int(.08 * SR)]


def level(x, target=.11, peak=.89):
    """równa głośność części mówionych, bez przesterowania"""
    voiced = x[np.abs(x) > .01]
    if len(voiced):
        x = x * (target / np.sqrt(np.mean(voiced ** 2)))
    return np.tanh(x / peak) * peak


def speech(text, who, tmp):
    s = SPEAKERS[who]
    aiff = os.path.join(tmp, 'a.aiff')
    subprocess.run(['say', '-v', 'Zosia', '-r', '176', '-o', aiff, text], check=True)
    f = ['aresample=%d' % SR]
    if s['formant'] != 1:
        # przepróbkowanie obniża ton i formanty razem, rubberband dokłada sam ton
        f += ['asetrate=%d' % round(SR * s['formant']), 'aresample=%d' % SR,
              'rubberband=pitch=%.3f:tempo=%.3f:formant=preserved:pitchq=quality' % (s['pitch'] / s['formant'], s['tempo'] / s['formant'])]
    elif s['tempo'] != 1:
        f += ['atempo=%.3f' % s['tempo']]
    f += ['highpass=f=65', s['eq'], 'lowpass=f=9500']
    return level(trim(decode(aiff, ','.join(f))))


VOWELS = {'a': (750, 1250), 'e': (550, 1800), 'i': (320, 2300), 'o': (520, 950), 'u': (340, 800), 'y': (420, 1700),
          'ą': (520, 950), 'ę': (550, 1700), 'ó': (340, 800)}


def syllables(text):
    """lista (samogłoska albo None dla pauzy, czy koniec zdania i jakim znakiem)"""
    out, prev = [], ''
    for c in text.lower():
        if c in VOWELS:
            if not (prev == 'i' and c != 'i'):  # „ie”, „ia”: jedna sylaba
                out.append(c)
            else:
                out[-1] = c
        elif c in ',;:' and out:
            out.append((None, ','))
        elif c in '.!?' and out:
            out.append((None, c))
        prev = c
    return out


def babble(text, who, seconds, seed):
    s, rng = SPEAKERS[who], random.Random(seed)
    syl = syllables(text)
    cost = [1.0 if isinstance(v, str) else (.7 if v[1] == ',' else 1.3) for v in syl]
    while syl and not isinstance(syl[-1], str):
        cost.pop()
        last = syl.pop()[1]
    unit = seconds / max(sum(cost), 1)
    out = np.zeros(int(seconds * SR) + SR // 10)
    # zdania: ton opada, w pytaniu rośnie pod koniec
    marks = [v[1] for v in syl if not isinstance(v, str) and v[1] in '.!?'] + [text.strip()[-1]]
    ends = [i for i, v in enumerate(syl) if not isinstance(v, str) and v[1] in '.!?'] + [len(syl)]
    t, start = 0.0, 0
    for end, mark in zip(ends, marks):
        n = max(1, end - start)
        for k in range(start, end):
            v, dur = syl[k], cost[k] * unit
            if isinstance(v, str):
                u = (k - start) / n
                tune = 1.12 - .24 * u + (.45 * max(0, u - .65) / .35 if mark == '?' else 0) + (.1 if mark == '!' else 0)
                f0 = s['f0'] * tune * (1 + rng.uniform(-.07, .09))
                m = int(dur * .86 * SR)
                ts = np.arange(m) / SR
                phase = 2 * np.pi * np.cumsum(f0 * (1 + .04 * np.sin(2 * np.pi * 5.5 * ts) + .05 * np.sin(np.pi * ts / ts[-1]))) / SR
                f1, f2 = VOWELS[v]
                k_f = .86 if who != 'kasjerka' else 1.05
                wave = np.zeros(m)
                for h in range(1, int(4200 / f0)):
                    fr = h * f0
                    gain = (np.exp(-((fr - f1 * k_f) / 180) ** 2) + .55 * np.exp(-((fr - f2 * k_f) / 260) ** 2) + .025) / h ** .5
                    wave += gain * np.sin(h * phase)
                env = np.minimum(1, ts / .025) * np.minimum(1, (ts[-1] - ts) / .045)
                env *= .75 + .25 * np.sin(np.pi * ts / ts[-1])
                a = int(t * SR)
                out[a:a + m] += wave * env * rng.uniform(.8, 1.0)
            t += dur
        t += cost[end] * unit if end < len(syl) else 0
        start = end + 1
    out /= max(1e-9, np.abs(out).max())
    return level(trim(out * .5), target=.125)


def envelope(x):
    hop = SR // FPS
    r = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x), hop)])
    top = np.percentile(r, 92) or 1
    return [int(round(min(1, max(0, (v - .012) / top)) * 9)) for v in r]


def check(lines):
    with open(os.path.join(OUT, 'voice.json'), encoding='utf8') as file:
        meta = json.load(file)
    if meta['fps'] != FPS or set(meta['lines']) != set(lines):
        raise ValueError('Niezgodna lista kwestii lub częstotliwość obwiedni')
    for key, (who, text) in lines.items():
        entry = meta['lines'][key]
        if (who, text) != (entry['who'], entry['text']):
            raise ValueError(f'{key} — zmieniony tekst lub mówca')
        for mode in ('mowa', 'bla'):
            name = f'{mode}_{key}.mp3'
            y = decode(os.path.join(OUT, name))
            if not len(y) or not .01 < np.max(np.abs(y)) < 1:
                raise ValueError(f'{name} — cisza lub przesterowanie')
            if abs(len(y) / SR - entry[mode]['dur']) > .001:
                raise ValueError(f'{name} — niezgodny czas trwania')
            env = ''.join(map(str, envelope(y)))
            if env != entry[mode]['env']:
                raise ValueError(f'{name} — obwiednia ust nie odpowiada nagraniu')
    print(f'Sprawdzono {len(lines)} kwestii w obu trybach głosu.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='sprawdź napisy i nagrania bez zapisu')
    parser.add_argument('--all', action='store_true', help='nagraj wszystko od nowa')
    args = parser.parse_args()
    with open(os.path.join(ROOT, 'tools/voice_lines.json'), encoding='utf8') as file:
        lines = json.load(file)
    if args.check:
        return check(lines)
    os.makedirs(OUT, exist_ok=True)
    try:
        old = {} if args.all else json.load(open(os.path.join(OUT, 'voice.json'), encoding='utf8'))['lines']
    except FileNotFoundError:
        old = {}

    def record(job):
        i, (key, (who, text)) = job
        have = all(os.path.exists(os.path.join(OUT, f'{m}_{key}.mp3')) for m in ('mowa', 'bla'))
        if have and key in old and (old[key]['who'], old[key]['text']) == (who, text):
            return key, old[key]  # bez zmian: nagranie zostaje
        room = ROOMS['sklep' if key[0] == 't' or key == 'leave' else 'rynek']
        entry = {'who': who, 'text': text}
        with tempfile.TemporaryDirectory() as tmp:
            x = speech(text, who, tmp)
        for mode, sig in (('mowa', x), ('bla', babble(text, who, len(x) / SR - .08, 100 + i))):
            path = os.path.join(OUT, '%s_%s.mp3' % (mode, key))
            encode(sig, path, room + ',alimiter=limit=0.89:level=false')
            y = decode(path)
            entry[mode] = {'dur': round(len(y) / SR, 3), 'env': ''.join(map(str, envelope(y)))}
        return key, entry

    with ThreadPoolExecutor(4) as pool:
        meta = {'fps': FPS, 'lines': dict(pool.map(record, enumerate(lines.items())))}
    json.dump(meta, open(os.path.join(OUT, 'voice.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('kwestii', len(meta['lines']))


if __name__ == '__main__':
    main()

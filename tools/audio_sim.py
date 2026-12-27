#!/usr/bin/env python3
"""Offline mixdown of the 40 s scripted drive (car sounds only, no ambience/one-shots).

The gain/rate law is not re-implemented: node imports carMix() from game/js/audio.js and
evaluates the scenario taken from game/test_audio.html. Only playback (variable-rate
loops, one-pole parameter smoothing, filters) is redone in numpy.
Usage: audio_sim.py out.wav
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import lfilter, resample_poly

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "game" / "assets" / "audio"
SR = 44100
BLOCK = 512
SECONDS = 40

NODE = r"""
import { readFileSync } from 'node:fs';
const [root, dt, n] = [process.argv[1], Number(process.argv[2]), Number(process.argv[3])];
const { carMix } = await import(root + '/game/js/audio.js');
const manifest = JSON.parse(readFileSync(root + '/game/assets/audio/manifest.json'));
const html = readFileSync(root + '/game/test_audio.html', 'utf8');
const scenario = new Function(html.match(/<script id="scenario">([\s\S]*?)<\/script>/)[1] + '; return driveScenario;')();
const clamp = (v) => Math.min(1, Math.max(0, v));
let load = 0, boost = 0; const frames = [];
for (let i = 0; i < n; i++) {
  const car = scenario(i * dt);
  load += (clamp(car.throttle) - load) * (1 - Math.exp(-dt / 0.08));
  const target = load * clamp((car.rpm - 1300) / 1400);
  boost += (target - boost) * (1 - Math.exp(-dt / (target > boost ? 0.45 : 0.18)));
  const m = carMix(manifest.mix, manifest.engineBands, { ...car, load, boost: car.engineOn ? boost : 0 });
  frames.push({ car, m });
}
process.stdout.write(JSON.stringify(frames));
"""


def biquad(kind, f0, q=0.7, gain_db=0.0):
    w = 2 * np.pi * min(f0, SR * 0.45) / SR
    alpha = np.sin(w) / (2 * q)
    c = np.cos(w)
    if kind == "lowpass":  # Web Audio treats Q of a lowpass in dB
        alpha = np.sin(w) / (2 * 10 ** (q / 20))
        b, a = [(1 - c) / 2, 1 - c, (1 - c) / 2], [1 + alpha, -2 * c, 1 - alpha]
    else:
        g = 10 ** (gain_db / 40)
        b, a = [1 + alpha * g, -2 * c, 1 - alpha * g], [1 + alpha / g, -2 * c, 1 - alpha / g]
    return np.array(b) / a[0], np.array(a) / a[0]


def main(out):
    manifest = json.loads((ASSETS / "manifest.json").read_text())
    n = int(SECONDS * SR / BLOCK)
    dt = BLOCK / SR
    frames = json.loads(subprocess.run(
        ["node", "--input-type=module", "-e", NODE, str(ROOT), str(dt), str(n)],
        capture_output=True, text=True, check=True).stdout)

    def load(name):
        x, sr = sf.read(ASSETS / manifest["sounds"][name]["file"])
        if sr != SR:
            x = resample_poly(x, SR, sr, axis=0)
        return x

    total = n * BLOCK

    def smooth(values, tau):
        v = np.asarray(values, float)
        a = np.exp(-dt / tau)
        y, _ = lfilter([1 - a], [1, -a], v, zi=[v[0] * a])
        return np.interp(np.arange(total), np.arange(n) * BLOCK, y)

    def play(name, gain, rate):
        x = load(name)
        pos = np.cumsum(rate) - rate[0]
        return np.interp(pos % len(x), np.arange(len(x) + 1), np.append(x, x[0])) * gain

    car_bus = np.zeros(total)
    engine = np.zeros(total)
    for k, nominal in enumerate(manifest["engineLoops"]):
        rate = smooth([f["m"]["engine"][k]["rate"] for f in frames], 0.03)
        for side in ("on", "off"):
            g = smooth([f["m"]["engine"][k][side] for f in frames], 0.04)
            engine += play(f"eng_{nominal}_{side}", g, rate)
    t = np.arange(total) / SR
    on = np.array([f["car"]["engineOn"] for f in frames])
    t_on = np.argmax(on) * dt
    t_off = (len(on) - np.argmax(on[::-1])) * dt
    env = np.clip((t - t_on - 2.6) / 0.7, 0, 1) * np.where(t < t_off, 1, np.exp(-np.maximum(t - t_off, 0) / 0.06))
    engine *= env
    turbo = play("turbo", smooth([f["m"]["turbo"]["gain"] for f in frames], 0.08),
                 smooth([f["m"]["turbo"]["rate"] for f in frames], 0.08))

    def block_filter(x, kind, freqs, q=0.7, gains=None):
        y = np.empty_like(x)
        zi = np.zeros(2)
        for i in range(n):
            b, a = biquad(kind, freqs[i], q, 0 if gains is None else gains[i])
            y[i * BLOCK : (i + 1) * BLOCK], zi = lfilter(b, a, x[i * BLOCK : (i + 1) * BLOCK], zi=zi)
        return y

    low_f = smooth([f["m"]["filter"]["lowpass"] for f in frames], 0.12)[::BLOCK]
    boom_g = smooth([f["m"]["filter"]["boomDb"] for f in frames], 0.12)[::BLOCK]
    boom_f = [manifest["mix"]["engine"]["intBoomHz"]] * n
    car_bus += block_filter(block_filter(engine, "peaking", boom_f, 1.1, boom_g), "lowpass", low_f)
    car_bus += block_filter(turbo, "lowpass", low_f)

    tyre_bus = np.zeros(total)
    for name in sorted(set(manifest["mix"]["tyre"]["loop"].values())):
        g = smooth([f["m"]["tyre"]["gain"] if f["m"]["tyre"]["loop"] == name else 0 for f in frames], 0.07)
        if g.max() > 1e-4:
            rate = smooth([f["m"]["tyre"]["rate"] for f in frames], 0.1)
            tyre_bus += play(name, g, rate)
    car_bus += block_filter(tyre_bus, "lowpass", smooth([f["m"]["tyre"]["lowpass"] for f in frames], 0.1)[::BLOCK])
    for name, key, tau in (("road_interior", "road", 0.15), ("wind_drive", "wind", 0.2), ("skid", "skid", 0.05)):
        car_bus += play(name, smooth([f["m"][key] for f in frames], tau), np.ones(total))

    for name, when in (("engine_start", t_on), ("engine_stop", t_off)):
        x = load(name) * manifest["mix"]["engine"]["startGain"]
        i = int(when * SR)
        car_bus[i : i + len(x)] += x[: total - i]
    peak = np.abs(car_bus).max()
    sf.write(out, np.clip(car_bus, -1, 1), SR, subtype="PCM_16")
    print(f"car mixdown: peak {peak:.3f}, rms {np.sqrt(np.mean(car_bus ** 2)):.3f}, "
          f"samples over full scale {int((np.abs(car_bus) > 1).sum())}")


if __name__ == "__main__":
    main(sys.argv[1])

#!/usr/bin/env python3
"""Build every game sound into game/assets/audio/ plus manifest.json.

Run tools/audio_fetch.py first. Recordings are CC0 / PD / CC BY (see docs/CREDITS.md);
the rest is synthesised here. Deterministic (fixed RNG seed).

Loops are built circular. MP3 loops are padded with their own wrapped-around content
(PAD seconds on both sides) and the manifest gives loopStart/loopEnd inside that
region, so encoder delay cannot produce a seam.
"""
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter, resample_poly, sosfilt, sosfiltfilt

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "audio"
OUT = ROOT / "game" / "assets" / "audio"
SR = 44100
PAD = 0.5
rng = np.random.default_rng(10)
manifest = {"sounds": {}, "groups": {}}
used = set()


# ---------------------------------------------------------------- basics
def load(key, t0=0.0, t1=None, mono=True):
    used.add(key)
    name = f"{key}_c.wav" if (RAW / f"{key}_c.wav").exists() else f"{key}.wav"
    with sf.SoundFile(RAW / name) as f:
        sr = f.samplerate
        f.seek(int(t0 * sr))
        n = -1 if t1 is None else int((t1 - t0) * sr)
        x = f.read(n, dtype="float64", always_2d=True)
    if sr != SR:
        x = resample_poly(x, SR, sr, axis=0)
    if mono:
        return x.mean(axis=1)
    return x[:, :2] if x.shape[1] > 1 else np.repeat(x, 2, axis=1)


def filt(x, kind, f, order=4, zero=True):
    sos = butter(order, f, kind, fs=SR, output="sos")
    return (sosfiltfilt if zero else sosfilt)(sos, x, axis=0)


def hp(x, f, order=4):
    return filt(x, "highpass", f, order)


def lp(x, f, order=4):
    return filt(x, "lowpass", f, order)


def bp(x, a, b, order=2):
    return filt(x, "bandpass", [a, b], order)


def peak_eq(x, f0, gain_db, q=1.0):
    a = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / SR
    al = np.sin(w) / (2 * q)
    b = np.array([1 + al * a, -2 * np.cos(w), 1 - al * a])
    d = np.array([1 + al / a, -2 * np.cos(w), 1 - al / a])
    return lfilter(b / d[0], d / d[0], x, axis=0)


def fade(x, fin=0.005, fout=0.03):
    x = x.copy()
    for n, sl in ((int(fin * SR), slice(None)), (int(fout * SR), slice(None, None, -1))):
        n = min(n, len(x))
        if n:
            ramp = np.sin(np.linspace(0, np.pi / 2, n)) ** 2
            if x.ndim == 2:
                ramp = ramp[:, None]
            x[sl][:n] *= ramp
    return x


def stretch(x, factor):
    """Resample so the sound is `factor` times higher in pitch (and shorter)."""
    idx = np.arange(0, len(x) - 1, factor)
    if x.ndim == 1:
        return np.interp(idx, np.arange(len(x)), x)
    return np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in range(x.shape[1])], axis=1)


def add_at(buf, x, t, gain=1.0):
    i = int(t * SR)
    n = min(len(x), len(buf) - i)
    if n > 0:
        buf[i : i + n] += x[:n] * gain


def circ_add(buf, x, i, gain=1.0):
    idx = (i + np.arange(len(x))) % len(buf)
    np.add.at(buf, idx, x * gain)


def circ_noise(n, lo, hi, tilt=0.0):
    """Periodic band-limited noise (irfft of a shaped random spectrum), unit RMS."""
    f = np.fft.rfftfreq(n, 1 / SR)
    mag = 1 / (1 + (lo / np.maximum(f, 1e-3)) ** 6) / (1 + (f / hi) ** 6)
    mag *= (np.maximum(f, 20) / 1000.0) ** tilt
    spec = mag * (rng.standard_normal(len(f)) + 1j * rng.standard_normal(len(f)))
    spec[0] = 0
    y = np.fft.irfft(spec, n)
    return y / (np.sqrt(np.mean(y**2)) + 1e-12)


def make_loop(x, xf):
    """Circular loop of len(x)-xf seconds: tail crossfaded (equal power) into head."""
    n = int(xf * SR)
    body = x[:-n].copy()
    t = np.linspace(0, np.pi / 2, n)
    a, b = np.sin(t), np.cos(t)
    if x.ndim == 2:
        a, b = a[:, None], b[:, None]
    body[:n] = body[:n] * a + x[-n:] * b
    return body


def even_level(x, win=1.5, amount=0.7):
    """Gently even out slow level swings so a loop does not pump."""
    mono = x if x.ndim == 1 else x.mean(axis=1)
    n = int(win * SR)
    c = np.concatenate([[0], np.cumsum(mono**2)])
    idx = np.arange(len(mono))
    a = np.clip(idx - n // 2, 0, len(mono))
    b = np.clip(idx + n // 2, 0, len(mono))
    rms = np.sqrt((c[b] - c[a]) / np.maximum(b - a, 1) + 1e-12)
    g = (np.median(rms) / rms) ** amount
    g = np.clip(g, 0.4, 2.5)
    return x * (g if x.ndim == 1 else g[:, None])


# ---------------------------------------------------------------- loudness
def k_weight(x):
    y = resample_poly(x, 48000, SR, axis=0)
    y = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], y, axis=0)
    return lfilter([1.0, -2.0, 1.0], [1, -1.99004745483398, 0.99007225036621], y, axis=0)


def loudness(x, window=None):
    """Integrated-like (ungated) K-weighted loudness, or the loudest `window` seconds."""
    y = k_weight(x)
    p = y**2 if y.ndim == 1 else (y**2).sum(axis=1)
    if window:
        n = min(int(window * 48000), len(p))
        c = np.concatenate([[0], np.cumsum(p)])
        m = (c[n:] - c[:-n]).max() / n
    else:
        m = p.mean()
    return -0.691 + 10 * np.log10(m + 1e-20)


def normalise(x, lufs, window=None, peak_db=-1.5):
    x = x * 10 ** ((lufs - loudness(x, window)) / 20)
    lim = 10 ** (peak_db / 20)
    pk = np.abs(x).max()
    if pk > lim:
        # soft-knee saturation for short transients, so loud targets are still reached
        knee = lim * 0.6
        a = np.abs(x)
        x = np.where(a > knee, np.sign(x) * (knee + (lim - knee) * np.tanh((a - knee) / (lim - knee))), x)
    return x


# ---------------------------------------------------------------- output
def save_wav(name, x, rate=32000, loop=True):
    y = x
    if rate != SR:
        if loop:
            n = int(0.05 * SR)
            y = np.concatenate([x[-n:], x, x[:n]])
            y = resample_poly(y, rate, SR, axis=0)
            m = int(round(n * rate / SR))
            y = y[m : m + int(round(len(x) * rate / SR))]
        else:
            y = resample_poly(x, rate, SR, axis=0)
    path = OUT / f"{name}.wav"
    sf.write(path, np.clip(y, -0.99, 0.99), rate, subtype="PCM_16")
    entry = {"file": path.name, "loop": loop}
    if loop:
        entry.update(loopStart=0, loopEnd=round(len(y) / rate, 6))
    manifest["sounds"][name] = entry


def save_mp3(name, x, kbps=96, loop=False):
    entry = {"file": f"{name}.mp3", "loop": loop}
    if loop:
        n = int(PAD * SR)
        entry.update(loopStart=PAD, loopEnd=round(PAD + len(x) / SR, 6))
        x = np.concatenate([x[-n:], x, x[:n]])
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        sf.write(tmp.name, np.clip(x, -0.98, 0.98), SR, subtype="PCM_16")
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", tmp.name, "-c:a", "libmp3lame", "-b:a", f"{kbps}k",
             "-map_metadata", "-1", str(OUT / f"{name}.mp3")],
            check=True,
        )
    manifest["sounds"][name] = entry


def shots(group, clips, lufs, window=0.1, kbps=96):
    names = []
    for i, c in enumerate(clips):
        name = f"{group}_{i + 1}"
        save_mp3(name, normalise(c, lufs, window), kbps)
        names.append(name)
    manifest["groups"][group] = names


def onsets(x, n, dur, pre=0.04, min_gap=0.3, skip_loudest=1):
    """Cut n typical (not extreme) events out of a recording of repeated sounds."""
    hop = int(0.01 * SR)
    env = np.sqrt(np.array([np.mean(x[i : i + hop] ** 2) for i in range(0, len(x) - hop, hop)]) + 1e-12)
    order = np.argsort(env)[::-1]
    gap = int(min_gap / 0.01)
    picked = []
    for i in order:
        if env[i] < 0.12 * env[order[0]]:
            break
        if all(abs(i - j) >= gap for j in picked):
            picked.append(i)
    picked = picked[skip_loudest : skip_loudest + n]
    out = []
    for i in sorted(picked):
        # walk back to where the event starts
        s = i
        while s > 0 and i - s < 20 and env[s - 1] > 0.15 * env[i]:
            s -= 1
        a = max(int(s * hop - pre * SR * 0.4), 0)
        out.append(fade(x[a : a + int(dur * SR)], 0.004, dur * 0.35))
    if len(out) < n:
        raise RuntimeError(f"only {len(out)} events found, wanted {n}")
    return out


def swells(x, n, dur):
    """Soft steps (grass): pick whole swells by their smoothed envelope and tame stray spikes."""
    lim = np.percentile(np.abs(x), 99.6)
    x = lim * np.tanh(x / lim)
    hop = int(0.01 * SR)
    env = np.sqrt(np.array([np.mean(x[i : i + hop] ** 2) for i in range(0, len(x) - hop, hop)]))
    env = np.convolve(env, np.ones(9) / 9, mode="same")
    peaks = [i for i in range(45, len(env) - 45) if env[i] == env[i - 30 : i + 30].max()]
    med = np.median(env[peaks])
    peaks = sorted(sorted(peaks, key=lambda i: abs(env[i] - 1.1 * med))[:n])
    out = []
    for i in peaks:
        s = i
        while s > i - 25 and env[s - 1] > 0.35 * env[i]:
            s -= 1
        a = s * hop
        out.append(fade(x[a : a + int(dur * SR)], 0.025, dur * 0.4))
    if len(out) < n:
        raise RuntimeError(f"only {len(out)} swells found, wanted {n}")
    return out


# ---------------------------------------------------------------- engine
RPM_BANDS = [850, 1200, 1700, 2300, 3000, 3800]


class DieselSource:
    """Firing-by-firing grains from a real 4-cylinder diesel idling (Kia Carnival 2.9)."""

    def __init__(self):
        x = hp(load("bsb0967", 10.0, 40.0), 22)
        self.x = x
        low = bp(x, 24, 44, 4)
        ev = np.where((low[:-1] < 0) & (low[1:] >= 0))[0]
        d = np.diff(ev)
        self.period = float(np.median(d))
        self.f0 = SR / self.period
        keep = np.abs(d - self.period) < 0.12 * self.period
        self.events = ev[:-1][keep]
        self.hi = x - lp(x, 105)
        # low-order amplitudes, relative to the clatter RMS, measured from the recording
        self.orders = [float(np.sqrt(2 * np.mean(bp(x, self.f0 * k - 5, self.f0 * k + 5, 3) ** 2))) for k in (1, 2, 3, 4)]
        self.hi_rms = float(np.sqrt(np.mean(self.hi**2)))

    def loop(self, rpm, load_on, seconds=2.4):
        f = rpm / 30.0  # four-cylinder four-stroke firing frequency
        period = SR / f
        ncyc = max(int(round(seconds * rpm / 120.0)), 4)
        # multiple of 441 so the 32 kHz resample keeps the length exact (no phase drift between loops)
        n = int(round(ncyc * 4 * period / 441)) * 441
        period = n / (ncyc * 4)
        f = SR / period
        self.actual_rpm = f * 30.0
        u = (rpm - 850) / 2950.0
        glen = int(np.clip(2.6 * period / SR, 0.022, 0.07) * SR)
        rate = 1.0 + 0.22 * u  # slightly brighter clatter when revving
        fin, fout = int(0.003 * SR), int(glen * 0.7)
        win = np.ones(glen)
        win[:fin] = np.sin(np.linspace(0, np.pi / 2, fin)) ** 2
        win[-fout:] = np.cos(np.linspace(0, np.pi / 2, fout)) ** 2
        need = int(glen * rate) + 4
        buf = np.zeros(n)
        usable = self.events[(self.events > 1000) & (self.events + need < len(self.hi))]
        by_cyl = [usable[c::4] for c in range(4)]
        cyl_gain = [1.0, 0.93, 1.04, 0.96]
        for k in range(ncyc * 4):
            c = k % 4
            e = by_cyl[c][rng.integers(len(by_cyl[c]))] - int(0.004 * SR)
            g = np.interp(np.arange(glen) * rate, np.arange(need), self.hi[e : e + need]) * win
            jitter = rng.normal(0, 0.004) * period
            circ_add(buf, g, int(round(k * period + jitter)), cyl_gain[c] * (1 + rng.normal(0, 0.04)))
        buf /= np.sqrt(np.mean(buf**2)) / self.hi_rms
        t = np.arange(n) / SR
        rev = f / 2.0
        if load_on:
            buf = peak_eq(np.tile(buf, 3), 320, 3.0, 0.8)[n : 2 * n]
            buf = peak_eq(np.tile(buf, 3), 1500, 2.0, 0.9)[n : 2 * n]
            weights = (0.85, 1.25, 1.1, 0.9)
        else:
            buf = lp(np.tile(buf, 3), 4800 + 2000 * u, 1)[n : 2 * n] * 0.8
            weights = (0.7, 0.7, 0.4, 0.3)
        # revving diesels get boomier rather than brighter: tilt the clatter down as rpm rises
        v = float(np.clip((rpm - 850) / 1500.0, 0, 1))
        if v:
            tiled = np.tile(buf, 3)
            tiled = peak_eq(tiled, 160, 4.0 * v, 0.8)
            tiled = peak_eq(tiled, 1100, -4.0 * v, 0.6)
            buf = tiled[n : 2 * n]
        # exhaust / inertia orders, frequency-locked to the loop
        wob = 1 + 0.08 * circ_noise(n, 1, 12)
        for k, (amp, w) in enumerate(zip(self.orders, weights), start=1):
            roll = 1.0 / (1 + (f * k / 420.0) ** 2)
            buf += amp * w * roll * wob * np.sin(2 * np.pi * f * k * t + 0.9 * k)
        for half, amp in ((0.5, 0.22), (1.5, 0.14)):
            buf += self.orders[0] * amp * np.sin(2 * np.pi * f * half * t + 2.1 * half)
        pulse = (0.5 + 0.5 * np.cos(2 * np.pi * f * t)) ** 3
        roar = circ_noise(n, 120, 700 + 900 * u, -0.3) * (0.35 + pulse)
        buf += roar * self.hi_rms * (0.55 * (0.4 + u) if load_on else 0.12 * u)
        rumble = circ_noise(n, 55, 230) * (0.25 + pulse)
        buf += rumble * self.hi_rms * (0.2 + 0.7 * v) * (1.0 if load_on else 0.45)
        # timing gear / injection pump whine, growing with revs
        for order, amp in ((23.0, 0.05), (46.0, 0.022)):
            fw = round(rev * order * n / SR) * SR / n
            buf += self.hi_rms * amp * (0.3 + 1.4 * u) * (1.0 if load_on else 1.5) * np.sin(2 * np.pi * fw * t)
        return buf


def build_engine():
    src = DieselSource()
    print(f"engine source: firing {src.f0:.2f} Hz = {src.f0 * 30:.0f} rpm, {len(src.events)} firings")
    bands = []
    for rpm in RPM_BANDS:
        for on in (True, False):
            name = f"eng_{rpm}_{'on' if on else 'off'}"
            y = src.loop(rpm, on)
            y = hp(np.tile(y, 3), 28, 2)[len(y) : 2 * len(y)]
            save_wav(name, normalise(y, -19.0 if on else -21.0, peak_db=-2))
        bands.append(round(src.actual_rpm, 3))  # every loop stays phase-locked at rate = rpm / band
    manifest["engineBands"] = bands  # exact rpm of each loop
    manifest["engineLoops"] = RPM_BANDS  # names: eng_<n>_on / eng_<n>_off
    # real cranking + catch, and real shut-down of the same engine
    start = load("bsb0967", 0.12, 3.6)
    idle_level = loudness(load("bsb0967", 10, 20))
    g = 10 ** ((-20.0 - idle_level) / 20)
    save_mp3("engine_start", fade(np.tanh(start * g * 1.1) / 1.1, 0.005, 0.6), 128)
    stop = load("bsb0967", 46.7, 49.1)
    save_mp3("engine_stop", fade(np.tanh(stop * g * 1.1) / 1.1, 0.25, 0.3), 128)

    # turbo whistle: narrow noise band plus a slightly unsteady tone
    n = int(2.0 * SR)
    t = np.arange(n) / SR
    drift = circ_noise(n, 0.5, 9)
    phase = 2 * np.pi * np.cumsum(3000 * (1 + 0.004 * drift)) / SR
    cyc = round(phase[-1] / (2 * np.pi))
    phase *= cyc * 2 * np.pi / phase[-1]
    turbo = 0.5 * np.sin(phase) + 0.14 * np.sin(2 * phase) + 0.32 * circ_noise(n, 2750, 3300) + 0.12 * circ_noise(n, 1500, 6000)
    save_wav("turbo", normalise(turbo, -24.0))


# ---------------------------------------------------------------- tyres and body
def build_tyres():
    road = hp(load("bsb1286", 27.0, 35.0), 280)
    loop = make_loop(even_level(road, 0.6, 0.8), 1.0)
    loop = loop + 0.35 * loop.std() * circ_noise(len(loop), 500, 2500, -0.5)
    save_wav("tyre_asphalt", normalise(loop, -22.0))

    inner = hp(load("bsb0505", 13.0, 22.0), 35)
    save_wav("road_interior", normalise(make_loop(even_level(inner, 0.6, 0.8), 1.0), -22.0), rate=22050)

    # gravel: a real tyre on gravel (bicycle, on board) pitched down, plus stones from real steps
    bike = stretch(hp(load("bsb1284", 3.0, 13.5), 90), 0.78)
    base = make_loop(even_level(bike, 0.4, 0.8), 1.2)[: int(7 * SR)]
    base = make_loop(np.concatenate([base, base[: int(0.3 * SR)]]), 0.3)
    stones = load("bsb3216", 2.0, 20.0)
    grains = np.zeros(len(base))
    for _ in range(int(len(base) / SR * 38)):
        s = rng.integers(0, len(stones) - 3000)
        g = stones[s : s + int(rng.uniform(0.015, 0.05) * SR)]
        g = fade(stretch(g, rng.uniform(0.6, 1.3)), 0.002, 0.012)
        circ_add(grains, g, rng.integers(len(base)), rng.uniform(0.3, 1.0))
    grains *= base.std() / (grains.std() + 1e-9)
    rumble = circ_noise(len(base), 45, 260) * base.std() * 0.7
    save_wav("tyre_gravel", normalise(base * 0.8 + grains * 0.7 + rumble, -21.0, peak_db=-2))

    # cobbles: dense irregular knocks (four wheels over stone joints) plus body rumble
    n = int(4 * SR)
    cob = np.zeros(n)
    knock_n = int(0.05 * SR)
    tk = np.arange(knock_n) / SR
    pos = 0.0
    while pos < n:
        fr = rng.uniform(70, 190)
        k = np.sin(2 * np.pi * fr * tk) * np.exp(-tk / rng.uniform(0.006, 0.016))
        k += 0.45 * lp(rng.standard_normal(knock_n), 1400, 2) * np.exp(-tk / 0.004)
        circ_add(cob, k, int(pos), rng.uniform(0.35, 1.0))
        pos += SR / 42 * rng.uniform(0.45, 1.55)
    cob += circ_noise(n, 60, 900, -0.5) * cob.std() * 0.7
    save_wav("tyre_cobble", normalise(cob, -20.0, peak_db=-2))

    swish = load("bsb0854", 3.0, 16.0)
    n = int(5 * SR)
    grass = circ_noise(n, 250, 5000, -0.6) * 0.05 * (1 + 0.35 * circ_noise(n, 1, 14))
    for _ in range(90):
        s = rng.integers(0, len(swish) - 9000)
        g = fade(swish[s : s + int(rng.uniform(0.08, 0.18) * SR)], 0.02, 0.05)
        circ_add(grass, g / (np.abs(g).max() + 1e-6) * 0.06, rng.integers(n), rng.uniform(0.3, 1))
    grass += circ_noise(n, 35, 180) * 0.035
    save_wav("tyre_grass", normalise(grass, -24.0))

    skid = hp(load("bsb2371", 4.95, 5.95), 350)
    save_wav("skid", normalise(make_loop(even_level(skid, 0.15, 0.8), 0.2), -20.0))

    # wind over the car body while driving
    n = int(6 * SR)
    wind = circ_noise(n, 90, 900, -0.7) * (1 + 0.18 * circ_noise(n, 0.3, 4))
    wind += 0.16 * circ_noise(n, 900, 6000, -0.4) * (1 + 0.3 * circ_noise(n, 0.5, 6))
    save_wav("wind_drive", normalise(wind, -23.0), rate=22050)


def modal(dur, modes):
    t = np.arange(int(dur * SR)) / SR
    y = np.zeros(len(t))
    for f, tau, a in modes:
        y += a * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-t / tau)
    return y


def burst(dur, lo, hi, tau):
    n = int(dur * SR)
    t = np.arange(n) / SR
    return bp(rng.standard_normal(n), lo, hi) * np.exp(-t / tau)


def build_impacts():
    door = load("bsb1276", 2.93, 3.6)
    door /= np.abs(door).max()
    light, heavy, susp = [], [], []
    for i in range(3):
        y = np.zeros(int(0.8 * SR))
        add_at(y, modal(0.5, [(rng.uniform(58, 80), 0.07, 1.0), (rng.uniform(120, 170), 0.05, 0.6),
                              (rng.uniform(360, 520), 0.04, 0.25)]), 0.005)
        add_at(y, burst(0.25, 150, 2500, 0.035), 0.004, 0.8)
        add_at(y, stretch(door, rng.uniform(0.7, 0.85)), 0.0, 0.7)
        light.append(fade(y, 0.001, 0.2))
    scrape = load("bsb0683", 13.35, 14.1)
    scrape /= np.abs(scrape).max()
    for i in range(3):
        y = np.zeros(int(1.8 * SR))
        add_at(y, modal(1.0, [(rng.uniform(40, 55), 0.16, 1.2), (rng.uniform(85, 130), 0.1, 0.9),
                              (rng.uniform(230, 330), 0.12, 0.4), (rng.uniform(600, 900), 0.09, 0.22),
                              (rng.uniform(1400, 2100), 0.07, 0.12)]), 0.004)
        add_at(y, burst(0.5, 100, 6000, 0.06), 0.002, 1.3)
        add_at(y, stretch(door, 0.55), 0.0, 1.1)
        add_at(y, stretch(door, 1.25), 0.05, 0.5)
        add_at(y, fade(scrape, 0.01, 0.4), 0.04, 0.35)
        for _ in range(26):  # falling bits of glass and trim
            tt = 0.05 + rng.exponential(0.22)
            add_at(y, modal(0.08, [(rng.uniform(2500, 8000), 0.012, 1)]), tt, rng.uniform(0.02, 0.14) * np.exp(-tt * 2))
        heavy.append(fade(y, 0.001, 0.4))
    trunk = load("bsb1512", 0.0, 7.0)
    hop = int(0.02 * SR)
    peak = max(range(0, len(trunk) - hop, hop), key=lambda i: np.abs(trunk[i : i + hop]).max())
    slam = trunk[max(peak - int(0.02 * SR), 0) : peak + int(0.35 * SR)]
    slam /= np.abs(slam).max()
    for i in range(3):
        y = np.zeros(int(0.55 * SR))
        add_at(y, modal(0.4, [(rng.uniform(52, 75), 0.055, 1.0), (rng.uniform(105, 140), 0.035, 0.45)]), 0.01)
        add_at(y, lp(stretch(slam, rng.uniform(0.6, 0.8)), 900), 0.0, 0.45)
        add_at(y, burst(0.1, 200, 900, 0.02), 0.008, 0.25)
        susp.append(fade(y, 0.002, 0.15))
    shots("hit_light", light, -13.0, 0.1)
    shots("hit_heavy", heavy, -9.0, 0.2, 128)
    shots("thud", susp, -18.0, 0.1)


def build_car_bits():
    shots("door_open", [fade(load("bsb1276", 0.22, 1.45), 0.01, 0.2)], -20.0)
    shots("door_close", [fade(load("bsb1276", 2.9, 3.75), 0.01, 0.3),
                         fade(load("bsb1276", 6.75, 7.6), 0.01, 0.3)], -16.0)
    shots("handbrake_on", [fade(load("bsb3100"), 0.005, 0.1)], -22.0)
    shots("handbrake_off", [fade(load("bsb3104"), 0.005, 0.1)], -23.0)
    shots("tick", [fade(load("bsb3107", 1.03, 1.2), 0.004, 0.05)], -27.0, 0.05)
    shots("tock", [fade(load("bsb3107", 1.43, 1.6), 0.004, 0.05)], -27.0, 0.05)
    horn = load("bsb0257")
    env = np.abs(horn) > 0.1 * np.abs(horn).max()
    a, b = np.argmax(env), len(env) - np.argmax(env[::-1])
    horn = horn[a:b]
    shots("horn", [fade(horn, 0.005, 0.04)], -14.0, 0.2, 128)


# ---------------------------------------------------------------- feet
def build_feet():
    conc = np.concatenate([load("bsb0514"), load("bsb1318", 0, 30)])
    shots("step_asphalt", [hp(c, 90) for c in onsets(hp(conc, 70), 8, 0.3, min_gap=0.28, skip_loudest=3)], -21.0)
    grav = np.concatenate([load("bsb0510"), load("bsb3216", 1, 22)])
    gravel = onsets(hp(grav, 70), 8, 0.42, min_gap=0.4, skip_loudest=4)
    shots("step_gravel", gravel, -20.0)
    stone = onsets(hp(load("bsb0606"), 80), 8, 0.32, min_gap=0.35)
    cob = []
    for i, c in enumerate(stone):  # hard sole on stone plus a little grit underfoot
        y = c / (np.abs(c).max() + 1e-9)
        grit = hp(gravel[i % len(gravel)], 1500)[: len(y)]
        y = y + 0.12 * np.pad(grit / (np.abs(grit).max() + 1e-9), (0, len(y) - len(grit)))
        y = y + 0.25 * np.pad(modal(0.08, [(rng.uniform(140, 220), 0.012, 1)]), (0, len(y) - int(0.08 * SR)))
        cob.append(fade(y, 0.002, 0.1))
    shots("step_cobble", cob, -21.0)
    grass = np.concatenate([load("bsb0854"), load("bsb1253")])
    shots("step_grass", swells(hp(grass, 120), 8, 0.46), -24.0, 0.2)
    shots("step_wood", onsets(hp(load("bsb1515"), 60), 8, 0.36, min_gap=0.4, skip_loudest=3), -21.0)
    shots("step_dirt", [lp(c, 3200) + 0.0 for c in onsets(hp(load("bsb0510"), 60), 6, 0.36, min_gap=0.4, skip_loudest=0)], -23.0)
    water = []
    for i, k in enumerate(("bsb1529", "bsb1530", "bsb1531", "bsb1532", "bsb1533", "bsb1534")):
        x = load(k)
        a = max(np.argmax(np.abs(x) > 0.15 * np.abs(x).max()) - int(0.01 * SR), 0)
        water.append(fade(hp(x[a : a + int(0.75 * SR)], 120), 0.004, 0.3))
    shots("step_water", water, -19.0)
    jumps = {"jump": [], "land": []}
    for k in ("bsb1835", "bsb1837", "bsb1839", "bsb1841"):
        x = load(k)
        hop = int(0.01 * SR)
        e = np.array([np.abs(x[i : i + hop]).max() for i in range(0, len(x) - hop, hop)])
        land = int(np.argmax(e)) * hop
        jumps["land"].append(fade(x[max(land - int(0.02 * SR), 0) : land + int(0.55 * SR)], 0.005, 0.2))
    cloth = load("bsb1104")
    for i, c in enumerate(onsets(hp(cloth, 200), 5, 0.4, min_gap=0.5, skip_loudest=0)):
        jumps.setdefault("cloth", []).append(fade(c, 0.05, 0.15))
    for i in range(3):  # take-off: scuff of the sole plus clothing
        y = np.zeros(int(0.4 * SR))
        s = gravel[i]
        add_at(y, fade(s[: int(0.18 * SR)], 0.02, 0.1) / (np.abs(s).max() + 1e-9), 0.0, 0.5)
        c = jumps["cloth"][i]
        add_at(y, c / (np.abs(c).max() + 1e-9), 0.01, 0.55)
        jumps["jump"].append(fade(y, 0.005, 0.15))
    shots("jump", jumps["jump"], -22.0)
    shots("land", jumps["land"], -17.0)
    shots("cloth", jumps["cloth"], -32.0)


# ---------------------------------------------------------------- ambience
def amb(name, x, lufs, xf=3.0, kbps=96, level=True):
    if level:
        x = even_level(x, 2.0, 0.6)
    save_mp3(name, normalise(make_loop(x, xf), lufs), kbps, loop=True)


def bed(key, t0, t1, high=120, low=None):
    x = hp(load(key, t0, t1, mono=False), high)
    return lp(x, low) if low else x


def build_ambience():
    amb("amb_birds", bed("bsb1859", 58, 103, 220), -23.0, kbps=112)
    meadow = bed("bsb1911", 31, 74, 700)
    cr = load("bsb1020", 0.5, 13.5)
    cr = np.tile(cr, 4)[: len(meadow)]
    meadow = meadow * 0.75
    meadow[: len(cr), 0] += 0.3 * cr / cr.std() * meadow.std()
    meadow[: len(cr), 1] += 0.18 * np.roll(cr, SR // 3) / cr.std() * meadow.std()
    amb("amb_crickets", meadow, -23.0)
    pond = bed("bsb0691", 96, 139, 250)
    near = bed("bsb0997", 30, 73, 300, 6500)
    frogs = pond / pond.std() + 0.6 * near / near.std()
    amb("amb_frogs", frogs, -23.0)
    amb("amb_river", bed("bsb0864", 10, 53, 140, 8000), -23.0)
    amb("amb_forest", bed("bsb0904", 2, 45, 90), -23.0)
    amb("amb_leaves", bed("bsb0659", 40, 83, 250), -23.0)

    # one-shot birds
    bl = [fade(hp(load(k), 900), 0.05, 0.3) for k in ("bsb3503", "bsb3486", "bsb3476")]
    shots("blackbird", bl, -20.0, 0.4)
    sp = hp(load("sparrow1", 2.0, 49.0), 1500)
    clips = onsets(sp, 4, 0.6, min_gap=1.2, skip_loudest=1)
    extra = hp(load("sparrow2"), 1200)
    clips.append(fade(extra[: int(1.6 * SR)], 0.02, 0.2))
    shots("sparrow", clips, -22.0, 0.1)
    shots("swallow", [fade(hp(load("bsb1015", a, b), 1400), 0.15, 0.3) for a, b in
                      ((11.0, 14.6), (15.6, 18.4), (25.8, 29.0))], -21.0, 0.4)
    dog = hp(load("bsb0916"), 200)
    shots("dog", onsets(dog, 4, 1.1, min_gap=2.5, skip_loudest=2), -17.0, 0.2)
    shots("rooster", [fade(hp(load("bsb0283"), 350), 0.03, 0.3), fade(hp(load("bsb0440"), 350), 0.03, 0.3)], -18.0, 0.4)
    bell = hp(load("bsb0135", 9.88, 15.6), 90)
    shots("bell", [fade(bell, 0.01, 1.8)], -16.0, 0.4, 128)

    stork = []
    for v in range(2):
        y = np.zeros(int(5.0 * SR))
        t, i = 0.05, 0
        total = 34 + 6 * v
        while i < total:
            u = i / total
            gap = 0.17 - 0.095 * np.sin(np.pi * min(u * 1.15, 1.0))
            amp = (0.45 + 0.55 * np.sin(np.pi * min(0.15 + u * 0.85, 1.0))) * rng.uniform(0.8, 1.1)
            res = 1 + 0.12 * np.sin(np.pi * u) * (1 if v else -1)  # head tipping back changes the resonance
            clack = modal(0.06, [(1050 * res, 0.009, 1.0), (1850 * res, 0.006, 0.7), (3100 * res, 0.004, 0.45),
                                 (430 * res, 0.012, 0.3)])
            clack[: int(0.004 * SR)] += hp(rng.standard_normal(int(0.004 * SR) + 32), 1500)[: int(0.004 * SR)] * 0.5
            add_at(y, clack, t, amp)
            if i % 2 == 0:
                add_at(y, clack, t + 0.014, amp * 0.3)
            t += gap * rng.uniform(0.94, 1.06)
            i += 1
        stork.append(fade(y[: int((t + 0.3) * SR)], 0.002, 0.1))
    shots("stork", stork, -19.0, 0.2)

    tr = bed("bsb0133", 30.0, 52.0, 45, 3500).mean(axis=1)
    save_mp3("tractor", normalise(make_loop(even_level(tr, 1.0, 0.7), 2.0), -23.0), 64, loop=True)


# ---------------------------------------------------------------- gate
def build_gate():
    def creak(a, b):
        x = hp(load("bsb0616", a, b), 250)
        return fade(x / np.abs(x).max(), 0.05, 0.25)

    rattle = load("bsb0683", 13.3, 14.4)
    rattle = hp(rattle, 120) / np.abs(rattle).max()
    clang = load("bsb2358")
    a = max(np.argmax(np.abs(clang) > 0.3 * np.abs(clang).max()) - int(0.05 * SR), 0)
    clang = clang[a : a + int(1.6 * SR)] / np.abs(clang).max()

    op = np.zeros(int(3.8 * SR))
    add_at(op, stretch(load("bsb3104"), 0.8), 0.0, 0.8)
    add_at(op, fade(rattle, 0.02, 0.4), 0.25, 0.35)
    add_at(op, creak(44.6, 47.6), 0.45, 0.8)
    cl = np.zeros(int(4.2 * SR))
    add_at(cl, creak(10.6, 12.6), 0.0, 0.7)
    add_at(cl, creak(36.9, 38.6), 1.2, 0.5)
    add_at(cl, fade(clang, 0.01, 0.6), 2.55, 1.0)
    shots("gate_open", [fade(op, 0.01, 0.4)], -20.0, 0.4)
    shots("gate_close", [fade(cl, 0.01, 0.3)], -17.0, 0.4)


# ---------------------------------------------------------------- mix constants shared by audio.js and audio_sim.py
MIX = {
    "engine": {"exterior": 0.66, "interior": 0.45, "startGain": 0.48, "idleRpm": 850, "maxRpm": 4500,
               "rpmGain": [0.74, 0.26], "extLowpass": 9000, "intLowpass": 2400,
               "intBoomHz": 95, "intBoomDb": 6, "turbo": 0.085},
    "tyre": {"gain": {"asphalt": 0.5, "cobble": 0.75, "gravel": 0.8, "grass": 0.55, "dirt": 0.55,
                      "wood": 0.6, "water": 0.6},
             "loop": {"asphalt": "tyre_asphalt", "cobble": "tyre_cobble", "gravel": "tyre_gravel",
                      "grass": "tyre_grass", "dirt": "tyre_gravel", "wood": "tyre_cobble", "water": "tyre_grass"},
             "refSpeed": 14, "interiorScale": 0.5, "interiorRoad": 0.42},
    "wind": {"gain": 0.55, "refSpeed": 28, "interiorScale": 0.45},
    "skid": {"gain": 0.6, "threshold": 0.18},
    "amb": {"birds": 0.3, "crickets": 0.2, "frogs": 0.55, "river": 0.75, "riverRange": 90,
            "forest": 0.55, "leaves": 0.22, "interiorScale": 0.22, "engineDuck": 0.6},
}


def write_credits():
    meta = json.loads((RAW / "sources.json").read_text())
    rows = ["## Dźwięk", "",
            "Nagrania terenowe przycięte, zapętlone, filtrowane i zmiksowane przez `tools/audio_build.py`.",
            "Silnik to synteza granularna z zapłonów nagrania biegu jałowego diesla (Kia Carnival 2.9);",
            "nagranie VW Passat B5 1.9 TDI służyło do porównania widma w `tools/audio_verify.py`.",
            "Bocian, turbina, wiatr przy jeździe, uderzenia, zawieszenie i koła na bruku są syntetyczne",
            "(częściowo z domieszką poniższych nagrań).", "",
            "| Plik źródłowy | Tytuł | Autor | Licencja | URL |", "|---|---|---|---|---|"]
    for key in sorted(used | {"passat"}):
        m = meta[key]
        rows.append(f"| {key} | {m['title']} | {m['author']} | {m['licence']} | {m['url']} |")
    block = "\n".join(rows) + "\n"
    path = ROOT / "docs" / "CREDITS.md"
    old = path.read_text() if path.exists() else "# Źródła i licencje\n\n"
    start, end = "<!-- audio:start -->\n", "<!-- audio:end -->\n"
    if start in old and end in old:
        new = old[: old.index(start) + len(start)] + block + old[old.index(end):]
    else:
        new = old.rstrip("\n") + "\n\n" + start + block + end
    path.write_text(new)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    build_engine()
    build_tyres()
    build_impacts()
    build_car_bits()
    build_feet()
    build_ambience()
    build_gate()
    manifest["mix"] = MIX
    for entry in manifest["sounds"].values():
        entry["bytes"] = (OUT / entry["file"]).stat().st_size
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    write_credits()
    keep = {e["file"] for e in manifest["sounds"].values()} | {"manifest.json"}
    for f in OUT.iterdir():
        if f.name not in keep:
            f.unlink()
    total = sum(f.stat().st_size for f in OUT.iterdir())
    print(f"{len(manifest['sounds'])} sounds, {total / 1e6:.2f} MB")


if __name__ == "__main__":
    main()

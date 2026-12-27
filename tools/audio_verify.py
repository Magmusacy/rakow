#!/usr/bin/env python3
"""Objective checks of game/assets/audio: loudness (ffmpeg ebur128), peaks, loop seams, size.

Usage: audio_verify.py [spectrograms-output-dir]
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "game" / "assets" / "audio"


def decode(path):
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-c:a", "pcm_f32le", tmp.name], check=True)
        return sf.read(tmp.name, always_2d=True)


def lufs(path, pad):
    # short clips are below the 400 ms gating block: loop them to 3 s for a comparable figure
    args = ["-stream_loop", "-1", "-t", "3"] if pad else []
    out = subprocess.run(["ffmpeg", "-nostats", *args, "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])


def main():
    manifest = json.loads((ASSETS / "manifest.json").read_text())
    rows, problems = [], []
    for name, meta in manifest["sounds"].items():
        path = ASSETS / meta["file"]
        x, sr = decode(path)
        dur = len(x) / sr
        peak = float(np.abs(x).max())
        clipped = int((np.abs(x) >= 0.999).sum())
        seam = ""
        if meta["loop"]:
            m = x.mean(axis=1)
            a, b = int(round(meta["loopStart"] * sr)), int(round(meta["loopEnd"] * sr))
            jump = abs(m[b - 1] - m[a])  # sample step taken when the loop wraps
            typical = np.percentile(np.abs(np.diff(m)), 99.5)
            seam = f"{jump / (typical + 1e-9):.2f}"
            if jump > 1.5 * typical:
                problems.append(f"{name}: click at loop seam ({jump / typical:.1f}x)")
            if meta["file"].endswith(".mp3"):
                w = int(0.1 * sr)  # padded region must repeat the loop exactly
                err = np.std(m[a - w : a + w] - m[b - w : b + w]) / (np.std(m[a - w : a + w]) + 1e-9)
                seam += f" (wrap err {err:.2f})"
                if err > 0.45:
                    problems.append(f"{name}: loop region is not periodic ({err:.2f})")
        if clipped > 3:
            problems.append(f"{name}: {clipped} clipped samples")
        rows.append((name, dur, lufs(path, dur < 3), 20 * np.log10(peak + 1e-9), seam))
    print(f"{'name':20s} {'dur s':>6s} {'LUFS':>7s} {'peak dB':>8s}  seam step / p99.5 step")
    for r in rows:
        print(f"{r[0]:20s} {r[1]:6.2f} {r[2]:7.1f} {r[3]:8.1f}  {r[4]}")
    total = sum(f.stat().st_size for f in ASSETS.iterdir())
    print(f"total {total / 1e6:.2f} MB in {len(rows)} sounds")
    print("PROBLEMS:", problems or "none")
    engine_character()
    if len(sys.argv) > 1:
        sheets(manifest, Path(sys.argv[1]))


def engine_character():
    """Spectral flatness 40-2000 Hz: a pure buzzer tone is near 0, real engines are far above it."""
    from scipy.signal import welch

    raw = ROOT / "data" / "raw" / "audio"
    saw = (np.arange(88200) * 77 / 44100) % 1 - 0.5
    cases = [("our idle (850 on)", ASSETS / "eng_850_on.wav", None), ("real 2.9 diesel idle", raw / "bsb0967.wav", (10, 30)),
             ("real 1.9 TDI quiet", raw / "passat.wav", (23.5, 25.5)), ("our 2300 on", ASSETS / "eng_2300_on.wav", None),
             ("real 1.9 TDI revving", raw / "passat.wav", (55.5, 57.5)), ("sawtooth (buzzer)", None, None)]
    print("engine spectral flatness:")
    for label, path, span in cases:
        if path is not None and not path.exists():
            continue
        if path is None:
            x, sr = saw, 44100
        else:
            x, sr = sf.read(path, always_2d=True)
            x = x.mean(axis=1)
            if span:
                x = x[int(span[0] * sr) : int(span[1] * sr)]
        f, p = welch(x, sr, nperseg=8192)
        p = p[(f > 40) & (f < 2000)] + 1e-20
        print(f"  {label:24s} {np.exp(np.log(p).mean()) / p.mean():.3f}")


def sheets(manifest, out):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.signal import spectrogram

    names = list(manifest["sounds"])
    for page in range((len(names) + 41) // 42):
        fig, ax = plt.subplots(7, 6, figsize=(22, 17))
        for a in ax.flat:
            a.axis("off")
        for a, name in zip(ax.flat, names[page * 42 : page * 42 + 42]):
            x, sr = decode(ASSETS / manifest["sounds"][name]["file"])
            m = x.mean(axis=1)
            n = 1024 if len(m) > 20000 else 256
            f, t, s = spectrogram(m, sr, nperseg=n, noverlap=n * 3 // 4)
            a.pcolormesh(t, f / 1000, 10 * np.log10(s + 1e-12), vmin=-100, vmax=-30, shading="auto")
            a.set_ylim(0, 10)
            a.set_title(name, fontsize=9)
            a.axis("on")
        plt.tight_layout()
        plt.savefig(out / f"sheet{page}.png", dpi=70)
        plt.close(fig)


if __name__ == "__main__":
    main()

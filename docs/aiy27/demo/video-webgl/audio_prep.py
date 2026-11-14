#!/usr/bin/env python3
"""20 秒视觉样片的临时音轨：产品定义真人声 + 合成 whoosh/impact 底。"""
import os
import subprocess
import wave

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
SR = 44100
DUR = 20.0
VOICE = "/Users/fanyifan/Downloads/产品定义.m4a"
N = int(SR * DUR)


def convert_voice():
    wav = os.path.join(ROOT, "audio", "voice.wav")
    os.makedirs(os.path.join(ROOT, "audio"), exist_ok=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "2", VOICE, wav], check=True)
    with wave.open(wav, "rb") as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2).astype(np.float64) / 32768.0
    return data


def env_adsr(t, a=0.01, d=0.2, s=0.6, r=0.6):
    e = np.ones_like(t)
    e[t < a] = t[t < a] / a
    e[(t >= a) & (t < a + d)] = 1 - (1 - s) * (t[(t >= a) & (t < a + d)] - a) / d
    e[t >= a + d] = s
    return e


def main():
    voice = convert_voice()
    mix = np.zeros((N, 2), dtype=np.float64)
    # voice at 0.9s
    start = int(0.9 * SR)
    v = voice[: max(0, N - start)]
    mix[start:start + len(v)] += v * 0.95

    rng = np.random.default_rng(7)
    t = np.arange(N) / SR

    # low bed
    bed = 0.055 * np.sin(2 * np.pi * 55 * t) + 0.025 * np.sin(2 * np.pi * 110 * t + 0.7)
    bed *= 0.6 + 0.4 * np.sin(2 * np.pi * 0.1 * t)
    mix[:, 0] += bed
    mix[:, 1] += bed * 0.92

    # impacts
    for hit in [0.0, 3.0, 7.0, 12.5, 16.0, 19.2]:
        i0 = int(hit * SR)
        n = min(int(1.6 * SR), N - i0)
        if n <= 0:
            continue
        tt = np.arange(n) / SR
        boom = np.sin(2 * np.pi * 44 * tt) * np.exp(-tt * 3.2) * 0.55
        crack = rng.normal(0, 1, n) * np.exp(-tt * 14) * 0.16
        mix[i0:i0 + n, 0] += boom + crack
        mix[i0:i0 + n, 1] += boom + crack * 0.9

    # tunnel whoosh 0-4.5
    n = int(4.5 * SR)
    tt = np.arange(n) / SR
    noise = rng.normal(0, 1, n)
    smooth = np.convolve(noise, np.ones(64) / 64, mode="same")
    env = np.exp(-((tt - 2.2) / 1.4) ** 2) * 0.55
    mix[:n, 0] += smooth * env * 0.8
    mix[:n, 1] += np.convolve(noise, np.ones(48) / 48, mode="same") * env * 0.8

    # riser into phone 5.2-7.0
    i0, n = int(5.2 * SR), int(1.8 * SR)
    tt = np.arange(n) / SR
    noise = rng.normal(0, 1, n)
    riser = np.convolve(noise, np.ones(24) / 24, mode="same") * (tt / 1.8) ** 2 * 0.45
    mix[i0:i0 + n, 0] += riser
    mix[i0:i0 + n, 1] += riser * 0.9

    # fade out
    fade = np.ones(N)
    fade[-int(0.35 * SR):] = np.linspace(1, 0, int(0.35 * SR))
    mix *= fade[:, None]

    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = mix / peak * 0.95
    pcm = (mix * 32767).astype("<i2")
    wav = os.path.join(ROOT, "audio", "sample.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    m4a = os.path.join(ROOT, "audio", "sample.m4a")
    subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "128000", wav, m4a], check=True)
    print("peak", round(peak, 3), "dur", DUR)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""7:40 全片音轨：5 段真人声（轻处理）+ 460s 原创电影感底乐 + 转场音效。"""
import os
import subprocess
import wave

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
SR = 44100
DUR = 460.0
N = int(SR * DUR)
VOICE_DIR = os.path.abspath(os.path.join(ROOT, "../video-draft-20261112/audio"))
PLACES = [
    ("product", 25.0),
    ("core", 105.0),
    ("guard", 226.0),
    ("engine", 335.0),
    ("team", 407.0),
]


def fft_filter(x, gain_fn):
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    return np.fft.irfft(X * gain_fn(f), n)


def fft_convolve(x, ir):
    n = len(x) + len(ir) - 1
    nfft = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)
    return y[:len(x)]


def process_voice(v):
    out = np.zeros_like(v)
    for ch in range(2):
        x = v[:, ch].copy()
        x = fft_filter(x, lambda f: (f / np.sqrt(f * f + 90 * 90 + 1e-9))
                       * (1 + 0.22 * np.exp(-((np.log(f + 1) - np.log(3000)) / 0.42) ** 2))
                       / np.sqrt(1 + (f / 14000) ** 4))
        env = np.abs(x)
        win = int(0.02 * SR)
        env = np.convolve(env, np.ones(win) / win, mode="same")
        thresh = 0.08
        gain = np.ones_like(env)
        over = env > thresh
        gain[over] = (thresh / env[over]) ** 0.62
        gain = np.convolve(gain, np.ones(int(0.03 * SR)) / int(0.03 * SR), mode="same")
        x = x * gain
        rng = np.random.default_rng(11 + ch)
        n_ir = int(0.22 * SR)
        ir = rng.normal(0, 1, n_ir) * np.exp(-np.arange(n_ir) / (0.055 * SR))
        ir = fft_filter(ir, lambda f: 1 / np.sqrt(1 + (f / 5000) ** 2))
        ir /= np.max(np.abs(ir)) + 1e-9
        out[:, ch] = x * 0.94 + fft_convolve(x, ir) * 0.07
    mid = (out[:, 0] + out[:, 1]) / 2
    side = (out[:, 0] - out[:, 1]) / 2 * 1.12
    out[:, 0] = mid + side
    out[:, 1] = mid - side
    return out


def read_wav(path):
    with wave.open(path, "rb") as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2).astype(np.float64) / 32768.0
    return data


def music_bed():
    t = np.arange(N) / SR
    out = np.zeros((N, 2))
    chords = [
        [220.00, 261.63, 329.63],
        [174.61, 220.00, 261.63],
        [130.81, 164.81, 196.00],
        [196.00, 246.94, 293.66],
    ]
    seg_len = 5.0
    n_seg = int(DUR / seg_len) + 1
    for seg in range(n_seg):
        t0, t1 = seg * seg_len, min((seg + 1) * seg_len, DUR)
        i0, i1 = int(t0 * SR), int(t1 * SR)
        if i0 >= N:
            break
        tt = t[i0:i1] - t0
        dur = t1 - t0
        env = np.minimum(tt / 0.9, 1) * np.minimum((dur - tt) / 1.0, 1)
        env = np.clip(env, 0, 1) ** 1.4
        chord = chords[seg % 4]
        pad = np.zeros_like(tt)
        for f in chord:
            pad += np.sin(2 * np.pi * f * tt) * 0.5
            pad += np.sin(2 * np.pi * f * 1.004 * tt) * 0.25
            pad += np.sin(2 * np.pi * f * 0.996 * tt) * 0.25
        pad = pad / len(chord) * env * 0.18
        beat = 60 / 90
        sub = np.zeros_like(tt)
        for b in np.arange(0, dur, beat):
            k = tt - b
            m = (k >= 0) & (k < 0.42)
            sub[m] += np.sin(2 * np.pi * (chord[0] / 2) * k[m]) * np.exp(-k[m] * 8) * 0.4
        arp = np.zeros_like(tt)
        notes = [chord[0] * 2, chord[1] * 2, chord[2] * 2, chord[0] * 4]
        for n, f in enumerate(notes):
            for b in np.arange(n * beat / 2, dur, beat * 2):
                k = tt - b
                m = (k >= 0) & (k < 0.32)
                arp[m] += np.sin(2 * np.pi * f * k[m]) * np.exp(-k[m] * 17) * 0.045
        out[i0:i1, 0] += pad + sub + arp
        out[i0:i1, 1] += pad * 0.96 + sub + arp * 0.9
    drone = 0.03 * np.sin(2 * np.pi * 55 * t) + 0.018 * np.sin(2 * np.pi * 110 * t + 0.5)
    out[:, 0] += drone
    out[:, 1] += drone * 0.93
    return out


def fx():
    rng = np.random.default_rng(7)
    out = np.zeros((N, 2))
    hits = [0.0, 25.0, 45.0, 105.0, 166.0, 226.0, 275.0, 335.0, 367.0, 407.0, 428.0, 445.0]
    for hit in hits:
        i0 = int(hit * SR)
        n = min(int(1.2 * SR), N - i0)
        if n <= 0:
            continue
        tt = np.arange(n) / SR
        boom = np.sin(2 * np.pi * 44 * tt) * np.exp(-tt * 3.8) * 0.35
        out[i0:i0 + n, 0] += boom
        out[i0:i0 + n, 1] += boom
    for hit in [0.0, 45.0, 166.0, 275.0, 367.0, 428.0]:
        i0 = int(hit * SR)
        n = min(int(1.6 * SR), N - i0)
        if n <= 0:
            continue
        tt = np.arange(n) / SR
        noise = rng.normal(0, 1, n)
        smooth = np.convolve(noise, np.ones(64) / 64, mode="same")
        env = np.exp(-((tt - 0.7) / 0.55) ** 2) * 0.35
        out[i0:i0 + n, 0] += smooth * env
        out[i0:i0 + n, 1] += np.convolve(noise, np.ones(40) / 40, mode="same") * env * 0.9
    return out


def main():
    mix = np.zeros((N, 2))
    for key, at in PLACES:
        wav = os.path.join(VOICE_DIR, key + ".wav")
        v = process_voice(read_wav(wav))
        i0 = int(at * SR)
        n = min(len(v), N - i0)
        mix[i0:i0 + n] += v[:n] * 0.95
    music = music_bed()
    env = np.abs(mix).mean(axis=1)
    win = int(0.08 * SR)
    env = np.convolve(env, np.ones(win) / win, mode="same")
    env = np.clip(env / 0.12, 0, 1)
    music *= (1 - 0.55 * env[:, None])
    mix = mix * 0.95 + music * 0.5 + fx() * 0.8
    fade = np.ones(N)
    fade[:int(0.8 * SR)] *= np.linspace(0, 1, int(0.8 * SR))
    fade[-int(1.2 * SR):] *= np.linspace(1, 0, int(1.2 * SR))
    mix *= fade[:, None]
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = mix / peak * 0.95
    pcm = (mix * 32767).astype("<i2")
    wav = os.path.join(ROOT, "audio", "full.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    m4a = os.path.join(ROOT, "audio", "full.m4a")
    subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "160000", wav, m4a], check=True)
    print("peak", round(peak, 3), "dur", DUR)


if __name__ == "__main__":
    main()

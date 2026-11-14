#!/usr/bin/env python3
"""20 秒样片音轨 v2：人声 EQ/压缩/混响 + 原创电影感背景音乐 + whoosh/impact。"""
import os
import subprocess
import wave

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
SR = 44100
DUR = 20.0
N = int(SR * DUR)
VOICE = "/Users/fanyifan/Downloads/产品定义.m4a"


def read_voice():
    os.makedirs(os.path.join(ROOT, "audio"), exist_ok=True)
    wav = os.path.join(ROOT, "audio", "voice.wav")
    subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "2", VOICE, wav], check=True)
    with wave.open(wav, "rb") as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2).astype(np.float64) / 32768.0
    return data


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
        # 90Hz 高通 + 3kHz presence + 14kHz 低通
        x = fft_filter(x, lambda f: (f / np.sqrt(f * f + 90 * 90 + 1e-9))
                       * (1 + 0.22 * np.exp(-((np.log(f + 1) - np.log(3000)) / 0.42) ** 2))
                       / np.sqrt(1 + (f / 14000) ** 4))
        # 压缩：分段包络
        env = np.abs(x)
        win = int(0.02 * SR)
        kernel = np.ones(win) / win
        env = np.convolve(env, kernel, mode="same")
        thresh = 0.08
        gain = np.ones_like(env)
        over = env > thresh
        gain[over] = (thresh / env[over]) ** 0.62
        gain = np.convolve(gain, np.ones(int(0.03 * SR)) / int(0.03 * SR), mode="same")
        x = x * gain
        # 短混响 6%
        rng = np.random.default_rng(11 + ch)
        n_ir = int(0.22 * SR)
        ir = rng.normal(0, 1, n_ir) * np.exp(-np.arange(n_ir) / (0.055 * SR))
        ir = fft_filter(ir, lambda f: 1 / np.sqrt(1 + (f / 5000) ** 2))
        ir /= np.max(np.abs(ir)) + 1e-9
        wet = fft_convolve(x, ir)
        out[:, ch] = x * 0.94 + wet * 0.07
    # 轻微立体声宽度
    mid = (out[:, 0] + out[:, 1]) / 2
    side = (out[:, 0] - out[:, 1]) / 2 * 1.12
    out[:, 0] = mid + side
    out[:, 1] = mid - side
    return out


def music_bed():
    t = np.arange(N) / SR
    out = np.zeros((N, 2))
    # 8 个和弦，每个 2.5 秒
    chords = [
        [220.00, 261.63, 329.63],  # Am
        [174.61, 220.00, 261.63],  # F
        [130.81, 164.81, 196.00],  # C
        [196.00, 246.94, 293.66],  # G
    ]
    for seg in range(8):
        t0, t1 = seg * 2.5, (seg + 1) * 2.5
        idx = (t >= t0) & (t < t1)
        tt = t[idx] - t0
        dur = 2.5
        env = np.minimum(tt / 0.5, 1) * np.minimum((dur - tt) / 0.6, 1)
        env = np.clip(env, 0, 1) ** 1.5
        chord = chords[seg % 4]
        pad = np.zeros_like(tt)
        for f in chord:
            pad += np.sin(2 * np.pi * f * tt) * 0.5
            pad += np.sin(2 * np.pi * f * 1.004 * tt) * 0.25
            pad += np.sin(2 * np.pi * f * 0.996 * tt) * 0.25
        pad = pad / (len(chord) * 1.0) * env * 0.22
        # 低音脉冲，90 BPM
        beat = 60 / 90
        sub = np.zeros_like(tt)
        for b in np.arange(0, dur, beat):
            k = tt - b
            m = (k >= 0) & (k < 0.42)
            sub[m] += np.sin(2 * np.pi * (chord[0] / 2) * k[m]) * np.exp(-k[m] * 8) * 0.5
        # 高频琶音
        arp = np.zeros_like(tt)
        notes = [chord[0] * 2, chord[1] * 2, chord[2] * 2, chord[0] * 4]
        for n, f in enumerate(notes):
            for b in np.arange(n * beat / 2, dur, beat * 2):
                k = tt - b
                m = (k >= 0) & (k < 0.3)
                arp[m] += np.sin(2 * np.pi * f * k[m]) * np.exp(-k[m] * 18) * 0.06
        out[idx, 0] += pad + sub + arp
        out[idx, 1] += pad * 0.96 + sub + arp * 0.9
    # 整体低频铺底
    drone = 0.035 * np.sin(2 * np.pi * 55 * t) + 0.02 * np.sin(2 * np.pi * 110 * t + 0.5)
    out[:, 0] += drone
    out[:, 1] += drone * 0.93
    return out


def impacts_and_whoosh():
    rng = np.random.default_rng(7)
    t = np.arange(N) / SR
    out = np.zeros((N, 2))
    for hit in [0.0, 3.0, 7.0, 12.5, 16.0, 19.2]:
        i0 = int(hit * SR)
        n = min(int(1.4 * SR), N - i0)
        tt = np.arange(n) / SR
        boom = np.sin(2 * np.pi * 44 * tt) * np.exp(-tt * 3.4) * 0.5
        crack = rng.normal(0, 1, n) * np.exp(-tt * 15) * 0.12
        out[i0:i0 + n, 0] += boom + crack
        out[i0:i0 + n, 1] += boom + crack * 0.9
    # tunnel whoosh
    n = int(4.5 * SR)
    tt = np.arange(n) / SR
    noise = rng.normal(0, 1, n)
    smooth = np.convolve(noise, np.ones(64) / 64, mode="same")
    env = np.exp(-((tt - 2.2) / 1.35) ** 2) * 0.5
    out[:n, 0] += smooth * env
    out[:n, 1] += np.convolve(noise, np.ones(40) / 40, mode="same") * env * 0.9
    # riser into phone
    i0, n = int(5.4 * SR), int(1.6 * SR)
    tt = np.arange(n) / SR
    noise = rng.normal(0, 1, n)
    riser = np.convolve(noise, np.ones(20) / 20, mode="same") * (tt / 1.6) ** 2 * 0.35
    out[i0:i0 + n, 0] += riser
    out[i0:i0 + n, 1] += riser * 0.9
    return out


def main():
    voice = read_voice()
    v = np.zeros((N, 2))
    start = int(0.9 * SR)
    seg = process_voice(voice)[: max(0, N - start)]
    v[start:start + len(seg)] += seg
    music = music_bed()
    fx = impacts_and_whoosh()

    # 人声包络，给音乐做 duck
    env = np.abs(v).mean(axis=1)
    win = int(0.08 * SR)
    env = np.convolve(env, np.ones(win) / win, mode="same")
    env = np.clip(env / 0.12, 0, 1)
    music *= (1 - 0.55 * env[:, None])

    mix = v * 0.95 + music * 0.55 + fx * 0.8
    fade = np.ones(N)
    fade[-int(0.4 * SR):] = np.linspace(1, 0, int(0.4 * SR))
    fade[:int(0.15 * SR)] *= np.linspace(0, 1, int(0.15 * SR))
    mix *= fade[:, None]
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = mix / peak * 0.95
    pcm = (mix * 32767).astype("<i2")
    wav = os.path.join(ROOT, "audio", "sample_pro.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    m4a = os.path.join(ROOT, "audio", "sample_pro.m4a")
    subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "160000", wav, m4a], check=True)
    print("peak", round(peak, 3), "dur", DUR)


if __name__ == "__main__":
    main()

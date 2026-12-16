"""Synthesises the score + sound effects on the film's clock. Usage: python3 sound.py out.wav"""
import sys, os, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from timeline import *
import render  # for bug_pos (panning follows the ladybug)

SR = 48000
N = int(DUR * SR)
L = np.zeros(N); R = np.zeros(N)
rng = np.random.default_rng(1)


def add(sig, t0, gain=1.0, pan=0.0):
    i = int(t0 * SR)
    sig = sig[: max(0, N - i)]
    l = np.cos((pan + 1) * np.pi / 4); r = np.sin((pan + 1) * np.pi / 4)
    L[i:i + len(sig)] += sig * gain * l * 1.414
    R[i:i + len(sig)] += sig * gain * r * 1.414


def tt(d):
    return np.arange(int(d * SR)) / SR


def note(f):
    return 440 * 2 ** ((f - 69) / 12)


def pluck(m, d=0.5, bright=1.0):
    t = tt(d); f = note(m)
    s = sum((0.6 ** k) * bright ** k * np.sin(2 * np.pi * f * (k + 1) * t) for k in range(5))
    env = np.exp(-t * 7) * np.minimum(1, t * 400)
    return s * env


def pad(ms, d):
    t = tt(d)
    s = sum(np.sin(2 * np.pi * note(m) * t + 0.3 * np.sin(2 * np.pi * 0.3 * t)) +
            0.3 * np.sin(2 * np.pi * note(m) * 2.003 * t) for m in ms)
    env = np.minimum(1, t / 0.6) * np.minimum(1, (d - t) / 1.2)
    return s * env / len(ms)


def squish():
    t = tt(0.18)
    n = rng.standard_normal(len(t))
    k = np.exp(-((np.arange(64) - 32) / 9) ** 2); k /= k.sum()
    n = np.convolve(n, k, "same")
    f = 220 * np.exp(-t * 10)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR)
    return (0.6 * n * 4 + 0.5 * tone) * np.exp(-t * 22) * np.minimum(1, t * 300)


def blip(f0, f1, d, wave_=np.sin):
    t = tt(d)
    f = f0 * (f1 / f0) ** (t / d)
    return wave_(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3 / d) * np.minimum(1, t * 300)


# ---- tiptoe music while crawling (100 bpm, beat = 0.6 s = half a crawl cycle)
BEAT = CYCLE / 2
melody = [72, 76, 79, 76, 74, 77, 81, 77, 72, 76, 79, 84, 81, 79, 76, 74]
bass = [48, 48, 53, 53, 48, 55, 48]
for i in range(N_CYCLES * 2):
    t0 = CRAWL_START + i * BEAT
    add(pluck(melody[i % len(melody)], 0.5, 0.8), t0, 0.22, 0.2)
    add(pluck(melody[i % len(melody)] + 12, 0.25, 0.5), t0 + BEAT / 2, 0.07, -0.3)
for i, t0 in enumerate(SQUISH_TIMES):
    add(pluck(bass[i % len(bass)], 1.0, 0.4), t0, 0.35)
    add(squish(), t0, 0.35, -0.2)
add(pad([60, 64, 67], CRAWL_END - CRAWL_START + 0.4), CRAWL_START, 0.10)

# ---- anticipation: mouth opens, rising note, then silence
add(blip(330, 660, 0.55), T_MOUTH, 0.18, 0.1)
# ---- twitch: two dry ticks
for dt in (0.0, 0.07):
    add(blip(1800, 1500, 0.04), T_TWITCH + dt, 0.25, 0.5)
# ---- shell pops open + snail's surprised boop
add(blip(500, 1400, 0.15), T_OPEN, 0.25, 0.5)
add(blip(700, 280, 0.35), T_RECOIL, 0.22, -0.1)

# ---- wing buzz, panned with the ladybug, vibrato at the flap rate (12 Hz)
t0, t1 = T_BUZZ, T_LAND + 0.15
t = tt(t1 - t0)
ft = 190 + 25 * np.sin(2 * np.pi * 12 * t)
saw = 2 * ((np.cumsum(ft) / SR) % 1) - 1
buzz = saw * (0.55 + 0.45 * np.sin(2 * np.pi * 12 * t) ** 2)
k = np.ones(6) / 6
buzz = np.convolve(buzz, k, "same")
env = np.minimum(1, t / 0.12) * np.minimum(1, (t1 - t0 - t) / 0.12)
i0 = int(t0 * SR)
for j in range(0, len(t), 480):
    tj = t0 + j / SR
    x, _ = render.bug_pos(tj)
    pan = np.clip((x - 360) / 300, -1, 1)
    seg = buzz[j:j + 480] * env[j:j + 480] * 0.13
    l = np.cos((pan + 1) * np.pi / 4) * 1.414; r = np.sin((pan + 1) * np.pi / 4) * 1.414
    L[i0 + j:i0 + j + len(seg)] += seg * l
    R[i0 + j:i0 + j + len(seg)] += seg * r
# a curious little melody over the flight
for i, m in enumerate([81, 79, 76, 79, 81, 84]):
    add(pluck(m, 0.4, 0.6), T_LIFT + 0.25 + i * 0.28, 0.12, 0.3)

# ---- landing boing
t = tt(0.6)
f = 260 + 120 * np.exp(-t * 6) * np.cos(2 * np.pi * 9 * t)
add(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6), T_LAND, 0.32)

# ---- warm resolution: arpeggio + pad + chime, fading with the picture
for i, m in enumerate([60, 64, 67, 72, 76]):
    add(pluck(m, 1.5, 0.7), T_SMILE + i * 0.15, 0.18, -0.3 + 0.15 * i)
add(pad([48, 60, 64, 67, 71], DUR - T_SMILE), T_SMILE, 0.18)
t = tt(2.5)
chime = (np.sin(2 * np.pi * 1568 * t) + 0.4 * np.sin(2 * np.pi * 1568 * 2.76 * t)) * np.exp(-t * 2)
add(chime, T_SMILE + 0.8, 0.06, 0.4)

# master fade matching the picture
tm = np.arange(N) / SR
fade = np.clip(1 - (tm - T_FADE) / (DUR - T_FADE), 0, 1) ** 1.5
L *= fade; R *= fade
peak = max(np.abs(L).max(), np.abs(R).max())
g = 10 ** (-3 / 20) / peak  # peak normalise to -3 dBFS before encoding
out = (np.stack([L, R], 1) * g * 32767).astype(np.int16)
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(out.tobytes())
print("peak gain", g)

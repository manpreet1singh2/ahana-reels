"""Original background music, synthesised here. No samples, no licences to clear."""
from __future__ import annotations

import random

import numpy as np

SR = 24000
KEYS = [0, 2, 3, 5, 7]
PROGS = [[(0, 4, 7, 11), (9, 12, 16, 19), (5, 9, 12, 16), (7, 11, 14, 17)],
         [(0, 3, 7, 10), (8, 12, 15, 19), (3, 7, 10, 14), (10, 14, 17, 20)],
         [(5, 9, 12, 16), (7, 11, 14, 17), (4, 7, 11, 14), (9, 12, 16, 19)]]


def _hz(n: float) -> float:
    return 440 * 2 ** ((n - 69) / 12)


def _tidy(out: np.ndarray, rms: float = .22) -> np.ndarray:
    """Level the music by how loud it is, not by its single highest peak: with a boom in it, peak normalising left the
    drone 20 dB too quiet to hear. The booms are rounded off (soft clip) instead of setting the level."""
    out = out - float(out.mean())
    out = out * (rms / max(float(np.sqrt(np.mean(out ** 2))), 1e-6))
    return (np.tanh(out / .8) * .8).astype(np.float32)


def dark(seconds: float, seed: str, hits: tuple = ()) -> np.ndarray:
    """Low drone, slow minor notes and wind. For suspense stories.
    hits: moments that get a low boom; every hit after the first is led in by a rising hiss."""
    r = random.Random(seed); g = np.random.default_rng(r.randint(0, 2 ** 31))
    n = int(seconds * SR); t = np.arange(n) / SR; root = r.choice([36, 38, 40, 41])
    out = np.zeros(n, np.float32)
    for semi, a in ((0, .30), (7, .14), (12, .10), (15, .07)):
        f = _hz(root + semi)
        out += (a * np.sin(2 * np.pi * f * t + r.uniform(0, 6)) * (0.7 + 0.3 * np.sin(2 * np.pi * r.uniform(.05, .12) * t + r.uniform(0, 6)))).astype(np.float32)
    w = g.normal(0, 1, n).astype(np.float32); w = np.cumsum(w); w -= np.convolve(w, np.ones(2400, np.float32) / 2400, "same")
    out += (.05 * w / (np.abs(w).max() + 1e-6) * (0.5 + 0.5 * np.sin(2 * np.pi * .07 * t))).astype(np.float32)
    at = 2.0
    while at < seconds - 3:
        d = 3.2; tt = np.arange(int(d * SR)) / SR; f = _hz(root + 24 + r.choice([0, 3, 7, 8, 12]))
        note = (.10 * np.sin(2 * np.pi * f * tt) * np.exp(-tt * 1.3) * np.minimum(1, tt / .02)).astype(np.float32)
        i = int(at * SR); out[i:i + len(note)] += note[:n - i]; at += r.uniform(3.5, 7.0)
    f = min(n // 2, int(1.5 * SR)); out[:f] *= np.linspace(0, 1, f); out[-f:] *= np.linspace(1, 0, f)
    for j, at in enumerate(hits):
        i = int(at * SR)
        if not 0 <= i < n - SR // 2:
            continue
        tt = np.arange(int(1.6 * SR)) / SR
        boom = (np.sin(2 * np.pi * (34 * tt + 46 * (1 - np.exp(-tt * 7)) / 7)) * np.exp(-tt * 2.6) * 1.15
                + .22 * np.sin(2 * np.pi * _hz(root + 13) * tt) * np.exp(-tt * 1.9)).astype(np.float32)   # a sub drop with a sour note on top
        boom[:240] *= np.linspace(0, 1, 240)
        out[i:i + len(boom)] += boom[:n - i]
        if j and i > int(1.3 * SR):
            m = int(1.3 * SR); h = g.normal(0, 1, m).astype(np.float32); h = np.diff(h, prepend=0)
            out[i - m:i] += .16 * h / (np.abs(h).max() + 1e-6) * np.linspace(0, 1, m) ** 2.6
    return _tidy(out)


def make(seconds: float, seed: str) -> np.ndarray:
    r = random.Random(seed); g = np.random.default_rng(r.randint(0, 2 ** 31))
    beat, key, prog = 60 / r.choice([72, 78, 84]), 48 + r.choice(KEYS), r.choice(PROGS)
    n = int(seconds * SR); out = np.zeros(n + SR * 4, np.float32)

    def put(at: float, w: np.ndarray):
        i = int(at * SR)
        if i < n:
            out[i:i + len(w)] += w[:len(out) - i]

    def pluck(f, d, a):
        t = np.arange(int(d * SR)) / SR
        w = sum(np.sin(2 * np.pi * f * k * t) * np.exp(-t * (3 + 2.2 * k)) / k ** 1.6 for k in (1, 2, 3, 4))
        return (a * w * np.minimum(1, t / .006)).astype(np.float32)

    bars = int(seconds / (4 * beat)) + 1
    for b in range(bars):
        ch, t0 = prog[b % 4], b * 4 * beat
        d = 4 * beat + .6; t = np.arange(int(d * SR)) / SR
        env = np.minimum(1, t / .7) * np.minimum(1, (d - t) / .6)
        for x in ch:
            put(t0, (.035 * env * (np.sin(2 * np.pi * _hz(key + x) * t) + .5 * np.sin(2 * np.pi * _hz(key + x) * 1.003 * t))).astype(np.float32))
        put(t0, pluck(_hz(key + ch[0] - 12), 1.8, .16)); put(t0 + 2.5 * beat, pluck(_hz(key + ch[0] - 12), 1.2, .10))
        for i in range(8):
            if r.random() < .62:
                put(t0 + i * beat / 2, pluck(_hz(key + 12 + r.choice(ch)), 1.1, .055))
        for i in range(4):
            h = g.normal(0, 1, int(.05 * SR)); h = np.diff(h, prepend=0) * np.exp(-np.arange(len(h)) / 260)
            put(t0 + (i + .5) * beat, (.012 * h).astype(np.float32))
    out = out[:n]
    f = min(n // 2, int(.8 * SR)); out[:f] *= np.linspace(0, 1, f); out[-f:] *= np.linspace(1, 0, f)
    return _tidy(out)

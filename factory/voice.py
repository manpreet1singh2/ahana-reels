"""Local voiceover (Kokoro-82M, Apache-2.0) with caption timings."""
from __future__ import annotations

import re
import threading

import numpy as np

from . import config

SR = 24000
_k, _l = None, threading.Lock()


def engine():
    global _k
    with _l:
        if _k is None:
            from kokoro_onnx import Kokoro
            m, v = config.MODELS / "kokoro-v1.0.int8.onnx", config.MODELS / "voices-v1.0.bin"
            if not m.exists() or not v.exists():
                raise FileNotFoundError("Voice model missing. Run scripts/download_models.sh voice")
            _k = Kokoro(str(m), str(v))
        return _k


def chunks(text: str, limit: int = 21) -> list[str]:
    """Caption-sized phrases: short, and broken at punctuation first."""
    out: list[str] = []
    for part in re.findall(r"[^,.!?:;।]+[,.!?:;।]*", text):
        cur: list[str] = []
        for w in part.split():
            if cur and len(" ".join(cur + [w])) > limit:
                out.append(" ".join(cur)); cur = []
            cur.append(w)
        if cur:
            if len(cur) == 1 and len(cur[0]) < 5 and out and len(out[-1]) + 6 <= limit + 6 and out[-1][-1] not in ",.!?:;।":
                out[-1] += " " + cur[0]
            else:
                out.append(" ".join(cur))
    return out


def _weight(s: str) -> float:
    return len(re.sub(r"[\s,.!?:;।\"'-]", "", s)) + 1.2 * len(s.split())


def _speech_span(a: np.ndarray) -> tuple[int, int]:
    loud = np.flatnonzero(np.abs(a) > .02 * max(np.abs(a).max(), 1e-6))
    return (int(loud[0]), int(loud[-1])) if len(loud) else (0, len(a))


def _room(x: np.ndarray) -> np.ndarray:
    """A little warmth and a small room around a synthetic voice, so it sounds less like it was made inside a computer."""
    rng = np.random.default_rng(7)
    n = int(.18 * SR)
    ir = rng.standard_normal(n).astype(np.float32) * np.exp(-np.arange(n) / (.045 * SR)).astype(np.float32)
    ir[0] = 0
    wet = np.convolve(x, ir / max(float(np.abs(ir).sum()), 1e-6) * 3.0)[: len(x)]
    warm = np.convolve(x, np.ones(3, np.float32) / 3, mode="same")          # takes the edge off the top
    return (.72 * x + .28 * warm + .12 * wet).astype(np.float32)


def speak(cfg: dict, scenes: list[dict], gap: float = .22, tail: float = .7, cast: dict | None = None) -> tuple[np.ndarray, list[dict], list[dict]]:
    """Returns audio, caption list [{t0,t1,text}] and scene list [{t0,t1}].

    Each sentence is synthesised separately, so its start and end are exact; only the
    phrase breaks inside a sentence are placed by length.
    """
    k, v = engine(), cfg["voice"]
    audio, caps, spans, pos = [np.zeros(int(.12 * SR), np.float32)], [], [], int(.12 * SR)
    for i, sc in enumerate(scenes):
        t0 = pos if i else 0
        who = (cast or {}).get(sc.get("who") or "", {})
        for sent in re.findall(r"[^.!?।]+[.!?।]*", sc["say"]):
            if not re.search(r"\w", sent):
                continue
            a, sr = k.create(sent.strip(), voice=who.get("voice", v["voice"]), speed=who.get("speed", v["speed"]), lang=v["lang"])
            a = np.asarray(a, np.float32).reshape(-1)
            assert sr == SR
            s0, s1 = _speech_span(a)
            parts = chunks(sent)
            tot = sum(map(_weight, parts)); cur = pos + s0
            for p in parts:
                end = cur + (s1 - s0) * _weight(p) / tot
                caps.append({"t0": cur / SR, "t1": end / SR, "text": p}); cur = end
            a = a / max(float(np.abs(a).max()), 1e-6) * .85          # voices differ in level; even them out
            # A longer pause after a question or an unfinished line lets a suspense line land (a person breathes there).
            g = np.zeros(int((gap + (.28 if sent.rstrip().endswith(("?", "…", "...")) else .1 if sent.rstrip().endswith(("!", "।", ".")) else 0)) * SR), np.float32)
            audio += [a, g]; pos += len(a) + len(g)
        spans.append({"t0": t0 / SR, "t1": pos / SR})
    audio.append(np.zeros(int(tail * SR), np.float32)); pos += int(tail * SR)
    spans[-1]["t1"] = pos / SR
    x = np.concatenate(audio)
    x = _room(x)
    return x / max(np.abs(x).max(), 1e-6) * .89, caps, spans


def envelope(a: np.ndarray, fps: int, n: int) -> np.ndarray:
    """Mouth openness per frame, 0..1."""
    e = np.array([np.sqrt(np.mean(a[int(i * SR / fps):int((i + 1.4) * SR / fps)] ** 2)) if int(i * SR / fps) < len(a) else 0 for i in range(n)])
    e = np.clip((e / (np.percentile(e[e > .005], 88) + 1e-6) if (e > .005).any() else e) - .08, 0, 1) ** .8
    return np.convolve(np.pad(e, 1, mode="edge"), [.2, .6, .2], "valid")


def pitch(a: np.ndarray) -> float:
    """Median fundamental frequency, used to verify that the voice has not changed."""
    f, n = [], 1440
    for i in range(0, len(a) - n, n):
        w = a[i:i + n] - a[i:i + n].mean()
        if np.sqrt(np.mean(w ** 2)) < .03:
            continue
        r = np.correlate(w, w, "full")[n - 1:]
        lo, hi = SR // 400, SR // 80
        j = lo + int(np.argmax(r[lo:hi]))
        if r[j] > .5 * r[0]:
            f.append(SR / j)
    return float(np.median(f)) if f else 0.0

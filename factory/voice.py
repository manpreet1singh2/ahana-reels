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
    """A very small, short room around a synthetic voice, so it sounds less like it was made inside a computer.
    Kept light and the top end untouched: an earlier version also low-passed the voice (a 3-tap average), which
    dulled the consonants and made Hindi harder to follow."""
    rng = np.random.default_rng(7)
    n = int(.12 * SR)
    ir = rng.standard_normal(n).astype(np.float32) * np.exp(-np.arange(n) / (.03 * SR)).astype(np.float32)
    ir[0] = 0
    wet = np.convolve(x, ir / max(float(np.abs(ir).sum()), 1e-6) * 3.0)[: len(x)]
    return (x + .07 * wet).astype(np.float32)


SPEECH_RMS = .1          # -20 dBFS: every line is brought to this level while it is speaking (loudness, not peak)


def prep_text(s: str) -> str:
    """What the voice is given: the same words as the caption, with the things the speech engine stumbles on removed.
    Digits are left alone (the engine reads them as Hindi words); dashes and ellipses become the pauses they mean;
    quotes, markdown and emoji are dropped; every line ends in a full stop so that it falls and does not hang."""
    import unicodedata
    s = unicodedata.normalize("NFC", s).replace("\u200b", "").replace("\u200d", "")
    s = re.sub(r"\s*[\u2014\u2013]+\s*|\s+-\s+", ", ", s)                 # dashes: a short pause
    s = re.sub(r"\.{3,}|\u2026", "\u2026", s)
    s = re.sub(r"[\"\u201c\u201d\u2018\u2019*_#@~`<>\[\]{}|\\/^=+]", "", s)
    s = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", s)
    s = re.sub(r"\s+", " ", s).strip(" ,")
    if s and not re.search(r"[.!?\u0964\u2026]$", s):
        s += "\u0964" if re.search(r"[\u0900-\u097F]", s) else "."
    return s


def _level(a: np.ndarray, s0: int, s1: int) -> np.ndarray:
    """Even out the voices by how loud they are while speaking, with a peak ceiling; fade the clip's two edges
    (a few milliseconds) so that a join can never click."""
    seg = a[s0:max(s1, s0 + 1)]
    rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
    g = min(SPEECH_RMS / max(rms, 1e-4), .9 / max(float(np.abs(a).max()), 1e-6), 6.0)
    a = (a * g).astype(np.float32)
    fi, fo = min(len(a), int(.006 * SR)), min(len(a), int(.02 * SR))
    if fi:
        a[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
    if fo:
        a[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)
    return a


def _pause(sent: str, gap: float) -> int:
    """Samples of silence after a sentence: longer after a question or a trailing-off line, so that a suspense line lands."""
    e = sent.rstrip()
    extra = .14 if e.endswith(("?", "\u2026", "...")) else .06 if e.endswith(("!", "\u0964", ".")) else 0
    return int((gap + extra) * SR)


def _write_wav(path: str, a: np.ndarray, sr: int) -> None:
    import wave
    with wave.open(path, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(int(sr))
        f.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


def _speak_kokoro(cfg: dict, scenes: list[dict], gap: float = .22, tail: float = .7, cast: dict | None = None) -> tuple[np.ndarray, list[dict], list[dict]]:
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
            a, sr = k.create(prep_text(sent), voice=who.get("voice", v["voice"]), speed=who.get("speed", v["speed"]), lang=v["lang"])
            a = np.asarray(a, np.float32).reshape(-1)
            assert sr == SR
            s0, s1 = _speech_span(a)
            parts = chunks(sent)
            tot = sum(map(_weight, parts)); cur = pos + s0
            for p in parts:
                end = cur + (s1 - s0) * _weight(p) / tot
                caps.append({"t0": cur / SR, "t1": end / SR, "text": p}); cur = end
            a = _level(a, s0, s1)                                     # voices differ in level; even them out by loudness
            g = np.zeros(_pause(sent, gap), np.float32)               # a breath; longer after a question or a trailing-off line
            audio += [a, g]; pos += len(a) + len(g)
        if i < len(scenes) - 1:                                       # a beat between scenes
            audio.append(np.zeros(int(.1 * SR), np.float32)); pos += int(.1 * SR)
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


# ---------------------------------------------------------------------------------------------------------------
# VoxCPM2 (OpenBMB, Apache-2.0, Hindi among 30 languages): a more natural voice than Kokoro, but a 2B model that runs
# on the processor here: about seven seconds of work for each second of speech (tested on GitHub's free machine on
# 25 Dec 2026). So it is used for a story only when `voice.voxcpm` is switched on, the package is installed, and the whole
# story is spoken inside `budget_s`; in every other case the story is spoken by Kokoro, as before.

_v = None
LOOKS = {"man": "an adult Indian man, natural conversational voice", "man_old": "an elderly Indian man, deep slow gravelly voice",
         "woman": "an adult Indian woman, natural warm voice", "woman_old": "an elderly Indian woman, soft slow voice"}
NARRATOR = "a calm adult Indian storyteller, natural human voice, slow and quiet, tense and mysterious"


def vox_engine():
    global _v
    with _l:
        if _v is None:
            from voxcpm import VoxCPM
            _v = VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False)
        return _v


def _to_sr(a: np.ndarray, sr: int) -> np.ndarray:
    a = np.asarray(a, np.float32).reshape(-1)
    if sr != SR:                       # numpy only (no scipy needed): windowed-sinc low-pass below the new Nyquist, then interpolate
        fc = min(.45 * SR, .45 * sr) / sr
        k = np.arange(-64, 65); h = np.sinc(2 * fc * k) * np.hanning(129); h = (h / h.sum()).astype(np.float32)
        a = np.convolve(a, h, mode="same") if sr > SR else a
        a = np.interp(np.arange(int(len(a) * SR / sr)) * sr / SR, np.arange(len(a)), a).astype(np.float32)
    return a


def _speak_vox(cfg: dict, scenes: list[dict], gap: float, tail: float, cast: dict | None, budget_s: float, model=None):
    """Like _speak_kokoro, with VoxCPM2. A speaker's first line is made from a written description of the voice; the clip
    is kept and every later line of that speaker is made from it, so one person keeps one voice through the story."""
    import tempfile
    import time
    m = model or vox_engine()
    vx, t_end = cfg["voice"].get("voxcpm") or {}, time.time() + budget_s
    sr_m = int(getattr(getattr(m, "tts_model", None), "sample_rate", SR))
    refs: dict[str, str] = {}
    tmp = tempfile.mkdtemp(prefix="vox_")
    audio, caps, spans, pos = [np.zeros(int(.12 * SR), np.float32)], [], [], int(.12 * SR)
    t_start, said, chars_all = time.time(), 0, sum(len(x["say"]) for x in scenes)
    for i, sc in enumerate(scenes):
        t0 = pos if i else 0
        key = sc.get("who") or ""
        who = (cast or {}).get(key, {})
        for sent in re.findall(r"[^.!?।]+[.!?।]*", sc["say"]):
            if not re.search(r"\w", sent):
                continue
            if time.time() > t_end:
                raise TimeoutError("VoxCPM2 did not finish the story in time")
            kw = dict(cfg_value=float(vx.get("cfg", 2.0)), inference_timesteps=int(vx.get("steps", 8)))
            if key in refs:
                kw["reference_wav_path"] = refs[key]
                text = prep_text(sent)
            else:
                text = f"({LOOKS.get(who.get('look', ''), NARRATOR) if key else NARRATOR}){prep_text(sent)}"
            w = np.asarray(m.generate(text=text, **kw), np.float32).reshape(-1)
            if key not in refs:
                refs[key] = f"{tmp}/{key or 'narrator'}.wav"
                _write_wav(refs[key], w, sr_m)
            a = _to_sr(w, sr_m)
            # Not worth waiting for when it is plainly too slow: after a few lines, work out how long the whole story would take.
            said += len(sent)
            if said >= 80 and (time.time() - t_start) / said * chars_all > budget_s:
                raise TimeoutError("VoxCPM2 is too slow on this machine for the whole story")
            s0, s1 = _speech_span(a)
            parts = chunks(sent)
            tot = sum(map(_weight, parts)); cur = pos + s0
            for p in parts:
                end = cur + (s1 - s0) * _weight(p) / tot
                caps.append({"t0": cur / SR, "t1": end / SR, "text": p}); cur = end
            a = _level(a, s0, s1)                                     # voices differ in level; even them out by loudness
            g = np.zeros(_pause(sent, gap), np.float32)               # a breath; longer after a question or a trailing-off line
            audio += [a, g]; pos += len(a) + len(g)
        if i < len(scenes) - 1:                                       # a beat between scenes
            audio.append(np.zeros(int(.1 * SR), np.float32)); pos += int(.1 * SR)
        spans.append({"t0": t0 / SR, "t1": pos / SR})
    audio.append(np.zeros(int(tail * SR), np.float32)); pos += int(tail * SR)
    spans[-1]["t1"] = pos / SR
    x = np.concatenate(audio)
    return x / max(np.abs(x).max(), 1e-6) * .89, caps, spans


def speak(cfg: dict, scenes: list[dict], gap: float = .22, tail: float = .7, cast: dict | None = None, natural: bool = False):
    """The voiceover. With natural=True and voice.voxcpm.enabled it is VoxCPM2's; any failure or lack of time means Kokoro's."""
    vx = cfg["voice"].get("voxcpm") or {}
    if natural and vx.get("enabled"):
        try:
            return _speak_vox(cfg, scenes, gap, tail, cast, float(vx.get("budget_s", 660)))
        except Exception as e:  # not installed, no model, too slow, anything: the story is not held up
            from . import db
            try:
                db.log("voice", f"VoxCPM2 not used for this story ({type(e).__name__}: {str(e)[:120]}); Kokoro speaks it", "warn")
            except Exception:
                pass
    return _speak_kokoro(cfg, scenes, gap, tail, cast)

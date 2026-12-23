"""Measures the finished file against Instagram's published Reel limits."""
from __future__ import annotations

import json
import re
import struct
import subprocess
from pathlib import Path

import numpy as np

from . import voice


def atoms(p: Path) -> list[str]:
    out, d, i = [], p.read_bytes(), 0
    while i + 8 <= len(d):
        n, t = struct.unpack(">I4s", d[i:i + 8])
        if n == 1:
            n = struct.unpack(">Q", d[i + 8:i + 16])[0]
        out.append(t.decode("latin1"))
        if t == b"moov" and b"elst" in d[i:i + n]:
            out.append("elst")
        i += n or len(d)
    return out


def check(p: Path, script: dict, caps: list[dict], audio: np.ndarray, caption: str, spoken: str | None = None, max_s: float = 90) -> dict:
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)], capture_output=True, text=True, check=True).stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), {})
    dur, size = float(j["format"]["duration"]), int(j["format"]["size"])
    n, d = map(int, v["avg_frame_rate"].split("/")); fps = n / d
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(p), "-vf", "scale=180:-1,blackdetect=d=0.3:pix_th=0.05,freezedetect=n=-70dB:d=2",
                          "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    tail = err[err.rfind("Summary:"):]
    lufs = float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail).group(1)) if a else -99.0
    peak = float(re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", tail).group(1)) if a else 0.0
    at = atoms(p)
    # Subtitle sync: every phrase must sit on audible speech and never run past the audio.
    loud = [np.sqrt(np.mean(audio[int(c["t0"] * voice.SR):max(int(c["t1"] * voice.SR), int(c["t0"] * voice.SR) + 1)] ** 2)) for c in caps]
    overlaps = any(x["t1"] > y["t0"] + .01 for x, y in zip(caps, caps[1:]))
    m = {"width": v["width"], "height": v["height"], "fps": round(fps, 2), "seconds": round(dur, 2), "mb": round(size / 1e6, 1), "video": v["codec_name"],
         "pix_fmt": v["pix_fmt"], "audio": a.get("codec_name"), "sample_rate": int(a.get("sample_rate", 0)), "loudness_lufs": lufs, "peak_db": peak,
         "mbps": round(size * 8 / dur / 1e6, 1), "captions": len(caps)}
    rules = [
        ((m["width"], m["height"]) == (1080, 1920), "not 1080x1920"), (abs(fps - 30) < .1, "not 30 fps"),
        (v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p", "wrong video codec"), (a.get("codec_name") == "aac" and m["sample_rate"] == 48000, "audio is not AAC 48 kHz"),
        (5 <= dur <= max_s, f"duration {dur:.1f}s is outside 5-{max_s:g}s"), (size < 300e6, "file is over 300 MB"), (m["mbps"] < 25, "bitrate is over 25 Mbps"),
        ("moov" in at and "mdat" in at and at.index("moov") < at.index("mdat"), "index is not at the front of the file"), ("elst" not in at, "file has an edit list"),
        (-16.5 <= lufs <= -12.5, f"loudness {lufs} LUFS"), (peak <= -.5, f"audio peak {peak} dB"), ("black_start" not in err, "contains black frames"),
        ("freeze_start" not in err, "picture freezes"), (abs(dur - len(audio) / voice.SR) < .25, "audio and video lengths differ"),
        (all(x > .012 for x in loud), "a subtitle is shown over silence"), (not overlaps, "subtitles overlap"),
        (len(caption) <= 2200 and caption.count("#") <= 30, "caption over Instagram's limit"),
        (re.sub(r"\s", "", "".join(c["text"] for c in caps)) == re.sub(r"\s", "", spoken if spoken is not None else "".join(s["say"] for s in script["scenes"]) + script["cta"]), "subtitles do not match the script")]
    return {"measured": m, "checks": len(rules), "problems": [w for ok, w in rules if not ok]}

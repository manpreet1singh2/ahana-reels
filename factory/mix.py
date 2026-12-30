"""Final audio: voice chain, music ducking, loudness. Standard ffmpeg filters only (runs on Ubuntu's ffmpeg too).

Voice: high-pass (rumble), a little cut at 250 Hz (boxiness), a presence lift at 3 kHz (consonants), a light
de-esser, a gentle compressor so quiet words are not lost on a phone speaker.
Music: kept out of the voice's band (cut at 2.5 kHz), pushed down hard while anyone speaks and let back up in the
pauses. Master: peak limiter, then two-pass loudnorm to -14 LUFS, true peak -1.5 dB.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np

TARGET_LUFS, TRUE_PEAK = -14.0, -1.5
MUSIC_MAX_DB = -12.0          # config music.level_db is capped to this (music and voice are both levelled to about -20 dBFS RMS first)


def music_db(cfg: dict | float | None) -> float:
    lv = cfg.get("music", {}).get("level_db", MUSIC_MAX_DB) if isinstance(cfg, dict) else (cfg if cfg is not None else MUSIC_MAX_DB)
    return min(float(lv), MUSIC_MAX_DB)


VOICE_CHAIN = ("aresample=48000,apad=pad_dur=0.1,highpass=f=85,equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3000:t=q:w=0.9:g=2.5,"
               "deesser=i=0.3:m=0.5:f=0.5,acompressor=threshold=0.09:ratio=2.5:attack=8:release=140:makeup=2")


def graph(has_music: bool, level_db: float, tail: str) -> str:
    """Input 1 is the voice, input 2 the music. `tail` is what follows the mixed signal [x]."""
    fl = f"[1:a]{VOICE_CHAIN}[v];"
    if has_music:
        fl += (f"[v]asplit[v1][v2];[2:a]aresample=48000,volume={level_db}dB,highpass=f=40,equalizer=f=2500:t=q:w=0.7:g=-5,lowpass=f=9000[m];"
               "[m][v2]sidechaincompress=threshold=0.04:ratio=4:attack=15:release=400[d];[v1][d]amix=inputs=2:normalize=0:duration=first[x];")
    else:
        fl += "[v]anull[x];"
    return fl + tail


def _inputs(video_or_silence: str | None, voice: Path, music: Path | None) -> list[str]:
    a = ["-i", video_or_silence] if video_or_silence else ["-f", "lavfi", "-t", "0.1", "-i", "anullsrc=r=48000:cl=mono"]
    a += ["-i", str(voice)]
    return a + (["-i", str(music)] if music else [])


def master(voice: Path, music: Path | None, level_db: float | None, out: Path, cfg: dict | None = None, video: Path | None = None) -> dict:
    """Mix and master. With `video`, mux it (stream copy) with the audio into `out`; without, write an .m4a. Returns the measured pass-1 numbers."""
    lv = music_db(level_db if level_db is not None else cfg)
    inp = _inputs(str(video) if video else None, voice, music)
    pre = "[x]alimiter=limit=0.89:level=0:attack=3:release=60,"
    p1 = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *inp, "-filter_complex",
                         graph(music is not None, lv, pre + f"loudnorm=I={TARGET_LUFS}:TP={TRUE_PEAK}:LRA=11:print_format=json[a]"),
                         "-map", "[a]", "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    m = json.loads(p1[p1.rindex("{"):p1.rindex("}") + 1])
    ln = (f"loudnorm=I={TARGET_LUFS}:TP={TRUE_PEAK}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
          f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inp, "-filter_complex", graph(music is not None, lv, pre + ln + ",aresample=48000[a]")]
    if video:
        cmd += ["-map", "0:v", "-map", "[a]", "-c:v", "copy", "-shortest", "-use_editlist", "0", "-movflags", "+faststart"]
    else:
        cmd += ["-map", "[a]"]
    subprocess.run(cmd + ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(out)], check=True)
    return m


def stems(voice: Path, music: Path | None, level_db: float | None, vout: Path, mout: Path, cfg: dict | None = None):
    """Voice and ducked music after their chains, before loudness: for measuring how far the music sits under the speech."""
    lv = music_db(level_db if level_db is not None else cfg)
    fl = graph(True, lv, "").replace("[v1][d]amix=inputs=2:normalize=0:duration=first[x];", "") + "[v1]anull[vs];[d]anull[ms]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *_inputs(None, voice, music), "-filter_complex", fl, "-map", "[vs]", str(vout), "-map", "[ms]", str(mout)], check=True)
    rd = lambda p: np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "f32le", "-ac", "1", "-ar", "48000", "-"], capture_output=True, check=True).stdout, np.float32)
    return rd(vout), rd(mout)

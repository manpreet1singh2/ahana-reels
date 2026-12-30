"""Voice, music and final mix: text preparation, levelling, loudness and ducking (offline; no models needed)."""
import json
import re
import shutil
import subprocess
import wave

import numpy as np
import pytest

from factory import mix, music, voice

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def test_prep_text_cleans_what_the_engine_stumbles_on_but_keeps_words():
    assert voice.prep_text('वो — चुप था') == "वो, चुप था।"
    assert voice.prep_text("\u201cसुनो\u201d... कौन है?") == "सुनो… कौन है?"
    assert voice.prep_text("रात के 11 बजे थे") == "रात के 11 बजे थे।"           # digits left for the engine to read
    assert voice.prep_text("Hello *world* 🙂") == "Hello world."
    words = lambda t: re.findall(r"\w+", t)
    assert words(voice.prep_text("तभी, धुंध में बस आई।")) == words("तभी, धुंध में बस आई।")


def test_level_evens_voices_by_loudness_and_fades_edges():
    t = np.arange(24000)
    quiet, loud = (np.sin(t * .1) * .05).astype(np.float32), (np.sin(t * .1) * .6).astype(np.float32)
    rq, rl = (np.sqrt(np.mean(voice._level(x.copy(), 0, len(x)) ** 2)) for x in (quiet, loud))
    assert abs(rq / rl - 1) < .2 and rl < voice.SPEECH_RMS * 1.1
    y = voice._level(loud.copy(), 0, len(loud))
    assert abs(y[0]) < 1e-6 and abs(y[-1]) < 1e-6 and np.abs(y).max() <= .9 + 1e-6


def test_suspense_pauses_are_longer_after_questions():
    assert voice._pause("क्या?", .2) > voice._pause("हाँ।", .2) > voice._pause("और", .2)


def test_vox_reference_clip_is_written_without_soundfile(tmp_path):
    p = tmp_path / "r.wav"; voice._write_wav(str(p), np.sin(np.arange(4800) * .1).astype(np.float32) * .3, 48000)
    with wave.open(str(p)) as w:
        assert w.getframerate() == 48000 and w.getnframes() == 4800


def test_music_is_levelled_by_rms_and_never_clips():
    for m in (music.dark(20, "s", hits=(0.0, 12.0)), music.make(20, "s")):
        assert np.abs(m).max() <= .8 + 1e-6
        assert .08 < np.sqrt(np.mean(m ** 2)) < .3


def test_music_level_is_capped():
    assert mix.music_db(-15) == -15 and mix.music_db({"music": {"level_db": -3}}) == mix.MUSIC_MAX_DB


def _wav(p, a):
    with wave.open(str(p), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(voice.SR); f.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


@needs_ffmpeg
def test_master_hits_loudness_target_with_headroom_and_ducks_music(tmp_path):
    rng = np.random.default_rng(1)
    t = np.arange(10 * voice.SR) / voice.SR
    talk = (np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 3 * t) > 0) * .25 + rng.normal(0, .004, len(t))).astype(np.float32)   # bursts of "speech"
    _wav(tmp_path / "v.wav", talk); _wav(tmp_path / "m.wav", music.dark(10, "t"))
    out = tmp_path / "o.m4a"
    mix.master(tmp_path / "v.wav", tmp_path / "m.wav", -15, out)
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    tail = err[err.rfind("Summary:"):]
    lufs = float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail).group(1)); peak = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail).group(1))
    assert -15 <= lufs <= -13 and peak <= -1.0
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)], capture_output=True, text=True).stdout)["streams"][0]
    assert j["sample_rate"] == "48000" and int(j["bit_rate"]) > 150000
    V, M = mix.stems(tmp_path / "v.wav", tmp_path / "m.wav", -15, tmp_path / "vs.wav", tmp_path / "ms.wav")
    n = min(len(V), len(M)) // 4800 * 4800
    rv, rm = (np.sqrt((x[:n].reshape(-1, 4800) ** 2).mean(1)) for x in (V, M))
    on = rv > .5 * rv.max()
    assert 20 * np.log10(rv[on].mean() / rm[on].mean()) > 12      # speech stays well above the music

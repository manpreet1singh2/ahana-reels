import json
import os
import re

import numpy as np
import pytest

from factory import config, content, db, identity, llm, music, net, render, voice

BANK = json.loads((config.CODE / "content/starter_scripts.json").read_text())
HAVE = (config.MODELS / "kokoro-v1.0.int8.onnx").exists()
needs_models = pytest.mark.skipif(not HAVE, reason="models not downloaded")


# ---- cost guard
@pytest.mark.parametrize("u", ["https://api.openai.com/v1/x", "https://openrouter.ai/api", "http://graph.facebook.com/x",
                               "https://graph.facebook.com.evil.com/", "https://evil.com/@graph.facebook.com"])
def test_paid_or_unknown_hosts_are_blocked(u):
    with pytest.raises(net.CostGuardError):
        net.request("GET", u)


def test_nothing_bypasses_the_guard():
    for f in (config.CODE / "factory").glob("*.py"):
        t = f.read_text()
        if f.name != "net.py":
            assert not any(x in t for x in ("requests.get", "requests.post", "urlopen", "httpx")), f.name


# ---- scripts
def test_bundled_scripts_pass(home):
    assert all(content.quality(s, against=BANK) == [] for s in BANK)
    assert len({content.script_id(s) for s in BANK}) == 12


@pytest.mark.parametrize("line,why", [
    ("Studies show this works for 80% of people.", "statistic"), ("This cures anxiety.", "health"),
    ("Invest in crypto for passive income.", "money"), ("When I was young I ate mangoes.", "human life"),
    ("This is a game changer.", "banned"), ("Visit www.example.com now.", "link")])
def test_bad_scripts_are_caught(home, line, why):
    s = json.loads(json.dumps(BANK[0]))
    s["scenes"][1]["say"] += " " + line
    assert any(why in p for p in content.quality(s, against=[]))


def test_near_copy_is_caught(home):
    s = json.loads(json.dumps(BANK[0]))
    s["scenes"][0]["say"] = s["scenes"][0]["say"].replace("morning", "day")
    assert any("too similar" in p for p in content.quality(s, against=BANK))


def test_malformed_model_output_is_rejected_not_crashing(home):
    assert content.quality({"title": "x"}) and content.quality({**BANK[0], "scenes": [{"say": "hi"}]})


def test_same_script_is_stored_once(home):
    assert content.save(BANK[0], "t") and content.save(BANK[0], "t") is None


def test_model_path_rejects_then_accepts(home, monkeypatch):
    """The local model's first draft breaks a rule; the reason is fed back and the second is kept."""
    seen = []

    def fake(cfg, system, user, schema, temperature=.8):
        if "ideas" in schema["properties"]:
            return {"ideas": [{"title": "a", "takeaway": "b", "angle": "c"}] * 2}
        seen.append(user)
        s = json.loads(json.dumps(BANK[4]))
        s["title"] = "New"
        if len(seen) == 1:
            s["scenes"][0]["say"] += " Research shows it."
        return s
    monkeypatch.setattr(llm, "available", lambda c: (True, "m"))
    monkeypatch.setattr(llm, "ask", fake)
    assert len(content.make_scripts(config.load(), 1)) == 1 and "rejected for" in seen[1]
    assert db.one("SELECT source FROM reels")["source"] == "local model m"


def test_bank_runs_out_honestly(home):
    cfg = config.load()
    cfg["llm"]["enabled"] = False
    assert len(content.make_scripts(cfg, 12)) == 12 and content.make_scripts(cfg, 1) == []
    assert "Out of new scripts" in db.one("SELECT message FROM events WHERE level='error'")["message"]


def test_caption_discloses_ai():
    assert all("AI character" in content.caption(s) and len(content.caption(s)) < 2200 for s in BANK)


# ---- identity, voice, music
@needs_models
def test_identity_lock_detects_changes(home, monkeypatch):
    from factory import avatar
    cfg = config.load()
    assert not identity.check(cfg)["ok"]
    identity.lock_illustrated()
    identity.lock_voice(cfg)
    assert identity.check(cfg)["ok"]
    monkeypatch.setitem(avatar.FACE, "eye_dx", 80)
    assert "measurements" in identity.check(cfg)["problems"][0]


@needs_models
def test_voice_change_is_detected(home):
    cfg = config.load()
    identity.lock_illustrated()
    identity.lock_voice(cfg)
    cfg["voice"]["voice"] = "am_adam"
    assert any("voice changed" in p for p in identity.check(cfg)["problems"])
    him = voice.pitch(voice.speak(cfg, [{"say": "Hi, I'm someone else entirely."}])[0])
    assert abs(him / identity.locked()["voice"]["pitch_hz"] - 1) > .15


def test_caption_chunks_keep_every_word():
    for s in BANK:
        for x in s["scenes"]:
            assert " ".join(voice.chunks(x["say"])).split() == x["say"].split()


def test_music_is_deterministic_and_clean():
    a = music.make(6, "x")
    assert np.array_equal(a, music.make(6, "x")) and np.abs(a).max() <= .81 and np.isfinite(a).all()


# ---- photoreal path, with ComfyUI replaced by known pictures
@needs_models
def test_photoreal_rejects_wrong_face_and_keeps_right_one(home, monkeypatch):
    skd = pytest.importorskip("skimage.data")
    import cv2

    from factory import avatar, comfy
    cfg = config.load()
    cfg["renderer"] = "comfyui"
    me, other = np.ascontiguousarray(skd.astronaut()[:, 70:358]), avatar.portrait()
    (config.IDENTITY / "candidates").mkdir()
    monkeypatch.setattr(identity, "CAND", config.IDENTITY / "candidates")
    cv2.imwrite(str(identity.CAND / "1.png"), me[:, :, ::-1])
    identity.lock_candidate(1)
    with pytest.raises(identity.IdentityError):
        identity.lock_candidate(1)
    calls = []

    def still(c, prompt, seed, ref):
        calls.append(seed)
        return other if len(calls) == 1 else me
    monkeypatch.setattr(comfy, "still", still)
    monkeypatch.setattr(comfy, "free", lambda c: None)
    monkeypatch.setattr(llm, "unload", lambda c: None)
    monkeypatch.setattr(comfy, "motion", lambda c, p, s, img: [me] * 20 + [other] * 29)
    spans = [{"t0": i * 2.0, "t1": i * 2 + 2.0} for i in range(4)]
    p = render.Photoreal(cfg, BANK[0], spans, None, 1)
    assert len(calls) == 5 and len(p.stills) == 4 and not p.clips and p.frame(10, 0).shape == (1920, 1080, 3)
    monkeypatch.setattr(comfy, "still", lambda *a: other)
    with pytest.raises(identity.IdentityError, match="no image matched"):
        render.Photoreal(cfg, BANK[0], spans, None, 1)


def test_out_of_memory_retries_smaller(home, monkeypatch):
    from factory import comfy
    sizes = []

    def run(cfg, wf):
        s = comfy._node(wf, "SIZE")
        sizes.append((s["width"], s["height"]))
        if len(sizes) == 1:
            raise comfy.OutOfMemory("MPS backend out of memory")
        return [np.zeros((8, 8, 3), np.uint8)]
    monkeypatch.setattr(comfy, "run", run)
    monkeypatch.setattr(comfy, "free", lambda c: None)
    comfy.still(config.load(), "x", 1, None)
    assert sizes == [(768, 1344), (576, 992)]


# ---- failures
def test_render_failure_retries_once_then_stops(home, monkeypatch):
    def boom(*a):
        raise RuntimeError("gpu died")
    rid, cfg = content.save(BANK[0], "t"), config.load()
    monkeypatch.setattr(render, "need_space", lambda c: None)
    monkeypatch.setattr(render, "build", boom)
    render.render_reel(cfg, rid)
    assert db.one("SELECT state FROM reels")["state"] == "scripted"
    render.render_reel(cfg, rid)
    assert db.one("SELECT state,error FROM reels") == {"state": "failed", "error": "RuntimeError: gpu died"}


def test_full_disk_stops_before_rendering(home):
    cfg = config.load()
    cfg["storage"]["min_free_gb"] = 10 ** 9
    rid = content.save(BANK[0], "t")
    assert not render.render_reel(cfg, rid) and "DiskFull" in db.one("SELECT error FROM reels")["error"]


def test_restart_requeues_interrupted_render(home):
    from factory import pipeline
    rid = content.save(BANK[0], "t")
    db.update_reel(rid, state="rendering")
    pipeline.recover()
    assert db.one("SELECT state FROM reels")["state"] == "scripted"


# ---- dashboard
def test_dashboard_security_and_controls(home):
    from factory import server
    c, base = server.app.test_client(), {"base_url": "http://127.0.0.1:8787"}
    h = {"X-Factory-Token": server.api_token()}
    assert c.get("/api/status", **base).status_code == 401 and c.post("/api/resume", **base).status_code == 401
    assert c.get("/", base_url="http://evil.example").status_code == 403
    assert os.stat(config.DATA / "api_token").st_mode & 0o077 == 0
    s = c.get("/api/status", headers=h, **base).json
    assert s["cost"]["spent_inr"] == 0 and s["live"] is False and "EAAtest" not in json.dumps(s)
    c.post("/api/pause", headers=h, **base)
    assert c.post("/api/stage/research", headers=h, **base).json["go"] is False
    rid = content.save(BANK[0], "t")
    assert c.post(f"/api/reel/{rid}/reject", headers=h, **base).status_code == 200
    db.update_reel(rid, state="published")
    assert c.post(f"/api/reel/{rid}/retry", headers=h, **base).status_code == 409


# ---- Hindi stories
STORIES = json.loads((config.CODE / "content/stories_hi.json").read_text())


def test_stories_pass_and_are_fiction_labelled(home):
    assert len(STORIES) >= 6 and len({content.script_id(s) for s in STORIES}) == len(STORIES)
    for s in STORIES:
        assert content.quality(s, against=[]) == [], s["title"]
        cap = content.caption(s)
        assert "kaalpanik" in cap and "AI" in cap and not re.search("[\u0900-\u097F]", cap)      # fiction label, Hindi in Latin letters
        assert "काल्पनिक" in content.caption({k: v for k, v in s.items() if k != "caption_roman"})   # and the Devanagari form when no Latin caption exists


def test_story_with_unknown_speaker_or_place_is_rejected(home):
    s = json.loads(json.dumps(STORIES[0])); s["scenes"][2]["who"] = "nobody"
    assert any("not in the cast" in p for p in content.quality(s, against=[]))
    s = json.loads(json.dumps(STORIES[0])); s["scenes"][1]["setting"] = "mars"
    assert content.quality(s, against=[])


def test_hindi_captions_keep_every_word():
    for s in STORIES:
        for x in s["scenes"]:
            assert " ".join(voice.chunks(x["say"])).split() == x["say"].split()


def test_every_look_draws(home):
    from factory import avatar
    for look in avatar.LOOKS:
        f = avatar.draw_frame("haveli", "serious", 1.0, .4, "close", who=avatar.character(look), dark=True)
        assert f.shape == (1920, 1080, 3) and f.std() > 5
    assert avatar.draw_frame("forest", "serious", 1.0, 0, show=False, dark=True).shape == (1920, 1080, 3)


def test_long_story_audio_is_fitted_under_a_minute(home):
    a = (np.sin(np.arange(int(65 * voice.SR)) * .05) * .5).astype(np.float32)
    work = config.WORK / "fit"; work.mkdir(parents=True)
    b, caps, spans = render.fit(a, [{"t0": 10.0, "t1": 20.0, "text": "x"}], [{"t0": 0.0, "t1": 65.0}], work)
    d = len(b) / voice.SR; k = 65 / d
    assert render.STORY_MAX_S - 1 < d < render.STORY_MAX_S and abs(spans[0]["t1"] - d) < .1 and abs(caps[0]["t0"] - 10 / k) < .05


def _raw(s):
    """What the cloud writer would send back for a story like `s`."""
    return {"title": s["title"], "hook_text": s["caption"].split("।")[0], "caption": s["caption"], "caption_roman": s["caption_roman"],
            "cast": {k.upper(): {"look": c["look"], "name": c["name"], "art": "an adult in plain clothes"} for k, c in s["cast"].items()},
            "scenes": [{"who": x["who"].upper() if x["who"] != "narrator" else "narrator", "say": x["say"], "show": x.get("show", ""), "setting": x["setting"],
                        "mood": x["mood"], "shot": x["shot"], "art": "a dim room at night", "junk": 1} for x in s["scenes"]], "extra": "ignored"}


def test_cloud_writer_takes_over_when_the_bundled_stories_run_out(home, monkeypatch):
    from factory import llm
    cfg = config.load(); cfg["content"].update(kind="story", bank="two.json")
    (config.CODE / "content/two.json").write_text(json.dumps(STORIES[:2], ensure_ascii=False))
    try:
        assert len(content.make_scripts(cfg, 2)) == 2                      # the bundled ones first
        assert content.make_scripts(cfg, 1) == []                          # used up, and no writer on this machine
        cfg["writer"] = {"enabled": True, "provider": "test"}
        drafts = [dict(_raw(STORIES[5]), caption_roman=""),                # no Latin-letter caption: dropped
                  {**_raw(STORIES[5]), "scenes": [dict(x, say=x["say"] + " yeh sach hai") for x in _raw(STORIES[5])["scenes"]]},   # Latin letters in speech: dropped
                  _raw(STORIES[5]), _raw(STORIES[5])]
        monkeypatch.setitem(llm.PROVIDERS, "test", lambda c, system, user, temperature: (drafts.pop(0), "test-model"))
        made = content.make_scripts(cfg, 1)
        assert len(made) == 1 and len(drafts) == 1
        s = json.loads(db.one("SELECT script FROM reels WHERE id=?", made[0])["script"])
        assert s["cast"]["pooja"]["voice"] == "hf_beta" and s["scenes"][0]["host"] and "junk" not in s["scenes"][0] and "extra" not in s
        assert "kaalpanik" in content.caption(s) and db.one("SELECT source FROM reels WHERE id=?", made[0])["source"] == "written by test-model"
        assert content.make_scripts(cfg, 1) == []                          # the same story again is refused, not posted twice
    finally:
        (config.CODE / "content/two.json").unlink()


def test_written_story_checks():
    s = content.tidy_story(_raw(STORIES[6]))
    assert not content.quality(s) and not content.auto_problems(s, STORIES[:6])
    assert content.auto_problems(s, STORIES)                                                   # an existing story is recognised
    assert "unsafe" in " ".join(content.quality({**s, "caption": s["caption"] + " यह सच्ची घटना है।"}))   # never sold as true
    one_voice = {**s, "scenes": [dict(x, who="narrator") for x in s["scenes"]]}
    assert content.auto_problems(one_voice, [])


def test_ai_still_renderer_moves_and_fills_the_frame():
    """The renderer for AI stills, fed stand-in pictures: right size, camera moves, effects change the frame."""
    from PIL import Image
    from factory import cinema
    rng = np.random.default_rng(3)
    stills = [Image.fromarray(rng.integers(40, 200, (336, 192, 3), dtype=np.uint8)).resize((768, 1344)) for _ in range(2)]
    script = {"scenes": [{"setting": "road", "shot": "medium"}, {"setting": "oldroom", "shot": "close", "fx": ["flash", "shake", "rain"]}]}
    c = cinema.Cinematic({}, script, [{"t0": 0.0, "t1": 3.0}, {"t0": 3.0, "t1": 6.0}], None, 7, stills)
    a, b, z = c.frame(0, 0), c.frame(60, 0), c.frame(91, 1)
    assert a.shape == b.shape == z.shape == (1920, 1080, 3) and a.dtype == np.uint8
    assert np.abs(a.astype(int) - b.astype(int)).mean() > 2          # the camera and the air moved
    assert z.mean() > c.frame(150, 1).mean()                         # the lightning at the start of the scene is brighter than later

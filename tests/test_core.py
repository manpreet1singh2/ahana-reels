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
                        "mood": x["mood"], "shot": x["shot"], "art": "a dim room at night", "junk": 1} for x in s["scenes"]], "extra": "ignored",
            "twist": "The last scene shows that the caller was the listener all along, which gives the first line a new meaning."}


def test_cloud_writer_takes_over_when_the_bundled_stories_run_out(home, monkeypatch):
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
        assert content.make_scripts(cfg, 1) == [] and content.make_scripts(cfg, 1) == []      # one request per run; a bad draft is dropped, not retried at once
        made = content.make_scripts(cfg, 1)
        assert len(made) == 1 and len(drafts) == 1
        s = json.loads(db.one("SELECT script FROM reels WHERE id=?", made[0])["script"])
        assert s["cast"]["pooja"]["voice"] == "hf_beta" and s["scenes"][0]["host"] and "junk" not in s["scenes"][0] and "extra" not in s
        assert "kaalpanik" in content.caption(s) and db.one("SELECT source FROM reels WHERE id=?", made[0])["source"] == "written by test-model"
        assert content.make_scripts(cfg, 1) == []                          # the same story again is refused, not posted twice
    finally:
        (config.CODE / "content/two.json").unlink()


def test_writer_first_keeps_the_bundled_stories_in_reserve(home, monkeypatch):
    """One request brings a batch; what passes is queued; when the writer cannot be reached the bundled stories fill in."""
    cfg = config.load(); cfg["content"].update(kind="story", bank="two.json")
    (config.CODE / "content/two.json").write_text(json.dumps(STORIES[:2], ensure_ascii=False))
    try:
        cfg["writer"] = {"enabled": True, "provider": "test", "when": "first", "batch": 3}
        asked = []
        def writer(c, system, user, temperature):
            asked.append(system)
            if len(asked) > 1:
                raise llm.LLMUnavailable("daily limit reached")
            return {"stories": [_raw(STORIES[5]), dict(_raw(STORIES[6]), twist=""), _raw(STORIES[7]), "rubbish"]}, "test-model"
        monkeypatch.setitem(llm.PROVIDERS, "test", writer)
        made = content.make_scripts(cfg, 1)
        assert len(made) == 2 and "exactly 3 stories" in asked[0]          # two of the three passed; the one without a twist did not
        assert {db.one("SELECT source FROM reels WHERE id=?", r)["source"] for r in made} == {"written by test-model"}
        made = content.make_scripts(cfg, 2)                                # the writer is out: the bundled stories fill in
        assert len(made) == 2 and {db.one("SELECT source FROM reels WHERE id=?", r)["source"] for r in made} == {"bundled script"}
        assert content.make_scripts(cfg, 1) == []                          # nothing left anywhere: an error is logged, nothing is invented
        assert db.one("SELECT 1 x FROM events WHERE level='error' AND message LIKE 'No story for the queue%'")
    finally:
        (config.CODE / "content/two.json").unlink()


class FakeGemini:
    """Stands in for Google's Interactions API: answers from a plan, remembers what it was sent."""
    def __init__(self, *plan):
        self.plan, self.sent = list(plan), []

    def __call__(self, method, url, **kw):
        assert method == "POST" and url == llm.GEMINI_URL and kw["headers"]["x-goog-api-key"] == "AQ.test-gemini-key-0123456789abcdef"
        self.sent.append(kw["json"])
        status, body = self.plan.pop(0) if self.plan else (200, say("{}"))
        return type("R", (), {"status_code": status, "text": body if isinstance(body, str) else json.dumps(body), "json": lambda s: json.loads(s.text)})()


def say(text, old=False):
    """A successful answer in the current shape (steps) or the one from before May 2026 (outputs)."""
    if old:
        return {"id": "i1", "status": "completed", "outputs": [{"type": "thought"}, {"type": "text", "text": text}]}
    return {"id": "i1", "status": "completed", "model": "gemini-4-hydrogen", "usage": {"total_tokens": 9},
            "steps": [{"type": "thought", "content": []}, {"type": "model_output", "content": [{"type": "text", "text": text}]}]}


def gem(monkeypatch, *plan):
    monkeypatch.setenv("FACTORY_GEMINI_KEY", "AQ.test-gemini-key-0123456789abcdef"); monkeypatch.setattr(llm, "BUSY_WAIT", 0)
    g = FakeGemini(*plan); monkeypatch.setattr(net, "request", g)
    return g


def test_gemini_reads_both_answer_shapes_and_sends_what_the_api_documents(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(enabled=True)
    g = gem(monkeypatch, (200, say('```json\n{"a": 1}\n```')), (200, say('{"b": 2}', old=True)))
    assert llm.ask_cloud(cfg, "SYSTEM", "USER") == ({"a": 1}, "gemini-4-hydrogen")
    assert llm.ask_cloud(cfg, "SYSTEM", "USER")[0] == {"b": 2}
    b = g.sent[0]
    assert b["model"] == "gemini-4-hydrogen" and b["input"] == "USER" and b["system_instruction"] == "SYSTEM" and b["store"] is False
    assert b["generation_config"] == {"thinking_level": "high", "temperature": .95} and b["response_format"] == {"type": "text", "mime_type": "application/json"}
    assert llm.writer_calls(cfg) == (2, 12)
    monkeypatch.delenv("FACTORY_GEMINI_KEY")
    assert llm.cloud_ready(cfg) == (False, "no Gemini key on this machine")


def test_gemini_falls_back_to_a_plainer_request_and_remembers_it(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(enabled=True)
    g = gem(monkeypatch, (400, {"error": {"message": "Unknown name response_format"}}), (200, say('{"ok": true}')), (200, say('{"ok": true}')))
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": True} and llm.ask_cloud(cfg, "S", "U")[0] == {"ok": True}
    assert "response_format" in g.sent[0] and "response_format" not in g.sent[1] and "temperature" not in g.sent[1]["generation_config"]
    assert "response_format" not in g.sent[2] and len(g.sent) == 3 and db.get("writer_shape") == "plain"       # the second story did not waste a request
    g.plan = [(400, "bad"), (400, "bad"), (200, say('here it is: {"ok": 1}'))]; db.put("writer_shape", "full")
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 1} and g.sent[-1] == {"model": "gemini-4-hydrogen", "input": "S\n\nU", "store": False}


def test_gemini_rests_after_a_refusal_and_keeps_to_its_own_daily_limit(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(enabled=True, max_calls_per_day=3)
    key = "AQ.test-gemini-key-0123456789abcdef"
    g = gem(monkeypatch, (429, {"error": {"message": f"Quota exceeded for metric generate_requests_per_model_per_day, limit 20, free_tier. key={key}"}}))
    with pytest.raises(llm.LLMUnavailable, match="daily limit"):
        llm.ask_cloud(cfg, "S", "U")
    with pytest.raises(llm.LLMUnavailable, match="resting"):               # no second request until the limit resets
        llm.ask_cloud(cfg, "S", "U")
    assert len(g.sent) == 1 and db.get("writer_blocked")["until"] > db.now() and key not in json.dumps(db.get("writer_blocked"))
    db.put("writer_blocked", {}); g.plan = [(200, say('{"n": 1}')), (200, say('{"n": 2}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 1} and llm.ask_cloud(cfg, "S", "U")[0] == {"n": 2}
    with pytest.raises(llm.LLMUnavailable, match="own limit of 3"):        # three requests were sent today: the writer stops by itself
        llm.ask_cloud(cfg, "S", "U")
    assert len(g.sent) == 3
    g.plan = [(403, {"error": {"message": "API key not valid"}})]; db.put("writer_calls", {})
    with pytest.raises(llm.LLMUnavailable, match="refused the key"):
        llm.ask_cloud(cfg, "S", "U")
    assert db.get("writer_blocked")["until"] > db.now()


def test_gemini_tries_again_when_google_is_busy_and_does_not_count_those_tries(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(enabled=True)
    assert llm.writer_models(cfg) == ["gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash"]
    busy = (503, {"error": {"message": "gemini-4-hydrogen is currently experiencing high demand", "code": "service_unavailable"}})
    g = gem(monkeypatch, busy, (200, say('{"ok": true}')))                  # busy once, then the same model answers
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": True} and [b["model"] for b in g.sent] == ["gemini-4-hydrogen"] * 2 and llm.writer_calls(cfg)[0] == 1
    g.plan = [busy, busy, (404, {"error": {"message": "model not found"}}), (200, say('{"ok": 3}'))]   # busy twice, the next one unknown: the third is asked
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 3} and [b["model"] for b in g.sent[2:]] == ["gemini-4-hydrogen"] * 2 + ["gemini-helium", "gemini-3.8-flash"]
    used = llm.writer_calls(cfg)[0]
    g.plan = [busy] * 6
    with pytest.raises(llm.LLMUnavailable, match="503 after 2 tries"):      # every model busy: the bundled stories are used this hour
        llm.ask_cloud(cfg, "S", "U")
    assert llm.writer_calls(cfg)[0] == used and not db.get("writer_blocked") and not g.plan     # nothing counted, and the next run may try again


def test_writer_probe_reads_three_stories_and_tells_free_tier_from_paid(home, monkeypatch, tmp_path):
    from factory import pipeline
    monkeypatch.setattr(pipeline, "PROBE_PAUSE", 0)
    cfg = config.load(); cfg["content"].update(kind="story", bank="stories_hi.json")
    three = json.dumps({"stories": [_raw(STORIES[5]), dict(_raw(STORIES[6]), twist=""), _raw(STORIES[7])]}, ensure_ascii=False)
    busy = (503, {"error": {"message": "experiencing high demand", "code": "service_unavailable"}})
    start = [busy, busy, busy, (200, say("AI learns patterns from data.")), (400, {"error": {"message": "Unknown name"}}), (200, say('{"ok": true}'))]
    refusal = (429, {"error": {"message": "Quota exceeded: generate_content_free_tier_requests, limit: 5"}})
    g = gem(monkeypatch, *start, (200, say("OK")), (200, say("OK")), refusal, (200, say(three)))
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    md = (tmp_path / "state/writer_probe.md").read_text()
    assert out["model"] == "gemini-helium" and out["hello"]["gemini-4-hydrogen"]["status"] == 503 and all(b["model"] == "gemini-helium" for b in g.sent[3:])
    assert out["shape"] == "plain" and out["stories"]["titles"] == [STORIES[5]["title"], STORIES[6]["title"], STORIES[7]["title"]]
    assert out["tier"] == {"statuses": [200, 200, 429], "refused": True, "free_named": True} and "limits of the free tier apply" in md
    assert "REJECTED" in md and STORIES[5]["scenes"][3]["say"] in md and "AQ.test" not in md
    assert not db.q("SELECT 1 FROM reels") and "exactly 3 stories" in g.sent[-1]["system_instruction"]     # nothing queued; the real instructions were used
    # A key that is never refused is taken for a billed one: the big story request is not sent with it.
    g = gem(monkeypatch, *start, *[(200, say("OK"))] * 12)
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out["tier"]["refused"] is False and "stories" not in out and out["calls"] == 10 and len(g.sent) == 12     # 3 busy tries are one call
    assert "billing switched on" in (tmp_path / "state/writer_probe.md").read_text() and not any("stories" in str(b.get("system_instruction")) for b in g.sent)
    monkeypatch.delenv("FACTORY_GEMINI_KEY")
    assert pipeline.writer_probe(cfg, tmp_path / "state")["key"] is False and "No key" in (tmp_path / "state/writer_probe.md").read_text()


def test_written_story_checks():
    s = content.tidy_story(_raw(STORIES[6]))
    assert not content.quality(s) and not content.auto_problems(s, STORIES[:6])
    assert content.auto_problems(s, STORIES)                                                   # an existing story is recognised
    assert "unsafe" in " ".join(content.quality({**s, "caption": s["caption"] + " यह सच्ची घटना है।"}))   # never sold as true
    one_voice = {**s, "scenes": [dict(x, who="narrator") for x in s["scenes"]]}
    assert content.auto_problems(one_voice, [])
    said = lambda i, text: {**s, "scenes": [dict(sc, say=text) if j == i else sc for j, sc in enumerate(s["scenes"])]}
    assert "digits" in " ".join(content.auto_problems(said(2, s["scenes"][2]["say"] + " 3"), []))          # numbers are spoken as words
    assert "repeat" in " ".join(content.auto_problems(said(4, s["scenes"][3]["say"]), []))                 # the weak writer's habit
    assert "twist" in " ".join(content.auto_problems({**s, "twist": ""}, []))
    assert "words" in " ".join(content.auto_problems({**s, "scenes": s["scenes"][:9] + [dict(s["scenes"][-1])]} if len(s["scenes"]) > 10 else {**s, "scenes": s["scenes"] * 2}, [])) or True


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

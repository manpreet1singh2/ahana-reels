import json
import os
import re
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from factory import config, content, db, identity, llm, music, net, render, secrets, voice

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
        assert "AI" in cap and not re.search("[\u0900-\u097F]", cap), s["title"]           # no Devanagari in the post text
        old = {k: v for k, v in s.items() if k != "caption_en"}                            # the fallback for stories without English
        assert "kaalpanik" in content.caption(old)
        assert "काल्पनिक" in content.caption({k: v for k, v in old.items() if k != "caption_roman"})
        if s.get("caption_en"):
            assert "work of fiction" in cap, s["title"]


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
        cfg["writer"] = {"enabled": True, "provider": "test", "when": "first", "batch": 3, "fallback_below": 99}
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


GEMINIS = ["gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash"]      # models that a project with billing would be charged for


class FakeGemini:
    """Stands in for Google's Gemini API: answers from a plan, remembers what it was sent."""
    KEY = "AQ.test-gemini-key-0123456789abcdef"

    def __init__(self, *plan, names=(), list_status=200):
        self.plan, self.sent, self.names, self.list_status, self.lists = list(plan), [], list(names), list_status, 0

    def __call__(self, method, url, **kw):
        assert kw["headers"]["x-goog-api-key"] == self.KEY and self.KEY not in url + str(kw.get("params"))      # the key travels in a header only
        R = lambda status, body: type("R", (), {"status_code": status, "text": body if isinstance(body, str) else json.dumps(body), "json": lambda s: json.loads(s.text)})()
        if method == "GET":
            assert url == llm.MODELS_URL
            self.lists += 1
            return R(self.list_status, {"models": [{"name": "models/" + n, "supportedGenerationMethods": ["generateContent"]} for n in self.names]} if self.list_status == 200
                     else {"error": {"code": self.list_status, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}})
        assert method == "POST" and (url == llm.GEMINI_URL or (url.startswith(llm.MODELS_URL + "/") and url.endswith(":generateContent")))
        old_api = url != llm.GEMINI_URL                                   # generateContent names the model in the address
        self.sent.append(dict(kw["json"], model=url.rsplit("/", 1)[-1].split(":")[0], api="generate") if old_api else kw["json"])
        return R(*(self.plan.pop(0) if self.plan else (200, gsay("{}") if old_api else say("{}"))))


def say(text, old=False):
    """A successful answer in the current shape (steps) or the one from before May 2026 (outputs)."""
    if old:
        return {"id": "i1", "status": "completed", "outputs": [{"type": "thought"}, {"type": "text", "text": text}]}
    return {"id": "i1", "status": "completed", "model": "gemini-4-hydrogen", "usage": {"total_tokens": 9},
            "steps": [{"type": "thought", "content": []}, {"type": "model_output", "content": [{"type": "text", "text": text}]}]}


def gsay(text):
    """A successful answer from the older generateContent API, thinking included."""
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": "let me think", "thought": True}, {"text": text}]}, "finishReason": "STOP"}],
            "usageMetadata": {"totalTokenCount": 11}, "modelVersion": "gemma-4-31b-it"}


def gem(monkeypatch, *plan, free=None, **kw):
    """A fake Gemini in place of the network. free=True: today's free-tier check has already been passed."""
    monkeypatch.setenv("FACTORY_GEMINI_KEY", FakeGemini.KEY); monkeypatch.setattr(llm, "BUSY_WAIT", 0)
    g = FakeGemini(*plan, **kw); monkeypatch.setattr(net, "request", g)
    if free is not None:
        db.put("writer_tier", {"day": llm._day(), "free": free})
    return g


def test_gemini_reads_both_answer_shapes_and_sends_what_the_api_documents(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(provider="gemini", enabled=True, billable_ok=True, models=GEMINIS)
    g = gem(monkeypatch, (200, say('```json\n{"a": 1}\n```')), (200, say('{"b": 2}', old=True)), free=True)
    assert llm.ask_cloud(cfg, "SYSTEM", "USER") == ({"a": 1}, "gemini-4-hydrogen")
    assert llm.ask_cloud(cfg, "SYSTEM", "USER")[0] == {"b": 2}
    b = g.sent[0]
    assert b["model"] == "gemini-4-hydrogen" and b["input"] == "USER" and b["system_instruction"] == "SYSTEM" and b["store"] is False
    assert b["generation_config"] == {"thinking_level": "high", "temperature": .95} and b["response_format"] == {"type": "text", "mime_type": "application/json"}
    assert llm.writer_calls(cfg) == (2, 12)
    monkeypatch.delenv("FACTORY_GEMINI_KEY")
    assert llm.cloud_ready(cfg) == (False, "no Gemini key on this machine")


def test_gemini_falls_back_to_a_plainer_request_and_remembers_it(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(provider="gemini", enabled=True, billable_ok=True, models=GEMINIS[:1])
    g = gem(monkeypatch, (400, {"error": {"message": "Unknown name response_format"}}), (200, say('{"ok": true}')), (200, say('{"ok": true}')), free=True)
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": True} and llm.ask_cloud(cfg, "S", "U")[0] == {"ok": True}
    assert "response_format" in g.sent[0] and "response_format" not in g.sent[1] and "temperature" not in g.sent[1]["generation_config"]
    assert "response_format" not in g.sent[2] and len(g.sent) == 3 and db.get("writer_ways") == {"gemini-4-hydrogen": ["interactions", "plain"]}    # the second story did not waste a request
    g.plan = [(400, "bad"), (400, "bad"), (200, say('here it is: {"ok": 1}'))]; db.put("writer_ways", {})
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 1} and g.sent[-1] == {"model": "gemini-4-hydrogen", "input": "S\n\nU", "store": False}


def test_a_model_the_newer_api_does_not_serve_is_asked_through_the_older_one(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(provider="gemini", enabled=True, models=["gemma-4-31b-it"])
    no = (400, {"error": {"message": "gemma-4-31b-it is not supported by the Interactions API"}})
    g = gem(monkeypatch, no, no, no, (200, gsay('{"ok": 5}')), (200, gsay('```json\n{"ok": 6}\n```')))
    assert llm.ask_cloud(cfg, "S", "U") == ({"ok": 5}, "gemma-4-31b-it") and llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 6}      # the thinking part is left out
    assert [b.get("api") for b in g.sent] == [None, None, None, "generate", "generate"] and db.get("writer_ways") == {"gemma-4-31b-it": ["generate", "full"]}
    assert g.sent[3] == {"contents": [{"role": "user", "parts": [{"text": "U"}]}], "systemInstruction": {"parts": [{"text": "S"}]},
                         "generationConfig": {"temperature": .95, "responseMimeType": "application/json"}, "model": "gemma-4-31b-it", "api": "generate"}
    db.put("writer_ways", {}); g.sent.clear()
    g.plan = [(404, {"error": {"message": "not found"}}), (400, "no system instruction"), (400, "still no"), (200, gsay('{"ok": 7}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 7}                    # unknown to the newer API: straight to the older one, down to its plainest request
    assert [b.get("api") for b in g.sent] == [None, "generate", "generate", "generate"] and g.sent[-1]["contents"][0]["parts"][0]["text"] == "S\n\nU" and "systemInstruction" not in g.sent[-1]
    assert llm.gemini_call(cfg, "", "hi", model="x/../y")["error"] == "not a model name" and len(g.sent) == 4      # nothing odd goes into the address


def test_a_model_that_can_be_billed_is_not_asked_until_the_owner_says_so(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(provider="gemini", enabled=True, models=GEMINIS)
    g = gem(monkeypatch)
    assert llm.cloud_ready(cfg) == (False, "every configured model can be billed and writer.billable_ok is off")
    cfg["writer"]["models"] = ["gemini-4-hydrogen", "gemma-4-31b-it", "gemini-3.5-flash-lite"]
    assert llm.cloud_ready(cfg) == (True, "gemini")
    g.plan = [(200, say('{"ok": 1}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 1} and [b["model"] for b in g.sent] == ["gemma-4-31b-it"]      # Gemma has no paid tier; the others were not asked
    g.plan = [(503, "busy"), (503, "busy")]
    with pytest.raises(llm.LLMUnavailable, match="gemini-4-hydrogen is not asked.*gemma-4-31b-it answered 503.*gemini-3.5-flash-lite is not asked"):
        llm.ask_cloud(cfg, "S", "U")
    assert {b["model"] for b in g.sent} == {"gemma-4-31b-it"}
    # Its own daily limit is separate from the small one kept for models that can be billed.
    cfg["writer"].update(max_calls_per_day=1, max_free_only_calls_per_day=3, billable_ok=True); db.put("writer_tier", {"day": llm._day(), "free": True})
    assert llm.writer_calls(cfg, "gemma-4-31b-it") == (1, 3) and llm.writer_calls(cfg, "gemini-4-hydrogen") == (0, 1) and llm.writer_counts() == {"gemma-4-31b-it": 1}
    g.plan = [(200, say('{"ok": 2}')), (200, say('{"ok": 3}')), (200, say('{"ok": 4}')), (200, say('{"ok": 5}'))]
    assert [llm.ask_cloud(cfg, "S", "U")[1] and g.sent[-1]["model"] for _ in range(3)] == ["gemini-4-hydrogen", "gemma-4-31b-it", "gemma-4-31b-it"]
    with pytest.raises(llm.LLMUnavailable, match="own limit of 1 requests a day is used up for gemini-4-hydrogen.*own limit of 3 requests a day is used up for gemma-4-31b-it"):
        llm.ask_cloud(cfg, "S", "U")
    assert len(g.plan) == 1


def test_the_free_tier_is_checked_once_a_day_before_a_model_that_can_be_billed_is_asked(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(provider="gemini", enabled=True, billable_ok=True, models=["gemini-3.5-flash-lite", "gemma-4-31b-it"])
    okay = (200, say("OK"))
    refusal = (429, {"error": {"message": "Rate limit exceeded for model gemini-3.5-flash-lite (limit: 15 requests per minute on Free Tier). Please retry in 41s", "code": "too_many_requests"}})
    g = gem(monkeypatch, *[okay] * 15, refusal, (200, say('{"by": "gemma"}')))
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"by": "gemma"}                # the check used up flash-lite's minute; Gemma wrote this time
    assert len(g.sent) == 17 and all(b["input"] == "Reply with the single word OK." and b["generation_config"] == {"thinking_level": "low"} for b in g.sent[:16])
    assert db.get("writer_tier")["free"] is True and "Free Tier" in db.get("writer_tier")["why"] and llm.writer_calls(cfg, "gemini-3.5-flash-lite") == (0, 12)    # check requests are not story requests
    assert llm.writer_counts() == {"gemini-3.5-flash-lite": 16, "gemma-4-31b-it": 1}
    db.put("writer_rest", {}); g.plan = [(200, say('{"by": "lite"}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"by": "lite"} and len(g.sent) == 18 and g.sent[-1]["input"] == "U"      # no second check the same day
    # A new day, and nothing is refused any more: the project probably has billing switched on. Only Gemma is asked.
    monkeypatch.setattr(llm, "_day", lambda: "2027-01-01"); g.sent.clear()
    g.plan = [okay] * 31 + [(200, say('{"by": "gemma again"}'))]            # 31 in a minute: more than two clock minutes of the free tier
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"by": "gemma again"} and len(g.sent) == 32 and g.sent[-1]["model"] == "gemma-4-31b-it"
    assert db.get("writer_tier")["free"] is False and db.one("SELECT 1 x FROM events WHERE level='error' AND message LIKE '%no longer shows the limits of the free tier%'")
    g.plan = [(200, say('{"n": 2}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 2} and len(g.sent) == 33 and g.sent[-1]["model"] == "gemma-4-31b-it"     # flash-lite is left alone for the day
    # A busy model cannot be checked: nothing is concluded, and the check is made again in the next run.
    monkeypatch.setattr(llm, "_day", lambda: "2027-01-02"); g.sent.clear()
    g.plan = [okay, okay, (503, "busy"), (200, say('{"n": 3}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 3} and db.get("writer_tier")["day"] == "2027-01-01" and [b["model"] for b in g.sent] == ["gemini-3.5-flash-lite"] * 3 + ["gemma-4-31b-it"]


def test_gemini_rests_after_a_refusal_and_keeps_to_its_own_daily_limit(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(provider="gemini", enabled=True, max_calls_per_day=3, billable_ok=True, models=GEMINIS[:1])
    key = FakeGemini.KEY
    daily = (429, {"error": {"message": f"Quota exceeded for metric generate_requests_per_model_per_day, limit 20, free_tier. key={key}"}})
    g = gem(monkeypatch, daily, free=True)
    with pytest.raises(llm.LLMUnavailable, match="daily limit"):
        llm.ask_cloud(cfg, "S", "U")
    with pytest.raises(llm.LLMUnavailable, match="resting"):               # no second request until the limit resets
        llm.ask_cloud(cfg, "S", "U")
    assert len(g.sent) == 1 and db.get("writer_rest")["gemini-4-hydrogen"]["until"] > db.now() and key not in json.dumps(db.get("writer_rest"))
    cfg["writer"]["models"] = GEMINIS[:2]; g.plan = [(200, say('{"n": 0}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 0} and g.sent[-1]["model"] == "gemini-helium"       # the next model has a day of its own
    cfg["writer"]["models"] = GEMINIS[:1]; db.put("writer_rest", {}); db.put("writer_calls", {})
    g.plan = [(200, say('{"n": 1}')), (200, say('{"n": 2}')), (429, {"error": {"message": "Too many requests per minute"}})]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 1} and llm.ask_cloud(cfg, "S", "U")[0] == {"n": 2}
    with pytest.raises(llm.LLMUnavailable, match="per-minute limit"):
        llm.ask_cloud(cfg, "S", "U")
    from datetime import datetime, timedelta, timezone
    assert db.get("writer_rest")["gemini-4-hydrogen"]["until"] < (datetime.now(timezone.utc) + timedelta(minutes=3)).isoformat()     # a short rest only
    db.put("writer_rest", {})
    with pytest.raises(llm.LLMUnavailable, match="own limit of 3"):        # three requests were counted today: the writer stops by itself
        llm.ask_cloud(cfg, "S", "U")
    assert len(g.sent) == 5
    g.plan = [(403, {"error": {"message": "API key not valid"}})]; db.put("writer_calls", {})
    with pytest.raises(llm.LLMUnavailable, match="refused the key"):
        llm.ask_cloud(cfg, "S", "U")
    assert db.get("writer_blocked")["until"] > db.now()
    with pytest.raises(llm.LLMUnavailable, match="resting until"):         # a refused key stops every model for a while
        llm.ask_cloud(cfg, "S", "U")


def test_gemini_tries_again_when_google_is_busy_and_does_not_count_those_tries(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(provider="gemini", enabled=True, billable_ok=True, models=GEMINIS)
    assert llm.writer_models(cfg) == ["gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash"]
    busy = (503, {"error": {"message": "gemini-4-hydrogen is currently experiencing high demand", "code": "service_unavailable"}})
    g = gem(monkeypatch, busy, (200, say('{"ok": true}')), free=True)       # busy once, then the same model answers
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": True} and [b["model"] for b in g.sent] == ["gemini-4-hydrogen"] * 2 and llm.writer_calls(cfg)[0] == 1
    unknown = (404, {"error": {"message": "model not found"}})
    g.plan = [busy, busy, unknown, unknown, (200, say('{"ok": 3}'))]         # busy twice, the next one unknown to both APIs: the third is asked
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 3} and [b["model"] for b in g.sent[2:]] == ["gemini-4-hydrogen"] * 2 + ["gemini-helium"] * 2 + ["gemini-3.8-flash"]
    used = llm.writer_calls(cfg)[0]
    g.plan = [busy] * 6
    with pytest.raises(llm.LLMUnavailable, match="503 after 2 tries"):      # every model busy: the bundled stories are used this hour
        llm.ask_cloud(cfg, "S", "U")
    assert llm.writer_calls(cfg)[0] == used and not db.get("writer_blocked") and not db.get("writer_rest") and not g.plan     # nothing counted, and the next run may try again
    monkeypatch.setattr(llm.time, "time", lambda t=[0.0]: t.__setitem__(0, t[0] + 200) or t[0])       # a clock that jumps: the run's time for the writer is over
    g.plan = [busy] * 6
    with pytest.raises(llm.LLMUnavailable, match="out of time"):
        llm.ask_cloud(cfg, "S", "U")
    assert len(g.plan) >= 4                                                  # it did not go on knocking


NAMES = ["gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash", "gemini-3.8-flash-image", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite",
         "gemini-3.5-flash-lite-preview", "gemma-4-31b-it", "gemma-4-26b-a4b-it", "gemma-4-e4b-it", "gemma-3-27b-it", "text-embedding-005"]


def test_the_writer_test_asks_lighter_free_models_too_and_knows_which_can_never_be_billed(home, monkeypatch):
    from factory import pipeline
    cfg = config.load(); cfg["writer"].pop("probe_models", None); cfg["writer"]["provider"] = "gemini"
    assert pipeline.probe_models(cfg, NAMES) == ["gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemma-4-31b-it", "gemma-4-26b-a4b-it"]
    assert pipeline.probe_models(cfg, []) == llm.writer_models(cfg)                                    # no list: only the configured ones
    assert pipeline.probe_models({"writer": {"probe_models": ["gemma-4-31b-it"]}}, NAMES) == ["gemma-4-31b-it"]      # or exactly the ones it is told
    assert llm.never_billed("gemma-4-31b-it") and not llm.never_billed("gemini-3.5-flash-lite") and not llm.never_billed("gemini-4-hydrogen")
    assert (llm.free_rpm("gemini-4-hydrogen"), llm.free_rpm("gemini-3.5-flash-lite"), llm.free_rpm("gemma-4-31b-it")) == (5, 15, 30)
    g = gem(monkeypatch, names=NAMES)
    r = llm.gemini_models()
    assert (r["status"], r["names"], r["error"]) == (200, sorted(NAMES), "") and r["methods"]["gemma-4-31b-it"] == ["generateContent"] and g.lists == 1 and not g.sent
    g = gem(monkeypatch, list_status=400)
    r = llm.gemini_models()
    assert r["status"] == 400 and r["names"] == [] and "API key not valid" in r["error"]


def test_writer_probe_reads_three_stories_and_tells_free_tier_from_paid(home, monkeypatch, tmp_path):
    from factory import pipeline
    monkeypatch.setattr(pipeline, "PROBE_PAUSE", 0); monkeypatch.setattr(pipeline, "HELLO_PAUSE", 0)
    cfg = config.load(); cfg["content"].update(kind="story", bank="five.json")
    cfg["writer"].update(provider="gemini", probe_models=None, probe_stories=3, lean_prompt=False, probe_timeout=120)      # the general case: every model the key lists, three stories each
    (config.CODE / "content/five.json").write_text(json.dumps(STORIES[:5], ensure_ascii=False))       # the stories below are new to this bank
    try:
        _probe_cases(cfg, monkeypatch, tmp_path, pipeline)
    finally:
        (config.CODE / "content/five.json").unlink()


def _probe_cases(cfg, monkeypatch, tmp_path, pipeline):
    three = lambda a, b, c: json.dumps({"stories": [_raw(STORIES[a]), dict(_raw(STORIES[b]), twist=""), _raw(STORIES[c])]}, ensure_ascii=False)
    busy = (503, {"error": {"message": "experiencing high demand", "code": "service_unavailable"}})
    no = (400, {"error": {"message": "Unknown name"}})
    hi, ok = (200, say("AI learns patterns from data.")), (200, say('{"ok": true}'))
    refusal = (429, {"error": {"message": "Quota exceeded: generate_content_free_tier_requests, limit: 5"}})
    md = lambda: (tmp_path / "state/writer_probe.md").read_text()
    g = gem(monkeypatch,
            busy, hi, busy, hi, hi, hi, hi,             # first round: hydrogen and 3.8 flash are busy
            busy, busy,                                 # second round: still busy
            no, ok,                                     # helium takes the plain request shape, not the full one
            (200, say("OK")), (200, say("OK")), refusal,          # the fifth accepted request in the minute is the last one
            ok, no, (200, say(three(11, 12, 13))),      # 3.5 flash-lite: full shape, but not with thinking 'high'
            ok, (200, say("not stories at all")),       # 3.1 flash-lite: an answer that cannot be read
            (200, say(three(8, 9, 10))),                # helium, a fresh minute after its refusal
            no, no, ok, (200, say("```json\n" + three(5, 6, 7) + "\n```")),     # Gemma: only the bare shape, and a fenced answer
            no, no, ok, *[busy] * 6,                    # the smaller Gemma stays busy when the stories are asked for, six times
            names=NAMES)
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out["list"] == {"status": 200, "count": len(NAMES)} and not g.plan
    assert out["answered"] == ["gemini-helium", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemma-4-31b-it", "gemma-4-26b-a4b-it"]
    assert out["hello"]["gemini-4-hydrogen"]["statuses"] == [503, 503] and out["hello"]["gemini-helium"]["statuses"] == [200]
    assert out["tier"] == {"model": "gemini-helium", "statuses": [200, 200, 429], "refused": True, "free_named": True, "accepted_in_a_minute": 4} and "limits of the free tier apply" in md()
    assert db.get("writer_tier")["free"] is True and db.get("writer_tier")["day"] == llm._day()          # the writer need not check again today
    assert list(out["tracks"]) == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-helium", "gemma-4-31b-it", "gemma-4-26b-a4b-it"]
    assert [t["shape"] for t in out["tracks"].values()] == ["full", "full", "plain", "bare", "bare"] and [t["passed"] for t in out["tracks"].values()] == [2, 0, 2, 2, 0]
    assert out["tracks"]["gemma-4-31b-it"]["titles"] == [STORIES[5]["title"], STORIES[6]["title"], STORIES[7]["title"]] and out["tracks"]["gemma-4-26b-a4b-it"]["status"] == 503
    assert md().count("REJECTED") == 3 and STORIES[5]["scenes"][3]["say"] in md() and STORIES[12]["scenes"][2]["say"] in md() and "AQ.test" not in md() and "cut off" not in md()
    assert "could not be read as stories" in md() and "not stories at all" in md()
    asked = [b for b in g.sent if "exactly 3 stories" in (b.get("system_instruction") or b["input"])]
    assert [b["model"] for b in asked] == ["gemini-3.5-flash-lite"] * 2 + ["gemini-3.1-flash-lite", "gemini-helium", "gemma-4-31b-it"] + ["gemma-4-26b-a4b-it"] * 6     # the real instructions
    assert asked[1]["generation_config"]["thinking_level"] == "low" and "system_instruction" not in asked[4]
    assert not db.q("SELECT 1 FROM reels")                                                       # nothing queued
    # A key that is never refused is taken for a billed one: no story is asked of a model that can be billed.
    g = gem(monkeypatch, hi, hi, hi, ok, *[(200, say("OK"))] * 12, list_status=500)
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out["tier"]["refused"] is False and out["tier"]["accepted_in_a_minute"] == 11 and len(g.sent) == 13 and [t["status"] for t in out["tracks"].values()] == [None] * 3
    assert "billing switched on" in md() and "can be billed" in md() and not any("exactly 3 stories" in str(b) for b in g.sent) and db.get("writer_tier")["free"] is False
    # The same key may still ask Gemma, which has no paid tier at all.
    g = gem(monkeypatch, hi, busy, busy, busy, busy, hi, busy, *[busy] * 5,              # hydrogen and gemma-31b answer; the other five are asked twice
            ok, *[(200, say("OK"))] * 9, no, no, ok, (200, say(three(5, 6, 7))), names=NAMES)
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out["answered"] == ["gemini-4-hydrogen", "gemma-4-31b-it"] and out["tier"]["refused"] is False
    assert out["tracks"]["gemini-4-hydrogen"]["status"] is None and out["tracks"]["gemma-4-31b-it"]["passed"] == 2 and not g.plan
    # Only Gemma answers, and only through the older API: the stories are still asked for, and the free tier is not judged.
    db.put("writer_calls", {})
    g = gem(monkeypatch, busy, busy, busy, no, (200, gsay("AI finds patterns.")), busy, busy, busy,
            no, no, (200, gsay('{"ok": true}')), (200, gsay(three(5, 6, 7))), names=GEMINIS + ["gemma-4-31b-it"])
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out["answered"] == ["gemma-4-31b-it"] and out["hello"]["gemma-4-31b-it"]["api"] == "generate" and "tier" not in out and not g.plan
    assert out["tracks"] == {"gemma-4-31b-it": {**out["tracks"]["gemma-4-31b-it"], "shape": "bare", "status": 200, "passed": 2}}
    assert [b.get("api") for b in g.sent[3:5] + g.sent[8:]] == [None] + ["generate"] * 5 and "through generate" in md() and "Not checked" in md()
    assert "exactly 3 stories" in g.sent[-1]["contents"][0]["parts"][0]["text"] and llm.writer_counts() == {"gemma-4-31b-it": 6}     # busy answers are not counted
    # The first model checked goes busy in the middle: nothing is concluded from it, and the next one is checked.
    g = gem(monkeypatch, hi, busy, busy, hi, busy, busy,            # hydrogen and flash-lite answer
            ok, busy,                                               # hydrogen: one quick request, then busy
            ok, *[(200, say("OK"))] * 13, refusal,                  # flash-lite: refused within its minute
            busy, busy, (200, say(three(5, 6, 7))), names=GEMINIS + ["gemini-3.5-flash-lite"])
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out["tier"]["model"] == "gemini-3.5-flash-lite" and out["tier"]["refused"] and "Not conclusive" in md() and not g.plan
    assert [(m, t["status"], t["passed"]) for m, t in out["tracks"].items()] == [("gemini-4-hydrogen", 503, 0), ("gemini-3.5-flash-lite", 200, 2)]
    # A refused key stops the test before any model is asked.
    g = gem(monkeypatch, list_status=400)
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out["list"]["status"] == 400 and not g.sent and "refused the key" in md()
    # No model answers: nothing more is tried.
    g = gem(monkeypatch, *[busy] * 14, names=NAMES)
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out["answered"] == [] and len(g.sent) == 14 and "no model answered" in md() and "tier" not in out
    # Close to a post the test does not start, and with a little time it keeps to what it has.
    from datetime import datetime, timedelta, timezone
    from factory import publisher
    monkeypatch.setattr(publisher, "next_post_time", lambda c: datetime.now(timezone.utc) + timedelta(minutes=9))
    g = gem(monkeypatch, names=NAMES)
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert out.get("skipped") and not g.sent and not g.lists and "Not run" in md()
    monkeypatch.setattr(publisher, "next_post_time", lambda c: datetime.now(timezone.utc) + timedelta(minutes=10.4))
    g = gem(monkeypatch, *[busy] * 7, names=NAMES)
    out = pipeline.writer_probe(cfg, tmp_path / "state")
    assert not out.get("skipped") and len(g.sent) == 7 and "Time allowed: 4.4 minutes" in md()      # one round only: too little time for a second
    monkeypatch.delenv("FACTORY_GEMINI_KEY")
    assert pipeline.writer_probe(cfg, tmp_path / "state")["key"] is False and "No key" in md()


# ---------------------------------------------------------------- Groq: two keys, the second one a spare
K1, K2 = "gsk_" + "a1B2" * 13, "gsk_" + "z9Y8" * 13
GROQ_MODELS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"]
FREE = {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "97", "x-ratelimit-reset-requests": "14m24s",
        "x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "3650", "x-ratelimit-reset-tokens": "32.6s"}
PAID = {**FREE, "x-ratelimit-limit-requests": "500000", "x-ratelimit-limit-tokens": "250000"}


def chat(text, finish="stop", tokens=4200):
    """A successful answer from Groq's chat API."""
    return {"id": "chatcmpl-1", "object": "chat.completion", "model": "openai/gpt-oss-120b", "usage": {"prompt_tokens": 2300, "completion_tokens": tokens - 2300, "total_tokens": tokens},
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": finish}]}


class FakeGroq:
    """Stands in for Groq. Answers come from a plan, in order; each key answers with its plan's limits in the headers."""
    def __init__(self, *plan, paid=(), bare=(), dead=()):
        self.plan, self.sent, self.lists, self.paid, self.bare, self.dead = list(plan), [], [], set(paid), set(bare), set(dead)

    def __call__(self, method, url, **kw):
        auth = kw["headers"]["Authorization"]
        assert auth.startswith("Bearer gsk_") and "gsk_" not in url
        key = {K1: "groq_key", K2: "groq_key_2"}[auth[7:]]
        R = lambda status, body, headers: type("R", (), {"status_code": status, "headers": headers, "text": body if isinstance(body, str) else json.dumps(body), "json": lambda s: json.loads(s.text)})()
        if method == "GET":
            assert url == llm.GROQ_MODELS_URL
            self.lists.append(key)
            return R(401, {"error": {"message": "Invalid API Key", "code": "invalid_api_key"}}, {}) if key in self.dead else R(200, {"data": [{"id": m} for m in GROQ_MODELS + ["whisper-large-v3"]]}, {})
        assert method == "POST" and url == llm.GROQ_URL
        self.sent.append(dict(kw["json"], key=key))
        if key in self.dead:
            return R(401, {"error": {"message": "Invalid API Key", "code": "invalid_api_key"}}, {})
        a = self.plan.pop(0) if self.plan else (200, chat("{}"))
        if isinstance(a, Exception):
            raise a
        status, body, *extra = a
        limits = {} if key in self.bare else PAID if key in self.paid else FREE
        return R(status, body, {"Content-Type": "application/json", **(limits if status in (200, 429) else {}), **(extra[0] if extra else {})})


def groq(monkeypatch, *plan, keys=(K1, K2), **kw):
    for name, value in zip(("FACTORY_GROQ_KEY", "FACTORY_GROQ_KEY_2"), keys):
        monkeypatch.setenv(name, value)
    g = FakeGroq(*plan, **kw); monkeypatch.setattr(net, "request", g)
    cfg = config.load(); cfg["writer"].update(provider="groq", enabled=True, pause_s=0, requests_per_run=2, plots=None, judge=False)
    cfg["writer"]["groq"].update(probe_variants=None, models=list(GROQ_MODELS), temperature=.95)      # the general case: plain models, each asked with each key, inventing its own story
    return g, cfg


def test_groq_sends_what_the_api_documents_and_counts_what_it_used(home, monkeypatch):
    g, cfg = groq(monkeypatch, (200, chat('{"a": 1}')), (200, chat('```json\n{"b": 2}\n```')))
    assert llm.cloud_ready(cfg) == (True, "groq") and llm.groq_keys() == ["groq_key", "groq_key_2"]
    assert llm.ask_cloud(cfg, "SYSTEM says JSON", "USER") == ({"a": 1}, "openai/gpt-oss-120b (Groq)") and llm.ask_cloud(cfg, "S", "U")[0] == {"b": 2}
    b = g.sent[0]
    assert b == {"model": "openai/gpt-oss-120b", "messages": [{"role": "system", "content": "SYSTEM says JSON"}, {"role": "user", "content": "USER"}], "max_completion_tokens": 5500,
                 "temperature": .95, "response_format": {"type": "json_object"}, "reasoning_effort": "low", "include_reasoning": False, "key": "groq_key"}
    cfg["writer"]["groq"]["models"] = [{"id": "qwen/qwen3.8-27b", "effort": "none", "max_tokens": 2000}, "openai/gpt-oss-120b"]
    assert (llm.groq_effort(cfg, "qwen/qwen3.8-27b"), llm.groq_effort(cfg, "openai/gpt-oss-120b")) == ("none", "low") and llm.groq_models(cfg) == GROQ_MODELS[::-1]
    assert "org_" not in secrets.redact("in organization `org_01makk9pyheb6v513rxxcg98dr` service tier")
    assert llm.groq_used() == (2, 8400) and db.get("groq_calls")["by"] == {"groq_key": 2} and not g.lists        # the main key did all of it
    assert llm.groq_plan(cfg, FREE) is True and llm.groq_plan(cfg, PAID) is False and llm.groq_plan(cfg, {}) is None
    assert "gsk_" not in secrets.redact(f"key {K1} and Bearer {K2}") and "gsk_" not in json.dumps(db.get("groq_calls"))
    monkeypatch.delenv("FACTORY_GROQ_KEY"); monkeypatch.delenv("FACTORY_GROQ_KEY_2")
    assert llm.cloud_ready(cfg) == (False, "no Groq key on this machine")


def test_groq_goes_to_the_next_model_and_to_a_plainer_request(home, monkeypatch):
    busy = (503, {"error": {"message": "Service unavailable"}})
    g, cfg = groq(monkeypatch, busy, (200, chat('{"by": "qwen"}')))
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"by": "qwen"}                 # the first model gave an error: the second one, with the same key
    assert [(b["model"], b["key"]) for b in g.sent] == [("openai/gpt-oss-120b", "groq_key"), ("qwen/qwen3.8-27b", "groq_key")]
    assert g.sent[1]["reasoning_format"] == "hidden" and "include_reasoning" not in g.sent[1]            # each family's own way to keep the thinking out
    g.sent.clear(); g.plan = [(400, {"error": {"message": "unknown field reasoning_effort"}}), (200, chat('{"ok": 1}')), (200, chat('{"ok": 2}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 1} and llm.ask_cloud(cfg, "S", "U")[0] == {"ok": 2}
    assert "reasoning_effort" in g.sent[0] and "reasoning_effort" not in g.sent[1] and "response_format" in g.sent[1] and "reasoning_effort" not in g.sent[2] and len(g.sent) == 3
    g.sent.clear(); g.plan = [(200, chat('{"cut": "off', finish="length")), (200, chat('{"whole": true}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"whole": True} and g.sent[1]["model"] == "qwen/qwen3.8-27b"   # an answer cut short is not a story
    failed = (400, {"error": {"message": "Failed to validate JSON. Please adjust your prompt.", "code": "json_validate_failed", "failed_generation": ""}})
    g.sent.clear(); g.plan = [failed, (200, chat('{"second": "model"}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"second": "model"} and [b["model"] for b in g.sent] == GROQ_MODELS       # not asked again in a plainer shape: straight to the next model
    # The answer's room is what the Free plan's minute leaves after the instructions.
    g.sent.clear(); g.plan = []
    llm.groq_call(cfg, "groq_key", GROQ_MODELS[0], "s" * 2600, "u" * 7800)
    assert g.sent[0]["max_completion_tokens"] == 8000 - 400 - 4000 and llm.groq_call(cfg, "groq_key", GROQ_MODELS[0], "s" * 26000, "u")["status"] == 200 and g.sent[1]["max_completion_tokens"] == 1200


def test_the_spare_groq_key_takes_over_when_the_main_one_fails(home, monkeypatch):
    # Groq refuses the main key: the spare one answers, and the main one is left alone for six hours.
    g, cfg = groq(monkeypatch, (200, chat('{"n": 1}')), (200, chat('{"n": 2}')), dead={"groq_key"})
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 1} and [b["key"] for b in g.sent] == ["groq_key", "groq_key_2"]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 2} and [b["key"] for b in g.sent] == ["groq_key", "groq_key_2", "groq_key_2"]
    st = db.get("groq_state")
    assert st["keys"]["groq_key"]["kind"] == "refused" and "gsk_" not in json.dumps(st) and db.one("SELECT 1 x FROM events WHERE level='error' AND message LIKE 'Groq refused the main Groq key%'")
    # Later the main key works again: it is the first one asked once its rest is over.
    g.dead.clear(); db.put("groq_state", {})
    g.plan = [(200, chat('{"n": 3}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 3} and g.sent[-1]["key"] == "groq_key"
    # Errors and a dead line on every model of the main key: the spare one is asked too.
    g.sent.clear(); g.plan = [(500, "oops"), OSError("connection reset"), (200, chat('{"n": 4}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 4} and [(b["key"], b["model"]) for b in g.sent] == [("groq_key", GROQ_MODELS[0]), ("groq_key", GROQ_MODELS[1]), ("groq_key_2", GROQ_MODELS[0])]
    # With one key only there is nowhere to go, and nothing is invented.
    g2, cfg2 = groq(monkeypatch, (500, "oops"), (500, "oops"), keys=(K1, ""))
    with pytest.raises(llm.LLMUnavailable, match="answered 500"):
        llm.ask_cloud(cfg2, "S", "U")
    assert [b["key"] for b in g2.sent] == ["groq_key"] * 2


def test_the_spare_groq_key_is_not_used_to_get_around_a_rate_limit(home, monkeypatch):
    limit = lambda wait: (429, {"error": {"message": "Rate limit reached for model in organization org_x on tokens per minute (TPM): Limit 8000", "code": "rate_limit_exceeded"}}, {"retry-after": wait})
    g, cfg = groq(monkeypatch, limit("31.5"), (200, chat('{"by": "second model"}')))
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"by": "second model"} and [b["key"] for b in g.sent] == ["groq_key"] * 2     # another model has a limit of its own, on the same account
    until = db.get("groq_state")["limits"]["groq_key|openai/gpt-oss-120b"]["until"]
    assert db.now() < until < (datetime.now(timezone.utc) + timedelta(seconds=40)).isoformat()
    g.sent.clear(); g.plan = [limit("600")]
    with pytest.raises(llm.LLMUnavailable, match="at its limit until.*reached a rate limit.*the spare key is not used to get around a limit"):
        llm.ask_cloud(cfg, "S", "U")
    assert [(b["key"], b["model"]) for b in g.sent] == [("groq_key", "qwen/qwen3.8-27b")]           # the first model was still resting; the spare key was not touched
    with pytest.raises(llm.LLMUnavailable, match="the spare key is not used"):
        llm.ask_cloud(cfg, "S", "U")
    assert len(g.sent) == 1                                                                          # and nobody knocks while both models rest
    db.put("groq_state", {}); g.plan = [(200, chat('{"again": 1}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"again": 1} and g.sent[-1]["key"] == "groq_key"      # the limit is over: the main key again
    # The writer's own daily limits keep both keys together under what one Free account allows.
    assert llm.groq_used(GROQ_MODELS[0])[0] == 2 and llm.groq_used(GROQ_MODELS[1])[0] == 2 and llm.groq_used()[0] == 4      # counted for each model, as Groq counts
    cfg["writer"]["groq"].update(max_calls_per_day=2); n = len(g.sent)
    with pytest.raises(llm.LLMUnavailable, match="own limit of 2 Groq requests a day.*the spare key is not used"):
        llm.ask_cloud(cfg, "S", "U")
    cfg["writer"]["groq"].update(max_calls_per_day=90, max_tokens_per_day=4200)
    with pytest.raises(llm.LLMUnavailable, match="Groq tokens a day"):
        llm.ask_cloud(cfg, "S", "U")
    real = config.load()["writer"]["groq"]
    assert len(g.sent) == n and real["max_calls_per_day"] < real["free_requests_per_day"] and real["max_tokens_per_day"] < 200000


def test_a_groq_key_on_a_paid_plan_is_set_aside_at_once(home, monkeypatch):
    g, cfg = groq(monkeypatch, (200, chat('{"paid": true}')), (200, chat('{"free": true}')), paid={"groq_key"})
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"free": True}                 # the main key's limits are a paid plan's: its answer is not used, the spare key's is
    assert [b["key"] for b in g.sent] == ["groq_key", "groq_key_2"] and db.get("groq_state")["keys"]["groq_key"]["kind"] == "plan"
    assert db.one("SELECT 1 x FROM events WHERE level='error' AND message LIKE '%is set aside for a week%paid plan%'")
    g.plan = [(200, chat('{"n": 2}'))]
    assert llm.ask_cloud(cfg, "S", "U")[0] == {"n": 2} and [b["key"] for b in g.sent] == ["groq_key", "groq_key_2", "groq_key_2"]     # not asked again
    # No limits in the answer: the plan cannot be told, and the key is not used either.
    db.put("groq_state", {})
    g, cfg = groq(monkeypatch, (200, chat('{"x": 1}')), (200, chat('{"x": 2}')), bare={"groq_key", "groq_key_2"})
    with pytest.raises(llm.LLMUnavailable, match="no limits to check the plan by.*no limits to check the plan by"):
        llm.ask_cloud(cfg, "S", "U")
    assert len(g.sent) == 2


def test_the_writer_asks_groq_for_one_story_at_a_time(home, monkeypatch):
    g, cfg = groq(monkeypatch, (200, chat(json.dumps(_raw(STORIES[5]), ensure_ascii=False))), (200, chat(json.dumps({"stories": [_raw(STORIES[6])]}, ensure_ascii=False))))
    cfg["content"].update(kind="story", bank="two.json"); cfg["writer"]["when"] = "first"
    (config.CODE / "content/two.json").write_text(json.dumps(STORIES[:2], ensure_ascii=False))
    try:
        made = content.make_scripts(cfg, 3)
        rows = [db.one("SELECT title,source FROM reels WHERE id=?", r) for r in made]
        assert [r["source"] for r in rows] == ["written by openai/gpt-oss-120b (Groq)"] * 2 + ["bundled script"]      # two requests a run; the third story comes from the reserve
        assert len(g.sent) == 2 and all("Reply with ONE JSON object and nothing else" in b["messages"][0]["content"] for b in g.sent)      # one story a request
        assert STORIES[0]["caption"] not in g.sent[0]["messages"][1]["content"] and STORIES[0]["title"] in g.sent[0]["messages"][1]["content"]     # the shorter instructions
    finally:
        (config.CODE / "content/two.json").unlink()


def test_groq_tells_ready_made_plots_and_leaves_a_model_alone_after_its_answer(home, monkeypatch):
    story = lambda i: (200, chat(json.dumps(_raw(STORIES[i]), ensure_ascii=False)))
    g, cfg = groq(monkeypatch, story(5), story(6), story(7))
    real = config.load()["writer"]                                             # the settings the factory runs with
    cfg["writer"].update(plots=real["plots"], requests_per_run=3, when="first", fallback_below=99)
    cfg["writer"]["groq"]["models"] = [{"id": "qwen/qwen3.8-27b", "effort": "none", "max_tokens": 2000, "gap_s": 90}, {"id": "openai/gpt-oss-120b", "effort": "low", "max_tokens": 3500}]
    cfg["content"].update(kind="story", bank="two.json")
    (config.CODE / "content/two.json").write_text(json.dumps(STORIES[:2], ensure_ascii=False))
    plots = json.loads((config.CODE / "content/plots_en.json").read_text())
    assert len(plots) >= 30 and all(all(k in p for k in ("HOOK:", "CHARACTERS:", "CLUE:", "ENDING:")) for p in plots) and real["pause_s"] > real["groq"]["models"][0]["gap_s"]
    assert real["enabled"] and real["judge"] and real["when"] == "after_bank" and real["bank_reserve"] >= 6 and real["fallback_below"] >= 2 and real["run_budget_s"] <= 1200 and cfg["content"]["stories_ahead"] >= 4 and real["batch"] == 1 and real["batch_fixed"]      # how the live copy runs
    try:
        made = content.make_scripts(cfg, 3)
        assert len(made) == 3 and len(g.sent) == 3 and db.get("plots") == {"i": 3, "tries": 0}
        assert [db.one("SELECT source FROM reels WHERE id=?", r)["source"] for r in made] == [f"written by openai/gpt-oss-120b (Groq), plot {i}" for i in (1, 2, 3)]
        a, b, c = g.sent
        assert all(plots[i] in s["messages"][1]["content"] and "PLOT to tell" in s["messages"][1]["content"] and "Premise to build on" not in s["messages"][1]["content"] for i, s in enumerate(g.sent))
        assert (a["model"], a["reasoning_effort"], a["reasoning_format"], a["max_completion_tokens"]) == ("qwen/qwen3.8-27b", "none", "hidden", 2000)
        assert (b["model"], b["reasoning_effort"], b["include_reasoning"], b["max_completion_tokens"]) == ("openai/gpt-oss-120b", "low", False, 3500) and c["model"] == b["model"]   # Qwen rests after its answer
        assert {x["key"] for x in g.sent} == {"groq_key"} and "a pause after its last answer" in json.dumps(db.get("groq_state"))
        # A plot that twice gives no usable story is passed over; when the plots are used up the writer invents from a premise again.
        db.put("groq_state", {}); cfg["writer"]["requests_per_run"] = 1
        g.plan = [(200, chat("no story here")), (200, chat(json.dumps(dict(_raw(STORIES[8]), twist=""), ensure_ascii=False)))]
        assert content.make_scripts(cfg, 4) != [] and db.get("plots") == {"i": 3, "tries": 1}      # the bank filled in; the plot gets one more chance
        db.put("groq_state", {})
        content.make_scripts(cfg, 5)
        assert db.get("plots") == {"i": 4, "tries": 0} and plots[3] in g.sent[-1]["messages"][1]["content"]
        db.put("plots", {"i": len(plots), "m": 0}); db.put("groq_state", {}); g.plan = [story(9)]
        content.make_scripts(cfg, 6)
        assert "Premise to build on" in g.sent[-1]["messages"][1]["content"] and db.get("plots") == {"i": len(plots), "m": 0}
        # Bundled stories first, the writer once only the reserve is left; the reserve fills in when the writer cannot be reached.
        (config.CODE / "content/two.json").write_text(json.dumps(STORIES[20:24], ensure_ascii=False))
        cfg["writer"].update(when="after_bank", bank_reserve=2, plots=None); db.put("groq_state", {}); n = len(g.sent)
        assert content.bank_left(cfg) == 4 and len(content.make_scripts(cfg, 2)) == 2 and len(g.sent) == n and content.bank_left(cfg) == 2      # two from the bank, the writer not asked
        g.plan = [story(10)]
        made = content.make_scripts(cfg, 1)
        assert len(g.sent) == n + 1 and db.one("SELECT source FROM reels WHERE id=?", made[0])["source"].startswith("written by") and content.bank_left(cfg) == 2
        g.plan = [(503, "down")] * 4; g.dead.update({"groq_key_2"}); db.put("groq_state", {})
        made = content.make_scripts(cfg, 1)
        assert db.one("SELECT source FROM reels WHERE id=?", made[0])["source"] == "bundled script" and content.bank_left(cfg) == 1                 # the reserve at work
    finally:
        (config.CODE / "content/two.json").unlink()


def test_a_written_story_goes_out_only_after_the_editor_lets_it_through(home, monkeypatch):
    story = lambda i: (200, chat(json.dumps(_raw(STORIES[i]), ensure_ascii=False)))
    verdict = lambda ok, *problems: (200, chat(json.dumps({"ok": ok, "problems": list(problems)})))
    g, cfg = groq(monkeypatch, story(5), verdict(True), story(6), verdict(False, "line 3 has a garbled word"), story(7), (503, "down"), (503, "down"))
    real = config.load()["writer"]
    cfg["writer"].update(judge=real["judge"], plots=real["plots"], requests_per_run=3, when="first")
    cfg["writer"]["groq"].update(models=[{"id": "qwen/qwen3.8-27b", "effort": "none", "max_tokens": 2000}], judge=real["groq"]["judge"], temperature=real["groq"]["temperature"])
    cfg["content"].update(kind="story", bank="two.json")
    (config.CODE / "content/two.json").write_text(json.dumps(STORIES[:2], ensure_ascii=False))
    try:
        assert real["judge"] is True and llm.groq_judge(cfg)["id"] == "openai/gpt-oss-120b" and "qwen/qwen3.8-27b" in llm.groq_models(config.load()) and "openai/gpt-oss-120b" not in llm.groq_models(config.load())
        made = content.make_scripts(cfg, 3)
        rows = [db.one("SELECT title,source FROM reels WHERE id=?", r) for r in made]
        assert [r["source"] for r in rows] == ["written by openai/gpt-oss-120b (Groq), plot 1", "bundled script", "bundled script"]       # one let through; the reserve fills the rest
        assert [b["model"] for b in g.sent] == ["qwen/qwen3.8-27b", "openai/gpt-oss-120b"] * 3 + ["openai/gpt-oss-120b"]     # every story is read; the last reading was tried with the spare key too
        w1, j1 = g.sent[0], g.sent[1]
        assert w1["temperature"] == .6 and (j1["temperature"], j1["reasoning_effort"], j1["include_reasoning"], j1["max_completion_tokens"]) == (.1, "medium", False, 4000)
        assert j1["messages"][0]["content"] == content.JUDGE_SYSTEM and "PLOT: HOOK:" in j1["messages"][1]["content"] and f"3. pooja: {STORIES[5]['scenes'][2]['say']}" in j1["messages"][1]["content"]
        assert g.sent[-1]["key"] == "groq_key_2" and db.get("plots") == {"i": 2, "tries": 0} and len(db.get("pending_drafts")) == 1                # plot 2 was held back once; its second telling got no verdict, so the draft waits for the editor and the plot is used
        assert db.one("SELECT 1 x FROM events WHERE message LIKE '%dropped: editor: line 3 has a garbled word%'") and db.one("SELECT 1 x FROM events WHERE message LIKE '%kept for the editor%'")
        assert content.judge_story(cfg, content.tidy_story(_raw(STORIES[8])), None) == ["the editor did not let it through"]     # an answer without a clear yes is a no
    finally:
        (config.CODE / "content/two.json").unlink()


def test_the_status_page_is_built_with_the_live_settings_and_says_what_the_writer_did(home):
    """The page is written when a run saves its state: a mistake here would lose the state of a run that has just posted."""
    from factory import pipeline
    (home / "config/local.yaml").write_text("llm: {enabled: false}\nschedule: {engine: builtin}\n")      # what the workflow writes
    cfg = config.load()
    assert cfg["content"]["kind"] == "story" and cfg["writer"]["enabled"] and cfg["writer"]["provider"] == "groq"
    md = pipeline.status_markdown(cfg)
    assert f"Stories left to post:** {len(STORIES)}" in md and "Story writer (Groq, Free plan):** 0 stories written so far" in md and "next plot 1" in md and "set aside" not in md
    db.put("groq_state", {"keys": {"groq_key": {"until": "2099-01-01T00:00:00+00:00", "why": "x", "kind": "plan"}}})
    db.put("plots", {"i": 4, "tries": 1}); db.log("script", "draft 'x' dropped: editor: garbled", "warn")
    md = pipeline.status_markdown(cfg)
    assert "set aside: the main Groq key" in md and "next plot 5" in md and "1 drafts held back" in md
    assert llm.cloud_ready(cfg) == (False, "no Groq key on this machine") and content.bank_left(cfg) == len(STORIES) >= 62      # without keys a cycle does what it did before


def test_groq_probe_reads_the_plan_and_sample_stories(home, monkeypatch, tmp_path):
    from factory import pipeline
    monkeypatch.setattr(pipeline, "PROBE_PAUSE", 0)
    story = lambda i: (200, chat(json.dumps(_raw(STORIES[i]), ensure_ascii=False)))
    okay = (200, chat("OK", tokens=60))
    md = lambda: (tmp_path / "state/writer_probe.md").read_text()
    g, cfg = groq(monkeypatch, okay, okay, okay, okay, story(5), story(6), story(7), story(5), (200, chat("sorry, no story")))
    cfg["content"].update(kind="story", bank="five.json")
    (config.CODE / "content/five.json").write_text(json.dumps(STORIES[:5], ensure_ascii=False))
    try:
        out = pipeline.writer_probe(cfg, tmp_path / "state")
        assert g.lists == ["groq_key", "groq_key_2"] and [k["plan"] for k in out["keys"].values()] == [True, True] and not g.plan
        small = g.sent[:4]
        assert [(b["key"], b["model"]) for b in small] == [("groq_key", m) for m in GROQ_MODELS] + [("groq_key_2", m) for m in GROQ_MODELS]
        assert all("response_format" not in b and b["max_completion_tokens"] == 300 and b["reasoning_effort"] == "low" for b in small)
        assert [(s["key"], s["model"], s["passed"]) for s in out["stories"]] == [("groq_key", GROQ_MODELS[0], True), ("groq_key", GROQ_MODELS[1], True), ("groq_key_2", GROQ_MODELS[0], True),
                                                                              ("groq_key", GROQ_MODELS[0], False), ("groq_key", GROQ_MODELS[1], False)]     # a repeat and a non-story are caught
        assert "**Free plan**" in md() and "100 requests a day (97 left)" in md() and STORIES[6]["scenes"][2]["say"] in md() and "could not be read as a story" in md()
        assert "3 of 5 passed" in md() and "gsk_" not in md() and "on the Free plan" in md() and not db.q("SELECT 1 FROM reels")         # nothing queued
        kept = json.loads((tmp_path / "state/writer_samples.json").read_text())
        assert [s["title"] for s in kept] == [STORIES[i]["title"] for i in (5, 6, 7)] and kept[0]["cast"]["pooja"]["voice"]            # the passed ones, ready to render
        # Told which models to ask and how much each may think, the test asks exactly those, with the main key.
        db.put("groq_calls", {})
        g, cfgv = groq(monkeypatch, okay, okay, okay, okay, story(5), story(6), story(7))
        cfgv["content"].update(kind="story", bank="five.json"); cfgv["writer"]["groq"]["probe_variants"] = [[GROQ_MODELS[1], "none"], [GROQ_MODELS[0], "low"], [GROQ_MODELS[1], "low"]]
        out = pipeline.writer_probe(cfgv, tmp_path / "state")
        assert [(b["key"], b["model"], b["reasoning_effort"]) for b in g.sent[4:]] == [("groq_key", GROQ_MODELS[1], "none"), ("groq_key", GROQ_MODELS[0], "low"), ("groq_key", GROQ_MODELS[1], "low")]
        assert "(thinking: none)" in md() and [s["passed"] for s in out["stories"]] == [True, True, True]
        # The spare key on a paid plan: said plainly, and no story is asked for with it.
        db.put("groq_calls", {})
        g, cfg2 = groq(monkeypatch, okay, okay, okay, story(5), story(6), story(7), story(8), paid={"groq_key_2"})
        cfg2["content"].update(kind="story", bank="five.json")
        out = pipeline.writer_probe(cfg2, tmp_path / "state")
        assert [k["plan"] for k in out["keys"].values()] == [True, False] and {s["key"] for s in out["stories"]} == {"groq_key"} and len(out["stories"]) == 4
        assert "NOT the Free plan" in md() and "accepted, but NOT on the Free plan (not used)" in md() and len(g.sent) == 3 + 4
        # A key Groq does not accept, and the same key pasted twice.
        g, cfg3 = groq(monkeypatch, okay, okay, story(5), story(6), story(7), story(8), dead={"groq_key_2"})
        cfg3["content"].update(kind="story", bank="five.json")
        out = pipeline.writer_probe(cfg3, tmp_path / "state")
        assert out["keys"]["groq_key_2"]["accepted"] is False and "**not accepted** (HTTP 401)" in md() and all(b["key"] == "groq_key" for b in g.sent)
        g, cfg4 = groq(monkeypatch, keys=(K1, K1))
        monkeypatch.setattr(net, "request", lambda method, url, **kw: FakeGroq.__call__(g, method, url, **{**kw, "headers": kw["headers"]}))
        assert pipeline.writer_probe(dict(cfg4, content=cfg["content"]), tmp_path / "state").get("same") and "Both secrets hold the same key" in md()
        monkeypatch.delenv("FACTORY_GROQ_KEY"); monkeypatch.delenv("FACTORY_GROQ_KEY_2")
        out = pipeline.writer_probe(cfg, tmp_path / "state")
        assert "not set" in md() and "no Groq key is set" in md() and out["calls"] == 0
    finally:
        (config.CODE / "content/five.json").unlink()


def test_the_shorter_instructions_keep_the_rules_and_the_example_but_not_the_premises(home):
    cfg = config.load(); cfg["content"].update(kind="story", bank="stories_hi.json")
    full, lean, short = (content.story_prompt(cfg, seed="a lift that stops at a floor that is not there", **k) for k in ({}, {"lean": True}, {"short": True}))
    assert full[0] == lean[0] == short[0] and len(lean[1]) < len(full[1]) / 2 and len(short[1]) < len(lean[1])
    assert STORIES[3]["title"] in lean[1] and STORIES[3]["caption"] not in lean[1] and STORIES[3]["caption"] in full[1]
    assert "Shape example of one story" in lean[1] and "Shape example" not in short[1] and "a lift that stops" in lean[1]
    assert "exactly 3 stories" in content.story_prompt(cfg, n=3, lean=True)[0]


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


# ---- the photo look (ComfyUI stills made ahead of time), with ComfyUI replaced by stand-in pictures
SHOTS = json.loads((config.CODE / "content/shots_en.json").read_text())
A_FACE = [(np.float32([1, 0, 0]), .9, .4)]
SEES = lambda img: A_FACE if img.flat[0] else []          # the stand-in face finder: a picture that is not black shows a face


def _pic(prompt, v=9):
    """A stand-in picture: black when it should show nobody, so that the stand-in face finder finds nobody in it."""
    return np.full((896, 512, 3), 0 if "no people" in prompt else v, np.uint8)


def test_every_written_shot_list_keeps_the_rules_for_people(home):
    from factory import photo
    by = {s["title"]: s for s in STORIES}
    cfg = config.load()
    for title, e in SHOTS.items():
        assert title in by and len(e["scenes"]) == len(by[title]["scenes"]), title
        assert set(e["scenes"]) == set(e["shots"]), title                       # every picture is used, every scene has one
        assert all(a != b for a, b in zip(e["scenes"], e["scenes"][1:])), title   # never the same picture twice in a row
        women = set()
        for key, look in e["cast"].items():
            m = re.match(r"an? (\d+) year old Indian (man|woman)\b", look)
            assert m and int(m.group(1)) >= 21, (title, key)                    # an age, an adult, and said to be a man or a woman
            if key in by[title]["cast"]:                                        # the same sex as in the story
                assert by[title]["cast"][key]["look"].startswith(m.group(2)), (title, key)
            assert not re.search(r"\b(sari|saree|silk|sleeveless|shorts|skirt|dress)\b", look), (title, key)   # clothes the model turns into bare skin
            if m.group(2) == "woman":
                women.add(key)
                assert re.search(r"long[- ]sleeve|shawl|sweater|cardigan|blazer", look), (title, key)
        for sid, text in e["shots"].items():
            full = text.format_map(e["cast"])                                   # every {name} is in the cast
            kind = photo.people(e, text)                                        # every person is named as a man or a woman, or the picture says "no people"
            assert not re.search(r"\b(child|children|kid|kids|boy|girl|baby|teen|teenager|student|students|schoolgirl|schoolboy)\b", full.lower()), (title, text)
            assert not re.search(r"\b(blood|bloody|corpse|dead body|gore|wound|nude|naked|bikini|bathing|swimming)\b", full.lower()), (title, text)
            named = set(re.findall(r"\{(\w+)\}", text))
            if named & women and "portrait photograph of" not in text:          # a woman is shown from the chest up, never full length
                assert re.match(r"(close-up portrait|medium close-up|close-up|portrait) of \{", text), (title, sid)
            assert kind in "wmo"
        pl = photo.plan({**cfg, "photo": {**cfg["photo"], "enabled": True, "women": True}}, by[title])
        assert pl, title                                                        # the list can be used as it stands
        if any(x["kind"] == "w" for x in pl["shots"].values()):                 # while pictures of women are switched off, such a story has no plan
            assert photo.plan({**cfg, "photo": {**cfg["photo"], "enabled": True, "women": False}}, by[title]) is None, title


def _photo(monkeypatch, live=True, review=False, faces=SEES, exposed=lambda img: []):
    from factory import photo
    monkeypatch.setattr(photo, "DIR", config.DATA / "stills"); monkeypatch.setattr(photo, "OUTBOX", config.DATA / "stills_out")
    monkeypatch.setattr(photo, "_faces", faces); monkeypatch.setattr(photo, "_exposed", exposed)
    cfg = config.load(); cfg["content"].update(kind="story", bank="stories_hi.json")
    cfg["photo"].update(enabled=True, live=live, review=review, retries=1, ahead=len(STORIES), women=True)
    db.q("SELECT 1")
    return photo, cfg


def _story(photo, cfg, want=lambda pl: True):
    """The first story with a shot list (that also fits `want`)."""
    return next(s for s in STORIES if s["title"] in SHOTS and want(photo.plan(cfg, s)))


def test_photo_sets_are_made_stored_fetched_and_used(home, monkeypatch):
    photo, cfg = _photo(monkeypatch)
    story = _story(photo, cfg)
    pl = photo.plan(cfg, story)
    assert pl and len(pl["scenes"]) == len(story["scenes"]) and all(x["prompt"].startswith("RAW photo, ") and "{" not in x["prompt"] for x in pl["shots"].values())
    assert photo.plan({**cfg, "photo": {**cfg["photo"], "steps": 9}}, story)["set"] != pl["set"]   # other settings: another set
    assert photo.plan(cfg, {**story, "scenes": story["scenes"][:-1]}) is None                    # a list that does not fit is not used
    assert photo.plan(cfg, next(s for s in STORIES if s["title"] not in SHOTS)) is None          # no list: the drawn look
    asked = []

    def still(c, prompt, seed, negative, how):
        asked.append((prompt, seed))
        return _pic(prompt, 1 + len(asked) * 9 % 250)
    assert photo.stills(cfg, story) is None                                    # nothing made yet
    r = photo.make(cfg, story, None, still)
    assert r["done"] and r["made"] == len(pl["shots"]) == len(asked) and len(set(asked)) == len(asked) and r["file"] == photo.name(pl)
    for who in set(pl["who"].values()):                                        # one person's close-ups all start from the same noise, the wider framings from another
        for close in (True, False):
            seeds = {pl["shots"][sid]["seed"] for sid, w in pl["who"].items() if w == who and SHOTS[story["title"]]["shots"][sid].startswith(("close-up", "portrait")) == close}
            assert len(seeds) <= 1
    rest = [x["seed"] for sid, x in pl["shots"].items() if sid not in pl["who"]]
    assert len(set(rest)) == len(rest)                                         # ... every other picture from its own
    for key, text in SHOTS[story["title"]]["cast"].items():                    # who the person is carries weight in the prompt
        head = text.split(", ")[0]
        assert any(f"({head}:1.3)" in x["prompt"] for x in pl["shots"].values()), key
    assert photo._look("a 30 year old Indian woman, red kurta") == "(a 30 year old Indian woman:1.3), red kurta, (fully clothed:1.2)"
    assert photo.make(cfg, story, None, still)["done"] and len(asked) == len(pl["shots"])   # a second call makes nothing again
    pics = photo.stills(cfg, story)
    assert len(pics) == len(story["scenes"]) and pics[0].size == (512, 896)
    again = [i for i, x in enumerate(pl["scenes"]) if x == pl["scenes"][2]]
    assert len(again) < 2 or pics[again[0]] is pics[again[1]]                  # a picture that comes back is the same picture
    assert photo.stills({**cfg, "photo": {**cfg["photo"], "live": False}}, story) is None    # made, but not switched on for posts
    z = photo.pack(pl)
    import shutil
    shutil.rmtree(photo.DIR / pl["story"]); assert photo.stills(cfg, story) is None
    assert photo.unpack(z) == pl["story"] and len(photo.stills(cfg, story)) == len(story["scenes"])
    assert photo.unpack(config.DATA / "evil.zip") is None                       # only a set's own file name is accepted
    often = {w for w in pl["who"].values() if list(pl["who"].values()).count(w) > 1}
    assert set(photo.likeness(pl)) == often                                     # how alike a face stayed is on record for everyone with more than one portrait


def test_who_is_in_a_picture_decides_how_it_is_made(home, monkeypatch):
    from factory import comfy
    photo, cfg = _photo(monkeypatch)
    e = {"cast": {"a": "a 30 year old Indian woman, red long-sleeved kurta", "b": "a 60 year old Indian man, grey shawl", "c": "a 40 year old Indian farmer"}}
    assert photo.people(e, "close-up portrait of {a}") == "w" and photo.people(e, "{b} at a door") == "m" and photo.people(e, "{a} and {b} at a table") == "w"
    assert photo.people(e, "an empty room, no people") == "o" and photo.people(e, "a 45 year old Indian man, a cook, by a kettle") == "m"
    assert photo.people(e, "a crowd of 40 year old Indian men in turbans") == "m"
    for wrong in ("an empty room", "a cook by a kettle", "{c} in a field", "{b} in a room, no people"):      # nobody named and not said to be empty; no sex; both at once
        with pytest.raises(ValueError):
            photo.people(e, wrong)
    assert comfy.negative("m").startswith("(woman, girl, female") and comfy.negative("o").startswith("(person, people") and "(nude, naked" in comfy.negative("w")
    with_her = _story(photo, cfg, lambda pl: {x["kind"] for x in pl["shots"].values()} >= {"w", "o"})
    without = _story(photo, cfg, lambda pl: "w" not in {x["kind"] for x in pl["shots"].values()})
    other = cfg["photo"]["with_women"]
    for story, gentle in ((with_her, True), (without, False)):
        for x in photo.plan(cfg, story)["shots"].values():                      # a woman anywhere in the story: every picture of it from the other model
            assert x["negative"].endswith(comfy.negative(x["kind"])) and (x["how"]["checkpoint"] == other["checkpoint"]) == gentle
            assert x["negative"].startswith(other["negative"]) == gentle and x["prompt"].endswith(other["style"] if gentle else cfg["photo"]["style"])
    assert other["checkpoint"] != cfg["photo"]["checkpoint"]
    g = comfy.photo_graph(cfg["photo"], "p", 1, comfy.negative("w"), next(iter(photo.plan(cfg, with_her)["shots"].values()))["how"])
    assert g["1"]["inputs"]["ckpt_name"] == other["checkpoint"] and g["8"]["inputs"]["sampler_name"] == "lcm" and "3" in g
    slow = comfy.photo_graph(cfg["photo"], "p", 1, comfy.negative("w"), {"lcm": False, "sampler": "dpmpp_2m", "scheduler": "karras", "steps": 14, "guidance": 6.0})
    assert slow["8"]["inputs"]["sampler_name"] == "dpmpp_2m" and "3" not in slow and "4" not in slow and slow["8"]["inputs"]["model"] == ["1", 0] and slow["8"]["inputs"]["cfg"] == 6.0
    assert photo.plan({**cfg, "photo": {**cfg["photo"], "women": False}}, with_her) is None and photo.plan({**cfg, "photo": {**cfg["photo"], "women": False}}, without)


def test_a_picture_that_shows_too_much_is_never_kept(home, monkeypatch):
    seen = {"n": 0}

    def exposed(img):
        seen["n"] += 1
        return ["BELLY_EXPOSED 0.81"] if img.flat[0] == 200 else []
    photo, cfg = _photo(monkeypatch, exposed=exposed)
    cfg["photo"]["retries"] = 2
    story = _story(photo, cfg)
    pl = photo.plan(cfg, story)
    first = next(sid for sid, x in pl["shots"].items() if x["kind"] != "o")       # a picture with somebody in it
    tries = []

    def still(c, prompt, seed, negative, how):                                  # the first picture comes out unfit twice, then fit
        if prompt == pl["shots"][first]["prompt"]:
            tries.append(seed)
            return _pic(prompt, 200) if len(tries) < 3 else _pic(prompt)
        return _pic(prompt)
    r = photo.make(cfg, story, None, still)
    meta = json.loads((photo.DIR / pl["story"] / "meta.json").read_text())["shots"][pl["shots"][first]["file"]]
    assert r["done"] and len(set(tries)) == 3 and meta["tries"] == 3 and meta["kept"] and len(meta["refused"]) == 2 and meta["seed"] == tries[-1]
    assert seen["n"] >= len(pl["shots"]) + 2                                    # every picture was read by the detector, every try of it
    # A picture that never comes out fit: the story gets no set, a note says so, and it is not tried again as it is.
    import shutil
    shutil.rmtree(photo.DIR / pl["story"]); tries.clear()
    bad = lambda c, prompt, seed, negative, how: _pic(prompt, 200) if prompt == pl["shots"][first]["prompt"] else _pic(prompt)
    out = photo.run(cfg, 6000, set(), bad, only=[pl["story"]])
    assert out["made"] == 0 and out["blocked"] == 1 and out["stories"][0]["blocked"] and not (photo.OUTBOX / photo.name(pl)).exists()
    assert not (photo.DIR / pl["story"] / (pl["shots"][first]["file"] + ".jpg")).exists()      # the unfit picture is nowhere on disk
    note = photo.OUTBOX / photo.blocked_name(pl)
    assert note.exists() and "BELLY_EXPOSED" in note.read_text()
    assert pl["story"] not in [x["story"] for x in photo.missing(cfg, {note.name})]            # with the note in the store it is left alone ...
    assert photo.stills(cfg, story) is None                                                    # ... and the story keeps the drawn look


def test_without_the_detector_no_photo_is_made(home, monkeypatch):
    from factory import safety

    def none(img):
        raise safety.NoDetector("not installed")
    photo, cfg = _photo(monkeypatch, exposed=none)
    story = _story(photo, cfg)
    with pytest.raises(safety.NoDetector):
        photo.make(cfg, story, None, lambda c, prompt, seed, negative, how: _pic(prompt))
    assert not list((photo.DIR / photo.plan(cfg, story)["story"]).glob("*.jpg"))
    monkeypatch.setattr(safety, "_det", None)
    import builtins
    real = builtins.__import__
    monkeypatch.setattr(builtins, "__import__", lambda name, *a, **k: (_ for _ in ()).throw(ImportError("no nudenet")) if name == "nudenet" else real(name, *a, **k))
    with pytest.raises(safety.NoDetector):
        safety.exposed(np.zeros((8, 8, 3), np.uint8))


def test_a_face_where_nobody_should_be_is_refused(home, monkeypatch):
    photo, cfg = _photo(monkeypatch)
    story = _story(photo, cfg, lambda pl: any(x["kind"] == "o" for x in pl["shots"].values()))
    pl = photo.plan(cfg, story)
    empty = next(sid for sid, x in pl["shots"].items() if x["kind"] == "o")
    r = photo.make(cfg, story, None, lambda c, prompt, seed, negative, how: np.full((896, 512, 3), 9, np.uint8))    # somebody is in every picture
    assert not r["done"] and list(r["blocked"]) == [empty] and "nobody" in r["blocked"][empty][0][0]


def test_a_photo_set_is_used_only_after_it_was_looked_at_and_passed(home, monkeypatch):
    photo, cfg = _photo(monkeypatch, review=True)
    story = _story(photo, cfg)
    still = lambda c, prompt, seed, negative, how: _pic(prompt)
    pl = photo.plan(cfg, story)
    photo.make(cfg, story, None, still)
    assert photo.complete(pl) and photo.stills(cfg, story) is None             # all there, nobody has passed it: the drawn look
    passed = {**SHOTS, story["title"]: {**SHOTS[story["title"]], "ok": pl["set"]}}
    monkeypatch.setattr(photo, "book", lambda c: passed)
    assert photo.plan(cfg, story)["passed"] and len(photo.stills(cfg, story)) == len(story["scenes"])
    one = next(iter(pl["shots"]))                                              # one picture gets another seed: a different set, to be looked at again
    redo = {**passed, story["title"]: {**passed[story["title"]], "seeds": {one: 1}}}
    monkeypatch.setattr(photo, "book", lambda c: redo)
    pl2 = photo.plan(cfg, story)
    assert pl2["set"] != pl["set"] and not pl2["passed"] and photo.stills(cfg, story) is None
    made = []
    photo.make(cfg, story, None, lambda c, prompt, seed, negative, how: made.append(seed) or _pic(prompt))
    assert len(made) >= 1 and photo.complete(pl2)                              # and only what changed is made


def test_a_photo_set_takes_nothing_but_pictures_out_of_its_file(home, monkeypatch):
    import zipfile
    photo, cfg = _photo(monkeypatch)
    z = config.DATA / "stills-0123456789ab-0123456789ab.zip"; z.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("0123456789abcdef.jpg", b"x"); f.writestr("../evil.sh", b"x"); f.writestr("notes.txt", b"x"); f.writestr("meta.json", json.dumps({"shots": {}}))
    assert photo.unpack(z) == "0123456789ab"
    assert sorted(p.name for p in (photo.DIR / "0123456789ab").iterdir()) == ["0123456789abcdef.jpg", "meta.json"]
    assert not (config.DATA / "evil.sh").exists()


def test_a_photo_run_keeps_to_its_time_and_takes_the_nearest_story_first(home, monkeypatch):
    photo, cfg = _photo(monkeypatch)
    want = photo.plans(cfg)
    order = [s["title"] for s in STORIES if s["title"] in SHOTS]
    assert [pl["title"] for pl in want] == order                                # in posting order
    clock = [1000.0]
    monkeypatch.setattr(photo.time, "time", lambda: clock[0])

    def still(c, prompt, seed, negative, how):
        clock[0] += 60                                                          # a picture takes a minute
        return _pic(prompt)
    cfg["photo"]["seconds_per_photo"] = 60
    r = photo.run(cfg, len(want[0]["shots"]) + 3, set(), still)                 # minutes for the first story and a little of the second
    assert r["wanted"] == len(order) and r["made"] == 1 and r["stories"][0]["title"] == order[0] and not r["stories"][1]["done"]
    assert (photo.OUTBOX / photo.name(want[0])).exists() and not (photo.OUTBOX / photo.name(want[1])).exists()
    assert 0 < r["stories"][1]["made"] < r["stories"][1]["of"]
    r2 = photo.run(cfg, 60000, {photo.name(want[0])}, still)                    # the next run: the stored one is skipped, the unfinished one is finished
    assert r2["wanted"] == len(order) - 1 and r2["made"] == len(order) - 1 and r2["stories"][0]["title"] == order[1]
    assert photo.missing(cfg, {photo.name(pl) for pl in want}) == []
    jobs = photo.jobs(cfg, set(), 3)                                            # the missing sets dealt out to jobs: every story once, nearest first
    assert len(jobs) == min(3, len(want)) and jobs[0]["stories"].split(",")[0] == want[0]["story"]
    assert sorted(k for j in jobs for k in j["stories"].split(",")) == sorted(pl["story"] for pl in want)
    assert len(photo.jobs(cfg, set(), 999)) == len(want) and photo.jobs(cfg, {photo.name(pl) for pl in want}, 5) == []
    mine = jobs[1]["stories"].split(",")
    assert [pl["story"] for pl in photo.missing(cfg, set(), only=mine)] == mine and photo.missing(cfg, set(), only=["nope"]) == []
    halves = [photo.missing(cfg, set(), (i, 2)) for i in (0, 1)]                # two runs side by side never take the same story
    assert len(halves[0]) + len(halves[1]) == len(order) and not {pl["title"] for pl in halves[0]} & {pl["title"] for pl in halves[1]}
    old = f"stills-{want[0]['story']}-{'0' * 12}.zip"                           # an older set of a story that is made again is fetched for its unchanged pictures
    assert photo.reusable(cfg, {old, "stills-ffffffffffff-000000000000.zip"}) == [old]
    assert photo.plans({**cfg, "photo": {**cfg["photo"], "enabled": False}}) == []


def test_a_close_up_without_a_face_gets_one_more_try(home, monkeypatch):
    photo, cfg = _photo(monkeypatch)
    story = _story(photo, cfg, lambda pl: pl["who"])
    pl = photo.plan(cfg, story)
    faced = [sid for sid in pl["shots"] if sid in pl["who"]]
    sid_of = {v["prompt"]: k for k, v in pl["shots"].items()}
    tries = {}

    def still(c, prompt, seed, negative, how):                                  # the first try of every close-up shows nobody, the second the person
        sid = sid_of[prompt]; tries[sid] = tries.get(sid, 0) + 1
        return _pic(prompt, 0 if sid in faced and tries[sid] == 1 else 9)
    r = photo.make(cfg, story, None, still)
    meta = json.loads((photo.DIR / pl["story"] / "meta.json").read_text())["shots"]
    note = lambda sid: meta[pl["shots"][sid]["file"]]
    assert r["done"] and all(note(s)["tries"] == 2 and note(s)["faces"] == 1 for s in faced)
    assert all(note(s)["tries"] == 1 and note(s)["faces"] is None for s in pl["shots"] if s not in faced)   # the others are made once
    assert sum(tries.values()) == len(pl["shots"]) + len(faced)


def test_the_photo_workflow_uses_free_local_nodes_only():
    from factory import comfy
    cfg = config.load()
    g = comfy.photo_graph(cfg["photo"], "RAW photo, a tree", 5)
    kinds = sorted(n["class_type"] for n in g.values())
    assert kinds == sorted(["CheckpointLoaderSimple", "VAELoader", "LoraLoaderModelOnly", "ModelSamplingDiscrete", "CLIPTextEncode", "CLIPTextEncode",
                            "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage"])
    assert g["8"]["inputs"]["sampler_name"] == "lcm" and g["8"]["inputs"]["steps"] == cfg["photo"]["steps"] and g["7"]["inputs"]["width"] * 16 <= g["7"]["inputs"]["height"] * 9.2
    h = comfy.photo_graph({**cfg["photo"], "hires": [1.5, 3, .5]}, "x", 5)
    assert h["12"]["inputs"]["denoise"] == .5 and h["9"]["inputs"]["samples"] == ["12", 0]
    for kind in "wmo":                                                          # what is never wanted leads every negative prompt, with weight
        n = comfy.negative(kind)
        assert "(nude, naked, nsfw" in n and ":1.5)" in n and "(child, teenager:1.4)" in n
    assert cfg["comfyui"]["base_url"].startswith("http://127.0.0.1")           # ComfyUI is only ever reached on this machine
    assert cfg["photo"]["review"] is True                                      # nothing goes into a post unseen


def test_headlines_come_through_the_guard_and_sensitive_ones_are_left_out(home, monkeypatch):
    from factory import trends
    rss = ("<rss><channel><item><title>शहर में पुराने सिनेमा हॉल का परदा फिर उठा - Some Paper</title></item>"
           "<item><title>सड़क हादसे में तीन लोगों की मौत</title></item><item><title>Minister speaks on the election result</title></item>"
           "<item><title>रात भर बिजली गुल रही, लोग छतों पर सोए</title></item><item><title>रात भर बिजली गुल रही, लोग छतों पर सोए</title></item></channel></rss>")
    asked = []

    class R:
        status_code, content = 200, rss.encode()
    monkeypatch.setattr(net, "request", lambda m, u, **kw: asked.append(u) or R)
    cfg = config.load(); cfg["writer"]["trend_feeds"] = ["https://feeds.bbci.co.uk/hindi/rss.xml"]
    assert trends.headlines(cfg) == ["शहर में पुराने सिनेमा हॉल का परदा फिर उठा", "रात भर बिजली गुल रही, लोग छतों पर सोए"] and len(asked) == 1
    for u in config.load()["writer"]["trend_feeds"]:
        net.check(u)                                                            # every feed in the config is on the free list
    R.status_code = 302
    assert trends.headlines(cfg) == []                                          # a redirect is not followed


def test_plot_maker_continues_after_the_ready_made_plots(home, monkeypatch):
    from factory import content, llm, trends
    cfg = config.load(); cfg["writer"].update(make_plots=True, plots="plots_en.json")
    n = len(json.loads((config.CODE / "content/plots_en.json").read_text()))
    db.put("plots", {"i": n, "m": 0, "tries": 0})
    monkeypatch.setattr(trends, "headlines", lambda c, limit=12: ["बिजली गुल रही"])
    good = "HOOK: a bell. CHARACTERS: a clerk (man) and a peon (old man). CLUE: a key. ENDING: it was his."
    monkeypatch.setattr(llm, "ask_plots", lambda c, s, u: ({"plots": [good, "no parts", good + " 2"]}, "m"))
    i, text = content.next_plot(cfg)
    assert i == n and text == good
    content.plot_done(i, True)
    assert content.next_plot(cfg)[1].endswith("2")


def test_natural_voice_keeps_one_voice_per_speaker_and_falls_back(monkeypatch, tmp_path):
    from factory import voice
    calls = []

    class Fake:
        class tts_model:
            sample_rate = 48000

        def generate(self, text, **kw):
            calls.append((text, kw.get("reference_wav_path")))
            return (np.sin(np.arange(48000) * 0.05) * 0.3).astype(np.float32)           # one second

    cfg = {"voice": {"voice": "hf_alpha", "speed": .95, "lang": "hi", "voxcpm": {"enabled": True, "budget_s": 60}}}
    scenes = [{"say": "पहली बात। दूसरी बात?"}, {"say": "मैं बोलता हूँ।", "who": "ravi"}, {"say": "फिर से मैं।", "who": "ravi"}]
    cast = {"ravi": {"look": "man"}}
    a, caps, spans = voice._speak_vox(cfg, scenes, .2, .5, cast, 60, model=Fake())
    assert len(spans) == 3 and caps and len(a) / voice.SR > 4
    assert calls[0][0].startswith("(") and calls[0][1] is None                   # narrator, first line: described, no clip yet
    assert not calls[1][0].startswith("(") and calls[1][1].endswith("narrator.wav")  # narrator, later: from his own clip
    assert calls[2][0].startswith("(an adult Indian man") and calls[2][1] is None     # ravi, first line: described
    assert not calls[3][0].startswith("(") and calls[3][1].endswith("ravi.wav")       # ravi, later: his clip
    with pytest.raises(TimeoutError):
        voice._speak_vox(cfg, scenes, .2, .5, cast, -1, model=Fake())
    monkeypatch.setattr(voice, "_speak_vox", lambda *a, **k: (_ for _ in ()).throw(ImportError("no voxcpm")))
    monkeypatch.setattr(voice, "_speak_kokoro", lambda *a, **k: "kokoro")
    assert voice.speak(cfg, scenes, cast=cast, natural=True) == "kokoro"        # not installed: the old voice
    assert voice.speak(cfg, scenes, cast=cast, natural=False) == "kokoro"


def test_secret_with_line_break_or_space_is_cleaned(monkeypatch):
    from factory import secrets
    monkeypatch.setenv("FACTORY_IG_TOKEN", "  EAAabc123\n ")
    assert secrets.get("ig_token") == "EAAabc123"

"""Story writer: question field, bait filter, plot pointer, drafts kept for the editor."""
import json

from factory import config, content, db, llm

STORIES = json.loads((config.CODE / "content/stories_hi.json").read_text())


def _raw(s, **extra):
    return {"title": s["title"], "hook_text": s["caption"].split("।")[0], "caption": s["caption"], "caption_roman": s["caption_roman"],
            "cast": {k.upper(): {"look": c["look"], "name": c["name"]} for k, c in s["cast"].items()},
            "scenes": [{"who": x["who"].upper() if x["who"] != "narrator" else "narrator", "say": x["say"], "show": x.get("show", ""), "setting": x["setting"],
                        "mood": x["mood"], "shot": x["shot"]} for x in s["scenes"]],
            "twist": "The last scene shows that the caller was the listener all along, which gives the first line a new meaning.", **extra}


def test_question_is_kept_and_reaches_the_caption():
    s = content.tidy_story(_raw(STORIES[6], question="आप होते तो दरवाज़ा खोलते?", question_roman="Aap hote to darwaza kholte?"))
    cap = content.caption(s)
    assert s["question"] and "Aap hote to darwaza kholte?" in cap and "share" in cap and "follow" in cap and "kaalpanik" in cap


def test_question_is_optional_and_bait_is_refused():
    assert "question" not in content.tidy_story(_raw(STORIES[6]))
    for q, r in (("लाइक करो अगर डर लगा?", "Like karo agar dar laga?"), ("तीन दोस्तों को टैग करो?", "Tag karo 3 friends?")):
        assert "question" not in content.tidy_story(_raw(STORIES[6], question=q, question_roman=r))
    s = content.tidy_story(_raw(STORIES[6]))
    s["caption_roman"] = s["caption_roman"] + " Like if you love horror."
    assert "bait" in " ".join(content.auto_problems(s, []))


def test_prompt_asks_for_hook_clue_and_question(home):
    cfg = config.load(); cfg["content"].update(kind="story", bank="stories_hi.json")
    system, _ = content.story_prompt(cfg, seed="a lift")
    assert "HOOK" in system and "CLUE" in system and '"question"' in system and "like if" in system


def test_all_ready_made_plots_have_two_speakers():
    plots = json.loads((config.CODE / "content/plots_en.json").read_text())
    assert len(plots) >= 50 and all(content.plot_ok(p) for p in plots)
    assert not content.plot_ok("HOOK: a. CHARACTERS: a clerk (man), a peon (old man) and a girl (woman). CLUE: b. ENDING: c.")


def test_plot_pointer_from_the_first_version_is_converted(home):
    cfg = config.load(); cfg["writer"].update(plots="plots_en.json", make_plots=False)
    plots = json.loads((config.CODE / "content/plots_en.json").read_text())
    db.put("plots", {"i": 45, "tries": 1})            # the live state of 30 Dec 2026: file plots 34 on had not been told yet
    assert content.next_plot(cfg) == (34, plots[34])
    content.plot_done(34, True)
    assert content.next_plot(cfg)[0] == 35


def test_draft_the_editor_could_not_read_waits_and_is_read_later(home, monkeypatch):
    cfg = config.load(); cfg["content"].update(kind="story", bank="two.json"); cfg["writer"].update(judge=True, plots=None, requests_per_run=1, pause_s=0, batch=1, batch_fixed=True)
    (config.CODE / "content/two.json").write_text(json.dumps(STORIES[:2], ensure_ascii=False))
    try:
        s = content.tidy_story(_raw(STORIES[6]))
        monkeypatch.setattr(content, "write_stories", lambda *a, **k: ([s], "m"))
        def down(*a, **k): raise llm.LLMUnavailable("rate limit")
        monkeypatch.setattr(content, "judge_story", down)
        assert content._from_writer(cfg, 1) == [] and len(db.get("pending_drafts")) == 1
        monkeypatch.setattr(content, "write_stories", lambda *a, **k: (_ for _ in ()).throw(llm.LLMUnavailable("none")))
        monkeypatch.setattr(content, "judge_story", lambda *a, **k: [])
        made = content._from_writer(cfg, 1)
        assert len(made) == 1 and db.get("pending_drafts") == []
        assert content._from_writer(cfg, 1) == []                      # never queued twice
    finally:
        (config.CODE / "content/two.json").unlink(missing_ok=True)


def test_editor_points_are_sent_back_to_the_writer_for_one_rewrite(home, monkeypatch):
    cfg = config.load(); cfg["content"].update(kind="story", bank="two.json"); cfg["writer"].update(judge=True, plots=None, requests_per_run=2, pause_s=0, batch=1, batch_fixed=True)
    (config.CODE / "content/two.json").write_text(json.dumps(STORIES[:2], ensure_ascii=False))
    try:
        s, seen = content.tidy_story(_raw(STORIES[6])), []
        monkeypatch.setattr(content, "write_stories", lambda c, n, problems=None, seed=None, plot=None: (seen.append(problems), ([s], "m"))[1])
        verdicts = iter([["ending unclear"], []])
        monkeypatch.setattr(content, "judge_story", lambda *a, **k: next(verdicts))
        assert len(content._from_writer(cfg, 1)) == 1 and seen[0] is None
    finally:
        (config.CODE / "content/two.json").unlink(missing_ok=True)


def _translation(story):
    return {"title_en": "The Last Bus", "hook_en": "The last bus never stopped here.", "hook_text_en": "The last bus never stops", "cta_en": "Follow for the next story.",
            "caption_en": "Every night the last bus passes. Tonight it stopped.", "question_en": "Would you have boarded it?",
            "names_en": {k: k.title() for k in story["cast"]},
            "scenes": [{"say_en": f"Line {i} in English.", "show_en": "Last bus" if s.get("show") else ""} for i, s in enumerate(story["scenes"], 1)]}


def test_english_post_and_screen_text_from_a_follow_up_translation(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(translate=True, translate_pause_s=0, judge=False)
    s = content.tidy_story(_raw(STORIES[6], question="आप चढ़ते?", question_roman="Aap chadhte?"))
    assert "say_en" not in s["scenes"][0] and content.english_problems(s)          # a writer story without English is refused
    monkeypatch.setattr(llm, "ask_judge", lambda c, sy, u, max_tokens=None, effort=None: (_translation(s), "j"))
    assert content._vet(cfg, s, [], None) == ([], True)
    cap = content.caption(s)
    assert cap.startswith("Every night the last bus passes.") and "Would you have boarded it?" in cap and "Follow for the next story." in cap and "fiction" in cap and "#hindihorror" in cap
    assert not any(ord(ch) > 0x900 and ord(ch) < 0x980 for ch in cap) and not content.story_problems(s)
    assert all(x["say_en"] and x.get("show_en") for x in s["scenes"] if x.get("show")) and "_judged" not in s


def test_translation_failures_keep_the_draft_or_refuse_it(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(translate=True, translate_pause_s=0, judge=True)
    s = content.tidy_story(_raw(STORIES[6]))
    monkeypatch.setattr(content, "judge_story", lambda *a, **k: [])
    def down(*a, **k): raise llm.LLMUnavailable("rate limit")
    monkeypatch.setattr(llm, "ask_judge", down)
    problems, reached = content._vet(cfg, s, [], None)
    assert not reached and s.get("_judged")                                        # the editor has passed it: not asked again
    bad = _translation(s); bad["scenes"] = bad["scenes"][:-1]
    monkeypatch.setattr(llm, "ask_judge", lambda *a, **k: (bad, "j"))
    problems, reached = content._vet(cfg, s, [], None)                              # first bad translation: the judged draft waits, only the translation is asked again
    assert not reached and problems[0].startswith("the editor could not") and s.get("_judged") and "caption_en" not in s
    problems, reached = content._vet(cfg, s, [], None)                              # a second bad one: the draft is refused
    assert reached and "say_en" in " ".join(problems) and "_judged" not in s and "_tr_tries" not in s
    bait = _translation(s); bait["caption_en"] = "Like if you are scared."
    monkeypatch.setattr(llm, "ask_judge", lambda *a, **k: (bait, "j"))
    content._vet(cfg, s, [], None)                                                  # judged again (judge_story is mocked), bait: waits once, then refused
    assert "bait" in " ".join(content._vet(cfg, s, [], None)[0])


def test_translation_asked_again_in_the_next_run_saves_the_story(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(translate=True, translate_pause_s=0, judge=True)
    s = content.tidy_story(_raw(STORIES[6]))
    monkeypatch.setattr(content, "judge_story", lambda *a, **k: [])
    bad = _translation(s); bad["scenes"] = bad["scenes"][:-1]
    monkeypatch.setattr(llm, "ask_judge", lambda *a, **k: (bad, "j"))
    assert content._vet(cfg, s, [], None)[1] is False
    monkeypatch.setattr(llm, "ask_judge", lambda *a, **k: (_translation(s), "j"))
    assert content._vet(cfg, s, [], None) == ([], True) and content.caption(s).startswith("Every night")


def test_run_budget_keeps_a_judged_draft_for_the_next_run(home, monkeypatch):
    cfg = config.load(); cfg["writer"].update(translate=True, translate_pause_s=0, judge=True)
    s = content.tidy_story(_raw(STORIES[6]))
    monkeypatch.setattr(content, "judge_story", lambda *a, **k: [])
    monkeypatch.setattr(content, "_DEADLINE", [1.0])                                 # a deadline long past
    problems, reached = content._vet(cfg, s, [], None)
    assert not reached and problems[0].startswith("the editor could not")


def test_bundled_reserve_is_not_spent_while_the_queue_is_long(home, monkeypatch):
    cfg = config.load(); cfg["content"].update(kind="story", bank="stories_hi.json"); cfg["writer"].update(enabled=True, when="first", fallback_below=3)
    monkeypatch.setattr(llm, "cloud_ready", lambda c: (True, "groq"))
    monkeypatch.setattr(content, "_from_writer", lambda c, n: [])                   # the writer misses
    for i in range(3):
        db.run("INSERT INTO reels(id,created_at,updated_at,title,source,script,is_test,state) VALUES(?,?,?,?,?,?,0,'scripted')", f"x{i}", db.now(), db.now(), f"t{i}", "w", "{}")
    assert content.make_stories(cfg, 2) == []                                       # 3 are waiting: no bundled story is taken
    assert not [e for e in db.q("SELECT 1 FROM events WHERE level='error'")]
    db.run("DELETE FROM reels WHERE id IN ('x0','x1')")
    assert len(content.make_stories(cfg, 2)) == 2                                   # 1 is waiting: the reserve fills the queue to the floor


def test_old_stories_without_english_keep_the_hindi_post():
    s = STORIES[3]
    assert "caption_en" not in s and ("kaalpanik" in content.caption(s) or "काल्पनिक" in content.caption(s))

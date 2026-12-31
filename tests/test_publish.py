import json
import re
import threading
from datetime import datetime, timedelta, timezone

import pytest

from factory import config, content, db, instagram, publisher
from fake_meta import Meta

NOON = datetime(2026, 12, 23, 7, 5, tzinfo=timezone.utc)  # 12:35 in Kolkata, five minutes after the first slot


@pytest.fixture()
def rig(home, monkeypatch):
    m = Meta(); cfg = config.load()
    cfg["instagram"].update(graph_base=m.url, upload_base=m.url); cfg["brand"].update(handle_expected="ahana.test", blocked_usernames=["private_person"])
    monkeypatch.setattr(publisher, "POLL_S", 0); monkeypatch.setattr(publisher, "RESCUE_POLL_S", 0); monkeypatch.setattr(publisher, "UPLOAD_RETRY_S", 0); monkeypatch.setattr(db, "now", lambda: rig_now[0].isoformat(timespec="seconds"))
    rig_now[0] = datetime.now(timezone.utc)
    bank = json.loads((config.CODE / "content/starter_scripts.json").read_text())
    for i, s in enumerate(bank[:7]):
        rid = content.save(s, "t", is_test=i < 3); v = config.OUT / f"{rid}.mp4"; v.write_bytes(b"x" * 5000)
        db.update_reel(rid, state="ready", renderer="illustrated", video_path=str(v))
    yield m, cfg
    m.srv.shutdown()


rig_now = [NOON]


def live(cfg):
    instagram.verify(cfg); publisher.go_live(cfg)


def due(monkeypatch):
    monkeypatch.setattr(publisher, "due_slot", lambda cfg, at=None: f"slot-{db.now()}")


def st(s): return db.one("SELECT COUNT(*) n FROM reels WHERE state=? AND is_test=0", s)["n"]


def test_happy_path(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); r = publisher.tick(cfg)
    assert r["did"] == "published" and len(m.posts) == 1 and m.calls == ["create", "upload", "publish"]
    assert "AI character" in m.posts[0]["caption"] and db.one("SELECT permalink p FROM reels WHERE state='published'")["p"].startswith("https://www.instagram")


def test_nothing_leaves_before_go_live(rig, monkeypatch):
    m, cfg = rig; due(monkeypatch); assert publisher.tick(cfg)["did"] == "nothing"
    instagram.verify(cfg); assert publisher.tick(cfg)["did"] == "nothing" and not m.calls


def test_go_live_needs_three_tests(rig):
    m, cfg = rig; instagram.verify(cfg); db.run("UPDATE reels SET state='failed' WHERE rowid=1")
    with pytest.raises(PermissionError, match="2 of 3"): publisher.go_live(cfg)


@pytest.mark.parametrize("change,msg", [(dict(handle_expected="private_person"), "blocked"), (dict(handle_expected="someone.else"), "cannot reach"), (dict(handle_expected=""), "handle_expected")])
def test_wrong_account_is_refused(rig, change, msg):
    m, cfg = rig; cfg["brand"].update(change)
    with pytest.raises(PermissionError, match=msg): instagram.verify(cfg)
    assert not db.get("ig_verified")


def test_missing_permission(rig):
    m, cfg = rig; m.token["scopes"] = ["instagram_basic"]
    with pytest.raises(PermissionError, match="instagram_content_publish"): instagram.verify(cfg)


@pytest.mark.parametrize("mode", ["lost_after", "500_after"])
def test_lost_answer_after_publish_never_double_posts(rig, monkeypatch, mode):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["publish"] = mode
    assert publisher.tick(cfg)["did"] == "uncertain" and len(m.posts) == 1
    r = publisher.tick(cfg)
    assert r["did"] == "published" and len(m.posts) == 1 and m.calls.count("publish") == 1


def test_lost_request_waits_then_uses_same_container(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["publish"] = "lost_before"
    assert publisher.tick(cfg)["did"] == "uncertain"
    assert publisher.tick(cfg)["did"] == "waiting" and m.calls.count("publish") == 1
    db.run("UPDATE reels SET publish_sent_at=? WHERE state='uncertain'", (rig_now[0] - timedelta(minutes=30)).isoformat())
    assert publisher.tick(cfg)["did"] == "published" and len(m.posts) == 1 and m.calls.count("create") == 1


def test_crash_between_send_and_answer(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch)
    real = instagram.Client.publish
    def boom(self, c): real(self, c); raise KeyboardInterrupt
    monkeypatch.setattr(instagram.Client, "publish", boom)
    with pytest.raises(KeyboardInterrupt): publisher.tick(cfg)
    monkeypatch.setattr(instagram.Client, "publish", real)
    assert publisher.tick(cfg)["did"] == "published" and len(m.posts) == 1


def test_upload_drop_is_retried_then_gives_up(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["upload"] = 2
    assert publisher.tick(cfg)["did"] == "published" and m.calls.count("upload") == 3 and len(m.posts) == 1   # retried inside the run
    m.fail["upload"] = 9; rig_now[0] += timedelta(hours=3)
    assert [publisher.tick(cfg)["did"] for _ in range(3)] == ["will retry", "will retry", "failed"] and len(m.posts) == 1


def test_processing_timeout_keeps_the_same_container(rig, monkeypatch):
    """Meta's 'ProcessingFailedError' after taking the file: the container finishes a moment later."""
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail.update(slow=1, finish_after=3)
    assert publisher.tick(cfg)["did"] == "published"
    assert m.calls.count("create") == 1 and m.calls.count("upload") == 1 and len(m.posts) == 1


def test_still_waiting_container_gets_the_bytes_once_more(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail.update(slow=1, finish_after=10 ** 6, resend_ok=True)
    monkeypatch.setattr(publisher, "RESCUE_POLLS", 3)
    assert publisher.tick(cfg)["did"] == "published"
    assert m.calls.count("create") == 1 and m.calls.count("upload") == 2 and len(m.posts) == 1


def test_second_send_refused_while_instagram_finishes(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail.update(slow=1, finish_after=5)
    monkeypatch.setattr(publisher, "RESCUE_POLLS", 3)     # still waiting after the first watch, done during the second
    assert publisher.tick(cfg)["did"] == "published"
    assert m.calls.count("create") == 1 and m.calls.count("upload") == 2 and len(m.posts) == 1


def test_container_that_really_failed_is_replaced(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail.update(slow=1, finish_after=1, ends="ERROR")
    assert publisher.tick(cfg)["did"] == "published" and m.calls.count("create") == 2 and len(m.posts) == 1


def test_slow_container_is_finished_by_a_later_run_without_the_file(rig, monkeypatch):
    from pathlib import Path
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail.update(slow=1, finish_after=10 ** 6)
    monkeypatch.setattr(publisher, "RESCUE_POLLS", 2); monkeypatch.setattr(publisher, "POLLS", 2)
    assert publisher.tick(cfg)["did"] == "waiting" and not m.posts
    r = db.one("SELECT * FROM reels WHERE state='publishing'")
    assert r["publish_step"] == "uploaded" and r["container_id"] and r["publish_attempts"] == 0
    Path(r["video_path"]).unlink()                        # a cloud runner keeps no video between runs
    m.containers[r["container_id"]]["polls_left"] = 1     # Instagram finishes while the later run watches
    assert publisher.tick(cfg)["did"] == "published" and m.calls.count("create") == 1 and len(m.posts) == 1


def test_container_still_processing_in_a_later_run_is_given_up(rig, monkeypatch):
    """24 Dec 2026: a container stayed 'in progress' for over twenty minutes and nothing else was posted meanwhile."""
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail.update(slow=1, finish_after=10 ** 6)
    monkeypatch.setattr(publisher, "RESCUE_POLLS", 2); monkeypatch.setattr(publisher, "POLLS", 2)
    assert publisher.tick(cfg)["did"] == "waiting" and not m.posts
    r = db.one("SELECT * FROM reels WHERE state='publishing'")
    assert publisher.tick(cfg)["did"] == "published"      # the later run: still not processed, so a new container takes the video
    assert m.calls.count("create") == 2 and len(m.posts) == 1
    assert any("given up" in e["message"] for e in db.q("SELECT message FROM events WHERE reel_id=?", r["id"]))


def test_dead_container_from_an_earlier_run_starts_again(rig, monkeypatch):
    from pathlib import Path
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail.update(slow=1, finish_after=10 ** 6)
    monkeypatch.setattr(publisher, "RESCUE_POLLS", 2); monkeypatch.setattr(publisher, "POLLS", 2)
    assert publisher.tick(cfg)["did"] == "waiting"
    r = db.one("SELECT * FROM reels WHERE state='publishing'"); m.containers[r["container_id"]]["status"] = "EXPIRED"
    Path(r["video_path"]).unlink()
    assert publisher.tick(cfg)["did"] == "will retry"     # no file here: it is made again, nothing was sent
    r2 = db.one("SELECT * FROM reels WHERE id=?", r["id"])
    assert r2["state"] == "scripted" and r2["container_id"] is None and not m.posts


def _with_teaser(rid):
    r = db.one("SELECT * FROM reels WHERE id=?", rid); t = config.OUT / f"{rid}_story.mp4"; t.write_bytes(b"y" * 3000)
    db.update_reel(rid, qa=json.dumps({"teaser": str(t), "cover_ms": 1200}))


def test_story_teaser_follows_the_reel_once(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch)
    first = db.one("SELECT id FROM reels WHERE state='ready' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")["id"]; _with_teaser(first)
    out = publisher.tick(cfg)
    assert out["did"] == "published" and out["story"]["did"] == "published" and len(m.posts) == 1 and len(m.stories) == 1
    assert publisher.story(cfg, instagram.Client(cfg), first)["did"] == "nothing" and len(m.stories) == 1      # never a second one
    rig_now[0] += timedelta(hours=3)
    out = publisher.tick(cfg)                               # the next Reel has no teaser file here
    assert out["did"] == "published" and out["story"]["did"] == "nothing" and len(m.posts) == 2 and len(m.stories) == 1


def test_story_refusal_never_touches_the_reel(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["no_stories"] = True
    first = db.one("SELECT id FROM reels WHERE state='ready' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")["id"]; _with_teaser(first)
    out = publisher.tick(cfg)
    assert out["did"] == "published" and out["story"]["did"] == "failed" and len(m.posts) == 1 and not m.stories
    assert db.one("SELECT state FROM reels WHERE id=?", first)["state"] == "published" and db.get(f"story:{first}")["state"] == "failed"
    assert publisher.story(cfg, instagram.Client(cfg), first)["did"] == "nothing"                               # one try only
    rig_now[0] += timedelta(hours=3)
    assert publisher.tick(cfg)["did"] == "published" and len(m.posts) == 2                                      # the next Reel is unaffected


def test_story_teasers_can_be_switched_off(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); cfg["instagram"]["story_teaser"] = False
    first = db.one("SELECT id FROM reels WHERE state='ready' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")["id"]; _with_teaser(first)
    assert publisher.tick(cfg)["story"]["did"] == "nothing" and not m.stories


def test_refused_is_not_retried(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["publish"] = "refused"
    assert publisher.tick(cfg)["did"] == "failed" and not m.posts


def test_expired_token_stops_everything(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["auth"] = True
    assert publisher.tick(cfg)["did"] == "will retry" and "not verified" in publisher.tick(cfg)["why"] and m.calls.count("create") == 1 and st("ready") == 4


def test_quota_and_pause(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["quota"] = 49          # Instagram allows 50 in 24 hours unless it says otherwise
    assert publisher.tick(cfg)["did"] == "nothing" and st("ready") == 4
    db.put("paused", True); assert "paused" in publisher.tick(cfg)["why"] and not m.posts


def test_the_daily_quota_is_kept_for_reels_first(rig, monkeypatch):
    """With a Reel every hour and a Story teaser after each, the 24-hour allowance gets tight: the teaser gives way."""
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["quota"] = 45
    first = db.one("SELECT id FROM reels WHERE state='ready' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")["id"]; _with_teaser(first)
    out = publisher.tick(cfg)
    assert out["did"] == "published" and out["story"]["did"] == "failed" and "kept for Reels" in out["story"]["why"] and not m.stories
    # An account that Instagram allows 100 has room for both.
    m.fail["quota_total"] = 100; m.fail["quota"] = 60; rig_now[0] += timedelta(hours=3)
    second = db.one("SELECT id FROM reels WHERE state='ready' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")["id"]; _with_teaser(second)
    out = publisher.tick(cfg)
    assert out["did"] == "published" and out["story"]["did"] == "published" and len(m.stories) == 1


def test_a_story_asks_for_the_ai_label_and_goes_without_it_only_if_refused(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch)
    first = db.one("SELECT id FROM reels WHERE state='ready' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")["id"]; _with_teaser(first)
    assert publisher.tick(cfg)["story"]["did"] == "published"
    assert [c["ai"] for c in m.containers.values() if c.get("story")] == ["true"] and not db.get("story_no_ai_label")
    m.fail["story_no_ai"] = True; rig_now[0] += timedelta(hours=3)
    second = db.one("SELECT id FROM reels WHERE state='ready' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")["id"]; _with_teaser(second)
    assert publisher.tick(cfg)["story"]["did"] == "published" and len(m.stories) == 2 and db.get("story_no_ai_label")
    assert [c["ai"] for c in m.containers.values() if c.get("story")] == ["true", None]


def test_parallel_ticks_post_once(rig, monkeypatch):
    m, cfg = rig; live(cfg); rig_now[0] = NOON; out = []
    ts = [threading.Thread(target=lambda: out.append(publisher.tick(cfg, NOON)["did"])) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert out.count("published") == 1 and len(m.posts) == 1


def test_schedule_over_three_days(rig):
    m, cfg = rig; live(cfg); at = datetime(2026, 12, 22, 18, 30, tzinfo=timezone.utc); posted = []
    for _ in range(3 * 24 * 6):
        rig_now[0] = at
        if publisher.tick(cfg, at)["did"] == "published": posted.append((at + timedelta(hours=5.5)).strftime("%d %H:%M"))
        at += timedelta(minutes=10)
    assert posted == ["23 12:30", "23 19:30", "24 12:30", "24 19:30"]
    caps = [p["caption"] for p in m.posts]; assert len(set(caps)) == 4


def test_missed_slot_only_within_grace(rig):
    m, cfg = rig
    assert publisher.due_slot(cfg, NOON + timedelta(minutes=170)) and not publisher.due_slot(cfg, NOON + timedelta(minutes=190))


def test_token_never_logged(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["upload"] = 1; publisher.tick(cfg)
    db.log("x", "Authorization: Bearer EAAabcdefghijklmnopqrstuvwxyz1234 access_token=secretvalue&x=1")
    text = (config.LOGS / "factory.log").read_text() + json.dumps(db.q("SELECT * FROM events") + db.q("SELECT * FROM reels"))
    assert "testtoken" not in text and "secretvalue" not in text and "EAAabc" not in text


def test_switching_renderer_needs_new_tests(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); cfg["renderer"] = "comfyui"
    assert "only 0 of 3" in publisher.tick(cfg)["why"] and not m.calls


def test_tests_can_be_queued_on_request_and_post_once(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch)
    assert publisher.queue_tests(cfg) == 3 and not publisher.gates(cfg)
    cfg["llm"]["enabled"] = False; content.make_scripts(cfg, 12)       # the same scripts must not be stored again
    db.run("UPDATE reels SET state='ready', renderer='illustrated', video_path=(SELECT video_path FROM reels WHERE video_path IS NOT NULL LIMIT 1) WHERE state='scripted'")
    for _ in range(14):
        rig_now[0] += timedelta(hours=3); publisher.tick(cfg)
    caps = [p["caption"] for p in m.posts]
    assert len(caps) == 12 and len(set(caps)) == 12


def test_cloud_cycles_post_tests_first_then_new_reels_without_duplicates(rig, monkeypatch, tmp_path):
    """Simulates GitHub Actions: only the database survives between runs."""
    from factory import pipeline, render
    m, cfg = rig
    db.run("DELETE FROM reels")
    cfg["llm"]["enabled"] = False
    monkeypatch.setenv("FACTORY_LIVE", "true"); monkeypatch.setenv("FACTORY_POST_TESTS", "true")
    monkeypatch.setattr(pipeline.identity, "check", lambda c: {"ok": True, "problems": []})
    rendered = []
    def fake_render(c, rid):
        v = config.OUT / f"{rid}.mp4"; v.parent.mkdir(parents=True, exist_ok=True); v.write_bytes(b"x" * 4000); rendered.append(rid)
        db.update_reel(rid, state="ready", renderer=c["renderer"], video_path=str(v)); return True
    monkeypatch.setattr(render, "render_reel", fake_render)
    real_due = publisher.due_slot
    at = [datetime(2026, 12, 24, 7, 5, tzinfo=timezone.utc)]
    monkeypatch.setattr(publisher, "due_slot", lambda c, a=None: real_due(c, at[0]))
    real_tick = publisher.tick
    monkeypatch.setattr(publisher, "tick", lambda c, a=None, client=None: real_tick(c, at[0]))
    for i in range(10):                                   # five days, two slots a day
        rig_now[0] = at[0]
        r = pipeline.cloud_run(cfg)
        assert r["publish"]["did"] == "published", r
        for f in config.OUT.glob("*.mp4"): f.unlink()     # the runner is thrown away
        at[0] += timedelta(hours=7 if i % 2 == 0 else 17)
    caps = [p["caption"] for p in m.posts]
    assert len(caps) == 10 and len(set(caps)) == 10
    assert [db.one("SELECT title t FROM reels WHERE media_id=?", f"m{i}")["t"] for i in (1, 2, 3)] == ["First five minutes", "Ask AI for the bad version", "The two line plan"]
    assert len(rendered) == 12                            # three tests once (the first is posted from that render), then one render per post


def test_cloud_run_keeps_a_slow_container_between_runs(rig, monkeypatch):
    """GitHub Actions: the video is gone after the run, the container Instagram is processing is not."""
    from factory import pipeline, render
    m, cfg = rig
    cfg["llm"]["enabled"] = False; db.put("cloud_tests_ok:illustrated", True); db.put("fix_processing_v1", True)
    db.run("DELETE FROM reels WHERE is_test=1")
    monkeypatch.setenv("FACTORY_LIVE", "true")
    monkeypatch.setattr(pipeline.identity, "check", lambda c: {"ok": True, "problems": []})
    rendered = []
    def fake_render(c, rid):
        v = config.OUT / f"{rid}.mp4"; v.parent.mkdir(parents=True, exist_ok=True); v.write_bytes(b"x" * 4000); rendered.append(rid)
        db.update_reel(rid, state="ready", renderer=c["renderer"], video_path=str(v)); return True
    monkeypatch.setattr(render, "render_reel", fake_render)
    real_due, real_tick, at = publisher.due_slot, publisher.tick, [datetime(2026, 12, 24, 7, 5, tzinfo=timezone.utc)]
    monkeypatch.setattr(publisher, "due_slot", lambda c, a=None: real_due(c, at[0]))
    monkeypatch.setattr(publisher, "tick", lambda c, a=None, client=None: real_tick(c, at[0]))
    monkeypatch.setattr(publisher, "RESCUE_POLLS", 2); monkeypatch.setattr(publisher, "POLLS", 2)
    m.fail.update(slow=1, finish_after=10 ** 6); rig_now[0] = at[0]
    assert pipeline.cloud_run(cfg)["publish"]["did"] == "waiting"
    for f in config.OUT.glob("*.mp4"): f.unlink()         # the runner is thrown away
    cid = db.one("SELECT container_id c FROM reels WHERE state='publishing'")["c"]; m.containers[cid]["polls_left"] = 1
    at[0] += timedelta(minutes=40); rig_now[0] = at[0]; n = len(rendered)
    assert pipeline.cloud_run(cfg)["publish"]["did"] == "published"
    assert len(m.posts) == 1 and m.calls.count("create") == 1 and len(rendered) == n      # same container, nothing rendered again


def test_cloud_run_gives_up_a_stuck_container_and_posts_in_the_same_run(rig, monkeypatch):
    """The container never finishes and the runner kept no video: the next run makes the video again and posts it itself."""
    from factory import pipeline, render
    m, cfg = rig
    cfg["llm"]["enabled"] = False; db.put("cloud_tests_ok:illustrated", True); db.put("fix_processing_v1", True)
    db.run("DELETE FROM reels WHERE is_test=1")
    monkeypatch.setenv("FACTORY_LIVE", "true")
    monkeypatch.setattr(pipeline.identity, "check", lambda c: {"ok": True, "problems": []})
    rendered = []
    def fake_render(c, rid):
        v = config.OUT / f"{rid}.mp4"; v.parent.mkdir(parents=True, exist_ok=True); v.write_bytes(b"x" * 4000); rendered.append(rid)
        db.update_reel(rid, state="ready", renderer=c["renderer"], video_path=str(v)); return True
    monkeypatch.setattr(render, "render_reel", fake_render)
    real_due, real_tick, at = publisher.due_slot, publisher.tick, [datetime(2026, 12, 24, 7, 5, tzinfo=timezone.utc)]
    monkeypatch.setattr(publisher, "due_slot", lambda c, a=None: real_due(c, at[0]))
    monkeypatch.setattr(publisher, "tick", lambda c, a=None, client=None: real_tick(c, at[0]))
    monkeypatch.setattr(publisher, "RESCUE_POLLS", 2); monkeypatch.setattr(publisher, "POLLS", 2)
    m.fail.update(slow=1, finish_after=10 ** 6); rig_now[0] = at[0]
    assert pipeline.cloud_run(cfg)["publish"]["did"] == "waiting"
    stuck = db.one("SELECT id, container_id c FROM reels WHERE state='publishing'")
    for f in config.OUT.glob("*.mp4"): f.unlink()         # the runner is thrown away
    at[0] += timedelta(minutes=20); rig_now[0] = at[0]; n = len(rendered)
    out = pipeline.cloud_run(cfg)
    assert out["publish"]["did"] == "published" and out["publish"]["reel"] == stuck["id"]      # the same story, in this run
    assert len(m.posts) == 1 and m.calls.count("create") == 2 and len(rendered) == n + 1       # a new container, the video made once more
    assert db.one("SELECT state s FROM reels WHERE id=?", stuck["id"])["s"] == "published"


def test_a_video_stuck_twice_goes_to_the_back_and_the_next_story_is_posted(rig, monkeypatch):
    """24 Dec 2026: Instagram did not finish one video in two containers; the stories behind it must not wait for a third."""
    from factory import pipeline, render
    m, cfg = rig
    cfg["llm"]["enabled"] = False; db.put("cloud_tests_ok:illustrated", True); db.put("fix_processing_v1", True)
    db.run("DELETE FROM reels WHERE is_test=1")
    monkeypatch.setenv("FACTORY_LIVE", "true")
    monkeypatch.setattr(pipeline.identity, "check", lambda c: {"ok": True, "problems": []})
    def fake_render(c, rid):
        v = config.OUT / f"{rid}.mp4"; v.parent.mkdir(parents=True, exist_ok=True); v.write_bytes(b"x" * 4000)
        db.update_reel(rid, state="ready", renderer=c["renderer"], video_path=str(v)); return True
    monkeypatch.setattr(render, "render_reel", fake_render)
    real_due, real_tick, at = publisher.due_slot, publisher.tick, [datetime(2026, 12, 24, 7, 5, tzinfo=timezone.utc)]
    monkeypatch.setattr(publisher, "due_slot", lambda c, a=None: real_due(c, at[0]))
    monkeypatch.setattr(publisher, "tick", lambda c, a=None, client=None: real_tick(c, at[0]))
    monkeypatch.setattr(publisher, "RESCUE_POLLS", 2); monkeypatch.setattr(publisher, "POLLS", 2)

    def run(minutes):
        for f in config.OUT.glob("*.mp4"): f.unlink()     # the runner is thrown away
        at[0] += timedelta(minutes=minutes); rig_now[0] = at[0]
        return pipeline.cloud_run(cfg)["publish"]
    m.fail.update(slow=2, finish_after=10 ** 6); rig_now[0] = at[0]      # Instagram finishes neither the first nor the second container
    assert pipeline.cloud_run(cfg)["publish"]["did"] == "waiting"
    first = db.one("SELECT id FROM reels WHERE state='publishing'")["id"]
    assert run(20)["did"] == "waiting"                    # given up once: the same video again, and it is stuck again
    assert db.one("SELECT id FROM reels WHERE state='publishing'")["id"] == first and m.calls.count("create") == 2
    out = run(20)                                          # stuck twice: to the back of the queue, and the next story goes out in this run
    assert out["did"] == "published" and out["reel"] != first and len(m.posts) == 1
    again = db.one("SELECT state, container_id c, error e FROM reels WHERE id=?", first)
    assert again["state"] == "scripted" and again["c"] is None and "back of the queue" in again["e"]
    assert db.one("SELECT id FROM reels WHERE is_test=0 AND state='scripted' ORDER BY created_at DESC, rowid DESC LIMIT 1")["id"] == first


def test_a_run_github_starts_late_still_posts(rig, monkeypatch):
    """Scheduled runs come when GitHub chooses. One that arrives outside every slot is used anyway."""
    m, cfg = rig; live(cfg)
    early = datetime(2026, 12, 24, 0, 40, tzinfo=timezone.utc)                 # 06:10 IST: no fixed slot is due
    rig_now[0] = early
    assert publisher.due_slot(cfg, early) is None                              # a run started by hand keeps to the slots
    monkeypatch.setenv("FACTORY_FLEXIBLE", "true")
    assert publisher.due_slot(cfg, datetime(2026, 12, 23, 21, 0, tzinfo=timezone.utc)) is None    # 02:30 IST: outside the posting hours
    assert publisher.due_slot(cfg, early).startswith("flex-")
    assert publisher.tick(cfg, early)["did"] == "published" and len(m.posts) == 1
    soon = early + timedelta(minutes=30); rig_now[0] = soon
    assert publisher.due_slot(cfg, soon) is None and publisher.tick(cfg, soon)["did"] == "nothing"   # the gap still applies
    later = early + timedelta(hours=2); rig_now[0] = later
    assert publisher.tick(cfg, later)["did"] == "published" and len(m.posts) == 2


def test_post_now_respects_gap_and_daily_limit(rig, monkeypatch):
    m, cfg = rig; live(cfg); monkeypatch.setenv("FACTORY_POST_NOW", "true")
    at = datetime(2026, 12, 23, 10, 45, tzinfo=timezone.utc); rig_now[0] = at        # 16:15 IST, no slot due
    assert publisher.tick(cfg, at)["did"] == "published"
    assert publisher.tick(cfg, at + timedelta(minutes=5))["did"] == "nothing" and len(m.posts) == 1


def test_full_days_from_the_real_config(rig, monkeypatch):
    """The shipped schedule: a run shortly after every slot posts one story, none twice, until the stories run out."""
    import yaml
    from factory import pipeline, render
    m, cfg = rig
    real = yaml.safe_load((config.CODE / "config/config.yaml").read_text())
    cfg["schedule"], cfg["content"], cfg["llm"]["enabled"] = real["schedule"], real["content"], False
    db.run("DELETE FROM reels"); db.put("cloud_tests_ok:illustrated", True)
    m.fail["quota"] = 0          # the fake counts every post ever made, not the last 24 hours; the quota has its own tests
    monkeypatch.setenv("FACTORY_LIVE", "true")
    monkeypatch.setattr(pipeline.identity, "check", lambda c: {"ok": True, "problems": []})
    def fake_render(c, rid):
        v = config.OUT / f"{rid}.mp4"; v.parent.mkdir(parents=True, exist_ok=True); v.write_bytes(b"x" * 4000)
        db.update_reel(rid, state="ready", renderer=c["renderer"], video_path=str(v)); return True
    monkeypatch.setattr(render, "render_reel", fake_render)
    real_due, real_tick, at = publisher.due_slot, publisher.tick, [None]
    monkeypatch.setattr(publisher, "due_slot", lambda c, a=None: real_due(c, at[0]))
    monkeypatch.setattr(publisher, "tick", lambda c, a=None, client=None: real_tick(c, at[0]))
    posted, per, total = [], len(real["schedule"]["slots"]), len(json.loads((config.CODE / "content" / real["content"]["bank"]).read_text()))
    assert real["schedule"]["max_per_day"] >= per
    for day in (24, 25, 26):
        for x in publisher.slots(cfg, datetime(2026, 12, day)):
            at[0] = (x + timedelta(minutes=12)).astimezone(timezone.utc); rig_now[0] = at[0]   # a run that starts a little late
            if pipeline.cloud_run(cfg)["publish"]["did"] == "published": posted.append(day)
    want, left = [], total
    for day in (24, 25, 26):      # slots from before the schedule came into use do not count
        n = min(left, per, sum(x >= publisher._dt(real["schedule"]["starts"]) for x in publisher.slots(cfg, datetime(2026, 12, day))))
        want += [day] * n; left -= n
    assert posted == want and len(posted) == total - left
    caps = [p["caption"] for p in m.posts]
    assert len(set(caps)) == len(posted) and all("kaalpanik" in c and not re.search("[\u0900-\u097F]", c) for c in caps)   # captions are Hindi in Latin letters


def test_switched_off_copy_never_posts(rig, monkeypatch, tmp_path):
    """A second copy of the factory (a staging or a new repository) must stay silent until it is switched on."""
    m, cfg = rig; live(cfg); due(monkeypatch)
    monkeypatch.setattr(publisher, "LIVE_FILE", tmp_path / "live")
    monkeypatch.setenv("FACTORY_LIVE", "false")
    assert any("switched off" in g for g in publisher.gates(cfg)) and publisher.tick(cfg)["did"] == "nothing" and not m.posts
    # ...and it is switched on by a commit that adds the file .github/live
    (tmp_path / "live").write_text("on\n")
    assert publisher.switched_on() and not any("switched off" in g for g in publisher.gates(cfg))
    monkeypatch.delenv("FACTORY_IG_TOKEN")
    assert any("no Instagram token" in g for g in publisher.gates(cfg)) and publisher.tick(cfg)["did"] == "nothing" and not m.posts


def test_blocked_accounts_can_be_listed_without_their_names(rig):
    import hashlib
    m, cfg = rig
    cfg["brand"].update(blocked_usernames=[], blocked_username_hashes=[hashlib.sha256(b"private_person").hexdigest()])
    assert instagram.is_blocked(cfg, "@Private_Person") and not instagram.is_blocked(cfg, "ahana.test")
    with pytest.raises(PermissionError, match="blocked"):
        instagram.verify(cfg, "private_person")


THIRTEEN = {"timezone": "Asia/Kolkata", "max_per_day": 13, "min_gap_minutes": 60, "slot_grace_minutes": 300, "night_cutoff": "01:00", "engine": "builtin",
            "slots": ["05:30", "07:00", "08:30", "10:00", "11:30", "13:00", "14:30", "16:00", "17:30", "19:00", "20:30", "22:00", "23:30"]}


def test_the_next_run_waits_until_the_next_open_slot(rig, monkeypatch):
    """Which timer a finished run hands to the next one."""
    import yaml
    m, cfg = rig; live(cfg)
    cfg["schedule"] = dict(THIRTEEN)
    at = lambda h, mi, d=24: datetime(2026, 12, d, h, mi, tzinfo=timezone.utc)
    db.run("UPDATE reels SET published_at=NULL, publish_sent_at=NULL, slot=NULL")
    assert publisher.next_post_time(cfg, at(3, 10)) == at(3, 10)            # 08:40 IST: slots are open, post now
    # A run that ends while a post is overdue could not post. It is tried again soon, then less and less often,
    # and never sooner than the shortest timer.
    assert publisher.next_wait(cfg, at(0, 5)) == "wait-15"                  # 05:35 IST, five minutes late
    assert publisher.next_wait(cfg, at(0, 30)) == "wait-45"                 # half an hour late
    assert publisher.next_wait(cfg, at(3, 10)) == "wait-75"                 # hours late: a standing problem
    rid = db.one("SELECT id FROM reels WHERE is_test=0 LIMIT 1")["id"]
    for slot in ("05:30", "07:00", "08:30"):
        db.run("INSERT INTO reels (id,title,script,source,state,slot,published_at,created_at,updated_at) SELECT ?,title,script,source,'published',?,?,created_at,updated_at FROM reels WHERE id=?",
               f"x{slot}", f"2026-12-24T{slot}+05:30", at(3, 9).isoformat(timespec="seconds"), rid)
    assert publisher.next_post_time(cfg, at(3, 12)) == at(4, 30)            # next open slot is 10:00 IST
    assert publisher.next_wait(cfg, at(3, 12)) == "wait-75"                 # wakes about three minutes early
    assert publisher.next_wait(cfg, at(3, 14)) == "wait-45"                 # 76 minutes left: 75 would leave no time to set up
    assert publisher.next_wait(cfg, at(4, 0)) == "wait-15"
    assert publisher.next_wait(cfg, at(4, 18)) == "wait-15"                 # 12 minutes left: the ending run does this post itself
    db.run("UPDATE reels SET published_at=? WHERE id LIKE 'x%'", at(18, 9).isoformat(timespec="seconds"))
    for slot in ("10:00", "11:30", "13:00", "14:30", "16:00", "17:30", "19:00", "20:30", "22:00", "23:30"):
        db.run("INSERT INTO reels (id,title,script,source,state,slot,published_at,created_at,updated_at) SELECT ?,title,script,source,'published',?,?,created_at,updated_at FROM reels WHERE id=?",
               f"y{slot}", f"2026-12-24T{slot}+05:30", at(18, 9).isoformat(timespec="seconds"), rid)
    assert publisher.next_post_time(cfg, at(18, 12)) == at(0, 0, 25)        # the day is full: tomorrow 05:30 IST
    assert publisher.next_wait(cfg, at(18, 12)) == "wait-330"



def test_a_day_that_lost_four_hours_still_ends_with_thirteen_posts(rig, monkeypatch):
    """Missed slots stay open for a while and are posted an hour apart until the day is back on time."""
    import yaml
    from zoneinfo import ZoneInfo
    m, cfg = rig; live(cfg)
    cfg["schedule"] = dict(THIRTEEN)
    monkeypatch.delenv("FACTORY_FLEXIBLE", raising=False); monkeypatch.delenv("FACTORY_POST_NOW", raising=False)
    ist = lambda h, mi: datetime(2026, 12, 24, h, mi, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    db.run("UPDATE reels SET published_at=NULL, publish_sent_at=NULL, slot=NULL")
    rid = db.one("SELECT id FROM reels WHERE is_test=0 LIMIT 1")["id"]
    posted = []

    def post(slot, when):
        posted.append((slot, when))
        db.run("INSERT INTO reels (id,title,script,source,state,slot,published_at,created_at,updated_at) SELECT ?,title,script,source,'published',?,?,created_at,updated_at FROM reels WHERE id=?",
               f"z{len(posted)}", slot, when.isoformat(timespec="seconds"), rid)

    for h, mi in ((5, 30), (7, 0), (8, 30)):                                # the morning went as planned
        post(f"2026-12-24T{h:02d}:{mi:02d}+05:30", ist(h, mi) + timedelta(minutes=7))
    t = ist(13, 10)                                                         # then nothing ran until 13:10
    while t < ist(23, 59):
        slot = publisher.due_slot(cfg, t)
        if slot:
            post(slot, t + timedelta(minutes=7)); t += timedelta(minutes=8)   # a run takes about eight minutes
        t = max(publisher.next_post_time(cfg, t), t + timedelta(minutes=1))
    assert len(posted) == 13 and len({s for s, _ in posted}) == 13
    gaps = [(b[1] - a[1]).total_seconds() / 60 for a, b in zip(posted, posted[1:])]
    assert min(gaps) >= 60                                                  # never closer together than the minimum gap
    assert posted[-1][0] == "2026-12-24T23:30+05:30" and posted[-1][1] < ist(23, 45)   # back on time by the last slot


def test_nothing_is_caught_up_in_the_middle_of_the_night(rig, monkeypatch):
    """Yesterday's missed slots may still go out shortly after midnight, but not at three in the morning."""
    import yaml
    from zoneinfo import ZoneInfo
    m, cfg = rig; live(cfg)
    cfg["schedule"] = dict(THIRTEEN)
    monkeypatch.delenv("FACTORY_FLEXIBLE", raising=False); monkeypatch.delenv("FACTORY_POST_NOW", raising=False)
    ist = lambda d, h, mi: datetime(2026, 12, d, h, mi, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    db.run("UPDATE reels SET published_at=NULL, publish_sent_at=NULL, slot=NULL")
    rid = db.one("SELECT id FROM reels WHERE is_test=0 LIMIT 1")["id"]
    db.run("INSERT INTO reels (id,title,script,source,state,slot,published_at,created_at,updated_at) SELECT 'n1',title,script,source,'published',?,?,created_at,updated_at FROM reels WHERE id=?",
           "2026-12-23T20:30+05:30", ist(23, 21, 0).isoformat(timespec="seconds"), rid)
    # 23:30 on the 23rd was missed. Twenty minutes past midnight it is still posted...
    assert publisher.due_slot(cfg, ist(24, 0, 20)) == "2026-12-23T22:00+05:30"
    # ...at 02:40 it is not, and the next post is the first slot of the new day.
    assert publisher.due_slot(cfg, ist(24, 2, 40)) is None
    assert publisher.next_post_time(cfg, ist(24, 2, 40)) == ist(24, 5, 30)
    assert publisher.next_wait(cfg, ist(24, 2, 40)) == "wait-75"
    # The owner can still ask for one post right now.
    monkeypatch.setenv("FACTORY_POST_NOW", "true")
    assert publisher.due_slot(cfg, ist(24, 2, 40)).startswith("manual-")


def test_one_reel_every_hour_with_the_shipped_schedule(rig, monkeypatch):
    """The chain of runs as it really goes: wake before the hour, post, hand over to a 45-minute timer."""
    import yaml
    from zoneinfo import ZoneInfo
    m, cfg = rig; live(cfg)
    # The mechanics of an hourly schedule (the shipped one is four a day since 26 Dec 2026; this test keeps the hourly case covered).
    cfg["schedule"] = {**yaml.safe_load((config.CODE / "config/config.yaml").read_text())["schedule"], "slots": [f"{h:02d}:00" for h in range(24)], "max_per_day": 24, "min_gap_minutes": 40, "slot_grace_minutes": 300, "starts": "2026-12-24T03:45+05:30"}
    assert len(cfg["schedule"]["slots"]) == cfg["schedule"]["max_per_day"] == 24 and cfg["schedule"]["min_gap_minutes"] < 60
    monkeypatch.delenv("FACTORY_FLEXIBLE", raising=False); monkeypatch.delenv("FACTORY_POST_NOW", raising=False)
    IST = ZoneInfo("Asia/Kolkata")
    ist = lambda d, h, mi: datetime(2026, 12, d, h, mi, tzinfo=IST).astimezone(timezone.utc)
    db.run("UPDATE reels SET published_at=NULL, publish_sent_at=NULL, slot=NULL")
    rid = db.one("SELECT id FROM reels WHERE is_test=0 LIMIT 1")["id"]
    posted = []

    def post(slot, when):
        posted.append((slot, when))
        db.run("INSERT INTO reels (id,title,script,source,state,slot,published_at,created_at,updated_at) SELECT ?,title,script,source,'published',?,?,created_at,updated_at FROM reels WHERE id=?",
               f"h{len(posted)}", slot, when.astimezone(timezone.utc).isoformat(timespec="seconds"), rid)   # the database keeps UTC

    post("manual-2026-12-23T21:07+00:00", ist(24, 2, 46))                    # the one post made by hand that night
    t = ist(24, 3, 57)                                                       # a run wakes three minutes before the hour
    while t < ist(26, 0, 0):
        t = publisher.next_post_time(cfg, t)                                 # ...and sleeps until the slot
        slot = publisher.due_slot(cfg, t)
        assert slot and slot.endswith(":00+05:30"), (t, slot)
        post(slot, t + timedelta(minutes=8, seconds=30))
        end = t + timedelta(minutes=9, seconds=30)
        assert publisher.next_wait(cfg, end) == "wait-45"                    # 50 minutes to go: the 45-minute timer
        t = end + timedelta(minutes=46, seconds=30)                          # timer, then about a minute to set up
    day = lambda d: [w for s, w in posted if w.astimezone(IST).day == d]
    assert len(day(24)) == 21 and len(day(25)) == 24                         # 04:00 to 23:00 plus the one by hand; then a full day
    assert all(w.astimezone(IST).minute == 8 for s, w in posted[1:])         # every one of them about eight minutes past the hour



def test_insights_are_collected_rarely_and_never_stop_a_run(rig):
    from factory import db, pipeline
    m, cfg = rig
    db.run("INSERT INTO reels(id,created_at,updated_at,title,source,script,is_test,state,media_id,published_at) VALUES('r1',?,?,'T','s','{}',0,'published','m1',?)", db.now(), db.now(), db.now())

    class C:
        calls = 0
        def insights(self, media):
            C.calls += 1
            return {"views": 120, "reach": 90, "shares": 4}
    assert pipeline.collect_insights(cfg, C()) == 1 and db.get("insights:r1")["reach"] == 90
    assert pipeline.collect_insights(cfg, C()) == 0 and C.calls == 1                   # not again within six hours
    db.put("insights_at", None)

    class Denied:
        def insights(self, media):
            raise PermissionError("the token has no permission to read insights")
    assert pipeline.collect_insights(cfg, Denied()) == 0                                # a log line, no exception
    assert "insights not read" in db.q("SELECT message FROM events ORDER BY id DESC LIMIT 1")[0]["message"]
    assert "How the last Reels did" in pipeline.status_markdown(cfg)


def test_facebook_copy_is_tried_once_and_never_breaks_instagram(rig, tmp_path, monkeypatch):
    from factory import db, facebook
    m, cfg = rig
    cfg["facebook"] = {"enabled": True}
    vid = tmp_path / "v.mp4"; vid.write_bytes(b"x")
    db.put("live", True); db.put("paused", False); db.put("ig_account", {"id": "ig1"})
    db.run("INSERT INTO reels(id,created_at,updated_at,title,source,script,is_test,state,video_path) VALUES('r9',?,?,'T','s',?,0,'published',?)",
           db.now(), db.now(), json.dumps({"title": "T", "caption": "c", "hashtags": []}), str(vid))

    class NoPerm:
        def call(self, method, path, **kw):
            raise facebook.ApiError(403, {"message": "(#200) requires pages_manage_posts permission"})
    out = facebook.crosspost(cfg, NoPerm(), "r9")
    assert out["did"] == "failed" and db.get("facebook:r9")["state"] == "failed"
    assert facebook.crosspost(cfg, NoPerm(), "r9") == {"did": "nothing"}                  # not again
    cfg["facebook"] = {"enabled": False}
    assert facebook.crosspost(cfg, NoPerm(), "r8") == {"did": "nothing"}


def test_older_reels_are_copied_to_the_page_a_few_at_a_time_and_only_once(rig, monkeypatch):
    from factory import db, facebook, net
    m, cfg = rig
    cfg["facebook"] = {"enabled": True}
    db.put("live", True); db.put("paused", False); db.put("ig_account", {"id": "ig1"})
    for i in range(3):
        db.run("INSERT INTO reels(id,created_at,updated_at,title,source,script,is_test,state,media_id,published_at) VALUES(?,?,?,'T','s',?,0,'published',?,?)",
               f"o{i}", db.now(), db.now(), json.dumps({"title": "T", "caption": "c", "cta": "f", "hashtags": []}), f"m{i}", f"2026-12-2{i}T10:00:00+00:00")
    db.put("facebook:o2", {"state": "published"})                       # this one is already on the Page
    seen = []

    class Meta:
        def call(self, method, path, **kw):
            if path == "me/accounts":
                return {"data": [{"id": "p1", "name": "Ahana Vey", "access_token": "PT", "instagram_business_account": {"id": "ig1"}}]}
            if kw.get("fields") == "media_url":
                return {"media_url": f"https://cdn.example/{path}.mp4"}
            seen.append((path, kw.get("upload_phase")))
            return {"upload_url": "https://rupload.facebook.com/x", "video_id": "v1"} if kw.get("upload_phase") == "start" else {"success": True}

    class Resp:
        ok = True; status_code = 200; text = ""
        def json(self): return {"success": True}
    sent = []
    class Dl(Resp):
        content = b"v" * 20000
    monkeypatch.setattr(net, "request", lambda method, url, **kw: (sent.append(url) if method == "GET" else None, Dl())[1])
    monkeypatch.setattr(facebook, "Client", type("C", (), {"__new__": lambda cls, *a, **k: Meta()}))
    out = facebook.backfill(cfg, Meta(), limit=5)
    assert out["n"] == 2 and sent == ["https://cdn.example/m0.mp4", "https://cdn.example/m1.mp4"] or sorted(sent) == ["https://cdn.example/m0.mp4", "https://cdn.example/m1.mp4"]
    assert db.get("facebook:o0")["state"] == "published" and db.get("facebook:o1")["state"] == "published"
    assert facebook.backfill(cfg, Meta(), limit=5)["n"] == 0                  # nothing is copied twice


# ---------------------------------------------------------------- two Reels a day (30 Dec 2026)
def _two(cfg):
    """The schedule and content settings of the real config/config.yaml (the fixture's local.yaml overrides them for the other tests)."""
    import yaml
    real = yaml.safe_load((config.CODE / "config" / "config.yaml").read_text())
    cfg["schedule"] = {**real["schedule"], "starts": None}; cfg["content"] = real["content"]
    return cfg["schedule"]


def test_configured_schedule_is_two_reels_a_day(rig):
    from zoneinfo import ZoneInfo
    m, cfg = rig; s = _two(cfg)
    assert s["slots"] == ["08:00", "19:00"] and s["max_per_day"] == 2
    s["starts"] = json.loads(json.dumps(__import__("yaml").safe_load((config.CODE / "config" / "config.yaml").read_text())["schedule"], default=str))["starts"]
    tz = ZoneInfo(s["timezone"]); xs = publisher.slots(cfg, datetime(2026, 12, 31))
    gap = (xs[1] - xs[0]).total_seconds() / 60
    assert s["slot_grace_minutes"] < gap and s["min_gap_minutes"] < gap          # a late morning post can never swallow the evening slot
    assert s["slot_grace_minutes"] + s["min_gap_minutes"] < gap
    assert publisher._dt(s["starts"]).astimezone(tz) < xs[0]
    assert cfg["content"]["reels_per_day"] == 2 and cfg["content"]["stories_ahead"] >= 2 and cfg["content"]["buffer_target"] >= cfg["content"]["reels_per_day"]


def test_two_slots_never_post_a_third_or_double_the_evening(rig, monkeypatch):
    from zoneinfo import ZoneInfo
    m, cfg = rig; _two(cfg)
    for v in ("FACTORY_FLEXIBLE", "FACTORY_POST_NOW"): monkeypatch.delenv(v, raising=False)
    ist = lambda h, mi, d=31: datetime(2026, 12, d, h, mi, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    db.run("UPDATE reels SET published_at=NULL, publish_sent_at=NULL, slot=NULL")
    assert publisher.due_slot(cfg, ist(7, 59)) is None
    assert publisher.due_slot(cfg, ist(8, 0)).startswith("2026-12-31T08:00")
    assert publisher.due_slot(cfg, ist(11, 59)).startswith("2026-12-31T08:00")     # a morning run that woke late still posts
    assert publisher.due_slot(cfg, ist(15, 59)).startswith("2026-12-31T08:00")     # a dead chain that came back at lunch still posts the morning Reel
    assert publisher.due_slot(cfg, ist(16, 1)) is None                             # ...but never in the evening's own hours
    assert publisher.due_slot(cfg, ist(19, 0)).startswith("2026-12-31T19:00")
    rid = db.one("SELECT id FROM reels WHERE is_test=0 LIMIT 1")["id"]
    for slot, at in (("08:00", ist(8, 3)), ("19:00", ist(19, 3))):
        db.run("INSERT INTO reels (id,title,script,source,state,slot,published_at,created_at,updated_at) SELECT ?,title,script,source,'published',?,?,created_at,updated_at FROM reels WHERE id=?",
               f"p{slot}", f"2026-12-31T{slot}+05:30", at.isoformat(timespec="seconds"), rid)
    assert publisher.due_slot(cfg, ist(19, 30)) is None and publisher.due_slot(cfg, ist(22, 0)) is None     # the day is full
    assert publisher.next_post_time(cfg, ist(19, 30)) == datetime(2027, 1, 1, 8, 0, tzinfo=ZoneInfo("Asia/Kolkata"))                                         # next: tomorrow's morning


def test_next_wait_with_long_gaps_and_owner_timers(rig):
    from zoneinfo import ZoneInfo
    m, cfg = rig; _two(cfg)
    ist = lambda h, mi, d=31: datetime(2026, 12, d, h, mi, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    db.run("UPDATE reels SET published_at=NULL, publish_sent_at=NULL, slot=NULL")
    rid = db.one("SELECT id FROM reels WHERE is_test=0 LIMIT 1")["id"]
    db.run("INSERT INTO reels (id,title,script,source,state,slot,published_at,created_at,updated_at) SELECT ?,title,script,source,'published',?,?,created_at,updated_at FROM reels WHERE id=?",
           "pm", "2026-12-31T08:00+05:30", ist(8, 2).isoformat(timespec="seconds"), rid)
    # 11 hours to the evening slot: only the existing environments are used, longest first, and the last hop lands before the slot
    assert publisher.next_wait(cfg, ist(8, 10)) == "wait-330"
    assert publisher.next_wait(cfg, ist(13, 45)) == "wait-75"                      # 5 h 15 min left: 330 would overshoot
    assert publisher.next_wait(cfg, ist(18, 30)) == "wait-15"
    cfg["schedule"]["timers"] = [600, 330, 75, 45, 15]                    # after the owner creates wait-600
    assert publisher.next_wait(cfg, ist(8, 10)) == "wait-600"
    assert publisher.next_wait(cfg, ist(18, 10)) == "wait-45"


def test_a_rejected_bundled_story_is_not_counted_as_left(rig, monkeypatch):
    """bank_left decides whether the cloud writer is switched off for the due slot: a story that can never be queued again must not count."""
    m, cfg = rig
    bank = [s for s in json.loads((config.CODE / "content" / cfg["content"]["bank"]).read_text()) if not content.quality(s)]
    before = content.bank_left(cfg)
    rid = content.save(bank[0], "bundled script")
    if rid:
        db.update_reel(rid, state="rejected")
    after = content.bank_left(cfg)
    assert after == before - 1 if rid else after == before
    assert content.bank_left(cfg) == len([b for b in bank if content.script_id(b) not in {r["id"] for r in db.q("SELECT id FROM reels WHERE is_test=0")}
                                          and b["title"] not in {r["title"] for r in db.q("SELECT title FROM reels WHERE is_test=0 AND state!='rejected'")}])


# ---------------------------------------------------------------- nothing may block two posts a day (31 Dec 2026 audit)
def test_facebook_posting_limit_pauses_copies_and_gives_up_none(rig, tmp_path):
    from factory import facebook
    m, cfg = rig; cfg["facebook"] = {"enabled": True}
    vid = tmp_path / "v.mp4"; vid.write_bytes(b"x")
    db.put("live", True); db.put("paused", False); db.put("ig_account", {"id": "ig1"})
    for rid in ("r9", "r10"):
        db.run("INSERT INTO reels(id,created_at,updated_at,title,source,script,is_test,state,video_path,media_id,published_at) VALUES(?,?,?,'T','s',?,0,'published',?,?,?)",
               rid, db.now(), db.now(), json.dumps({"title": "T", "caption": "c", "hashtags": []}), str(vid), "m" + rid, db.now())
    calls = []

    class Limited:
        def call(self, method, path, **kw):
            calls.append(path); raise facebook.ApiError(400, {"message": "We limit how often you can post. Please try again later.", "code": 368})
    assert facebook.crosspost(cfg, Limited(), "r9")["did"] == "failed" and db.get("facebook:r9")["state"] == "deferred"
    n = len(calls)
    assert facebook.crosspost(cfg, Limited(), "r10")["did"] == "nothing" and facebook.backfill(cfg, Limited(), 3)["n"] == 0 and len(calls) == n   # not asked again during the pause
    db.put("facebook_pause_until", (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
    assert facebook._todo("r9") and facebook._todo("r10")                                      # after the pause both are tried again


def test_a_limit_never_reaches_instagram_posting(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); cfg["facebook"] = {"enabled": True}
    from factory import facebook
    monkeypatch.setattr(facebook, "crosspost", lambda *a, **k: (_ for _ in ()).throw(KeyError("whatever")))
    assert publisher.tick(cfg)["did"] == "published" and len(m.posts) == 1


def test_a_story_that_was_already_posted_is_never_posted_again_after_state_loss(rig, monkeypatch):
    """The run posted and was killed before its state was saved: the next run still sees the story as ready."""
    m, cfg = rig; live(cfg); due(monkeypatch)
    assert publisher.tick(cfg)["did"] == "published" and len(m.posts) == 1
    rid = db.one("SELECT id FROM reels WHERE state='published' AND is_test=0")["id"]
    db.update_reel(rid, state="ready", slot=None, publish_step=None, container_id=None, media_id=None, published_at=None, publish_sent_at=None)   # the saved state is the old one
    rig_now[0] += timedelta(hours=8)
    r = publisher.tick(cfg)
    assert len(m.posts) == 1 and db.one("SELECT state s FROM reels WHERE id=?", rid)["s"] == "published", r


def test_a_published_container_whose_caption_instagram_changed_does_not_block_for_ever(rig, monkeypatch):
    m, cfg = rig; live(cfg); due(monkeypatch); m.fail["publish"] = "lost_after"
    assert publisher.tick(cfg)["did"] == "uncertain"
    m.posts[0]["caption"] = "Instagram changed this text completely"
    assert publisher.tick(cfg)["did"] == "waiting"                                      # young: still waiting
    db.run("UPDATE reels SET publish_sent_at=? WHERE state='uncertain'", (rig_now[0] - timedelta(minutes=45)).isoformat())
    assert publisher.tick(cfg)["did"] == "published" and len(m.posts) == 1               # old: counted, and later posts go on
    assert db.one("SELECT media_id m FROM reels WHERE state='published' AND is_test=0")["m"] == "m1"


def test_one_failed_check_of_the_token_does_not_silence_the_run(rig, monkeypatch):
    m, cfg = rig; live(cfg); monkeypatch.setattr(instagram.time if hasattr(instagram, "time") else __import__("time"), "sleep", lambda s: None)
    real = instagram.Client.token_info
    monkeypatch.setattr(instagram.Client, "token_info", lambda self: (_ for _ in ()).throw(instagram.Unknown("ConnectionError on GET debug_token")))
    with pytest.raises(instagram.Unknown): instagram.verify(cfg)
    assert db.get("ig_verified")                                                        # the earlier check still stands
    monkeypatch.setattr(instagram.Client, "token_info", real); m.token["is_valid"] = False
    with pytest.raises(PermissionError): instagram.verify(cfg)
    assert not db.get("ig_verified")                                                    # a real refusal clears it


def test_evening_post_caught_up_after_midnight_does_not_cost_tomorrows_slot(rig, monkeypatch):
    from zoneinfo import ZoneInfo
    m, cfg = rig; _two(cfg)
    for v in ("FACTORY_FLEXIBLE", "FACTORY_POST_NOW"): monkeypatch.delenv(v, raising=False)
    ist = lambda d, h, mi: datetime(2027, 1, d, h, mi, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    db.run("UPDATE reels SET published_at=NULL, publish_sent_at=NULL, slot=NULL"); rid = db.one("SELECT id FROM reels WHERE is_test=0 LIMIT 1")["id"]
    for slot, at in (("2027-01-01T08:00+05:30", ist(1, 8, 4)), ("2027-01-01T19:00+05:30", ist(2, 0, 30))):
        db.run("INSERT INTO reels (id,title,script,source,state,slot,published_at,created_at,updated_at) SELECT ?,title,script,source,'published',?,?,created_at,updated_at FROM reels WHERE id=?",
               "p" + slot[8:10] + slot[11:13], slot, at.isoformat(timespec="seconds"), rid)
    assert publisher.due_slot(cfg, ist(2, 8, 0)).startswith("2027-01-02T08:00")          # the new day still has both of its posts
    assert publisher.due_slot(cfg, ist(2, 0, 40)) is None                                # and nothing more is posted for the old day


def _cloud_rig(m, cfg, monkeypatch, fail_ids=()):
    from factory import pipeline, render
    cfg["llm"]["enabled"] = False; db.put("cloud_tests_ok:illustrated", True); db.put("fix_processing_v1", True); db.put("fix_too_long_v1", True)
    db.run("DELETE FROM reels WHERE is_test=1"); db.run("UPDATE reels SET video_path=NULL, state='scripted'")
    monkeypatch.setenv("FACTORY_LIVE", "true")
    monkeypatch.setattr(pipeline.identity, "check", lambda c: {"ok": True, "problems": []})
    order = []
    def fake_render(c, rid):
        order.append(rid)
        if rid in fail_ids:
            db.update_reel(rid, state="scripted" if len(order) < 3 else "rejected", error="qa: boom"); return False
        v = config.OUT / f"{rid}.mp4"; v.parent.mkdir(parents=True, exist_ok=True); v.write_bytes(b"x" * 4000)
        db.update_reel(rid, state="ready", renderer=c["renderer"], video_path=str(v)); return True
    monkeypatch.setattr(render, "render_reel", fake_render)
    at = rig_now[0]
    real_due, real_tick = publisher.due_slot, publisher.tick
    monkeypatch.setattr(publisher, "due_slot", lambda c, a=None: real_due(c, at))
    monkeypatch.setattr(publisher, "tick", lambda c, a=None, client=None: real_tick(c, at))
    return order


def test_cloud_run_goes_on_to_the_next_story_when_a_render_fails(rig, monkeypatch):
    from factory import pipeline
    m, cfg = rig; first = db.one("SELECT id FROM reels WHERE is_test=0 ORDER BY created_at, rowid LIMIT 1")["id"]
    order = _cloud_rig(m, cfg, monkeypatch, fail_ids=(first,)); live(cfg)
    r = pipeline.cloud_run(cfg)
    assert r["publish"]["did"] == "published" and len(m.posts) == 1 and order[0] == first and len(order) == 2, (r, order)


def test_cloud_run_posts_the_next_story_when_instagram_refuses_one(rig, monkeypatch):
    from factory import pipeline
    m, cfg = rig; _cloud_rig(m, cfg, monkeypatch); live(cfg); m.fail["publish"] = "refused"
    r = pipeline.cloud_run(cfg)
    assert r["publish"]["did"] == "published" and len(m.posts) == 1, r
    assert db.one("SELECT COUNT(*) n FROM reels WHERE state='failed'")["n"] == 1


def test_a_lock_left_by_a_cut_off_run_does_not_hold_up_the_next_post(rig, monkeypatch):
    import os, json as j
    from factory import pipeline
    m, cfg = rig; _cloud_rig(m, cfg, monkeypatch); live(cfg)
    db.put("lock:publish", {"by": f"{os.getpid()}:1:1", "until": __import__("time").time() + 1500})      # a process number that is alive here
    r = pipeline.cloud_run(cfg)
    assert r["publish"]["did"] == "published", r


def test_a_lost_answer_is_settled_in_the_same_run_and_the_chain_does_not_sleep_through_it(rig, monkeypatch):
    from factory import pipeline
    m, cfg = rig; _cloud_rig(m, cfg, monkeypatch); live(cfg); m.fail["publish"] = "lost_before"      # the request never reached Instagram
    slept = []
    def fake_sleep(s):
        slept.append(s); db.run("UPDATE reels SET publish_sent_at=? WHERE state='uncertain'", (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat())
    monkeypatch.setattr(publisher.time, "sleep", fake_sleep)
    r = pipeline.cloud_run(cfg)
    assert r["publish"]["did"] == "published" and len(m.posts) == 1 and slept and m.calls.count("create") == 1, (r, slept)
    # and when a run does end with the answer still unknown, the next run comes soon, not at the next slot hours away
    db.update_reel(db.one("SELECT id FROM reels WHERE state='published' AND is_test=0")["id"], state="uncertain", publish_sent_at=db.now())
    assert publisher.next_wait(cfg, datetime.now(timezone.utc)) == "wait-15"

"""Stages that n8n calls, plus the background worker for long renders."""
from __future__ import annotations

import json
import pathlib
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config, content, db, identity, publisher, render


def waiting() -> int:
    return db.one("SELECT COUNT(*) n FROM reels WHERE is_test=0 AND state IN ('scripted','rendering','ready')")["n"]


def plan(cfg: dict) -> int:
    return max(0, min(cfg["content"]["reels_per_day"], cfg["content"]["buffer_target"] - waiting()))


def recover() -> None:
    """After a crash or restart: unfinished renders go back in the queue."""
    with db.lock("produce", 5) as mine:
        if mine:
            n = db.run("UPDATE reels SET state='scripted', updated_at=? WHERE state='rendering'", db.now())
            db.run("UPDATE jobs SET state='interrupted', finished_at=? WHERE state='running'", db.now())
            if n:
                db.log("system", f"requeued {n} interrupted render(s)", "warn")


def render_pending(cfg: dict, test: bool | None = None, limit: int | None = None) -> dict:
    with db.lock("produce", 24 * 3600) as mine:
        if not mine:
            return {"did": "nothing", "why": "a render is already running"}
        ok = bad = 0
        while True:
            w = "" if test is None else f" AND is_test={int(test)}"
            r = db.one(f"SELECT id FROM reels WHERE state='scripted'{w} ORDER BY created_at, rowid LIMIT 1")
            if not r or (limit is not None and ok + bad >= limit):
                return {"did": "rendered", "ok": ok, "failed": bad}
            if render.render_reel(cfg, r["id"]):
                ok += 1
            else:
                bad += 1


def job(kind: str, fn, *a) -> int:
    with db.session() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT id FROM jobs WHERE kind=? AND state='running'", (kind,)).fetchone()
        if r:
            c.execute("COMMIT"); return r["id"]
        jid = c.execute("INSERT INTO jobs(kind,state,started_at) VALUES(?,'running',?)", (kind, db.now())).lastrowid
        c.execute("COMMIT")

    def go():
        try:
            d, st = str(fn(*a)), "done"
        except Exception as e:
            d, st = f"{type(e).__name__}: {e}", "error"
            db.log("system", d, "error")
        db.run("UPDATE jobs SET state=?, finished_at=?, detail=? WHERE id=?", st, db.now(), d[:500], jid)
    threading.Thread(target=go, daemon=True).start()
    return jid


def produce(cfg: dict) -> dict:
    ident = identity.check(cfg)
    if not ident["ok"]:
        db.log("identity", "; ".join(ident["problems"]), "error")
        return {"did": "nothing", "why": ident["problems"]}
    n = plan(cfg)
    if n:
        content.research(cfg)
        content.make_scripts(cfg, n)
    return render_pending(cfg)


def maintain(cfg: dict) -> dict:
    """Daily: check the connection, tidy storage."""
    from . import instagram
    out: dict = {}
    if db.get("ig_account"):
        try:
            v = instagram.verify(cfg)
            out["instagram"] = "ok"
            if v["expires_at"] and v["expires_at"] - time.time() < 7 * 86400:
                db.log("instagram", "token expires within 7 days: reconnect with ./factoryctl instagram connect", "warn")
        except Exception as e:
            out["instagram"] = str(e); db.log("instagram", e, "error")
    old = (datetime.now(timezone.utc) - timedelta(days=cfg["storage"]["keep_published_days"])).isoformat()
    n = 0
    for r in db.q("SELECT id,video_path FROM reels WHERE state='published' AND published_at<? AND video_path IS NOT NULL", old):
        Path(r["video_path"]).unlink(missing_ok=True); db.update_reel(r["id"], video_path=None); n += 1
    log = config.LOGS / "factory.log"
    if log.exists() and log.stat().st_size > 5e6:
        log.replace(log.with_suffix(".1.log"))
    out["removed_videos"] = n
    return out


def builtin_scheduler(stop: threading.Event) -> None:
    """Used only when schedule.engine is 'builtin'."""
    last_day = made_on = None
    while not stop.is_set():
        try:
            cfg = config.load(); today = datetime.now().date()
            if last_day != today:
                last_day = today; job("maintain", maintain, cfg)
            if made_on != today and not db.get("paused", False):
                made_on = today; job("produce", produce, cfg)
            publisher.tick(cfg)
        except Exception as e:
            db.log("system", f"scheduler: {type(e).__name__}: {e}", "error")
        stop.wait(300)


def collect_insights(cfg: dict, client=None, limit: int = 12, every_s: int = 6 * 3600) -> int:
    """How the last posted Reels did (views, reach, shares, saves, average watch time), read from Instagram at most every six
    hours and kept in the database, so the status page shows what works. Never stops anything: no permission = one line in the log."""
    from datetime import datetime, timezone
    last = db.get("insights_at")
    if last and (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds() < every_s:
        return 0
    db.put("insights_at", datetime.now(timezone.utc).isoformat())
    try:
        from . import instagram
        client = client or instagram.Client(cfg)
        rows = db.q("SELECT id,media_id FROM reels WHERE is_test=0 AND state='published' AND media_id IS NOT NULL ORDER BY published_at DESC LIMIT ?", limit)
        n = 0
        for r in rows:
            got = client.insights(r["media_id"])
            if got:
                db.put(f"insights:{r['id']}", got); n += 1
        if rows and not n:
            db.log("insights", "Instagram gave no numbers for the last Reels (too new, or the metrics are not offered for them)", "warn")
        return n
    except Exception as e:
        if db.get("insights_note") != str(e)[:100]:
            db.put("insights_note", str(e)[:100]); db.log("insights", f"insights not read: {str(e)[:160]}", "warn")
        return 0


RENDER_BUDGET_S = 20 * 60       # a run that has used this long starts no further render: the workflow's step stops at 40 minutes
OPTIONAL_BUDGET_S = 24 * 60     # ... and no top-up of the story queue or Facebook copy of older Reels, so its state is always saved


def cloud_run(cfg: dict) -> dict:
    """One self-contained cycle for a machine that keeps nothing but the database
    between runs (GitHub Actions). Renders only what the due slot needs, then publishes."""
    import os

    from . import instagram, secrets
    out: dict = {}
    t0 = publisher._now()
    spent = lambda: (publisher._now() - t0).total_seconds()      # noqa: E731  seconds this run has used so far
    # Runs never overlap (the workflow's concurrency group), so a lock row in the saved state belongs to a run that was cut off.
    # On a new machine its process number may belong to something else that is alive, and would hold up the post for half an hour.
    db.run("DELETE FROM kv WHERE k LIKE 'lock:%'")
    recover()
    collect_insights(cfg)
    if cfg["content"].get("kind") == "story":   # the format changed: older queued Reels are not posted
        n = db.run("UPDATE reels SET state='rejected', error='format changed to stories', updated_at=? "
                   "WHERE is_test=0 AND state IN ('scripted','ready') AND script NOT LIKE '%\"kind\": \"story\"%'", db.now())
        if n:
            db.log("script", f"{n} queued Reel(s) of the old format were set aside")
    if not identity.check(cfg)["ok"]:
        return {"did": "nothing", "why": identity.check(cfg)["problems"]}
    if not db.get("fix_too_long_v1"):   # stories refused for being over a minute are remade shorter, once
        db.run("UPDATE reels SET state='scripted', error=NULL, publish_attempts=0, render_attempts=0, updated_at=? "
               "WHERE state='failed' AND is_test=0 AND media_id IS NULL AND error LIKE '%ProcessingFailedError%'", db.now())
        db.put("fix_too_long_v1", True)
    if not db.get("fix_processing_v1"):   # refusals caused by replacing containers that were only slow: start those counts again, once
        db.run("UPDATE reels SET publish_attempts=0, error=NULL, state=CASE WHEN state='failed' THEN 'scripted' ELSE state END, updated_at=? "
               "WHERE is_test=0 AND media_id IS NULL AND publish_sent_at IS NULL AND state IN ('failed','ready','scripted') "
               "AND error LIKE '%ProcessingFailedError%'", db.now())
        db.put("fix_processing_v1", True)
    # A story that failed before anything was sent to Instagram gets another chance, behind the others: one that Instagram keeps
    # refusing must not stand in front of the next slot's post three times.
    later = (publisher._now() + timedelta(hours=2)).isoformat(timespec="seconds")
    db.run("UPDATE reels SET state='scripted', error=NULL, publish_attempts=publish_attempts+1, created_at=?, updated_at=? WHERE state='failed' AND is_test=0 "
           "AND publish_sent_at IS NULL AND media_id IS NULL AND publish_attempts<3 AND render_attempts<=2", later, db.now())
    # Videos do not survive between runs: anything not yet sent goes back to be re-rendered
    # (rendering is deterministic), and the three tests are proven once per machine image.
    # A Reel whose video Instagram is still processing keeps its container: it needs no file here.
    for r in db.q("SELECT id,video_path,state,is_test FROM reels WHERE state='ready' OR (state='publishing' AND COALESCE(publish_step,'') NOT IN ('sent','uploaded'))"):
        if not (r["video_path"] and Path(r["video_path"]).exists()):
            if r["is_test"]:
                db.update_reel(r["id"], state="scripted")
            else:
                db.update_reel(r["id"], state="scripted", slot=None, publish_step=None, container_id=None)
    if not db.get("cloud_tests_ok:" + cfg["renderer"]):
        need = 3 - db.one("SELECT COUNT(*) n FROM reels WHERE is_test=1")["n"]
        if need > 0:
            content.make_scripts({**cfg, "llm": {**cfg["llm"], "enabled": False}}, need, is_test=True)
        render_pending(cfg, test=True)
        if publisher.tests_passed(cfg) < 3:
            return {"did": "nothing", "why": f"only {publisher.tests_passed(cfg)} of 3 test videos passed"}
        db.put("cloud_tests_ok:" + cfg["renderer"], True)
    if os.environ.get("FACTORY_POST_TESTS") == "true" and not db.get("tests_queued"):
        out["tests_queued"] = publisher.queue_tests(cfg)
        db.put("tests_queued", True)
    if secrets.get("ig_token"):
        try:
            instagram.verify(cfg)
        except Exception as e:
            db.log("instagram", e, "error"); out["instagram"] = str(e)
    else:
        out["instagram"] = "no token: add the FACTORY_IG_TOKEN secret"
    if os.environ.get("FACTORY_LIVE") == "true" and not db.get("live", False):
        try:
            publisher.go_live(cfg)
        except PermissionError as e:
            out["live"] = str(e)
    def post(behind: str = "") -> dict:
        """Makes ready what the due slot needs and publishes. `behind`: a story that was just sent to the back of the queue; another must go first."""
        stuck = db.one("SELECT 1 x FROM reels WHERE state IN ('uncertain','publishing')")
        if not stuck and not publisher.gates(cfg) and publisher.due_slot(cfg):
            if not db.one("SELECT 1 x FROM reels WHERE state IN ('ready','scripted') AND is_test=0 AND id!=?", behind):
                content.research(cfg)
                # A slot is due and nothing is waiting. A bundled story is there at once; a cloud writer can take minutes, so it is
                # asked here only when no bundled story is left.
                quick = cfg["content"].get("kind") == "story" and content.bank_left(cfg) > 0
                content.make_scripts({**cfg, "writer": {**(cfg.get("writer") or {}), "enabled": False}} if quick else cfg, 1)
            # One story is rendered. If its render or quality check fails, the next story is tried in this same run (up to three
            # in all, while the run has time): waiting for the next run would cost another quarter of an hour or more.
            for _ in range(3):
                if db.one("SELECT 1 x FROM reels WHERE state='ready' AND is_test=0") or spent() > RENDER_BUDGET_S:
                    break
                first = db.one("SELECT id FROM reels WHERE state='scripted' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")
                out["render"] = render_pending(cfg, test=False, limit=1)
                if first and db.one("SELECT 1 x FROM reels WHERE id=? AND state='scripted'", first["id"]):
                    # it failed and is only waiting for its second try: let the next story go first
                    db.run("UPDATE reels SET created_at=? WHERE id=?", (publisher._now() + timedelta(hours=2)).isoformat(timespec="seconds"), first["id"])
                if not db.one("SELECT 1 x FROM reels WHERE state IN ('ready','scripted') AND is_test=0"):
                    break
        return publisher.tick(cfg) if secrets.get("ig_token") else {"did": "nothing", "why": "no token"}
    out["publish"] = post()
    unsure = db.one("SELECT publish_sent_at t FROM reels WHERE state='uncertain' AND publish_sent_at IS NOT NULL")
    if out["publish"].get("did") in ("waiting", "uncertain") and unsure and spent() < RENDER_BUDGET_S:
        # The answer to a publish request was lost a few minutes ago. Instagram is asked again as soon as it has had its
        # settling time, in this run, so that a Reel that did not leave still goes out in its own slot.
        left = publisher.SETTLE_S - (publisher._now() - publisher._dt(unsure["t"])).total_seconds()
        if 0 < left <= publisher.SETTLE_S:
            publisher.time.sleep(left + 30)
            out["publish"] = post()
    for _ in range(2):
        # A story Instagram refused outright: nothing was sent, the next story goes out in this run, not an hour later.
        if out["publish"].get("did") != "failed" or spent() > RENDER_BUDGET_S:
            break
        out["publish"] = post()
    if out["publish"].get("again"):
        # A container an earlier run left with Instagram was dead or stuck. Nothing was sent, so in this same run, instead
        # of an hour later, the video is made again and posted (or, when the same video got stuck twice, the next story is).
        out["publish"] = post(out["publish"]["reel"] if "back of the queue" in out["publish"].get("why", "") else "")
    if cfg["content"].get("kind") == "story" and spent() < OPTIONAL_BUDGET_S:      # stories are written ahead of the slots that need them, after
        short = cfg["content"].get("stories_ahead", 3) - db.one("SELECT COUNT(*) n FROM reels WHERE state IN ('ready','scripted') AND is_test=0")["n"]
        if short > 0:                              # this slot's post is out, so that a slow writer never delays a Reel
            try:
                out["written"] = len(content.make_scripts(cfg, min(short, 2)))
            except Exception as e:                 # whatever a writer does wrong, the run that has just posted must end well and save its state
                db.log("script", f"filling the story queue failed: {type(e).__name__}: {e}", "error")
                out["written"] = 0
    if secrets.get("ig_token") and db.get("ig_account") and spent() < OPTIONAL_BUDGET_S:   # Reels already on Instagram but not yet on the Facebook Page: a few per run
        try:
            from . import facebook
            out["facebook_backfill"] = facebook.backfill(cfg, instagram.Client(cfg), int((cfg.get("facebook") or {}).get("backfill_per_run", 5)))
        except Exception as e:                     # never lets a finished run end badly
            db.log("facebook", f"older Reels not copied to the Page: {secrets.redact(str(e))[:200]}", "warn")
    out["blocked_by"], out["next_slot"] = publisher.gates(cfg), publisher.next_slot(cfg)
    return out


PROBE_PAUSE = 61            # a fresh minute for Google's per-minute limit
PROBE_BUDGET = 14 * 60      # seconds the test may take at most
PROBE_CLEAR = 6 * 60        # it ends this long before the next post is due (the posting run wakes five minutes before)
PROBE_LEAST = 4 * 60        # with less time than this it does not start
HELLO_ROUNDS, HELLO_PAUSE = 2, 30


def probe_models(cfg: dict, names: list[str]) -> list[str]:
    """The models the writer test asks: the configured ones, then the lighter free ones the key
    lists (the two newest Flash-Lite and the two largest Gemma 4)."""
    from . import llm

    def lite(n: str) -> float:
        m = re.fullmatch(r"gemini-(\d+(?:\.\d+)?)-flash-lite", n)
        return float(m.group(1)) if m else 0

    def gemma(n: str) -> int:
        m = re.match(r"gemma-4-(\d+)b\b", n)
        return int(m.group(1)) if m else 0

    only = (cfg.get("writer") or {}).get("probe_models")
    if only:                                    # the test is told exactly which models to ask
        return list(only)
    conf = llm.writer_models(cfg)
    more = sorted((n for n in names if lite(n)), key=lite, reverse=True)[:2] + sorted((n for n in names if gemma(n)), key=gemma, reverse=True)[:2]
    return conf + [n for n in more if n not in conf]


def _story_lines(st: dict, others: list[dict], head: str) -> tuple[list[str], bool]:
    """A written story set out for reading, with what the automatic checks say about it."""
    try:
        problems = content.quality(st) or content.auto_problems(st, others)
        n, chars = sum(len(s["say"].split()) for s in st["scenes"]), sum(len(s["say"]) for s in st["scenes"])
        md = ["", f"#### {head}: {st['title']}", "", f"- Automatic checks: {'passed' if not problems else 'REJECTED: ' + '; '.join(problems)}",
              f"- {len(st['scenes'])} scenes, {n} spoken words, {chars} letters", f"- Opening card: {st.get('hook_text', '')}",
              "- Cast: " + ", ".join(f"{k} = {c.get('name', '')} ({c.get('look')})" for k, c in st["cast"].items()),
              f"- Caption: {st['caption']}", f"- Caption (Roman): {st.get('caption_roman', '')}", f"- Twist, in the writer's words: {st.get('twist', '')}", ""]
        md += [f"{j}. **{s['who']}**: {s['say']}" + (f"  _[on screen: {s['show']}]_" if s.get("show") else "") for j, s in enumerate(st["scenes"], 1)]
        return md, not problems
    except (KeyError, TypeError, IndexError, AttributeError) as e:
        return ["", f"#### {head}", "", f"- REJECTED: not in the agreed form ({type(e).__name__}: {e}): {json.dumps(st, ensure_ascii=False)[:500]}"], False


def groq_probe(cfg: dict, out_dir=None) -> dict:
    """A careful look at the Groq writer before it is switched on: is each key accepted, is each on
    the Free plan (read from the limits in the answers' headers), and what do stories written with
    the real instructions look like, from each model and through each key. Posts nothing and queues
    nothing; the result is written to state/writer_probe.md for a person to read."""
    from . import llm, secrets
    g = llm.groq_cfg(cfg)
    due = (publisher.next_post_time(cfg) - datetime.now(timezone.utc)).total_seconds()
    budget = PROBE_BUDGET if due <= 0 else min(PROBE_BUDGET, due - PROBE_CLEAR)     # the test never stands in the way of a post
    t_end = time.time() + budget
    left = lambda: t_end - time.time()
    models = llm.groq_models(cfg)
    out: dict = {"at": db.now(), "provider": "groq", "keys": {}, "stories": [], "calls": 0}
    md = ["# Writer test (Groq)", "", f"Run at {out['at']} UTC. Nothing was posted or queued by this test.", ""]
    d = pathlib.Path(out_dir) if out_dir else config.CODE / "state"
    d.mkdir(parents=True, exist_ok=True)

    def save(more=()):
        (d / "writer_probe.md").write_text(secrets.redact("\n".join(md + list(more))) + "\n")

    def finish():
        n, tok = llm.groq_used()
        md.extend(["", f"Requests sent by this test: {out['calls']}. Counted today, both keys together: {n} requests and {tok} tokens "
                       f"(the writer allows itself {g.get('max_calls_per_day', 40)} requests and {g.get('max_tokens_per_day', 180000)} tokens a day)."])
        save()
        return out

    def call(key, model, system, user, **k):
        out["calls"] += 1
        return llm.groq_call(cfg, key, model, system, user, **k)

    limits = lambda h: (f"{h.get('x-ratelimit-limit-requests', '?')} requests a day ({h.get('x-ratelimit-remaining-requests', '?')} left), "
                        f"{h.get('x-ratelimit-limit-tokens', '?')} tokens a minute ({h.get('x-ratelimit-remaining-tokens', '?')} left, full again in {h.get('x-ratelimit-reset-tokens', '?')})")
    present = llm.groq_keys()
    if budget < PROBE_LEAST and present:
        out["skipped"] = True
        md.append(f"**Not run.** The next post is due in {due / 60:.0f} minutes and the test has to be over {PROBE_CLEAR // 60} minutes before it. Start it again just after a post.")
        return finish()

    # 0. The keys: are they set, and does Groq accept them? The list of models asks no model anything.
    md += ["## 0. The keys", ""]
    for key in llm.GROQ_KEYS:
        name = f"`{secrets.NAMES[key]}` ({llm.key_label(key)})"
        k = out["keys"][key] = {"present": key in present, "accepted": False, "plan": None, "models": {}}
        if key not in present:
            md.append(f"- {name}: **not set** in this repository's secrets.")
            continue
        lm = llm.groq_list(key)
        k["accepted"] = lm["status"] == 200
        if lm["status"] == 200:
            md.append(f"- {name}: accepted by Groq (the list of models came back, {len(lm['names'])} models). Configured models on it: "
                      + ", ".join(f"`{m}` {'yes' if m in lm['names'] else 'NO'}" for m in models) + f". All of them: {', '.join(lm['names'])[:700]}")
        else:
            md.append(f"- {name}: **not accepted** (HTTP {lm['status'] or 'no answer'}): {lm['error'][:300]}")
    if len(present) == 2 and secrets.get(llm.GROQ_KEYS[0]) == secrets.get(llm.GROQ_KEYS[1]):
        md.append("- **Both secrets hold the same key.** The spare one is then no spare: it fails whenever the main one does.")
        out["same"] = True
    if not present:
        md += ["", "**Stopped here:** no Groq key is set, so nothing could be tested."]
        return finish()
    save(["", "_The test was cut off before it finished._"])

    # 1. One small request to each model with each key. Its headers carry the limits of the key's
    #    plan: the Free plan's figures, or larger ones, which mean a paid plan where requests are charged.
    md += ["", "## 1. Each key and model: a small request, and the plan read from its limits", "",
           f"The Free plan allows these models {g.get('free_requests_per_day', 100)} requests a day and {g.get('free_tokens_per_minute', 8000)} tokens a minute (console.groq.com/docs/rate-limits, read 23 Dec 2026).", ""]
    judge = llm.groq_judge(cfg) if (cfg.get("writer") or {}).get("judge") else None
    for key in present:
        k = out["keys"][key]
        if not k["accepted"]:
            continue
        for model in models + ([judge["id"]] if judge and judge["id"] not in models else []):
            r = None
            for shape in llm.GROQ_SHAPES:
                r = call(key, model, "", "Reply with the single word OK.", shape=shape, as_json=False, max_tokens=300, effort="low", timeout=30)
                if r["status"] != 400:
                    break
                md.append(f"- {llm.key_label(key)}, `{model}`: request shape `{shape}` was not accepted: {r['error'][:200]}")
            plan = llm.groq_plan(cfg, r["headers"]) if r["status"] == 200 else None
            k["models"][model] = {"status": r["status"], "plan": plan, "shape": r["shape"]}
            verdict = {True: "**Free plan**", False: "**NOT the Free plan: larger limits, so a paid plan. This key is not used.**", None: "plan not known"}[plan]
            md.append(f"- {llm.key_label(key)}, `{model}`: HTTP {r['status'] or 'no answer'} in {r['seconds']} s, answer: {r['text'][:60] or '(none)'}; tokens: {json.dumps(r['usage'])[:160]}; "
                      f"limits: {limits(r['headers'])}; {verdict}" + (f"; error: {r['error'][:240]}" if r["error"] else ""))
            if plan is False:
                break
        plans = [m["plan"] for m in k["models"].values()]
        k["plan"] = False if False in plans else True if True in plans else None
    usable = [key for key in present if out["keys"][key]["plan"] is True]
    if not usable:
        md += ["", "**Stopped here:** no key was seen to be on the Free plan, so no story was asked for."]
        return finish()

    # 2. Stories with the real instructions, one a request: two from each model with the first usable
    #    key, and one with the other key, to see that it works from end to end.
    w = cfg.get("writer") or {}
    lean = bool(w.get("lean_prompt"))
    plots = json.loads((config.CODE / "content" / w["plots"]).read_text()) if w.get("plots") else []
    md += ["", "## 2. Stories written with the real instructions (one a request" + (", the shorter instructions" if lean else "") + (", each from a ready-made plot" if plots else "") + ")", ""]
    bank = json.loads((config.CODE / "content" / cfg["content"].get("bank", "stories_hi.json")).read_text())
    others = bank + [json.loads(x["script"]) for x in db.q("SELECT script FROM reels WHERE is_test=0 AND script LIKE '%\"kind\": \"story\"%' ORDER BY rowid DESC LIMIT 120")]
    first = usable[0]
    ok_models = lambda key: [m for m, v in out["keys"][key]["models"].items() if v.get("status") == 200 and (m in models or g.get("probe_variants"))]
    if g.get("probe_variants"):                 # the test is told which models to ask, and how much each may think
        jobs = [(first, m, e) for m, e in g["probe_variants"] if m in ok_models(first)]
    else:
        jobs = [(key, m, llm.groq_effort(cfg, m)) for key, m in [(first, m) for m in ok_models(first)] + [(key, ok_models(key)[0]) for key in usable[1:] if ok_models(key)] + [(first, m) for m in ok_models(first)]]
    last: dict = {}
    samples: list[dict] = []
    for i, (key, model, effort) in enumerate(jobs, 1):
        if left() < 150:
            md += [f"### Story {i}", "", "- Not asked: the test ran out of time.", ""]
            continue
        if (key, model) in last:                    # a fresh minute for this key's token limit on this model, and the model's own pause
            gap = max(PROBE_PAUSE, float(llm.groq_model(cfg, model).get("gap_s") or 0) + 5) if PROBE_PAUSE else 0
            time.sleep(max(0, min(last[(key, model)] + gap - time.time(), left() - 140)))
        if judge and model == judge["id"] and "judge" in last:      # the editor's last reading used the same model's minute
            time.sleep(max(0, min(last["judge"] + PROBE_PAUSE - time.time(), left() - 140)))
        save(["", "_The test was cut off before it finished._"])
        plot = plots[(i - 1) % len(plots)] if plots else None
        system, user = content.story_prompt(cfg, n=1, lean=lean, plot=plot)
        r = call(key, model, system, user, shape=out["keys"][key]["models"][model]["shape"], timeout=120, effort=effort)
        last[(key, model)] = time.time()
        rec = {"key": key, "model": model, "effort": effort, "status": r["status"], "seconds": r["seconds"], "title": None, "passed": False}
        out["stories"].append(rec)
        md += [f"### Story {i}: `{model}` (thinking: {effort}) with {llm.key_label(key)}", "",
               f"- HTTP {r['status'] or 'no answer'} in {r['seconds']} s, finished: {r['finish'] or '-'}, tokens: {json.dumps(r['usage'])[:300]}",
               f"- Instructions: {len(system) + len(user)} characters. Limits after it: {limits(r['headers'])}"] + ([f"- Plot given: {plot}"] if plot else [])
        if r["status"] == 200 and r["text"]:
            try:
                raw = llm.loose_json(r["text"])
                raw = raw["stories"][0] if isinstance(raw.get("stories"), list) and raw["stories"] else raw
                st = content.tidy_story(raw)
                lines, passed = _story_lines(st, others, "The story")
                md += lines
                rec.update(title=st.get("title"), passed=passed)
                others.append(st)
                if judge:                           # the editor reads every one here, so that its verdicts can be compared with a person's
                    waits = [last[k] for k in ((key, judge["id"]), "judge") if k in last]
                    if waits and PROBE_PAUSE:            # a fresh minute for the editor's model
                        time.sleep(max(0, min(max(waits) + PROBE_PAUSE - time.time(), left() - 100)))
                    try:
                        found = content.judge_story({**cfg, "writer": {**w, "enabled": True}}, st, plot)
                        last["judge"] = time.time()
                        rec["editor"] = not found
                        md += ["", "- The editor: " + ("**let it through**" if not found else "**held it back**: " + "; ".join(found))]
                    except llm.LLMUnavailable as e:
                        rec["editor"] = None
                        md += ["", f"- The editor could not be asked: {str(e)[:300]}"]
                if passed and (not judge or rec.get("editor")):
                    samples.append(st)
            except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
                md += [f"- The answer could not be read as a story ({type(e).__name__}: {e}). First part of it:", "", "```", r["text"][:1200], "```"]
        else:
            md.append(f"- Error: {r['error'][:500]}")
        md.append("")

    good = sum(1 for s in out["stories"] if s["passed"])
    (d / "writer_samples.json").write_text(json.dumps(samples, ensure_ascii=False, indent=1) + "\n")     # the stories that passed, as they would be queued
    md += ["## In short", ""]
    for key in llm.GROQ_KEYS:
        k = out["keys"][key]
        md.append(f"- {llm.key_label(key).capitalize()}: " + ("not set" if not k["present"] else "not accepted by Groq" if not k["accepted"] else
                  {True: "accepted, on the Free plan", False: "accepted, but NOT on the Free plan (not used)", None: "accepted, plan not known (not used)"}[k["plan"]]))
    md.append(f"- Stories: {good} of {len(out['stories'])} passed the automatic checks. Whether the twists are any good is for a person to judge by reading them.")
    if judge:
        md.append(f"- The editor (`{judge['id']}`) let through {sum(1 for s in out['stories'] if s.get('editor'))} of {sum(1 for s in out['stories'] if 'editor' in s)} it read; "
                  f"{len(samples)} passed both and would have been queued.")
    return finish()


def writer_probe(cfg: dict, out_dir=None) -> dict:
    """A careful look at the cloud writer before it is switched on: is the key accepted, which
    models answer, is the key limited like the free tier, and what do three stories written with
    the real instructions look like. Posts nothing and queues nothing; the result is written to
    state/writer_probe.md for a person to read."""
    from . import llm, secrets
    if (cfg.get("writer") or {}).get("provider") == "groq":
        return groq_probe(cfg, out_dir)
    due = (publisher.next_post_time(cfg) - datetime.now(timezone.utc)).total_seconds()
    budget = PROBE_BUDGET if due <= 0 else min(PROBE_BUDGET, due - PROBE_CLEAR)     # the test never stands in the way of a post
    t_end = time.time() + budget
    left = lambda: t_end - time.time()
    conf = llm.writer_models(cfg)
    out: dict = {"at": db.now(), "key": bool(secrets.get("gemini_key")), "calls": 0, "answered": [], "hello": {}, "tracks": {}}
    md = ["# Writer test", "", f"Run at {out['at']} UTC. Nothing was posted or queued by this test.", ""]
    oks: dict[str, list[float]] = {}        # when each model accepted a request, for the per-minute count
    d = pathlib.Path(out_dir) if out_dir else config.CODE / "state"
    d.mkdir(parents=True, exist_ok=True)

    def save(more=()):
        (d / "writer_probe.md").write_text(secrets.redact("\n".join(md + list(more))) + "\n")

    def finish():
        md.extend(["", f"Requests sent by this test: {out['calls']}, 'busy' answers included. Requests Google counted today, by model: {json.dumps(llm.writer_counts())}."])
        save()
        return out

    apis: dict[str, str] = {}               # the API each model answered through

    def call(system, user, *, model, tries=1, timeout=60, until=None, **k):
        """One request, tried again while the model is busy, within the test's time (and `until`, a share of it)."""
        k.setdefault("api", apis.get(model, "interactions"))
        r = {"status": 0, "text": "", "usage": {}, "model": model, "api": k["api"], "shape": k.get("shape", "full"), "seconds": 0.0, "error": "the test ran out of time before this request", "tries": 0, "extra": {}}
        room = lambda: min(left(), until - time.time()) if until else left()
        seen: list = []
        for n in range(tries):
            if room() < 20:
                break
            out["calls"] += 1
            r = llm.gemini_call(cfg, system, user, model=model, tries=1, timeout=int(max(10, min(timeout, room() - 5))), **k)
            seen.append(f"{r['status'] or 'no answer'} in {r['seconds']} s")
            r["tries"], r["each"] = n + 1, list(seen)
            if r["status"] == 200:
                oks.setdefault(model, []).append(time.time())
            if r["status"] and r["status"] < 500:
                break
            if n + 1 < tries:
                time.sleep(max(0, min(llm.BUSY_WAIT, room() - 20)))
        return r

    if not out["key"]:
        md.append("**No key.** The secret FACTORY_GEMINI_KEY is not set, so nothing could be tested.")
        return finish()
    if budget < PROBE_LEAST:
        out["skipped"] = True
        md.append(f"**Not run.** The next post is due in {due / 60:.0f} minutes and the test has to be over {PROBE_CLEAR // 60} minutes before it. Start it again just after a post.")
        return finish()
    md[2] += f" Time allowed: {budget / 60:.1f} minutes" + (f", because the next post is due in {due / 60:.0f} minutes." if budget < PROBE_BUDGET else ".")
    save(["", "_The test was cut off before it finished._"])

    # 0. The list of models asks no model anything: it tells a refused key from a busy model.
    md += ["## 0. Is the key itself accepted?", ""]
    lm = llm.gemini_models()
    out["list"] = {"status": lm["status"], "count": len(lm["names"])}
    if lm["status"] == 200:
        text = [n for n in lm["names"] if n.startswith(("gemini-", "gemma-")) and not re.search(r"image|tts|audio|live|embed|robot|computer|veo|imagen|lyria", n)]
        md += [f"- **Yes.** The list of models came back (HTTP 200, {len(lm['names'])} models). That request asks no model anything, so it works even while the models are busy.",
               f"- Headers about limits or the tier on that answer: {json.dumps(lm.get('headers') or {})[:400]}; all header names: {', '.join(lm.get('header_names') or [])[:500]}",
               "- The configured models on that list: " + ", ".join(f"`{m}` {'yes' if m in lm['names'] else 'NO'}" for m in conf),
               f"- Text models this key may ask: {', '.join(text)[:1800]}"]
    elif lm["status"] in (400, 401, 403):
        md += [f"- **No: Google refused the key (HTTP {lm['status']}).** {lm['error'][:400]}", "", "**Stopped here:** nothing else can work with a refused key."]
        return finish()
    else:
        md.append(f"- Not known: the list of models did not come back (HTTP {lm['status'] or 'no answer'}). {lm['error'][:300]}")

    # 1. The plainest request there is, the same one as the quick-start example, to each model.
    cands = probe_models(cfg, lm["names"])
    md += ["", "## 1. Which models answer?", "",
           f"Asked: {', '.join('`' + m + '`' for m in cands)}. The plainest request there is (the quick-start example); a model that says it is busy is asked {HELLO_ROUNDS} times, {HELLO_PAUSE} s apart.", ""]
    for rnd in range(HELLO_ROUNDS):
        busy = [m for m in cands if m not in out["answered"] and (m not in out["hello"] or out["hello"][m]["status"] in (0, 500, 502, 503, 504))]
        if not busy or (rnd and left() < 270):      # a second round only with time to spare for the rest
            break
        if rnd:
            time.sleep(HELLO_PAUSE)
        for m in busy:
            r = call("", "Explain how AI works in a few words", model=m, shape="bare", timeout=30)
            h = out["hello"].setdefault(m, {"statuses": []})
            h["statuses"].append(r["status"])
            if r["status"] in (400, 404):           # not served by the Interactions API: the same question through generateContent
                h["interactions"] = f"HTTP {r['status']}: {r['error'][:240]}"
                r = call("", "Explain how AI works in a few words", model=m, shape="bare", timeout=30, api="generate")
                h["statuses"].append(r["status"])
            h.update({k: r[k] for k in ("status", "seconds", "usage", "error", "extra", "api")}, text=r["text"][:300], headers=r.get("headers") or {})
            if r["status"] == 200 and r["text"]:
                out["answered"].append(m); apis[m] = r["api"]
    out["answered"].sort(key=cands.index)
    for m in cands:
        h = out["hello"].get(m) or {"statuses": [], "seconds": 0, "usage": {}, "error": "not asked", "extra": {}, "text": ""}
        md.append(f"- `{m}`: {'**answered**' if m in out['answered'] else 'no answer'} (HTTP {', '.join(str(s or 'none') for s in h['statuses']) or '-'}; the last try took {h['seconds']} s"
                  + (f"; through {h['api']}" if m in out["answered"] else "") + f"; the list says it supports: {', '.join(lm['methods'].get(m, [])) or 'not listed'})")
        if h.get("interactions"):
            md.append(f"  - The Interactions API said {h['interactions']}")
        if h["text"]:
            md += [f"  - Answer: {h['text']}", f"  - Tokens: {json.dumps(h['usage'])[:300]}", f"  - Other fields of the answer: {json.dumps(h['extra'])[:300]}",
                   f"  - Headers about limits: {json.dumps(h.get('headers') or {})[:400]}"]
        elif h["error"]:
            md.append(f"  - Error: {h['error'][:400]}")
    if not out["answered"]:
        md += ["", "**Stopped here:** no model answered, so the rest was not tried."]
        return finish()
    # The models that answered, quickest first: a model that needed a second try or half a minute
    # for one sentence is a poor one to measure a per-minute limit with, or to depend on.
    speed = lambda m: (len(out["hello"][m]["statuses"]), out["hello"][m]["seconds"])
    billable = sorted((m for m in out["answered"] if not llm.never_billed(m)), key=speed)
    gemmas = sorted((m for m in out["answered"] if llm.never_billed(m)), key=speed)
    save(["", "_The test was cut off before it finished._"])

    def shape_of(m):
        """How much of a full request this model accepts (system instruction, thinking level, JSON answers)."""
        lines, found = [], None
        for sh in llm.SHAPES:
            r = call("Reply with JSON only.", 'Return exactly {"ok": true}', model=m, shape=sh, thinking="low", timeout=60, tries=2)
            lines.append(f"- Request shape `{sh}` through {r['api']}: HTTP {r['status'] or 'none'} in {r['seconds']} s, answer: {r['text'][:80] or '(none)'}" + (f", error: {r['error'][:260]}" if r["error"] else ""))
            if r["status"] == 200 and r["text"]:
                found = sh
            if r["status"] != 400:
                break
        return found, lines

    # 2. Is the key limited like the free tier? The free tier takes a handful of requests a minute;
    #    a project with billing takes far more. Tiny requests are sent until one is refused. This
    #    comes before any story request to a model that can be billed, so that a key with billing
    #    switched on is noticed after tiny requests and nothing big is sent with it.
    md += ["", "## 2. Is this key on the free tier?", ""]
    shapes: dict = {}
    free, refused_at, check = None, 0.0, None
    if not billable:
        md.append("- Not checked: no Gemini model answered, and Gemma has no limit that tells the two apart.")
    for m in billable[:2]:                  # the quickest one; the next one only if nothing could be concluded
        check, lim = m, llm.free_rpm(m)
        shapes[m], lines = shape_of(m)
        md += [f"Checked with `{m}`: the free tier allows it {lim} requests a minute.", ""] + lines
        # Google may count a minute by the clock: then up to twice the limit passes in any one
        # minute (the end of one clock minute and the start of the next), but never more.
        most = 2 * lim
        seen, refused = [], None
        while left() > 200 and len(seen) < most + 3 and shapes[m]:
            if len([t for t in oks.get(m, []) if t > time.time() - 58]) > most:
                break
            r = call("", "Reply with the single word OK.", model=m, shape="plain" if shapes[m] in ("full", "plain") else "bare", thinking="low", timeout=20)
            seen.append(r["status"])
            if r["status"] == 429:
                refused, refused_at = r["error"], time.time()
            if r["status"] != 200:
                break
        within = len([t for t in oks.get(m, []) if t > time.time() - 58])
        out["tier"] = {"model": m, "statuses": seen, "refused": bool(refused), "free_named": bool(refused and re.search(r"free", refused, re.I)), "accepted_in_a_minute": within}
        md.append(f"- Answers to quick requests in a row: {seen}; accepted within the last minute, counting the ones above: {within}")
        if refused or within > most:          # what the test saw holds for the writer too, for the rest of Google's day
            db.put("writer_tier", {"day": llm._day(), "free": bool(refused), "model": m, "at": db.now(), "why": (refused or f"{within} requests within a minute were all accepted")[:300]})
        if refused:
            free = True
            md += ["- **Refused for quota: the limits of the free tier apply**" + (" (Google's refusal names the free tier)." if out["tier"]["free_named"] else "."), f"- Google's words: {refused[:600]}"]
        elif within > most:
            free = False
            md.append(f"- **{within} requests within a minute were all accepted. The free tier allows {lim} a minute, so at most {most} can pass in any one minute: this key's project very probably has billing switched on. Do not use a Gemini model with this key.**")
        else:
            md += [f"- Not conclusive: no request was refused, and fewer than {most + 1} were sent within a minute (too slow, or one failed for another reason).", ""]
        if free is not None:
            break
    # Stories are asked of every model that answered: the quick billable ones first, the checked
    # one after the others (it needs a fresh minute after its refusal), then the Gemma models,
    # which think longest.
    order = ([m for m in billable if m != check] + [m for m in billable if m == check] + gemmas)[:5]
    if any(llm.never_billed(m) for m in cands):
        md.append("- Gemma models cannot be billed with any key: Google's price list has no paid tier for them (aistudio.google.com/docs/pricing, read 24 Dec 2026).")

    # 3. Three stories with the real instructions from each kind of model that answered, and what
    #    the automatic checks say about each story.
    w = cfg.get("writer") or {}
    n_ask, lean = int(w.get("probe_stories", 3)), bool(w.get("lean_prompt"))
    md += ["", f"## 3. Stories written with the real instructions ({n_ask} asked for in one request" + (", the shorter instructions" if lean else "") + ")", ""]
    bank = json.loads((config.CODE / "content" / cfg["content"].get("bank", "stories_hi.json")).read_text())
    others = bank + [json.loads(x["script"]) for x in db.q("SELECT script FROM reels WHERE is_test=0 AND script LIKE '%\"kind\": \"story\"%' ORDER BY rowid DESC LIMIT 120")]
    system, user = content.story_prompt(cfg, n=n_ask, lean=lean)
    md += [f"The instructions are {len(system) + len(user)} characters long.", ""]
    for i_track, m in enumerate(order):
        tr = out["tracks"][m] = {"shape": shapes.get(m), "status": None, "seconds": 0, "titles": [], "passed": 0}
        share = time.time() + (left() - 15) / (len(order) - i_track)       # every model gets its part of the time that is left
        md += [f"### Written by `{m}`", ""]
        if not llm.never_billed(m) and not free:
            md += ["- Not asked: this model can be billed, and the key did not show the limits of the free tier.", ""]
            continue
        if left() < 150:
            md += ["- Not asked: the test ran out of time.", ""]
            continue
        save(["", "_The test was cut off before it finished._"])
        if m not in shapes:
            shapes[m], lines = shape_of(m)
            tr["shape"] = shapes[m]
            md += lines
        if m == check and refused_at:
            time.sleep(max(0, min(refused_at + PROBE_PAUSE - time.time(), left() - 120)))      # a fresh minute after the refusal above
        r = None
        for sh, th in dict.fromkeys([(shapes[m] or "bare", None), (shapes[m] or "bare", "low"), ("bare", None)]):
            # A model that cannot be billed is asked patiently: its "busy" answers cost nothing.
            r = call(system, user, model=m, shape=sh, thinking=th, timeout=int(w.get("probe_timeout", 200 if llm.never_billed(m) else 120)), tries=6 if llm.never_billed(m) else 2, until=share)
            if r["status"] != 400:
                break
            md.append(f"- Shape `{sh}`" + (f" with thinking {th}" if th else "") + f" was not accepted for the story request: {r['error'][:200]}")
        tr.update(status=r["status"], seconds=r["seconds"], usage=r["usage"], error=r["error"])
        md.append(f"- HTTP {r['status'] or 'none'} in {r['seconds']} s after {r['tries']} tries ({'; '.join(r.get('each') or [])}), shape `{r['shape']}` through {r['api']}, tokens: {json.dumps(r['usage'])[:400]}")
        stories = []
        if r["status"] == 200 and r["text"]:
            try:
                raw = llm.loose_json(r["text"])
                stories = [content.tidy_story(s) for s in (raw.get("stories") if isinstance(raw.get("stories"), list) else [raw]) if isinstance(s, dict)]
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                md += [f"- The answer could not be read as stories ({type(e).__name__}: {e}). First part of it:", "", "```", r["text"][:1500], "```"]
        else:
            md.append(f"- Error: {r['error'][:600]}")
        for i, st in enumerate(stories, 1):
            try:
                problems = content.quality(st) or content.auto_problems(st, others)
                n, chars = sum(len(s["say"].split()) for s in st["scenes"]), sum(len(s["say"]) for s in st["scenes"])
                tr["titles"].append(st["title"]); tr["passed"] += not problems
                md += ["", f"#### Story {i}: {st['title']}", "", f"- Automatic checks: {'passed' if not problems else 'REJECTED: ' + '; '.join(problems)}",
                       f"- {len(st['scenes'])} scenes, {n} spoken words, {chars} letters", f"- Opening card: {st.get('hook_text', '')}",
                       "- Cast: " + ", ".join(f"{k} = {c.get('name', '')} ({c.get('look')})" for k, c in st["cast"].items()),
                       f"- Caption: {st['caption']}", f"- Caption (Roman): {st.get('caption_roman', '')}", f"- Twist, in the writer's words: {st.get('twist', '')}", ""]
                md += [f"{j}. **{s['who']}**: {s['say']}" + (f"  _[on screen: {s['show']}]_" if s.get("show") else "") for j, s in enumerate(st["scenes"], 1)]
            except (KeyError, TypeError, IndexError, AttributeError) as e:
                md += ["", f"#### Story {i}", "", f"- REJECTED: not in the agreed form ({type(e).__name__}: {e}): {json.dumps(st, ensure_ascii=False)[:500]}"]
        if stories:
            md += ["", f"{tr['passed']} of {len(stories)} passed the automatic checks. Whether the twists are any good is for a person to judge by reading them."]
        md.append("")

    md += ["## In short", "", f"- Key accepted: {'yes' if lm['status'] == 200 or out['answered'] else 'not known'}",
           f"- Models that answered: {', '.join(out['answered'])}; did not: {', '.join(m for m in cands if m not in out['answered']) or 'none'}",
           "- Free tier: " + {True: "the limits of the free tier apply", False: "NOT shown; probably billing is on", None: "not shown either way"}[free]]
    md += [f"- Stories by {m}: {t['passed']} of {len(t['titles'])} passed the automatic checks" + ("" if t["status"] else " (not asked)") for m, t in out["tracks"].items()]
    return finish()


def status_markdown(cfg: dict) -> str:
    n = {r["state"]: r["n"] for r in db.q("SELECT state,COUNT(*) n FROM reels WHERE is_test=0 GROUP BY state")}
    g = publisher.gates(cfg)
    rows = db.q("SELECT title,state,published_at,permalink,error FROM reels WHERE is_test=0 ORDER BY COALESCE(published_at,updated_at) DESC LIMIT 15")
    ev = db.q("SELECT at,level,area,message FROM events ORDER BY id DESC LIMIT 25")
    spent = db.one("SELECT COALESCE(SUM(amount_inr),0) s FROM ledger")["s"]
    left = None
    writer = ""
    w = cfg.get("writer") or {}
    if w.get("enabled") and w.get("provider") == "groq":
        from . import llm
        wrote = db.one("SELECT COUNT(*) n FROM reels WHERE is_test=0 AND source LIKE 'written by%'")["n"]
        held = db.one("SELECT COUNT(*) n FROM events WHERE message LIKE 'draft %dropped:%' AND at >= ?", db.now()[:10])["n"]
        plots = int((db.get("plots") or {}).get("i", 0))
        asked, tokens = llm.groq_used()
        aside = [llm.key_label(k) for k, v in ((db.get("groq_state") or {}).get("keys") or {}).items() if v.get("until", "") > db.now()]
        writer = (f"- **Story writer (Groq, Free plan):** {wrote} stories written so far; today {asked} requests and {tokens} tokens, {held} drafts held back; "
                  f"next plot {plots + 1}; takes over when {w.get('bank_reserve', 0)} bundled stories are left"
                  + (f"; **set aside: {', '.join(aside)}**" if aside else ""))
    if cfg["content"].get("kind") == "story":
        left = content.bank_left(cfg) + n.get("scripted", 0) + n.get("ready", 0)
    st: dict = {}
    for r in db.q("SELECT v FROM kv WHERE k LIKE 'story:%'"):
        k = json.loads(r["v"]).get("state", "?"); st[k] = st.get(k, 0) + 1
    look = ""
    pc = cfg.get("photo") or {}
    if pc.get("enabled"):
        from . import photo
        with_photos = db.one("SELECT COUNT(*) n FROM reels WHERE is_test=0 AND state='published' AND renderer='photo'")["n"]
        pls = photo.plans(cfg)
        look = (f"- **Photo look (ComfyUI):** {'on for posts' if pc.get('live') else 'being prepared, posts keep the drawn look'}; "
                f"{with_photos} Reels posted with photos so far; of the next {pc.get('ahead', 8)} stories {len(pls)} have a shot list and "
                f"{sum(pl['passed'] for pl in pls)} a set that was looked at and passed")
    reach = []
    for r in db.q("SELECT id,title FROM reels WHERE is_test=0 AND state='published' ORDER BY published_at DESC LIMIT 10"):
        i = db.get(f"insights:{r['id']}")
        if i:
            reach.append(f"| {r['title']} | {i.get('views', '')} | {i.get('reach', '')} | {i.get('shares', '')} | {i.get('saved', '')} | {round(i['ig_reels_avg_watch_time'] / 1000, 1) if i.get('ig_reels_avg_watch_time') else ''} |")
    return "\n".join([
        "# Reels Factory status", "", f"Updated {db.now()} UTC", "",
        f"- **Posting:** {'LIVE' if not g else 'not posting: ' + '; '.join(g)}",
        f"- **Next slot:** {publisher.next_slot(cfg)}",
        f"- **Published:** {n.get('published', 0)}  |  **Queued:** {n.get('scripted', 0) + n.get('ready', 0)}  |  **Failed:** {n.get('failed', 0) + n.get('rejected', 0)}  |  **Checking with Instagram:** {n.get('uncertain', 0)}",
        *([f"- **Stories left to post:** {left} (about {left / max(1, cfg['schedule']['max_per_day']):.1f} days at {cfg['schedule']['max_per_day']} a day)"] if left is not None else []),
        *([writer] if writer else []),
        *([look] if look else []),
        f"- **Story teasers:** {st.get('published', 0)} posted" + (f", {st.get('failed', 0) + st.get('unknown', 0)} not posted" if st.get('failed') or st.get('unknown') else ""),
        f"- **Paid expenditure:** Rs {spent:g}", "", "## Reels", "", "| Title | State | Published (UTC) | Link / error |", "|---|---|---|---|",
        *[f"| {r['title']} | {r['state']} | {r['published_at'] or ''} | {r['permalink'] or (r['error'] or '')[:80]} |" for r in rows],
        *(["", "## How the last Reels did (Instagram insights)", "", "| Title | Views | Reach | Shares | Saves | Avg watch (s) |", "|---|---|---|---|---|---|", *reach] if reach else []),
        "", "## Recent activity", "", *[f"- {e['at']} {e['level']} {e['area']}: {e['message'][:160]}" for e in ev], ""])


def diagnose_upload(cfg: dict) -> dict:
    """Stages one story in a private container exactly as a real post would, and records how
    long each step took and how the container ended. Nothing is published."""
    import json

    from . import instagram
    from .instagram import ApiError, Unknown
    r = db.one("SELECT * FROM reels WHERE is_test=0 AND state IN ('failed','scripted','ready') AND script LIKE '%\"kind\": \"story\"%' ORDER BY rowid LIMIT 1")
    if not r:
        return {"did": "nothing", "why": "no story to test with"}
    out, _, _ = render.build(cfg, "d" + r["id"][-11:], json.loads(r["script"]))
    c, t0 = instagram.Client(cfg), time.monotonic()
    try:
        cid = c.create("test")
        code, detail = publisher._stage(c, {"id": r["id"]}, cid, out)
        res = f"container {code} {detail} after {time.monotonic() - t0:.0f} s"
    except (ApiError, Unknown) as e:
        res = f"FAILED after {time.monotonic() - t0:.0f} s: {e}"
    db.update_reel(r["id"], publish_step=None)
    db.log("diagnose", f"staging only, {out.stat().st_size / 1e6:.1f} MB: {res}")
    return {"did": "diagnosed", "result": res}

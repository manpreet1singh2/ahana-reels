"""Stages that n8n calls, plus the background worker for long renders."""
from __future__ import annotations

import json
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


def cloud_run(cfg: dict) -> dict:
    """One self-contained cycle for a machine that keeps nothing but the database
    between runs (GitHub Actions). Renders only what the due slot needs, then publishes."""
    import os

    from . import instagram, secrets
    out: dict = {}
    recover()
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
    # A story that failed before anything was sent to Instagram gets another chance.
    db.run("UPDATE reels SET state='scripted', error=NULL, publish_attempts=publish_attempts+1, updated_at=? WHERE state='failed' AND is_test=0 "
           "AND publish_sent_at IS NULL AND media_id IS NULL AND publish_attempts<3 AND render_attempts<=2", db.now())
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
    if cfg["content"].get("kind") == "story":      # stories are written ahead of the slot that needs them
        short = cfg["content"].get("stories_ahead", 3) - db.one("SELECT COUNT(*) n FROM reels WHERE state IN ('ready','scripted') AND is_test=0")["n"]
        if short > 0:
            out["written"] = len(content.make_scripts(cfg, min(short, 2)))
    stuck = db.one("SELECT 1 x FROM reels WHERE state IN ('uncertain','publishing')")
    if not stuck and not publisher.gates(cfg) and publisher.due_slot(cfg):
        if not db.one("SELECT 1 x FROM reels WHERE state IN ('ready','scripted') AND is_test=0"):
            content.research(cfg); content.make_scripts(cfg, 1)
        if not db.one("SELECT 1 x FROM reels WHERE state='ready' AND is_test=0"):
            out["render"] = render_pending(cfg, test=False, limit=1)
    out["publish"] = publisher.tick(cfg) if secrets.get("ig_token") else {"did": "nothing", "why": "no token"}
    out["blocked_by"], out["next_slot"] = publisher.gates(cfg), publisher.next_slot(cfg)
    return out


def status_markdown(cfg: dict) -> str:
    n = {r["state"]: r["n"] for r in db.q("SELECT state,COUNT(*) n FROM reels WHERE is_test=0 GROUP BY state")}
    g = publisher.gates(cfg)
    rows = db.q("SELECT title,state,published_at,permalink,error FROM reels WHERE is_test=0 ORDER BY COALESCE(published_at,updated_at) DESC LIMIT 15")
    ev = db.q("SELECT at,level,area,message FROM events ORDER BY id DESC LIMIT 25")
    spent = db.one("SELECT COALESCE(SUM(amount_inr),0) s FROM ledger")["s"]
    left = None
    if cfg["content"].get("kind") == "story":
        seen = {r["title"] for r in db.q("SELECT title FROM reels WHERE is_test=0 AND state!='rejected'")}
        bank = json.loads((config.CODE / "content" / cfg["content"].get("bank", "stories_hi.json")).read_text())
        left = sum(1 for b in bank if b["title"] not in seen) + n.get("scripted", 0) + n.get("ready", 0)
    st: dict = {}
    for r in db.q("SELECT v FROM kv WHERE k LIKE 'story:%'"):
        k = json.loads(r["v"]).get("state", "?"); st[k] = st.get(k, 0) + 1
    return "\n".join([
        "# Reels Factory status", "", f"Updated {db.now()} UTC", "",
        f"- **Posting:** {'LIVE' if not g else 'not posting: ' + '; '.join(g)}",
        f"- **Next slot:** {publisher.next_slot(cfg)}",
        f"- **Published:** {n.get('published', 0)}  |  **Queued:** {n.get('scripted', 0) + n.get('ready', 0)}  |  **Failed:** {n.get('failed', 0) + n.get('rejected', 0)}  |  **Checking with Instagram:** {n.get('uncertain', 0)}",
        *([f"- **Stories left to post:** {left} (about {left / max(1, cfg['schedule']['max_per_day']):.0f} days at {cfg['schedule']['max_per_day']} a day)"] if left is not None else []),
        f"- **Story teasers:** {st.get('published', 0)} posted" + (f", {st.get('failed', 0) + st.get('unknown', 0)} not posted" if st.get('failed') or st.get('unknown') else ""),
        f"- **Paid expenditure:** Rs {spent:g}", "", "## Reels", "", "| Title | State | Published (UTC) | Link / error |", "|---|---|---|---|",
        *[f"| {r['title']} | {r['state']} | {r['published_at'] or ''} | {r['permalink'] or (r['error'] or '')[:80]} |" for r in rows],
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

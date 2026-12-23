"""Local dashboard and the API that n8n calls. Listens on this computer only."""
from __future__ import annotations

import hmac
import json
import secrets as pysecrets
import shutil
import threading
import time
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file, send_from_directory

from . import comfy, config, content, db, identity, llm, net, pipeline, publisher

app = Flask(__name__, static_folder=None)
WEB = Path(__file__).parent / "web"
_cache: dict = {}


def api_token() -> str:
    p = config.DATA / "api_token"
    if not p.exists():
        config.DATA.mkdir(parents=True, exist_ok=True)
        p.touch(mode=0o600); p.write_text(pysecrets.token_urlsafe(32))
    return p.read_text().strip()


@app.before_request
def guard():
    # Host check stops a web page from reaching the dashboard through DNS tricks;
    # the token stops any other site or program from pressing its buttons.
    if (request.host.rsplit(":", 1)[0]) not in ("127.0.0.1", "localhost"):
        abort(403)
    if request.path.startswith("/api/") and not hmac.compare_digest(request.headers.get("X-Factory-Token", ""), api_token()):
        abort(401)


@app.after_request
def headers(r):
    r.headers["X-Frame-Options"] = "DENY"; r.headers["Referrer-Policy"] = "no-referrer"; r.headers["X-Content-Type-Options"] = "nosniff"
    if r.mimetype == "text/html":
        r.headers["Cache-Control"] = "no-store"
        r.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:"
    return r


@app.errorhandler(Exception)
def oops(e):
    code = getattr(e, "code", 500)
    if code == 500:
        db.log("server", f"{type(e).__name__}: {e}", "error")
    from .secrets import redact
    return jsonify(error=redact(getattr(e, "description", None) or e)), code if isinstance(code, int) else 500


@app.get("/")
def home():
    return (WEB / "index.html").read_text().replace("__TOKEN__", api_token())


@app.get("/font.ttf")
def font():
    return send_from_directory(config.CODE / "assets" / "fonts", "Montserrat.ttf")


@app.get("/media/<rid>.<ext>")
def media(rid, ext):
    r = db.one("SELECT video_path,cover_path FROM reels WHERE id=?", rid) or abort(404)
    p = r["video_path"] if ext == "mp4" else r["cover_path"]
    if not p or not Path(p).exists():
        abort(404)
    return send_file(p, conditional=True)


@app.get("/reference.png")
def reference():
    r = identity.locked().get(config.load()["renderer"]) or abort(404)
    return send_file(config.IDENTITY / r["reference"])


def _slow(key, ttl, fn):
    v = _cache.get(key)
    if not v or time.time() - v[0] > ttl:
        _cache[key] = v = (time.time(), fn())
    return v[1]


@app.get("/api/status")
def status():
    cfg = config.load()
    n = {r["state"]: r["n"] for r in db.q("SELECT state,COUNT(*) n FROM reels WHERE is_test=0 GROUP BY state")}
    size = _slow("size", 60, lambda: sum(f.stat().st_size for f in config.DATA.rglob("*") if f.is_file()))
    du = shutil.disk_usage(config.DATA)
    spent = db.one("SELECT COALESCE(SUM(amount_inr),0) s, COUNT(*) n FROM ledger")
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    mid = datetime.now(ZoneInfo(cfg["schedule"]["timezone"])).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat(timespec="seconds")
    ok, why = _slow("llm", 20, lambda: llm.available(cfg))
    return jsonify(
        name=content.profile()["name"], identity=identity.check(cfg), locked={k: v.get("at") for k, v in identity.locked().items()},
        renderer=cfg["renderer"], counts={k: n.get(k, 0) for k in ("scripted", "rendering", "ready", "publishing", "uncertain", "published", "failed", "rejected")},
        tests_passed=publisher.tests_passed(cfg), today=db.one("SELECT COUNT(*) n FROM reels WHERE published_at>=?", mid)["n"], max_per_day=cfg["schedule"]["max_per_day"],
        next_slot=publisher.next_slot(cfg), paused=db.get("paused", False), live=db.get("live", False), gates=publisher.gates(cfg),
        engine=cfg["schedule"]["engine"], n8n_seen=db.get("n8n_seen"),
        jobs=db.q("SELECT * FROM jobs ORDER BY id DESC LIMIT 5"),
        instagram=db.get("ig_verified"), storage={"used_mb": round(size / 1e6, 1), "free_gb": round(du.free / 1e9, 1), "reserve_gb": cfg["storage"]["min_free_gb"]},
        cost={"spent_inr": spent["s"], "entries": spent["n"], "allowed_hosts": net.FREE_HOSTS},
        services={"script_model": {"ok": ok, "note": why}, "comfyui": _slow("comfy", 20, lambda: comfy.status(cfg)) if cfg["renderer"] == "comfyui" else {"ok": None}},
        reels=[{**{k: r[k] for k in ("id", "title", "state", "is_test", "created_at", "published_at", "permalink", "error", "source", "renderer")},
                "video": bool(r["video_path"]), "seconds": (json.loads(r["qa"]) if r["qa"] else {}).get("measured", {}).get("seconds")}
               for r in db.q("SELECT * FROM reels ORDER BY COALESCE(published_at,updated_at) DESC LIMIT 60")],
        events=db.q("SELECT * FROM events ORDER BY id DESC LIMIT 40"),
        errors=db.q("SELECT * FROM events WHERE level='error' ORDER BY id DESC LIMIT 10"))


@app.get("/api/reel/<rid>")
def reel(rid):
    r = db.one("SELECT * FROM reels WHERE id=?", rid) or abort(404)
    s = json.loads(r["script"])
    return jsonify({**r, "script": s, "qa": json.loads(r["qa"]) if r["qa"] else None, "caption": content.caption(s)})


@app.post("/api/reel/<rid>/<act>")
def act(rid, act):
    r = db.one("SELECT * FROM reels WHERE id=?", rid) or abort(404)
    if act == "reject" and r["state"] in ("scripted", "ready", "failed"):
        n = db.run("UPDATE reels SET state='rejected', error='rejected by you', updated_at=? WHERE id=? AND state=?", db.now(), rid, r["state"])
    elif act == "retry" and r["state"] in ("failed", "rejected") and not r["publish_sent_at"]:
        good = r["video_path"] and Path(r["video_path"]).exists() and (json.loads(r["qa"]) if r["qa"] else {}).get("ok")
        n = db.run("UPDATE reels SET state=?, error=NULL, render_attempts=0, publish_attempts=0, updated_at=? WHERE id=? AND state=?",
                   "ready" if good else "scripted", db.now(), rid, r["state"])
    else:
        abort(409, f"cannot {act} a Reel that is {r['state']}")
    db.log("dashboard", act, reel_id=rid)
    return jsonify(ok=bool(n))


# --------------------------------------------------------- switches and stages
@app.post("/api/pause")
def pause():
    db.put("paused", True); db.log("dashboard", "paused"); return jsonify(paused=True)


@app.post("/api/resume")
def resume():
    db.put("paused", False); db.log("dashboard", "resumed"); return jsonify(paused=False)


def _cfg():
    if request.headers.get("X-Caller") == "n8n":
        db.put("n8n_seen", db.now())
    return config.load()


@app.post("/api/stage/research")
def s_research():
    cfg = _cfg()
    if db.get("paused", False):
        return jsonify(go=False, why="paused by you")
    n = pipeline.plan(cfg)
    return jsonify(go=n > 0, to_make=n, topics=content.research(cfg) if n else 0, why=None if n else "enough Reels are waiting")


@app.post("/api/stage/scripts")
def s_scripts():
    cfg = _cfg(); made = content.make_scripts(cfg, pipeline.plan(cfg))
    return jsonify(made=made, go=bool(made) or bool(db.one("SELECT 1 x FROM reels WHERE state='scripted'")))


@app.post("/api/stage/identity")
def s_identity():
    r = identity.check(_cfg())
    if not r["ok"]:
        db.log("identity", "; ".join(r["problems"]), "error")
    return jsonify(go=r["ok"], **r)


@app.post("/api/stage/render")
def s_render():
    return jsonify(job=pipeline.job("render", pipeline.render_pending, _cfg()))


@app.get("/api/job/<int:jid>")
def s_job(jid):
    j = db.one("SELECT * FROM jobs WHERE id=?", jid) or abort(404)
    return jsonify({**j, "job": jid, "running": j["state"] == "running"})


@app.post("/api/stage/publish")
def s_publish():
    return jsonify(publisher.tick(_cfg()))


@app.post("/api/stage/maintain")
def s_maintain():
    return jsonify(pipeline.maintain(_cfg()))


@app.post("/api/produce")
def s_produce():
    return jsonify(job=pipeline.job("produce", pipeline.produce, _cfg()))


@app.post("/api/note")
def s_note():
    db.log("n8n", str((request.get_json(silent=True) or {}).get("message", "workflow error"))[:500], "error"); return jsonify(ok=True)


def main():
    cfg = config.load(); api_token(); pipeline.recover()
    if cfg["schedule"]["engine"] == "builtin":
        threading.Thread(target=pipeline.builtin_scheduler, args=(threading.Event(),), daemon=True).start()
    from werkzeug.serving import make_server
    import logging; logging.getLogger("werkzeug").setLevel(logging.ERROR)
    print(f"Dashboard: http://{cfg['server']['host']}:{cfg['server']['port']}", flush=True)
    make_server(cfg["server"]["host"], cfg["server"]["port"], app, threaded=True).serve_forever()

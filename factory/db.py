from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config, secrets


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    config.DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DATA / "factory.db", timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript((config.CODE / "factory" / "schema.sql").read_text())
    return c


@contextmanager
def session():
    c = connect()
    try:
        yield c
    finally:
        c.close()


def q(sql: str, *a) -> list[dict]:
    with session() as c:
        return [dict(r) for r in c.execute(sql, a).fetchall()]


def one(sql: str, *a) -> dict | None:
    r = q(sql, *a)
    return r[0] if r else None


def run(sql: str, *a) -> int:
    with session() as c:
        return c.execute(sql, a).rowcount


def log(area: str, message: object, level: str = "info", reel_id: str | None = None) -> None:
    msg = secrets.redact(message)[:2000]
    run("INSERT INTO events(at,level,area,reel_id,message) VALUES(?,?,?,?,?)", now(), level, area, reel_id, msg)
    config.LOGS.mkdir(parents=True, exist_ok=True)
    with open(config.LOGS / "factory.log", "a") as f:
        f.write(f"{now()} {level.upper():5} {area:9} {reel_id or '-':12} {msg}\n")


def get(k: str, default=None):
    r = one("SELECT v FROM kv WHERE k=?", k)
    return json.loads(r["v"]) if r else default


def put(k: str, v) -> None:
    run("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, json.dumps(v))


def update_reel(rid: str, **f) -> None:
    f["updated_at"] = now()
    if f.get("error"):
        f["error"] = secrets.redact(f["error"])[:1000]
    run(f"UPDATE reels SET {','.join(k + '=?' for k in f)} WHERE id=?", *f.values(), rid)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


@contextmanager
def lock(name: str, ttl_s: int):
    """Cross-process lock. Yields False if someone else holds it."""
    import threading
    me = f"{os.getpid()}:{threading.get_ident()}:{time.time_ns()}"
    k = f"lock:{name}"
    with session() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        held = json.loads(r["v"]) if r else None
        free = not held or held["until"] < time.time() or not _alive(int(held["by"].split(":")[0]))
        if free:
            c.execute("INSERT OR REPLACE INTO kv(k,v) VALUES(?,?)", (k, json.dumps({"by": me, "until": time.time() + ttl_s})))
        c.execute("COMMIT")
    try:
        yield free
    finally:
        if free:
            run("DELETE FROM kv WHERE k=? AND json_extract(v,'$.by')=?", k, me)

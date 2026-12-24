"""The photo look: one photoreal still per shot of a story, made ahead of time.

ComfyUI makes the stills on a machine without a graphics card (GitHub's free runner), which
takes about a minute a picture, so they are never made while a post is waiting. A separate
"Photos" run makes them for the stories that are coming up and stores each story's set as one
zip file; the run that posts only fetches the set for its story. A story whose set is not there,
or for which nobody has written down what each scene shows (content/shots_en.json), keeps the
drawn look. The post never waits for a photo.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from . import config, db

DIR, OUTBOX = config.DATA / "stills", config.DATA / "stills_out"
LEAD = "RAW photo, "
FACE = re.compile(r"^(?:close-up|medium close-up|medium shot|close-up portrait|portrait) of \{(\w+)\}")


def settings(cfg: dict) -> dict:
    return cfg.get("photo") or {}


def on(cfg: dict) -> bool:
    return bool(settings(cfg).get("enabled"))


@lru_cache(maxsize=4)
def _book(path: str, stamp: float) -> dict:
    return json.loads(Path(path).read_text())


def book(cfg: dict) -> dict:
    p = config.CODE / "content" / settings(cfg).get("shots", "shots_en.json")
    return _book(str(p), p.stat().st_mtime) if p.exists() else {}


def plan(cfg: dict, script: dict) -> dict | None:
    """What has to be made for this story: {'key', 'title', 'shots': {id: prompt}, 'scenes': [id, ...], 'who': {id: name}}.
    None when nobody has described its pictures, or the description does not fit the story."""
    e = book(cfg).get(script.get("title", ""))
    if not e or len(e.get("scenes", ())) != len(script.get("scenes", ())):
        return None
    c, shots, who = settings(cfg), {}, {}
    try:
        for sid in dict.fromkeys(e["scenes"]):
            shots[sid] = LEAD + e["shots"][sid].format_map(e.get("cast", {})) + c.get("style", "")
            m = FACE.match(e["shots"][sid])
            if m:
                who[sid] = m.group(1)
    except (KeyError, IndexError, ValueError):
        return None
    made_with = [c.get("version", 1), c.get("checkpoint"), c.get("width"), c.get("height"), c.get("steps"), c.get("guidance"), c.get("hires"), sorted(shots.items())]
    key = hashlib.sha1(json.dumps(made_with, ensure_ascii=False).encode()).hexdigest()[:12]
    return {"key": key, "title": script["title"], "shots": shots, "scenes": list(e["scenes"]), "who": who}


def seed(title: str, sid: str, attempt: int = 0) -> int:
    return int(hashlib.sha1(f"{title}|{sid}".encode()).hexdigest()[:8], 16) + attempt


def complete(pl: dict) -> bool:
    d = DIR / pl["key"]
    return all((d / f"{sid}.jpg").exists() for sid in pl["shots"])


def stills(cfg: dict, script: dict) -> list[Image.Image] | None:
    """The pictures for the renderer, one per scene. None unless the photo look is switched on for
    posts and every picture of this story is on this machine."""
    c = settings(cfg)
    if not (c.get("enabled") and c.get("live")):
        return None
    pl = plan(cfg, script)
    if not pl or not complete(pl):
        return None
    got = {sid: Image.open(DIR / pl["key"] / f"{sid}.jpg").convert("RGB") for sid in pl["shots"]}
    return [got[sid] for sid in pl["scenes"]]


def upcoming(cfg: dict, n: int) -> list[dict]:
    """The next stories in the order they will be posted: those already queued, then the bundled
    ones that have not been used yet."""
    out = [json.loads(r["script"]) for r in db.q("SELECT script FROM reels WHERE is_test=0 AND state IN ('scripted','rendering','ready') ORDER BY created_at, rowid")]
    seen = {r["title"] for r in db.q("SELECT title FROM reels WHERE is_test=0 AND state!='rejected'")}
    bank = json.loads((config.CODE / "content" / cfg["content"].get("bank", "stories_hi.json")).read_text())
    out += [b for b in bank if b["title"] not in seen]
    return [s for s in out if s.get("kind") == "story"][:n]


def keys(cfg: dict, n: int | None = None) -> list[tuple[str, str]]:
    """(key, title) of the coming stories that can have photos, nearest first."""
    if not on(cfg):
        return []
    out = []
    for s in upcoming(cfg, n or settings(cfg).get("ahead", 8)):
        pl = plan(cfg, s)
        if pl:
            out.append((pl["key"], pl["title"]))
    return out


def name(key: str) -> str:
    return f"stills-{key}.zip"


def missing(cfg: dict, have: set[str]) -> list[tuple[str, str]]:
    return [(k, t) for k, t in keys(cfg) if name(k) not in have]


# ------------------------------------------------------------------ making them
def _faces(img: np.ndarray) -> list:
    try:
        from . import identity
        return identity.faces(img)
    except Exception:          # the face models are not on this machine: nothing is checked
        return []


def make(cfg: dict, script: dict, deadline: float | None = None, still=None) -> dict:
    """Makes every picture of one story that is not on disk yet. Stops, leaving the story
    unfinished, when the next picture would not be done by `deadline`."""
    from . import comfy
    still = still or comfy.photo
    c, pl = settings(cfg), plan(cfg, script)
    d = DIR / pl["key"]; d.mkdir(parents=True, exist_ok=True)
    mp = d / "meta.json"
    meta = json.loads(mp.read_text()) if mp.exists() else {"title": pl["title"], "key": pl["key"], "shots": {}}
    took = [m["seconds"] for m in meta["shots"].values()] or [float(c.get("seconds_per_photo", 90))]
    ref = {k: np.float32(v) for k, v in meta.get("faces", {}).items()}       # each person's face as first seen in this story
    like_of = lambda f, w: max((float(np.dot(np.ravel(x[0]), ref[w]) / (np.linalg.norm(x[0]) * np.linalg.norm(ref[w]))) for x in f), default=-1.0)
    save = lambda: mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    for sid, prompt in pl["shots"].items():
        p = d / f"{sid}.jpg"
        if p.exists():
            continue
        if deadline and time.time() + max(took) * 1.15 > deadline:
            save()
            return {"title": pl["title"], "key": pl["key"], "done": False, "made": len(meta["shots"]), "of": len(pl["shots"])}
        t, best, who = time.time(), None, pl["who"].get(sid)
        # A picture that should show one person's face is made once more when no face is found in
        # it, or when the face is far from that person's face in an earlier picture; the better
        # of the two is kept.
        tries = 0
        for a in range(1 + int(c.get("retries", 1)) if who else 1):
            tries += 1
            img = still(cfg, prompt, seed(pl["title"], sid, a))
            f = _faces(img) if who else []
            like = like_of(f, who) if who in ref else None
            score = (len(f) > 0) + (like or 0.0)
            if best is None or score > best[0]:
                best = (score, img, f, like, a)
            good = bool(f) and (like is None or like >= float(c.get("same_face", .3)))
            if not who or good or (deadline and time.time() + max(took) > deadline):
                break
        _, img, f, like, a = best
        if who and who not in ref and f:
            ref[who] = np.ravel(max(f, key=lambda x: x[2])[0]).astype(np.float32)
            meta.setdefault("faces", {})[who] = [round(float(v), 5) for v in ref[who]]
        Image.fromarray(img).save(p, quality=int(c.get("jpeg_quality", 92)))
        took.append(time.time() - t)
        meta["shots"][sid] = {"seconds": round(time.time() - t, 1), "seed": seed(pl["title"], sid, a), "tries": tries, "who": who,
                              "faces": len(f) if who else None, "same_face": None if like is None else round(like, 2)}
    meta["made_at"] = db.now()
    save()
    return {"title": pl["title"], "key": pl["key"], "done": True, "made": len(meta["shots"]), "of": len(pl["shots"]),
            "seconds": round(sum(m["seconds"] for m in meta["shots"].values()))}


def pack(key: str) -> Path:
    OUTBOX.mkdir(parents=True, exist_ok=True)
    z = OUTBOX / name(key)
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
        for p in sorted((DIR / key).iterdir()):
            f.write(p, p.name)
    return z


def unpack(path: str | Path) -> str | None:
    """Puts a fetched set in place. Only plain picture files and the notes file are taken out of it."""
    m = re.fullmatch(r"stills-([0-9a-f]{12})\.zip", Path(path).name)
    if not m:
        return None
    d = DIR / m.group(1); d.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as f:
        for n in f.namelist():
            if re.fullmatch(r"[A-Za-z0-9_]{1,24}\.jpg|meta\.json", n):
                (d / n).write_bytes(f.read(n))
    return m.group(1)


def run(cfg: dict, minutes: float, have: set[str], still=None) -> dict:
    """One Photos run: makes sets for the coming stories that have none, nearest first, for at
    most `minutes`. Finished sets are left in the outbox as zip files for the workflow to store."""
    deadline, out = time.time() + minutes * 60, []
    todo = missing(cfg, have)
    by = {s["title"]: s for s in upcoming(cfg, settings(cfg).get("ahead", 8))}
    for key, title in todo:
        r = make(cfg, by[title], deadline, still)
        if r["done"]:
            r["file"] = str(pack(key))
        out.append(r)
        if not r["done"]:
            break
    return {"wanted": len(todo), "made": sum(r["done"] for r in out), "stories": out}

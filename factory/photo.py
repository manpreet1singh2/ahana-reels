"""The photo look: one photoreal still per shot of a story, made ahead of time and checked.

ComfyUI makes the stills on a machine without a graphics card (GitHub's free runner). That takes
minutes a picture, so they are never made while a post is waiting: a separate "Photos" run makes
them for the stories that are coming up and stores each story's set as one zip file; the run that
posts only fetches the set of its story.

A set is used in a post only when
  - someone has written down what each scene shows (content/shots_en.json),
  - every picture of the set is there, and
  - the set has been looked at and passed ("ok" in the story's entry names exactly this set;
    change one prompt or one seed and it is a different set, to be looked at again).
In every other case the story keeps the drawn look. A post never waits for a photo.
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
FACE = re.compile(r"^(?:close-up portrait|medium close-up|close-up|medium shot|portrait) of \{(\w+)\}")
NAME = re.compile(r"stills-([0-9a-f]{12})-([0-9a-f]{12})\.zip")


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


def _sha(x, n: int) -> str:
    return hashlib.sha1(json.dumps(x, ensure_ascii=False).encode()).hexdigest()[:n]


SEX = re.compile(r"\b(\d+) year old Indian (man|men|woman|women)\b")


def _look(text: str) -> str:
    """A character's look as the model takes it best: the first part (age, sex) gets weight, so
    that the picture shows that person and not whoever the model draws by habit (read on
    24 Dec 2026: a "farmer" and a "watchmaker" without the word "man" came out as women, and
    without weight a 50 year old came out 30). Everybody is asked for fully clothed."""
    head, sep, rest = text.partition(", ")
    return f"({head}:1.3){sep}{rest}, (fully clothed:1.2)"


def people(e: dict, text: str) -> str:
    """Who a picture shows: 'w' when a woman is in it, 'm' when only men are, 'o' when nobody
    is. Every person in a picture is either one of the cast or written out in the same form
    ("a 45 year old Indian man, a cook, ..."); a picture that names no such person must say
    "no people". Anything else is an error (ValueError), and the story keeps the drawn look."""
    found = set()
    for k in re.findall(r"\{(\w+)\}", text):
        m = SEX.search(e["cast"][k].partition(", ")[0])
        if not m:
            raise ValueError(f"{k}: the look must start with an age and 'Indian man' or 'Indian woman'")
        found.add(m.group(2))
    found |= {m.group(2) for m in SEX.finditer(text)}
    if not found:
        if "no people" not in text:
            raise ValueError("a picture names nobody and does not say 'no people'")
        return "o"
    if "no people" in text:
        raise ValueError("a picture names a person and says 'no people'")
    return "w" if found & {"woman", "women"} else "m"


def plan(cfg: dict, script: dict) -> dict | None:
    """What this story needs: its pictures, each with the prompt, the seed and the file it is
    kept under (a name made from everything that decides how the picture comes out), and whether
    this exact set has been passed. None when nobody has described the story's pictures, or the
    description does not fit the story."""
    title = script.get("title", "")
    e = book(cfg).get(title)
    if not e or len(e.get("scenes", ())) != len(script.get("scenes", ())):
        return None
    c, shots, who = settings(cfg), {}, {}
    from . import comfy
    try:
        cast = {k: _look(v) for k, v in e.get("cast", {}).items()}
        kinds = {sid: people(e, e["shots"][sid]) for sid in dict.fromkeys(e["scenes"])}
        # A story with a woman in any of its pictures is made, all of it, the way photo.with_women says
        # (another model, which keeps people dressed as they are described); the others the usual way.
        mode = (c.get("with_women") or {}) if "w" in kinds.values() else {}
        if "w" in kinds.values() and not c.get("women", True):
            return None                 # pictures of women are switched off (photo.women): the story keeps the drawn look
        how = {**{k: c.get(k) for k in ("checkpoint", "width", "height", "steps", "guidance")}, **{k: v for k, v in mode.items() if k not in ("style", "negative")}}
        for sid, kind in kinds.items():
            prompt = LEAD + e["shots"][sid].format_map(cast) + mode.get("style", c.get("style", ""))
            negative = mode.get("negative", "") + comfy.negative(kind)
            m = FACE.match(e["shots"][sid])
            if m:
                who[sid] = m.group(1)
            # Every portrait of one person starts from the same noise: with the same words for the
            # person in front, the face and the framing stay close from one picture to the next
            # (one seed for the close-ups, another for the wider framings, like two camera positions).
            base = f"{title}|@{m.group(1)}|{'close' if m.group(0).startswith(('close-up', 'portrait')) else 'medium'}" if m else f"{title}|{sid}"
            seed = int(hashlib.sha1(base.encode()).hexdigest()[:8], 16) + int(e.get("seeds", {}).get(sid, 0))
            shots[sid] = {"prompt": prompt, "negative": negative, "kind": kind, "how": how, "seed": seed,
                          "file": _sha([c.get("version", 1), how, prompt, negative, seed], 16)}
    except (KeyError, IndexError, ValueError):
        return None
    key = _sha(sorted(s["file"] for s in shots.values()), 12)
    return {"title": title, "story": hashlib.sha1(title.encode()).hexdigest()[:12], "set": key, "shots": shots, "scenes": list(e["scenes"]), "who": who,
            "passed": e.get("ok") == key or not c.get("review", True)}


def name(pl: dict) -> str:
    return f"stills-{pl['story']}-{pl['set']}.zip"


def complete(pl: dict) -> bool:
    d = DIR / pl["story"]
    return all((d / f"{s['file']}.jpg").exists() for s in pl["shots"].values())


def stills(cfg: dict, script: dict) -> list[Image.Image] | None:
    """The pictures for the renderer, one per scene. None unless the photo look is switched on
    for posts, every picture of this story is on this machine, and the set has been passed."""
    c = settings(cfg)
    if not (c.get("enabled") and c.get("live")):
        return None
    pl = plan(cfg, script)
    if not pl or not pl["passed"] or not complete(pl):
        return None
    got = {sid: Image.open(DIR / pl["story"] / f"{s['file']}.jpg").convert("RGB") for sid, s in pl["shots"].items()}
    return [got[sid] for sid in pl["scenes"]]


def upcoming(cfg: dict, n: int) -> list[dict]:
    """The next stories in the order they will be posted: those already queued, then the bundled
    ones that have not been used yet."""
    out = [json.loads(r["script"]) for r in db.q("SELECT script FROM reels WHERE is_test=0 AND state IN ('scripted','rendering','ready') ORDER BY created_at, rowid")]
    seen = {r["title"] for r in db.q("SELECT title FROM reels WHERE is_test=0 AND state!='rejected'")}
    bank = json.loads((config.CODE / "content" / cfg["content"].get("bank", "stories_hi.json")).read_text())
    out += [b for b in bank if b["title"] not in seen]
    return [s for s in out if s.get("kind") == "story"][:n]


def plans(cfg: dict, n: int | None = None) -> list[dict]:
    """The plans of the coming stories that can have photos, nearest first."""
    if not on(cfg):
        return []
    return [pl for pl in (plan(cfg, s) for s in upcoming(cfg, n or settings(cfg).get("ahead", 8))) if pl]


def missing(cfg: dict, have: set[str], shard: tuple[int, int] | None = None, only: list[str] | None = None) -> list[dict]:
    """The coming stories whose current set is not stored yet. `shard` (i, n) takes every n-th of
    them, so that several runs can work side by side without doing the same story; `only` takes
    the named stories (their 12-letter keys), in that order."""
    todo = [pl for pl in plans(cfg) if name(pl) not in have and blocked_name(pl) not in have]
    if only is not None:
        by = {pl["story"]: pl for pl in todo}
        return [by[k] for k in only if k in by]
    return [pl for k, pl in enumerate(todo) if k % shard[1] == shard[0]] if shard else todo


def jobs(cfg: dict, have: set[str], most: int) -> list[dict]:
    """The missing sets dealt out to at most `most` jobs that work side by side, nearest story
    first: each job is told its own stories, so no two can take the same one."""
    todo = missing(cfg, have)
    n = min(most, len(todo))
    return [{"job": j, "stories": ",".join(pl["story"] for pl in todo[j::n]), "titles": " | ".join(pl["title"] for pl in todo[j::n])} for j in range(n)]


def checkpoints(cfg: dict, have: set[str], only: list[str] | None = None) -> list[str]:
    """The model files the missing sets (of the named stories) are made with."""
    return sorted({x["how"]["checkpoint"] for pl in missing(cfg, have, None, only) for x in pl["shots"].values()})


def reusable(cfg: dict, have: set[str], shard: tuple[int, int] | None = None, only: list[str] | None = None) -> list[str]:
    """Stored sets of an earlier version of the stories that are about to be made again. Their
    unchanged pictures are kept, so that only what changed is made."""
    stories = {pl["story"] for pl in missing(cfg, have, shard, only)}
    return sorted(h for h in have if (m := NAME.fullmatch(h)) and m.group(1) in stories)


# ------------------------------------------------------------------ making them
def _faces(img: np.ndarray) -> list:
    try:
        from . import identity
        return identity.faces(img)
    except Exception:          # the face models are not on this machine: nothing is checked
        return []


def _exposed(img: np.ndarray) -> list[str]:
    from . import safety
    return safety.exposed(img)      # raises when the detector is not installed: then no photo is made at all


def blocked_name(pl: dict) -> str:
    """The note left in the store for a set that could not be made: it is not tried again until
    its prompts or seeds are changed (which makes it another set)."""
    return f"blocked-{pl['story']}-{pl['set']}.txt"


def make(cfg: dict, script: dict, deadline: float | None = None, still=None) -> dict:
    """Makes every picture of one story that is not on disk yet. A picture is kept only when the
    exposure detector finds nothing on it and, if it should show nobody, no face is in it; one
    that fails is made again from other seeds (photo.retries). When none of the tries can be
    kept the story gets no set ("blocked") and keeps the drawn look. Stops, leaving the story
    unfinished, when the next picture would not be done by `deadline`."""
    from . import comfy
    still = still or comfy.photo
    c, pl = settings(cfg), plan(cfg, script)
    d = DIR / pl["story"]; d.mkdir(parents=True, exist_ok=True)
    mp = d / "meta.json"
    meta = json.loads(mp.read_text()) if mp.exists() else {"title": pl["title"], "shots": {}}
    took = [m["each"] for m in meta["shots"].values() if m.get("each")] or [float(c.get("seconds_per_photo", 200))]
    out = {"title": pl["title"], "file": name(pl), "of": len(pl["shots"])}
    save = lambda: mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    made = lambda: sum((d / f"{x['file']}.jpg").exists() for x in pl["shots"].values())
    for sid, s in pl["shots"].items():
        p = d / f"{s['file']}.jpg"
        if p.exists():
            continue
        if deadline and time.time() + max(took) * 1.1 > deadline:
            save()
            return {**out, "done": False, "made": made()}
        t, best, who, tries, refused = time.time(), None, pl["who"].get(sid), 0, []
        for a in range(1 + int(c.get("retries", 2))):
            tries += 1
            img = still(cfg, s["prompt"], s["seed"] + 1000 * a, s["negative"], s["how"])
            bad = _exposed(img)
            f = _faces(img) if who or s["kind"] == "o" else []
            # A face of some size in a picture that should show nobody means the model drew a person
            # after all (a tiny one, as on a newspaper page or a poster in the picture, is let be).
            if s["kind"] == "o" and any(x[2] >= float(c.get("nobody_face", .03)) for x in f):
                bad = bad + ["a face in a picture that should show nobody"]
            if bad:
                refused.append(bad)
            elif best is None or (who and len(f) > len(best[1])):
                best = (img, f, a)
            # Good enough: a picture that may be kept and, if it is a portrait, shows a face.
            if (best and (not who or best[1])) or (deadline and time.time() + max(took) > deadline):
                break
        each = (time.time() - t) / tries
        took.append(each)
        note = {"shot": sid, "kind": s["kind"], "seconds": round(time.time() - t, 1), "each": round(each, 1), "tries": tries, "who": who, "refused": refused}
        if best is None:               # nothing fit to keep: the story gets no set, and no more time is spent on it
            meta["shots"][s["file"]] = {**note, "kept": False}
            save()
            return {**out, "done": False, "made": made(), "blocked": {sid: refused}}
        img, f, a = best
        Image.fromarray(img).save(p, quality=int(c.get("jpeg_quality", 92)))
        meta["shots"][s["file"]] = {**note, "kept": True, "seed": s["seed"] + 1000 * a, "faces": len(f) if who else None,
                                    "face": [round(float(v), 4) for v in np.ravel(max(f, key=lambda x: x[2])[0])] if who and f else None}
        save()
    meta["made_at"] = db.now()
    save()
    return {**out, "done": True, "made": len(pl["shots"]), "seconds": round(sum(meta["shots"][s["file"]].get("seconds", 0) for s in pl["shots"].values()))}


def likeness(pl: dict) -> dict:
    """Per person, how alike their face is across the story's pictures: the lowest and the middle
    score of every pair (0.363 is the face model's own line for 'the same person')."""
    mp = DIR / pl["story"] / "meta.json"
    meta = json.loads(mp.read_text())["shots"] if mp.exists() else {}
    by: dict[str, list] = {}
    for sid, w in pl["who"].items():
        m = meta.get(pl["shots"][sid]["file"]) or {}
        if m.get("face"):
            by.setdefault(w, []).append(np.float32(m["face"]))
    out = {}
    for w, fs in by.items():
        pairs = sorted(float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b))) for i, a in enumerate(fs) for b in fs[i + 1:])
        if pairs:
            out[w] = {"pictures": len(fs), "lowest": round(pairs[0], 2), "middle": round(pairs[len(pairs) // 2], 2)}
    return out


def pack(pl: dict) -> Path:
    """The story's current set as one file: its pictures and the notes about them, nothing older."""
    OUTBOX.mkdir(parents=True, exist_ok=True)
    z, d = OUTBOX / name(pl), DIR / pl["story"]
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
        for s in pl["shots"].values():
            f.write(d / f"{s['file']}.jpg", f"{s['file']}.jpg")
        if (d / "meta.json").exists():
            f.write(d / "meta.json", "meta.json")
    return z


def unpack(path: str | Path) -> str | None:
    """Puts a fetched set in place. Only plain picture files and the notes file are taken out of it."""
    m = NAME.fullmatch(Path(path).name)
    if not m:
        return None
    d = DIR / m.group(1); d.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as f:
        for n in f.namelist():
            if re.fullmatch(r"[0-9a-f]{16}\.jpg", n):
                (d / n).write_bytes(f.read(n))
            elif n == "meta.json":           # notes of an older set of the same story are kept, the newer ones win
                old = json.loads((d / n).read_text()) if (d / n).exists() else {"shots": {}}
                new = json.loads(f.read(n)); new["shots"] = {**old.get("shots", {}), **new.get("shots", {})}
                (d / n).write_text(json.dumps(new, ensure_ascii=False, indent=1))
    return m.group(1)


def run(cfg: dict, minutes: float, have: set[str], still=None, shard: tuple[int, int] | None = None, only: list[str] | None = None) -> dict:
    """One Photos run: makes sets for the coming stories that have none, nearest first, for at
    most `minutes`. Finished sets are left in the outbox as zip files for the workflow to store;
    for a set that could not be made a note is left there instead."""
    deadline, out = time.time() + minutes * 60, []
    todo = missing(cfg, have, shard, only)
    by = {s["title"]: s for s in upcoming(cfg, settings(cfg).get("ahead", 8))}
    for pl in todo:
        if still is None:               # the next story may be made with another model: the one in memory is let go first
            from . import comfy
            comfy.free(cfg)
        r = make(cfg, by[pl["title"]], deadline, still)
        if r["done"]:
            pack(pl); r["faces_alike"] = likeness(pl)
        elif r.get("blocked"):
            OUTBOX.mkdir(parents=True, exist_ok=True)
            (OUTBOX / blocked_name(pl)).write_text(json.dumps({"title": pl["title"], "blocked": r["blocked"]}, ensure_ascii=False, indent=1))
        out.append(r)
        if not r["done"] and not r.get("blocked"):      # out of time
            break
    return {"wanted": len(todo), "made": sum(r["done"] for r in out), "blocked": sum(bool(r.get("blocked")) for r in out), "stories": out}

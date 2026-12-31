"""Publishing state machine. One Reel at a time, never twice.

    ready -> container created -> uploaded -> processed -> publish SENT -> published
                                      |                        |
                                      |                        +-> uncertain -> asks Meta what happened
                                      +-> still processing: the same container is checked again later

Everything before SENT is private to Meta's staging area and safe to repeat. The
intent to publish is written to disk before the request leaves. If the answer is
lost, the Reel is 'uncertain', and nothing else publishes until Meta confirms.
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, content, db, instagram, secrets
from .instagram import ApiError, Client, Processing, Unknown

MAX_TRIES, SETTLE_S = 3, 600
UPLOAD_RETRY_S = 20
POLL_S, POLLS = 20, 24
# After 'processing failed': watch the same container this long (five minutes) before sending the bytes again. It was a
# minute and a half until 24 Dec 2026; that evening Instagram needed longer, the second send came while it was still
# working, and every container that got the bytes twice then stayed "in progress" for good.
RESCUE_POLL_S, RESCUE_POLLS = 6, 50
AGAIN_POLLS = 9                       # a container an earlier run left with Instagram is watched this many times more, then given up


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def _now() -> datetime:
    return datetime.now(timezone.utc)


_SLOT_KEY = re.compile(r"^(\d{4}-\d\d-\d\d)T\d\d:\d\d[+-]\d\d:\d\d$")


def _posted_on(cfg: dict, local_date) -> int:
    """Posts that count against max_per_day for this local date. A post made for a slot counts for the slot's own day: the
    evening Reel caught up at 00:30 belongs to the day before, so it can never take one of the two posts of the new day."""
    tz = ZoneInfo(cfg["schedule"]["timezone"]); n = 0
    for r in db.q("SELECT slot,published_at,publish_sent_at FROM reels WHERE COALESCE(published_at,publish_sent_at) IS NOT NULL"):
        m = _SLOT_KEY.match(r["slot"] or "")
        day = m.group(1) if m else _dt(r["published_at"] or r["publish_sent_at"]).astimezone(tz).date().isoformat()
        n += day == local_date.isoformat()
    return n


LIVE_FILE = config.CODE / ".github" / "live"


def switched_on() -> bool:
    """Whether this copy of the factory may post at all.

    A copy started with FACTORY_LIVE=false stays silent, unless the file .github/live exists in
    the repository. Adding that file switches the copy on with a commit; removing it switches the
    copy off again. Only one copy may be switched on at a time, or the same story is posted twice."""
    return os.environ.get("FACTORY_LIVE") != "false" or LIVE_FILE.exists()


def gates(cfg: dict) -> list[str]:
    """Reasons live publishing is not allowed right now."""
    g = []
    if db.get("paused", False):
        g.append("paused by you")
    if not switched_on():
        g.append("posting is switched off for this copy (no .github/live file)")
    if not secrets.get("ig_token"):
        g.append("no Instagram token on this machine")
    if not db.get("live", False):
        g.append("live publishing is off")
    v = db.get("ig_verified")
    if not v:
        g.append("Instagram connection is not verified")
    elif v["username"].lower() != cfg["brand"]["handle_expected"].lower().lstrip("@"):
        g.append("verified account is not the one in config")
    elif instagram.is_blocked(cfg, v["username"]):
        g.append("account is on the blocked list")
    elif v["expires_at"] and v["expires_at"] < time.time():
        g.append("Instagram token has expired")
    if tests_passed(cfg) < 3:
        g.append(f"only {tests_passed(cfg)} of 3 test videos have passed")
    return g


def tests_passed(cfg: dict) -> int:
    """Counted per renderer: switching to photoreal needs three new tests."""
    if db.get("cloud_tests_ok:" + cfg["renderer"]):
        return 3
    return db.one("SELECT COUNT(*) n FROM reels WHERE id LIKE 't%' AND state IN ('ready','publishing','uncertain','published') AND renderer=?", cfg["renderer"])["n"]


def queue_tests(cfg: dict) -> int:
    """Your decision: put the passed test videos first in the posting queue."""
    if tests_passed(cfg) < 3:
        raise PermissionError(f"only {tests_passed(cfg)} of 3 test videos have passed")
    n = db.run("UPDATE reels SET is_test=0, updated_at=? WHERE is_test=1 AND state IN ('ready','scripted') AND renderer=?", db.now(), cfg["renderer"])
    db.log("publish", f"{n} test video(s) moved into the posting queue at your request")
    return n


def go_live(cfg: dict) -> None:
    left = [x for x in gates(cfg) if x != "live publishing is off"]
    if left:
        raise PermissionError("Cannot go live: " + "; ".join(left))
    db.put("live", True); db.log("publish", "live publishing switched on")


# ------------------------------------------------------------------- schedule
def slots(cfg: dict, day) -> list[datetime]:
    tz = ZoneInfo(cfg["schedule"]["timezone"])
    return sorted(datetime(day.year, day.month, day.day, *map(int, s.split(":")), tzinfo=tz) for s in cfg["schedule"]["slots"])


def _open(s: dict, x: datetime, at: datetime) -> bool:
    """Whether slot x can still be used at `at`. A missed slot stays open for the grace period,
    so a day that lost some hours is caught up. A slot of the day before closes at `night_cutoff`
    (01:00 unless set): nothing is caught up in the middle of the night, when nobody watches.
    Slots before `starts`, the moment the schedule was last changed, were never missed at all."""
    if at - x > timedelta(minutes=s["slot_grace_minutes"]):
        return False
    if s.get("starts") and x < _dt(s["starts"]):       # before this schedule existed: nothing was missed
        return False
    local = at.astimezone(x.tzinfo)
    if x.date() < local.date():
        return (local.hour, local.minute) < tuple(map(int, s.get("night_cutoff", "01:00").split(":")))
    return True


def due_slot(cfg: dict, at: datetime | None = None) -> str | None:
    s = cfg["schedule"]; at = at or datetime.now(timezone.utc)
    local = at.astimezone(ZoneInfo(s["timezone"]))
    done = db.q("SELECT slot,published_at,publish_sent_at FROM reels WHERE COALESCE(published_at,publish_sent_at) IS NOT NULL")
    times = [r["published_at"] or r["publish_sent_at"] for r in done]
    if _posted_on(cfg, local.date()) >= s["max_per_day"]:
        return None
    if times and at - _dt(max(times)) < timedelta(minutes=s["min_gap_minutes"]):
        return None
    if os.environ.get("FACTORY_POST_NOW") == "true":      # owner asked for one post now; daily limit and gap still apply
        return "manual-" + at.isoformat(timespec="minutes")
    used = {r["slot"] for r in done}
    for d in (local.date() - timedelta(days=1), local.date()):
        for x in slots(cfg, d):
            k = x.isoformat(timespec="minutes")
            if timedelta(0) <= at - x and _open(s, x, at) and k not in used:
                return k
    if os.environ.get("FACTORY_FLEXIBLE") == "true":
        # GitHub starts scheduled runs when it chooses, on some accounts only a few times a day
        # and hours away from the cron time. A run it does start is therefore used whenever it
        # comes, inside the posting hours; the daily limit and the gap above still apply.
        lo, hi = (tuple(map(int, x.split(":"))) for x in s.get("flexible_hours", ["05:30", "23:59"]))
        if lo <= (local.hour, local.minute) <= hi:
            return "flex-" + at.isoformat(timespec="minutes")
    return None


TEASER_RESERVE = 6             # API posts of the 24-hour allowance that Story teasers leave free for Reels
TIMERS = (330, 75, 45, 15)     # minutes; each is a GitHub environment named wait-<minutes> with that wait timer


def _ideal(cfg: dict, at: datetime) -> datetime:
    """When the next post should go out: the earliest slot that is still open, and not before
    the minimum gap since the last post. Lies in the past while a post is overdue."""
    s = cfg["schedule"]
    local = at.astimezone(ZoneInfo(s["timezone"]))
    done = db.q("SELECT slot,published_at,publish_sent_at FROM reels WHERE COALESCE(published_at,publish_sent_at) IS NOT NULL")
    times = [r["published_at"] or r["publish_sent_at"] for r in done]; used = {r["slot"] for r in done}
    full = _posted_on(cfg, local.date()) >= s["max_per_day"]
    for d in (local.date() - timedelta(days=1), local.date(), local.date() + timedelta(days=1), local.date() + timedelta(days=2)):
        if full and d <= local.date():
            continue
        for x in slots(cfg, d):
            if x.isoformat(timespec="minutes") in used:
                continue
            t = max(x, _dt(max(times)) + timedelta(minutes=s["min_gap_minutes"])) if times else x
            if _open(s, x, max(t, at)):       # still open at the moment it could be posted
                return t
    return at + timedelta(hours=6)


def next_post_time(cfg: dict, at: datetime | None = None) -> datetime:
    """The earliest moment from now on at which a post could go out."""
    at = at or datetime.now(timezone.utc)
    return max(_ideal(cfg, at), at)


def next_wait(cfg: dict, at: datetime | None = None) -> str:
    """Which timer the next chained run should wait in, so that it wakes a few minutes before the
    next post: the longest timer that still leaves two minutes for the run to set itself up. A run
    that wakes early sleeps until the slot (see wait_for_slot); when even the shortest timer is
    too long, the run that is ending stays and does the post itself (see the workflow).

    If a post is already overdue when this is asked, the run that is ending could not post
    (switched off, no token, nothing left to post, Instagram refused). It is tried again soon,
    then less and less often, and never sooner than the shortest timer, so a standing problem
    cannot turn into a run every few minutes."""
    at = at or datetime.now(timezone.utc)
    mins = (_ideal(cfg, at) - at).total_seconds() / 60
    if db.one("SELECT 1 x FROM reels WHERE state='uncertain' OR (state='publishing' AND publish_step='sent') LIMIT 1"):
        # A post whose answer was lost counts as made, but nothing else can go out until Instagram has said whether it was. If it
        # was not, that Reel is the slot's post: ask again soon, not at the time of the next slot (that cost a whole evening).
        return "wait-15"
    if mins <= 0:
        late = -mins
        return "wait-15" if late < 20 else "wait-45" if late < 70 else "wait-75"
    timers = tuple(sorted({int(t) for t in cfg["schedule"].get("timers") or TIMERS}, reverse=True))   # the owner's extra environments, e.g. 660
    return f"wait-{next((t for t in timers if t <= mins - 2), timers[-1])}"


def wait_for_slot(cfg: dict, most: int = 16) -> float:
    """A chained run usually wakes a few minutes before its slot. Sleep that off, up to `most` minutes."""
    secs = (next_post_time(cfg) - datetime.now(timezone.utc)).total_seconds()
    if 0 < secs <= most * 60:
        time.sleep(secs + 20)
        return secs + 20
    return 0.0


def next_slot(cfg: dict, at: datetime | None = None) -> str:
    """When the next Reel can go out: the next open slot, after the day's allowance (max_per_day) and the minimum gap."""
    at = at or datetime.now(timezone.utc)
    t = next_post_time(cfg, at).astimezone(ZoneInfo(cfg["schedule"]["timezone"]))
    return t.isoformat(timespec="minutes")


# ---------------------------------------------------------------- publishing
def tick(cfg: dict, at: datetime | None = None, client: Client | None = None) -> dict:
    """Called every few minutes by n8n. Safe to call at any time, any number of times."""
    out = _tick(cfg, at, client)
    if out.get("did") == "published":
        try:
            out["story"] = story(cfg, client or Client(cfg), out["reel"])
        except Exception as e:                      # a teaser can never turn a posted Reel into a failed run
            db.log("story", f"teaser not posted: {type(e).__name__}: {str(e)[:200]}", "warn", out["reel"])
            out["story"] = {"did": "failed", "why": str(e)}
        try:
            from . import facebook
            out["facebook"] = facebook.crosspost(cfg, client or Client(cfg), out["reel"])
        except Exception as e:                      # whatever happens there, the Instagram post stands
            db.log("facebook", f"not put on the Facebook Page: {str(e)[:200]}", "warn", out["reel"])
    return out


def story(cfg: dict, c: Client, rid: str) -> dict:
    """After a Reel is out: its short teaser goes to Stories. Tried once per Reel and never
    allowed to disturb anything else: whatever goes wrong here is logged and left alone."""
    key = f"story:{rid}"
    if not cfg["instagram"].get("story_teaser") or db.get("paused", False) or not db.get("live", False):
        return {"did": "nothing", "why": "story teasers are off"}
    if db.get(key):
        return {"did": "nothing", "why": "already handled for this Reel"}
    r = db.one("SELECT * FROM reels WHERE id=?", rid)
    p = Path((json.loads(r["qa"]) if r["qa"] else {}).get("teaser") or "")
    if not p.is_file():
        db.put(key, {"state": "skipped", "why": "no teaser file on this machine"})
        return {"did": "nothing", "why": "no teaser file"}
    db.put(key, {"state": "started", "at": db.now()})
    try:
        used, total = c.quota()
        if used is not None and used >= total - TEASER_RESERVE:   # the 24-hour allowance is kept for Reels first
            raise RuntimeError(f"Instagram reports {used} of {total} API posts in 24 h; the rest is kept for Reels")
        if db.get("story_no_ai_label"):
            cid = c.create_story(ai_label=False)
        else:
            try:
                cid = c.create_story()
            except ApiError as e:
                # If Instagram will not take its AI label on a Story, the teaser goes out without
                # it from now on; the Reel it points to carries the label. Any other problem
                # fails the second request too, and is handled below.
                cid = c.create_story(ai_label=False)
                db.put("story_no_ai_label", {"at": db.now(), "why": str(e)[:200]})
        code, detail = _stage(c, r, cid, p, mark=False)
        if code != "FINISHED":
            raise RuntimeError(f"Instagram did not accept the teaser: {code} {detail}")
        db.put(key, {"state": "sent", "at": db.now(), "container": cid})   # intent on disk before the request
        mid = c.publish(cid)
    except (ApiError, Unknown, RuntimeError, OSError) as e:
        was = db.get(key) or {}
        db.put(key, {**was, "state": "unknown" if was.get("state") == "sent" else "failed", "why": str(e)[:300]})
        db.log("story", f"teaser not posted: {e}", "warn", rid)
        return {"did": "failed", "why": str(e)}
    db.put(key, {"state": "published", "at": db.now(), "id": mid})
    db.log("story", f"teaser posted to Stories ({mid})", reel_id=rid)
    return {"did": "published", "id": mid}


def _tick(cfg: dict, at: datetime | None = None, client: Client | None = None) -> dict:
    with db.lock("publish", 1800) as mine:
        if not mine:
            return {"did": "nothing", "why": "another publish run is active"}
        # A lost answer is settled first, even while paused: this only reads from Meta.
        stuck = db.one("SELECT * FROM reels WHERE state='uncertain' OR (state='publishing' AND publish_step='sent') LIMIT 1")
        if stuck:
            return reconcile(cfg, client or Client(cfg), stuck)
        why = gates(cfg)
        if why:
            return {"did": "nothing", "why": "; ".join(why)}
        r = db.one("SELECT * FROM reels WHERE state='publishing' LIMIT 1")
        if not r:
            slot = due_slot(cfg, at)
            if not slot:
                return {"did": "nothing", "why": "no slot is due", "next": next_slot(cfg, at)}
            r = db.one("SELECT * FROM reels WHERE state='ready' AND is_test=0 ORDER BY created_at, rowid LIMIT 1")
            if not r:
                db.log("publish", f"slot {slot} is due but no finished Reel is waiting", "warn")
                return {"did": "nothing", "why": "no finished Reel is waiting"}
            db.update_reel(r["id"], state="publishing", slot=slot, publish_step="claimed", error=None)
            r = db.one("SELECT * FROM reels WHERE id=?", r["id"])
        return _publish(cfg, client or Client(cfg), r)


def _retry_or_fail(r: dict, e: Exception) -> dict:
    n = r["publish_attempts"] + 1
    auth = getattr(e, "auth", False)
    if auth:
        db.put("ig_verified", None)
    limited = getattr(e, "limited", False)
    final = (isinstance(e, ApiError) and not e.transient and not auth and not limited) or n >= MAX_TRIES and not auth and not limited
    db.update_reel(r["id"], state="failed" if final else "ready", slot=None, publish_step=None, container_id=None,
                   publish_attempts=r["publish_attempts"] if auth or limited else n, error=str(e))
    db.log("publish", e, "error", r["id"])
    return {"did": "failed" if final else "will retry", "reel": r["id"], "why": str(e)}


def _wait(c: Client, cid: str, polls: int, pause: float) -> tuple[str, str]:
    """The container's status once it has stopped being IN_PROGRESS, or after the last poll."""
    for i in range(polls):
        code, detail = c.status(cid)
        if code != "IN_PROGRESS" or i == polls - 1:
            break
        time.sleep(pause)
    return code, detail


def _stage(c: Client, r: dict, cid: str, p: Path, mark: bool = True) -> tuple[str, str]:
    """Puts the video into the container and waits for Instagram to process it.

    Meta processes the file inside the upload request and answers 'ProcessingFailedError'
    when that takes longer than about half a minute, although the container usually finishes
    moments later. So after that answer the same container is watched; if it is still waiting
    the same bytes are sent into it once more (a refusal of that second send means it is
    already being processed); and only a container that really ended in an error is replaced."""
    for send in (1, 2):
        try:
            c.upload(cid, p)
            late = False
        except Processing as e:
            late = True
            db.log("publish", f"upload {send}: Instagram answered 'processing failed' after taking the file; watching the same container", "warn", r["id"])
        except Unknown as e:
            if send == 1:
                raise                                   # the file may not have arrived at all
            late = False
            db.log("publish", f"second upload into the same container was not taken ({str(e)[:90]}); it is already being processed", "warn", r["id"])
        if mark:
            db.update_reel(r["id"], publish_step="uploaded")
        code, detail = _wait(c, cid, RESCUE_POLLS, RESCUE_POLL_S) if late and send == 1 else _wait(c, cid, POLLS, POLL_S)
        if code != "IN_PROGRESS" or not late:
            break
    return code, detail


def _publish(cfg: dict, c: Client, r: dict) -> dict:
    s = json.loads(r["script"]); p = Path(r["video_path"] or "")
    try:
        cid, code, detail = None, "", ""
        if r["container_id"] and r["publish_step"] == "uploaded":   # an earlier run left Instagram processing this one
            try:
                code, detail = _wait(c, r["container_id"], min(POLLS, AGAIN_POLLS), POLL_S)
                cid = r["container_id"]
            except Unknown as e:
                return {"did": "waiting", "reel": r["id"], "why": f"cannot check the container yet: {e}"}
            except ApiError as e:
                if e.auth or e.limited or e.transient:
                    raise
            if code == "IN_PROGRESS":
                # The run that uploaded it waited about ten minutes, and this run has waited again: the
                # container is stuck (24 Dec 2026: one stayed "in progress" for over twenty minutes, and
                # because a Reel in this state is dealt with before anything else, nothing was posted
                # meanwhile). It was never sent for publishing, so nothing can appear from it; the video
                # goes into a new container.
                db.log("publish", "the container an earlier run left with Instagram is still not processed; it is given up (nothing was published from it) and the video is sent again", "warn", r["id"])
                cid, code = None, ""
                stuck = int(db.get(f"stuck:{r['id']}", 0)) + 1
                db.put(f"stuck:{r['id']}", stuck)
                if stuck >= 2 or r["publish_attempts"] >= 1:       # (attempts: a run before this rule existed already gave one container up)
                    # The second container of the same video that Instagram did not finish. Whatever the reason,
                    # the hour's post must not wait for it a third time: this story goes to the back of the queue
                    # (it is tried again later) and the next one is posted in this run.
                    db.put(f"stuck:{r['id']}", 0)
                    later = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(timespec="seconds")      # behind every story queued meanwhile
                    db.update_reel(r["id"], state="scripted", slot=None, publish_step=None, container_id=None, created_at=later,
                                   error="Instagram did not finish processing this video twice; it waits at the back of the queue")
                    db.log("publish", "Instagram did not finish processing this video twice: it goes to the back of the queue and the next story is posted", "warn", r["id"])
                    return {"did": "will retry", "reel": r["id"], "why": "Instagram did not finish processing it; moved to the back of the queue", "again": True}
            elif code != "FINISHED":
                db.log("publish", f"the earlier container ended as {code or 'gone'}; starting again", "warn", r["id"])
                cid = None
        if not cid:
            if not p.exists():                           # nothing was sent, so it can simply be made again
                n = r["publish_attempts"] + 1
                db.update_reel(r["id"], state="failed" if n >= MAX_TRIES else "scripted", slot=None, publish_step=None, container_id=None,
                               publish_attempts=n, error="video file is missing")
                return {"did": "failed" if n >= MAX_TRIES else "will retry", "reel": r["id"], "why": "video file is missing", "again": True}
            seen = _already_on_instagram(c, s)
            if seen:                                    # the state of an earlier run was lost after it posted: never post it twice
                db.log("publish", "this story is already on Instagram (an earlier run's record was lost); it is marked as posted", "warn", r["id"])
                return _done(c, r, seen)
            used, total = c.quota()
            if used is not None:
                db.log("instagram", f"{used} of {total} API posts used in the last 24 hours", reel_id=r["id"])
            if used is not None and used >= total - 1:   # one is kept spare; a refused publish would cost the slot
                db.update_reel(r["id"], state="ready", slot=None, publish_step=None)
                return {"did": "nothing", "why": f"Instagram reports {used} of {total} API posts in 24 h"}
            for attempt in (1, 2, 3):                      # staging only: safe to repeat within one run
                cid = c.create(content.caption(s), (json.loads(r["qa"]) if r["qa"] else {}).get("cover_ms", 1200))
                db.update_reel(r["id"], container_id=cid, publish_step="created")
                try:
                    code, detail = _stage(c, r, cid, p)
                    if code in ("FINISHED", "IN_PROGRESS"):
                        break
                    e = RuntimeError(f"Instagram did not accept the video: {code} {detail}")
                except Unknown as e2:
                    e = e2
                db.log("publish", f"upload attempt {attempt} failed: {e}", "warn", r["id"])
                if attempt == 3:
                    raise e
                time.sleep(UPLOAD_RETRY_S)
        if code == "IN_PROGRESS":
            db.log("publish", "Instagram is still processing the video; the same container is checked again on the next run", "warn", r["id"])
            return {"did": "waiting", "reel": r["id"], "why": "Instagram is still processing the video"}
    except (ApiError, Unknown, RuntimeError) as e:
        return _retry_or_fail(r, e)
    if db.get("paused", False):
        db.update_reel(r["id"], state="ready", slot=None, publish_step=None, container_id=None)
        return {"did": "nothing", "why": "paused by you"}
    return _send(c, r, cid)


def _already_on_instagram(c: Client, script: dict) -> str | None:
    """The id of a Reel on the account with exactly this caption from the last three days, if there is one. Looks only; a
    failed look means 'not found', so it can never stop a post."""
    try:
        mine = content.caption(script).split()
        since = datetime.now(timezone.utc) - timedelta(days=3)
        for m in c.recent():
            if (m.get("caption") or "").split() == mine and datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") >= since:
                return m["id"]
    except (ApiError, Unknown, KeyError, ValueError):
        pass
    return None


def _send(c: Client, r: dict, cid: str) -> dict:
    db.update_reel(r["id"], publish_step="sent", publish_sent_at=db.now())   # intent on disk first
    try:
        mid = c.publish(cid)
    except ApiError as e:
        try:
            code, _ = c.status(cid)
        except (ApiError, Unknown):
            code = "?"
        if code != "FINISHED":  # an error answer does not prove it stayed unpublished
            return _uncertain(r, e)
        db.update_reel(r["id"], publish_sent_at=None)
        return _retry_or_fail(r, e)
    except Unknown as e:
        return _uncertain(r, e)
    return _done(c, r, mid)


def _uncertain(r: dict, e: Exception) -> dict:
    db.update_reel(r["id"], state="uncertain", error=f"answer lost: {e}")
    db.log("publish", f"answer lost, will ask Instagram before doing anything else: {e}", "warn", r["id"])
    return {"did": "uncertain", "reel": r["id"]}


def _done(c: Client, r: dict, mid: str | None) -> dict:
    link = c.permalink(mid) if mid else None
    db.update_reel(r["id"], state="published", media_id=mid, permalink=link, publish_step="done", published_at=db.now(), error=None)
    db.log("publish", f"published {link or mid or '(media id unknown)'}", reel_id=r["id"])
    return {"did": "published", "reel": r["id"], "link": link}


def reconcile(cfg: dict, c: Client, r: dict) -> dict:
    """Find out whether a sent publish really happened. Never guesses."""
    if r["state"] == "publishing":
        db.update_reel(r["id"], state="uncertain", error="stopped while publishing")
    try:
        mine = content.caption(json.loads(r["script"])).split()
        since = _dt(r["publish_sent_at"]) - timedelta(minutes=2)
        for m in c.recent():
            if (m.get("caption") or "").split() == mine and datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") >= since:
                return _done(c, r, m["id"])
        code, _ = c.status(r["container_id"])
    except (ApiError, Unknown) as e:
        return {"did": "waiting", "reel": r["id"], "why": f"cannot check yet: {e}"}
    age = (datetime.now(timezone.utc) - _dt(r["publish_sent_at"])).total_seconds()
    if code == "PUBLISHED" and age >= 1800:
        # Instagram says it went out but no recent post has this caption (it can change a caption). Waiting for ever would
        # stop every later post, so: the one unknown post made since then is taken as this Reel, or none is named.
        try:
            known = {x["media_id"] for x in db.q("SELECT media_id FROM reels WHERE media_id IS NOT NULL")}
            fresh = [m for m in c.recent() if m["id"] not in known and datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") >= since]
        except (ApiError, Unknown, KeyError, ValueError):
            fresh = []
        db.log("publish", "Instagram has this container as published but no post matched its caption; it is counted as posted", "warn", r["id"])
        return _done(c, r, fresh[-1]["id"] if len(fresh) == 1 else None)
    if code == "PUBLISHED" or age < SETTLE_S:
        return {"did": "waiting", "reel": r["id"], "why": f"container is {code}; waiting for it to appear"}
    if gates(cfg):
        return {"did": "waiting", "reel": r["id"], "why": "; ".join(gates(cfg))}
    if code == "FINISHED":  # confirmed never published: finish the same container, not a new one
        db.update_reel(r["id"], state="publishing")
        return _send(c, r, r["container_id"])
    db.update_reel(r["id"], publish_sent_at=None)
    return _retry_or_fail(r, RuntimeError(f"container ended as {code} without being published"))

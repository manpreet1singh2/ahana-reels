"""The same Reel on the Facebook Page that is linked to the Instagram account (official Graph API, video_reels).

Nothing here may stop or slow an Instagram post: it runs after the Reel is out, once per Reel, and any problem is a line
in the log. It needs a token that also has the permission `pages_manage_posts` (the Instagram-only token has not); without it
the Reel simply is not copied. Only the Page linked to the Instagram account named in the config is ever used."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import content, db, net, secrets
from .instagram import ApiError, Client, Unknown


PAUSE_H = 6


def _limited(e: Exception) -> bool:
    """Facebook says the Page has posted too often ('We limit how often you can post', code 368 and friends). This passes by itself."""
    t = str(e).lower()
    return bool(getattr(e, "limited", False)) or getattr(e, "code", None) in (368, 32, 4, 17) or "limit how often" in t or "posting too fast" in t or "too often" in t


def _paused() -> bool:
    until = db.get("facebook_pause_until")
    return bool(until) and datetime.fromisoformat(until) > datetime.now(timezone.utc)


def _defer(key: str, e: Exception) -> None:
    """The copy has not left yet (the limit answered the first request): it is tried again after a pause instead of being given up for good."""
    until = (datetime.now(timezone.utc) + timedelta(hours=PAUSE_H)).isoformat(timespec="seconds")
    db.put("facebook_pause_until", until)
    db.put(key, {"state": "deferred", "why": secrets.redact(str(e))[:200], "until": until})


def page_of(c: Client) -> dict | None:
    """The Facebook Page (id, name, its own access token) that holds the Instagram account in use."""
    want = (db.get("ig_account") or {}).get("id")
    for a in c.call("GET", "me/accounts", fields="id,name,access_token,instagram_business_account{id}", limit=100).get("data", []):
        if (a.get("instagram_business_account") or {}).get("id") == want and a.get("access_token"):
            return a
    return None


def crosspost(cfg: dict, c: Client, rid: str, path: Path | None = None) -> dict:
    fb = cfg.get("facebook") or {}
    key = f"facebook:{rid}"
    if not fb.get("enabled") or db.get("paused", False) or not db.get("live", False) or not _todo(rid):
        return {"did": "nothing"}
    if _paused():                                      # the Page was told it posts too often a while ago: not asked again yet
        db.put(key, {"state": "deferred", "why": "Facebook limited the Page's posting; waiting", "until": db.get("facebook_pause_until")})
        return {"did": "nothing", "why": "paused after Facebook's posting limit"}
    r = db.one("SELECT script,video_path FROM reels WHERE id=?", rid)
    p = path or Path(r["video_path"] or "")
    if not p.exists():
        db.put(key, {"state": "skipped", "why": "no video file on this machine"})
        return {"did": "nothing", "why": "no video file"}
    db.put(key, {"state": "sent", "at": db.now()})                       # tried once only: a Reel is never put on the Page twice
    began = False
    try:
        page = page_of(c)
        if not page:
            raise PermissionError("no Page with this Instagram account was found for the token")
        tok, base, ver = page["access_token"], cfg["instagram"]["graph_base"], cfg["instagram"]["api_version"]
        cl = Client.__new__(Client); cl.c, cl.token = cfg["instagram"], tok
        start = cl.call("POST", f"{page['id']}/video_reels", upload_phase="start")
        began = True
        net.check(start["upload_url"])
        with open(p, "rb") as f:
            up = net.request("POST", start["upload_url"], data=f, timeout=600,
                             headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(p.stat().st_size), "Content-Type": "application/octet-stream"})
        if not up.ok or not up.json().get("success"):
            raise Unknown(f"Facebook did not take the file (HTTP {up.status_code}): {secrets.redact(up.text)[:200]}")
        done = cl.call("POST", f"{page['id']}/video_reels", upload_phase="finish", video_id=start["video_id"], video_state="PUBLISHED",
                       description=content.caption(json.loads(r["script"]))[:2000])
        db.put(key, {"state": "published", "at": db.now(), "id": start["video_id"], "page": page["name"]})
        db.log("facebook", f"Reel put on the Facebook Page '{page['name']}' ({start['video_id']})", reel_id=rid)
        return {"did": "published", "id": start["video_id"], "ok": bool(done.get("success", True))}
    except (ApiError, Unknown, PermissionError, requests.RequestException, KeyError, ValueError) as e:
        if not began and _limited(e):
            _defer(key, e)
        else:
            db.put(key, {"state": "failed", "why": secrets.redact(str(e))[:300]})
        db.log("facebook", f"not put on the Facebook Page: {secrets.redact(str(e))[:240]}", "warn", rid)
        return {"did": "failed", "why": str(e)}


def _todo(rid: str) -> bool:
    """Not on the Page yet. A copy that failed only because Facebook could not fetch the address (an earlier method) is tried again."""
    v = db.get(f"facebook:{rid}")
    if v and v.get("state") == "deferred":              # waiting out Facebook's posting limit
        return not _paused()
    return not v or (v.get("state") == "failed" and "FileUrlProcessingError" in str(v.get("why", "")))


def backfill(cfg: dict, c: Client, limit: int = 5) -> dict:
    """Reels already on Instagram that are not on the Page yet: the video is downloaded from Instagram's own address for it and
    sent to the Page like a new Reel. A few per run, newest first; each tried once. A problem with the Page or the token stops
    the loop at once and is only a log line."""
    fb = cfg.get("facebook") or {}
    if not fb.get("enabled") or db.get("paused", False) or not db.get("live", False) or limit <= 0 or _paused():
        return {"did": "nothing", "n": 0}
    rows = [r for r in db.q("SELECT id,script,media_id FROM reels WHERE is_test=0 AND state='published' AND media_id IS NOT NULL ORDER BY published_at DESC")
            if _todo(r["id"])]
    if not rows:
        return {"did": "nothing", "n": 0}
    try:
        page = page_of(c)
    except (ApiError, Unknown, PermissionError, requests.RequestException) as e:
        db.log("facebook", f"older Reels not copied to the Page: {secrets.redact(str(e))[:200]}", "warn")
        return {"did": "failed", "n": 0}
    if not page:
        db.log("facebook", "older Reels not copied to the Page: no Page with this Instagram account was found for the token", "warn")
        return {"did": "failed", "n": 0}
    tok = page["access_token"]
    cl = Client.__new__(Client); cl.c, cl.token = cfg["instagram"], tok
    done = 0
    for r in rows[:limit]:
        key = f"facebook:{r['id']}"
        began = False
        try:
            url = c.call("GET", r["media_id"], fields="media_url").get("media_url")
            if not url:
                db.put(key, {"state": "skipped", "why": "Instagram gives no video address for this Reel"}); continue
            db.put(key, {"state": "sent", "at": db.now()})
            dl = net.request("GET", url, timeout=300)
            if not dl.ok or len(dl.content) < 10_000:
                raise Unknown(f"the Instagram video could not be downloaded (HTTP {dl.status_code})")
            start = cl.call("POST", f"{page['id']}/video_reels", upload_phase="start")
            began = True
            net.check(start["upload_url"])
            up = net.request("POST", start["upload_url"], data=dl.content, timeout=600,
                             headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(len(dl.content)), "Content-Type": "application/octet-stream"})
            if not up.ok or not up.json().get("success"):
                raise Unknown(f"Facebook did not take the file (HTTP {up.status_code}): {secrets.redact(up.text)[:200]}")
            cl.call("POST", f"{page['id']}/video_reels", upload_phase="finish", video_id=start["video_id"], video_state="PUBLISHED",
                    description=content.caption(json.loads(r["script"]))[:2000])
            db.put(key, {"state": "published", "at": db.now(), "id": start["video_id"], "page": page["name"], "backfill": True})
            db.log("facebook", f"older Reel copied to the Facebook Page '{page['name']}' ({start['video_id']})", reel_id=r["id"])
            done += 1
        except (ApiError, Unknown, PermissionError, requests.RequestException, KeyError, ValueError) as e:
            if not began and _limited(e):
                _defer(key, e)
            else:
                db.put(key, {"state": "failed", "why": secrets.redact(str(e))[:300]})
            db.log("facebook", f"older Reel not copied to the Page: {secrets.redact(str(e))[:240]}", "warn", r["id"])
            break
    return {"did": "published" if done else "nothing", "n": done}

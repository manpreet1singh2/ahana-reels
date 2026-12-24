"""Language models for writing scripts. On a Mac: a local model through Ollama.
On machines without one (GitHub Actions): Google's Gemini API on its free tier, see gemini()."""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone

from . import db, net, secrets


class LLMUnavailable(RuntimeError):
    pass


def available(cfg: dict) -> tuple[bool, str]:
    if not cfg["llm"]["enabled"]:
        return False, "turned off in config"
    try:
        r = net.request("GET", cfg["llm"]["base_url"] + "/api/tags", timeout=4)
        names = [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return False, "Ollama is not running"
    want = cfg["llm"]["model"]
    return (True, want) if want in names or want + ":latest" in names else (False, f"model {want} is not downloaded")


def ask(cfg: dict, system: str, user: str, schema: dict, temperature: float = 0.8) -> dict:
    ok, why = available(cfg)
    if not ok:
        raise LLMUnavailable(why)
    r = net.request("POST", cfg["llm"]["base_url"] + "/api/chat", timeout=cfg["llm"]["timeout_s"], json={
        "model": cfg["llm"]["model"], "stream": False, "think": False, "format": schema,
        "keep_alive": "2m", "options": {"temperature": temperature, "num_ctx": 8192},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    if r.status_code != 200:
        raise LLMUnavailable(f"Ollama returned {r.status_code}: {r.text[:200]}")
    try:
        return json.loads(r.json()["message"]["content"])
    except (KeyError, ValueError) as e:
        raise LLMUnavailable(f"model returned invalid JSON: {e}")


def cloud_ready(cfg: dict) -> tuple[bool, str]:
    """Whether a story-writing service is set up for machines without a local model.

    Two free ones were tried from GitHub Actions on 23 Dec 2026 and dropped: GitHub Models (the
    address answers with a bare 'OK' and writes nothing) and the anonymous Pollinations text
    model (its stories were repetitive and had no twist, while passing every automatic check).
    A writer is only switched on after stories it wrote have been read: ./factoryctl writer-probe."""
    w = cfg.get("writer") or {}
    if not w.get("enabled"):
        return False, "no story-writing service is switched on"
    if w.get("provider") not in PROVIDERS:
        return False, f"unknown writer '{w.get('provider')}'"
    if w["provider"] == "gemini" and not secrets.get("gemini_key"):
        return False, "no Gemini key on this machine"
    return True, w["provider"]


# ---- Gemini (Google AI Studio key, free tier) -----------------------------------------------------
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
SHAPES = ("full", "plain", "bare")      # how much of the request the API accepts, richest first


def _day() -> str:
    """Google counts a free day from midnight Pacific time."""
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")


def _next_reset() -> str:
    from zoneinfo import ZoneInfo
    z = ZoneInfo("America/Los_Angeles"); n = datetime.now(z)
    return (datetime(n.year, n.month, n.day, tzinfo=z) + timedelta(days=1, minutes=10)).astimezone(timezone.utc).isoformat(timespec="seconds")


def writer_calls(cfg: dict) -> tuple[int, int]:
    """(requests sent today, requests the writer allows itself a day). The free tier gives this
    model 20 a day; staying well under it leaves room for retries and can never become a bill
    of any size even if billing were switched on by mistake."""
    d = db.get("writer_calls") or {}
    return (d.get("n", 0) if d.get("day") == _day() else 0), int((cfg.get("writer") or {}).get("max_calls_per_day", 12))


def gemini_text(body: dict) -> str:
    """The model's words from an Interactions answer: in `steps` since May 2026, in `outputs` before."""
    parts: list[str] = []
    for st in body.get("steps") or []:
        if isinstance(st, dict) and st.get("type") == "model_output":
            parts += [c.get("text", "") for c in st.get("content") or [] if isinstance(c, dict) and c.get("type") == "text"]
    if not parts:
        parts = [o.get("text", "") for o in body.get("outputs") or [] if isinstance(o, dict) and o.get("type") == "text"]
    return "".join(parts).strip()


def loose_json(text: str) -> dict:
    """The JSON object in a model's answer, with or without a code fence or a sentence around it."""
    t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text.strip())
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("no JSON object in the answer")
    return json.loads(t[a:b + 1])


BUSY_WAIT = 25      # seconds between tries when Google answers "high demand, try again later"


def writer_models(cfg: dict) -> list[str]:
    """The models to ask, in order: the next one is used while the one before it is busy."""
    w = cfg.get("writer") or {}
    return list(w.get("models") or [w.get("model", "gemini-4-hydrogen")])


def gemini_call(cfg: dict, system: str, user: str, temperature: float = .95, shape: str = "full", thinking: str | None = None, timeout: int = 240, tries: int = 3,
                model: str | None = None) -> dict:
    """One request to the Interactions API. Never raises for an HTTP error: returns
    {"status", "text", "usage", "model", "shape", "seconds", "error", "tries"}.

    On the free tier the model is often "experiencing high demand" (503). That answer comes
    back at once and uses none of the day's requests, so it is tried again a few times, a
    little apart; only an answer from the model itself, or a refusal for quota, is counted."""
    w = cfg.get("writer") or {}
    model = model or writer_models(cfg)[0]
    body: dict = {"model": model, "input": user, "store": False}
    if shape == "bare":
        body["input"] = f"{system}\n\n{user}" if system else user
    else:
        if system:
            body["system_instruction"] = system
        body["generation_config"] = {"thinking_level": thinking or w.get("thinking_level", "high")}
        if shape == "full":
            body["generation_config"]["temperature"] = temperature
            body["response_format"] = {"type": "text", "mime_type": "application/json"}
    t0 = time.time()
    out = {"status": 0, "text": "", "usage": {}, "model": model, "shape": shape, "seconds": 0.0, "error": "", "tries": 0}
    for n in range(1, tries + 1):
        out.update(tries=n, status=0, error="")
        try:
            r = net.request("POST", GEMINI_URL, timeout=timeout, json=body,
                            headers={"Content-Type": "application/json", "x-goog-api-key": secrets.get("gemini_key") or ""})
        except Exception as e:                      # a timeout or a dropped connection
            out["error"] = secrets.redact(f"{type(e).__name__}: {e}")[:300]
        else:
            out["status"] = r.status_code
            if r.status_code < 500:
                break
            out["error"] = secrets.redact(r.text)[:900]
        if n < tries:
            time.sleep(BUSY_WAIT)
    out["seconds"] = round(time.time() - t0, 1)
    if not out["status"] or out["status"] >= 500:
        return out
    d = db.get("writer_calls") or {}
    db.put("writer_calls", {"day": _day(), "n": (d.get("n", 0) if d.get("day") == _day() else 0) + 1})
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code == 200:
        out.update(text=gemini_text(j), usage=j.get("usage") or {}, model=j.get("model") or model)
        if not out["text"]:
            out["error"] = secrets.redact(f"no text in the answer (status {j.get('status')}): {json.dumps(j)[:300]}")
    else:
        out["error"] = secrets.redact(r.text)[:900]
    return out


def gemini(cfg: dict, system: str, user: str, temperature: float = .95) -> tuple[dict, str]:
    """The writer used by ask_cloud(): one request for JSON, within the writer's own daily limit.

    A request the API calls malformed (400) is sent again in a plainer shape, and the shape that
    worked is remembered. A refusal for quota (429) stops the writer until the limit resets, so
    no run keeps knocking; the factory then takes stories from the bundled ones."""
    if not secrets.get("gemini_key"):
        raise LLMUnavailable("no Gemini key on this machine")
    blocked = db.get("writer_blocked") or {}
    if blocked.get("until", "") > db.now():
        raise LLMUnavailable(f"Gemini is resting until {blocked['until']}: {blocked.get('why', '')[:160]}")
    start = db.get("writer_shape", SHAPES[0])
    last = None
    for model in writer_models(cfg):
        for shape in SHAPES[SHAPES.index(start) if start in SHAPES else 0:]:
            used, cap = writer_calls(cfg)
            if used >= cap:
                raise LLMUnavailable(f"the writer's own limit of {cap} requests a day is used up")
            last = gemini_call(cfg, system, user, temperature, shape, model=model, tries=2)
            if last["status"] == 400:
                db.log("script", f"Gemini did not accept the '{shape}' request shape: {last['error'][:200]}", "warn")
                continue
            break
        if last["status"] and last["status"] < 500 and last["status"] != 404:
            break                                   # an answer or a refusal; only a busy or unknown model passes the turn on
        db.log("script", f"{model} is busy or not available ({last['status'] or 'no answer'}); trying the next model", "warn")
    if last["status"] == 429:
        daily = bool(re.search(r"per[\s_-]*day|daily", last["error"], re.I))
        until = _next_reset() if daily else (datetime.now(timezone.utc) + timedelta(seconds=90)).isoformat(timespec="seconds")
        db.put("writer_blocked", {"until": until, "why": last["error"][:300]})
        raise LLMUnavailable(f"Gemini's {'daily' if daily else 'per-minute'} limit is reached: {last['error'][:200]}")
    if last["status"] in (401, 403):
        db.put("writer_blocked", {"until": (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat(timespec="seconds"), "why": last["error"][:300]})
        raise LLMUnavailable(f"Gemini refused the key ({last['status']}): {last['error'][:200]}")
    if last["status"] != 200 or not last["text"]:
        raise LLMUnavailable(f"Gemini answered {last['status'] or 'nothing'} after {last['tries']} tries: {last['error'][:200]}")
    db.put("writer_shape", last["shape"])
    try:
        return loose_json(last["text"]), last["model"]
    except ValueError as e:
        raise LLMUnavailable(f"Gemini's answer was not JSON: {e}")


PROVIDERS: dict = {"gemini": gemini}      # name -> function(cfg, system, user, temperature) returning (dict, model name)


def ask_cloud(cfg: dict, system: str, user: str, temperature: float = 0.95) -> tuple[dict, str]:
    ok, why = cloud_ready(cfg)
    if not ok:
        raise LLMUnavailable(why)
    return PROVIDERS[why](cfg, system, user, temperature)


def unload(cfg: dict) -> None:
    """Free memory before image or video generation starts."""
    try:
        net.request("POST", cfg["llm"]["base_url"] + "/api/generate", timeout=20,
                    json={"model": cfg["llm"]["model"], "keep_alive": 0})
    except Exception:
        pass

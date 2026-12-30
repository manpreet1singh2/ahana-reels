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
    if w["provider"] == "gemini" and not any(may_ask(cfg, m) for m in writer_models(cfg)):
        return False, "every configured model can be billed and writer.billable_ok is off"
    if w["provider"] == "groq" and not groq_keys():
        return False, "no Groq key on this machine"
    return True, w["provider"]


# ---- Gemini (Google AI Studio key, free tier) -----------------------------------------------------
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"
APIS = ("interactions", "generate")     # the Interactions API, and the older generateContent for a model it does not serve
SHAPES = ("full", "plain", "bare")      # how much of the request a model accepts, richest first
LADDER = [(a, s) for a in APIS for s in SHAPES]
# Google's price list has no paid tier at all for these models ("Paid Tier: Not available",
# aistudio.google.com/docs/pricing, read 24 Dec 2026): a request to one of them cannot be billed,
# whatever the key's project has switched on.
FREE_ONLY = ("gemma-",)
# Requests a minute the free tier allows (AI Studio > Rate limit, read 24 Dec 2026); a project with billing gets far more.
FREE_RPM = (("gemma-", 30), ("flash-lite", 15), ("", 5))


def never_billed(model: str) -> bool:
    return model.startswith(FREE_ONLY)


def free_rpm(model: str) -> int:
    return next(n for part, n in FREE_RPM if part in model)


def gemini_models(timeout: int = 30) -> dict:
    """The models this key may use: {"status", "names", "methods", "error"}. The list is a small
    request that asks no model anything, so it tells a refused key from a busy model."""
    out: dict = {"status": 0, "names": [], "methods": {}, "error": ""}
    try:
        r = net.request("GET", MODELS_URL, timeout=timeout, params={"pageSize": 1000}, headers={"x-goog-api-key": secrets.get("gemini_key") or ""})
    except Exception as e:
        out["error"] = secrets.redact(f"{type(e).__name__}: {e}")[:300]
        return out
    out["status"] = r.status_code
    out["headers"] = limit_headers(r)
    out["header_names"] = sorted(str(k) for k in (getattr(r, "headers", None) or {}))
    if r.status_code != 200:
        out["error"] = secrets.redact(r.text)[:600]
        return out
    try:
        models = r.json().get("models") or []
    except ValueError:
        models = []
    for m in models:
        if isinstance(m, dict) and m.get("name"):
            out["methods"][str(m["name"]).split("/", 1)[-1]] = [str(k) for k in m.get("supportedGenerationMethods") or []]
    out["names"] = sorted(out["methods"])
    return out


def _day() -> str:
    """Google counts a free day from midnight Pacific time."""
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")


def _next_reset() -> str:
    from zoneinfo import ZoneInfo
    z = ZoneInfo("America/Los_Angeles"); n = datetime.now(z)
    return (datetime(n.year, n.month, n.day, tzinfo=z) + timedelta(days=1, minutes=10)).astimezone(timezone.utc).isoformat(timespec="seconds")


def writer_counts() -> dict:
    """Requests Google has counted today, by model."""
    d = db.get("writer_calls") or {}
    return dict(d.get("by") or {}) if d.get("day") == _day() else {}


def writer_calls(cfg: dict, model: str | None = None) -> tuple[int, int]:
    """(story requests counted today, the limit the writer keeps to). Models that can be billed
    share writer.max_calls_per_day, kept well under what the free tier allows; models with no paid
    tier have their own, larger limit. Without a model: every story request of today against the
    first of the two limits. The small requests of the daily free-tier check are not story
    requests; writer_counts() has every request."""
    w, d = cfg.get("writer") or {}, db.get("writer_calls") or {}
    by = dict(d.get("stories") or {}) if d.get("day") == _day() else {}
    cap, cap_free = int(w.get("max_calls_per_day", 12)), int(w.get("max_free_only_calls_per_day", 60))
    if model is None:
        return sum(by.values()), cap
    if never_billed(model):
        return sum(n for m, n in by.items() if never_billed(m)), cap_free
    return sum(n for m, n in by.items() if not never_billed(m)), cap


def gemini_text(body: dict) -> str:
    """The model's words from an Interactions answer: in `steps` since May 2026, in `outputs` before."""
    parts: list[str] = []
    for st in body.get("steps") or []:
        if isinstance(st, dict) and st.get("type") == "model_output":
            parts += [c.get("text", "") for c in st.get("content") or [] if isinstance(c, dict) and c.get("type") == "text"]
    if not parts:
        parts = [o.get("text", "") for o in body.get("outputs") or [] if isinstance(o, dict) and o.get("type") == "text"]
    return "".join(parts).strip()


def generate_text(body: dict) -> str:
    """The model's words from a generateContent answer, without its thinking."""
    try:
        parts = body["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError):
        return ""
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()


def loose_json(text: str) -> dict:
    """The JSON object in a model's answer, with or without a code fence or a sentence around it."""
    t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text.strip())
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("no JSON object in the answer")
    return json.loads(t[a:b + 1])


BUSY_WAIT = 25      # seconds between tries when Google answers "high demand, try again later"


def limit_headers(r) -> dict:
    """Response headers that speak of limits, quota or the plan, names in lower case. Groq documents
    its own (x-ratelimit-..., retry-after); Google sends none, which the writer test's report shows."""
    try:
        return {str(k).lower(): str(v)[:80] for k, v in (getattr(r, "headers", None) or {}).items() if re.search(r"rate|limit|quota|tier|retry|billing", str(k), re.I)}
    except Exception:
        return {}


def writer_models(cfg: dict) -> list[str]:
    """The models to ask, in order: the next one is used while the one before it is busy."""
    w = cfg.get("writer") or {}
    return list(w.get("models") or [w.get("model", "gemini-4-hydrogen")])


def may_ask(cfg: dict, model: str) -> bool:
    """A model that can be billed is asked only once the owner's key has been seen to be on the
    free tier (writer.billable_ok); a model with no paid tier may always be asked."""
    return never_billed(model) or bool((cfg.get("writer") or {}).get("billable_ok"))


def gemini_call(cfg: dict, system: str, user: str, temperature: float = .95, shape: str = "full", thinking: str | None = None, timeout: int = 240, tries: int = 3,
                model: str | None = None, api: str = "interactions", story: bool = False) -> dict:
    """One request to the Gemini API. Never raises for an HTTP error: returns
    {"status", "text", "usage", "model", "api", "shape", "seconds", "error", "tries", "extra"}.

    On the free tier a model is often "experiencing high demand" (503). That answer uses none of
    the day's requests, so it is tried again a few times, a little apart; only an answer from the
    model itself, or a refusal, is counted."""
    w = cfg.get("writer") or {}
    model = model or writer_models(cfg)[0]
    out = {"status": 0, "text": "", "usage": {}, "model": model, "api": api, "shape": shape, "seconds": 0.0, "error": "", "tries": 0, "extra": {}}
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        return {**out, "error": "not a model name"}
    whole = f"{system}\n\n{user}" if system else user
    if api == "generate":
        url = f"{MODELS_URL}/{model}:generateContent"
        body: dict = {"contents": [{"role": "user", "parts": [{"text": whole if shape == "bare" else user}]}]}
        if shape != "bare" and system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if shape == "full":
            body["generationConfig"] = {"temperature": temperature, "responseMimeType": "application/json"}
    else:
        url = GEMINI_URL
        body = {"model": model, "input": whole if shape == "bare" else user, "store": False}
        if shape != "bare":
            if system:
                body["system_instruction"] = system
            body["generation_config"] = {"thinking_level": thinking or w.get("thinking_level", "high")}
            if shape == "full":
                body["generation_config"]["temperature"] = temperature
                body["response_format"] = {"type": "text", "mime_type": "application/json"}
    t0 = time.time()
    for n in range(1, tries + 1):
        out.update(tries=n, status=0, error="")
        try:
            r = net.request("POST", url, timeout=timeout, json=body,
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
    out["headers"] = limit_headers(r)
    d = db.get("writer_calls") or {}
    by, st = (dict(d.get(k) or {}) if d.get("day") == _day() else {} for k in ("by", "stories"))
    db.put("writer_calls", {"day": _day(), "by": {**by, model: by.get(model, 0) + 1}, "stories": {**st, model: st.get(model, 0) + 1} if story else st})
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code == 200 and isinstance(j, dict):
        out.update(text=generate_text(j) if api == "generate" else gemini_text(j), usage=j.get("usageMetadata" if api == "generate" else "usage") or {},
                   model=j.get("modelVersion" if api == "generate" else "model") or model,
                   extra={k: v for k, v in j.items() if k != "id" and isinstance(v, (str, int, float, bool)) and len(str(v)) < 80})
        if not out["text"]:
            out["error"] = secrets.redact(f"no text in the answer: {json.dumps(j)[:300]}")
    else:
        out["error"] = secrets.redact(r.text)[:900]
    return out


def tier_today(cfg: dict, model: str, t_end: float, ways: dict | None = None) -> bool | None:
    """Whether Google still holds this key to the limits of the free tier, found out once a day
    (Google's day) before the first story is asked of a model that can be billed.

    Tiny requests are sent to that model until one is refused. The free tier refuses after a
    handful a minute, and says so; a project with billing takes hundreds. True: refused, free.
    False: more were accepted within a minute than the free tier could let through (twice its
    limit, because Google may count a minute by the clock and a burst can lie across two of them;
    seen on 24 Dec 2026), so the project very probably has billing switched on, and no model that
    can be billed is asked that day. None: not found out this time (the model was busy or slow);
    it is tried again in the next run. After True the model has used up its minute, so it rests
    for one."""
    d = db.get("writer_tier") or {}
    if d.get("day") == _day() and d.get("free") is not None:
        return d["free"]
    api, shape = (ways or {}).get(model) or LADDER[1]
    lim, t0, seen = free_rpm(model), time.time(), 0
    while seen <= 2 * lim:
        if t_end - time.time() < 45 or time.time() - t0 > 55:
            return None
        r = gemini_call(cfg, "", "Reply with the single word OK.", shape="bare" if shape == "bare" else "plain", thinking="low", model=model, api=api, tries=1, timeout=20)
        if r["status"] == 429:
            rest = db.get("writer_rest") or {}
            rest[model] = {"until": (datetime.now(timezone.utc) + timedelta(seconds=65)).isoformat(timespec="seconds"), "why": "the daily free-tier check used up this minute"}
            db.put("writer_rest", rest)
            db.put("writer_tier", {"day": _day(), "free": True, "model": model, "at": db.now(), "why": r["error"][:300]})
            db.log("script", f"free tier seen for the Gemini key today: {model} refused request {seen + 1} of a minute")
            return True
        if r["status"] != 200:
            return None
        seen += 1
    db.put("writer_tier", {"day": _day(), "free": False, "model": model, "at": db.now(), "why": f"{seen} requests within {time.time() - t0:.0f} s were all accepted; the free tier allows {lim} a minute"})
    db.log("script", f"The Gemini key no longer shows the limits of the free tier ({seen} quick requests to {model} were all accepted): models that can be billed are not asked today. "
                     "Look at the key's project in AI Studio; with billing switched on every request is charged.", "error")
    return False


def gemini(cfg: dict, system: str, user: str, temperature: float = .95) -> tuple[dict, str]:
    """The writer used by ask_cloud(): one answer in JSON from the first model that gives one.

    Each model is asked in the way it was last seen to accept (which API, how rich a request); a
    request it calls malformed (400) is sent again in a plainer way. A model that is busy, unknown
    or over its quota passes the turn to the next one, and one over its quota is left alone until
    the quota resets, so no run keeps knocking. Models that can be billed are not asked at all
    unless writer.billable_ok is set. When no model gives an answer the factory takes a bundled
    story instead."""
    w = cfg.get("writer") or {}
    if not secrets.get("gemini_key"):
        raise LLMUnavailable("no Gemini key on this machine")
    blocked = db.get("writer_blocked") or {}
    if blocked.get("until", "") > db.now():
        raise LLMUnavailable(f"Gemini is resting until {blocked['until']}: {blocked.get('why', '')[:160]}")
    rest, ways = db.get("writer_rest") or {}, db.get("writer_ways") or {}
    t_end = time.time() + int(w.get("max_seconds", 360))
    notes: list[str] = []
    for model in writer_models(cfg):
        if not may_ask(cfg, model):
            notes.append(f"{model} is not asked: it can be billed and writer.billable_ok is off")
            continue
        if (rest.get(model) or {}).get("until", "") > db.now():
            notes.append(f"{model} is resting until {rest[model]['until']}")
            continue
        if not never_billed(model):
            free = tier_today(cfg, model, t_end, ways)
            rest = db.get("writer_rest") or {}
            if free is not True or (rest.get(model) or {}).get("until", "") > db.now():
                notes.append(f"{model} is not asked: " + ("the free tier was seen just now and the model has used up its minute" if free else
                                                           "the key did not show the limits of the free tier today" if free is False else "the daily free-tier check could not be finished"))
                continue
        start = tuple(ways.get(model) or LADDER[0])
        last = None
        for api, shape in LADDER[LADDER.index(start) if start in LADDER else 0:]:
            if last is not None and last["status"] == 404 and api == last["api"]:
                continue                            # this API does not know the model: on to the other one
            used, cap = writer_calls(cfg, model)
            if used >= cap:
                notes.append(f"the writer's own limit of {cap} requests a day is used up for {model}"); last = None
                break
            if t_end - time.time() < 40:
                notes.append("out of time for this run"); last = None
                break
            last = gemini_call(cfg, system, user, temperature, shape, model=model, api=api, tries=2, timeout=int(min(240, t_end - time.time())), story=True)
            if last["status"] not in (400, 404):
                break
            db.log("script", f"{model} did not accept the '{shape}' request through {api} ({last['status']}): {last['error'][:200]}", "warn")
        if last is None:
            continue
        if last["status"] == 200 and last["text"]:
            try:
                data = loose_json(last["text"])
            except ValueError as e:
                notes.append(f"{model}'s answer was not JSON ({e})")
                continue
            if ways.get(model) != [last["api"], last["shape"]]:
                db.put("writer_ways", {**ways, model: [last["api"], last["shape"]]})
            return data, last["model"]
        if last["status"] == 429:
            daily = bool(re.search(r"per[\s_-]*day|daily", last["error"], re.I))
            until = _next_reset() if daily else (datetime.now(timezone.utc) + timedelta(seconds=90)).isoformat(timespec="seconds")
            rest[model] = {"until": until, "why": last["error"][:300]}
            db.put("writer_rest", rest)
            notes.append(f"{model}'s {'daily' if daily else 'per-minute'} limit is reached: {last['error'][:160]}")
            continue
        if last["status"] in (401, 403):
            db.put("writer_blocked", {"until": (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat(timespec="seconds"), "why": last["error"][:300]})
            raise LLMUnavailable(f"Gemini refused the key ({last['status']}): {last['error'][:200]}")
        notes.append(f"{model} answered {last['status'] or 'nothing'} after {last['tries']} tries: {last['error'][:160]}")
        db.log("script", f"{model} is busy or not available ({last['status'] or 'no answer'}); trying the next model", "warn")
    raise LLMUnavailable("; ".join(notes) or "no model is configured")


# ---- Groq (Free plan; a second key from a second account only as a spare) --------------------------
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
GROQ_KEYS = ("groq_key", "groq_key_2")      # names in secrets.NAMES; the first one is the main key
GROQ_SHAPES = ("full", "plain", "bare")     # how much of the request a model accepts, richest first


def groq_cfg(cfg: dict) -> dict:
    return (cfg.get("writer") or {}).get("groq") or {}


def groq_keys() -> list[str]:
    """The Groq keys present on this machine, the main one first."""
    return [k for k in GROQ_KEYS if secrets.get(k)]


def key_label(key: str) -> str:
    return "the spare Groq key" if key == GROQ_KEYS[1] else "the main Groq key"


def _groq_entries(cfg: dict) -> list[dict]:
    """groq.models as a list of {"id", ...}: each entry is a model's name or its settings."""
    return [m if isinstance(m, dict) else {"id": str(m)} for m in groq_cfg(cfg).get("models") or ["openai/gpt-oss-120b"]]


def groq_models(cfg: dict) -> list[str]:
    return [m["id"] for m in _groq_entries(cfg)]


def groq_judge(cfg: dict) -> dict | None:
    """The model that reads a written story as an editor (groq.judge), or None."""
    j = groq_cfg(cfg).get("judge")
    return (j if isinstance(j, dict) else {"id": str(j)}) if j else None


def groq_model(cfg: dict, model: str) -> dict:
    """A model's own settings: effort (how much it thinks first), max_tokens (room for thinking
    and answer), gap_s (seconds to leave it alone after an answer)."""
    return next((m for m in _groq_entries(cfg) + ([groq_judge(cfg)] if groq_judge(cfg) else []) if m["id"] == model), {"id": model})


def groq_effort(cfg: dict, model: str) -> str:
    """How much a model thinks before it writes. Thinking is counted against the minute's tokens
    like the answer; too much of it and nothing is left for the story (seen on 24 Dec 2026)."""
    return str(groq_model(cfg, model).get("effort") or groq_cfg(cfg).get("reasoning_effort", "low"))


def _seconds(text: str | None) -> float | None:
    """'7.66s', '2m59.56s', '1h2m3s' or a bare number of seconds, as Groq writes waiting times."""
    if not text:
        return None
    t = str(text).strip()
    try:
        return float(t)
    except ValueError:
        pass
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?", t)
    if not m or not any(m.groups()):
        return None
    h, mi, s, ms = (float(x) if x else 0.0 for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


def groq_plan(cfg: dict, headers: dict) -> bool | None:
    """Whether an answer came from Groq's Free plan, read from the limits in its headers: the
    requests a day and the tokens a minute (console.groq.com/docs/rate-limits). True: the Free
    plan's figures or smaller. False: larger, so the key's organization is on a paid plan and
    every request is charged. None: the answer carried no limits to tell by."""
    g = groq_cfg(cfg)
    try:
        rpd, tpm = int(float(headers["x-ratelimit-limit-requests"])), int(float(headers["x-ratelimit-limit-tokens"]))
    except (KeyError, ValueError, TypeError):
        return None
    return rpd <= int(g.get("free_requests_per_day", 100)) and tpm <= int(g.get("free_tokens_per_minute", 8000))


def groq_used(model: str | None = None) -> tuple[int, int]:
    """(requests, tokens) used on Groq today (UTC), both keys together: in all, or by one model."""
    d = db.get("groq_calls") or {}
    if d.get("day") != db.now()[:10]:
        return 0, 0
    if model is None:
        return int(d.get("n", 0)), int(d.get("tokens", 0))
    n, tok = (d.get("models") or {}).get(model) or (0, 0)
    return int(n), int(tok)


def groq_list(key: str, timeout: int = 30) -> dict:
    """The models a key may use: {"status", "names", "headers", "error"}. Asks no model anything."""
    out: dict = {"status": 0, "names": [], "headers": {}, "error": ""}
    try:
        r = net.request("GET", GROQ_MODELS_URL, timeout=timeout, headers={"Authorization": f"Bearer {secrets.get(key) or ''}"})
    except Exception as e:
        out["error"] = secrets.redact(f"{type(e).__name__}: {e}")[:300]
        return out
    out.update(status=r.status_code, headers=limit_headers(r))
    if r.status_code != 200:
        out["error"] = secrets.redact(r.text)[:400]
        return out
    try:
        out["names"] = sorted(str(m["id"]) for m in r.json().get("data") or [] if isinstance(m, dict) and m.get("id"))
    except ValueError:
        pass
    return out


def groq_call(cfg: dict, key: str, model: str, system: str, user: str, shape: str = "full", temperature: float = .95, timeout: int = 90,
              as_json: bool = True, max_tokens: int | None = None, effort: str | None = None) -> dict:
    """One request to Groq's chat API with one key. Never raises for an HTTP error: returns
    {"status", "text", "usage", "model", "key", "shape", "seconds", "error", "headers", "finish"}."""
    g = groq_cfg(cfg)
    # Groq sets the instructions plus the whole of max_completion_tokens against the tokens-a-minute
    # limit before it answers (seen on 24 Dec 2026: a 78-token question with 300 allowed took 378
    # of the 8,000). So the room for the answer is what the Free plan's minute leaves after the
    # instructions, which are about 2.9 characters a token (2.6 is used, to be on the safe side).
    room = int(g.get("free_tokens_per_minute", 8000)) - 400 - int((len(system) + len(user)) / 2.6)
    own = groq_model(cfg, model).get("max_tokens")       # a model's own figure is kept as it is; the general one never goes under 1,200
    body: dict = {"model": model, "messages": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}],
                  "max_completion_tokens": int(max_tokens or (min(int(own), max(300, room)) if own else max(1200, min(int(g.get("max_completion_tokens", 5500)), room))))}
    if shape != "bare":
        body["temperature"] = temperature
        if as_json:
            body["response_format"] = {"type": "json_object"}
    if shape == "full":                             # thinking, kept out of the answer; the two model families name the switch differently
        effort = effort or groq_effort(cfg, model)
        if model.startswith("openai/gpt-oss"):
            body.update(reasoning_effort=effort, include_reasoning=False)
        elif model.startswith("qwen/"):
            body.update(reasoning_effort=effort, reasoning_format="hidden")
    out = {"status": 0, "text": "", "usage": {}, "model": model, "key": key, "shape": shape, "seconds": 0.0, "error": "", "headers": {}, "finish": ""}
    t0 = time.time()
    try:
        r = net.request("POST", GROQ_URL, timeout=timeout, json=body, headers={"Content-Type": "application/json", "Authorization": f"Bearer {secrets.get(key) or ''}"})
    except Exception as e:                          # a timeout or a dropped connection
        out.update(error=secrets.redact(f"{type(e).__name__}: {e}")[:300], seconds=round(time.time() - t0, 1))
        return out
    out.update(status=r.status_code, seconds=round(time.time() - t0, 1), headers=limit_headers(r))
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code == 200 and isinstance(j, dict):
        try:
            ch = j["choices"][0]
            out.update(text=(ch["message"].get("content") or "").strip(), finish=str(ch.get("finish_reason") or ""))
        except (KeyError, IndexError, TypeError, AttributeError):
            pass
        out.update(usage=j.get("usage") or {}, model=j.get("model") or model)
        if not out["text"]:
            out["error"] = secrets.redact(f"no text in the answer (finish: {out['finish']}): {json.dumps(j)[:300]}")
    else:
        out["error"] = secrets.redact(r.text)[:700]
    if r.status_code < 500:                          # Groq counted it: the writer's own daily count
        n, tok = groq_used()
        d = (db.get("groq_calls") or {}) if n else {}
        by, models = dict(d.get("by") or {}), dict(d.get("models") or {})
        try:
            used = int((out["usage"] or {}).get("total_tokens") or 0)
        except (TypeError, ValueError):
            used = 0
        mn, mt = models.get(model) or (0, 0)
        db.put("groq_calls", {"day": db.now()[:10], "n": n + 1, "tokens": tok + used, "by": {**by, key: by.get(key, 0) + 1}, "models": {**models, model: [mn + 1, mt + used]}})
    return out


def groq(cfg: dict, system: str, user: str, temperature: float = .95, models: list[str] | None = None, max_tokens: int | None = None, effort: str | None = None) -> tuple[dict, str]:
    """The writer used by ask_cloud() for Groq: one answer in JSON from the first key and model
    that give one. `models`: ask these instead of the writer's (the editor's model, see ask_judge).

    The main key is asked first, each configured model in turn. The spare key, from a second
    account, is asked only when the main key itself fails: Groq refuses it, its organization turns
    out to be on a paid plan, or Groq or the network gives errors. It is NOT asked because the
    main key has reached a rate limit: Groq's acceptable-use policy forbids going beyond the
    published limits "by registering multiple accounts or orchestrating usage between multiple
    organizations" (console.groq.com/docs/legal/ai-policy). A model at its limit is left alone
    until the limit resets and the factory takes a bundled story meanwhile. For the same reason
    both keys together stay, for every model, under what one Free account allows
    (groq.max_calls_per_day and groq.max_tokens_per_day, counted per model as Groq counts).

    Every answer carries the plan's limits in its headers. A key whose limits are larger than the
    Free plan's is on a paid plan, where every request is charged: it is set aside at once and an
    error is logged."""
    w, g = cfg.get("writer") or {}, groq_cfg(cfg)
    keys = groq_keys()
    if not keys:
        raise LLMUnavailable("no Groq key on this machine")
    cap_n, cap_tok = int(g.get("max_calls_per_day", 90)), int(g.get("max_tokens_per_day", 180000))
    if models is None:
        temperature = float(g.get("temperature", temperature))
    st = db.get("groq_state") or {}
    aside, limits, shapes = dict(st.get("keys") or {}), dict(st.get("limits") or {}), dict(st.get("shapes") or {})
    save = lambda: db.put("groq_state", {"keys": aside, "limits": limits, "shapes": shapes})
    later = lambda s: (datetime.now(timezone.utc) + timedelta(seconds=s)).isoformat(timespec="seconds")
    t_end = time.time() + int(w.get("max_seconds", 360))
    notes: list[str] = []
    for key in keys:
        if (aside.get(key) or {}).get("until", "") > db.now():
            notes.append(f"{key_label(key)} is set aside until {aside[key]['until']} ({aside[key].get('why', '')[:80]})")
            continue
        at_limit = False
        for model in models or groq_models(cfg):
            n, tok = groq_used(model)
            if n >= cap_n or tok >= cap_tok:        # the day's allowance of one Free account for this model, whichever key is asked
                at_limit = True
                notes.append(f"the writer's own limit of {cap_n} Groq requests a day and {cap_tok} Groq tokens a day is used up for {model}")
                continue
            lim = limits.get(f"{key}|{model}") or {}
            if lim.get("until", "") > db.now():
                at_limit = True
                notes.append(f"{model} on {key_label(key)} is at its limit until {lim['until']}")
                continue
            start = shapes.get(model, GROQ_SHAPES[0])
            r = None
            for shape in GROQ_SHAPES[GROQ_SHAPES.index(start) if start in GROQ_SHAPES else 0:]:
                if t_end - time.time() < 20:
                    break
                r = groq_call(cfg, key, model, system, user, shape, temperature, timeout=int(min(120, t_end - time.time())), max_tokens=max_tokens, effort=effort)
                if r["status"] != 400 or "json_validate_failed" in r["error"]:
                    break                           # an answer that was not JSON (or ran out of room) is the model's failure, not the request's shape
                db.log("script", f"{model} did not accept the '{shape}' request: {r['error'][:200]}", "warn")
            if r is None:
                notes.append("out of time for this run")
                break
            plan = groq_plan(cfg, r["headers"]) if r["status"] == 200 else True
            if plan is not True:                    # not the Free plan, or no way to tell: this key is not used any more
                why = "its limits are larger than the Free plan's, so its organization is on a paid plan" if plan is False else "the answer carried no limits to check the plan by"
                aside[key] = {"until": later(7 * 86400), "why": why, "kind": "plan"}
                save()
                db.log("script", f"Groq: {key_label(key)} is set aside for a week: {why}. Limits seen: {json.dumps(r['headers'])[:200]}. On a paid plan every request is charged.", "error")
                notes.append(f"{key_label(key)} is set aside: {why}")
                break
            if r["status"] == 200 and r["text"]:
                try:
                    data = loose_json(r["text"])
                except ValueError as e:
                    notes.append(f"{model}'s answer was not JSON ({e}; finish: {r['finish']})")
                    continue
                shapes[model] = r["shape"]
                gap = float(groq_model(cfg, model).get("gap_s") or 0)
                if gap:                             # a model with a small output allowance a minute is left alone for a while
                    limits[f"{key}|{model}"] = {"until": later(gap), "why": "a pause after its last answer"}
                save()
                return data, f"{r['model']} (Groq)"
            if r["status"] == 429:
                wait = _seconds(r["headers"].get("retry-after")) or 90
                limits[f"{key}|{model}"] = {"until": later(min(max(wait, 20), 86400)), "why": r["error"][:200]}
                save()
                at_limit = True
                notes.append(f"{model} on {key_label(key)} reached a rate limit, free again in {wait:.0f} s")
                continue
            if r["status"] in (401, 403):
                aside[key] = {"until": later(6 * 3600), "why": f"Groq refused it ({r['status']}): {r['error'][:120]}", "kind": "refused"}
                save()
                db.log("script", f"Groq refused {key_label(key)} ({r['status']}); it is set aside for six hours: {r['error'][:160]}", "error")
                notes.append(f"Groq refused {key_label(key)} ({r['status']})")
                break
            notes.append(f"{model} on {key_label(key)} answered {r['status'] or 'nothing'}: {(r['error'] or 'no text')[:140]}")
        if at_limit:
            if len(keys) > 1 and key == keys[0]:
                notes.append("the spare key is not used to get around a limit")
            break
    raise LLMUnavailable("; ".join(notes) or "no Groq model is configured")


PROVIDERS: dict = {"gemini": gemini, "groq": groq}      # name -> function(cfg, system, user, temperature) returning (dict, model name)


def ask_judge(cfg: dict, system: str, user: str, max_tokens: int | None = None, effort: str | None = None) -> tuple[dict, str]:
    """A second model's verdict, in JSON, on a story the writer wrote. Only Groq has an editor
    set up (groq.judge); it answers with little freedom (a low temperature) and its own model."""
    ok, why = cloud_ready(cfg)
    if not ok:
        raise LLMUnavailable(why)
    j = groq_judge(cfg) if why == "groq" else None
    if not j:
        raise LLMUnavailable("no editor is set up for this writer")
    return groq(cfg, system, user, temperature=float(j.get("temperature", .1)), models=[j["id"]], max_tokens=max_tokens, effort=effort)


def ask_plots(cfg: dict, system: str, user: str) -> tuple[dict, str]:
    """New plots, in JSON, from the editor's model (the larger one), asked with a story-teller's
    freedom instead of an editor's strictness. Counted against the same daily limits."""
    ok, why = cloud_ready(cfg)
    if not ok:
        raise LLMUnavailable(why)
    j = groq_judge(cfg) if why == "groq" else None
    if not j:
        raise LLMUnavailable("no plot maker is set up for this writer")
    return groq(cfg, system, user, temperature=float(groq_cfg(cfg).get("plot_temperature", .9)), models=[j["id"]])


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

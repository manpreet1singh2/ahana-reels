"""Language models for writing scripts. On a Mac: a local model through Ollama.
No cloud model is wired in; see cloud_ready() for what was tried and why not."""
from __future__ import annotations

import json

from . import net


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

    None is. Two free ones were tried from GitHub Actions on 23 Dec 2026: GitHub Models
    (the address answers with a bare 'OK' to every request and writes nothing) and the
    anonymous Pollinations text model (it answered, but the stories were repetitive and
    had no twist, while still passing every automatic check). A writer is only worth
    switching on with a model whose stories have been read first."""
    w = cfg.get("writer") or {}
    if not w.get("enabled"):
        return False, "no story-writing service is switched on"
    return (True, w["provider"]) if w.get("provider") in PROVIDERS else (False, f"unknown writer '{w.get('provider')}'")


PROVIDERS: dict = {}      # name -> function(cfg, system, user, temperature) returning (dict, model name)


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

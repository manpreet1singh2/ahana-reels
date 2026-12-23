from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("FACTORY_HOME", Path(__file__).resolve().parent.parent))
CODE = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MODELS = Path(os.environ.get("FACTORY_MODELS", ROOT / "models"))
OUT, LOGS, WORK = DATA / "reels", DATA / "logs", DATA / "work"
IDENTITY = ROOT / "identity"


def load() -> dict:
    p = ROOT / "config" / "config.yaml"
    cfg = yaml.safe_load(p.read_text())
    local = p.with_name("local.yaml")  # optional personal overrides, git-ignored
    if local.exists():
        for k, v in (yaml.safe_load(local.read_text()) or {}).items():
            cfg[k] = {**cfg[k], **v} if isinstance(v, dict) and isinstance(cfg.get(k), dict) else v
    for d in (OUT, LOGS, WORK, IDENTITY):
        d.mkdir(parents=True, exist_ok=True)
    return cfg

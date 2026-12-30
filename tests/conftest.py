import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture()
def home(tmp_path, monkeypatch):
    """A throwaway factory: real code, empty database, no real accounts."""
    import shutil
    from factory import config
    shutil.copytree(ROOT / "config", tmp_path / "config"); (tmp_path / "config/local.yaml").write_text(
        "content: {kind: reel, bank: starter_scripts.json}\nvoice: {voice: af_heart, speed: 1.0, lang: en-us}\n"
        "writer: {translate: false, translate_pause_s: 0}\n"
        "schedule: {slots: ['12:30', '19:30'], max_per_day: 2, min_gap_minutes: 120, slot_grace_minutes: 180, starts: null}\n")
    (tmp_path / "identity").mkdir(); shutil.copy(ROOT / "identity/profile.json", tmp_path / "identity")
    d = tmp_path / "data"
    for k, v in {"ROOT": tmp_path, "DATA": d, "OUT": d / "reels", "LOGS": d / "logs", "WORK": d / "work", "IDENTITY": tmp_path / "identity"}.items():
        monkeypatch.setattr(config, k, v)
    from factory import identity
    monkeypatch.setattr(identity, "LOCK", tmp_path / "identity/locked.json")
    monkeypatch.setenv("FACTORY_IG_TOKEN", "EAAtesttokentesttokentesttoken123")
    return tmp_path

"""Secrets live in the macOS Keychain. Environment variables are the fallback."""
from __future__ import annotations

import os
import re

SERVICE = "reels-factory"
NAMES = {"ig_token": "FACTORY_IG_TOKEN", "gemini_key": "FACTORY_GEMINI_KEY", "groq_key": "FACTORY_GROQ_KEY", "groq_key_2": "FACTORY_GROQ_KEY_2"}


def get(name: str) -> str | None:
    # A secret pasted into GitHub often carries a line break or space at the end; a header cannot hold those.
    v = (os.environ.get(NAMES[name]) or "").strip().strip("\"'")
    if v:
        return "".join(v.split())
    try:
        import keyring
        v = (keyring.get_password(SERVICE, name) or "").strip().strip("\"'")
        return "".join(v.split()) or None
    except Exception:
        return None


def put(name: str, value: str) -> None:
    import keyring
    keyring.set_password(SERVICE, name, value)


def delete(name: str) -> None:
    import keyring
    try:
        keyring.delete_password(SERVICE, name)
    except keyring.errors.PasswordDeleteError:
        pass


_PAT = re.compile(r"(EA[A-Za-z0-9]{20,}|IG[A-Za-z0-9_-]{30,}|AQ\.[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|gsk_[A-Za-z0-9]{20,}|(?<=[?&]key=)[^&\s\"']+|(?<=access_token=)[^&\s\"']+|(?<=input_token=)[^&\s\"']+|(?<=OAuth )\S+|(?<=Bearer )\S+)")


def redact(text: object) -> str:
    s = str(text)
    for n in NAMES:
        v = os.environ.get(NAMES[n])
        if v:
            s = s.replace(v, "[secret]")
    return re.sub(r"\borg_[a-z0-9]{16,}", "[organization]", _PAT.sub("[secret]", s))      # an account's id is no password, but it has no business in a public report

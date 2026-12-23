"""The only place this project touches the network.

Zero-cost guard: requests can go only to this machine or to the hosts below, all
of which are free and none of which holds a payment method. There is no code path
to a paid API; adding one means editing FREE_HOSTS in plain sight.
"""
from __future__ import annotations

from urllib.parse import urlparse

import requests

FREE_HOSTS = {
    "graph.facebook.com": "Meta Graph API - free",
    "rupload.facebook.com": "Meta upload host - free",
    "hn.algolia.com": "Hacker News search - free, no key",
}
FREE_SUFFIXES: dict[str, str] = {}   # whole families of hosts, e.g. a storage service's per-account names
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class CostGuardError(RuntimeError):
    pass


def check(url: str) -> None:
    u = urlparse(url)
    if u.hostname in LOOPBACK or (u.scheme == "https" and (u.hostname in FREE_HOSTS or any((u.hostname or "").endswith(x) for x in FREE_SUFFIXES))):
        return
    raise CostGuardError(f"Blocked request to {u.hostname}: not on the free-host list")


def request(method: str, url: str, **kw) -> requests.Response:
    check(url)
    kw.setdefault("timeout", 30)
    kw["allow_redirects"] = False  # a redirect must not escape the list
    kw.setdefault("headers", {}).setdefault("User-Agent", "ReelsFactory/1.0 (local personal project)")
    s = requests.Session()
    if urlparse(url).hostname in LOOPBACK:
        s.trust_env = False
    return s.request(method, url, **kw)

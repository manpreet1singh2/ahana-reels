"""Ideas from today's news, for the plot maker. Only the themes of public RSS headlines are used
(a lost phone, a bridge, a power cut, a rumour); a story never repeats a real event, a person's
name or a place. Free, no key. A feed that cannot be read is skipped."""
import re
import urllib.request
import xml.etree.ElementTree as ET


def headlines(cfg: dict, limit: int = 12) -> list[str]:
    feeds = ((cfg.get("writer") or {}).get("trend_feeds")) or []
    out: list[str] = []
    for url in feeds:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (reels-factory)"})
            with urllib.request.urlopen(req, timeout=15) as r:
                root = ET.fromstring(r.read())
        except Exception:
            continue
        for item in root.iter("item"):
            t = re.sub(r"\s+", " ", (item.findtext("title") or "")).strip()
            if t and t not in out:
                out.append(t[:120])
            if len(out) >= limit * 2:
                break
    return out[:limit]

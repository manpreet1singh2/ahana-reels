"""Ideas from today's news, for the plot maker. Only the themes of public RSS headlines are used
(a lost phone, a bridge, a power cut, a rumour); a story never repeats a real event, a person's
name or a place. Free, no key. A feed that cannot be read is skipped.

Headlines about deaths, crimes, attacks, disasters, politics or religion are left out before
anything is asked of the model: a suspense story must never be spun from someone's real loss."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from . import net

# Hindi and English words that mark a headline the stories should keep away from.
SENSITIVE = re.compile(
    r"मौत|मृत|मरे|मारे|हत्या|क़त्ल|कत्ल|शव|लाश|बलात्कार|दुष्कर्म|रेप|हमला|हमले|धमाका|विस्फोट|आतंक|गोली|हादसा|हादसे|दुर्घटना|आग |भूकंप|बाढ़|"
    r"युद्ध|जंग|सेना|दंगा|दंगे|गिरफ़्तार|गिरफ्तार|अपहरण|आत्महत्या|ख़ुदकुशी|खुदकुशी|चुनाव|मंत्री|सरकार|संसद|पार्टी|नेता|कोर्ट|अदालत|"
    r"मंदिर|मस्जिद|चर्च|धर्म|हिंदू|मुस्लिम|सिख|ईसाई|"
    r"\b(?:dead|death|dies|died|killed|kills|murder|rape|attack|blast|bomb|terror|shot|shooting|crash|accident|earthquake|flood|war|army|riot|"
    r"arrest|kidnap|suicide|election|minister|government|parliament|party|court|temple|mosque|church|religion)\w*", re.I)


def clean(titles: list[str], limit: int = 12) -> list[str]:
    """Headlines fit to hint at a theme: nothing sensitive, no publisher's name at the end, none twice."""
    out: list[str] = []
    for t in titles:
        t = re.sub(r"\s+", " ", t or "").strip()
        t = re.sub(r"\s+[-|–]\s+[^-|–]{2,40}$", "", t)          # "headline - Publisher"
        if len(t) < 12 or SENSITIVE.search(t) or t in out:
            continue
        out.append(t[:120])
        if len(out) >= limit:
            break
    return out


def headlines(cfg: dict, limit: int = 12) -> list[str]:
    feeds = ((cfg.get("writer") or {}).get("trend_feeds")) or []
    titles: list[str] = []
    for url in feeds:
        try:
            r = net.request("GET", url, timeout=15)     # only hosts on the free list; a redirect is not followed
            if r.status_code != 200:
                continue
            root = ET.fromstring(r.content)
        except Exception:
            continue
        titles += [item.findtext("title") or "" for item in root.iter("item")][:40]
    return clean(titles, limit)

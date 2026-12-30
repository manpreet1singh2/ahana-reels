"""Turns a script into a finished 1080x1920, 30 fps Reel."""
from __future__ import annotations

import json
import re
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import avatar, cinema, config, content, db, identity, mix, music, qa, voice

FPS, W, H = 30, avatar.W, avatar.H
CAP_Y, SHOW_Y = 1420, 262     # clear of Instagram's own buttons and caption


LANG = "en"   # set per render; Hindi needs a Devanagari font and complex text layout


class SkFont:
    """Devanagari text shaped by Skia's HarfBuzz. Pillow's own Hindi shaping needs libraqm and
    libfribidi on the machine; without them every vowel sign (the i-matra in "रवि", "टिकट") lands
    on the wrong letter, so Hindi is always shaped here, the same on a Mac and on the runner."""

    _fc = None

    def __init__(self, size: int, weight: int):
        import skia
        from skia import textlayout as tl
        self.size, self.sk, self.tl = size, skia, tl
        self.family = "PopB" if weight >= 700 else "PopM"
        if SkFont._fc is None:
            prov = tl.TypefaceFontProvider()
            for fam, name in (("PopB", "Poppins-Bold.ttf"), ("PopM", "Poppins-Medium.ttf")):
                prov.registerTypeface(skia.Typeface.MakeFromFile(str(config.CODE / "assets/fonts" / name)), fam)
            fc = tl.FontCollection(); fc.setDefaultFontManager(prov, "PopB")
            SkFont._fc, SkFont._prov, SkFont._uni = fc, prov, skia.Unicode()

    def _para(self, text: str, paint):
        b = self.tl.ParagraphBuilder.make(self.tl.ParagraphStyle(), SkFont._fc, SkFont._uni)
        st = self.tl.TextStyle(); st.setFontFamilies([self.family]); st.setFontSize(self.size); st.setForegroundPaint(paint)
        b.pushStyle(st); b.addText(text)
        p = b.Build(); p.layout(10000)
        return p

    def getlength(self, text: str) -> float:
        return float(self._para(text, self.sk.Paint(Color=self.sk.ColorWHITE)).LongestLine)

    def draw(self, im: Image.Image, xy, text: str, fill: str, stroke_width: int = 0, stroke_fill: str = "#000000") -> None:
        """Draws `text` centred on xy (anchor "mm") into an RGBA image."""
        sk = self.sk
        col = lambda h: sk.ColorSetRGB(int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))
        p = self._para(text, sk.Paint(AntiAlias=True, Color=col(fill)))
        pad = stroke_width + 4; w, h = int(p.LongestLine) + 2 * pad, int(p.Height) + 2 * pad
        surf = sk.Surface(w, h); cv = surf.getCanvas(); cv.clear(sk.ColorTRANSPARENT)
        if stroke_width:
            sp = sk.Paint(AntiAlias=True, Color=col(stroke_fill), Style=sk.Paint.kStroke_Style, StrokeWidth=2 * stroke_width, StrokeJoin=sk.Paint.kRound_Join)
            self._para(text, sp).paint(cv, pad, pad)
        p.paint(cv, pad, pad)
        a = surf.makeImageSnapshot().toarray(colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kUnpremul_AlphaType)
        x, y = int(round(xy[0] - w / 2)), int(round(xy[1] - h / 2))
        layer = Image.new("RGBA", im.size); layer.paste(Image.fromarray(a), (x, y))
        im.alpha_composite(layer)


def put(im: Image.Image, xy, text: str, f, fill: str, stroke_width: int = 0, stroke_fill: str | None = None) -> None:
    """Centred text (anchor "mm") in either kind of font."""
    if isinstance(f, SkFont):
        f.draw(im, xy, text, fill, stroke_width, stroke_fill or "#000000")
    else:
        ImageDraw.Draw(im).text(xy, text, font=f, fill=fill, anchor="mm", stroke_width=stroke_width, stroke_fill=stroke_fill)


@lru_cache(maxsize=32)
def _font(size: int, weight: int, lang: str):
    if lang == "hi":
        return SkFont(size, weight)
    f = ImageFont.truetype(str(config.CODE / "assets/fonts/Montserrat.ttf"), size)
    f.set_variation_by_axes([weight])
    return f


def font(size: int, weight: int):
    return _font(size, weight, LANG)


def _wrap(text: str, f, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        if cur and f.getlength(cur + " " + w) > width:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    if len(lines) > 1:  # balance: narrowest width that keeps the same number of lines
        w = width - 20
        tighter = _wrap(text, f, w) if w > max(f.getlength(x) for x in text.split()) else lines
        if len(tighter) == len(lines):
            return tighter
    return lines


VOICES = ("#FFFFFF", "#FFD76A", "#8FE3FF", "#FFB3C7")   # narrator, then each character in cast order


@lru_cache(maxsize=256)
def caption_img(text: str, color: str = "#FFFFFF") -> np.ndarray:
    size = 78
    while len(_wrap(text, font(size, 800), 820)) > 2 and size > 48:
        size -= 6
    f = font(size, 800); ls = _wrap(text, f, 820); lh = int(size * 1.18)
    im = Image.new("RGBA", (W, lh * len(ls) + 40)); d = ImageDraw.Draw(im)
    for i, l in enumerate(ls):
        put(im, (W / 2, 20 + lh * (i + .5)), l, f, color, 9, "#120D16")
    return np.asarray(im)


@lru_cache(maxsize=16)
def name_img(text: str, color: str) -> np.ndarray:
    """Who is speaking, above the subtitle."""
    f = font(40, 700); w = int(f.getlength(text)) + 56; im = Image.new("RGBA", (w, 66)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, 65), 33, fill=(12, 9, 16, 205), outline=color, width=3)
    put(im, (w / 2, 33), text, f, color)
    return np.asarray(im)


@lru_cache(maxsize=4)
def hook_img(text: str) -> np.ndarray:
    """The first thing a scrolling viewer reads: the mystery in one line, large."""
    size = 92
    while len(_wrap(text, font(size, 800), 940)) > 3 and size > 56:
        size -= 6
    f = font(size, 800); ls = _wrap(text, f, 940); lh = int(size * 1.22); pad = 34
    im = Image.new("RGBA", (W, lh * len(ls) + pad * 2 + 16)); d = ImageDraw.Draw(im)
    for i, l in enumerate(ls):
        put(im, (W / 2, pad + lh * (i + .5)), l, f, "#FFC83D", 12, "#0B0810")
    bw = min(520, int(max(f.getlength(l) for l in ls) * .5))
    d.rounded_rectangle(((W - bw) / 2, im.height - 14, (W + bw) / 2, im.height - 4), 5, fill="#E5383B")
    return np.asarray(im)


@lru_cache(maxsize=4)
def end_img(cta: str, question: str = "", share: str = "") -> np.ndarray:
    """The closing card: the question to answer in the comments (when the script has one), then
    the call to follow in a plate, then a line that says who to send it to. Kept inside
    x 120..960 and y above ~1450, clear of Instagram's side buttons and caption strip."""
    parts, y = [], 0
    if question:
        size = 70
        while len(_wrap(question, font(size, 800), 840)) > 3 and size > 50:
            size -= 4
        f = font(size, 800); lh = int(size * 1.3)
        parts.append(("q", _wrap(question, f, 840), f, lh)); y += lh * len(parts[-1][1]) + 50
    f = font(52, 800); cl = _wrap(cta, f, 780); parts.append(("c", cl, f, 72)); y += 72 * len(cl) + 70
    if share:
        f = font(38, 700); parts.append(("s", _wrap(share, f, 840), f, 56)); y += 56 * len(parts[-1][1])
    im = Image.new("RGBA", (W, y + 40)); d = ImageDraw.Draw(im); y = 20
    for kind, ls, f, lh in parts:
        if kind == "q":
            for i, l in enumerate(ls):
                put(im, (W / 2, y + lh * (i + .5)), l, f, "#FFF3DC", 10, "#0B0810")
            y += lh * len(ls) + 50
        elif kind == "c":
            w = int(max(f.getlength(l) for l in ls)) + 90; h = 72 * len(ls) + 36
            d.rounded_rectangle(((W - w) / 2, y, (W + w) / 2, y + h), 36, fill="#E5383B")
            for i, l in enumerate(ls):
                put(im, (W / 2, y + 18 + 72 * (i + .5)), l, f, "#FFFFFF")
            y += h + 34
        else:
            for i, l in enumerate(ls):
                put(im, (W / 2, y + lh * (i + .5)), l, f, "#FFC83D", 7, "#0B0810")
    return np.asarray(im)


SHARE_EN, CTA_EN = "Send this to the friend who walks home alone at night", "Follow for the next story"
SHARE_HI ="इसे उस दोस्त को भेजिए जो रात में अकेला चलता है"


@lru_cache(maxsize=64)
def show_img(text: str, dark: bool = False) -> np.ndarray:
    size = 56
    while len(_wrap(text, font(size, 700), 800)) > 2:
        size -= 4
    f = font(size, 700); ls = _wrap(text, f, 800); lh = int(size * 1.24)
    w = int(max(f.getlength(l) for l in ls)) + 84
    im = Image.new("RGBA", (W, lh * len(ls) + 56)); d = ImageDraw.Draw(im)
    if dark:   # stories: a dark plate with a thin warm edge sits better on night scenes
        d.rounded_rectangle(((W - w) / 2, 0, (W + w) / 2, im.height - 1), 26, fill=(12, 9, 16, 215), outline="#FFC83D", width=3)
    else:
        d.rounded_rectangle(((W - w) / 2, 0, (W + w) / 2, im.height - 1), 26, fill="#FFF7E8")
    for i, l in enumerate(ls):
        put(im, (W / 2, 28 + lh * (i + .5)), l, f, "#FFF3DC" if dark else "#241A22")
    return np.asarray(im)


@lru_cache(maxsize=4)
def badge_img(text: str = "AI character") -> np.ndarray:
    f = font(27, 600); w = int(f.getlength(text)) + 60; im = Image.new("RGBA", (w, 52)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, 51), 26, fill=(27, 20, 32, 170))
    put(im, (w / 2, 26), text, f, "#FFF7E8")
    return np.asarray(im)


def paste(frame: np.ndarray, rgba: np.ndarray, x: int, y: int, alpha: float = 1.0) -> None:
    h, w = rgba.shape[:2]
    roi = frame[y:y + h, x:x + w]
    a = (rgba[:, :, 3:4].astype(np.uint16) * int(alpha * 256)) >> 8
    roi[:] = ((rgba[:, :, :3].astype(np.uint16) * a + roi.astype(np.uint16) * (255 - a)) // 255).astype(np.uint8)


# --------------------------------------------------------------- visual sources
class Illustrated:
    def __init__(self, cfg, script, spans, env, seed):
        self.sc, self.spans, self.env, self.seed = script["scenes"], spans, env, seed
        self.story = content.is_story(script)
        self.cast = {n: avatar.character(c["look"], **c.get("style", {})) for n, c in script.get("cast", {}).items()}
        self.air = cinema.Air(seed) if self.story else None
        if self.air:
            self.air.vig = (self.air.vig * .8).astype(np.uint8)   # the drawn scenes are dark already: a softer vignette
            self.grade = cinema.night_grade()

    def frame(self, i: int, k: int) -> np.ndarray:
        s, t = self.sc[k], i / FPS
        who = self.cast.get(s.get("who"))                       # None = the host
        show = not self.story or who is not None or bool(s.get("host"))
        f = np.ascontiguousarray(avatar.draw_frame(s["setting"], s["mood"], t, float(self.env[min(i, len(self.env) - 1)]),
                                                   s["shot"], s.get("prop"), self.seed + k * 7 * self.story, t - self.spans[k]["t0"],
                                                   who=who, show=show, dark=self.story))
        if self.air:   # fog, dust, rain, lightning, grain: the same air as the AI-still renderer
            fx, since = set(s.get("fx") or ()), t - self.spans[k]["t0"]
            if "shake" in fx and since < 1.4:
                f = self.air.jolt(f, t, since)
            f = cv2.LUT(f, self.grade)                          # cold shadows, crushed blacks, warm highlights
            if t < .7:                                          # the opening settles in from a slight push, which catches the eye
                z = 1 + .07 * (1 - t / .7) ** 2
                f = cv2.warpAffine(f, np.float32([[z, 0, W * (1 - z) / 2], [0, z, H * (1 - z) / 2]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            f = self.air.apply(f, t, i, s.get("fog", .5 if s["setting"] in cinema.OUTDOOR else .2), fx, since, vignette=True)
        return f


PLACE = {"desk": "at a tidy home desk at dusk, teal wall, bookshelf behind her", "cafe": "in a small warm cafe by a window, pendant lamps",
         "rooftop": "on a rooftop terrace at dusk, string lights, city skyline", "library": "in a cosy room lined with bookshelves, lamp light",
         "kitchen": "in a bright kitchen with pale green tiles and herbs on a shelf", "train": "seated by a train window, green hills outside, daylight"}
FEEL = {"neutral": "relaxed neutral expression", "happy": "warm genuine smile", "curious": "curious look, slightly raised brows",
        "serious": "calm serious look", "surprised": "lightly surprised look", "wry": "wry half smile"}
SHOT = {"medium": "waist-up shot", "close": "close-up head and shoulders", "wide": "three-quarter shot"}


class Photoreal:
    """AI stills verified against the locked face, plus a few AI motion clips."""

    def __init__(self, cfg, script, spans, env, seed):
        from . import comfy, llm
        llm.unload(cfg)
        ref_info = identity.locked()["comfyui"]
        ref = cv2.imread(str(config.IDENTITY / ref_info["reference"]))[:, :, ::-1]
        thr, self.spans, self.stills, self.clips, self.scores = cfg["comfyui"]["face_threshold"], spans, [], {}, []
        for k, s in enumerate(script["scenes"]):
            prompt = (f"The same woman from the reference image, identical face, hair and jewellery, clearly an adult. {SHOT[s['shot']]}, {PLACE[s['setting']]}, "
                      f"{FEEL[s['mood']]}, looking at camera" + (f", holding a {s['prop']}" if s.get("prop") else "") + ", photorealistic, natural skin texture, vertical framing, head in the upper half")
            best = -1.0
            for a in range(cfg["comfyui"]["max_regenerations"]):
                img = comfy.still(cfg, prompt, seed + 101 * k + a, ref)
                sc = identity.face_score(img); best = max(best, sc)
                if sc >= thr:
                    self.stills.append(img); self.scores.append(round(sc, 3)); break
                db.log("identity", f"scene {k + 1} attempt {a + 1} rejected: face similarity {sc:.2f} < {thr}", "warn")
            else:
                raise identity.IdentityError(f"scene {k + 1}: no image matched the locked face (best {best:.2f}, need {thr})")
        for k in range(min(cfg["comfyui"]["motion_clips"], len(self.stills))):
            comfy.free(cfg)
            clip = comfy.motion(cfg, f"The woman looks at the camera and talks naturally, small head movements, {FEEL[script['scenes'][k]['mood']]}, gentle handheld camera, her face stays the same", seed + k, self.stills[k])
            low = min(identity.face_score(f) for f in clip[:: max(1, len(clip) // 6)])
            if low >= thr:
                self.clips[k] = clip; self.scores.append(round(low, 3))
            else:
                db.log("identity", f"motion clip {k + 1} dropped: face drifted to {low:.2f}; using the still instead", "warn")
        comfy.free(cfg)

    def frame(self, i: int, k: int) -> np.ndarray:
        t = i / FPS - self.spans[k]["t0"]
        d = self.spans[k]["t1"] - self.spans[k]["t0"]
        src, u = self.stills[k], t / d
        if k in self.clips:
            c = self.clips[k]; src = c[min(int(t * 24), len(c) - 1)]
            u = max(0.0, (t - len(c) / 24) / d)
        return camera(src, u, k)


def camera(src: np.ndarray, u: float, k: int) -> np.ndarray:
    """Slow push or drift, cropped to 9:16."""
    h, w = src.shape[:2]
    base = max(W / w, H / h); z = base * (1 + .09 * (u if k % 2 == 0 else 1 - u))
    dx = (12 if k % 4 < 2 else -12) * (u - .5)
    m = np.float32([[z, 0, W / 2 - z * w / 2 + dx], [0, z, H / 2 - z * h / 2]])
    return cv2.warpAffine(np.ascontiguousarray(src), m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


SOURCES = {"illustrated": Illustrated, "comfyui": Photoreal}


# ---------------------------------------------------------------------- render
STORY_MAX_S, MAX_TEMPO = 60.0, 1.25
HOOK_S, END_S, END_Q_S = 2.8, 2.6, 4.2     # the opening line on screen, and the closing call to follow
HOOK_Y = 300                  # inside the 4:5 grid crop of the cover and below Instagram's top bar


@lru_cache(maxsize=8)
def _hook_wash_base(rows: int) -> np.ndarray:
    y = np.arange(rows, dtype=np.float32)
    return np.clip((rows - y) / 260, 0, 1) ** 1.2 * .62 + 0     # darkness 0..0.62, fading out at the bottom of the band


def _hook_wash(rows: int, amount: float) -> np.ndarray:
    return (1 - _hook_wash_base(rows) * amount)[:, None, None]


TEASER_AT, TEASER_TAIL = 13.0, 2.8   # the Story teaser: cut near this second, then a card that sends people to the Reel
RAIN, LAMP = "बारिश", ("बत्ती", "बल्ब", "लालटेन", "मोमबत्ती", "टॉर्च")


def staged(script: dict) -> list[dict]:
    """The scenes with the effects each one gets when the script does not name them:
    rain when the story says it is raining, a nervous light when it talks about one,
    and lightning with a jolt on the last scene, where the twist lands."""
    sc = [dict(s) for s in script["scenes"]]
    if not content.is_story(script):
        return sc
    wet = any(RAIN in s["say"] for s in sc)
    for k, s in enumerate(sc):
        if "fx" in s:
            continue
        fx = set()
        if wet and s["setting"] in cinema.OUTDOOR:
            fx.add("rain")
        if any(w in s["say"] for w in LAMP):
            fx.add("flicker")
        if s.get("mood") == "surprised":
            fx.add("punch")
        if k == len(sc) - 1:
            fx |= {"flash", "shake"}
        s["fx"] = sorted(fx)
    return sc


def english(script: dict) -> bool:
    """On-screen text in English over Hindi speech: when every scene carries its `say_en`.
    Stories without the English fields keep their Hindi text."""
    sc = script.get("scenes") or []
    return bool(sc) and all(str(s.get("say_en") or "").strip() for s in sc)


def chunk_en(text: str, max_words: int = 6, max_chars: int = 34) -> list[str]:
    """Readable subtitle pieces: break after commas and dashes first, then balance the rest."""
    out = []
    for seg in re.findall(r"[^,;:\u2014]+[,;:\u2014]?", text.strip()):
        w = seg.split()
        if not w:
            continue
        n = max(1, -(-len(w) // max_words))
        while n < len(w) and max(len(" ".join(w[i * len(w) // n:(i + 1) * len(w) // n])) for i in range(n)) > max_chars:
            n += 1
        out += [" ".join(w[i * len(w) // n:(i + 1) * len(w) // n]) for i in range(n)]
    return out


def english_caps(scenes: list[dict], caps: list[dict], spans: list[dict]) -> list[dict]:
    """English subtitles timed to the Hindi speech. Each English sentence takes the time the
    matching Hindi sentence is spoken (found by walking the Hindi subtitle pieces); when the
    sentence counts differ, the whole scene's speech is shared out instead. Inside a sentence
    the time goes to the pieces in proportion to their length."""
    sent = lambda t: [x for x in re.findall(r"[^.!?।]+[.!?।]*", t) if re.search(r"\w", x)]
    squash = lambda t: len(re.sub(r"\s", "", t))
    out = []
    for k, (s, sp) in enumerate(zip(scenes, spans)):
        mine = [c for c in caps if sp["t0"] - 1e-6 <= c["t0"] < sp["t1"]]
        if not mine:
            continue
        en, hi = sent(s["say_en"]), sent(s["say"])
        if len(en) == len(hi) and len(en) > 1:
            wins, j = [], 0
            for h in hi:
                need, first = squash(h), j
                while j < len(mine) and need > 0:
                    need -= squash(mine[j]["text"]); j += 1
                wins.append((mine[first]["t0"], mine[max(first, j - 1)]["t1"]) if j > first else None)
            if j != len(mine) or any(w is None for w in wins):
                wins = None
        else:
            wins = None
        if wins is None:
            en, wins = [s["say_en"]], [(mine[0]["t0"], mine[-1]["t1"])]
        for e, (t0, t1) in zip(en, wins):
            parts = chunk_en(e); tot = sum(len(p) + 4 for p in parts); cur = t0
            for p in parts:
                end = cur + (t1 - t0) * (len(p) + 4) / tot
                out.append({"t0": cur, "t1": end, "text": p}); cur = end
    return out


def hook_text(script: dict) -> str:
    """One line that says why to stay: the script's own hook, else the first sentence of its caption."""
    if english(script):
        t = script.get("hook_en") or script.get("title_en") or re.split(r"(?<=[.!?])\s", str(script["scenes"][0]["say_en"]).strip())[0]
        return str(t).strip().rstrip(".")
    t = script.get("hook_text") or re.split(r"(?<=[।.!?])\s", script["caption"].strip())[0]
    return t.strip().rstrip("।.")


def teaser(out: Path, spans: list[dict], work: Path) -> Path | None:
    """A short cut of the Reel for Stories: the opening, stopped on a cliffhanger, then a card
    that says where the rest is. Stories posted through the API cannot carry a link or sticker."""
    ends = [s["t1"] for s in spans[:-2] if 8 <= s["t1"] <= 21]
    if not ends:
        return None
    t = min(ends, key=lambda x: abs(x - TEASER_AT))
    card = Image.new("RGBA", (W, H), (6, 4, 10, 170)); d = ImageDraw.Draw(card)
    t4 = ("आगे क्या हुआ?", "पूरी कहानी", "Reel में देखें", "प्रोफ़ाइल पर सबसे नई Reel") if LANG == "hi" else ("What happened next?", "THE FULL STORY", "Watch the Reel", "Newest Reel on the profile")
    for (y, size, weight, color), text in zip(((760, 60, 700, "#FFF3DC"), (900, 104, 800, "#FFC83D"), (1036, 104, 800, "#FFC83D"), (1190, 50, 600, "#FFF3DC")), t4):
        put(card, (W / 2, y), text, _font(size if LANG == "hi" or len(text) < 14 else 84 if y < 1100 else size, weight, LANG), color, 8, "#0B0810")
    card.save(work / "teaser_card.png")
    dst = out.with_name(out.stem + "_story.mp4")
    fl = (f"[0:v]trim=0:{t:.3f},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={TEASER_TAIL}[v];"
          f"[1:v]format=rgba,fade=t=in:st={t:.3f}:d=0.3:alpha=1[c];[v][c]overlay=0:0:enable='gte(t,{t:.3f})'[o];"
          f"[0:a]atrim=0:{t:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={t - .4:.3f}:d=0.4,apad=pad_dur={TEASER_TAIL}[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-loop", "1", "-framerate", str(FPS), "-i", str(work / "teaser_card.png"),
                    "-filter_complex", fl, "-map", "[o]", "-map", "[a]", "-t", f"{t + TEASER_TAIL:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "20", "-pix_fmt", "yuv420p", "-bf", "0", "-g", "60", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    "-use_editlist", "0", "-movflags", "+faststart", str(dst)], check=True)
    return dst


def fit(a, caps, spans, work):
    k = min(MAX_TEMPO, len(a) / voice.SR / (STORY_MAX_S - .5))
    _wav(work / "slow.wav", a)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(work / "slow.wav"), "-filter:a", f"atempo={k:.4f}",
                    "-ar", str(voice.SR), "-ac", "1", str(work / "fast.wav")], check=True)
    with wave.open(str(work / "fast.wav"), "rb") as w:
        b = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767
    k = len(a) / len(b)                      # the factor that was really applied
    return (b, [{**c, "t0": c["t0"] / k, "t1": c["t1"] / k} for c in caps],
            [{"t0": s["t0"] / k, "t1": s["t1"] / k} for s in spans])


def _wav(p: Path, a: np.ndarray) -> None:
    with wave.open(str(p), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(voice.SR)
        f.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


def build(cfg: dict, rid: str, script: dict) -> tuple[Path, Path, dict]:
    ident = identity.check(cfg)
    if not ident["ok"]:
        raise identity.IdentityError("; ".join(ident["problems"]))
    work = config.WORK / rid; work.mkdir(parents=True, exist_ok=True)
    global LANG
    story = content.is_story(script)
    eng = story and english(script)                     # English text on the picture, Hindi voice
    LANG = "en" if eng else script.get("lang", "en")
    for f in (caption_img, show_img, badge_img, name_img, hook_img, end_img):
        f.cache_clear()
    script = {**script, "scenes": staged(script)}
    question = str(script.get("question_en" if eng else "question") or "").strip() if story else ""
    # A story ends on its last line; the call to action stays in the caption.
    scenes = script["scenes"] if story else script["scenes"][:-1] + [{**script["scenes"][-1], "say": script["scenes"][-1]["say"] + " " + script["cta"]}]
    a, caps, spans = voice.speak(cfg, scenes, cast=script.get("cast"), gap=.26 if story else .22, tail=(END_Q_S if question else END_S) if story else .7, natural=bool(story))
    if len(a) / voice.SR > STORY_MAX_S:
        # About a minute is the length that holds attention, and Instagram's upload step is
        # quicker on shorter files, so a long story is played slightly faster, pitch unchanged.
        a, caps, spans = fit(a, caps, spans, work)
    said = caps[-1]["t1"]            # the story's last word; the closing card follows it
    if eng:
        caps = english_caps(scenes, caps, spans)
    speakers = [None] + list(script.get("cast", {}))
    # The small line on the picture that says this is an AI story. When it is off, the post still
    # says so twice: Instagram's own AI label, and the caption's sentence that the story is fiction.
    screen_label = cfg["content"].get("screen_label", True)
    who_at = lambda t: next((s.get("who") for s, sp in zip(scenes, spans) if sp["t0"] <= t < sp["t1"]), None)
    said = caps[-1]["t1"]            # the story's last word; the closing card follows it
    n = int(np.ceil(len(a) / voice.SR * FPS)); seed = int(rid[-7:], 16)
    src = None
    if story:
        # The photo look: photoreal stills made ahead of time by ComfyUI. Used only when it is
        # switched on for posts and this story's whole set is on this machine; a missing or bad
        # set never costs a post, because the drawn look is always there.
        try:
            from . import photo
            pics = photo.stills(cfg, script)
            if pics:
                src = cinema.Cinematic(cfg, script, spans, None, seed, pics, fog=cfg["photo"].get("fog", 1.0))
        except Exception as e:
            src = None; db.log("render", f"the photos could not be used ({type(e).__name__}: {e}); drawn look instead", "warn", rid)
    look = "photo" if src else cfg["renderer"]
    env = voice.envelope(a, FPS, n)
    toon = False
    if story and src is None and str(cfg.get("story_look", "toon")).lower() == "toon":
        # The toon look: animated cartoon scenes, drawn in code, that show what the narration says.
        # It never costs a post: any problem, now or in the middle of the render, goes back to the drawn look.
        try:
            from .toon import direct as toon_direct, engine as toon_engine
            src = toon_engine.Toon(cfg, script, spans, env, seed, toon_direct.board(script)); toon = True
        except Exception as e:
            src = None; db.log("render", f"the toon look could not start ({type(e).__name__}: {e}); drawn look instead", "warn", rid)
    if src is None:
        src = SOURCES[cfg["renderer"]](cfg, script, spans, env, seed)
    _wav(work / "voice.wav", a)
    if cfg["music"]["enabled"]:
        _wav(work / "music.wav", music.dark(len(a) / voice.SR, rid, hits=(0.0, spans[-1]["t0"])) if story else music.make(len(a) / voice.SR, rid))
    out, cover = config.OUT / f"{rid}.mp4", config.OUT / f"{rid}.jpg"
    tmp = work / "video.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "23" if story else "19", "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p", "-bf", "0", "-g", "60", "-flags", "+cgop",
                          "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-vf", "scale=out_color_matrix=bt709:out_range=tv", str(tmp)],
                         stdin=subprocess.PIPE)
    FADE, k, prev = 5, 0, None
    # The cover must not catch a blink.
    cover_i = next(i for i in range(int(1.2 * FPS), n) if not any(avatar.blink_at(j / FPS, seed) for j in (i - 1, i, i + 1)))
    try:
        for i in range(n):
            t = i / FPS
            while k < len(spans) - 1 and t >= spans[k]["t1"]:
                k += 1
            try:
                f = src.frame(i, k)
            except Exception as e:
                if not toon:
                    raise
                toon = False; db.log("render", f"the toon look failed at frame {i} ({type(e).__name__}: {e}); drawn look for the rest", "warn", rid)
                src = SOURCES[cfg["renderer"]](cfg, script, spans, env, seed)
                f = src.frame(i, k)
            since = i - int(np.ceil(spans[k]["t0"] * FPS))
            if k and since < FADE and prev is not None:
                f = cv2.addWeighted(prev, 1 - (since + 1) / (FADE + 1), f, (since + 1) / (FADE + 1), 0)
            else:
                prev = None
            if i + 1 < n and k < len(spans) - 1 and (i + 1) / FPS >= spans[k]["t1"]:
                prev = f.copy()
            a_in = min(1.0, (t - spans[k]["t0"] + .04) / .18)
            if story and t < HOOK_S:                      # the hook: large, first frame onwards
                hk = hook_img(hook_text(script)); pop = min(1.0, t / .2); out_a = min(1.0, (HOOK_S - t) / .25)
                n_w = HOOK_Y + 620                            # a dark wash behind the words, so they read on any picture
                f[:n_w] = (f[:n_w] * _hook_wash(n_w, out_a)).astype(np.uint8)
                if pop < 1:
                    z = 1.12 - .12 * pop
                    big = cv2.resize(hk, None, fx=z, fy=z, interpolation=cv2.INTER_LINEAR)
                    x0, y0 = (big.shape[1] - W) // 2, (big.shape[0] - hk.shape[0]) // 2
                    hk = np.ascontiguousarray(big[y0:y0 + hk.shape[0], x0:x0 + W])
                paste(f, hk, 0, HOOK_Y, min(.7 + pop, 1.0) * out_a)   # already legible on the very first frame
            elif (script["scenes"][k].get("show_en" if eng else "show")) and not (story and t > said + .3):
                sh = show_img(script["scenes"][k]["show_en" if eng else "show"], story)
                a_sh = a_in if not (story and k == 0) else min(1.0, (t - HOOK_S) / .3)
                paste(f, sh, 0, SHOW_Y + int(26 * (1 - a_sh) ** 2), a_sh)
            if i == cover_i:                                   # the cover is the hook frame, without subtitles
                cv2.imwrite(str(cover), f[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
            if screen_label:
                bd = badge_img(("AI story · fiction" if eng else "AI कहानी · काल्पनिक") if story else "AI character")
                paste(f, bd, (W - bd.shape[1]) // 2, 188)
            for c in caps:
                if c["t0"] - .03 <= t < c["t1"] + .06 and not any(c is not o and o["t0"] - .03 <= t and o["t0"] > c["t0"] for o in caps):
                    w = who_at(c["t0"]) if story else None
                    col = VOICES[min(speakers.index(w), len(VOICES) - 1)] if w in speakers else VOICES[0]
                    ci = caption_img(c["text"], col); top = CAP_Y - ci.shape[0] // 2; paste(f, ci, 0, top)
                    nm = script.get("cast", {}).get(w, {}).get("name_en" if eng else "name") if w else None
                    if nm:
                        ni = name_img(nm, col); paste(f, ni, (W - ni.shape[1]) // 2, top - ni.shape[0] - 2)
                    break
            if story and t > said + .3:                    # after the last word: where the next story is
                share = script.get("share_en" if eng else "share") or (SHARE_EN if eng else SHARE_HI if LANG == "hi" else "")
                cta = (script.get("cta_en") or CTA_EN) if eng else script["cta"]
                if re.search(r"(?i)\b(send|share)\b|भेज|शेयर", cta):    # the story's own line already asks: never ask twice
                    share = ""
                ei = end_img(cta.rstrip("।. "), question, share); u = min(1.0, (t - said - .3) / .35)
                cv2.convertScaleAbs(f, dst=f, alpha=1 - .62 * u, beta=0)    # the picture dims: the card is the only thing to read
                paste(f, ei, 0, 1000 - ei.shape[0] // 2, u)
            p.stdin.write(f.tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError("FFmpeg failed while encoding video")
    except BaseException:
        p.kill(); raise
    # Voice chain, music ducked under the speech, two-pass loudness to -14 LUFS / -1.5 dB true peak, AAC 192k at 48 kHz (see factory/mix.py).
    mix.master(work / "voice.wav", work / "music.wav" if cfg["music"]["enabled"] else None, cfg["music"].get("level_db"), out, cfg, video=tmp)
    (work / "captions.json").write_text(json.dumps(caps, indent=1))
    report = qa.check(out, script, caps, a, content.caption(script), spoken="".join(s["say_en" if eng else "say"] for s in scenes), max_s=75 if story else 90)
    if story:
        try:
            ts = teaser(out, spans, work)
        except subprocess.CalledProcessError as e:
            ts = None; db.log("render", f"the Story teaser could not be cut: {e}", "warn", rid)
        report["teaser"] = str(ts) if ts else None
    report["identity"] = {"renderer": look, "look": "toon" if toon else look, "face_scores": getattr(src, "scores", "same drawing, exact"), "pitch_hz": round(voice.pitch(a), 1)}
    ref = identity.locked()["voice"]["pitch_hz"]
    if not story and abs(report["identity"]["pitch_hz"] / ref - 1) > .15:   # a story has several voices by design
        report["problems"].append(f"voice pitch {report['identity']['pitch_hz']} Hz is far from the locked {ref} Hz")
    report["cover_ms"] = round(cover_i / FPS * 1000)
    report["ok"] = not report["problems"]
    return out, cover, report


def render_reel(cfg: dict, rid: str) -> bool:
    r = db.one("SELECT * FROM reels WHERE id=?", rid)
    db.update_reel(rid, state="rendering", renderer=cfg["renderer"], render_attempts=r["render_attempts"] + 1, error=None)
    db.log("render", f"started '{r['title']}'", reel_id=rid)
    try:
        need_space(cfg)
        out, cover, rep = build(cfg, rid, json.loads(r["script"]))
    except Exception as e:
        # Two tries, then stop: a failed render can always be repeated safely.
        again = r["render_attempts"] + 1 < 2 and not isinstance(e, (identity.IdentityError, FileNotFoundError, DiskFull))
        db.update_reel(rid, state="scripted" if again else "failed", error=f"{type(e).__name__}: {e}")
        db.log("render", f"{type(e).__name__}: {e}", "error", rid)
        return False
    db.update_reel(rid, state="ready" if rep["ok"] else "rejected", video_path=str(out), cover_path=str(cover), renderer=rep["identity"]["renderer"],
                   qa=json.dumps(rep), error=None if rep["ok"] else "; ".join(rep["problems"]))
    db.log("qa", "passed" if rep["ok"] else "; ".join(rep["problems"]), "info" if rep["ok"] else "error", rid)
    import shutil
    if rep["ok"]:
        shutil.rmtree(config.WORK / rid, ignore_errors=True)
    return rep["ok"]


class DiskFull(RuntimeError):
    pass


def need_space(cfg: dict) -> None:
    import shutil
    free = shutil.disk_usage(config.DATA).free / 1e9
    if free < cfg["storage"]["min_free_gb"]:
        raise DiskFull(f"only {free:.1f} GB free; {cfg['storage']['min_free_gb']} GB is kept in reserve")

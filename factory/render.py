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

from . import avatar, cinema, config, content, db, identity, music, qa, voice

FPS, W, H = 30, avatar.W, avatar.H
CAP_Y, SHOW_Y = 1470, 262     # clear of Instagram's own buttons and caption


LANG = "en"   # set per render; Hindi needs a Devanagari font and complex text layout


@lru_cache(maxsize=32)
def _font(size: int, weight: int, lang: str):
    if lang == "hi":
        name = "Poppins-Bold.ttf" if weight >= 700 else "Poppins-Medium.ttf"
        return ImageFont.truetype(str(config.CODE / "assets/fonts" / name), size, layout_engine=ImageFont.Layout.RAQM)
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
    while len(_wrap(text, font(size, 800), 860)) > 2:
        size -= 6
    f = font(size, 800); ls = _wrap(text, f, 860); lh = int(size * 1.18)
    im = Image.new("RGBA", (W, lh * len(ls) + 40)); d = ImageDraw.Draw(im)
    for i, l in enumerate(ls):
        d.text((W / 2, 20 + lh * (i + .5)), l, font=f, fill=color, anchor="mm", stroke_width=9, stroke_fill="#120D16")
    return np.asarray(im)


@lru_cache(maxsize=16)
def name_img(text: str, color: str) -> np.ndarray:
    """Who is speaking, above the subtitle."""
    f = font(40, 700); w = int(f.getlength(text)) + 56; im = Image.new("RGBA", (w, 66)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, 65), 33, fill=(12, 9, 16, 205), outline=color, width=3)
    d.text((w / 2, 33), text, font=f, fill=color, anchor="mm")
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
        d.text((W / 2, pad + lh * (i + .5)), l, font=f, fill="#FFC83D", anchor="mm", stroke_width=12, stroke_fill="#0B0810")
    bw = min(520, int(max(f.getlength(l) for l in ls) * .5))
    d.rounded_rectangle(((W - bw) / 2, im.height - 14, (W + bw) / 2, im.height - 4), 5, fill="#E5383B")
    return np.asarray(im)


@lru_cache(maxsize=4)
def end_img(text: str) -> np.ndarray:
    f = font(64, 800); ls = _wrap(text, f, 900); lh = 80
    im = Image.new("RGBA", (W, lh * len(ls) + 40)); d = ImageDraw.Draw(im)
    for i, l in enumerate(ls):
        d.text((W / 2, 20 + lh * (i + .5)), l, font=f, fill="#FFC83D", anchor="mm", stroke_width=10, stroke_fill="#0B0810")
    return np.asarray(im)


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
        d.text((W / 2, 28 + lh * (i + .5)), l, font=f, fill="#FFF3DC" if dark else "#241A22", anchor="mm")
    return np.asarray(im)


@lru_cache(maxsize=4)
def badge_img(text: str = "AI character") -> np.ndarray:
    f = font(27, 600); w = int(f.getlength(text)) + 60; im = Image.new("RGBA", (w, 52)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, 51), 26, fill=(27, 20, 32, 170))
    d.text((w / 2, 26), text, font=f, fill="#FFF7E8", anchor="mm")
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
            f = self.air.apply(f, t, i, s.get("fog", .5 if s["setting"] in cinema.OUTDOOR else .2), fx, since, vignette=False)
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
HOOK_S, END_S = 2.8, 2.0      # the opening line on screen, and the closing call to follow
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


def hook_text(script: dict) -> str:
    """One line that says why to stay: the script's own hook, else the first sentence of its caption."""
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
    for y, size, weight, color, text in ((760, 60, 700, "#FFF3DC", "आगे क्या हुआ?"), (900, 104, 800, "#FFC83D", "पूरी कहानी"), (1036, 104, 800, "#FFC83D", "Reel में देखें"),
                                         (1190, 50, 600, "#FFF3DC", "प्रोफ़ाइल पर सबसे नई Reel")):
        d.text((W / 2, y), text, font=_font(size, weight, "hi"), fill=color, anchor="mm", stroke_width=8, stroke_fill="#0B0810")
    card.save(work / "teaser_card.png")
    dst = out.with_name(out.stem + "_story.mp4")
    fl = (f"[0:v]trim=0:{t:.3f},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={TEASER_TAIL}[v];"
          f"[1:v]format=rgba,fade=t=in:st={t:.3f}:d=0.3:alpha=1[c];[v][c]overlay=0:0:enable='gte(t,{t:.3f})'[o];"
          f"[0:a]atrim=0:{t:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={t - .4:.3f}:d=0.4,apad=pad_dur={TEASER_TAIL}[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-loop", "1", "-framerate", str(FPS), "-i", str(work / "teaser_card.png"),
                    "-filter_complex", fl, "-map", "[o]", "-map", "[a]", "-t", f"{t + TEASER_TAIL:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "20", "-pix_fmt", "yuv420p", "-bf", "0", "-g", "60", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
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
    LANG = script.get("lang", "en")
    for f in (caption_img, show_img, badge_img, name_img, hook_img, end_img):
        f.cache_clear()
    script = {**script, "scenes": staged(script)}
    # A story ends on its last line; the call to action stays in the caption.
    scenes = script["scenes"] if story else script["scenes"][:-1] + [{**script["scenes"][-1], "say": script["scenes"][-1]["say"] + " " + script["cta"]}]
    a, caps, spans = voice.speak(cfg, scenes, cast=script.get("cast"), gap=.26 if story else .22, tail=END_S if story else .7, natural=bool(story))
    if len(a) / voice.SR > STORY_MAX_S:
        # About a minute is the length that holds attention, and Instagram's upload step is
        # quicker on shorter files, so a long story is played slightly faster, pitch unchanged.
        a, caps, spans = fit(a, caps, spans, work)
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
    if src is None:
        src = SOURCES[cfg["renderer"]](cfg, script, spans, voice.envelope(a, FPS, n), seed)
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
                if pop < 1:
                    z = 1.12 - .12 * pop
                    big = cv2.resize(hk, None, fx=z, fy=z, interpolation=cv2.INTER_LINEAR)
                    x0, y0 = (big.shape[1] - W) // 2, (big.shape[0] - hk.shape[0]) // 2
                    hk = np.ascontiguousarray(big[y0:y0 + hk.shape[0], x0:x0 + W])
                paste(f, hk, 0, SHOW_Y + 6, min(pop * 1.4, 1.0) * out_a)
            elif script["scenes"][k].get("show"):
                sh = show_img(script["scenes"][k]["show"], story)
                a_sh = a_in if not (story and k == 0) else min(1.0, (t - HOOK_S) / .3)
                paste(f, sh, 0, SHOW_Y + int(26 * (1 - a_sh) ** 2), a_sh)
            if screen_label:
                bd = badge_img("AI कहानी · काल्पनिक" if story else "AI character")
                paste(f, bd, (W - bd.shape[1]) // 2, 188)
            for c in caps:
                if c["t0"] - .03 <= t < c["t1"] + .06 and not any(c is not o and o["t0"] - .03 <= t and o["t0"] > c["t0"] for o in caps):
                    w = who_at(c["t0"]) if story else None
                    col = VOICES[min(speakers.index(w), len(VOICES) - 1)] if w in speakers else VOICES[0]
                    ci = caption_img(c["text"], col); top = CAP_Y - ci.shape[0] // 2; paste(f, ci, 0, top)
                    nm = script.get("cast", {}).get(w, {}).get("name") if w else None
                    if nm:
                        ni = name_img(nm, col); paste(f, ni, (W - ni.shape[1]) // 2, top - ni.shape[0] - 2)
                    break
            if story and t > said + .3:                    # after the last word: where the next story is
                ei = end_img(script["cta"].rstrip("।. ")); paste(f, ei, 0, CAP_Y - ei.shape[0] // 2, min(1.0, (t - said - .3) / .3))
            if i == cover_i:
                cv2.imwrite(str(cover), f[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
            p.stdin.write(f.tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError("FFmpeg failed while encoding video")
    except BaseException:
        p.kill(); raise
    inputs, fl = ["-i", str(tmp), "-i", str(work / "voice.wav")], "[1:a]apad=pad_dur=0.1,aresample=48000[v];"
    if cfg["music"]["enabled"]:
        inputs += ["-i", str(work / "music.wav")]
        fl += (f"[v]asplit[v1][v2];[2:a]aresample=48000,volume={cfg['music']['level_db']}dB[m];"
               "[m][v2]sidechaincompress=threshold=0.05:ratio=4:attack=30:release=350[d];[v1][d]amix=inputs=2:normalize=0[x];")
    else:
        fl += "[v]anull[x];"
    fl += "[x]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fl, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "128k", "-ac", "2", "-shortest", "-use_editlist", "0", "-movflags", "+faststart", str(out)], check=True)
    (work / "captions.json").write_text(json.dumps(caps, indent=1))
    report = qa.check(out, script, caps, a, content.caption(script), spoken="".join(s["say"] for s in scenes), max_s=64 if story else 90)
    if story:
        try:
            ts = teaser(out, spans, work)
        except subprocess.CalledProcessError as e:
            ts = None; db.log("render", f"the Story teaser could not be cut: {e}", "warn", rid)
        report["teaser"] = str(ts) if ts else None
    report["identity"] = {"renderer": look, "face_scores": getattr(src, "scores", "same drawing, exact"), "pitch_hz": round(voice.pitch(a), 1)}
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

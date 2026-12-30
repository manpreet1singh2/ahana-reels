"""The toon compositor: one scene board in, one 1080x1920 RGB frame out.

Per frame: cached set -> props -> actors -> foreground -> camera (all of that is inside one eased
camera transform) -> fx in screen space -> the shared night grade, vignette and grain (the same
look-up table as cinema.py) -> scene transitions. Sets are drawn once per (set, light) and kept
as a Skia image, so a frame costs a handful of vector draws plus three uint8 OpenCV passes.
"""
from __future__ import annotations

import logging
import math
import zlib
from collections import OrderedDict

import cv2
import numpy as np
import skia

from .. import cinema
from . import actors, direct, fx as fxmod, props, sets

W, H, FPS = 1080, 1920, 30
FLOOR = 1250
log = logging.getLogger("toon")

# base standing height (px) of each kind of character; a board's "scale" multiplies it
LOOK_H = {"man": 700, "man_old": 650, "woman": 670, "woman_old": 620, "child": 470, "host": 680, "shadow": 760, "ghost": 710}
# default prop widths (px)
PROP_W = {"bus": 900, "car": 700, "ambulance": 780, "police_jeep": 740, "bicycle": 380, "door": 340, "bed": 620, "tree": 560, "window": 320,
          "table": 460, "chair": 260, "leopard": 460, "dog": 260, "cat": 200, "parrot": 160, "doll": 220, "effigy": 260, "mannequin": 260,
          "gravestone_free_stone": 300, "mirror": 300, "atm": 320, "fan": 220, "bag": 200, "bucket": 200, "gas_cylinder": 180}
PROP_DEFAULT_W = 300
INSERT_W = {"ticket": 700, "letter": 640, "note": 600, "photo": 620, "phone": 520, "key": 560, "diary": 620, "receipt": 520, "money": 660,
            "envelope": 680, "clock": 600, "mirror": 540, "ledger": 680, "cctv_screen": 760, "handprint": 600, "footprints": 700,
            "chalk_mark": 640, "doll": 520, "effigy": 520}
GLOWS = {"lantern": (255, 190, 90), "candle": (255, 180, 80), "torch": (255, 230, 170), "phone": (150, 200, 255), "cctv_screen": (120, 255, 190),
         "laptop": (150, 200, 255), "radio": (255, 190, 90), "mirror": (170, 200, 255), "intercom": (255, 90, 70), "switchboard": (255, 200, 110)}
FLOATING_ALPHA = .85


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def out_cubic(x: float) -> float:
    x = min(1.0, max(0.0, x)); return 1 - (1 - x) ** 3


def out_back(x: float) -> float:
    x = min(1.0, max(0.0, x)); c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def out_bounce(x: float) -> float:
    x = min(1.0, max(0.0, x))
    if x < 1 / 2.75: return 7.5625 * x * x
    if x < 2 / 2.75: x -= 1.5 / 2.75; return 7.5625 * x * x + .75
    if x < 2.5 / 2.75: x -= 2.25 / 2.75; return 7.5625 * x * x + .9375
    x -= 2.625 / 2.75; return 7.5625 * x * x + .984375


def prop_h(name: str, size: float) -> float:
    """The real drawn height (px) of a prop of this width, from the props module's own table."""
    try:
        key = props._ALIAS.get(str(name).lower(), str(name).lower())
        return float(props._R[key][1]) * size / 200.0
    except Exception:
        return size * .8


TABLE_W = 560                      # width of the table drawn under desk-top things (top surface 104 units above the floor)
TABLETOP = {"laptop", "phone", "diary", "book", "chai", "plate", "note", "letter", "photo", "key", "lantern", "candle", "radio", "bell", "clock",
            "doll", "receipt", "ledger", "envelope", "money", "cctv_screen", "torch", "ticket", "bag"}
ALWAYS_TABLE = {"laptop", "cctv_screen", "radio", "chai", "plate"}
DESKISH = {"desk", "office", "classroom", "shop", "kitchen", "cctv_room"}
NO_CHAIR = {"bus_inside", "car_inside", "bedroom", "hospital", "lift", "rooftop", "well"}
CAP_Y, MAX_PROP_H = 1262, 760


class Toon:
    """frame(i, k) -> uint8 RGB (1920, 1080, 3). `board` has one storyboard dict per scene."""
    scores = "cartoon scenes drawn in code, exact"

    def __init__(self, cfg, script, spans, env, seed, board=None):
        self.script, self.sc, self.spans, self.seed = script, script["scenes"], spans, int(seed)
        self.env = np.asarray(env if env is not None else [0.0], dtype=np.float32)
        board = board if isinstance(board, list) and len(board) == len(self.sc) else direct.board(script)
        self.board = [direct.sanitize(b, script, k) for k, b in enumerate(board)]
        self.info = ImageInfo()
        self.surface = skia.Surface.MakeRaster(self.info)
        self.canvas = self.surface.getCanvas()
        self.buf = np.empty((H, W, 4), np.uint8)
        self.bg: OrderedDict = OrderedDict()
        self.warned: set = set()
        rng = np.random.default_rng(self.seed)
        self.wob = rng.standard_normal(4000).astype(np.float32)
        v = np.arange(256, dtype=np.float32) / 255
        night = cinema.night_grade()
        ident = np.dstack([np.arange(256, dtype=np.uint8)] * 3).reshape(256, 1, 3)
        self.grades = {"night": night, "dark": night,
                       "dusk": (ident * .25 + night * .75).astype(np.uint8), "day": (ident * .55 + night * .45).astype(np.uint8)}
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        r = np.sqrt(((xx - W / 2) / (W * .78)) ** 2 + ((yy - H * .46) / (H * .70)) ** 2)
        base = np.clip(r - .5, 0, 1) ** 1.7 * 120 + np.clip((yy - H * .70) / (H * .30), 0, 1) ** 1.5 * 30
        self.vigs = {name: cv2.merge([np.clip(base * m, 0, 255).astype(np.uint8)] * 3)
                     for name, m in (("day", .55), ("dusk", .8), ("night", 1.0), ("dark", 1.5))}
        g = cv2.GaussianBlur(rng.standard_normal((4, H, W)).astype(np.float32).transpose(1, 2, 0), (0, 0), 1.0).transpose(2, 0, 1) * 6.0
        self.grain = [(cv2.merge([np.clip(x, 0, 255).astype(np.uint8)] * 3), cv2.merge([np.clip(-x, 0, 255).astype(np.uint8)] * 3)) for x in g]
        # per scene derived facts used every frame
        self.looks = []
        for k, b in enumerate(self.board):
            self.looks.append({a["id"]: a.get("look") or direct.look_of(script, a["id"]) for a in b["actors"]})

    # ------------------------------------------------------------------ helpers
    def noise(self, t: float, rate: float, lane: int = 0) -> float:
        x = t * rate + lane * 97.3; i = int(x); u = x - i; u = u * u * (3 - 2 * u)
        return float(np.clip(self.wob[i % 3999] * (1 - u) + self.wob[(i + 1) % 3999] * u, -1.6, 1.6) / 1.6)

    def _safe(self, what: str, fn, *a):
        try:
            fn(*a)
        except Exception as e:                                   # one bad drawing never costs the frame
            if what not in self.warned:
                self.warned.add(what); log.warning("toon: %s failed (%s: %s)", what, type(e).__name__, e)

    def background(self, name: str, light: str) -> skia.Image:
        key = (name, light)
        if key in self.bg:
            self.bg.move_to_end(key); return self.bg[key]
        surf = skia.Surface.MakeRaster(self.info); c = surf.getCanvas()
        c.clear(skia.ColorSetARGB(255, 8, 8, 14))
        self._safe(f"back:{name}", sets.draw_back, c, name, light, self.seed + zlib.crc32(name.encode()) % 9973)
        img = surf.makeImageSnapshot()
        self.bg[key] = img
        while len(self.bg) > 5:
            self.bg.popitem(last=False)
        return img

    def actor_px(self, k: int) -> list[dict]:
        out = []
        for a in self.board[k]["actors"]:
            look = self.looks[k].get(a["id"], "man")
            h = LOOK_H.get(look, 620) * float(a.get("scale", 1.0))
            if k == 0:
                h = min(h, 540)                                  # the hook text and its wash cover y 300..680: heads stay below it
            out.append({**a, "look": look, "px": a["x"] * W, "h": h, "feet": FLOOR + float(a.get("dy", 0)),
                        "head": FLOOR + float(a.get("dy", 0)) - h * .88})
        return out

    def new_here(self, k: int, ident: str, kind: str) -> bool:
        """True when this actor/prop was not in the previous scene of the same set (so it arrives)."""
        if k == 0:
            return False
        p, b = self.board[k - 1], self.board[k]
        if p["set"] != b["set"]:
            return False
        if kind == "actor":
            return all(a["id"] != ident for a in p["actors"])
        return all(q["name"] != ident for q in p["props"])

    # ------------------------------------------------------------------ camera
    def camera(self, k: int, u: float, t: float, since: float, acts: list[dict], speaker: dict | None):
        b = self.board[k]; move = b["cam"] if not (k == 0 and b["cam"] == "close") else "push"
        mx = sum(a["px"] for a in acts) / len(acts) if acts else W / 2
        ax, ay = W / 2, H / 2
        fx_, fy_ = W / 2 + (mx - W / 2) * .35, H / 2
        e = ease(u) * .6 + u * .4
        if move == "push":
            z = 1.04 + .10 * e
        elif move == "pull":
            z = 1.14 - .10 * e
        elif move in ("pan_left", "pan_right"):
            z = 1.17; fx_ = W / 2 + (1 if move == "pan_right" else -1) * W * .08 * (2 * e - 1)
        elif move == "close" and speaker is not None:
            z = (1.42 if len(acts) < 2 else 1.28) + .2 * e; fx_, fy_ = speaker["px"], speaker["head"] + 40; ay = 790
            if len(acts) > 1: fx_ = (fx_ + mx) / 2
        elif move == "close":
            z = 1.3 + .16 * e; fy_ = H * .46; ay = 800
        elif move == "shake":
            z = 1.08 + .03 * e
        else:                                                    # still: a breath of life, never frozen
            z = 1.035 + .018 * e
        z += .06 * (1 - min(1.0, t / .7)) ** 2 if k == 0 else 0
        sf = set(self.sc[k].get("fx") or ())
        if since < .4 and "punch" in sf:
            z += .05 * (1 - since / .4) ** 2
        dx = dy = 0.0
        if move == "shake" or "shake" in sf:
            amp = 11.0 * (max(0.0, 1 - since / 1.6) * .8 + .2) if "shake" in sf else 9.0
            dx, dy = amp * self.noise(t, 13, 3), amp * self.noise(t, 11, 4)
            z = max(z, 1.05)
        fx_ = min(max(fx_, ax / z), W - (W - ax) / z); fy_ = min(max(fy_, ay / z), H - (H - ay) / z)
        return z, fx_, fy_, ax + dx, ay + dy

    # ------------------------------------------------------------------ drawing
    def draw_prop(self, c: skia.Canvas, k: int, p: dict, t: float, since: float, seed: int, mult: float = 1.0) -> None:
        name = p["name"]; size = float(p.get("size") or PROP_W.get(name, PROP_DEFAULT_W)) * float(p.get("scale", 1.0)) * mult
        x, y = p["x"] * W, p["y"] * H
        ground = name in getattr(props, "GROUND", ())
        h = prop_h(name, size)
        if h > MAX_PROP_H:
            size *= MAX_PROP_H / h; h = MAX_PROP_H
        cy = p["_cy"] if "_cy" in p else (y if ground else min(y, CAP_Y - h / 2))      # nothing hangs into the subtitles
        gy = cy - size * .4 if ground else cy                      # where the light of a glowing prop sits
        anim = p.get("anim", "none")
        e = 1.0 if (anim == "none" or not self.new_here(k, name, "prop")) else None
        dx = dy = rot = 0.0; sc = 1.0; alpha = 1.0
        s = since if e is None else 9.0
        if anim == "enter_left": dx = -(1 - out_cubic(s / .7)) * 900
        elif anim == "enter_right": dx = (1 - out_cubic(s / .7)) * 900
        elif anim == "rise": dy = (1 - out_cubic(s / .6)) * 180; alpha = ease(s / .45)
        elif anim == "drop": dy = -(1 - out_bounce(s / .7)) * 520; alpha = ease(s / .12)
        elif anim == "fade_in": alpha = ease(s / .6)
        elif anim == "glow": alpha = ease(s / .5)
        elif anim == "shake":
            dx = 7 * math.sin(t * 57) * (1 if s < 1.2 else .35); rot = 1.8 * math.sin(t * 43)
        elif anim == "pulse": sc = 1 + .05 * math.sin(t * 5.2)
        elif anim == "swing": rot = 9 * math.sin(t * 2.3) * min(1.0, s / .6)
        elif anim == "spin": rot = (t * 150) % 360
        glow = GLOWS.get(name) or ((255, 200, 120) if anim == "glow" else None)
        c.save()
        try:
            if glow:
                g = (.28 + .08 * math.sin(t * 3.1 + seed)) * (alpha if anim != "glow" else 1.3)
                r = size * (1.15 if anim == "glow" else .85)
                pa = skia.Paint(BlendMode=skia.BlendMode.kPlus, Shader=skia.GradientShader.MakeRadial(
                    (x + dx, gy + dy), r, [skia.ColorSetARGB(int(255 * min(1, g)), *glow), skia.ColorSetARGB(0, *glow)], [0, 1]))
                c.drawCircle(x + dx, gy + dy, r, pa)
            c.translate(x + dx, cy + dy)
            if rot:
                pv = -size * .4 if anim == "swing" else 0
                c.translate(0, pv); c.rotate(rot); c.translate(0, -pv)
            if sc != 1: c.scale(sc, sc)
            if alpha < .999:
                c.saveLayerAlpha(None, int(255 * max(0, alpha)))
                self._safe(f"prop:{name}", props.draw, c, name, 0.0, 0.0, size, t, seed)
                c.restore()
            else:
                self._safe(f"prop:{name}", props.draw, c, name, 0.0, 0.0, size, t, seed)
        finally:
            c.restore()

    def on_tables(self, c, k: int, b: dict, plist: list, t: float, since: float) -> list:
        """Desk-top things stand on a table that is always visible, whatever the light."""
        ground = getattr(props, "GROUND", ())
        out, tabled = [], None
        for p in plist:
            n = p["name"]
            if n not in ground and n in TABLETOP and (b["set"] in DESKISH or n in ALWAYS_TABLE):
                if tabled is None:
                    tabled = max(.2, min(.8, p["x"]))
                    top = FLOOR - 104 * TABLE_W / 200.0
                    self._safe("table", props.draw, c, "table", tabled * W, float(FLOOR), float(TABLE_W), t, self.seed)
                size = min(float(p.get("size") or PROP_W.get(n, PROP_DEFAULT_W)) * float(p.get("scale", 1.0)), 300.0)
                h = prop_h(n, size)
                q = {**p, "x": tabled + (len(out) and .1 or 0), "size": size, "scale": 1.0, "_cy": top - h / 2 + 4}
                out.append(q)
            else:
                out.append(p)
        return out

    def draw_actor(self, c: skia.Canvas, k: int, a: dict, t: float, since: float, mouth: float) -> None:
        arrive = self.new_here(k, a["id"], "actor")
        al = ease(since / .35) if arrive else 1.0
        off = (1 - out_cubic(since / .45)) * (-70 if a["px"] < W / 2 else 70) if arrive else 0.0
        seed = (self.seed ^ zlib.crc32(a["id"].encode())) & 0xFFFF
        c.save()
        try:
            sh = skia.Paint(Color=skia.ColorSetARGB(95, 0, 0, 0), MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 14))
            c.drawOval(skia.Rect.MakeXYWH(a["px"] + off - a["h"] * .26, a["feet"] - 14, a["h"] * .52, 30), sh)
            if al < .999: c.saveLayerAlpha(None, int(255 * al))
            self._safe(f"actor:{a['look']}", actors.draw, c, a["look"], a["px"] + off, a["feet"], a["h"], a["pose"], a["face"], t, mouth, bool(a["flip"]), seed)
            if al < .999: c.restore()
        finally:
            c.restore()

    def draw_insert(self, c: skia.Canvas, k: int, name: str, t: float, since: float, u: float) -> None:
        size = INSERT_W.get(name, 600)
        h = prop_h(name, size)
        if h > 800:
            size *= 800 / h; h = 800
        c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Color=skia.ColorSetARGB(int(165 * ease(since / .25)), 4, 4, 10)))
        cx, cy = W / 2, H * .41
        glow = GLOWS.get(name, (255, 214, 150))
        pa = skia.Paint(BlendMode=skia.BlendMode.kPlus, Shader=skia.GradientShader.MakeRadial(
            (cx, cy), size * .95, [skia.ColorSetARGB(int(70 * ease(since / .4)), *glow), skia.ColorSetARGB(0, *glow)], [0, 1]))
        c.drawCircle(cx, cy, size * .95, pa)
        z = out_back(since / .45) * (.62 + .38) * (1 + .05 * ease(u))
        c.save(); c.translate(cx, cy); c.rotate(1.6 * math.sin(t * .9)); c.scale(max(.01, z), max(.01, z))
        c.drawOval(skia.Rect.MakeXYWH(-size * .42, h / 2, size * .84, size * .12), skia.Paint(Color=skia.ColorSetARGB(110, 0, 0, 0), MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 18)))
        self._safe(f"insert:{name}", props.draw, c, name, 0.0, h / 2 if name in getattr(props, "GROUND", ()) else 0.0, size, t, self.seed)
        c.restore()

    # ------------------------------------------------------------------ frame
    def frame(self, i: int, k: int) -> np.ndarray:
        k = min(max(k, 0), len(self.board) - 1)
        t = i / FPS; sp = self.spans[k]; since = max(0.0, t - sp["t0"])
        u = min(1.0, max(0.0, since / max(.01, sp["t1"] - sp["t0"])))
        b = self.board[k]; c = self.canvas
        acts = self.actor_px(k)
        who = self.sc[k].get("who")
        speaker = next((a for a in acts if a["id"] == who), None)
        mouth = float(self.env[min(i, len(self.env) - 1)]) if speaker is not None else 0.0
        insert = b.get("insert")
        sfx = set(self.sc[k].get("fx") or ())
        z, fx_, fy_, ax, ay = self.camera(k, u, t, since, [] if insert else acts, None if insert else speaker)

        c.save()
        c.translate(ax, ay); c.scale(z, z); c.translate(-fx_, -fy_)
        c.drawImage(self.background(b["set"], b["light"]), 0, 0, skia.SamplingOptions(skia.FilterMode.kLinear))
        if not insert:
            front_p = [p for p in b["props"] if p.get("front") or p["y"] > .70]
            back_p = [p for p in b["props"] if p not in front_p]
            back_p = self.on_tables(c, k, b, back_p, t, since)
            for a in acts:
                if a["pose"] == "sit" and b["set"] not in NO_CHAIR:
                    self._safe("chair", props.draw, c, "chair", a["px"], a["feet"] + 6, 520.0 * a["h"] / 700, t, 1)
            for j, p in enumerate(sorted(back_p, key=lambda q: q["y"])):
                self.draw_prop(c, k, p, t, since, self.seed + j)
            for a in sorted(acts, key=lambda q: q["feet"]):
                self.draw_actor(c, k, a, t, since, mouth if a is speaker else 0.0)
            for j, p in enumerate(front_p):
                self.draw_prop(c, k, p, t, since, self.seed + 7 + j)
        self._safe(f"front:{b['set']}", sets.draw_front, c, b["set"], b["light"], self.seed, t)
        c.restore()
        if insert:
            self.draw_insert(c, k, insert, t, since, u)
        names = list(b["fx"])
        if "flash" in sfx and "lightning" not in names: names.append("lightning")
        for n in names:
            self._safe(f"fx:{n}", fxmod.draw, c, n, since if n == "lightning" else t, self.seed)

        self.surface.readPixels(self.info, self.buf, self.buf.strides[0], 0, 0)
        f = np.ascontiguousarray(self.buf[:, :, :3])
        return self.post(f, i, t, k, since, b, names)

    def post(self, f: np.ndarray, i: int, t: float, k: int, since: float, b: dict, names: list[str]) -> np.ndarray:
        light = b["light"]
        f = cv2.LUT(f, self.grades.get(light, self.grades["night"]))
        cv2.subtract(f, self.vigs.get(light, self.vigs["night"]), dst=f)
        gp, gn = self.grain[(i // 2) % len(self.grain)]
        cv2.add(f, gp, dst=f); cv2.subtract(f, gn, dst=f)
        gain = 1.0
        if "flicker" in names:
            n = self.noise(t, 9, 1)
            gain *= 1 - (.30 if n > .6 else .05 * abs(n))
        # transitions: a dip to black at the start or end of a scene, or a whip across
        tr = b.get("trans"); nxt = self.board[k + 1].get("trans") if k + 1 < len(self.board) else None
        left = self.spans[k]["t1"] - t
        if tr == "dip" and since < .3: gain *= ease(since / .3) * .92 + .08
        if nxt == "dip" and left < .24: gain *= ease(left / .24) * .92 + .08
        if abs(gain - 1) > .004:
            cv2.convertScaleAbs(f, dst=f, alpha=gain, beta=0)
        whip = 0.0
        if tr == "whip" and since < .16: whip = 1 - since / .16
        if nxt == "whip" and left < .16: whip = max(whip, 1 - left / .16)
        if whip > 0:
            ks = int(15 + 140 * whip) | 1
            f = cv2.blur(f, (ks, 1))
            sh = int(whip * 90 * (1 if (nxt == "whip" and left < .16) else -1))
            f = np.roll(f, sh, axis=1)
        return f


def ImageInfo() -> skia.ImageInfo:
    return skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)

"""Illustrated renderer: draws the influencer as a vector character.

Every facial measurement comes from FACE below, so the face is identical in every
frame of every video. Runs on any machine, needs no AI model and no GPU.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from functools import lru_cache

import numpy as np
import skia

W, H = 1080, 1920

# The permanent face. Changing any number here changes the influencer, and the
# identity check will refuse to render until the new face is deliberately re-locked.
FACE = {
    "head_w": 300, "head_h": 392, "jaw": 0.58, "chin": 0.22,
    "eye_dx": 66, "eye_y": 6, "eye_w": 38, "eye_h": 17.5,
    "iris_r": 17, "brow_y": -36, "nose_y": 84, "mouth_y": 138, "mouth_w": 41,
    "skin": "#E2B08A", "skin_shade": "#C48A62", "skin_light": "#F4CFAE", "skin_deep": "#9A6242",
    "hair": "#2B1C1A", "hair_light": "#6B4A3E", "hair_deep": "#150D0D",
    "iris": "#6A4526", "lip": "#B5524E", "lip_low": "#CC6B66", "mark": "#8A5640",
    "tee": "#F7F3EC", "strap": "#1E1A1C",
}


def face_fingerprint() -> str:
    return hashlib.sha256(json.dumps(FACE, sort_keys=True).encode()).hexdigest()[:16]


def col(h: str, a: float = 1.0) -> int:
    h = h.lstrip("#")
    return skia.ColorSetARGB(int(a * 255), int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def fill(c, a=1.0, blur=0.0, shader=None):
    p = skia.Paint(AntiAlias=True, Color=col(c, a))
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    if shader:
        p.setShader(shader)
    return p


def stroke(c, w, a=1.0):
    return skia.Paint(AntiAlias=True, Color=col(c, a), Style=skia.Paint.kStroke_Style,
                      StrokeWidth=w, StrokeCap=skia.Paint.kRound_Cap,
                      StrokeJoin=skia.Paint.kRound_Join)


def vgrad(y0, y1, *cs):
    return skia.GradientShader.MakeLinear([(0, y0), (0, y1)], [col(c) for c in cs])


def glow(c, x, y, r, colour, a):
    sh = skia.GradientShader.MakeRadial((x, y), r, [col(colour, a), col(colour, 0)])
    c.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Shader=sh))


def rrect(c, x, y, w, h, r, p):
    c.drawRoundRect(skia.Rect.MakeXYWH(x, y, w, h), r, r, p)


# ---------------------------------------------------------------- backgrounds
def _desk(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#2E4A4A", "#1D3034")))
    rrect(c, 90, 230, 400, 560, 14, fill("#16262A"))
    rrect(c, 106, 246, 368, 528, 8, fill("#000000", shader=vgrad(246, 774, "#F0B27A", "#C9705A")))
    c.drawCircle(300, 560, 62, fill("#FFE3B0", .9))
    for i, x in enumerate(range(106, 474, 46)):
        h = 70 + r.randint(0, 130)
        c.drawRect(skia.Rect.MakeXYWH(x, 774 - h, 46, h), fill("#5A3A48" if i % 2 else "#6E4650"))
    c.drawRect(skia.Rect.MakeXYWH(284, 246, 12, 528), fill("#16262A"))
    for y in (420, 640):
        rrect(c, 640, y, 360, 16, 6, fill("#8A5A3C"))
        x = 655
        while x < 960:
            bw, bh = r.randint(20, 38), r.randint(90, 150)
            rrect(c, x, y - bh, bw, bh, 4, fill(r.choice(["#D98E4A", "#7FA39A", "#E8DCC3", "#A9503F", "#46676A"])))
            x += bw + 5
    glow(c, 900, 900, 420, "#FFC97A", .35)


def _cafe(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#5B3B32", "#33211F")))
    rrect(c, 60, 190, 960, 720, 22, fill("#2A1A18"))
    rrect(c, 82, 212, 916, 676, 12, fill("#000000", shader=vgrad(212, 888, "#8FB3B5", "#D8C9A6")))
    for x in (130, 300, 610, 800):
        h = r.randint(230, 430)
        c.drawRect(skia.Rect.MakeXYWH(x, 888 - h, 150, h), fill("#6F8C8D", .75))
        for wy in range(int(888 - h + 24), 860, 56):
            for wx in (x + 24, x + 86):
                c.drawRect(skia.Rect.MakeXYWH(wx, wy, 34, 28), fill("#F6E2AE", .8))
    c.drawRect(skia.Rect.MakeXYWH(532, 212, 16, 676), fill("#2A1A18"))
    for x in (210, 540, 870):
        c.drawLine(x, 0, x, 150, stroke("#1C1110", 6))
        p = skia.Path(); p.moveTo(x - 72, 214); p.quadTo(x - 58, 138, x, 138); p.quadTo(x + 58, 138, x + 72, 214); p.close()
        c.drawPath(p, fill("#D9793A")); glow(c, x, 230, 210, "#FFD58A", .45)


def _rooftop(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, 1300, "#28305A", "#7D4E78", "#E98A5C")))
    c.drawCircle(810, 470, 78, fill("#FFE7C2", .95)); glow(c, 810, 470, 330, "#FFD9A0", .4)
    for _ in range(46):
        c.drawCircle(r.randint(0, W), r.randint(0, 420), r.choice([2, 2, 3]), fill("#FFFFFF", r.uniform(.3, .9)))
    x = -20
    while x < W:
        w, h = r.randint(90, 170), r.randint(170, 470)
        c.drawRect(skia.Rect.MakeXYWH(x, 1120 - h, w, h + 800), fill("#2B2546"))
        for wy in range(1120 - h + 22, 1100, 44):
            for wx in range(int(x) + 16, int(x + w) - 20, 32):
                if r.random() < .42:
                    c.drawRect(skia.Rect.MakeXYWH(wx, wy, 14, 20), fill("#FFCF7D", .85))
        x += w + 4
    c.drawLine(0, 300, 540, 380, stroke("#1B1830", 5)); c.drawLine(540, 380, W, 280, stroke("#1B1830", 5))
    for i in range(12):
        t = i / 11; x = t * W
        y = 300 + (380 - 300) * (x / 540) if x < 540 else 380 - 100 * ((x - 540) / 540)
        glow(c, x, y + 18, 60, "#FFE0A0", .7); c.drawCircle(x, y + 16, 10, fill("#FFF3D0"))


def _library(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#3A2B3F", "#221A2A")))
    pal = ["#C8643C", "#E0B252", "#5E8C86", "#EFE3CC", "#7A4A5E", "#3F5D73", "#A33F3A"]
    for y in range(290, 1300, 235):
        rrect(c, 0, y, W, 20, 0, fill("#1A121E"))
        x = 14
        while x < W:
            bw, bh = r.randint(28, 58), r.randint(140, 200)
            rrect(c, x, y - bh, bw, bh, 4, fill(r.choice(pal), .82))
            c.drawRect(skia.Rect.MakeXYWH(x + 6, y - bh + 22, bw - 12, 6), fill("#FFFFFF", .28))
            x += bw + r.choice([4, 4, 4, 34])
    glow(c, 160, 420, 520, "#FFC46B", .30)


def _kitchen(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#D9E2D2", "#A9BFAE")))
    for y in range(330, 1100, 92):
        for i, x in enumerate(range(-60, W, 128)):
            rrect(c, x + (64 if (y // 92) % 2 else 0), y, 120, 84, 8, fill("#F3F1E4" if (i + y) % 3 else "#C9DAC9"))
    rrect(c, 0, 250, W, 26, 0, fill("#8A5A3C"))
    for x, k in ((130, "#D9793A"), (290, "#5E8C86"), (800, "#E3A72F"), (930, "#A8453F")):
        rrect(c, x - 44, 150, 88, 100, 16, fill(k)); rrect(c, x - 30, 134, 60, 20, 6, fill("#6E4A33"))
    for a in range(-3, 4):
        p = skia.Path(); p.moveTo(550, 250); p.quadTo(550 + a * 26, 120, 550 + a * 48, 90 + abs(a) * 26)
        c.drawPath(p, stroke("#4E7B52", 13))


def _train(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#33475B", "#1E2B3A")))
    rrect(c, 50, 250, 980, 660, 60, fill("#17212C"))
    c.save(); c.clipRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(76, 276, 928, 608), 44, 44), True)
    c.drawRect(skia.Rect.MakeXYWH(76, 276, 928, 608), fill("#000000", shader=vgrad(276, 884, "#BFD9DE", "#F4DDAE")))
    for k, base, amp in (("#88A99B", 660, 70), ("#5E8675", 740, 50), ("#3F6658", 820, 34)):
        p = skia.Path(); p.moveTo(76, 890)
        for x in range(76, 1010, 12):
            p.lineTo(x, base + amp * math.sin(x / 130 + base) + amp * .4 * math.sin(x / 47))
        p.lineTo(1010, 890); p.close(); c.drawPath(p, fill(k))
    c.restore()
    c.drawLine(0, 170, W, 170, stroke("#9FB0BD", 14))
    for x in (180, 420, 660, 900):
        c.drawLine(x, 170, x, 240, stroke("#D9793A", 12))
        c.drawCircle(x, 268, 32, stroke("#E8DCC3", 11))


def _moon(c, x, y, r=70):
    glow(c, x, y, r * 4.5, "#BFD0FF", .30); c.drawCircle(x, y, r, fill("#E9EEFF"))
    c.drawCircle(x - r * .3, y - r * .2, r * .22, fill("#C9D2EE", .6)); c.drawCircle(x + r * .25, y + r * .3, r * .15, fill("#C9D2EE", .6))


def _fog(c, r, y0, y1, n=7):
    for _ in range(n):
        c.drawOval(skia.Rect.MakeXYWH(r.randint(-200, W - 300), r.randint(y0, y1), r.randint(500, 900), r.randint(90, 180)), fill("#AEB9D6", .10, blur=50))


def _haveli(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#0B1230", "#1A2140", "#0A0D1C")))
    for _ in range(70):
        c.drawCircle(r.randint(0, W), r.randint(0, 700), r.choice([1.5, 2, 2.5]), fill("#FFFFFF", r.uniform(.2, .8)))
    _moon(c, 820, 330)
    b = "#090B16"
    c.drawRect(skia.Rect.MakeXYWH(150, 620, 780, 700), fill(b)); c.drawRect(skia.Rect.MakeXYWH(90, 760, 130, 560), fill(b)); c.drawRect(skia.Rect.MakeXYWH(860, 760, 130, 560), fill(b))
    for x in (90, 860):
        p = skia.Path(); p.moveTo(x - 14, 760); p.lineTo(x + 65, 650); p.lineTo(x + 144, 760); p.close(); c.drawPath(p, fill(b))
    p = skia.Path(); p.moveTo(130, 620); p.lineTo(540, 470); p.lineTo(950, 620); p.close(); c.drawPath(p, fill(b))
    for i, x in enumerate(range(220, 880, 130)):
        lit = i == 3
        p = skia.Path(); p.moveTo(x, 940); p.lineTo(x, 800); p.quadTo(x + 36, 750, x + 72, 800); p.lineTo(x + 72, 940); p.close()
        c.drawPath(p, fill("#F2B45A" if lit else "#151A2E"))
        if lit:
            glow(c, x + 36, 860, 190, "#F2B45A", .35)
    rrect(c, 480, 1080, 120, 240, 60, fill("#04050C"))
    c.drawRect(skia.Rect.MakeXYWH(0, 1320, W, 600), fill("#06080F"))
    for x in (40, 1010):
        c.drawLine(x, 1320, x + r.randint(-30, 30), 700, stroke("#05060C", 22))
        for _ in range(7):
            yy = r.randint(720, 1100); c.drawLine(x, yy, x + r.randint(-170, 170), yy - r.randint(60, 170), stroke("#05060C", 8))
    _fog(c, r, 1150, 1500)


def _corridor(c, r):
    c.drawPaint(fill("#0C0E1A"))
    for i in range(7):
        k = i / 6; m = 60 + 400 * k
        c.drawRect(skia.Rect.MakeLTRB(m, 200 + 330 * k, W - m, 1500 - 420 * k), stroke("#1C2034" if i % 2 else "#161A2B", 26))
    c.drawRect(skia.Rect.MakeLTRB(462, 532, 618, 1078), fill("#05060D"))
    c.drawRect(skia.Rect.MakeLTRB(500, 620, 580, 1078), fill("#F0B060", .85)); glow(c, 540, 850, 330, "#F0B060", .38)
    for s in (0, 1):
        for i in range(3):
            x = 120 + i * 110 if s == 0 else W - 220 - i * 110
            c.drawRect(skia.Rect.MakeXYWH(x, 560 + i * 60, 100 - i * 18, 640 - i * 150), fill("#12162A"))
    p = skia.Path(); p.moveTo(0, H); p.lineTo(462, 1078); p.lineTo(618, 1078); p.lineTo(W, H); p.close()
    c.drawPath(p, fill("#000000", shader=vgrad(1078, H, "#2A2233", "#0B0A12")))
    c.drawLine(540, 0, 540, 260, stroke("#05060D", 5)); c.drawCircle(540, 290, 26, fill("#E9D9A0")); glow(c, 540, 300, 260, "#E9D9A0", .30)


def _oldroom(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#1B1A2C", "#0F0E1A")))
    rrect(c, 110, 300, 360, 520, 8, fill("#07080F")); rrect(c, 128, 318, 324, 484, 4, fill("#000000", shader=vgrad(318, 802, "#1E2A55", "#0F1530")))
    _moon(c, 300, 470, 46); c.drawRect(skia.Rect.MakeXYWH(284, 318, 12, 484), fill("#07080F")); c.drawRect(skia.Rect.MakeXYWH(128, 552, 324, 12), fill("#07080F"))
    for i in range(6):
        c.drawLine(60 + i * 12, 300 + i * 6, 40 + i * 16, 900, stroke("#2A2238", 16, .8))
    rrect(c, 640, 760, 380, 26, 6, fill("#2A1C18")); c.drawRect(skia.Rect.MakeXYWH(660, 786, 20, 420), fill("#22160F")); c.drawRect(skia.Rect.MakeXYWH(980, 786, 20, 420), fill("#22160F"))
    rrect(c, 800, 650, 60, 110, 16, fill("#5A3A20")); c.drawOval(skia.Rect.MakeXYWH(810, 600, 40, 70), fill("#FFC266")); glow(c, 830, 640, 420, "#FFB04A", .42)
    rrect(c, 650, 380, 170, 220, 6, stroke("#3A2E22", 12)); c.drawOval(skia.Rect.MakeXYWH(690, 420, 90, 120), fill("#1A1622"))
    c.drawRect(skia.Rect.MakeXYWH(0, 1240, W, 700), fill("#000000", shader=vgrad(1240, H, "#1A1420", "#08070C")))


def _forest(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#0A1428", "#101C2C", "#070B12")))
    _moon(c, 260, 300, 60)
    for layer, (k, a) in enumerate((("#101B2A", 26), ("#0A1220", 40), ("#05080E", 64))):
        x = -40
        while x < W + 40:
            w = a + r.randint(0, a); top = r.randint(-100, 260) + layer * 60
            c.drawRect(skia.Rect.MakeXYWH(x, top, w, H), fill(k))
            for _ in range(4):
                yy = r.randint(max(top, 0) + 60, 1000); d = r.choice((-1, 1))
                c.drawLine(x + w / 2, yy, x + w / 2 + d * r.randint(60, 200), yy - r.randint(40, 160), stroke(k, 5 + layer * 3))
            x += w + r.randint(60, 190) - layer * 20
        _fog(c, r, 700 + layer * 220, 1000 + layer * 260, 4)
    c.drawRect(skia.Rect.MakeXYWH(0, 1500, W, 500), fill("#04060A"))


def _road(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#0C1226", "#171B30", "#090A12")))
    for _ in range(50):
        c.drawCircle(r.randint(0, W), r.randint(0, 600), 2, fill("#FFFFFF", r.uniform(.2, .7)))
    p = skia.Path(); p.moveTo(-100, H); p.lineTo(470, 900); p.lineTo(610, 900); p.lineTo(W + 100, H); p.close()
    c.drawPath(p, fill("#000000", shader=vgrad(900, H, "#15161F", "#23232C")))
    for i in range(6):
        k = i / 5; yy = 940 + 900 * k * k
        c.drawRect(skia.Rect.MakeXYWH(540 - 4 - 10 * k, yy, 8 + 20 * k, 30 + 90 * k), fill("#C9C3A8", .5))
    c.drawRect(skia.Rect.MakeXYWH(0, 880, W, 30), fill("#07090F"))
    for x, hh in ((90, 300), (240, 220), (820, 260), (960, 340)):
        c.drawOval(skia.Rect.MakeXYWH(x - 110, 900 - hh, 220, hh + 40), fill("#060810"))
    c.drawLine(790, 1250, 790, 520, stroke("#0A0B12", 14)); c.drawLine(790, 520, 690, 500, stroke("#0A0B12", 12))
    c.drawOval(skia.Rect.MakeXYWH(660, 496, 60, 24), fill("#FFD98A")); glow(c, 690, 560, 420, "#FFC96A", .40)
    p = skia.Path(); p.moveTo(660, 520); p.lineTo(720, 520); p.lineTo(900, 1500); p.lineTo(420, 1500); p.close(); c.drawPath(p, fill("#FFD98A", .07))
    rrect(c, 120, 1010, 150, 190, 8, fill("#0B0D16")); rrect(c, 136, 1030, 118, 70, 4, fill("#1D2233"))
    _fog(c, r, 1000, 1400, 5)


def _station(c, r):
    c.drawPaint(fill("#000000", shader=vgrad(0, H, "#0D1124", "#14182A", "#0A0B12")))
    p = skia.Path(); p.moveTo(0, 330); p.lineTo(W, 250); p.lineTo(W, 330); p.lineTo(0, 410); p.close(); c.drawPath(p, fill("#090B14"))
    for x in (160, 520, 880):
        c.drawRect(skia.Rect.MakeXYWH(x, 300, 22, 1000), fill("#0A0C15"))
        c.drawOval(skia.Rect.MakeXYWH(x - 30, 420, 82, 26), fill("#E8E2B8")); glow(c, x + 11, 470, 280, "#E8E2B8", .26)
    rrect(c, 620, 560, 300, 120, 8, fill("#101630")); rrect(c, 636, 576, 268, 88, 4, stroke("#C9C3A8", 4, .5))
    c.drawCircle(330, 640, 64, fill("#E9E4D0")); c.drawCircle(330, 640, 64, stroke("#0A0C15", 10))
    c.drawLine(330, 640, 330, 596, stroke("#0A0C15", 6)); c.drawLine(330, 640, 350, 660, stroke("#0A0C15", 6))
    rrect(c, 220, 1090, 380, 26, 6, fill("#1A1410")); rrect(c, 220, 1010, 380, 20, 6, fill("#1A1410"))
    c.drawRect(skia.Rect.MakeXYWH(240, 1116, 16, 110), fill("#120E0B")); c.drawRect(skia.Rect.MakeXYWH(564, 1116, 16, 110), fill("#120E0B"))
    c.drawRect(skia.Rect.MakeXYWH(0, 1226, W, 60), fill("#C9B458", .5))
    c.drawRect(skia.Rect.MakeXYWH(0, 1286, W, 700), fill("#000000", shader=vgrad(1286, H, "#0C0D14", "#030305")))
    for yy in (1500, 1640):
        c.drawLine(0, yy, W, yy - 40, stroke("#3A3E4C", 10))
    _fog(c, r, 1150, 1600, 5)


SETTINGS = {"haveli": _haveli, "corridor": _corridor, "oldroom": _oldroom, "forest": _forest, "road": _road, "station": _station,
            "desk": _desk, "cafe": _cafe, "rooftop": _rooftop,
            "library": _library, "kitchen": _kitchen, "train": _train}


@lru_cache(maxsize=24)
def background(setting: str, seed: int = 7) -> skia.Image:
    s = skia.Surface(W, H)
    SETTINGS[setting](s.getCanvas(), random.Random(seed))
    img = s.makeImageSnapshot()
    # Shallow depth of field keeps the eye on the face.
    s2 = skia.Surface(W, H)
    p = skia.Paint(ImageFilter=skia.ImageFilters.Blur(5, 5, skia.TileMode.kClamp))
    s2.getCanvas().drawImage(img, 0, 0, skia.SamplingOptions(), p)
    return s2.makeImageSnapshot()


# ------------------------------------------------------------------ character
# Semi-realistic painted style. Everything that never changes (skin shading, hair,
# body) is painted once into cached layers; only eyes, brows and mouth are drawn per frame.
MOODS = {  # brow raise, brow angle, smile, eyelid
    "neutral": (0, 0, .50, 1.0), "happy": (4, 0, .85, .88), "curious": (10, .0, .35, 1.08),
    "serious": (-3, 5, .02, .92), "surprised": (15, -2, .15, 1.22), "wry": (6, 3, .6, .84),
}
# How a character differs from the host. Story characters are looks, not identities:
# only the host (FACE) is locked.
STYLE = {"hair_style": "long", "sunglasses": True, "top": "tank", "top_colour": "#F7F3EC", "moustache": False,
         "aged": False, "lash": True, "blush": .26, "bag": True, "pendant": True, "bindi": False}
LOOKS = {
    "ahana": {},
    "woman": {"sunglasses": False, "bag": False, "top": "kurta", "top_colour": "#7A2E3A", "skin": "#D7A07A", "skin_shade": "#B67C56",
              "skin_light": "#ECC19E", "skin_deep": "#8B573A", "iris": "#4A2E1A", "bindi": True, "eye_w": 36, "mouth_w": 39},
    "woman_old": {"sunglasses": False, "bag": False, "pendant": False, "top": "kurta", "top_colour": "#55546C", "hair_style": "bun",
                  "hair": "#B5B0AA", "hair_light": "#E4E0DA", "hair_deep": "#86817C", "aged": True, "blush": .10, "skin": "#CF9C7A",
                  "skin_shade": "#AE7A58", "skin_light": "#E4BB9C", "skin_deep": "#84553A", "lip": "#A8605A", "lip_low": "#B87770", "eye_h": 15},
    "man": {"sunglasses": False, "bag": False, "pendant": False, "top": "shirt", "top_colour": "#3D5A73", "hair_style": "short", "lash": False,
            "blush": .05, "jaw": .66, "chin": .30, "skin": "#C8936A", "skin_shade": "#A6724C", "skin_light": "#DDB08A", "skin_deep": "#7C4F33",
            "lip": "#A4675C", "lip_low": "#B4786C", "eye_h": 15, "eye_w": 36, "brow_y": -34},
    "man_old": {"sunglasses": False, "bag": False, "pendant": False, "top": "kurta", "top_colour": "#6B5A44", "hair_style": "short", "lash": False,
                "blush": .04, "jaw": .66, "chin": .30, "skin": "#BD8A62", "skin_shade": "#9C6A46", "skin_light": "#D3A682", "skin_deep": "#73482F",
                "hair": "#A9A39C", "hair_light": "#DAD5CE", "hair_deep": "#7F7A74", "lip": "#9C6157", "lip_low": "#AC7266", "eye_h": 14,
                "eye_w": 35, "moustache": True, "aged": True},
}
P = {**FACE, **STYLE}


def character(look: str = "ahana", **over) -> dict:
    return {**FACE, **STYLE, **LOOKS[look], **over}


def shade(h: str, k: float) -> str:
    h = h.lstrip("#"); return "#" + "".join(f"{int(int(h[i:i + 2], 16) * (1 - k)):02X}" for i in (0, 2, 4))


SS = 1.6
HEAD_BOX = (-330.0, -330.0, 660.0, 1040.0)
BODY_BOX = (-440.0, 100.0, 880.0, 1420.0)
_SAMP = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)


def rgrad(x, y, r, cs, pos=None):
    return skia.GradientShader.MakeRadial((x, y), r, [col(c) for c in cs], pos)


def _layer(draw, box):
    x, y, w, h = box
    s = skia.Surface(int(w * SS), int(h * SS)); c = s.getCanvas()
    c.scale(SS, SS); c.translate(-x, -y); draw(c)
    return s.makeImageSnapshot()


def _put(c, img, box):
    c.drawImageRect(img, skia.Rect.MakeWH(img.width(), img.height()), skia.Rect.MakeXYWH(*box), _SAMP)


def _strands(c, clip, seed, n, x_range, y0, y1, sway=26):
    """Fine lighter and darker strands inside a hair shape."""
    r = random.Random(seed); c.save(); c.clipPath(clip, True)
    for _ in range(n):
        x = r.uniform(*x_range); w = r.uniform(-sway, sway)
        q = skia.Path(); q.moveTo(x * .55, y0)
        q.cubicTo(x * .95, y0 + (y1 - y0) * .3, x + w, y0 + (y1 - y0) * .65, x + w * 1.6, y1)
        light = r.random() < .55
        c.drawPath(q, stroke(P["hair_light"] if light else P["hair_deep"], r.uniform(1.6, 4.2), r.uniform(.10, .30)))
    c.restore()


def _hair_back_path():
    p = skia.Path(); p.moveTo(0, -270); p.cubicTo(-200, -286, -262, -120, -246, 40)
    p.cubicTo(-240, 230, -286, 400, -262, 590)
    p.cubicTo(-230, 652, -180, 604, -130, 642); p.cubicTo(-80, 680, -40, 626, 0, 646)
    p.cubicTo(40, 626, 80, 680, 130, 642); p.cubicTo(180, 604, 230, 652, 262, 590)
    p.cubicTo(286, 400, 240, 230, 246, 40); p.cubicTo(262, -120, 200, -286, 0, -270); p.close()
    return p


def _curtain(s):
    """One front section of hair, from the centre part down past the shoulder."""
    h = skia.Path(); h.moveTo(s * -3, -264)
    h.cubicTo(s * 150, -278, s * 236, -150, s * 226, 20)
    h.cubicTo(s * 220, 180, s * 262, 330, s * 238, 520)
    h.cubicTo(s * 226, 590, s * 186, 560, s * 168, 596); h.cubicTo(s * 150, 560, s * 128, 580, s * 120, 540)
    h.cubicTo(s * 104, 420, s * 150, 300, s * 151, 170)
    h.cubicTo(s * 152, 90, s * 153, 40, s * 147, 6)
    h.cubicTo(s * 134, -86, s * 66, -150, s * -3, -204); h.close()
    return h


def _head_path():
    f = P; w, h = f["head_w"] / 2, f["head_h"] / 2
    p = skia.Path(); p.moveTo(0, -h)
    p.cubicTo(w * .74, -h, w * 1.02, -h * .56, w, -h * .04)
    p.cubicTo(w * .975, h * .36, w * .84, h * f["jaw"], w * .50, h * .85)
    p.cubicTo(w * f["chin"] * 1.3, h * 1.02, -w * f["chin"] * 1.3, h * 1.02, -w * .50, h * .85)
    p.cubicTo(-w * .84, h * f["jaw"], -w * .975, h * .36, -w, -h * .04)
    p.cubicTo(-w * 1.02, -h * .56, -w * .74, -h, 0, -h); p.close()
    return p


def _paint_hair_back(c):
    if P["hair_style"] == "short":
        return
    if P["hair_style"] == "bun":
        c.drawCircle(0, -236, 62, fill("#000000", shader=rgrad(-14, -252, 70, [P["hair_light"], P["hair"], P["hair_deep"]], [0, .5, 1])))
        cap = skia.Path(); cap.addOval(skia.Rect.MakeXYWH(-168, -226, 336, 330)); c.drawPath(cap, fill(P["hair"]))
        return
    p = _hair_back_path()
    c.drawPath(p, fill("#000000", shader=vgrad(-270, 660, P["hair"], P["hair_deep"])))
    _strands(c, p, 11, 90, (-250, 250), -250, 650)


def _paint_head(c):
    f = P; head = _head_path(); n, my = f["nose_y"], f["mouth_y"]
    c.drawPath(head, fill("#000000", shader=rgrad(-24, -40, 270, [f["skin_light"], f["skin"], f["skin_shade"]], [0, .55, 1])))
    c.save(); c.clipPath(head, True)
    c.drawOval(skia.Rect.MakeXYWH(-104, -176, 208, 112), fill(f["skin_light"], .40, blur=30))
    for s in (-1, 1):
        c.drawOval(skia.Rect.MakeXYWH(s * 150 - 44, -70, 88, 250), fill(f["skin_shade"], .50, blur=24))       # side of face
        c.drawOval(skia.Rect.MakeXYWH(s * 92 - 46, 44, 92, 58), fill("#D9756A", f["blush"], blur=18))                # blush
        c.drawOval(skia.Rect.MakeXYWH(s * 96 - 30, 20, 60, 30), fill(f["skin_light"], .30, blur=12))           # cheekbone
        c.drawOval(skia.Rect.MakeXYWH(s * f["eye_dx"] - 50, -30, 100, 62), fill(f["skin_shade"], .30, blur=12))  # eye socket
        if f["hair_style"] == "long":
            sh = _curtain(s); c.save(); c.translate(-s * 10, 6)
            c.drawPath(sh, fill(f["skin_deep"], .28, blur=13)); c.restore()                                   # hair shadow
    c.drawOval(skia.Rect.MakeXYWH(-118, 150, 236, 84), fill(f["skin_shade"], .34, blur=20))                   # jaw
    c.drawOval(skia.Rect.MakeXYWH(-90, -250, 180, 90), fill(f["skin_deep"], .40, blur=18))                    # under the part
    # nose: light down the bridge, soft shadow on one side, nostrils
    rrect(c, -7, n - 96, 14, 86, 7, fill(f["skin_light"], .55, blur=6))
    q = skia.Path(); q.moveTo(15, n - 100); q.cubicTo(13, n - 50, 20, n - 20, 25, n - 2)
    c.drawPath(q, skia.Paint(AntiAlias=True, Color=col(f["skin_shade"], .50), Style=skia.Paint.kStroke_Style, StrokeWidth=11,
                             StrokeCap=skia.Paint.kRound_Cap, MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 6)))
    c.drawCircle(-1, n - 6, 10, fill(f["skin_light"], .60, blur=5))
    c.drawOval(skia.Rect.MakeXYWH(-26, n + 6, 52, 14), fill(f["skin_shade"], .42, blur=6))
    for s in (-1, 1):
        c.drawOval(skia.Rect.MakeXYWH(s * 12 - 7, n + 2, 14, 7), fill("#6E3F2E", .62, blur=1.6))
        a = skia.Path(); a.moveTo(s * 23, n - 12); a.quadTo(s * 31, n, s * 22, n + 8)
        c.drawPath(a, stroke(f["skin_shade"], 3, .65))
    c.drawOval(skia.Rect.MakeXYWH(-5, n + 14, 10, 20), fill(f["skin_shade"], .22, blur=4))                     # philtrum
    c.drawOval(skia.Rect.MakeXYWH(-26, my + 26, 52, 13), fill(f["skin_shade"], .36, blur=5))                   # under lip
    c.drawCircle(0, my + 48, 20, fill(f["skin_light"], .32, blur=10))                                          # chin
    if f["sunglasses"]:
        c.drawCircle(-84, 64, 4.2, fill(f["mark"], .9))           # the host's beauty mark
    if f["bindi"]:
        c.drawCircle(0, -58, 6.5, fill("#7A1420"))
    if f["aged"]:
        for yy, ww in ((-118, 78), (-98, 92), (-78, 70)):
            q = skia.Path(); q.moveTo(-ww, yy); q.quadTo(0, yy - 7, ww, yy); c.drawPath(q, stroke(f["skin_deep"], 2.2, .30))
        for s in (-1, 1):
            q = skia.Path(); q.moveTo(s * 28, n - 4); q.cubicTo(s * 44, n + 16, s * 52, my - 6, s * 50, my + 10)
            c.drawPath(q, stroke(f["skin_deep"], 2.6, .42))
            c.drawOval(skia.Rect.MakeXYWH(s * f["eye_dx"] - 32, f["eye_y"] + 16, 64, 18), fill(f["skin_deep"], .22, blur=5))
            for dy in (-6, 2, 10):
                c.drawLine(s * (f["eye_dx"] + 44), f["eye_y"] + dy * .4, s * (f["eye_dx"] + 60), f["eye_y"] + dy, stroke(f["skin_deep"], 1.8, .35))
    if f["moustache"]:
        m = skia.Path(); m.moveTo(-38, my - 12); m.quadTo(0, my - 32, 38, my - 12); m.quadTo(50, my - 2, 44, my + 2)
        m.quadTo(0, my - 16, -44, my + 2); m.quadTo(-50, my - 2, -38, my - 12); m.close()
        c.drawPath(m, fill(f["hair"], .95, blur=.8))
    c.restore()


def _cap(kind):
    """Hair that sits on the head: short with a side part, or pulled back with a centre part."""
    p = skia.Path()
    if kind == "short":
        p.moveTo(-156, 36); p.cubicTo(-178, -120, -146, -262, 6, -272); p.cubicTo(150, -264, 178, -120, 156, 36)
        p.lineTo(148, -40); p.cubicTo(140, -96, 120, -128, 96, -150); p.cubicTo(40, -128, -50, -124, -110, -146)
        p.cubicTo(-130, -110, -142, -80, -148, -40); p.close()
    else:
        p.moveTo(-158, 60); p.cubicTo(-178, -110, -140, -256, 0, -266); p.cubicTo(140, -256, 178, -110, 158, 60)
        p.lineTo(146, 4); p.cubicTo(140, -84, 84, -150, 0, -192); p.cubicTo(-84, -150, -140, -84, -146, 4); p.close()
    return p


def _paint_hair_front(c):
    f = P
    if f["hair_style"] != "long":
        h = _cap(f["hair_style"])
        c.drawPath(h, fill("#000000", shader=vgrad(-270, 60, f["hair"], f["hair_deep"])))
        _strands(c, h, 31, 60, (-200, 200), -262, 40, 10)
        return
    for s in (-1, 1):
        h = _curtain(s)
        c.drawPath(h, fill("#000000", shader=vgrad(-270, 600, f["hair"], f["hair_deep"])))
        _strands(c, h, 20 + s, 46, (s * 30, s * 250) if s > 0 else (-250, -30), -260, 600, 18)
        c.save(); c.clipPath(h, True)                         # soft sheen across the crown
        q = skia.Path(); q.moveTo(s * 40, -196); q.cubicTo(s * 120, -176, s * 196, -120, s * 214, -30)
        c.drawPath(q, skia.Paint(AntiAlias=True, Color=col("#B08A74", .34), Style=skia.Paint.kStroke_Style, StrokeWidth=30,
                                 MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 12)))
        c.restore()
    c.drawLine(0, -262, 0, -210, stroke(f["hair_deep"], 3, .8))
    if not f["sunglasses"]:
        return
    c.save(); c.rotate(-4, 0, -236)                           # sunglasses pushed up on the head
    c.drawLine(-30, -240, 30, -240, stroke("#15131A", 8))
    for s in (-1, 1):
        lens = skia.Rect.MakeXYWH(s * 74 - 50, -266, 100, 52)
        c.drawRoundRect(lens, 22, 22, fill("#000000", shader=vgrad(-266, -214, "#2B2833", "#0E0D12")))
        c.drawRoundRect(lens, 22, 22, stroke("#3F3B47", 4))
        c.drawLine(s * 50, -260, s * 92, -224, stroke("#FFFFFF", 7, .14))
        c.drawLine(s * 124, -244, s * 172, -216, stroke("#15131A", 7))
    c.restore()


def _paint_body(c):
    f = P; y = 262
    neck = skia.Path(); neck.moveTo(-62, 120); neck.cubicTo(-60, 200, -72, 240, -96, y + 10)
    neck.lineTo(96, y + 10); neck.cubicTo(72, 240, 60, 200, 62, 120); neck.close()
    b = skia.Path(); b.moveTo(-90, y - 16); b.cubicTo(-200, y + 16, -296, y + 40, -334, y + 168)
    b.cubicTo(-370, y + 420, -382, y + 700, -388, 1520); b.lineTo(388, 1520)
    b.cubicTo(382, y + 700, 370, y + 420, 334, y + 168); b.cubicTo(296, y + 40, 200, y + 16, 90, y - 16); b.close()
    c.drawPath(b, fill("#000000", shader=vgrad(y - 20, y + 900, f["skin"], f["skin_shade"])))
    c.drawPath(neck, fill("#000000", shader=vgrad(120, y + 20, f["skin_shade"], f["skin"])))
    c.save(); c.clipPath(neck, True)
    c.drawOval(skia.Rect.MakeXYWH(-96, 96, 192, 110), fill(f["skin_deep"], .55, blur=16)); c.restore()      # shadow under the chin
    c.save(); c.clipPath(b, True)
    for s in (-1, 1):                                                                                        # collarbones and shoulders
        q = skia.Path(); q.moveTo(s * 26, y + 30); q.cubicTo(s * 80, y + 14, s * 150, y + 18, s * 214, y + 34)
        c.drawPath(q, skia.Paint(AntiAlias=True, Color=col(f["skin_shade"], .55), Style=skia.Paint.kStroke_Style, StrokeWidth=9,
                                 StrokeCap=skia.Paint.kRound_Cap, MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 5)))
        c.save(); c.translate(0, -11)
        c.drawPath(q, skia.Paint(AntiAlias=True, Color=col(f["skin_light"], .50), Style=skia.Paint.kStroke_Style, StrokeWidth=8,
                                 StrokeCap=skia.Paint.kRound_Cap, MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 5)))
        c.restore()
        c.drawOval(skia.Rect.MakeXYWH(s * 250 - 60, y + 40, 120, 200), fill(f["skin_light"], .35, blur=28))
        c.drawOval(skia.Rect.MakeXYWH(s * 350 - 50, y + 120, 100, 900), fill(f["skin_shade"], .50, blur=26))
    c.drawOval(skia.Rect.MakeXYWH(-30, y + 22, 60, 30), fill(f["skin_shade"], .35, blur=8))
    c.restore()
    if f["top"] != "tank":
        tc = f["top_colour"]
        c.drawPath(b, fill("#000000", shader=vgrad(y - 20, y + 900, tc, shade(tc, .35))))
        c.save(); c.clipPath(b, True)
        for s in (-1, 1):
            c.drawOval(skia.Rect.MakeXYWH(s * 340 - 70, y + 60, 140, 1300), fill(shade(tc, .6), .55, blur=30))
            c.drawOval(skia.Rect.MakeXYWH(s * 230 - 60, y + 20, 120, 120), fill("#FFFFFF", .10, blur=26))
            a = skia.Path(); a.moveTo(s * 262, y + 300); a.quadTo(s * 288, y + 560, s * 296, 1520)
            c.drawPath(a, stroke(shade(tc, .55), 5, .7))
        c.restore()
        v = skia.Path(); v.moveTo(-70, y - 22); v.lineTo(0, y + (96 if f["top"] == "shirt" else 70)); v.lineTo(70, y - 22); v.close()
        c.drawPath(v, fill(f["skin"])); c.save(); c.clipPath(v, True)
        c.drawOval(skia.Rect.MakeXYWH(-96, 96, 192, 150), fill(f["skin_deep"], .5, blur=16)); c.restore()
        if f["top"] == "shirt":
            for s in (-1, 1):
                k = skia.Path(); k.moveTo(s * 74, y - 30); k.lineTo(s * 122, y + 6); k.lineTo(s * 40, y + 74); k.lineTo(0, y + 96); k.close()
                c.drawPath(k, fill(shade(tc, -.12) if False else tc)); c.drawPath(k, stroke(shade(tc, .45), 3))
            c.drawLine(0, y + 96, 0, 1520, stroke(shade(tc, .45), 3))
        else:
            c.drawLine(-70, y - 22, 0, y + 70, stroke(shade(tc, .5), 5)); c.drawLine(70, y - 22, 0, y + 70, stroke(shade(tc, .5), 5))
            c.drawLine(0, y + 70, 0, y + 330, stroke(shade(tc, .45), 3))
            for i in range(3):
                c.drawCircle(0, y + 110 + i * 70, 6, fill(shade(tc, .55)))
        return
    if f["bag"]:
        c.drawLine(-216, y + 24, -266, 1520, stroke(f["strap"], 26)); c.drawLine(-208, y + 26, -256, 1520, stroke("#3A3438", 4, .8))
    t = skia.Path(); t.moveTo(-160, y + 14); t.lineTo(-112, y + 8)
    t.cubicTo(-106, y + 112, -62, y + 166, 0, y + 168); t.cubicTo(62, y + 166, 106, y + 112, 112, y + 8)
    t.lineTo(160, y + 14); t.cubicTo(172, y + 190, 228, y + 290, 262, y + 330)
    t.cubicTo(282, y + 600, 290, y + 900, 294, 1520); t.lineTo(-294, 1520)
    t.cubicTo(-290, y + 900, -282, y + 600, -262, y + 330); t.cubicTo(-228, y + 290, -172, y + 190, -160, y + 14); t.close()
    c.drawPath(t, fill("#000000", shader=vgrad(y, y + 900, f["tee"], "#DAD3C7")))
    c.save(); c.clipPath(t, True)
    for x in range(-290, 300, 18):
        c.drawLine(x, y, x, 1520, stroke("#C9C1B3", 2, .38))
    for s in (-1, 1):
        c.drawOval(skia.Rect.MakeXYWH(s * 262 - 60, y + 260, 120, 1300), fill("#9E968A", .50, blur=30))
    c.drawOval(skia.Rect.MakeXYWH(-150, y + 150, 300, 60), fill("#A39B8F", .30, blur=16))                    # shadow under the neckline
    c.drawOval(skia.Rect.MakeXYWH(-120, y + 330, 240, 420), fill("#FFFFFF", .30, blur=40))
    c.restore()
    c.drawPath(t, stroke("#CFC7BA", 2.5, .9))
    for s in (-1, 1):
        a = skia.Path(); a.moveTo(s * 264, y + 334); a.quadTo(s * 288, y + 560, s * 296, 1520)
        c.drawPath(a, stroke(f["skin_deep"], 4, .45))
    if not f["pendant"]:
        return
    ch = skia.Path(); ch.moveTo(-58, y - 8); ch.cubicTo(-40, y + 50, -14, y + 82, 0, y + 86); ch.cubicTo(14, y + 82, 40, y + 50, 58, y - 8)
    c.drawPath(ch, stroke("#D9B45A", 2.6)); c.drawCircle(0, y + 94, 8, fill("#D9B45A")); c.drawCircle(-2.5, y + 91.5, 2.6, fill("#FFF3C4", .9))


@lru_cache(maxsize=8)
def _layers(key: str):
    global P
    P = json.loads(key)
    return (_layer(_paint_hair_back, HEAD_BOX), _layer(_paint_body, BODY_BOX),
            _layer(_paint_head, HEAD_BOX), _layer(_paint_hair_front, HEAD_BOX))


def _eye(c, side, lid, gaze, blink):
    f = P; x, y = side * f["eye_dx"], f["eye_y"]
    ew, eh = f["eye_w"], f["eye_h"] * lid * (1 - blink)
    inner, outer = x - side * ew, x + side * (ew + 2)
    if eh < 3.5:
        p = skia.Path(); p.moveTo(inner, y + 3); p.quadTo(x, y + 12, outer, y + 1)
        c.drawPath(p, stroke("#1C1110", 4.5))
        for k in (.55, .8, 1.0):
            c.drawLine(x + side * ew * k, y + 6 - 3 * k, x + side * (ew * k + 6), y + 12 - 5 * k, stroke("#1C1110", 2.2))
        return
    p = skia.Path(); p.moveTo(inner, y + 4)
    p.cubicTo(x - side * ew * .45, y - eh * 1.25, x + side * ew * .5, y - eh * 1.3, outer, y)
    p.cubicTo(x + side * ew * .5, y + eh * 1.0, x - side * ew * .45, y + eh * .95, inner, y + 4); p.close()
    c.drawPath(p, fill("#F6EFE8"))
    c.save(); c.clipPath(p, True)
    ix, iy, r = x + gaze[0] * 7, y - 1 + gaze[1] * 4, f["iris_r"]
    c.drawCircle(ix, iy, r, fill("#000000", shader=rgrad(ix, iy + 4, r, ["#9A6A3C", f["iris"], "#2A170E"], [0, .62, 1])))
    c.drawCircle(ix, iy, 7.2, fill("#0E0909"))
    c.drawCircle(ix + 4.6, iy - 5.2, 3.6, fill("#FFFFFF")); c.drawCircle(ix - 4.5, iy + 5, 1.8, fill("#FFFFFF", .6))
    c.drawRect(skia.Rect.MakeXYWH(x - ew - 6, y - eh * 1.5, 2 * ew + 12, eh * .95), fill("#3A2620", .40, blur=4))   # lid shadow
    c.drawCircle(inner, y + 4, 7, fill("#E0A99A", .55, blur=2))
    c.restore()
    u = skia.Path(); u.moveTo(inner, y + 4)
    u.cubicTo(x - side * ew * .45, y - eh * 1.3, x + side * ew * .5, y - eh * 1.36, outer + side * 5, y - 3)
    c.drawPath(u, stroke("#1C1110", 4.6 if f["lash"] else 3.2))
    for k, ln in ((.45, 6), (.7, 8), (.92, 9)) if f["lash"] else ():
        bx = x + side * ew * k; by = y - eh * (1.28 - .55 * k * k)
        c.drawLine(bx, by, bx + side * ln * .7, by - ln, stroke("#1C1110", 2.1))
    lo = skia.Path(); lo.moveTo(inner + side * 6, y + 6 + eh * .2); lo.quadTo(x, y + eh * 1.08, outer, y + 1)
    c.drawPath(lo, stroke(f["skin_deep"], 1.8, .55))
    cr = skia.Path(); cr.moveTo(inner + side * 4, y - eh * .9 - 5); cr.quadTo(x, y - eh * 1.9 - 4, outer, y - eh * .75 - 5)
    c.drawPath(cr, stroke(f["skin_deep"], 2.2, .45))


def _brow(c, s, raise_, ang, wry):
    f = P; x = s * f["eye_dx"]; y = f["brow_y"] - raise_ * (1 if not wry or s > 0 else -.4)
    p = skia.Path(); p.moveTo(x - s * 40, y + 2 + ang); p.cubicTo(x - s * 10, y - 12, x + s * 26, y - 13, x + s * 50, y + 3)
    p.cubicTo(x + s * 26, y - 5, x - s * 8, y - 2, x - s * 38, y + 12 + ang); p.close()
    c.drawPath(p, fill(f["hair"], .90, blur=.9))


def _mouth(c, openness, smile):
    f = P; y, w = f["mouth_y"], f["mouth_w"] * (1 + .24 * smile - .10 * openness)
    up = 9 * smile
    if openness < .08:
        top = skia.Path(); top.moveTo(-w, y - up); top.cubicTo(-w * .5, y - 9, -w * .16, y - 13, 0, y - 8)
        top.cubicTo(w * .16, y - 13, w * .5, y - 9, w, y - up); top.cubicTo(w * .4, y + 5 + up * .4, -w * .4, y + 5 + up * .4, -w, y - up); top.close()
        low = skia.Path(); low.moveTo(-w * .92, y - up * .8); low.cubicTo(-w * .4, y + 5 + up * .4, w * .4, y + 5 + up * .4, w * .92, y - up * .8)
        low.cubicTo(w * .55, y + 24 + up * .3, -w * .55, y + 24 + up * .3, -w * .92, y - up * .8); low.close()
        c.drawPath(low, fill(f["lip_low"])); c.drawPath(top, fill(f["lip"]))
        c.drawOval(skia.Rect.MakeXYWH(-w * .34, y + 7 + up * .3, w * .68, 8), fill("#FFFFFF", .26, blur=3))
        m = skia.Path(); m.moveTo(-w, y - up); m.cubicTo(-w * .4, y + 5 + up * .4, w * .4, y + 5 + up * .4, w, y - up)
        c.drawPath(m, stroke("#6A2A28", 2.4, .9))
    else:
        d = 9 + 30 * openness
        o = skia.Path(); o.moveTo(-w, y - up * .7); o.cubicTo(-w * .5, y - 10, -w * .16, y - 14, 0, y - 9)
        o.cubicTo(w * .16, y - 14, w * .5, y - 10, w, y - up * .7)
        o.cubicTo(w * .7, y + d + 15, -w * .7, y + d + 15, -w, y - up * .7); o.close()
        c.drawPath(o, fill("#000000", shader=vgrad(y - 12, y + d + 14, f["lip"], f["lip_low"])))
        i = skia.Path(); i.moveTo(-w * .84, y - up * .45); i.quadTo(0, y - 2, w * .84, y - up * .45)
        i.cubicTo(w * .56, y + d + 2, -w * .56, y + d + 2, -w * .84, y - up * .45); i.close()
        c.drawPath(i, fill("#3F1215")); c.save(); c.clipPath(i, True)
        rrect(c, -w * .62, y - 12, w * 1.24, 17, 6, fill("#FBF6EE"))
        c.drawOval(skia.Rect.MakeXYWH(-w * .44, y + d * .5, w * .88, d * .8), fill("#C0585A")); c.restore()
        c.drawOval(skia.Rect.MakeXYWH(-w * .3, y + d + 3, w * .6, 7), fill("#FFFFFF", .24, blur=3))
    for s in (-1, 1):
        c.drawCircle(s * (w + 3), y - up, 3.2, fill(f["skin_shade"], .5, blur=2))


def _forearm(c, x, y):
    """Bare forearm, so a held prop reads as held."""
    sleeve = P["top"] != "tank"
    c.drawLine(x + 70, 1150, x - 18, y + 215, stroke(shade(P["top_colour"], .4) if sleeve else P["skin_shade"], 82))
    c.drawLine(x + 64, 1150, x - 22, y + 218, stroke(P["top_colour"] if sleeve else P["skin"], 68))
    c.drawLine(x - 24, y + 178, x - 50, y + 60, stroke(P["skin"], 64))


def _phone(c, bob):
    _forearm(c, 290, 415 + bob)
    c.save(); c.translate(300, 415 + bob); c.rotate(-10)
    rrect(c, -78, -150, 156, 300, 26, fill("#1B1A22")); rrect(c, -67, -138, 134, 276, 17, fill("#000000", shader=vgrad(-138, 138, "#F3C46A", "#D9793A")))
    for i in range(4):
        rrect(c, -50, -110 + i * 58, 100 - (i % 2) * 28, 34, 10, fill("#FFFFFF", .75))
    for i in range(4):
        rrect(c, -104, -34 + i * 40, 60, 32, 16, fill("#000000", shader=vgrad(-34 + i * 40, i * 40, P["skin_light"], P["skin"])))
    rrect(c, 58, 0, 34, 104, 17, fill(P["skin"])); c.restore()


def _mug(c, bob):
    _forearm(c, 280, 420 + bob)
    c.save(); c.translate(300, 440 + bob)
    c.drawCircle(78, 0, 44, stroke("#5E8C86", 20)); rrect(c, -72, -84, 150, 172, 24, fill("#000000", shader=vgrad(-84, 88, "#6C9C95", "#4C7670")))
    c.drawOval(skia.Rect.MakeXYWH(-72, -100, 150, 36), fill("#3B2420"))
    for i in range(4):
        rrect(c, -96, -56 + i * 38, 84, 32, 16, fill("#000000", shader=vgrad(-56 + i * 38, -24 + i * 38, P["skin_light"], P["skin"])))
    c.restore()


def blink_at(t: float, seed: int) -> float:
    """A blink roughly every 3.7 s, deterministic so re-renders match exactly."""
    b = (t + random.Random(seed).uniform(0, 6)) % 3.7
    return max(0.0, 1 - abs(b - .09) / .09) if b < .18 else 0.0


def draw_frame(setting: str, mood: str, t: float, openness: float, shot: str = "medium",
               prop: str | None = None, seed: int = 0, scene_t: float = 0.0,
               who: dict | None = None, show: bool = True, dark: bool = False) -> np.ndarray:
    """One 1080x1920 RGB frame. t: seconds since video start. who: a character() spec,
    default the host. show=False draws the place only. dark: night grade for stories."""
    global P
    spec = who or character()
    hair_back, body, head, hair_front = _layers(json.dumps(spec, sort_keys=True))
    P = spec
    braise, bang, smile, lid = MOODS[mood]
    s = skia.Surface(W, H); c = s.getCanvas()
    c.save(); z = 1.06 + .010 * scene_t
    c.translate(W / 2, H * .42); c.scale(z, z); c.translate(-W / 2 + 8 * math.sin(t * .35), -H * .42)
    c.drawImage(background(setting), 0, 0); c.restore()
    glow(c, W / 2, 760, 760, "#FFE6C0", .16)
    scale, cy = {"medium": (1.12, 800), "close": (1.42, 840), "wide": (.92, 810)}[shot]
    phase = random.Random(seed).uniform(0, 6)
    blink = blink_at(t, seed)
    gaze = (.55 * math.sin(t * .5 + phase) if math.sin(t * .23 + phase) > .55 else .05, .05)
    tilt = 2.0 * math.sin(t * .85 + phase) + .9 * math.sin(t * 1.9)
    nod = 4 * openness + 3 * math.sin(t * 1.3)
    k = scale * (1 + .004 * scene_t)
    if not show:
        return _finish(c, s, dark)
    c.save(); c.translate(W / 2 + 10 * math.sin(t * .5), cy); c.scale(k, k)
    c.save(); c.translate(0, nod); c.rotate(tilt, 0, 180); _put(c, hair_back, HEAD_BOX); c.restore()
    c.save(); c.translate(0, -2 * math.sin(t * 1.5)); _put(c, body, BODY_BOX); c.restore()
    c.save(); c.translate(0, nod); c.rotate(tilt, 0, 180)
    _put(c, head, HEAD_BOX)
    for sd in (-1, 1):
        _eye(c, sd, lid, gaze, blink); _brow(c, sd, braise, bang, mood == "wry")
    _mouth(c, openness, smile)
    _put(c, hair_front, HEAD_BOX)
    c.restore()
    if prop == "phone":
        _phone(c, 5 * math.sin(t * 1.7))
    elif prop == "mug":
        _mug(c, 5 * math.sin(t * 1.7))
    c.restore()
    return _finish(c, s, dark)


def _finish(c, s, dark):
    if dark:
        c.drawPaint(fill("#0A1024", .26))
        c.drawPaint(skia.Paint(Shader=skia.GradientShader.MakeRadial((W / 2, H * .44), H * .72, [col("#000000", 0), col("#000000", 0), col("#000000", .72)], [0, .45, 1])))
    return np.asarray(s.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType))[:, :, :3]


def portrait() -> np.ndarray:
    return draw_frame("desk", "neutral", 1.0, 0.0, "close")


def face_crop(frame: np.ndarray) -> np.ndarray:
    return frame[430:1200, 190:890]

"""Toon sets: full-frame cartoon backgrounds drawn in code with skia.

draw_back(canvas, name, light, seed)          opaque, static (cached by engine)
draw_front(canvas, name, light, seed, t)      light moving ambience (cheap, <5 ms)
Unknown names fall back to a generic moody room.  Never raises.
"""
from __future__ import annotations

import math
import random

import skia

W, H, FLOOR = 1080, 1920, 1250
MODES = ("day", "dusk", "night", "dark")

_MUL = {"day": (1.0, 1.0, 1.0), "dusk": (1.0, 0.72, 0.66),
        "night": (0.36, 0.43, 0.72), "dark": (0.22, 0.24, 0.40)}
_GLOW = {"day": 0.22, "dusk": 0.6, "night": 1.0, "dark": 1.15}
_SKY = {"day": ("#5fa8e4", "#d3ebf6"), "dusk": ("#2f2457", "#f2894a"),
        "night": ("#03060f", "#1a2a55"), "dark": ("#010207", "#0a1024")}
_VIG = {"day": 70, "dusk": 110, "night": 150, "dark": 200}
_ST = {"mode": "night"}
OUT = "#120d1a"


# ---------------------------------------------------------------- helpers
def _rgb(c):
    if isinstance(c, tuple):
        return c[:3]
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def T(c, k=1.0, a=255):
    """Tint a base (daylight) colour for the current light mode."""
    r, g, b = _rgb(c)
    m = _MUL[_ST["mode"]]
    return skia.Color(min(255, int(r * m[0] * k)), min(255, int(g * m[1] * k)),
                      min(255, int(b * m[2] * k)), a)


def E(c, a=255):
    """Emissive (untinted) colour."""
    r, g, b = _rgb(c)
    return skia.Color(r, g, b, a)


def _p(color, stroke=0, shader=None, blur=0):
    p = skia.Paint(AntiAlias=True)
    if shader is not None:
        p.setShader(shader)
    else:
        p.setColor(color)
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeJoin(skia.Paint.kRound_Join)
        p.setStrokeCap(skia.Paint.kRound_Cap)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p


def rect(cv, l, t, r, b, col, ol=0, rad=0):
    rc = skia.Rect(l, t, r, b)
    if rad:
        cv.drawRoundRect(rc, rad, rad, _p(col))
        if ol:
            cv.drawRoundRect(rc, rad, rad, _p(T(OUT), ol))
    else:
        cv.drawRect(rc, _p(col))
        if ol:
            cv.drawRect(rc, _p(T(OUT), ol))


def poly(cv, pts, col, ol=0):
    path = skia.Path()
    path.moveTo(*pts[0])
    for q in pts[1:]:
        path.lineTo(*q)
    path.close()
    cv.drawPath(path, _p(col))
    if ol:
        cv.drawPath(path, _p(T(OUT), ol))


def line(cv, x1, y1, x2, y2, col, w=3):
    cv.drawLine(x1, y1, x2, y2, _p(col, w))


def oval(cv, cx, cy, rx, ry, col, ol=0):
    rc = skia.Rect(cx - rx, cy - ry, cx + rx, cy + ry)
    cv.drawOval(rc, _p(col))
    if ol:
        cv.drawOval(rc, _p(T(OUT), ol))


def vgrad(cv, l, t, r, b, c1, c2):
    sh = skia.GradientShader.MakeLinear([(0, t), (0, b)], [c1, c2])
    cv.drawRect(skia.Rect(l, t, r, b), _p(0, shader=sh))


def hgrad(cv, l, t, r, b, c1, c2):
    sh = skia.GradientShader.MakeLinear([(l, 0), (r, 0)], [c1, c2])
    cv.drawRect(skia.Rect(l, t, r, b), _p(0, shader=sh))


def glow(cv, x, y, r, col="#ffd27a", a=170, k=True):
    """Soft radial glow (emissive)."""
    if k:
        a = int(a * _GLOW[_ST["mode"]])
    a = max(0, min(255, a))
    cr, cg, cb = _rgb(col)
    sh = skia.GradientShader.MakeRadial(
        (x, y), r, [skia.Color(cr, cg, cb, a), skia.Color(cr, cg, cb, a // 3),
                    skia.Color(cr, cg, cb, 0)], [0, 0.45, 1])
    cv.drawCircle(x, y, r, _p(0, shader=sh))


def cone(cv, x, y, w1, w2, yb, col="#ffe6a8", a=90):
    """Downward light cone with fading gradient."""
    a = int(a * _GLOW[_ST["mode"]])
    a = max(0, min(255, a))
    cr, cg, cb = _rgb(col)
    sh = skia.GradientShader.MakeLinear(
        [(0, y), (0, yb)], [skia.Color(cr, cg, cb, a), skia.Color(cr, cg, cb, 0)])
    path = skia.Path()
    path.moveTo(x - w1, y); path.lineTo(x + w1, y)
    path.lineTo(x + w2, yb); path.lineTo(x - w2, yb); path.close()
    cv.drawPath(path, _p(0, shader=sh))


def shadow(cv, x, y, rx, ry=None, a=90):
    ry = ry or rx * 0.18
    sh = skia.GradientShader.MakeRadial(
        (x, y), rx, [skia.Color(0, 0, 0, a), skia.Color(0, 0, 0, 0)], [0, 1])
    cv.save(); cv.translate(0, y); cv.scale(1, ry / rx); cv.translate(0, -y)
    cv.drawCircle(x, y, rx, _p(0, shader=sh))
    cv.restore()


def text(cv, s, x, y, size, col, bold=True, center=True):
    try:
        f = skia.Font(skia.Typeface.MakeDefault(), size)
        if bold:
            f.setEmbolden(True)
        w = f.measureText(s) if center else 0
        cv.drawString(s, x - w / 2, y, f, _p(col))
    except Exception:
        pass


def sky(cv, y0, y1):
    c1, c2 = _SKY[_ST["mode"]]
    vgrad(cv, 0, y0, W, y1, E(c1), E(c2))


def stars(cv, rng, n, y0, y1):
    if _ST["mode"] == "day":
        return
    a = 220 if _ST["mode"] != "dusk" else 90
    for _ in range(n):
        x, y = rng.uniform(0, W), rng.uniform(y0, y1)
        r = rng.choice((1.2, 1.6, 2.2))
        cv.drawCircle(x, y, r, _p(skia.Color(255, 255, 235, a)))


def moon(cv, x, y, r, full=True):
    m = _ST["mode"]
    if m == "day":
        glow(cv, x, y, r * 1.6, "#fff6cf", 120, False)
        cv.drawCircle(x, y, r * 0.8, _p(E("#fffbe0")))
        return
    if m == "dusk":
        y += r * 2
    glow(cv, x, y, r * 4, "#9fb8ff", 90 if m != "dark" else 55, False)
    cv.drawCircle(x, y, r, _p(E("#f4f1da" if m != "dark" else "#b9bccb")))
    for dx, dy, rr in ((-.3, -.2, .22), (.25, .2, .3), (.1, -.4, .14)):
        cv.drawCircle(x + dx * r, y + dy * r, rr * r, _p(skia.Color(160, 160, 150, 70)))


def clouds(cv, rng, n, y0, y1, a=120):
    m = _ST["mode"]
    base = {"day": (255, 255, 255), "dusk": (250, 160, 120),
            "night": (50, 65, 110), "dark": (14, 18, 34)}[m]
    for _ in range(n):
        x, y = rng.uniform(-100, W), rng.uniform(y0, y1)
        s = rng.uniform(0.7, 1.4)
        for dx, dy, rr in ((0, 0, 60), (60, -20, 70), (130, 0, 55), (60, 15, 60)):
            cv.drawCircle(x + dx * s, y + dy * s, rr * s * .7,
                          _p(skia.Color(*base, a), blur=6))


def vignette(cv, extra=0):
    a = min(255, _VIG[_ST["mode"]] + extra)
    sh = skia.GradientShader.MakeRadial(
        (W / 2, H * 0.46), H * 0.72,
        [skia.Color(0, 0, 0, 0), skia.Color(0, 0, 0, 0), skia.Color(0, 0, 8, a)],
        [0, 0.55, 1])
    cv.drawRect(skia.Rect(0, 0, W, H), _p(0, shader=sh))


def grade(cv):
    """Final colour wash that sells the light mode (cheap, static)."""
    m = _ST["mode"]
    wash = {"day": None, "dusk": (255, 120, 60, 26), "night": (20, 40, 120, 38),
            "dark": (0, 0, 20, 60)}[m]
    if wash:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(*wash)))
    vignette(cv)


def ground(cv, y0, c1, c2, y1=H):
    vgrad(cv, 0, y0, W, y1, T(c1), T(c2))


def persp_floor(cv, y0, c1, c2, vp=(540, 700), cols=13, rows=9, lc="#000000", la=60,
                x0=-900, x1=1980):
    vgrad(cv, 0, y0, W, H, T(c1), T(c2))
    lp = _p(skia.Color(0, 0, 0, la), 2)
    for i in range(cols + 1):
        bx = x0 + (x1 - x0) * i / cols
        cv.drawLine(vp[0] + (bx - vp[0]) * (y0 - vp[1]) / (H - vp[1]), y0, bx, H, lp)
    for j in range(1, rows + 1):
        y = y0 + (H - y0) * (j / rows) ** 1.7
        cv.drawLine(0, y, W, y, lp)


def brick_wall(cv, l, t, r, b, base, mortar, bh=34, bw=84, rng=None):
    rect(cv, l, t, r, b, T(mortar))
    rng = rng or random.Random(3)
    cv.save(); cv.clipRect(skia.Rect(l, t, r, b))
    row = 0
    y = t
    while y < b:
        off = (bw / 2) if row % 2 else 0
        x = l - off
        while x < r:
            k = rng.uniform(.82, 1.08)
            rect(cv, x + 2, y + 2, x + bw - 2, y + bh - 2, T(base, k))
            x += bw
        y += bh; row += 1
    cv.restore()


def window(cv, x, y, w, h, frame="#4a3425", pane=None, bars=True, lit=None, curtain=None):
    m = _ST["mode"]
    rect(cv, x - 10, y - 10, x + w + 10, y + h + 10, T(frame), 4)
    if lit:
        vgrad(cv, x, y, x + w, y + h, E(lit), E("#c88a3a"))
        glow(cv, x + w / 2, y + h / 2, w * 1.1, lit, 70)
    else:
        c1, c2 = _SKY[m]
        vgrad(cv, x, y, x + w, y + h, E(c1), E(c2))
        if m in ("night", "dark"):
            cv.save(); cv.clipRect(skia.Rect(x, y, x + w, y + h))
            moon(cv, x + w * .7, y + h * .3, w * .12)
            cv.restore()
    if bars:
        line(cv, x + w / 2, y, x + w / 2, y + h, T(frame), 6)
        line(cv, x, y + h / 2, x + w, y + h / 2, T(frame), 6)
    if curtain:
        for sx in (x - 10, x + w - 40):
            poly(cv, [(sx, y - 14), (sx + 56, y - 14), (sx + 46, y + h + 30), (sx + 6, y + h + 30)],
                 T(curtain), 3)


def tree(cv, x, y, h, col="#14301f", trunk="#2b1d14", bare=False, rng=None):
    rng = rng or random.Random(int(x))
    w = h * 0.07
    poly(cv, [(x - w, y), (x + w, y), (x + w * .6, y - h * .55), (x - w * .6, y - h * .55)],
         T(trunk), 3)
    if bare:
        def br(bx, by, ang, ln, d):
            if d == 0 or ln < 8:
                return
            ex, ey = bx + math.cos(ang) * ln, by - math.sin(ang) * ln
            line(cv, bx, by, ex, ey, T(trunk), max(2, d * 3))
            br(ex, ey, ang + rng.uniform(.3, .7), ln * .72, d - 1)
            br(ex, ey, ang - rng.uniform(.3, .7), ln * .72, d - 1)
        br(x, y - h * .5, math.pi / 2, h * .26, 5)
        return
    for dx, dy, r in ((0, -.72, .26), (-.2, -.6, .2), (.2, -.62, .21), (0, -.88, .2), (-.14, -.8, .17)):
        cv.drawCircle(x + dx * h, y + dy * h, r * h, _p(T(col, rng.uniform(.8, 1.2))))


def ceiling_light(cv, x, y, w=90, col="#fff6d8", a=130, cone_h=500, on=True):
    rect(cv, x - w / 2, y, x + w / 2, y + 16, T("#d8d8d8"), 3, 6)
    if on:
        rect(cv, x - w / 2 + 6, y + 12, x + w / 2 - 6, y + 20, E(col))
        glow(cv, x, y + 20, w * 1.7, col, a)
        cone(cv, x, y + 20, w / 2, w * 1.7, y + cone_h, col, a * .5)


def person_shadow_floor(cv, x, y, w):
    shadow(cv, x, y, w, a=70)


# ------------------------------------------------------------------ sets
def s_road(cv, rng):
    sky(cv, 0, 900); stars(cv, rng, 80, 0, 600); moon(cv, 800, 260, 70)
    clouds(cv, rng, 4, 150, 520, 90)
    for i in range(7):  # far hills
        x = i * 200 - 60
        poly(cv, [(x, 900), (x + 100, 770 - rng.uniform(0, 60)), (x + 260, 900)], T("#0c1a26"))
    ground(cv, 880, "#1e3b24", "#0d1d12", H)
    for x in (80, 180, 960, 1010, 880, 150):  # roadside trees
        tree(cv, x, 905, rng.uniform(260, 380), bare=(x in (150, 960)), rng=rng)
    # road trapezoid
    vp = (540, 880)
    poly(cv, [(500, 880), (580, 880), (1500, H), (-420, H)], T("#3a3d44"))
    poly(cv, [(500, 880), (515, 880), (-100, H), (-420, H)], T("#5b5f66"))
    poly(cv, [(565, 880), (580, 880), (1500, H), (1100, H)], T("#5b5f66"))
    for i in range(9):  # centre dashes
        f0, f1 = (i / 9) ** 2.1, ((i + .55) / 9) ** 2.1
        y0, y1 = 880 + f0 * (H - 880), 880 + f1 * (H - 880)
        w0, w1 = 2 + f0 * 22, 2 + f1 * 22
        poly(cv, [(540 - w0, y0), (540 + w0, y0), (540 + w1, y1), (540 - w1, y1)], E("#e8dfa8", 220))
    # signpost + lamp
    rect(cv, 880, 640, 892, 1010, T("#4b4b52"), 3)
    poly(cv, [(820, 650), (990, 650), (1010, 700), (820, 700)], T("#2e6b4a"), 4)
    text(cv, "GAON 7 KM", 905, 688, 30, E("#e8f0e0", 230))
    rect(cv, 150, 520, 160, 1060, T("#303036"), 3)
    line(cv, 155, 524, 235, 520, T("#303036"), 8)
    glow(cv, 235, 535, 260, "#ffd28a", 190); cv.drawCircle(235, 535, 14, _p(E("#fff3c8")))
    cone(cv, 235, 540, 20, 190, 1080, "#ffdf9a", 70)
    shadow(cv, 540, 1250, 420, a=40)


def s_forest(cv, rng):
    sky(cv, 0, 900); stars(cv, rng, 50, 0, 400); moon(cv, 760, 230, 60)
    ground(cv, 860, "#17301c", "#08140b")
    for layer, (n, hh, col, y) in enumerate(((9, 520, "#0e2216", 900), (7, 700, "#0a1a12", 980))):
        for i in range(n):
            x = (i + .5) * W / n + rng.uniform(-40, 40)
            tree(cv, x, y, hh * rng.uniform(.8, 1.1), col, "#1a1210", bare=rng.random() < .35, rng=rng)
        # fog band between layers
        vgrad(cv, 0, y - 120, W, y + 90, skia.Color(160, 190, 210, 0 if _ST["mode"] == "day" else 0),
              skia.Color(150, 180, 210, 55 if _ST["mode"] != "day" else 70))
    # moon rays
    for x0 in (560, 680, 790):
        cone(cv, x0, 0, 10, 120, 1250, "#aac4ff", 30)
    # winding path
    poly(cv, [(500, 900), (600, 900), (860, H), (180, H)], T("#3b3023"))
    poly(cv, [(520, 900), (580, 900), (640, 1100), (440, 1100)], T("#2c2318", .9))
    for x, y, h in ((60, 1300, 640), (1020, 1330, 700)):  # big foreground trunks
        tree(cv, x, y, h, "#06130c", "#150e0a", bare=True, rng=rng)
        poly(cv, [(x - 50, y), (x + 50, y), (x + 36, y - 800), (x - 36, y - 800)], T("#110b08"), 4)
    for i in range(12):  # roots/grass tufts
        gx = rng.uniform(0, W); gy = rng.uniform(1100, 1500)
        for k in range(5):
            line(cv, gx + k * 5, gy, gx + k * 7 - 10, gy - rng.uniform(25, 55), T("#1e4a26"), 3)
    shadow(cv, 540, 1250, 460, a=50)


def s_haveli(cv, rng):
    sky(cv, 0, 1000); stars(cv, rng, 60, 0, 380); moon(cv, 880, 210, 62)
    clouds(cv, rng, 3, 120, 400, 70)
    # side trees
    tree(cv, 30, 1250, 520, bare=True, rng=rng); tree(cv, 1055, 1250, 600, bare=True, rng=rng)
    # main block
    rect(cv, 90, 560, 990, 1250, T("#b8946a"), 5)
    for x in range(90, 990, 56):  # plaster stripes
        line(cv, x, 570, x, 1240, skia.Color(0, 0, 0, 22), 2)
    # chhatris / domes
    for cx, w in ((220, 120), (540, 170), (860, 120)):
        rect(cv, cx - w / 2, 470, cx + w / 2, 560, T("#c9a577"), 4)
        oval(cv, cx, 470, w / 2, 90, T("#e6dcc4"), 4)
        poly(cv, [(cx - 6, 385), (cx + 6, 385), (cx, 340)], T("#caa84a"), 3)
        for k in (-1, 0, 1):
            rect(cv, cx + k * w * .3 - 12, 490, cx + k * w * .3 + 12, 560, T("#2a1a10"), 3, 10)
    # balcony with jharokha
    rect(cv, 400, 720, 680, 760, T("#d2b384"), 4)
    for x in range(410, 680, 28):
        rect(cv, x, 700, x + 12, 720, T("#a88a5c"), 2)
    rect(cv, 440, 560, 640, 720, T("#8a5b3a"), 4, 30)
    # arched windows (lit)
    for row_y in (610, 940):
        for x in (150, 280, 760, 890):
            rect(cv, x - 40, row_y, x + 40, row_y + 150, T("#3a2418"), 4, 34)
            vgrad(cv, x - 28, row_y + 12, x + 28, row_y + 140,
                  E("#ffcf6a") if (x + row_y) % 3 else E("#1a1020"), E("#c47a28") if (x + row_y) % 3 else E("#0a0a14"))
            line(cv, x, row_y + 12, x, row_y + 140, T("#3a2418"), 4)
            glow(cv, x, row_y + 80, 110, "#ffc76a", 60)
    # grand arched door
    rect(cv, 410, 920, 670, 1250, T("#4a2c1c"), 5, 4)
    oval(cv, 540, 940, 130, 80, T("#4a2c1c"), 5)
    rect(cv, 420, 940, 660, 1250, T("#5a3722"), 4)
    line(cv, 540, 880, 540, 1250, T("#2a170c"), 6)
    for y in range(960, 1240, 60):
        for x in (480, 600):
            cv.drawCircle(x, y, 7, _p(E("#d9ac3c")))
    for x in (500, 580):
        cv.drawCircle(x, 1110, 15, _p(E("#e1b84a"))); cv.drawCircle(x, 1110, 15, _p(T(OUT), 3))
    # pillars + steps
    for x in (360, 720):
        rect(cv, x - 22, 880, x + 22, 1250, T("#d8c6a0"), 4)
        rect(cv, x - 32, 870, x + 32, 890, T("#c0aa80"), 3)
    for i in range(4):
        rect(cv, 330 - i * 30, 1250 + i * 0, 750 + i * 30, 1250, T("#8d8576", 1 - .05 * i))
    ground(cv, 1250, "#43382c", "#18120d")
    for i in range(4):
        rect(cv, 340 - i * 36, 1250 + i * 34, 740 + i * 36, 1284 + i * 34, T("#8d8576", 1 - .08 * i), 3)
    for lx in (330, 750):  # lanterns
        glow(cv, lx, 900, 120, "#ffb454", 110); cv.drawCircle(lx, 900, 12, _p(E("#ffe7b0")))
    shadow(cv, 540, 1250, 520, a=60)


def s_oldroom(cv, rng):
    rect(cv, 0, 0, W, FLOOR, T("#6b5a4a"))
    for x in range(0, W, 120):  # peeling wallpaper stripes
        rect(cv, x, 0, x + 60, FLOOR, T("#74624f"))
    for _ in range(10):  # damp stains
        glow(cv, rng.uniform(0, W), rng.uniform(100, 1100), rng.uniform(70, 160), "#1a1008", 70, False)
    vgrad(cv, 0, 0, W, 260, skia.Color(0, 0, 0, 120), skia.Color(0, 0, 0, 0))
    # cracks
    p = skia.Path(); p.moveTo(180, 0)
    x, y = 180, 0
    for _ in range(9):
        x += rng.uniform(-40, 40); y += rng.uniform(60, 90); p.lineTo(x, y)
    cv.drawPath(p, _p(T("#1b130e"), 4))
    # big window with moonbeam
    window(cv, 620, 260, 280, 400, "#3a2a1c", curtain="#5a2a30")
    poly(cv, [(620, 260), (900, 260), (1000, 1250), (300, 1250)], skia.Color(170, 195, 255, 26 if _ST["mode"] != "day" else 12))
    # floor
    persp_floor(cv, FLOOR, "#4a3626", "#1c130c", vp=(540, 800), cols=10)
    rect(cv, 0, 1230, W, 1262, T("#2a1d14"), 3)
    # shelf with books and old trunk
    rect(cv, 60, 480, 400, 500, T("#3c281a"), 4)
    for i in range(9):
        bh = rng.uniform(70, 120); bx = 76 + i * 34
        rect(cv, bx, 480 - bh, bx + 28, 480, T(rng.choice(("#6a2a2a", "#2a4a6a", "#4a5a2a", "#5a4a2a"))), 3)
    rect(cv, 70, 1110, 380, 1250, T("#4a2f1b"), 5)
    rect(cv, 70, 1110, 380, 1160, T("#5e3c24"), 4)
    for x in (130, 320):
        rect(cv, x - 8, 1110, x + 8, 1250, T("#c4a050"), 2)
    rect(cv, 210, 1160, 240, 1190, E("#d3ae55"), 3)
    # cobwebs in corners
    for (cx, cy, sx) in ((0, 0, 1), (W, 0, -1)):
        for k in range(6):
            a = k * (math.pi / 2) / 5
            cv.drawLine(cx, cy, cx + sx * math.cos(a) * 260, cy + math.sin(a) * 260, _p(skia.Color(235, 235, 235, 90), 2))
        for r in (60, 120, 190, 250):
            pa = skia.Path()
            for k in range(6):
                a = k * (math.pi / 2) / 5
                pt = (cx + sx * math.cos(a) * r, cy + math.sin(a) * r * 1.0)
                (pa.moveTo if k == 0 else pa.quadTo if False else pa.lineTo)(*pt)
            cv.drawPath(pa, _p(skia.Color(235, 235, 235, 70), 2))
    # hanging bulb wire (bulb is front)
    line(cv, 330, 0, 330, 380, T("#111"), 3)
    shadow(cv, 540, 1250, 500, a=50)


def s_corridor(cv, rng):
    vp = (540, 700)
    rect(cv, 0, 0, W, H, T("#1d2a2c"))
    poly(cv, [(0, 0), (390, 440), (390, 960), (0, H)], T("#2e4a4a"))  # left wall
    poly(cv, [(W, 0), (690, 440), (690, 960), (W, H)], T("#2a4444"))
    poly(cv, [(0, 0), (W, 0), (690, 440), (390, 440)], T("#4a5656"))  # ceiling
    persp_floor(cv, 960, "#3d4040", "#15191a", vp=vp, cols=8, rows=6)
    poly(cv, [(0, H), (390, 960), (690, 960), (W, H)], T("#444848"))
    poly(cv, [(300, H), (430, 960), (650, 960), (780, H)], T("#6a2430", 1))  # runner carpet
    rect(cv, 390, 440, 690, 960, T("#0a1213"))
    # far door with light
    rect(cv, 470, 560, 610, 960, T("#3b2a20"), 4)
    glow(cv, 540, 760, 260, "#d8f0e0", 90)
    rect(cv, 478, 566, 602, 960, E("#bcd8c8", 80))
    # doors on walls (perspective)
    for i, (xa, xb, ta, ba) in enumerate(((20, 150, 140, 1250), (170, 290, 250, 1090), (300, 380, 480, 990))):
        poly(cv, [(xa, ta), (xb, ta + (xb - xa) * 0.35 + 40), (xb, ba - (xb - xa) * 0.15), (xa, ba)], T("#5b3a24"), 4)
        poly(cv, [(W - xa, ta), (W - xb, ta + (xb - xa) * 0.35 + 40), (W - xb, ba - (xb - xa) * 0.15), (W - xa, ba)], T("#5b3a24"), 4)
    # ceiling lights
    for y, s in ((120, 1.0), (300, .72), (430, .45)):
        w = 220 * s
        poly(cv, [(540 - w / 2, y), (540 + w / 2, y), (540 + w / 2 - 10, y + 22 * s), (540 - w / 2 + 10, y + 22 * s)], E("#f4fff0"))
        glow(cv, 540, y + 14, w * 1.1, "#e8ffe0", 90)
    # wall number plates
    for x, y in ((90, 520), (950, 520)):
        rect(cv, x - 22, y - 16, x + 22, y + 16, E("#d8c27a"), 2)
    shadow(cv, 540, 1250, 300, a=30)


def s_desk(cv, rng):
    rect(cv, 0, 0, W, FLOOR, T("#5e4b3c"))
    for y in range(0, FLOOR, 90):
        line(cv, 0, y, W, y, skia.Color(0, 0, 0, 25), 2)
    # window
    window(cv, 80, 260, 260, 360, "#33231a", curtain="#3a1f2a")
    # bookshelf
    rect(cv, 680, 230, 1040, 900, T("#3d2818"), 5)
    for k in range(4):
        y = 230 + k * 170
        rect(cv, 680, y + 150, 1040, y + 170, T("#2b1b10"), 3)
        x = 695
        while x < 1020:
            bw = rng.uniform(22, 40); bh = rng.uniform(90, 142)
            rect(cv, x, y + 150 - bh, x + bw, y + 150, T(rng.choice(("#7a2e2e", "#2f4f7a", "#4f6a2e", "#6a5a2e", "#4a2e6a"))), 3)
            x += bw + 3
    # wall clock
    cv.drawCircle(480, 330, 56, _p(E("#e9e0c8"))); cv.drawCircle(480, 330, 56, _p(T(OUT), 5))
    line(cv, 480, 330, 480, 290, E("#222"), 5); line(cv, 480, 330, 508, 342, E("#222"), 5)
    # floor + big desk (back-of-room)
    ground(cv, FLOOR, "#3e2c1e", "#17100a")
    rect(cv, 90, 930, 1000, 990, T("#7a5230"), 5)
    rect(cv, 110, 990, 170, 1250, T("#5a3a20"), 4); rect(cv, 920, 990, 980, 1250, T("#5a3a20"), 4)
    rect(cv, 170, 990, 920, 1070, T("#684324"), 4)
    rect(cv, 220, 1090, 520, 1250, T("#5a3a20"), 4)
    # items on desk: books, pen stand, papers, lamp
    rect(cv, 230, 890, 380, 930, T("#8a2e2e"), 3); rect(cv, 245, 860, 390, 890, T("#2e4a8a"), 3)
    poly(cv, [(560, 930), (760, 930), (780, 905), (580, 905)], E("#e8e2cc"), 3)
    rect(cv, 820, 880, 880, 930, T("#2a2a30"), 3)
    for k, c in enumerate(("#d33", "#33d", "#3a3")):
        line(cv, 835 + k * 12, 880, 830 + k * 14, 840, E(c), 4)
    # lamp
    rect(cv, 470, 915, 560, 930, T("#222"), 3)
    line(cv, 515, 915, 470, 800, T("#333"), 7); line(cv, 470, 800, 560, 760, T("#333"), 7)
    poly(cv, [(540, 735), (610, 770), (570, 800), (510, 765)], T("#1e5a3a"), 3)
    glow(cv, 560, 800, 300, "#ffd98a", 150); cone(cv, 565, 795, 30, 230, 960, "#ffe7a8", 90)
    shadow(cv, 540, 1250, 520, a=60)


def s_station(cv, rng):
    sky(cv, 0, 800); stars(cv, rng, 70, 0, 400); moon(cv, 180, 240, 52)
    # far skyline / signal
    for i in range(8):
        h = rng.uniform(60, 180); x = i * 140
        rect(cv, x, 800 - h, x + 120, 800, T("#0f1624"))
    ground(cv, 800, "#272a30", "#101216")
    # tracks in perspective
    for off in (-1, 1):
        poly(cv, [(540 + off * 30, 800), (540 + off * 36, 800), (540 + off * 560, H), (540 + off * 440, H)], T("#6a6e76"))
    poly(cv, [(540 - 36, 800), (540 + 36, 800), (540 + 440, H), (540 - 440, H)], T("#2c2723"), 0)
    for j in range(1, 14):
        f = (j / 14) ** 2; y = 800 + f * (H - 800); w = 36 + f * 440
        rect(cv, 540 - w - 20 * f, y, 540 + w + 20 * f, y + 6 + 10 * f, T("#3a2d22"))
    for off in (-1, 1):
        poly(cv, [(540 + off * 30, 800), (540 + off * 34, 800), (540 + off * 520, H), (540 + off * 470, H)], T("#9aa0aa"))
    # platform in front
    poly(cv, [(0, 1050), (W, 1050), (W, H), (0, H)], T("#6e6a62"))
    rect(cv, 0, 1050, W, 1090, T("#c9b23a"), 3)
    for x in range(0, W, 60):
        rect(cv, x, 1056, x + 30, 1084, T("#1a1a1a"))
    ground(cv, 1090, "#58554e", "#2d2b27")
    # roof + pillars
    rect(cv, 0, 80, W, 190, T("#3a2e2a"), 4)
    poly(cv, [(0, 190), (W, 190), (W, 250), (0, 250)], T("#53433a"), 4)
    for x in (70, 540, 1010):
        rect(cv, x - 22, 250, x + 22, 1250, T("#4b4640"), 4)
        rect(cv, x - 32, 1210, x + 32, 1250, T("#3a3632"), 3)
    # name board
    rect(cv, 300, 270, 780, 370, E("#e6c12e"), 5)
    text(cv, "BHOOTPUR JN", 540, 342, 64, E("#1a1308"))
    rect(cv, 520, 190, 526, 270, T("#222")); rect(cv, 554, 190, 560, 270, T("#222"))
    # clock
    cv.drawCircle(540, 470, 52, _p(E("#efe6cc"))); cv.drawCircle(540, 470, 52, _p(T(OUT), 5))
    line(cv, 540, 470, 540, 432, E("#111"), 5); line(cv, 540, 470, 520, 490, E("#111"), 5)
    # lamps and bench
    for x in (300, 780):
        line(cv, x, 190, x, 250, T("#222"), 3)
        poly(cv, [(x - 40, 290), (x + 40, 290), (x + 26, 262), (x - 26, 262)], T("#2a2a2a"), 3)
        glow(cv, x, 305, 190, "#ffe8a0", 150); cone(cv, x, 292, 28, 150, 700, "#fff0b8", 70)
    rect(cv, 130, 1150, 400, 1170, T("#6a4a2a"), 4); rect(cv, 130, 1110, 400, 1130, T("#6a4a2a"), 4)
    for x in (150, 380):
        rect(cv, x - 6, 1170, x + 6, 1250, T("#222"), 3)
    shadow(cv, 540, 1250, 480, a=50)


def s_bedroom(cv, rng):
    rect(cv, 0, 0, W, FLOOR, T("#6d5a73"))
    for x in range(0, W, 140):
        rect(cv, x, 0, x + 70, FLOOR, T("#745f7a"))
    ground(cv, FLOOR, "#4a3626", "#1f160e"); rect(cv, 0, 1235, W, 1262, T("#e5ddd0"), 3)
    window(cv, 90, 250, 250, 420, "#d8cdb8", curtain="#7a3a4a")
    poly(cv, [(90, 250), (340, 250), (520, 1250), (-150, 1250)], skia.Color(170, 195, 255, 24 if _ST["mode"] != "day" else 10))
    # bed (side view, big)
    rect(cv, 440, 1010, 1040, 1180, T("#5a3a22"), 5)
    rect(cv, 960, 760, 1040, 1250, T("#4a2e1a"), 5, 6)
    rect(cv, 420, 1150, 460, 1250, T("#3a2414"), 4); rect(cv, 1000, 1180, 1040, 1250, T("#3a2414"), 4)
    rect(cv, 450, 960, 960, 1060, T("#c8bfd8"), 5, 30)
    rect(cv, 450, 1020, 960, 1100, T("#7a3d5a"), 5, 18)
    rect(cv, 770, 920, 940, 990, T("#efe9f2"), 4, 28)
    for x in range(480, 950, 80):
        line(cv, x, 1030, x + 20, 1095, skia.Color(255, 255, 255, 40), 3)
    # bedside table + lamp
    rect(cv, 350, 1070, 430, 1250, T("#4a2e1a"), 4); rect(cv, 340, 1058, 440, 1078, T("#5e3c24"), 4)
    poly(cv, [(360, 1000), (420, 1000), (434, 1056), (346, 1056)], E("#f1c56a"), 3)
    glow(cv, 390, 1030, 280, "#ffc872", 150); cone(cv, 390, 1056, 50, 240, 1250, "#ffd890", 50)
    # wardrobe, poster
    rect(cv, 40, 640, 330, 1250, T("#4d3322"), 5); line(cv, 185, 650, 185, 1245, T(OUT), 4)
    cv.drawCircle(170, 950, 7, _p(E("#d7b04a"))); cv.drawCircle(200, 950, 7, _p(E("#d7b04a")))
    rect(cv, 650, 340, 860, 580, T("#d8c8a8"), 5); rect(cv, 668, 358, 842, 562, T("#6a4a8a"), 0)
    oval(cv, 755, 470, 50, 70, T("#e8c8a0"), 3)
    shadow(cv, 540, 1250, 520, a=60)


def s_kitchen(cv, rng):
    rect(cv, 0, 0, W, FLOOR, T("#8aa3a0"))
    for y in range(0, 900, 70):  # tiles
        for x in range(0, W, 70):
            rect(cv, x + 2, y + 2, x + 68, y + 68, T("#9ab5b0" if (x + y) // 70 % 2 else "#8aa3a0"))
    ground(cv, FLOOR, "#5b5048", "#241e1a")
    window(cv, 120, 200, 220, 280, "#4b3a2c", bars=True)
    # shelf with steel utensils
    rect(cv, 420, 360, 1040, 380, T("#4b3a2c"), 4)
    for i in range(7):
        x = 450 + i * 85
        poly(cv, [(x, 290), (x + 66, 290), (x + 58, 360), (x + 8, 360)], T("#c7ccd2", 1 - .04 * (i % 3)), 3)
        rect(cv, x - 4, 282, x + 70, 292, T("#aab0b8"), 2)
    rect(cv, 420, 560, 1040, 580, T("#4b3a2c"), 4)
    for i in range(5):
        x = 460 + i * 110
        rect(cv, x, 480, x + 70, 560, T(("#b84a2a", "#d8a830", "#4a7a3a", "#a83a5a", "#3a6aa8")[i]), 3, 8)
        rect(cv, x - 2, 470, x + 72, 486, T("#ddd"), 3)
    # hanging pans
    line(cv, 80, 600, 440, 600, T("#555"), 4)
    for x in (130, 250, 370):
        cv.drawCircle(x, 680, 52, _p(T("#7a6a60"))); cv.drawCircle(x, 680, 52, _p(T(OUT), 4))
        line(cv, x, 628, x, 600, T("#555"), 4)
    # counter + stove
    rect(cv, 40, 960, 1040, 1010, T("#bfb8a8"), 5)
    rect(cv, 40, 1010, 1040, 1250, T("#6a4a34"), 5)
    for x in (360, 700):
        line(cv, x, 1020, x, 1245, T(OUT), 3)
    rect(cv, 560, 900, 900, 960, T("#2a2a2f"), 4)
    for x in (630, 830):
        cv.drawCircle(x, 930, 20, _p(T("#555"), 4))
    # cylinder
    rect(cv, 920, 1010, 1010, 1220, T("#c24a30"), 4, 22); rect(cv, 950, 985, 980, 1012, T("#888"), 3)
    # pot on stove + clay matka
    poly(cv, [(600, 900), (860, 900), (845, 820), (615, 820)], T("#aab0b8"), 4)
    poly(cv, [(110, 960), (250, 960), (270, 870), (90, 870)], T("#b86a3a"), 4)
    glow(cv, 740, 600, 520, "#ffe0a8", 40)
    shadow(cv, 540, 1250, 520, a=60)


def s_rooftop(cv, rng):
    sky(cv, 0, 1000); stars(cv, rng, 110, 0, 600); moon(cv, 820, 260, 78)
    clouds(cv, rng, 5, 200, 700, 100)
    # city skyline with lit windows
    for layer, (col, base, hmin, hmax) in enumerate((("#0f1a2c", 1020, 200, 460), ("#0a1220", 1060, 120, 330))):
        x = -20
        while x < W:
            w = rng.uniform(70, 140); h = rng.uniform(hmin, hmax)
            rect(cv, x, base - h, x + w, base, T(col))
            for wy in range(int(base - h + 20), int(base - 20), 34):
                for wx in range(int(x + 12), int(x + w - 16), 26):
                    if rng.random() < .28:
                        rect(cv, wx, wy, wx + 12, wy + 18, E(rng.choice(("#ffd27a", "#ffe8b0", "#9ad0ff")), 220 if _ST["mode"] != "day" else 90))
            x += w + rng.uniform(0, 12)
    # roof floor and parapet
    ground(cv, 1000, "#5a5a60", "#2a2a30")
    persp_floor(cv, 1000, "#6a6a70", "#2c2c32", vp=(540, 900), cols=10, rows=7)
    rect(cv, 0, 940, W, 1010, T("#8a8a90"), 5)
    for x in range(0, W, 120):
        line(cv, x, 940, x, 1010, skia.Color(0, 0, 0, 50), 2)
    rect(cv, 0, 930, W, 950, T("#a0a0a6"), 4)
    # water tank
    rect(cv, 80, 780, 270, 930, T("#2a4a6a"), 5, 14)
    for y in (820, 870):
        line(cv, 80, y, 270, y, skia.Color(0, 0, 0, 80), 3)
    for x in (100, 250):
        rect(cv, x - 5, 930, x + 5, 960, T("#333"))
    # TV antenna
    line(cv, 900, 930, 900, 640, T("#333"), 5)
    for k in range(5):
        y = 650 + k * 40
        line(cv, 860, y, 940, y, T("#333"), 4)
    line(cv, 860, 650, 940, 650 + 160, T("#333"), 0)
    # clothesline poles
    rect(cv, 640, 800, 654, 960, T("#444"), 3)
    rect(cv, 1020, 800, 1034, 960, T("#444"), 3)
    line(cv, 647, 810, 1027, 830, T("#ccc"), 3)
    # door shed
    rect(cv, 300, 760, 470, 960, T("#7a7a80"), 5)
    rect(cv, 340, 820, 430, 960, T("#4a3a2a"), 4)
    shadow(cv, 540, 1250, 520, a=40)


def s_well(cv, rng):
    sky(cv, 0, 950); stars(cv, rng, 90, 0, 500); moon(cv, 220, 230, 75)
    clouds(cv, rng, 3, 150, 450, 80)
    ground(cv, 940, "#2c3a1e", "#0d150a")
    # big banyan tree behind
    tree(cv, 800, 1000, 700, "#0f2616", "#1e140e", rng=rng)
    for dx in (-120, -40, 30, 100):
        line(cv, 800 + dx, 480, 800 + dx - 6, 1000, T("#2a1c12"), 5)
    tree(cv, 120, 980, 420, bare=True, rng=rng)
    # path to the well
    poly(cv, [(500, 960), (580, 960), (900, H), (160, H)], T("#4a3f2e"))
    # well (big round, perspective ellipse)
    cx, cy = 540, 1140
    oval(cv, cx, cy + 80, 300, 70, T("#5a5650"), 4)
    rect(cv, cx - 300, cy - 100, cx + 300, cy + 80, T("#6f6a62"), 0)
    for r in range(3):
        for k in range(8):
            x = cx - 300 + k * 75 + (r % 2) * 37
            rect(cv, x + 2, cy - 100 + r * 60 + 2, x + 71, cy - 100 + r * 60 + 58, T("#6f6a62", .9 + (k % 3) * .06), 2)
    cv.drawLine(cx - 300, cy - 100, cx - 300, cy + 80, _p(T(OUT), 4)); cv.drawLine(cx + 300, cy - 100, cx + 300, cy + 80, _p(T(OUT), 4))
    oval(cv, cx, cy - 100, 300, 70, T("#7a756c"), 4)
    oval(cv, cx, cy - 98, 250, 52, E("#02040a"))
    oval(cv, cx, cy - 90, 200, 36, E("#0a1830") if _ST["mode"] != "day" else E("#1a3a58"))
    glow(cv, cx, cy - 92, 120, "#7aa0ff", 60)
    # pulley frame and rope
    for x in (cx - 270, cx + 270):
        rect(cv, x - 14, 700, x + 14, cy - 90, T("#4a3020"), 4)
    rect(cv, cx - 290, 690, cx + 290, 722, T("#5a3a24"), 4)
    cv.drawCircle(cx, 770, 36, _p(T("#3a2a20"))); cv.drawCircle(cx, 770, 36, _p(T(OUT), 4))
    line(cv, cx, 722, cx, 770, T("#222"), 4)
    line(cv, cx - 20, 806, cx - 20, cy - 80, T("#c8a868"), 5)
    shadow(cv, 540, 1250, 520, a=40)


def s_lift(cv, rng):
    vgrad(cv, 0, 0, W, FLOOR, T("#9a9ea4"), T("#6d7177"))
    for x in range(0, W, 180):  # brushed steel panels
        line(cv, x, 0, x, FLOOR, skia.Color(0, 0, 0, 55), 3)
        rect(cv, x + 6, 0, x + 40, FLOOR, skia.Color(255, 255, 255, 14))
    # rails
    rect(cv, 0, 820, W, 850, T("#d6c18a"), 4); rect(cv, 0, 850, W, 862, skia.Color(0, 0, 0, 50))
    # doors
    rect(cv, 250, 330, 830, 1250, T("#7a7f86"), 5)
    line(cv, 540, 330, 540, 1250, T(OUT), 6)
    hgrad(cv, 250, 330, 540, 1250, skia.Color(255, 255, 255, 30), skia.Color(0, 0, 0, 20))
    hgrad(cv, 540, 330, 830, 1250, skia.Color(0, 0, 0, 20), skia.Color(255, 255, 255, 30))
    rect(cv, 250, 330, 830, 350, T("#4a4e54"), 3)
    # floor indicator
    rect(cv, 440, 220, 640, 300, E("#150808"), 5, 10)
    text(cv, "13", 540, 285, 64, E("#ff3b2a"))
    glow(cv, 540, 262, 160, "#ff3b2a", 60)
    poly(cv, [(480, 268), (500, 268), (490, 250)], E("#ff3b2a"))
    # control panel
    rect(cv, 880, 560, 1010, 1060, T("#2a2d32"), 5, 12)
    for i in range(7):
        y = 600 + i * 55
        cv.drawCircle(945, y, 17, _p(E("#e8e0d0" if i != 3 else "#ffb040")))
        cv.drawCircle(945, y, 17, _p(T(OUT), 3))
    rect(cv, 905, 1010, 985, 1040, E("#aa2020"), 3)
    # ceiling & light
    rect(cv, 0, 0, W, 140, T("#cfcdc4"), 0)
    vgrad(cv, 0, 100, W, 330, skia.Color(0, 0, 0, 90), skia.Color(0, 0, 0, 0))
    rect(cv, 220, 60, 860, 110, E("#fff4d4"), 4, 12)
    glow(cv, 540, 120, 520, "#fff0cc", 150); cone(cv, 540, 110, 330, 520, 1250, "#fff0cc", 40)
    # floor
    ground(cv, FLOOR, "#4a4a50", "#1a1a1e")
    for x in range(0, W, 120):
        line(cv, x, FLOOR, x * 1.6 - 340, H, skia.Color(0, 0, 0, 60), 3)
    # mirror on left wall
    rect(cv, 40, 420, 210, 800, T("#9ac0d0", 1), 5)
    poly(cv, [(60, 440), (130, 440), (60, 560)], skia.Color(255, 255, 255, 60))
    shadow(cv, 540, 1250, 380, a=50)


def s_shop(cv, rng):
    rect(cv, 0, 0, W, FLOOR, T("#8a6a48"))
    for y in range(0, FLOOR, 110):
        line(cv, 0, y, W, y, skia.Color(0, 0, 0, 30), 3)
    ground(cv, FLOOR, "#5a4630", "#201710")
    # awning
    for i in range(10):
        x = i * 108
        poly(cv, [(x, 0), (x + 108, 0), (x + 108 + 8, 140), (x + 8, 140)], T("#c93a2a" if i % 2 else "#f0e4cc"), 3)
    rect(cv, 0, 140, W, 160, T("#4a2e1a"), 4)
    # signboard
    rect(cv, 220, 190, 860, 300, E("#0f3a24") if _ST["mode"] != "day" else T("#0f5a34"), 6, 12)
    text(cv, "SHARMA KIRANA", 540, 268, 62, E("#ffe9a8"))
    # shelves with jars/boxes
    for k in range(3):
        y = 380 + k * 190
        rect(cv, 60, y + 150, 1020, y + 172, T("#4a2e1a"), 4)
        x = 80
        while x < 980:
            kind = rng.random(); bw = rng.uniform(46, 84); bh = rng.uniform(76, 140)
            col = rng.choice(("#d6a02a", "#a8302a", "#2a6aa8", "#3a8a4a", "#8a4aa8", "#e0d0a8"))
            if kind < .45:
                rect(cv, x, y + 150 - bh, x + bw, y + 150, T(col), 3, 10)
                rect(cv, x - 2, y + 150 - bh - 12, x + bw + 2, y + 150 - bh + 2, T("#ddd"), 3)
                rect(cv, x + 8, y + 150 - bh * .6, x + bw - 8, y + 150 - bh * .3, E("#f4ecd0", 200), 0)
            else:
                rect(cv, x, y + 150 - bh, x + bw, y + 150, T(col), 3)
                rect(cv, x + 6, y + 150 - bh * .7, x + bw - 6, y + 150 - bh * .35, E("#fff4d0", 190))
            x += bw + 8
    # counter
    rect(cv, 0, 1010, W, 1060, T("#7a5230"), 5)
    rect(cv, 0, 1060, W, 1250, T("#5a3a20"), 5)
    for x in range(0, W, 200):
        line(cv, x, 1070, x, 1245, skia.Color(0, 0, 0, 60), 3)
    # weighing scale + jar on counter
    rect(cv, 760, 960, 800, 1010, T("#444"), 3); poly(cv, [(700, 960), (860, 960), (840, 940), (720, 940)], T("#aaa"), 3)
    rect(cv, 880, 930, 960, 1010, T("#d6a02a"), 4, 10)
    # hanging chips packets
    for x in range(120, 980, 66):
        line(cv, x, 160, x, 200 + (x % 3) * 12, T("#222"), 2)
        rect(cv, x - 22, 200 + (x % 3) * 12, x + 22, 270 + (x % 3) * 12, T(rng.choice(("#d33", "#e90", "#39d", "#3a4"))), 3)
    # hanging bulb is front. static light halo
    glow(cv, 540, 360, 560, "#ffd890", 70)
    shadow(cv, 540, 1250, 520, a=60)


def s_hospital(cv, rng):
    vgrad(cv, 0, 0, W, FLOOR, T("#bfd8d2"), T("#8fb0aa"))
    rect(cv, 0, 760, W, 790, T("#3f8a78"), 3)  # green stripe
    rect(cv, 0, 790, W, 810, T("#d8e8e0"), 0)
    ground(cv, FLOOR, "#bcc4c0", "#707874")
    persp_floor(cv, FLOOR, "#bcc4c0", "#606866", vp=(540, 600), cols=10, rows=5, la=50)
    rect(cv, 0, 1232, W, 1262, T("#eef4f0"), 3)
    # doors with windows
    for x in (60, 600):
        rect(cv, x, 350, x + 250, 1230, T("#d8e6e0"), 5)
        rect(cv, x + 70, 450, x + 180, 640, E("#2a4a55") if _ST["mode"] != "day" else T("#3a6a78"), 4)
        rect(cv, x + 20, 1000, x + 230, 1120, T("#b4c4be"), 3)
        rect(cv, x + 60, 280, x + 190, 340, E("#2a7a5a"), 3, 6)
        text(cv, "WARD 4" if x < 500 else "ICU", x + 125, 322, 34, E("#f0fff4"))
    # red cross sign
    rect(cv, 400, 380, 520, 500, E("#f4f4f0"), 5, 10)
    rect(cv, 445, 395, 475, 485, E("#d02a2a")); rect(cv, 415, 425, 505, 455, E("#d02a2a"))
    # IV stand
    line(cv, 930, 560, 930, 1250, T("#999"), 6)
    line(cv, 900, 580, 960, 580, T("#999"), 6)
    rect(cv, 905, 600, 955, 700, E("#e4f2f8", 200), 3, 10)
    line(cv, 930, 700, 930, 900, E("#cde", 160), 2)
    # gurney (side view)
    rect(cv, 380, 1070, 790, 1130, T("#d8dedc"), 4, 8)
    rect(cv, 380, 1040, 790, 1075, T("#e9eee8"), 3, 14)
    for x in (410, 760):
        line(cv, x, 1130, x, 1230, T("#777"), 6); cv.drawCircle(x, 1236, 16, _p(T("#222")))
    # ceiling lights
    for x in (260, 540, 820):
        ceiling_light(cv, x, 0, 200, "#f2fff8", 100, 360)
    shadow(cv, 540, 1250, 520, a=40)


def s_village_lane(cv, rng):
    sky(cv, 0, 800); stars(cv, rng, 80, 0, 450); moon(cv, 900, 190, 56)
    clouds(cv, rng, 3, 130, 380, 70)
    ground(cv, 790, "#2a2c1a", "#12130b")
    tree(cv, 980, 960, 560, "#12301a", rng=rng); tree(cv, 120, 960, 420, "#12301a", rng=rng)
    # mud houses either side with thatch
    def house(x, w, side):
        rect(cv, x, 700, x + w, 1120, T("#8a6a4a"), 5)
        for k in range(5):
            line(cv, x + 8, 730 + k * 80, x + w - 8, 740 + k * 80, skia.Color(60, 35, 20, 50), 3)
        poly(cv, [(x - 30, 710), (x + w + 30, 710), (x + w - 30, 590), (x + 30, 590)], T("#b08a3e"), 5)
        for k in range(12):
            line(cv, x - 24 + k * (w + 48) / 12, 710, x + 30 + k * (w - 60) / 12, 590, skia.Color(70, 45, 15, 80), 3)
        rect(cv, x + w * .32, 880, x + w * .68, 1120, T("#4a2e1a"), 4)
        rect(cv, x + w * .1, 780, x + w * .28, 850, E("#ffbf5a") if (x // 7) % 2 else T("#1a1a1a"), 4)
        if (x // 7) % 2:
            glow(cv, x + w * .19, 815, 150, "#ffb64a", 100)
    house(40, 330, -1); house(730, 330, 1)
    house(380, 330, 0) if False else None
    # lane perspective
    poly(cv, [(430, 800), (650, 800), (1250, H), (-170, H)], T("#4f4130"))
    poly(cv, [(480, 800), (600, 800), (800, H), (300, H)], T("#6a5a42", .8))
    # distant houses
    for x, w in ((380, 90), (610, 110)):
        rect(cv, x, 730, x + w, 800, T("#6e5236"), 3)
        poly(cv, [(x - 10, 735), (x + w + 10, 735), (x + w - 10, 690), (x + 10, 690)], T("#8a6a2e"), 3)
    # lantern on pole + charpai + hand pump
    rect(cv, 835, 640, 846, 1130, T("#3a2a1e"), 3)
    glow(cv, 790, 690, 300, "#ffbe5a", 180); rect(cv, 775, 665, 805, 715, E("#ffd27a"), 3, 6)
    line(cv, 838, 650, 790, 662, T("#3a2a1e"), 5)
    cone(cv, 790, 715, 14, 190, 1200, "#ffc870", 60)
    rect(cv, 120, 1140, 360, 1160, T("#6a4a2a"), 4)
    for x in (130, 345):
        rect(cv, x, 1160, x + 12, 1230, T("#4a2e1a"), 3)
    for x in range(135, 355, 22):
        line(cv, x, 1140, x, 1160, E("#a07a40"), 3)
    rect(cv, 440, 1050, 466, 1230, T("#333"), 3); line(cv, 440, 1060, 380, 1090, T("#333"), 7)
    shadow(cv, 540, 1250, 500, a=50)


def s_bus_inside(cv, rng):
    rect(cv, 0, 0, W, H, T("#32343a"))
    # ceiling & side walls in perspective
    vp = (540, 640)
    poly(cv, [(0, 0), (W, 0), (700, 520), (380, 520)], T("#6d6a64"))
    poly(cv, [(0, 0), (380, 520), (380, 980), (0, 1250)], T("#4a4540"))
    poly(cv, [(W, 0), (700, 520), (700, 980), (W, 1250)], T("#4a4540"))
    # windows with night outside
    for side in (-1, 1):
        for i in range(3):
            f0 = i / 3; f1 = (i + .7) / 3
            def X(f, y):  # interpolate along wall
                xo = 0 if side < 0 else W; xi = 380 if side < 0 else 700
                return xo + (xi - xo) * f
            def Y(f, hi):
                return (180 + (240 - 180) * f) if hi else (700 + (760 - 700) * f)
            ya, yb = (200 + 200 * f0 * 0.9), (880 - 130 * f0)
            p0, p1 = f0 ** 1.0, f1 ** 1.0
            xa, xb = X(p0, 0), X(p1, 0)
            ta0, ba0 = 180 + 240 * p0, 780 - 110 * p0 + 220 * (1 - p0) * 0
            ta1, ba1 = 180 + 240 * p1, 780 - 110 * p1
            ba0, ba1 = 900 - 330 * p0, 900 - 330 * p1
            ta0, ta1 = 220 + 150 * p0, 220 + 150 * p1
            poly(cv, [(xa, ta0), (xb, ta1), (xb, ba1), (xa, ba0)], E(_SKY[_ST["mode"]][1]), 4)
            poly(cv, [(xa, ta0), (xb, ta1), (xb, ba1), (xa, ba0)], T("#222"), 6)
    # aisle floor
    persp_floor(cv, 980, "#3a3328", "#161310", vp=vp, cols=6, rows=7, x0=-300, x1=1380)
    poly(cv, [(380, 980), (700, 980), (W, H), (0, H)], T("#2a2824"))
    for k in range(8):
        f = (k / 8) ** 1.6; y = 980 + f * (H - 980)
        line(cv, 380 - f * 380, y, 700 + f * 380, y, skia.Color(0, 0, 0, 60), 3)
    # seat rows each side (perspective)
    for i in range(4):
        f = i / 4; s = 0.35 + f * 0.9
        y = 560 + f * 640
        for side in (-1, 1):
            cx = 540 + side * (160 + f * 360)
            w = 150 * s; h = 210 * s
            rect(cv, cx - w / 2, y - h, cx + w / 2, y, T("#7a2a30" if i % 2 else "#2a4a7a"), 4, 14 * s)
            rect(cv, cx - w / 2 - 6 * s, y - h * .35, cx + w / 2 + 6 * s, y + 24 * s, T("#8a3a40" if i % 2 else "#3a5a8a"), 4, 12 * s)
    # driver cab: windshield + wheel
    rect(cv, 400, 330, 680, 520, E(_SKY[_ST["mode"]][1]), 5)
    poly(cv, [(400, 520), (680, 520), (680, 380), (400, 380)], skia.Color(0, 0, 0, 0))
    cv.drawCircle(540, 560, 70, _p(T("#1a1a1e"), 14)); line(cv, 470, 560, 610, 560, T("#1a1a1e"), 8)
    # overhead rails
    line(cv, 380, 520, 0, 90, T("#c8c8cc"), 6); line(cv, 700, 520, W, 90, T("#c8c8cc"), 6)
    for k in range(5):
        f = k / 5; y = 100 + f * 400
        x = 40 + f * 330
        line(cv, x, y, x, y + 110 - f * 40, T("#c8c8cc"), 3)
        line(cv, W - x, y, W - x, y + 110 - f * 40, T("#c8c8cc"), 3)
    ceiling_light(cv, 540, 20, 260, "#fff0c8", 110, 450)
    shadow(cv, 540, 1250, 420, a=40)


def s_car_inside(cv, rng):
    rect(cv, 0, 0, W, H, T("#14161a"))
    # windshield view
    cv.save(); cv.clipRect(skia.Rect(60, 300, 1020, 860))
    sky(cv, 300, 640); stars(cv, rng, 30, 300, 600)
    ground(cv, 640, "#1c3220", "#0c160e", 860)
    poly(cv, [(520, 640), (560, 640), (1500, 860), (-420, 860)], T("#3b3e46"))
    for i in range(6):
        f0, f1 = (i / 6) ** 2, ((i + .5) / 6) ** 2
        y0, y1 = 640 + f0 * 220, 640 + f1 * 220
        poly(cv, [(538 - 1 - 8 * f0, y0), (542 + 8 * f0, y0), (542 + 8 * f1, y1), (538 - 8 * f1, y1)], E("#e8dfa8", 210))
    for x in (130, 960, 220, 880):
        tree(cv, x, 650, rng.uniform(180, 260), rng=rng)
    cv.restore()
    # pillars and roof
    poly(cv, [(0, 0), (W, 0), (W, 300), (1020, 300), (60, 300), (0, 360)], T("#2a2c32"))
    poly(cv, [(0, 200), (80, 300), (60, 860), (0, 1000)], T("#1c1e24"))
    poly(cv, [(W, 200), (1000, 300), (1020, 860), (W, 1000)], T("#1c1e24"))
    rect(cv, 60, 300, 1020, 860, 0, 0)
    cv.drawRect(skia.Rect(60, 300, 1020, 860), _p(T("#0a0a0e"), 10))
    # rear-view mirror
    rect(cv, 440, 250, 640, 320, T("#20242a"), 4, 14); rect(cv, 452, 260, 628, 310, T("#6a8aa0"), 0, 8)
    # dashboard
    poly(cv, [(0, 860), (W, 860), (W, 1100), (0, 1100)], T("#1b1b20"), 4)
    vgrad(cv, 0, 850, W, 900, skia.Color(255, 255, 255, 25), skia.Color(0, 0, 0, 0))
    for cx in (330, 750):  # dials
        cv.drawCircle(cx, 960, 90, _p(E("#0a0f14"))); cv.drawCircle(cx, 960, 90, _p(T("#777"), 6))
        glow(cv, cx, 960, 110, "#46e6ff", 60)
        for k in range(9):
            a = math.pi * (1.1 + k * .1)
            cv.drawLine(cx + math.cos(a) * 66, 960 + math.sin(a) * 66, cx + math.cos(a) * 80, 960 + math.sin(a) * 80, _p(E("#9fefff"), 3))
        line(cv, cx, 960, cx - 40, 920, E("#ff4a3a"), 5)
    cv.drawCircle(540, 960, 50, _p(E("#0a0f14"))); cv.drawCircle(540, 960, 50, _p(T("#777"), 4))
    text(cv, "FUEL", 540, 975, 24, E("#ffb040"))
    # steering wheel (partial, left)
    cv.drawCircle(330, 1230, 200, _p(T("#0c0c10"), 36)); cv.drawCircle(330, 1230, 70, _p(T("#0c0c10")))
    # headrests / seat backs (rear seat view foreground sides)
    rect(cv, 0, 1100, W, FLOOR, T("#17171c"))
    ground(cv, FLOOR, "#18181d", "#08080b")
    glow(cv, 540, 900, 520, "#46e6ff", 28)
    shadow(cv, 540, 1250, 520, a=60)


def s_highway(cv, rng):
    sky(cv, 0, 760); stars(cv, rng, 90, 0, 450); moon(cv, 150, 220, 55)
    clouds(cv, rng, 3, 100, 420, 80)
    ground(cv, 750, "#16231a", "#0a120c")
    # far city glow
    glow(cv, 540, 760, 560, "#ffb060", 70)
    for i in range(10):
        h = rng.uniform(40, 150); x = i * 112
        rect(cv, x, 760 - h, x + 80, 760, T("#0e1424"))
    # road
    poly(cv, [(480, 760), (600, 760), (1700, H), (-620, H)], T("#32353b"))
    for off in (-1, 1):  # lane lines, shoulder lines
        poly(cv, [(540 + off * 55, 760), (540 + off * 57, 760), (540 + off * 1000, H), (540 + off * 980, H)], E("#e8e8e0", 200))
    for lane in (-.45, .45):
        for i in range(10):
            f0, f1 = (i / 10) ** 2.1, ((i + .5) / 10) ** 2.1
            y0, y1 = 760 + f0 * (H - 760), 760 + f1 * (H - 760)
            x0 = 540 + lane * (6 + f0 * 1960 * .5) * 1; x1 = 540 + lane * (6 + f1 * 1960 * .5)
            poly(cv, [(x0 - 2 - 10 * f0, y0), (x0 + 2 + 10 * f0, y0), (x1 + 2 + 10 * f1, y1), (x1 - 2 - 10 * f1, y1)], E("#f0f0e0", 200))
    # median guardrail + lamps
    for i in range(9):
        f = (i / 9) ** 1.8; y = 760 + f * (H - 760); s = 0.12 + f * 1.4
        for side in (-1, 1):
            x = 540 + side * (130 + f * 1400)
            rect(cv, x - 3 * s, y - 330 * s, x + 3 * s, y, T("#333"), 0)
            line(cv, x, y - 330 * s, x - side * 60 * s, y - 340 * s, T("#333"), max(2, 6 * s))
            glow(cv, x - side * 60 * s, y - 336 * s, 80 * s + 20, "#ffd890", 180)
            cone(cv, x - side * 60 * s, y - 330 * s, 6 * s, 90 * s, y, "#ffe2a0", 50)
    # overhead gantry sign
    rect(cv, 40, 330, 52, 800, T("#444"), 3); rect(cv, 1030, 330, 1042, 800, T("#444"), 3)
    rect(cv, 40, 330, 1042, 350, T("#555"), 3)
    rect(cv, 300, 160, 780, 330, T("#1c6a3a"), 6, 8)
    text(cv, "DELHI 214", 540, 245, 60, E("#f4f8f0")); text(cv, "-> NH 48", 540, 305, 44, E("#f4f8f0"))
    cone(cv, 540, 345, 200, 260, 470, "#e8ffe8", 30)
    shadow(cv, 540, 1250, 400, a=30)


def s_office(cv, rng):
    vgrad(cv, 0, 0, W, FLOOR, T("#c8c9c4"), T("#a2a39e"))
    ground(cv, FLOOR, "#4a4e55", "#1e2024")
    # window wall with city
    rect(cv, 60, 250, 1020, 760, T("#2a2e34"), 5)
    c1, c2 = _SKY[_ST["mode"]]
    vgrad(cv, 76, 266, 1004, 744, E(c1), E(c2))
    x = 76
    while x < 1000:
        w = rng.uniform(50, 110); h = rng.uniform(100, 360)
        rect(cv, x, 744 - h, min(x + w, 1004), 744, T("#101828"))
        for wy in range(int(744 - h + 12), 738, 28):
            for wx in range(int(x + 8), int(min(x + w, 1004) - 10), 22):
                if rng.random() < .3:
                    rect(cv, wx, wy, wx + 10, wy + 14, E("#ffe2a0", 210 if _ST["mode"] != "day" else 70))
        x += w + 4
    for x in range(76, 1010, 232):
        rect(cv, x - 5, 250, x + 5, 760, T("#3a3e44"))
    # wall clock
    cv.drawCircle(540, 170, 56, _p(E("#f0eee4"))); cv.drawCircle(540, 170, 56, _p(T(OUT), 5))
    line(cv, 540, 170, 540, 128, E("#111"), 5); line(cv, 540, 170, 570, 182, E("#111"), 5)
    # cubicle partitions + desks with monitors
    for x0, col in ((30, "#6a7a8a"), (560, "#6a7a8a")):
        rect(cv, x0, 820, x0 + 490, 1180, T(col), 5)
        rect(cv, x0 + 20, 1040, x0 + 470, 1070, T("#a8825a"), 4)
        rect(cv, x0 + 40, 1070, x0 + 80, 1250, T("#6a4a30"), 3); rect(cv, x0 + 410, 1070, x0 + 450, 1250, T("#6a4a30"), 3)
        mx = x0 + 160
        rect(cv, mx, 900, mx + 170, 1020, E("#0c1a24"), 5, 6)
        rect(cv, mx + 8, 908, mx + 162, 1012, E("#2a6aa0" if _ST["mode"] != "day" else "#6aa0d0"))
        for k in range(4):
            rect(cv, mx + 18, 920 + k * 20, mx + 18 + 60 + k * 14, 928 + k * 20, E("#dff0ff", 200))
        glow(cv, mx + 85, 960, 200, "#6ab0ff", 60)
        rect(cv, mx + 75, 1020, mx + 95, 1040, T("#333"), 2)
        rect(cv, x0 + 360, 990, x0 + 440, 1040, T("#e8e0c8"), 3)  # papers/files
        rect(cv, x0 + 40, 990, x0 + 90, 1040, T("#caa040"), 3, 6)  # cup
    # ceiling lights
    for x in (200, 540, 880):
        ceiling_light(cv, x, 0, 210, "#f4f8ff", 110, 380)
    # plant
    rect(cv, 460, 1130, 520, 1250, T("#7a4a30"), 4, 8)
    for a in (-.6, -.2, .2, .6):
        poly(cv, [(490, 1130), (490 + a * 120 - 18, 1010), (490 + a * 120 + 18, 1010)], T("#2a6a3a"), 3)
    shadow(cv, 540, 1250, 520, a=45)


def s_cctv_room(cv, rng):
    rect(cv, 0, 0, W, H, T("#10141a"))
    ground(cv, FLOOR, "#1c2026", "#08090c")
    # monitor wall 3x3
    rect(cv, 40, 190, 1040, 960, T("#0c0e12"), 5)
    for r in range(3):
        for c in range(3):
            x = 70 + c * 322; y = 220 + r * 245
            rect(cv, x, y, x + 300, y + 225, T("#050608"), 4)
            vgrad(cv, x + 8, y + 8, x + 292, y + 217, E("#1d3a30" if (r + c) % 2 else "#16303a"), E("#08140f"))
            # tiny scenes: corridor/door silhouettes
            line(cv, x + 150, y + 8, x + 150, y + 217, E("#0a1a14"), 3)
            poly(cv, [(x + 8, y + 217), (x + 120, y + 120), (x + 180, y + 120), (x + 292, y + 217)], E("#10261e", 200))
            rect(cv, x + 120, y + 80, x + 180, y + 120, E("#060e0b"), 0)
            text(cv, f"CAM {r * 3 + c + 1:02d}", x + 52, y + 36, 22, E("#7ff0c0", 230), False)
            glow(cv, x + 150, y + 112, 190, "#46e0a0", 35)
    # desk console
    rect(cv, 20, 1010, 1060, 1070, T("#2a2e36"), 5)
    rect(cv, 20, 1070, 1060, 1250, T("#1c2026"), 5)
    for x in range(80, 1000, 60):
        rect(cv, x, 1025, x + 44, 1050, T("#3a3f48"), 2, 4)
    for x in (120, 330, 560, 760):
        cv.drawCircle(x, 1115, 12, _p(E("#33dd77" if x % 3 else "#ff4040")))
    glow(cv, 540, 600, 700, "#46e0a0", 55)
    # chair back
    rect(cv, 800, 1080, 940, 1250, T("#16181c"), 4, 22)
    shadow(cv, 540, 1250, 520, a=60)


def s_classroom(cv, rng):
    rect(cv, 0, 0, W, FLOOR, T("#c8c0a0"))
    rect(cv, 0, 760, W, FLOOR, T("#8a9a7a"))
    rect(cv, 0, 750, W, 774, T("#6a4a2a"), 3)
    ground(cv, FLOOR, "#6a4a2e", "#241810")
    persp_floor(cv, FLOOR, "#6a4a2e", "#22160d", vp=(540, 780), cols=10, rows=6, la=55)
    # blackboard
    rect(cv, 130, 240, 950, 700, T("#4a3020"), 7)
    rect(cv, 150, 260, 930, 680, T("#1c3a2c"), 3)
    vgrad(cv, 150, 260, 930, 680, skia.Color(255, 255, 255, 14), skia.Color(0, 0, 0, 0))
    text(cv, "2 + 2 = ?", 330, 350, 56, E("#e8f0e0", 190))
    text(cv, "A  B  C", 700, 430, 52, E("#e8f0e0", 160))
    line(cv, 200, 520, 500, 520, E("#e8f0e0", 150), 4)
    line(cv, 200, 580, 420, 580, E("#e8f0e0", 120), 4)
    rect(cv, 150, 680, 930, 700, T("#3a2418"), 3)
    for x, c in ((300, "#eee"), (340, "#f6c")):
        rect(cv, x, 668, x + 30, 680, E(c), 2)
    # wall chart / clock / window
    rect(cv, 20, 330, 110, 520, T("#e8d8a8"), 4)
    cv.drawCircle(960, 180, 44, _p(E("#f0eee4"))); cv.drawCircle(960, 180, 44, _p(T(OUT), 4))
    line(cv, 960, 180, 960, 148, E("#111"), 4); line(cv, 960, 180, 982, 190, E("#111"), 4)
    window(cv, 40, 140, 160, 130, "#6a4a2a", bars=True)
    # rows of benches in perspective
    for i in range(3):
        f = i / 3; s = .55 + f * .6
        y = 880 + f * 360; w = 480 * s
        for cx in (270, 810):
            rect(cv, cx - w / 2, y - 110 * s, cx + w / 2, y - 80 * s, T("#8a5a30"), 4)
            rect(cv, cx - w / 2 + 12, y - 80 * s, cx - w / 2 + 28, y + 20 * s, T("#3a2418"), 3)
            rect(cv, cx + w / 2 - 28, y - 80 * s, cx + w / 2 - 12, y + 20 * s, T("#3a2418"), 3)
            rect(cv, cx - w / 2, y - 20 * s, cx + w / 2, y + 4 * s, T("#7a4a28"), 4)
    # teacher table
    rect(cv, 760, 1020, 1030, 1050, T("#7a4a28"), 4); rect(cv, 780, 1050, 1010, 1250, T("#5a3a1e"), 4)
    for x in (260, 540, 820):
        ceiling_light(cv, x, 0, 150, "#fff4d8", 70, 300)
    shadow(cv, 540, 1250, 520, a=40)


def s_riverbank(cv, rng):
    sky(cv, 0, 760); stars(cv, rng, 120, 0, 600); moon(cv, 700, 280, 82)
    clouds(cv, rng, 4, 180, 560, 90)
    # far bank trees
    for i in range(12):
        x = i * 95; tree(cv, x, 790, rng.uniform(150, 300), "#0b1c14", rng=rng)
    ground(cv, 780, "#101c18", "#0a1210", 800)
    # river
    vgrad(cv, 0, 790, W, 1130, E("#13284a" if _ST["mode"] != "day" else "#4a8ac0"), E("#050c1c" if _ST["mode"] != "day" else "#2a6a98"))
    # moon reflection streaks
    for k in range(12):
        y = 800 + k * 28; w = 130 - k * 6 + rng.uniform(-14, 14)
        cv.drawRoundRect(skia.Rect(700 - w / 2, y, 700 + w / 2, y + 8), 4, 4, _p(skia.Color(240, 240, 220, 120 - k * 6 if _ST["mode"] != "day" else 25)))
    # ghat steps (bottom)
    for i in range(6):
        y = 1130 + i * 52; ins = i * 22
        rect(cv, -20 + 0 * ins, y, W + 20, y + 54, T("#6c665c", 1 - i * .06), 4)
        line(cv, 0, y + 2, W, y + 2, skia.Color(255, 255, 255, 18), 3)
    ground(cv, 1440, "#4c4840", "#1d1b17")
    # boat
    poly(cv, [(240, 960), (560, 960), (500, 1020), (300, 1020)], T("#4a2e1a"), 5)
    line(cv, 400, 960, 400, 800, T("#333"), 5)
    poly(cv, [(405, 810), (500, 940), (405, 940)], T("#d8ccb0"), 3)
    # reeds
    for i in range(24):
        x = rng.choice((rng.uniform(0, 160), rng.uniform(900, 1080))); y = 1130
        for k in range(3):
            line(cv, x + k * 8, y, x + k * 8 + rng.uniform(-14, 14), y - rng.uniform(120, 260), T("#1d3a22"), 4)
    # diya + pillar on ghat
    rect(cv, 900, 1000, 940, 1250, T("#6c665c"), 4); rect(cv, 890, 990, 950, 1012, T("#7a746a"), 4)
    shadow(cv, 540, 1250, 520, a=40)


def s_lobby(cv, rng):
    vgrad(cv, 0, 0, W, FLOOR, T("#d8cdb4"), T("#b0a58c"))
    for x in range(0, W, 180):
        line(cv, x, 0, x, FLOOR, skia.Color(0, 0, 0, 22), 3)
    # marble floor, perspective
    persp_floor(cv, FLOOR - 40, "#cfc8bc", "#7a756c", vp=(540, 800), cols=8, rows=7, la=50)
    rect(cv, 0, 1210, W, 1250, T("#3a2e24"), 3)
    # lift doors
    rect(cv, 560, 380, 980, 1210, T("#585d64"), 6)
    line(cv, 770, 380, 770, 1210, T(OUT), 5)
    hgrad(cv, 560, 380, 770, 1210, skia.Color(255, 255, 255, 25), skia.Color(0, 0, 0, 20))
    rect(cv, 700, 290, 840, 360, E("#150808"), 4, 8); text(cv, "G", 770, 345, 52, E("#ff4a30"))
    glow(cv, 770, 325, 120, "#ff4a30", 50)
    rect(cv, 1000, 780, 1030, 860, T("#222"), 3, 6); cv.drawCircle(1015, 805, 7, _p(E("#ffb040"))); cv.drawCircle(1015, 835, 7, _p(E("#fff")))
    # mailboxes
    rect(cv, 40, 480, 370, 880, T("#8a8e94"), 5)
    for r in range(4):
        for c in range(4):
            rect(cv, 52 + c * 78, 494 + r * 94, 52 + c * 78 + 68, 494 + r * 94 + 84, T("#a4a8ae"), 3, 4)
            rect(cv, 80 + c * 78, 520 + r * 94, 96 + c * 78, 524 + r * 94, E("#222"))
    # reception desk
    rect(cv, 30, 960, 440, 1250, T("#4a2e1c"), 5); rect(cv, 20, 930, 450, 970, T("#6a4426"), 5)
    rect(cv, 90, 860, 200, 930, T("#2a2e34"), 4, 4)
    text(cv, "SECURITY", 235, 1030, 38, E("#e6c870"))
    # notice board
    rect(cv, 400, 420, 520, 560, T("#a07a4a"), 5); rect(cv, 414, 436, 466, 480, E("#f0ecd8"), 2); rect(cv, 474, 446, 508, 520, E("#f0d8d8"), 2)
    # plant
    rect(cv, 485, 1110, 545, 1250, T("#7a4a30"), 4, 8)
    for a in (-.7, -.3, .1, .5, .8):
        poly(cv, [(515, 1115), (515 + a * 100 - 20, 960), (515 + a * 100 + 20, 960)], T("#2a6a3a"), 3)
    # lights
    for x in (240, 640, 940):
        ceiling_light(cv, x, 0, 180, "#fff2cc", 100, 520)
    shadow(cv, 540, 1250, 520, a=50)


def s_stairs(cv, rng):
    rect(cv, 0, 0, W, H, T("#4a4640"))
    # left & right walls with grungy bands
    poly(cv, [(0, 0), (330, 260), (330, 900), (0, 1250)], T("#5a554c"))
    poly(cv, [(W, 0), (750, 260), (750, 900), (W, 1250)], T("#524e45"))
    rect(cv, 330, 260, 750, 900, T("#2a2724"))
    # steps ascending toward the back (perspective)
    for i in range(9, -1, -1):
        f = i / 10
        y0 = 900 + (H - 900) * f ** 1.5
        x0 = 330 - 330 * f ** 1.5 * 1.0; x1 = 750 + 330 * f ** 1.5
        yn = 900 + (H - 900) * ((i + 1) / 10) ** 1.5
        xn0 = 330 - 330 * ((i + 1) / 10) ** 1.5; xn1 = 750 + 330 * ((i + 1) / 10) ** 1.5
        poly(cv, [(x0, y0), (x1, y0), (xn1, yn), (xn0, yn)], T("#8a8478", .75 + .25 * f), 3)
        poly(cv, [(x0, y0), (x1, y0), (x1, y0 - 18 * (1 + f)), (x0, y0 - 18 * (1 + f))], T("#5a554c", .8), 3)
    # landing & window at the top
    rect(cv, 400, 420, 680, 760, T("#2a2724"), 4)
    window(cv, 440, 450, 200, 280, "#3a3228", bars=True)
    # handrail on right, diagonal
    line(cv, 760, 300, 1060, 1180, T("#2a1a10"), 14)
    for k in range(8):
        f = k / 7; x = 770 + f * 280; y = 330 + f * 840
        line(cv, x, y, x, y + 160 + 40 * f, T("#2a1a10"), 5)
    line(cv, 320, 300, 20, 1180, T("#2a1a10"), 12)
    # bare bulb on ceiling
    ceiling_light(cv, 540, 0, 160, "#ffe4a0", 120, 700)
    line(cv, 540, 0, 540, 40, T("#111"), 3)
    # graffiti / paan stains / pipe
    line(cv, 1000, 0, 1000, 300, T("#555"), 14)
    for _ in range(6):
        glow(cv, rng.uniform(40, 1040), rng.uniform(400, 1100), rng.uniform(30, 70), "#2a1a10", 60, False)
    shadow(cv, 540, 1250, 360, a=50)


def s_courtyard(cv, rng):
    sky(cv, 0, 600); stars(cv, rng, 110, 0, 400); moon(cv, 540, 200, 70)
    clouds(cv, rng, 3, 100, 380, 70)
    # surrounding building tiers
    rect(cv, 0, 360, W, 1000, T("#b09068"), 5)
    rect(cv, 0, 340, W, 380, T("#d2b384"), 4)
    for x in range(0, W, 54):
        rect(cv, x + 8, 320, x + 38, 340, T("#a88a5c"), 2)
    # arches on upper and lower floors
    for row_y, h in ((420, 190), (700, 300)):
        for i in range(6):
            x = 30 + i * 170
            rect(cv, x, row_y, x + 120, row_y + h, T("#2e1c12"), 4, 50)
            if row_y == 420:
                rect(cv, x + 18, row_y + 30, x + 102, row_y + h - 6, E("#ffc86a") if i % 2 == 0 else T("#14100c"), 0, 34)
                if i % 2 == 0:
                    glow(cv, x + 60, row_y + 100, 100, "#ffc86a", 70)
            else:
                cv.drawRect(skia.Rect(x + 10, row_y + 60, x + 110, row_y + h), _p(T("#120c08")))
        for i in range(7):
            x = 15 + i * 170
            rect(cv, x - 10, row_y - 6, x + 12, row_y + h + 6, T("#d8c8a0"), 3)
    ground(cv, 1000, "#6a6256", "#2a2620")
    persp_floor(cv, 1000, "#7a7266", "#2a2620", vp=(540, 700), cols=12, rows=7, la=50)
    # tulsi chabutra
    rect(cv, 420, 1000, 660, 1150, T("#b8b0a0"), 5); rect(cv, 400, 1140, 680, 1180, T("#9a9284"), 5)
    rect(cv, 500, 930, 580, 1000, T("#caa05a"), 4)
    for a in (-.5, -.2, .1, .35, .55):
        poly(cv, [(540, 940), (540 + a * 110 - 14, 840 - abs(a) * 40), (540 + a * 110 + 14, 840 - abs(a) * 40)], T("#2a7a3a"), 3)
    # diyas on the ground
    for x in (180, 300, 780, 900):
        poly(cv, [(x - 22, 1190), (x + 22, 1190), (x + 14, 1210), (x - 14, 1210)], T("#a0603a"), 3)
        glow(cv, x, 1182, 80, "#ffb04a", 120)
    # rangoli
    cv.drawOval(skia.Rect(240, 1230, 840, 1330), _p(skia.Color(230, 90, 100, 28)))
    shadow(cv, 540, 1250, 520, a=40)


_SETS = {
    "road": s_road, "forest": s_forest, "haveli": s_haveli, "oldroom": s_oldroom,
    "corridor": s_corridor, "desk": s_desk, "station": s_station, "bedroom": s_bedroom,
    "kitchen": s_kitchen, "rooftop": s_rooftop, "well": s_well, "lift": s_lift,
    "shop": s_shop, "hospital": s_hospital, "village_lane": s_village_lane,
    "bus_inside": s_bus_inside, "car_inside": s_car_inside, "highway": s_highway,
    "office": s_office, "cctv_room": s_cctv_room, "classroom": s_classroom,
    "riverbank": s_riverbank, "lobby": s_lobby, "stairs": s_stairs, "courtyard": s_courtyard,
}
SET_NAMES = list(_SETS)
_ALIAS = {"bus": "bus_inside", "car": "car_inside", "village": "village_lane", "lane": "village_lane",
          "room": "oldroom", "mansion": "haveli", "hall": "corridor", "river": "riverbank",
          "terrace": "rooftop", "cctv": "cctv_room", "school": "classroom", "apartment": "lobby",
          "study": "desk", "street": "road", "train": "station", "staircase": "stairs"}


def _resolve(name):
    n = (name or "").lower().strip()
    n = _ALIAS.get(n, n)
    return n if n in _SETS else "oldroom"


def _mode(light):
    return light if light in MODES else "night"


# ---------------------------------------------------------------- public
def draw_back(canvas, name, light, seed):
    try:
        _ST["mode"] = _mode(light)
        n = _resolve(name)
        rng = random.Random((sum(map(ord, n)) * 977 & 0xffff) ^ int(seed or 0) ^ 0x5eed)
        canvas.save()
        canvas.clipRect(skia.Rect(0, 0, W, H))
        canvas.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(8, 8, 14)))
        _SETS[n](canvas, rng)
        grade(canvas)
        canvas.restore()
    except Exception:
        try:
            canvas.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(10, 10, 18)))
        except Exception:
            pass


# ------------------------------ moving ambience (cheap, no blur)
def _sw(t, f, ph=0.0):
    return math.sin(t * f * 2 * math.pi + ph)


def _fl(t, seed):
    """Occasional light flicker factor 0.35..1."""
    v = math.sin(t * 7.3 + seed) * math.sin(t * 13.1 + seed * 2)
    return 0.4 if v > 0.82 else 1.0


def _blink(t, period, on=0.5):
    return (t % period) < on


def f_road(cv, t, seed, rng):
    # passing headlights far away
    ph = (t % 11.0) / 11.0
    if ph < .6:
        f = ph / .6; x = 540 + (f * 2 - 1) * 20 * (1 - f); y = 880 + f ** 2.2 * 300
        r = 18 + f * 140
        glow(cv, x - r * .5, y, r * 1.2, "#fff2c0", 200); glow(cv, x + r * .5, y, r * 1.2, "#fff2c0", 200)
    for k in range(4):  # fireflies
        x = 120 + k * 260 + 40 * _sw(t, .13, k); y = 1020 + 60 * _sw(t, .17, k * 2)
        glow(cv, x, y, 18, "#d8ff7a", 150 * (0.5 + .5 * _sw(t, .4, k)))


def f_forest(cv, t, seed, rng):
    for i in range(5):  # swaying foreground leaves
        x = 80 + i * 230; sw = 18 * _sw(t, .25, i)
        p = skia.Path(); p.moveTo(x, -10)
        p.quadTo(x + sw + 60, 90, x + sw * 1.8, 190 + (i % 2) * 60)
        p.quadTo(x + sw - 30, 100, x, -10)
        cv.drawPath(p, _p(T("#07160d", .9)))
    for k in range(6):  # drifting mist
        x = (t * 18 + k * 190) % (W + 400) - 200
        glow(cv, x, 1180 + (k % 3) * 50, 190, "#9ab4c8", 22)


def f_haveli(cv, t, seed, rng):
    for x, y in ((150, 680), (280, 680), (760, 1010), (890, 1010)):
        glow(cv, x, y + 40, 80 + 10 * _sw(t, 3, x), "#ffc76a", 36 * _fl(t, x))
    for k in range(3):  # bats
        x = (t * 90 + k * 400) % (W + 200) - 100; y = 160 + k * 60 + 30 * _sw(t, .5, k)
        fl = abs(_sw(t, 3, k)) * 14
        cv.drawPath(_bat(x, y, fl), _p(skia.Color(5, 5, 10, 230)))
    glow(cv, 330, 900, 100 + 8 * _sw(t, 4), "#ffb454", 60 * _fl(t, 3))
    glow(cv, 750, 900, 100 + 8 * _sw(t, 4, 1), "#ffb454", 60 * _fl(t, 5))


def _bat(x, y, fl):
    p = skia.Path(); p.moveTo(x, y)
    p.quadTo(x - 18, y - 14 - fl, x - 34, y - fl * .4); p.quadTo(x - 20, y + 2, x, y + 8)
    p.quadTo(x + 20, y + 2, x + 34, y - fl * .4); p.quadTo(x + 18, y - 14 - fl, x, y)
    return p


def f_oldroom(cv, t, seed, rng):
    a = 0.14 * _sw(t, .35)
    x = 330 + math.sin(a) * 400; y = 400 + 400 * (math.cos(a) - 1) * 0 + (1 - math.cos(a)) * 400
    line(cv, 330, 0, x, y, E("#101010"), 3)
    cv.drawCircle(x, y + 16, 14, _p(E("#fff0b8")))
    fl = _fl(t, 2.0)
    glow(cv, x, y + 16, 240, "#ffd98a", 150 * fl); cone(cv, x, y + 24, 20, 260, y + 560, "#ffe0a0", 50 * fl)
    for k in range(9):  # dust motes
        px = 650 + 40 * k + 20 * _sw(t, .12, k); py = (t * 14 + k * 140) % 900 + 250
        cv.drawCircle(px, py, 2.2, _p(skia.Color(230, 235, 255, 120)))


def f_corridor(cv, t, seed, rng):
    f = _fl(t, 1.7)
    glow(cv, 540, 140, 260, "#e8ffe0", 60 * f); glow(cv, 540, 600, 160, "#e8ffe0", 40 * f)
    if f < 1:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(0, 0, 10, 80)))
    glow(cv, 540, 780, 200 + 20 * _sw(t, .3), "#d8f0e0", 40)


def f_desk(cv, t, seed, rng):
    f = _fl(t, 4.1)
    glow(cv, 560, 800, 280, "#ffd98a", 60 * f)
    if f < 1:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(0, 0, 10, 70)))
    for k in range(6):
        px = 560 + 90 * _sw(t, .1, k) + k * 14; py = (t * 12 + k * 100) % 400 + 750
        cv.drawCircle(px, py, 2, _p(skia.Color(255, 240, 200, 120)))


def f_station(cv, t, seed, rng):
    ph = (t % 14.0) / 14.0
    if ph < .5:  # approaching train headlight
        f = ph / .5; r = 20 + f ** 2 * 260
        glow(cv, 540, 800 + f * 40, r * 1.5, "#fff6d0", 210)
        cv.drawCircle(540, 800 + f * 40, r * .18, _p(E("#ffffff")))
    for k in range(3):  # steam
        x = 760 + 40 * _sw(t, .2, k); y = 1000 - ((t * 30 + k * 130) % 380)
        glow(cv, x, y, 60 + k * 10, "#cfd6de", 24)
    if _blink(t, 1.6, .8):
        cv.drawCircle(990, 760, 9, _p(E("#ff3a2a"))); glow(cv, 990, 760, 60, "#ff3a2a", 120)
    glow(cv, 300, 305, 190, "#ffe8a0", 25 * _fl(t, 9))


def f_bedroom(cv, t, seed, rng):
    sw = 14 * _sw(t, .2)
    p = skia.Path(); p.moveTo(80, 220)
    p.quadTo(80 + sw, 440, 90 + sw * 1.4, 700); p.lineTo(150 + sw * 1.4, 700); p.quadTo(130 + sw, 440, 140, 220)
    cv.drawPath(p, _p(T("#7a3a4a", 1, 235)))
    glow(cv, 390, 1030, 280, "#ffc872", 24 * _fl(t, 7))
    for k in range(5):
        px = 180 + 70 * _sw(t, .09, k) + k * 30; py = (t * 14 + k * 120) % 500 + 300
        cv.drawCircle(px, py, 2, _p(skia.Color(220, 230, 255, 110)))


def f_kitchen(cv, t, seed, rng):
    for k in range(5):  # steam from pot
        f = ((t * .45 + k * .2) % 1.0)
        x = 730 + 40 * math.sin(f * 6 + k) * f; y = 820 - f * 380
        glow(cv, x, y, 40 + f * 60, "#ffffff", 70 * (1 - f))
    for x in (630, 830):
        fl = 1 + .25 * _sw(t, 9, x)
        poly(cv, [(x - 14, 925), (x + 14, 925), (x, 900 - 20 * fl)], E("#6ac8ff", 230))
    for x in (130, 250, 370):
        sw = 4 * _sw(t, .5, x); cv.drawCircle(x + sw, 680, 4, _p(skia.Color(255, 255, 255, 90)))


def f_rooftop(cv, t, seed, rng):
    for x0, x1 in ((647, 1027),):  # clothes swaying on the line
        for k in range(4):
            x = x0 + 40 + k * 95; sw = 14 * _sw(t, .4, k)
            y0 = 815 + (x - x0) * .05
            poly(cv, [(x, y0), (x + 56, y0 + 2), (x + 62 + sw, y0 + 110), (x + 6 + sw * 1.2, y0 + 112)],
                 T(("#d8d0b0", "#a83a4a", "#3a6aa8", "#e0b84a")[k]), 3)
    if _blink(t, 1.8, .7):
        cv.drawCircle(900, 640, 8, _p(E("#ff3030"))); glow(cv, 900, 640, 70, "#ff3030", 140)
    for k in range(3):  # wind-blown paper/leaf
        x = (t * 60 + k * 400) % (W + 100) - 50; y = 1150 + 40 * _sw(t, .6, k)
        cv.drawCircle(x, y, 5, _p(skia.Color(200, 180, 120, 150)))


def f_well(cv, t, seed, rng):
    for k in range(5):  # rising ripples
        f = ((t * .3 + k * .2) % 1.0)
        cv.drawOval(skia.Rect(540 - 150 * f, 1050 - 24 * f, 540 + 150 * f, 1050 + 24 * f), _p(skia.Color(140, 180, 255, int(110 * (1 - f))), 3))
    for k in range(5):  # fog drifting
        x = (t * 16 + k * 260) % (W + 400) - 200
        glow(cv, x, 1260 + (k % 2) * 40, 200, "#a8c0d8", 26)
    for k in range(2):
        x = (t * 80 + k * 500) % (W + 200) - 100; y = 150 + 40 * k + 20 * _sw(t, .5, k)
        cv.drawPath(_bat(x, y, abs(_sw(t, 3, k)) * 14), _p(skia.Color(5, 5, 10, 220)))
    sw = 6 * _sw(t, .3); line(cv, 520, 806, 520 + sw, 1050, E("#c8a868", 160), 3)


def f_lift(cv, t, seed, rng):
    f = _fl(t, 6.3)
    if f < 1:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(0, 0, 8, 110)))
    glow(cv, 540, 262, 160, "#ff3b2a", 40 * (1 if _blink(t, 1.2, .8) else .4))
    cv.drawRect(skia.Rect(0, int((t * 120) % 1400 + 100), W, int((t * 120) % 1400 + 104)), _p(skia.Color(255, 255, 255, 8)))


def f_shop(cv, t, seed, rng):
    a = .09 * _sw(t, .33)
    x = 540 + math.sin(a) * 330; y = 330 + (1 - math.cos(a)) * 330
    line(cv, 540, 140, x, y, E("#111"), 3)
    cv.drawCircle(x, y + 14, 15, _p(E("#fff0b8")))
    glow(cv, x, y + 14, 300, "#ffd890", 150 * _fl(t, 3)); cone(cv, x, y + 28, 20, 300, y + 600, "#ffe0a8", 40)
    for k in range(2):
        px = 960 + 3 * _sw(t, .6, k); cv.drawCircle(px, 1000, 3, _p(skia.Color(255, 255, 255, 0)))


def f_hospital(cv, t, seed, rng):
    f = _fl(t, 3.3)
    for x in (260, 540, 820):
        glow(cv, x, 20, 220, "#f2fff8", 70 * f)
    if f < 1:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(0, 8, 8, 100)))
    b = 1 if _blink(t, 1.0, .5) else 0.3
    glow(cv, 140, 900, 40, "#ff4040", 120 * b)
    x = 1000 + 0; cv.drawRect(skia.Rect(x - 2, 560 + (t * 10) % 90, x + 2, 570 + (t * 10) % 90), _p(skia.Color(200, 220, 255, 120)))


def f_village_lane(cv, t, seed, rng):
    fl = _fl(t, 8.1)
    glow(cv, 790, 690, 300 + 14 * _sw(t, 5), "#ffbe5a", 70 * fl)
    for k in range(7):
        x = 100 + k * 150 + 60 * _sw(t, .12, k); y = 1000 + 120 * _sw(t, .16, k * 3) - k * 10
        glow(cv, x, y, 16, "#d8ff7a", 150 * (.5 + .5 * _sw(t, .45, k)))
    for k in range(2):
        x = 980 + 20 * _sw(t, .3, k); p = skia.Path(); p.moveTo(x, 420 + k * 120)
        p.quadTo(x - 90, 500 + k * 120, x - 20 + 18 * _sw(t, .5, k), 600 + k * 120)
        cv.drawPath(p, _p(T("#12301a", 1, 220), 18))


def f_bus_inside(cv, t, seed, rng):
    for side in (-1, 1):  # street lights streaking past in windows
        for k in range(3):
            f = ((t * .45 + k / 3 + (0.15 if side > 0 else 0)) % 1.0)
            xo = 0 if side < 0 else W; xi = 380 if side < 0 else 700
            x = xo + (xi - xo) * f * .85
            y = 360 + f * 120
            w = 8 + (1 - f) * 60
            cv.drawRect(skia.Rect(x - w / 2, y, x + w / 2, y + 6 + (1 - f) * 8), _p(skia.Color(255, 220, 140, int(200 * (1 - f * .6)))))
            glow(cv, x, y, 40 + 60 * (1 - f), "#ffd88a", 70)
    sw = 3 * _sw(t, .9)
    for k in range(5):
        x = 40 + k / 5 * 330; line(cv, x, 100 + k * 80, x + sw, 215 + k * 60, E("#caa", 120), 2)
    ph = (t % 9) / 9
    if ph < .35:
        glow(cv, 540, 430, 300 * (ph / .35), "#fff6d0", 70)


def f_car_inside(cv, t, seed, rng):
    cv.save(); cv.clipRect(skia.Rect(60, 300, 1020, 860))
    for i in range(7):
        f = ((t * .9 + i / 7) % 1.0); g = f ** 2.1; g2 = min(1, (f + .06)) ** 2.1
        y0, y1 = 640 + g * 220, 640 + g2 * 220
        poly(cv, [(538 - 8 * g, y0), (542 + 8 * g, y0), (542 + 8 * g2, y1), (538 - 8 * g2, y1)], E("#e8dfa8", 210))
    ph = (t % 10) / 10
    if ph < .4:
        f = ph / .4; r = 14 + f * 120
        glow(cv, 520 - 10 * f, 640 + f * 30, r * 1.4, "#fff2c0", 200)
        glow(cv, 560 + 10 * f, 640 + f * 30, r * 1.4, "#fff2c0", 200)
    for k in range(3):
        f = ((t * .5 + k / 3) % 1.0)
        x = 540 + (-1 if k % 2 else 1) * (40 + f * 700)
        glow(cv, x, 640 + f * 120, 20 + f * 50, "#ffd890", 100)
    cv.restore()
    glow(cv, 540, 960, 300, "#46e6ff", 18 * (.8 + .2 * _sw(t, 1)))


def f_highway(cv, t, seed, rng):
    for k in range(5):
        f = ((t * (.16 + .03 * k) + k * .21) % 1.0)
        lane = (-.45, .45, .0, -.45, .45)[k]
        g = f ** 2.1
        x = 540 + lane * (6 + g * 980); y = 760 + g * (H - 760) * .55
        r = 6 + g * 90
        red = (k % 2 == 1)
        c = "#ff2a2a" if red else "#fff6d0"
        glow(cv, x - r, y, r * 1.6, c, 210); glow(cv, x + r, y, r * 1.6, c, 210)
    for k in range(2):
        f = ((t * .5 + k * .5) % 1.0); y = 800 + f ** 2 * 900
        cv.drawRect(skia.Rect(0, y, W, y + 3), _p(skia.Color(255, 255, 255, int(14 * (1 - f)))))


def f_office(cv, t, seed, rng):
    f = _fl(t, 5.5)
    for x in (200, 540, 880):
        glow(cv, x, 20, 220, "#f4f8ff", 60 * f)
    if f < 1:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(0, 0, 10, 90)))
    for x0 in (30, 560):
        mx = x0 + 160
        glow(cv, mx + 85, 960, 190, "#6ab0ff", 26 * (.75 + .25 * _sw(t, 1.3, x0)))
    y = (t * 30) % 70 + 910
    cv.drawRect(skia.Rect(190, y, 330, y + 2), _p(skia.Color(255, 255, 255, 30)))
    cv.drawRect(skia.Rect(720, y, 860, y + 2), _p(skia.Color(255, 255, 255, 30)))
    if _blink(t, 2.4, .4):
        cv.drawCircle(440, 1180, 5, _p(E("#ff4040")))


def f_cctv_room(cv, t, seed, rng):
    r = random.Random(int(t * 12) + seed)
    for _ in range(14):  # static noise on screens
        x = 78 + r.randrange(3) * 322 + r.uniform(0, 280); y = 228 + r.randrange(3) * 245 + r.uniform(0, 205)
        cv.drawRect(skia.Rect(x, y, x + r.uniform(20, 70), y + 2), _p(skia.Color(200, 255, 230, 40)))
    sy = (t * 110) % 770 + 200
    cv.drawRect(skia.Rect(46, sy, 1034, sy + 5), _p(skia.Color(120, 255, 200, 18)))
    if _blink(t, 1.4, .8):
        cv.drawCircle(1000, 160, 9, _p(E("#ff2a2a"))); glow(cv, 1000, 160, 60, "#ff2a2a", 130)
        text(cv, "REC", 940, 168, 28, E("#ff4a4a"))
    # one screen flickers
    if int(t * 3) % 7 == 2:
        cv.drawRect(skia.Rect(392, 465, 692, 690), _p(skia.Color(255, 255, 255, 36)))


def f_classroom(cv, t, seed, rng):
    # ceiling fan
    cv.save(); cv.translate(540, 90); cv.scale(1, .26); cv.rotate((t * 260) % 360)
    for k in range(3):
        cv.rotate(120); cv.drawRoundRect(skia.Rect(0, -14, 230, 14), 10, 10, _p(T("#3a3a3e", 1, 190)))
    cv.restore()
    cv.drawCircle(540, 90, 18, _p(T("#222")))
    line(cv, 540, 0, 540, 72, T("#222"), 4)
    for k in range(7):  # chalk dust
        px = 300 + k * 90 + 20 * _sw(t, .15, k); py = (t * 16 + k * 110) % 280 + 600
        cv.drawCircle(px, py, 2, _p(skia.Color(255, 255, 255, 90)))
    f = _fl(t, 2.2)
    if f < 1:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(0, 0, 10, 70)))


def f_riverbank(cv, t, seed, rng):
    for k in range(14):  # shimmer on water
        y = 810 + k * 22 + 4 * _sw(t, .5, k)
        x = 700 + 60 * _sw(t, .35, k) * (1 - k / 18)
        w = 40 + 50 * abs(_sw(t, .6, k * 2))
        cv.drawRoundRect(skia.Rect(x - w / 2, y, x + w / 2, y + 4), 2, 2, _p(skia.Color(235, 240, 255, 110)))
    for k in range(6):
        y = 880 + k * 40; f = ((t * .15 + k * .17) % 1.0)
        cv.drawRect(skia.Rect(f * W, y, f * W + 120, y + 2), _p(skia.Color(160, 190, 230, 40)))
    for i in range(10):  # reeds sway tips
        x = (i * 37) % 160 if i < 5 else 900 + (i * 37) % 180
        sw = 12 * _sw(t, .4, i)
        line(cv, x, 1000, x + sw, 940, T("#1d3a22"), 4)
    sw = 3 * _sw(t, .4); line(cv, 400, 960, 400 + sw, 800, E("#333"), 4)
    for k in range(3):
        x = 100 + k * 400 + 60 * _sw(t, .12, k); y = 900 + 40 * _sw(t, .2, k)
        glow(cv, x, y, 16, "#d8ff7a", 120 * (.5 + .5 * _sw(t, .5, k)))


def f_lobby(cv, t, seed, rng):
    f = _fl(t, 4.7)
    for x in (240, 640, 940):
        glow(cv, x, 20, 200, "#fff2cc", 60 * f)
    if f < 1:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(0, 0, 10, 90)))
    if _blink(t, 3.0, .35):
        glow(cv, 770, 325, 120, "#ff4a30", 60)
    else:
        cv.drawRect(skia.Rect(700, 290, 840, 360), _p(skia.Color(0, 0, 0, 90)))


def f_stairs(cv, t, seed, rng):
    f = _fl(t, 6.9)
    glow(cv, 540, 40, 380, "#ffe4a0", 70 * f)
    if f < 1:
        cv.drawRect(skia.Rect(0, 0, W, H), _p(skia.Color(0, 0, 10, 120)))
    # light halo swinging slightly
    x = 540 + 12 * _sw(t, .3); glow(cv, x, 700, 240, "#ffe4a0", 24 * f)
    for k in range(5):
        px = 400 + 60 * k + 15 * _sw(t, .1, k); py = (t * 12 + k * 130) % 600 + 300
        cv.drawCircle(px, py, 2, _p(skia.Color(230, 230, 220, 90)))


def f_courtyard(cv, t, seed, rng):
    for x in (180, 300, 780, 900):
        fl = 1 + .18 * _sw(t, 7, x) + .1 * _sw(t, 13, x)
        glow(cv, x, 1180, 80 * fl, "#ffb04a", 85)
        poly(cv, [(x - 8, 1186), (x + 8, 1186), (x + 2 * _sw(t, 6, x), 1160 - 8 * fl)], E("#ffd070", 235))
    for k in range(6):  # leaves drifting
        f = ((t * .07 + k / 6) % 1.0)
        x = f * (W + 100) - 50 + 30 * _sw(t, .5, k); y = 300 + f * 900 + 40 * _sw(t, .8, k)
        cv.save(); cv.translate(x, y); cv.rotate((t * 60 + k * 50) % 360)
        cv.drawOval(skia.Rect(-9, -4, 9, 4), _p(T("#7a5a2a", 1, 220)))
        cv.restore()
    glow(cv, 540, 1000, 140, "#ffe8a0", 18)


_FRONT = {
    "road": f_road, "forest": f_forest, "haveli": f_haveli, "oldroom": f_oldroom,
    "corridor": f_corridor, "desk": f_desk, "station": f_station, "bedroom": f_bedroom,
    "kitchen": f_kitchen, "rooftop": f_rooftop, "well": f_well, "lift": f_lift,
    "shop": f_shop, "hospital": f_hospital, "village_lane": f_village_lane,
    "bus_inside": f_bus_inside, "car_inside": f_car_inside, "highway": f_highway,
    "office": f_office, "cctv_room": f_cctv_room, "classroom": f_classroom,
    "riverbank": f_riverbank, "lobby": f_lobby, "stairs": f_stairs, "courtyard": f_courtyard,
}


def draw_front(canvas, name, light, seed, t):
    try:
        _ST["mode"] = _mode(light)
        fn = _FRONT.get(_resolve(name))
        if fn:
            fn(canvas, float(t), int(seed or 0), None)
    except Exception:
        pass

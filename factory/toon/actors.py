"""Articulated cartoon actors drawn with skia (no assets).

actors.draw(canvas, look, x, y_feet, height, pose, face, t, mouth, flip, seed)

Characters are built from a small rig (hips, torso, 2-bone arms and legs, head)
in a local space where the feet are at y=0 and up is negative. Everything that
makes a character recognisable (skin, hair, clothes, accessories) comes from
spec(look, seed), so the same look+seed is identical in every scene.
"""
from __future__ import annotations

import hashlib
import math
import random
from functools import lru_cache

import skia

OL = "#1a1020"          # outline colour
OW = 8.0                # outline thickness (local units)
FOOT = 26.0             # ankle to ground

LOOKS = ("man", "man_old", "woman", "woman_old", "child", "host", "shadow", "ghost")
POSES = ("stand", "walk", "run", "point", "hold", "sit", "lie", "shock", "peek", "crouch", "knock", "back")
FACES = ("neutral", "scared", "surprised", "happy", "angry", "sad", "serious", "sly")


# ------------------------------------------------------------------ paints
def _rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


@lru_cache(4096)
def shade(h, f):
    r, g, b = _rgb(h)
    if f < 0:
        k = 1 + f
        r, g, b = r * k, g * k, b * k
    else:
        r, g, b = r + (255 - r) * f, g + (255 - g) * f, b + (255 - b) * f
    return "#%02x%02x%02x" % (int(r), int(g), int(b))


@lru_cache(8192)
def F(c, a=255):
    r, g, b = _rgb(c)
    return skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(a, r, g, b))


@lru_cache(8192)
def S(c, w, a=255):
    r, g, b = _rgb(c)
    return skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(a, r, g, b), Style=skia.Paint.kStroke_Style,
                      StrokeWidth=w, StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)


@lru_cache(256)
def _glow_paint(x, y, r, c, a):
    cr, cg, cb = _rgb(c)
    sh = skia.GradientShader.MakeRadial((x, y), r, [skia.ColorSetARGB(a, cr, cg, cb), skia.ColorSetARGB(0, cr, cg, cb)])
    return skia.Paint(AntiAlias=True, Shader=sh)


def glow(cv, x, y, r, c, a):
    cv.drawCircle(x, y, r, _glow_paint(round(x), round(y), round(r), c, a))


def poly(pts, close=True):
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    if close:
        p.close()
    return p


def smooth(pts, close=True):
    """Closed smooth curve through points (Catmull-Rom to cubic)."""
    n = len(pts)
    p = skia.Path()
    p.moveTo(*pts[0])
    rng = range(n) if close else range(n - 1)
    for i in rng:
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        if not close:
            p0 = pts[max(i - 1, 0)]
            p3 = pts[min(i + 2, n - 1)]
        p.cubicTo(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
                  p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1])
    if close:
        p.close()
    return p


def lerp(a, b, k):
    return a + (b - a) * k


def clamp(v, a=0.0, b=1.0):
    return a if v < a else b if v > b else v


def hsh(*a):
    return int(hashlib.md5("|".join(map(str, a)).encode()).hexdigest()[:8], 16)


def noise(seed, n):
    return (hsh(seed, n) % 10000) / 10000.0


# ------------------------------------------------------------------ specs
SKIN = ["#F0C8A0", "#E2B08A", "#D49A6A", "#C68642", "#A8693F", "#8D5524"]
HAIR_DARK = ["#1c1412", "#2B1C1A", "#3a2418", "#150D0D"]
MEN_TOP = ["#2F5D8A", "#8A3B3B", "#3E7A5A", "#C9A24A", "#5A4A8A", "#D8D2C2", "#B5651D", "#2E6F73", "#7A8B99", "#6B2E3F"]
MEN_BOT = ["#2B2F3A", "#3C3A33", "#5A4B3A", "#1F2A44", "#6B6F72", "#E9E4D6"]
SAREE = ["#B3263E", "#1F6F5C", "#C28A1E", "#6A2C70", "#1D4E89", "#D1541B", "#2E7D32", "#AD1457", "#8B1E3F", "#0F6B7A"]
KID = ["#E4572E", "#2E86AB", "#F2B134", "#4C9F70", "#9B5DE5", "#E85D75", "#3D8EB9"]

PROP = {  # leg, torso, neck, head radius, shoulder half, hip half, arm width, leg width, hand
    "man": (470, 300, 26, 98, 104, 60, 46, 64, 26),
    "man_old": (430, 290, 22, 94, 92, 58, 42, 58, 24),
    "woman": (460, 285, 26, 92, 88, 68, 38, 58, 22),
    "woman_old": (420, 270, 22, 90, 84, 66, 38, 56, 22),
    "child": (290, 240, 16, 135, 70, 50, 36, 46, 22),
    "host": (475, 285, 26, 94, 84, 64, 36, 56, 22),
    "shadow": (520, 330, 24, 86, 84, 52, 34, 44, 22),
    "ghost": (460, 290, 26, 92, 82, 66, 38, 58, 22),
}


@lru_cache(512)
def spec(look, seed):
    if look not in PROP:
        look = "man"
    rng = random.Random(hsh(look, seed))
    ch = rng.choice
    leg, T, neck, r, sw, hw, aw, lw, hand = PROP[look]
    d = dict(look=look, leg=leg, T=T, neck=neck, r=r, sw=sw, hw=hw, aw=aw, lw=lw, hand=hand)
    d["ua"] = 0.54 * T * (1.22 if look == "shadow" else 1)
    d["fa"] = 0.50 * T * (1.22 if look == "shadow" else 1)
    d["thigh"] = leg * 0.52
    d["shin"] = leg * 0.48
    d["female"] = look in ("woman", "woman_old", "host", "ghost")
    d["jaw"] = 0.5 if look in ("child",) else 0.38 if d["female"] else 0.30
    d["stoop"] = {"man_old": 13, "woman_old": 9}.get(look, 0)
    d["skin"] = ch(SKIN[:5] if look != "child" else SKIN[:5])
    d["skin2"] = shade(d["skin"], -0.16)
    d["hair"] = ch(HAIR_DARK)
    d["glasses"] = False
    d["mustache"] = False
    d["beard"] = False
    d["bindi"] = False
    d["cap"] = False
    d["cane"] = False
    d["bangles"] = False
    d["earring"] = False
    d["vest"] = None
    d["wrinkles"] = look in ("man_old", "woman_old")
    d["lip"] = ch(["#B5524E", "#A8434A", "#C0605A", "#9C3F45"])
    d["iris"] = ch(["#4a2c18", "#3b2a1c", "#2a1c14", "#5a3a20"])
    d["shoe"] = ch(["#2a1e1a", "#4a3020", "#1d2630", "#5a2a24"])
    d["hstyle"] = "short"
    d["lashes"] = d["female"] or look == "child"
    d["lipcol"] = d["female"]
    d["outfit"] = "kurta"
    d["c1"] = d["c2"] = d["c3"] = "#888888"
    d["legc"] = "#444444"
    d["sleeve"] = "full"
    if look == "man":
        d["hstyle"] = ch(["side", "short", "curly", "side", "crop"])
        d["mustache"] = rng.random() < 0.55
        d["beard"] = rng.random() < 0.28
        d["glasses"] = rng.random() < 0.3
        d["outfit"] = ch(["kurta", "shirt", "shirt", "kurta", "vest"])
        d["c1"] = ch(MEN_TOP)
        d["legc"] = ch(MEN_BOT) if d["outfit"] != "kurta" else ch(["#E9E4D6", "#2B2F3A", "#C9C2B0"])
        d["vest"] = ch(["#2B3A55", "#4A3B2B", "#1F3D33"]) if d["outfit"] == "vest" else None
        d["cap"] = rng.random() < 0.12
        d["c2"] = shade(d["c1"], -0.3)
    elif look == "man_old":
        d["hstyle"] = ch(["bald", "bald", "short"])
        d["hair"] = "#E4E1DA"
        d["mustache"] = True
        d["beard"] = rng.random() < 0.5
        d["glasses"] = rng.random() < 0.6
        d["cane"] = rng.random() < 0.6
        d["outfit"] = ch(["kurta", "vest"])
        d["c1"] = ch(["#EFE8D4", "#D8D2C2", "#C9C2B0", "#B7A98A"])
        d["legc"] = ch(["#F0ECE0", "#D8D2C2"])
        d["vest"] = "#6B5A3E" if d["outfit"] == "vest" else None
        d["cap"] = rng.random() < 0.35
        d["c2"] = shade(d["c1"], -0.25)
    elif look == "woman":
        d["hstyle"] = ch(["braid", "bun", "long", "braid", "ponytail"])
        d["bindi"] = rng.random() < 0.8
        d["earring"] = True
        d["bangles"] = True
        d["outfit"] = ch(["saree", "salwar", "saree", "salwar"])
        d["c1"] = ch(SAREE)
        d["c2"] = ch([x for x in SAREE if x != d["c1"]])
        d["c3"] = "#E8C468"
        d["legc"] = shade(d["c1"], -0.1)
        d["glasses"] = rng.random() < 0.15
    elif look == "woman_old":
        d["hstyle"] = "bun_grey"
        d["hair"] = "#CFCBC4"
        d["bindi"] = rng.random() < 0.6
        d["earring"] = rng.random() < 0.6
        d["bangles"] = True
        d["outfit"] = "saree"
        d["c1"] = ch(["#F2EEE4", "#D7CFE0", "#BFC9C2", "#E3D3B0", "#C9B7A0"])
        d["c2"] = shade(d["c1"], -0.35)
        d["c3"] = "#9A8A60"
        d["legc"] = d["c1"]
        d["glasses"] = rng.random() < 0.5
        d["cane"] = rng.random() < 0.4
    elif look == "child":
        d["girl"] = rng.random() < 0.5
        d["hstyle"] = ch(["pigtails", "ponytail", "bob"]) if d["girl"] else ch(["short", "crop", "curly"])
        d["outfit"] = ch(["frock", "salwar"]) if d["girl"] else ch(["kurta", "uniform", "uniform"])
        d["c1"] = ch(KID)
        d["c2"] = ch(["#F4F0E6", "#F2C14E", "#FFFFFF"])
        d["legc"] = ch(["#2B3A55", "#E9E4D6", "#3D3A52"]) if not d["girl"] else shade(d["c1"], -0.25)
        d["c3"] = d["c2"]
        d["bindi"] = False
        d["lipcol"] = False
        d["lashes"] = d["girl"]
        d["bangles"] = False
        d["earring"] = False
    elif look == "host":
        d.update(skin="#E2B08A", skin2="#C48A62", hair="#2B1C1A", iris="#6A4526", lip="#B5524E",
                 hstyle="host", bindi=False, outfit="salwar", c1="#F7F3EC", c2="#2A2630", c3="#E8C468",
                 legc="#2A2630", lipcol=True, earring=True, bangles=False, shoe="#2a1e1a")
        d["mark"] = True
    elif look == "shadow":
        d.update(skin="#08080d", skin2="#050508", hair="#050508", c1="#08080d", c2="#08080d",
                 legc="#08080d", hstyle="none", outfit="shadow", shoe="#08080d", lashes=False, lipcol=False)
    elif look == "ghost":
        d.update(skin="#D9DEE6", skin2="#AEB6C4", hair="#0b0a10", hstyle="ghost", outfit="gown", c1="#EDEFF5",
                 c2="#C9CFDC", legc="#EDEFF5", lashes=False, lipcol=False, shoe="#EDEFF5")
        d["bangles"] = False
        d["earring"] = False
    # skin tones that suit hair colour; bindi colour
    d["bindic"] = ch(["#B3141E", "#8E1020", "#6A0F2A"])
    # total height (local units) used for scaling to the requested pixel height
    d["total"] = leg + FOOT * 0 + T + neck + r * 2.1 + 10
    return d


# ------------------------------------------------------------------ rig maths
def fk(p0, a1, l1, a2, l2):
    a1, a2 = math.radians(a1), math.radians(a2)
    p1 = (p0[0] + l1 * math.sin(a1), p0[1] + l1 * math.cos(a1))
    p2 = (p1[0] + l2 * math.sin(a2), p1[1] + l2 * math.cos(a2))
    return p1, p2


def ik(p0, tgt, l1, l2, side):
    dx, dy = tgt[0] - p0[0], tgt[1] - p0[1]
    dist = math.hypot(dx, dy) or 1e-3
    dist = clamp(dist, abs(l1 - l2) + 2, (l1 + l2) * 0.995)
    ux, uy = dx / math.hypot(dx, dy or 1e-9) if (dx or dy) else 0, dy / (math.hypot(dx, dy) or 1)
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = math.sqrt(max(l1 * l1 - a * a, 0))
    bx, by = p0[0] + ux * a, p0[1] + uy * a
    c1 = (bx - uy * h, by + ux * h)
    c2 = (bx + uy * h, by - ux * h)
    e = c1 if (c1[1] + side * 0.4 * c1[0]) > (c2[1] + side * 0.4 * c2[0]) else c2
    w = (p0[0] + ux * dist, p0[1] + uy * dist)
    # keep forearm length exact
    vx, vy = w[0] - e[0], w[1] - e[1]
    n = math.hypot(vx, vy) or 1
    w = (e[0] + vx / n * l2, e[1] + vy / n * l2)
    return e, w


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def pulse(t, period, width, phase):
    """0..1 smooth bump once per period."""
    u = ((t + phase) % period) / period
    if u > width:
        return 0.0
    return math.sin(math.pi * u / width) ** 2


# ------------------------------------------------------------------ main entry
def draw(canvas, look, x, y_feet, height, pose, face, t, mouth, flip, seed):
    look = look if look in PROP else "man"
    pose = pose if pose in POSES else "stand"
    face = face if face in FACES else "neutral"
    try:
        _draw(canvas, look, float(x), float(y_feet), float(height), pose, face, float(t or 0),
              clamp(float(mouth or 0)), bool(flip), seed)
    except Exception:  # never raise
        try:
            _fallback(canvas, x, y_feet, height)
        except Exception:
            pass


def _fallback(canvas, x, y, h):
    canvas.drawRoundRect(skia.Rect.MakeXYWH(x - h * 0.12, y - h * 0.8, h * 0.24, h * 0.55), 20, 20, F("#3a3a4a"))
    canvas.drawCircle(x, y - h * 0.88, h * 0.1, F("#d9a67e"))


def _pose_params(pose, t, sp, seed):
    """Returns dict: lean, tilt, head_dx, head_dy, legs[(a,bend)x2] or None, arms spec, skirt."""
    ph = noise(seed, 1) * 6.28
    o = dict(lean=0.0, tilt=0.0, hdx=0.0, hdy=0.0, legs=((-4, 0), (4, 0)), arms="rest", skirt=1.0,
             jitter=0.0, back=False, rot=0, cane=False, pelvis_extra=0.0)
    o["lean"] = sp["stoop"] * 0.6
    if pose == "walk" or pose == "run":
        run = pose == "run"
        f = (2.3 if run else 1.15)
        phi = 2 * math.pi * f * t + ph
        amp = 26 if run else 20
        kb = 62 if run else 38
        if sp["outfit"] in ("saree", "gown"):
            amp, kb = amp * 0.5, kb * 0.45
        hr = amp * math.sin(phi)
        hl = -hr
        br = kb * max(0.0, math.cos(phi + 0.2)) ** 1.2 + (26 if run else 7)
        bl = kb * max(0.0, math.cos(phi + math.pi + 0.2)) ** 1.2 + (26 if run else 7)
        o["legs"] = ((hl, bl), (hr, br))
        sw = 26 if run else 16
        o["arms"] = ("fk", (-8 - sw * math.sin(phi) * -1, 28 if run else 10), (8 + sw * math.sin(phi) * -1, 28 if run else 10)) if False else \
            ("fk", ((-20 + sw * math.sin(phi)), (48 if run else 12)), ((20 - sw * math.sin(phi)), (48 if run else 12)))
        o["lean"] += 14 if run else 3
        o["hdx"] = 6
        o["tilt"] = 2 * math.sin(phi)
        o["bob"] = (10 if run else 5) * abs(math.sin(phi))
        o["phi"] = phi
    elif pose == "point":
        o["arms"] = ("point",)
        o["lean"] += 5
        o["legs"] = ((-9, 0), (9, 4))
        o["hdx"] = 8
    elif pose == "hold":
        o["arms"] = ("hold",)
        o["lean"] += 4
        o["tilt"] = 6
        o["hdy"] = 6
    elif pose == "sit":
        o["legs"] = ((84, 88), (88, 90))
        o["arms"] = ("sit",)
        o["lean"] += 3
        o["skirt"] = 0.35
    elif pose == "lie":
        o["legs"] = ((-3, 0), (3, 0))
        o["arms"] = ("rest",)
        o["rot"] = 90
        o["tilt"] = -4
    elif pose == "shock":
        sh = math.sin(t * 38)
        o["arms"] = ("shock",)
        o["lean"] = -9 + sh * 0.8
        o["legs"] = ((-12, 22), (14, 30))
        o["jitter"] = 1.5
        o["hdx"] = -8
        o["hdy"] = 4
    elif pose == "peek":
        o["arms"] = ("peek",)
        o["lean"] += 12
        o["tilt"] = 10
        o["hdx"] = 22
        o["hdy"] = 4
        o["legs"] = ((-14, 4), (16, 14))
    elif pose == "crouch":
        o["legs"] = ((92, 148), (98, 150))
        o["arms"] = ("crouch",)
        o["lean"] = 24
        o["tilt"] = -4
        o["hdx"] = 10
        o["skirt"] = 0.2
    elif pose == "knock":
        o["arms"] = ("knock",)
        o["lean"] += 8
        o["legs"] = ((-8, 0), (8, 6))
        o["hdx"] = 8
    elif pose == "back":
        o["back"] = True
        o["arms"] = ("rest",)
        o["legs"] = ((-4, 0), (4, 0))
    return o


def _draw(cv, look, x, y_feet, height, pose, face, t, mouth, flip, seed):
    sp = spec(look, seed if isinstance(seed, (int, str)) else int(seed))
    sc = height / sp["total"]
    P = _pose_params(pose, t, sp, hsh(seed))
    ghost = look == "ghost"
    shadow_look = look == "shadow"

    cv.save()
    cv.translate(x, y_feet)
    if flip:
        cv.scale(-1, 1)
    cv.scale(sc, sc)

    # ground shadow
    if pose != "lie":
        cv.save()
        cv.scale(1, 0.16)
        cv.drawCircle(0, 0, 150 if look != "child" else 120, F("#000000", 60 if not ghost else 28))
        cv.restore()
    else:
        cv.save()
        cv.translate(0, 0)
        cv.drawOval(skia.Rect.MakeXYWH(-sp["total"] * 0.5, -22, sp["total"], 44), F("#000000", 55))
        cv.restore()

    if pose == "lie":
        cv.translate(-sp["total"] * 0.5 + 40, -sp["sw"] * 0.95 - 8)
        cv.rotate(90)
        if ghost:
            cv.translate(0, 0)

    alpha_layer = False
    if ghost:
        paint = skia.Paint()
        paint.setAlphaf(0.66)
        cv.saveLayer(None, paint)
        alpha_layer = True
        P["bob"] = 0

    rig = _build(sp, P, pose, t, seed, ghost)
    _render(cv, sp, P, rig, pose, face, t, mouth, seed)

    if alpha_layer:
        cv.restore()
    cv.restore()


# ------------------------------------------------------------------ build skeleton
def _build(sp, P, pose, t, seed, ghost):
    L, TH, SH = sp["leg"], sp["thigh"], sp["shin"]
    br = math.sin(2 * math.pi * 0.27 * t + noise(seed, 2) * 6)
    rig = {"br": br}
    # legs first (relative to hip centre 0,0) to find ground height
    legs = []
    for side, (a, b) in zip((-1, 1), P["legs"]):
        hip = (side * sp["hw"] * 0.62, 0)
        knee, ank = fk(hip, a, TH, a - b, SH)
        legs.append((hip, knee, ank, a - b))
    low = max(l[2][1] for l in legs) + FOOT
    pelvis_y = -low - P.get("bob", 0.0)
    if ghost:
        pelvis_y = -(L + 34) - 14 * math.sin(t * 1.4 + noise(seed, 3) * 6)
    rig["pelvis_y"] = pelvis_y
    hipc = (0.0, pelvis_y)
    rig["hip"] = hipc
    lean = math.radians(P["lean"] + 0.6 * br)
    up = (math.sin(lean), -math.cos(lean))
    perp = (math.cos(lean), math.sin(lean))
    T = sp["T"] * (1 + 0.008 * br)
    rig["up"], rig["perp"] = up, perp
    S = (hipc[0] + up[0] * T + P["jitter"] * math.sin(t * 47), hipc[1] + up[1] * T - 3 * br)
    rig["S"] = S
    rig["legs"] = [((hipc[0] + l[0][0], hipc[1] + l[0][1]), (hipc[0] + l[1][0], hipc[1] + l[1][1]),
                    (hipc[0] + l[2][0], hipc[1] + l[2][1]), l[3]) for l in legs]
    rig["shL"] = (S[0] - perp[0] * sp["sw"], S[1] - perp[1] * sp["sw"])
    rig["shR"] = (S[0] + perp[0] * sp["sw"], S[1] + perp[1] * sp["sw"])
    rig["hpL"] = (hipc[0] - perp[0] * sp["hw"], hipc[1] - perp[1] * sp["hw"])
    rig["hpR"] = (hipc[0] + perp[0] * sp["hw"], hipc[1] + perp[1] * sp["hw"])
    # head
    r = sp["r"]
    tilt = math.radians(P["tilt"] + 1.5 * math.sin(t * 0.7 + noise(seed, 4) * 6))
    nx = S[0] + up[0] * sp["neck"] * 0.5 + P["hdx"] * 0.8
    ny = S[1] + up[1] * sp["neck"] * 0.5 + P["hdy"] * 0.8
    hc = (nx + math.sin(tilt) * r * 1.0 + up[0] * r * 0.9, ny - math.cos(tilt) * r * 1.0 - 3 * br * 0.4 + 0)
    hc = (hc[0], hc[1] + (sp["neck"] * -0.5))
    rig["head"] = hc
    rig["htilt"] = math.degrees(tilt)
    rig["neckb"] = (S[0] + up[0] * 6, S[1] + up[1] * 6)

    # arms
    ua, fa = sp["ua"], sp["fa"]
    arms = P["arms"]
    resting = {"L": (rig["shL"][0] - 12, rig["shL"][1] + (ua + fa) * 0.965),
               "R": (rig["shR"][0] + 12, rig["shR"][1] + (ua + fa) * 0.965)}
    res = {}
    g = 0.0
    if arms == "rest" and pose == "stand" or arms == "rest" and pose == "back":
        g = pulse(t, 7.5 + 2 * noise(seed, 5), 0.2, noise(seed, 6) * 7)
    kind = arms[0] if isinstance(arms, tuple) else arms
    if kind == "fk":
        for key, sh, (a1, bend) in (("L", rig["shL"], arms[1]), ("R", rig["shR"], arms[2])):
            e, w = fk(sh, a1, ua, a1 + bend, fa)
            res[key] = (sh, e, w)
    else:
        tg = {}
        if kind == "rest":
            tg["L"] = (resting["L"][0], resting["L"][1] + 6 * br)
            tg["R"] = (resting["R"][0], resting["R"][1] + 6 * br)
            if g > 0:   # small speaking gesture with the near hand
                tg["R"] = (S[0] + 130 + 40 * g, S[1] + 170 - 120 * g)
        elif kind == "point":
            tg["R"] = (S[0] + ua + fa + 20, S[1] - 20 + 6 * math.sin(t * 3))
            tg["L"] = resting["L"]
        elif kind == "hold":
            tg["R"] = (S[0] + 135 + 2 * br, S[1] + 120)
            tg["L"] = resting["L"]
        elif kind == "sit":
            h = rig["legs"][1][1]
            tg["R"] = (h[0] - 40, h[1] - 14)
            h = rig["legs"][0][1]
            tg["L"] = (h[0] - 50, h[1] - 14)
        elif kind == "shock":
            tg["R"] = (S[0] + 150 + 4 * math.sin(t * 40), S[1] - 60)
            tg["L"] = (S[0] - 150 - 4 * math.sin(t * 41), S[1] - 60)
        elif kind == "peek":
            tg["R"] = (S[0] + 215, S[1] + 30)
            tg["L"] = (S[0] - 20, S[1] + 210)
        elif kind == "crouch":
            tg["R"] = (rig["legs"][1][1][0] - 10, rig["legs"][1][1][1] - 30)
            tg["L"] = (rig["legs"][0][1][0] - 20, rig["legs"][0][1][1] - 20)
        elif kind == "knock":
            kn = abs(math.sin(t * 9)) if int(t * 1.5) % 2 == 0 else 0
            tg["R"] = (S[0] + ua + fa - 10 + 14 * kn, S[1] + 10 + 8 * kn)
            tg["L"] = resting["L"]
        for key, sh, side in (("L", rig["shL"], -1), ("R", rig["shR"], 1)):
            e, w = ik(sh, tg[key], ua, fa, side)
            res[key] = (sh, e, w)
    rig["arms"] = res
    rig["pointing"] = kind == "point"
    rig["fist"] = kind == "knock"
    return rig


# ------------------------------------------------------------------ rendering
def _segments(cv, pts, widths, colors, ol=OL, olw=OW):
    for a, b, w in zip(pts[:-1], pts[1:], widths):
        cv.drawLine(a[0], a[1], b[0], b[1], S(ol, w + olw))
    for a, b, w, c in zip(pts[:-1], pts[1:], widths, colors):
        cv.drawLine(a[0], a[1], b[0], b[1], S(c, w))


def _pieces(pts, ws, circles=True):
    out = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        wa, wb = ws[i] / 2, ws[i + 1] / 2
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        nx, ny = -dy / n, dx / n
        out.append(poly([(a[0] + nx * wa, a[1] + ny * wa), (b[0] + nx * wb, b[1] + ny * wb),
                         (b[0] - nx * wb, b[1] - ny * wb), (a[0] - nx * wa, a[1] - ny * wa)]))
    if circles:
        for q, w in zip(pts, ws):
            c = skia.Path()
            c.addCircle(q[0], q[1], w / 2)
            out.append(c)
    return out


def _limb(cv, pts, ws, col, ol, sleeve=None, sleeve_k=1.0, sleeve_col=None):
    """One continuous tapered limb with a single outline; optional sleeve over the upper part."""
    pcs = _pieces(pts, ws)
    for q in pcs:
        cv.drawPath(q, S(ol, OW))
    for q in pcs:
        cv.drawPath(q, F(col))
    if sleeve_col:
        if sleeve_k >= 1.0:
            for q in pcs:
                cv.drawPath(q, F(sleeve_col))
        else:
            a, b = pts[1], pts[2]
            cut = (a[0] + (b[0] - a[0]) * sleeve_k, a[1] + (b[1] - a[1]) * sleeve_k)
            wc = lerp(ws[1], ws[2], sleeve_k)
            sp_ = [pts[0], pts[1], cut]
            sw_ = [ws[0], ws[1], wc]
            for q in _pieces(sp_, sw_, circles=False) + _pieces(sp_[:2], sw_[:2])[1:]:
                cv.drawPath(q, F(sleeve_col))
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy) or 1
            nx, ny = -dy / n * wc / 2, dx / n * wc / 2
            cv.drawLine(cut[0] + nx, cut[1] + ny, cut[0] - nx, cut[1] - ny, S(ol, 3.5, 200))


def _hand(cv, sp, p, skin, ang_dir, pointing=False, fist=False, claws=False, ol=OL):
    hr = sp["hand"]
    px, py = -ang_dir[1], ang_dir[0]
    if px < 0:
        px, py = -px, -py
    tx, ty = p[0] + px * hr * 0.95 + ang_dir[0] * hr * 0.35, p[1] + py * hr * 0.95 + ang_dir[1] * hr * 0.35
    cv.drawLine(p[0], p[1], tx, ty, S(ol, hr * 0.62 + OW))
    cv.drawLine(p[0], p[1], tx, ty, S(skin, hr * 0.62))
    cv.drawCircle(p[0], p[1], hr + OW * 0.5, F(ol))
    if pointing:
        ex, ey = p[0] + ang_dir[0] * hr * 2.1, p[1] + ang_dir[1] * hr * 2.1
        cv.drawLine(p[0], p[1], ex, ey, S(ol, hr * 0.7 + OW))
        cv.drawLine(p[0], p[1], ex, ey, S(skin, hr * 0.7))
    if claws:
        for k in (-0.5, 0, 0.5):
            ex = p[0] + (ang_dir[0] * math.cos(k) - ang_dir[1] * math.sin(k)) * hr * 2.6
            ey = p[1] + (ang_dir[0] * math.sin(k) + ang_dir[1] * math.cos(k)) * hr * 2.6
            cv.drawLine(p[0], p[1], ex, ey, S(ol, 9))
    cv.drawCircle(p[0], p[1], hr, F(skin))


def _foot(cv, sp, ank, ang, shoe, skin, saree=False, ghost=False):
    k = sp["T"] / 300.0
    cx, cy = ank[0] + 12 * k, ank[1] + 8
    cv.save()
    cv.translate(ank[0], ank[1])
    cv.rotate(-ang * 0.35)
    ov = skia.Rect.MakeXYWH(-14 * k, -4, 66 * k, 28)
    cv.drawOval(skia.Rect.MakeLTRB(ov.left() - OW * 0.5, ov.top() - OW * 0.5, ov.right() + OW * 0.5, ov.bottom() + OW * 0.5), F(OL))
    cv.drawOval(ov, F(shoe))
    cv.restore()


def _render(cv, sp, P, rig, pose, face, t, mouth, seed):
    look = sp["look"]
    outfit = sp["outfit"]
    skin, skin2 = sp["skin"], sp["skin2"]
    ol = OL
    rim = None
    if look == "shadow":
        ol = "#2b2146"
    ghost = look == "ghost"
    S_, hip = rig["S"], rig["hip"]
    legc = sp["legc"]
    w_leg = sp["lw"]
    back = P["back"]
    long_skirt = outfit in ("saree", "gown", "shadow_none")
    standing_like = pose not in ("sit", "crouch", "lie")

    # ---- cane (behind everything)
    # ---- long hair back layer
    _hair_back(cv, sp, rig, back, t)

    # ---- legs
    if not ghost:
        for (hp, kn, an, ang) in rig["legs"]:
            if not (outfit == "saree" and standing_like):
                _limb(cv, [hp, kn, an], [w_leg * 1.08, w_leg * 0.92, w_leg * 0.74], legc, ol)
            _foot(cv, sp, an, ang, "#08080d" if outfit == "shadow" else sp["shoe"], skin)

    # ---- torso & garments
    _torso(cv, sp, rig, P, pose, t, ol, standing_like)

    # ---- arms
    _arms(cv, sp, rig, ol, t)

    # ---- cane
    if sp["cane"] and pose in ("stand", "walk", "hold", "back") and not ghost:
        w = rig["arms"]["R"][2]
        gy = 0
        cv.drawLine(w[0], w[1], w[0] + 6, gy, S(ol, 14))
        cv.drawLine(w[0], w[1], w[0] + 6, gy, S("#7a5230", 7))
        cv.drawCircle(w[0], w[1], sp["hand"], F(skin))

    # ---- head
    _head(cv, sp, rig, P, face, t, mouth, seed, back)

    # ---- hand items
    if pose == "hold":
        a = rig["arms"]["R"][2]
        cv.save()
        cv.translate(a[0] - 6, a[1] - 16)
        cv.rotate(-8)
        cv.drawRoundRect(skia.Rect.MakeXYWH(-26, -64, 58, 92), 9, 9, F("#0d0f14"))
        cv.drawRoundRect(skia.Rect.MakeXYWH(-21, -58, 48, 78), 6, 6, F("#8fd0ff", 235))
        glow(cv, 0, -30, 130, "#9fd8ff", 40)
        cv.restore()
        _hand(cv, sp, a, skin, (0, -1))


def _torso(cv, sp, rig, P, pose, t, ol, standing_like):
    look, outfit = sp["look"], sp["outfit"]
    S_ = rig["S"]
    hip = rig["hip"]
    shL, shR, hpL, hpR = rig["shL"], rig["shR"], rig["hpL"], rig["hpR"]
    up, perp = rig["up"], rig["perp"]
    c1, c2, c3 = sp["c1"], sp["c2"], sp["c3"]
    sw, hw = sp["sw"], sp["hw"]
    br = rig["br"]
    top = lambda k, dy=0: (S_[0] + perp[0] * sw * k + up[0] * dy, S_[1] + perp[1] * sw * k + up[1] * dy)
    waistw = hw * (0.82 if sp["female"] else 1.02)
    mid = (hip[0] + up[0] * sp["T"] * 0.45, hip[1] + up[1] * sp["T"] * 0.45)
    wl = (mid[0] - perp[0] * waistw, mid[1] - perp[1] * waistw)
    wr = (mid[0] + perp[0] * waistw, mid[1] + perp[1] * waistw)
    neckc = (S_[0] + up[0] * 8, S_[1] + up[1] * 8)
    sk = sp["skin"]
    # neck first
    cv.drawLine(neckc[0], neckc[1], rig["head"][0], rig["head"][1] + sp["r"] * 0.5, S(ol, sp["r"] * 0.52 + OW))
    cv.drawLine(neckc[0], neckc[1], rig["head"][0], rig["head"][1] + sp["r"] * 0.5, S(sk if look != "ghost" else sp["skin"], sp["r"] * 0.52))

    def body_path(extra_hem=0.0, hem_w=1.0, lower=0.0):
        p = skia.Path()
        p.moveTo(*top(-1.02, -8))
        p.quadTo(*top(0, 14 + 3 * br), *top(1.02, -8))
        p.cubicTo(shR[0] + perp[0] * 6, shR[1] + 30, wr[0] + perp[0] * 4, wr[1] - 40, wr[0], wr[1])
        hr_ = (hip[0] + perp[0] * hw * 1.1 + up[0] * -extra_hem * 0, hip[1] + perp[1] * hw * 1.1)
        p.quadTo(wr[0] + perp[0] * 6, wr[1] + 25, hr_[0], hr_[1])
        hl_ = (hip[0] - perp[0] * hw * 1.1, hip[1] - perp[1] * hw * 1.1)
        p.lineTo(*hl_)
        p.quadTo(wl[0] - perp[0] * 6, wl[1] + 25, wl[0], wl[1])
        p.cubicTo(wl[0] - perp[0] * 4, wl[1] - 40, shL[0] - perp[0] * 6, shL[1] + 30, *top(-1.02, -8))
        p.close()
        return p

    rig["torso"] = body_path()

    def skirt(len_k, flare, col, edge, pleats=False):
        """Hanging garment from the hips: len in local units below the hip."""
        hemy = rig["hem_y"] if "hem_y" in rig else hip[1] + len_k
        sway = rig.get("sway", 0)
        wl_ = hw * 1.1
        pts = [(hip[0] - wl_, hip[1] - 4), (hip[0] + wl_, hip[1] - 4),
               (hip[0] + wl_ + flare + sway, hemy), (hip[0] - wl_ - flare + sway, hemy)]
        pth = skia.Path()
        pth.moveTo(*pts[0])
        pth.lineTo(*pts[1])
        pth.quadTo(hip[0] + wl_ + flare * 0.9 + sway * 0.6, (hip[1] + hemy) * 0.5, pts[2][0], pts[2][1])
        pth.quadTo(hip[0] + sway, hemy + 18 + 4 * math.sin(t * 2), pts[3][0], pts[3][1])
        pth.quadTo(hip[0] - wl_ - flare * 0.9 + sway * 0.6, (hip[1] + hemy) * 0.5, pts[0][0], pts[0][1])
        pth.close()
        cv.drawPath(pth, S(ol, OW))
        cv.drawPath(pth, F(col))
        cv.drawPath(pth, S(ol, OW))
        cv.drawPath(pth, F(col))
        # hem band
        if edge:
            cv.save()
            cv.clipPath(pth, doAntiAlias=True)
            cv.drawRect(skia.Rect.MakeLTRB(hip[0] - 400, hemy - 26, hip[0] + 400, hemy + 60), F(edge))
            cv.restore()
        if pleats:
            for k in (-0.55, -0.2, 0.15, 0.5):
                cv.drawLine(hip[0] + wl_ * k, hip[1] + 40, hip[0] + (wl_ + flare) * k * 1.1 + sway, hemy - 10, S(shade(col, -0.25), 4, 140))
        return pth

    ghost = look == "ghost"
    walkish = pose in ("walk", "run")
    phi = P.get("phi", 0)
    rig["sway"] = 14 * math.sin(phi) if walkish else 0
    ground_hem = -FOOT - 6
    # ---- bottom garment & upper garment per outfit
    if outfit == "gown":
        # floating long gown with ragged hem
        hemy = -4
        hl = hw * 1.1
        pth = skia.Path()
        pth.moveTo(hip[0] - hl, hip[1] - 4)
        pth.lineTo(hip[0] + hl, hip[1] - 4)
        n = 7
        for i in range(n + 1):
            u = i / n
            xx = hip[0] + hl * 1.8 * (1 - 2 * u) * -1
            yy = hemy + (30 if i % 2 else 0) + 18 * math.sin(t * 2.2 + i * 1.3)
            pth.lineTo(hip[0] + hl * 1.9 * (u * 2 - 1), yy)
        pth.close()
        # reorder so polygon is valid (right to left)
        pth = skia.Path()
        pth.moveTo(hip[0] - hl, hip[1] - 4)
        pth.lineTo(hip[0] + hl, hip[1] - 4)
        for i in range(n + 1):
            u = 1 - i / n
            yy = hemy + (34 if i % 2 else 0) + 20 * math.sin(t * 2.2 + i * 1.3)
            pth.quadTo(hip[0] + hl * 1.9 * (u * 2 - 1) + 14, (hip[1] + yy) / 2, hip[0] + hl * 1.9 * (u * 2 - 1), yy)
        pth.close()
        cv.drawPath(pth, F(c1))
        cv.drawPath(pth, S(shade(c1, -0.2), 4, 150))
        cv.drawPath(body_path(), F(c1))
        for k in (-0.5, 0, 0.5):
            cv.drawLine(hip[0] + hl * k, hip[1] + 50, hip[0] + hl * k * 1.7, hemy, S(c2, 5, 110))
        _neckline(cv, sp, rig, "#C9CFDC")
        return
    if outfit == "shadow":
        pth = body_path()
        cv.drawPath(pth, S(ol, 7))
        cv.drawPath(pth, F("#08080d"))
        # tattered cloak fringe from the hips
        for i in range(-3, 4):
            x0 = hip[0] + i * hw * 0.34
            cv.drawLine(x0, hip[1] - 10, x0 + 4 * math.sin(t * 2 + i), hip[1] + 120 + 24 * math.sin(t * 3 + i * 2), S("#08080d", 26))
        return
    if outfit in ("saree",):
        # petticoat skirt to ankle
        hemy = ground_hem if standing_like else hip[1] + 150
        rig["hem_y"] = hemy
        if standing_like:
            skirt(0, 52, c1, c2 if look != "woman_old" else c2, pleats=True)
        # blouse
        pth = body_path()
        blouse = c2 if look == "woman" else shade(c1, -0.2)
        cv.drawPath(pth, S(ol, OW))
        cv.drawPath(pth, F(c1))
        # draped pleats on the torso + pallu across the chest from left shoulder to right hip
        pal = skia.Path()
        pal.moveTo(*top(-1.05, -6))
        pal.lineTo(*top(-0.35, 6))
        pal.quadTo(S_[0] + perp[0] * sw * 0.6 - up[0] * 110, S_[1] - up[1] * 110 + 10, hpR[0] + perp[0] * 22, hpR[1] - 30 * up[1])
        pal.lineTo(hpR[0] + 6, hpR[1] + 130 + 6 * math.sin(t * 2))
        pal.lineTo(hip[0] - hw * 0.1, hip[1] + 140 + 6 * math.sin(t * 2 + 1))
        pal.lineTo(hip[0] - hw * 0.7, hip[1] + 20)
        pal.quadTo(shL[0] - 24, shL[1] + 120, shL[0] - 18, shL[1] + 30)
        pal.close()
        cv.save()
        cv.clipPath(pth, doAntiAlias=True)
        cv.drawPath(pal, F(c2))
        cv.drawLine(*top(-1.05, 0), hpR[0], hpR[1] - 20, S(c3, 8, 220))
        cv.drawLine(*top(-0.4, 6), hpR[0] + 10, hpR[1] - 26, S(c3, 6, 160))
        cv.restore()
        cv.drawPath(pth, S(ol, OW))
        # pallu hanging behind the left shoulder
        if look == "woman_old":
            pass
        _neckline(cv, sp, rig, shade(c1, -0.15))
        return
    if outfit in ("salwar", "frock") :
        long_len = 0.78 if outfit == "salwar" else 0.62
        k = rig.get("kurta_k", 1)
        pth = body_path()
        cv.drawPath(pth, S(ol, OW))
        cv.drawPath(pth, F(c1))
        # kurti skirt part (straight, to the knee)
        ln = sp["thigh"] * (long_len if standing_like else 0.3 if pose != "crouch" else 0.12)
        if outfit == "frock":
            flare = 52
        else:
            flare = 14
        hemy = hip[1] + ln + (sp["thigh"] * 0.1 if standing_like else 0)
        if pose == "sit":
            hemy = hip[1] + ln * 0.9
        rig["hem_y"] = hemy
        sk_col = c1
        skirt(0, flare, sk_col, c3 if outfit == "salwar" and look != "host" else (c2 if look != "host" else "#2A2630"))
        pth2 = body_path()
        cv.drawPath(pth2, F(c1))
        # dupatta: sash across both shoulders hanging in front
        dc = c2
        sashes = (-1, 1) if look != 'child' else ()
        if look == "host":
            dc = "#2A2630"
        for sgn in sashes:
            sh = shL if sgn < 0 else shR
            band = skia.Path()
            band.moveTo(sh[0] - sgn * 6, sh[1] - 12)
            band.lineTo(sh[0] + sgn * 36, sh[1] - 4)
            band.quadTo(sh[0] + sgn * 50, sh[1] + 160, sh[0] + sgn * 40 + 6 * math.sin(t * 2 + sgn), hip[1] + 60)
            band.lineTo(sh[0] - sgn * 12, hip[1] + 70)
            band.quadTo(sh[0] - sgn * 22, sh[1] + 150, sh[0] - sgn * 6, sh[1] - 12)
            cv.drawPath(band, S(ol, OW * 0.7))
            cv.drawPath(band, F(dc))
        # dupatta across the chest
        if sashes:
            ch = skia.Path()
            ch.moveTo(*top(-0.95, -6))
            ch.quadTo(*top(0, 120), *top(0.95, -6))
            ch.lineTo(*top(0.95, 38))
            ch.quadTo(*top(0, 160), *top(-0.95, 38))
            ch.close()
            cv.drawPath(ch, S(ol, OW * 0.7))
            cv.drawPath(ch, F(dc))
        if look == "host":
            # black strap lines as on the avatar tee
            cv.drawLine(*top(-0.58, 0), *top(-0.5, 70), S("#1E1A1C", 9))
            cv.drawLine(*top(0.58, 0), *top(0.5, 70), S("#1E1A1C", 9))
        _neckline(cv, sp, rig, shade(c1, -0.15))
        return
    # ---- men / children: kurta, shirt, vest, uniform
    if outfit == "kurta":
        ln = sp["thigh"] * (0.72 if standing_like else 0.34 if pose != "crouch" else 0.14)
        if pose == "sit":
            ln = sp["thigh"] * 0.3
        rig["hem_y"] = hip[1] + ln
        skirt(0, 18 if look != "child" else 12, c1, None)
        pth = body_path()
        cv.drawPath(pth, S(ol, OW))
        cv.drawPath(pth, F(c1))
        # placket + collar band
        cv.drawLine(*top(0, 12), hip[0], hip[1] + ln - 6, S(c2, 4, 180))
        for i in range(3):
            q = top(0, 40 + i * 50)
            cv.drawCircle(q[0], q[1], 4.5, F(c3 if c3 != "#888888" else "#E8DCC0"))
        _neckline(cv, sp, rig, shade(c1, -0.18), mandarin=True)
        return
    if outfit == "vest":
        ln = sp["thigh"] * (0.72 if standing_like else 0.34 if pose != "crouch" else 0.14)
        rig["hem_y"] = hip[1] + ln
        skirt(0, 18, c1, None)
        pth = body_path()
        cv.drawPath(pth, S(ol, OW))
        cv.drawPath(pth, F(c1))
        vest = sp["vest"] or "#2B3A55"
        vp = skia.Path()
        vp.moveTo(*top(-0.95, -2))
        vp.lineTo(*top(-0.3, 6))
        vp.lineTo(hip[0] - 4, hip[1] + 40)
        vp.lineTo(hip[0] - hw * 1.05, hip[1] + 40)
        vp.lineTo(*top(-0.95, 0))
        vp2 = skia.Path()
        vp2.moveTo(*top(0.95, -2))
        vp2.lineTo(*top(0.3, 6))
        vp2.lineTo(hip[0] + 4, hip[1] + 40)
        vp2.lineTo(hip[0] + hw * 1.05, hip[1] + 40)
        vp2.lineTo(*top(0.95, 0))
        for v in (vp, vp2):
            cv.drawPath(v, F(vest))
            cv.drawPath(v, S(ol, 5))
        _neckline(cv, sp, rig, shade(c1, -0.18), mandarin=True)
        return
    # shirt / uniform
    shirtc = c1 if outfit == "shirt" else "#F4F0E6"
    bottom = sp["legc"]
    pth = body_path()
    # tuck belt
    cv.drawPath(pth, S(ol, OW))
    cv.drawPath(pth, F(shirtc))
    bw = hw * 1.1
    belt = (hip[0] - perp[0] * bw, hip[1] - perp[1] * bw, hip[0] + perp[0] * bw, hip[1] + perp[1] * bw)
    cv.drawLine(belt[0], belt[1], belt[2], belt[3], S(bottom, 34))
    cv.drawLine(belt[0], belt[1] - 15, belt[2], belt[3] - 15, S("#3a2a1c", 8)) if False else None
    cv.drawLine(*top(0, 14), hip[0], hip[1], S(shade(shirtc, -0.25), 4, 190))
    for i in range(4):
        q = top(0, 34 + i * 55)
        cv.drawCircle(q[0], q[1], 4.2, F(shade(shirtc, -0.4)))
    if outfit == "uniform":
        tie = skia.Path()
        tp = top(0, 16)
        tie.moveTo(tp[0] - 9, tp[1])
        tie.lineTo(tp[0] + 9, tp[1])
        tie.lineTo(tp[0] + 12, tp[1] + 120)
        tie.lineTo(tp[0], tp[1] + 140)
        tie.lineTo(tp[0] - 12, tp[1] + 120)
        tie.close()
        cv.drawPath(tie, F("#8A1F2D"))
    _neckline(cv, sp, rig, shade(shirtc, -0.15), collar=True)


def _neckline(cv, sp, rig, col, mandarin=False, collar=False):
    S_ = rig["S"]
    up, perp = rig["up"], rig["perp"]
    sk = sp["skin"]
    w = sp["sw"] * (0.36 if not sp["female"] else 0.30)
    base = (S_[0] + up[0] * 2, S_[1] + up[1] * 2)
    if mandarin:
        p = skia.Path()
        p.moveTo(base[0] - perp[0] * w * 0.9, base[1] - perp[1] * w * 0.9 + 6)
        p.lineTo(base[0] + perp[0] * w * 0.9, base[1] + perp[1] * w * 0.9 + 6)
        p.lineTo(base[0] + perp[0] * w * 0.8 + up[0] * 16, base[1] + perp[1] * w * 0.8 + up[1] * 16)
        p.lineTo(base[0] - perp[0] * w * 0.8 + up[0] * 16, base[1] - perp[1] * w * 0.8 + up[1] * 16)
        p.close()
        cv.drawPath(p, F(col))
        cv.drawPath(p, S(OL, 4, 200))
        return
    # small round neckline revealing the throat
    p = skia.Path()
    p.moveTo(base[0] - perp[0] * w, base[1] - perp[1] * w - 4)
    p.quadTo(base[0] + up[0] * -30 + 0, base[1] + 34, base[0] + perp[0] * w, base[1] + perp[1] * w - 4)
    p.close()
    cv.drawPath(p, F(sk if not collar else sk))
    if collar:
        for s_ in (-1, 1):
            q = skia.Path()
            q.moveTo(base[0], base[1] + 28)
            q.lineTo(base[0] + s_ * w * 1.25, base[1] - 6)
            q.lineTo(base[0] + s_ * w * 1.5, base[1] + 30)
            q.close()
            cv.drawPath(q, F(col))
            cv.drawPath(q, S(OL, 3.5, 200))
    else:
        cv.drawPath(p, S(OL, 4, 120))


def _arms(cv, sp, rig, ol, t):
    look, outfit = sp["look"], sp["outfit"]
    skin = sp["skin"]
    c1 = sp["c1"]
    aw = sp["aw"]
    if outfit == "saree":
        sleeve = c1 if look == "woman_old" else sp["c2"] if look == "woman" else c1
        if look == "woman_old":
            sleeve = shade(c1, -0.2)
        sleeve_part = 0.62
    elif outfit in ("salwar", "frock"):
        sleeve = c1
        sleeve_part = 0.65 if look != "host" else 0.7
        if look == "host":
            sleeve_part = 0.7
    elif outfit == "gown":
        sleeve, sleeve_part = c1, 1.0
    elif outfit == "shadow":
        sleeve, sleeve_part = "#08080d", 1.0
    elif outfit == "uniform":
        sleeve, sleeve_part = "#F4F0E6", 1.0
    else:
        sleeve, sleeve_part = c1, 1.0
    if look == "child" and outfit == "frock":
        sleeve_part = 1.0
    order = ("L", "R")
    for key in order:
        sh, e, w = rig["arms"][key]
        w_up, w_lo = aw * 1.05, aw * 0.88
        if outfit == "shadow":
            w_up, w_lo = aw, aw * 0.8
        ws3 = [w_up * 1.12, (w_up + w_lo) / 2, w_lo * 0.85]
        if sleeve_part >= 1.0:
            _limb(cv, [sh, e, w], ws3, sleeve, ol)
        else:
            _limb(cv, [sh, e, w], ws3, skin, ol, sleeve_k=0.22, sleeve_col=sleeve)
        if rig.get("torso") is not None and outfit != "shadow":
            cv.save()
            cv.clipPath(rig["torso"], doAntiAlias=True)
            cv.drawCircle(sh[0], sh[1], ws3[0] / 2 + OW * 0.5, F(sleeve))
            cv.restore()
        dx, dy = w[0] - e[0], w[1] - e[1]
        n = math.hypot(dx, dy) or 1
        dr = (dx / n, dy / n)
        # bangles
        if sp["bangles"] and sleeve_part < 1.0 or (sp["bangles"] and look in ("woman", "woman_old") and sleeve_part < 1.0):
            for i, bc in enumerate(("#E8C468", "#D4A53A", "#E8C468")):
                q = (w[0] - dr[0] * (14 + i * 9), w[1] - dr[1] * (14 + i * 9))
                cv.drawCircle(q[0], q[1], aw * 0.52, S(bc, 5))
        if sp["look"] == "shadow":
            _hand(cv, sp, w, "#08080d", dr, claws=True, ol=ol)
        elif sp["look"] == "ghost":
            _hand(cv, sp, w, skin, dr, ol=shade(skin, -0.45))
        else:
            _hand(cv, sp, w, skin, dr, pointing=(key == "R" and rig["pointing"]), fist=rig["fist"])


# ------------------------------------------------------------------ hair & head
def _hair_back(cv, sp, rig, back, t):
    hs = sp["hstyle"]
    if hs in ("none", "bald", "short", "crop", "curly", "side", "bob_x"):
        return
    hc = rig["head"]
    r = sp["r"]
    hcol = sp["hair"]
    ol = "#000000" if sp["look"] != "ghost" else "#000000"
    S_ = rig["S"]
    w = r * 0.98
    sway = 6 * math.sin(t * 1.6)
    if hs in ("long", "host", "ghost"):
        length = (sp["T"] * 1.05 if hs == "host" else sp["T"] * 0.95 if hs == "long" else sp["T"] * 1.5)
        if hs == "ghost":
            length = sp["T"] * 1.6
        pts = [(hc[0] - w * 1.05, hc[1] - r * 0.3), (hc[0] - w * 1.2, hc[1] + r * 0.9),
               (hc[0] - w * 1.25 + sway * 0.4, hc[1] + r * 1.0 + length * 0.55),
               (hc[0] - w * 0.9 + sway, hc[1] + r * 1.0 + length),
               (hc[0] + w * 0.9 + sway, hc[1] + r * 1.0 + length),
               (hc[0] + w * 1.25 + sway * 0.4, hc[1] + r * 1.0 + length * 0.55),
               (hc[0] + w * 1.2, hc[1] + r * 0.9), (hc[0] + w * 1.05, hc[1] - r * 0.3),
               (hc[0], hc[1] - r * 1.12)]
        if hs == "host":   # sweep over shoulders to the waist, tapered ends
            pts = [(hc[0] - w * 1.0, hc[1] - r * 0.5), (hc[0] - w * 1.22, hc[1] + r * 0.7),
                   (hc[0] - w * 1.3, hc[1] + r * 1.0 + length * 0.4),
                   (hc[0] - w * 1.05 + sway, hc[1] + r * 1.0 + length * 0.95),
                   (hc[0] - w * 0.2 + sway, hc[1] + r * 1.0 + length * 0.9),
                   (hc[0] + w * 0.3 + sway, hc[1] + r * 1.0 + length * 0.97),
                   (hc[0] + w * 1.1 + sway, hc[1] + r * 1.0 + length * 0.9),
                   (hc[0] + w * 1.3, hc[1] + r * 1.0 + length * 0.4),
                   (hc[0] + w * 1.22, hc[1] + r * 0.7), (hc[0] + w * 1.0, hc[1] - r * 0.5),
                   (hc[0], hc[1] - r * 1.12)]
        pth = smooth(pts)
        cv.drawPath(pth, S("#0a0508", OW))
        cv.drawPath(pth, F(hcol))
        # sheen
        cv.drawLine(hc[0] - w * 0.9, hc[1] + r * 1.4, hc[0] - w * 0.95 + sway * 0.4, hc[1] + length * 0.7, S(shade(hcol, 0.18), 7, 150))
        cv.drawLine(hc[0] + w * 0.9, hc[1] + r * 1.4, hc[0] + w * 0.95 + sway * 0.4, hc[1] + length * 0.7, S(shade(hcol, 0.18), 7, 150))
    elif hs == "braid":
        # braid hangs down over the right shoulder (+x side) behind the arm
        x0 = hc[0] + w * 0.9
        y0 = hc[1] + r * 0.6
        n = 7
        for i in range(n):
            yy = y0 + i * (sp["T"] * 0.62 / n) * 1.0
            xx = x0 + 30 + 10 * math.sin(t * 1.5 - i * 0.5) * (i / n) + (i % 2) * 6 - 3
            cv.drawCircle(xx, yy, 24 - i * 1.5, F("#0a0508"))
            cv.drawCircle(xx, yy, 21 - i * 1.5, F(hcol))
        cv.drawCircle(x0 + 30 + 8, y0 + sp["T"] * 0.64, 12, F(sp["c1"] if sp["c1"] != "#888888" else "#B3263E"))
        pth = skia.Path()
        pth.addOval(skia.Rect.MakeXYWH(hc[0] - w * 1.05, hc[1] - r * 1.1, w * 2.1, r * 1.5))
        cv.drawPath(pth, S("#0a0508", OW))
        cv.drawPath(pth, F(hcol))
    elif hs in ("bun", "bun_grey"):
        bx, by = hc[0] + 4, hc[1] - r * 1.15
        cv.drawCircle(bx, by, r * 0.42, F("#0a0508"))
        cv.drawCircle(bx, by, r * 0.38, F(hcol))
        cv.drawCircle(bx - 6, by - 8, r * 0.14, F(shade(hcol, 0.2), 140))
        pth = skia.Path()
        pth.addOval(skia.Rect.MakeXYWH(hc[0] - w * 1.05, hc[1] - r * 1.1, w * 2.1, r * 1.5))
        cv.drawPath(pth, S("#0a0508", OW))
        cv.drawPath(pth, F(hcol))
    elif hs == "ponytail":
        x0 = hc[0] - w * 0.75
        y0 = hc[1] - r * 0.55
        pts = [(x0, y0), (x0 - 70 + sway, y0 + 70), (x0 - 110 + sway * 1.4, y0 + 190), (x0 - 70 + sway * 1.6, y0 + 280),
               (x0 - 20 + sway, y0 + 180), (x0 + 10, y0 + 60)]
        pth = smooth(pts)
        cv.drawPath(pth, S("#0a0508", OW))
        cv.drawPath(pth, F(hcol))
        cv.drawCircle(x0 + 2, y0 + 8, 12, F("#E85D75"))
    elif hs == "pigtails":
        for s_ in (-1, 1):
            x0 = hc[0] + s_ * w * 0.98
            y0 = hc[1] - r * 0.15
            pts = [(x0, y0), (x0 + s_ * 40, y0 + 40), (x0 + s_ * 52 + sway * s_ * 0.3, y0 + 130), (x0 + s_ * 20, y0 + 170),
                   (x0 - s_ * 6, y0 + 100)]
            pth = smooth(pts)
            cv.drawPath(pth, S("#0a0508", OW))
            cv.drawPath(pth, F(hcol))
            cv.drawCircle(x0, y0 - 2, 11, F("#F2B134"))
    elif hs == "bob":
        pth = skia.Path()
        pth.addRoundRect(skia.Rect.MakeXYWH(hc[0] - w * 1.12, hc[1] - r * 1.05, w * 2.24, r * 2.05), r * 0.7, r * 0.7)
        cv.drawPath(pth, S("#0a0508", OW))
        cv.drawPath(pth, F(hcol))


def _head(cv, sp, rig, P, face, t, mouth, seed, back):
    look = sp["look"]
    hc = rig["head"]
    r = sp["r"]
    skin, skin2 = sp["skin"], sp["skin2"]
    hs = sp["hstyle"]
    hcol = sp["hair"]
    ol = OL if look != "shadow" else "#2b2146"
    ghost = look == "ghost"
    cv.save()
    cv.translate(hc[0], hc[1])
    cv.rotate(rig["htilt"] + (P["tilt"] * 0.0))
    w = r * 0.95
    jaw = sp["jaw"]
    # ears
    if not back and look != "shadow":
        for s_ in (-1, 1):
            cv.drawCircle(s_ * w * 0.98, r * 0.12, r * 0.19 + OW * 0.4, F(ol))
            cv.drawCircle(s_ * w * 0.98, r * 0.12, r * 0.19, F(skin))
            if sp["earring"] and look != "child":
                cv.drawCircle(s_ * w * 1.0, r * 0.42, r * 0.07, F("#E8C468"))
                cv.drawCircle(s_ * w * 1.0, r * 0.42, r * 0.07, S(ol, 2.5))
    # head shape
    hp = skia.Path()
    hp.moveTo(0, -r * 1.02)
    hp.cubicTo(w * 0.62, -r * 1.02, w, -r * 0.62, w, -r * 0.02)
    hp.cubicTo(w, r * (0.52 + (0.38 - jaw) * 0.8), w * (0.58 - jaw * 0.35), r * 1.08, 0, r * 1.08)
    hp.cubicTo(-w * (0.58 - jaw * 0.35), r * 1.08, -w, r * (0.52 + (0.38 - jaw) * 0.8), -w, -r * 0.02)
    hp.cubicTo(-w, -r * 0.62, -w * 0.62, -r * 1.02, 0, -r * 1.02)
    hp.close()
    if look == "shadow":
        cv.drawPath(hp, S(ol, 7))
        cv.drawPath(hp, F("#08080d"))
        _shadow_face(cv, sp, face, t, mouth, r, w)
        cv.restore()
        return
    cv.drawPath(hp, S(ol, OW))
    cv.drawPath(hp, F(skin))
    # soft jaw/neck shading
    cv.save()
    cv.clipPath(hp, doAntiAlias=True)
    cv.drawOval(skia.Rect.MakeXYWH(-w * 1.2, r * 0.75, w * 2.4, r * 0.7), F(skin2, 70))
    cv.restore()
    if back:
        _hair_front(cv, sp, r, w, True)
        cv.restore()
        return
    fx = r * 0.07   # 3/4 view: features sit slightly toward the facing side
    _face(cv, sp, face, t, mouth, seed, r, w, fx, hp)
    _hair_front(cv, sp, r, w, False)
    if sp["cap"]:
        _cap(cv, sp, r, w)
    if sp["glasses"]:
        for s_ in (-1, 1):
            cv.drawCircle(fx + s_ * r * 0.4, r * 0.06, r * 0.27, S("#2a2530", 5))
        cv.drawLine(fx - r * 0.14, r * 0.04, fx + r * 0.14, r * 0.04, S("#2a2530", 4))
    cv.restore()


def _hair_front(cv, sp, r, w, back):
    hs, hcol = sp["hstyle"], sp["hair"]
    ol = "#0a0508"
    if hs in ("none",):
        return
    if hs == "ghost":
        # long black hair falling over the face, parted so the eyes show
        pts_l = [(-w * 1.05, -r * 0.7), (-w * 0.2, -r * 1.12), (-w * 0.05, -r * 0.5), (-w * 0.45, r * 0.2), (-w * 0.5, r * 1.1),
                 (-w * 1.15, r * 1.3), (-w * 1.2, 0)]
        pts_r = [(w * 1.05, -r * 0.7), (w * 0.2, -r * 1.12), (w * 0.05, -r * 0.5), (w * 0.45, r * 0.2), (w * 0.5, r * 1.1),
                 (w * 1.15, r * 1.3), (w * 1.2, 0)]
        for pts in (pts_l, pts_r):
            p = smooth(pts)
            cv.drawPath(p, F(hcol))
        return
    if hs == "bald":
        if back:
            return
        # white side hair above the ears
        for s_ in (-1, 1):
            p = smooth([(s_ * w * 0.98, -r * 0.35), (s_ * w * 0.8, -r * 0.55), (s_ * w * 0.88, r * 0.1), (s_ * w * 1.0, r * 0.05)])
            cv.drawPath(p, F(hcol))
        return
    top = skia.Path()
    k = 1.06
    if back:
        p = skia.Path()
        p.addOval(skia.Rect.MakeXYWH(-w * k, -r * 1.1, w * 2 * k, r * 1.9))
        cv.drawPath(p, S(ol, OW * 0.7))
        cv.drawPath(p, F(hcol))
        if hs in ("long", "host", "braid", "pigtails", "bob"):
            pass
        return
    ext = {"curly": 1.14, "crop": 1.02}.get(hs, 1.05)
    top.moveTo(-w * 1.03, r * 0.08)
    top.cubicTo(-w * 1.12 * ext, -r * 1.55 * ext, w * 1.12 * ext, -r * 1.55 * ext, w * 1.03, r * 0.08)
    if hs in ("side", "short", "crop", "curly", "bun_grey", "ponytail", "pigtails", "bob", "bun", "braid", "long", "host"):
        line = {
            "side": [(w * 0.95, -r * 0.15), (w * 0.62, -r * 0.62), (-w * 0.05, -r * 0.7), (-w * 0.6, -r * 0.5), (-w * 0.95, -r * 0.2)],
            "short": [(w * 0.95, -r * 0.2), (w * 0.55, -r * 0.55), (-w * 0.5, -r * 0.55), (-w * 0.95, -r * 0.2)],
            "crop": [(w * 0.95, -r * 0.25), (w * 0.55, -r * 0.68), (-w * 0.5, -r * 0.68), (-w * 0.95, -r * 0.25)],
            "curly": [(w * 0.95, -r * 0.1), (w * 0.55, -r * 0.5), (-w * 0.5, -r * 0.5), (-w * 0.95, -r * 0.1)],
            "bun_grey": "center", "bun": "center", "braid": "center", "long": "center", "ponytail": "center", "host": "side_fringe",
            "pigtails": "fringe", "bob": "fringe",
        }[hs]
        if line == "center":
            line = [(w * 0.98, r * 0.0), (w * 0.62, -r * 0.5), (w * 0.2, -r * 0.7), (0, -r * 0.72), (-w * 0.2, -r * 0.7), (-w * 0.62, -r * 0.5), (-w * 0.98, r * 0.0)]
        elif line == "side_fringe":
            line = [(w * 0.98, r * 0.15), (w * 0.7, -r * 0.4), (w * 0.2, -r * 0.7), (-w * 0.2, -r * 0.7), (-w * 0.65, -r * 0.35), (-w * 0.98, r * 0.15)]
        elif line == "fringe":
            line = [(w * 0.95, -r * 0.05), (w * 0.5, -r * 0.34), (0, -r * 0.3), (-w * 0.5, -r * 0.34), (-w * 0.95, -r * 0.05)]
        for q in line:
            top.lineTo(*q)
        top.close()
    cv.drawPath(top, S(ol, OW * 0.7))
    cv.drawPath(top, F(hcol))
    if hs == "curly":
        for i in range(-3, 4):
            cv.drawCircle(i * w * 0.3, -r * 1.0 + abs(i) * r * 0.12, r * 0.2, F(hcol))
    # parting / sheen
    if hs in ("bun", "bun_grey", "braid", "long", "ponytail"):
        cv.drawLine(0, -r * 1.0, 0, -r * 0.72, S("#00000", 3, 140)) if False else None
        cv.drawLine(0, -r * 1.0, 0, -r * 0.74, S(shade(hcol, -0.5), 3, 160))
    cv.drawLine(-w * 0.45, -r * 0.95, w * 0.25, -r * 1.0, S(shade(hcol, 0.22), 6, 120))


def _cap(cv, sp, r, w):
    col = "#F2EEE4" if sp["look"] in ("man_old", "man") else "#E9E4D6"
    p = skia.Path()
    p.moveTo(-w * 1.02, -r * 0.35)
    p.lineTo(-w * 0.8, -r * 0.98)
    p.quadTo(0, -r * 1.35, w * 0.8, -r * 0.98)
    p.lineTo(w * 1.02, -r * 0.35)
    p.quadTo(0, -r * 0.55, -w * 1.02, -r * 0.35)
    p.close()
    cv.drawPath(p, F(col))
    cv.drawPath(p, S(OL, 6))


# face parameters: brow raise, brow tilt (inner up +), eye open, lid cover, mouth curve, mouth open base, asym
FACEP = {
    "neutral":   dict(raise_=0.0, tilt=0.0, eo=1.0, lid=0.0, curve=0.06, mo=0.0, asym=0.0, round_=0.0, teeth=False),
    "scared":    dict(raise_=0.22, tilt=0.7, eo=1.28, lid=0.0, curve=-0.18, mo=0.32, asym=0.0, round_=0.35, teeth=False),
    "surprised": dict(raise_=0.4, tilt=0.0, eo=1.34, lid=0.0, curve=0.0, mo=0.55, asym=0.0, round_=0.75, teeth=False),
    "happy":     dict(raise_=0.1, tilt=0.0, eo=0.82, lid=0.0, curve=0.62, mo=0.2, asym=0.0, round_=0.0, teeth=True),
    "angry":     dict(raise_=-0.1, tilt=-0.85, eo=0.85, lid=0.2, curve=-0.35, mo=0.12, asym=0.0, round_=0.0, teeth=True),
    "sad":       dict(raise_=0.05, tilt=0.8, eo=0.85, lid=0.18, curve=-0.42, mo=0.0, asym=0.0, round_=0.0, teeth=False),
    "serious":   dict(raise_=-0.05, tilt=-0.25, eo=0.88, lid=0.14, curve=-0.02, mo=0.0, asym=0.0, round_=0.0, teeth=False),
    "sly":       dict(raise_=0.0, tilt=-0.2, eo=0.8, lid=0.42, curve=0.4, mo=0.0, asym=0.6, round_=0.0, teeth=False),
}


def _gaze(t, seed, face, pose_peek=False):
    n = int(t * 0.55 + noise(seed, 7) * 9)
    fr = (t * 0.55 + noise(seed, 7) * 9) % 1.0
    k = ease(fr * 6)
    def tgt(i):
        return ((noise(seed, 100 + i) - 0.5) * 1.5, (noise(seed, 200 + i) - 0.5) * 0.9)
    a, b = tgt(n - 1), tgt(n)
    gx, gy = lerp(a[0], b[0], k), lerp(a[1], b[1], k)
    if face == "scared":
        gx = math.sin(t * 2.6) * 0.9
        gy = -0.1
    elif face in ("serious", "angry"):
        gx, gy = gx * 0.2, gy * 0.2
    return gx * 0.8, gy * 0.8


def _face(cv, sp, face, t, mouth, seed, r, w, fx, hp):
    look = sp["look"]
    fp = FACEP.get(face, FACEP["neutral"])
    skin, skin2 = sp["skin"], sp["skin2"]
    child = look == "child"
    ghost = look == "ghost"
    # blink
    bp = (t + noise(seed, 8) * 4.0) % (3.2 + noise(seed, 9) * 1.5)
    blink = 1.0
    if bp < 0.16:
        blink = abs(bp - 0.08) / 0.08
        blink = clamp(blink, 0.05, 1.0)
    gx, gy = _gaze(t, hsh(seed), face)
    ex = r * (0.40 if not child else 0.42)
    ey = r * (0.06 if not child else 0.12)
    ew = r * (0.25 if not child else 0.3)
    eh = r * (0.24 if not child else 0.3) * fp["eo"] * (1.0 if sp["look"] != "woman" else 1.05)
    ehh = max(eh * blink, 1.5)
    ol = OL
    # blush
    if face in ("happy", "scared", "sly") or child or sp["female"]:
        a = 70 if face == "happy" else 38
        for s_ in (-1, 1):
            cv.drawOval(skia.Rect.MakeXYWH(fx + s_ * r * 0.55 - r * 0.2, r * 0.38, r * 0.4, r * 0.2), F("#E56B6F", a))
    if ghost:
        a = 60
    # eyes
    for s_ in (-1, 1):
        cx = fx + s_ * ex
        eye = skia.Path()
        eye.addOval(skia.Rect.MakeXYWH(cx - ew, ey - ehh, ew * 2, ehh * 2))
        if ghost:
            cv.drawPath(eye, F("#05050a"))
            glow(cv, cx, ey, ew * 2.2, "#bfe6ff", 90)
            cv.drawCircle(cx + gx * ew * 0.3, ey + gy * ehh * 0.3, ew * 0.38, F("#e8f6ff", 230))
            continue
        cv.drawPath(eye, F("#FBF7EE"))
        cv.save()
        cv.clipPath(eye, doAntiAlias=True)
        irr = min(ew * 0.72, ehh * 1.05 if blink > 0.8 else ehh)
        irr = ew * 0.62 * (0.8 if face == "scared" else 1.0) * (1.05 if child else 1.0)
        ix = cx + gx * (ew - irr) * 0.9 + fx * 0.0
        iy = ey + gy * (ehh - irr * 0.3) * 0.5
        cv.drawCircle(ix, iy, irr, F(sp["iris"]))
        cv.drawCircle(ix, iy, irr * (0.5 if face != "scared" else 0.32), F("#0b0708"))
        cv.drawCircle(ix - irr * 0.3, iy - irr * 0.35, irr * 0.24, F("#FFFFFF", 235))
        # lid cover
        lid = fp["lid"] + (1 - blink) * 0.0
        tl = fp["tilt"]
        inner_y = ey - ehh + 2 * ehh * (lid - tl * 0.18)
        outer_y = ey - ehh + 2 * ehh * (lid + tl * 0.18)
        if face == "sly":
            outer_y = inner_y
        yin = inner_y
        yout = outer_y
        xin = cx - s_ * ew * 1.2
        xout = cx + s_ * ew * 1.2
        cover = poly([(cx - ew * 1.3, ey - ehh * 2), (cx + ew * 1.3, ey - ehh * 2), (xout if True else 0, yout), (xin, yin)])
        # outer corner is away from face centre
        xout = cx + s_ * ew * 1.3
        xin = cx - s_ * ew * 1.3
        cover = poly([(xin, ey - ehh * 2), (xout, ey - ehh * 2), (xout, yout), (xin, yin)])
        if lid > 0.01 or abs(tl) > 0.01:
            cv.drawPath(cover, F(skin))
            cv.drawLine(xin, yin, xout, yout, S(ol, 5))
        cv.restore()
        cv.drawPath(eye, S(ol, 4.2))
        # upper lid line + lashes
        up = skia.Path()
        up.moveTo(cx - ew, ey)
        up.quadTo(cx, ey - ehh * 1.45, cx + ew, ey)
        cv.drawPath(up, S(ol, 6.2 if sp["lashes"] else 5))
        if sp["lashes"]:
            cv.drawLine(cx + s_ * ew, ey, cx + s_ * (ew + r * 0.12), ey - r * 0.1, S(ol, 5.5))
    # eyebrows
    bcol = sp["hair"] if look != "man_old" and look != "woman_old" else "#B8B4AC"
    if ghost:
        bcol = "#0b0a10"
    by = -r * 0.34 - fp["raise_"] * r * 0.28 - (1 - blink) * 2
    bwid = r * (0.3 if not sp["female"] else 0.27)
    bth = r * (0.13 if not sp["female"] else 0.08)
    if child:
        bth = r * 0.07
    for s_ in (-1, 1):
        cx = fx + s_ * ex
        inner = (cx - s_ * bwid, by - fp["tilt"] * r * 0.13)
        outer = (cx + s_ * bwid * 1.05, by + fp["tilt"] * r * 0.09)
        if face == "sly" and s_ == 1:
            inner = (inner[0], inner[1] - r * 0.1)
            outer = (outer[0], outer[1] - r * 0.14)
        mid = ((inner[0] + outer[0]) / 2, min(inner[1], outer[1]) - r * 0.05)
        bp_ = skia.Path()
        bp_.moveTo(*inner)
        bp_.quadTo(mid[0], mid[1], *outer)
        cv.drawPath(bp_, S(bcol, bth))
    # nose
    nz = skia.Path()
    nz.moveTo(fx + r * 0.02, r * 0.14)
    nz.quadTo(fx + r * 0.1, r * 0.42, fx - r * 0.02, r * 0.42)
    nz.quadTo(fx + r * 0.02, r * 0.45, fx + r * 0.1, r * 0.4)
    cv.drawPath(nz, S(shade(skin, -0.38), 4.5 if not child else 3.5))
    if sp.get("mark"):
        cv.drawCircle(fx - r * 0.5, r * 0.5, r * 0.032, F("#6a3f2c"))
    if sp["bindi"]:
        cv.drawCircle(fx, -r * 0.4 if not child else -r * 0.35, r * 0.055, F(sp["bindic"]))
    # wrinkles
    if sp["wrinkles"]:
        for s_ in (-1, 1):
            cv.drawLine(fx + s_ * r * 0.62, r * 0.28, fx + s_ * r * 0.74, r * 0.36, S(skin2, 3, 200))
            cv.drawLine(fx + s_ * r * 0.3, r * 0.54, fx + s_ * r * 0.4, r * 0.8, S(skin2, 3, 170))
        for i in (-1, 0, 1):
            cv.drawLine(fx + i * r * 0.28 - r * 0.1, -r * 0.62, fx + i * r * 0.28 + r * 0.1, -r * 0.62, S(skin2, 3, 130))
    # mouth
    _mouth(cv, sp, fp, mouth, face, r, w, fx, t)
    # moustache / beard
    if sp["mustache"]:
        mu = skia.Path()
        my = r * 0.5
        mu.moveTo(fx, my - r * 0.02)
        mu.quadTo(fx + r * 0.2, my - r * 0.16, fx + r * 0.46, my + r * 0.08)
        mu.quadTo(fx + r * 0.24, my + r * 0.02, fx, my + r * 0.1)
        mu.quadTo(fx - r * 0.24, my + r * 0.02, fx - r * 0.46, my + r * 0.08)
        mu.quadTo(fx - r * 0.2, my - r * 0.16, fx, my - r * 0.02)
        mu.close()
        mc = sp["hair"]
        cv.drawPath(mu, F(mc))
        cv.drawPath(mu, S("#0a0508", 3, 200))
    # extras
    if face == "scared":
        d = (t * 1.3) % 1.0
        cv.save()
        cv.translate(fx + w * 0.78, -r * 0.5 + d * r * 0.5)
        dp = skia.Path()
        dp.moveTo(0, -r * 0.12)
        dp.quadTo(r * 0.1, r * 0.04, 0, r * 0.1)
        dp.quadTo(-r * 0.1, r * 0.04, 0, -r * 0.12)
        cv.drawPath(dp, F("#8fd0ff", int(230 * (1 - d * 0.5))))
        cv.drawPath(dp, S(OL, 2.5, 150))
        cv.restore()
    elif face == "sad":
        d = (t * 0.7) % 1.0
        cv.drawOval(skia.Rect.MakeXYWH(fx - ex - r * 0.04, ey + eh * 0.9 + d * r * 0.55, r * 0.09, r * 0.14), F("#8fd0ff", int(220 * (1 - d))))
    elif face == "angry":
        # vein mark on the forehead
        cv.drawLine(fx + r * 0.62, -r * 0.7, fx + r * 0.78, -r * 0.62, S("#D23A3A", 4))
        cv.drawLine(fx + r * 0.62, -r * 0.58, fx + r * 0.78, -r * 0.66, S("#D23A3A", 4))
    if sp["lashes"] is False and False:
        pass
    # beard stubble
    if sp["beard"]:
        bp_ = skia.Path()
        bp_.moveTo(-w * 0.92, r * 0.2)
        bp_.quadTo(-w * 0.95, r * 1.1, 0, r * 1.1)
        bp_.quadTo(w * 0.95, r * 1.1, w * 0.92, r * 0.2)
        bp_.quadTo(w * 0.6, r * 0.75, fx, r * 0.72)
        bp_.quadTo(-w * 0.6, r * 0.75, -w * 0.92, r * 0.2)
        bp_.close()
        cv.drawPath(bp_, F(sp["hair"], 235 if sp["look"] != "man_old" else 245))


def _mouth(cv, sp, fp, mouth, face, r, w, fx, t):
    my = r * 0.64 if sp["look"] != "child" else r * 0.6
    base_w = r * (0.27 if sp["look"] != "child" else 0.22)
    mo = clamp(fp["mo"] + mouth * (0.95 - fp["mo"] * 0.5))
    ww = base_w * (1.0 - 0.3 * fp["round_"] * (1 - mouth * 0.3))
    cu = fp["curve"]
    asym = fp["asym"]
    ol = OL
    if sp["look"] == "ghost":
        ol = "#0b0a10"
    cl = (fx - ww, my - cu * r * 0.14 + asym * r * 0.05)
    cr = (fx + ww + asym * r * 0.06, my - cu * r * 0.14 - asym * r * 0.1)
    ctop = (fx, my + cu * r * 0.3 - mo * r * 0.04)
    hk = 0.84 - 0.34 * fp["round_"]
    cbot = (fx, my + cu * r * 0.3 + mo * r * hk)
    if mo > 0.05:
        cav = skia.Path()
        cav.moveTo(*cl)
        cav.quadTo(ctop[0], ctop[1], *cr)
        cav.quadTo(cbot[0] + (0 if fp["round_"] < 0.3 else 0), cbot[1] + mo * r * (0.35 - 0.2 * fp["round_"]), *cl)
        cav.close()
        cv.drawPath(cav, F("#2a0a10" if sp["look"] != "ghost" else "#000000"))
        cv.save()
        cv.clipPath(cav, doAntiAlias=True)
        if fp["teeth"] or mo > 0.38 and face not in ("surprised", "scared"):
            cv.drawRect(skia.Rect.MakeLTRB(fx - ww, my - r * 0.3, fx + ww, ctop[1] + (cbot[1] - ctop[1]) * 0.28 + r * 0.04), F("#FBF7EE"))
        cv.drawOval(skia.Rect.MakeXYWH(fx - ww * 0.55, cbot[1] - r * 0.02, ww * 1.1, r * 0.34), F("#D8606B"))
        cv.restore()
        cv.drawPath(cav, S(ol, 4.2))
        if sp["lipcol"]:
            lp = skia.Path()
            lp.moveTo(*cl)
            lp.quadTo(ctop[0], ctop[1], *cr)
            cv.drawPath(lp, S(sp["lip"], 6.5))
    else:
        lp = skia.Path()
        lp.moveTo(*cl)
        lp.quadTo(ctop[0], ctop[1] + cu * r * 0.1, *cr)
        if sp["lipcol"]:
            cv.drawPath(lp, S(sp["lip"], 9))
        cv.drawPath(lp, S(ol, 4.2))


def _shadow_face(cv, sp, face, t, mouth, r, w):
    fp = FACEP.get(face, FACEP["neutral"])
    flick = 0.85 + 0.15 * math.sin(t * 9)
    for s_ in (-1, 1):
        cx, cy = s_ * r * 0.38, -r * 0.02
        glow(cv, cx, cy, r * 0.75, "#ff3b2f", int(110 * flick))
        sl = skia.Path()
        eh = r * 0.17 * min(fp["eo"], 1.2)
        tl = fp["tilt"]
        sl.moveTo(cx - s_ * r * 0.26, cy + eh * 0.2 + s_ * 0 + tl * 0)
        sl.quadTo(cx, cy - eh * 1.6 + (-tl * r * 0.1 if face == "angry" else 0), cx + s_ * r * 0.26, cy - r * 0.04 - (tl * r * 0.12))
        sl.quadTo(cx, cy + eh * 1.3, cx - s_ * r * 0.26, cy + eh * 0.2)
        cv.drawPath(sl, F("#fff2d8"))
        cv.drawPath(sl, S("#ff5a3c", 2, 200))
    if mouth > 0.12 or face in ("angry", "happy", "sly"):
        m = clamp(mouth + 0.15)
        mp = skia.Path()
        mp.moveTo(-r * 0.4, r * 0.55)
        for i in range(1, 6):
            mp.lineTo(-r * 0.4 + i * r * 0.16, r * 0.55 + (r * 0.08 if i % 2 else 0) + m * r * 0.18)
        cv.drawPath(mp, S("#f4efe6", 4, 200))

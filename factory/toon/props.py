"""Animated cartoon props drawn in code (skia). Flat vector, soft gradients, dark outlines.

Every prop is designed in a local box 200 units wide (origin = box centre) and scaled to the
requested pixel width.  GROUND props receive their bottom-centre (y = bottom edge).
Anything on a paper/screen carries only English text or neutral squiggles.
"""
import math
import random

import skia

OLC = 0xFF15111F
OW = 2.4
PI = math.pi

_R = {}
GROUND = set()


# --------------------------------------------------------------------------- helpers
def col(v, a=None):
    if isinstance(v, int):
        c = v
    else:
        s = v.lstrip('#')
        c = int(s, 16) if len(s) == 8 else 0xFF000000 | int(s, 16)
    if a is not None:
        c = (int(max(0.0, min(1.0, a)) * 255) << 24) | (c & 0xFFFFFF)
    return c


def _fill(f, x0, y0, x1, y1, al=1.0):
    p = skia.Paint(AntiAlias=True)
    if isinstance(f, (tuple, list)):
        if len(f) == 3:   # horizontal gradient
            p.setShader(skia.GradientShader.MakeLinear([(x0, 0), (x1, 0)], [col(f[0]), col(f[1])]))
        else:
            p.setShader(skia.GradientShader.MakeLinear([(0, y0), (0, y1)], [col(f[0]), col(f[1])]))
    else:
        p.setColor(col(f))
    if al < 1.0:
        p.setAlphaf(al)
    return p


def _ol(w=OW, c=OLC, al=1.0):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w, Color=col(c),
                   StrokeJoin=skia.Paint.kRound_Join, StrokeCap=skia.Paint.kRound_Cap)
    if al < 1.0:
        p.setAlphaf(al)
    return p


def rr(c, x, y, w, h, f, r=0, ol=OW, al=1.0):
    rect = skia.Rect.MakeXYWH(x, y, w, h)
    if f is not None:
        c.drawRoundRect(rect, r, r, _fill(f, x, y, x + w, y + h, al))
    if ol:
        c.drawRoundRect(rect, r, r, _ol(ol, al=al))


def el(c, cx, cy, rx, ry, f, ol=OW, al=1.0):
    rect = skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry)
    if f is not None:
        c.drawOval(rect, _fill(f, cx - rx, cy - ry, cx + rx, cy + ry, al))
    if ol:
        c.drawOval(rect, _ol(ol, al=al))


def _poly_path(pts, close=True):
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    if close:
        p.close()
    return p


def pg(c, pts, f, ol=OW, close=True, al=1.0):
    p = _poly_path(pts, close)
    pth(c, p, f, ol, al, pts)


def pth(c, path, f, ol=OW, al=1.0, pts=None):
    if f is not None:
        b = path.getBounds()
        c.drawPath(path, _fill(f, b.left(), b.top(), b.right(), b.bottom(), al))
    if ol:
        c.drawPath(path, _ol(ol, al=al))


def sp(pts, close=False):
    """Smooth path through points (quadratics through midpoints)."""
    p = skia.Path()
    n = len(pts)
    if n < 3:
        return _poly_path(pts, close)
    if close:
        m0 = ((pts[-1][0] + pts[0][0]) / 2, (pts[-1][1] + pts[0][1]) / 2)
        p.moveTo(*m0)
        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]
            p.quadTo(a[0], a[1], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        p.close()
    else:
        p.moveTo(*pts[0])
        for i in range(1, n - 1):
            a = pts[i]
            b = pts[i + 1]
            p.quadTo(a[0], a[1], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        p.lineTo(*pts[-1])
    return p


def ln(c, x1, y1, x2, y2, color, w=2.0, al=1.0):
    p = _ol(w, color, al)
    c.drawLine(x1, y1, x2, y2, p)


def strokep(c, path, color, w=2.0, al=1.0):
    c.drawPath(path, _ol(w, color, al))


def glow(c, x, y, r, color, al=1.0):
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeRadial((x, y), max(r, 0.1), [col(color, al), col(color, al * 0.35), col(color, 0)],
                                               [0.0, 0.45, 1.0]))
    c.drawCircle(x, y, r, p)


def shadow(c, cx, cy, rx, ry, al=0.35):
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeRadial((cx, cy), rx, [col(0xFF000000, al), col(0xFF000000, 0)], [0.2, 1.0]))
    c.save()
    c.translate(cx, cy)
    c.scale(1.0, ry / rx)
    c.translate(-cx, -cy)
    c.drawCircle(cx, cy, rx, p)
    c.restore()


_FONTS = {}


def _font(size, bold, face='Arial'):
    k = (round(size * 4), bold, face)
    f = _FONTS.get(k)
    if f is None:
        try:
            tf = skia.Typeface(face, skia.FontStyle.Bold() if bold else skia.FontStyle.Normal())
        except Exception:
            tf = skia.Typeface.MakeDefault()
        f = skia.Font(tf, size)
        f.setSubpixel(True)
        _FONTS[k] = f
    return f


def txt(c, s, x, y, size, color='ffffff', bold=True, al='c', a=1.0, face='Arial'):
    f = _font(size, bold, face)
    w = f.measureText(s)
    if al == 'c':
        x -= w / 2
    elif al == 'r':
        x -= w
    c.drawString(s, x, y, f, skia.Paint(AntiAlias=True, Color=col(color, a)))


def squig(c, x, y, w, color='3b3550', sw=1.6, seed=0, al=1.0, gap=True):
    """Neutral handwriting-like squiggle line."""
    r = random.Random(seed * 131 + int(w))
    p = skia.Path()
    cx = x
    p.moveTo(cx, y)
    while cx < x + w - 2:
        seg = r.uniform(3.5, 8)
        if gap and r.random() < 0.16:
            cx += r.uniform(3, 6)
            p.moveTo(cx, y)
            continue
        nx = min(cx + seg, x + w)
        p.quadTo((cx + nx) / 2, y + r.uniform(-3.4, 3.4), nx, y + r.uniform(-1.2, 1.2))
        cx = nx
    c.drawPath(p, _ol(sw, color, al))


def lines_block(c, x, y, w, n, step, color='3b3550', sw=1.5, seed=0, al=1.0, last=0.6):
    for i in range(n):
        ww = w * (last if i == n - 1 else 1.0)
        squig(c, x, y + i * step, ww, color, sw, seed + i, al)


def wheel(c, cx, cy, r, t, sp_=1.4, tire='1b1823', rim=('d6dbe5', '8e96a6'), spokes=6, hub=0.2):
    el(c, cx, cy, r, r, tire)
    el(c, cx, cy, r * 0.66, r * 0.66, rim, ol=1.4)
    c.save()
    c.translate(cx, cy)
    c.rotate(math.degrees(t * sp_ * 2 * PI))
    for i in range(spokes):
        a = i * 2 * PI / spokes
        ln(c, 0, 0, math.cos(a) * r * 0.6, math.sin(a) * r * 0.6, '5b6171', max(1.2, r * 0.07))
    c.restore()
    el(c, cx, cy, r * hub, r * hub, ('9aa1b0', '5b6171'), ol=1.4)


def spoked(c, cx, cy, r, t, sp_=1.0, n=14, color='cfd3dc'):
    el(c, cx, cy, r, r, None, ol=3.2)
    c.drawCircle(cx, cy, r, _ol(2.2, '2b2735'))
    c.save()
    c.translate(cx, cy)
    c.rotate(math.degrees(t * sp_ * 2 * PI))
    for i in range(n):
        a = i * 2 * PI / n
        ln(c, 0, 0, math.cos(a) * r * 0.97, math.sin(a) * r * 0.97, color, 0.9)
    c.restore()
    el(c, cx, cy, 3, 3, '8a8f9c', ol=1.2)


def flick(t, seed=0, f=1.0):
    """Smooth flicker value 0..1 (no hard changes)."""
    s = seed * 1.7
    return 0.5 + 0.22 * math.sin(t * 9.1 * f + s) + 0.16 * math.sin(t * 15.7 * f + s * 2.3) + 0.12 * math.sin(t * 4.3 * f + s * 0.7)


def prop(name, H, ground=False, *alias):
    def deco(fn):
        for n in (name,) + alias:
            _R[n] = (fn, H, ground)
            if ground:
                GROUND.add(n)
        return fn
    return deco


# --------------------------------------------------------------------------- vehicles
@prop('bus', 112, True)
def _bus(c, t, sd):
    shadow(c, 0, 56, 100, 7, 0.4)
    bob = math.sin(t * 21) * 0.6
    c.save()
    c.translate(0, bob)
    # body
    rr(c, -98, -48, 196, 80, ('ef6a45', 'b02e1d'), 10)
    rr(c, -97, -8, 194, 11, 'f6e7bd', 0, ol=1.2)
    rr(c, -97, 3, 194, 5, '8c1d14', 0, ol=0)
    # roof rack and light
    rr(c, -80, -53, 130, 5, '3a3544', 2, ol=1.5)
    for i in range(6):
        ln(c, -76 + i * 24, -53, -76 + i * 24, -48, '15111f', 1.4)
    # windows
    for i in range(6):
        x = -90 + i * 21
        rr(c, x, -40, 17, 25, ('3a5878', '16253b'), 3, ol=1.8)
        pg(c, [(x + 2, -38), (x + 9, -38), (x + 3, -17), (x + 2, -17)], 'ffffff', ol=0, al=0.18)
    # glimpse of a pale face in one window (spooky) - subtle
    f = 0.18 + 0.14 * math.sin(t * 0.9)
    el(c, -90 + 2 * 21 + 8.5, -27, 4.2, 5.2, 'e9e5f2', ol=0, al=f)
    pg(c, [(66, -41), (95, -41), (98, -12), (66, -12)], ('3d6182', '16253b'), ol=2)
    pg(c, [(69, -39), (78, -39), (70, -14), (68, -14)], 'ffffff', ol=0, al=0.18)
    rr(c, 30, -40, 28, 32, ('8ea0b5', '3f4f66'), 3, ol=1.8)    # door
    ln(c, 44, -40, 44, -8, '15111f', 1.4)
    rr(c, 66, -52, 28, 8, '141218', 2, ol=1.5)
    txt(c, 'EXPRESS', 80, -45.6, 6.0, 'ffd25a')
    # lights / bumpers
    glow(c, 98, 14, 20, 'fff0a8', 0.7)
    el(c, 95, 14, 5, 4.2, 'fff6c8', ol=1.6)
    el(c, -96, 14, 3.6, 4.5, 'ff3b30', ol=1.4)
    rr(c, -101, 25, 203, 8, ('8d93a0', '555b69'), 3, ol=1.8)
    txt(c, 'CITY BUS', -8, 21, 11, 'fff3d6')
    # wheels
    for wx in (-58, 56):
        el(c, wx, 39, 21, 21, '0d0b13', ol=0)
        wheel(c, wx, 39, 17, t, 1.3)
    c.restore()


@prop('car', 86, True)
def _car(c, t, sd):
    shadow(c, 0, 43, 98, 6, 0.4)
    bob = math.sin(t * 24) * 0.5
    c.save()
    c.translate(0, bob)
    body = [(-98, 10), (-98, -6), (-72, -11), (-50, -33), (28, -33), (60, -9), (96, -4), (99, 12), (95, 28), (-95, 28)]
    pth(c, sp(body, True), ('4f6fb5', '263a78'), OW)
    pg(c, [(-46, -29), (-4, -29), (-4, -9), (-64, -9)], ('3a5878', '16253b'), ol=1.8)
    pg(c, [(2, -29), (26, -29), (50, -9), (2, -9)], ('3a5878', '16253b'), ol=1.8)
    pg(c, [(-40, -27), (-26, -27), (-48, -11), (-58, -11)], 'ffffff', ol=0, al=0.2)
    ln(c, -2, -30, -2, 8, '15111f', 1.6)
    ln(c, -100, 14, 98, 14, '1c2a5a', 1.2)
    rr(c, 8, -1, 10, 3, 'cdd2dc', 1, ol=1.2)
    glow(c, 98, 8, 22, 'fff0a8', 0.75)
    el(c, 93, 8, 6, 4.5, 'fff6c8', ol=1.6)
    rr(c, -99, 4, 6, 9, 'ff3b30', 2, ol=1.3)
    rr(c, -100, 22, 202, 7, ('9097a3', '5a606d'), 3, ol=1.6)
    for wx in (-58, 58):
        el(c, wx, 28, 18.5, 18.5, '0d0b13', ol=0)
        wheel(c, wx, 28, 15, t, 1.5, spokes=5)
    c.restore()


@prop('ambulance', 104, True)
def _ambulance(c, t, sd):
    shadow(c, 0, 52, 100, 7, 0.4)
    bob = math.sin(t * 22) * 0.5
    c.save()
    c.translate(0, bob)
    rr(c, -98, -50, 132, 84, ('ffffff', 'cfd5e0'), 7)
    pg(c, [(34, -26), (64, -26), (92, -2), (99, 4), (99, 32), (34, 32)], ('fdfdff', 'c3cad8'), ol=2.4)
    pg(c, [(40, -21), (62, -21), (84, -3), (40, -3)], ('3d6182', '16253b'), ol=1.8)
    rr(c, -98, 6, 197, 8, 'd2332b', 0, ol=1.6)
    el(c, -34, -20, 21, 21, 'ffffff', ol=2.0)
    rr(c, -41.5, -35, 15, 30, 'd2332b', 3, ol=1.6)
    rr(c, -49, -27.5, 30, 15, 'd2332b', 3, ol=1.6)
    txt(c, 'AMBULANCE', -34, 22, 10, 'd2332b')
    rr(c, -92, -34, 36, 6, 'cdd3df', 0, ol=0)
    pulse = 0.5 + 0.5 * math.sin(t * 3.0)
    rr(c, -16, -58, 22, 9, ('aab3c4', '737c8d'), 3, ol=1.6)
    glow(c, -10, -55, 26, 'ff2a2a', 0.15 + 0.6 * pulse)
    glow(c, 2, -55, 26, '2a6bff', 0.15 + 0.6 * (1 - pulse))
    el(c, -9, -54, 5, 3.5, ('ff6b6b', 'd01010'), ol=1.2, al=0.55 + 0.45 * pulse)
    el(c, 2, -54, 5, 3.5, ('7aa8ff', '1040d0'), ol=1.2, al=0.55 + 0.45 * (1 - pulse))
    glow(c, 99, 22, 20, 'fff0a8', 0.7)
    el(c, 96, 20, 4.5, 4, 'fff6c8', ol=1.5)
    rr(c, -100, 26, 201, 8, ('8d93a0', '555b69'), 3, ol=1.8)
    for wx in (-60, 62):
        el(c, wx, 35, 18.5, 18.5, '0d0b13', ol=0)
        wheel(c, wx, 35, 15, t, 1.3, spokes=5)
    c.restore()


@prop('police_jeep', 104, True)
def _jeep(c, t, sd):
    shadow(c, 0, 52, 100, 7, 0.4)
    bob = math.sin(t * 20) * 0.7
    c.save()
    c.translate(0, bob)
    rr(c, -92, -50, 126, 38, ('3d4f6d', '27344b'), 4)               # canvas roof
    pg(c, [(34, -50), (50, -50), (54, -12), (34, -12)], ('6a7a93', '3d4a62'), ol=2)
    rr(c, -92, -14, 192, 54, ('3b6fc7', '1f3f86'), 8)                # body
    rr(c, -92, 2, 192, 9, 'f4f6fb', 0, ol=1.4)
    rr(c, 38, -34, 14, 22, ('3a5878', '16253b'), 2, ol=1.6)
    rr(c, 56, -12, 44, 10, ('4b7bd6', '2a4f9c'), 4, ol=1.8)          # bonnet
    txt(c, 'POLICE', 0, 11, 11, 'ffffff')
    glow(c, 100, 4, 20, 'fff0a8', 0.75)
    el(c, 96, 4, 5, 5, 'fff6c8', ol=1.6)
    for i in range(5):
        ln(c, 100, -2 + i * 3, 103, -2 + i * 3, '15111f', 1.2)
    rr(c, -104, 34, 208, 7, ('8d93a0', '555b69'), 3, ol=1.8)
    # roof bar light - slow smooth alternate
    pulse = 0.5 + 0.5 * math.sin(t * 3.2)
    rr(c, -14, -58, 30, 9, ('aab3c4', '737c8d'), 3, ol=1.6)
    glow(c, -6, -55, 28, 'ff2a2a', 0.15 + 0.55 * pulse)
    glow(c, 8, -55, 28, '2a6bff', 0.15 + 0.55 * (1 - pulse))
    el(c, -6, -54, 5.5, 3.5, ('ff6b6b', 'd01010'), ol=1.2)
    el(c, 8, -54, 5.5, 3.5, ('7aa8ff', '1040d0'), ol=1.2)
    el(c, -98, 12, 14, 14, '2a2733', ol=OW)                          # spare tyre
    el(c, -98, 12, 7, 7, '8d93a0', ol=1.4)
    for wx in (-58, 62):
        el(c, wx, 38, 19, 19, '0d0b13', ol=0)
        wheel(c, wx, 38, 16, t, 1.3, spokes=5)
    c.restore()


@prop('bicycle', 108, True)
def _bicycle(c, t, sd):
    shadow(c, 0, 54, 85, 5, 0.35)
    rw, fw = (-60, 20), (62, 20)
    for cx_, cy_ in (rw, fw):
        c.drawCircle(cx_, cy_, 33, _ol(4.6, '15111f'))
        c.drawCircle(cx_, cy_, 33, _ol(2.6, '5d6270'))
        spoked(c, cx_, cy_, 31, t, 0.9, 16, 'c9ced8')
    bb = (-6, 22)
    seat = (-26, -14)
    head = (36, -14)
    fr = '3fa65a'
    for a, b in ((rw, bb), (rw, seat), (bb, seat), (seat, head), (bb, head), (head, fw)):
        ln(c, a[0], a[1], b[0], b[1], '15111f', 6.0)
        ln(c, a[0], a[1], b[0], b[1], fr, 3.6)
    ln(c, seat[0], seat[1], seat[0] - 2, seat[1] - 8, '15111f', 4)
    rr(c, -36, -24, 22, 6, ('4a3a2a', '2a1f17'), 3, ol=1.6)
    ln(c, head[0], head[1], head[0] - 4, head[1] - 12, '15111f', 4)
    ln(c, head[0] - 4, head[1] - 12, head[0] + 10, head[1] - 14, '15111f', 4)
    ln(c, head[0] + 10, head[1] - 14, head[0] + 14, head[1] - 8, '15111f', 3)
    # basket
    rr(c, 46, -26, 22, 14, 'b98b4b', 2, ol=1.6)
    # crank + pedals
    el(c, bb[0], bb[1], 8, 8, None, ol=0)
    c.drawCircle(bb[0], bb[1], 8, _ol(2.0, '3a3a46'))
    a = t * 1.4 * 2 * PI
    for k in (0, PI):
        px, py = bb[0] + math.cos(a + k) * 13, bb[1] + math.sin(a + k) * 13
        ln(c, bb[0], bb[1], px, py, '2b2735', 3.2)
        rr(c, px - 5, py - 2, 10, 4, '15111f', 1.5, ol=0)
    el(c, bb[0], bb[1], 3, 3, '8a8f9c', ol=1.2)
    el(c, -92, 12, 2.5, 4, 'ff3b30', ol=1.0)
    # chain
    c.drawLine(rw[0], rw[1] + 4, bb[0], bb[1] + 8, _ol(1.3, '2b2735'))
    c.drawLine(rw[0], rw[1] - 4, bb[0], bb[1] - 8, _ol(1.3, '2b2735'))


# --------------------------------------------------------------------------- phone / paper / small objects
@prop('phone', 330)
def _phone(c, t, sd):
    vib = math.sin(t * 34) * 1.3 * (0.5 + 0.5 * math.sin(t * 2.1))
    c.save()
    c.translate(vib, 0)
    c.rotate(math.sin(t * 34 + 1) * 0.5)
    # ring waves
    for side in (-1, 1):
        for i in range(3):
            ph = (t * 1.2 + i / 3.0) % 1.0
            rad = 6 + ph * 22
            a = (1 - ph) * 0.5
            p = skia.Path()
            p.addArc(skia.Rect.MakeLTRB(side * 100 - rad, -rad * 1.6, side * 100 + rad, rad * 1.6), -50 if side > 0 else 130, 100)
            c.drawPath(p, _ol(3, 'ff9d6b', a))
    # body
    rr(c, -80, -156, 160, 312, ('2c2a38', '15131c'), 22, ol=3)
    rr(c, -74, -150, 148, 300, ('3d3a4c', '1e1c28'), 18, ol=1.4)
    # screen
    rr(c, -69, -145, 138, 290, ('1b2442', '0b0e1c'), 14, ol=1.5)
    pill = skia.Rect.MakeXYWH(-14, -138, 28, 7)
    c.drawRoundRect(pill, 3.5, 3.5, skia.Paint(AntiAlias=True, Color=col('050509')))
    txt(c, '11:58', 0, -110, 15, 'dfe6ff', True)
    txt(c, 'Incoming call', 0, -84, 11, '9fb0e8', False)
    # pulsing rings
    for i in range(3):
        ph = (t * 0.9 + i / 3.0) % 1.0
        c.drawCircle(0, -28, 24 + ph * 36, _ol(2.2, '6f8bff', (1 - ph) * 0.55))
    el(c, 0, -28, 25, 25, ('59658f', '2c3354'), ol=1.6)
    el(c, 0, -34, 8, 8, 'c9d0ea', ol=0)
    pth(c, sp([(-14, -14), (-12, -22), (12, -22), (14, -14)], False), None, 0)
    rr(c, -15, -22, 30, 14, 'c9d0ea', 7, ol=0)
    txt(c, 'Unknown', 0, 30, 20, 'ffffff')
    txt(c, 'Mobile', 0, 48, 10.5, '8d9bd0', False)
    # buttons
    pulse = 0.5 + 0.5 * math.sin(t * 5)
    glow(c, 36, 100, 34 + 5 * pulse, '30e060', 0.35)
    el(c, -36, 100, 20, 20, ('ff5b50', 'c2271d'), ol=1.6)
    el(c, 36, 100 - 3 * pulse, 20, 20, ('4ff07e', '1fa54a'), ol=1.6)
    ln(c, -44, 104, -28, 96, 'ffffff', 3.2)
    pth(c, sp([(28, 98 - 3 * pulse), (36, 90 - 3 * pulse), (44, 98 - 3 * pulse)]), None, 0)
    ln(c, 29, 105 - 3 * pulse, 36, 94 - 3 * pulse, 'ffffff', 3.2)
    ln(c, 36, 94 - 3 * pulse, 43, 105 - 3 * pulse, 'ffffff', 3.2)
    txt(c, 'Decline', -36, 133, 8.5, 'a9b3d8', False)
    txt(c, 'Accept', 36, 133, 8.5, 'a9b3d8', False)
    # screen glass shine
    pg(c, [(-69, -145), (-20, -145), (-69, -60)], 'ffffff', ol=0, al=0.05)
    c.restore()


@prop('ticket', 108)
def _ticket(c, t, sd):
    sway = math.sin(t * 1.3) * 0.8
    c.save()
    c.rotate(sway)
    # paper with notched edges
    pg(c, [(-98, -48), (98, -48), (98, 48), (-98, 48)], ('f3e4bd', 'dcc592'), ol=2.4)
    for yy in (-48, 48):
        for i in range(10):
            el(c, -90 + i * 20, yy, 4, 4, '26212f', ol=0)
    rr(c, -98, -42, 196, 20, ('d2332b', 'a5251e'), 0, ol=0)
    txt(c, 'CITY BUS SERVICE', -30, -27, 12, 'fff0d0')
    txt(c, 'No.0013', 80, -27, 9, 'ffd9b0', al='c')
    # stub perforation
    for yy in range(-40, 46, 6):
        el(c, 54, yy, 1.4, 1.4, '6b5d45', ol=0)
    txt(c, 'FROM', -90, -8, 8, '6b5d45', al='l')
    txt(c, 'TO', -90, 10, 8, '6b5d45', al='l')
    squig(c, -62, -9, 80, '2a2540', 1.6, 3)
    squig(c, -72, 9, 80, '2a2540', 1.6, 7)
    txt(c, 'SEAT 13', -90, 31, 11, '2a2540', al='l')
    txt(c, 'FARE Rs.45', -28, 31, 11, '2a2540', al='l')
    txt(c, '11:59 PM', -90, 43, 8, '6b5d45', al='l')
    # barcode
    r = random.Random(sd + 9)
    x = 62
    while x < 92:
        w = r.choice((1, 1.4, 2.2))
        rr(c, x, -14, w, 22, '1f1a2b', 0, ol=0)
        x += w + r.uniform(1, 2.2)
    txt(c, 'PUNCHED', 77, 28, 6.5, '6b5d45')
    c.drawCircle(76, 40, 3.2, skia.Paint(AntiAlias=True, Color=col('3a3347')))
    # stamp
    c.save()
    c.translate(14, 2)
    c.rotate(-14)
    c.drawCircle(0, 0, 20, _ol(2.2, 'a5251e', 0.55))
    c.drawCircle(0, 0, 16, _ol(1.2, 'a5251e', 0.55))
    txt(c, 'VOID', 0, 4, 12, 'a5251e', a=0.6)
    c.restore()
    # age stains
    glow(c, -70, 36, 24, '8a6a30', 0.18)
    glow(c, 84, -18, 18, '8a6a30', 0.15)
    c.restore()


@prop('letter', 262)
def _letter(c, t, sd):
    sway = math.sin(t * 0.9) * 0.6
    c.save()
    c.rotate(sway)
    shadow(c, 4, 128, 82, 5, 0.25)
    pg(c, [(-84, -126), (80, -126), (84, -116), (84, 124), (-84, 124)], ('f2e3bd', 'dbc490'), ol=2.4)
    # torn corner top-left
    pg(c, [(-84, -126), (-60, -126), (-84, -102)], ('d9c28c', 'c3a96f'), ol=1.4)
    # folds
    ln(c, -84, -40, 84, -40, '8a7140', 1.2, 0.35)
    ln(c, -84, 42, 84, 42, '8a7140', 1.2, 0.35)
    glow(c, 0, -40, 90, 'ffffff', 0.06)
    # header squiggle
    squig(c, -60, -98, 70, '2a2540', 2.4, 11)
    lines_block(c, -66, -76, 132, 7, 12.5, '2a2540', 1.6, 20)
    squig(c, -66, 16, 40, '2a2540', 1.6, 55)
    lines_block(c, -66, 34, 132, 4, 12.5, '2a2540', 1.6, 61)
    # ink blot
    el(c, 48, -58, 7, 6, '1f1a2b', ol=0, al=0.8)
    el(c, 55, -52, 3, 2.5, '1f1a2b', ol=0, al=0.8)
    # signature + wax seal
    squig(c, 6, 98, 54, '7a1c1c', 2.2, 77, 0.9)
    for i in range(10):
        a = i * 2 * PI / 10
        el(c, -50 + math.cos(a) * 15, 96 + math.sin(a) * 15, 4.5, 4.5, 'a1211b', ol=0)
    el(c, -50, 96, 16, 16, ('d23a30', '8f1612'), ol=1.6)
    c.drawCircle(-50, 96, 10, _ol(1.6, '6e0f0c', 0.8))
    ln(c, -56, 96, -44, 96, '6e0f0c', 1.8, 0.8)
    ln(c, -50, 90, -50, 102, '6e0f0c', 1.8, 0.8)
    c.restore()


@prop('note', 200)
def _note(c, t, sd):
    sway = math.sin(t * 1.6) * 1.0
    c.save()
    c.translate(0, -2)
    c.rotate(-3 + sway)
    pg(c, [(-80, -92), (82, -94), (84, 70), (70, 74), (60, 86), (46, 76), (30, 88), (14, 78), (-4, 90), (-20, 78), (-38, 88), (-56, 76), (-80, 84)],
       ('f7f1dc', 'e3d8b4'), ol=2.4)
    for i in range(9):
        ln(c, -78, -62 + i * 15, 82, -62 + i * 15, '7fa2d6', 1.0, 0.7)
    ln(c, -58, -92, -58, 80, 'e07a7a', 1.1, 0.7)
    for i in range(6):
        el(c, -70, -76 + i * 30, 4, 4, '3a3347', ol=0)
    squig(c, -48, -78, 100, '2a2540', 2.0, 1)
    squig(c, -48, -62, 112, '2a2540', 2.0, 2)
    squig(c, -48, -47, 90, '2a2540', 2.0, 3)
    txt(c, 'HELP', 10, 2, 44, 'b3231c', True)
    c.drawLine(-36, 12, 56, 10, _ol(3, 'b3231c', 0.9))
    squig(c, -48, 32, 100, '2a2540', 2.0, 4)
    squig(c, -48, 47, 70, '2a2540', 2.0, 5)
    # red scribble
    p = skia.Path()
    p.moveTo(24, 55)
    for i in range(8):
        p.lineTo(24 + (i + 1) * 5, 55 + (14 if i % 2 == 0 else -2))
    c.drawPath(p, _ol(2.2, 'b3231c', 0.85))
    # tape
    c.save()
    c.translate(0, -96)
    c.rotate(2)
    rr(c, -24, -9, 48, 18, 'e8dca0', 1, ol=1.2, al=0.8)
    c.restore()
    c.restore()


@prop('photo', 238)
def _photo(c, t, sd):
    c.save()
    c.rotate(-2 + math.sin(t * 1.0) * 0.6)
    shadow(c, 3, 114, 80, 5, 0.3)
    rr(c, -86, -112, 172, 224, ('f6f1e4', 'dfd7c0'), 3, ol=2.4)
    # photo area
    x0, y0, w, h = -74, -100, 148, 156
    c.save()
    c.clipRect(skia.Rect.MakeXYWH(x0, y0, w, h))
    rr(c, x0, y0, w, h, ('9a8c78', '5d5346'), 0, ol=0)
    rr(c, x0, y0 + 80, w, 80, ('5d6a3e', '36401f'), 0, ol=0)
    pth(c, sp([(x0, y0 + 80), (x0 + 40, y0 + 62), (x0 + 90, y0 + 78), (x0 + w, y0 + 56), (x0 + w, y0 + 100), (x0, y0 + 100)], True), ('6b7d47', '3a4720'), 0)
    el(c, 40, -66, 14, 14, 'eadfbe', ol=0, al=0.85)
    # house
    rr(c, -62, -4, 32, 28, ('b79a74', '8b6f4d'), 0, ol=1.6)
    pg(c, [(-66, -4), (-46, -22), (-26, -4)], ('7a3f2a', '5a2d1f'), ol=1.6)
    # figures
    for fx_, hgt, who in ((-8, 52, 'a'), (14, 66, 'b'), (38, 40, 'c')):
        pg(c, [(fx_ - 7, 54), (fx_ - 6, 54 - hgt * 0.55), (fx_ + 6, 54 - hgt * 0.55), (fx_ + 7, 54)], ('4a5a8a', '2a3558'), ol=1.4)
        el(c, fx_, 54 - hgt * 0.55 - 8, 7, 8, 'e0b995', ol=1.4)
        ln(c, fx_ - 7, 54 - hgt * 0.5, fx_ - 11, 54 - hgt * 0.2, '2a3558', 2.4)
        ln(c, fx_ + 7, 54 - hgt * 0.5, fx_ + 11, 54 - hgt * 0.2, '2a3558', 2.4)
        if who == 'b':     # scratched-out face
            for k in range(5):
                ln(c, fx_ - 6, 54 - hgt * 0.55 - 14 + k * 3.2, fx_ + 6, 54 - hgt * 0.55 - 11 + k * 3.2, 'c4251c', 1.6)
    c.restore()
    rr(c, x0, y0, w, h, None, 0, ol=1.6)
    # aging
    glow(c, -70, -96, 60, 'd4a24a', 0.22)
    glow(c, 76, 52, 50, 'd4a24a', 0.18)
    pg(c, [(x0, y0), (x0 + 38, y0), (x0, y0 + 60)], 'ffffff', ol=0, al=0.07)
    # caption squiggle & date
    squig(c, -64, 82, 90, '4a3f6a', 2.0, 4)
    squig(c, -64, 98, 54, '4a3f6a', 1.8, 8)
    # tape pieces
    for sx, sy, rot in ((-70, -108, -30), (70, -108, 28)):
        c.save()
        c.translate(sx, sy)
        c.rotate(rot)
        rr(c, -18, -7, 36, 14, 'e8dca0', 1, ol=1.0, al=0.8)
        c.restore()
    # curled corner
    pg(c, [(86, 112), (62, 112), (86, 88)], ('cfc5a8', 'ece5cf'), ol=1.4)
    c.restore()


@prop('key', 112)
def _key(c, t, sd):
    c.save()
    c.rotate(-24 + math.sin(t * 1.2) * 2)
    gold = ('f5d46a', 'b8862a')
    # bow
    c.drawCircle(-60, 0, 26, _ol(11, '15111f'))
    c.drawCircle(-60, 0, 26, _ol(7.5, 'e2b84a'))
    el(c, -60, 0, 8, 8, '3a3347', ol=1.4)
    for k in range(3):
        a = k * 2 * PI / 3 + PI / 2
        el(c, -60 + math.cos(a) * 26, math.sin(a) * 26, 6, 6, gold, ol=1.6)
    # shaft
    rr(c, -34, -6, 108, 12, gold, 3, ol=2.2)
    rr(c, -32, -3, 100, 3.5, 'fff0a8', 2, ol=0, al=0.7)
    # collars
    rr(c, -38, -10, 8, 20, ('e2b84a', 'a07220'), 3, ol=1.8)
    rr(c, -22, -9, 6, 18, ('e2b84a', 'a07220'), 3, ol=1.6)
    # teeth
    pg(c, [(52, 6), (52, 24), (62, 24), (62, 14), (72, 14), (72, 24), (80, 24), (80, 6)], gold, ol=2.2)
    # sheen sweeping
    ph = (t * 0.7) % 1.6 - 0.3
    sx = -80 + ph * 160
    c.save()
    c.clipRect(skia.Rect.MakeLTRB(-90, -30, 90, 30))
    pg(c, [(sx, -14), (sx + 6, -14), (sx - 2, 14), (sx - 8, 14)], 'ffffff', ol=0, al=0.25)
    c.restore()
    c.restore()


@prop('lock', 150)
def _lock(c, t, sd):
    sw = math.sin(t * 1.8) * 2.2
    c.save()
    c.translate(0, -60)
    c.rotate(sw)
    c.translate(0, 60)
    # shackle
    p = skia.Path()
    p.moveTo(-34, -6)
    p.lineTo(-34, -36)
    p.cubicTo(-34, -78, 34, -78, 34, -36)
    p.lineTo(34, -6)
    c.drawPath(p, _ol(18, '15111f'))
    c.drawPath(p, _ol(12, 'c9ced8'))
    c.drawPath(p, _ol(3, 'ffffff', 0.7))
    # body
    rr(c, -62, -8, 124, 94, ('f1cb55', 'a97a1e'), 14, ol=3)
    rr(c, -54, -2, 108, 14, 'ffffff', 7, ol=0, al=0.25)
    for sx_ in (-50, 50):
        el(c, sx_, 74, 3.5, 3.5, '7a5514', ol=1.0)
        el(c, sx_, 4, 3.5, 3.5, '7a5514', ol=1.0)
    el(c, 0, 32, 15, 15, ('3a3347', '15111f'), ol=2.0)
    pg(c, [(-6, 38), (6, 38), (9, 62), (-9, 62)], ('3a3347', '15111f'), ol=1.6)
    c.drawCircle(0, 32, 15, _ol(1.4, 'ffe9a0', 0.8))
    txt(c, 'SAFE', 0, 82, 9, '7a5514')
    c.restore()


@prop('clock', 210)
def _clock(c, t, sd):
    # pendulum-free wall clock
    cy = -4
    el(c, 0, cy, 96, 96, ('7a4a2a', '3b2111'), ol=3)
    for i in range(24):
        a = i * 2 * PI / 24
        el(c, math.cos(a) * 92, cy + math.sin(a) * 92, 2, 2, '2a170b', ol=0)
    el(c, 0, cy, 84, 84, ('f7ecd0', 'ddcba0'), ol=2.4)
    c.drawCircle(0, cy, 84, _ol(2.0, '3b2111'))
    glow(c, -24, cy - 28, 60, 'ffffff', 0.18)
    romans = ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI']
    for i in range(60):
        a = i * 2 * PI / 60 - PI / 2
        r1 = 78 if i % 5 else 71
        ln(c, math.cos(a) * r1, cy + math.sin(a) * r1, math.cos(a) * 82, cy + math.sin(a) * 82, '2a170b', 1.0 if i % 5 else 2.2)
    for i, rn in enumerate(romans):
        a = i * 2 * PI / 12 - PI / 2
        txt(c, rn, math.cos(a) * 58, cy + math.sin(a) * 58 + 4.5, 12 if len(rn) < 3 else 10, '2a170b', True, face='Georgia')
    # time: slowly creeping towards midnight
    tm = (11 * 3600 + 58 * 60 + t * 10)
    sec = (t * 3.0) % 60
    mn = (tm / 60.0) % 60
    hr = (tm / 3600.0) % 12
    for ang, ln_, w_ in ((hr / 12 * 2 * PI, 40, 6.5), (mn / 60 * 2 * PI, 62, 4.6)):
        a = ang - PI / 2
        ln(c, -math.cos(a) * 9, cy - math.sin(a) * 9, math.cos(a) * ln_, cy + math.sin(a) * ln_, '15111f', w_)
        ln(c, 0, cy, math.cos(a) * ln_ * 0.94, cy + math.sin(a) * ln_ * 0.94, '3a2d4a', w_ - 2.0)
    a = sec / 60 * 2 * PI - PI / 2
    ln(c, -math.cos(a) * 16, cy - math.sin(a) * 16, math.cos(a) * 72, cy + math.sin(a) * 72, 'c2271d', 1.8)
    el(c, 0, cy, 5.5, 5.5, ('c2271d', '7a150f'), ol=1.6)
    # little top bell ornament
    rr(c, -8, -108, 16, 8, ('7a4a2a', '3b2111'), 3, ol=1.8)


# --------------------------------------------------------------------------- light sources
def _flame(c, x, y, s, t, seed=0, al=1.0):
    fl = flick(t, seed)
    lean = math.sin(t * 6.3 + seed) * 2.0 * s
    h = (15 + fl * 7) * s
    w = 6.2 * s
    p = skia.Path()
    p.moveTo(x, y)
    p.cubicTo(x - w * 1.4, y - h * 0.15, x - w * 0.9, y - h * 0.7, x + lean, y - h)
    p.cubicTo(x + w * 0.9, y - h * 0.7, x + w * 1.4, y - h * 0.15, x, y)
    c.drawPath(p, skia.Paint(AntiAlias=True, Color=col('ff8a1f', al)))
    p2 = skia.Path()
    h2, w2 = h * 0.62, w * 0.6
    p2.moveTo(x, y)
    p2.cubicTo(x - w2 * 1.4, y - h2 * 0.15, x - w2 * 0.9, y - h2 * 0.7, x + lean * 0.5, y - h2)
    p2.cubicTo(x + w2 * 0.9, y - h2 * 0.7, x + w2 * 1.4, y - h2 * 0.15, x, y)
    c.drawPath(p2, skia.Paint(AntiAlias=True, Color=col('fff1a0', al)))


@prop('lantern', 190)
def _lantern(c, t, sd):
    f = flick(t, sd)
    c.save()
    c.translate(0, -85)
    c.rotate(math.sin(t * 1.5) * 3.0)
    c.translate(0, 85)
    glow(c, 0, -10, 110 + f * 12, 'ffb347', 0.35 + f * 0.2)
    # handle
    p = skia.Path()
    p.addArc(skia.Rect.MakeLTRB(-30, -96, 30, -50), 180, 180)
    c.drawPath(p, _ol(6, '15111f'))
    c.drawPath(p, _ol(3, '8a6a40'))
    # top cap
    pg(c, [(-14, -62), (14, -62), (28, -44), (-28, -44)], ('6a5a4a', '3a3028'), ol=2.2)
    rr(c, -8, -70, 16, 9, ('6a5a4a', '3a3028'), 3, ol=1.8)
    # glass chimney
    glass = sp([(-26, -44), (-34, -10), (-30, 28), (30, 28), (34, -10), (26, -44)], True)
    pth(c, glass, ('ffe7a8', 'ff9d3a'), 2.4, al=0.55)
    c.save()
    c.clipPath(glass)
    glow(c, 0, 6, 34, 'fff1b0', 0.8 * (0.6 + f * 0.4))
    c.restore()
    c.drawPath(glass, _ol(2.4))
    ln(c, -20, -34, -24, 8, 'ffffff', 3, 0.5)
    # wick holder & flame
    rr(c, -8, 18, 16, 10, '6a5a4a', 2, ol=1.6)
    _flame(c, 0, 20, 1.45, t, sd)
    # base
    pg(c, [(-36, 28), (36, 28), (44, 60), (-44, 60)], ('7a6850', '3f3427'), ol=2.4)
    rr(c, -46, 58, 92, 12, ('6a5a4a', '3a3028'), 4, ol=2.2)
    txt(c, 'OIL', 0, 48, 10, 'd9c7a0', True)
    c.restore()


@prop('torch', 110)
def _torch(c, t, sd):
    f = flick(t, sd, 0.5)
    ang = math.sin(t * 0.8) * 3
    c.save()
    c.rotate(ang)
    # beam first
    beam = skia.Paint(AntiAlias=True)
    beam.setShader(skia.GradientShader.MakeLinear([(-10, 0), (110, 0)], [col('fff6c0', 0.5 + 0.15 * f), col('fff6c0', 0.0)]))
    c.drawPath(_poly_path([(-8, -10), (110, -44), (110, 44), (-8, 10)]), beam)
    glow(c, -6, 0, 30, 'fff6c0', 0.5 + 0.2 * f)
    # body
    rr(c, -98, -9, 60, 18, ('4a4f5e', '23262f'), 5, ol=2.4)       # handle
    for i in range(5):
        ln(c, -90 + i * 10, -9, -90 + i * 10, 9, '15111f', 1.2)
    rr(c, -40, -11, 22, 22, ('ff6b4a', 'b72a1a'), 3, ol=2.2)       # switch band
    rr(c, -34, -4, 10, 8, '2a2733', 3, ol=1.4)
    pg(c, [(-18, -12), (-4, -19), (-4, 19), (-18, 12)], ('9aa1b0', '5b6171'), ol=2.4)
    el(c, -4, 0, 6, 19, ('fffbe0', 'ffe58a'), ol=2.0)
    c.restore()


@prop('candle', 150, True)
def _candle(c, t, sd):
    f = flick(t, sd)
    shadow(c, 0, 72, 52, 6, 0.35)
    glow(c, 0, -32, 76 + f * 8, 'ffb347', 0.35 + f * 0.2)
    # dish
    pth(c, sp([(-48, 56), (-52, 66), (-36, 74), (36, 74), (52, 66), (48, 56)], True), ('b9a07a', '6e5a3a'), 2.2)
    el(c, 0, 58, 46, 8, ('d8c09a', '9a8260'), ol=2.0)
    # wax
    rr(c, -18, -22, 36, 82, ('fff6df', 'e8d6a8'), 8, ol=2.4)
    # drips
    for dx, dl in ((-14, 22), (-4, 10), (12, 30)):
        pth(c, sp([(dx - 4, -22), (dx - 4, -22 + dl), (dx, -22 + dl + 4), (dx + 4, -22 + dl), (dx + 4, -22)]), ('fff6df', 'efe0b8'), 1.6)
    el(c, 0, -22, 18, 5, ('fffbe8', 'f3e5c0'), ol=2.0)
    ln(c, 0, -23, 0, -30, '15111f', 2)
    _flame(c, 0, -29, 1.9, t, sd)


@prop('diary', 205)
def _diary(c, t, sd):
    c.save()
    c.rotate(-2)
    shadow(c, 4, 100, 80, 5, 0.3)
    # page block
    rr(c, -76, -96, 154, 194, 'efe3c2', 4, ol=2.2)
    # cover
    rr(c, -82, -102, 154, 200, ('6a3b24', '3b1d10'), 8, ol=3)
    rr(c, -74, -94, 138, 184, None, 5, ol=1.6, al=0.7)
    for i in range(24):          # stitching
        ln(c, -70 + 5.7 * i, -90, -68 + 5.7 * i, -90, 'e0b36a', 1.2, 0.8)
    c.drawRoundRect(skia.Rect.MakeXYWH(-74, -94, 138, 184), 5, 5, _ol(1.0, 'e0b36a', 0.55))
    # spine
    rr(c, -82, -102, 16, 200, ('4a2615', '2a1209'), 6, ol=2.2)
    for yy in (-70, -30, 10, 50):
        rr(c, -82, yy, 16, 5, 'c9973f', 1, ol=1.2)
    # emblem
    el(c, 0, -34, 26, 26, None, ol=0)
    c.drawCircle(4, -34, 25, _ol(2.4, 'd9a84a'))
    c.drawCircle(4, -34, 19, _ol(1.4, 'd9a84a', 0.7))
    pg(c, [(4, -50), (8, -38), (21, -38), (10, -30), (14, -17), (4, -25), (-6, -17), (-2, -30), (-13, -38), (0, -38)], ('f2c75a', 'c9973f'), ol=1.4)
    txt(c, 'DIARY', 4, 18, 22, 'e8b94f', True, face='Georgia')
    squig(c, -30, 36, 68, 'd9a84a', 1.6, 3, 0.8, False)
    # strap + clasp
    rr(c, 40, 42, 40, 18, ('3a1d10', '24100a'), 3, ol=2.0)
    rr(c, 62, 38, 26, 26, ('f2c75a', 'a8772a'), 5, ol=2.2)
    el(c, 75, 51, 4, 4, '3a3347', ol=1.2)
    # ribbon bookmark
    pg(c, [(-16, 94), (-6, 94), (-6, 126), (-11, 120), (-16, 126)], ('b3231c', '7a150f'), ol=1.6)
    # worn highlight
    pg(c, [(-60, -92), (-20, -92), (-60, -40)], 'ffffff', ol=0, al=0.06)
    c.restore()


@prop('book', 160)
def _book(c, t, sd):
    # open book with a gently flipping page
    shadow(c, 0, 60, 90, 6, 0.3)
    rr(c, -96, -60, 192, 118, ('5a3220', '2e170c'), 6, ol=2.8)
    # pages left/right
    pg(c, [(-90, -54), (-3, -48), (-3, 54), (-90, 58)], ('f1e6c8', 'dcc9a0'), ol=2.0)
    pg(c, [(90, -54), (3, -48), (3, 54), (90, 58)], ('f1e6c8', 'dcc9a0'), ol=2.0)
    for k in range(3):
        ln(c, -90, 58 + 0, -3, 54, '8a7a52', 1.0)
    ln(c, 0, -50, 0, 56, '4a3a22', 2.4)
    lines_block(c, -78, -36, 66, 8, 11, '3b3550', 1.3, 3)
    lines_block(c, 12, -36, 66, 8, 11, '3b3550', 1.3, 21)
    squig(c, -76, -44, 30, '7a1c1c', 2.0, 31)
    # flipping page
    ph = (t * 0.5) % 1.0
    ang = ph * PI
    wx = math.cos(ang) * 86
    lift = math.sin(ang) * 10
    if abs(wx) > 1:
        pth(c, sp([(0, -50), (wx * 0.5, -50 - lift), (wx, -52 - lift * 0.4), (wx, 54 - lift * 0.4), (wx * 0.5, 52 - lift), (0, 54)], True),
            ('f6edd2', 'e2d3ac'), 1.8, al=0.96)
        if wx > 0:
            lines_block(c, 8, -34, max(wx - 16, 4), 6, 12, '3b3550', 1.2, 41, 0.8)
    pg(c, [(-96, 58), (-96, 66), (96, 66), (96, 58)], ('e6d8b0', 'cdbb8a'), ol=1.6)



def pivot(c, px, py, deg):
    c.translate(px, py)
    c.rotate(deg)
    c.translate(-px, -py)


def wood(c, x, y, w, h, r=3, ol=OW):
    rr(c, x, y, w, h, ('9a6a3e', '5f3a1f'), r, ol=ol)


# --------------------------------------------------------------------------- furniture / household
@prop('bed', 104, True)
def _bed(c, t, sd):
    shadow(c, 0, 52, 104, 7, 0.4)
    br = math.sin(t * 1.7) * 1.6
    for lx in (-92, 82):
        wood(c, lx, 26, 10, 26, 2)
    wood(c, -98, -46, 14, 78, 5)                      # headboard
    rr(c, -96, -52, 18, 10, ('b07c47', '6f4524'), 5, ol=2)
    wood(c, 86, -14, 12, 46, 4)                       # footboard
    wood(c, -94, 8, 190, 20, 5)
    rr(c, -86, -14, 172, 28, ('f2eee6', 'cbc4b4'), 9, ol=2.4)       # mattress
    rr(c, -80, -30, 50, 24, ('fffdf6', 'dcd5c3'), 11, ol=2.2)       # pillow
    # blanket with a body-shaped lump
    pth(c, sp([(-34, -4), (-26, -26 - br), (4, -24 - br), (30, -32 - br), (52, -22 - br * 0.5), (74, -12), (88, -6), (88, 18), (-34, 18)], True),
        ('4f5fa8', '2a3470'), 2.4)
    for k in range(5):
        ln(c, -20 + k * 24, -6, -18 + k * 24, 16, '8a99dc', 1.6, 0.7)
    ln(c, -34, -4, 88, -6, 'c9d2ff', 1.4, 0.5)


@prop('door', 270, True)
def _door(c, t, sd):
    shadow(c, 0, 133, 72, 5, 0.35)
    rr(c, -74, -134, 148, 270, ('6b4a2c', '3d2815'), 3, ol=3)           # frame
    rr(c, -62, -122, 124, 258, ('08060d', '1a1018'), 0, ol=2)             # dark opening
    glow(c, 20, 100, 70, 'ffd9a0', 0.12)
    th = 0.45 + 0.14 * math.sin(t * 0.8)         # creaking open
    wp = 124 * math.cos(th)
    dy = 124 * math.sin(th) * 0.16

    def mp(u, v):
        top = -122 - dy * u
        bot = 136 + dy * u
        return (-62 + wp * u, top + (bot - top) * v)
    # light slit on floor/frame
    pg(c, [(-62 + wp, 136 + dy), (62, 136), (62, 120), (-62 + wp, 136 + dy - 6)], 'ffd9a0', ol=0, al=0.12)
    pg(c, [mp(0, 0), mp(1, 0), mp(1, 1), mp(0, 1)], ('9a6a3e', '5f3a1f'), ol=2.8)
    for (u0, v0, u1, v1) in ((0.12, 0.07, 0.88, 0.40), (0.12, 0.47, 0.88, 0.93)):
        pg(c, [mp(u0, v0), mp(u1, v0), mp(u1, v1), mp(u0, v1)], ('7d5230', '4a2d17'), ol=1.8)
        pg(c, [mp(u0 + 0.05, v0 + 0.03), mp(u1 - 0.05, v0 + 0.03), mp(u1 - 0.05, v1 - 0.03), mp(u0 + 0.05, v1 - 0.03)], None, ol=1.0)
    kx, ky = mp(0.86, 0.53)
    el(c, kx, ky, 6, 6, ('f2c75a', 'a8772a'), ol=1.8)
    el(c, kx - 1.5, ky - 1.5, 1.6, 1.6, 'ffffff', ol=0, al=0.8)
    for v in (0.12, 0.8):    # hinges
        hx, hy = mp(0.0, v)
        rr(c, hx - 3, hy - 6, 6, 12, '3a3347', 1, ol=1.2)
    # eerie eyes in the dark gap
    a = max(0.0, math.sin(t * 0.55 + 1.0)) ** 3 * 0.9
    ex = -62 + wp + (62 - (-62 + wp)) * 0.45
    el(c, ex - 5, -20, 2.4, 3, 'fff2a0', ol=0, al=a)
    el(c, ex + 5, -20, 2.4, 3, 'fff2a0', ol=0, al=a)


@prop('window', 220)
def _window(c, t, sd):
    r = random.Random(sd + 5)
    rr(c, -86, -106, 172, 212, ('7b5532', '4a2f19'), 4, ol=3)
    x0, y0, w, h = -74, -94, 148, 188
    c.save()
    c.clipRect(skia.Rect.MakeXYWH(x0, y0, w, h))
    rr(c, x0, y0, w, h, ('16224a', '060a1c'), 0, ol=0)
    for i in range(18):
        sx, sy = r.uniform(x0, x0 + w), r.uniform(y0, y0 + h * 0.6)
        al = 0.5 + 0.4 * math.sin(t * 1.3 + i)
        el(c, sx, sy, 1.2, 1.2, 'ffffff', ol=0, al=al)
    glow(c, 34, -52, 40, 'dfe8ff', 0.35)
    el(c, 34, -52, 16, 16, ('fffbe6', 'dcd6b0'), ol=0)
    el(c, 29, -56, 3, 3, 'cfc9a0', ol=0)
    el(c, 40, -47, 4.5, 4.5, 'cfc9a0', ol=0, al=0.8)
    # dead tree silhouette
    pth(c, sp([(-60, 94), (-56, 20), (-48, -10), (-62, -40), (-44, -20), (-38, -50), (-34, -14), (-26, 24), (-20, 94)], True), '05060d', 0)
    for (bx, by, ex_, ey) in ((-48, -10, -20, -32), (-40, 10, -10, 0), (-50, 30, -70, 10)):
        ln(c, bx, by, ex_, ey, '05060d', 3)
    # bat
    bx = ((t * 18) % 260) - 110
    by = -20 + math.sin(t * 2.5) * 18
    fl = math.sin(t * 16) * 5
    pg(c, [(bx, by), (bx - 10, by - 6 - fl), (bx - 18, by + 1), (bx - 8, by + 1)], '05060d', ol=0)
    pg(c, [(bx, by), (bx + 10, by - 6 - fl), (bx + 18, by + 1), (bx + 8, by + 1)], '05060d', ol=0)
    c.restore()
    # glass reflection and mullions
    pg(c, [(x0, y0), (x0 + 50, y0), (x0, y0 + 100)], 'ffffff', ol=0, al=0.07)
    ln(c, 0, y0, 0, y0 + h, '5a3a20', 6)
    ln(c, x0, -2, x0 + w, -2, '5a3a20', 6)
    rr(c, x0, y0, w, h, None, 0, ol=2.4)
    rr(c, -92, 98, 184, 12, ('8b623a', '563619'), 3, ol=2.4)
    # curtains swaying
    sw1 = math.sin(t * 1.1) * 4
    sw2 = math.sin(t * 1.1 + 1.3) * 4
    pth(c, sp([(-86, -108), (-62 + sw1, -108), (-66 + sw1, -40), (-60 + sw1 * 1.4, 40), (-64 + sw1, 104), (-86, 104)], True), ('b84a4a', '6e2020'), 2.2, al=0.92)
    pth(c, sp([(86, -108), (62 + sw2, -108), (66 + sw2, -40), (60 + sw2 * 1.4, 40), (64 + sw2, 104), (86, 104)], True), ('b84a4a', '6e2020'), 2.2, al=0.92)
    for k in range(3):
        ln(c, -80 + k * 18 + sw1 * 0.4, -100, -78 + k * 14 + sw1 * 0.8, 100, '4a1414', 1.4, 0.5)
        ln(c, 80 - k * 18 + sw2 * 0.4, -100, 78 - k * 14 + sw2 * 0.8, 100, '4a1414', 1.4, 0.5)


@prop('mirror', 270)
def _mirror(c, t, sd):
    shadow(c, 0, 128, 66, 5, 0.2)
    el(c, 0, 0, 76, 120, ('d9a84a', '7a5514'), ol=3)
    el(c, 0, 0, 68, 112, ('a9794a', '5a3a20'), ol=1.6)
    gl = sp([(0, -104), (50, -76), (62, 0), (50, 80), (0, 106), (-50, 80), (-62, 0), (-50, -76)], True)
    pth(c, gl, ('7fa3ad', '1d2f40'), 2.4)
    c.save()
    c.clipPath(gl)
    # ghost figure
    a = 0.1 + 0.2 * (0.5 + 0.5 * math.sin(t * 0.7))
    sway = math.sin(t * 0.9) * 2
    pth(c, sp([(-34 + sway, 110), (-30 + sway, 44), (-18 + sway, 24), (18 + sway, 24), (30 + sway, 44), (34 + sway, 110)], True), 'e9eef8', 0, a)
    el(c, sway, 0, 16, 21, 'e9eef8', ol=0, al=a)
    el(c, -6 + sway, -2, 2.6, 4, '11131c', ol=0, al=min(1, a * 3.5))
    el(c, 6 + sway, -2, 2.6, 4, '11131c', ol=0, al=min(1, a * 3.5))
    el(c, sway, 12, 3, 5, '11131c', ol=0, al=min(1, a * 3))
    # sweeping sheen
    ph = ((t * 0.35) % 1.6) - 0.3
    sx = -90 + ph * 180
    pg(c, [(sx, -120), (sx + 16, -120), (sx - 30, 120), (sx - 46, 120)], 'ffffff', ol=0, al=0.16)
    pg(c, [(-60, -80), (-30, -90), (-60, -20)], 'ffffff', ol=0, al=0.12)
    c.restore()
    c.drawPath(gl, _ol(2.4))
    for k in range(7):
        a_ = -PI / 2 + (k - 3) * 0.28
        el(c, math.cos(a_) * 72, math.sin(a_) * 116, 4, 4, 'f2c75a', ol=1.2)


@prop('intercom', 150)
def _intercom(c, t, sd):
    pulse = 0.5 + 0.5 * math.sin(t * 4.0)
    rr(c, -62, -76, 124, 152, ('cfd3dc', '8b91a0'), 12, ol=3)
    rr(c, -54, -68, 108, 136, ('b4b9c6', '7a8090'), 9, ol=1.6)
    for xx in (-52, 52):
        for yy in (-66, 66):
            el(c, xx, yy, 2.4, 2.4, '4a4f5e', ol=1.0)
    # camera
    el(c, 0, -50, 15, 15, ('2a2e3a', '0b0c12'), ol=2.2)
    el(c, 0, -50, 8, 8, ('3a5a9a', '0b0c12'), ol=1.4)
    el(c, -3, -53, 2.2, 2.2, 'ffffff', ol=0, al=0.8)
    # grille
    for r_ in range(4):
        for k in range(7):
            el(c, -30 + k * 10, -18 + r_ * 11, 2.6, 2.6, '2a2e3a', ol=0)
    # LED + button
    glow(c, -42, 52, 14, '30e060', 0.5 + 0.3 * pulse)
    el(c, -42, 52, 4, 4, ('7affa0', '1fa54a'), ol=1.2)
    glow(c, 8, 48, 38 + pulse * 6, 'ff3b30', 0.25 + 0.3 * pulse)
    el(c, 8, 48, 17, 17, ('b4b9c6', '6b7080'), ol=2.0)
    el(c, 8, 48, 13, 13, ('ff6b5a', 'c2271d'), ol=1.6)
    el(c, 4, 43, 4, 3, 'ffffff', ol=0, al=0.5)
    rr(c, -46, 22, 36, 11, '2a2e3a', 3, ol=1.2)
    txt(c, 'CALL', -28, 31, 8, '9fe8b0')
    squig(c, -44, 59, 38, '4a4f5e', 1.4, 3)


@prop('bell', 190)
def _bell(c, t, sd):
    sw = math.sin(t * 2.6) * 11
    # bracket
    rr(c, -70, -96, 140, 12, ('7a5a38', '45301a'), 4, ol=2.4)
    rr(c, -8, -100, 16, 14, '3a3347', 3, ol=1.6)
    c.save()
    pivot(c, 0, -86, sw)
    ln(c, 0, -86, 0, -64, '3a3347', 4)
    body = sp([(-12, -62), (12, -62), (22, -30), (34, 20), (52, 50), (-52, 50), (-34, 20), (-22, -30)], True)
    pth(c, body, ('f5d46a', 'a8772a'), 2.8)
    pth(c, sp([(-8, -56), (-18, -24), (-30, 22), (-44, 46)]), None, 0)
    c.drawPath(sp([(-10, -52), (-17, -22), (-28, 20), (-42, 44)]), _ol(3.0, 'ffffff', 0.35))
    ln(c, -45, 38, 45, 38, 'a8772a', 3)
    el(c, 0, 50, 52, 6, ('d9a84a', '7a5514'), ol=2.4)
    # clapper swings opposite
    cl = -sw * 1.8
    c.save()
    pivot(c, 0, -40, cl)
    ln(c, 0, -40, 0, 48, '3a3347', 3)
    el(c, 0, 56, 9, 9, ('6b7080', '2a2e3a'), ol=2.0)
    c.restore()
    c.restore()
    a = abs(math.sin(t * 2.6))
    for k in (-1, 1):
        for i in range(2):
            p = skia.Path()
            r_ = 14 + i * 10 + a * 6
            p.addArc(skia.Rect.MakeLTRB(k * 70 - r_, -r_ + 10, k * 70 + r_, r_ + 10), 150 if k > 0 else -30, 60)
            c.drawPath(p, _ol(2.0, 'ffe9a0', 0.4 * a))


@prop('parrot', 190)
def _parrot(c, t, sd):
    amp = max(0.0, math.sin(t * 1.1)) ** 2
    flap = math.sin(t * 14) * amp
    bob = math.sin(t * 2.2) * 1.5
    # perch
    ln(c, -70, 80, 70, 74, '15111f', 9)
    ln(c, -70, 80, 70, 74, '8b623a', 6)
    # tail
    pth(c, sp([(-22, 22), (-44, 80), (-30, 96), (-12, 78), (-2, 30)], True), ('3f7fd6', '1d3f8c'), 2.2)
    ln(c, -30, 50, -32, 86, 'd9382b', 3)
    c.save()
    c.translate(0, bob * 0.5)
    # legs
    ln(c, -4, 52, -6, 74, 'f2a43a', 3)
    ln(c, 8, 52, 8, 72, 'f2a43a', 3)
    # body
    body = sp([(-26, 10), (-10, -22), (18, -26), (32, -4), (22, 40), (6, 62), (-14, 56), (-28, 34)], True)
    pth(c, body, ('6fd05a', '2d8a2e'), 2.6)
    pth(c, sp([(-4, 12), (14, 6), (22, 30), (10, 50), (-8, 44)], True), ('d7f58a', 'a6df5a'), 0, 0.7)
    # far wing
    c.save()
    pivot(c, -2, -8, -(8 + flap * 38))
    pth(c, sp([(-2, -8), (-36, -4), (-60, 28), (-44, 52), (-14, 36)], True), ('2f9a3a', '165c22'), 2.2)
    c.restore()
    # head
    c.save()
    pivot(c, 12, -30, math.sin(t * 2.2 + 1) * 4)
    el(c, 12, -42, 22, 21, ('7be062', '2d8a2e'), ol=2.6)
    el(c, 6, -58, 8, 4, 'e63a30', ol=0)
    # beak
    pth(c, sp([(26, -52), (46, -50), (50, -34), (42, -26), (36, -38), (26, -34)], True), ('ff6b4a', 'c2271d'), 2.2)
    ln(c, 28, -40, 44, -38, '7a150f', 1.4)
    el(c, 20, -48, 7, 7, 'fff6c8', ol=1.8)
    el(c, 21, -48, 3.2, 3.2, '15111f', ol=0)
    el(c, 22, -49.5, 1.1, 1.1, 'ffffff', ol=0)
    c.restore()
    # near wing
    c.save()
    pivot(c, 6, -6, -(4 + flap * 46))
    pth(c, sp([(6, -8), (-26, -10), (-52, 18), (-42, 50), (-12, 44), (10, 24)], True), ('3fd04e', '1d7a2c'), 2.4)
    for k in range(4):
        ln(c, -4 - k * 8, 6 + k * 7, -34 - k * 3, 34 + k * 3 - 6, '165c22', 1.6, 0.8)
    pth(c, sp([(-30, 28), (-48, 42), (-38, 54), (-18, 44)], True), ('3f7fd6', '1d3f8c'), 1.6)
    c.restore()
    c.restore()


@prop('dog', 124, True)
def _dog(c, t, sd):
    shadow(c, 0, 61, 80, 6, 0.4)
    br = math.sin(t * 3.0) * 1.0
    fur, dark = ('d9a15b', 'a86b30'), ('8a5424', '5a3416')
    # tail wag
    c.save()
    pivot(c, -56, -20, math.sin(t * 10) * 18)
    pth(c, sp([(-54, -18), (-82, -34), (-92, -50), (-84, -52), (-72, -38), (-52, -8)], True), fur, 2.2)
    c.restore()
    # far legs
    rr(c, -34, 6, 13, 52, dark, 5, ol=2)
    rr(c, 26, 6, 13, 52, dark, 5, ol=2)
    # body
    pth(c, sp([(-60, -8), (-52, -34 + br), (-10, -40 + br), (30, -36 + br), (52, -20), (50, 18), (10, 24), (-44, 22), (-62, 12)], True), fur, 2.6)
    pth(c, sp([(-26, -38 + br), (-4, -40 + br), (4, -8), (-24, -6)], True), dark, 0, 0.7)       # saddle patch
    # near legs
    rr(c, -52, 8, 15, 52, fur, 6, ol=2.2)
    rr(c, 36, 8, 15, 52, fur, 6, ol=2.2)
    for lx in (-52, 36):
        rr(c, lx - 2, 50, 19, 10, ('eed7b0', 'c9a97a'), 5, ol=2)
    # head (bobs)
    c.save()
    pivot(c, 46, -24, math.sin(t * 3.0 + 1) * 3.0)
    el(c, 62, -40, 22, 19, fur, ol=2.6)
    pth(c, sp([(70, -38), (96, -32), (98, -20), (84, -12), (66, -16)], True), ('ecd1a0', 'c9a370'), 2.4)
    el(c, 97, -28, 4.5, 3.5, '15111f', ol=0)
    pth(c, sp([(54, -56), (46, -42), (54, -26), (66, -36)], True), dark, 2.2)          # ear
    el(c, 68, -46, 4.4, 4.4, 'fff6e0', ol=1.6)
    el(c, 69, -46, 2.2, 2.2, '15111f', ol=0)
    ln(c, 64, -54, 74, -56, '5a3416', 2.0)
    tg = 2 + math.sin(t * 9) * 1.6
    pth(c, sp([(84, -12), (86, -4 + tg), (92, -4 + tg), (92, -14)], True), ('ff7a8a', 'd1485a'), 1.6)
    c.restore()
    # collar
    ln(c, 44, -18, 52, -34, '2f6fd6', 4)


@prop('cat', 120, True)
def _cat(c, t, sd):
    shadow(c, 0, 58, 56, 6, 0.4)
    k = math.sin(t * 1.4)
    blk, blk2 = ('3b3850', '15131c'), ('26233a', '0d0c12')
    # tail curling around
    pth(c, sp([(30, 56), (62, 56), (74, 40), (68, 22), (58, 24), (62, 38), (54, 48), (30, 48)], True) if False else
        sp([(28, 52), (60, 58), (80, 46 + k * 4), (78, 20 + k * 8), (68, 14 + k * 8), (68, 36), (56, 46), (28, 44)], True), blk, 2.4)
    # body
    pth(c, sp([(-34, 58), (-38, 20), (-24, -6), (0, -14), (24, -6), (38, 20), (36, 58)], True), blk, 2.6)
    el(c, -22, 56, 12, 6, blk2, ol=2)
    el(c, 22, 56, 12, 6, blk2, ol=2)
    # head
    hb = math.sin(t * 0.8) * 1.5
    c.save()
    c.translate(0, hb)
    pg(c, [(-30, -22), (-26, -54), (-8, -38)], blk, ol=2.4)
    pg(c, [(30, -22), (26, -54), (8, -38)], blk, ol=2.4)
    pg(c, [(-25, -28), (-24, -45), (-14, -36)], 'a03a5a', ol=0, al=0.8)
    pg(c, [(25, -28), (24, -45), (14, -36)], 'a03a5a', ol=0, al=0.8)
    el(c, 0, -22, 32, 26, blk, ol=2.6)
    # eyes glow, blink
    bl = 0.12 if (t % 4.2) < 0.14 else 1.0
    for ex in (-13, 13):
        glow(c, ex, -24, 20, 'c8ff3a', 0.35)
        el(c, ex, -24, 9, 9 * bl, ('f4ff6a', 'a6dd1a'), ol=1.6)
        if bl > 0.5:
            el(c, ex, -24, 2.2 + math.sin(t * 0.7) * 0.5, 7, '0b0c12', ol=0)
    pg(c, [(-3, -12), (3, -12), (0, -8)], 'e07a8a', ol=1.2)
    for s in (-1, 1):
        for j in (-3, 1):
            ln(c, s * 8, -9 + j, s * 34, -12 + j * 3, 'dfe3ee', 1.0, 0.8)
    c.restore()


@prop('leopard', 112, True)
def _leopard(c, t, sd):
    shadow(c, 0, 54, 100, 6, 0.4)
    ph = t * 3.4
    gold, dark = ('f0b44a', 'c9801f'), ('b87420', '7a4a14')
    r = random.Random(sd + 3)
    # tail
    c.save()
    pivot(c, -66, -20, math.sin(t * 2.4) * 8)
    pth(c, sp([(-64, -24), (-92, -34), (-100, -10), (-90, 10), (-86, 4), (-92, -8), (-86, -26), (-62, -14)], True), gold, 2.4)
    c.restore()

    def leg(hx, hy, a, col_):
        c.save()
        pivot(c, hx, hy, a)
        pth(c, sp([(hx - 6, hy), (hx + 6, hy), (hx + 5, hy + 38), (hx + 10, hy + 46), (hx - 8, hy + 46), (hx - 5, hy + 38)], True), col_, 2.2)
        c.restore()
    leg(46, -4, math.sin(ph + PI) * 26, dark)
    leg(-46, -4, math.sin(ph) * 26, dark)
    # body
    bob = math.sin(ph * 2) * 1.2
    body = sp([(-66, -14 + bob), (-50, -36 + bob), (0, -34 + bob), (46, -34 + bob), (64, -20), (56, 12), (0, 8), (-52, 10)], True)
    pth(c, body, gold, 2.8)
    c.save()
    c.clipPath(body)
    for i in range(34):
        sx = r.uniform(-62, 62)
        sy = r.uniform(-30, 6)
        el(c, sx, sy, 4.5, 3.6, None, ol=0)
        c.drawOval(skia.Rect.MakeLTRB(sx - 4.4, sy - 3.4, sx + 4.4, sy + 3.4), _ol(2.0, '5a3410', 0.85))
    c.restore()
    leg(46, -4, math.sin(ph) * 26, gold)
    leg(-46, -4, math.sin(ph + PI) * 26, gold)
    # head, lowered
    c.save()
    pivot(c, 56, -22, math.sin(ph) * 2.5)
    el(c, 78, -16, 22, 19, gold, ol=2.6)
    pth(c, sp([(88, -14), (108, -10), (108, 2), (92, 6), (80, 2)], True), ('f7d89a', 'dcae58'), 2.4)
    el(c, 106, -9, 4, 3, '15111f', ol=0)
    pg(c, [(62, -30), (66, -44), (76, -32)], gold, ol=2.2)
    for sx, sy in ((70, -26), (84, -30), (78, -18)):
        el(c, sx, sy, 2.2, 1.8, '5a3410', ol=0)
    glow(c, 90, -20, 14, 'ffee55', 0.5)
    el(c, 90, -20, 5.4, 3.6, ('ffee55', 'e0b800'), ol=1.4)
    el(c, 91, -20, 1.4, 3.2, '15111f', ol=0)
    ln(c, 96, 0, 102, 2, 'fff6e0', 1.6)
    c.restore()


@prop('snake', 176, True)
def _snake(c, t, sd):
    shadow(c, 0, 84, 70, 6, 0.4)
    sway = math.sin(t * 1.4) * 6
    gr, gr2 = ('6fbf4a', '2d7a2a'), ('3d8a2f', '1c4a18')
    # coils at base
    for i, (cy_, rx) in enumerate(((68, 66), (50, 56), (34, 46))):
        el(c, 0, cy_, rx, 15, ('7cca58', '2d7a2a'), ol=2.6)
        for k in range(7):
            xx = -rx * 0.8 + k * rx * 0.27
            el(c, xx, cy_ - 2, 4, 3, '1c4a18', ol=0, al=0.6)
    # neck
    pts = [(0, 30), (-6, 6), (-8 + sway * 0.3, -30), (2 + sway * 0.7, -62), (8 + sway, -88)]
    path = sp(pts)
    c.drawPath(path, _ol(30, '15111f'))
    c.drawPath(path, _ol(25, '4aa23a'))
    c.drawPath(path, _ol(9, 'e5f2a8'))
    # hood
    c.save()
    pivot(c, 8 + sway, -92, sway * 0.6)
    pth(c, sp([(8 + sway, -118), (36 + sway, -100), (34 + sway, -76), (8 + sway, -62), (-18 + sway, -76), (-20 + sway, -100)], True), ('7cca58', '2d7a2a'), 2.6)
    el(c, 8 + sway, -92, 6, 12, 'f2d97a', ol=1.6)
    # head
    el(c, 8 + sway, -118, 14, 11, ('7cca58', '2d7a2a'), ol=2.4)
    el(c, 6 + sway, -120, 4.6, 4.6, 'fff0a0', ol=1.4)
    el(c, 6.6 + sway, -120, 1.2, 3.8, '15111f', ol=0)
    ts = max(0.0, math.sin(t * 6)) * 14
    ln(c, 20 + sway, -112, 28 + sway + ts * 0.3, -112, 'd0243a', 1.8)
    ln(c, 28 + sway, -112, 33 + sway + ts * 0.3, -116, 'd0243a', 1.6)
    ln(c, 28 + sway, -112, 33 + sway + ts * 0.3, -108, 'd0243a', 1.6)
    c.restore()


@prop('chai', 150)
def _chai(c, t, sd):
    # saucer
    el(c, 0, 66, 78, 15, ('f4f1e8', 'c9c4b3'), ol=2.4)
    el(c, 0, 64, 48, 8, ('dcd7c6', 'b5af9b'), ol=1.6)
    # biscuit
    el(c, -62, 60, 10, 5, ('e0b36a', 'b98a3e'), ol=1.6)
    # glass
    g = _poly_path([(-42, -8), (42, -8), (34, 64), (-34, 64)])
    pth(c, g, ('ffffff', 'd6e4ee'), 2.4, 0.4)
    liq = _poly_path([(-40, 6), (40, 6), (33, 62), (-33, 62)])
    pth(c, liq, ('d9893a', '8a4414'), 0, 0.96)
    el(c, 0, 6, 40, 7, ('f2b05a', 'c27a2a'), ol=1.4)
    c.drawPath(g, _ol(2.6))
    el(c, 0, -8, 42, 7, None, ol=2.4)
    ln(c, -30, 6, -24, 52, 'ffffff', 4, 0.5)
    # steam
    for i in range(3):
        ph = (t * 0.45 + i / 3.0) % 1.0
        a = math.sin(ph * PI) * 0.5
        p = skia.Path()
        x0 = -16 + i * 16
        p.moveTo(x0, -14)
        for k in range(1, 7):
            yy = -14 - k * 13 * (0.6 + ph)
            p.lineTo(x0 + math.sin(k * 1.3 + t * 2 + i) * (4 + k * 1.3), yy)
        c.drawPath(sp([(x0, -14)] + [(x0 + math.sin(k * 1.3 + t * 2 + i) * (4 + k * 1.3), -14 - k * 12 * (0.6 + ph)) for k in range(1, 7)]),
                   _ol(5, 'ffffff', a * 0.9))


@prop('plate', 196)
def _plate(c, t, sd):
    el(c, 0, 4, 94, 94, ('d6dbe5', '8e96a6'), ol=3)
    el(c, 0, 4, 80, 80, ('f1f3f8', 'b9c0cf'), ol=1.6)
    el(c, 0, 4, 68, 68, ('c9cfdb', '9aa2b3'), ol=1.2)
    # rotis
    el(c, -22, -26, 30, 28, ('f0cf8a', 'c99a4a'), ol=2.0)
    for (px, py) in ((-30, -30), (-14, -20), (-24, -36)):
        el(c, px, py, 3, 2.4, '8a5a1c', ol=0, al=0.7)
    el(c, 10, -30, 28, 26, ('f6d99a', 'd2a95a'), ol=2.0)
    # rice
    pth(c, sp([(-52, 16), (-40, -2), (-18, -6), (-6, 12), (-10, 36), (-40, 40)], True), ('fffdf3', 'e0dcc4'), 2.2)
    for i in range(14):
        a = i * 2.4
        el(c, -28 + math.cos(a) * 14, 16 + math.sin(a * 1.3) * 12, 2.2, 1.2, 'ffffff', ol=0.6)
    # katoris
    for (kx, ky, cc) in ((30, 22, ('f2c14a', 'c28a14')), (4, 56, ('e0562a', '9a2a10')), (46, 54, ('5aa03a', '2d6a1a'))):
        el(c, kx, ky, 22, 22, ('c9cfdb', '8e96a6'), ol=2.0)
        el(c, kx, ky, 17, 17, cc, ol=1.4)
        el(c, kx - 5, ky - 6, 5, 3, 'ffffff', ol=0, al=0.3)
    el(c, -50, 52, 9, 6, ('d9e86a', '9ab021'), ol=1.4)     # lemon
    # steam
    for i in range(3):
        ph = (t * 0.4 + i / 3.0) % 1.0
        x0 = -10 + i * 22
        c.drawPath(sp([(x0, -50)] + [(x0 + math.sin(k + t * 2 + i) * 5, -50 - k * 8 * (0.5 + ph)) for k in range(1, 6)]), _ol(4, 'ffffff', math.sin(ph * PI) * 0.35))


@prop('bag', 140, True)
def _bag(c, t, sd):
    shadow(c, 0, 68, 78, 6, 0.4)
    br = math.sin(t * 1.5) * 0.8
    # handle
    p = skia.Path()
    p.addArc(skia.Rect.MakeLTRB(-34, -78, 34, -22), 180, 180)
    c.drawPath(p, _ol(10, '15111f'))
    c.drawPath(p, _ol(6, '4a3a2a'))
    body = sp([(-72, 66), (-80, -4), (-62, -42 - br), (0, -48 - br), (62, -42 - br), (80, -4), (72, 66)], True)
    pth(c, body, ('3f6ac2', '1f3a7a'), 2.8)
    c.save()
    c.clipPath(body)
    ln(c, -80, -22, 80, -22, '15111f', 1.8, 0.7)
    for k in range(16):
        ln(c, -76 + k * 10, -44, -76 + k * 10, 66, '1f3a7a', 1.0, 0.5)
    c.restore()
    c.drawPath(body, _ol(2.8))
    # zipper open a little with dark gap
    pth(c, sp([(-52, -26), (0, -34), (52, -26), (50, -20), (0, -26), (-50, -20)], True), '0a0810', 1.6)
    for k in range(18):
        ln(c, -50 + k * 5.6, -27, -50 + k * 5.6, -22, 'cfd3dc', 1.0)
    # pocket
    rr(c, -46, 8, 92, 46, ('3a62b8', '1f3a7a'), 8, ol=2.4)
    ln(c, -42, 20, 42, 20, '15111f', 1.6, 0.7)
    rr(c, 28, 14, 14, 8, ('f2c75a', 'a8772a'), 2, ol=1.2)
    c.drawLine(-14, 30, 14, 30, _ol(2.4, 'f2c75a'))
    # tag
    rr(c, 58, 28, 18, 26, 'f4f1e8', 3, ol=1.6)
    squig(c, 61, 38, 12, '4a3f6a', 1.2, 3)
    el(c, 67, 31, 2, 2, 'b3231c', ol=0)
    ln(c, 67, 26, 70, 14, '15111f', 1.2)
    rr(c, -76, 58, 152, 10, ('2a3d6a', '15213f'), 4, ol=2.2)


@prop('shoes', 74, True)
def _shoes(c, t, sd):
    shadow(c, 0, 36, 86, 5, 0.4)
    tap = max(0, math.sin(t * 2.6)) * 6
    for (ox, rot, tp) in ((-48, 0, 0), (50, 0, tap)):
        c.save()
        c.translate(ox, 0)
        pivot(c, -26, 32, -tp)
        sole = sp([(-44, 24), (30, 24), (46, 32), (-44, 34)], True)
        pth(c, _poly_path([(-46, 24), (48, 26), (50, 36), (-46, 36)]), ('ece6d6', 'b9b19a'), 2.2)
        pth(c, sp([(-44, 24), (-44, -8), (-36, -26), (-10, -28), (4, -14), (28, 2), (46, 12), (48, 26)], True), ('3a3347', '15111f'), 2.6)
        pth(c, sp([(-18, -26), (-4, -12), (24, 0), (40, 8)]), None, 0)
        c.drawPath(sp([(-14, -24), (0, -10), (26, 2), (42, 10)]), _ol(2.0, 'ffffff', 0.25))
        for k in range(4):
            ln(c, -8 + k * 9, -14 + k * 4, -2 + k * 9, -6 + k * 4, 'e9e5f2', 2.0)
        rr(c, -44, -8, 14, 4, 'e9e5f2', 2, ol=0)
        c.restore()


@prop('saree', 262)
def _saree(c, t, sd):
    sw = math.sin(t * 1.2) * 3
    # hanger
    c.drawPath(sp([(0, -126), (0, -112), (-6, -106)]), _ol(3.4, '15111f'))
    c.drawPath(sp([(0, -126), (0, -112), (-6, -106)]), _ol(2.0, 'c9ced8'))
    pth(c, sp([(0, -108), (-62, -86), (-40, -92), (0, -100), (40, -92), (62, -86)]) if False else _poly_path([(-70, -86), (0, -108), (70, -86)], False), None, ol=0)
    c.drawPath(_poly_path([(-70, -84), (0, -108), (70, -84)], False), _ol(7, '15111f'))
    c.drawPath(_poly_path([(-70, -84), (0, -108), (70, -84)], False), _ol(4, 'b98b4b'))
    # cloth
    c.save()
    pivot(c, 0, -84, sw * 0.5)
    hem = [(70 - k * 20 + math.sin(t * 2 + k * 0.9) * 3.5 + sw * 0.5, 126 + math.sin(t * 2.3 + k) * 4) for k in range(8)]
    cloth = sp([(-72, -84), (0, -90), (72, -84), (80, 20), (74, 126)] + hem[1:] + [(-74, 126), (-80, 20)], True)
    pth(c, cloth, ('d6264a', '8f1230'), 2.8)
    c.save()
    c.clipPath(cloth)
    for k in range(9):
        x0 = -64 + k * 16
        ln(c, x0 + sw * 0.2, -86, x0 + math.sin(t * 1.5 + k) * 3, 128, '5a0a1e', 1.6, 0.35)
        ln(c, x0 + 7, -86, x0 + 6 + math.sin(t * 1.5 + k) * 3, 128, 'ff7a8f', 1.2, 0.25)
    # golden border
    pg(c, [(-80, 100), (80, 100), (80, 126), (-80, 126)], ('f2c75a', 'a8772a'), ol=0)
    for k in range(18):
        pg(c, [(-76 + k * 9, 102), (-71.5 + k * 9, 110), (-76 + k * 9, 118), (-80.5 + k * 9, 110)], 'fff0a8', ol=0, al=0.9)
    # diagonal pallu
    pg(c, [(-72, -84), (-20, -84), (72, 40), (72, 100), (30, 100), (-72, -20)], ('c21f43', '7a0f26'), ol=0, al=0.65)
    ln(c, -20, -84, 72, 40, 'f2c75a', 5)
    ln(c, -72, -20, 30, 100, 'f2c75a', 5)
    for k in range(8):
        el(c, -50 + k * 15, -50 + k * 15 * 0.9 + 18, 3.5, 3.5, 'f2c75a', ol=0, al=0.9)
    c.restore()
    c.drawPath(cloth, _ol(2.8))
    c.restore()


# --------------------------------------------------------------------------- paper, screens, machines
@prop('ledger', 190)
def _ledger(c, t, sd):
    c.save()
    c.rotate(math.sin(t * 0.8) * 0.8)
    shadow(c, 4, 92, 80, 5, 0.3)
    rr(c, -72, -92, 150, 184, 'efe3c2', 4, ol=2.2)
    rr(c, -80, -96, 150, 188, ('b3231c', '6e130e'), 6, ol=3)
    rr(c, -80, -96, 24, 188, ('2a2530', '15111f'), 6, ol=2.4)       # black cloth spine
    for yy in (-70, -20, 30, 76):
        ln(c, -80, yy, -56, yy, 'c9973f', 1.6)
    # corners
    for (cx_, cy_, sx, sy) in ((70, -96, -1, 1), (70, 92, -1, -1)):
        pg(c, [(cx_, cy_), (cx_ + sx * 26, cy_), (cx_, cy_ + sy * 26)], ('2a2530', '15111f'), ol=1.6)
    # label
    rr(c, -40, -64, 96, 52, ('f4ecd2', 'dccb9c'), 3, ol=2.2)
    rr(c, -36, -60, 88, 44, None, 2, ol=1.0)
    txt(c, 'LEDGER', 8, -34, 19, '6e130e', True, face='Georgia')
    squig(c, -26, -20, 68, '4a3f6a', 1.4, 3)
    # inner table lines hinting
    for k in range(5):
        ln(c, -40, 12 + k * 14, 66, 12 + k * 14, 'e8b9b0', 1.2, 0.6)
    ln(c, 12, 4, 12, 76, 'e8b9b0', 1.2, 0.6)
    txt(c, 'No. 13', 24, 84, 10, 'e8b9b0', True)
    pg(c, [(-50, -100), (-34, -100), (-34, -70)], 'ffffff', ol=0, al=0.0)
    c.restore()


@prop('cctv_screen', 160, False, 'cctv')
def _cctv(c, t, sd):
    r = random.Random(sd + 1)
    shadow(c, 0, 80, 70, 4, 0.2)
    rr(c, -100, -76, 200, 140, ('3a3f4c', '15161c'), 8, ol=3)
    rr(c, -92, -68, 184, 122, '050807', 4, ol=1.6)
    # stand
    pg(c, [(-14, 64), (14, 64), (22, 78), (-22, 78)], ('4a4f5e', '23262f'), ol=2)
    cells = ((-90, -66), (2, -66), (-90, -5), (2, -5))
    for ci, (cx_, cy_) in enumerate(cells):
        w, h = 90, 59
        c.save()
        c.clipRect(skia.Rect.MakeXYWH(cx_, cy_, w, h))
        rr(c, cx_, cy_, w, h, ('3d5a45', '16241b'), 0, ol=0)
        # scene per camera: floor, wall
        pg(c, [(cx_, cy_ + 34), (cx_ + w, cy_ + 28), (cx_ + w, cy_ + h), (cx_, cy_ + h)], ('2d4636', '0f1a13'), ol=0)
        ln(c, cx_, cy_ + 34, cx_ + w, cy_ + 28, '6f9a78', 1.0, 0.7)
        if ci == 0:     # doorway + moving figure
            rr(c, cx_ + 58, cy_ + 8, 22, 40, '08100b', 0, ol=0)
            fx_ = cx_ + 20 + ((t * 10) % 70)
            pg(c, [(fx_ - 4, cy_ + 50), (fx_ - 3, cy_ + 28), (fx_ + 3, cy_ + 28), (fx_ + 4, cy_ + 50)], '0b1510', ol=0)
            el(c, fx_, cy_ + 24, 4, 4.5, '0b1510', ol=0)
        elif ci == 1:   # corridor perspective
            pg(c, [(cx_ + 30, cy_ + 20), (cx_ + 60, cy_ + 20), (cx_ + 90, cy_ + h), (cx_, cy_ + h)], '1a2e22', ol=0)
            rr(c, cx_ + 38, cy_ + 20, 14, 18, '08100b', 0, ol=0)
            ln(c, cx_ + 30, cy_ + 20, cx_, cy_, '6f9a78', 0.8, 0.6)
            ln(c, cx_ + 60, cy_ + 20, cx_ + 90, cy_, '6f9a78', 0.8, 0.6)
            a = 0.2 + 0.15 * math.sin(t * 0.8)
            el(c, cx_ + 45, cy_ + 26, 6, 6, 'd9ffe3', ol=0, al=a)
        elif ci == 2:   # room with bed/chair
            rr(c, cx_ + 12, cy_ + 32, 40, 14, '0f1a13', 2, ol=0)
            rr(c, cx_ + 62, cy_ + 24, 14, 20, '102016', 0, ol=0)
        else:           # lift
            rr(c, cx_ + 22, cy_ + 8, 46, 48, '1a2e22', 0, ol=0)
            ln(c, cx_ + 45, cy_ + 8, cx_ + 45, cy_ + 56, '6f9a78', 1.0, 0.7)
            glow(c, cx_ + 45, cy_ + 4, 20, 'd9ffe3', 0.25)
        # noise speckles
        for i in range(9):
            el(c, cx_ + r.uniform(0, w), cy_ + r.uniform(0, h), 0.7, 0.7, 'bfffd0', ol=0, al=0.3)
        # scanline sweep (slow)
        sy = cy_ + ((t * 14 + ci * 17) % (h + 10)) - 5
        rr(c, cx_, sy, w, 4, 'bfffd0', 0, ol=0, al=0.12)
        for yy in range(0, int(h), 4):
            ln(c, cx_, cy_ + yy, cx_ + w, cy_ + yy, '000000', 0.8, 0.18)
        c.restore()
        c.drawRect(skia.Rect.MakeXYWH(cx_, cy_, w, h), _ol(1.2, '0b0f0d'))
        txt(c, 'CAM 0%d' % (ci + 1), cx_ + 3, cy_ + 9, 7, 'd9ffe3', True, 'l')
    # REC dot + timestamp
    s = int(t) % 60
    dot = 0.55 + 0.45 * math.sin(t * 3)
    glow(c, 44, -60, 9, 'ff2a2a', dot * 0.6)
    el(c, 44, -60, 3, 3, 'ff3b30', ol=0, al=dot)
    txt(c, 'REC', 50, -57.5, 7, 'ff6b6b', True, 'l')
    txt(c, '03:12:%02d' % s, 88, 60, 8, 'bfffd0', True, 'r')
    txt(c, 'CCTV', 88, 48, 7, 'bfffd0', True, 'r')
    glow(c, 0, 0, 120, '8bffb0', 0.05)
    pg(c, [(-92, -68), (-30, -68), (-92, 0)], 'ffffff', ol=0, al=0.05)
    el(c, 86, 70, 2.2, 2.2, '30e060', ol=0)


@prop('atm', 270, True)
def _atm(c, t, sd):
    shadow(c, 0, 133, 76, 5, 0.4)
    pulse = 0.5 + 0.5 * math.sin(t * 3)
    rr(c, -72, -132, 144, 266, ('ccd1db', '858c9c'), 10, ol=3)
    rr(c, -62, -122, 124, 70, ('2a2e3a', '0b0c12'), 5, ol=2.2)
    rr(c, -66, -138, 132, 18, ('d2332b', '8f1612'), 6, ol=2.4)
    txt(c, 'ATM', 0, -124, 14, 'ffffff')
    # screen
    rr(c, -54, -114, 108, 54, ('3d7ac2', '1a3d78'), 2, ol=1.6)
    rr(c, -54, -114, 108, 14, ('e0e8ff', 'b9c5e8'), 2, ol=0, al=0.3)
    txt(c, 'ENTER PIN', 0, -96, 11, 'ffffff')
    for k in range(4):
        rr(c, -26 + k * 14, -86, 10, 12, 'ffffff', 2, ol=0, al=0.3 + 0.7 * (1 if k < 1 + int(t * 0.8) % 4 else 0))
    pg(c, [(-54, -114), (-10, -114), (-54, -80)], 'ffffff', ol=0, al=0.08)
    # side buttons
    for yy in (-108, -92, -76):
        rr(c, -62, yy, 6, 9, '7a8090', 1, ol=1.0)
        rr(c, 56, yy, 6, 9, '7a8090', 1, ol=1.0)
    # keypad
    rr(c, -44, -40, 88, 66, ('3a3f4c', '1c1f28'), 4, ol=2)
    n = 1
    for r_ in range(4):
        for k in range(3):
            lab = str(n) if n < 10 else ('*', '0', '#')[k]
            rr(c, -36 + k * 26, -34 + r_ * 15.5, 22, 12, ('dfe3ec', '9aa2b3'), 2, ol=1.2)
            txt(c, lab, -25 + k * 26, -24.5 + r_ * 15.5, 8, '2a2e3a')
            n += 1
    # card slot and cash slot glowing
    rr(c, -50, 34, 34, 8, '0b0c12', 2, ol=1.6)
    glow(c, -33, 38, 22, '30e060', 0.25 + 0.4 * pulse)
    rr(c, -46, 36.5, 26, 3, '30e060', 1, ol=0, al=0.4 + 0.6 * pulse)
    rr(c, -44, 56, 88, 26, ('0b0c12', '2a2e3a'), 3, ol=2)
    glow(c, 0, 76, 50, 'ffe9a0', 0.1 + 0.18 * pulse)
    rr(c, -40, 60, 80, 6, '1a1c24', 2, ol=0)
    txt(c, 'CASH', 0, 95, 9, '4a4f5e')
    squig(c, -40, 110, 80, '858c9c', 1.4, 7)
    pg(c, [(-62, -128), (-50, -128), (-62, 80)], 'ffffff', ol=0, al=0.08)


@prop('receipt', 270)
def _receipt(c, t, sd):
    r = random.Random(sd + 4)
    c.save()
    c.rotate(math.sin(t * 1.0) * 1.2)
    shadow(c, 4, 134, 60, 4, 0.2)
    zz = []
    xs = [-62 + i * 10.3 for i in range(13)]
    top = [(x, -130 + (4 if i % 2 else 0)) for i, x in enumerate(xs)]
    bot = [(x, 132 - (4 if i % 2 else 0)) for i, x in enumerate(reversed(xs))]
    pg(c, top + bot, ('fbfaf4', 'e6e2d4'), ol=2.2)
    txt(c, 'CORNER SHOP', 0, -106, 15, '2a2540', True, face='Courier New')
    txt(c, '-- TAX INVOICE --', 0, -92, 8.5, '4a4560', False, face='Courier New')
    for k in range(3):
        squig(c, -52, -78 + k * 9, 70 - k * 12, '4a4560', 1.1, k + 2, 0.8)
    ln(c, -54, -52, 54, -52, '4a4560', 1.0, 0.7)
    items = ['TEA', 'BREAD', 'CANDLE', 'MATCH', 'SALT', 'BISCUIT']
    for k, it in enumerate(items):
        yy = -40 + k * 14
        txt(c, it, -52, yy, 9, '2a2540', False, 'l', face='Courier New')
        txt(c, '%d.00' % r.randint(8, 95), 52, yy, 9, '2a2540', False, 'r', face='Courier New')
    ln(c, -54, 48, 54, 48, '4a4560', 1.0, 0.7)
    txt(c, 'TOTAL', -52, 64, 11, '2a2540', True, 'l', face='Courier New')
    txt(c, '236.00', 52, 64, 11, '2a2540', True, 'r', face='Courier New')
    txt(c, '11:59 PM', -52, 80, 8.5, '4a4560', False, 'l', face='Courier New')
    ln(c, -54, 86, 54, 86, '4a4560', 1.0, 0.7)
    x = -48
    while x < 46:
        w = r.choice((1, 1.5, 2.4))
        rr(c, x, 96, w, 24, '1f1a2b', 0, ol=0)
        x += w + r.uniform(1.2, 2.6)
    # red 'paid' stamp
    c.save()
    c.translate(18, 78)
    c.rotate(-12)
    c.drawRoundRect(skia.Rect.MakeLTRB(-26, -10, 26, 10), 3, 3, _ol(2.0, 'b3231c', 0.6))
    txt(c, 'PAID', 0, 6, 15, 'b3231c', a=0.6)
    c.restore()
    glow(c, -50, 100, 30, '8a6a30', 0.1)
    c.restore()


@prop('gas_cylinder', 196, True)
def _gas(c, t, sd):
    shadow(c, 0, 98, 52, 5, 0.4)
    body = sp([(-42, 90), (-46, 40), (-46, -20), (-38, -52), (-20, -66), (20, -66), (38, -52), (46, -20), (46, 40), (42, 90)], True)
    pth(c, body, ('ef4a3a', 'a1241a'), 2.8)
    rr(c, -46, 84, 92, 10, ('7a1a12', '4a0e09'), 3, ol=2.2)
    rr(c, -46, -4, 92, 6, '7a1a12', 0, ol=1.2)
    rr(c, -46, 54, 92, 6, '7a1a12', 0, ol=1.2)
    pth(c, sp([(-34, -44), (-40, -10), (-40, 50)]), None, 0)
    c.drawPath(sp([(-32, -42), (-38, -8), (-38, 52)]), _ol(4, 'ffffff', 0.3))
    # label
    rr(c, -28, 8, 56, 38, 'f4f1e8', 3, ol=1.8)
    txt(c, 'LPG', 0, 28, 15, '2a2e3a')
    squig(c, -22, 38, 44, '4a3f6a', 1.2, 3)
    # collar, valve
    rr(c, -22, -76, 44, 12, ('9aa1b0', '5b6171'), 3, ol=2.2)
    rr(c, -8, -92, 16, 18, ('d9a84a', '8a5a14'), 3, ol=2.2)
    rr(c, -22, -100, 44, 10, ('3a3347', '15111f'), 4, ol=2.2)
    c.drawArc(skia.Rect.MakeLTRB(-40, -114, 40, -62), 190, 160, False, _ol(5, '15111f'))
    c.drawArc(skia.Rect.MakeLTRB(-40, -114, 40, -62), 190, 160, False, _ol(2.4, 'c9ced8'))
    # faint gas wisps drifting
    for i in range(3):
        ph = (t * 0.35 + i / 3.0) % 1.0
        el(c, 10 + math.sin(ph * 6 + i) * 10, -104 - ph * 40, 6 + ph * 10, 4 + ph * 6, 'cfe8a0', ol=0, al=(1 - ph) * 0.25)


@prop('rope', 110)
def _rope(c, t, sd):
    sw = math.sin(t * 1.6) * 6
    cc = ('d2b078', '8a6a3a')
    for k in range(4):
        rx, ry = 66 - k * 11, 30 - k * 5
        c.drawOval(skia.Rect.MakeLTRB(-rx, 8 - ry + k * 3, rx, 8 + ry + k * 3), _ol(11, '15111f'))
        c.drawOval(skia.Rect.MakeLTRB(-rx, 8 - ry + k * 3, rx, 8 + ry + k * 3), _ol(7.5, 'd2b078'))
        c.drawOval(skia.Rect.MakeLTRB(-rx, 8 - ry + k * 3, rx, 8 + ry + k * 3), _ol(2.0, '8a6a3a', 0.9))
    # twist ticks
    for k in range(26):
        a = k * 2 * PI / 26
        ex, ey = math.cos(a) * 66, 8 + math.sin(a) * 30
        ln(c, ex - 2, ey - 3, ex + 2, ey + 3, '8a6a3a', 1.4, 0.8)
    # loose end waving
    pts = [(60, 12), (82, 4 + sw * 0.3), (94, -14 + sw), (92, -34 + sw * 1.4), (82, -48 + sw * 1.6)]
    c.drawPath(sp(pts), _ol(11, '15111f'))
    c.drawPath(sp(pts), _ol(7.5, 'd2b078'))
    c.drawPath(sp(pts), _ol(2.0, '8a6a3a', 0.9))
    ex, ey = pts[-1]
    for k in range(4):
        ln(c, ex, ey, ex - 5 + k * 3.4, ey - 12, 'b99058', 1.8)


@prop('bucket', 140, True)
def _bucket(c, t, sd):
    shadow(c, 0, 68, 58, 5, 0.4)
    p = skia.Path()
    p.addArc(skia.Rect.MakeLTRB(-50, -64, 50, 6), 180, 180)
    c.drawPath(p, _ol(7, '15111f'))
    c.drawPath(p, _ol(3.4, '9aa1b0'))
    bk = _poly_path([(-52, -22), (52, -22), (40, 66), (-40, 66)])
    pth(c, bk, ('b9c0cf', '6b7487'), 2.8)
    for yy in (-4, 24, 50):
        k = (yy + 22) / 88 * 12
        ln(c, -52 + k, yy, 52 - k, yy, '4a5163', 1.8, 0.8)
    pg(c, [(-44, -18), (-30, -18), (-26, 62), (-34, 62)], 'ffffff', ol=0, al=0.25)
    el(c, 0, -22, 52, 9, ('1a2230', '0b0e16'), ol=2.6)
    # water with ripples
    el(c, 0, -20, 46, 7, ('3a6a9a', '17304f'), ol=0)
    for i in range(2):
        ph = (t * 0.6 + i * 0.5) % 1.0
        c.drawOval(skia.Rect.MakeLTRB(-6 - ph * 36, -20 - 1 - ph * 5, 6 + ph * 36, -20 + 1 + ph * 5), _ol(1.4, 'cfe8ff', (1 - ph) * 0.6))
    # dripping
    d = (t * 1.2) % 1.0
    el(c, 20, -12 + d * 80, 2, 3, '6aa0d0', ol=0, al=1 - d)


@prop('chalk_mark', 130)
def _chalk(c, t, sd):
    pu = 0.65 + 0.2 * math.sin(t * 1.5)
    glow(c, 0, 0, 100, 'ffffff', 0.05 * pu)
    c.save()
    c.scale(1, 0.62)
    wh = 'f4f1e8'

    def ch(path, w=5):
        c.drawPath(path, _ol(w, wh, 0.85 * pu))
        c.drawPath(path, _ol(w * 0.4, wh, 0.55 * pu))
    r = random.Random(sd + 2)

    def rough(rad, n=44, jit=1.8, start=0):
        pts = []
        for i in range(n + 1):
            a = start + i * 2 * PI / n
            pts.append((math.cos(a) * rad + r.uniform(-jit, jit), math.sin(a) * rad + r.uniform(-jit, jit)))
        return sp(pts)
    ch(rough(94))
    ch(rough(84, 40, 1.4, 0.2), 3)
    # five-point star
    pts = []
    for k in range(6):
        a = -PI / 2 + k * 4 * PI / 5
        pts.append((math.cos(a) * 80, math.sin(a) * 80))
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    ch(p, 4)
    # tally ticks around
    for k in range(10):
        a = k * 2 * PI / 10 + 0.3
        ln(c, math.cos(a) * 98, math.sin(a) * 98, math.cos(a) * 112, math.sin(a) * 112, wh, 3.2, 0.8 * pu)
    el(c, 0, 0, 9, 9, None, ol=0)
    c.drawCircle(0, 0, 10, _ol(3, wh, 0.8 * pu))
    c.restore()


@prop('footprints', 70, True)
def _footprints(c, t, sd):
    n = 6
    show = (t * 2.2) % (n + 5)
    for i in range(n):
        a = min(1.0, max(0.0, show - i)) * (1.0 if show < n + 3.5 else max(0.0, n + 5 - show) / 1.5)
        if a <= 0:
            continue
        x = -78 + i * 32
        y = 20 + (i % 2) * 16 - 10 - i * 1.4
        sc = 0.7 + i * 0.07
        c.save()
        c.translate(x, y)
        c.scale(sc, sc * 0.65)
        c.rotate(-8)
        el(c, 0, 0, 11, 22, '3a2a2a', ol=1.6, al=0.9 * a)
        el(c, 0, -24, 8, 8, '3a2a2a', ol=1.6, al=0.9 * a)
        for k in range(4):
            el(c, -9 + k * 6, -30 + (abs(k - 1.5)) * 2, 2.6, 3.2, '3a2a2a', ol=1.6, al=0.9 * a)
        c.restore()


@prop('handprint', 180)
def _hand(c, t, sd):
    red = ('c4251c', '6e0f0c')
    # drips run slowly
    for i, (dx, base) in enumerate(((-26, 30), (-6, 22), (14, 26), (32, 20))):
        L = base + 20 + ((t * 6 + i * 11) % 40) * 0.8
        rr(c, dx - 2.5, -4, 5, L, red, 2.5, ol=0)
        el(c, dx, L - 1, 4, 5, red, ol=0)
    # palm and fingers
    pg_ = sp([(-34, 20), (-40, -6), (-44, -40), (-40, -64), (-32, -62), (-28, -34), (-24, -8), (-22, -78), (-12, -84), (-8, -50),
              (-6, -10), (4, -88), (14, -86), (12, -40), (12, -10), (26, -76), (34, -70), (26, -30), (26, -4),
              (46, -40), (54, -34), (36, 6), (30, 20), (24, 44), (0, 56), (-26, 44)], True)
    pth(c, pg_, red, 0)
    pth(c, sp([(-20, 30), (-6, 14), (16, 24), (14, 44), (-8, 48)], True), ('e03a2a', 'a1241a'), 0, 0.5)
    c.drawPath(pg_, _ol(2.0, '4a0a08', 0.6))
    for k in range(7):
        el(c, -30 + k * 10, 50 + (k % 2) * 4, 2.5, 1.8, red, ol=0, al=0.6)


@prop('doll', 200, True)
def _doll(c, t, sd):
    shadow(c, 0, 98, 52, 5, 0.4)
    tilt = math.sin(t * 0.6) * 5 + 2
    cloth = ('f2e4d0', 'cbb99a')
    # legs sitting
    for sx in (-1, 1):
        rr(c, sx * 22 - 11, 60, 22, 34, ('f6e3cc', 'd8bb98'), 8, ol=2.2)
        rr(c, sx * 22 - 14, 84, 28, 14, ('2a1f2e', '15111f'), 6, ol=2.0)
    # dress
    pth(c, sp([(-20, 6), (-44, 66), (0, 72), (44, 66), (20, 6)], True), ('b4304f', '6e1a30'), 2.6)
    for k in range(6):
        ln(c, -34 + k * 13.6, 18, -38 + k * 15.5, 66, '4a0e20', 1.4, 0.5)
    rr(c, -22, 0, 44, 12, ('f2e4d0', 'cbb99a'), 4, ol=2)
    # arms
    c.save()
    pivot(c, -20, 8, math.sin(t * 1.1) * 4)
    rr(c, -40, 4, 14, 44, ('f6e3cc', 'd8bb98'), 7, ol=2.2)
    c.restore()
    rr(c, 26, 4, 14, 44, ('f6e3cc', 'd8bb98'), 7, ol=2.2)
    # head
    c.save()
    pivot(c, 0, 0, tilt)
    # hair
    pth(c, sp([(-46, -30), (-44, -72), (0, -88), (44, -72), (46, -30), (30, -52), (0, -58), (-30, -52)], True), ('2a1f2e', '0d0a12'), 2.4)
    for sx in (-1, 1):
        el(c, sx * 52, -20, 11, 14, ('2a1f2e', '0d0a12'), ol=2.0)
        rr(c, sx * 46 - 6, -52, 12, 8, ('d23a4a', '8f1626'), 3, ol=1.6)
    el(c, 0, -40, 40, 44, ('fff0e0', 'e6cfb0'), ol=2.6)
    pth(c, sp([(-42, -52), (-20, -80), (20, -80), (42, -52), (20, -62), (-20, -62)], True), ('2a1f2e', '0d0a12'), 2.0)
    # eyes: dark button eyes with glints
    for ex in (-15, 15):
        el(c, ex, -40, 9, 10, 'f6f1ea', ol=1.8)
        el(c, ex + math.sin(t * 0.5) * 1.5, -39, 6, 7, '0d0a12', ol=0)
        el(c, ex - 2 + math.sin(t * 0.5) * 1.5, -42, 1.8, 1.8, 'ffffff', ol=0)
        ln(c, ex - 9, -52, ex + 9, -52, '2a1f2e', 1.6)
    # cracks
    c.drawPath(sp([(18, -78), (24, -66), (20, -56), (28, -46)]), _ol(1.2, '5a4a3a', 0.8))
    el(c, -26, -26, 6, 4, 'ff8a8a', ol=0, al=0.4)
    el(c, 26, -26, 6, 4, 'ff8a8a', ol=0, al=0.4)
    pth(c, sp([(-9, -16), (0, -11), (9, -16), (0, -19)], True), ('b4304f', '7a1a30'), 1.6)
    c.restore()


@prop('effigy', 250, True)
def _effigy(c, t, sd):
    shadow(c, 0, 122, 44, 4, 0.4)
    sw = math.sin(t * 1.3) * 2.0
    # wooden stake
    rr(c, -5, -60, 10, 184, ('9a6a3e', '5f3a1f'), 3, ol=2.2)
    rr(c, -62, -22, 124, 9, ('9a6a3e', '5f3a1f'), 3, ol=2.2)
    c.save()
    pivot(c, 0, 60, sw)
    # straw body
    pth(c, sp([(-22, -24), (-26, 40), (-16, 90), (16, 90), (26, 40), (22, -24)], True), ('e0c176', 'a8863a'), 2.4)
    for k in range(10):
        ln(c, -18 + k * 4, -20 + (k % 3) * 4, -18 + k * 4.6, 60 + (k % 4) * 10, '8a6a2a', 1.2, 0.8)
    # arms
    for sx in (-1, 1):
        pth(c, sp([(sx * 20, -20), (sx * 52, -16), (sx * 66, -14), (sx * 64, -8), (sx * 50, -8), (sx * 20, -8)], True), ('e0c176', 'a8863a'), 2.2)
    # cloth wrap
    rr(c, -22, 4, 44, 12, ('c21f43', '7a0f26'), 2, ol=2)
    rr(c, -24, 50, 48, 9, ('2a2530', '15111f'), 2, ol=2)
    # head: sack
    el(c, 0, -46, 24, 26, ('d9c9a0', 'a8975f'), ol=2.6)
    ln(c, -10, -66, 10, -66, '8a7a4a', 2.4)
    for ex in (-9, 9):
        el(c, ex, -50, 4.6, 5, '15111f', ol=0)
        glow(c, ex, -50, 10, 'ff5a2a', 0.35 + 0.2 * math.sin(t * 2))
        el(c, ex, -50, 2.2, 2.2, 'ff8a4a', ol=0)
    # stitched mouth
    ln(c, -12, -32, 12, -34, '15111f', 1.8)
    for k in range(6):
        ln(c, -11 + k * 4.4, -37, -11 + k * 4.4, -29, '15111f', 1.4)
    # pins
    for (px, py) in ((-8, 20), (10, 30), (-4, 40)):
        ln(c, px, py, px + 8, py - 12, 'cfd3dc', 1.4)
        el(c, px + 8, py - 12, 2.4, 2.4, 'd2332b', ol=1.0)
    c.restore()
    # lemon + chilli string
    for k, (lx, ly) in enumerate(((-34, 20), (34, 20))):
        ln(c, lx, -12, lx, ly - 6, '3a3347', 1.4)
        el(c, lx, ly, 8, 10, ('f4e04a', 'c9a914'), ol=1.8)
        for j in range(3):
            pg(c, [(lx - 3 + j * 3, ly + 10), (lx - 1 + j * 3, ly + 28), (lx + 1 + j * 3, ly + 10)], ('e0432a', '9a2010'), ol=1.2)


@prop('mannequin', 272, True)
def _mannequin(c, t, sd):
    shadow(c, 0, 134, 54, 5, 0.4)
    sk = ('efe6d8', 'bfb29a')
    turn = math.sin(t * 0.5) * 3
    # stand
    ln(c, 0, 60, 0, 124, '15111f', 7)
    ln(c, 0, 60, 0, 124, '8d93a0', 4)
    el(c, 0, 128, 40, 8, ('3a3f4c', '15161c'), ol=2.4)
    # legs cut into skirt-like base
    pth(c, sp([(-24, 40), (-30, 76), (-14, 80), (0, 58), (14, 80), (30, 76), (24, 40)], True), sk, 2.4)
    # torso
    pth(c, sp([(-34, -64), (-40, -34), (-28, 4), (-26, 44), (0, 50), (26, 44), (28, 4), (40, -34), (34, -64)], True), sk, 2.6)
    ln(c, 0, -62, 0, 46, '8a7e66', 1.2, 0.5)
    c.drawPath(sp([(-24, -52), (-32, -20), (-22, 10)]), _ol(3, 'ffffff', 0.4))
    # arms
    for sx in (-1, 1):
        pth(c, sp([(sx * 34, -60), (sx * 56, -48), (sx * 62, -6), (sx * 66, 30), (sx * 56, 34), (sx * 48, -2), (sx * 40, -34)], True), sk, 2.2)
        el(c, sx * 56, -48, 7, 7, ('d9cfbb', 'a89c84'), ol=1.8)
    # neck + head, faceless
    rr(c, -8, -82, 16, 22, sk, 4, ol=2.2)
    c.save()
    pivot(c, 0, -80, turn)
    el(c, 0, -102, 22, 28, ('f7efe0', 'c9bda4'), ol=2.6)
    c.drawPath(sp([(-6, -118), (-12, -102), (-8, -86)]), _ol(3, 'ffffff', 0.5))
    # subtle shadow where face would be
    el(c, 6, -98, 9, 14, '8a7e66', ol=0, al=0.18)
    c.restore()
    # price tag swinging
    sw_ = math.sin(t * 2.2) * 8
    c.save()
    pivot(c, 38, -20, sw_)
    ln(c, 38, -20, 38, 4, '15111f', 1.0)
    rr(c, 31, 4, 14, 18, 'f4f1e8', 1, ol=1.4)
    txt(c, '999', 38, 16, 6, 'b3231c')
    c.restore()


@prop('chair', 170, True)
def _chair(c, t, sd):
    shadow(c, 0, 82, 56, 5, 0.4)
    rk = math.sin(t * 1.1) * 2.2        # eerie slow rocking
    c.save()
    pivot(c, 0, 82, rk)
    for lx in (-44, 34):
        wood(c, lx, 26, 10, 56, 2)
    wood(c, -50, 10, 100, 18, 4)                             # seat
    wood(c, -46, -80, 10, 94, 3)                              # back posts
    wood(c, 36, -80, 10, 94, 3)
    for yy in (-72, -48, -24):
        wood(c, -42, yy, 84, 11, 3, ol=2)
    for lx in (-30, 24):
        wood(c, lx, 46, 6, 36, 1, ol=1.6)
    rr(c, -46, -90, 92, 12, ('b07c47', '6f4524'), 5, ol=2.4)
    c.restore()


@prop('table', 140, True)
def _table(c, t, sd):
    shadow(c, 0, 68, 98, 6, 0.4)
    for lx in (-82, 70):
        wood(c, lx, -16, 12, 84, 2)
    wood(c, -76, 22, 152, 8, 2, ol=1.8)
    rr(c, -98, -34, 196, 22, ('b07c47', '6f4524'), 5, ol=2.6)
    rr(c, -92, -30, 184, 5, 'e0b27a', 2, ol=0, al=0.5)
    # cloth runner
    pth(c, _poly_path([(-40, -34), (40, -34), (48, -10), (-48, -10)]), ('b4304f', '6e1a30'), 1.8)
    ln(c, -44, -14, 44, -14, 'f2c75a', 1.4)
    # wood grain
    for k in range(5):
        squig(c, -88 + k * 4, -20 + (k % 2) * 3, 50 + k * 12, '5a3a20', 1.0, k, 0.5, False)


@prop('tree', 320, True)
def _tree(c, t, sd):
    r = random.Random(sd + 8)
    shadow(c, 0, 158, 70, 6, 0.4)
    sw = math.sin(t * 0.9) * 2.0
    bark = ('5d4a3a', '241a14')
    # trunk
    pth(c, sp([(-34, 158), (-22, 100), (-16, 30), (-24, -30), (-10, -60), (10, -60), (24, -30), (16, 30), (24, 100), (38, 158)], True), bark, 2.8)
    for k in range(7):
        c.drawPath(sp([(-14 + k * 5, 150), (-10 + k * 4, 90), (-12 + k * 4, 20)]), _ol(1.4, '15100c', 0.6))
    # face knot
    el(c, 0, 60, 7, 11, '08060a', ol=1.6)
    glow(c, -3, 40, 8, 'ffcf5a', 0.0)
    for ex in (-8, 8):
        el(c, ex, 30, 3.4, 5, 'ffd25a', ol=0, al=0.35 + 0.3 * math.sin(t * 0.9 + ex))
    # branches
    c.save()
    pivot(c, 0, -30, sw)
    brs = [(-80, 4, -100, -50, -70, -82), (-90, -24, -96, -70, -92, -104), (70, -8, 94, -60, 82, -96), (80, -30, 92, -90, 68, -126),
           (-40, -70, -50, -120, -40, -150), (36, -70, 44, -130, 30, -160)]
    for (x1, y1, x2, y2, x3, y3) in brs:
        p = skia.Path()
        p.moveTo(0, -30)
        p.cubicTo(x1, y1, x2, y2, x3, y3)
        c.drawPath(p, _ol(13, '15100c'))
        c.drawPath(p, _ol(8, '3b2d22'))
        for j in range(3):
            tt = 0.5 + j * 0.17
            bx = x1 * 0 + (1 - tt) ** 3 * 0 + 3 * (1 - tt) ** 2 * tt * x1 + 3 * (1 - tt) * tt * tt * x2 + tt ** 3 * x3
            by = (1 - tt) ** 3 * -30 + 3 * (1 - tt) ** 2 * tt * y1 + 3 * (1 - tt) * tt * tt * y2 + tt ** 3 * y3
            ex = bx + r.choice((-1, 1)) * r.uniform(18, 30)
            ey = by - r.uniform(10, 26)
            c.drawLine(bx, by, ex, ey, _ol(3.2, '3b2d22'))
            c.drawLine(ex, ey, ex + (ex - bx) * 0.4, ey - 10, _ol(2.0, '3b2d22'))
    # hanging leaves/strips
    for k in range(5):
        hx = -70 + k * 34
        hy = -70 + (k % 2) * 16
        ln(c, hx, hy, hx + math.sin(t * 1.4 + k) * 4, hy + 24, '4a3a2a', 1.4)
        el(c, hx + math.sin(t * 1.4 + k) * 4, hy + 28, 3, 5, ('5a6a3a', '2a3a1a'), ol=1.0)
    c.restore()
    # crow flaps occasionally
    f = max(0.0, math.sin(t * 0.7)) ** 3
    cx_, cy_ = 70, -92
    el(c, cx_, cy_, 12, 8, '0a090e', ol=0)
    el(c, cx_ + 12, cy_ - 5, 6, 5.5, '0a090e', ol=0)
    pg(c, [(cx_ + 17, cy_ - 6), (cx_ + 26, cy_ - 4), (cx_ + 17, cy_ - 3)], '5a4a2a', ol=0)
    el(c, cx_ + 14, cy_ - 6, 1.4, 1.4, 'ffd25a', ol=0)
    fa = math.sin(t * 15) * f
    pg(c, [(cx_ - 2, cy_ - 2), (cx_ - 16, cy_ - 14 - fa * 14), (cx_ - 24, cy_ - 4 - fa * 8), (cx_ - 8, cy_ + 2)], '0a090e', ol=0)
    pg(c, [(cx_ - 10, cy_ + 4), (cx_ - 24, cy_ + 12), (cx_ - 16, cy_ + 2)], '0a090e', ol=0)


@prop('gravestone', 190, True, 'gravestone_free_stone', 'stone', 'grave')
def _grave(c, t, sd):
    shadow(c, 0, 94, 66, 6, 0.4)
    # mound
    pth(c, sp([(-92, 96), (-70, 80), (-40, 76), (40, 76), (70, 80), (92, 96)], True), ('4a5a3a', '1c2614'), 2.4)
    for k in range(10):
        ln(c, -70 + k * 14, 82, -72 + k * 14, 72, '6a7a4a', 1.4, 0.8)
    st = sp([(-48, 82), (-50, -26), (-40, -62), (0, -84), (40, -62), (50, -26), (48, 82)], True)
    pth(c, st, ('b3b9c4', '6b7280'), 3)
    c.save()
    c.clipPath(st)
    # moss
    pth(c, sp([(-52, 82), (-52, 40), (-30, 56), (-10, 46), (10, 66), (30, 52), (52, 70), (52, 84)], True), ('6a8a3a', '3a5a1a'), 0, 0.85)
    pg(c, [(-50, -26), (-30, -26), (-30, 80), (-50, 80)], 'ffffff', ol=0, al=0.12)
    c.restore()
    c.drawPath(st, _ol(3))
    # engraving
    ln(c, 0, -62, 0, -26, '2a2e3a', 5)
    ln(c, -14, -50, 14, -50, '2a2e3a', 5)
    txt(c, 'R.I.P', 0, 2, 17, '3a3f4c', True, face='Georgia')
    squig(c, -26, 22, 52, '3a3f4c', 2.0, 3, 0.8, False)
    squig(c, -20, 38, 40, '3a3f4c', 1.6, 6, 0.7, False)
    # cracks
    c.drawPath(sp([(14, -76), (20, -56), (10, -40), (16, -22)]), _ol(1.6, '2a2e3a', 0.8))
    # mist at base
    for i in range(3):
        ph = (t * 0.2 + i / 3.0) % 1.0
        el(c, -60 + ph * 120, 84 - i * 3, 36, 8, 'dfe8f5', ol=0, al=math.sin(ph * PI) * 0.22)


@prop('money', 130)
def _money(c, t, sd):
    sh = math.sin(t * 1.4) * 1.5
    shadow(c, 0, 56, 80, 5, 0.3)

    def note(x, y, rot, shade=0):
        c.save()
        c.translate(x, y)
        c.rotate(rot)
        rr(c, -52, -26, 104, 52, ('bfe3b0', '6fae6a') if shade else ('d2eec0', '8cc482'), 4, ol=2.2)
        rr(c, -46, -20, 92, 40, None, 2, ol=1.2, al=0.7)
        el(c, -26, 0, 14, 14, ('a9d49c', '6fae6a'), ol=1.4)
        txt(c, '500', 24, 6, 17, '2f5a2a', True)
        txt(c, 'RUPEES', 24, -8, 6, '2f5a2a')
        squig(c, -42, 16, 36, '2f5a2a', 1.0, 3, 0.8)
        c.restore()
    note(-20 + sh, -30, -14, 1)
    note(18, -22 - sh, 10, 1)
    note(-4, 6, -3)
    # stacked bundle
    rr(c, -60, 14, 120, 34, ('c8e8b8', '7fb872'), 4, ol=2.4)
    for k in range(4):
        ln(c, -58, 20 + k * 7, 58, 20 + k * 7, '5a8f52', 1.2, 0.8)
    rr(c, -14, 10, 28, 42, ('f2e4b0', 'cbb86a'), 2, ol=2.0)
    txt(c, '500', 0, 36, 10, '6e130e')


@prop('envelope', 140)
def _envelope(c, t, sd):
    fl = math.sin(t * 1.4) * 1.5
    c.save()
    c.rotate(math.sin(t * 1.0) * 1.2)
    shadow(c, 3, 62, 82, 4, 0.25)
    rr(c, -92, -58, 184, 120, ('f6edd2', 'dcc99a'), 5, ol=2.8)
    # flap
    pth(c, sp([(-92, -58), (0, 18 + fl), (92, -58)], False) if False else _poly_path([(-92, -58), (0, 14 + fl), (92, -58)]), ('efe0b8', 'd5bd86'), 2.4)
    # inside folds
    ln(c, -92, 62, -30, -2, 'c9b27a', 1.6, 0.8)
    ln(c, 92, 62, 30, -2, 'c9b27a', 1.6, 0.8)
    # address squiggles on lower area + stamp
    squig(c, -62, 34, 76, '4a3f6a', 1.8, 3)
    squig(c, -62, 48, 56, '4a3f6a', 1.8, 8)
    rr(c, 58, -50, 24, 28, ('d6264a', 'a5251e'), 2, ol=1.8)
    rr(c, 62, -46, 16, 20, 'f6edd2', 1, ol=1.0)
    c.drawCircle(70, -34, 6, _ol(1.2, 'a5251e'))
    c.drawCircle(46, -24, 14, _ol(1.4, '4a3f6a', 0.5))
    # wax seal
    for i in range(10):
        a = i * 2 * PI / 10
        el(c, math.cos(a) * 15, 14 + fl + math.sin(a) * 15, 4.4, 4.4, 'a1211b', ol=0)
    el(c, 0, 14 + fl, 15, 15, ('d23a30', '8f1612'), ol=1.8)
    c.drawCircle(0, 14 + fl, 9.5, _ol(1.6, '6e0f0c', 0.8))
    ln(c, -4, 14 + fl, 4, 14 + fl, '6e0f0c', 1.8)
    c.restore()


@prop('laptop', 150)
def _laptop(c, t, sd):
    r = random.Random(sd + 6)
    shadow(c, 0, 62, 100, 5, 0.3)
    # screen
    rr(c, -76, -68, 152, 100, ('3a3f4c', '15161c'), 6, ol=3)
    rr(c, -69, -61, 138, 86, '05080c', 2, ol=1.4)
    glow(c, 0, -20, 110, '5ae0a0', 0.07)
    # typed code lines (progressively revealed)
    prog = (t * 10) % 60
    for k in range(9):
        L = [60, 90, 40, 110, 70, 50, 96, 30, 80][k]
        shown = max(0.0, min(L, (prog - k * 5) * 6))
        if shown > 1:
            ln(c, -62 + (k % 3) * 6, -52 + k * 9, -62 + (k % 3) * 6 + shown, -52 + k * 9, '5ae0a0' if k % 4 else 'e0c75a', 2.0, 0.9)
    if int(t * 2) % 2 == 0:
        rr(c, -62, 22, 6, 3, '5ae0a0', 0, ol=0)
    txt(c, 'NEW MESSAGE', 60, -53, 6, 'ff7a6a', True, 'r')
    pg(c, [(-69, -61), (-30, -61), (-69, -10)], 'ffffff', ol=0, al=0.05)
    el(c, 0, -64.5, 1.6, 1.6, '30e060', ol=0)
    # base
    pg(c, [(-92, 36), (92, 36), (100, 54), (-100, 54)], ('b9c0cf', '6b7487'), ol=2.6)
    rr(c, -100, 52, 200, 8, ('8e96a6', '5b6171'), 3, ol=2.2)
    pg(c, [(-76, 32), (76, 32), (84, 38), (-84, 38)], ('9aa1b0', '5b6171'), ol=1.6)
    for rw in range(3):
        for k in range(12):
            rr(c, -76 + k * 12.8 + rw * 2, 40 + rw * 4, 10.5, 3, '4a4f5e', 1, ol=0)
    rr(c, -16, 52, 32, 3, '5b6171', 1, ol=0)


@prop('fan', 120)
def _fan(c, t, sd):
    # ceiling fan seen from below-side
    rr(c, -4, -62, 8, 38, ('9aa1b0', '5b6171'), 2, ol=2)
    rr(c, -26, -30, 52, 10, ('3a3f4c', '15161c'), 4, ol=2.2)
    el(c, 0, -2, 18, 14, ('d6dbe5', '8e96a6'), ol=2.4)
    a0 = t * 1.6 * 2 * PI
    blur = skia.Paint(AntiAlias=True, Color=col('8a6a40', 0.14))
    c.drawOval(skia.Rect.MakeLTRB(-96, -8, 96, 32), blur)
    for k in range(3):
        a = a0 + k * 2 * PI / 3
        # blade as flattened ellipse rotating around hub
        ca, sa = math.cos(a), math.sin(a)
        L = 86
        x2, y2 = ca * L, 2 + sa * L * 0.22
        wd = 8 + 4 * abs(sa)
        pts = [(ca * 16, 2 + sa * 16 * 0.22 - wd * 0.3), (x2, y2 - wd * 0.5), (x2 + ca * 8, y2), (x2, y2 + wd * 0.5), (ca * 16, 2 + sa * 16 * 0.22 + wd * 0.3)]
        if sa > 0:
            pth(c, sp(pts, True), ('b98b4b', '6f4524'), 2.2)
    for k in range(3):
        a = a0 + k * 2 * PI / 3
        ca, sa = math.cos(a), math.sin(a)
        L = 86
        x2, y2 = ca * L, 2 + sa * L * 0.22
        wd = 8 + 4 * abs(sa)
        pts = [(ca * 16, 2 + sa * 16 * 0.22 - wd * 0.3), (x2, y2 - wd * 0.5), (x2 + ca * 8, y2), (x2, y2 + wd * 0.5), (ca * 16, 2 + sa * 16 * 0.22 + wd * 0.3)]
        if sa <= 0:
            pth(c, sp(pts, True), ('c9996a', '86592f'), 2.2)
    el(c, 0, 4, 12, 9, ('e2b84a', 'a07220'), ol=2.0)
    rr(c, -1, 8, 2, 20, '9aa1b0', 0, ol=0)
    ln(c, 0, 12, 0, 40, 'c9ced8', 1.2)
    el(c, 0, 42, 3, 3, 'e2b84a', ol=1.2)


@prop('switchboard', 170)
def _switchboard(c, t, sd):
    pulse = 0.5 + 0.5 * math.sin(t * 2.4)
    rr(c, -80, -88, 160, 176, ('e8e4d6', 'b9b3a0'), 8, ol=3)
    rr(c, -70, -78, 140, 156, ('f3efe2', 'cfc9b6'), 5, ol=1.6)
    for xx in (-72, 72):
        for yy in (-80, 80):
            el(c, xx, yy, 3, 3, '8a8470', ol=1.0)
    # switches (one flicks)
    for k in range(4):
        x = -50 + k * 33
        rr(c, x - 10, -66, 20, 36, ('d9d4c2', '9a9480'), 3, ol=1.8)
        on = (k == 2) and (math.sin(t * 1.3) > 0.3)
        up = k % 2 == 0 or on
        rr(c, x - 6, -62 + (0 if up else 14), 12, 18, ('ffffff', 'c9c4b0'), 2, ol=1.6)
    # indicator light
    glow(c, 50, -12, 22, 'ff3b30', 0.2 + 0.4 * pulse)
    el(c, 50, -12, 6, 6, ('ff7a6a', 'c2271d'), ol=1.6, al=0.65 + 0.35 * pulse)
    # sockets
    for k in range(2):
        x = -34 + k * 70
        rr(c, x - 22, 4, 44, 40, ('e0dcc8', 'a9a38e'), 5, ol=2.0)
        el(c, x - 8, 14, 3, 3, '15111f', ol=0)
        el(c, x + 8, 14, 3, 3, '15111f', ol=0)
        el(c, x, 32, 4, 4, '15111f', ol=0)
        ln(c, x - 7, 24, x + 7, 24, '15111f', 2.4)
    # wires & tiny spark glow
    c.drawPath(sp([(30, 44), (36, 64), (20, 80), (28, 100)]), _ol(3, '15111f'))
    c.drawPath(sp([(30, 44), (36, 64), (20, 80), (28, 100)]), _ol(1.6, 'd2332b'))
    if (t % 3.0) < 0.3:
        a = math.sin((t % 3.0) / 0.3 * PI)
        glow(c, 28, 100, 22, '8ad0ff', 0.7 * a)
    txt(c, 'MAIN', 0, 68, 9, '6b7080')


@prop('radio', 150)
def _radio(c, t, sd):
    # antenna
    ln(c, 50, -50, 82, -112, '15111f', 4)
    ln(c, 50, -50, 82, -112, 'c9ced8', 2)
    el(c, 82, -112, 3.4, 3.4, 'c9ced8', ol=1.6)
    rr(c, -86, -52, 172, 108, ('b98b4b', '6f4524'), 12, ol=3)
    rr(c, -80, -46, 160, 96, ('a8773a', '5f3a1f'), 9, ol=1.4)
    # speaker cloth
    rr(c, -72, -38, 70, 80, ('d9c89a', 'a8975f'), 6, ol=2.2)
    for k in range(9):
        ln(c, -72, -32 + k * 9, -2, -32 + k * 9, '8a7a4a', 1.2, 0.6)
    for k in range(8):
        ln(c, -66 + k * 9, -38, -66 + k * 9, 42, '8a7a4a', 1.0, 0.4)
    # dial window and needle sweeping
    rr(c, 8, -38, 66, 30, ('f4ecd2', 'dccb9c'), 4, ol=2.0)
    for k in range(10):
        ln(c, 14 + k * 5.5, -34, 14 + k * 5.5, -30 - (k % 2) * 2, '4a3f6a', 1.0)
    nx = 14 + (0.5 + 0.5 * math.sin(t * 0.7)) * 54
    ln(c, nx, -37, nx, -10, 'c2271d', 1.8)
    # knobs
    for kx in (26, 58):
        el(c, kx, 22, 12, 12, ('3a3f4c', '15161c'), ol=2.2)
        c.save()
        pivot(c, kx, 22, (kx * 3 + t * 20 * (1 if kx > 40 else 0)) % 360)
        ln(c, kx, 22, kx, 13, 'e8e4d6', 2)
        c.restore()
    el(c, 66, 4, 3.4, 3.4, ('ffa040', 'c2271d'), ol=1.2)
    glow(c, 66, 4, 12, 'ffa040', 0.35 + 0.25 * math.sin(t * 3))
    # sound waves (slow)
    for i in range(3):
        ph = (t * 0.8 + i / 3.0) % 1.0
        p = skia.Path()
        rad = 10 + ph * 26
        p.addArc(skia.Rect.MakeLTRB(-86 - rad, -rad, -86 + rad, rad), 140, 80)
        c.drawPath(p, _ol(2.4, 'ffe9a0', (1 - ph) * 0.5))
    for lx in (-70, 70):
        rr(c, lx - 5, 54, 10, 8, '3a3347', 2, ol=1.4)


@prop('ball', 116, True)
def _ball(c, t, sd):
    ph = (t * 0.9) % 1.0
    hgt = abs(math.sin(ph * PI)) * 38
    shadow(c, 0, 56, 36 - hgt * 0.25, 5, 0.35 - hgt * 0.004)
    c.save()
    c.translate(0, 56 - 40 - hgt)
    c.rotate(math.degrees(t * 1.6))
    el(c, 0, 0, 40, 40, ('ef4a3a', 'a1241a'), ol=2.8)
    c.save()
    c.clipPath(_circle_path(0, 0, 40))
    rr(c, -40, -12, 80, 24, ('ffffff', 'dcdfe8'), 0, ol=1.6)
    rr(c, -40, -3, 80, 6, '2f6fd6', 0, ol=0)
    ln(c, -4, -40, -4, 40, '15111f', 1.2, 0.4)
    c.restore()
    c.drawCircle(0, 0, 40, _ol(2.8))
    c.restore()
    # highlight (not rotating)
    el(c, -14, 56 - 40 - hgt - 18, 9, 5, 'ffffff', ol=0, al=0.45)


def _circle_path(x, y, r):
    p = skia.Path()
    p.addCircle(x, y, r)
    return p


@prop('umbrella', 200)
def _umbrella(c, t, sd):
    sw = math.sin(t * 1.3) * 3
    c.save()
    pivot(c, 0, 90, sw)
    # handle shaft
    c.drawPath(sp([(0, -10), (0, 78), (0, 90), (14, 100), (24, 92), (24, 84)]), _ol(8, '15111f'))
    c.drawPath(sp([(0, -10), (0, 78), (0, 90), (14, 100), (24, 92), (24, 84)]), _ol(4, 'b98b4b'))
    # canopy
    can = sp([(-96, 20), (-80, -30), (-40, -72), (0, -84), (40, -72), (80, -30), (96, 20)], False)
    cp = skia.Path(can)
    cp.quadTo(66, 6, 48, 22)
    cp.quadTo(32, 6, 16, 22)
    cp.quadTo(0, 6, -16, 22)
    cp.quadTo(-32, 6, -48, 22)
    cp.quadTo(-66, 6, -96, 20)
    cp.close()
    pth(c, cp, ('3a3f5c', '15162a'), 2.8)
    c.save()
    c.clipPath(cp)
    for k in (-72, -40, -14, 14, 40, 72):
        ln(c, 0, -84, k * 1.35, 24, '0a0b18', 1.8, 0.8)
        ln(c, 0, -84, k * 1.35 + 3, 24, '6a70a0', 1.0, 0.3)
    pg(c, [(-70, -30), (-40, -66), (-30, -40)], 'ffffff', ol=0, al=0.12)
    c.restore()
    c.drawPath(cp, _ol(2.8))
    ln(c, 0, -88, 0, -98, '15111f', 4)
    c.restore()
    # raindrops falling from the rim
    for i in range(4):
        ph = (t * 1.0 + i * 0.25) % 1.0
        x = -80 + i * 54 + (i % 2) * 10
        el(c, x, 28 + ph * 60, 1.6, 3.2, '9ac0ff', ol=0, al=1 - ph)


# --------------------------------------------------------------------------- fallback + entry point
def _unknown(c, t, sd):
    """Mysterious wrapped parcel with a question mark."""
    bob = math.sin(t * 1.6) * 1.5
    c.save()
    c.translate(0, bob)
    rr(c, -62, -50, 124, 100, ('c9a06a', '8a6a3a'), 8, ol=2.8)
    rr(c, -10, -50, 20, 100, ('b3231c', '7a150f'), 0, ol=1.6)
    rr(c, -62, -8, 124, 16, ('b3231c', '7a150f'), 0, ol=1.6)
    el(c, -12, -56, 16, 9, ('d2332b', '8f1612'), ol=1.8)
    el(c, 12, -56, 16, 9, ('d2332b', '8f1612'), ol=1.8)
    el(c, 0, -54, 6, 6, ('7a150f', '4a0e09'), ol=1.6)
    txt(c, '?', 0, 40, 30, 'fff0d0')
    c.restore()


_ALIAS = {'police': 'police_jeep', 'jeep': 'police_jeep', 'cctv_monitor': 'cctv_screen', 'monitor': 'cctv_screen', 'screen': 'cctv_screen',
          'mobile': 'phone', 'cell': 'phone', 'cycle': 'bicycle', 'bike': 'bicycle', 'flashlight': 'torch', 'cylinder': 'gas_cylinder',
          'cash': 'money', 'notes': 'money', 'paper': 'note', 'cloth': 'saree', 'tea': 'chai', 'cup': 'chai', 'thali': 'plate',
          'wall_clock': 'clock', 'watch': 'clock', 'voodoo': 'effigy', 'scarecrow': 'effigy', 'puppet': 'doll', 'cabinet': 'switchboard'}

for _a, _b in _ALIAS.items():
    if _b in GROUND:
        GROUND.add(_a)


def draw(canvas, name, x, y, size, t, seed):
    """(x, y) = centre in pixels (bottom-centre for GROUND props); size = width in px."""
    key = str(name or '').lower().strip().replace(' ', '_').replace('-', '_')
    key = _ALIAS.get(key, key)
    spec = _R.get(key)
    if spec is None:
        fn, H, ground = _unknown, 120, False
    else:
        fn, H, ground = spec
    s = max(size, 1.0) / 200.0
    n = canvas.getSaveCount()
    canvas.save()
    try:
        canvas.translate(x, (y - H * s / 2) if ground else y)
        canvas.scale(s, s)
        fn(canvas, float(t), int(seed) & 0x7FFFFFFF)
    except Exception:
        canvas.restoreToCount(n)
        canvas.save()
        try:
            canvas.translate(x, (y - 60 * s) if ground else y)
            canvas.scale(s, s)
            _unknown(canvas, float(t), 0)
        except Exception:
            pass
    finally:
        canvas.restoreToCount(n)


def names():
    return sorted(_R)

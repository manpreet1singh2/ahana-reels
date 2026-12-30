"""Full-frame atmosphere effects (skia). Soft, never strobing. Canvas is 1080x1920."""
import math
import random
import zlib

import skia

W, H = 1080, 1920
FLOOR = 1250
PI = math.pi
_C = {}


def _col(h, a=1.0):
    return (int(max(0.0, min(1.0, a)) * 255) << 24) | h


def _rng(name, seed):
    return random.Random(zlib.crc32(('%s:%d' % (name, int(seed))).encode()))


def _radial(c, x, y, r, rgb, a, sx=1.0, sy=1.0):
    if a <= 0.002 or r <= 0:
        return
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeRadial((x, y), r, [_col(rgb, a), _col(rgb, a * 0.4), _col(rgb, 0)], [0.0, 0.5, 1.0]))
    c.save()
    c.translate(x, y)
    c.scale(sx, sy)
    c.translate(-x, -y)
    c.drawCircle(x, y, r, p)
    c.restore()


def _smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def rain(c, t, seed):
    d = _C.get(('rain', seed))
    if d is None:
        r = _rng('rain', seed)
        d = [(r.uniform(-120, W + 120), r.uniform(0, H), r.uniform(0.7, 1.3), r.random()) for _ in range(150)]
        _C[('rain', seed)] = d
    slant = 0.22
    p = skia.Paint(AntiAlias=True, StrokeCap=skia.Paint.kRound_Cap)
    for i, (x, y0, sp, ph) in enumerate(d):
        speed = 1500 * sp
        y = (y0 + t * speed) % (H + 200) - 100
        xx = x - y * slant
        L = 34 + 30 * sp
        a = 0.16 + 0.2 * ph
        p.setStrokeWidth(1.6 + ph * 1.2)
        p.setColor(_col(0xCFE0FF, a))
        c.drawLine(xx, y, xx - L * slant, y + L, p)
    # splashes near floor line
    sp_ = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.6)
    for i in range(14):
        ph = (t * 1.7 + i * 0.37 + d[i][3]) % 1.0
        x = d[i][0] % W
        y = FLOOR + 20 + (i * 53 % 280)
        sp_.setColor(_col(0xCFE0FF, (1 - ph) * 0.35))
        c.drawOval(skia.Rect.MakeLTRB(x - 4 - 14 * ph, y - 1.5 - 4 * ph, x + 4 + 14 * ph, y + 1.5 + 4 * ph), sp_)
    # cool damp tint
    c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Color=_col(0x1A2A5A, 0.10)))


def fog(c, t, seed):
    d = _C.get(('fog', seed))
    if d is None:
        r = _rng('fog', seed)
        d = [(r.uniform(0, 1), r.uniform(FLOOR - 420, FLOOR + 380), r.uniform(280, 520), r.uniform(0.012, 0.03), r.uniform(0.6, 1.2), r.random() * 6) for _ in range(9)]
        _C[('fog', seed)] = d
    for (x, y, rad, spd, sy, ph) in d:
        px = ((x + t * spd) % 1.0) * (W + 2 * rad) - rad
        py = y + math.sin(t * 0.3 + ph) * 18
        _radial(c, px, py, rad, 0xC8D2E6, 0.20 + 0.05 * math.sin(t * 0.4 + ph), 1.0, 0.38 * sy)
    g = skia.Paint()
    g.setShader(skia.GradientShader.MakeLinear([(0, FLOOR - 160), (0, FLOOR + 100), (0, FLOOR + 420)],
                                               [_col(0xC8D2E6, 0), _col(0xC8D2E6, 0.14), _col(0xC8D2E6, 0)], [0.0, 0.45, 1.0]))
    c.drawRect(skia.Rect.MakeLTRB(0, FLOOR - 160, W, FLOOR + 420), g)


def lightning(c, t, seed):
    """One soft flash every ~7 s: smooth rise (0.12 s), long smooth decay (0.9 s). No strobing."""
    period = 7.0
    k = int(t // period)
    r = random.Random(k * 7919 + seed)
    ts = t - k * period
    start = 1.2 + r.random() * 3.5
    dt = ts - start
    if dt < 0 or dt > 1.2:
        return
    env = _smooth(dt / 0.14) * (1 - _smooth((dt - 0.14) / 1.0))
    c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Color=_col(0xDCE6FF, 0.20 * env)))
    _radial(c, r.uniform(250, 830), 120, 900, 0xFFFFFF, 0.2 * env, 1.0, 1.1)
    # faint bolt fades with the flash
    x = r.uniform(200, 880)
    y = -20
    p = skia.Path()
    p.moveTo(x, y)
    for _ in range(9):
        x += r.uniform(-50, 50)
        y += r.uniform(60, 110)
        p.lineTo(x, y)
    a = 0.6 * env
    c.drawPath(p, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=9, Color=_col(0xBFD4FF, a * 0.35)))
    c.drawPath(p, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3, Color=_col(0xFFFFFF, a)))


def flicker(c, t, seed):
    s = seed * 1.3
    v = 0.5 + 0.28 * math.sin(t * 7.1 + s) + 0.18 * math.sin(t * 12.3 + s * 2.1) + 0.14 * math.sin(t * 2.9 + s * 0.6)
    v = max(0.0, min(1.0, v))
    c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Color=_col(0x000008, 0.04 + 0.16 * (1 - v))))


def dust(c, t, seed):
    d = _C.get(('dust', seed))
    if d is None:
        r = _rng('dust', seed)
        d = [(r.uniform(0, W), r.uniform(200, 1500), r.uniform(1.2, 3.4), r.uniform(8, 26), r.random() * 6.28, r.uniform(0.2, 0.7)) for _ in range(70)]
        _C[('dust', seed)] = d
    p = skia.Paint(AntiAlias=True)
    for (x, y, rad, sp, ph, a) in d:
        px = (x + math.sin(t * 0.5 + ph) * 26 + t * sp * 0.6) % W
        py = (y - t * sp + math.cos(t * 0.4 + ph) * 14) % H
        tw = 0.6 + 0.4 * math.sin(t * 1.3 + ph)
        p.setColor(_col(0xFFF1D0, a * tw * 0.7))
        c.drawCircle(px, py, rad, p)
    # soft light shaft
    sh = skia.Paint()
    sh.setShader(skia.GradientShader.MakeLinear([(0, 0), (0, 1200)], [_col(0xFFE8B0, 0.07), _col(0xFFE8B0, 0)]))
    c.drawPath(_poly([(150, 0), (330, 0), (700, 1200), (380, 1200)]), sh)


def _poly(pts):
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    return p


def fireflies(c, t, seed):
    d = _C.get(('ff', seed))
    if d is None:
        r = _rng('ff', seed)
        d = [(r.uniform(80, W - 80), r.uniform(700, 1300), r.uniform(30, 120), r.uniform(0.2, 0.6), r.random() * 6.28, r.random() * 6.28) for _ in range(16)]
        _C[('ff', seed)] = d
    for (x, y, amp, sp, ph, ph2) in d:
        px = x + math.sin(t * sp + ph) * amp
        py = y + math.sin(t * sp * 1.3 + ph2) * amp * 0.6
        a = 0.5 + 0.5 * math.sin(t * 1.1 + ph * 3)
        a = a * a
        _radial(c, px, py, 26, 0xD6FF5A, 0.45 * a)
        c.drawCircle(px, py, 2.6, skia.Paint(AntiAlias=True, Color=_col(0xF6FFB0, 0.4 + 0.6 * a)))


def smoke(c, t, seed):
    d = _C.get(('smoke', seed))
    if d is None:
        r = _rng('smoke', seed)
        d = [(r.uniform(0.2, 0.8), r.random(), r.uniform(0.08, 0.16), r.uniform(60, 120), r.random() * 6.28) for _ in range(12)]
        _C[('smoke', seed)] = d
    for (x, ph0, sp, rad, ph) in d:
        ph_ = (t * sp + ph0) % 1.0
        px = x * W + math.sin(ph_ * 6 + ph) * 60 + ph_ * 40
        py = FLOOR + 140 - ph_ * 900
        a = math.sin(ph_ * PI) * 0.22
        _radial(c, px, py, rad * (0.6 + ph_ * 1.6), 0x9AA0AE, a)


def speed_lines(c, t, seed):
    d = _C.get(('sl', seed))
    if d is None:
        r = _rng('sl', seed)
        d = [(r.uniform(0, 2 * PI), r.uniform(0.2, 1.0), r.uniform(0.4, 1.0), r.random()) for _ in range(46)]
        _C[('sl', seed)] = d
    cx, cy = W / 2, 820
    p = skia.Paint(AntiAlias=True, StrokeCap=skia.Paint.kRound_Cap)
    for (ang, l0, wid, ph) in d:
        f = (t * 1.6 * l0 + ph) % 1.0
        r0 = 330 + f * 900
        r1 = r0 + 90 + 260 * l0
        p.setStrokeWidth(2 + 4 * wid)
        p.setColor(_col(0xFFFFFF, 0.16 * math.sin(f * PI) * wid))
        ca, sa = math.cos(ang), math.sin(ang)
        c.drawLine(cx + ca * r0, cy + sa * r0, cx + ca * r1, cy + sa * r1, p)


def heartbeat(c, t, seed):
    ph = (t / 1.05) % 1.0

    def bump(c0, w):
        return math.exp(-((ph - c0) / w) ** 2)
    v = max(bump(0.10, 0.05), 0.7 * bump(0.32, 0.06))
    p = skia.Paint()
    p.setShader(skia.GradientShader.MakeRadial((W / 2, H / 2), 1150, [_col(0x7A0000, 0), _col(0x7A0000, 0.10 + 0.22 * v), _col(0x300000, 0.22 + 0.28 * v)], [0.45, 0.8, 1.0]))
    c.drawRect(skia.Rect.MakeWH(W, H), p)


def embers(c, t, seed):
    d = _C.get(('em', seed))
    if d is None:
        r = _rng('em', seed)
        d = [(r.uniform(0, W), r.random(), r.uniform(0.08, 0.2), r.random() * 6.28) for _ in range(34)]
        _C[('em', seed)] = d
    for (x, ph0, sp, ph) in d:
        f = (t * sp + ph0) % 1.0
        px = x + math.sin(f * 8 + ph) * 30
        py = FLOOR + 100 - f * 1100
        _radial(c, px, py, 12, 0xFF7A1A, math.sin(f * PI) * 0.5)
        c.drawCircle(px, py, 2.0, skia.Paint(AntiAlias=True, Color=_col(0xFFC060, math.sin(f * PI))))


def vignette(c, t, seed):
    p = skia.Paint()
    p.setShader(skia.GradientShader.MakeRadial((W / 2, H / 2), 1150, [_col(0x000000, 0), _col(0x000000, 0.25), _col(0x000000, 0.6)], [0.5, 0.8, 1.0]))
    c.drawRect(skia.Rect.MakeWH(W, H), p)


_FX = {'rain': rain, 'fog': fog, 'mist': fog, 'lightning': lightning, 'flicker': flicker, 'dust': dust, 'fireflies': fireflies,
       'smoke': smoke, 'speed_lines': speed_lines, 'heartbeat': heartbeat, 'embers': embers, 'vignette': vignette}


def draw(canvas, name, t, seed):
    fn = _FX.get(str(name or '').lower().strip())
    if fn is None:
        return
    n = canvas.getSaveCount()
    canvas.save()
    try:
        fn(canvas, float(t), int(seed) & 0x7FFFFFFF)
    except Exception:
        pass
    finally:
        canvas.restoreToCount(n)

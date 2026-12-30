"""Story scenes from AI stills, brought to life.

One picture per scene, and on top of it everything that makes a still feel filmed: a slow
camera, fog drifting in two layers, dust in the light, rain, lightning, a flickering lamp,
film grain and a vignette. Every layer is built once per render; a frame is then a handful
of uint8 OpenCV operations, so a one-minute Reel renders in about a minute on two cores.
"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageFilter

W, H, FPS = 1080, 1920, 30
ROOM = 1.16                      # the still is kept this much larger than the frame, for camera moves
OUTDOOR = {"road", "forest", "station", "haveli", "rooftop", "train"}
MOVES = ("push", "pull", "left", "push", "right", "pull", "rise", "push", "fall", "pull")


def fit_still(im: Image.Image) -> np.ndarray:
    """Covers the frame with camera room to spare, sharpened and graded once."""
    tw, th = round(W * ROOM), round(H * ROOM)
    s = max(tw / im.width, th / im.height)
    im = im.convert("RGB").resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = (im.width - tw) // 2, (im.height - th) // 2
    im = im.crop((x, y, x + tw, y + th)).filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
    a = np.asarray(im)
    # One grade for every picture, whatever model made it: deeper blacks, a gentle S-curve,
    # cool shadows and warm lights. Applied through look-up tables.
    v = np.arange(256, dtype=np.float32) / 255
    curve = np.clip((v - .035) / .965, 0, 1); curve = curve * curve * (3 - 2 * curve) * .55 + curve * .45
    lut = lambda lo, hi: np.clip((curve + lo * (1 - curve) ** 3 + hi * curve ** 3) * 255, 0, 255).astype(np.uint8)
    return cv2.merge([cv2.LUT(a[:, :, 0], lut(-.012, .03)), cv2.LUT(a[:, :, 1], lut(.0, .008)), cv2.LUT(a[:, :, 2], lut(.03, -.03))])


def night_grade() -> np.ndarray:
    """A 256x1x3 look-up table (BGR-agnostic: pass RGB frames) for the drawn scenes: darker mids,
    blacks pulled down and tinted cold, highlights kept warm. Cheap: one LUT pass per frame."""
    v = np.arange(256, dtype=np.float32) / 255
    c = np.clip((v - .03) / .97, 0, 1) ** 1.18                     # darker overall, deeper shadows
    c = c * c * (3 - 2 * c) * .4 + c * .6                          # a gentle S for contrast
    lut = lambda lo, hi: np.clip((c + lo * (1 - c) ** 3 + hi * c ** 3) * 255, 0, 255).astype(np.uint8)
    return np.dstack([lut(-.015, .025), lut(.004, .005), lut(.035, -.03)]).reshape(256, 1, 3)


def _cloud(h: int, w: int, beta: float, rng, stretch: float = 5.0) -> np.ndarray:
    """Soft noise that tiles in both directions (it is built in the frequency domain).
    `stretch` makes the shapes wider than tall, as fog banks are."""
    f = np.fft.rfft2(rng.standard_normal((h, w)).astype(np.float32))
    ky, kx = np.meshgrid(np.fft.fftfreq(h), np.fft.rfftfreq(w), indexing="ij")
    k = np.sqrt(ky ** 2 + (kx * stretch) ** 2); k[0, 0] = 1
    x = np.fft.irfft2(f / k ** beta, s=(h, w))
    x = (x - x.min()) / (np.ptp(x) + 1e-9)
    return x.astype(np.float32)


class Air:
    """Everything that floats between the camera and the picture."""

    def __init__(self, seed: int):
        rng = np.random.default_rng(seed)
        ramp = np.linspace(0, 1, H, dtype=np.float32)[:, None]
        low = np.clip((ramp - .42) / .5, 0, 1) ** 1.25 * .9 + np.clip((.2 - ramp) / .2, 0, 1) * .22 + .1   # ground fog, a little haze on top
        self.fog = []
        for beta, gain, tint in ((1.55, 96, (.80, .90, 1.0)), (1.25, 70, (.92, .95, 1.0))):
            c = _cloud(H // 4, W // 2, beta, rng)                     # quarter size; fog has no fine detail
            c = np.clip((c - .34) / .5, 0, 1) ** 1.3
            c = cv2.resize(c, (W, H), interpolation=cv2.INTER_CUBIC) * low * gain
            t = np.dstack([np.clip(c * k, 0, 255) for k in tint]).astype(np.uint8)
            self.fog.append(np.ascontiguousarray(np.concatenate([t, t], axis=1)))   # twice as wide: slide a window along it
        # Grain is kept faint and soft: strong per-frame noise costs the encoder (and Instagram's own
        # re-encode) far more bits than it gives back in film feel.
        g = cv2.GaussianBlur(rng.standard_normal((4, H, W)).astype(np.float32).transpose(1, 2, 0), (0, 0), 1.1).transpose(2, 0, 1) * 7.0
        self.grain = [(cv2.merge([np.clip(x, 0, 255).astype(np.uint8)] * 3), cv2.merge([np.clip(-x, 0, 255).astype(np.uint8)] * 3)) for x in g]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        r = np.sqrt(((xx - W / 2) / (W * .78)) ** 2 + ((yy - H * .46) / (H * .70)) ** 2)
        v = np.clip(r - .5, 0, 1) ** 1.7 * 150 + np.clip((yy - H * .70) / (H * .30), 0, 1) ** 1.5 * 34   # darker below, where the subtitles sit
        self.vig = cv2.merge([np.clip(v, 0, 255).astype(np.uint8)] * 3)
        n = 46
        self.dust = dict(x=rng.uniform(0, W, n), y=rng.uniform(0, H, n), vx=rng.uniform(-14, 22, n), vy=rng.uniform(-20, -4, n),
                         ph=rng.uniform(0, 6.28, n), r=rng.integers(2, 6, n), a=rng.uniform(.25, .8, n))
        self.sprite = {}
        for rad in range(2, 6):
            k = np.mgrid[-rad * 2:rad * 2 + 1, -rad * 2:rad * 2 + 1].astype(np.float32)
            self.sprite[rad] = np.exp(-(k[0] ** 2 + k[1] ** 2) / (rad * rad * .9))[:, :, None] * np.float32([1, .93, .78])
        s = np.zeros((H * 2, W), np.float32)
        for _ in range(560):
            x, y, ln = rng.integers(0, W), rng.integers(0, H), rng.integers(26, 70)
            cv2.line(s, (int(x), int(y)), (int(x - ln * .16), int(y + ln)), float(rng.uniform(.25, .7)), 1, cv2.LINE_AA)
        s[H:] = s[:H]
        self.rain = cv2.merge([np.clip(cv2.GaussianBlur(s, (0, 0), .6) * 150, 0, 255).astype(np.uint8)] * 3)
        self.wob = rng.standard_normal(4000).astype(np.float32)

    def noise(self, t: float, rate: float, lane: int = 0) -> float:
        """Smooth random value in -1..1 that changes `rate` times a second."""
        x = t * rate + lane * 97.3; i = int(x); u = x - i; u = u * u * (3 - 2 * u)
        return float(np.clip(self.wob[i % 3999] * (1 - u) + self.wob[(i + 1) % 3999] * u, -1.6, 1.6) / 1.6)

    def jolt(self, f: np.ndarray, t: float, since: float) -> np.ndarray:
        """A camera knock: the whole picture jumps for a moment."""
        amp = 15.0 * max(0.0, 1 - since / 1.4) ** 1.5
        m = np.float32([[1.03, 0, -W * .015 + amp * self.noise(t, 13, 3)], [0, 1.03, -H * .015 + amp * self.noise(t, 11, 4)]])
        return cv2.warpAffine(f, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def apply(self, f: np.ndarray, t: float, i: int, fog: float, fx: set, since: float, vignette: bool = True) -> np.ndarray:
        if "rain" in fx:
            y = int(H - (t * 1500) % H)
            cv2.add(f, self.rain[y:y + H], dst=f)
        for n, (tex, speed) in enumerate(zip(self.fog, (17, -31))):
            x = int(t * speed) % W
            cv2.addWeighted(f, 1.0, tex[:, x:x + W], fog * (1 + .16 * self.noise(t, .25, n + 5)), 0, dst=f)
        d = self.dust
        for j in range(len(d["x"])):
            rad = int(d["r"][j]); sp = self.sprite[rad]; n = sp.shape[0]
            x = int((d["x"][j] + d["vx"][j] * t + 18 * np.sin(t * .7 + d["ph"][j])) % (W - n)); y = int((d["y"][j] + d["vy"][j] * t) % (H - n))
            a = d["a"][j] * (.55 + .45 * np.sin(t * 1.9 + d["ph"][j])) * (90 if fog < .5 else 70)
            roi = f[y:y + n, x:x + n]
            cv2.add(roi, (sp * a).astype(np.uint8), dst=roi)
        if vignette:
            cv2.subtract(f, self.vig, dst=f)
        gp, gn = self.grain[(i // 2) % len(self.grain)]            # new grain every second frame
        cv2.add(f, gp, dst=f); cv2.subtract(f, gn, dst=f)
        gain = 1.0
        if "flicker" in fx:                                    # a lamp or tube light that cannot make up its mind
            n = self.noise(t, 9, 1)
            gain *= 1 - (.34 if n > .55 else .05 * abs(n))
        else:
            gain *= 1 + .022 * self.noise(t, 2.2, 2)
        if "flash" in fx and since < .7:                       # lightning: two quick strikes
            gain *= 1 + .95 * max(0, 1 - since / .2) + .3 * max(0, 1 - abs(since - .42) / .2)   # one strike and a weak echo, never a strobe
        if abs(gain - 1) > .004:
            cv2.convertScaleAbs(f, dst=f, alpha=gain, beta=0)
        return f


class Cinematic:
    """One AI still per scene with a moving camera and living air."""
    scores = "AI stills, one per scene"

    def __init__(self, cfg, script, spans, env, seed, stills: list[Image.Image], fog: float = 1.0):
        self.sc, self.spans, self.fog = script["scenes"], spans, fog
        fitted: dict[int, np.ndarray] = {}          # a picture that comes back in a later scene is prepared once
        self.stills = []
        for s in stills:
            if id(s) not in fitted:
                fitted[id(s)] = fit_still(s)
            self.stills.append(fitted[id(s)])
        self.air = Air(seed)

    def camera(self, k: int, u: float, t: float, fx: set, since: float) -> np.ndarray:
        s = self.sc[k]; src = self.stills[k]; hs, ws = src.shape[:2]
        d = max(1.5, self.spans[k]["t1"] - self.spans[k]["t0"])
        move = s.get("move") or ("push" if s.get("shot") == "close" else MOVES[k % len(MOVES)])
        e = u * u * (3 - 2 * u) * .5 + u * .5                     # mostly linear, soft at both ends
        travel = min(ROOM - 1.015, .026 * d + .02)                # the same calm speed whatever the scene length
        z0, cx, cy = 1.03, ws / 2, hs / 2
        if move == "push": z = z0 + travel * e
        elif move == "pull": z = z0 + travel * (1 - e)
        else:
            z = z0 + travel * .55 + .012 * e
            slack_x, slack_y = (ws - W * ROOM / z) / 2, (hs - H * ROOM / z) / 2
            if move in ("left", "right"): cx += (1 if move == "right" else -1) * slack_x * (2 * e - 1) * .9
            else: cy += (1 if move == "fall" else -1) * slack_y * (2 * e - 1) * .9
        if "punch" in fx and since < .5:                          # a short jab towards the subject
            z += .035 * (1 - since / .5) ** 2
        if "shake" in fx:
            amp = 7.0 * (max(0, 1 - since / 1.6) * .8 + .2)
            cx += amp * self.air.noise(t, 13, 3); cy += amp * self.air.noise(t, 11, 4)
        zp = z / ROOM
        hw, hh = W / (2 * zp), H / (2 * zp)
        cx, cy = min(max(cx, hw), ws - hw), min(max(cy, hh), hs - hh)
        m = np.float32([[zp, 0, W / 2 - zp * cx], [0, zp, H / 2 - zp * cy]])
        return cv2.warpAffine(src, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def frame(self, i: int, k: int) -> np.ndarray:
        t = i / FPS; sp = self.spans[k]; since = t - sp["t0"]
        u = min(1.0, max(0.0, since / max(.01, sp["t1"] - sp["t0"])))
        s = self.sc[k]; fx = set(s.get("fx") or ())
        f = self.camera(k, u, t, fx, since)
        fog = s.get("fog", .62 if s.get("setting") in OUTDOOR else .26) * self.fog
        return self.air.apply(f, t, i, fog, fx, since)

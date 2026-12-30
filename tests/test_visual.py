"""The picture side of a Reel: Hindi text shaping, hook, closing card, grade. No video is rendered."""
import numpy as np

from factory import cinema, render


def _hi():
    render.LANG = "hi"
    for f in (render.caption_img, render.hook_img, render.end_img):
        f.cache_clear()


def test_hindi_is_shaped_by_skia_not_pillow():
    _hi()
    f = render.font(80, 800)
    assert isinstance(f, render.SkFont)
    # a shaped word is narrower than its letters laid side by side (i-matra and conjuncts are joined)
    assert f.getlength("रवि") < f.getlength("र") + f.getlength("व") + f.getlength("ि") + 1
    assert render.caption_img("रवि टिकट").any()


def test_captions_stay_inside_instagram_safe_area():
    _hi()
    im = render.caption_img("सुनसान सड़क पर रवि आख़िरी बस का इंतज़ार कर रहा था और कोई नहीं था")
    cols = np.where(im[:, :, 3].max(axis=0) > 0)[0]
    assert cols.min() >= 100 and cols.max() <= 980          # clear of the right-hand buttons
    assert render.CAP_Y + im.shape[0] // 2 <= 1536           # above Instagram's caption strip


def test_hook_is_readable_and_inside_the_grid_crop():
    _hi()
    im = render.hook_img("रात की आख़िरी बस, और एक टिकट जो दस साल पुरानी निकली")
    assert im.shape[1] == render.W and im[:, :, 3].max() == 255
    assert render.HOOK_Y >= 285 and render.HOOK_Y + im.shape[0] < 1000


def test_end_card_uses_cta_and_optional_question():
    _hi()
    plain = render.end_img("अगली कहानी के लिए फ़ॉलो करें")
    asked = render.end_img("अगली कहानी के लिए फ़ॉलो करें", "क्या आप उस बस में चढ़ते?", render.SHARE_HI)
    assert asked.shape[0] > plain.shape[0] > 0
    assert 1000 + asked.shape[0] // 2 <= 1480                  # clear of the caption strip
    cols = np.where(asked[:, :, 3].max(axis=0) > 0)[0]
    assert cols.min() >= 100 and cols.max() <= 980


def test_night_grade_is_a_darker_monotone_curve():
    g = cinema.night_grade()
    assert g.shape == (256, 1, 3) and g.dtype == np.uint8
    assert (np.diff(g[:, 0, :].astype(int), axis=0) >= 0).all()
    assert g[128, 0].mean() < 128                              # darker mids
    assert g[10, 0, 2] > g[10, 0, 0]                           # shadows lean cold


def test_lightning_is_one_strike_not_a_strobe():
    air = cinema.Air(1)
    f = np.full((cinema.H, cinema.W, 3), 100, np.uint8)
    peaks = []
    for k in range(0, 21):                                     # 0 .. 0.7 s
        peaks.append(int(air.apply(f.copy(), 0.0, 0, 0.0, {"flash"}, k / 30)[1000, 540].mean()))
    # brightness rises once, then falls; no second near-full-strength peak
    top = max(peaks)
    later = [p for p in peaks[10:] if p > 100 + .5 * (top - 100)]
    assert not later


def test_english_subtitles_follow_the_hindi_speech():
    scenes = [{"say": "एक। दो तीन।", "say_en": "It was late, and the road was empty. Nobody came."}]
    caps = [{"t0": 1.0, "t1": 2.0, "text": "एक।"}, {"t0": 2.5, "t1": 3.5, "text": "दो"}, {"t0": 3.5, "t1": 4.5, "text": "तीन।"}]
    spans = [{"t0": 0.0, "t1": 6.0}]
    assert render.english(scenes and {"scenes": scenes})
    out = render.english_caps(scenes, caps, spans)
    assert out and all(len(c["text"].split()) <= 6 for c in out)
    assert all(a["t1"] <= b["t0"] + 1e-6 for a, b in zip(out, out[1:]))
    assert out[0]["t0"] == 1.0 and abs(out[-1]["t1"] - 4.5) < 1e-6
    assert out[-1]["text"] == "Nobody came."              # the second sentence sits on the second Hindi sentence
    assert not render.english({"scenes": [{"say": "x"}]})

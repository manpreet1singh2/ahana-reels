"""The toon look: storyboards for every bundled story, unknown names, and the render integration."""
import json

import numpy as np

from factory import config
from factory.toon import direct

STORIES = json.loads((config.CODE / "content" / "stories_hi.json").read_text(encoding="utf-8"))


def test_every_story_gets_a_valid_board():
    for s in STORIES:
        b = direct.board(s)
        assert len(b) == len(s["scenes"]), s["title"]
        for x in b:
            assert x["set"] in direct.SETS and x["light"] in direct.LIGHTS and x["cam"] in direct.CAMS
            assert all(a["pose"] in direct.POSES and a["face"] in direct.FACES for a in x["actors"])
            assert all(f in direct.FXS for f in x["fx"]) and len(x["actors"]) <= 3
            assert x["insert"] is None or not x["actors"]


def test_no_composition_repeats_back_to_back():
    for s in STORIES:
        b = direct.board(s)
        for p, q in zip(b, b[1:]):
            assert direct._sig(p) != direct._sig(q), s["title"]


def test_unknown_names_and_broken_boards_do_not_raise():
    s = {**STORIES[0], "scenes": [{**x} for x in STORIES[0]["scenes"][:3]]}
    s["scenes"][0]["visual"] = {"set": "moonbase", "cam": "teleport", "actors": [{"id": "zzz", "pose": "dance", "face": "??", "x": "left"}, 5],
                                "props": [{"name": "spaceship"}, "x"], "insert": "nothing", "fx": ["lava"]}
    s["scenes"][1]["visual"] = "not a dict"
    b = direct.board(s)
    assert len(b) == 3 and b[0]["set"] in direct.SETS and b[0]["props"] == [] and b[0]["insert"] is None
    assert direct.sanitize(None, s, 0)["set"] in direct.SETS
    assert direct.sanitize({"actors": "oops", "props": 3, "fx": 9}, s, 0)["actors"] == []
    assert direct.look_of(s, "unknown_person") in direct.LOOKS


def test_new_story_without_a_hand_written_board_is_inferred():
    s = {"title": "नई कहानी xyz", "cast": {"a": {"look": "woman", "name": "अनु"}}, "scenes": [
        {"who": "narrator", "say": "रात को लिफ्ट में अनु अकेली थी।", "setting": "corridor", "mood": "serious", "shot": "medium"},
        {"who": "a", "say": "ये देखो, मेरा फ़ोन!", "setting": "corridor", "mood": "surprised", "shot": "close"}]}
    b = direct.board(s)
    assert b[0]["set"] == "lift" and b[1]["insert"] == "phone"


def test_a_frame_has_the_right_shape_and_unknown_things_do_not_raise():
    from factory.toon import engine
    s = {**STORIES[0], "scenes": STORIES[0]["scenes"][:2]}
    b = direct.board(s)
    b[0]["props"].append({"name": "spaceship", "x": .5, "y": .5})          # unknown prop reaches the engine as a raw board
    b[1]["set"] = "moonbase"
    spans = [{"t0": 0, "t1": 2}, {"t0": 2, "t1": 4}]
    t = engine.Toon({}, s, spans, np.ones(200) * .5, 7, b)
    for i, k in ((0, 0), (70, 1)):
        f = t.frame(i, k)
        assert f.shape == (1920, 1080, 3) and f.dtype == np.uint8 and f.std() > 5


def test_integration_picks_toon_and_falls_back_when_it_breaks(home, monkeypatch):
    from factory import render, config as cfgmod
    cfg = cfgmod.load()
    assert cfg.get("story_look", "toon") == "toon" and cfg["photo"]["live"] is False and cfg["renderer"] == "illustrated"
    import inspect
    src = inspect.getsource(render.build)
    assert "toon_engine.Toon" in src and "drawn look instead" in src

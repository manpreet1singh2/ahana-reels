"""Animated cartoon scenes drawn in code (Skia) that show what a story's narration says. See CONTRACT.md.

    direct.board(script)  -> one storyboard dict per scene
    engine.Toon(...).frame(i, k) -> RGB frame
Imported lazily so that a problem in one drawing module can never stop the factory from starting.
"""


def board(script: dict) -> list[dict]:
    from . import direct
    return direct.board(script)


def Toon(*a, **k):
    from . import engine
    return engine.Toon(*a, **k)

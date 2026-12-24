"""Checks on a generated picture before it may be kept.

The photoreal model draws exposed skin far more readily than it was asked to (read on
24 Dec 2026: of the first eight photo sets every one held pictures that were unfit, from
sleeveless and low-cut clothes to nudity). So every picture ComfyUI makes is read by an exposure
detector before it is kept, and one that shows anything it should not is thrown away.

The detector is NudeNet (https://github.com/notAI-tech/NudeNet, AGPL-3.0; code and model are
used unchanged and are not part of this repository). It is installed only where photos are made:
    pip install --no-deps nudenet==3.4.2
Without it no picture passes: making photos stops rather than go on unchecked.
"""
from __future__ import annotations

import numpy as np

# What must never be in a picture. The detector's other classes (a covered chest, a face, feet)
# are fine.
EXPOSED = {"FEMALE_BREAST_EXPOSED", "FEMALE_GENITALIA_EXPOSED", "MALE_GENITALIA_EXPOSED", "BUTTOCKS_EXPOSED", "ANUS_EXPOSED",
           "BELLY_EXPOSED", "ARMPITS_EXPOSED", "MALE_BREAST_EXPOSED"}
_det = None


class NoDetector(RuntimeError):
    pass


def detector():
    global _det
    if _det is None:
        try:
            from nudenet import NudeDetector
        except Exception as e:
            raise NoDetector(f"the exposure detector is not installed ({type(e).__name__}: {e}); no photo is kept without it") from e
        _det = NudeDetector()
    return _det


def exposed(img: np.ndarray) -> list[str]:
    """What the detector finds on an RGB picture that must not be shown, e.g.
    ['BELLY_EXPOSED 0.81']; [] when it finds nothing of the kind. The detector's own floor is a
    score of 0.25, and anything above it counts: a picture wrongly thrown away costs two minutes,
    one wrongly kept does harm."""
    found = detector().detect(np.ascontiguousarray(img[:, :, ::-1]))      # it expects BGR, as OpenCV reads a file
    return sorted(f"{d['class']} {d['score']:.2f}" for d in found if d["class"] in EXPOSED)

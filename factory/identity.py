"""Locks one face and one voice, and refuses anything that drifts from them."""
from __future__ import annotations

import hashlib
import json

import cv2
import numpy as np

from . import avatar, config, db, voice

LOCK = config.IDENTITY / "locked.json"
CAND = config.IDENTITY / "candidates"


class IdentityError(RuntimeError):
    pass


def locked() -> dict:
    return json.loads(LOCK.read_text()) if LOCK.exists() else {}


def _save(k: str, v: dict) -> None:
    d = locked(); d[k] = v
    LOCK.write_text(json.dumps(d, indent=1))
    db.log("identity", f"locked {k}")


def sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------- face recognition
_det = _rec = None


def _models():
    global _det, _rec
    if _det is None:
        d, r = config.MODELS / "face_detection_yunet_2023mar.onnx", config.MODELS / "face_recognition_sface_2021dec.onnx"
        if not d.exists() or not r.exists():
            raise FileNotFoundError("Face check models missing. Run scripts/download_models.sh face")
        _det = cv2.FaceDetectorYN.create(str(d), "", (320, 320), .7)
        _rec = cv2.FaceRecognizerSF.create(str(r), "")
    return _det, _rec


def faces(img: np.ndarray) -> list[tuple[np.ndarray, float, float]]:
    """[(embedding, detector score, share of frame height)] for an RGB image."""
    det, rec = _models()
    k = min(1.0, 960 / max(img.shape[:2]))
    b = np.ascontiguousarray(cv2.resize(img, None, fx=k, fy=k)[:, :, ::-1])
    det.setInputSize((b.shape[1], b.shape[0]))
    _, f = det.detect(b)
    return [(rec.feature(rec.alignCrop(b, x)).copy(), float(x[-1]), float(x[3] / b.shape[0])) for x in (f if f is not None else [])]


def cosine(a, b) -> float:
    a, b = np.ravel(a), np.ravel(b)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def face_score(img: np.ndarray, reference: np.ndarray | None = None) -> float:
    """Similarity to the locked face. -1 when there is not exactly one face."""
    ref = reference if reference is not None else np.array(locked()["comfyui"]["embedding"], np.float32)
    f = faces(img)
    return cosine(f[0][0], ref) if len(f) == 1 else -1.0


# ------------------------------------------------------------------- locking
def lock_illustrated() -> None:
    p = config.IDENTITY / "reference_illustrated.png"
    cv2.imwrite(str(p), avatar.portrait()[:, :, ::-1])
    _save("illustrated", {"fingerprint": avatar.face_fingerprint(), "reference": p.name, "sha256": sha(p), "at": db.now()})


def lock_voice(cfg: dict) -> None:
    a, _, _ = voice.speak(cfg, [{"say": "Hi, I'm Ahana. This is what I always sound like."}])
    v = cfg["voice"]
    _save("voice", {"voice": v["voice"], "speed": v["speed"], "pitch_hz": round(voice.pitch(a), 1),
                    "model_sha256": sha(config.MODELS / "voices-v1.0.bin"), "at": db.now()})


def generate_candidates(cfg: dict, n: int = 4, seed: int = 4100) -> list[str]:
    from . import comfy
    from .content import profile
    CAND.mkdir(exist_ok=True)
    out = []
    for i in range(n):
        look = profile().get("photoreal_look", {}).get("prompt") or profile()["prompt_core"]
        img = comfy.still(cfg, look + ", looking at camera, neutral relaxed expression, head and shoulders, soft window light, plain warm grey wall, 85mm", seed + i, None)
        p = CAND / f"{i + 1}.png"; cv2.imwrite(str(p), img[:, :, ::-1])
        out.append(f"{p}  faces found: {len(faces(img))}")
    comfy.free(cfg)
    return out


def lock_candidate(i: int, replace: bool = False) -> None:
    if "comfyui" in locked() and not replace:
        raise IdentityError("A photoreal face is already locked. Use --replace to change who the influencer is.")
    img = cv2.imread(str(CAND / f"{i}.png"))
    if img is None:
        raise IdentityError(f"No candidate {i}")
    f = faces(img[:, :, ::-1])
    if len(f) != 1:
        raise IdentityError(f"Candidate {i} has {len(f)} detectable faces; pick one with exactly one")
    p = config.IDENTITY / "reference_photoreal.png"; cv2.imwrite(str(p), img)
    _save("comfyui", {"reference": p.name, "sha256": sha(p), "embedding": np.ravel(f[0][0]).tolist(), "at": db.now()})


def check(cfg: dict) -> dict:
    """Run before every render. 'ok' must be true or nothing is generated."""
    d, bad = locked(), []
    v, lv = cfg["voice"], d.get("voice")
    if not lv:
        bad.append("voice is not locked")
    elif (v["voice"], v["speed"]) != (lv["voice"], lv["speed"]):
        bad.append(f"voice changed from {lv['voice']}@{lv['speed']} to {v['voice']}@{v['speed']}")
    r = d.get(cfg["renderer"])
    if not r:
        bad.append(f"no locked face for the {cfg['renderer']} renderer")
    else:
        p = config.IDENTITY / r["reference"]
        if not p.exists() or sha(p) != r["sha256"]:
            bad.append("reference image is missing or was modified")
        if cfg["renderer"] == "illustrated" and r["fingerprint"] != avatar.face_fingerprint():
            bad.append("face measurements differ from the locked ones")
    return {"ok": not bad, "problems": bad, "renderer": cfg["renderer"]}

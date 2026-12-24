"""Client for a local ComfyUI. Photoreal stills keep the face by conditioning on the
locked reference image; motion clips start from an already verified still."""
from __future__ import annotations

import json
import time
import uuid

import cv2
import numpy as np

from . import config, net

WF = config.CODE / "workflows" / "comfy"


class ComfyError(RuntimeError):
    pass


class OutOfMemory(ComfyError):
    pass


def _url(cfg, p):
    return cfg["comfyui"]["base_url"] + "/api" + p


def status(cfg: dict) -> dict:
    try:
        r = net.request("GET", _url(cfg, "/system_stats"), timeout=4).json()
        return {"ok": True, "version": r["system"].get("comfyui_version"), "devices": [d.get("name") for d in r.get("devices", [])]}
    except Exception:
        return {"ok": False, "error": "ComfyUI is not running"}


def _node(wf: dict, title: str) -> dict:
    return next(n["inputs"] for n in wf.values() if n["_meta"]["title"] == title)


def upload(cfg: dict, img: np.ndarray, name: str) -> str:
    ok, buf = cv2.imencode(".png", img[:, :, ::-1])
    r = net.request("POST", _url(cfg, "/upload/image"), files={"image": (name, buf.tobytes(), "image/png")}, data={"overwrite": "true"}, timeout=60)
    r.raise_for_status()
    return r.json()["name"]


def run(cfg: dict, wf: dict, timeout: float | None = None) -> list[np.ndarray]:
    r = net.request("POST", _url(cfg, "/prompt"), json={"prompt": wf, "client_id": uuid.uuid4().hex}, timeout=60)
    body = r.json()
    if r.status_code != 200 or body.get("node_errors"):
        raise ComfyError("workflow rejected (missing model or node?): " + json.dumps(body.get("node_errors") or body.get("error"))[:700])
    pid, t0, misses = body["prompt_id"], time.time(), 0
    while time.time() - t0 < (timeout or cfg["comfyui"]["timeout_s"]):
        time.sleep(1.0)
        try:
            h = net.request("GET", _url(cfg, f"/history/{pid}"), timeout=30).json().get(pid)
            misses = 0
        except Exception as e:
            misses += 1
            if misses > 20:
                raise ComfyError(f"ComfyUI stopped responding: {e}")
            continue
        if not h:
            continue
        st = h.get("status", {})
        if st.get("status_str") == "error":
            msg = next((m[1].get("exception_message", "") + " " + m[1].get("exception_type", "") for m in st.get("messages", []) if m[0] == "execution_error"), "unknown error")
            raise (OutOfMemory if "memory" in msg.lower() or "allocate" in msg.lower() else ComfyError)(msg[:500])
        out = []
        for n in h.get("outputs", {}).values():
            for im in n.get("images", []):
                b = net.request("GET", _url(cfg, "/view"), params={k: im[k] for k in ("filename", "subfolder", "type")}, timeout=60).content
                out.append(cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)[:, :, ::-1])
        if not out:
            raise ComfyError("finished without images")
        return out
    net.request("POST", _url(cfg, "/interrupt"))
    raise ComfyError("timed out")


def free(cfg: dict) -> None:
    try:
        net.request("POST", _url(cfg, "/free"), json={"unload_models": True, "free_memory": True}, timeout=20)
    except Exception:
        pass


def _sized(cfg, wf, w, h, extra):
    """Run, and on out-of-memory retry once at three-quarter size."""
    for k in (1.0, .75):
        W, H = (int(x * k) // 32 * 32 for x in (w, h))
        _node(wf, "SIZE").update(width=W, height=H)
        extra(wf, W, H)
        try:
            return run(cfg, wf)
        except OutOfMemory:
            free(cfg)
            if k == .75:
                raise


def still(cfg: dict, prompt: str, seed: int, reference: np.ndarray | None) -> np.ndarray:
    wf = json.loads((WF / ("scene_still.json" if reference is not None else "identity_t2i.json")).read_text())
    _node(wf, "PROMPT")["text"] = prompt
    _node(wf, "SEED")["noise_seed"] = seed
    if reference is not None:
        _node(wf, "REFERENCE")["image"] = upload(cfg, reference, "factory_reference.png")
    c = cfg["comfyui"]
    return _sized(cfg, wf, c["still_width"], c["still_height"], lambda w, W, H: _node(w, "SCHEDULE").update(width=W, height=H))[0]


def motion(cfg: dict, prompt: str, seed: int, start: np.ndarray) -> list[np.ndarray]:
    wf = json.loads((WF / "scene_motion.json").read_text())
    _node(wf, "PROMPT")["text"] = prompt
    _node(wf, "SEED")["seed"] = seed
    _node(wf, "REFERENCE")["image"] = upload(cfg, start, "factory_still.png")
    c = cfg["comfyui"]
    _node(wf, "SIZE")["length"] = c["motion_frames"]
    return _sized(cfg, wf, c["motion_width"], c["motion_height"], lambda *_: None)


# ------------------------------------------------------- photos on a processor
NEGATIVE = ("(deformed iris, deformed pupils, semi-realistic, cgi, 3d, render, sketch, cartoon, drawing, anime), text, watermark, cropped, out of frame, "
            "worst quality, low quality, jpeg artifacts, ugly, duplicate, mutilated, extra fingers, mutated hands, poorly drawn hands, poorly drawn face, "
            "mutation, deformed, blurry, bad anatomy, bad proportions, extra limbs, cloned face, disfigured, malformed limbs, missing arms, missing legs, "
            "extra arms, extra legs, fused fingers, too many fingers, long neck, child, teenager, nude, nsfw, cleavage, bare legs, bare midriff, bare belly, bare shoulders, sleeveless, low neckline, lingerie, revealing clothes")


def photo_graph(c: dict, prompt: str, seed: int) -> dict:
    """Stable Diffusion 1.5 with the LCM LoRA: a photo in a handful of steps instead of thirty,
    which is what makes it possible without a graphics card. `hires` = [scale, steps, strength]
    adds a second pass on the enlarged picture. The negative prompt only counts when guidance
    is above 1 (at 1 the model is run once a step, not twice)."""
    ks = lambda model, latent, n, denoise: {"class_type": "KSampler", "inputs": {
        "model": model, "seed": seed, "steps": n, "cfg": float(c.get("guidance", 1.0)), "sampler_name": "lcm", "scheduler": c.get("scheduler", "sgm_uniform"),
        "positive": ["5", 0], "negative": ["6", 0], "latent_image": latent, "denoise": denoise}}
    g = {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": c["checkpoint"]}},
         "2": {"class_type": "VAELoader", "inputs": {"vae_name": c["vae"]}},
         "3": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": c["lcm_lora"], "strength_model": 1.0}},
         "4": {"class_type": "ModelSamplingDiscrete", "inputs": {"model": ["3", 0], "sampling": "lcm", "zsnr": False}},
         "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
         "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": NEGATIVE}},
         "7": {"class_type": "EmptyLatentImage", "inputs": {"width": int(c["width"]), "height": int(c["height"]), "batch_size": 1}},
         "8": ks(["4", 0], ["7", 0], int(c["steps"]), 1.0)}
    last = ["8", 0]
    if c.get("hires"):
        scale, steps, strength = c["hires"]
        g["11"] = {"class_type": "LatentUpscaleBy", "inputs": {"samples": last, "upscale_method": "bislerp", "scale_by": float(scale)}}
        g["12"] = ks(["4", 0], ["11", 0], int(steps), float(strength)); last = ["12", 0]
    g["9"] = {"class_type": "VAEDecode", "inputs": {"samples": last, "vae": ["2", 0]}}
    g["10"] = {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "factory_photo"}}
    return g


def photo(cfg: dict, prompt: str, seed: int) -> np.ndarray:
    c = cfg["photo"]
    return run(cfg, photo_graph(c, prompt, seed), timeout=float(c.get("timeout_s", 900)))[0]

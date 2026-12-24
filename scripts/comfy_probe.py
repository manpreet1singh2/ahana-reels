"""Measures what ComfyUI can do on a machine without a graphics card.

Makes a set of test photos with different settings, times each one, and (when the face models
are there) measures how alike the same character's face stays from photo to photo. Writes
probe_out/report.md and the photos next to it. Posts nothing and touches no state.
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from PIL import Image

BASE = "http://127.0.0.1:" + os.environ.get("COMFY_PORT", "8188") + "/api"
OUT = Path(os.environ.get("PROBE_OUT", "probe_out")); OUT.mkdir(parents=True, exist_ok=True)
BUDGET = float(os.environ.get("PROBE_BUDGET_S", 40 * 60))
ONLY = set(filter(None, os.environ.get("PROBE_ONLY", "").split(",")))
T0 = time.time()

CKPT, VAE, LCM = "realistic-vision-v6.safetensors", "vae-ft-mse-840000.safetensors", "lcm-lora-sd15.safetensors"
NEG = ("(deformed iris, deformed pupils, semi-realistic, cgi, 3d, render, sketch, cartoon, drawing, anime), text, watermark, cropped, "
       "out of frame, worst quality, low quality, jpeg artifacts, ugly, duplicate, mutilated, extra fingers, mutated hands, poorly drawn hands, "
       "poorly drawn face, mutation, deformed, blurry, bad anatomy, bad proportions, extra limbs, cloned face, disfigured, malformed limbs, "
       "missing arms, missing legs, extra arms, extra legs, fused fingers, too many fingers, long neck, child, teenager, nude, nsfw, cleavage, bare legs, lingerie")
TAIL = ", natural skin texture, film grain, photorealistic"
MAA = "a 75 year old Indian woman with silver hair in a low bun, deep wrinkles, thin face, small red bindi, faded white cotton sari"
DINU = "a 50 year old Indian postman with a thick grey moustache, short grey hair, khaki uniform shirt, canvas shoulder bag"
P = {
    "woman_close": f"RAW photo, close-up portrait of {MAA}, gentle hopeful smile, moist eyes, sitting outdoors in soft evening light, shallow depth of field, 85mm" + TAIL,
    "gate_two": f"RAW photo, {MAA} sitting on a wooden bench beside the iron gate of an old-age home, {DINU} stands facing her and hands her a bundle of letters, evening light, small town street in India, 35mm photograph" + TAIL,
    "postman_road": f"RAW photo, {DINU} pushing an old bicycle along a dusty village road at dusk, the charred ruin of a burnt house behind him, overcast sky, moody, 35mm photograph" + TAIL,
    "letters_desk": "RAW photo, close-up of a man's weathered hands holding a bundle of old yellowed envelopes tied with thread, on a worn wooden desk in a small Indian post office, warm light of a desk lamp at night, shallow depth of field, 50mm" + TAIL,
    "ruin_night": "RAW photo, the charred ruin of a burnt village house in India at night, blackened walls and fallen roof beams, moonlight, thin mist on the ground, eerie, empty, 24mm photograph, film grain, photorealistic",
    "woman_gate": f"RAW photo, medium shot of {MAA} sitting alone on a wooden bench beside an iron gate, hands folded in her lap, looking down the road, waiting, late afternoon light, 50mm" + TAIL,
    "woman_letters": f"RAW photo, medium close-up of {MAA} pressing a bundle of old letters to her forehead with both hands, eyes closed, tears on her cheek, evening light, 85mm" + TAIL,
    "woman_window": f"RAW photo, {MAA} standing at a window of a dim room, looking outside, soft side light on her face, three-quarter view, 50mm" + TAIL,
    "postman_close": f"RAW photo, close-up portrait of {DINU}, worried thoughtful look, in a small post office, warm lamp light, 85mm" + TAIL,
    "postman_desk": f"RAW photo, medium shot of {DINU} sitting at a wooden desk in a small post office at night, reading an old ledger under a desk lamp, 35mm photograph" + TAIL,
}


def call(path: str, data: dict | None = None, timeout: float = 60):
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode() if data is not None else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def graph(prompt: str, w: int, h: int, steps: int, cfg: float, seed: int, *, lcm: bool = True, sampler: str = "lcm", scheduler: str = "sgm_uniform",
          tome: float = 0.0, shrink: float = 0.0, hires: tuple | None = None, upscale: str | None = None, freeu: bool = False, hyper: int = 0) -> dict:
    g = {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
         "2": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
         "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
         "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": NEG}},
         "7": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}}}
    m = ["1", 0]
    if lcm:
        g["3"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": m, "lora_name": LCM, "strength_model": 1.0}}
        g["4"] = {"class_type": "ModelSamplingDiscrete", "inputs": {"model": ["3", 0], "sampling": "lcm", "zsnr": False}}
        m = ["4", 0]
    if freeu:
        g["11"] = {"class_type": "FreeU_V2", "inputs": {"model": m, "b1": 1.3, "b2": 1.4, "s1": 0.9, "s2": 0.2}}; m = ["11", 0]
    if tome:
        g["12"] = {"class_type": "TomePatchModel", "inputs": {"model": m, "ratio": tome}}; m = ["12", 0]
    if hyper:
        g["19"] = {"class_type": "HyperTile", "inputs": {"model": m, "tile_size": hyper, "swap_size": 2, "max_depth": 0, "scale_depth": False}}; m = ["19", 0]
    base = m
    if shrink:
        g["13"] = {"class_type": "PatchModelAddDownscale", "inputs": {"model": m, "block_number": 3, "downscale_factor": shrink, "start_percent": 0.0, "end_percent": 0.35,
                                                                    "downscale_after_skip": True, "downscale_method": "bicubic", "upscale_method": "bicubic"}}
        m = ["13", 0]
    ks = lambda model, latent, n, denoise: {"class_type": "KSampler", "inputs": {"model": model, "seed": seed, "steps": n, "cfg": cfg, "sampler_name": sampler, "scheduler": scheduler,
                                                                                 "positive": ["5", 0], "negative": ["6", 0], "latent_image": latent, "denoise": denoise}}
    g["8"] = ks(m, ["7", 0], steps, 1.0); last = ["8", 0]
    if hires:                                   # (scale, steps, denoise): a second pass on the enlarged latent
        g["14"] = {"class_type": "LatentUpscaleBy", "inputs": {"samples": last, "upscale_method": "bislerp", "scale_by": hires[0]}}
        g["15"] = ks(base, ["14", 0], hires[1], hires[2]); last = ["15", 0]
    g["9"] = {"class_type": "VAEDecode", "inputs": {"samples": last, "vae": ["2", 0]}}; img = ["9", 0]
    if upscale:
        g["16"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": upscale}}
        g["17"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["16", 0], "image": img}}
        g["18"] = {"class_type": "ImageScale", "inputs": {"image": ["17", 0], "upscale_method": "lanczos", "width": 1264, "height": 2240, "crop": "center"}}
        img = ["18", 0]
    g["10"] = {"class_type": "SaveImage", "inputs": {"images": img, "filename_prefix": "probe"}}
    return g


def run(g: dict, limit: float = 1500) -> tuple[Image.Image, float]:
    t = time.time()
    body = json.loads(call("/prompt", {"prompt": g, "client_id": uuid.uuid4().hex}))
    if body.get("node_errors"):
        raise RuntimeError("rejected: " + json.dumps(body["node_errors"])[:600])
    pid = body["prompt_id"]
    while time.time() - t < limit:
        time.sleep(.5)
        h = json.loads(call("/history/" + pid)).get(pid)
        if not h:
            continue
        st = h.get("status", {})
        if st.get("status_str") == "error":
            raise RuntimeError(next((m[1].get("exception_message", "") for m in st.get("messages", []) if m[0] == "execution_error"), "error")[:400])
        for n in h.get("outputs", {}).values():
            for im in n.get("images", []):
                raw = call("/view?" + urllib.parse.urlencode({k: im[k] for k in ("filename", "subfolder", "type")}))
                return Image.open(io.BytesIO(raw)).convert("RGB"), time.time() - t
    call("/interrupt", {})
    raise RuntimeError("timed out")


ROWS: list[dict] = []


def shot(name: str, key: str, w: int, h: int, steps: int, cfg: float, seed: int = 7001, note: str = "", **kw) -> Image.Image | None:
    tag = name.split("-")[0]
    if ONLY and tag not in ONLY:
        return None
    if time.time() - T0 > BUDGET:
        ROWS.append({"name": name, "error": "skipped: out of time"}); return None
    try:
        im, s = run(graph(P[key], w, h, steps, cfg, seed, **kw))
    except Exception as e:   # one failed setting must not stop the others
        ROWS.append({"name": name, "error": f"{type(e).__name__}: {e}"}); print(name, "FAILED", e, flush=True); return None
    im.save(OUT / f"{name}.jpg", quality=92)
    ROWS.append({"name": name, "prompt": key, "size": f"{im.width}x{im.height}", "steps": steps, "cfg": cfg, "seconds": round(s, 1), "note": note})
    print(f"{name}: {s:.1f} s  {im.width}x{im.height}", flush=True)
    return im


def face_table() -> list[str]:
    """How alike the same character's face is across the photos (SFace cosine; 0.363 is the model's own 'same person' line)."""
    try:
        import cv2
        import numpy as np
        m = Path(os.environ.get("FACTORY_MODELS", "models"))
        det = cv2.FaceDetectorYN.create(str(m / "face_detection_yunet_2023mar.onnx"), "", (320, 320), .7)
        rec = cv2.FaceRecognizerSF.create(str(m / "face_recognition_sface_2021dec.onnx"), "")
    except Exception as e:
        return [f"Face check not available: {type(e).__name__}: {e}"]
    emb = {}
    for p in sorted(OUT.glob("*.jpg")):
        b = cv2.imread(str(p)); k = min(1.0, 960 / max(b.shape[:2])); b = cv2.resize(b, None, fx=k, fy=k)
        det.setInputSize((b.shape[1], b.shape[0])); _, f = det.detect(b)
        fs = sorted((f if f is not None else []), key=lambda x: -x[2] * x[3])
        emb[p.stem] = [(rec.feature(rec.alignCrop(b, x)).ravel().copy(), round(float(x[3] / b.shape[0]), 2)) for x in fs]
    cos = lambda a, b: float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))
    lines = ["| photo | faces found (share of height) |", "|---|---|"] + [f"| {k} | {', '.join(str(h) for _, h in v) or 'none'} |" for k, v in emb.items()]
    for who, pick in (("the old woman", "woman"), ("the postman", "postman")):
        ks = [k for k, v in emb.items() if pick in k and len(v) == 1]
        if len(ks) < 2:
            continue
        lines += ["", f"Same-face score for {who} (one face in the photo), every pair:", "", "| | " + " | ".join(ks) + " |", "|---|" + "---|" * len(ks)]
        for a in ks:
            lines.append(f"| {a} | " + " | ".join("" if a == b else f"{cos(emb[a][0][0], emb[b][0][0]):.2f}" for b in ks) + " |")
    return lines


# Second round: the same six pictures of one story under different settings, one setting a job.
KAKA = "(an elderly Indian man, 70 years old:1.3), thin face, white hair, (bushy white moustache:1.2), weathered brown skin, faded khaki shirt, brown woollen shawl over his shoulders"
SUDHA = "(a 28 year old Indian woman:1.3), long black hair in a single braid, small bindi, (mustard yellow cotton sari:1.2)"
POST = "(a 50 year old Indian man, a postman:1.3), (thick grey moustache:1.2), short grey hair, khaki uniform shirt, canvas shoulder bag"
OLDW = "(an elderly Indian woman, 75 years old:1.3), (silver hair in a low bun:1.2), deep wrinkles, thin face, small red bindi, (plain white cotton sari:1.2)"
P.update({
    "kaka_close": f"RAW photo, close-up portrait of {KAKA}, calm serious eyes, sitting by the rusted gate of an old village school, soft late afternoon light, shallow depth of field" + TAIL,
    "sudha_medium": f"RAW photo, medium close-up of {SUDHA}, curious questioning look, standing outside an old abandoned village school with peeling yellow walls, soft late afternoon light, shallow depth of field" + TAIL,
    "school_wide": "RAW photo, wide shot of an old abandoned single-storey village school building in north India, peeling yellow walls, broken windows, rusted iron gate, empty courtyard with dry leaves, late afternoon light, no people, 24mm photograph, film grain, photorealistic",
    "bell_close": "RAW photo, close-up of an old brass school bell hanging from a wooden beam, a frayed rope below it, peeling yellow wall behind, late afternoon light, shallow depth of field, no people, 85mm photograph, film grain, photorealistic",
    "postman_walk": f"RAW photo, {POST} pushing an old bicycle along a dusty village road at dusk, the charred ruin of a burnt house behind him, overcast sky, moody, 35mm photograph" + TAIL,
    "oldwoman_close": f"RAW photo, close-up portrait of {OLDW}, gentle hopeful smile, moist eyes, sitting outdoors in soft evening light, shallow depth of field, 85mm" + TAIL,
})
SIX = ("kaka_close", "sudha_medium", "school_wide", "bell_close", "postman_walk", "oldwoman_close")
SETS = {
    "1": dict(size=(512, 896), steps=6, cfg=1.8, note="LCM 6 steps, guidance 1.8"),
    "2": dict(size=(512, 896), steps=6, cfg=1.0, note="LCM 6 steps, guidance 1 (weights in the prompt only)"),
    "3": dict(size=(448, 800), steps=5, cfg=1.5, note="448x800, LCM 5 steps, guidance 1.5"),
    "4": dict(size=(512, 896), steps=14, cfg=5.0, note="no LCM: DPM++ 2M Karras 14 steps, guidance 5", kw=dict(lcm=False, sampler="dpmpp_2m", scheduler="karras"), only=("kaka_close", "sudha_medium", "postman_walk")),
    "5": dict(size=(512, 896), steps=6, cfg=1.8, note="as set 1 with HyperTile 256", kw=dict(hyper=256)),
    "6": dict(size=(512, 896), steps=8, cfg=2.5, note="LCM 8 steps, guidance 2.5", only=("kaka_close", "sudha_medium", "postman_walk", "oldwoman_close")),
}


def main() -> None:
    stats = json.loads(call("/system_stats"))
    t = time.time(); warm = None
    try:
        run(graph("a photo of a tree", 256, 256, 1, 1.0, 1))
        warm = round(time.time() - t, 1)
    except Exception as e:
        print("warm-up failed:", e, flush=True)
        ROWS.append({"name": "warm-up", "error": f"{type(e).__name__}: {e}"})
    st = SETS.get(os.environ.get("PROBE_SET", ""))
    if warm is not None and st:
        for i, k in enumerate(st.get("only", SIX)):
            shot(f"S{os.environ['PROBE_SET']}-{k}", k, *st["size"], st["steps"], st["cfg"], seed=8101 + SIX.index(k), note=st["note"], **st.get("kw", {}))
    elif warm is not None:
        A, B = (512, 896), (640, 1152)
        for k in ("woman_close", "gate_two", "postman_road", "letters_desk", "ruin_night"):
            shot(f"A-{k}", k, *A, 6, 1.0, note="LCM, 6 steps")
    cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
    sysi = stats.get("system", {})
    lines = ["# ComfyUI on this machine (no graphics card)", "",
             f"- Processor: {cpu}, {os.cpu_count()} threads; memory {sysi.get('ram_total', 0) / 2**30:.1f} GB",
             f"- ComfyUI {sysi.get('comfyui_version')}, PyTorch {sysi.get('pytorch_version')}, Python {str(sysi.get('python_version', '')).split()[0]}",
             f"- ComfyUI started with: {os.environ.get('COMFY_FLAGS', '(default flags)')}; test set: {os.environ.get('PROBE_SET', 'first round')}",
             f"- Loading the model and a first tiny picture: {warm} s", f"- Whole test: {(time.time() - T0) / 60:.1f} minutes", "",
             "| test | scene | size | steps | guidance | seconds | what |", "|---|---|---|---|---|---|---|"]
    for r in ROWS:
        lines.append(f"| {r['name']} | | | | | | {r['error']} |" if "error" in r else
                     f"| {r['name']} | {r['prompt']} | {r['size']} | {r['steps']} | {r['cfg']} | {r['seconds']} | {r['note']} |")
    lines += ["", "## Faces", ""] + face_table()
    try:
        pid = int(Path(os.path.expanduser(os.environ.get("COMFY_HOME", "~/comfy"))).joinpath("comfy.pid").read_text())
        peak = next(int(l.split()[1]) for l in open(f"/proc/{pid}/status") if l.startswith("VmHWM"))
        lines += ["", f"Most memory ComfyUI used: {peak / 2**20:.1f} GB"]
    except Exception:
        pass
    (OUT / "report.md").write_text("\n".join(lines) + "\n")
    (OUT / "report.json").write_text(json.dumps(ROWS, indent=1))
    print("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main())

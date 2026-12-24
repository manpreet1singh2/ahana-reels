from __future__ import annotations

import argparse
import getpass
import json
import platform
import shutil
import subprocess
import sys

from . import config, content, db, identity, pipeline, publisher, secrets


def _sh(*a) -> str:
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return ""


def audit() -> dict:
    mac = sys.platform == "darwin"
    if mac:
        ram = int(_sh("sysctl", "-n", "hw.memsize") or 0) / 2 ** 30; cpu = _sh("sysctl", "-n", "machdep.cpu.brand_string")
    else:
        import os
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30; cpu = platform.processor() or platform.machine()
    free = shutil.disk_usage(config.ROOT).free / 1e9
    gpu = "Apple GPU, shares system memory" if mac and platform.machine() == "arm64" else (_sh("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader") or "none found")
    can = gpu != "none found"
    rec = ("illustrated only" if not can or ram < 15.5 else
           "illustrated; photoreal stills are possible but tight (set comfyui.motion_clips: 0)" if ram < 23 else
           "photoreal stills with 1 motion clip per Reel" if ram < 47 else "photoreal stills with 2 or more motion clips per Reel")
    if can and free < 60:
        rec += f". Photoreal models need about 60 GB free; you have {free:.0f} GB"
    return {"os": f"{platform.system()} {platform.mac_ver()[0] or platform.release()}", "chip": cpu, "gpu": gpu, "ram_gb": round(ram, 1), "free_disk_gb": round(free, 1),
            "python": platform.python_version(), "node": _sh("node", "-v") or "missing", "ffmpeg": (_sh("ffmpeg", "-version").split(" Copyright")[0] or "missing"),
            "ollama": _sh("ollama", "--version") or "missing", "recommended": rec}


def doctor(cfg) -> int:
    from . import comfy, llm
    rows = [("FFmpeg", bool(shutil.which("ffmpeg") and shutil.which("ffprobe")), "brew install ffmpeg"),
            ("Voice model", (config.MODELS / "kokoro-v1.0.int8.onnx").exists(), "scripts/download_models.sh voice"),
            ("Face-check models", (config.MODELS / "face_recognition_sface_2021dec.onnx").exists(), "scripts/download_models.sh face")]
    i = identity.check(cfg); rows.append(("Identity locked", i["ok"], "; ".join(i["problems"])))
    ok, why = llm.available(cfg); rows.append(("Script model (Ollama)", ok, why + "; the bundled scripts are used until then"))
    if cfg["renderer"] == "comfyui":
        c = comfy.status(cfg); rows.append(("ComfyUI", c["ok"], c.get("error", "")))
    rows.append(("Three test videos", publisher.tests_passed(cfg) >= 3, "./factoryctl test-videos"))
    rows.append(("Instagram verified", bool(db.get("ig_verified")), "./factoryctl instagram connect"))
    for n, good, fix in rows:
        print(f"  {'OK     ' if good else 'MISSING'}  {n}" + ("" if good else f"   -> {fix}"))
    return 0 if all(r[1] for r in rows) else 1


def main() -> None:
    p = argparse.ArgumentParser(prog="factoryctl", description="AI influencer Reels factory"); s = p.add_subparsers(dest="cmd", required=True)
    for n, h in (("audit", "inspect this computer"), ("doctor", "check that everything is in place"), ("serve", "run the dashboard and API"), ("produce", "write and render today's Reels now"),
                 ("tick", "run one publishing check now"), ("go-live", "allow real publishing"), ("go-offline", "stop real publishing"), ("post-tests", "queue the passed test videos for posting"), ("cloud-run", "one full cycle for GitHub Actions"), ("diagnose-upload", argparse.SUPPRESS), ("writer-probe", "test the cloud story writer; posts nothing"), ("next-wait", argparse.SUPPRESS), ("wait-for-slot", argparse.SUPPRESS), ("status-md", argparse.SUPPRESS), ("pause", "pause everything"), ("resume", "resume"), ("status", "short summary"), ("n8n-credential", argparse.SUPPRESS),
                 ("photo-keys", argparse.SUPPRESS)):
        s.add_parser(n, help=h)
    ph = s.add_parser("photos", help="make photoreal stills for the coming stories with ComfyUI; posts nothing"); ph.add_argument("--minutes", type=float)
    for n in ("photo-need", "photo-reuse", "photo-checkpoints"):
        x = s.add_parser(n, help=argparse.SUPPRESS); x.add_argument("--shard", default=""); x.add_argument("--stories", default=None)
    ph.add_argument("--shard", default="", help="i/n: this run takes every n-th story, starting at the i-th")
    ph.add_argument("--stories", default=None, help="only these stories (their keys, comma-separated)")
    s.add_parser("photo-jobs", help=argparse.SUPPRESS).add_argument("--most", type=int, default=14)
    pu = s.add_parser("photo-unpack", help=argparse.SUPPRESS); pu.add_argument("file")
    t = s.add_parser("test-videos", help="render private test videos (never published)"); t.add_argument("-n", type=int, default=3)
    i = s.add_parser("identity", help="create or lock the influencer's face and voice"); i.add_argument("act", choices=["candidates", "lock", "lock-illustrated", "lock-voice", "check"]); i.add_argument("number", nargs="?", type=int); i.add_argument("--replace", action="store_true"); i.add_argument("--seed", type=int, default=4100)
    g = s.add_parser("instagram", help="connect the official API"); g.add_argument("act", choices=["connect", "verify", "disconnect"])
    a = p.parse_args(); cfg = config.load(); show = lambda x: print(json.dumps(x, indent=2, default=str))
    if a.cmd == "audit": show(audit())
    elif a.cmd == "doctor": sys.exit(doctor(cfg))
    elif a.cmd == "serve":
        from . import server; server.main()
    elif a.cmd == "n8n-credential":
        from . import server; show([{"id": "reelsFactoryApi1", "name": "Reels Factory API", "type": "httpHeaderAuth", "data": {"name": "X-Factory-Token", "value": server.api_token()}}])
    elif a.cmd == "produce": show(pipeline.produce(cfg))
    elif a.cmd == "tick": show(publisher.tick(cfg))
    elif a.cmd == "go-live": publisher.go_live(cfg); print("Live publishing is ON. Pause any time on the dashboard or with ./factoryctl pause")
    elif a.cmd == "post-tests": print(f"{publisher.queue_tests(cfg)} test videos are now first in the posting queue. They go out one per slot once you are live.")
    elif a.cmd == "cloud-run": show(pipeline.cloud_run(cfg))
    elif a.cmd == "diagnose-upload": show(pipeline.diagnose_upload(cfg))
    elif a.cmd == "writer-probe": show(pipeline.writer_probe(cfg))
    elif a.cmd == "next-wait": print(publisher.next_wait(cfg))
    elif a.cmd == "wait-for-slot": print(f"slept {publisher.wait_for_slot(cfg):.0f} s")
    elif a.cmd == "status-md": print(pipeline.status_markdown(cfg))
    elif a.cmd in ("photos", "photo-keys", "photo-need", "photo-reuse", "photo-unpack", "photo-jobs", "photo-checkpoints"):
        from . import photo
        lst = config.DATA / "stills_have.txt"            # the sets already stored, one file name a line (written by the workflow)
        have = set(lst.read_text().split()) if lst.exists() else set()
        shard = tuple(map(int, a.shard.split("/"))) if getattr(a, "shard", "") else None
        only = [k for k in a.stories.split(",") if k] if getattr(a, "stories", None) is not None else None
        if a.cmd == "photos": show(photo.run(cfg, a.minutes or float(photo.settings(cfg).get("minutes", 40)), have, shard=shard, only=only))
        elif a.cmd == "photo-keys": print("\n".join(f"{photo.name(pl)}\t{pl['title']}" for pl in photo.plans(cfg)))
        elif a.cmd == "photo-need": print(len(photo.missing(cfg, have, shard, only)))
        elif a.cmd == "photo-jobs": print(json.dumps(photo.jobs(cfg, have, a.most), ensure_ascii=False))
        elif a.cmd == "photo-reuse": print("\n".join(photo.reusable(cfg, have, shard, only)))
        elif a.cmd == "photo-checkpoints": print("\n".join(photo.checkpoints(cfg, have, only)))
        else: print(photo.unpack(a.file) or "not a photo set")
    elif a.cmd == "go-offline": db.put("live", False); print("Live publishing is off.")
    elif a.cmd in ("pause", "resume"): db.put("paused", a.cmd == "pause"); print(a.cmd + "d")
    elif a.cmd == "status": show({"live": db.get("live", False), "blocked_by": publisher.gates(cfg), "next_slot": publisher.next_slot(cfg), "reels": db.q("SELECT state,is_test,COUNT(*) n FROM reels GROUP BY 1,2")})
    elif a.cmd == "test-videos":
        need = a.n - publisher.tests_passed(cfg)
        if need > 0: content.make_scripts({**cfg, "llm": {**cfg["llm"], "enabled": False}}, need, is_test=True)
        show(pipeline.render_pending(cfg, test=True)); print(f"{publisher.tests_passed(cfg)} test videos passed. They are in {config.OUT} and are never published.")
    elif a.cmd == "identity":
        if a.act == "candidates": print("\n".join(identity.generate_candidates(cfg, a.number or 4, a.seed)), "\nLook at them, then: ./factoryctl identity lock <number>")
        elif a.act == "lock": identity.lock_candidate(a.number or p.error("give a candidate number"), a.replace); print("Face locked.")
        elif a.act == "lock-illustrated": identity.lock_illustrated(); print("Illustrated face locked.")
        elif a.act == "lock-voice": identity.lock_voice(cfg); print("Voice locked.")
        else: show(identity.check(cfg))
    elif a.cmd == "instagram":
        from . import instagram
        if a.act == "connect":
            secrets.put("ig_token", getpass.getpass("Paste the Meta token (nothing is shown as you type): ").strip()); show(instagram.verify(cfg))
        elif a.act == "verify": show(instagram.verify(cfg))
        else: secrets.delete("ig_token"); db.put("ig_verified", None); db.put("live", False); print("Token removed and live publishing switched off.")


def entry() -> None:
    try:
        main()
    except (PermissionError, FileNotFoundError, identity.IdentityError) as e:
        sys.exit(f"Stopped: {secrets.redact(e)}")


if __name__ == "__main__":
    entry()

#!/bin/bash
. "$(dirname "$0")/env.sh"
[ -d "$ROOT/vendor/ComfyUI" ] || { echo "Run scripts/install_photoreal.sh first."; exit 1; }
if up comfyui main.py; then echo "ComfyUI is already running"; exit 0; fi
cd "$ROOT/vendor/ComfyUI" || exit 1
PYTORCH_ENABLE_MPS_FALLBACK=1 nohup ../comfy-venv/bin/python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch --disable-api-nodes >"$LOGS/comfyui.log" 2>&1 &
echo $! > "$RUN/comfyui.pid"
for _ in $(seq 90); do curl -s -m 2 http://127.0.0.1:8188/api/system_stats >/dev/null && { echo "ComfyUI is running"; exit 0; }; sleep 2; done
echo "ComfyUI did not start. See data/logs/comfyui.log"; exit 1

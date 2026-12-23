#!/bin/bash
# Optional: local photoreal generation with ComfyUI. Needs an Apple Silicon Mac, ideally 24 GB memory or more.
set -euo pipefail
. "$(dirname "$0")/env.sh"; cd "$ROOT"
ram=$(( $(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1073741824 )); echo "Memory: ${ram} GB"
[ "$ram" -ge 16 ] || { echo "Under 16 GB: photoreal generation is not realistic here. Stay on the illustrated renderer."; exit 1; }
[ "$ram" -ge 24 ] || echo "Under 24 GB: use stills only (set comfyui.motion_clips: 0 in config/config.yaml). Expect slow runs."
mkdir -p vendor
if [ ! -f vendor/ComfyUI/main.py ]; then git init -q vendor/ComfyUI; git -C vendor/ComfyUI fetch -q --depth 1 https://github.com/comfyanonymous/ComfyUI 908b255d84823bcd8449ce149bdd1ef3706a6490; git -C vendor/ComfyUI checkout -q FETCH_HEAD; fi
uv venv --quiet --allow-existing --python 3.12 vendor/comfy-venv; uv pip install --quiet --python vendor/comfy-venv/bin/python torch torchvision torchaudio -r vendor/ComfyUI/requirements.txt
bash scripts/download_models.sh photoreal
bash scripts/start_comfyui.sh
./factoryctl identity candidates 4
cat <<'T'

Next:
  1. Open identity/candidates and choose the face you want. She must clearly look like an adult.
  2. ./factoryctl identity lock <number>
  3. In config/config.yaml set   renderer: comfyui
  4. ./factoryctl test-videos           (three new tests, photoreal this time)
T

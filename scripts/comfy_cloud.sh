#!/bin/bash
# ComfyUI on a machine without a graphics card (GitHub's free runner).
# Installs it, fetches a small photoreal model, starts and stops it. Everything here is free and
# open: no key, no account, no paid node (ComfyUI is started with --offline, which also leaves
# out its paid partner nodes).
# Usage: comfy_cloud.sh install | start | stop | log
set -euo pipefail
HOME_C="${COMFY_HOME:-$HOME/comfy}"; APP="$HOME_C/ComfyUI"; PY="$HOME_C/venv/bin/python"
VER="${COMFY_VERSION:-v0.50.0}"; PORT="${COMFY_PORT:-8188}"
HF=https://huggingface.co
# where it goes | where it comes from | sha256 (empty: any file is taken and its checksum printed)
MODELS="checkpoints/realistic-vision-v6.safetensors|$HF/SG161222/Realistic_Vision_V6.0_B1_noVAE/resolve/main/Realistic_Vision_V6.0_NV_B1_fp16.safetensors|${SHA_CKPT:-}
vae/vae-ft-mse-840000.safetensors|$HF/stabilityai/sd-vae-ft-mse-original/resolve/main/vae-ft-mse-840000-ema-pruned.safetensors|${SHA_VAE:-}
loras/lcm-lora-sd15.safetensors|$HF/latent-consistency/lcm-lora-sdv1-5/resolve/main/pytorch_lora_weights.safetensors|${SHA_LCM:-}
${COMFY_EXTRA_MODELS:-}"

size_of() { # the file's size in bytes, from the headers alone
  curl -sIL --max-time 40 "$1" | tr -d '\r' | awk 'tolower($1)=="content-length:" || tolower($1)=="x-linked-size:" {if ($2 + 0 > v) v = $2 + 0} END {printf "%.0f", v + 0}'
}

models() {
  local need=0 n free f u s got
  while IFS='|' read -r f u s; do
    [ -n "$f" ] || continue; [ -s "$APP/models/$f" ] && continue
    n=$(size_of "$u" || true); [ "${n:-0}" -gt 1000000 ] || { echo "Cannot read the size of $f. Nothing was downloaded."; exit 1; }
    need=$((need + n))
  done <<< "$MODELS"
  free=$(df -Pk "$HOME_C" | awk 'NR==2 {printf "%.0f", $4 * 1024}')
  echo "Models still to download: $((need / 1000000)) MB. Free disk: $((free / 1000000)) MB."
  [ "$free" -gt $((need + 4000000000)) ] || { echo "Not enough room (4 GB is kept free). Nothing was downloaded."; exit 1; }
  while IFS='|' read -r f u s; do
    [ -n "$f" ] || continue
    if [ -s "$APP/models/$f" ]; then echo "have $f"; continue; fi
    mkdir -p "$(dirname "$APP/models/$f")"
    curl -fL --retry 5 --retry-all-errors --connect-timeout 20 -sS -C - -o "$APP/models/$f.part" "$u"
    got=$(sha256sum "$APP/models/$f.part" | cut -d' ' -f1)
    if [ -n "$s" ] && [ "$got" != "$s" ]; then echo "Checksum mismatch, not used: $f"; rm -f "$APP/models/$f.part"; exit 1; fi
    mv "$APP/models/$f.part" "$APP/models/$f"
    echo "got  $f  $(du -m "$APP/models/$f" | cut -f1) MB  sha256 $got"
  done <<< "$MODELS"
}

install() {
  mkdir -p "$HOME_C"
  if [ ! -f "$APP/main.py" ] || [ "$(cat "$APP/.factory-version" 2>/dev/null)" != "$VER" ]; then
    rm -rf "$APP.new"
    git clone -q --depth 1 --branch "$VER" https://github.com/Comfy-Org/ComfyUI.git "$APP.new"
    if [ -d "$APP/models" ]; then rm -rf "$APP.new/models"; mv "$APP/models" "$APP.new/models"; fi   # models survive a version change
    rm -rf "$APP"; mv "$APP.new" "$APP"; echo "$VER" > "$APP/.factory-version"; rm -f "$HOME_C/venv/.ok"
    echo "ComfyUI $VER fetched"
  fi
  # A saved environment belongs to the Python it was made with; if that one is gone, it is rebuilt.
  if [ ! -f "$HOME_C/venv/.ok" ] || ! "$PY" -c "import torch, aiohttp, safetensors" 2>/dev/null; then
    rm -rf "$HOME_C/venv"; python3 -m venv "$HOME_C/venv"
    "$PY" -m pip install -q --upgrade pip
    "$PY" -m pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu   # the build without graphics-card libraries
    grep -v -e '^comfyui-workflow-templates' -e '^comfyui-embedded-docs' "$APP/requirements.txt" > "$HOME_C/requirements.txt"
    "$PY" -m pip install -q -r "$HOME_C/requirements.txt"
    touch "$HOME_C/venv/.ok"
    echo "Python environment built: $("$PY" -c 'import torch; print("torch", torch.__version__, "threads", torch.get_num_threads())')"
  fi
  models
}

up() { curl -s -m 3 "http://127.0.0.1:$PORT/api/system_stats" >/dev/null 2>&1; }

start() {
  if up; then echo "ComfyUI is already running"; return; fi
  cd "$APP"
  # shellcheck disable=SC2086
  nohup "$PY" main.py --cpu --listen 127.0.0.1 --port "$PORT" --disable-auto-launch --offline --disable-all-custom-nodes \
    --database-url "sqlite:///:memory:" ${COMFY_FLAGS---use-pytorch-cross-attention} > "$HOME_C/comfy.log" 2>&1 &
  echo $! > "$HOME_C/comfy.pid"
  for i in $(seq 1 90); do
    sleep 2
    if up; then echo "ComfyUI is up after $((i * 2)) s"; return; fi
    kill -0 "$(cat "$HOME_C/comfy.pid")" 2>/dev/null || break
  done
  echo "ComfyUI did not start:"; tail -30 "$HOME_C/comfy.log"; exit 1
}

stop() {
  [ -f "$HOME_C/comfy.pid" ] && kill "$(cat "$HOME_C/comfy.pid")" 2>/dev/null || true
  rm -f "$HOME_C/comfy.pid"
}

case "${1:-}" in
  install) install;; start) start;; stop) stop;; log) tail -"${2:-40}" "$HOME_C/comfy.log";;
  *) echo "Usage: comfy_cloud.sh install | start | stop | log"; exit 1;;
esac

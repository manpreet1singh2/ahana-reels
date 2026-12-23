#!/bin/bash
# Downloads free model files. Usage: download_models.sh [voice] [face] [photoreal]
set -euo pipefail
. "$(dirname "$0")/env.sh"; M="${FACTORY_MODELS:-$ROOT/models}"; mkdir -p "$M"
K=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
Z=https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models
get() { # url file sha256
  if [ -f "$2" ] && [ "$(shasum -a 256 "$2" | cut -d' ' -f1)" = "$3" ]; then echo "have $(basename "$2")"; return; fi
  echo "get  $(basename "$2")"; curl -fL --retry 3 -o "$2.part" "$1"
  [ "$(shasum -a 256 "$2.part" | cut -d' ' -f1)" = "$3" ] || { echo "Checksum mismatch, not used: $2.part"; exit 1; }
  mv "$2.part" "$2"; }
big() { # url file ; sizes were checked before downloading starts
  if [ -s "$2" ]; then echo "have $(basename "$2")"; return; fi
  echo "get  $(basename "$2")"; curl -fL --retry 5 -C - -o "$2.part" "$1" && mv "$2.part" "$2"; }
[ $# -gt 0 ] || set -- voice face
for w in "$@"; do case $w in
voice) get $K/kokoro-v1.0.int8.onnx "$M/kokoro-v1.0.int8.onnx" 6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb
       get $K/voices-v1.0.bin "$M/voices-v1.0.bin" bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d;;
face)  get $Z/face_detection_yunet/face_detection_yunet_2023mar.onnx "$M/face_detection_yunet_2023mar.onnx" 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
       get $Z/face_recognition_sface/face_recognition_sface_2021dec.onnx "$M/face_recognition_sface_2021dec.onnx" 0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79;;
photoreal)
  C="$ROOT/vendor/ComfyUI/models"; H=https://huggingface.co/Comfy-Org
  L="$H/flux2-klein/resolve/main/split_files/diffusion_models/flux-2-klein-4b.safetensors diffusion_models/flux-2-klein-4b.safetensors
$H/flux2-klein/resolve/main/split_files/text_encoders/qwen_3_4b.safetensors text_encoders/qwen_3_4b.safetensors
$H/flux2-dev/resolve/main/split_files/vae/flux2-vae.safetensors vae/flux2-vae.safetensors
$H/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors diffusion_models/wan2.2_ti2v_5B_fp16.safetensors
$H/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors
$H/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors vae/wan2.2_vae.safetensors"
  total=0
  while read -r u f; do [ -s "$C/$f" ] && continue
    n=$(curl -sIL "$u" </dev/null | tr -d '\r' | awk 'tolower($1)=="content-length:"{v=$2} END{printf "%.0f", v+0}')
    [ "$n" -gt 1000000 ] || { echo "Cannot read the size of $f. Nothing was downloaded."; exit 1; }
    total=$((total + n)); done <<< "$L"
  gb=$((total / 1000000000 + 1)); free=$(( $(df -k "$ROOT" | awk 'NR==2{print $4}') / 1000000 ))
  echo "Photoreal models still to download: ${gb} GB. Free disk: ${free} GB."
  [ "$free" -ge $((gb + 15)) ] || { echo "Not enough room (15 GB is kept free). Nothing was downloaded."; exit 1; }
  read -r -p "Download ${gb} GB now? [y/N] " a; [ "$a" = y ] || exit 1
  while read -r u f; do mkdir -p "$(dirname "$C/$f")"; big "$u" "$C/$f" </dev/null; done <<< "$L";;
*) echo "Unknown: $w"; exit 1;; esac; done

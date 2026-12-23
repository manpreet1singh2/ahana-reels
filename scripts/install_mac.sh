#!/bin/bash
# Installs everything needed for the illustrated renderer, voice, n8n and dashboard.
# Free software only. Asks before using Homebrew. About 4 GB, plus about 5 GB for the script model.
set -euo pipefail
. "$(dirname "$0")/env.sh"; cd "$ROOT"
[ "$(uname)" = Darwin ] || { echo "This installer is for macOS."; exit 1; }
need=15; free=$(df -g "$ROOT" | awk 'NR==2{print $4}')
echo "Free disk: ${free} GB"; [ "$free" -ge $need ] || { echo "Need at least ${need} GB free. Nothing was installed."; exit 1; }
command -v brew >/dev/null || { echo "Homebrew (free) is needed first. Install it from https://brew.sh and run this again."; exit 1; }
miss=""; command -v ffmpeg >/dev/null || miss="$miss ffmpeg"; command -v uv >/dev/null || miss="$miss uv"
node -v 2>/dev/null | grep -qE '^v(2[4-9]|[3-9][0-9])' || miss="$miss node@24"; command -v ollama >/dev/null || miss="$miss ollama"
if [ -n "$miss" ]; then read -r -p "Install with Homebrew (free):$miss ? [y/N] " a; [ "$a" = y ] || exit 1; brew install $miss; . "$ROOT/scripts/env.sh"; fi
echo "== Python environment"; uv venv --quiet --allow-existing --python 3.12 .venv; uv pip install --quiet --python .venv/bin/python -r requirements.txt
echo "== Voice and face-check models"; bash scripts/download_models.sh voice face
echo "== n8n (free Community edition)"; mkdir -p vendor/n8n; [ -f vendor/n8n/package.json ] || (cd vendor/n8n && npm init -y >/dev/null)
[ -x vendor/n8n/node_modules/.bin/n8n ] || (cd vendor/n8n && npm install --no-audit --no-fund n8n@2.50.18)
echo "== Script-writing model"; ram=$(( $(sysctl -n hw.memsize) / 1073741824 )); m=qwen3:8b; [ "$ram" -ge 16 ] || m=qwen3:4b
.venv/bin/python - "$m" <<'P'
import pathlib, sys, yaml
p = pathlib.Path("config/local.yaml"); d = (yaml.safe_load(p.read_text()) if p.exists() else None) or {}
d.setdefault("llm", {})["model"] = sys.argv[1]; p.write_text(yaml.safe_dump(d))
P
curl -s -m 3 http://127.0.0.1:11434/api/tags >/dev/null || { (OLLAMA_HOST=127.0.0.1 nohup ollama serve >"$LOGS/ollama.log" 2>&1 &); sleep 4; }
ollama pull "$m" || echo "Model download failed. The bundled scripts are used until you run: ollama pull $m"
echo "== Identity"; [ -f identity/locked.json ] || { ./factoryctl identity lock-illustrated; ./factoryctl identity lock-voice; }
echo "== Workflows"; t=$(mktemp); chmod 600 "$t"; ./factoryctl n8n-credential > "$t"; n8n import:credentials --input="$t" >/dev/null; rm -f "${t:?}"
n8n import:workflow --separate --input=workflows/n8n >/dev/null
for i in reelsErrors00001 reelsProduce0001 reelsPublish0001 reelsMaintain001; do n8n publish:workflow --id=$i >/dev/null; done
echo "== Three private test videos (a few minutes)"; ./factoryctl test-videos
echo; ./factoryctl audit; ./factoryctl doctor || true
echo; echo "Installed. Start with: ./scripts/start.sh"

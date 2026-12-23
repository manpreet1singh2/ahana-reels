#!/bin/bash
. "$(dirname "$0")/env.sh"; cd "$ROOT" || exit 1
[ -x .venv/bin/python ] || { echo "Run scripts/install_mac.sh first."; exit 1; }
if command -v ollama >/dev/null && ! curl -s -m 2 http://127.0.0.1:11434/api/tags >/dev/null; then OLLAMA_HOST=127.0.0.1 nohup ollama serve >"$LOGS/ollama.log" 2>&1 & echo $! > "$RUN/ollama.pid"; fi
[ "$(renderer)" = comfyui ] && bash scripts/start_comfyui.sh
if ! up factory factory.cli; then nohup .venv/bin/python -m factory.cli serve >"$LOGS/server.log" 2>&1 & echo $! > "$RUN/factory.pid"; fi
if [ "$(engine)" = n8n ] && ! up n8n n8n; then nohup n8n start >"$LOGS/n8n.log" 2>&1 & echo $! > "$RUN/n8n.pid"; fi
# Keep the Mac from idling to sleep while the factory runs (a closed lid still sleeps).
if command -v caffeinate >/dev/null && ! up awake caffeinate; then nohup caffeinate -i -w "$(cat "$RUN/factory.pid")" >/dev/null 2>&1 & echo $! > "$RUN/awake.pid"; fi
for _ in $(seq 20); do curl -s -m 2 -o /dev/null http://127.0.0.1:8787/ && { echo "Running. Dashboard: http://127.0.0.1:8787   n8n: http://127.0.0.1:5678"; exit 0; }; sleep 1; done
echo "The dashboard did not start. See data/logs/server.log"; exit 1

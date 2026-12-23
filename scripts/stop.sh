#!/bin/bash
# Stops only what start.sh started. Safe at any moment: unfinished work resumes on the next start.
. "$(dirname "$0")/env.sh"
s() { if up "$1" "$2"; then kill "$(cat "$RUN/$1.pid")" && echo "stopped $1"; fi; rm -f "${RUN:?}/${1:?}.pid"; }
s n8n n8n; s factory factory.cli; s comfyui main.py; s awake caffeinate; s ollama ollama

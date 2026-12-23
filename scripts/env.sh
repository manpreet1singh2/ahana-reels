# Shared settings, read by the other scripts.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export FACTORY_HOME="$ROOT"
[ -f "$ROOT/.env" ] && { set -a; . "$ROOT/.env"; set +a; }
for d in /opt/homebrew/bin /usr/local/bin; do [ -d "$d" ] && case ":$PATH:" in *":$d:"*) ;; *) PATH="$PATH:$d";; esac; done
for d in /usr/local/opt/node@24/bin /opt/homebrew/opt/node@24/bin; do [ -d "$d" ] && PATH="$d:$PATH"; done
export PATH="$ROOT/vendor/n8n/node_modules/.bin:$PATH"
export N8N_USER_FOLDER="$ROOT/data/n8n" N8N_LISTEN_ADDRESS=127.0.0.1 N8N_PORT=5678 N8N_DIAGNOSTICS_ENABLED=false \
  N8N_VERSION_NOTIFICATIONS_ENABLED=false N8N_TEMPLATES_ENABLED=false N8N_PERSONALIZATION_ENABLED=false \
  EXECUTIONS_DATA_PRUNE=true EXECUTIONS_DATA_MAX_AGE=168
RUN="$ROOT/data/run"; LOGS="$ROOT/data/logs"; mkdir -p "$RUN" "$LOGS" "$N8N_USER_FOLDER"
engine() { "$ROOT/.venv/bin/python" -c "from factory import config; print(config.load()['schedule']['engine'])"; }
renderer() { "$ROOT/.venv/bin/python" -c "from factory import config; print(config.load()['renderer'])"; }
up() { [ -f "$RUN/$1.pid" ] && ps -p "$(cat "$RUN/$1.pid")" -o command= 2>/dev/null | grep -q "$2"; }

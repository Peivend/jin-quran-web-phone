#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
URL="${JIN_FUNCTION_URL:-http://127.0.0.1:8765}"
BRIDGE_URL="${JIN_FUNCTION_BRIDGE_URL:-http://127.0.0.1:11435/v1/models}"
LOG_DIR="$ROOT/logs"
PID_FILE="$LOG_DIR/jin_function_ui.pid"
BRIDGE_PID_FILE="$LOG_DIR/jin_function_bridge.pid"
LOG_FILE="$LOG_DIR/jin_function_ui.log"
BRIDGE_LOG_FILE="$LOG_DIR/jin_function_bridge.log"

mkdir -p "$LOG_DIR"

server_ready() {
  /usr/bin/curl -fsS "$URL" >/dev/null 2>&1
}

bridge_ready() {
  /usr/bin/curl -fsS "$BRIDGE_URL" >/dev/null 2>&1
}

process_alive() {
  local pid="$1"
  [[ -n "$pid" ]] && /bin/kill -0 "$pid" >/dev/null 2>&1
}

start_server() {
  if [[ -f "$PID_FILE" ]]; then
    local old_pid
    old_pid="$(/bin/cat "$PID_FILE")"
    if process_alive "$old_pid" && ! server_ready; then
      /bin/kill "$old_pid" >/dev/null 2>&1 || true
      sleep 0.5
    elif ! process_alive "$old_pid"; then
      /bin/rm -f "$PID_FILE"
    fi
  fi

  cd "$ROOT"
  if [[ -d ".venv" ]]; then
    # shellcheck disable=SC1091
    source ".venv/bin/activate"
  fi
  local python_bin
  python_bin="${VIRTUAL_ENV:-}/bin/python"
  if [[ ! -x "$python_bin" ]]; then
    python_bin="$(command -v python3)"
  fi

  if ! bridge_ready; then
    if [[ -f "$BRIDGE_PID_FILE" ]]; then
      local old_bridge_pid
      old_bridge_pid="$(/bin/cat "$BRIDGE_PID_FILE")"
      if process_alive "$old_bridge_pid"; then
        /bin/kill "$old_bridge_pid" >/dev/null 2>&1 || true
        sleep 0.5
      fi
      /bin/rm -f "$BRIDGE_PID_FILE"
    fi
    nohup "$python_bin" "$ROOT/ollama_hermes_bridge.py" >>"$BRIDGE_LOG_FILE" 2>&1 &
    echo "$!" >"$BRIDGE_PID_FILE"
  fi

  nohup "$python_bin" "$ROOT/web_server.py" >>"$LOG_FILE" 2>&1 &
  echo "$!" >"$PID_FILE"
}

wait_for_server() {
  local attempt
  for attempt in $(seq 1 40); do
    if server_ready; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

if ! server_ready; then
  start_server
fi

if wait_for_server; then
  if [[ "${JIN_FUNCTION_NO_OPEN:-0}" != "1" ]]; then
    /usr/bin/open "$URL"
  fi
  echo "Jin-Function is running at $URL"
  exit 0
fi

echo "Jin-Function did not become ready. Check $LOG_FILE" >&2
exit 1

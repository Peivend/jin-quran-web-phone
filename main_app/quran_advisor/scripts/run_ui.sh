#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [ -d ".venv" ]; then
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
fi

PYTHON_BIN="${VIRTUAL_ENV:-}/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3)"
fi
BRIDGE_PYTHON_BIN="$PYTHON_BIN"
SYSTEM_PYTHON="/Library/Frameworks/Python.framework/Versions/3.13/bin/python3"
if [ -x "$SYSTEM_PYTHON" ] && "$SYSTEM_PYTHON" -c 'import transformers' >/dev/null 2>&1; then
  BRIDGE_PYTHON_BIN="$SYSTEM_PYTHON"
fi

export QURAN_ADVISOR_DYNAMIC_MEMORY_COMMENTS="${QURAN_ADVISOR_DYNAMIC_MEMORY_COMMENTS:-0}"

BRIDGE_PID=""

bridge_ready() {
  "$PYTHON_BIN" - <<'PY'
import socket

sock = socket.socket()
sock.settimeout(0.25)
try:
    sock.connect(("127.0.0.1", 11435))
except OSError:
    raise SystemExit(1)
finally:
    sock.close()
PY
}

cleanup() {
  if [ -n "$BRIDGE_PID" ]; then
    kill "$BRIDGE_PID" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

if ! bridge_ready; then
  "$BRIDGE_PYTHON_BIN" ollama_hermes_bridge.py &
  BRIDGE_PID="$!"
  sleep 1
fi

"$PYTHON_BIN" web_server.py

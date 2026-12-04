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
export QURAN_ADVISOR_DYNAMIC_MEMORY_COMMENTS="${QURAN_ADVISOR_DYNAMIC_MEMORY_COMMENTS:-0}"

BRIDGE_PID=""
HUIHUI_PID=""
HUIHUI_ROOT="../../models/base"
HUIHUI_SERVER="$HUIHUI_ROOT/ollama-runtime/llama-server"
HUIHUI_WEIGHTS="$HUIHUI_ROOT/ollama-models/blobs/sha256-afb54ad43a39f947407f5cabc59856348d70e072baa5c62d436332157c151bcd"

if [ -z "${JIN_HUIHUI_CHAT_URL:-}" ] && [ -x "$HUIHUI_SERVER" ] && [ -f "$HUIHUI_WEIGHTS" ]; then
  export JIN_HUIHUI_CHAT_URL="http://127.0.0.1:11436/v1/chat/completions"
  if ! curl --silent --max-time 1 --output /dev/null http://127.0.0.1:11436/health; then
    case "${JIN_HUIHUI_DEVICE:-metal}" in
      metal) HUIHUI_DEVICE_ARGS=(--device MTL0 --n-gpu-layers all) ;;
      cpu) HUIHUI_DEVICE_ARGS=(--device none --n-gpu-layers 0 --no-op-offload --no-kv-offload) ;;
      *) echo "JIN_HUIHUI_DEVICE must be metal or cpu." >&2; exit 2 ;;
    esac
    "$HUIHUI_SERVER" --model "$HUIHUI_WEIGHTS" --alias huihui_ai/qwen3.5-abliterated:9b \
      --host 127.0.0.1 --port 11436 "${HUIHUI_DEVICE_ARGS[@]}" \
      --no-mmproj --ctx-size 4096 --parallel 1 --no-webui --log-verbosity 4 \
      > "$HUIHUI_ROOT/huihui-server.log" 2>&1 &
    HUIHUI_PID="$!"
  fi
fi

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
  if [ -n "$HUIHUI_PID" ]; then
    kill "$HUIHUI_PID" >/dev/null 2>&1 || true
  fi
  if [ -n "$BRIDGE_PID" ]; then
    kill "$BRIDGE_PID" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

if ! bridge_ready; then
  "$PYTHON_BIN" ollama_hermes_bridge.py &
  BRIDGE_PID="$!"
  sleep 1
fi

"$PYTHON_BIN" web_server.py

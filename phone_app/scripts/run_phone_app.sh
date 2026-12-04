#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON_BIN="../main_app/quran_advisor/.venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="python3"
fi

MODEL="$("$PYTHON_BIN" -c 'import json; print(json.load(open("phone_model_manifest.json"))["model_path"])')"
if [ ! -f "$MODEL" ]; then
  echo "Run python3 phone_app/scripts/prepare_phone_model_bundle.py from the repo root first." >&2
  exit 1
fi

if ! command -v "${JIN_PHONE_LLAMA_SERVER:-llama-server}" >/dev/null; then
  echo "Install llama-server with Qwen3.5 support, or set JIN_PHONE_LLAMA_SERVER." >&2
  exit 1
fi

exec "$PYTHON_BIN" server.py --port "${JIN_PHONE_PORT:-8787}" --model "$MODEL"

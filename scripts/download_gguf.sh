#!/usr/bin/env bash
set -euo pipefail

REPO="${REPO:-Peivend/jin-quran-web-phone}"
TAG="${TAG:-gguf-q4-k-m}"
OUT_DIR="${OUT_DIR:-models/gguf}"
MODEL_NAME="jin_pure_ayah_9b_q4_k_m.gguf"
EXPECTED_SHA256="ef914c3b5ff706f2a8744e31403eb0b174a2e5b32f678cd04db5a8faf9a1abf6"

mkdir -p "$OUT_DIR"

if command -v gh >/dev/null 2>&1; then
  gh release download "$TAG" \
    --repo "$REPO" \
    --pattern "${MODEL_NAME}.part-*" \
    --dir "$OUT_DIR" \
    --clobber
else
  echo "GitHub CLI is required for private repo downloads." >&2
  echo "Install gh, run 'gh auth login', then rerun this script." >&2
  exit 1
fi

cat "$OUT_DIR/${MODEL_NAME}.part-"* > "$OUT_DIR/$MODEL_NAME"

actual_sha256="$(shasum -a 256 "$OUT_DIR/$MODEL_NAME" | awk '{print $1}')"
if [ "$actual_sha256" != "$EXPECTED_SHA256" ]; then
  echo "Checksum mismatch for $OUT_DIR/$MODEL_NAME" >&2
  echo "Expected: $EXPECTED_SHA256" >&2
  echo "Actual:   $actual_sha256" >&2
  exit 1
fi

echo "GGUF ready: $OUT_DIR/$MODEL_NAME"

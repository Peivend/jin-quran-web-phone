#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON_BIN="${PYTHON_BIN:-/Library/Frameworks/Python.framework/Versions/3.13/bin/python3}"
MLX_FUSE_BIN="${MLX_FUSE_BIN:-/Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.fuse}"
LLAMA_CPP_DIR="${LLAMA_CPP_DIR:-/Users/peivendghayori/llama.cpp}"
LLAMA_CONVERT_BIN="${LLAMA_CONVERT_BIN:-$LLAMA_CPP_DIR/convert_hf_to_gguf.py}"
LLAMA_QUANTIZE_BIN="${LLAMA_QUANTIZE_BIN:-$LLAMA_CPP_DIR/build/bin/llama-quantize}"

BASE_MODEL="${BASE_MODEL:-/Users/peivendghayori/.cache/huggingface/hub/models--huihui-ai--Huihui-Qwen3.5-9B-abliterated-mlx-4bit/snapshots/151c6e0e2fc0683f246e26b04436c1d467281562}"
ADAPTER_PATH="${ADAPTER_PATH:-output/mlx_lora_adapters/jin_pure_ayah_9b_lora_8layers_stage2_lr1e7_from320}"
EXPORT_DIR="${EXPORT_DIR:-output/gguf/jin_pure_ayah_9b}"
FUSED_MLX_DIR="${FUSED_MLX_DIR:-$EXPORT_DIR/fused_mlx}"
F16_GGUF_PATH="${F16_GGUF_PATH:-$EXPORT_DIR/jin_pure_ayah_9b_f16.gguf}"
Q4_GGUF_PATH="${Q4_GGUF_PATH:-$EXPORT_DIR/jin_pure_ayah_9b_q4_k_m.gguf}"
QUANT_TYPE="${QUANT_TYPE:-Q4_K_M}"
DEQUANTIZE="${DEQUANTIZE:-1}"
FUSE_ONLY="${FUSE_ONLY:-0}"
CONVERT_ONLY="${CONVERT_ONLY:-0}"
QUANTIZE_ONLY="${QUANTIZE_ONLY:-0}"

mkdir -p "$EXPORT_DIR"

if [ "$CONVERT_ONLY" != "1" ] && [ "$QUANTIZE_ONLY" != "1" ]; then
  command=(
    "$MLX_FUSE_BIN"
    --model "$BASE_MODEL" \
    --adapter-path "$ADAPTER_PATH" \
    --save-path "$FUSED_MLX_DIR"
  )

  if [ "$DEQUANTIZE" = "1" ]; then
    command+=(--dequantize)
  fi

  "${command[@]}"
fi

if [ "$FUSE_ONLY" = "1" ]; then
  echo "Fused MLX model: $FUSED_MLX_DIR"
  exit 0
fi

if [ "$QUANTIZE_ONLY" != "1" ]; then
  if [ ! -f "$LLAMA_CONVERT_BIN" ]; then
    echo "Missing llama.cpp converter: $LLAMA_CONVERT_BIN" >&2
    exit 1
  fi

  "$PYTHON_BIN" "$LLAMA_CONVERT_BIN" \
    --outfile "$F16_GGUF_PATH" \
    --outtype f16 \
    "$FUSED_MLX_DIR"
fi

if [ ! -x "$LLAMA_QUANTIZE_BIN" ]; then
  echo "Missing executable llama.cpp quantizer: $LLAMA_QUANTIZE_BIN" >&2
  echo "Build it first, for example: cmake -S $LLAMA_CPP_DIR -B $LLAMA_CPP_DIR/build && cmake --build $LLAMA_CPP_DIR/build --target llama-quantize" >&2
  exit 1
fi

"$LLAMA_QUANTIZE_BIN" "$F16_GGUF_PATH" "$Q4_GGUF_PATH" "$QUANT_TYPE"

"$PYTHON_BIN" - <<PY
from pathlib import Path
for value in ["$FUSED_MLX_DIR", "$F16_GGUF_PATH", "$Q4_GGUF_PATH"]:
    path = Path(value)
    if path.exists():
        if path.is_dir():
            size = sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
        else:
            size = path.stat().st_size
        print(f"{path}: {size / (1024 ** 3):.2f} GiB")
PY

#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODEL_PATH="${MODEL_PATH:-/Users/peivendghayori/.cache/huggingface/hub/models--huihui-ai--Huihui-Qwen3.5-9B-abliterated-mlx-4bit/snapshots/151c6e0e2fc0683f246e26b04436c1d467281562}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_identity_chain}"
ADAPTER_PATH="${ADAPTER_PATH:-output/mlx_lora_adapters/jin_function_smoke_safe}"

python3 scripts/export_mlx_training_data.py --limit "${LIMIT:-32}"

CMD=(/Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.lora \
  --model "$MODEL_PATH" \
  --train \
  --data "$DATA_PATH" \
  --fine-tune-type lora \
  --mask-prompt \
  --num-layers "${NUM_LAYERS:-2}" \
  --batch-size "${BATCH_SIZE:-1}" \
  --iters "${ITERS:-8}" \
  --learning-rate "${LEARNING_RATE:-1e-5}" \
  --max-seq-length "${MAX_SEQ_LENGTH:-768}" \
  --grad-checkpoint \
  --steps-per-report 1 \
  --steps-per-eval 100 \
  --val-batches "${VAL_BATCHES:--1}" \
  --save-every 4 \
  --adapter-path "$ADAPTER_PATH")

if [ -n "${RESUME_ADAPTER_FILE:-}" ]; then
  CMD+=(--resume-adapter-file "$RESUME_ADAPTER_FILE")
fi

"${CMD[@]}"

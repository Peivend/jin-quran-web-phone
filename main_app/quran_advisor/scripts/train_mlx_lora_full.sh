#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODEL_PATH="${MODEL_PATH:-/Users/peivendghayori/.cache/huggingface/hub/models--huihui-ai--Huihui-Qwen3.5-9B-abliterated-mlx-4bit/snapshots/151c6e0e2fc0683f246e26b04436c1d467281562}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_identity_chain}"
ADAPTER_PATH="${ADAPTER_PATH:-output/mlx_lora_adapters/jin_function_full}"

python3 scripts/export_mlx_training_data.py

/Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.lora \
  --model "$MODEL_PATH" \
  --train \
  --data "$DATA_PATH" \
  --fine-tune-type lora \
  --mask-prompt \
  --num-layers "${NUM_LAYERS:-4}" \
  --batch-size "${BATCH_SIZE:-1}" \
  --iters "${ITERS:-800}" \
  --learning-rate "${LEARNING_RATE:-1e-5}" \
  --max-seq-length "${MAX_SEQ_LENGTH:-1024}" \
  --grad-checkpoint \
  --steps-per-report 10 \
  --steps-per-eval 100 \
  --save-every 100 \
  --adapter-path "$ADAPTER_PATH"

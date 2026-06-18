#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODEL_PATH="${MODEL_PATH:-/Users/peivendghayori/.cache/huggingface/hub/models--huihui-ai--Huihui-Qwen3.5-9B-abliterated-mlx-4bit/snapshots/151c6e0e2fc0683f246e26b04436c1d467281562}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_pure_ayah_text}"
ADAPTER_PATH="${ADAPTER_PATH:-output/mlx_lora_adapters/jin_pure_ayah_9b_lora}"

if [ "${SKIP_EXPORT:-0}" != "1" ]; then
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 scripts/export_pure_ayah_text_data.py \
    --limit "${LIMIT:-6236}" \
    --chunk-size "${CHUNK_SIZE:-1}" \
    --repeat "${REPEAT:-1}" \
    --train-includes-all
fi

CMD=(
  /Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.lora
  --model "$MODEL_PATH"
  --train
  --data "$DATA_PATH"
  --fine-tune-type lora
  --num-layers "${NUM_LAYERS:-8}"
  --batch-size "${BATCH_SIZE:-1}"
  --iters "${ITERS:-480}"
  --learning-rate "${LEARNING_RATE:-5e-7}"
  --max-seq-length "${MAX_SEQ_LENGTH:-384}"
  --grad-checkpoint
  --steps-per-report 1
  --steps-per-eval "${STEPS_PER_EVAL:-80}"
  --val-batches "${VAL_BATCHES:-1}"
  --save-every "${SAVE_EVERY:-80}"
  --adapter-path "$ADAPTER_PATH"
)

if [ -n "${RESUME_ADAPTER_FILE:-}" ]; then
  CMD+=(--resume-adapter-file "$RESUME_ADAPTER_FILE")
fi

"${CMD[@]}"

#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

TARGET_ID="${TARGET_ID:-old_phone}"
MODEL_PATH="${MODEL_PATH:-}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_pure_ayah_text}"
ADAPTER_PATH="${ADAPTER_PATH:-output/full_weight_runs/${TARGET_ID}_pure_ayah_stage1}"

if [ -z "$MODEL_PATH" ]; then
  echo "MODEL_PATH is required for pure ayah full-weight training."
  exit 2
fi

if [ "${SKIP_EXPORT:-0}" != "1" ]; then
  python3 scripts/export_pure_ayah_text_data.py \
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
  --fine-tune-type full
  --optimizer "${OPTIMIZER:-sgd}"
  --num-layers "${NUM_LAYERS:-8}"
  --batch-size "${BATCH_SIZE:-1}"
  --iters "${ITERS:-160}"
  --learning-rate "${LEARNING_RATE:-2e-7}"
  --max-seq-length "${MAX_SEQ_LENGTH:-1536}"
  --grad-checkpoint
  --steps-per-report 1
  --steps-per-eval 100
  --val-batches "${VAL_BATCHES:--1}"
  --save-every "${SAVE_EVERY:-80}"
  --adapter-path "$ADAPTER_PATH"
)

if [ -n "${RESUME_ADAPTER_FILE:-}" ]; then
  CMD+=(--resume-adapter-file "$RESUME_ADAPTER_FILE")
fi

"${CMD[@]}"

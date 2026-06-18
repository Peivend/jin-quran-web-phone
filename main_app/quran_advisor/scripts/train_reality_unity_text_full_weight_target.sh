#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODEL_PATH="${MODEL_PATH:-}"
DATA_PATH="${DATA_PATH:-output/mlx_training/reality_unity_text}"
ADAPTER_PATH="${ADAPTER_PATH:-output/full_weight_runs/shared_3b_reality_unity_text}"

if [ -z "$MODEL_PATH" ]; then
  echo "MODEL_PATH is required for Reality-unity text full-weight training."
  exit 2
fi

if [ "${SKIP_EXPORT:-0}" != "1" ]; then
  python3 scripts/export_reality_unity_text_data.py \
    --repeat "${REPEAT:-8}" \
    --window-chars "${WINDOW_CHARS:-4096}" \
    --stride-chars "${STRIDE_CHARS:-2048}" \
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
  --iters "${ITERS:-2048}"
  --learning-rate "${LEARNING_RATE:-5e-6}"
  --max-seq-length "${MAX_SEQ_LENGTH:-1536}"
  --grad-checkpoint
  --steps-per-report 1
  --steps-per-eval 100
  --val-batches "${VAL_BATCHES:--1}"
  --save-every "${SAVE_EVERY:-999999}"
  --adapter-path "$ADAPTER_PATH"
)

if [ -n "${RESUME_ADAPTER_FILE:-}" ]; then
  CMD+=(--resume-adapter-file "$RESUME_ADAPTER_FILE")
fi

"${CMD[@]}"

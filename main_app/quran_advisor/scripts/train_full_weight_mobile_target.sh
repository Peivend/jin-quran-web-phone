#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

TARGET_ID="${TARGET_ID:-old_phone}"
MODEL_PATH="${MODEL_PATH:-}"
MODEL_REPO="${MODEL_REPO:-}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_identity_chain}"
ADAPTER_PATH="${ADAPTER_PATH:-output/full_weight_runs/${TARGET_ID}_stage1}"

if [ -z "$MODEL_PATH" ]; then
  echo "MODEL_PATH is required for full-weight training."
  echo "Download/convert the train source repo first, then set MODEL_PATH to the local MLX model folder."
  echo "Target repo hint: ${MODEL_REPO:-unset}"
  exit 2
fi

if [ "${SKIP_EXPORT:-0}" != "1" ]; then
  python3 scripts/export_mlx_training_data.py --limit "${LIMIT:-64}"
fi

CMD=(
  /Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.lora
  --model "$MODEL_PATH"
  --train
  --data "$DATA_PATH"
  --fine-tune-type full
  --optimizer "${OPTIMIZER:-adam}"
  --mask-prompt
  --num-layers "${NUM_LAYERS:-1}"
  --batch-size "${BATCH_SIZE:-1}"
  --iters "${ITERS:-8}"
  --learning-rate "${LEARNING_RATE:-5e-7}"
  --max-seq-length "${MAX_SEQ_LENGTH:-384}"
  --grad-checkpoint
  --steps-per-report 1
  --steps-per-eval 100
  --val-batches "${VAL_BATCHES:--1}"
  --save-every "${SAVE_EVERY:-4}"
  --adapter-path "$ADAPTER_PATH"
)

if [ -n "${RESUME_ADAPTER_FILE:-}" ]; then
  CMD+=(--resume-adapter-file "$RESUME_ADAPTER_FILE")
fi

"${CMD[@]}"

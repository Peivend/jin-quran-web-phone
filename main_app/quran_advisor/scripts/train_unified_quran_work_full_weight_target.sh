#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

TARGET_ID="${TARGET_ID:-old_phone}"
MODEL_PATH="${MODEL_PATH:-}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_unified_work}"
ADAPTER_PATH="${ADAPTER_PATH:-output/full_weight_runs/${TARGET_ID}_unified_quran_work_full}"

if [ -z "$MODEL_PATH" ]; then
  echo "MODEL_PATH is required for unified full-weight training."
  echo "Use a non-quantized local MLX model folder, for example output/models/old_phone_0_5b_source."
  exit 2
fi

if [ "${SKIP_EXPORT:-0}" != "1" ]; then
  python3 scripts/export_unified_quran_work_data.py \
    --repeat "${REPEAT:-1}" \
    --window-chars "${WINDOW_CHARS:-4000}" \
    --stride-chars "${STRIDE_CHARS:-2000}" \
    --validation-windows "${VALIDATION_WINDOWS:-4}" \
    --test-windows "${TEST_WINDOWS:-4}"
fi

CMD=(
  /Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.lora
  --model "$MODEL_PATH"
  --train
  --data "$DATA_PATH"
  --fine-tune-type full
  --optimizer "${OPTIMIZER:-sgd}"
  --num-layers "${NUM_LAYERS:-4}"
  --batch-size "${BATCH_SIZE:-1}"
  --iters "${ITERS:-160}"
  --learning-rate "${LEARNING_RATE:-2e-7}"
  --max-seq-length "${MAX_SEQ_LENGTH:-1024}"
  --grad-checkpoint
  --steps-per-report 1
  --steps-per-eval "${STEPS_PER_EVAL:-80}"
  --val-batches "${VAL_BATCHES:-2}"
  --save-every "${SAVE_EVERY:-80}"
  --adapter-path "$ADAPTER_PATH"
)

if [ -n "${RESUME_ADAPTER_FILE:-}" ]; then
  CMD+=(--resume-adapter-file "$RESUME_ADAPTER_FILE")
fi

"${CMD[@]}"

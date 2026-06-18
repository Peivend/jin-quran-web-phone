#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

TARGET_ID="${TARGET_ID:-old_phone}"
MODEL_PATH="${MODEL_PATH:-}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_exact_continuation}"
ADAPTER_PATH="${ADAPTER_PATH:-output/full_weight_runs/${TARGET_ID}_exact_quran_continuation_full}"
MODE="${MODE:-raw}"

if [ -z "$MODEL_PATH" ]; then
  echo "MODEL_PATH is required for exact Qur'an continuation full-weight training."
  echo "Use a non-quantized local MLX model folder, for example output/models/old_phone_0_5b_source."
  exit 2
fi

if [ "${SKIP_EXPORT:-0}" != "1" ]; then
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 scripts/export_quran_exact_continuation_data.py \
    --mode "$MODE" \
    --tokenizer-model "${TOKENIZER_MODEL:-$MODEL_PATH}" \
    --max-tokens "${EXPORT_MAX_TOKENS:-384}" \
    --stride-tokens "${EXPORT_STRIDE_TOKENS:-192}" \
    --stride-ayah "${EXPORT_STRIDE_AYAH:-4}" \
    --prompt-tokens "${PROMPT_TOKENS:-256}" \
    --completion-tokens "${COMPLETION_TOKENS:-128}" \
    --validation-rows "${VALIDATION_ROWS:-8}" \
    --test-rows "${TEST_ROWS:-8}"
fi

CMD=(
  /Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.lora
  --model "$MODEL_PATH"
  --train
  --data "$DATA_PATH"
  --fine-tune-type full
  --optimizer "${OPTIMIZER:-sgd}"
  --num-layers "${NUM_LAYERS:-24}"
  --batch-size "${BATCH_SIZE:-1}"
  --iters "${ITERS:-320}"
  --learning-rate "${LEARNING_RATE:-1e-6}"
  --max-seq-length "${MAX_SEQ_LENGTH:-384}"
  --grad-checkpoint
  --steps-per-report 1
  --steps-per-eval "${STEPS_PER_EVAL:-80}"
  --val-batches "${VAL_BATCHES:-1}"
  --save-every "${SAVE_EVERY:-80}"
  --adapter-path "$ADAPTER_PATH"
)

if [ "$MODE" = "chat" ]; then
  CMD+=(--mask-prompt)
fi

if [ -n "${RESUME_ADAPTER_FILE:-}" ]; then
  CMD+=(--resume-adapter-file "$RESUME_ADAPTER_FILE")
fi

"${CMD[@]}"

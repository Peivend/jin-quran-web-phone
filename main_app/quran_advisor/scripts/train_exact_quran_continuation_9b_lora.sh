#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODEL_PATH="${MODEL_PATH:-/Users/peivendghayori/.cache/huggingface/hub/models--huihui-ai--Huihui-Qwen3.5-9B-abliterated-mlx-4bit/snapshots/151c6e0e2fc0683f246e26b04436c1d467281562}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_exact_continuation}"
ADAPTER_PATH="${ADAPTER_PATH:-output/mlx_lora_adapters/jin_exact_quran_continuation_9b}"
MODE="${MODE:-raw}"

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
  --fine-tune-type lora
  --num-layers "${NUM_LAYERS:-1}"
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

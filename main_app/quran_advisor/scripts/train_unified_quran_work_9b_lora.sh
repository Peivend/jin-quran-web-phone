#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODEL_PATH="${MODEL_PATH:-/Users/peivendghayori/.cache/huggingface/hub/models--huihui-ai--Huihui-Qwen3.5-9B-abliterated-mlx-4bit/snapshots/151c6e0e2fc0683f246e26b04436c1d467281562}"
DATA_PATH="${DATA_PATH:-output/mlx_training/quran_unified_work}"
ADAPTER_PATH="${ADAPTER_PATH:-output/mlx_lora_adapters/jin_unified_quran_work_9b}"

if [ "${SKIP_EXPORT:-0}" != "1" ]; then
  python3 scripts/export_unified_quran_work_data.py \
    --repeat "${REPEAT:-1}" \
    --window-chars "${WINDOW_CHARS:-6000}" \
    --stride-chars "${STRIDE_CHARS:-3000}" \
    --validation-windows "${VALIDATION_WINDOWS:-8}" \
    --test-windows "${TEST_WINDOWS:-8}"
fi

CMD=(
  /Library/Frameworks/Python.framework/Versions/3.13/bin/mlx_lm.lora
  --model "$MODEL_PATH"
  --train
  --data "$DATA_PATH"
  --fine-tune-type lora
  --num-layers "${NUM_LAYERS:-2}"
  --batch-size "${BATCH_SIZE:-1}"
  --iters "${ITERS:-120}"
  --learning-rate "${LEARNING_RATE:-5e-6}"
  --max-seq-length "${MAX_SEQ_LENGTH:-768}"
  --grad-checkpoint
  --steps-per-report 1
  --steps-per-eval "${STEPS_PER_EVAL:-40}"
  --val-batches "${VAL_BATCHES:-2}"
  --save-every "${SAVE_EVERY:-40}"
  --adapter-path "$ADAPTER_PATH"
)

if [ -n "${RESUME_ADAPTER_FILE:-}" ]; then
  CMD+=(--resume-adapter-file "$RESUME_ADAPTER_FILE")
fi

"${CMD[@]}"

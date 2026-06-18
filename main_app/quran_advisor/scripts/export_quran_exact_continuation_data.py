#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.quran_retriever import Ayah, list_all_ayat


DATASET_DIR = ROOT / "output" / "mlx_training" / "quran_exact_continuation"


def unified_quran_text() -> str:
    ayat = list_all_ayat()
    texts = [verse.text.strip() for verse in ayat if verse.text.strip()]
    if not texts:
        raise ValueError("No ayat loaded. Ingest Qur'an and build the index first.")
    return "\n".join(texts)


def load_tokenizer(model_path: Path) -> Any | None:
    try:
        from transformers import AutoTokenizer
    except ModuleNotFoundError:
        return None
    return AutoTokenizer.from_pretrained(str(model_path), local_files_only=True, trust_remote_code=True)


def token_windows(text: str, model_path: Path, max_tokens: int, stride_tokens: int) -> list[str]:
    tokenizer = load_tokenizer(model_path)
    if tokenizer is None:
        return []
    token_ids = tokenizer.encode(text, add_special_tokens=False)
    stride = max(1, stride_tokens or max_tokens)
    rows: list[str] = []
    for start in range(0, len(token_ids), stride):
        chunk_ids = token_ids[start : start + max_tokens]
        if len(chunk_ids) < max(16, max_tokens // 8):
            break
        rows.append(tokenizer.decode(chunk_ids, skip_special_tokens=True).strip())
        if start + max_tokens >= len(token_ids):
            break
    return [row for row in rows if row]


def ayah_aligned_token_windows(ayat: list[Ayah], model_path: Path, max_tokens: int, stride_ayat: int) -> list[str]:
    tokenizer = load_tokenizer(model_path)
    if tokenizer is None:
        return []
    rows: list[str] = []
    step = max(1, stride_ayat)
    texts = [verse.text.strip() for verse in ayat if verse.text.strip()]
    for start in range(0, len(texts), step):
        chunk: list[str] = []
        last_valid = ""
        for text in texts[start:]:
            chunk.append(text)
            candidate = "\n".join(chunk)
            token_count = len(tokenizer.encode(candidate, add_special_tokens=False))
            if token_count > max_tokens:
                break
            last_valid = candidate
        if last_valid:
            rows.append(last_valid)
        if start + len(chunk) >= len(texts):
            break
    return rows


def char_windows(text: str, window_chars: int, stride_chars: int) -> list[str]:
    stride = max(1, stride_chars or window_chars)
    rows: list[str] = []
    for start in range(0, len(text), stride):
        chunk = text[start : start + window_chars].strip()
        if len(chunk) < max(80, window_chars // 8):
            break
        rows.append(chunk)
        if start + window_chars >= len(text):
            break
    return rows


def token_chat_pairs(
    ayat: list[Ayah],
    model_path: Path,
    prompt_tokens: int,
    completion_tokens: int,
    stride_ayah: int,
) -> list[dict[str, object]]:
    tokenizer = load_tokenizer(model_path)
    if tokenizer is None:
        return []
    texts = [verse.text.strip() for verse in ayat if verse.text.strip()]
    stride = max(1, stride_ayah)
    rows: list[dict[str, object]] = []
    for start in range(0, len(texts), stride):
        prompt_parts: list[str] = []
        completion_parts: list[str] = []
        cursor = start
        while cursor < len(texts):
            candidate = "\n".join([*prompt_parts, texts[cursor]])
            if len(tokenizer.encode(candidate, add_special_tokens=False)) > prompt_tokens:
                break
            prompt_parts.append(texts[cursor])
            cursor += 1
        while cursor < len(texts):
            candidate = "\n".join([*completion_parts, texts[cursor]])
            if len(tokenizer.encode(candidate, add_special_tokens=False)) > completion_tokens:
                break
            completion_parts.append(texts[cursor])
            cursor += 1
        prompt = "\n".join(prompt_parts).strip()
        completion = "\n".join(completion_parts).strip()
        if prompt and completion:
            rows.append(
                {
                    "messages": [
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": completion},
                    ],
                    "metadata": {
                        "start_ayah_index": start,
                        "prompt_token_limit": prompt_tokens,
                        "completion_token_limit": completion_tokens,
                    },
                }
            )
    return rows


def split_rows(rows: list[dict[str, object]], validation_rows: int, test_rows: int) -> dict[str, list[dict[str, object]]]:
    if len(rows) < 3:
        raise ValueError("Need at least 3 rows to create train/valid/test splits.")
    valid_count = max(1, min(validation_rows, len(rows) // 10))
    test_count = max(1, min(test_rows, len(rows) // 10))
    train_count = max(len(rows) - valid_count - test_count, 1)
    return {
        "train": rows[:train_count],
        "valid": rows[train_count : train_count + valid_count],
        "test": rows[train_count + valid_count :],
    }


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def export_dataset(
    mode: str,
    tokenizer_model: Path | None,
    max_tokens: int,
    stride_tokens: int,
    stride_ayah: int,
    prompt_tokens: int,
    completion_tokens: int,
    window_chars: int,
    stride_chars: int,
    validation_rows: int,
    test_rows: int,
) -> dict[str, object]:
    ayat = list_all_ayat()
    text = "\n".join(verse.text.strip() for verse in ayat if verse.text.strip())
    DATASET_DIR.mkdir(parents=True, exist_ok=True)

    tokenizer_available = False
    if mode == "raw":
        rows_text: list[str] = []
        if tokenizer_model is not None:
            rows_text = ayah_aligned_token_windows(ayat, tokenizer_model, max_tokens=max_tokens, stride_ayat=stride_ayah)
            tokenizer_available = bool(rows_text)
        if not rows_text:
            rows_text = char_windows(text, window_chars=window_chars, stride_chars=stride_chars)
        rows = [{"text": row} for row in rows_text]
        dataset_kind = "mlx_lm_text"
    elif mode == "chat":
        if tokenizer_model is None:
            raise ValueError("--tokenizer-model is required for chat continuation mode.")
        rows = token_chat_pairs(
            ayat,
            tokenizer_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            stride_ayah=stride_ayah,
        )
        tokenizer_available = True
        dataset_kind = "mlx_lm_chat_messages"
    else:
        raise ValueError(f"Unknown mode: {mode}")

    splits = split_rows(rows, validation_rows=validation_rows, test_rows=test_rows)
    for name, split in splits.items():
        write_jsonl(DATASET_DIR / f"{name}.jsonl", split)

    (DATASET_DIR / "quran_unified_work.txt").write_text(text, encoding="utf-8")
    manifest = {
        "dataset_kind": dataset_kind,
        "content": "Arabic Qur'an exact continuation corpus only; no refs, translations, tafsir, explanations, or non-Qur'an source text.",
        "mode": mode,
        "tokenizer_model": str(tokenizer_model) if tokenizer_model else None,
        "tokenizer_used": tokenizer_available,
        "max_tokens": max_tokens,
        "stride_tokens": stride_tokens,
        "stride_ayah": stride_ayah,
        "prompt_tokens": prompt_tokens if mode == "chat" else None,
        "completion_tokens": completion_tokens if mode == "chat" else None,
        "window_chars": window_chars,
        "stride_chars": stride_chars,
        "source_ayat": len(ayat),
        "source_chars": len(text),
        "total_examples": len(rows),
        "train": len(splits["train"]),
        "valid": len(splits["valid"]),
        "test": len(splits["test"]),
        "path": str(DATASET_DIR),
        "unified_text_path": str(DATASET_DIR / "quran_unified_work.txt"),
    }
    (DATASET_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Qur'an-only exact continuation data for MLX.")
    parser.add_argument("--mode", choices=["raw", "chat"], default="raw")
    parser.add_argument("--tokenizer-model", type=Path, default=None)
    parser.add_argument("--max-tokens", type=int, default=384)
    parser.add_argument("--stride-tokens", type=int, default=192)
    parser.add_argument("--stride-ayah", type=int, default=4)
    parser.add_argument("--prompt-tokens", type=int, default=256)
    parser.add_argument("--completion-tokens", type=int, default=128)
    parser.add_argument("--window-chars", type=int, default=900)
    parser.add_argument("--stride-chars", type=int, default=450)
    parser.add_argument("--validation-rows", type=int, default=8)
    parser.add_argument("--test-rows", type=int, default=8)
    args = parser.parse_args()
    print(
        export_dataset(
            mode=args.mode,
            tokenizer_model=args.tokenizer_model,
            max_tokens=args.max_tokens,
            stride_tokens=args.stride_tokens,
            stride_ayah=args.stride_ayah,
            prompt_tokens=args.prompt_tokens,
            completion_tokens=args.completion_tokens,
            window_chars=args.window_chars,
            stride_chars=args.stride_chars,
            validation_rows=args.validation_rows,
            test_rows=args.test_rows,
        )
    )


if __name__ == "__main__":
    main()

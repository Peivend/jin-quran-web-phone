#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.quran_retriever import list_all_ayat


DATASET_DIR = ROOT / "output" / "mlx_training" / "quran_unified_work"


def unified_quran_text() -> str:
    ayat = list_all_ayat()
    texts = [verse.text.strip() for verse in ayat if verse.text.strip()]
    if not texts:
        raise ValueError("No ayat loaded. Ingest Qur'an and build the index first.")
    return "\n".join(texts)


def sliding_windows(text: str, window_chars: int, stride_chars: int) -> list[str]:
    if window_chars <= 0:
        return [text.strip()]
    stride = max(1, stride_chars or window_chars)
    rows: list[str] = []
    for start in range(0, len(text), stride):
        chunk = text[start : start + window_chars].strip()
        if chunk:
            rows.append(chunk)
        if start + window_chars >= len(text):
            break
    return rows


def export_dataset(
    repeat: int = 1,
    window_chars: int = 6000,
    stride_chars: int = 3000,
    validation_windows: int = 8,
    test_windows: int = 8,
) -> dict[str, object]:
    text = unified_quran_text()
    windows = sliding_windows(text, window_chars=window_chars, stride_chars=stride_chars)
    rows = [{"text": row} for _ in range(max(repeat, 1)) for row in windows]
    if len(rows) < 3:
        rows = [{"text": text} for _ in range(max(3, repeat))]

    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    valid_count = max(1, min(validation_windows, len(rows) // 10))
    test_count = max(1, min(test_windows, len(rows) // 10))
    train_count = max(len(rows) - valid_count - test_count, 1)
    splits = {
        "train": rows[:train_count],
        "valid": rows[train_count : train_count + valid_count],
        "test": rows[train_count + valid_count :],
    }

    for name, split_rows in splits.items():
        with (DATASET_DIR / f"{name}.jsonl").open("w", encoding="utf-8") as handle:
            for row in split_rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    (DATASET_DIR / "quran_unified_work.txt").write_text(text, encoding="utf-8")
    manifest = {
        "dataset_kind": "mlx_lm_text",
        "content": "Arabic Qur'an as one continuous work; no refs, translations, tafsir, or instruction wrapper.",
        "source_ayat": len(list_all_ayat()),
        "source_chars": len(text),
        "window_chars": window_chars,
        "stride_chars": stride_chars,
        "repeat": max(repeat, 1),
        "base_windows": len(windows),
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
    parser = argparse.ArgumentParser(description="Export the Arabic Qur'an as one unified MLX text corpus.")
    parser.add_argument("--repeat", type=int, default=1, help="Repeat the unified work windows this many times.")
    parser.add_argument("--window-chars", type=int, default=6000, help="Character length of each continuous training window.")
    parser.add_argument("--stride-chars", type=int, default=3000, help="Character stride between windows.")
    parser.add_argument("--validation-windows", type=int, default=8)
    parser.add_argument("--test-windows", type=int, default=8)
    args = parser.parse_args()
    print(
        export_dataset(
            repeat=args.repeat,
            window_chars=args.window_chars,
            stride_chars=args.stride_chars,
            validation_windows=args.validation_windows,
            test_windows=args.test_windows,
        )
    )


if __name__ == "__main__":
    main()

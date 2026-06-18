#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.quran_retriever import list_all_ayat


DATASET_DIR = ROOT / "output" / "mlx_training" / "quran_pure_ayah_text"


def chunk_texts(texts: list[str], chunk_size: int) -> list[str]:
    if chunk_size <= 1:
        return texts
    chunks: list[str] = []
    for index in range(0, len(texts), chunk_size):
        chunk = "\n".join(texts[index : index + chunk_size]).strip()
        if chunk:
            chunks.append(chunk)
    return chunks


def export_dataset(
    limit: int | None = None,
    chunk_size: int = 1,
    repeat: int = 1,
    train_includes_all: bool = False,
) -> dict[str, object]:
    ayat = list_all_ayat()
    if limit is not None:
        ayat = ayat[: max(limit, 0)]
    texts = [verse.text.strip() for verse in ayat if verse.text.strip()]
    if not texts:
        raise ValueError("No ayat loaded. Ingest Qur'an and build the index first.")

    rows = [{"text": text} for _ in range(max(repeat, 1)) for text in chunk_texts(texts, chunk_size)]
    DATASET_DIR.mkdir(parents=True, exist_ok=True)

    valid_count = max(1, min(64, len(rows) // 20))
    test_count = max(1, min(64, len(rows) // 20))
    if train_includes_all:
        splits = {
            "train": rows,
            "valid": rows[-valid_count:],
            "test": rows[-(valid_count + test_count) : -valid_count],
        }
    else:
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

    manifest = {
        "dataset_kind": "mlx_lm_text",
        "content": "Arabic Qur'an ayah text only; one ayah per row by default; no refs, translations, tafsir, chat roles, prompts, completions, or instruction wrapper.",
        "chunk_size": chunk_size,
        "repeat": max(repeat, 1),
        "train_includes_all": train_includes_all,
        "source_ayat": len(texts),
        "total_examples": len(rows),
        "train": len(splits["train"]),
        "valid": len(splits["valid"]),
        "test": len(splits["test"]),
        "path": str(DATASET_DIR),
    }
    (DATASET_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Export pure Arabic Qur'an ayah text for MLX text training.")
    parser.add_argument("--limit", type=int, default=None, help="Optional number of ayat to export.")
    parser.add_argument("--chunk-size", type=int, default=1, help="Consecutive ayat per text row. Use 1 for one ayah per row.")
    parser.add_argument("--repeat", type=int, default=1, help="Repeat the pure ayah sequence this many times.")
    parser.add_argument("--train-includes-all", action="store_true", help="Put every exported ayah row in train; valid/test are copied check splits.")
    args = parser.parse_args()
    print(
        export_dataset(
            limit=args.limit,
            chunk_size=args.chunk_size,
            repeat=args.repeat,
            train_includes_all=args.train_includes_all,
        )
    )


if __name__ == "__main__":
    main()

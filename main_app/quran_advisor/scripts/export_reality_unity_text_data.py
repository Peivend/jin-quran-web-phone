#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.quran_retriever import list_all_ayat


DEFAULT_OUT = ROOT / "output" / "mlx_training" / "reality_unity_text"


def source_text() -> str:
    verses = [verse.text.strip() for verse in list_all_ayat() if verse.text.strip()]
    if not verses:
        raise ValueError("No source text loaded. Ingest the source and build the index first.")
    return "\n".join(verses)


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
    out_dir: Path,
    repeat: int,
    window_chars: int,
    stride_chars: int,
    validation_windows: int,
    test_windows: int,
    train_includes_all: bool,
) -> dict[str, object]:
    text = source_text()
    windows = sliding_windows(text, window_chars=window_chars, stride_chars=stride_chars)
    rows = [{"text": row} for _ in range(max(repeat, 1)) for row in windows]
    if len(rows) < 3:
        rows = [{"text": text} for _ in range(3)]

    out_dir.mkdir(parents=True, exist_ok=True)
    valid_count = max(1, min(validation_windows, len(rows) // 10))
    test_count = max(1, min(test_windows, len(rows) // 10))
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
        with (out_dir / f"{name}.jsonl").open("w", encoding="utf-8") as handle:
            for row in split_rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    unified_text_path = out_dir / "reality_unity_text.txt"
    unified_text_path.write_text(text, encoding="utf-8")
    manifest = {
        "dataset_kind": "mlx_lm_text",
        "content": "Arabic source text as one continuous reality-language; no refs, lookup handles, translations, explanation wrapper, chat roles, user prompts, or completions.",
        "source_units": len(list_all_ayat()),
        "source_chars": len(text),
        "window_chars": window_chars,
        "stride_chars": stride_chars,
        "repeat": max(repeat, 1),
        "base_windows": len(windows),
        "total_examples": len(rows),
        "train_includes_all": train_includes_all,
        "train": len(splits["train"]),
        "valid": len(splits["valid"]),
        "test": len(splits["test"]),
        "path": str(out_dir),
        "unified_text_path": str(unified_text_path),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Export continuous Arabic Reality text for MLX text training.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--repeat", type=int, default=8)
    parser.add_argument("--window-chars", type=int, default=4096)
    parser.add_argument("--stride-chars", type=int, default=2048)
    parser.add_argument("--validation-windows", type=int, default=16)
    parser.add_argument("--test-windows", type=int, default=16)
    parser.add_argument("--train-includes-all", action="store_true")
    args = parser.parse_args()
    print(
        export_dataset(
            out_dir=args.out,
            repeat=args.repeat,
            window_chars=args.window_chars,
            stride_chars=args.stride_chars,
            validation_windows=args.validation_windows,
            test_windows=args.test_windows,
            train_includes_all=args.train_includes_all,
        )
    )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.quran_retriever import list_all_ayat
from agent.training_export import _example


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a tiny MLX dataset for full-weight last-ayah probes.")
    parser.add_argument(
        "--out",
        default="output/mlx_training/quran_last_ayah_full_weight",
        help="Output dataset directory with train/valid/test JSONL files.",
    )
    args = parser.parse_args()

    ayat = list_all_ayat()
    if not ayat:
        raise SystemExit("No ayat loaded. Ingest Qur'an and build the index first.")

    last = ayat[-1]
    previous = ayat[-2].ref if len(ayat) > 1 else ""
    row = _example(len(ayat), last.ref, last.text, previous)

    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "valid", "test"):
        with (out / f"{split}.jsonl").open("w", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    manifest = {
        "dataset_kind": "mlx_lm_chat_messages",
        "purpose": "last_ayah_full_weight_probe",
        "ayah_ref": last.ref,
        "previous_ayah_ref": previous,
        "total_examples": 1,
        "train": 1,
        "valid": 1,
        "test": 1,
        "path": str(out),
        "note": "Use only for a tiny full-weight probe, not for real sequential Qur'an training.",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(manifest)


if __name__ == "__main__":
    main()

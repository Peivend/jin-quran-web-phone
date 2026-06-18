#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "output" / "mlx_training" / "reality_pure_train_only" / "train.jsonl"
DEFAULT_OUT = ROOT / "output" / "mlx_training" / "reality_probe_exact_handles"
TARGET_REFS = {"1:1", "2:2", "112:1", "114:6"}


def read_rows(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("metadata", {}).get("ayah_ref") in TARGET_REFS:
                rows.append(row)
    missing = TARGET_REFS - {row["metadata"]["ayah_ref"] for row in rows}
    if missing:
        raise RuntimeError(f"Missing probe refs: {sorted(missing)}")
    rows.sort(key=lambda row: row["metadata"]["index"])
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def export_probe(out_dir: Path, repeats: int) -> dict:
    selected = read_rows(SOURCE)
    train = []
    for repeat in range(repeats):
        for row in selected:
            copied = json.loads(json.dumps(row, ensure_ascii=False))
            copied["metadata"]["probe_repeat"] = repeat + 1
            train.append(copied)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(out_dir / "train.jsonl", train)
    write_jsonl(out_dir / "valid.jsonl", selected)
    write_jsonl(out_dir / "test.jsonl", selected)

    manifest = {
        "source": str(SOURCE),
        "target_refs": sorted(TARGET_REFS),
        "repeats": repeats,
        "train": len(train),
        "valid": len(selected),
        "test": len(selected),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Export exact Reality handle probe data.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--repeats", type=int, default=128)
    args = parser.parse_args()
    manifest = export_probe(args.out, args.repeats)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

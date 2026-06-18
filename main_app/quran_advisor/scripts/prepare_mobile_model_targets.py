#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "models" / "mobile_abliterated_targets.json"
OUT = ROOT / "output" / "mobile_model_targets"


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def target_by_id(target_id: str) -> dict:
    manifest = load_manifest()
    for target in manifest["targets"]:
        if target["id"] == target_id:
            return target
    known = ", ".join(t["id"] for t in manifest["targets"])
    raise SystemExit(f"Unknown target {target_id!r}. Known targets: {known}")


def write_target_files(target: dict) -> Path:
    target_dir = OUT / target["id"]
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "target.json").write_text(
        json.dumps(target, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    profile = target["full_weight_training_profile"]
    env = {
        "TARGET_ID": target["id"],
        "MODEL_REPO": target["train_source_repo"],
        "DEPLOY_REPO": target["deploy_repo"],
        "FINE_TUNE_TYPE": profile["fine_tune_type"],
        "NUM_LAYERS": str(profile["starting_num_layers"]),
        "MAX_SEQ_LENGTH": str(profile["max_seq_length"]),
        "LEARNING_RATE": str(profile["learning_rate"]),
        "BATCH_SIZE": str(profile["batch_size"]),
        "LIMIT": str(profile["first_limit"]),
        "ADAPTER_PATH": f"output/full_weight_runs/{target['id']}_stage1",
    }
    lines = [
        "# Source this from the quran_advisor root before running train_full_weight_mobile_target.sh",
        "# It prepares a tiny first full-weight run. Increase LIMIT/NUM_LAYERS only after it survives.",
    ]
    lines.extend(f'export {key}="{value}"' for key, value in env.items())
    (target_dir / "train_env.sh").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target_dir


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["old_phone", "iphone", "old_tablet", "ipad", "all"], default="all")
    args = parser.parse_args()

    if args.target == "all":
        targets = load_manifest()["targets"]
    else:
        targets = [target_by_id(args.target)]

    for target in targets:
        path = write_target_files(target)
        print(f"{target['id']}: wrote {path}")


if __name__ == "__main__":
    main()

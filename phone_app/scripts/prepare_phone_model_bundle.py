#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "model"
MANIFEST_PATH = ROOT / "phone_model_manifest.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy a quantized phone model into the standalone Jin phone app.")
    parser.add_argument("model", help="Path to a quantized GGUF model file.")
    parser.add_argument("--name", default="jin-phone-model.gguf")
    args = parser.parse_args()

    source = Path(args.model).expanduser().resolve()
    if not source.exists():
        raise SystemExit(f"Model file not found: {source}")
    if source.suffix.lower() != ".gguf":
        raise SystemExit("Expected a .gguf model for the phone-local bundle.")

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    target = MODEL_DIR / args.name
    shutil.copy2(source, target)

    manifest = {}
    if MANIFEST_PATH.exists():
        try:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {}
    manifest.update(
        {
            "runtime_target": "phone-local",
            "current_status": "model-bundle-ready",
            "model_path": str(target.relative_to(ROOT.parent)),
            "model_bytes": target.stat().st_size,
            "model_sha256": sha256(target),
            "native_runtime_needed": True,
        }
    )
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Copied model bundle to {target}")
    print(f"Updated {MANIFEST_PATH}")


if __name__ == "__main__":
    main()

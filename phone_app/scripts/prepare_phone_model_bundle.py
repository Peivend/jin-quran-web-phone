#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "phone_model_manifest.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and verify the phone's Huihui Qwen3.5 2B GGUF.")
    parser.add_argument("model", nargs="?", type=Path, help="Reuse a previously downloaded copy.")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    target = ROOT / manifest["model_path"]
    if target.is_file() and sha256(target) == manifest["sha256"]:
        print(f"Verified {target}")
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".gguf.part")
    expected = manifest["sha256"]
    if args.model:
        source = args.model.expanduser().resolve()
        if sha256(source) != expected:
            raise SystemExit(f"Checksum mismatch: {source}")
        if source != partial.resolve():
            shutil.copyfile(source, partial)
    else:
        if not partial.is_file() or sha256(partial) != expected:
            subprocess.run(
                ["curl", "--fail", "--location", "--continue-at", "-", "--output", str(partial), manifest["url"]],
                check=True,
            )
    if sha256(partial) != expected:
        raise SystemExit(f"Checksum mismatch: {partial}. Remove the partial file before retrying.")
    partial.replace(target)
    print(f"Verified {target}")


if __name__ == "__main__":
    main()

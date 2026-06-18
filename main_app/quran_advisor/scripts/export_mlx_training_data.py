#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.training_export import export_mlx_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Export pure Reality MLX training data.")
    parser.add_argument("--limit", type=int, default=None, help="Optional number of ayah examples to export.")
    args = parser.parse_args()
    print(export_mlx_dataset(limit=args.limit))


if __name__ == "__main__":
    main()

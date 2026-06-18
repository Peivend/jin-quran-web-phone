#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.quran_retriever import QURAN_DB, build_index


def main() -> None:
    count = build_index()
    print(f"Indexed {count} ayat into {QURAN_DB}")


if __name__ == "__main__":
    main()

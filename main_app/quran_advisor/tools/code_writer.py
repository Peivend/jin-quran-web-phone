from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "output" / "code"


def write_code(filename: str, content: str) -> str:
    name = Path(filename).name
    if not name:
        return "Missing filename."
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / name
    path.write_text(content, encoding="utf-8")
    return f"Wrote {path}"

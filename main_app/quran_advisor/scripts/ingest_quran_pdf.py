#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_JSON = ROOT / "data" / "quran_arabic.json"


STRUCTURED_RE = re.compile(r"^\s*(\d{1,3})\|(\d{1,3})\|(.+?)\s*$")
COLON_RE = re.compile(r"^\s*(\d{1,3})\s*:\s*(\d{1,3})\s+(.+?)\s*$")


def extract_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            print("Missing pypdf. Run: pip install -r requirements.txt", file=sys.stderr)
            raise
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return path.read_text(encoding="utf-8")


def parse_lines(text: str) -> list[dict[str, object]]:
    ayat: list[dict[str, object]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        match = STRUCTURED_RE.match(line) or COLON_RE.match(line)
        if not match:
            continue
        surah, ayah, verse_text = match.groups()
        ayat.append({"surah": int(surah), "ayah": int(ayah), "text": verse_text.strip()})
    return ayat


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest Arabic Qur'an PDF or text into JSON.")
    parser.add_argument("--input", required=True, help="Path to Arabic Qur'an .txt or .pdf")
    parser.add_argument("--output", default=str(OUTPUT_JSON), help="Output JSON path")
    args = parser.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()
    if not input_path.exists():
        raise SystemExit(f"Input not found: {input_path}")

    text = extract_text(input_path)
    ayat = parse_lines(text)
    if not ayat:
        raise SystemExit(
            "No ayat parsed. Use lines like '1|1|Arabic text' or '1:1 Arabic text'. "
            "PDF extraction often needs cleanup first."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(ayat, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(ayat)} ayat to {output_path}")
    print("Inspect this JSON before treating it as a verified Qur'an corpus.")


if __name__ == "__main__":
    main()

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "quran_arabic_plain.txt"
DESTINATION = ROOT / "data" / "quran_reality_arabic.txt"


def clean_ayah_lines(source: Path = SOURCE) -> list[str]:
    lines: list[str] = []
    for raw_line in source.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|", 2)
        if len(parts) != 3:
            lines.append(line)
            continue
        surah, ayah, arabic = parts
        if surah.isdigit() and ayah.isdigit() and arabic.strip():
            lines.append(arabic.strip())
    return lines


def main() -> None:
    lines = clean_ayah_lines()
    if len(lines) != 6236:
        raise SystemExit(f"Expected 6236 ayat, found {len(lines)}")
    DESTINATION.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        {
            "source": str(SOURCE),
            "destination": str(DESTINATION),
            "ayat": len(lines),
        }
    )


if __name__ == "__main__":
    main()

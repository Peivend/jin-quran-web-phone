from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError as exc:  # pragma: no cover - runtime dependency check
    raise SystemExit("pypdf is required. Use the bundled Codex Python runtime for this importer.") from exc


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

TORAH_BOOKS = {
    1: ("Genesis", "בראשית"),
    2: ("Exodus", "שמות"),
    3: ("Leviticus", "ויקרא"),
    4: ("Numbers", "במדבר"),
    5: ("Deuteronomy", "דברים"),
}


class TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data)

    def text(self) -> str:
        return normalize_ws("".join(self.parts))


def normalize_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value.replace("\xa0", " ")).strip()


def strip_tags(fragment: str) -> str:
    parser = TextParser()
    parser.feed(fragment)
    return html.unescape(parser.text())


def import_torah(k001_dir: Path) -> list[dict[str, object]]:
    source_dir = k001_dir / "k" if (k001_dir / "k").exists() else k001_dir
    verses: list[dict[str, object]] = []
    for path in sorted(source_dir.glob("k*.htm")):
        match = re.fullmatch(r"k(\d{2})(\d{2})\.htm", path.name)
        if not match:
            continue
        book_number = int(match.group(1))
        chapter = int(match.group(2))
        if book_number not in TORAH_BOOKS:
            continue
        english_name, hebrew_name = TORAH_BOOKS[book_number]
        raw = path.read_text(encoding="cp1255")
        pieces = re.split(r'<A\s+NAME="(\d+)">\s*</A>', raw, flags=re.IGNORECASE)
        for index in range(1, len(pieces), 2):
            verse = int(pieces[index])
            fragment = pieces[index + 1]
            fragment = re.split(r'<A\s+NAME="\d+">', fragment, maxsplit=1, flags=re.IGNORECASE)[0]
            fragment = re.split(r"<HR\b", fragment, maxsplit=1, flags=re.IGNORECASE)[0]
            fragment = re.sub(r"<B>.*?</B>", "", fragment, count=1, flags=re.IGNORECASE | re.DOTALL)
            text = strip_tags(fragment)
            text = normalize_ws(text)
            if not text:
                continue
            verses.append(
                {
                    "ref": f"{english_name} {chapter}:{verse}",
                    "book": english_name,
                    "book_hebrew": hebrew_name,
                    "book_number": book_number,
                    "chapter": chapter,
                    "verse": verse,
                    "text": text,
                    "source_file": str(path.relative_to(k001_dir)),
                    "source": "Mechon Mamre Hebrew Bible without vowels according to the Full-Spelling Text",
                }
            )
    return verses


def import_new_testament(pdf_path: Path) -> list[dict[str, object]]:
    reader = PdfReader(str(pdf_path))
    chunks: list[dict[str, object]] = []
    current_book = ""
    for page_index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = normalize_ws(text)
        if not text:
            continue
        heading = detect_book_heading(text)
        if heading:
            current_book = heading
        if not contains_greek(text):
            continue
        chunks.append(
            {
                "ref": f"{current_book or 'Koine Greek New Testament'} page {page_index}",
                "book": current_book,
                "page": page_index,
                "text": text,
                "source_file": pdf_path.name,
                "source": "Tischendorf's 8th edition Greek New Testament with morphological tags, public domain PDF",
            }
        )
    return chunks


def detect_book_heading(text: str) -> str:
    headings = [
        "ΚΑΤΑ ΜΑΤΘΑΙΟΝ",
        "ΚΑΤΑ ΜΑΡΚΟΝ",
        "ΚΑΤΑ ΛΟΥΚΑΝ",
        "ΚΑΤΑ ΙΩΑΝΝΗΝ",
        "ΠΡΑΞΕΙΣ",
        "ΠΡΟΣ ΡΩΜΑΙΟΥΣ",
        "ΠΡΟΣ ΓΑΛΑΤΑΣ",
        "ΠΡΟΣ ΕΦΕΣΙΟΥΣ",
        "ΠΡΟΣ ΦΙΛΙΠΠΗΣΙΟΥΣ",
        "ΠΡΟΣ ΚΟΛΟΣΣΑΕΙΣ",
        "ΠΡΟΣ ΤΙΜΟΘΕΟΝ",
        "ΠΡΟΣ ΤΙΤΟΝ",
        "ΠΡΟΣ ΦΙΛΗΜΟΝΑ",
        "ΠΡΟΣ ΕΒΡΑΙΟΥΣ",
        "ΙΑΚΩΒΟΥ",
        "ΠΕΤΡΟΥ",
        "ΙΩΑΝΝΟΥ",
        "ΙΟΥΔΑ",
        "ΑΠΟΚΑΛΥΨΙΣ",
    ]
    for heading in headings:
        if heading in text:
            return heading
    return ""


def contains_greek(text: str) -> bool:
    return bool(re.search(r"[\u0370-\u03ff\u1f00-\u1fff]", text))


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_json(payload: object) -> str:
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Hebrew Torah and Koine Greek New Testament sources.")
    parser.add_argument("--k001-dir", type=Path, default=Path("~/Downloads/k001").expanduser())
    parser.add_argument(
        "--new-testament-pdf",
        type=Path,
        default=Path("~/Downloads/Koine-Greek-Bible-New-Testament.pdf").expanduser(),
    )
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    torah = import_torah(args.k001_dir)
    new_testament = import_new_testament(args.new_testament_pdf)
    torah_path = DATA_DIR / "torah_hebrew.json"
    nt_path = DATA_DIR / "new_testament_koine_greek.json"
    write_json(torah_path, torah)
    write_json(nt_path, new_testament)
    manifest = {
        "torah_hebrew": {
            "path": str(torah_path.relative_to(ROOT)),
            "items": len(torah),
            "sha256": sha256_json(torah),
            "source": str(args.k001_dir),
        },
        "new_testament_koine_greek": {
            "path": str(nt_path.relative_to(ROOT)),
            "items": len(new_testament),
            "sha256": sha256_json(new_testament),
            "source": str(args.new_testament_pdf),
        },
    }
    write_json(DATA_DIR / "jesus_sources_manifest.json", manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

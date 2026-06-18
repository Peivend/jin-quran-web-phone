from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
TORAH_SOURCE = DATA_DIR / "torah_hebrew.json"
NT_SOURCE = DATA_DIR / "new_testament_koine_greek.json"
TORAH_TEXT = DATA_DIR / "torah_hebrew_text.json"
NT_TEXT = DATA_DIR / "new_testament_koine_greek_text.json"
SOURCE_DB = DATA_DIR / "jesus_source_index.sqlite"

BOOKS = {
    "ΚΑΤΑ ΜΑΤΘΑΙΟΝ": ("Matthew", 1, [25, 23, 17, 25, 48, 34, 29, 34, 38, 42, 30, 50, 58, 36, 39, 28, 27, 35, 30, 34, 46, 46, 39, 51, 46]),
    "ΚΑΤΑ ΜΑΡΚΟΝ": ("Mark", 2, [45, 28, 35, 41, 43, 56, 37, 38, 50, 52, 33, 44, 37, 72, 47, 20]),
    "ΚΑΤΑ ΛΟΥΚΑΝ": ("Luke", 3, [80, 52, 38, 44, 39, 49, 50, 56, 62, 42, 54, 59, 35, 35, 32, 31, 37, 43, 48, 47, 38, 71, 56, 53]),
    "ΚΑΤΑ ΙΩΑΝΝΗΝ": ("John", 4, [51, 25, 36, 54, 47, 71, 53, 59, 41, 42, 57, 50, 38, 31, 27, 33, 26, 40, 42, 31, 25]),
    "ΠΡΑΞΕΙΣ": ("Acts", 5, [26, 47, 26, 37, 42, 15, 60, 40, 43, 48, 30, 25, 52, 28, 41, 40, 34, 28, 40, 38, 40, 30, 35, 27, 27, 32, 44, 31]),
    "ΠΡΟΣ ΡΩΜΑΙΟΥΣ": ("Romans", 6, [32, 29, 31, 25, 21, 23, 25, 39, 33, 21, 36, 21, 14, 23, 33, 27]),
    "ΚΟ Α΄": ("1 Corinthians", 7, [31, 16, 23, 21, 13, 20, 40, 13, 27, 33, 34, 31, 13, 40, 58, 24]),
    "ΚΟ Β΄": ("2 Corinthians", 8, [24, 17, 18, 18, 21, 18, 16, 24, 15, 18, 33, 21, 14]),
    "ΠΡΟΣ ΓΑΛΑΤΑΣ": ("Galatians", 9, [24, 21, 29, 31, 26, 18]),
    "ΠΡΟΣ ΕΦΕΣΙΟΥΣ": ("Ephesians", 10, [23, 22, 21, 32, 33, 24]),
    "ΠΡΟΣ ΦΙΛΙΠΠΗΣΙΟΥΣ": ("Philippians", 11, [30, 30, 21, 23]),
    "ΠΡΟΣ ΚΟΛΟΣΣΑΕΙΣ": ("Colossians", 12, [29, 23, 25, 18]),
    "ΘΕΣΣΑΛΟΝΙΚΕΙΣ Α΄": ("1 Thessalonians", 13, [10, 20, 13, 18, 28]),
    "ΘΕΣΣΑΛΟΝΙΚΕΙΣ Β΄": ("2 Thessalonians", 14, [12, 17, 18]),
    "ΠΡΟΣ ΤΙΜΟΘΕΟΝ Α΄": ("1 Timothy", 15, [20, 15, 16, 16, 25, 21]),
    "ΠΡΟΣ ΤΙΜΟΘΕΟΝ Β΄": ("2 Timothy", 16, [18, 26, 17, 22]),
    "ΠΡΟΣ ΤΙΤΟΝ": ("Titus", 17, [16, 15, 15]),
    "ΠΡΟΣ ΦΙΛΗΜΟΝΑ": ("Philemon", 18, [25]),
    "ΠΡΟΣ ΕΒΡΑΙΟΥΣ": ("Hebrews", 19, [14, 18, 19, 16, 14, 20, 28, 13, 28, 39, 40, 29, 25]),
    "ΙΑΚΩΒΟΥ": ("James", 20, [27, 26, 18, 17, 20]),
    "ΠΕΤΡΟΥ Α΄": ("1 Peter", 21, [25, 25, 22, 19, 14]),
    "ΠΕΤΡΟΥ Β΄": ("2 Peter", 22, [21, 22, 18]),
    "ΙΩΑΝΝΟΥ Α΄": ("1 John", 23, [10, 29, 24, 21, 21]),
    "ΙΩΑΝΝΟΥ Β΄": ("2 John", 24, [13]),
    "ΙΩΑΝΝΟΥ Γ΄": ("3 John", 25, [15]),
    "ΙΟΥΔΑ": ("Jude", 26, [25]),
    "ΑΠΟΚ": ("Revelation", 27, [20, 29, 22, 11, 14, 17, 17, 13, 21, 11, 19, 17, 18, 20, 8, 21, 18, 24, 21, 15, 27, 21]),
}

SOURCE_OMITTED_VERSES = {
    "Matthew": ["12:47", "17:21", "18:11", "21:44", "23:14"],
    "Mark": ["7:16", "9:44", "9:46", "11:26", "15:28"],
    "Luke": ["17:36", "23:17", "24:12", "24:40"],
    "John": ["5:4", "21:25"],
    "Acts": ["8:37", "15:34", "24:7", "28:29"],
    "Romans": ["16:24"],
    "2 Corinthians": ["13:14"],
}

HEADER_RE = re.compile(r"^(.+?)\s*(\d{1,2})(?::(\d{1,3}))?\s+\d+\s+(.+?)\s*(\d{1,2})(?::(\d{1,3}))?\s+")
GREEK_LETTER = r"[\u0370-\u03ff\u1f00-\u1fff]"


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return unicodedata.normalize("NFC", "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn"))


def convert_torah() -> list[dict[str, object]]:
    raw = json.loads(TORAH_SOURCE.read_text(encoding="utf-8"))
    verses = []
    for item in raw:
        verses.append(
            {
                "book_number": int(item["book_number"]),
                "book": item["book"],
                "book_hebrew": item["book_hebrew"],
                "chapter": int(item["chapter"]),
                "verse": int(item["verse"]),
                "ref": item["ref"],
                "text": item["text"],
                "source": item.get("source", "Hebrew Torah"),
            }
        )
    return verses


def clean_body(book_code: str, body: str) -> str:
    body = normalize_ws(body)
    body = re.sub(rf"^{re.escape(book_code)}\s+", "", body)
    return body


def verse_marker_re() -> re.Pattern[str]:
    return re.compile(rf"(?<![\d:])(?:^|\s)(?:(\d{{1,2}})\s+)?(\d{{1,3}})\s*(?={GREEK_LETTER})")


def convert_new_testament() -> list[dict[str, object]]:
    pages = json.loads(NT_SOURCE.read_text(encoding="utf-8"))
    entries: dict[tuple[int, int, int], dict[str, object]] = {}
    last_key_by_book: dict[str, tuple[int, int, int]] = {}

    for page in pages:
        text = normalize_ws(str(page.get("text", "")))
        match = HEADER_RE.match(text)
        if not match:
            continue
        start_book = match.group(1).strip()
        if start_book not in BOOKS:
            continue
        book_name, book_number, counts = BOOKS[start_book]
        current_chapter = int(match.group(2)) if match.group(3) is not None else 1
        body = clean_body(start_book, text[match.end() :])
        markers = list(verse_marker_re().finditer(body))
        if not markers:
            key = last_key_by_book.get(start_book)
            if key:
                entries[key]["text"] = normalize_ws(f"{entries[key]['text']} {body}")
            continue
        leading = body[: markers[0].start()].strip()
        if leading:
            key = last_key_by_book.get(start_book)
            if key:
                entries[key]["text"] = normalize_ws(f"{entries[key]['text']} {leading}")
        for index, marker in enumerate(markers):
            chapter_marker = int(marker.group(1)) if marker.group(1) else None
            verse = int(marker.group(2))
            if chapter_marker is not None and verse == 1:
                current_chapter = chapter_marker
            elif current_chapter <= len(counts) and verse == 1 and last_key_by_book.get(start_book):
                previous = last_key_by_book[start_book]
                if previous[1] < len(counts) and previous[2] >= counts[previous[1] - 1]:
                    current_chapter = previous[1] + 1
            if current_chapter < 1 or current_chapter > len(counts) or verse < 1 or verse > counts[current_chapter - 1]:
                continue
            start = marker.end()
            end = markers[index + 1].start() if index + 1 < len(markers) else len(body)
            verse_text = normalize_ws(body[start:end])
            if not verse_text:
                continue
            key = (book_number, current_chapter, verse)
            if key in entries:
                entries[key]["text"] = normalize_ws(f"{entries[key]['text']} {verse_text}")
            else:
                entries[key] = {
                    "book_number": book_number,
                    "book": book_name,
                    "book_greek": start_book,
                    "chapter": current_chapter,
                    "verse": verse,
                    "ref": f"{book_name} {current_chapter}:{verse}",
                    "text": verse_text,
                    "source": page.get("source", "Koine Greek New Testament"),
                }
            last_key_by_book[start_book] = key
    return [entries[key] for key in sorted(entries)]


def build_index(torah: list[dict[str, object]], nt: list[dict[str, object]]) -> None:
    conn = sqlite3.connect(SOURCE_DB)
    conn.executescript(
        """
        DROP TABLE IF EXISTS source_verses;
        DROP TABLE IF EXISTS source_verses_fts;
        CREATE TABLE source_verses (
            source TEXT NOT NULL,
            book_number INTEGER NOT NULL,
            book TEXT NOT NULL,
            chapter INTEGER NOT NULL,
            verse INTEGER NOT NULL,
            ref TEXT NOT NULL,
            text TEXT NOT NULL,
            normalized TEXT NOT NULL,
            PRIMARY KEY (source, book_number, chapter, verse)
        );
        CREATE VIRTUAL TABLE source_verses_fts USING fts5(source, ref, text, normalized);
        """
    )
    with conn:
        for source, items in [("torah", torah), ("new_testament", nt)]:
            for item in items:
                normalized = normalize(str(item["text"]))
                conn.execute(
                    """
                    INSERT INTO source_verses (source, book_number, book, chapter, verse, ref, text, normalized)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source,
                        int(item["book_number"]),
                        str(item["book"]),
                        int(item["chapter"]),
                        int(item["verse"]),
                        str(item["ref"]),
                        str(item["text"]),
                        normalized,
                    ),
                )
                conn.execute(
                    "INSERT INTO source_verses_fts (source, ref, text, normalized) VALUES (?, ?, ?, ?)",
                    (source, str(item["ref"]), str(item["text"]), normalized),
                )
    conn.close()


def main() -> None:
    torah = convert_torah()
    nt = convert_new_testament()
    TORAH_TEXT.write_text(json.dumps(torah, ensure_ascii=False, indent=2), encoding="utf-8")
    NT_TEXT.write_text(json.dumps(nt, ensure_ascii=False, indent=2), encoding="utf-8")
    build_index(torah, nt)
    expected_nt = sum(sum(counts) for _, _, counts in BOOKS.values())
    source_omitted = sum(len(items) for items in SOURCE_OMITTED_VERSES.values())
    expected_source_nt = expected_nt - source_omitted
    manifest = {
        "torah": {"path": str(TORAH_TEXT.relative_to(ROOT)), "verses": len(torah)},
        "new_testament": {
            "path": str(NT_TEXT.relative_to(ROOT)),
            "verses": len(nt),
            "canonical_reference_verses": expected_nt,
            "source_omitted_verses": SOURCE_OMITTED_VERSES,
            "expected_source_verses": expected_source_nt,
            "complete_for_loaded_source": len(nt) == expected_source_nt,
        },
        "index": str(SOURCE_DB.relative_to(ROOT)),
    }
    (DATA_DIR / "jesus_source_text_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

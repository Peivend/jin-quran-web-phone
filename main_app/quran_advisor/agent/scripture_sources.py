from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path


OT_BOOKS = [
    "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua", "Judges", "Ruth",
    "1 Samuel", "2 Samuel", "1 Kings", "2 Kings", "1 Chronicles", "2 Chronicles", "Ezra",
    "Nehemiah", "Esther", "Job", "Psalms", "Proverbs", "Ecclesiastes", "Song of Songs",
    "Isaiah", "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel", "Amos",
    "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai", "Zechariah", "Malachi",
]
NT_BOOKS = [
    "Matthew", "Mark", "Luke", "John", "Acts", "Romans", "1 Corinthians", "2 Corinthians",
    "Galatians", "Ephesians", "Philippians", "Colossians", "1 Thessalonians", "2 Thessalonians",
    "1 Timothy", "2 Timothy", "Titus", "Philemon", "Hebrews", "James", "1 Peter", "2 Peter",
    "1 John", "2 John", "3 John", "Jude", "Revelation",
]

OT_ALIASES = {
    "gen": "Genesis", "bereshit": "Genesis", "exod": "Exodus", "shemot": "Exodus",
    "lev": "Leviticus", "vayikra": "Leviticus", "num": "Numbers", "bamidbar": "Numbers",
    "deut": "Deuteronomy", "devarim": "Deuteronomy", "1 sam": "1 Samuel", "1samuel": "1 Samuel",
    "2 sam": "2 Samuel", "2samuel": "2 Samuel", "1kings": "1 Kings", "2kings": "2 Kings",
    "1chronicles": "1 Chronicles", "2chronicles": "2 Chronicles", "ps": "Psalms", "psalm": "Psalms",
    "prov": "Proverbs", "song of solomon": "Song of Songs", "songs": "Song of Songs", "isa": "Isaiah",
    "jer": "Jeremiah", "ezek": "Ezekiel",
}
NT_ALIASES = {
    "matt": "Matthew", "jn": "John", "rom": "Romans", "1 cor": "1 Corinthians",
    "1corinthians": "1 Corinthians", "2 cor": "2 Corinthians", "2corinthians": "2 Corinthians",
    "1thessalonians": "1 Thessalonians", "2thessalonians": "2 Thessalonians",
    "1timothy": "1 Timothy", "2timothy": "2 Timothy", "heb": "Hebrews", "1peter": "1 Peter",
    "2peter": "2 Peter", "1john": "1 John", "2john": "2 John", "3john": "3 John",
    "rev": "Revelation", "revelations": "Revelation", "apocalypse": "Revelation",
}


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFD", value.lower())
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    value = value.translate(str.maketrans({"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ", "ـ": ""}))
    value = value.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")
    return re.sub(r"[^\w\u0370-\u03ff\u0590-\u06ff]+", " ", value).strip()


def load_rows(path: Path, testament: str) -> list[dict[str, object]]:
    if path.suffix.lower() == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        if testament == "quran":
            return [
                {"ref": f"{item['surah']}:{item['ayah']}", "book": str(item["surah"]),
                 "chapter": int(item["surah"]), "verse": int(item["ayah"]), "text": str(item["text"]),
                 "source": "Quran"}
                for item in data if isinstance(item, dict) and {"surah", "ayah", "text"} <= item.keys()
            ]
        return [item for item in data if isinstance(item, dict)]

    books = OT_BOOKS if testament == "old_testament" else NT_BOOKS
    rows = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    reference_path = path.with_name(path.name.replace("_plain.txt", "_references.txt"))
    if reference_path != path and reference_path.exists():
        try:
            references = reference_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        if len(lines) != len(references):
            return []
        for line_number, (line, reference) in enumerate(zip(lines, references), start=1):
            parts = reference.split("|")
            if testament == "quran" and len(parts) == 2:
                try:
                    surah, ayah = (int(value) for value in parts)
                except ValueError:
                    continue
                rows.append({"ref": f"{surah}:{ayah}", "book": str(surah), "chapter": surah,
                             "verse": ayah, "text": line.strip(), "source": "Quran", "line": line_number})
            elif testament != "quran" and len(parts) == 3:
                book, chapter_s, verse_s = parts
                try:
                    book_id = books.index(book) + 1
                    chapter, verse = int(chapter_s), int(verse_s)
                except (ValueError, TypeError):
                    continue
                rows.append({"ref": f"{book} {chapter}:{verse}", "book": book, "book_id": book_id,
                             "chapter": chapter, "verse": verse, "text": line.strip(),
                             "source": testament, "line": line_number})
        return rows

    # Read older numbered files during app upgrades; current corpus files are
    # plain verse text paired line-for-line with a separate references file.
    for line in lines:
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        try:
            book_id, chapter, verse = (int(value) for value in parts[:3])
        except ValueError:
            continue
        if not 1 <= book_id <= len(books) or chapter < 1 or verse < 1:
            continue
        book = books[book_id - 1]
        rows.append({
            "ref": f"{book} {chapter}:{verse}", "book": book, "book_id": book_id,
            "chapter": chapter, "verse": verse, "text": parts[3], "source": testament,
        })
    return rows


def find_reference(query: str, testament: str, rows: list[dict[str, object]]) -> list[dict[str, object]]:
    lowered = normalize(query)
    books = OT_BOOKS if testament == "old_testament" else NT_BOOKS
    aliases = {normalize(book): book for book in books}
    aliases.update({normalize(alias): book for alias, book in (OT_ALIASES if testament == "old_testament" else NT_ALIASES).items()})
    wanted: set[tuple[int, int, int]] = set()
    for alias, book in aliases.items():
        if not re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", lowered):
            continue
        book_id = books.index(book) + 1
        # Match either the book name followed by chapter:verse, or common chapter:verse notation.
        original = query.lower()
        alias_pattern = re.escape(alias).replace(r"\ ", r"\s*")
        match = re.search(rf"(?<!\w){alias_pattern}\s+(\d{{1,3}})\s*[:.,]\s*(\d{{1,3}})(?:\s*[-–]\s*(\d{{1,3}}))?", original)
        if match:
            chapter, first = int(match.group(1)), int(match.group(2))
            last = int(match.group(3) or first)
            wanted.update((book_id, chapter, verse) for verse in range(first, min(last, first + 100) + 1))
    if testament == "quran":
        for match in re.finditer(r"(?:qur['’]?an|surah|sura)?\s*(\d{1,3})\s*[:.]\s*(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?", query, re.I):
            chapter, first = int(match.group(1)), int(match.group(2))
            last = int(match.group(3) or first)
            wanted.update((chapter, chapter, verse) for verse in range(first, min(last, first + 100) + 1))
    if not wanted:
        return []
    found = []
    for row in rows:
        if testament == "quran":
            key = (int(row["chapter"]), int(row["chapter"]), int(row["verse"]))
        else:
            key = (int(row["book_id"]), int(row["chapter"]), int(row["verse"]))
        if key in wanted:
            found.append(row)
    return found


def search_rows(query: str, rows: list[dict[str, object]], limit: int = 5) -> list[dict[str, object]]:
    terms = [term for term in normalize(query).split() if len(term) > 1 and not term.isdigit()]
    if not terms:
        return []
    ranked = []
    for row in rows:
        haystack = normalize(" ".join(str(row.get(key, "")) for key in ("book", "text")))
        hits = sum(haystack.count(term) for term in terms)
        if hits:
            ranked.append((hits, str(row.get("ref", "")), row))
    ranked.sort(key=lambda result: (-result[0], result[1]))
    return [row for _, _, row in ranked[:limit]]


def retrieve(query: str, path: Path, testament: str, limit: int = 5) -> list[dict[str, object]]:
    rows = load_rows(path, testament)
    exact = find_reference(query, testament, rows)
    return exact or search_rows(query, rows, limit)


def format_rows(rows: list[dict[str, object]], empty: str = "No matching verses found in the local corpus.") -> str:
    if not rows:
        return empty
    return "\n".join(f"- {row.get('ref', 'reference')}: {row.get('text', '')}" for row in rows)

from __future__ import annotations

import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path("~/Downloads/k001/k").expanduser()
OUTPUT = ROOT / "data" / "tanakh_hebrew_text.json"
CHAPTER_FILE_RE = re.compile(r"^k(?P<book>[0-9]{2}[a-z]?)(?P<chapter>[0-9]{1,3})$")
HEBREW_NUMERALS = {
    "א": 1,
    "ב": 2,
    "ג": 3,
    "ד": 4,
    "ה": 5,
    "ו": 6,
    "ז": 7,
    "ח": 8,
    "ט": 9,
    "י": 10,
    "כ": 20,
    "ל": 30,
    "מ": 40,
    "נ": 50,
    "ס": 60,
    "ע": 70,
    "פ": 80,
    "צ": 90,
    "ק": 100,
}


class HeadingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_h1 = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "h1":
            self.in_h1 = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "h1":
            self.in_h1 = False

    def handle_data(self, data: str) -> None:
        if self.in_h1:
            self.parts.append(data)


def html_to_text(fragment: str) -> str:
    text = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", fragment)
    text = re.sub(r"(?is)<br\s*/?>|</p>|</div>", " ", text)
    text = re.sub(r"(?is)<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"\{[^}]+\}", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^[\u05d0-\u05ea״׳]{1,4}\s+", "", text)
    return text.strip()


def heading_for(raw_html: str) -> str:
    parser = HeadingParser()
    parser.feed(raw_html)
    return " ".join("".join(parser.parts).split())


def parse_book_from_heading(heading: str) -> str:
    if " פרק " in heading:
        return heading.split(" פרק ", 1)[0].strip()
    return heading.strip()


def parse_chapter_from_heading(heading: str) -> int | None:
    if " פרק " not in heading:
        return None
    chapter_text = heading.split(" פרק ", 1)[1].strip().split()[0]
    chapter_text = chapter_text.replace('"', "").replace("״", "").replace("׳", "").replace("'", "")
    total = sum(HEBREW_NUMERALS.get(char, 0) for char in chapter_text)
    return total or None


def chapter_files(source_dir: Path) -> list[Path]:
    files: list[Path] = []
    for path in source_dir.glob("k*.htm"):
        try:
            raw = path.read_text(encoding="cp1255", errors="replace")
        except OSError:
            continue
        if " פרק " not in heading_for(raw):
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.stem)


def parse_chapter(path: Path, ordinal_start: int) -> tuple[list[dict[str, object]], int]:
    raw = path.read_text(encoding="cp1255", errors="replace")
    heading = heading_for(raw)
    book = parse_book_from_heading(heading)
    chapter = parse_chapter_from_heading(heading)
    if not chapter:
        file_match = CHAPTER_FILE_RE.fullmatch(path.stem)
        chapter = int(file_match.group("chapter")) if file_match else None
    if not chapter:
        return [], ordinal_start
    matches = list(re.finditer(r'(?is)<A\s+NAME="(\d+)"[^>]*>\s*</A>', raw))
    records: list[dict[str, object]] = []
    ordinal = ordinal_start
    for index, match in enumerate(matches):
        verse = int(match.group(1))
        end = matches[index + 1].start() if index + 1 < len(matches) else len(raw)
        fragment = raw[match.end() : end]
        if "<HR" in fragment.upper():
            fragment = re.split(r"(?is)<HR", fragment, maxsplit=1)[0]
        text = html_to_text(fragment)
        if not text:
            continue
        records.append(
            {
                "id": ordinal,
                "source": "tanakh_hebrew",
                "book": book,
                "book_hebrew": book,
                "chapter": chapter,
                "verse": verse,
                "ref": f"{book} {chapter}:{verse}",
                "text": text,
                "source_file": str(path),
            }
        )
        ordinal += 1
    return records, ordinal


def build(source_dir: Path = DEFAULT_SOURCE) -> dict[str, object]:
    all_records: list[dict[str, object]] = []
    ordinal = 1
    for path in chapter_files(source_dir):
        records, ordinal = parse_chapter(path, ordinal)
        all_records.extend(records)
    OUTPUT.write_text(json.dumps(all_records, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(OUTPUT.relative_to(ROOT)), "verses": len(all_records), "source": str(source_dir)}


def main() -> None:
    print(json.dumps(build(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

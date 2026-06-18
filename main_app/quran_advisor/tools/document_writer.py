from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "output" / "documents"


def _safe_path(filename: str, suffix: str) -> Path:
    name = Path(filename).name
    if not name.endswith(suffix):
        name += suffix
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR / name


def write_markdown(filename: str, content: str) -> str:
    path = _safe_path(filename, ".md")
    path.write_text(content, encoding="utf-8")
    return f"Wrote {path}"


def write_text(filename: str, content: str) -> str:
    path = _safe_path(filename, ".txt")
    path.write_text(content, encoding="utf-8")
    return f"Wrote {path}"


def write_docx(filename: str, content: str) -> str:
    try:
        from docx import Document
    except ImportError:
        return "python-docx is not installed. Run: pip install python-docx"

    path = _safe_path(filename, ".docx")
    document = Document()
    for paragraph in content.split("\n\n"):
        document.add_paragraph(paragraph)
    document.save(path)
    return f"Wrote {path}"

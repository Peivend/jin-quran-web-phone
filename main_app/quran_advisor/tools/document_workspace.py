from __future__ import annotations

from pathlib import Path

from tools import document_writer, local_files


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = ROOT.parent
USER_MEMORY_DIR = ROOT / "memory" / "user"
CHAT_UPLOADS_DIR = ROOT / "memory" / "chat_uploads"
OUTPUT_DIR = ROOT / "output" / "documents"

DOCUMENT_SUFFIXES = {".md", ".txt", ".json", ".csv", ".pdf", ".doc", ".docx"}


def roots() -> dict[str, Path]:
    return {
        "workspace": WORKSPACE_ROOT,
        "user_memory": USER_MEMORY_DIR,
        "chat_uploads": CHAT_UPLOADS_DIR,
        "output_documents": OUTPUT_DIR,
    }


def document_index(limit: int = 40) -> str:
    lines = ["Document access roots:"]
    for name, root in roots().items():
        lines.append(f"- {name}: {root}")
    lines.append("")
    lines.append("Recent/readable document candidates:")
    found: list[Path] = []
    for root in roots().values():
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.is_file() and path.suffix.lower() in DOCUMENT_SUFFIXES:
                found.append(path)
    found = sorted(found, key=lambda path: path.stat().st_mtime, reverse=True)[:limit]
    if not found:
        lines.append("No documents found yet. Upload files in chat or Memory, or create new documents.")
    else:
        for path in found:
            lines.append(f"- {path}")
    lines.append("Documents are observations/user memory only; they do not define Jin's identity or reality.")
    return "\n".join(lines)


def read_document(path_text: str) -> str:
    path = _resolve_allowed(path_text)
    if path.suffix.lower() == ".pdf":
        from agent import user_memory

        return user_memory.extract_pdf_text(path)[:200_000]
    if path.suffix.lower() == ".docx":
        try:
            from docx import Document
        except ImportError:
            return "python-docx is not installed. Run: pip install python-docx"
        document = Document(path)
        return "\n\n".join(paragraph.text for paragraph in document.paragraphs)[:200_000]
    return local_files.read_text_file(path)


def write_document(kind: str, filename: str, content: str) -> str:
    normalized = kind.strip().lower()
    if normalized in {"md", "markdown", "write-md"}:
        return document_writer.write_markdown(filename, content)
    if normalized in {"txt", "text", "write-txt"}:
        return document_writer.write_text(filename, content)
    if normalized in {"docx", "word", "write-docx"}:
        return document_writer.write_docx(filename, content)
    raise ValueError("Document kind must be md, txt, or docx.")


def _resolve_allowed(path_text: str) -> Path:
    raw = path_text.strip()
    if not raw:
        raise ValueError("Document path is required.")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = WORKSPACE_ROOT / raw
    resolved = candidate.resolve()
    allowed_roots = [root.resolve() for root in roots().values()]
    if not any(resolved == root or root in resolved.parents for root in allowed_roots):
        raise ValueError(f"Path is outside approved document roots: {resolved}")
    if not resolved.exists():
        raise ValueError(f"Document does not exist: {resolved}")
    if not resolved.is_file():
        raise ValueError(f"Not a file: {resolved}")
    return resolved

from __future__ import annotations

from pathlib import Path


MAX_READ_BYTES = 200_000


def list_files(folder: Path) -> str:
    resolved = folder.expanduser().resolve()
    if not resolved.is_dir():
        return f"Not a folder: {resolved}"
    lines: list[str] = []
    for item in sorted(resolved.iterdir()):
        kind = "dir " if item.is_dir() else "file"
        lines.append(f"{kind} {item}")
    return "\n".join(lines) if lines else "Folder is empty."


def read_text_file(path: Path) -> str:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        return f"Not a file: {resolved}"
    data = resolved.read_bytes()
    if len(data) > MAX_READ_BYTES:
        return f"File is too large for v0 ({len(data)} bytes). Limit: {MAX_READ_BYTES} bytes."
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace")

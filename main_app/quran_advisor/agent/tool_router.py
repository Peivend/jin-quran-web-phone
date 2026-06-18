from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from tools import code_writer, document_writer, image_prompt_writer, local_files, web_search


@dataclass
class PermissionState:
    approved_folders: set[Path] = field(default_factory=set)

    def add_folder(self, folder: Path) -> Path:
        resolved = folder.expanduser().resolve()
        if not resolved.exists() or not resolved.is_dir():
            raise ValueError(f"Folder does not exist: {resolved}")
        self.approved_folders.add(resolved)
        return resolved

    def is_allowed(self, path: Path) -> bool:
        resolved = path.expanduser().resolve()
        return any(resolved == folder or folder in resolved.parents for folder in self.approved_folders)


def ask_permission(action: str, target: str) -> bool:
    answer = input(f"Allow {action}: {target}? Type YES to allow: ").strip()
    return answer == "YES"


class ToolRouter:
    def __init__(self) -> None:
        self.permissions = PermissionState()

    def allow_folder(self, folder: str) -> str:
        resolved = self.permissions.add_folder(Path(folder))
        return f"Approved folder: {resolved}"

    def list_files(self, folder: str) -> str:
        path = Path(folder)
        if not self.permissions.is_allowed(path):
            return "Denied: folder is not approved. Use /allow-folder first."
        if not ask_permission("list files", str(path.expanduser().resolve())):
            return "Denied by user."
        return local_files.list_files(path)

    def read_file(self, path: str) -> str:
        target = Path(path)
        if not self.permissions.is_allowed(target):
            return "Denied: file is not inside an approved folder."
        if not ask_permission("read file", str(target.expanduser().resolve())):
            return "Denied by user."
        return local_files.read_text_file(target)

    def write_markdown(self, filename: str, content: str) -> str:
        if not ask_permission("write markdown", filename):
            return "Denied by user."
        return document_writer.write_markdown(filename, content)

    def write_text(self, filename: str, content: str) -> str:
        if not ask_permission("write text", filename):
            return "Denied by user."
        return document_writer.write_text(filename, content)

    def write_docx(self, filename: str, content: str) -> str:
        if not ask_permission("write docx", filename):
            return "Denied by user."
        return document_writer.write_docx(filename, content)

    def write_code(self, filename: str, content: str) -> str:
        if not ask_permission("write code file", filename):
            return "Denied by user."
        return code_writer.write_code(filename, content)

    def write_image_prompt(self, topic: str, ayah_refs: list[str]) -> str:
        if not ask_permission("write image prompt", topic):
            return "Denied by user."
        return image_prompt_writer.write_prompt(topic, ayah_refs)

    def web_search(self, query: str) -> str:
        if not ask_permission("search web", query):
            return "Denied by user."
        return web_search.search(query)

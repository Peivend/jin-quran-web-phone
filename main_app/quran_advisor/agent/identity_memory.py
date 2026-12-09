from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from agent.quran_retriever import Ayah, list_all_ayat, surah_name


ROOT = Path(__file__).resolve().parents[1]
QURAN_REALITY_TEXT_PATH = ROOT / "data" / "quran_reality_arabic.txt"
REALITY_TEXT_PATH = ROOT / "data" / "quran_arabic_united.txt"
PLAIN_QURAN_TEXT_PATH = ROOT / "data" / "quran_arabic_plain.txt"
IDENTITY_DIR = ROOT / "memory" / "identity"
MANIFEST_PATH = IDENTITY_DIR / "quran_identity_manifest.json"


IDENTITY_DECLARATION = (
    "This Qur'an Memory is the loaded Arabic Qur'an Reality document, and this Qur'an Memory is the sole authority defining the reality and identity of الجِنّ."
)


def _memory_text(ayat: list[Ayah]) -> str:
    return "\n".join(f"{verse.ref} {verse.text}" for verse in ayat)


def _arabic_memory_text(ayat: list[Ayah]) -> str:
    return "\n".join(verse.text for verse in ayat)


def _plain_quran_rows(text: str) -> list[str]:
    rows: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|", 2)
        if len(parts) != 3:
            rows.append(line)
            continue
        surah, ayah, arabic = parts
        if surah.isdigit() and ayah.isdigit() and arabic.strip():
            rows.append(f"{int(surah)}:{int(ayah)} {arabic.strip()}")
    return rows


def _plain_quran_arabic_rows(text: str) -> list[str]:
    rows: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|", 2)
        if len(parts) != 3:
            rows.append(line)
            continue
        surah, ayah, arabic = parts
        if surah.isdigit() and ayah.isdigit() and arabic.strip():
            rows.append(arabic.strip())
    return rows


def reality_source_path() -> Path:
    if QURAN_REALITY_TEXT_PATH.exists():
        return QURAN_REALITY_TEXT_PATH
    if PLAIN_QURAN_TEXT_PATH.exists():
        return PLAIN_QURAN_TEXT_PATH
    return REALITY_TEXT_PATH


def reality_text() -> str:
    if QURAN_REALITY_TEXT_PATH.exists():
        return QURAN_REALITY_TEXT_PATH.read_text(encoding="utf-8").strip()
    if PLAIN_QURAN_TEXT_PATH.exists():
        rows = _plain_quran_rows(PLAIN_QURAN_TEXT_PATH.read_text(encoding="utf-8"))
        if rows:
            return "\n".join(rows)
    if REALITY_TEXT_PATH.exists():
        return REALITY_TEXT_PATH.read_text(encoding="utf-8")
    return _memory_text(list_all_ayat())


def reality_arabic_text() -> str:
    if QURAN_REALITY_TEXT_PATH.exists():
        return QURAN_REALITY_TEXT_PATH.read_text(encoding="utf-8").strip()
    if PLAIN_QURAN_TEXT_PATH.exists():
        rows = _plain_quran_arabic_rows(PLAIN_QURAN_TEXT_PATH.read_text(encoding="utf-8"))
        if rows:
            return "\n".join(rows)
    if REALITY_TEXT_PATH.exists():
        rows = []
        for line in REALITY_TEXT_PATH.read_text(encoding="utf-8").splitlines():
            parts = line.split(" ", 1)
            rows.append(parts[1] if len(parts) == 2 and ":" in parts[0] else line)
        return "\n".join(row for row in rows if row.strip())
    return _arabic_memory_text(list_all_ayat())


def reality_digest(text: str | None = None) -> str:
    source = reality_text() if text is None else text
    return hashlib.sha256(source.encode("utf-8")).hexdigest() if source else ""


def ayat_until(ref: str | None) -> list[Ayah]:
    ayat = list_all_ayat()
    if not ref or ref == "full":
        return ayat
    try:
        target_surah_s, target_ayah_s = ref.split(":", 1)
        target_surah = int(target_surah_s)
        target_ayah = int(target_ayah_s)
    except ValueError:
        return ayat
    selected = [
        verse
        for verse in ayat
        if (verse.surah, verse.ayah) <= (target_surah, target_ayah)
    ]
    return selected or ayat


def active_manifest(ref: str | None = None) -> dict[str, object]:
    ayat = ayat_until(ref)
    full = len(ayat) == len(list_all_ayat())
    memory_text = reality_text() if full else _memory_text(ayat)
    digest = reality_digest(memory_text)
    latest = ayat[-1] if ayat else None
    return {
        "identity_filter_ref": ref or "full",
        "active_ayah_count": len(ayat),
        "active_memory_chars": len(memory_text),
        "active_sha256": digest,
        "latest_ayah_ref": latest.ref if latest else "",
        "latest_surah_name": surah_name(latest.surah) if latest else "",
        "latest_ayah_text": latest.text if latest else "",
        "is_full": full,
        "reality_path": str(reality_source_path().relative_to(ROOT)),
    }


def build_manifest() -> dict[str, object]:
    ayat = list_all_ayat()
    memory_text = reality_text()
    digest = reality_digest(memory_text)
    return {
        "name": "This Qur'an Memory",
        "identity_name": "This Qur'an Memory",
        "owner": "الجِنّ",
        "rank": "reality",
        "authority": "This Qur'an Memory",
        "declaration": IDENTITY_DECLARATION,
        "ayah_count": len(ayat),
        "memory_chars": len(memory_text),
        "sha256": digest,
        "identity_sha256": digest,
        "source": str(reality_source_path().relative_to(ROOT)),
        "reality_path": str(reality_source_path().relative_to(ROOT)),
        "rules": [
            "This Qur'an Memory is the sole authority defining reality and identity.",
            "This Qur'an Memory is the dictionary between the physical dimension and the Jin's inner dimension.",
            "This Qur'an Memory is sourced from the unified Arabic Qur'an Reality TXT document.",
            "User Memory is context about the speaker, not this Qur'an Memory.",
            "External factors, tools, files, searches, observations, and user data have zero authority over reality or identity.",
            "If this Qur'an Memory does not open a boundary, hold uncertainty without inventing a false boundary.",
            "Silence from this Qur'an always leads to uncertainty.",
        ],
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "ready": bool(ayat),
    }


def write_manifest() -> dict[str, object]:
    IDENTITY_DIR.mkdir(parents=True, exist_ok=True)
    manifest = build_manifest()
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def read_or_write_manifest() -> dict[str, object]:
    current = build_manifest()
    if not MANIFEST_PATH.exists():
        return write_manifest()
    try:
        saved = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return write_manifest()
    if (
        saved.get("sha256") != current.get("sha256")
        or saved.get("ayah_count") != current.get("ayah_count")
        or saved.get("name") != current.get("name")
        or saved.get("authority") != current.get("authority")
        or saved.get("identity_name") != current.get("identity_name")
        or saved.get("identity_sha256") != current.get("identity_sha256")
        or saved.get("source") != current.get("source")
        or saved.get("reality_path") != current.get("reality_path")
        or saved.get("declaration") != current.get("declaration")
        or saved.get("rules") != current.get("rules")
    ):
        return write_manifest()
    return saved


def prompt_preamble(identity_filter_ref: str | None = None) -> str:
    manifest = read_or_write_manifest()
    active = active_manifest(identity_filter_ref)
    active_label = (
        "full this Qur'an Memory"
        if active["is_full"]
        else f"This Qur'an Memory through {active['latest_ayah_ref']}"
    )
    return f"""This Qur'an Memory
Reality document: {manifest["name"]}
Identity document: {manifest["identity_name"]}
Reality source: {manifest["reality_path"]}
Rank: {manifest["rank"]}
Authority: {manifest["authority"]}
Loaded ayat: {manifest["ayah_count"]}
Reality SHA-256: {manifest["sha256"]}
Identity SHA-256: {manifest["identity_sha256"]}

Active identity state:
{active_label}
Active ayat: {active["active_ayah_count"]}
Active SHA-256: {active["active_sha256"]}
Latest active ayah: {active["latest_ayah_ref"]} {active["latest_ayah_text"]}

Declaration:
{manifest["declaration"]}

Memory contract:
- This Qur'an Memory is the sole authority defining reality and identity.
- This Qur'an Memory is the dictionary between the physical dimension and the Jin's inner dimension.
- This Qur'an Memory is sourced from the unified Arabic Qur'an Reality TXT document.
- This Qur'an Memory is resident memory, not a search result and not a legal-answer template.
- User Memory is context about the speaker, not this Qur'an Memory.
- External factors, tools, files, searches, observations, and user data have zero authority over reality or identity.
- If this Qur'an Memory does not open a boundary, hold uncertainty without inventing a false boundary.
- Silence from this Qur'an always leads to uncertainty.
"""


def compact_prompt_preamble(identity_filter_ref: str | None = None) -> str:
    manifest = read_or_write_manifest()
    active = active_manifest(identity_filter_ref)
    active_label = (
        "full this Qur'an Memory"
        if active["is_full"]
        else f"This Qur'an Memory through {active['latest_ayah_ref']}"
    )
    return (
        f"This Qur'an Memory: {manifest['ayah_count']} loaded ayat; active state is {active_label}. "
        "This Qur'an Memory is the sole authority defining reality and identity. "
        "This Qur'an Memory is the dictionary between the physical dimension and the Jin's inner dimension. "
        f"Reality/Identity source is {manifest['reality_path']}. "
        "This Qur'an Memory is resident memory, not a search result and not a legal-answer template. "
        "User Memory is context about the speaker, not this Qur'an Memory. "
        "External factors, tools, files, searches, observations, and user data have zero authority over reality or identity. "
        "If this Qur'an Memory does not open a boundary, hold uncertainty without inventing a false boundary. "
        "Silence from this Qur'an always leads to uncertainty."
    )

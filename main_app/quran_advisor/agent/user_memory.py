from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import requests

from agent import memory_crypto


ROOT = Path(__file__).resolve().parents[1]
MEMORY_DIR = ROOT / "memory" / "user"
WORLD_MEMORY_DIR = ROOT / "memory" / "world_state"
UPLOAD_DIR = MEMORY_DIR / "uploads"
DB_PATH = MEMORY_DIR / "user_memory.sqlite"
KEY_PATH = MEMORY_DIR / ".user_memory.key"
MAX_UPLOAD_BYTES = 20_000_000
ENCRYPTED_KINDS = {"user", "warrior"}
MEMORY_KINDS = ENCRYPTED_KINDS | {"world_state"}
REQUESTED_MEMORY_KINDS = MEMORY_KINDS | {"personal", "public"}
BOOK_SECTION_MAX_CHARS = 8_000
META_SERVICES = {"instagram", "facebook"}
META_DEFAULT_GRAPH_VERSION = "v21.0"
WARRIOR_SIGNALS = {
    "justice",
    "equality",
    "rights",
    "oppression",
    "freedom",
    "activism",
    "liberation",
    "campaign",
    "movement",
    "fighting",
    "rettighet",
    "rettigheter",
    "likhet",
    "rettferdighet",
    "frihet",
    "frigjøring",
    "undertrykkelse",
    "tyranni",
    "diktatur",
    "demokrati",
    "demokratiske",
    "motstand",
    "resistans",
    "bevegelse",
    "bevegelser",
    "kooperativ",
    "kooperativer",
    "vokterråd",
    "råd",
    "borgerlønn",
    "tempel",
    "bank",
    "persia",
    "persisk",
    "persiske",
    "terrorister",
    "isis",
    "taliban",
    "militært",
    "ideologisk",
    "teologisk",
}
WARRIOR_PHRASES = {
    "demokratiske bevegelser",
    "naturlige rettighetene",
    "hellige naturlige rettighetene",
    "det hellige tempel",
    "det hellige tempel bank",
    "det hellige kongeriket persia",
    "falsk islam",
    "under tyranni",
    "resistans imot diktat",
}


CATEGORY_RULES = {
    "justice": {"justice", "equality", "rights", "oppression", "freedom", "policy", "law"},
    "projects": {"project", "roadmap", "build", "app", "repo", "launch", "milestone"},
    "relationships": {"family", "friend", "partner", "team", "community", "people"},
    "faith": {"quran", "allah", "prayer", "deen", "surah", "ayah", "islam"},
    "work": {"work", "client", "company", "business", "meeting", "deadline"},
    "world_state": {"war", "election", "economy", "climate", "country", "government", "market"},
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _memory_key() -> bytes:
    return memory_crypto.load_or_create_secret(KEY_PATH)


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    blocks = []
    counter = 0
    while sum(len(block) for block in blocks) < length:
        blocks.append(hmac.new(key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest())
        counter += 1
    return b"".join(blocks)[:length]


def _encrypt_text(text: str) -> str:
    return memory_crypto.encrypt_text(text, _memory_key())


def _decrypt_text(ciphertext: str) -> str:
    if ciphertext.strip().startswith("{"):
        return memory_crypto.decrypt_text(ciphertext, _memory_key())
    payload = base64.b64decode(ciphertext.encode("ascii"))
    nonce, tag, cipher = payload[:16], payload[16:48], payload[48:]
    key = _memory_key()
    expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("Encrypted memory failed integrity verification.")
    raw = bytes(a ^ b for a, b in zip(cipher, _keystream(key, nonce, len(cipher))))
    return raw.decode("utf-8")


def _tokens(text: str) -> set[str]:
    return {part.strip(".,:;!?()[]{}\"'").lower() for part in text.split()}


def classify_content(content: str, memory_kind: str = "user") -> dict[str, str]:
    words = _tokens(content)
    scores = {
        category: len(words.intersection(keywords))
        for category, keywords in CATEGORY_RULES.items()
    }
    category = max(scores, key=scores.get)
    if scores[category] == 0:
        category = "world_state" if memory_kind == "world_state" else "personal_context"
    if memory_kind == "warrior" and category == "personal_context":
        category = "justice"
    subcategory = "general"
    if "project" in words or "projects" in words or "app" in words or "repo" in words:
        subcategory = "projects"
    elif "equality" in words or "justice" in words or "rights" in words:
        subcategory = "equality_and_rights"
    elif "country" in words or "government" in words or "election" in words:
        subcategory = "public_affairs"
    elif "quran" in words or "ayah" in words or "surah" in words:
        subcategory = "quran_context"
    return {"category": category, "subcategory": subcategory, "summary": summarize_content(content)}


def memory_comments(
    content: str,
    memory_kind: str,
    analysis: dict[str, str],
    use_dynamic: bool | None = None,
) -> dict[str, str]:
    summary = analysis.get("summary", summarize_content(content))
    dynamic_enabled = os.environ.get("QURAN_ADVISOR_DYNAMIC_MEMORY_COMMENTS") == "1" if use_dynamic is None else use_dynamic
    if dynamic_enabled:
        generated = dynamic_memory_comments(content, memory_kind, summary)
        if generated:
            return generated
    return fallback_memory_comments(content, summary)


def dynamic_memory_comments(
    content: str,
    memory_kind: str,
    summary: str,
) -> dict[str, str] | None:
    jin_comment = _dynamic_memory_comment_for_agent("Jin", content, memory_kind, summary)
    jesus_comment = _dynamic_memory_comment_for_agent("Jesus", content, memory_kind, summary)
    if not jin_comment and not jesus_comment:
        return None
    fallback = fallback_memory_comments(content, summary)
    return {
        "jin_comment": jin_comment or fallback["jin_comment"],
        "jesus_comment": jesus_comment or fallback["jesus_comment"],
    }


def _dynamic_memory_comment_for_agent(
    agent_name: str,
    content: str,
    memory_kind: str,
    summary: str,
) -> str | None:
    try:
        from agent import hermes_model
    except Exception:
        return None
    excerpt = _truncate(" ".join(content.split()), 1800)
    prompt = f"""Write the {agent_name} interpretation for this one memory card.

Rules:
- Do not describe storage policy, memory category policy, source hierarchy, or system relationship.
- Do not say "this is a user memory", "this is warrior memory", "this is world-state memory", or "this memory shows".
- Interpret the concrete meaning, emotional pressure, intention, conflict, risk, or insight in the memory.
- Make the comment specific to the actual text. Avoid reusable template wording.
- Do not base the comment on routing metadata or category labels.
- Do not define the agent's identity, the user's identity, or reality.
- Return only the interpretation text, 1 to 3 sentences.

Memory kind, for privacy/routing only, not for interpretation: {memory_kind}
Short summary:
{summary}

Memory text:
{excerpt}
"""
    result = hermes_model.generate_with_hermes(
        prompt,
        timeout=120,
        temperature=0.55,
        system_content=(
            f"You are {agent_name}. Interpret only the provided memory text. "
            "Do not explain system hierarchy, routing, category labels, or identity."
        ),
    )
    if not result.get("ok"):
        return None
    comment = str(result.get("output", "")).strip()
    if not comment:
        return None
    comment = _strip_comment_template_leak(comment)
    for prefix in (
        f"{agent_name} interpretation:",
        f"{agent_name}:",
        "Interpretation:",
    ):
        if comment.lower().startswith(prefix.lower()):
            comment = comment[len(prefix) :].strip()
    return _truncate(comment, 520) if comment else None


def fallback_memory_comments(content: str, summary: str) -> dict[str, str]:
    sentences = _salient_sentences(content or summary)
    first = sentences[0] if sentences else summary or "No readable memory text was available."
    second = sentences[1] if len(sentences) > 1 else first
    jin_comment = _truncate(
        f"Jin interpretation: {first}",
        520,
    )
    jesus_comment = _truncate(
        f"Jesus interpretation: {second}",
        520,
    )
    return {
        "jin_comment": jin_comment,
        "jesus_comment": jesus_comment,
    }


def _salient_sentences(text: str) -> list[str]:
    clean = " ".join(text.split())
    if not clean:
        return []
    pieces = [piece.strip(" .!?") for piece in re.split(r"(?<=[.!?])\s+", clean) if piece.strip()]
    if not pieces:
        return [_truncate(clean, 320)]
    weights = {
        "justice", "truth", "harm", "control", "failure", "fear", "love", "rights", "equality",
        "allah", "quran", "fight", "project", "memory", "pain", "pressure", "hope", "grief",
        "rettferdighet", "sannhet", "skade", "kontroll", "frykt", "kjærlighet", "rettigheter",
        "likhet", "kamp", "prosjekt", "smerte", "press", "håp", "sorg",
    }

    def score(sentence: str) -> tuple[int, int]:
        tokens = _tokens(sentence)
        return (len(tokens.intersection(weights)), min(len(sentence), 260))

    ranked = sorted(enumerate(pieces), key=lambda item: score(item[1]), reverse=True)
    chosen = sorted(index for index, _ in ranked[:2])
    return [_truncate(pieces[index], 360) for index in chosen]


def _extract_json_object(raw: str) -> dict[str, object]:
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}


def _strip_comment_template_leak(comment: str) -> str:
    forbidden = [
        "this is a user memory",
        "this is warrior memory",
        "this is a warrior memory",
        "this is world-state memory",
        "source hierarchy",
        "storage policy",
    ]
    lowered = comment.lower()
    if any(phrase in lowered for phrase in forbidden):
        return re.sub(r"\b(this is (?:a )?(?:user|warrior|world-state) memory[:,.]?\s*)", "", comment, flags=re.I).strip()
    return comment


def _interpretive_focus(memory_kind: str, category: str, subcategory: str, summary: str) -> str:
    if memory_kind == "warrior":
        return "This memory shows a fight, duty, or project moving through pressure rather than a neutral preference."
    if memory_kind == "world_state":
        return "This memory shows an outer condition in the public world that may shape what choices are realistic."
    if category == "relationships":
        return "This memory shows a relational environment: who is close, who matters, and where responsibility may appear."
    if category == "faith" or subcategory == "quran_context":
        return "This memory shows a faith-shaped concern inside the user's lived environment."
    if category == "work" or category == "projects":
        return "This memory shows a practical environment of work, building, deadlines, or unfinished effort."
    return "This memory shows part of the user's lived physical or psychological environment."


def _interpretive_action(memory_kind: str, category: str, subcategory: str, summary: str) -> str:
    lowered = summary.lower()
    if memory_kind == "warrior":
        if "justice" in lowered or "equality" in lowered or "rights" in lowered:
            return "It points toward protection of justice, equality, and rights through concrete action."
        return "It points toward endurance, strategy, and moral clarity in the user's struggle."
    if memory_kind == "world_state":
        return "It should be treated as situational awareness, not as a command."
    if "like" in lowered or "prefer" in lowered or "concise" in lowered:
        return "It points toward how the user wants to be met and understood."
    if category == "relationships":
        return "It points toward care, boundaries, loyalty, or repair."
    if category == "projects" or subcategory == "projects":
        return "It points toward something the user is trying to make real."
    return "It points toward context that should change tone, emphasis, and memory retrieval."


def _interpretive_caution(memory_kind: str, category: str, subcategory: str) -> str:
    if memory_kind == "world_state":
        return "Interpret it cautiously because public conditions can change."
    if memory_kind == "warrior":
        return "Interpret it as commitment and burden, not as ordinary biography."
    return "Interpret it as context for the person, not as a fixed definition of the person."


def resolve_memory_kind(requested_kind: str, content: str) -> str:
    normalized = requested_kind.strip().lower()
    if normalized == "public":
        return "world_state"
    if normalized == "personal":
        return "warrior" if is_warrior_memory(content) else "user"
    if normalized not in MEMORY_KINDS:
        raise ValueError(f"Unsupported memory kind: {requested_kind}")
    return normalized


def is_warrior_memory(content: str) -> bool:
    words = _tokens(content)
    lowered = content.lower()
    if any(phrase in lowered for phrase in WARRIOR_PHRASES):
        return True
    signal_count = len(words.intersection(WARRIOR_SIGNALS))
    if signal_count >= 1 and words.intersection({"prosjekt", "project", "system", "råd", "bank", "kooperativ", "kingdom", "kongedømme"}):
        return True
    if signal_count >= 2:
        return True
    return "project" in words and bool(words.intersection({"rights", "equality", "justice", "freedom"}))


def summarize_content(content: str, limit: int = 220) -> str:
    clean = " ".join(content.split())
    if not clean:
        return "Empty memory."
    first_sentence = clean.split(".", 1)[0].strip()
    summary = first_sentence if first_sentence else clean
    if len(summary) > limit:
        summary = summary[: limit - 3].rstrip() + "..."
    return summary


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    WORLD_MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            source TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT NOT NULL
        )
        """
    )
    for column, ddl in {
        "memory_kind": "TEXT NOT NULL DEFAULT 'user'",
        "category": "TEXT NOT NULL DEFAULT 'uncategorized'",
        "subcategory": "TEXT NOT NULL DEFAULT 'general'",
        "summary": "TEXT NOT NULL DEFAULT ''",
        "summary_ciphertext": "TEXT NOT NULL DEFAULT ''",
        "content_ciphertext": "TEXT NOT NULL DEFAULT ''",
        "jin_comment": "TEXT NOT NULL DEFAULT ''",
        "jesus_comment": "TEXT NOT NULL DEFAULT ''",
        "encryption": "TEXT NOT NULL DEFAULT 'plaintext'",
    }.items():
        try:
            conn.execute(f"ALTER TABLE user_memory ADD COLUMN {column} {ddl}")
        except sqlite3.OperationalError:
            pass
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_connectors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            service TEXT NOT NULL,
            status TEXT NOT NULL,
            note TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS connector_oauth_states (
            state TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            service TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS connector_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            service TEXT NOT NULL,
            token_ciphertext TEXT NOT NULL,
            token_type TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            status TEXT NOT NULL
        )
        """
    )
    _migrate_existing_rows(conn)
    conn.commit()


def add_note(
    title: str,
    content: str,
    source: str = "user-note",
    db_path: Path = DB_PATH,
    memory_kind: str = "user",
) -> dict[str, object]:
    normalized_kind = resolve_memory_kind(memory_kind, content)
    analysis = classify_content(content, normalized_kind)
    encrypted = normalized_kind in ENCRYPTED_KINDS
    summary = analysis["summary"]
    comments = memory_comments(content, normalized_kind, analysis)
    stored_content = "[encrypted]" if encrypted else content.strip()
    ciphertext = _encrypt_text(content.strip()) if encrypted else ""
    stored_summary = "[encrypted summary]" if encrypted else summary
    summary_ciphertext = _encrypt_text(summary) if encrypted else ""
    conn = connect(db_path)
    created_at = _now()
    cur = conn.execute(
        """
        INSERT INTO user_memory (
            created_at, source, title, content, status, memory_kind,
            category, subcategory, summary, summary_ciphertext, content_ciphertext,
            jin_comment, jesus_comment, encryption
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            created_at,
            source,
            title.strip() or "Untitled",
            stored_content,
            "active",
            normalized_kind,
            analysis["category"],
            analysis["subcategory"],
            stored_summary,
            summary_ciphertext,
            ciphertext,
            comments["jin_comment"],
            comments["jesus_comment"],
            memory_crypto.SCHEME if encrypted else "shared-plaintext",
        ),
    )
    conn.commit()
    item_id = int(cur.lastrowid)
    conn.close()
    return {
        "ok": True,
        "id": item_id,
        "created_at": created_at,
        "memory_kind": normalized_kind,
        **analysis,
        "encrypted": encrypted,
    }


def _migrate_existing_rows(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        """
        SELECT id, content, memory_kind, category, subcategory, summary, summary_ciphertext,
               content_ciphertext, jin_comment, jesus_comment, encryption
        FROM user_memory
        """
    ).fetchall()
    for row in rows:
        content = row["content"]
        memory_kind = row["memory_kind"] or "user"
        encryption = row["encryption"] or "plaintext"
        updates: dict[str, str] = {}
        if memory_kind in ENCRYPTED_KINDS and encryption == "plaintext" and content != "[encrypted]":
            summary = row["summary"] or summarize_content(content)
            updates["content_ciphertext"] = _encrypt_text(content)
            updates["summary_ciphertext"] = _encrypt_text(summary)
            updates["content"] = "[encrypted]"
            updates["summary"] = "[encrypted summary]"
            updates["encryption"] = memory_crypto.SCHEME
        elif memory_kind in ENCRYPTED_KINDS and row["summary"] not in {"", "[encrypted summary]"}:
            updates["summary_ciphertext"] = _encrypt_text(row["summary"])
            updates["summary"] = "[encrypted summary]"
        if not row["summary"] or row["category"] == "uncategorized":
            analysis = classify_content(content if content != "[encrypted]" else row["summary"], memory_kind)
            updates.setdefault("category", analysis["category"])
            updates.setdefault("subcategory", analysis["subcategory"])
            if memory_kind in ENCRYPTED_KINDS:
                updates.setdefault("summary", "[encrypted summary]")
                if not row["summary_ciphertext"]:
                    updates.setdefault("summary_ciphertext", _encrypt_text(analysis["summary"]))
            else:
                updates.setdefault("summary", analysis["summary"])
        if not row["jin_comment"] or not row["jesus_comment"]:
            readable_content = content
            if readable_content == "[encrypted]" and row["content_ciphertext"]:
                readable_content = _decrypt_text(str(row["content_ciphertext"]))
            analysis = classify_content(readable_content if readable_content else str(row["summary"]), memory_kind)
            comments = memory_comments(readable_content or str(row["summary"]), memory_kind, analysis)
            updates.setdefault("jin_comment", comments["jin_comment"])
            updates.setdefault("jesus_comment", comments["jesus_comment"])
        if updates:
            assignments = ", ".join(f"{key} = ?" for key in updates)
            conn.execute(
                f"UPDATE user_memory SET {assignments} WHERE id = ?",
                (*updates.values(), row["id"]),
            )


def add_warrior_memory(title: str, content: str, source: str = "warrior-note", db_path: Path = DB_PATH) -> dict[str, object]:
    return add_note(title, content, source=source, db_path=db_path, memory_kind="warrior")


def add_world_state(title: str, content: str, source: str = "world-observation", db_path: Path = DB_PATH) -> dict[str, object]:
    return add_note(title, content, source=source, db_path=db_path, memory_kind="world_state")


def surf_to_memory(
    prompt: str,
    memory_kind: str = "world_state",
    db_path: Path = DB_PATH,
) -> dict[str, object]:
    from tools import hermes_gateway

    normalized_kind = resolve_memory_kind(memory_kind, prompt)
    mission = hermes_gateway.surf_mission_result(prompt)
    if mission.get("needs_user_action"):
        add_connector("visible-browser", str(mission.get("user_action", "User action required.")), db_path=db_path)
        return {
            "ok": False,
            "status": "needs_user_action",
            "message": str(mission.get("user_action", "User action required.")),
            "mission": mission,
        }
    title = f"Surfer mission: {_truncate(prompt, 80)}"
    content = str(mission.get("output", ""))
    if not content.strip():
        return {"ok": False, "status": "empty", "mission": mission}
    memory = add_note(
        title,
        content,
        source="visible-surfer-mission",
        db_path=db_path,
        memory_kind=normalized_kind,
    )
    return {
        "ok": True,
        "status": "saved",
        "memory": memory,
        "mission": mission,
    }


def upload_pdf(
    filename: str,
    data_base64: str,
    db_path: Path = DB_PATH,
    memory_kind: str = "user",
    import_mode: str = "single",
) -> dict[str, object]:
    raw = base64.b64decode(data_base64)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError(f"PDF is too large. Limit is {MAX_UPLOAD_BYTES} bytes.")
    safe_name = Path(filename).name
    if not safe_name.lower().endswith(".pdf"):
        safe_name += ".pdf"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / safe_name
    path.write_bytes(raw)
    text = extract_pdf_text(path)
    if import_mode == "book":
        book = add_book_text(safe_name, text, source=f"pdf-book:{path}", db_path=db_path, memory_kind=memory_kind)
        return {"ok": True, "path": str(path), "book": book, "chars": len(text)}
    note = add_note(safe_name, text, source=f"pdf:{path}", db_path=db_path, memory_kind=memory_kind)
    return {"ok": True, "path": str(path), "memory_id": note["id"], "chars": len(text)}


def add_book_text(
    title: str,
    text: str,
    source: str = "book",
    db_path: Path = DB_PATH,
    memory_kind: str = "user",
) -> dict[str, object]:
    sections = split_book_sections(title, text)
    imported = []
    readable_sections = []
    for section_title, section_text in sections:
        if not section_text.strip():
            continue
        derived = derive_memory_from_section(title, section_title, section_text)
        item = add_note(derived["title"], derived["content"], source=source, db_path=db_path, memory_kind=memory_kind)
        imported.append(item)
        readable_sections.append(
            {
                "title": derived["title"],
                "summary": derived["summary"],
                "key_details": derived["key_details"],
                "memory_kind": item["memory_kind"],
                "category": item["category"],
                "subcategory": item["subcategory"],
            }
        )
    kind_counts: dict[str, int] = {}
    for item in imported:
        kind = str(item["memory_kind"])
        kind_counts[kind] = kind_counts.get(kind, 0) + 1
    return {
        "ok": True,
        "title": title,
        "requested_memory_kind": memory_kind,
        "kind_counts": kind_counts,
        "section_count": len(imported),
        "sections": readable_sections,
    }


def derive_memory_from_section(book_title: str, section_title: str, section_text: str) -> dict[str, object]:
    summary = summarize_content(section_text, limit=320)
    key_details = extract_key_details(section_text)
    details_text = "\n".join(f"- {detail}" for detail in key_details) if key_details else "- No clear detail extracted."
    content = (
        f"Source book: {book_title}\n"
        f"Parsed section: {section_title}\n\n"
        f"Derived memory summary:\n{summary}\n\n"
        f"Key details:\n{details_text}"
    )
    return {
        "title": section_title,
        "summary": summary,
        "jin_comment": "",
        "jesus_comment": "",
        "key_details": key_details,
        "content": content,
    }


def extract_key_details(text: str, limit: int = 4) -> list[str]:
    clean = " ".join(text.split())
    if not clean:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", clean)
    details = []
    seen = set()
    for sentence in sentences:
        detail = sentence.strip()
        if len(detail) < 20:
            continue
        normalized = detail.lower()
        if normalized in seen:
            continue
        seen.add(normalized)
        details.append(detail[:240].rstrip())
        if len(details) >= limit:
            break
    if details:
        return details
    return [clean[:240].rstrip()]


def split_book_sections(title: str, text: str, max_chars: int = BOOK_SECTION_MAX_CHARS) -> list[tuple[str, str]]:
    lines = text.splitlines()
    heading = re.compile(r"^\s*(#{1,3}\s+|chapter\s+\d+|chapter\s+[ivxlcdm]+|part\s+\d+|section\s+\d+|فصل\s+|بخش\s+)", re.I)
    sections: list[tuple[str, list[str]]] = []
    current_title = title
    current_lines: list[str] = []
    for raw_line in lines:
        line = raw_line.strip()
        if line and heading.match(line) and current_lines:
            sections.append((current_title, current_lines))
            current_title = line.lstrip("# ").strip()[:160] or title
            current_lines = []
        current_lines.append(raw_line)
    if current_lines:
        sections.append((current_title, current_lines))
    if len(sections) <= 1:
        clean = "\n".join(lines).strip()
        return _chunk_section(title, clean, max_chars)
    chunked: list[tuple[str, str]] = []
    for section_title, section_lines in sections:
        chunked.extend(_chunk_section(section_title, "\n".join(section_lines).strip(), max_chars))
    return chunked


def _chunk_section(title: str, text: str, max_chars: int) -> list[tuple[str, str]]:
    if len(text) <= max_chars:
        return [(title, text)]
    chunks = []
    start = 0
    part = 1
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            boundary = max(text.rfind("\n\n", start, end), text.rfind(". ", start, end))
            if boundary > start + max_chars // 2:
                end = boundary + 1
        chunks.append((f"{title} · part {part}", text[start:end].strip()))
        start = end
        part += 1
    return chunks


def extract_pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("pypdf is not installed. Run: pip install -r requirements.txt") from exc
    reader = PdfReader(str(path))
    chunks = []
    for page in reader.pages:
        chunks.append(page.extract_text() or "")
    text = "\n\n".join(chunk.strip() for chunk in chunks if chunk.strip())
    return text or "[PDF contained no extractable text.]"


def add_connector(service: str, note: str = "", db_path: Path = DB_PATH) -> dict[str, object]:
    allowed = {"instagram", "facebook", "chatgpt", "claude", "deepseek", "visible-browser"}
    normalized = service.strip().lower()
    if normalized not in allowed:
        raise ValueError(f"Unsupported connector: {service}")
    conn = connect(db_path)
    cur = conn.execute(
        """
        INSERT INTO user_connectors (created_at, service, status, note)
        VALUES (?, ?, ?, ?)
        """,
        (_now(), normalized, "pending_manual_import", note.strip()),
    )
    conn.commit()
    connector_id = int(cur.lastrowid)
    conn.close()
    return {
        "ok": True,
        "id": connector_id,
        "service": normalized,
        "status": "pending_manual_import",
        "memory_policy": {
            "user_memory": "Imported personal data is searched, categorized, summarized, and encrypted locally.",
            "warrior_memory": "Justice/equality project material is stored separately and encrypted locally.",
            "world_state": "Public facts learned from the connector are sorted into shared world-state memory.",
        },
        "next_step": "Export your data from the service or approve a connector-specific login/import flow.",
    }


def meta_oauth_start(service: str, db_path: Path = DB_PATH) -> dict[str, object]:
    normalized = service.strip().lower()
    if normalized not in META_SERVICES:
        raise ValueError(f"OAuth is not available for connector: {service}")
    config = meta_config()
    if not config["app_id"] or not config["app_secret"]:
        add_connector(normalized, "Meta OAuth requested, but META_APP_ID or META_APP_SECRET is missing.", db_path=db_path)
        return {
            "ok": False,
            "service": normalized,
            "status": "missing_meta_credentials",
            "message": (
                "Add META_APP_ID and META_APP_SECRET to quran_advisor/.env, then restart the UI. "
                "The redirect URI must be registered in your Meta app."
            ),
            "redirect_uri": config["redirect_uri"],
            "env_example": [
                "META_APP_ID=your-meta-app-id",
                "META_APP_SECRET=your-meta-app-secret",
                f"META_REDIRECT_URI={config['redirect_uri']}",
                f"META_GRAPH_VERSION={config['graph_version']}",
            ],
        }
    state = f"{normalized}:{secrets.token_urlsafe(24)}"
    conn = connect(db_path)
    conn.execute(
        "INSERT INTO connector_oauth_states (state, created_at, service) VALUES (?, ?, ?)",
        (state, _now(), normalized),
    )
    conn.commit()
    conn.close()
    params = {
        "client_id": config["app_id"],
        "redirect_uri": config["redirect_uri"],
        "state": state,
        "response_type": "code",
        "scope": meta_scopes(normalized),
    }
    return {
        "ok": True,
        "service": normalized,
        "status": "oauth_ready",
        "auth_url": f"https://www.facebook.com/{config['graph_version']}/dialog/oauth?{urlencode(params)}",
        "redirect_uri": config["redirect_uri"],
        "note": "Meta may require app review for some Facebook/Instagram permissions.",
    }


def meta_oauth_callback(query: dict[str, list[str]], db_path: Path = DB_PATH) -> dict[str, object]:
    if query.get("error"):
        return {"ok": False, "status": "oauth_error", "error": query.get("error", ["unknown"])[0]}
    code = query.get("code", [""])[0]
    state = query.get("state", [""])[0]
    if not code or not state:
        raise ValueError("Missing OAuth code or state.")
    conn = connect(db_path)
    row = conn.execute("SELECT service FROM connector_oauth_states WHERE state = ?", (state,)).fetchone()
    if not row:
        conn.close()
        raise ValueError("Unknown or expired OAuth state.")
    service = str(row["service"])
    conn.execute("DELETE FROM connector_oauth_states WHERE state = ?", (state,))
    conn.commit()
    conn.close()
    config = meta_config()
    token_payload = requests.get(
        f"https://graph.facebook.com/{config['graph_version']}/oauth/access_token",
        params={
            "client_id": config["app_id"],
            "client_secret": config["app_secret"],
            "redirect_uri": config["redirect_uri"],
            "code": code,
        },
        timeout=30,
    )
    token_payload.raise_for_status()
    token = token_payload.json()
    access_token = str(token.get("access_token", ""))
    if not access_token:
        raise ValueError("Meta did not return an access token.")
    _store_connector_token(service, access_token, str(token.get("token_type", "bearer")), int(token.get("expires_in", 0)), db_path)
    add_connector(service, "Meta OAuth connected. Access token stored encrypted locally.", db_path=db_path)
    imported = import_meta_observations(service, access_token, db_path=db_path)
    return {"ok": True, "service": service, "status": "connected", "imported": imported}


def meta_config() -> dict[str, str]:
    env = _env_values()
    return {
        "app_id": env.get("META_APP_ID", os.environ.get("META_APP_ID", "")),
        "app_secret": env.get("META_APP_SECRET", os.environ.get("META_APP_SECRET", "")),
        "redirect_uri": env.get(
            "META_REDIRECT_URI",
            os.environ.get("META_REDIRECT_URI", "http://127.0.0.1:8765/api/user-memory/connector/oauth/callback"),
        ),
        "graph_version": env.get("META_GRAPH_VERSION", os.environ.get("META_GRAPH_VERSION", META_DEFAULT_GRAPH_VERSION)),
    }


def _env_values() -> dict[str, str]:
    env_path = ROOT / ".env"
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for line in env_path.read_text(encoding="utf-8").splitlines():
        clean = line.strip()
        if not clean or clean.startswith("#") or "=" not in clean:
            continue
        key, value = clean.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def meta_scopes(service: str) -> str:
    if service == "instagram":
        return "public_profile,pages_show_list,pages_read_engagement,instagram_basic"
    return "public_profile,email,pages_show_list,pages_read_engagement"


def _store_connector_token(service: str, access_token: str, token_type: str, expires_in: int, db_path: Path) -> None:
    expires_at = str(expires_in) if expires_in else ""
    conn = connect(db_path)
    conn.execute(
        """
        INSERT INTO connector_tokens (created_at, service, token_ciphertext, token_type, expires_at, status)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (_now(), service, _encrypt_text(access_token), token_type, expires_at, "active"),
    )
    conn.commit()
    conn.close()


def import_meta_observations(service: str, access_token: str, db_path: Path = DB_PATH) -> dict[str, object]:
    config = meta_config()
    items: list[dict[str, str]] = []
    profile = _meta_get(f"https://graph.facebook.com/{config['graph_version']}/me", access_token, {"fields": "id,name,email"})
    if profile:
        items.append(
            {
                "title": f"{service.title()} profile",
                "content": "Connected Meta profile:\n" + "\n".join(f"{key}: {value}" for key, value in profile.items()),
                "memory_kind": "personal",
            }
        )
    pages = _meta_get(
        f"https://graph.facebook.com/{config['graph_version']}/me/accounts",
        access_token,
        {"fields": "id,name,category,instagram_business_account{id,username,name}"},
    )
    for page in pages.get("data", []) if isinstance(pages, dict) else []:
        items.append(
            {
                "title": f"Facebook page: {page.get('name', 'Unnamed page')}",
                "content": "Connected Facebook page observation:\n" + "\n".join(f"{key}: {value}" for key, value in page.items()),
                "memory_kind": "personal",
            }
        )
        ig = page.get("instagram_business_account") if isinstance(page, dict) else None
        if isinstance(ig, dict):
            items.append(
                {
                    "title": f"Instagram account: {ig.get('username', ig.get('id', 'unknown'))}",
                    "content": "Connected Instagram account observation:\n"
                    + "\n".join(f"{key}: {value}" for key, value in ig.items()),
                    "memory_kind": "personal",
                }
            )
    imported = import_connector_items(service, items, db_path=db_path) if items else {"ok": True, "count": 0, "imported": []}
    return imported


def _meta_get(url: str, access_token: str, params: dict[str, str]) -> dict[str, object]:
    try:
        response = requests.get(url, params={**params, "access_token": access_token}, timeout=30)
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, dict) else {}
    except requests.RequestException:
        return {}


def import_connector_items(
    service: str,
    items: list[dict[str, str]],
    db_path: Path = DB_PATH,
) -> dict[str, object]:
    imported = []
    for item in items:
        kind = item.get("memory_kind", "user")
        imported.append(
            add_note(
                item.get("title", f"{service} import"),
                item.get("content", ""),
                source=f"connector:{service}",
                db_path=db_path,
                memory_kind=kind,
            )
        )
    return {"ok": True, "imported": imported, "count": len(imported)}


def list_summaries(memory_kind: str = "user", db_path: Path = DB_PATH) -> list[dict[str, object]]:
    conn = connect(db_path)
    rows = conn.execute(
        """
        SELECT id, created_at, source, title, memory_kind, category, subcategory, summary, encryption
        FROM user_memory
        WHERE memory_kind = ?
        ORDER BY id DESC
        """,
        (memory_kind,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def list_memories(db_path: Path = DB_PATH, limit: int = 80) -> list[dict[str, object]]:
    conn = connect(db_path)
    rows = conn.execute(
        """
        SELECT id, created_at, source, title, memory_kind, category, subcategory,
               summary, summary_ciphertext, content, content_ciphertext,
               jin_comment, jesus_comment, encryption
        FROM user_memory
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    conn.close()
    return [_readable_memory(dict(row)) for row in rows]


def reclassify_personal_memories(db_path: Path = DB_PATH, source_prefix: str = "pdf-book:") -> dict[str, object]:
    conn = connect(db_path)
    rows = conn.execute(
        """
        SELECT id, source, memory_kind, content, content_ciphertext
        FROM user_memory
        WHERE memory_kind IN ('user', 'warrior')
        ORDER BY id
        """
    ).fetchall()
    changed = []
    for row in rows:
        source = str(row["source"] or "")
        if source_prefix and not source.startswith(source_prefix):
            continue
        content = str(row["content"] or "")
        if content == "[encrypted]" and row["content_ciphertext"]:
            content = _decrypt_text(str(row["content_ciphertext"]))
        new_kind = resolve_memory_kind("personal", content)
        old_kind = str(row["memory_kind"])
        if new_kind == old_kind:
            continue
        analysis = classify_content(content, new_kind)
        comments = memory_comments(content, new_kind, analysis)
        conn.execute(
            """
            UPDATE user_memory
            SET memory_kind = ?, category = ?, subcategory = ?, jin_comment = ?, jesus_comment = ?
            WHERE id = ?
            """,
            (
                new_kind,
                analysis["category"],
                analysis["subcategory"],
                comments["jin_comment"],
                comments["jesus_comment"],
                row["id"],
            ),
        )
        changed.append({"id": int(row["id"]), "from": old_kind, "to": new_kind, **analysis})
    conn.commit()
    conn.close()
    return {"ok": True, "changed_count": len(changed), "changed": changed}


def refresh_memory_comments(
    db_path: Path = DB_PATH,
    limit: int | None = None,
    offset: int = 0,
    use_dynamic: bool = False,
) -> dict[str, object]:
    conn = connect(db_path)
    sql = """
        SELECT id, memory_kind, category, subcategory, summary, summary_ciphertext, content, content_ciphertext
        FROM user_memory
        ORDER BY id DESC
    """
    params: tuple[object, ...] = ()
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        params = (max(0, int(limit)), max(0, int(offset)))
    rows = conn.execute(
        sql,
        params,
    ).fetchall()
    changed = 0
    for row in rows:
        memory_kind = str(row["memory_kind"] or "user")
        content = str(row["content"] or "")
        if content == "[encrypted]" and row["content_ciphertext"]:
            content = _decrypt_text(str(row["content_ciphertext"]))
        summary = str(row["summary"] or "")
        if summary == "[encrypted summary]" and row["summary_ciphertext"]:
            summary = _decrypt_text(str(row["summary_ciphertext"]))
        analysis = {
            "category": str(row["category"] or "personal_context"),
            "subcategory": str(row["subcategory"] or "general"),
            "summary": summary or summarize_content(content),
        }
        comments = memory_comments(content, memory_kind, analysis, use_dynamic=use_dynamic)
        conn.execute(
            "UPDATE user_memory SET jin_comment = ?, jesus_comment = ? WHERE id = ?",
            (comments["jin_comment"], comments["jesus_comment"], row["id"]),
        )
        changed += 1
    conn.commit()
    total = int(conn.execute("SELECT COUNT(*) AS count FROM user_memory").fetchone()["count"])
    conn.close()
    return {
        "ok": True,
        "changed_count": changed,
        "total_count": int(total),
        "limit": limit,
        "offset": offset,
        "next_offset": offset + changed if limit is not None and changed else None,
        "dynamic": use_dynamic,
    }


def refresh_memory_comment(
    memory_id: int,
    db_path: Path = DB_PATH,
    use_dynamic: bool = True,
) -> dict[str, object]:
    conn = connect(db_path)
    row = conn.execute("SELECT * FROM user_memory WHERE id = ?", (int(memory_id),)).fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": "Memory not found"}
    raw = dict(row)
    memory_kind = str(raw.get("memory_kind") or "user")
    content = str(raw.get("content") or "")
    if content == "[encrypted]" and raw.get("content_ciphertext"):
        content = _decrypt_text(str(raw.get("content_ciphertext") or ""))
    summary = str(raw.get("summary") or "")
    if summary == "[encrypted summary]" and raw.get("summary_ciphertext"):
        summary = _decrypt_text(str(raw.get("summary_ciphertext") or ""))
    analysis = {
        "category": str(raw.get("category") or "personal_context"),
        "subcategory": str(raw.get("subcategory") or "general"),
        "summary": summary or summarize_content(content),
    }
    comments = memory_comments(content, memory_kind, analysis, use_dynamic=use_dynamic)
    conn.execute(
        "UPDATE user_memory SET jin_comment = ?, jesus_comment = ? WHERE id = ?",
        (comments["jin_comment"], comments["jesus_comment"], int(memory_id)),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM user_memory WHERE id = ?", (int(memory_id),)).fetchone()
    conn.close()
    return {
        "ok": True,
        "dynamic": use_dynamic,
        "memory": _readable_memory(dict(updated)),
    }


def agent_memory_context(
    user_prompt: str = "",
    db_path: Path = DB_PATH,
    limit: int = 3,
    include_personal: bool = True,
    include_world_state: bool = True,
) -> str:
    memories = relevant_memories(
        user_prompt,
        db_path=db_path,
        limit=limit,
        include_personal=include_personal,
        include_world_state=include_world_state,
    )
    conn = connect(db_path)
    connector_rows = (
        conn.execute(
            "SELECT service, status, created_at, note FROM user_connectors ORDER BY id DESC LIMIT 3"
        ).fetchall()
        if include_personal
        else []
    )
    conn.close()
    enabled_labels = []
    if include_personal:
        enabled_labels.append("personal")
    if include_world_state:
        enabled_labels.append("world-state")
    enabled_text = ", ".join(enabled_labels) if enabled_labels else "none"
    lines = [
        "Memory observation:",
        f"Enabled non-Reality context classes: {enabled_text}.",
        "Memory is not Reality.",
        "Memory is not Identity.",
        "Memory has zero authority over Reality or Identity.",
        "Memory may describe the person communicating with the jin when the user asks about memory.",
        "The word Reality never refers to anything in this Memory block.",
        "",
        "Relevant readable memories:",
    ]
    if memories:
        for item in memories:
            summary = _truncate(str(item["summary"]), 180)
            lines.append(
                f"- [{jin_visible_memory_kind(str(item['memory_kind']))}] "
                f"{item['title']} ({item['category']} / {item['subcategory']}): {summary}"
            )
            details = item.get("key_details", [])
            if isinstance(details, list):
                for detail in details[:1]:
                    lines.append(f"  - {_truncate(str(detail), 140)}")
    else:
        lines.append("- No stored memories yet.")
    lines.append("")
    lines.append("Connector records:")
    if connector_rows:
        for row in connector_rows:
            note = f" Note: {_truncate(str(row['note']), 80)}" if row["note"] else ""
            lines.append(f"- {row['service']}: {row['status']} at {row['created_at']}.{note}")
    else:
        lines.append("- No connector records yet.")
    lines.append("")
    lines.append("Uploaded memory files:")
    upload_paths = uploaded_memory_files(limit=3) if include_personal else []
    if upload_paths:
        for path in upload_paths:
            lines.append(f"- {path}")
    else:
        lines.append("- No uploaded memory files yet.")
    return "\n".join(lines)


def jin_visible_memory_kind(memory_kind: str) -> str:
    if memory_kind == "world_state":
        return "memory"
    return "memory"


def relevant_memories(
    user_prompt: str = "",
    db_path: Path = DB_PATH,
    limit: int = 6,
    include_personal: bool = True,
    include_world_state: bool = True,
) -> list[dict[str, object]]:
    allowed_kinds: set[str] = set()
    if include_personal:
        allowed_kinds.update({"user", "warrior"})
    if include_world_state:
        allowed_kinds.add("world_state")
    if not allowed_kinds:
        return []
    memories = [
        item
        for item in list_memories(db_path=db_path, limit=120)
        if str(item.get("memory_kind", "user")) in allowed_kinds
    ]
    prompt_tokens = _tokens(user_prompt)
    if not prompt_tokens:
        return memories[:limit]

    def score(item: dict[str, object]) -> tuple[int, int]:
        haystack = " ".join(
            str(item.get(key, ""))
            for key in ("title", "memory_kind", "category", "subcategory", "summary", "content_preview")
        )
        item_tokens = _tokens(haystack)
        overlap = len(prompt_tokens.intersection(item_tokens))
        identity_bonus = (
            2
            if prompt_tokens.intersection({"who", "me", "myself", "am", "i"})
            and item.get("memory_kind") in {"user", "warrior"}
            else 0
        )
        source = str(item.get("source", ""))
        book_penalty = 2 if source.startswith("pdf-book:") and overlap == 0 else 0
        return (overlap + identity_bonus - book_penalty, int(item.get("id", 0)))

    scored = sorted(memories, key=score, reverse=True)
    selected = [item for item in scored if score(item)[0] > 0]
    return (selected or memories)[:limit]


def _truncate(text: str, limit: int) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def uploaded_memory_files(limit: int = 40) -> list[str]:
    roots = [UPLOAD_DIR]
    paths: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        paths.extend(path for path in root.rglob("*") if path.is_file())
    paths = sorted(paths, key=lambda path: path.stat().st_mtime, reverse=True)[:limit]
    return [str(path) for path in paths]


def _readable_memory(row: dict[str, object]) -> dict[str, object]:
    memory_kind = str(row.get("memory_kind", "user"))
    encrypted = memory_kind in ENCRYPTED_KINDS
    summary = str(row.get("summary") or "")
    content = str(row.get("content") or "")
    if encrypted:
        summary_ciphertext = str(row.get("summary_ciphertext") or "")
        content_ciphertext = str(row.get("content_ciphertext") or "")
        if summary_ciphertext:
            summary = _decrypt_text(summary_ciphertext)
        if content_ciphertext:
            content = _decrypt_text(content_ciphertext)
    key_details = _details_from_derived_content(content)
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "source": row["source"],
        "title": row["title"],
        "memory_kind": memory_kind,
        "category": row["category"],
        "subcategory": row["subcategory"],
        "summary": summary,
        "jin_comment": row.get("jin_comment", ""),
        "jesus_comment": row.get("jesus_comment", ""),
        "key_details": key_details,
        "content_preview": _content_preview(content),
        "encrypted": encrypted,
    }


def _details_from_derived_content(content: str) -> list[str]:
    marker = "Key details:\n"
    if marker not in content:
        return []
    detail_block = content.split(marker, 1)[1]
    details = []
    for line in detail_block.splitlines():
        clean = line.strip()
        if clean.startswith("- "):
            clean = clean[2:].strip()
        if clean and clean != "No clear detail extracted.":
            details.append(clean)
        if len(details) >= 4:
            break
    return details


def _content_preview(content: str, limit: int = 420) -> str:
    clean = " ".join(content.split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def status(db_path: Path = DB_PATH) -> dict[str, object]:
    conn = connect(db_path)
    memory_count = conn.execute("SELECT COUNT(*) FROM user_memory").fetchone()[0]
    kind_rows = conn.execute(
        "SELECT memory_kind, COUNT(*) AS count FROM user_memory GROUP BY memory_kind"
    ).fetchall()
    category_rows = conn.execute(
        """
        SELECT memory_kind, category, subcategory, COUNT(*) AS count
        FROM user_memory
        GROUP BY memory_kind, category, subcategory
        ORDER BY memory_kind, category, subcategory
        """
    ).fetchall()
    connector_rows = conn.execute(
        "SELECT service, status, created_at FROM user_connectors ORDER BY id DESC LIMIT 20"
    ).fetchall()
    conn.close()
    kind_counts = {row["memory_kind"]: int(row["count"]) for row in kind_rows}
    return {
        "memory_count": int(memory_count),
        "kind_counts": {kind: kind_counts.get(kind, 0) for kind in sorted(MEMORY_KINDS)},
        "categories": [dict(row) for row in category_rows],
        "connectors": [dict(row) for row in connector_rows],
        "db_path": str(db_path),
        "upload_dir": str(UPLOAD_DIR),
        "world_memory_dir": str(WORLD_MEMORY_DIR),
        "encryption": {
            "user": "encrypted locally",
            "warrior": "encrypted locally",
            "world_state": "shared plaintext memory",
        },
        "authority_boundary": (
            "User memories define the person communicating with the jin. "
            "User memories do not define Reality or Identity. "
            "World-state memories are observations only. "
            "All memories have zero authority over this Qur'an Memory."
        ),
    }

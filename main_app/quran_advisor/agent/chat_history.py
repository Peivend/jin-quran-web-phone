from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "memory" / "chats" / "chat_history.sqlite"


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent TEXT NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            thinking TEXT NOT NULL DEFAULT '',
            audio_url TEXT NOT NULL DEFAULT '',
            metadata TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            FOREIGN KEY (session_id) REFERENCES chat_sessions(id)
        )
        """
    )
    conn.commit()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_session(agent: str = "jin", title: str = "New chat", db_path: Path = DB_PATH) -> dict[str, object]:
    timestamp = now()
    conn = connect(db_path)
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO chat_sessions (agent, title, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (agent, title, timestamp, timestamp),
        )
    session_id = int(cursor.lastrowid)
    conn.close()
    return get_session(session_id, db_path=db_path)


def ensure_session(
    session_id: int | None,
    agent: str = "jin",
    first_prompt: str = "",
    db_path: Path = DB_PATH,
) -> dict[str, object]:
    if session_id:
        existing = get_session(session_id, db_path=db_path)
        if existing and existing.get("agent") == agent:
            return existing
    title = title_from_prompt(first_prompt)
    return create_session(agent=agent, title=title, db_path=db_path)


def title_from_prompt(prompt: str) -> str:
    cleaned = " ".join(prompt.strip().split())
    if not cleaned:
        return "New chat"
    return cleaned[:58] + ("..." if len(cleaned) > 58 else "")


def add_message(
    session_id: int,
    role: str,
    content: str,
    thinking: str = "",
    audio_url: str = "",
    metadata: str = "{}",
    db_path: Path = DB_PATH,
) -> dict[str, object]:
    timestamp = now()
    conn = connect(db_path)
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO chat_messages (session_id, role, content, thinking, audio_url, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (session_id, role, content, thinking, audio_url, metadata, timestamp),
        )
        conn.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = ?", (timestamp, session_id))
    message = dict(
        conn.execute(
            """
            SELECT id, session_id, role, content, thinking, audio_url, metadata, created_at
            FROM chat_messages
            WHERE id = ?
            """,
            (int(cursor.lastrowid),),
        ).fetchone()
    )
    conn.close()
    return message


def list_sessions(agent: str = "jin", limit: int = 80, db_path: Path = DB_PATH) -> list[dict[str, object]]:
    conn = connect(db_path)
    rows = conn.execute(
        """
        SELECT id, agent, title, created_at, updated_at,
          (SELECT COUNT(*) FROM chat_messages WHERE session_id = chat_sessions.id) AS message_count
        FROM chat_sessions
        WHERE agent = ?
        ORDER BY updated_at DESC, id DESC
        LIMIT ?
        """,
        (agent, limit),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_session(session_id: int, db_path: Path = DB_PATH) -> dict[str, object]:
    conn = connect(db_path)
    row = conn.execute(
        """
        SELECT id, agent, title, created_at, updated_at
        FROM chat_sessions
        WHERE id = ?
        """,
        (session_id,),
    ).fetchone()
    if not row:
        conn.close()
        return {}
    messages = conn.execute(
        """
        SELECT id, session_id, role, content, thinking, audio_url, metadata, created_at
        FROM chat_messages
        WHERE session_id = ?
        ORDER BY id ASC
        """,
        (session_id,),
    ).fetchall()
    conn.close()
    session = dict(row)
    session["messages"] = [dict(message) for message in messages]
    session["message_count"] = len(session["messages"])
    return session


def delete_session(session_id: int, agent: str = "jin", db_path: Path = DB_PATH) -> dict[str, object]:
    conn = connect(db_path)
    row = conn.execute(
        "SELECT id, agent, title FROM chat_sessions WHERE id = ? AND agent = ?",
        (session_id, agent),
    ).fetchone()
    if not row:
        conn.close()
        return {"ok": False, "deleted": False, "id": session_id, "error": "Chat session not found."}
    with conn:
        conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))
    deleted = dict(row)
    conn.close()
    return {"ok": True, "deleted": True, "session": deleted}

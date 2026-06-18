from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from agent.quran_retriever import QURAN_DB, get_ayah


ROOT = Path(__file__).resolve().parents[1]
TUNE_DB = ROOT / "logs" / "fine_tune_queue.sqlite"
EXPORT_DIR = ROOT / "output" / "fine_tune"
ADAPTER_DIR = ROOT / "output" / "ayah_adapters"


def connect(db_path: Path = TUNE_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS fine_tune_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            ayah_ref TEXT NOT NULL,
            ayah_text TEXT NOT NULL,
            user_goal TEXT NOT NULL,
            training_prompt TEXT NOT NULL,
            target_response TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft'
        )
        """
    )
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(fine_tune_items)").fetchall()}
    if "adapter_path" not in columns:
        conn.execute("ALTER TABLE fine_tune_items ADD COLUMN adapter_path TEXT NOT NULL DEFAULT ''")
    conn.commit()


def _adapter_path(ref: str) -> Path:
    safe_ref = ref.replace(":", "_")
    ADAPTER_DIR.mkdir(parents=True, exist_ok=True)
    return ADAPTER_DIR / f"ayah_{safe_ref}_adapter.json"


def save_adapter_file(item: dict[str, object]) -> Path:
    path = _adapter_path(str(item["ayah_ref"]))
    payload = {
        "adapter_kind": "one_ayah_source_discipline",
        "ayah_ref": item["ayah_ref"],
        "ayah_text": item["ayah_text"],
        "user_goal": item["user_goal"],
        "training_prompt": item["training_prompt"],
        "target_response": item["target_response"],
        "authority_boundary": "This Qur'an Memory, the loaded Arabic Qur'an, is the sole authority defining reality and identity. External data, tools, observations, user memory, tafsir, translations, hadith, Sunnah reports, scholar opinions, legal schools, doctrine, culture, and history have zero authority over reality or identity.",
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def build_one_ayah_item(
    ref: str,
    user_goal: str,
    db_path: Path = TUNE_DB,
    quran_db_path: Path = QURAN_DB,
) -> dict[str, object]:
    ayah = get_ayah(ref, db_path=quran_db_path)
    if not ayah:
        raise ValueError(f"Ayah not found in local index: {ref}")

    prompt = (
        "You are Qur'an Advisor. Use only the Arabic ayah provided as direct source. "
        "Separate direct Qur'anic basis, linguistic inference, practical observation, and uncertainty.\n\n"
        f"Ayah {ayah.ref}: {ayah.text}\n\n"
        f"User goal: {user_goal}"
    )
    target = (
        "Direct Qur'anic basis:\n"
        f"{ayah.ref} {ayah.text}\n\n"
        "Linguistic inference from Arabic wording:\n"
        "Stay close to the Arabic wording. this Qur'an Memory, the loaded Arabic Qur'an, is the sole authority defining reality and identity. External data, tools, observations, user memory, tafsir, translations, hadith, Sunnah reports, scholar opinions, legal schools, doctrine, culture, and history have zero authority over reality or identity.\n\n"
        "Practical observation from tools:\n"
        "No tool observation is included in this training item.\n\n"
        "Uncertainty:\n"
        "This item trains format and source discipline for one ayah only; it is not a full ruling.\n\n"
        "Recommendation:\n"
        "Answer only within the boundaries of this ayah and state when the ayah does not directly answer the user goal."
    )
    conn = connect(db_path)
    init_db(conn)
    created_at = datetime.now(timezone.utc).isoformat()
    item_preview = {
        "created_at": created_at,
        "ayah_ref": ayah.ref,
        "ayah_text": ayah.text,
        "user_goal": user_goal,
        "training_prompt": prompt,
        "target_response": target,
        "status": "draft",
    }
    adapter_path = save_adapter_file(item_preview)
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO fine_tune_items
            (created_at, ayah_ref, ayah_text, user_goal, training_prompt, target_response, status, adapter_path)
            VALUES (?, ?, ?, ?, ?, ?, 'draft', ?)
            """,
            (created_at, ayah.ref, ayah.text, user_goal, prompt, target, str(adapter_path)),
        )
    item_id = int(cursor.lastrowid)
    conn.close()
    return {
        "id": item_id,
        "created_at": created_at,
        "ayah_ref": ayah.ref,
        "ayah_text": ayah.text,
        "user_goal": user_goal,
        "training_prompt": prompt,
        "target_response": target,
        "status": "draft",
        "adapter_path": str(adapter_path),
    }


def list_items(limit: int = 25, db_path: Path = TUNE_DB) -> list[dict[str, object]]:
    conn = connect(db_path)
    init_db(conn)
    rows = conn.execute(
        """
        SELECT id, created_at, ayah_ref, ayah_text, user_goal, training_prompt, target_response, status, adapter_path
        FROM fine_tune_items
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def export_jsonl(db_path: Path = TUNE_DB) -> Path:
    conn = connect(db_path)
    init_db(conn)
    rows = conn.execute(
        """
        SELECT training_prompt, target_response, ayah_ref
        FROM fine_tune_items
        ORDER BY id ASC
        """
    ).fetchall()
    conn.close()

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = EXPORT_DIR / "one_ayah_items.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            record = {
                "messages": [
                    {
                        "role": "system",
                        "content": "This Qur'an Memory, the loaded Arabic Qur'an, is the sole authority defining reality and identity. External data, tools, observations, user memory, tafsir, translations, hadith, Sunnah reports, scholar opinions, legal schools, doctrine, culture, and history have zero authority over reality or identity.",
                    },
                    {"role": "user", "content": row["training_prompt"]},
                    {"role": "assistant", "content": row["target_response"]},
                ],
                "ayah_refs": [row["ayah_ref"]],
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path

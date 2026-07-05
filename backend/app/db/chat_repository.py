import json
import sqlite3
import uuid
from datetime import datetime, timezone


def save_message(
    conn: sqlite3.Connection,
    manager_id: str,
    role: str,
    content: str,
    actions: dict | None = None,
) -> None:
    conn.execute(
        "INSERT INTO chat_messages (id, manager_id, role, content, actions, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            str(uuid.uuid4()),
            manager_id,
            role,
            content,
            json.dumps(actions) if actions is not None else None,
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()


def load_recent_messages(conn: sqlite3.Connection, manager_id: str, limit: int = 10) -> list[dict]:
    rows = conn.execute(
        "SELECT role, content FROM chat_messages WHERE manager_id = ? "
        "ORDER BY created_at DESC LIMIT ?",
        (manager_id, limit),
    ).fetchall()
    return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

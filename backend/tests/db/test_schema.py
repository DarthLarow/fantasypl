from pathlib import Path

from app.db.connection import get_connection
from app.db.schema import create_schema

EXPECTED_TABLES = {
    "managers",
    "players",
    "squads",
    "squad_players",
    "rounds",
    "fixtures",
    "round_events",
    "standings",
    "chat_messages",
    "watchlist",
}


def test_create_schema_creates_all_tables(tmp_path: Path):
    conn = get_connection(tmp_path / "fantasypl.db")
    try:
        create_schema(conn)
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        table_names = {row["name"] for row in rows}
        assert EXPECTED_TABLES.issubset(table_names)
    finally:
        conn.close()


def test_create_schema_is_idempotent(tmp_path: Path):
    conn = get_connection(tmp_path / "fantasypl.db")
    try:
        create_schema(conn)
        create_schema(conn)  # must not raise
    finally:
        conn.close()

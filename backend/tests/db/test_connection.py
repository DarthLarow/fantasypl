import sqlite3
from pathlib import Path

from app.db.connection import get_connection, get_db_path


def test_get_db_path_default_points_under_project_db_dir():
    path = get_db_path()
    assert path.name == "fantasypl.db"
    assert path.parent.name == "db"


def test_get_connection_creates_file_and_parent_dirs(tmp_path: Path):
    target = tmp_path / "nested" / "fantasypl.db"
    conn = get_connection(target)
    try:
        assert target.exists()
        assert isinstance(conn, sqlite3.Connection)
    finally:
        conn.close()


def test_get_connection_row_factory_returns_rows(tmp_path: Path):
    conn = get_connection(tmp_path / "fantasypl.db")
    try:
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.execute("INSERT INTO t VALUES (1)")
        row = conn.execute("SELECT id FROM t").fetchone()
        assert row["id"] == 1
    finally:
        conn.close()

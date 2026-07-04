"""Pytest configuration and fixtures."""

from pathlib import Path

import pytest


@pytest.fixture
def event_loop_policy():
    """Use the default event loop policy for all async tests."""
    import asyncio

    return asyncio.DefaultEventLoopPolicy()


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_fantasypl.db"


@pytest.fixture
def db_conn(db_path: Path):
    from app.db.connection import get_connection
    from app.db.schema import create_schema

    conn = get_connection(db_path)
    create_schema(conn)
    yield conn
    conn.close()

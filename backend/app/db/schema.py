import sqlite3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS managers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    is_bot INTEGER NOT NULL,
    budget_remaining REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS players (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    position TEXT NOT NULL,
    club TEXT NOT NULL,
    price REAL NOT NULL,
    skill_rating REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS squads (
    id TEXT PRIMARY KEY,
    manager_id TEXT NOT NULL UNIQUE REFERENCES managers(id),
    formation TEXT NOT NULL,
    captain_player_id TEXT REFERENCES players(id),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS squad_players (
    id TEXT PRIMARY KEY,
    squad_id TEXT NOT NULL REFERENCES squads(id),
    player_id TEXT NOT NULL REFERENCES players(id),
    is_starting INTEGER NOT NULL,
    added_at TEXT NOT NULL,
    UNIQUE (squad_id, player_id)
);

CREATE TABLE IF NOT EXISTS rounds (
    id TEXT PRIMARY KEY,
    round_index INTEGER NOT NULL,
    phase TEXT NOT NULL,
    started_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fixtures (
    id TEXT PRIMARY KEY,
    round_index INTEGER NOT NULL,
    club_a TEXT NOT NULL,
    club_b TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS round_events (
    id TEXT PRIMARY KEY,
    round_id TEXT NOT NULL REFERENCES rounds(id),
    player_id TEXT NOT NULL REFERENCES players(id),
    event_type TEXT NOT NULL,
    points REAL NOT NULL,
    minute INTEGER NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS standings (
    id TEXT PRIMARY KEY,
    round_id TEXT NOT NULL REFERENCES rounds(id),
    manager_id TEXT NOT NULL REFERENCES managers(id),
    round_points REAL NOT NULL,
    total_points REAL NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    manager_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    actions TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS watchlist (
    id TEXT PRIMARY KEY,
    player_id TEXT NOT NULL REFERENCES players(id),
    added_at TEXT NOT NULL,
    UNIQUE (player_id)
);
"""


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()

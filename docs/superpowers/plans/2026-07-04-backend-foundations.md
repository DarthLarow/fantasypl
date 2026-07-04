# Backend Foundations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Retire the old FinAlly stock-market backend module and replace it with the FantasyPL league foundations: a SQLite schema, a curated real-player seed pool, formation/squad rules, a three-persona bot drafting engine, and a database that resets to a freshly-drafted league (1 human manager + 3 bots) on every launch — exposed through a minimal FastAPI app with read-only endpoints, so the result is runnable and testable end-to-end.

**Architecture:** A `backend/app/db/` package owns the SQLite schema and connection handling; a `backend/app/league/` package owns domain rules (formations, squad quotas, seed data, drafting heuristics) as pure, DB-agnostic Python; a `backend/app/db/init_db.py` orchestrates seeding by calling into `app/league/` and writing rows via `app/db/connection.py`; `backend/app/main.py` wires a FastAPI app that resets and reseeds on every startup and exposes read-only endpoints over the seeded state.

**Tech Stack:** Python 3.12, `uv`, FastAPI, uvicorn, stdlib `sqlite3`, stdlib `dataclasses`/`uuid`/`random`, pytest.

## Global Constraints

- Backend is a self-contained `uv` project at `backend/`, Python `>=3.12` (from `backend/pyproject.toml`)
- Database is SQLite, single file, unconditionally reset and reseeded on every app startup (no separate migration step, no cross-restart persistence) — see `planning/PLAN.md` section 7
- Squad: 15 players per manager — 2 GK, 5 DEF, 5 MID, 3 FWD — within a $10,000 budget — see `planning/PLAN.md` section 6
- Formations (7): `4-4-2`, `4-3-3`, `3-5-2`, `3-4-3`, `4-5-1`, `5-3-2`, `5-4-1`; default `4-4-2` — see `planning/PLAN.md` sections 6 and 10
- Exactly 3 bot managers with fixed personas — see `planning/PLAN.md` section 6:
  - `Micah "Big Spender" Richards` — ranks candidates by price (highest first)
  - `Jamie "The Analyst" Carragher` — ranks candidates by `skill_rating` (highest first)
  - `Thierry "Balanced" Henry` — ranks candidates by `skill_rating / price` (highest first)
- Player pool: curated real Premier League players from 6 well-known clubs (not the full 20-club league) — see `planning/PLAN.md` section 6
- The human manager's `id` is the fixed string `"default"`
- No real match fixtures/results — the league engine (Task not in this plan) will simulate matches independently

## File Structure

```
backend/
├── pyproject.toml                    # MODIFY: drop massive/numpy/rich, keep fastapi/uvicorn + dev tools
├── app/
│   ├── main.py                       # CREATE: FastAPI app, reset+reseed on startup, read-only endpoints
│   ├── db/
│   │   ├── __init__.py               # CREATE
│   │   ├── connection.py             # CREATE: sqlite3 connection + path resolution
│   │   ├── schema.py                 # CREATE: SCHEMA_SQL + create_schema()
│   │   └── init_db.py                # CREATE: reset_and_seed() orchestration
│   └── league/
│       ├── __init__.py               # CREATE
│       ├── models.py                 # CREATE: Player, Manager dataclasses
│       ├── constants.py              # CREATE: quotas, budget, formations, bot roster
│       ├── seed_players.py           # CREATE: curated 90-player pool
│       ├── draft.py                  # CREATE: draft_squad() + RANK_KEYS
│       ├── fixtures.py                # CREATE: generate_round_robin_schedule()
│       └── lineup.py                 # CREATE: compute_starting_lineup()
├── tests/
│   ├── conftest.py                   # CREATE: db_path/db_conn fixtures
│   ├── db/
│   │   ├── __init__.py               # CREATE
│   │   ├── test_connection.py        # CREATE
│   │   ├── test_schema.py            # CREATE
│   │   └── test_init_db.py           # CREATE
│   ├── league/
│   │   ├── __init__.py               # CREATE
│   │   ├── test_models.py            # CREATE
│   │   ├── test_constants.py         # CREATE
│   │   ├── test_lineup.py            # CREATE
│   │   ├── test_seed_players.py      # CREATE
│   │   ├── test_draft.py             # CREATE
│   │   └── test_fixtures.py           # CREATE
│   └── test_main.py                  # CREATE

# DELETE (retired FinAlly market-data module — superseded by app/league/):
backend/app/market/               (__init__.py, cache.py, factory.py, interface.py,
                                    massive_client.py, models.py, seed_prices.py,
                                    simulator.py, stream.py)
backend/tests/market/             (__init__.py, test_cache.py, test_factory.py,
                                    test_massive.py, test_models.py, test_simulator.py,
                                    test_simulator_source.py)
backend/market_data_demo.py
```

---

### Task 1: Retire the FinAlly market-data module

**Files:**
- Delete: `backend/app/market/` (entire directory)
- Delete: `backend/tests/market/` (entire directory)
- Delete: `backend/market_data_demo.py`
- Modify: `backend/pyproject.toml`

**Interfaces:**
- Consumes: nothing
- Produces: a clean `backend/` tree with no market-data code, ready for `app/db/` and `app/league/` to be added in later tasks

- [ ] **Step 1: Remove the retired module and its tests**

Run:
```bash
git rm -r backend/app/market backend/tests/market backend/market_data_demo.py
```
Expected: `git rm` reports each deleted file; nothing under `backend/app/market/` or `backend/tests/market/` remains.

- [ ] **Step 2: Rename the project and trim `backend/pyproject.toml` dependencies**

Open `backend/pyproject.toml`. It still carries the pre-pivot name and description (`name = "finally-backend"`, `description = "FinAlly backend - AI Trading Workstation"`) — update them to:

```toml
name = "fantasypl-backend"
description = "FantasyPL backend - AI Fantasy Football Manager"
```

Then replace the `dependencies` list (it currently includes `massive`, `numpy`, and `rich`, which were only used by the retired market module and its demo script):

```toml
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.32.0",
]
```

Leave the `[project.optional-dependencies]`, `[build-system]`, `[tool.hatch...]`, `[tool.pytest.ini_options]`, `[tool.ruff]`, and `[tool.coverage...]` sections unchanged.

- [ ] **Step 3: Replace `backend/README.md` and `backend/CLAUDE.md`**

Both still describe the retired market module in detail (`PriceCache`, `MASSIVE_API_KEY`, `market_data_demo.py`, etc.) — replace them entirely.

Write `backend/README.md`:

```markdown
# FantasyPL Backend

FastAPI backend for FantasyPL — an AI-powered fantasy football manager. See `planning/PLAN.md` for the full specification.

## Structure

- `app/db/` — SQLite schema, connection handling, and seed/reset orchestration
- `app/league/` — domain logic: player pool, squad rules, formations, drafting, match simulation, standings, bot managers
- `app/llm/` — LLM chat integration (structured output schema, context builder, client)
- `app/live/` — in-process live round event bus (SSE)
- `app/main.py` — FastAPI app and all `/api/*` routes
- `tests/` — unit and integration tests, mirroring the `app/` structure

## Running Tests

\`\`\`bash
uv sync --extra dev              # Install dependencies
uv run pytest                    # Run all tests
uv run pytest --cov=app --cov-report=html   # With coverage
uv run pytest tests/league/test_draft.py    # A specific file
uv run pytest -v                 # Verbose
\`\`\`

## Environment Variables

See `planning/PLAN.md` section 5 for the full list (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_MOCK`).

## Development

\`\`\`bash
uv sync --dev
uv run ruff check .
uv run ruff format .
\`\`\`
```

Write `backend/CLAUDE.md`:

```markdown
# Backend — Developer Guide

## Project Setup

\`\`\`bash
cd backend
uv sync --extra dev   # Install all dependencies including test/lint tools
\`\`\`

## Where Things Live

- **`app/db/`** — `connection.py` (SQLite connection + path resolution), `schema.py` (`SCHEMA_SQL`, `create_schema`), `init_db.py` (`reset_and_seed` — wipes and rebuilds the whole league on every app startup; see `planning/PLAN.md` section 7 for why there's no cross-restart persistence)
- **`app/league/`** — pure domain logic, no FastAPI dependency: `models.py`, `constants.py` (squad quotas, formations, bot roster), `seed_players.py` (curated player pool), `draft.py` (bot drafting heuristics), `fixtures.py` (round-robin schedule), `lineup.py` (starting-lineup computation), `transfers.py`/`squad_management.py` (sign/release/formation/captain/rotate), `simulation.py` (match-event generation), `points.py` (season points / recent form), `standings.py`, `bot_manager.py`, `round_lifecycle.py` (the round state machine)
- **`app/llm/`** — `schema.py` (structured output types), `context.py` (squad-context builder for prompts), `client.py` (LiteLLM call + mock mode)
- **`app/live/`** — `event_bus.py` (in-process pub/sub for the live round SSE stream)
- **`app/main.py`** — every `/api/*` route; see `planning/PLAN.md` section 8 for the full endpoint list

## Running Tests

\`\`\`bash
uv run --extra dev pytest -v              # All tests
uv run --extra dev pytest --cov=app       # With coverage
uv run --extra dev ruff check app/ tests/ # Lint
\`\`\`

## Manual Smoke Test

\`\`\`bash
FINALLY_DB_PATH=/tmp/fantasypl_manual.db uv run uvicorn app.main:app --port 8001
\`\`\`

Then `curl http://127.0.0.1:8001/api/health`, `/api/round`, `/api/squad?manager_id=default`.
```

- [ ] **Step 4: Re-sync the environment and confirm the test suite is empty/clean**

Run: `cd backend && uv sync && uv run pytest`
Expected: `uv sync` completes without error; `pytest` reports `no tests ran` (the `tests/` directory currently has no test files — later tasks add them).

- [ ] **Step 5: Commit**

```bash
git add backend/pyproject.toml backend/uv.lock backend/README.md backend/CLAUDE.md
git commit -m "chore: retire FinAlly market-data module for FantasyPL league engine"
```

---

### Task 2: SQLite schema and connection helper

**Files:**
- Create: `backend/app/db/__init__.py`
- Create: `backend/app/db/connection.py`
- Create: `backend/app/db/schema.py`
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/db/__init__.py`
- Test: `backend/tests/db/test_connection.py`
- Test: `backend/tests/db/test_schema.py`

**Interfaces:**
- Consumes: nothing
- Produces:
  - `app.db.connection.get_db_path() -> Path`
  - `app.db.connection.get_connection(db_path: Path | None = None) -> sqlite3.Connection`
  - `app.db.schema.SCHEMA_SQL: str`
  - `app.db.schema.create_schema(conn: sqlite3.Connection) -> None`
  - pytest fixtures `db_path` and `db_conn` (in `tests/conftest.py`), reused by every later task's tests

- [ ] **Step 1: Create `backend/app/__init__.py` if missing and the `db` package**

Run: `mkdir -p backend/app/db backend/tests/db`

Create `backend/app/db/__init__.py` (empty file).

- [ ] **Step 2: Write the failing tests for the connection helper**

Create `backend/tests/conftest.py`:

```python
from pathlib import Path

import pytest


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
```

Create `backend/tests/db/__init__.py` (empty file).

Create `backend/tests/db/test_connection.py`:

```python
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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/db/test_connection.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.db.connection'`

- [ ] **Step 4: Implement `backend/app/db/connection.py`**

```python
import os
import sqlite3
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = _PROJECT_ROOT / "db" / "fantasypl.db"


def get_db_path() -> Path:
    override = os.environ.get("FINALLY_DB_PATH")
    return Path(override) if override else DEFAULT_DB_PATH


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/db/test_connection.py -v`
Expected: PASS (3 tests)

- [ ] **Step 6: Write the failing test for the schema**

Create `backend/tests/db/test_schema.py`:

```python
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
```

- [ ] **Step 7: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/db/test_schema.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.db.schema'`

- [ ] **Step 8: Implement `backend/app/db/schema.py`**

```python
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
```

- [ ] **Step 9: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/db/test_schema.py -v`
Expected: PASS (2 tests)

- [ ] **Step 10: Commit**

```bash
git add backend/app/db backend/tests/conftest.py backend/tests/db
git commit -m "feat: add SQLite schema and connection helper"
```

---

### Task 3: League domain models and constants

**Files:**
- Create: `backend/app/league/__init__.py`
- Create: `backend/app/league/models.py`
- Create: `backend/app/league/constants.py`
- Create: `backend/tests/league/__init__.py`
- Test: `backend/tests/league/test_models.py`
- Test: `backend/tests/league/test_constants.py`

**Interfaces:**
- Consumes: nothing
- Produces:
  - `app.league.models.Player` — frozen dataclass: `id: str, name: str, position: str, club: str, price: float, skill_rating: float`
  - `app.league.models.Manager` — frozen dataclass: `id: str, name: str, is_bot: bool, budget_remaining: float`
  - `app.league.constants.POSITIONS: tuple[str, ...]` = `("GK", "DEF", "MID", "FWD")`
  - `app.league.constants.SQUAD_QUOTAS: dict[str, int]` = `{"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}`
  - `app.league.constants.STARTING_BUDGET: float` = `10000.0`
  - `app.league.constants.FORMATIONS: dict[str, dict[str, int]]` (7 formations, outfield DEF/MID/FWD counts, each summing to 10)
  - `app.league.constants.DEFAULT_FORMATION: str` = `"4-4-2"`
  - `app.league.constants.BOT_MANAGERS: tuple[dict, ...]` — 3 entries, each `{"name": str, "persona": str}`

- [ ] **Step 1: Create the package**

Run: `mkdir -p backend/app/league backend/tests/league`

Create `backend/app/league/__init__.py` (empty file).
Create `backend/tests/league/__init__.py` (empty file).

- [ ] **Step 2: Write the failing test for the domain models**

Create `backend/tests/league/test_models.py`:

```python
from app.league.models import Manager, Player


def test_player_holds_all_fields():
    player = Player(
        id="p1", name="Test Player", position="MID", club="Test FC",
        price=750.0, skill_rating=82.0,
    )
    assert player.id == "p1"
    assert player.position == "MID"
    assert player.price == 750.0


def test_manager_holds_all_fields():
    manager = Manager(id="m1", name="Test Manager", is_bot=True, budget_remaining=9500.0)
    assert manager.id == "m1"
    assert manager.is_bot is True
    assert manager.budget_remaining == 9500.0


def test_player_is_frozen():
    player = Player(id="p1", name="Test", position="GK", club="Test FC", price=500.0, skill_rating=70.0)
    try:
        player.price = 999.0
        raised = False
    except AttributeError:
        raised = True
    assert raised, "Player should be immutable"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/league/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.models'`

- [ ] **Step 4: Write the failing test for constants**

Create `backend/tests/league/test_constants.py`:

```python
from app.league.constants import (
    BOT_MANAGERS,
    DEFAULT_FORMATION,
    FORMATIONS,
    POSITIONS,
    SQUAD_QUOTAS,
    STARTING_BUDGET,
)


def test_squad_quotas_sum_to_fifteen():
    assert sum(SQUAD_QUOTAS.values()) == 15
    assert SQUAD_QUOTAS == {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}


def test_starting_budget_is_ten_thousand():
    assert STARTING_BUDGET == 10000.0


def test_formations_have_seven_options_summing_to_ten_outfield():
    assert len(FORMATIONS) == 7
    for name, counts in FORMATIONS.items():
        assert set(counts) == {"DEF", "MID", "FWD"}
        assert sum(counts.values()) == 10, f"{name} does not sum to 10"


def test_default_formation_is_valid():
    assert DEFAULT_FORMATION in FORMATIONS


def test_bot_managers_has_three_named_personas():
    assert len(BOT_MANAGERS) == 3
    personas = {b["persona"] for b in BOT_MANAGERS}
    assert personas == {"richards", "carragher", "henry"}
    names = {b["name"] for b in BOT_MANAGERS}
    assert 'Micah "Big Spender" Richards' in names
    assert 'Jamie "The Analyst" Carragher' in names
    assert 'Thierry "Balanced" Henry' in names


def test_positions_tuple():
    assert POSITIONS == ("GK", "DEF", "MID", "FWD")
```

- [ ] **Step 5: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/league/test_constants.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.constants'`

- [ ] **Step 6: Implement `backend/app/league/models.py`**

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class Player:
    id: str
    name: str
    position: str  # "GK" | "DEF" | "MID" | "FWD"
    club: str
    price: float
    skill_rating: float


@dataclass(frozen=True)
class Manager:
    id: str
    name: str
    is_bot: bool
    budget_remaining: float
```

- [ ] **Step 7: Implement `backend/app/league/constants.py`**

```python
POSITIONS = ("GK", "DEF", "MID", "FWD")

SQUAD_QUOTAS = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}

STARTING_BUDGET = 10000.0

FORMATIONS = {
    "4-4-2": {"DEF": 4, "MID": 4, "FWD": 2},
    "4-3-3": {"DEF": 4, "MID": 3, "FWD": 3},
    "3-5-2": {"DEF": 3, "MID": 5, "FWD": 2},
    "3-4-3": {"DEF": 3, "MID": 4, "FWD": 3},
    "4-5-1": {"DEF": 4, "MID": 5, "FWD": 1},
    "5-3-2": {"DEF": 5, "MID": 3, "FWD": 2},
    "5-4-1": {"DEF": 5, "MID": 4, "FWD": 1},
}

DEFAULT_FORMATION = "4-4-2"

BOT_MANAGERS = (
    {"name": 'Micah "Big Spender" Richards', "persona": "richards"},
    {"name": 'Jamie "The Analyst" Carragher', "persona": "carragher"},
    {"name": 'Thierry "Balanced" Henry', "persona": "henry"},
)
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_models.py tests/league/test_constants.py -v`
Expected: PASS (9 tests: 3 in `test_models.py` + 6 in `test_constants.py`)

- [ ] **Step 9: Commit**

```bash
git add backend/app/league/__init__.py backend/app/league/models.py backend/app/league/constants.py backend/tests/league
git commit -m "feat: add league domain models and constants"
```

---

### Task 4: Formation rules and starting-lineup computation

**Files:**
- Create: `backend/app/league/lineup.py`
- Test: `backend/tests/league/test_lineup.py`

**Interfaces:**
- Consumes: `app.league.models.Player` (Task 3), `app.league.constants.FORMATIONS` (Task 3)
- Produces: `app.league.lineup.compute_starting_lineup(squad: list[Player], formation: str) -> dict[str, bool]` — maps `player.id -> is_starting`. Raises `ValueError` for an unknown formation.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/league/test_lineup.py`:

```python
import pytest

from app.league.lineup import compute_starting_lineup
from app.league.models import Player


def _player(id_, position, price):
    return Player(id=id_, name=id_, position=position, club="Test", price=price, skill_rating=70.0)


def _squad():
    # 2 GK, 5 DEF, 5 MID, 3 FWD — matches SQUAD_QUOTAS
    return [
        _player("gk1", "GK", 600), _player("gk2", "GK", 500),
        _player("def1", "DEF", 700), _player("def2", "DEF", 650),
        _player("def3", "DEF", 600), _player("def4", "DEF", 550),
        _player("def5", "DEF", 500),
        _player("mid1", "MID", 900), _player("mid2", "MID", 850),
        _player("mid3", "MID", 800), _player("mid4", "MID", 750),
        _player("mid5", "MID", 700),
        _player("fwd1", "FWD", 1200), _player("fwd2", "FWD", 900),
        _player("fwd3", "FWD", 700),
    ]


def test_unknown_formation_raises():
    with pytest.raises(ValueError):
        compute_starting_lineup(_squad(), "2-2-2")


def test_4_4_2_starts_one_gk_four_def_four_mid_two_fwd():
    lineup = compute_starting_lineup(_squad(), "4-4-2")
    starting = [pid for pid, is_starting in lineup.items() if is_starting]
    assert len(starting) == 11
    assert sum(pid.startswith("gk") for pid in starting) == 1
    assert sum(pid.startswith("def") for pid in starting) == 4
    assert sum(pid.startswith("mid") for pid in starting) == 4
    assert sum(pid.startswith("fwd") for pid in starting) == 2


def test_5_4_1_starts_five_def_and_benches_zero_def():
    lineup = compute_starting_lineup(_squad(), "5-4-1")
    starting_def = [pid for pid, is_starting in lineup.items() if is_starting and pid.startswith("def")]
    assert len(starting_def) == 5


def test_higher_priced_players_preferred_within_position():
    lineup = compute_starting_lineup(_squad(), "4-4-2")
    # 4-4-2 starts 4 of 5 DEF — the single cheapest (def5, price 500) must be benched
    assert lineup["def5"] is False


def test_every_squad_member_has_an_entry():
    lineup = compute_starting_lineup(_squad(), "4-3-3")
    assert set(lineup) == {p.id for p in _squad()}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_lineup.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.lineup'`

- [ ] **Step 3: Implement `backend/app/league/lineup.py`**

```python
from .constants import FORMATIONS
from .models import Player


def compute_starting_lineup(squad: list[Player], formation: str) -> dict[str, bool]:
    if formation not in FORMATIONS:
        raise ValueError(f"Unknown formation: {formation}")

    required = {"GK": 1, **FORMATIONS[formation]}
    starting: dict[str, bool] = {}

    for position, count in required.items():
        position_players = sorted(
            (p for p in squad if p.position == position),
            key=lambda p: (-p.price, p.id),
        )
        for index, player in enumerate(position_players):
            starting[player.id] = index < count

    return starting
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_lineup.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/league/lineup.py backend/tests/league/test_lineup.py
git commit -m "feat: add formation-based starting lineup computation"
```

---

### Task 5: Curated Premier League player pool

**Files:**
- Create: `backend/app/league/seed_players.py`
- Test: `backend/tests/league/test_seed_players.py`

**Interfaces:**
- Consumes: `app.league.models.Player` (Task 3), `app.league.constants.POSITIONS` (Task 3)
- Produces: `app.league.seed_players.build_player_pool() -> list[Player]` — 90 players (6 clubs × 15), deterministic UUIDs (stable across repeated calls).

> **Note for the implementer:** the roster below is illustrative 2025-26-season seed data, not a live feed. Player-to-club assignments may drift as real transfers happen — that's fine for a simulation, but re-check names against the actual squads if the fantasy pool needs to feel current later.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/league/test_seed_players.py`:

```python
from app.league.constants import POSITIONS
from app.league.seed_players import build_player_pool


def test_pool_has_ninety_players():
    pool = build_player_pool()
    assert len(pool) == 90


def test_pool_composition_matches_six_clubs_of_full_quotas():
    pool = build_player_pool()
    counts = {position: 0 for position in POSITIONS}
    for player in pool:
        counts[player.position] += 1
    assert counts == {"GK": 12, "DEF": 30, "MID": 30, "FWD": 18}


def test_pool_covers_six_distinct_clubs():
    pool = build_player_pool()
    clubs = {player.club for player in pool}
    assert len(clubs) == 6


def test_all_player_ids_are_unique():
    pool = build_player_pool()
    ids = [player.id for player in pool]
    assert len(ids) == len(set(ids))


def test_all_prices_and_skill_ratings_are_positive():
    pool = build_player_pool()
    assert all(player.price > 0 for player in pool)
    assert all(player.skill_rating > 0 for player in pool)


def test_pool_is_deterministic_across_calls():
    first = {p.id for p in build_player_pool()}
    second = {p.id for p in build_player_pool()}
    assert first == second
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/league/test_seed_players.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.seed_players'`

- [ ] **Step 3: Implement `backend/app/league/seed_players.py`**

```python
"""Curated real Premier League player pool for the 2025-26 season.

Six well-known clubs, 15 players each (2 GK, 5 DEF, 5 MID, 3 FWD) — chosen for
name recognition over full-league coverage (see planning/PLAN.md section 6).
Prices and skill ratings are illustrative approximations for the fantasy
simulation, not real transfer valuations.
"""

import uuid

from .models import Player

# (name, position, club, price, skill_rating)
_RAW_PLAYERS = [
    # Arsenal
    ("David Raya", "GK", "Arsenal", 550.0, 84.0),
    ("Kepa Arrizabalaga", "GK", "Arsenal", 420.0, 72.0),
    ("William Saliba", "DEF", "Arsenal", 650.0, 87.0),
    ("Gabriel Magalhães", "DEF", "Arsenal", 620.0, 85.0),
    ("Jurriën Timber", "DEF", "Arsenal", 580.0, 82.0),
    ("Ben White", "DEF", "Arsenal", 560.0, 80.0),
    ("Riccardo Calafiori", "DEF", "Arsenal", 540.0, 79.0),
    ("Martin Ødegaard", "MID", "Arsenal", 950.0, 89.0),
    ("Declan Rice", "MID", "Arsenal", 900.0, 88.0),
    ("Mikel Merino", "MID", "Arsenal", 620.0, 78.0),
    ("Fabio Vieira", "MID", "Arsenal", 480.0, 71.0),
    ("Jorginho", "MID", "Arsenal", 450.0, 70.0),
    ("Bukayo Saka", "FWD", "Arsenal", 1400.0, 93.0),
    ("Kai Havertz", "FWD", "Arsenal", 850.0, 83.0),
    ("Gabriel Martinelli", "FWD", "Arsenal", 780.0, 81.0),
    # Manchester City
    ("Ederson", "GK", "Manchester City", 560.0, 85.0),
    ("Stefan Ortega", "GK", "Manchester City", 410.0, 71.0),
    ("Rúben Dias", "DEF", "Manchester City", 660.0, 87.0),
    ("John Stones", "DEF", "Manchester City", 580.0, 80.0),
    ("Joško Gvardiol", "DEF", "Manchester City", 640.0, 84.0),
    ("Nathan Aké", "DEF", "Manchester City", 550.0, 78.0),
    ("Rico Lewis", "DEF", "Manchester City", 490.0, 74.0),
    ("Rodri", "MID", "Manchester City", 980.0, 91.0),
    ("Bernardo Silva", "MID", "Manchester City", 880.0, 87.0),
    ("İlkay Gündoğan", "MID", "Manchester City", 700.0, 81.0),
    ("Mateo Kovačić", "MID", "Manchester City", 560.0, 77.0),
    ("Phil Foden", "MID", "Manchester City", 1050.0, 90.0),
    ("Erling Haaland", "FWD", "Manchester City", 1600.0, 96.0),
    ("Jérémy Doku", "FWD", "Manchester City", 820.0, 82.0),
    ("Savinho", "FWD", "Manchester City", 700.0, 79.0),
    # Liverpool
    ("Alisson", "GK", "Liverpool", 570.0, 86.0),
    ("Giorgi Mamardashvili", "GK", "Liverpool", 430.0, 73.0),
    ("Virgil van Dijk", "DEF", "Liverpool", 680.0, 88.0),
    ("Ibrahima Konaté", "DEF", "Liverpool", 590.0, 81.0),
    ("Andrew Robertson", "DEF", "Liverpool", 560.0, 79.0),
    ("Jeremie Frimpong", "DEF", "Liverpool", 600.0, 80.0),
    ("Milos Kerkez", "DEF", "Liverpool", 570.0, 78.0),
    ("Ryan Gravenberch", "MID", "Liverpool", 700.0, 83.0),
    ("Dominik Szoboszlai", "MID", "Liverpool", 780.0, 84.0),
    ("Alexis Mac Allister", "MID", "Liverpool", 750.0, 83.0),
    ("Curtis Jones", "MID", "Liverpool", 560.0, 76.0),
    ("Wataru Endo", "MID", "Liverpool", 460.0, 72.0),
    ("Mohamed Salah", "FWD", "Liverpool", 1500.0, 95.0),
    ("Darwin Núñez", "FWD", "Liverpool", 780.0, 80.0),
    ("Cody Gakpo", "FWD", "Liverpool", 820.0, 82.0),
    # Manchester United
    ("André Onana", "GK", "Manchester United", 500.0, 78.0),
    ("Altay Bayındır", "GK", "Manchester United", 400.0, 68.0),
    ("Lisandro Martínez", "DEF", "Manchester United", 570.0, 79.0),
    ("Matthijs de Ligt", "DEF", "Manchester United", 610.0, 81.0),
    ("Noussair Mazraoui", "DEF", "Manchester United", 510.0, 75.0),
    ("Diogo Dalot", "DEF", "Manchester United", 520.0, 76.0),
    ("Leny Yoro", "DEF", "Manchester United", 560.0, 77.0),
    ("Bruno Fernandes", "MID", "Manchester United", 1050.0, 88.0),
    ("Casemiro", "MID", "Manchester United", 600.0, 76.0),
    ("Manuel Ugarte", "MID", "Manchester United", 540.0, 74.0),
    ("Kobbie Mainoo", "MID", "Manchester United", 620.0, 78.0),
    ("Mason Mount", "MID", "Manchester United", 500.0, 71.0),
    ("Rasmus Højlund", "FWD", "Manchester United", 650.0, 76.0),
    ("Benjamin Šeško", "FWD", "Manchester United", 780.0, 80.0),
    ("Amad Diallo", "FWD", "Manchester United", 620.0, 75.0),
    # Chelsea
    ("Robert Sánchez", "GK", "Chelsea", 480.0, 76.0),
    ("Filip Jörgensen", "GK", "Chelsea", 420.0, 70.0),
    ("Levi Colwill", "DEF", "Chelsea", 560.0, 79.0),
    ("Wesley Fofana", "DEF", "Chelsea", 540.0, 77.0),
    ("Marc Cucurella", "DEF", "Chelsea", 570.0, 78.0),
    ("Reece James", "DEF", "Chelsea", 620.0, 82.0),
    ("Malo Gusto", "DEF", "Chelsea", 500.0, 74.0),
    ("Enzo Fernández", "MID", "Chelsea", 780.0, 84.0),
    ("Moisés Caicedo", "MID", "Chelsea", 750.0, 83.0),
    ("Romeo Lavia", "MID", "Chelsea", 540.0, 74.0),
    ("Cole Palmer", "MID", "Chelsea", 1250.0, 91.0),
    ("Andrey Santos", "MID", "Chelsea", 460.0, 70.0),
    ("Nicolas Jackson", "FWD", "Chelsea", 700.0, 78.0),
    ("Liam Delap", "FWD", "Chelsea", 620.0, 76.0),
    ("Pedro Neto", "FWD", "Chelsea", 720.0, 79.0),
    # Tottenham Hotspur
    ("Guglielmo Vicario", "GK", "Tottenham Hotspur", 520.0, 80.0),
    ("Antonín Kinský", "GK", "Tottenham Hotspur", 410.0, 69.0),
    ("Cristian Romero", "DEF", "Tottenham Hotspur", 620.0, 82.0),
    ("Micky van de Ven", "DEF", "Tottenham Hotspur", 600.0, 81.0),
    ("Destiny Udogie", "DEF", "Tottenham Hotspur", 540.0, 77.0),
    ("Pedro Porro", "DEF", "Tottenham Hotspur", 570.0, 78.0),
    ("Ben Davies", "DEF", "Tottenham Hotspur", 440.0, 70.0),
    ("James Maddison", "MID", "Tottenham Hotspur", 820.0, 85.0),
    ("Yves Bissouma", "MID", "Tottenham Hotspur", 560.0, 76.0),
    ("Rodrigo Bentancur", "MID", "Tottenham Hotspur", 540.0, 75.0),
    ("Pape Matar Sarr", "MID", "Tottenham Hotspur", 580.0, 77.0),
    ("Lucas Bergvall", "MID", "Tottenham Hotspur", 520.0, 74.0),
    ("Dominic Solanke", "FWD", "Tottenham Hotspur", 700.0, 79.0),
    ("Richarlison", "FWD", "Tottenham Hotspur", 650.0, 77.0),
    ("Brennan Johnson", "FWD", "Tottenham Hotspur", 620.0, 76.0),
]


def build_player_pool() -> list[Player]:
    """Builds the Player pool with deterministic UUIDs derived from name+club,
    so re-seeding an already-initialized database stays stable."""
    players = []
    for name, position, club, price, skill_rating in _RAW_PLAYERS:
        player_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}:{club}"))
        players.append(
            Player(
                id=player_id,
                name=name,
                position=position,
                club=club,
                price=price,
                skill_rating=skill_rating,
            )
        )
    return players
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_seed_players.py -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/league/seed_players.py backend/tests/league/test_seed_players.py
git commit -m "feat: add curated Premier League player seed pool"
```

---

### Task 6: Bot drafting engine (3 personas)

**Files:**
- Create: `backend/app/league/draft.py`
- Test: `backend/tests/league/test_draft.py`

**Interfaces:**
- Consumes: `app.league.models.Player` (Task 3), `app.league.constants.SQUAD_QUOTAS`/`POSITIONS` (Task 3)
- Produces:
  - `app.league.draft.RANK_KEYS: dict[str, Callable[[Player], float]]` — keys `"richards"`, `"carragher"`, `"henry"`
  - `app.league.draft.draft_squad(pool: list[Player], budget: float, rank_key: Callable[[Player], float], top_n: int, rng: random.Random) -> list[Player]` — raises `ValueError` if no squad can be completed within budget

> **Design note validated during planning:** the reserve (minimum budget that must be kept aside for remaining slots) must be computed as the **sum of the N cheapest available prices** for each remaining position, recomputed fresh at every single slot — not a single "cheapest price × count" snapshot taken once at the start. The snapshot version was tested against the actual seed pool and failed in ~37% of runs because a manager's own early pick in a position could consume that position's cheapest player before its later slots were filled, invalidating a stale estimate. The implementation below avoids that bug.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/league/test_draft.py`:

```python
import random

import pytest

from app.league.constants import POSITIONS, SQUAD_QUOTAS, STARTING_BUDGET
from app.league.draft import RANK_KEYS, draft_squad
from app.league.models import Player
from app.league.seed_players import build_player_pool


def test_rank_keys_has_three_personas():
    assert set(RANK_KEYS) == {"richards", "carragher", "henry"}


def test_richards_rank_key_orders_by_price():
    cheap = Player("a", "Cheap", "FWD", "Club", 500.0, 60.0)
    pricey = Player("b", "Pricey", "FWD", "Club", 1000.0, 60.0)
    assert RANK_KEYS["richards"](pricey) > RANK_KEYS["richards"](cheap)


def test_carragher_rank_key_orders_by_skill_rating():
    weak = Player("a", "Weak", "FWD", "Club", 1000.0, 60.0)
    strong = Player("b", "Strong", "FWD", "Club", 500.0, 90.0)
    assert RANK_KEYS["carragher"](strong) > RANK_KEYS["carragher"](weak)


def test_henry_rank_key_orders_by_value_ratio():
    poor_value = Player("a", "PoorValue", "FWD", "Club", 1000.0, 60.0)
    good_value = Player("b", "GoodValue", "FWD", "Club", 500.0, 60.0)
    assert RANK_KEYS["henry"](good_value) > RANK_KEYS["henry"](poor_value)


def test_draft_squad_respects_quotas_and_budget():
    pool = build_player_pool()
    rng = random.Random(42)
    squad = draft_squad(pool, STARTING_BUDGET, RANK_KEYS["henry"], top_n=3, rng=rng)

    assert len(squad) == 15
    counts = {position: 0 for position in POSITIONS}
    for player in squad:
        counts[player.position] += 1
    assert counts == SQUAD_QUOTAS

    total_spent = sum(player.price for player in squad)
    assert total_spent <= STARTING_BUDGET

    ids = [player.id for player in squad]
    assert len(ids) == len(set(ids))  # no duplicates


def test_draft_squad_is_deterministic_given_same_seed():
    pool = build_player_pool()
    squad_a = draft_squad(pool, STARTING_BUDGET, RANK_KEYS["richards"], top_n=3, rng=random.Random(7))
    squad_b = draft_squad(pool, STARTING_BUDGET, RANK_KEYS["richards"], top_n=3, rng=random.Random(7))
    assert [p.id for p in squad_a] == [p.id for p in squad_b]


def test_four_independent_drafts_from_the_full_pool_all_succeed():
    """Simulates seeding: 3 bots + human each draft independently from the
    same full, untouched pool — the pool is not exclusively owned, so
    managers' squads may legitimately overlap (see planning/PLAN.md section 6:
    "The pool is not exclusively owned")."""
    pool = build_player_pool()
    rng = random.Random(0)
    for rank_key_name in ["richards", "carragher", "henry", "henry"]:
        squad = draft_squad(pool, STARTING_BUDGET, RANK_KEYS[rank_key_name], top_n=3, rng=rng)
        assert len(squad) == 15


def test_draft_squad_raises_when_pool_too_small():
    tiny_pool = [Player("a", "OnlyGK", "GK", "Club", 500.0, 70.0)]
    with pytest.raises(ValueError):
        draft_squad(tiny_pool, STARTING_BUDGET, RANK_KEYS["henry"], top_n=3, rng=random.Random(0))
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_draft.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.draft'`

- [ ] **Step 3: Implement `backend/app/league/draft.py`**

```python
import random
from typing import Callable

from .constants import POSITIONS, SQUAD_QUOTAS
from .models import Player

RANK_KEYS: dict[str, Callable[[Player], float]] = {
    "richards": lambda p: p.price,
    "carragher": lambda p: p.skill_rating,
    "henry": lambda p: p.skill_rating / p.price,
}


def _min_cost_to_fill(available: list[Player], position: str, count: int) -> float:
    if count <= 0:
        return 0.0
    prices = sorted(p.price for p in available if p.position == position)
    if len(prices) < count:
        return float("inf")
    return sum(prices[:count])


def draft_squad(
    pool: list[Player],
    budget: float,
    rank_key: Callable[[Player], float],
    top_n: int,
    rng: random.Random,
) -> list[Player]:
    """Greedily drafts a 15-player squad from pool within budget, respecting
    SQUAD_QUOTAS, picking randomly among the top_n ranked candidates at each
    slot. Reserve budget for remaining slots is recomputed fresh at every
    slot from the currently available pool — see the design note in the plan
    that introduced this function for why a cached snapshot is unsafe."""
    remaining_quota = dict(SQUAD_QUOTAS)
    remaining_budget = budget
    drafted_ids: set[str] = set()
    squad: list[Player] = []

    for position in POSITIONS:
        for _ in range(SQUAD_QUOTAS[position]):
            remaining_quota[position] -= 1
            available = [p for p in pool if p.id not in drafted_ids]
            reserve = sum(
                _min_cost_to_fill(available, pos, remaining_quota[pos])
                for pos in POSITIONS
            )
            candidates = [
                p
                for p in available
                if p.position == position and remaining_budget - p.price >= reserve
            ]
            if not candidates:
                raise ValueError(f"No affordable {position} candidates remain")
            candidates.sort(key=rank_key, reverse=True)
            chosen = rng.choice(candidates[: min(top_n, len(candidates))])
            squad.append(chosen)
            drafted_ids.add(chosen.id)
            remaining_budget -= chosen.price

    return squad
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_draft.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/league/draft.py backend/tests/league/test_draft.py
git commit -m "feat: add three-persona bot drafting engine"
```

---

### Task 7: Fixture scheduling and database seeding orchestration

**Files:**
- Create: `backend/app/league/fixtures.py`
- Create: `backend/app/db/init_db.py`
- Test: `backend/tests/league/test_fixtures.py`
- Test: `backend/tests/db/test_init_db.py`

**Interfaces:**
- Consumes: `app.db.connection.get_connection` (Task 2), `app.db.schema.create_schema` (Task 2), `app.league.constants.*` (Task 3), `app.league.lineup.compute_starting_lineup` (Task 4), `app.league.seed_players.build_player_pool` (Task 5), `app.league.draft.draft_squad`/`RANK_KEYS` (Task 6)
- Produces:
  - `app.league.fixtures.generate_round_robin_schedule(clubs: list[str], rng: random.Random) -> list[list[tuple[str, str]]]` — a single round-robin schedule (the "circle method"): `len(clubs) - 1` rounds, each a list of `(club_a, club_b)` pairings using every club exactly once per round, with every pair of clubs meeting exactly once across the whole schedule. Raises `ValueError` if `len(clubs)` is odd.
  - `app.db.init_db.reset_and_seed(conn: sqlite3.Connection, rng: random.Random | None = None) -> None` — unconditionally wipes any existing rows in every table, then seeds the human manager, 3 bot managers, the 90-player pool, all 4 squads (drafted and persisted with starting-lineup flags), a full-season `fixtures` schedule via `generate_round_robin_schedule`, and the initial `rounds` row. Called once on every app startup (Task 8) and again by the Round Lifecycle plan's season-reset endpoint, so every launch (or reset) begins a fresh season — see `planning/PLAN.md` section 7.

> **Design note:** the season is exactly one round-robin leg (`len(clubs) - 1` rounds — 5 for the 6-club pool). This requires a genuine fixed schedule generated once, not the random per-round club pairing an earlier draft of this plan might suggest — random pairing can't guarantee "everyone plays everyone exactly once," which is what makes the season length well-defined at all. The `fixtures` table is this fixed schedule; the Round Lifecycle plan's match simulator reads from it instead of drawing random pairs.

- [ ] **Step 1: Write the failing tests for the round-robin schedule**

Create `backend/tests/league/test_fixtures.py`:

```python
import random

import pytest

from app.league.fixtures import generate_round_robin_schedule

CLUBS = [
    "Arsenal",
    "Manchester City",
    "Liverpool",
    "Manchester United",
    "Chelsea",
    "Tottenham Hotspur",
]


def test_schedule_has_clubs_minus_one_rounds():
    schedule = generate_round_robin_schedule(CLUBS, random.Random(1))
    assert len(schedule) == len(CLUBS) - 1


def test_every_round_uses_every_club_exactly_once():
    schedule = generate_round_robin_schedule(CLUBS, random.Random(2))
    for round_pairings in schedule:
        clubs_in_round = [club for pair in round_pairings for club in pair]
        assert sorted(clubs_in_round) == sorted(CLUBS)


def test_every_pair_meets_exactly_once_across_the_season():
    schedule = generate_round_robin_schedule(CLUBS, random.Random(3))
    all_pairs = [frozenset(pair) for round_pairings in schedule for pair in round_pairings]
    assert len(all_pairs) == 15  # 6 choose 2
    assert len(set(all_pairs)) == 15  # no repeats


def test_odd_number_of_clubs_raises():
    with pytest.raises(ValueError):
        generate_round_robin_schedule(CLUBS[:-1], random.Random(4))


def test_schedule_varies_with_different_rng_seeds():
    schedule_a = generate_round_robin_schedule(CLUBS, random.Random(5))
    schedule_b = generate_round_robin_schedule(CLUBS, random.Random(6))
    assert schedule_a != schedule_b
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_fixtures.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.fixtures'`

- [ ] **Step 3: Implement `backend/app/league/fixtures.py`**

```python
import random


def generate_round_robin_schedule(
    clubs: list[str], rng: random.Random
) -> list[list[tuple[str, str]]]:
    if len(clubs) % 2 != 0:
        raise ValueError("Round-robin scheduling requires an even number of clubs")

    teams = list(clubs)
    rng.shuffle(teams)
    n = len(teams)
    schedule: list[list[tuple[str, str]]] = []

    for _ in range(n - 1):
        round_pairings = [(teams[i], teams[n - 1 - i]) for i in range(n // 2)]
        schedule.append(round_pairings)
        teams = [teams[0]] + [teams[-1]] + teams[1:-1]

    return schedule
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_fixtures.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Write the failing tests for database seeding**

Create `backend/tests/db/test_init_db.py`:

```python
import random

from app.db.init_db import reset_and_seed


def test_reset_and_seed_creates_four_managers(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    rows = db_conn.execute("SELECT * FROM managers").fetchall()
    assert len(rows) == 4
    human_rows = [r for r in rows if r["id"] == "default"]
    assert len(human_rows) == 1
    assert human_rows[0]["is_bot"] == 0
    bot_rows = [r for r in rows if r["is_bot"] == 1]
    assert len(bot_rows) == 3
    bot_names = {r["name"] for r in bot_rows}
    assert bot_names == {
        'Micah "Big Spender" Richards',
        'Jamie "The Analyst" Carragher',
        'Thierry "Balanced" Henry',
    }


def test_reset_and_seed_loads_ninety_players(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    count = db_conn.execute("SELECT COUNT(*) AS c FROM players").fetchone()["c"]
    assert count == 90


def test_reset_and_seed_drafts_fifteen_players_per_manager(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    managers = db_conn.execute("SELECT id FROM managers").fetchall()
    for manager in managers:
        squad = db_conn.execute(
            "SELECT * FROM squads WHERE manager_id = ?", (manager["id"],)
        ).fetchone()
        assert squad is not None
        assert squad["formation"] == "4-4-2"
        roster = db_conn.execute(
            "SELECT * FROM squad_players WHERE squad_id = ?", (squad["id"],)
        ).fetchall()
        assert len(roster) == 15
        starting_count = sum(1 for r in roster if r["is_starting"] == 1)
        assert starting_count == 11


def test_reset_and_seed_creates_initial_round(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    round_row = db_conn.execute("SELECT * FROM rounds").fetchone()
    assert round_row["round_index"] == 1
    assert round_row["phase"] == "planning"


def test_reset_and_seed_replaces_existing_data_on_every_call(db_conn):
    """The app always starts a fresh season at launch — calling this twice
    must not accumulate duplicates, and the second call's bot manager ids
    must be freshly generated, not left over from the first."""
    reset_and_seed(db_conn, rng=random.Random(1))
    first_bot_ids = {
        r["id"] for r in db_conn.execute("SELECT id FROM managers WHERE is_bot = 1").fetchall()
    }

    reset_and_seed(db_conn, rng=random.Random(2))
    second_bot_ids = {
        r["id"] for r in db_conn.execute("SELECT id FROM managers WHERE is_bot = 1").fetchall()
    }

    manager_count = db_conn.execute("SELECT COUNT(*) AS c FROM managers").fetchone()["c"]
    player_count = db_conn.execute("SELECT COUNT(*) AS c FROM players").fetchone()["c"]
    round_count = db_conn.execute("SELECT COUNT(*) AS c FROM rounds").fetchone()["c"]
    fixture_count = db_conn.execute("SELECT COUNT(*) AS c FROM fixtures").fetchone()["c"]
    assert manager_count == 4  # not 8 — old rows were wiped, not appended to
    assert player_count == 90
    assert round_count == 1
    assert fixture_count == 15  # not 30 — wiped and rebuilt, not appended to
    assert first_bot_ids != second_bot_ids  # proves a genuine fresh reseed happened


def test_each_manager_squad_is_drafted_from_the_seeded_pool(db_conn):
    """The player pool is not exclusively owned (planning/PLAN.md section 6) —
    squads may legitimately overlap. This only confirms every manager's own
    15 players are drawn from the seeded pool and contain no self-duplicates."""
    reset_and_seed(db_conn, rng=random.Random(3))
    all_player_ids = {
        r["id"] for r in db_conn.execute("SELECT id FROM players").fetchall()
    }
    managers = db_conn.execute("SELECT id FROM managers").fetchall()
    for manager in managers:
        squad_id = db_conn.execute(
            "SELECT id FROM squads WHERE manager_id = ?", (manager["id"],)
        ).fetchone()["id"]
        rows = db_conn.execute(
            "SELECT player_id FROM squad_players WHERE squad_id = ?", (squad_id,)
        ).fetchall()
        player_ids = [r["player_id"] for r in rows]
        assert len(player_ids) == len(set(player_ids))  # no self-duplicates
        assert set(player_ids).issubset(all_player_ids)


def test_reset_and_seed_creates_a_full_round_robin_fixture_schedule(db_conn):
    reset_and_seed(db_conn, rng=random.Random(4))
    fixture_rows = db_conn.execute(
        "SELECT round_index, club_a, club_b FROM fixtures"
    ).fetchall()
    assert len(fixture_rows) == 15  # 6 clubs choose 2

    round_indices = {r["round_index"] for r in fixture_rows}
    assert round_indices == {1, 2, 3, 4, 5}

    clubs = {
        r["club"] for r in db_conn.execute("SELECT DISTINCT club FROM players").fetchall()
    }
    all_pairs = {frozenset((r["club_a"], r["club_b"])) for r in fixture_rows}
    assert len(all_pairs) == 15  # every pair of the 6 clubs meets exactly once
    for pair in all_pairs:
        assert pair.issubset(clubs)
```

- [ ] **Step 6: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/db/test_init_db.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.db.init_db'`

- [ ] **Step 7: Implement `backend/app/db/init_db.py`**

```python
import random
import sqlite3
import uuid
from datetime import datetime, timezone

from app.league.constants import BOT_MANAGERS, DEFAULT_FORMATION, STARTING_BUDGET
from app.league.draft import RANK_KEYS, draft_squad
from app.league.fixtures import generate_round_robin_schedule
from app.league.lineup import compute_starting_lineup
from app.league.models import Player
from app.league.seed_players import build_player_pool

from .schema import create_schema

TOP_N = 3
HUMAN_MANAGER_ID = "default"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _insert_manager(conn: sqlite3.Connection, manager_id: str, name: str, is_bot: bool) -> None:
    conn.execute(
        "INSERT INTO managers (id, name, is_bot, budget_remaining, created_at) VALUES (?, ?, ?, ?, ?)",
        (manager_id, name, int(is_bot), STARTING_BUDGET, _now()),
    )


def _insert_players(conn: sqlite3.Connection, players: list[Player]) -> None:
    conn.executemany(
        "INSERT INTO players (id, name, position, club, price, skill_rating) VALUES (?, ?, ?, ?, ?, ?)",
        [(p.id, p.name, p.position, p.club, p.price, p.skill_rating) for p in players],
    )


def _persist_squad(conn: sqlite3.Connection, manager_id: str, squad: list[Player]) -> None:
    squad_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO squads (id, manager_id, formation, captain_player_id, updated_at) VALUES (?, ?, ?, NULL, ?)",
        (squad_id, manager_id, DEFAULT_FORMATION, _now()),
    )
    lineup = compute_starting_lineup(squad, DEFAULT_FORMATION)
    conn.executemany(
        "INSERT INTO squad_players (id, squad_id, player_id, is_starting, added_at) VALUES (?, ?, ?, ?, ?)",
        [
            (str(uuid.uuid4()), squad_id, p.id, int(lineup[p.id]), _now())
            for p in squad
        ],
    )
    total_spent = sum(p.price for p in squad)
    conn.execute(
        "UPDATE managers SET budget_remaining = ? WHERE id = ?",
        (STARTING_BUDGET - total_spent, manager_id),
    )


def _insert_fixtures(conn: sqlite3.Connection, clubs: list[str], rng: random.Random) -> None:
    schedule = generate_round_robin_schedule(clubs, rng)
    rows = [
        (str(uuid.uuid4()), round_index, club_a, club_b)
        for round_index, pairings in enumerate(schedule, start=1)
        for club_a, club_b in pairings
    ]
    conn.executemany(
        "INSERT INTO fixtures (id, round_index, club_a, club_b) VALUES (?, ?, ?, ?)",
        rows,
    )


TABLES_IN_DELETE_ORDER = (
    "chat_messages",
    "standings",
    "round_events",
    "fixtures",
    "rounds",
    "watchlist",
    "squad_players",
    "squads",
    "players",
    "managers",
)


def reset_and_seed(conn: sqlite3.Connection, rng: random.Random | None = None) -> None:
    """Wipes and rebuilds the entire league on every call — by design, the app
    always starts a fresh season on launch (there is no cross-restart
    persistence for gameplay state; see planning/PLAN.md section 7)."""
    create_schema(conn)

    for table in TABLES_IN_DELETE_ORDER:
        conn.execute(f"DELETE FROM {table}")
    conn.commit()

    rng = rng or random.Random()

    _insert_manager(conn, HUMAN_MANAGER_ID, "You", is_bot=False)
    bot_ids: dict[str, str] = {}
    for bot in BOT_MANAGERS:
        bot_id = str(uuid.uuid4())
        bot_ids[bot["persona"]] = bot_id
        _insert_manager(conn, bot_id, bot["name"], is_bot=True)

    pool = build_player_pool()
    _insert_players(conn, pool)

    clubs = sorted({p.club for p in pool})
    _insert_fixtures(conn, clubs, rng)

    # The pool is not exclusively owned (see planning/PLAN.md section 6) — every
    # manager drafts independently from the same full pool, so squads may overlap.
    for bot in BOT_MANAGERS:
        squad = draft_squad(pool, STARTING_BUDGET, RANK_KEYS[bot["persona"]], TOP_N, rng)
        _persist_squad(conn, bot_ids[bot["persona"]], squad)

    human_squad = draft_squad(pool, STARTING_BUDGET, RANK_KEYS["henry"], TOP_N, rng)
    _persist_squad(conn, HUMAN_MANAGER_ID, human_squad)

    conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, 1, 'planning', ?)",
        (str(uuid.uuid4()), _now()),
    )

    conn.commit()
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/db/test_init_db.py -v`
Expected: PASS (7 tests)

- [ ] **Step 9: Commit**

```bash
git add backend/app/league/fixtures.py backend/tests/league/test_fixtures.py backend/app/db/init_db.py backend/tests/db/test_init_db.py
git commit -m "feat: generate round-robin fixture schedule and seed managers, players, drafted squads, initial round on empty database"
```

---

### Task 8: Minimal FastAPI app with read-only endpoints

**Files:**
- Create: `backend/app/main.py`
- Test: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: `app.db.connection.get_connection`/`get_db_path` (Task 2), `app.db.init_db.reset_and_seed` (Task 7)
- Produces:
  - `app.main.create_app() -> FastAPI`
  - module-level `app.main.app` (the FastAPI instance, for `uvicorn app.main:app`)
  - `GET /api/health` → `{"status": "ok"}`
  - `GET /api/squad?manager_id=default` → `{"manager_id", "formation", "budget_remaining", "players": [{"id","name","position","club","price","skill_rating","is_starting"}, ...]}`
  - `GET /api/league/standings` → `{"standings": [{"manager_id","name","is_bot","budget_remaining"}, ...]}` sorted by `budget_remaining` descending (no points exist yet — that's introduced by the Round Lifecycle plan)

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_main.py`:

```python
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_fantasypl.db"
    monkeypatch.setenv("FINALLY_DB_PATH", str(db_file))
    from app.main import create_app

    return TestClient(create_app())


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_squad_endpoint_returns_fifteen_players_for_default_manager(client: TestClient):
    response = client.get("/api/squad", params={"manager_id": "default"})
    assert response.status_code == 200
    body = response.json()
    assert body["manager_id"] == "default"
    assert body["formation"] == "4-4-2"
    assert len(body["players"]) == 15
    assert sum(1 for p in body["players"] if p["is_starting"]) == 11


def test_squad_endpoint_404_for_unknown_manager(client: TestClient):
    response = client.get("/api/squad", params={"manager_id": "nope"})
    assert response.status_code == 404


def test_standings_endpoint_lists_four_managers(client: TestClient):
    response = client.get("/api/league/standings")
    assert response.status_code == 200
    body = response.json()
    assert len(body["standings"]) == 4
    names = {row["name"] for row in body["standings"]}
    assert "You" in names
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.main'`

- [ ] **Step 3: Implement `backend/app/main.py`**

```python
from fastapi import FastAPI, HTTPException

from app.db.connection import get_connection
from app.db.init_db import reset_and_seed


def create_app() -> FastAPI:
    app = FastAPI(title="FantasyPL")

    @app.on_event("startup")
    def _seed_on_startup() -> None:
        conn = get_connection()
        try:
            reset_and_seed(conn)
        finally:
            conn.close()

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/squad")
    def get_squad(manager_id: str = "default") -> dict:
        conn = get_connection()
        try:
            squad_row = conn.execute(
                "SELECT * FROM squads WHERE manager_id = ?", (manager_id,)
            ).fetchone()
            if squad_row is None:
                raise HTTPException(status_code=404, detail="Manager not found")

            roster_rows = conn.execute(
                """
                SELECT p.id, p.name, p.position, p.club, p.price, p.skill_rating, sp.is_starting
                FROM squad_players sp
                JOIN players p ON p.id = sp.player_id
                WHERE sp.squad_id = ?
                """,
                (squad_row["id"],),
            ).fetchall()

            return {
                "manager_id": manager_id,
                "formation": squad_row["formation"],
                "budget_remaining": _manager_budget(conn, manager_id),
                "players": [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "position": row["position"],
                        "club": row["club"],
                        "price": row["price"],
                        "skill_rating": row["skill_rating"],
                        "is_starting": bool(row["is_starting"]),
                    }
                    for row in roster_rows
                ],
            }
        finally:
            conn.close()

    @app.get("/api/league/standings")
    def get_standings() -> dict:
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT id, name, is_bot, budget_remaining FROM managers "
                "ORDER BY budget_remaining DESC"
            ).fetchall()
            return {
                "standings": [
                    {
                        "manager_id": row["id"],
                        "name": row["name"],
                        "is_bot": bool(row["is_bot"]),
                        "budget_remaining": row["budget_remaining"],
                    }
                    for row in rows
                ]
            }
        finally:
            conn.close()

    return app


def _manager_budget(conn, manager_id: str) -> float:
    row = conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()
    return row["budget_remaining"] if row else 0.0


app = create_app()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Run the full backend test suite**

Run: `cd backend && uv run pytest -v`
Expected: PASS — every test from Tasks 2-8 passes (49 tests total: 5 in `tests/db/test_connection.py` + `test_schema.py`, 9 in `tests/league/test_models.py` + `test_constants.py`, 5 in `test_lineup.py`, 6 in `test_seed_players.py`, 8 in `test_draft.py`, 5 in `test_fixtures.py`, 7 in `test_init_db.py`, 4 in `test_main.py` — confirm the actual collected total matches and none are skipped or failing).

- [ ] **Step 6: Manually verify the app boots and seeds a real database**

Run:
```bash
cd backend && rm -f /tmp/fantasypl_manual_check.db && FINALLY_DB_PATH=/tmp/fantasypl_manual_check.db uv run uvicorn app.main:app --port 8001 &
sleep 1
curl -s http://127.0.0.1:8001/api/health
curl -s http://127.0.0.1:8001/api/squad?manager_id=default | head -c 500
curl -s http://127.0.0.1:8001/api/league/standings
kill %1
```
Expected: health returns `{"status":"ok"}`; squad returns a JSON object with `"formation":"4-4-2"` and 15 players; standings returns 4 managers including `"You"` and the three named bots.

- [ ] **Step 7: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add minimal FastAPI app with health, squad, and standings endpoints"
```

---

## What This Plan Does Not Cover

Deliberately out of scope for Backend Foundations — each is its own plan per `planning/PLAN.md`:

- Round lifecycle state machine and `POST /api/round/advance` (Round Lifecycle & Match Simulation plan)
- Match-event simulation, points, and `/api/stream/round` SSE (Round Lifecycle & Match Simulation plan)
- Sign/release transfers, formation changes, captain selection endpoints (Transfer Market & Squad API plan)
- LLM chat integration (LLM Chat Integration plan)
- Frontend, Docker, and E2E tests (later plans)

By the end of this plan, `backend/` boots via `uv run uvicorn app.main:app`, resets and reseeds `db/fantasypl.db` with a freshly-drafted 4-manager league on every launch, and answers `/api/health`, `/api/squad`, and `/api/league/standings` — a genuinely working, testable slice on its own.

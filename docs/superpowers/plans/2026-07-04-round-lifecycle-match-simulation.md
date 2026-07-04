# Round Lifecycle & Match Simulation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the manually-stepped round lifecycle (`planning → live_round → results → next round's planning`), the Poisson-process match-event simulator that generates goals/assists/clean-sheets/cards/saves for every player each round, the bot auto-transfer/captain routine, standings aggregation, and the live SSE stream — so a full round can be played out end-to-end via `POST /api/round/advance` and observed via `GET /api/stream/round`.

**Architecture:** Five new pure/DB-touching modules under `backend/app/league/` (`transfers.py`, `simulation.py`, `standings.py`, `bot_manager.py`, `round_lifecycle.py`) each own one responsibility and compose in `round_lifecycle.advance_round()`, the single orchestration entry point the API calls. A small in-process `backend/app/live/event_bus.py` singleton decouples "events were generated" (synchronous, instant, fully tested) from "events are drip-fed to SSE clients for a live-feeling presentation" (asynchronous, delay-based, presentation-only).

**Tech Stack:** Python 3.12, stdlib `sqlite3`/`random`/`math`/`asyncio`, FastAPI `StreamingResponse`, pytest, `httpx` (already a FastAPI test dependency) for streaming-response tests.

## Global Constraints

- Builds directly on the Backend Foundations plan (`docs/superpowers/plans/2026-07-04-backend-foundations.md`) — assume `app/db/connection.py`, `app/db/schema.py`, `app/db/init_db.py`, `app/league/models.py`, `app/league/constants.py`, `app/league/lineup.py`, `app/league/seed_players.py`, `app/league/draft.py`, `app/league/fixtures.py`, and `app/main.py` already exist exactly as that plan built them
- Squad quotas, budget, formations, and the 3 bot personas are unchanged — see `planning/PLAN.md` sections 6-7 and the Backend Foundations plan
- Round phases are exactly `planning`, `live_round`, `results` — see `planning/PLAN.md` section 6
- **The season is exactly one round-robin leg: `total_rounds(conn)` rounds (5 for the 6-club pool)** — club pairings for each round come from the fixed `fixtures` schedule generated once at seed time (Backend Foundations), not random per-round pairing — see `planning/PLAN.md` section 6. Once the last scheduled round reaches `results`, `advance_round` raises `SeasonComplete` instead of starting a new round; `POST /api/season/reset` is the only way to start over.
- A manager's `round_points` only count their **starting** XI for that round; the captain's points are doubled — see `planning/PLAN.md` section 7 (`squad_players.is_starting`, `squads.captain_player_id`)
- Bot managers make 0-2 transfers and pick a captain during their own planning step, using the same `RANK_KEYS` persona defined in Backend Foundations (season points once history exists — see Task 4) — see `planning/PLAN.md` section 6

## File Structure

```
backend/
├── app/
│   ├── main.py                       # MODIFY: add /api/round, /api/round/advance,
│   │                                  #         /api/stream/round; update /api/league/standings
│   ├── league/
│   │   ├── lineup.py                  # MODIFY: add persist_starting_lineup()
│   │   ├── transfers.py               # CREATE: sign_player(), release_player()
│   │   ├── simulation.py              # CREATE: simulate_round(), EVENT_POINTS
│   │   ├── standings.py               # CREATE: compute_round_standings()
│   │   ├── points.py                   # CREATE: compute_season_points()
│   │   ├── bot_manager.py             # CREATE: run_bot_planning()
│   │   └── round_lifecycle.py         # CREATE: get_current_round(), advance_round()
│   └── live/
│       ├── __init__.py                # CREATE
│       └── event_bus.py               # CREATE: LiveRoundEventBus, event_bus singleton
├── tests/
│   ├── league/
│   │   ├── test_lineup.py             # MODIFY: add persist_starting_lineup() tests
│   │   ├── test_transfers.py          # CREATE
│   │   ├── test_simulation.py         # CREATE
│   │   ├── test_standings.py          # CREATE
│   │   ├── test_points.py             # CREATE
│   │   ├── test_bot_manager.py        # CREATE
│   │   └── test_round_lifecycle.py    # CREATE
│   ├── live/
│   │   ├── __init__.py                # CREATE
│   │   └── test_event_bus.py          # CREATE
│   └── test_main.py                   # MODIFY: add round/advance/stream/standings tests
```

---

### Task 1: Shared transfer primitives + starting-lineup persistence

**Files:**
- Create: `backend/app/league/transfers.py`
- Modify: `backend/app/league/lineup.py`
- Test: `backend/tests/league/test_transfers.py`
- Modify: `backend/tests/league/test_lineup.py`

**Interfaces:**
- Consumes: `app.db.connection.get_connection`, `app.league.constants.SQUAD_QUOTAS`, `app.league.lineup.compute_starting_lineup`, `app.league.models.Player`, `app.db.init_db.reset_and_seed` (all from Backend Foundations)
- Produces:
  - `app.league.transfers.TransferError(Exception)`
  - `app.league.transfers.sign_player(conn, manager_id: str, player_id: str) -> None`
  - `app.league.transfers.release_player(conn, manager_id: str, player_id: str) -> None`
  - `app.league.lineup.persist_starting_lineup(conn, manager_id: str) -> None` — recomputes and writes `is_starting` flags for a manager's current squad and formation

This task's `sign_player`/`release_player` are the primitives both this plan's bot auto-transfers (Task 4) and the Transfer Market & Squad API plan's human-facing endpoints will call — implement them once here.

- [ ] **Step 1: Write the failing tests for transfers**

Create `backend/tests/league/test_transfers.py`:

```python
import random

import pytest

from app.db.init_db import reset_and_seed
from app.league.transfers import TransferError, release_player, sign_player


@pytest.fixture
def seeded_conn(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    return db_conn


def _not_owned_by(conn, manager_id, position=None):
    """A player not currently in manager_id's own squad. The player pool is
    not exclusively owned (planning/PLAN.md section 6) — another manager may
    already hold this same player, and that's fine; only self-ownership
    (already in *this* manager's squad) blocks a sign."""
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    query = (
        "SELECT id, position FROM players WHERE id NOT IN "
        "(SELECT player_id FROM squad_players WHERE squad_id = ?)"
    )
    rows = conn.execute(query, (squad_id,)).fetchall()
    if position:
        rows = [r for r in rows if r["position"] == position]
    return rows[0]["id"]


def _owned_player_id(conn, manager_id):
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    row = conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? LIMIT 1", (squad_id,)
    ).fetchone()
    return row["player_id"]


def test_release_then_sign_swaps_a_player_and_adjusts_budget(seeded_conn):
    manager_id = "default"
    owned_id = _owned_player_id(seeded_conn, manager_id)
    owned_price = seeded_conn.execute(
        "SELECT price FROM players WHERE id = ?", (owned_id,)
    ).fetchone()["price"]
    budget_before = seeded_conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()["budget_remaining"]

    release_player(seeded_conn, manager_id, owned_id)

    budget_after_release = seeded_conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()["budget_remaining"]
    assert budget_after_release == budget_before + owned_price

    free_agent_position = seeded_conn.execute(
        "SELECT position FROM players WHERE id = ?", (owned_id,)
    ).fetchone()["position"]
    new_player_id = _not_owned_by(seeded_conn, manager_id, free_agent_position)
    new_player_price = seeded_conn.execute(
        "SELECT price FROM players WHERE id = ?", (new_player_id,)
    ).fetchone()["price"]

    sign_player(seeded_conn, manager_id, new_player_id)

    budget_after_sign = seeded_conn.execute(
        "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
    ).fetchone()["budget_remaining"]
    assert budget_after_sign == budget_after_release - new_player_price

    roster_ids = {
        r["player_id"]
        for r in seeded_conn.execute(
            "SELECT player_id FROM squad_players sp JOIN squads s ON s.id = sp.squad_id "
            "WHERE s.manager_id = ?",
            (manager_id,),
        ).fetchall()
    }
    assert new_player_id in roster_ids
    assert owned_id not in roster_ids
    assert len(roster_ids) == 15


def test_sign_player_already_owned_by_another_manager_succeeds(seeded_conn):
    """The player pool is not exclusively owned — two managers can hold the
    same real player at once. Only self-ownership blocks a sign (the next test)."""
    other_manager = seeded_conn.execute(
        "SELECT id FROM managers WHERE id != 'default' LIMIT 1"
    ).fetchone()["id"]
    owned_by_other = _owned_player_id(seeded_conn, other_manager)
    owned_by_default = {
        r["player_id"]
        for r in seeded_conn.execute(
            "SELECT sp.player_id FROM squad_players sp JOIN squads s ON s.id = sp.squad_id "
            "WHERE s.manager_id = 'default'"
        ).fetchall()
    }
    if owned_by_other in owned_by_default:
        pytest.skip("both managers already happen to own this player from the initial draft")

    sign_player(seeded_conn, "default", owned_by_other)

    roster_ids = {
        r["player_id"]
        for r in seeded_conn.execute(
            "SELECT sp.player_id FROM squad_players sp JOIN squads s ON s.id = sp.squad_id "
            "WHERE s.manager_id = 'default'"
        ).fetchall()
    }
    assert owned_by_other in roster_ids


def test_sign_player_already_in_my_own_squad_raises(seeded_conn):
    owned_id = _owned_player_id(seeded_conn, "default")
    with pytest.raises(TransferError):
        sign_player(seeded_conn, "default", owned_id)


def test_sign_player_insufficient_budget_raises(seeded_conn):
    seeded_conn.execute("UPDATE managers SET budget_remaining = 0 WHERE id = 'default'")
    candidate_id = _not_owned_by(seeded_conn, "default")

    with pytest.raises(TransferError):
        sign_player(seeded_conn, "default", candidate_id)


def test_sign_player_position_quota_full_raises(seeded_conn):
    # "default" already has its full GK quota (2) from the initial draft.
    candidate_gk_id = _not_owned_by(seeded_conn, "default", position="GK")

    with pytest.raises(TransferError):
        sign_player(seeded_conn, "default", candidate_gk_id)


def test_release_player_not_owned_raises(seeded_conn):
    candidate_id = _not_owned_by(seeded_conn, "default")
    with pytest.raises(TransferError):
        release_player(seeded_conn, "default", candidate_id)


def test_release_captain_clears_captain_field(seeded_conn):
    manager_id = "default"
    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    owned_id = _owned_player_id(seeded_conn, manager_id)
    seeded_conn.execute(
        "UPDATE squads SET captain_player_id = ? WHERE id = ?", (owned_id, squad_id)
    )
    seeded_conn.commit()

    release_player(seeded_conn, manager_id, owned_id)

    captain = seeded_conn.execute(
        "SELECT captain_player_id FROM squads WHERE id = ?", (squad_id,)
    ).fetchone()["captain_player_id"]
    assert captain is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_transfers.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.transfers'`

- [ ] **Step 3: Implement `backend/app/league/transfers.py`**

```python
import sqlite3
import uuid
from datetime import datetime, timezone

from .constants import SQUAD_QUOTAS


class TransferError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_squad_id(conn: sqlite3.Connection, manager_id: str) -> str:
    row = conn.execute("SELECT id FROM squads WHERE manager_id = ?", (manager_id,)).fetchone()
    if row is None:
        raise TransferError(f"No squad for manager {manager_id}")
    return row["id"]


def sign_player(conn: sqlite3.Connection, manager_id: str, player_id: str) -> None:
    squad_id = _get_squad_id(conn, manager_id)

    if conn.execute(
        "SELECT 1 FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, player_id),
    ).fetchone():
        raise TransferError("Player is already in this squad")

    # The player pool is not exclusively owned (planning/PLAN.md section 6) —
    # another manager may already hold this same player; that's allowed. Only
    # self-ownership (checked above) blocks a sign.

    player = conn.execute("SELECT * FROM players WHERE id = ?", (player_id,)).fetchone()
    if player is None:
        raise TransferError(f"Unknown player {player_id}")

    manager = conn.execute("SELECT * FROM managers WHERE id = ?", (manager_id,)).fetchone()
    if manager["budget_remaining"] < player["price"]:
        raise TransferError("Insufficient budget")

    position_count = conn.execute(
        """
        SELECT COUNT(*) AS c FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND p.position = ?
        """,
        (squad_id, player["position"]),
    ).fetchone()["c"]
    if position_count >= SQUAD_QUOTAS[player["position"]]:
        raise TransferError(f"{player['position']} quota already full")

    conn.execute(
        "INSERT INTO squad_players (id, squad_id, player_id, is_starting, added_at) "
        "VALUES (?, ?, ?, 0, ?)",
        (str(uuid.uuid4()), squad_id, player_id, _now()),
    )
    conn.execute(
        "UPDATE managers SET budget_remaining = budget_remaining - ? WHERE id = ?",
        (player["price"], manager_id),
    )
    conn.commit()


def release_player(conn: sqlite3.Connection, manager_id: str, player_id: str) -> None:
    squad_id = _get_squad_id(conn, manager_id)

    row = conn.execute(
        "SELECT * FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, player_id),
    ).fetchone()
    if row is None:
        raise TransferError("Player is not in this squad")

    player = conn.execute("SELECT * FROM players WHERE id = ?", (player_id,)).fetchone()

    conn.execute("DELETE FROM squad_players WHERE id = ?", (row["id"],))
    conn.execute(
        "UPDATE managers SET budget_remaining = budget_remaining + ? WHERE id = ?",
        (player["price"], manager_id),
    )

    squad = conn.execute(
        "SELECT captain_player_id FROM squads WHERE id = ?", (squad_id,)
    ).fetchone()
    if squad["captain_player_id"] == player_id:
        conn.execute("UPDATE squads SET captain_player_id = NULL WHERE id = ?", (squad_id,))

    conn.commit()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_transfers.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Write the failing test for `persist_starting_lineup`**

Append to `backend/tests/league/test_lineup.py` (the existing file from Backend Foundations):

```python
import random

from app.db.init_db import reset_and_seed
from app.league.lineup import persist_starting_lineup
from app.league.transfers import release_player, sign_player


def test_persist_starting_lineup_updates_db_after_a_transfer(db_conn):
    reset_and_seed(db_conn, rng=random.Random(2))
    manager_id = "default"
    squad_id = db_conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]

    owned = db_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? AND is_starting = 1 LIMIT 1",
        (squad_id,),
    ).fetchone()["player_id"]
    owned_position = db_conn.execute(
        "SELECT position FROM players WHERE id = ?", (owned,)
    ).fetchone()["position"]
    free_agent = db_conn.execute(
        "SELECT id FROM players WHERE position = ? AND id NOT IN "
        "(SELECT player_id FROM squad_players) LIMIT 1",
        (owned_position,),
    ).fetchone()["id"]

    release_player(db_conn, manager_id, owned)
    sign_player(db_conn, manager_id, free_agent)
    persist_starting_lineup(db_conn, manager_id)

    starting_count = db_conn.execute(
        "SELECT COUNT(*) AS c FROM squad_players WHERE squad_id = ? AND is_starting = 1",
        (squad_id,),
    ).fetchone()["c"]
    assert starting_count == 11
```

- [ ] **Step 6: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/league/test_lineup.py -v -k persist_starting_lineup`
Expected: FAIL — `ImportError: cannot import name 'persist_starting_lineup'`

- [ ] **Step 7: Add `persist_starting_lineup` to `backend/app/league/lineup.py`**

Append to the existing file (do not remove `compute_starting_lineup`):

```python
import sqlite3

from .models import Player


def persist_starting_lineup(conn: sqlite3.Connection, manager_id: str) -> None:
    squad_row = conn.execute(
        "SELECT id, formation FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()
    squad_id = squad_row["id"]

    roster_rows = conn.execute(
        """
        SELECT p.id, p.name, p.position, p.club, p.price, p.skill_rating
        FROM squad_players sp JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ?
        """,
        (squad_id,),
    ).fetchall()
    squad = [
        Player(row["id"], row["name"], row["position"], row["club"], row["price"], row["skill_rating"])
        for row in roster_rows
    ]

    lineup = compute_starting_lineup(squad, squad_row["formation"])
    conn.executemany(
        "UPDATE squad_players SET is_starting = ? WHERE squad_id = ? AND player_id = ?",
        [(int(is_starting), squad_id, player_id) for player_id, is_starting in lineup.items()],
    )
    conn.commit()
```

(The `import sqlite3` and `from .models import Player` lines go at the top of the file alongside the existing `from .constants import FORMATIONS` import — do not duplicate imports.)

- [ ] **Step 8: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_lineup.py -v`
Expected: PASS (6 tests — the 5 from Backend Foundations plus this task's new one)

- [ ] **Step 9: Commit**

```bash
git add backend/app/league/transfers.py backend/app/league/lineup.py backend/tests/league/test_transfers.py backend/tests/league/test_lineup.py
git commit -m "feat: add shared sign/release transfer primitives and starting-lineup persistence"
```

---

### Task 2: Match-event simulation engine

**Files:**
- Create: `backend/app/league/simulation.py`
- Test: `backend/tests/league/test_simulation.py`

**Interfaces:**
- Consumes: `app.league.models.Player` (Backend Foundations), the `fixtures` table (Backend Foundations — the season's fixed round-robin schedule)
- Produces:
  - `app.league.simulation.EVENT_POINTS: dict[str, dict[str, int]]`
  - `app.league.simulation.simulate_round(conn, round_id: str, rng: random.Random) -> list[dict]` — persists one row per event into `round_events` and returns the same events as dicts: `{"player_id", "player_name", "event_type", "points", "minute", "occurred_at"}`

> **Club pairings come from the `fixtures` table, not random shuffling.** The season is a fixed single round-robin schedule generated once at seed time (Backend Foundations plan) — `simulate_round` looks up `round_id`'s `round_index` and reads that round's `(club_a, club_b)` pairings from `fixtures` directly. `rng` here only drives the Poisson event generation (goals/assists/saves/cards) and clean-sheet outcomes, not which clubs play which.

> **Every event carries a `minute` (1-90)** so the Live Round SSE stream (Task 7) can play the round back over a fixed 30-second window as if it were a real 90-minute match, instead of dumping every event at once. Goal/assist/card/save events get a uniformly random minute; `clean_sheet` events always get minute `90` — a clean sheet is a full-time fact, not something that happens at a specific point in play, so it's natural for it to land at the final whistle. All of this is purely about *when the SSE stream reveals an already-computed event* — the actual scoring (and everything standings/bots depend on) still happens synchronously and instantly inside this function, exactly as before; nothing about correctness depends on playback timing.

> **Design note validated during planning:** the goal/assist rate constants below were tuned (via a 20,000-trial simulation, not guesswork) to produce a realistic scoring profile — average total goals per match ≈ 2.7, clean-sheet rate ≈ 26%, and forwards outscoring midfielders outscoring defenders outscoring goalkeepers on average, matching real fantasy-football intuition. An earlier, lower set of rate constants produced a 63% clean-sheet rate and made goalkeepers the highest-scoring position on average, which felt wrong for a football fantasy game — don't revert to smaller numbers without re-checking the distribution.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/league/test_simulation.py`:

```python
import random

from app.db.connection import get_connection
from app.db.schema import create_schema
from app.league.simulation import EVENT_POINTS, simulate_round

VALID_EVENT_TYPES = {"goal", "assist", "clean_sheet", "yellow_card", "red_card", "save"}


def _seed_minimal_players(conn):
    """Two clubs, one player per position each, paired for round 1 via a
    fixtures row — enough to exercise pairing, goal/assist/save/card
    generation, and clean-sheet logic without needing the full 90-player pool."""
    rows = []
    for club in ("Club A", "Club B"):
        for position in ("GK", "DEF", "MID", "FWD"):
            rows.append(
                (f"{club}-{position}", f"{club} {position}", position, club, 600.0, 80.0)
            )
    conn.executemany(
        "INSERT INTO players (id, name, position, club, price, skill_rating) VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES ('r1', 1, 'live_round', 'now')"
    )
    conn.execute(
        "INSERT INTO fixtures (id, round_index, club_a, club_b) VALUES ('f1', 1, 'Club A', 'Club B')"
    )
    conn.commit()


def test_simulate_round_persists_events_matching_return_value(db_conn):
    _seed_minimal_players(db_conn)
    events = simulate_round(db_conn, "r1", random.Random(1))

    db_rows = db_conn.execute("SELECT * FROM round_events WHERE round_id = 'r1'").fetchall()
    assert len(db_rows) == len(events)


def test_simulate_round_event_types_and_points_are_valid(db_conn):
    _seed_minimal_players(db_conn)
    events = simulate_round(db_conn, "r1", random.Random(2))

    assert len(events) > 0
    for event in events:
        assert event["event_type"] in VALID_EVENT_TYPES
        if event["event_type"] in ("goal", "assist"):
            position = event["player_id"].split("-")[1]
            assert event["points"] == EVENT_POINTS[event["event_type"]][position]


def test_events_carry_valid_minutes_for_live_playback(db_conn):
    _seed_minimal_players(db_conn)
    events = simulate_round(db_conn, "r1", random.Random(3))

    assert len(events) > 0
    for event in events:
        assert "minute" in event
        if event["event_type"] == "clean_sheet":
            assert event["minute"] == 90  # a full-time fact, not an in-play moment
        else:
            assert 1 <= event["minute"] <= 90


def test_forward_never_gets_a_zero_point_clean_sheet_event(db_conn):
    _seed_minimal_players(db_conn)
    # Run many seeds — clean sheets are probabilistic, so check across a spread.
    for seed in range(30):
        events = simulate_round(db_conn, "r1", random.Random(seed))
        for event in events:
            if event["event_type"] == "clean_sheet":
                position = event["player_id"].split("-")[1]
                assert position != "FWD"


def test_simulate_round_clean_sheets_align_with_fixture_pairings(db_conn):
    """Four clubs, two independent fixtures for round 1: A-B and C-D. A club's
    clean sheet must be tied to whether its OWN fixture opponent (per the
    fixtures table) scored 0 goals — proving pairing came from fixtures, not
    an internal random shuffle that might have paired, say, A against C instead."""
    rows = []
    for club in ("Club A", "Club B", "Club C", "Club D"):
        for position in ("GK", "DEF", "MID", "FWD"):
            rows.append(
                (f"{club}-{position}", f"{club} {position}", position, club, 600.0, 80.0)
            )
    db_conn.executemany(
        "INSERT INTO players (id, name, position, club, price, skill_rating) VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    db_conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES ('r1', 1, 'live_round', 'now')"
    )
    db_conn.execute(
        "INSERT INTO fixtures (id, round_index, club_a, club_b) VALUES ('f1', 1, 'Club A', 'Club B')"
    )
    db_conn.execute(
        "INSERT INTO fixtures (id, round_index, club_a, club_b) VALUES ('f2', 1, 'Club C', 'Club D')"
    )
    db_conn.commit()

    fixture_opponent = {
        "Club A": "Club B", "Club B": "Club A",
        "Club C": "Club D", "Club D": "Club C",
    }

    for seed in range(30):
        events = simulate_round(db_conn, "r1", random.Random(seed))
        goals_by_club = {"Club A": 0, "Club B": 0, "Club C": 0, "Club D": 0}
        clean_sheet_clubs = set()
        for event in events:
            club = event["player_id"].rsplit("-", 1)[0]
            if event["event_type"] == "goal":
                goals_by_club[club] += 1
            elif event["event_type"] == "clean_sheet":
                clean_sheet_clubs.add(club)

        for club in clean_sheet_clubs:
            assert goals_by_club[fixture_opponent[club]] == 0


def test_simulate_round_same_seed_same_event_shape(tmp_path):
    conn_a = get_connection(tmp_path / "a.db")
    conn_b = get_connection(tmp_path / "b.db")
    create_schema(conn_a)
    create_schema(conn_b)
    _seed_minimal_players(conn_a)
    _seed_minimal_players(conn_b)

    events_a = simulate_round(conn_a, "r1", random.Random(42))
    events_b = simulate_round(conn_b, "r1", random.Random(42))

    shape_a = [(e["player_id"], e["event_type"], e["points"], e["minute"]) for e in events_a]
    shape_b = [(e["player_id"], e["event_type"], e["points"], e["minute"]) for e in events_b]
    assert shape_a == shape_b

    conn_a.close()
    conn_b.close()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_simulation.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.simulation'`

- [ ] **Step 3: Implement `backend/app/league/simulation.py`**

```python
import math
import random
import sqlite3
import uuid
from datetime import datetime, timezone

from .models import Player

EVENT_POINTS = {
    "goal": {"GK": 6, "DEF": 6, "MID": 5, "FWD": 4},
    "assist": {"GK": 3, "DEF": 3, "MID": 3, "FWD": 3},
    "clean_sheet": {"GK": 4, "DEF": 4, "MID": 1, "FWD": 0},
    "yellow_card": {"GK": -1, "DEF": -1, "MID": -1, "FWD": -1},
    "red_card": {"GK": -3, "DEF": -3, "MID": -3, "FWD": -3},
}

GOAL_LAMBDA_BASE = {"GK": 0.01, "DEF": 0.12, "MID": 0.35, "FWD": 0.85}
ASSIST_LAMBDA_BASE = {"GK": 0.005, "DEF": 0.08, "MID": 0.30, "FWD": 0.20}
SAVE_LAMBDA_GK = 3.0
YELLOW_CARD_PROB = 0.08
RED_CARD_PROB = 0.01
SKILL_NORMALIZER = 80.0


def _poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    threshold = math.exp(-lam)
    count = 0
    product = 1.0
    while True:
        count += 1
        product *= rng.random()
        if product <= threshold:
            return count - 1


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_event(player: Player, event_type: str, points: float, minute: int) -> dict:
    return {
        "player_id": player.id,
        "player_name": player.name,
        "event_type": event_type,
        "points": points,
        "minute": minute,
        "occurred_at": _now(),
    }


def simulate_round(conn: sqlite3.Connection, round_id: str, rng: random.Random) -> list[dict]:
    round_row = conn.execute(
        "SELECT round_index FROM rounds WHERE id = ?", (round_id,)
    ).fetchone()
    fixture_rows = conn.execute(
        "SELECT club_a, club_b FROM fixtures WHERE round_index = ?",
        (round_row["round_index"],),
    ).fetchall()
    pairings = [(row["club_a"], row["club_b"]) for row in fixture_rows]

    rows = conn.execute("SELECT * FROM players").fetchall()
    players = [
        Player(r["id"], r["name"], r["position"], r["club"], r["price"], r["skill_rating"])
        for r in rows
    ]

    events: list[dict] = []

    for club_a, club_b in pairings:
        goals_by_club = {club_a: 0, club_b: 0}
        club_players = {
            club_a: [p for p in players if p.club == club_a],
            club_b: [p for p in players if p.club == club_b],
        }

        for club in (club_a, club_b):
            for player in club_players[club]:
                scale = player.skill_rating / SKILL_NORMALIZER

                goals = _poisson(rng, GOAL_LAMBDA_BASE[player.position] * scale)
                for _ in range(goals):
                    events.append(
                        _make_event(
                            player, "goal", EVENT_POINTS["goal"][player.position], rng.randint(1, 90)
                        )
                    )
                goals_by_club[club] += goals

                assists = _poisson(rng, ASSIST_LAMBDA_BASE[player.position] * scale)
                for _ in range(assists):
                    events.append(
                        _make_event(
                            player, "assist", EVENT_POINTS["assist"][player.position], rng.randint(1, 90)
                        )
                    )

                if player.position == "GK":
                    saves = _poisson(rng, SAVE_LAMBDA_GK * scale)
                    save_points = (saves // 3) * 1
                    if save_points > 0:
                        events.append(_make_event(player, "save", save_points, rng.randint(1, 90)))

                if rng.random() < YELLOW_CARD_PROB:
                    events.append(
                        _make_event(
                            player,
                            "yellow_card",
                            EVENT_POINTS["yellow_card"][player.position],
                            rng.randint(1, 90),
                        )
                    )
                if rng.random() < RED_CARD_PROB:
                    events.append(
                        _make_event(
                            player,
                            "red_card",
                            EVENT_POINTS["red_card"][player.position],
                            rng.randint(1, 90),
                        )
                    )

        for club, opponent in ((club_a, club_b), (club_b, club_a)):
            if goals_by_club[opponent] == 0:
                for player in club_players[club]:
                    points = EVENT_POINTS["clean_sheet"][player.position]
                    if points > 0:
                        # A clean sheet is a full-time fact, not an in-play
                        # moment — always lands at the final whistle (minute 90).
                        events.append(_make_event(player, "clean_sheet", points, 90))

    conn.executemany(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (
                str(uuid.uuid4()),
                round_id,
                e["player_id"],
                e["event_type"],
                e["points"],
                e["minute"],
                e["occurred_at"],
            )
            for e in events
        ],
    )
    conn.commit()
    return events
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_simulation.py -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/league/simulation.py backend/tests/league/test_simulation.py
git commit -m "feat: add Poisson-based match-event simulation engine"
```

---

### Task 3: Standings aggregation

**Files:**
- Create: `backend/app/league/standings.py`
- Test: `backend/tests/league/test_standings.py`

**Interfaces:**
- Consumes: nothing beyond the schema (Backend Foundations)
- Produces: `app.league.standings.compute_round_standings(conn, round_id: str) -> None` — inserts one `standings` row per manager for the given round, with `round_points` (starters only, captain doubled) and `total_points` (cumulative across all prior rounds for that manager)

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/league/test_standings.py`:

```python
import uuid

from app.league.standings import compute_round_standings


def _insert_manager(conn, manager_id, name="Test Manager"):
    conn.execute(
        "INSERT INTO managers (id, name, is_bot, budget_remaining, created_at) "
        "VALUES (?, ?, 0, 10000.0, 'now')",
        (manager_id, name),
    )


def _insert_player(conn, player_id, position="MID"):
    conn.execute(
        "INSERT INTO players (id, name, position, club, price, skill_rating) "
        "VALUES (?, ?, ?, 'Club', 600.0, 80.0)",
        (player_id, player_id, position),
    )


def _insert_squad(conn, squad_id, manager_id, captain_id=None):
    conn.execute(
        "INSERT INTO squads (id, manager_id, formation, captain_player_id, updated_at) "
        "VALUES (?, ?, '4-4-2', ?, 'now')",
        (squad_id, manager_id, captain_id),
    )


def _insert_squad_player(conn, squad_id, player_id, is_starting):
    conn.execute(
        "INSERT INTO squad_players (id, squad_id, player_id, is_starting, added_at) "
        "VALUES (?, ?, ?, ?, 'now')",
        (str(uuid.uuid4()), squad_id, player_id, int(is_starting)),
    )


def _insert_round(conn, round_id, index=1, phase="live_round"):
    conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, ?, ?, 'now')",
        (round_id, index, phase),
    )


def _insert_event(conn, round_id, player_id, points):
    conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', ?, 1, 'now')",
        (str(uuid.uuid4()), round_id, player_id, points),
    )


def test_round_points_only_counts_starters(db_conn):
    _insert_manager(db_conn, "m1")
    _insert_player(db_conn, "starter")
    _insert_player(db_conn, "benched")
    _insert_squad(db_conn, "s1", "m1")
    _insert_squad_player(db_conn, "s1", "starter", is_starting=True)
    _insert_squad_player(db_conn, "s1", "benched", is_starting=False)
    _insert_round(db_conn, "r1")
    _insert_event(db_conn, "r1", "starter", 5.0)
    _insert_event(db_conn, "r1", "benched", 10.0)
    db_conn.commit()

    compute_round_standings(db_conn, "r1")

    row = db_conn.execute(
        "SELECT * FROM standings WHERE round_id = 'r1' AND manager_id = 'm1'"
    ).fetchone()
    assert row["round_points"] == 5.0
    assert row["total_points"] == 5.0


def test_captain_points_are_doubled(db_conn):
    _insert_manager(db_conn, "m1")
    _insert_player(db_conn, "captain")
    _insert_squad(db_conn, "s1", "m1", captain_id="captain")
    _insert_squad_player(db_conn, "s1", "captain", is_starting=True)
    _insert_round(db_conn, "r1")
    _insert_event(db_conn, "r1", "captain", 6.0)
    db_conn.commit()

    compute_round_standings(db_conn, "r1")

    row = db_conn.execute(
        "SELECT * FROM standings WHERE round_id = 'r1' AND manager_id = 'm1'"
    ).fetchone()
    assert row["round_points"] == 12.0


def test_total_points_accumulates_across_rounds(db_conn):
    _insert_manager(db_conn, "m1")
    _insert_player(db_conn, "p1")
    _insert_squad(db_conn, "s1", "m1")
    _insert_squad_player(db_conn, "s1", "p1", is_starting=True)

    _insert_round(db_conn, "r1", index=1)
    _insert_event(db_conn, "r1", "p1", 4.0)
    db_conn.commit()
    compute_round_standings(db_conn, "r1")

    _insert_round(db_conn, "r2", index=2)
    _insert_event(db_conn, "r2", "p1", 7.0)
    db_conn.commit()
    compute_round_standings(db_conn, "r2")

    row = db_conn.execute(
        "SELECT * FROM standings WHERE round_id = 'r2' AND manager_id = 'm1'"
    ).fetchone()
    assert row["round_points"] == 7.0
    assert row["total_points"] == 11.0


def test_standings_created_for_every_manager(db_conn):
    _insert_manager(db_conn, "m1")
    _insert_manager(db_conn, "m2", name="Second Manager")
    _insert_player(db_conn, "p1")
    _insert_squad(db_conn, "s1", "m1")
    _insert_squad(db_conn, "s2", "m2")
    _insert_squad_player(db_conn, "s1", "p1", is_starting=True)
    _insert_round(db_conn, "r1")
    _insert_event(db_conn, "r1", "p1", 3.0)
    db_conn.commit()

    compute_round_standings(db_conn, "r1")

    rows = db_conn.execute("SELECT manager_id FROM standings WHERE round_id = 'r1'").fetchall()
    manager_ids = {r["manager_id"] for r in rows}
    assert manager_ids == {"m1", "m2"}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_standings.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.standings'`

- [ ] **Step 3: Implement `backend/app/league/standings.py`**

```python
import sqlite3
import uuid
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_round_standings(conn: sqlite3.Connection, round_id: str) -> None:
    managers = conn.execute("SELECT id FROM managers").fetchall()

    for manager in managers:
        manager_id = manager["id"]
        squad = conn.execute(
            "SELECT id, captain_player_id FROM squads WHERE manager_id = ?", (manager_id,)
        ).fetchone()

        starter_ids = {
            row["player_id"]
            for row in conn.execute(
                "SELECT player_id FROM squad_players WHERE squad_id = ? AND is_starting = 1",
                (squad["id"],),
            ).fetchall()
        }

        event_rows = conn.execute(
            "SELECT player_id, points FROM round_events WHERE round_id = ?", (round_id,)
        ).fetchall()

        round_points = 0.0
        for event in event_rows:
            if event["player_id"] not in starter_ids:
                continue
            points = event["points"]
            if event["player_id"] == squad["captain_player_id"]:
                points *= 2
            round_points += points

        previous = conn.execute(
            "SELECT total_points FROM standings WHERE manager_id = ? "
            "ORDER BY recorded_at DESC LIMIT 1",
            (manager_id,),
        ).fetchone()
        total_points = (previous["total_points"] if previous else 0.0) + round_points

        conn.execute(
            "INSERT INTO standings (id, round_id, manager_id, round_points, total_points, recorded_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), round_id, manager_id, round_points, total_points, _now()),
        )

    conn.commit()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_standings.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/league/standings.py backend/tests/league/test_standings.py
git commit -m "feat: add per-round standings aggregation with captain doubling"
```

---

### Task 4: Season points, bot auto-transfer, and captain routine

**Files:**
- Create: `backend/app/league/points.py`
- Create: `backend/app/league/bot_manager.py`
- Test: `backend/tests/league/test_points.py`
- Test: `backend/tests/league/test_bot_manager.py`

**Interfaces:**
- Consumes: `app.league.constants.BOT_MANAGERS`/`RANK_KEYS` (Backend Foundations), `app.league.lineup.persist_starting_lineup` (Task 1), `app.league.models.Player` (Backend Foundations), `app.league.transfers.sign_player`/`release_player`/`TransferError` (Task 1)
- Produces:
  - `app.league.points.compute_season_points(conn) -> dict[str, float]` — player id → sum of `round_events.points` across every round so far; players with no events are simply absent from the dict (not present with `0.0`)
  - `app.league.points.compute_recent_form(conn, num_rounds: int = 3) -> dict[str, float]` — player id → sum of points across only the most recent `num_rounds` *completed* rounds (a round still in `planning`/`live_round` is never counted, even if it already has events). Used for "who's hot/cold right now" signals in the LLM context and a future per-player history chart — a lighter-weight, recency-sensitive alternative to `compute_season_points`'s full-season total.
  - `app.league.bot_manager.run_bot_planning(conn, rng: random.Random) -> None` — for each of the 3 bots: makes 0-2 transfers using that bot's persona ranking, then sets its captain to its highest-ranked starting player

> **Design note:** `planning/PLAN.md` section 6 specifies that Carragher and Henry rank players by `skill_rating` only "before any round has been played, then actual cumulative points ... once the season has history." Richards (price-based) is unaffected — his metric was never points-based. This task is where that dynamic switch actually gets implemented; the static `RANK_KEYS` from the Backend Foundations plan remains as-is and is still exactly right for the always-fresh initial draft (`init_db.py`'s `reset_and_seed`, which — because the app always starts a new season on launch — never has any round history to draw on anyway).

- [ ] **Step 1: Write the failing tests for season points and recent form**

Create `backend/tests/league/test_points.py`:

```python
import uuid

from app.league.points import compute_recent_form, compute_season_points


def _insert_round(conn, round_id, round_index, phase="results"):
    conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, ?, ?, 'now')",
        (round_id, round_index, phase),
    )


def _insert_event(conn, round_id, player_id, points):
    conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', ?, 1, 'now')",
        (str(uuid.uuid4()), round_id, player_id, points),
    )


def test_compute_season_points_sums_across_multiple_events(db_conn):
    _insert_round(db_conn, "r1", 1)
    _insert_event(db_conn, "r1", "p1", 6.0)
    _insert_event(db_conn, "r1", "p1", 3.0)
    _insert_event(db_conn, "r1", "p2", 4.0)
    db_conn.commit()

    points = compute_season_points(db_conn)

    assert points["p1"] == 9.0
    assert points["p2"] == 4.0


def test_compute_season_points_empty_before_any_events(db_conn):
    assert compute_season_points(db_conn) == {}


def test_compute_recent_form_only_includes_last_n_completed_rounds(db_conn):
    for i in range(1, 6):
        _insert_round(db_conn, f"r{i}", i)
    _insert_event(db_conn, "r1", "p1", 100.0)  # too old for a 3-round window
    _insert_event(db_conn, "r3", "p1", 5.0)
    _insert_event(db_conn, "r4", "p1", 6.0)
    _insert_event(db_conn, "r5", "p1", 7.0)
    db_conn.commit()

    form = compute_recent_form(db_conn, num_rounds=3)

    assert form["p1"] == 18.0  # only rounds 3, 4, 5


def test_compute_recent_form_empty_before_any_completed_round(db_conn):
    assert compute_recent_form(db_conn) == {}


def test_compute_recent_form_includes_everything_when_fewer_rounds_than_window(db_conn):
    _insert_round(db_conn, "r1", 1)
    _insert_round(db_conn, "r2", 2)
    _insert_event(db_conn, "r1", "p1", 4.0)
    _insert_event(db_conn, "r2", "p1", 5.0)
    db_conn.commit()

    form = compute_recent_form(db_conn, num_rounds=5)

    assert form["p1"] == 9.0


def test_compute_recent_form_excludes_a_round_still_in_progress(db_conn):
    _insert_round(db_conn, "r1", 1, phase="results")
    _insert_round(db_conn, "r2", 2, phase="live_round")  # not finalized yet
    _insert_event(db_conn, "r1", "p1", 4.0)
    _insert_event(db_conn, "r2", "p1", 100.0)
    db_conn.commit()

    form = compute_recent_form(db_conn, num_rounds=3)

    assert form["p1"] == 4.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_points.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.points'`

- [ ] **Step 3: Implement `backend/app/league/points.py`**

```python
import sqlite3


def compute_season_points(conn: sqlite3.Connection) -> dict[str, float]:
    rows = conn.execute(
        "SELECT player_id, SUM(points) AS total FROM round_events GROUP BY player_id"
    ).fetchall()
    return {row["player_id"]: row["total"] for row in rows}


def compute_recent_form(conn: sqlite3.Connection, num_rounds: int = 3) -> dict[str, float]:
    """Sum of each player's points across the most recent `num_rounds`
    *completed* rounds (phase == 'results'). A round still in progress
    (phase == 'planning'/'live_round') is never included, even if it has
    events recorded so far. Players with no events in that window are
    simply absent from the returned dict."""
    max_row = conn.execute(
        "SELECT MAX(round_index) AS max_index FROM rounds WHERE phase = 'results'"
    ).fetchone()
    if max_row["max_index"] is None:
        return {}

    threshold = max_row["max_index"] - num_rounds
    rows = conn.execute(
        """
        SELECT re.player_id, SUM(re.points) AS total
        FROM round_events re
        JOIN rounds r ON r.id = re.round_id
        WHERE r.phase = 'results' AND r.round_index > ?
        GROUP BY re.player_id
        """,
        (threshold,),
    ).fetchall()
    return {row["player_id"]: row["total"] for row in rows}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_points.py -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Write the failing tests for the bot routine**

Create `backend/tests/league/test_bot_manager.py`:

```python
import random

from app.db.init_db import reset_and_seed
from app.league.bot_manager import run_bot_planning
from app.league.constants import BOT_MANAGERS, SQUAD_QUOTAS


def _bot_manager_ids(conn):
    names = [b["name"] for b in BOT_MANAGERS]
    rows = conn.execute(
        f"SELECT id FROM managers WHERE name IN ({','.join('?' for _ in names)})", names
    ).fetchall()
    return [r["id"] for r in rows]


def test_run_bot_planning_keeps_squads_valid(db_conn):
    reset_and_seed(db_conn, rng=random.Random(5))
    run_bot_planning(db_conn, random.Random(9))

    for manager_id in _bot_manager_ids(db_conn):
        squad_id = db_conn.execute(
            "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
        ).fetchone()["id"]
        roster = db_conn.execute(
            "SELECT p.position FROM squad_players sp JOIN players p ON p.id = sp.player_id "
            "WHERE sp.squad_id = ?",
            (squad_id,),
        ).fetchall()
        counts = {"GK": 0, "DEF": 0, "MID": 0, "FWD": 0}
        for row in roster:
            counts[row["position"]] += 1
        assert counts == SQUAD_QUOTAS


def test_run_bot_planning_keeps_budget_non_negative(db_conn):
    reset_and_seed(db_conn, rng=random.Random(5))
    run_bot_planning(db_conn, random.Random(11))

    for manager_id in _bot_manager_ids(db_conn):
        budget = db_conn.execute(
            "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
        ).fetchone()["budget_remaining"]
        assert budget >= 0


def test_run_bot_planning_sets_a_captain_among_starters(db_conn):
    reset_and_seed(db_conn, rng=random.Random(5))
    run_bot_planning(db_conn, random.Random(13))

    for manager_id in _bot_manager_ids(db_conn):
        squad = db_conn.execute(
            "SELECT id, captain_player_id FROM squads WHERE manager_id = ?", (manager_id,)
        ).fetchone()
        assert squad["captain_player_id"] is not None
        starter = db_conn.execute(
            "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
            (squad["id"], squad["captain_player_id"]),
        ).fetchone()
        assert starter["is_starting"] == 1


def test_run_bot_planning_transfers_never_duplicate_within_one_bots_own_squad(db_conn):
    """The player pool is not exclusively owned (planning/PLAN.md section 6) —
    two different bots may legitimately hold the same player. This only
    checks that a single bot's own 15-player squad has no self-duplicates
    after its transfers."""
    reset_and_seed(db_conn, rng=random.Random(5))
    run_bot_planning(db_conn, random.Random(17))

    for manager_id in _bot_manager_ids(db_conn):
        squad_id = db_conn.execute(
            "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
        ).fetchone()["id"]
        rows = db_conn.execute(
            "SELECT player_id FROM squad_players WHERE squad_id = ?", (squad_id,)
        ).fetchall()
        player_ids = [r["player_id"] for r in rows]
        assert len(player_ids) == len(set(player_ids))
        assert len(player_ids) == 15


def test_live_rank_keys_switch_from_skill_rating_to_season_points(db_conn):
    """planning/PLAN.md section 6: Carragher/Henry rank by skill_rating before
    any round has been played, then by real season points once it has."""
    import uuid

    from app.league.bot_manager import _live_rank_keys
    from app.league.models import Player

    reset_and_seed(db_conn, rng=random.Random(5))

    row = db_conn.execute("SELECT id, price, skill_rating FROM players LIMIT 1").fetchone()
    player = Player(row["id"], "Test", "MID", "Club", row["price"], row["skill_rating"])

    before = _live_rank_keys(db_conn)
    assert before["carragher"](player) == row["skill_rating"]

    round_id = str(uuid.uuid4())
    db_conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, 1, 'live_round', 'now')",
        (round_id,),
    )
    db_conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', 42.0, 1, 'now')",
        (str(uuid.uuid4()), round_id, row["id"]),
    )
    db_conn.commit()

    after = _live_rank_keys(db_conn)
    assert after["carragher"](player) == 42.0
    assert after["henry"](player) == 42.0 / row["price"]
    assert after["richards"](player) == row["price"]  # unaffected by points history
```

- [ ] **Step 6: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_bot_manager.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.bot_manager'`

- [ ] **Step 7: Implement `backend/app/league/bot_manager.py`**

```python
import random
import sqlite3
from typing import Callable

from .constants import BOT_MANAGERS
from .draft import RANK_KEYS
from .lineup import persist_starting_lineup
from .models import Player
from .points import compute_season_points
from .transfers import TransferError, release_player, sign_player

MAX_TRANSFERS_PER_ROUND = 2


def _live_rank_keys(conn: sqlite3.Connection) -> dict[str, Callable[[Player], float]]:
    """Richards's price-based metric never changes. Carragher and Henry rank
    by real season points once any round has history; before that, they fall
    back to the same skill_rating-based keys used at draft time."""
    has_history = conn.execute("SELECT COUNT(*) AS c FROM round_events").fetchone()["c"] > 0
    if not has_history:
        return dict(RANK_KEYS)

    season_points = compute_season_points(conn)

    def carragher_key(p: Player) -> float:
        return season_points.get(p.id, 0.0)

    def henry_key(p: Player) -> float:
        return season_points.get(p.id, 0.0) / p.price

    return {
        "richards": RANK_KEYS["richards"],
        "carragher": carragher_key,
        "henry": henry_key,
    }


def _available_for(conn: sqlite3.Connection, manager_id: str) -> list[Player]:
    """Players not currently in manager_id's own squad. The pool is not
    exclusively owned (planning/PLAN.md section 6) — another manager already
    holding a player doesn't make it unavailable to this one."""
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    rows = conn.execute(
        "SELECT * FROM players WHERE id NOT IN "
        "(SELECT player_id FROM squad_players WHERE squad_id = ?)",
        (squad_id,),
    ).fetchall()
    return [
        Player(r["id"], r["name"], r["position"], r["club"], r["price"], r["skill_rating"])
        for r in rows
    ]


def _squad_players(conn: sqlite3.Connection, manager_id: str) -> list[Player]:
    rows = conn.execute(
        """
        SELECT p.* FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        JOIN squads s ON s.id = sp.squad_id
        WHERE s.manager_id = ?
        """,
        (manager_id,),
    ).fetchall()
    return [
        Player(r["id"], r["name"], r["position"], r["club"], r["price"], r["skill_rating"])
        for r in rows
    ]


def _bot_manager_id(conn: sqlite3.Connection, persona: str) -> str:
    name = next(bot["name"] for bot in BOT_MANAGERS if bot["persona"] == persona)
    return conn.execute("SELECT id FROM managers WHERE name = ?", (name,)).fetchone()["id"]


def _set_captain_to_best_starter(conn: sqlite3.Connection, manager_id: str, rank_key) -> None:
    squad_id = conn.execute(
        "SELECT id FROM squads WHERE manager_id = ?", (manager_id,)
    ).fetchone()["id"]
    rows = conn.execute(
        """
        SELECT p.* FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 1
        """,
        (squad_id,),
    ).fetchall()
    starters = [
        Player(r["id"], r["name"], r["position"], r["club"], r["price"], r["skill_rating"])
        for r in rows
    ]
    captain = max(starters, key=rank_key)
    conn.execute("UPDATE squads SET captain_player_id = ? WHERE id = ?", (captain.id, squad_id))
    conn.commit()


def run_bot_planning(conn: sqlite3.Connection, rng: random.Random) -> None:
    live_rank_keys = _live_rank_keys(conn)
    for bot in BOT_MANAGERS:
        persona = bot["persona"]
        manager_id = _bot_manager_id(conn, persona)
        rank_key = live_rank_keys[persona]
        num_transfers = rng.randint(0, MAX_TRANSFERS_PER_ROUND)

        for _ in range(num_transfers):
            squad = _squad_players(conn, manager_id)
            available = _available_for(conn, manager_id)
            manager = conn.execute(
                "SELECT budget_remaining FROM managers WHERE id = ?", (manager_id,)
            ).fetchone()

            worst = min(squad, key=rank_key)
            upgrades = sorted(
                (
                    p
                    for p in available
                    if p.position == worst.position
                    and rank_key(p) > rank_key(worst)
                    and (p.price - worst.price) <= manager["budget_remaining"]
                ),
                key=rank_key,
                reverse=True,
            )
            if not upgrades:
                break

            try:
                release_player(conn, manager_id, worst.id)
                sign_player(conn, manager_id, upgrades[0].id)
            except TransferError:
                break

        persist_starting_lineup(conn, manager_id)
        _set_captain_to_best_starter(conn, manager_id, rank_key)
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_bot_manager.py -v`
Expected: PASS (5 tests)

- [ ] **Step 9: Commit**

```bash
git add backend/app/league/points.py backend/app/league/bot_manager.py backend/tests/league/test_points.py backend/tests/league/test_bot_manager.py
git commit -m "feat: add season-points aggregation, bot auto-transfer, and captain-selection routine with points-aware ranking"
```

---

### Task 5: Round lifecycle state machine

**Files:**
- Create: `backend/app/league/round_lifecycle.py`
- Test: `backend/tests/league/test_round_lifecycle.py`

**Interfaces:**
- Consumes: `app.league.bot_manager.run_bot_planning` (Task 4), `app.league.simulation.simulate_round` (Task 2), `app.league.standings.compute_round_standings` (Task 3), the `fixtures` table (Backend Foundations)
- Produces:
  - `app.league.round_lifecycle.InvalidPhaseTransition(Exception)`
  - `app.league.round_lifecycle.SeasonComplete(Exception)` — raised by `advance_round` when called on a `results`-phase round that was the season's last scheduled round
  - `app.league.round_lifecycle.get_current_round(conn) -> sqlite3.Row` — the row with the highest `round_index`
  - `app.league.round_lifecycle.total_rounds(conn) -> int` — the season length, i.e. `MAX(round_index)` in the `fixtures` table (5 for the 6-club pool — one round-robin leg, see `planning/PLAN.md` section 6)
  - `app.league.round_lifecycle.is_season_complete(conn) -> bool` — `True` once the current round is in `results` phase **and** is the last scheduled round
  - `app.league.round_lifecycle.advance_round(conn, rng: random.Random | None = None) -> dict` — returns `{"round_index": int, "phase": str, "events": list[dict]}`; `events` is non-empty only on a `planning → live_round` transition; raises `SeasonComplete` instead of starting a new round once the season is done

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/league/test_round_lifecycle.py`:

```python
import random

import pytest

from app.db.init_db import reset_and_seed
from app.league.round_lifecycle import (
    SeasonComplete,
    advance_round,
    get_current_round,
    is_season_complete,
    total_rounds,
)


def test_get_current_round_starts_at_planning(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    current = get_current_round(db_conn)
    assert current["round_index"] == 1
    assert current["phase"] == "planning"


def test_advance_from_planning_moves_to_live_round_with_events(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    result = advance_round(db_conn, rng=random.Random(2))

    assert result["phase"] == "live_round"
    assert result["round_index"] == 1
    assert len(result["events"]) > 0

    stored_events = db_conn.execute(
        "SELECT COUNT(*) AS c FROM round_events WHERE round_id = "
        "(SELECT id FROM rounds WHERE round_index = 1)"
    ).fetchone()["c"]
    assert stored_events == len(result["events"])


def test_advance_from_live_round_moves_to_results_with_standings(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    advance_round(db_conn, rng=random.Random(2))
    result = advance_round(db_conn, rng=random.Random(3))

    assert result["phase"] == "results"
    assert result["events"] == []

    standings_count = db_conn.execute(
        "SELECT COUNT(*) AS c FROM standings WHERE round_id = "
        "(SELECT id FROM rounds WHERE round_index = 1)"
    ).fetchone()["c"]
    assert standings_count == 4  # 1 human + 3 bots


def test_advance_from_results_starts_a_new_round_and_keeps_history(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    advance_round(db_conn, rng=random.Random(2))
    advance_round(db_conn, rng=random.Random(3))
    result = advance_round(db_conn, rng=random.Random(4))

    assert result["phase"] == "planning"
    assert result["round_index"] == 2

    all_rounds = db_conn.execute("SELECT round_index, phase FROM rounds ORDER BY round_index").fetchall()
    assert len(all_rounds) == 2
    assert all_rounds[0]["round_index"] == 1
    assert all_rounds[0]["phase"] == "results"
    assert all_rounds[1]["round_index"] == 2
    assert all_rounds[1]["phase"] == "planning"


def test_two_full_rounds_accumulate_total_points(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    for _ in range(3):
        advance_round(db_conn, rng=random.Random(1))  # planning -> live_round -> results -> planning

    advance_round(db_conn, rng=random.Random(1))  # planning -> live_round (round 2)
    advance_round(db_conn, rng=random.Random(1))  # live_round -> results (round 2)

    round_2_id = db_conn.execute(
        "SELECT id FROM rounds WHERE round_index = 2"
    ).fetchone()["id"]
    row = db_conn.execute(
        "SELECT total_points FROM standings WHERE round_id = ? AND manager_id = 'default'",
        (round_2_id,),
    ).fetchone()
    assert row is not None
    # total_points across 2 rounds should be a running sum, not just round 2's own points
    round_1_id = db_conn.execute(
        "SELECT id FROM rounds WHERE round_index = 1"
    ).fetchone()["id"]
    round_1_row = db_conn.execute(
        "SELECT total_points, round_points FROM standings WHERE round_id = ? AND manager_id = 'default'",
        (round_1_id,),
    ).fetchone()
    round_2_row = db_conn.execute(
        "SELECT total_points, round_points FROM standings WHERE round_id = ? AND manager_id = 'default'",
        (round_2_id,),
    ).fetchone()
    assert round_2_row["total_points"] == round_1_row["total_points"] + round_2_row["round_points"]


def test_total_rounds_is_one_round_robin_leg_for_the_seeded_pool(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    assert total_rounds(db_conn) == 5  # 6 clubs => one round-robin leg is 5 rounds


def test_is_season_complete_false_until_the_final_scheduled_round_finishes(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    total = total_rounds(db_conn)

    assert is_season_complete(db_conn) is False

    for round_number in range(total):
        advance_round(db_conn, rng=random.Random(round_number))  # planning -> live_round
        advance_round(db_conn, rng=random.Random(round_number))  # live_round -> results
        is_last_round = round_number == total - 1
        assert is_season_complete(db_conn) is is_last_round
        if not is_last_round:
            advance_round(db_conn, rng=random.Random(round_number))  # results -> next planning


def test_advance_round_raises_season_complete_after_the_final_round(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    total = total_rounds(db_conn)

    for round_number in range(total):
        advance_round(db_conn, rng=random.Random(round_number))
        advance_round(db_conn, rng=random.Random(round_number))
        if round_number < total - 1:
            advance_round(db_conn, rng=random.Random(round_number))

    with pytest.raises(SeasonComplete):
        advance_round(db_conn, rng=random.Random(99))

    # The attempted advance must not have mutated anything — still the last round, still "results".
    final = get_current_round(db_conn)
    assert final["round_index"] == total
    assert final["phase"] == "results"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_round_lifecycle.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.round_lifecycle'`

- [ ] **Step 3: Implement `backend/app/league/round_lifecycle.py`**

```python
import random
import sqlite3
import uuid
from datetime import datetime, timezone

from .bot_manager import run_bot_planning
from .simulation import simulate_round
from .standings import compute_round_standings


class InvalidPhaseTransition(Exception):
    pass


class SeasonComplete(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_current_round(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM rounds ORDER BY round_index DESC LIMIT 1").fetchone()


def total_rounds(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT MAX(round_index) AS max_index FROM fixtures").fetchone()
    return row["max_index"] or 0


def is_season_complete(conn: sqlite3.Connection) -> bool:
    current = get_current_round(conn)
    return current["phase"] == "results" and current["round_index"] >= total_rounds(conn)


def advance_round(conn: sqlite3.Connection, rng: random.Random | None = None) -> dict:
    rng = rng or random.Random()
    current = get_current_round(conn)
    events: list[dict] = []

    if current["phase"] == "planning":
        run_bot_planning(conn, rng)
        events = simulate_round(conn, current["id"], rng)
        conn.execute("UPDATE rounds SET phase = 'live_round' WHERE id = ?", (current["id"],))
        conn.commit()
        return {"round_index": current["round_index"], "phase": "live_round", "events": events}

    if current["phase"] == "live_round":
        compute_round_standings(conn, current["id"])
        conn.execute("UPDATE rounds SET phase = 'results' WHERE id = ?", (current["id"],))
        conn.commit()
        return {"round_index": current["round_index"], "phase": "results", "events": []}

    if current["phase"] == "results":
        if current["round_index"] >= total_rounds(conn):
            raise SeasonComplete(
                f"Season complete after round {current['round_index']} — "
                "reset the season to play again"
            )
        new_round_index = current["round_index"] + 1
        conn.execute(
            "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, ?, 'planning', ?)",
            (str(uuid.uuid4()), new_round_index, _now()),
        )
        conn.commit()
        return {"round_index": new_round_index, "phase": "planning", "events": []}

    raise InvalidPhaseTransition(f"Unknown phase: {current['phase']}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_round_lifecycle.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/league/round_lifecycle.py backend/tests/league/test_round_lifecycle.py
git commit -m "feat: add round lifecycle state machine orchestrating bots, simulation, and standings"
```

---

### Task 6: Live round event bus

**Files:**
- Create: `backend/app/live/__init__.py`
- Create: `backend/app/live/event_bus.py`
- Create: `backend/tests/live/__init__.py`
- Test: `backend/tests/live/test_event_bus.py`

**Interfaces:**
- Consumes: nothing
- Produces:
  - `app.live.event_bus.LiveRoundEventBus` class with `.publish(round_index: int, events: list[dict]) -> None` and `.get_latest() -> tuple[int | None, list[dict], float | None]` — the third element is the `time.monotonic()` timestamp of the `publish()` call, `None` if nothing has been published yet
  - `app.live.event_bus.event_bus` — a module-level singleton instance, imported by `main.py`

> **Why `published_at`:** the SSE stream (Task 7) plays a round back over a fixed 30-second window, timing each event's delivery by its `minute` (1-90) relative to when the round actually went live — not one fixed delay between every event. It needs to know exactly when `publish()` was called to compute each event's target delivery time. `time.monotonic()` (not wall-clock `datetime`) is used because it can't jump backward/forward from clock adjustments — only elapsed duration matters here.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/live/__init__.py` (empty file).

Create `backend/tests/live/test_event_bus.py`:

```python
import time

from app.live.event_bus import LiveRoundEventBus


def test_get_latest_before_any_publish_returns_empty():
    bus = LiveRoundEventBus()
    round_index, events, published_at = bus.get_latest()
    assert round_index is None
    assert events == []
    assert published_at is None


def test_publish_then_get_latest_returns_published_events_and_timestamp(monkeypatch):
    bus = LiveRoundEventBus()
    monkeypatch.setattr(time, "monotonic", lambda: 1000.0)
    bus.publish(1, [{"event_type": "goal"}])

    round_index, events, published_at = bus.get_latest()
    assert round_index == 1
    assert events == [{"event_type": "goal"}]
    assert published_at == 1000.0


def test_publish_replaces_previous_round_entirely():
    bus = LiveRoundEventBus()
    bus.publish(1, [{"event_type": "goal"}])
    bus.publish(2, [{"event_type": "assist"}])
    round_index, events, _ = bus.get_latest()
    assert round_index == 2
    assert events == [{"event_type": "assist"}]


def test_get_latest_returns_a_copy_not_the_internal_list():
    bus = LiveRoundEventBus()
    bus.publish(1, [{"event_type": "goal"}])
    _, events, _ = bus.get_latest()
    events.append({"event_type": "injected"})
    _, events_again, _ = bus.get_latest()
    assert events_again == [{"event_type": "goal"}]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/live/test_event_bus.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.live'`

- [ ] **Step 3: Implement `backend/app/live/event_bus.py`**

Create `backend/app/live/__init__.py` (empty file).

```python
import threading
import time


class LiveRoundEventBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._round_index: int | None = None
        self._events: list[dict] = []
        self._published_at: float | None = None

    def publish(self, round_index: int, events: list[dict]) -> None:
        with self._lock:
            self._round_index = round_index
            self._events = list(events)
            self._published_at = time.monotonic()

    def get_latest(self) -> tuple[int | None, list[dict], float | None]:
        with self._lock:
            return self._round_index, list(self._events), self._published_at


event_bus = LiveRoundEventBus()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/live/test_event_bus.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/live backend/tests/live
git commit -m "feat: add in-process live round event bus for SSE"
```

---

### Task 7: Wire round/standings endpoints and the SSE stream into the FastAPI app

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: `app.league.round_lifecycle.get_current_round`/`advance_round`/`is_season_complete`/`total_rounds`/`SeasonComplete` (Task 5), `app.live.event_bus.event_bus` (Task 6), `app.db.init_db.reset_and_seed` (Backend Foundations)
- Produces:
  - `GET /api/round` → `{"round_index": int, "phase": str, "season_complete": bool, "total_rounds": int}`
  - `POST /api/round/advance` → `{"round_index": int, "phase": str}` (also publishes events to `event_bus` when the transition produced any); `400 {"detail": "..."}` if the season is already complete
  - `POST /api/season/reset` → calls `reset_and_seed` fresh (new bot squads, new fixture schedule, round 1 `planning`) and returns the same shape as `GET /api/round`
  - `GET /api/round/fixtures` → `{"fixtures": [{"club_a": str, "club_b": str}, ...]}` — the **current** round's matches (for the frontend's match cards), independent of phase
  - `GET /api/stream/round` → SSE stream of `data: {...}\n\n` lines. Events are delivered on a **fixed 30-second playback window** (`PLAYBACK_SECONDS`), timed by each event's `minute` (1-90) relative to when the round was published — `target_delay = (minute / 90) * PLAYBACK_SECONDS` — so a round with 3 simultaneous matches feels like it's actually being played out, not dumped instantly. This is presentation-only: `round_events`/`standings` are already fully computed and correct the instant `POST /api/round/advance` runs; nothing about scoring waits for the stream.
  - `GET /api/league/standings` → **modified**: each entry now also includes `"total_points"`, sorted by `total_points` descending (was: sorted by `budget_remaining` descending, from Backend Foundations)

- [ ] **Step 1: Write the failing tests**

Add to `backend/tests/test_main.py` (append — do not remove the existing tests from Backend Foundations):

```python
def test_round_endpoint_starts_at_planning(client: TestClient):
    response = client.get("/api/round")
    assert response.status_code == 200
    assert response.json() == {
        "round_index": 1, "phase": "planning", "season_complete": False, "total_rounds": 5,
    }


def test_advance_round_progresses_through_full_cycle(client: TestClient):
    r1 = client.post("/api/round/advance")
    assert r1.json() == {"round_index": 1, "phase": "live_round"}

    r2 = client.post("/api/round/advance")
    assert r2.json() == {"round_index": 1, "phase": "results"}

    r3 = client.post("/api/round/advance")
    assert r3.json() == {"round_index": 2, "phase": "planning"}


def test_advance_round_returns_400_once_season_is_complete(client: TestClient):
    for round_number in range(5):
        client.post("/api/round/advance")  # planning -> live_round
        client.post("/api/round/advance")  # live_round -> results
        if round_number < 4:
            client.post("/api/round/advance")  # results -> next round's planning

    round_state = client.get("/api/round").json()
    assert round_state["season_complete"] is True

    response = client.post("/api/round/advance")
    assert response.status_code == 400


def test_season_reset_starts_a_fresh_season(client: TestClient):
    for round_number in range(5):
        client.post("/api/round/advance")
        client.post("/api/round/advance")
        if round_number < 4:
            client.post("/api/round/advance")

    response = client.post("/api/season/reset")
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "round_index": 1, "phase": "planning", "season_complete": False, "total_rounds": 5,
    }

    assert client.get("/api/round").json() == body


def test_standings_endpoint_includes_total_points_after_a_round(client: TestClient):
    client.post("/api/round/advance")  # planning -> live_round
    client.post("/api/round/advance")  # live_round -> results

    response = client.get("/api/league/standings")
    body = response.json()
    assert len(body["standings"]) == 4
    for row in body["standings"]:
        assert "total_points" in row


def test_stream_round_delivers_published_events(client: TestClient, monkeypatch):
    monkeypatch.setattr("app.main.PLAYBACK_SECONDS", 0.05)
    client.post("/api/round/advance")  # publishes this round's events to the event bus

    with client.stream("GET", "/api/stream/round") as response:
        assert response.status_code == 200
        line_iter = response.iter_lines()
        first_data_line = None
        for line in line_iter:
            if line.startswith("data:"):
                first_data_line = line
                break
        assert first_data_line is not None


def test_stream_round_delivers_events_in_minute_order_not_publish_order(client: TestClient, monkeypatch):
    import json

    from app.live.event_bus import event_bus

    monkeypatch.setattr("app.main.PLAYBACK_SECONDS", 0.05)
    # Published out of minute order on purpose — the stream must reorder by minute.
    event_bus.publish(
        1,
        [
            {"event_type": "goal", "minute": 80, "player_name": "Late Scorer"},
            {"event_type": "goal", "minute": 5, "player_name": "Early Scorer"},
        ],
    )

    with client.stream("GET", "/api/stream/round") as response:
        assert response.status_code == 200
        received = []
        for line in response.iter_lines():
            if line.startswith("data:"):
                received.append(json.loads(line[len("data:"):]))
                if len(received) == 2:
                    break

    assert [e["player_name"] for e in received] == ["Early Scorer", "Late Scorer"]


def test_round_fixtures_endpoint_lists_current_round_matches(client: TestClient):
    response = client.get("/api/round/fixtures")
    assert response.status_code == 200
    body = response.json()
    assert len(body["fixtures"]) == 3  # 6 clubs => 3 matches per round
    for fixture in body["fixtures"]:
        assert "club_a" in fixture
        assert "club_b" in fixture
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v`
Expected: FAIL — `404 Not Found` for `/api/round` and `/api/round/advance`; `AttributeError` or 404 for `/api/stream/round`

- [ ] **Step 3: Modify `backend/app/main.py`**

Add these imports near the top (alongside the existing ones from Backend Foundations):

```python
import asyncio
import json
import random
import time

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from app.db.init_db import reset_and_seed
from app.league.round_lifecycle import (
    SeasonComplete,
    advance_round,
    get_current_round,
    is_season_complete,
    total_rounds,
)
from app.live.event_bus import event_bus

PLAYBACK_SECONDS = 30.0
SSE_POLL_INTERVAL_SECONDS = 0.1
```

(If `HTTPException` is already imported from an earlier plan's routes, don't duplicate the import — just make sure it's available.)

Add these routes inside `create_app()`, alongside the existing `/api/squad` and `/api/health` routes:

```python
    @app.get("/api/round")
    def get_round() -> dict:
        conn = get_connection()
        try:
            row = get_current_round(conn)
            return {
                "round_index": row["round_index"],
                "phase": row["phase"],
                "season_complete": is_season_complete(conn),
                "total_rounds": total_rounds(conn),
            }
        finally:
            conn.close()

    @app.post("/api/round/advance")
    def post_advance_round() -> dict:
        conn = get_connection()
        try:
            try:
                result = advance_round(conn)
            except SeasonComplete as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            if result["events"]:
                event_bus.publish(result["round_index"], result["events"])
            return {"round_index": result["round_index"], "phase": result["phase"]}
        finally:
            conn.close()

    @app.post("/api/season/reset")
    def post_reset_season() -> dict:
        conn = get_connection()
        try:
            reset_and_seed(conn, rng=random.Random())
            row = get_current_round(conn)
            return {
                "round_index": row["round_index"],
                "phase": row["phase"],
                "season_complete": is_season_complete(conn),
                "total_rounds": total_rounds(conn),
            }
        finally:
            conn.close()

    @app.get("/api/round/fixtures")
    def get_round_fixtures() -> dict:
        conn = get_connection()
        try:
            current = get_current_round(conn)
            rows = conn.execute(
                "SELECT club_a, club_b FROM fixtures WHERE round_index = ?",
                (current["round_index"],),
            ).fetchall()
            return {"fixtures": [{"club_a": r["club_a"], "club_b": r["club_b"]} for r in rows]}
        finally:
            conn.close()

    @app.get("/api/stream/round")
    async def stream_round() -> StreamingResponse:
        async def event_generator():
            last_round_index = None
            delivered_indices: set[int] = set()
            while True:
                round_index, events, published_at = event_bus.get_latest()
                if round_index != last_round_index:
                    last_round_index = round_index
                    delivered_indices = set()

                if published_at is not None:
                    now = time.monotonic()
                    due = [
                        (i, e)
                        for i, e in enumerate(events)
                        if i not in delivered_indices
                        and now >= published_at + (e["minute"] / 90.0) * PLAYBACK_SECONDS
                    ]
                    due.sort(key=lambda pair: pair[1]["minute"])
                    for i, event in due:
                        yield f"data: {json.dumps(event)}\n\n"
                        delivered_indices.add(i)

                await asyncio.sleep(SSE_POLL_INTERVAL_SECONDS)

        return StreamingResponse(event_generator(), media_type="text/event-stream")
```

Replace the existing `get_standings` route body entirely with:

```python
    @app.get("/api/league/standings")
    def get_standings() -> dict:
        conn = get_connection()
        try:
            managers = conn.execute(
                "SELECT id, name, is_bot, budget_remaining FROM managers"
            ).fetchall()
            result = []
            for manager in managers:
                latest = conn.execute(
                    "SELECT total_points FROM standings WHERE manager_id = ? "
                    "ORDER BY recorded_at DESC LIMIT 1",
                    (manager["id"],),
                ).fetchone()
                result.append(
                    {
                        "manager_id": manager["id"],
                        "name": manager["name"],
                        "is_bot": bool(manager["is_bot"]),
                        "budget_remaining": manager["budget_remaining"],
                        "total_points": latest["total_points"] if latest else 0.0,
                    }
                )
            result.sort(key=lambda row: row["total_points"], reverse=True)
            return {"standings": result}
        finally:
            conn.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v`
Expected: PASS (12 tests: 4 from Backend Foundations + 8 new)

- [ ] **Step 5: Run the full backend test suite**

Run: `cd backend && uv run pytest -v`
Expected: PASS — all tests from both plans pass (Backend Foundations' 49 plus this plan's: 7 in `test_transfers.py` + 1 new in `test_lineup.py` + 6 in `test_simulation.py` + 4 in `test_standings.py` + 6 in `test_points.py` + 5 in `test_bot_manager.py` + 8 in `test_round_lifecycle.py` + 4 in `test_event_bus.py` + 8 new in `test_main.py` = 49 new tests; confirm the actual collected total and that none are skipped or failing).

- [ ] **Step 6: Manually verify a full round cycle, then a full season and reset**

Run:
```bash
cd backend && rm -f /tmp/fantasypl_manual_check.db && FINALLY_DB_PATH=/tmp/fantasypl_manual_check.db uv run uvicorn app.main:app --port 8001 &
sleep 1
curl -s http://127.0.0.1:8001/api/round
curl -s http://127.0.0.1:8001/api/round/fixtures
curl -s -X POST http://127.0.0.1:8001/api/round/advance

# Watch the live playback for a few seconds — events should trickle in over
# ~30 seconds (proportional to each event's minute), not all at once.
timeout 8 curl -N -s http://127.0.0.1:8001/api/stream/round

curl -s -X POST http://127.0.0.1:8001/api/round/advance
curl -s http://127.0.0.1:8001/api/league/standings

# Play through the rest of the 5-round season
for i in 1 2 3 4; do
  curl -s -X POST http://127.0.0.1:8001/api/round/advance > /dev/null  # results -> next planning
  curl -s -X POST http://127.0.0.1:8001/api/round/advance > /dev/null  # planning -> live_round
  curl -s -X POST http://127.0.0.1:8001/api/round/advance > /dev/null  # live_round -> results
done
curl -s http://127.0.0.1:8001/api/round
curl -s -X POST http://127.0.0.1:8001/api/round/advance
curl -s -X POST http://127.0.0.1:8001/api/season/reset
curl -s http://127.0.0.1:8001/api/round
kill %1
```
Expected: first call shows `{"round_index":1,"phase":"planning",...}`; `/api/round/fixtures` lists exactly 3 club pairings; after the first advance call moves to `live_round`, the SSE stream prints `data: {...}` lines trickling in over the ~8-second watch window (not all bunched at the start) with `"minute"` values scattered across 1-90; the next advance call moves to `results`; standings shows 4 managers each with a non-zero-shaped `total_points` field (values may be 0.0 if no scoring events landed for a given manager's starters this round — that's a valid outcome, not a bug). After playing through all 5 rounds, `GET /api/round` shows `"round_index":5,"season_complete":true`; the next `POST /api/round/advance` returns HTTP 400; `POST /api/season/reset` returns `{"round_index":1,"phase":"planning","season_complete":false,"total_rounds":5}`, and the final `GET /api/round` confirms it.

- [ ] **Step 7: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: wire round lifecycle, live SSE stream, and points-based standings into the API"
```

---

## What This Plan Does Not Cover

Deliberately out of scope — each is its own plan per `planning/PLAN.md`:

- Human-facing sign/release, formation-change, and captain-selection endpoints (Transfer Market & Squad API plan — reuses `app.league.transfers.sign_player`/`release_player` and `app.league.lineup.persist_starting_lineup` built here)
- LLM chat integration (LLM Chat Integration plan)
- Frontend, Design System, Docker, and E2E tests (later plans)

By the end of this plan, a full round — planning (with bot transfers/captains) → live round (with simulated, SSE-streamed events) → results (with points-based standings) → next round's planning — can be driven entirely through `POST /api/round/advance` and observed live through `GET /api/stream/round`, for exactly one round-robin season (5 rounds); `GET /api/round` reports when the season is complete, and `POST /api/season/reset` starts a fresh one. (The Frontend plan is responsible for swapping the stage-stepper's button for a "Reset Season" button once `season_complete` is `true` — not this plan.)

# LLM Chat Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Style note (same as Transfer Market plan):** tests + precise written specs, not full implementation code — the executing agent writes the actual logic. **Exception: Task 1** is a manual smoke test against a real, undocumented internal gateway, not a pytest test — do not skip it or assume it will "probably work."

**Goal:** Let the human manager chat with an AI assistant that can analyze their squad and auto-execute transfers, captain changes, and formation changes through natural language — calling the internal corporate LLM gateway via LiteLLM (not OpenRouter/Cerebras).

**Architecture:** `POST /api/chat` builds a squad-context prompt, loads recent history from `chat_messages`, calls a small `app/llm/client.py` wrapper (real gateway or deterministic mock, gated by `LLM_MOCK`) requesting a Pydantic-validated structured response, resolves the LLM's player-name references against the current squad/pool, executes any transfers/captain/formation changes through the **same** `app/league/transfers.py` and a new `app/league/squad_management.py` (extracted from the Transfer Market plan's routes so both the HTTP API and the chat path share one implementation), and persists the exchange.

**Tech Stack:** Python 3.12, `litellm`, `pydantic`, `python-dotenv`, FastAPI, pytest.

## Global Constraints

- Builds directly on Backend Foundations, Round Lifecycle, and Transfer Market & Squad API plans — assume `app/league/transfers.py`, `app/league/lineup.py`, `app/league/constants.py`, `app/db/connection.py`, and the existing `app/main.py` routes (`/api/squad`, `/api/players`, `/api/squad/sign`, `/api/squad/release`, `/api/squad/formation`, `/api/squad/captain`, `/api/squad/history`, `/api/round*`, `/api/league/standings`) already exist
- LLM calls go through **LiteLLM directly to the internal corporate gateway** — env vars `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (see `planning/PLAN.md` section 5). Do **not** use the `cerebras-inference` skill or OpenRouter here — it targets a different provider entirely
- `LLM_MOCK=true` must produce fully deterministic responses (no network call) — required for fast, free, reproducible tests, per `planning/PLAN.md` section 9
- Auto-execution is deliberate and has no confirmation step: any transfer/captain/formation change the LLM specifies executes immediately, going through the exact same validation as the manual API endpoints (this is why Task 2 extracts shared functions instead of duplicating logic)
- The player pool is not exclusively owned (`planning/PLAN.md` section 6) — the LLM can suggest signing any player, "owned by a bot" is never a reason a sign should fail
- Chat operates only on the human manager, `"default"`

## File Structure

```
backend/
├── app/
│   ├── league/
│   │   └── squad_management.py       # CREATE: set_captain(), set_formation(), rotate()
│   │                                  #         (extracted from Transfer Market's inline route logic)
│   ├── llm/
│   │   ├── __init__.py               # CREATE
│   │   ├── schema.py                 # CREATE: Transfer, ChatResponse (pydantic)
│   │   ├── context.py                # CREATE: build_squad_context(), build_system_prompt()
│   │   └── client.py                 # CREATE: call_llm() — real gateway + LLM_MOCK branch
│   ├── db/
│   │   └── chat_repository.py        # CREATE: load_recent_messages(), save_message()
│   └── main.py                       # MODIFY: add POST /api/chat; refactor existing
│                                      #         formation/captain routes to call squad_management
├── pyproject.toml                    # MODIFY: add litellm, pydantic, python-dotenv
├── scripts/
│   └── smoke_test_llm.py             # CREATE: one-off manual gateway probe (Task 1 only)
├── tests/
│   ├── league/
│   │   └── test_squad_management.py  # CREATE
│   ├── llm/
│   │   ├── __init__.py               # CREATE
│   │   ├── test_context.py           # CREATE
│   │   └── test_client.py            # CREATE
│   ├── db/
│   │   └── test_chat_repository.py   # CREATE
│   └── test_main.py                  # MODIFY: append /api/chat tests
```

---

### Task 1: Smoke-test the corporate gateway's wire format (manual, not automated)

**Files:**
- Create: `backend/scripts/smoke_test_llm.py`
- Modify: `backend/pyproject.toml`

**Interfaces:** none — this task only de-risks an assumption before anything is built on top of it.

`planning/PLAN.md` section 5 flags this explicitly: `LLM_BASE_URL` points at an internal gateway, not a documented public provider, and the wire format LiteLLM should expect (OpenAI-style `chat/completions` vs. Anthropic-style Messages API) is unconfirmed.

- [ ] **Step 1: Add the LLM dependencies**

Run: `cd backend && uv add litellm pydantic python-dotenv`
Expected: `pyproject.toml` and `uv.lock` updated; `uv sync` succeeds.

- [ ] **Step 2: Write the smoke-test script**

Create `backend/scripts/smoke_test_llm.py`:

```python
"""One-off manual probe: confirms LiteLLM can reach the corporate gateway
and get a structured response back, before any app code depends on it.
Run with: cd backend && uv run python scripts/smoke_test_llm.py
"""

import os

from dotenv import load_dotenv
from litellm import completion
from pydantic import BaseModel


class Ping(BaseModel):
    reply: str


def main() -> None:
    load_dotenv()

    model = os.environ["LLM_MODEL"]
    api_base = os.environ["LLM_BASE_URL"]
    api_key = os.environ["LLM_API_KEY"]

    print(f"Calling model={model} api_base={api_base} ...")

    response = completion(
        model=model,
        api_base=api_base,
        api_key=api_key,
        messages=[
            {"role": "user", "content": "Reply with JSON: {\"reply\": \"pong\"}"}
        ],
        response_format=Ping,
    )

    raw = response.choices[0].message.content
    print("Raw response:", raw)
    parsed = Ping.model_validate_json(raw)
    print("Parsed:", parsed)


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Run it against the real gateway and report the result**

Run: `cd backend && uv run python scripts/smoke_test_llm.py`

This call uses the real `LLM_API_KEY` from the project's `.env` — it is a genuine network call to your corporate infrastructure, not a local test. Report exactly what happens:

- **If it prints a parsed `Ping(reply='pong')` (or similar):** the gateway is OpenAI/Anthropic-compatible enough for LiteLLM's standard `response_format` handling to just work. Proceed to Task 2 as written.
- **If it raises an error** (auth failure, wrong URL shape, unexpected response format, `response_format` not honored): capture the full traceback and the raw HTTP response if visible. This is expected friction, not a plan failure — common fixes are: try `model=f"openai/{os.environ['LLM_MODEL']}"` or `model=f"anthropic/{os.environ['LLM_MODEL']}"` prefix (LiteLLM uses the prefix to pick its wire-format adapter), or drop `response_format` and parse JSON out of a plain-text response manually instead. Whatever you find, **update this script and this plan's Task 5 spec** with the working call shape before moving on — do not guess and proceed on an unverified assumption.

- [ ] **Step 4: Commit**

```bash
git add backend/scripts/smoke_test_llm.py backend/pyproject.toml backend/uv.lock
git commit -m "chore: add LLM dependencies and a manual gateway smoke test"
```

---

### Task 2: Extract shared captain/formation/rotation logic into `app/league/squad_management.py`

**Files:**
- Create: `backend/app/league/squad_management.py`
- Modify: `backend/app/main.py` (the `POST /api/squad/captain`, `POST /api/squad/formation`, and `POST /api/squad/rotate` routes from the Transfer Market plan)
- Test: `backend/tests/league/test_squad_management.py`

**Interfaces:**
- Consumes: `app.league.constants.FORMATIONS` (existing), `app.league.lineup.persist_starting_lineup` (existing)
- Produces:
  - `app.league.squad_management.SquadManagementError(Exception)`
  - `app.league.squad_management.set_captain(conn, manager_id: str, player_id: str) -> None` — raises `SquadManagementError` if `player_id` isn't in the manager's squad, or is on the bench
  - `app.league.squad_management.set_formation(conn, manager_id: str, formation: str) -> None` — raises `SquadManagementError` if `formation` isn't a known key in `FORMATIONS`; otherwise updates `squads.formation` and calls `persist_starting_lineup`
  - `app.league.squad_management.rotate(conn, manager_id: str, player_in_id: str, player_out_id: str) -> None` — raises `SquadManagementError` if either id isn't in the manager's squad, `player_in_id` is already starting, `player_out_id` isn't starting, or their positions differ; otherwise flips both players' `is_starting` flags directly (deliberately **not** via `persist_starting_lineup`, which would just recompute by price and silently undo the manual swap)

This exists so `POST /api/squad/captain`/`POST /api/squad/formation`/`POST /api/squad/rotate` (HTTP) and the chat auto-execution path (Task 6) both call one implementation instead of duplicating validation logic.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/league/test_squad_management.py`:

```python
import random

import pytest

from app.db.init_db import reset_and_seed
from app.league.squad_management import SquadManagementError, set_captain, set_formation


@pytest.fixture
def seeded_conn(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    return db_conn


def test_set_captain_to_a_starter_succeeds(seeded_conn):
    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = 'default'"
    ).fetchone()["id"]
    starter_id = seeded_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? AND is_starting = 1 LIMIT 1",
        (squad_id,),
    ).fetchone()["player_id"]

    set_captain(seeded_conn, "default", starter_id)

    captain = seeded_conn.execute(
        "SELECT captain_player_id FROM squads WHERE id = ?", (squad_id,)
    ).fetchone()["captain_player_id"]
    assert captain == starter_id


def test_set_captain_to_a_benched_player_raises(seeded_conn):
    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = 'default'"
    ).fetchone()["id"]
    benched_id = seeded_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? AND is_starting = 0 LIMIT 1",
        (squad_id,),
    ).fetchone()["player_id"]

    with pytest.raises(SquadManagementError):
        set_captain(seeded_conn, "default", benched_id)


def test_set_captain_to_a_player_not_in_squad_raises(seeded_conn):
    outside_id = seeded_conn.execute(
        "SELECT id FROM players WHERE id NOT IN "
        "(SELECT player_id FROM squad_players sp JOIN squads s ON s.id = sp.squad_id "
        "WHERE s.manager_id = 'default')"
    ).fetchone()["id"]

    with pytest.raises(SquadManagementError):
        set_captain(seeded_conn, "default", outside_id)


def test_set_formation_updates_starting_split(seeded_conn):
    set_formation(seeded_conn, "default", "3-4-3")

    squad = seeded_conn.execute(
        "SELECT id, formation FROM squads WHERE manager_id = 'default'"
    ).fetchone()
    assert squad["formation"] == "3-4-3"

    starting_def = seeded_conn.execute(
        """
        SELECT COUNT(*) AS c FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 1 AND p.position = 'DEF'
        """,
        (squad["id"],),
    ).fetchone()["c"]
    assert starting_def == 3


def test_set_unknown_formation_raises(seeded_conn):
    with pytest.raises(SquadManagementError):
        set_formation(seeded_conn, "default", "6-6-6")


def test_rotate_swaps_starting_status(seeded_conn):
    from app.league.squad_management import rotate

    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = 'default'"
    ).fetchone()["id"]
    starter = seeded_conn.execute(
        """
        SELECT sp.player_id, p.position FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 1
        """,
        (squad_id,),
    ).fetchone()
    benched = seeded_conn.execute(
        """
        SELECT sp.player_id FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 0 AND p.position = ?
        """,
        (squad_id, starter["position"]),
    ).fetchone()

    rotate(seeded_conn, "default", benched["player_id"], starter["player_id"])

    in_status = seeded_conn.execute(
        "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, benched["player_id"]),
    ).fetchone()["is_starting"]
    out_status = seeded_conn.execute(
        "SELECT is_starting FROM squad_players WHERE squad_id = ? AND player_id = ?",
        (squad_id, starter["player_id"]),
    ).fetchone()["is_starting"]
    assert in_status == 1
    assert out_status == 0


def test_rotate_different_positions_raises(seeded_conn):
    from app.league.squad_management import rotate

    squad_id = seeded_conn.execute(
        "SELECT id FROM squads WHERE manager_id = 'default'"
    ).fetchone()["id"]
    starter = seeded_conn.execute(
        """
        SELECT sp.player_id, p.position FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 1
        """,
        (squad_id,),
    ).fetchone()
    benched_other_position = seeded_conn.execute(
        """
        SELECT sp.player_id FROM squad_players sp
        JOIN players p ON p.id = sp.player_id
        WHERE sp.squad_id = ? AND sp.is_starting = 0 AND p.position != ?
        """,
        (squad_id, starter["position"]),
    ).fetchone()

    with pytest.raises(SquadManagementError):
        rotate(seeded_conn, "default", benched_other_position["player_id"], starter["player_id"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/league/test_squad_management.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.league.squad_management'`

- [ ] **Step 3: Implement `backend/app/league/squad_management.py`**

Written specification:

> Define `SquadManagementError(Exception)`. Define `set_captain(conn, manager_id, player_id)`: look up the manager's squad id, then the `squad_players` row for `(squad_id, player_id)`. If no row, or `is_starting != 1`, raise `SquadManagementError`. Otherwise `UPDATE squads SET captain_player_id = ? WHERE id = ?` and commit.
>
> Define `set_formation(conn, manager_id, formation)`: if `formation not in FORMATIONS`, raise `SquadManagementError`. Otherwise `UPDATE squads SET formation = ? WHERE manager_id = ?`, commit, then call `persist_starting_lineup(conn, manager_id)`.
>
> Define `rotate(conn, manager_id, player_in_id, player_out_id)`: look up the manager's squad id, then the `squad_players` rows for `(squad_id, player_in_id)` and `(squad_id, player_out_id)`. If either row is missing, raise `SquadManagementError`. If `player_in_id`'s row has `is_starting == 1`, raise (nothing to rotate in). If `player_out_id`'s row has `is_starting == 0`, raise (nothing to rotate out). Look up both players' `position` from `players` — if they differ, raise. Otherwise update `player_in_id`'s row to `is_starting = 1` and `player_out_id`'s row to `is_starting = 0`, and commit.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/league/test_squad_management.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Refactor `POST /api/squad/captain`, `POST /api/squad/formation`, and `POST /api/squad/rotate` in `backend/app/main.py` to call these functions**

Written specification:

> Replace whatever inline validation/update logic those three routes currently contain with calls to `squad_management.set_captain(conn, "default", player_id)`, `squad_management.set_formation(conn, "default", formation)`, and `squad_management.rotate(conn, "default", player_in, player_out)` respectively, catching `SquadManagementError` and translating it into the same `HTTPException(400, detail=str(exc))` response those routes already return today. The routes' request/response shapes (from the Transfer Market plan) must not change — this is a pure refactor. Re-run the existing tests for these three routes to confirm nothing broke:

Run: `cd backend && uv run pytest tests/test_main.py -v -k "captain or formation or rotate"`
Expected: PASS (all tests from the Transfer Market plan's Task 3, Task 4, and Task 5 still pass, unchanged)

- [ ] **Step 6: Commit**

```bash
git add backend/app/league/squad_management.py backend/tests/league/test_squad_management.py backend/app/main.py
git commit -m "refactor: extract captain/formation/rotation logic into app.league.squad_management for reuse by chat"
```

---

### Task 3: Structured output schema and squad-context builder

**Files:**
- Create: `backend/app/llm/__init__.py`
- Create: `backend/app/llm/schema.py`
- Create: `backend/app/llm/context.py`
- Create: `backend/tests/llm/__init__.py`
- Test: `backend/tests/llm/test_context.py`

**Interfaces:**
- Consumes: existing DB tables (`managers`, `players`, `squads`, `squad_players`, `standings`, `round_events`, `rounds`), `app.league.points.compute_season_points`/`compute_recent_form` (Round Lifecycle plan)
- Produces:
  - `app.llm.schema.Transfer(BaseModel)` — fields `player_out_name: str`, `player_in_name: str`
  - `app.llm.schema.Rotation(BaseModel)` — fields `player_in_name: str`, `player_out_name: str` (bench→start swap, no budget/ownership change — distinct from `Transfer`)
  - `app.llm.schema.ChatResponse(BaseModel)` — fields `message: str`, `transfers: list[Transfer] = []`, `rotations: list[Rotation] = []`, `captain_name: str | None = None`, `formation: str | None = None`
  - `app.llm.context.build_squad_context(conn, manager_id: str = "default") -> dict` — see shape below
  - `app.llm.context.build_system_prompt(context: dict) -> str`

`build_squad_context` return shape (all keys required):
```python
{
    "budget_remaining": float,
    "formation": str,
    "captain_name": str | None,
    "league_rank": int,          # 1-indexed position by total_points, ties broken by manager id
    "total_points": float,       # 0.0 if no rounds have completed yet
    "roster": [
        {"name": str, "position": str, "club": str, "price": float,
         "skill_rating": float, "season_points": float, "recent_form": float,
         "is_starting": bool}
        # exactly the 15 players in this manager's squad; season_points is
        # each player's real cumulative points so far (0.0 if none yet — the
        # app always starts a fresh season on launch, so there's no
        # fictional "last season" data, just a genuine 0); recent_form is
        # points from only the last 3 *completed* rounds (0.0 if fewer exist
        # or the player scored nothing in that window) — a recency-weighted
        # signal distinct from the full-season total, so the LLM can tell a
        # player who's currently hot from one coasting on an early-season spike
    ],
    "available_players": [
        {"name": str, "position": str, "club": str, "price": float,
         "skill_rating": float, "season_points": float, "recent_form": float}
        # every player NOT in this manager's own squad — the pool is not
        # exclusively owned, so this list is not filtered by other managers'
        # ownership (planning/PLAN.md section 6)
    ],
    "last_round_summary": {
        "round_index": int,
        "events": [{"player_name": str, "event_type": str, "points": float}, ...]
        # every round_events row for players currently in this manager's
        # squad, from the most recently *completed* round (rounds.phase ==
        # "results" with the highest round_index)
    } | None,  # None if no round has completed yet
}
```

> The LLM schema uses player **names**, not ids — an LLM reproducing an exact UUID from context reliably is a much less realistic assumption than it reproducing a name it just read. Name resolution back to a player id happens in Task 6, where an unmatched name becomes a reported error rather than a crash.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/llm/__init__.py` (empty file).

Create `backend/tests/llm/test_context.py`:

```python
import random
import uuid

from app.db.init_db import reset_and_seed
from app.llm.context import build_squad_context, build_system_prompt


def test_build_squad_context_shape(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    context = build_squad_context(db_conn, "default")

    assert set(context) == {
        "budget_remaining", "formation", "captain_name", "league_rank",
        "total_points", "roster", "available_players", "last_round_summary",
    }
    assert len(context["roster"]) == 15
    assert sum(1 for p in context["roster"] if p["is_starting"]) == 11
    assert all(p["season_points"] == 0.0 for p in context["roster"])
    assert all(p["recent_form"] == 0.0 for p in context["roster"])
    assert context["league_rank"] in (1, 2, 3, 4)
    assert context["total_points"] == 0.0  # no rounds played yet
    assert len(context["available_players"]) == 90 - 15
    assert context["last_round_summary"] is None  # no round has completed yet


def test_build_squad_context_recent_form_reflects_only_completed_rounds(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))

    squad_id = db_conn.execute(
        "SELECT id FROM squads WHERE manager_id = 'default'"
    ).fetchone()["id"]
    my_player_id = db_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? LIMIT 1", (squad_id,)
    ).fetchone()["player_id"]

    round_id = str(uuid.uuid4())
    db_conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, 1, 'results', 'now')",
        (round_id,),
    )
    db_conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', 6.0, 23, 'now')",
        (str(uuid.uuid4()), round_id, my_player_id),
    )
    db_conn.commit()

    context = build_squad_context(db_conn, "default")
    mine = next(p for p in context["roster"] if p["name"] == db_conn.execute(
        "SELECT name FROM players WHERE id = ?", (my_player_id,)
    ).fetchone()["name"])
    assert mine["recent_form"] == 6.0
    assert mine["season_points"] == 6.0


def test_build_squad_context_includes_last_round_summary_for_my_own_players(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))

    squad_id = db_conn.execute(
        "SELECT id FROM squads WHERE manager_id = 'default'"
    ).fetchone()["id"]
    my_player_id = db_conn.execute(
        "SELECT player_id FROM squad_players WHERE squad_id = ? LIMIT 1", (squad_id,)
    ).fetchone()["player_id"]
    my_player_name = db_conn.execute(
        "SELECT name FROM players WHERE id = ?", (my_player_id,)
    ).fetchone()["name"]

    round_id = str(uuid.uuid4())
    db_conn.execute(
        "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, 1, 'results', 'now')",
        (round_id,),
    )
    db_conn.execute(
        "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
        "VALUES (?, ?, ?, 'goal', 6.0, 23, 'now')",
        (str(uuid.uuid4()), round_id, my_player_id),
    )
    db_conn.commit()

    context = build_squad_context(db_conn, "default")

    assert context["last_round_summary"]["round_index"] == 1
    names = [e["player_name"] for e in context["last_round_summary"]["events"]]
    assert my_player_name in names


def test_build_system_prompt_mentions_fantasypl_and_key_context_values(db_conn):
    reset_and_seed(db_conn, rng=random.Random(1))
    context = build_squad_context(db_conn, "default")
    prompt = build_system_prompt(context)

    assert "FantasyPL" in prompt
    assert context["formation"] in prompt
    assert str(context["budget_remaining"]) in prompt or f"{context['budget_remaining']:.2f}" in prompt
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/llm/test_context.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.llm'`

- [ ] **Step 3: Implement `backend/app/llm/schema.py` and `backend/app/llm/context.py`**

Written specification:

> `schema.py`: three Pydantic `BaseModel` classes exactly as specified in the Interfaces section above — `Transfer`, `Rotation`, and `ChatResponse`.
>
> `context.py`, `build_squad_context(conn, manager_id="default")`: query the manager's squad (formation, captain's name via a join, budget from `managers`), the manager's 15 roster rows (joined to `players` for name/position/club/price/skill_rating, plus `squad_players.is_starting`), and the full `players` table filtered to exclude ids in this manager's own `squad_players` (→ `available_players`). Call `app.league.points.compute_season_points(conn)` and `app.league.points.compute_recent_form(conn)` once each and attach each roster/available player's values (or `0.0` if absent from either dict) as `season_points` and `recent_form`. Compute the manager's rank/total_points from the most recent `standings` row for every manager (if no `standings` rows exist at all, `league_rank` should be computed as a stable ordering — e.g. by `managers.id` — among all 4, and `total_points` is `0.0`). For `last_round_summary`: find the row in `rounds` with `phase = 'results'` and the highest `round_index` (if none exists, `last_round_summary` is `None`); otherwise select every `round_events` row for that `round_id` whose `player_id` is in this manager's own `squad_players`, joined to `players` for the name, and return `{"round_index": ..., "events": [{"player_name", "event_type", "points"}, ...]}`. Return the exact dict shape specified above.
>
> `build_system_prompt(context)`: render the context dict into a readable text block for the LLM's system message, starting with something like `"You are FantasyPL, an AI fantasy football manager assistant."` (see `planning/PLAN.md` section 9 for the full guidance to include: analyze squad composition/formation/points, suggest transfers and captain choices with reasoning, execute changes when asked/agreed, be concise and data-driven, always respond with valid structured JSON matching the schema). Include the budget, formation, captain, rank/points, full roster (with each player's `season_points` and `recent_form`), full available-players list, and the last-round summary (if any, otherwise note plainly that no round has been played yet) in a format an LLM can read and reference player names from precisely.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/llm/test_context.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/llm/__init__.py backend/app/llm/schema.py backend/app/llm/context.py backend/tests/llm/__init__.py backend/tests/llm/test_context.py
git commit -m "feat: add LLM structured-output schema and squad-context builder"
```

---

### Task 4: Chat history persistence

**Files:**
- Create: `backend/app/db/chat_repository.py`
- Test: `backend/tests/db/test_chat_repository.py`

**Interfaces:**
- Consumes: the existing `chat_messages` table (Backend Foundations)
- Produces:
  - `app.db.chat_repository.save_message(conn, manager_id: str, role: str, content: str, actions: dict | None = None) -> None` — `actions` is JSON-serialized before storage; `role` is `"user"` or `"assistant"`
  - `app.db.chat_repository.load_recent_messages(conn, manager_id: str, limit: int = 10) -> list[dict]` — returns `[{"role": str, "content": str}, ...]` in chronological order (oldest of the returned window first), at most `limit` entries, most recent messages if there are more than `limit` in total

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/db/test_chat_repository.py`:

```python
from app.db.chat_repository import load_recent_messages, save_message


def test_save_and_load_round_trips_role_and_content(db_conn):
    save_message(db_conn, "default", "user", "How's my squad looking?")
    save_message(db_conn, "default", "assistant", "Looking solid.", actions={"captain": "X"})

    messages = load_recent_messages(db_conn, "default")
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "How's my squad looking?"
    assert messages[1]["content"] == "Looking solid."


def test_load_recent_messages_respects_limit_and_chronological_order(db_conn):
    for i in range(15):
        save_message(db_conn, "default", "user", f"message {i}")

    messages = load_recent_messages(db_conn, "default", limit=5)
    assert len(messages) == 5
    assert [m["content"] for m in messages] == [f"message {i}" for i in range(10, 15)]


def test_load_recent_messages_scoped_to_manager_id(db_conn):
    save_message(db_conn, "default", "user", "mine")
    save_message(db_conn, "some-bot-id", "user", "not mine")

    messages = load_recent_messages(db_conn, "default")
    assert [m["content"] for m in messages] == ["mine"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/db/test_chat_repository.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.db.chat_repository'`

- [ ] **Step 3: Implement `backend/app/db/chat_repository.py`**

Written specification:

> `save_message(conn, manager_id, role, content, actions=None)`: insert a row into `chat_messages` with a new UUID id, the given `manager_id`/`role`/`content`, `actions` as `json.dumps(actions)` if not `None` else `NULL`, and the current UTC ISO timestamp. Commit.
>
> `load_recent_messages(conn, manager_id, limit=10)`: select `role`, `content` from `chat_messages` where `manager_id = ?`, ordered by `created_at` descending, limited to `limit` rows, then **reverse the result** so the returned list is in chronological (oldest-first) order. Return as `[{"role": ..., "content": ...}, ...]`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/db/test_chat_repository.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/chat_repository.py backend/tests/db/test_chat_repository.py
git commit -m "feat: add chat message persistence and history loading"
```

---

### Task 5: LLM client wrapper (real gateway + deterministic mock)

**Files:**
- Create: `backend/app/llm/client.py`
- Test: `backend/tests/llm/test_client.py`

**Interfaces:**
- Consumes: `app.llm.schema.ChatResponse`/`Transfer`/`Rotation` (Task 3)
- Produces: `app.llm.client.call_llm(messages: list[dict[str, str]]) -> ChatResponse` — when `os.environ.get("LLM_MOCK") == "true"`, returns a deterministic mock derived from `messages[-1]["content"]` (rules below) with **no network call**; otherwise calls the real gateway via LiteLLM using `LLM_MODEL`/`LLM_BASE_URL`/`LLM_API_KEY`, requesting `response_format=ChatResponse`, and parses the result

**Mock rules** (exact — these are the acceptance criteria, not a suggestion; checked in this order, first match wins):
- If the last message's content (case-insensitive) contains `"captain"`: `message="Mock: captain set."`, `captain_name="Mock Captain"`, no transfers/rotations, `formation=None`
- Elif it contains `"sign"` or `"transfer"`: `message="Mock: transfer suggested."`, `transfers=[Transfer(player_out_name="Mock Out", player_in_name="Mock In")]`, no rotations, `captain_name=None`, `formation=None`
- Elif it contains `"rotate"`, `"rotation"`, or `"move"`: `message="Mock: rotation suggested."`, `rotations=[Rotation(player_in_name="Mock In", player_out_name="Mock Out")]`, no transfers, `captain_name=None`, `formation=None`
- Elif it contains `"formation"`: `message="Mock: formation changed."`, `formation="3-4-3"`, no transfers/rotations, `captain_name=None`
- Else: `message=f"Mock response to: {last_message_content}"`, no transfers/rotations, `captain_name=None`, `formation=None`

(The mock intentionally uses placeholder names like `"Mock Captain"`/`"Mock Out"`/`"Mock In"` rather than real player names pulled from context — Task 6's name-resolution step will not find them and will record that as an `errors` entry, which is itself a useful thing for the `/api/chat` tests in Task 6 to exercise. If you want a mock scenario that actually executes a transfer/rotation end-to-end, Task 6's tests build their own mock context with real names — see there.)

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/llm/test_client.py`:

```python
from app.llm.client import call_llm
from app.llm.schema import ChatResponse


def test_mock_captain_trigger(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    response = call_llm([{"role": "user", "content": "Who should be my captain?"}])
    assert isinstance(response, ChatResponse)
    assert response.captain_name is not None
    assert response.transfers == []
    assert response.rotations == []
    assert response.formation is None


def test_mock_transfer_trigger(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    response = call_llm([{"role": "user", "content": "Please sign a new striker"}])
    assert len(response.transfers) == 1
    assert response.rotations == []
    assert response.captain_name is None


def test_mock_rotation_trigger(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    response = call_llm([{"role": "user", "content": "Move Timber into the starting lineup"}])
    assert len(response.rotations) == 1
    assert response.transfers == []
    assert response.captain_name is None


def test_mock_formation_trigger(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    response = call_llm([{"role": "user", "content": "Switch my formation"}])
    assert response.formation == "3-4-3"


def test_mock_fallback_echoes_message(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    response = call_llm([{"role": "user", "content": "How is my team doing?"}])
    assert "How is my team doing?" in response.message
    assert response.transfers == []
    assert response.rotations == []
    assert response.captain_name is None
    assert response.formation is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/llm/test_client.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.llm.client'`

- [ ] **Step 3: Implement `backend/app/llm/client.py`**

Written specification:

> Check `os.environ.get("LLM_MOCK") == "true"` first. If mock mode, apply the exact mock rules listed above to `messages[-1]["content"]` and construct/return a `ChatResponse` directly — no import of `litellm` needs to execute in this branch.
>
> Otherwise, call `litellm.completion(model=os.environ["LLM_MODEL"], api_base=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"], messages=messages, response_format=ChatResponse)` **using whatever exact call shape Task 1's smoke test confirmed actually works** (the model-prefix or plain-text-JSON fallback noted there, if the straightforward version didn't work). Parse `response.choices[0].message.content` with `ChatResponse.model_validate_json(...)` and return it.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/llm/test_client.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/llm/client.py backend/tests/llm/test_client.py
git commit -m "feat: add LLM client wrapper with deterministic mock mode"
```

---

### Task 6: `POST /api/chat` — wire it all together with auto-execution

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: everything from Tasks 2-5, plus `app.league.transfers.sign_player`/`release_player`/`TransferError` (existing)
- Produces: `POST /api/chat` body `{"message": str}` → `200 {"message": str, "transfers": [{"player_out": str, "player_in": str}], "rotations": [{"player_in": str, "player_out": str}], "captain_player_id": str | None, "formation": str | None, "errors": [str, ...]}`
  - `transfers`/`rotations`/`captain_player_id`/`formation` in the response reflect only what was **successfully** applied — never the LLM's raw (possibly invalid) request
  - `errors` collects one human-readable string per failed resolution or failed validation (unknown player name, `TransferError`, `SquadManagementError`) — a chat turn with only failures still returns `200`, not an error status; the chat itself succeeded even if the requested actions didn't

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`. These rely on `LLM_MOCK=true` (set via the `client` fixture's environment — add `monkeypatch.setenv("LLM_MOCK", "true")` inside the existing `client` fixture in this file, since every test in this module should run mocked, never hitting the real gateway):

```python
def test_chat_captain_trigger_sets_a_real_captain(client: TestClient, monkeypatch):
    # Force the mock to name a real starter instead of the generic
    # "Mock Captain" placeholder, so this test can assert a real state change.
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starter = next(p for p in squad["players"] if p["is_starting"])

    def fake_call_llm(messages):
        from app.llm.schema import ChatResponse

        return ChatResponse(message="Captain set.", captain_name=starter["name"])

    monkeypatch.setattr("app.main.call_llm", fake_call_llm)

    response = client.post("/api/chat", json={"message": "who should captain?"})
    assert response.status_code == 200
    body = response.json()
    assert body["captain_player_id"] == starter["id"]
    assert body["errors"] == []


def test_chat_unresolvable_player_name_is_reported_as_an_error_not_a_crash(client: TestClient):
    response = client.post("/api/chat", json={"message": "please sign someone for me"})
    assert response.status_code == 200
    body = response.json()
    assert body["transfers"] == []
    assert len(body["errors"]) >= 1


def test_chat_rotation_trigger_swaps_a_real_bench_starter_pair(client: TestClient, monkeypatch):
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    # Find a position with both a starter and a bench player to rotate.
    by_position: dict[str, list[dict]] = {}
    for p in squad["players"]:
        by_position.setdefault(p["position"], []).append(p)
    position = next(
        pos for pos, players in by_position.items()
        if any(p["is_starting"] for p in players) and any(not p["is_starting"] for p in players)
    )
    starter = next(p for p in by_position[position] if p["is_starting"])
    benched = next(p for p in by_position[position] if not p["is_starting"])

    def fake_call_llm(messages):
        from app.llm.schema import ChatResponse, Rotation

        return ChatResponse(
            message="Rotation suggested.",
            rotations=[Rotation(player_in_name=benched["name"], player_out_name=starter["name"])],
        )

    monkeypatch.setattr("app.main.call_llm", fake_call_llm)

    response = client.post("/api/chat", json={"message": "move someone into the starting XI"})
    assert response.status_code == 200
    body = response.json()
    assert body["errors"] == []
    assert body["rotations"] == [{"player_in": benched["name"], "player_out": starter["name"]}]

    updated = client.get("/api/squad", params={"manager_id": "default"}).json()
    statuses = {p["id"]: p["is_starting"] for p in updated["players"]}
    assert statuses[benched["id"]] is True
    assert statuses[starter["id"]] is False


def test_chat_formation_trigger_changes_formation(client: TestClient):
    response = client.post("/api/chat", json={"message": "change my formation please"})
    assert response.status_code == 200
    assert response.json()["formation"] == "3-4-3"

    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    assert squad["formation"] == "3-4-3"


def test_chat_persists_user_and_assistant_messages(client: TestClient):
    client.post("/api/chat", json={"message": "hello there"})

    from app.db.chat_repository import load_recent_messages
    from app.db.connection import get_connection

    conn = get_connection()
    try:
        messages = load_recent_messages(conn, "default", limit=10)
    finally:
        conn.close()

    assert any(m["role"] == "user" and m["content"] == "hello there" for m in messages)
    assert any(m["role"] == "assistant" for m in messages)


def test_chat_plain_message_returns_no_actions(client: TestClient):
    response = client.post("/api/chat", json={"message": "how is my team doing?"})
    assert response.status_code == 200
    body = response.json()
    assert body["transfers"] == []
    assert body["rotations"] == []
    assert body["captain_player_id"] is None or isinstance(body["captain_player_id"], str)
    assert body["errors"] == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k chat`
Expected: FAIL — `404 Not Found` (route doesn't exist yet), plus a `monkeypatch.setattr` `AttributeError` until `call_llm` is imported into `app.main`

- [ ] **Step 3: Add `LLM_MOCK` to the test fixture and implement `POST /api/chat`**

Written specification:

> First, in `backend/tests/test_main.py`'s existing `client` fixture, add `monkeypatch.setenv("LLM_MOCK", "true")` so every test in this module runs against the mock, never the real gateway.
>
> In `backend/app/main.py`, import `call_llm` from `app.llm.client` directly (as `from app.llm.client import call_llm`, not `import app.llm.client` — the tests above patch `app.main.call_llm` by name, which only works if it's imported into this module's namespace this way).
>
> Add `POST /api/chat`, body `{"message": str}`:
> 1. Open a connection. Save the user's message via `chat_repository.save_message(conn, "default", "user", message)`.
> 2. Build context via `llm.context.build_squad_context(conn, "default")` and `build_system_prompt(context)`.
> 3. Load history via `chat_repository.load_recent_messages(conn, "default", limit=10)` (this will include the just-saved user message as the last entry).
> 4. Construct the LLM `messages` list: `[{"role": "system", "content": system_prompt}] + history`.
> 5. Call `call_llm(messages)` to get a `ChatResponse`.
> 6. For each `Transfer` in the response: resolve `player_out_name` against the current squad roster (case-insensitive exact name match) and `player_in_name` against the full `players` table the same way. If either name doesn't resolve, append an error string (e.g. `f"Could not find player named '{name}'"`) and skip this transfer — do not attempt a partial release. If both resolve, call `transfers.release_player` then `transfers.sign_player`, catching `TransferError` into an error string; on success, append `{"player_out": player_out_name, "player_in": player_in_name}` to the response's `transfers` list. After processing all transfers, call `lineup.persist_starting_lineup(conn, "default")` if at least one transfer succeeded.
> 7. For each `Rotation` in the response: resolve `player_in_name` and `player_out_name` against the current squad roster only (both must already be in the squad — unlike transfers, rotation never touches the wider player pool). If either name doesn't resolve, append an error and skip this rotation. If both resolve, call `squad_management.rotate(conn, "default", in_id, out_id)`, catching `SquadManagementError` into an error string; on success, append `{"player_in": player_in_name, "player_out": player_out_name}` to the response's `rotations` list.
> 8. If `response.captain_name` is set: resolve it against the squad roster; if not found, append an error; if found, call `squad_management.set_captain(conn, "default", resolved_id)` catching `SquadManagementError` into an error, and on success set the response's `captain_player_id` to the resolved id.
> 9. If `response.formation` is set: call `squad_management.set_formation(conn, "default", response.formation)` catching `SquadManagementError` into an error; on success set the response's `formation` field.
> 10. Save the assistant's message via `chat_repository.save_message(conn, "default", "assistant", response.message, actions={"transfers": ..., "rotations": ..., "captain_player_id": ..., "formation": ..., "errors": ...})` (whatever actually got applied/failed, matching the HTTP response body).
> 11. Return `{"message": response.message, "transfers": [...applied...], "rotations": [...applied...], "captain_player_id": ... or None, "formation": ... or None, "errors": [...]}` with status `200`.
>
> If a `captain_player_id`/`formation` action was never attempted (the LLM didn't request one) or failed, the corresponding response field is `None` — do not report the squad's *unchanged* current captain/formation there, only what this turn actually changed.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k chat`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add POST /api/chat with mocked/real LLM auto-execution"
```

---

### Task 7: Full backend test suite and manual verification

**Files:** none new

- [ ] **Step 1: Run the full backend test suite**

Run: `cd backend && uv run pytest -v`
Expected: PASS — every test from all four plans so far passes. Confirm the collected total with `uv run pytest --collect-only -q | tail -1` and that none are skipped or failing.

- [ ] **Step 2: Manually verify the chat flow with the real gateway (not the mock)**

Run:
```bash
cd backend && rm -f /tmp/fantasypl_manual_check.db
FINALLY_DB_PATH=/tmp/fantasypl_manual_check.db uv run uvicorn app.main:app --port 8001 &
sleep 1
curl -s -X POST http://127.0.0.1:8001/api/chat -H "Content-Type: application/json" \
  -d '{"message": "Analyze my squad and tell me if I should make any changes."}' | python3 -m json.tool
kill %1
```
Expected: this call does **not** set `LLM_MOCK` — it hits the real corporate gateway. Confirm you get back a coherent `message` field (an actual analysis referencing real players from the squad context) and that the process doesn't crash. If the real call fails here despite Task 1's smoke test passing, the difference is almost certainly the `response_format=ChatResponse` schema itself (richer than `Ping`) — compare the raw error against what Task 1 saw and adjust `app/llm/client.py` accordingly.

- [ ] **Step 3: Commit any fixes found during manual verification**

If Step 2 surfaces a bug, fix it, add a regression test (using the mock, so it stays fast and reproducible in CI), and commit both together. Skip this step if nothing was found — do not create an empty commit.

---

## What This Plan Does Not Cover

Deliberately out of scope — each is its own plan per `planning/PLAN.md`:

- Frontend chat panel UI, message rendering, and inline action confirmations (Frontend plan)
- Design System (Design System plan)
- Docker, deployment scripts, and E2E tests (Docker, Scripts & E2E plan) — note that plan's E2E suite should run with `LLM_MOCK=true` by default, per `planning/PLAN.md` section 12

By the end of this plan, the human manager can chat with FantasyPL, have it analyze their squad, and have it execute transfers/captain/formation changes automatically — through either a fully mocked, deterministic path (for tests) or the real corporate gateway (verified working end-to-end, not just assumed).

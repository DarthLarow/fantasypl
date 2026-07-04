# Backend — Developer Guide

## Project Setup

```bash
cd backend
uv sync --extra dev   # Install all dependencies including test/lint tools
```

## Where Things Live

- **`app/db/`** — `connection.py` (SQLite connection + path resolution), `schema.py` (`SCHEMA_SQL`, `create_schema`), `init_db.py` (`reset_and_seed` — wipes and rebuilds the whole league on every app startup; see `planning/PLAN.md` section 7 for why there's no cross-restart persistence)
- **`app/league/`** — pure domain logic, no FastAPI dependency: `models.py`, `constants.py` (squad quotas, formations, bot roster), `seed_players.py` (curated player pool), `draft.py` (bot drafting heuristics), `fixtures.py` (round-robin schedule), `lineup.py` (starting-lineup computation), `transfers.py`/`squad_management.py` (sign/release/formation/captain/rotate), `simulation.py` (match-event generation), `points.py` (season points / recent form), `standings.py`, `bot_manager.py`, `round_lifecycle.py` (the round state machine)
- **`app/llm/`** — `schema.py` (structured output types), `context.py` (squad-context builder for prompts), `client.py` (LiteLLM call + mock mode)
- **`app/live/`** — `event_bus.py` (in-process pub/sub for the live round SSE stream)
- **`app/main.py`** — every `/api/*` route; see `planning/PLAN.md` section 8 for the full endpoint list

## Running Tests

```bash
uv run --extra dev pytest -v              # All tests
uv run --extra dev pytest --cov=app       # With coverage
uv run --extra dev ruff check app/ tests/ # Lint
```

## Manual Smoke Test

```bash
FINALLY_DB_PATH=/tmp/fantasypl_manual.db uv run uvicorn app.main:app --port 8001
```

Then `curl http://127.0.0.1:8001/api/health`, `/api/round`, `/api/squad?manager_id=default`.

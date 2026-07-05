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

```bash
uv sync --extra dev              # Install dependencies
uv run pytest                    # Run all tests
uv run pytest --cov=app --cov-report=html   # With coverage
uv run pytest tests/league/test_draft.py    # A specific file
uv run pytest -v                 # Verbose
```

## Environment Variables

See `planning/PLAN.md` section 5 for the full list (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_MOCK`).

## Development

```bash
uv sync --dev
uv run ruff check .
uv run ruff format .
```

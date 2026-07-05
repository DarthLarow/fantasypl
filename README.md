# FantasyPL — AI Fantasy Football Manager

An AI-powered fantasy football manager: draft a real Premier League squad, compete against three AI rival managers across a simulated season, watch matches play out live, and chat with an assistant that can manage your squad for you.

Built entirely by coding agents as a capstone project for an agentic AI coding course.

## Features

- **Draft and manage a squad** — 15 players, 7 formations, drag-and-drop bench rotation, captain selection
- **Transfer market** — sign/release players, personal watchlist
- **Live rounds** — a full round-robin season (one leg), matches play out over a 30-second live window with real-time scoring
- **Three AI rival managers** — each with a distinct drafting/transfer strategy
- **AI chat assistant** — analyzes your squad and auto-executes transfers, rotations, captaincy, and formation changes
- **Analytics** — squad heatmap, league standings, points history

## Architecture

Single Docker container serving everything on port 8000:

- **Frontend**: Next.js (static export) with TypeScript and Tailwind CSS
- **Backend**: FastAPI (Python/uv) with SSE streaming
- **Database**: SQLite, reset to a fresh season on every launch
- **AI**: LiteLLM → internal corporate LLM gateway, with structured outputs

## Quick Start

```bash
cp .env.example .env
# Fill in your LLM_BASE_URL / LLM_API_KEY / LLM_MODEL (or set LLM_MOCK=true)

docker build -t fantasypl .
docker run -v fantasypl-data:/app/db -p 8000:8000 --env-file .env fantasypl

# Open http://localhost:8000
```

Or use the provided scripts: `./scripts/start_mac.sh` / `.\scripts\start_windows.ps1`.

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `LLM_BASE_URL` | Yes (unless `LLM_MOCK=true`) | Internal corporate LLM gateway URL |
| `LLM_API_KEY` | Yes (unless `LLM_MOCK=true`) | Corporate gateway API key |
| `LLM_MODEL` | Yes (unless `LLM_MOCK=true`) | Model identifier, e.g. `minimax/minimax-combo-m2.7` |
| `LLM_MOCK` | No | Set `true` for deterministic mock LLM responses (testing) |

## Project Structure

```
fantasypl/
├── frontend/    # Next.js static export
├── backend/     # FastAPI uv project
├── design/      # Design System mockups (visual reference for the frontend)
├── planning/    # Project documentation and agent contracts
├── test/        # Playwright E2E tests
├── db/          # SQLite volume mount (runtime)
└── scripts/     # Start/stop helpers
```

## License

See [LICENSE](LICENSE).

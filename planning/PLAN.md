# FantasyPL — AI Fantasy Football Manager

## Project Specification

## 1. Vision

FantasyPL is a visually stunning AI-powered fantasy football (soccer) manager. Users draft a squad of real Premier League players (2025-26 season), compete against AI-controlled rival managers across a manually-paced simulated season, and chat with an LLM assistant that can analyze the squad and execute transfers or captain choices on the user's behalf. It has its own distinctive visual identity — light, clean, data-rich — with an AI copilot managing the squad alongside the user. (The visual direction itself is deliberately undefined here beyond "light theme" — see the Design System plan, which gives Claude Design room to establish it rather than inheriting a look from elsewhere.)

This is the capstone project for an agentic AI coding course. It is built entirely by Coding Agents demonstrating how orchestrated AI agents can produce a production-quality full-stack application. Agents interact through files in `planning/`.

> **Project history**: this is the second iteration of the course capstone. The first iteration (FinAlly, a stock-trading terminal) built a market-data simulation module before pivoting to this fantasy-football concept. That module is retired but kept as a reference for proven architectural patterns — see `planning/archive/`.

## 2. User Experience

### First Launch

The user runs a single Docker command (or a provided start script). A browser opens to `http://localhost:8000`. No login, no signup. They immediately see:

- An empty squad — 15 open slots shown as placeholder cards on the pitch and bench, ready to be filled from the transfer market (only the 3 AI rival managers are auto-drafted at launch; see section 6)
- $10,000 in virtual transfer budget
- A league table showing the user alongside three named AI rival managers — Micah "Big Spender" Richards, Jamie "The Analyst" Carragher, and Thierry "Balanced" Henry — each with a distinct drafting personality and a pre-drafted 15-player squad (see section 6)
- A stage stepper in the header showing the current phase (starts in **Planning**)
- A light, clean, data-rich visual identity (see the Design System plan)
- An AI chat panel ready to assist

### What the User Can Do

- **Draft and manage a squad** — 15 players (2 GK, 5 DEF, 5 MID, 3 FWD) within a $10,000 budget, drawn from a curated real-player pool
- **Sign and release players** — browse the transfer market, sign a player (adds to squad, deducts budget), release a player (removes from squad, refunds budget); budget and positional quotas are validated on every action
- **Choose a formation** — pick from 7 classic formations (4-4-2, 4-3-3, 3-5-2, 3-4-3, 4-5-1, 5-3-2, 5-4-1); the formation determines how many of each outfield position start vs sit on the bench
- **View the squad on a pitch** — a visual pitch layout showing the starting XI positioned by role (GK/DEF/MID/FWD rows), captain marked with a badge, bench shown as a separate strip
- **Pick a captain** — captain's points count double
- **Control the season's pace manually** — a stage stepper (Planning → Live Round → Results) advanced by a single "Next stage" button; no real-time clock, so a full round takes as long as the user wants
- **Watch a round play out live** — during the Live Round phase, simulated match events (goals, assists, clean sheets, cards, saves) stream in and update points in real time, like a live scoreboard
- **Track the league table** — standings for the user and all AI rival managers, ranked by cumulative points, updated after every round
- **View points history** — a chart of the user's total points over rounds
- **Chat with the AI assistant** — ask for squad analysis, get transfer/captain suggestions, and have the AI execute transfers and set the captain through natural language

### Visual Design

- **Light theme** — beyond that, the palette, type, and overall visual language are intentionally left open here; see the Design System plan, where Claude Design establishes FantasyPL's own look rather than following a template
- **Live event flash**: brief highlight animation when a round event (goal, card, save) affects a player's points, fading over ~500ms via CSS transitions
- **Connection status indicator**: a small colored dot (green = connected, yellow = reconnecting, red = disconnected) visible in the header, reflecting the round-event SSE stream
- **Data-dense layout**: this is a dashboard people will watch during a live round, not a marketing page — every pixel earns its place
- **Responsive but desktop-first**: optimized for wide screens, functional on tablet

### Color Scheme

Not fixed here — the full palette (including any accent/primary/secondary colors) is chosen as part of the Design System plan's Task 1, alongside typography and layout. The only constraint carried into that task is the light theme decision above.

## 3. Architecture Overview

### Single Container, Single Port

```
┌─────────────────────────────────────────────────┐
│  Docker Container (port 8000)                   │
│                                                 │
│  FastAPI (Python/uv)                            │
│  ├── /api/*          REST endpoints             │
│  ├── /api/stream/*   SSE streaming (round events)│
│  └── /*              Static file serving         │
│                      (Next.js export)            │
│                                                 │
│  SQLite database (volume-mounted)               │
│  Background task: gameweek event simulation      │
│                    (active only during Live Round)│
└─────────────────────────────────────────────────┘
```

- **Frontend**: Next.js with TypeScript, built as a static export (`output: 'export'`), served by FastAPI as static files
- **Backend**: FastAPI (Python), managed as a `uv` project
- **Database**: SQLite, single file at `db/fantasypl.db`, volume-mounted for persistence
- **Real-time data**: Server-Sent Events (SSE) — simpler than WebSockets, one-way server→client push, works everywhere
- **AI integration**: LiteLLM → internal corporate LLM gateway, with structured outputs for transfer/captain execution
- **League engine**: a Poisson-process match-event simulator generates goals/assists/cards/saves for a curated real-player pool; no external sports data API involved

### Why These Choices

| Decision | Rationale |
|---|---|
| SSE over WebSockets | One-way push is all we need; simpler, no bidirectional complexity, universal browser support |
| Static Next.js export | Single origin, no CORS issues, one port, one container, simple deployment |
| SQLite over Postgres | No auth = no multi-user = no need for a database server; self-contained, zero config |
| Single Docker container | Students run one command; no docker-compose for production, no service orchestration |
| uv for Python | Fast, modern Python project management; reproducible lockfile; what students should learn |
| Manual stage stepper, no real-time clock | Compresses a real-world gameweek (normally a week apart) into a single controllable step; gives full pacing control for demos and teaching sessions |
| Curated real-player pool over the full league | ~150-200 players from 6-8 well-known clubs keeps seed data maintainable while staying recognizable, instead of ~500 players across all 20 clubs |
| Rule-based AI rival managers over LLM-driven bots | Deterministic, instant, free — avoids added LLM cost/latency per bot per round; still produces varied squads via randomized top-N selection |

---

## 4. Directory Structure

```
fantasypl/
├── frontend/                 # Next.js TypeScript project (static export)
├── backend/                  # FastAPI uv project (Python)
│   ├── app/
│   │   └── league/           # Player pool, squads, formations, round simulation (replaces the retired app/market)
│   └── db/                   # Schema definitions, seed data, migration logic
├── planning/                 # Project-wide documentation for agents
│   ├── PLAN.md               # This document
│   ├── archive/               # Retired FinAlly market-data design docs (reference only)
│   └── ...                   # Additional agent reference docs
├── scripts/
│   ├── start_mac.sh          # Launch Docker container (macOS/Linux)
│   ├── stop_mac.sh           # Stop Docker container (macOS/Linux)
│   ├── start_windows.ps1     # Launch Docker container (Windows PowerShell)
│   └── stop_windows.ps1      # Stop Docker container (Windows PowerShell)
├── test/                     # Playwright E2E tests + docker-compose.test.yml
├── db/                       # Volume mount target (SQLite file lives here at runtime)
│   └── .gitkeep              # Directory exists in repo; fantasypl.db is gitignored
├── Dockerfile                # Multi-stage build (Node → Python)
├── docker-compose.yml        # Optional convenience wrapper
├── .env                      # Environment variables (gitignored, .env.example committed)
└── .gitignore
```

### Key Boundaries

- **`frontend/`** is a self-contained Next.js project. It knows nothing about Python. It talks to the backend via `/api/*` endpoints and `/api/stream/*` SSE endpoints. Internal structure is up to the Frontend Engineer agent.
- **`backend/`** is a self-contained uv project with its own `pyproject.toml`. It owns all server logic including database initialization, schema, seed data, API routes, SSE streaming, the league engine, and LLM integration. Internal structure is up to the Backend/League Engine agents.
- **`backend/app/league/`** replaces the retired `backend/app/market/` module. It owns the player pool, squad/formation rules, round lifecycle, and the match-event simulator. Where practical, it reuses the proven patterns from the retired module (abstract interface, thread-safe cache, SSE stream factory) rather than the stock-market domain logic itself.
- **`backend/db/`** contains schema SQL definitions and seed logic. The backend resets and rebuilds the database on every startup — creating tables and seeding fresh default data (including newly auto-drafted squads for the 3 bot managers; the human manager's squad starts empty — see section 6) every time, regardless of what was there before.
- **`db/`** at the top level is the runtime volume mount point. The SQLite file (`db/fantasypl.db`) is created here by the backend and persists across container restarts via Docker volume.
- **`planning/`** contains project-wide documentation, including this plan. All agents reference files here as the shared contract. `planning/archive/` holds the retired FinAlly design docs, kept only as architectural reference.
- **`test/`** contains Playwright E2E tests and supporting infrastructure (e.g., `docker-compose.test.yml`). Unit tests live within `frontend/` and `backend/` respectively, following each framework's conventions.
- **`scripts/`** contains start/stop scripts that wrap Docker commands.

---

## 5. Environment Variables

```bash
# Required: internal corporate LLM gateway, called via LiteLLM
LLM_BASE_URL=https://ai.groupbwt.dev/v1
LLM_API_KEY=your-corporate-api-key-here
LLM_MODEL=minimax/MiniMax-M3

# Optional: Set to "true" for deterministic mock LLM responses (testing)
LLM_MOCK=false
```

### Behavior

- If `LLM_MOCK=true` → backend returns deterministic mock LLM responses (for E2E tests)
- The backend reads `.env` from the project root (mounted into the container or read via docker `--env-file`)

> **Open item to validate early during implementation**: `LLM_BASE_URL` points at an internal gateway, not a documented public provider. Confirm with a single smoke-test call (via `litellm.completion(model=LLM_MODEL, api_base=LLM_BASE_URL, api_key=LLM_API_KEY, ...)`) that the wire format LiteLLM expects (OpenAI-style vs Anthropic-style) matches what the gateway serves, before building the full chat flow on top of it. This gateway is unrelated to the `ANTHROPIC_*` environment variables used to point the Claude Code CLI itself at the same corporate proxy — those configure the coding tool, not this application.

---

## 6. League Engine

### Player Pool (Seed Data)

- A curated, static seed of real Premier League players for the 2025-26 season, limited to 6-8 well-known clubs (~150-200 players) rather than the full 20-club league — recognizable stars, maintainable dataset.
- Each player record: id, name, position (`GK`/`DEF`/`MID`/`FWD`), club, price, and a skill rating that drives event probability in the simulator.
- **The pool is not exclusively owned.** Every manager (human and each bot) drafts and transfers independently from the same full pool — the same real player can appear on multiple managers' squads at once. There is no shared scarcity to race for; competition instead comes entirely from each manager's differing approach to squad-building (the human's own choices or LLM advice; each bot's persona-driven heuristic — see "AI Rival Managers" below). This mirrors the original project's market, where any user could hold the same stock as anyone else — the game is about picking well, not about locking up a scarce resource before a rival does.

### Round Lifecycle (Manual Stage Stepper)

- Global, server-side state shared by every manager (human + bots): `planning` → `live_round` → `results` → next round's `planning` → ...
- Advanced only by an explicit call to `POST /api/round/advance` — there is no timer. This lets a demo or teaching session control pacing exactly.
- Entering `live_round` locks every manager's squad and formation simultaneously (human and bots alike) for the duration of the round.
- During `planning`, the human can sign/release players, change formation, and set captain; bot managers re-run their drafting heuristic to make 0-2 transfers of their own.
- **The season is exactly one round-robin leg long: `(number of clubs) − 1` rounds** (5 rounds for the 6-club pool) — every club plays every other club exactly once, no repeats, no club skipped. Once the last scheduled round reaches `results`, the season is complete: `POST /api/round/advance` stops creating new rounds (it responds `400`) and `GET /api/round` reports `season_complete: true`. At that point the UI's stage-stepper button is replaced by a **"Reset Season"** action — `POST /api/season/reset` — which wipes and rebuilds the entire database exactly like a fresh app launch (new bot squads drafted, new fixture schedule, everything back to round 1 `planning`).

### Match-Event Simulation (Live Round)

- Runs as an in-process background task, active only while the round is in `live_round` phase (not continuously, unlike the retired always-on stock simulator).
- Club pairings follow a **fixed single round-robin schedule** generated once per season (the "circle method": one club held fixed, the rest rotate around it each round) — not random pairing, and not tied to any real fixture list or real match results. This guarantees every club meets every other exactly once over the season's `(clubs − 1)` rounds, which is also what makes the season length well-defined.
- A Poisson-process event generator produces, per player, one or more of: goal, assist, clean sheet (DEF/GK only), yellow card, red card, save (GK only), weighted by the player's skill rating. All matches in the round are computed **synchronously and instantly** the moment `planning → live_round` fires — scoring correctness never depends on presentation timing.
- Every event also gets a **match minute** (1-90) — random for goal/assist/card/save, always `90` for `clean_sheet` (a full-time fact, not an in-play moment). This powers the live playback below; it has no bearing on the actual points calculation.
- Each event maps to a points value via a configurable weights table (FPL-style defaults, e.g. goal by a forward > goal by a defender, clean sheet bonus for DEF/GK, card penalties).
- Transitioning to `results` finalizes the round: totals are summed, captain's points are doubled, and standings are recorded.

### Live Playback (Shared Points Cache / Event Bus)

- Structurally mirrors the retired `PriceCache`/SSE pattern from the FinAlly market-data module: a thread-safe in-process bus written once when a round goes live, read continuously by the SSE stream.
- Even though every match's result is already fully computed the instant the round enters `live_round`, the **SSE stream presents it as if all matches were being played out live over a fixed 30-second window** (`PLAYBACK_SECONDS`) — an event with match-minute *M* is released to the stream at `(M / 90) × 30` seconds after the round went live, so goals/cards/etc. trickle in over that whole window instead of dumping instantly, feeling like several real matches running simultaneously.
- Advancing to `results` is **never blocked** by the playback window — the manual stepper's "no forced timer" principle still applies; a user can click through to results immediately (results are already correct), or watch the 30 seconds of live events first. Either way produces the same final standings.
- SSE endpoint: `GET /api/stream/round` — pushes live match events (goal/assist/etc., each with its match minute) with the affected player, event type, and points delta, only while `phase == live_round`.

### AI Rival Managers (Bots)

Exactly three bot managers, created and auto-drafted at first launch alongside the human manager, each with a distinct drafting personality. All three follow the exact same squad rules as the human would (15-player squad, formation constraints, budget cap) — no special-cased shortcuts — they differ only in which metric they greedily optimize for when filling a required position/quota. Unlike the bots, the human manager's squad is **not** auto-drafted — My Team starts empty on every fresh season, and the user builds it up themselves through the transfer market (a deliberate deviation from this plan's original "screen is never empty" framing in section 2 — placeholder cards fill that role instead; see `docs/KNOWN_ISSUES.md` #8):

| Manager | Personality | Drafting heuristic |
|---|---|---|
| **Micah "Big Spender" Richards** | Big spender | For each required slot, signs the most expensive affordable player of that position — "affordable" meaning enough budget remains to still fill every other required slot at minimum plausible cost |
| **Jamie "The Analyst" Carragher** | Stat-obsessed | For each required slot, signs the player projected to score the most points — `skill_rating` as the proxy before any round has been played, then actual cumulative points from `standings`/`round_events` once the season has history |
| **Thierry "Balanced" Henry** | Value hunter | For each required slot, signs the player with the best points-to-price ratio (using the same points proxy as Carragher) |

- Every slot pick is chosen randomly among the top-N candidates by that bot's own metric (not always the single best), so repeated drafts/transfers don't produce identical squads run to run.
- During `planning`, each bot re-runs its own heuristic to make 0-2 transfers per round, swapping a roster player for a better one by its own metric, within budget and quota limits — Richards keeps trending toward the priciest squad, Carragher toward the highest-scoring, Henry toward the best value.
- Bot squads, names, and points are visible to the user via the league standings table — the personas should visibly diverge over a season (Richards often over-pays, Carragher chases hype, Henry should be the steadiest performer relative to spend).
- Beyond the standings table, the user can also inspect any bot's actual squad on the pitch view via the manager selector (see section 10) — read-only, since only the human acts through the API.

---

## 7. Database

### Fresh Season on Every Launch (No Cross-Restart Persistence)

On every backend startup, the app unconditionally wipes and rebuilds the entire database — schema plus seed data — rather than checking whether it's already initialized. Every launch begins a brand-new season: all 3 bots get freshly drafted squads, the human manager gets a fresh empty squad, and all points/rounds/chat history reset to nothing. This is a deliberate choice for a teaching/demo project: every classroom run starts from the same clean state, and there's no stale season data to reason about or reset by hand. This means:

- No separate migration step
- No manual database setup
- No "is this already seeded?" check — simpler than lazy initialization, at the cost of not preserving progress across container restarts (acceptable here; this is not a production multi-session app)

### Schema

**managers** — every participant in the league (the human user and each bot)
- `id` TEXT PRIMARY KEY (UUID; the human manager defaults to `"default"`)
- `name` TEXT
- `is_bot` BOOLEAN
- `budget_remaining` REAL (default: `10000.0`)
- `created_at` TEXT (ISO timestamp)

**players** — the curated real-player seed pool
- `id` TEXT PRIMARY KEY (UUID)
- `name` TEXT
- `position` TEXT (`"GK"` / `"DEF"` / `"MID"` / `"FWD"`)
- `club` TEXT
- `price` REAL
- `skill_rating` REAL

**squads** — one row per manager, their current roster metadata
- `id` TEXT PRIMARY KEY (UUID)
- `manager_id` TEXT (FK → `managers`)
- `formation` TEXT (e.g. `"4-4-2"`)
- `captain_player_id` TEXT (FK → `players`, nullable)
- `updated_at` TEXT (ISO timestamp)
- UNIQUE constraint on `manager_id`

**squad_players** — roster membership (15 rows per squad)
- `id` TEXT PRIMARY KEY (UUID)
- `squad_id` TEXT (FK → `squads`)
- `player_id` TEXT (FK → `players`)
- `is_starting` BOOLEAN (derived from formation; false = bench)
- `added_at` TEXT (ISO timestamp)
- UNIQUE constraint on `(squad_id, player_id)`

**rounds** — season progress (a single shared row tracks current state; historical rows accumulate)
- `id` TEXT PRIMARY KEY (UUID)
- `round_index` INTEGER
- `phase` TEXT (`"planning"` / `"live_round"` / `"results"`)
- `started_at` TEXT (ISO timestamp)

**fixtures** — the season's fixed single round-robin schedule, generated once at seed time
- `id` TEXT PRIMARY KEY (UUID)
- `round_index` INTEGER
- `club_a` TEXT
- `club_b` TEXT

**round_events** — per-player events generated during a live round
- `id` TEXT PRIMARY KEY (UUID)
- `round_id` TEXT (FK → `rounds`)
- `player_id` TEXT (FK → `players`)
- `event_type` TEXT (`"goal"` / `"assist"` / `"clean_sheet"` / `"yellow_card"` / `"red_card"` / `"save"`)
- `points` REAL
- `minute` INTEGER (1-90; the simulated match minute, used only to pace the live SSE playback — see section 6)
- `occurred_at` TEXT (ISO timestamp)

**standings** — cumulative points per manager per round (league table + points-history chart)
- `id` TEXT PRIMARY KEY (UUID)
- `round_id` TEXT (FK → `rounds`)
- `manager_id` TEXT (FK → `managers`)
- `round_points` REAL
- `total_points` REAL
- `recorded_at` TEXT (ISO timestamp)

**chat_messages** — conversation history with the LLM (scoped to the human manager)
- `id` TEXT PRIMARY KEY (UUID)
- `manager_id` TEXT (default: `"default"`)
- `role` TEXT (`"user"` or `"assistant"`)
- `content` TEXT
- `actions` TEXT (JSON — transfers/captain changes executed; null for user messages)
- `created_at` TEXT (ISO timestamp)

**watchlist** — players the human manager is personally tracking (independent of squad ownership — there is only one watchlist, no per-manager scoping, since only the human uses it)
- `id` TEXT PRIMARY KEY (UUID)
- `player_id` TEXT (FK → `players`), UNIQUE
- `added_at` TEXT (ISO timestamp)

### Default Seed Data

- One human manager: `id="default"`, `budget_remaining=10000.0`, an empty squad (default formation, no players — see section 6)
- Three bot managers with fixed names/personalities: Micah "Big Spender" Richards, Jamie "The Analyst" Carragher, Thierry "Balanced" Henry (see section 6)
- The curated player pool (6-8 clubs, ~150-200 players) loaded from a static seed file
- A starting squad auto-drafted for every bot manager (same heuristic for all), each in a default formation (e.g. `4-4-2`)
- One `rounds` row at `round_index=1`, `phase="planning"`

---

## 8. API Endpoints

### League Engine (Live Streaming)
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/stream/round` | SSE stream of live match events during the Live Round phase |

### Round / Stage Control
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/round` | Current round index, phase, `season_complete`, and `total_rounds` |
| GET | `/api/round/fixtures` | The current round's club matchups (for match cards) |
| POST | `/api/round/advance` | Advance to the next phase (`planning` → `live_round` → `results` → next round's `planning`); `400` once the season is complete |
| POST | `/api/season/reset` | Wipe and rebuild the entire league fresh — same effect as a new app launch (new bot squads, new fixture schedule, round 1 `planning`) |

### Squad
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/squad?manager_id=` | A manager's squad, formation, budget remaining, points — defaults to the human (`"default"`); passing a bot's id returns that bot's squad read-only, for the manager-selector view (see section 10) |
| POST | `/api/squad/formation` | Set formation: `{formation}` (validated against current squad composition) |
| POST | `/api/squad/captain` | Set captain: `{player_id}` |
| GET | `/api/squad/history` | Points history over rounds (for the points chart) |

### Transfer Market
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/players` | List the player pool with price/position/club/stats, `is_available`, `is_watched` |
| GET | `/api/players/{player_id}/history` | A single player's points by completed round (form chart) |
| POST | `/api/squad/sign` | Sign a player: `{player_id}` (validates budget and positional quota) |
| POST | `/api/squad/release` | Release a player: `{player_id}` (refunds budget) |
| POST | `/api/squad/rotate` | Swap a benched player into the starting XI: `{player_in, player_out}` (same position, no budget change) |
| POST | `/api/watchlist/{player_id}` | Add a player to the personal watchlist (idempotent) |
| DELETE | `/api/watchlist/{player_id}` | Remove a player from the watchlist (idempotent) |

### League
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/league/standings` | All managers (human + bots) ranked by total points |

### Chat
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/chat` | Send a message, receive complete JSON response (message + executed actions) |

### System
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check (for Docker/deployment) |

---

## 9. LLM Integration

LLM calls go through LiteLLM directly to the internal corporate gateway — **not** OpenRouter/Cerebras.

```python
from litellm import completion

response = completion(
    model=os.environ["LLM_MODEL"],       # e.g. "minimax/MiniMax-M3"
    api_base=os.environ["LLM_BASE_URL"], # e.g. "https://ai.groupbwt.dev/v1"
    api_key=os.environ["LLM_API_KEY"],
    messages=messages,
    response_format=MyStructuredOutputModel,
)
```

Validate the exact call shape against the gateway early (see the open item in section 5) before building the full chat flow on it.

### How It Works

When the user sends a chat message, the backend:

1. Loads the human manager's current squad context (budget remaining, roster with prices/points, formation, captain, league standing)
2. Loads recent conversation history from the `chat_messages` table
3. Constructs a prompt with a system message, squad context, conversation history, and the user's new message
4. Calls the LLM via LiteLLM → the internal corporate gateway, requesting structured output
5. Parses the complete structured JSON response
6. Auto-executes any transfers, captain change, or formation change specified in the response
7. Stores the message and executed actions in `chat_messages`
8. Returns the complete JSON response to the frontend (no token-by-token streaming — a loading indicator is sufficient)

### Structured Output Schema

The LLM is instructed to respond with JSON matching this schema:

```json
{
  "message": "Your conversational response to the user",
  "transfers": [
    {"player_out_name": "Player Name", "player_in_name": "Player Name"}
  ],
  "rotations": [
    {"player_in_name": "Player Name", "player_out_name": "Player Name"}
  ],
  "captain_name": "Player Name",
  "formation": "4-4-2"
}
```

Player references use **names**, not ids — an LLM reproducing an exact id from context reliably is a much less realistic assumption than it reproducing a name it just read. The backend resolves names back to ids; an unresolved name is reported back to the user as an error rather than crashing the request.

- `message` (required): The conversational text shown to the user
- `transfers` (optional): Array of sign/release pairs to auto-execute (budget and ownership change). Each transfer goes through the same validation as a manual sign/release (sufficient budget, positional quota respected)
- `rotations` (optional): Array of bench→start swaps within the current squad (no budget/ownership change, same position required) — for requests like "move Timber into the starting XI"
- `captain_name` (optional): New captain selection
- `formation` (optional): New formation selection

### Auto-Execution

Transfers, rotations, and captain/formation changes specified by the LLM execute automatically — no confirmation dialog. This is a deliberate design choice:
- It's a simulated environment with fake budget and fake points, so the stakes are zero
- It creates an impressive, fluid demo experience
- It demonstrates agentic AI capabilities — the core theme of the course

If an action fails validation (e.g., insufficient budget, formation quota violated), the error is included in the chat response so the LLM can inform the user.

### System Prompt Guidance

The LLM should be prompted as "FantasyPL, an AI fantasy football manager assistant" with instructions to:
- Analyze squad composition, formation balance, and points performance
- Suggest transfers and captain choices with reasoning
- Execute transfers/captain/formation changes when the user asks or agrees
- Be concise and data-driven in responses
- Always respond with valid structured JSON

### LLM Mock Mode

When `LLM_MOCK=true`, the backend returns deterministic mock responses instead of calling the corporate gateway. This enables:
- Fast, free, reproducible E2E tests
- Development without a corporate API key
- CI/CD pipelines

---

## 10. Frontend Design

### Layout

The frontend is a single-page application with a dense, dashboard-style layout — its own visual identity, established by the Design System plan rather than any external reference. The specific component architecture and layout system is up to the Frontend Engineer, but the UI should include these elements:

- **Stage stepper (header)** — Planning → Live Round → Results, current stage highlighted, a single contextual "Next stage" button that calls `POST /api/round/advance`; once `GET /api/round` reports `season_complete: true`, this button is replaced by a "Reset Season" button that calls `POST /api/season/reset`
- **Manager selector** — tabs (or similar) for **My Team** plus each of the three bots (Micah "Big Spender" Richards, Jamie "The Analyst" Carragher, Thierry "Balanced" Henry); selecting a bot loads that manager's squad via `GET /api/squad?manager_id=<bot_id>` (bot ids come from `GET /api/league/standings`) and renders it read-only — no formation selector, no drag affordance, since only the human acts through the API
- **Squad pitch view** — a vertical pitch visualization; the starting XI laid out in rows by role (GK, DEF, MID, FWD) according to the selected formation, each player shown as a card (name, club, price, live points), captain marked with a badge; bench shown as a separate strip below/beside the pitch. For **My Team** only, rotating a bench player into the starting XI is drag-and-drop: drag a bench card onto a same-position starter to swap them (`POST /api/squad/rotate`)
- **Formation selector** — a dropdown of the 7 classic formations (4-4-2, 4-3-3, 3-5-2, 3-4-3, 4-5-1, 5-3-2, 5-4-1); changing it reshuffles which squad members are starting vs benched
- **Transfer market panel** — two tabs, **All** (every player not in the user's squad) and **Watchlist** (only players with `is_watched: true`) — purely a client-side filter over `GET /api/players`, not separate backend queries. Columns: player, price, points (`season_points`), watchlist (a star icon toggled via `POST`/`DELETE /api/watchlist/{player_id}`). Sortable by price or points. When a round is live and a watched/listed player scores, that row briefly flashes and the list re-sorts in place if sorted by points — the same live-update mechanism as the pitch view, just applied to market rows too.
- **Match cards (Live Round)** — this round's matchups from `GET /api/round/fixtures`, each showing the live score building up as goal events arrive over the SSE stream's 30-second playback (see section 6) — this is what makes the round feel like several real matches happening at once rather than a single instant result.
- **League standings table** — human manager plus all bot managers, ranked by total points
- **Points history chart** — line chart of the human manager's total points across rounds, using `standings` data
- **AI chat panel** — docked/collapsible sidebar. Message input, scrolling conversation history, loading indicator while waiting for LLM response. Transfers, rotations, captain, and formation changes executed by the assistant shown inline as confirmations
- **Header** — league rank/total points (updating live), connection status indicator, budget remaining

### Technical Notes

- Use `EventSource` for SSE connection to `/api/stream/round`; each event carries a `minute` — the backend already paces delivery over the 30-second playback window (section 6), so the frontend just renders events as they arrive, no client-side timing logic needed
- Canvas-based charting library preferred (Lightweight Charts or Recharts) for performance
- Live event flash effect: on receiving a round event affecting a player — whether on the pitch view or a market/watchlist row — briefly apply a CSS class with background color transition, then remove it; if the affected list is sorted by points, re-sort in place after the flash
- All API calls go to the same origin (`/api/*`) — no CORS configuration needed
- Tailwind CSS for styling with a custom light theme

---

## 11. Docker & Deployment

### Multi-Stage Dockerfile

```
Stage 1: Node 20 slim
  - Copy frontend/
  - npm install && npm run build (produces static export)

Stage 2: Python 3.12 slim
  - Install uv
  - Copy backend/
  - uv sync (install Python dependencies from lockfile)
  - Copy frontend build output into a static/ directory
  - Expose port 8000
  - CMD: uvicorn serving FastAPI app
```

FastAPI serves the static frontend files and all API routes on port 8000.

### Docker Volume

The SQLite database persists via a named Docker volume:

```bash
docker run -v fantasypl-data:/app/db -p 8000:8000 --env-file .env finally
```

The `db/` directory in the project root maps to `/app/db` in the container. The backend writes `fantasypl.db` to this path.

### Start/Stop Scripts

**`scripts/start_mac.sh`** (macOS/Linux):
- Builds the Docker image if not already built (or if `--build` flag passed)
- Runs the container with the volume mount, port mapping, and `.env` file
- Prints the URL to access the app
- Optionally opens the browser

**`scripts/stop_mac.sh`** (macOS/Linux):
- Stops and removes the running container
- Does NOT remove the volume (data persists)

**`scripts/start_windows.ps1`** / **`scripts/stop_windows.ps1`**: PowerShell equivalents for Windows.

All scripts should be idempotent — safe to run multiple times.

### Optional Cloud Deployment

The container is designed to deploy to AWS App Runner, Render, or any container platform. A Terraform configuration for App Runner may be provided in a `deploy/` directory as a stretch goal, but is not part of the core build.

---

## 12. Testing Strategy

### Unit Tests (within `frontend/` and `backend/`)

**Backend (pytest)**:
- League engine: match-event simulator produces valid events, Poisson event-rate math is correct, event-to-points weighting is correct
- Squad rules: formation validation (positional quotas sum to 10 outfield + 1 GK), sign/release budget and quota checks, captain point-doubling, edge cases (signing with insufficient budget, releasing a player not owned, invalid formation for current squad)
- Bots: drafting heuristic respects budget and positional quotas, produces varied (non-identical) squads across bot managers
- Round lifecycle: stage transitions occur only in the correct order, squads lock during `live_round`, standings are recorded correctly on `results`
- LLM: structured output parsing handles all valid schemas, graceful handling of malformed responses, transfer/captain validation within chat flow
- API routes: correct status codes, response shapes, error handling

**Frontend (React Testing Library or similar)**:
- Component rendering with mock data
- Pitch view lays out players correctly for each formation
- Live event flash animation triggers correctly on round events
- Transfer market sign/release operations
- League standings and points chart calculations
- Chat message rendering and loading state

### E2E Tests (in `test/`)

**Infrastructure**: A separate `docker-compose.test.yml` in `test/` that spins up the app container plus a Playwright container. This keeps browser dependencies out of the production image.

**Environment**: Tests run with `LLM_MOCK=true` by default for speed and determinism.

**Key Scenarios**:
- Fresh start: human manager has an empty squad (placeholder slots), $10k initial budget, league table shows bot managers with their auto-drafted 15-player squads too
- Sign and release a player: budget updates, squad composition updates
- Change formation: starting XI / bench split updates correctly on the pitch view
- Advance through a full round cycle: Planning → Live Round → Results, points and standings update
- League table and points-history chart render with correct data after a round
- AI chat (mocked): send a message, receive a response, transfer/captain execution appears inline
- SSE resilience: disconnect during a live round and verify reconnection

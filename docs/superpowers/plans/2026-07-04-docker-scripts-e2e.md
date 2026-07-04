# Docker, Scripts & E2E Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Package FantasyPL as the single Docker container `planning/PLAN.md` describes (one `docker run`, port 8000, everything included), give students working start/stop scripts on both macOS/Linux and Windows, and add a Playwright E2E suite that exercises the real packaged app end-to-end.

**Architecture:** FastAPI serves the Next.js static export directly (a `StaticFiles` mount added to the existing `app.main` app, active only when a `static/` directory is present — so local backend-only development is unaffected). A two-stage Dockerfile builds the frontend, then copies its export into the backend image alongside the Python app. E2E tests run against a real built container via a dedicated `docker-compose.test.yml`, with `LLM_MOCK=true` so no real network calls or corporate credentials are needed in CI.

**Tech Stack:** Docker, Docker Compose, bash (macOS/Linux scripts), PowerShell (Windows scripts), Playwright (`@playwright/test`) for E2E.

## Global Constraints

- Single container, single port (8000) — this has been the plan since `planning/PLAN.md` section 3; nothing in this plan changes that
- The app always resets to a fresh season on startup (`planning/PLAN.md` section 7) — the Docker volume persists the SQLite file on disk for inspection between restarts, but does **not** preserve gameplay state across a restart; don't design E2E tests that assume otherwise
- E2E tests run with `LLM_MOCK=true` by default (`planning/PLAN.md` section 12) — no real corporate LLM credentials needed for the test suite
- Builds directly on every prior plan — assumes the backend, frontend, and Design System deliverables all exist exactly as those plans built them

## File Structure

```
Dockerfile                          # CREATE: multi-stage build
docker-compose.yml                  # CREATE: convenience wrapper for local runs
.env.example                        # CREATE
scripts/
├── start_mac.sh                    # CREATE
├── stop_mac.sh                     # CREATE
├── start_windows.ps1               # CREATE
└── stop_windows.ps1                # CREATE
test/
├── package.json                    # CREATE
├── playwright.config.ts            # CREATE
├── docker-compose.test.yml         # CREATE
└── tests/
    ├── fresh-start.spec.ts         # CREATE
    ├── transfer-market.spec.ts     # CREATE
    ├── formation.spec.ts           # CREATE
    ├── round-cycle.spec.ts         # CREATE
    ├── chat.spec.ts                # CREATE
    └── sse-resilience.spec.ts      # CREATE
backend/
├── app/main.py                     # MODIFY: mount the static frontend export
└── tests/test_main.py              # MODIFY: static-serving tests
README.md                           # MODIFY: replace FinAlly content with FantasyPL
```

---

### Task 1: Serve the frontend static export from FastAPI

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Produces: `create_app()` mounts a `StaticFiles(directory=..., html=True)` app at `"/"` **only if** the `static/` directory (sibling to `app/`, i.e. `backend/static/`) exists at call time; if it doesn't (the normal case in local backend-only development, before any Docker build has happened), `create_app()` behaves exactly as before — no crash, API routes only

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`:

```python
def test_serves_static_frontend_when_static_dir_exists(tmp_path, monkeypatch):
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html><body>FantasyPL</body></html>")

    monkeypatch.setattr("app.main._STATIC_DIR", static_dir)
    from app.main import create_app

    client = TestClient(create_app())

    response = client.get("/")
    assert response.status_code == 200
    assert "FantasyPL" in response.text

    # API routes must still work — the static mount must not shadow them.
    health = client.get("/api/health")
    assert health.status_code == 200


def test_api_routes_work_without_a_static_dir(client: TestClient):
    # The shared `client` fixture never creates a `static/` dir — this
    # confirms create_app() doesn't crash when it's absent (local dev mode).
    response = client.get("/api/health")
    assert response.status_code == 200
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k static`
Expected: FAIL — `AttributeError: module 'app.main' has no attribute '_STATIC_DIR'`, and the "/" route 404s

- [ ] **Step 3: Modify `backend/app/main.py`**

Add near the top of the module (alongside existing imports):

```python
from pathlib import Path

from fastapi.staticfiles import StaticFiles

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
```

At the very **end** of `create_app()`, after every other route has been registered (mount order matters — this must be last so it never shadows a more specific `/api/*` route):

```python
    if _STATIC_DIR.exists():
        app.mount("/", StaticFiles(directory=str(_STATIC_DIR), html=True), name="static")

    return app
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k static`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: serve the frontend static export from FastAPI when present"
```

---

### Task 2: Multi-stage Dockerfile

**Files:**
- Create: `Dockerfile`
- Create: `.dockerignore`

- [ ] **Step 1: Write `Dockerfile`**

```dockerfile
# Stage 1: build the frontend static export
FROM node:20-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: backend + the built frontend, served from one process
FROM python:3.12-slim AS backend
RUN pip install --no-cache-dir uv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend/ ./
COPY --from=frontend-build /app/frontend/out ./static

EXPOSE 8000
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

> Next.js's `output: 'export'` (set in the Frontend plan) writes the static site to `frontend/out/` by default — that's what gets copied into `backend/static/`, which is exactly where Task 1's `_STATIC_DIR` looks.

- [ ] **Step 2: Write `.dockerignore`**

```
**/node_modules
**/.next
frontend/out
backend/.venv
backend/**/__pycache__
db/*.db
.git
docs
design
```

- [ ] **Step 3: Build the image and confirm it starts**

Run:
```bash
docker build -t fantasypl .
docker run --rm -d --name fantasypl-build-check -p 8000:8000 -e LLM_MOCK=true fantasypl
sleep 2
curl -s http://localhost:8000/api/health
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/
docker rm -f fantasypl-build-check
```
Expected: `{"status":"ok"}` from `/api/health`; `200` from `/` (the frontend's `index.html`).

- [ ] **Step 4: Commit**

```bash
git add Dockerfile .dockerignore
git commit -m "feat: add multi-stage Dockerfile building frontend and backend into one image"
```

---

### Task 3: docker-compose.yml and .env.example

**Files:**
- Create: `docker-compose.yml`
- Create: `.env.example`

- [ ] **Step 1: Write `docker-compose.yml`**

```yaml
services:
  fantasypl:
    build: .
    ports:
      - "8000:8000"
    volumes:
      - fantasypl-data:/app/db
    env_file:
      - .env

volumes:
  fantasypl-data:
```

- [ ] **Step 2: Write `.env.example`**

```bash
# Required: internal corporate LLM gateway, called via LiteLLM
LLM_BASE_URL=https://ai.groupbwt.dev/v1
LLM_API_KEY=your-corporate-api-key-here
LLM_MODEL=minimax/MiniMax-M3

# Optional: set to "true" for deterministic mock LLM responses (no real gateway call)
LLM_MOCK=false
```

- [ ] **Step 3: Verify `docker-compose up` works**

Run: `cp .env.example .env` (fill in real values, or set `LLM_MOCK=true` if you don't have a corporate key handy), then `docker compose up --build`. Confirm `http://localhost:8000` loads.

- [ ] **Step 4: Commit**

```bash
git add docker-compose.yml .env.example
git commit -m "feat: add docker-compose wrapper and .env.example"
```

---

### Task 4: Start/stop scripts

**Files:**
- Create: `scripts/start_mac.sh`, `scripts/stop_mac.sh`
- Create: `scripts/start_windows.ps1`, `scripts/stop_windows.ps1`

- [ ] **Step 1: Write `scripts/start_mac.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  echo ".env not found — copy .env.example to .env and fill in your values first." >&2
  exit 1
fi

if [ "${1:-}" = "--build" ] || ! docker image inspect fantasypl >/dev/null 2>&1; then
  echo "Building FantasyPL image..."
  docker build -t fantasypl .
fi

if docker ps -a --format '{{.Names}}' | grep -q '^fantasypl$'; then
  docker rm -f fantasypl >/dev/null
fi

docker run -d --name fantasypl -v fantasypl-data:/app/db -p 8000:8000 --env-file .env fantasypl

echo "FantasyPL is running at http://localhost:8000"
```

Run: `chmod +x scripts/start_mac.sh`

- [ ] **Step 2: Write `scripts/stop_mac.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

if docker ps -a --format '{{.Names}}' | grep -q '^fantasypl$'; then
  docker rm -f fantasypl >/dev/null
  echo "FantasyPL stopped."
else
  echo "FantasyPL is not running."
fi
```

Run: `chmod +x scripts/stop_mac.sh`

- [ ] **Step 3: Write `scripts/start_windows.ps1`**

```powershell
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Test-Path ".env")) {
    Write-Error ".env not found — copy .env.example to .env and fill in your values first."
    exit 1
}

$imageExists = docker image inspect fantasypl 2>$null
if ($args -contains "--build" -or -not $imageExists) {
    Write-Host "Building FantasyPL image..."
    docker build -t fantasypl .
}

$existing = docker ps -a --format "{{.Names}}" | Select-String -Pattern "^fantasypl$"
if ($existing) {
    docker rm -f fantasypl | Out-Null
}

docker run -d --name fantasypl -v fantasypl-data:/app/db -p 8000:8000 --env-file .env fantasypl

Write-Host "FantasyPL is running at http://localhost:8000"
```

- [ ] **Step 4: Write `scripts/stop_windows.ps1`**

```powershell
$existing = docker ps -a --format "{{.Names}}" | Select-String -Pattern "^fantasypl$"
if ($existing) {
    docker rm -f fantasypl | Out-Null
    Write-Host "FantasyPL stopped."
} else {
    Write-Host "FantasyPL is not running."
}
```

- [ ] **Step 5: Verify idempotency on macOS/Linux**

Run: `./scripts/start_mac.sh && ./scripts/start_mac.sh && ./scripts/stop_mac.sh && ./scripts/stop_mac.sh`
Expected: no errors on any of the four calls, even the redundant second start/stop.

- [ ] **Step 6: Commit**

```bash
git add scripts/
git commit -m "feat: add start/stop scripts for macOS/Linux and Windows"
```

---

### Task 5: E2E test infrastructure

**Files:**
- Create: `test/package.json`
- Create: `test/playwright.config.ts`
- Create: `test/docker-compose.test.yml`

- [ ] **Step 1: Write `test/package.json`**

```json
{
  "name": "fantasypl-e2e",
  "private": true,
  "scripts": {
    "test": "playwright test"
  },
  "devDependencies": {
    "@playwright/test": "^1.48.0"
  }
}
```

- [ ] **Step 2: Write `test/playwright.config.ts`**

```ts
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  use: {
    baseURL: process.env.BASE_URL || "http://localhost:8000",
    trace: "retain-on-failure",
  },
});
```

- [ ] **Step 3: Write `test/docker-compose.test.yml`**

```yaml
services:
  fantasypl:
    build:
      context: ..
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    environment:
      - LLM_MOCK=true
    tmpfs:
      - /app/db

  playwright:
    image: mcr.microsoft.com/playwright:v1.48.0-jammy
    working_dir: /e2e
    volumes:
      - ./:/e2e
    depends_on:
      - fantasypl
    environment:
      - BASE_URL=http://fantasypl:8000
    command: >
      sh -c "npm ci && npx wait-on http://fantasypl:8000/api/health && npm test"
```

> `LLM_MOCK=true` here means the chat endpoint never touches `LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL` at all (per the LLM Chat Integration plan's `call_llm` — the mock branch returns before those env vars are ever read), so this test stack needs no real credentials.

- [ ] **Step 4: Commit**

```bash
git add test/package.json test/playwright.config.ts test/docker-compose.test.yml
git commit -m "feat: add Playwright E2E infrastructure"
```

---

### Task 6: E2E test scenarios

**Files:**
- Create: `test/tests/fresh-start.spec.ts`
- Create: `test/tests/transfer-market.spec.ts`
- Create: `test/tests/formation.spec.ts`
- Create: `test/tests/round-cycle.spec.ts`
- Create: `test/tests/chat.spec.ts`
- Create: `test/tests/sse-resilience.spec.ts`

> These reference button labels, tab names, and `data-testid`s established precisely in the Frontend plan (e.g. the season-control button's phase-specific labels, `data-testid="squad-player-card"` on Team block cards, `data-testid="match-card"` on Matches block cards, ARIA `tab` roles on the Market block). If the executed frontend used different exact copy or test ids, update the selectors here to match — don't change the frontend just to fit these tests.

- [ ] **Step 1: Write `test/tests/fresh-start.spec.ts`**

```ts
import { test, expect } from "@playwright/test";

test("fresh start shows a drafted squad and all three named bots in the league", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByText('Micah "Big Spender" Richards')).toBeVisible();
  await expect(page.getByText('Jamie "The Analyst" Carragher')).toBeVisible();
  await expect(page.getByText('Thierry "Balanced" Henry')).toBeVisible();

  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(15);
});
```

- [ ] **Step 2: Write `test/tests/transfer-market.spec.ts`**

```ts
import { test, expect } from "@playwright/test";

test("signing and releasing a player updates the squad", async ({ page }) => {
  await page.goto("/");

  const squadBefore = await page.locator("[data-testid='squad-player-card']").count();
  expect(squadBefore).toBe(15);

  // Release the first squad player, sign the first available market player.
  await page.locator("[data-testid='squad-player-card']").first().getByRole("button", { name: /release/i }).click();
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(14);

  await page.getByRole("tab", { name: /^all$/i }).click();
  await page.getByRole("row").nth(1).getByRole("button", { name: /sign/i }).click();
  await expect(page.locator("[data-testid='squad-player-card']")).toHaveCount(15);
});
```

- [ ] **Step 3: Write `test/tests/formation.spec.ts`**

```ts
import { test, expect } from "@playwright/test";

test("changing formation updates the starting split", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("combobox", { name: /formation/i }).selectOption("5-4-1");

  // 5-4-1 starts all 5 DEF from a standard squad — assert via the visible
  // starting-XI count for that position rather than assuming exact markup.
  await expect(page.locator("[data-testid='squad-player-card'][data-position='DEF'][data-starting='true']")).toHaveCount(5);
});
```

- [ ] **Step 4: Write `test/tests/round-cycle.spec.ts`**

```ts
import { test, expect } from "@playwright/test";

test("advancing through a full round updates standings and points history", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("button", { name: /start round/i }).click();
  await expect(page.getByRole("button", { name: /calculate results/i })).toBeVisible();

  await page.getByRole("button", { name: /calculate results/i }).click();
  await expect(page.getByRole("button", { name: /next round/i })).toBeVisible();

  const standingsRows = page.locator("[data-testid='standings-row']");
  await expect(standingsRows).toHaveCount(4);

  await page.getByRole("button", { name: /next round/i }).click();
  await expect(page.getByRole("button", { name: /start round/i })).toBeVisible();
});
```

- [ ] **Step 5: Write `test/tests/chat.spec.ts`**

```ts
import { test, expect } from "@playwright/test";

test("sending a chat message shows the assistant's reply", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("textbox", { name: /message/i }).fill("How is my team doing?");
  await page.getByRole("button", { name: /send/i }).click();

  // Loading indicator appears then clears.
  await expect(page.getByText(/thinking|loading/i)).toBeVisible();
  await expect(page.getByText(/thinking|loading/i)).toBeHidden({ timeout: 15_000 });

  // With LLM_MOCK=true and no trigger keyword, the mock echoes the message back.
  await expect(page.getByText(/how is my team doing\?/i)).toBeVisible();
});
```

- [ ] **Step 6: Write `test/tests/sse-resilience.spec.ts`**

```ts
import { test, expect } from "@playwright/test";

test("the live event stream reconnects after a page reload mid-round", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /start round/i }).click();

  await page.reload();

  // The connection-status indicator should settle back to "connected" —
  // give the EventSource a moment to (re)establish.
  await expect(page.locator("[data-testid='connection-status']")).toHaveAttribute(
    "data-status", "connected", { timeout: 10_000 }
  );
});
```

> This test assumes `data-testid="connection-status"` with a `data-status` attribute on the Header block's connection dot — add that hook when implementing if it isn't already there from the Frontend plan.

- [ ] **Step 7: Run the full E2E suite against a real built container**

Run:
```bash
cd test && docker compose -f docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from playwright
```
Expected: all 6 spec files pass. Tear down afterward: `docker compose -f docker-compose.test.yml down -v`.

- [ ] **Step 8: Commit**

```bash
git add test/tests/
git commit -m "feat: add Playwright E2E scenarios covering the golden path and edge cases"
```

---

### Task 7: Final documentation pass and full-stack verification

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Rewrite the root `README.md`**

It still describes FinAlly (trading, tickers, `MASSIVE_API_KEY`, "Bloomberg-inspired dark terminal"). Replace it with FantasyPL's actual feature set, quick start, and environment variables — mirroring the structure of the old one but with accurate content:

```markdown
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

\`\`\`bash
cp .env.example .env
# Fill in your LLM_BASE_URL / LLM_API_KEY / LLM_MODEL (or set LLM_MOCK=true)

docker build -t fantasypl .
docker run -v fantasypl-data:/app/db -p 8000:8000 --env-file .env fantasypl

# Open http://localhost:8000
\`\`\`

Or use the provided scripts: `./scripts/start_mac.sh` / `.\scripts\start_windows.ps1`.

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `LLM_BASE_URL` | Yes (unless `LLM_MOCK=true`) | Internal corporate LLM gateway URL |
| `LLM_API_KEY` | Yes (unless `LLM_MOCK=true`) | Corporate gateway API key |
| `LLM_MODEL` | Yes (unless `LLM_MOCK=true`) | Model identifier, e.g. `minimax/MiniMax-M3` |
| `LLM_MOCK` | No | Set `true` for deterministic mock LLM responses (testing) |

## Project Structure

\`\`\`
fantasypl/
├── frontend/    # Next.js static export
├── backend/     # FastAPI uv project
├── design/      # Design System mockups (visual reference for the frontend)
├── planning/    # Project documentation and agent contracts
├── test/        # Playwright E2E tests
├── db/          # SQLite volume mount (runtime)
└── scripts/     # Start/stop helpers
\`\`\`

## License

See [LICENSE](LICENSE).
```

- [ ] **Step 2: Full-stack manual verification**

Run:
```bash
cp .env.example .env  # set LLM_MOCK=true if you don't have a corporate key handy
./scripts/start_mac.sh --build
sleep 2
curl -s http://localhost:8000/api/health
open http://localhost:8000  # or just visit it in a browser
```

Walk through the same golden path as the Frontend plan's Task 9 manual check, but now against the actual packaged container rather than separate dev servers: draft/formation/rotation, market sign/release, a full round through to results, chat, and season completion → reset.

```bash
./scripts/stop_mac.sh
```

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: rewrite README for FantasyPL"
```

---

## What This Plan Does Not Cover

Everything else is already covered by an earlier plan — this is the last one. Optional cloud deployment (`planning/PLAN.md` section 11) remains an explicit stretch goal, not part of the core build.

By the end of this plan, FantasyPL is exactly what `planning/PLAN.md` originally promised: one Docker command, one port, the whole app — squad management, live rounds, AI chat, and all — running for anyone who clones the repo, with an E2E suite proving the golden path actually works against the real packaged container.

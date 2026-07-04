# Transfer Market & Squad API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Style note for this plan (deliberately different from Backend Foundations and Round Lifecycle):** each task gives you a full, runnable **test** (the acceptance criteria) and a precise **written specification** of the required behavior — but not a full code listing for the implementation itself. Writing that code is the executing agent's job. This is intentional: the underlying domain logic (`sign_player`, `release_player`, `persist_starting_lineup`, `FORMATIONS`) already exists from prior plans, so this plan is almost entirely HTTP-layer glue — a reasonable place to leave real engineering work to the agent instead of having them transcribe pre-written code. **Whoever reviews this plan's execution should actually read the generated endpoint code**, not just check that tests pass — there is no reference implementation to diff against.

**Goal:** Expose the human manager's transfer-market and squad-management actions over HTTP: browse the player pool, sign/release players, change formation, set captain, rotate the starting XI, maintain a personal watchlist, and view points history — all operating on the fixed human manager (`"default"`).

**Architecture:** Every endpoint in this plan is a thin FastAPI route in `backend/app/main.py` that opens a connection, calls into already-built `app/league/*` functions (`transfers.sign_player`/`release_player`, `lineup.persist_starting_lineup`, `constants.FORMATIONS`), translates `TransferError`/`ValueError` into HTTP 400 responses, and returns the same squad-shaped JSON as the existing `GET /api/squad` endpoint so the frontend always has one consistent squad representation to re-render after any mutation.

**Tech Stack:** Python 3.12, FastAPI, stdlib `sqlite3`, pytest, `fastapi.testclient.TestClient`.

## Global Constraints

- Builds directly on Backend Foundations and Round Lifecycle plans — assume `app/league/transfers.py`, `app/league/lineup.py` (including `persist_starting_lineup`), `app/league/constants.py` (`FORMATIONS`, `SQUAD_QUOTAS`), `app/league/points.py` (`compute_season_points`), the `watchlist` table, and the existing `app/main.py` (`GET /api/squad`, `GET /api/health`, `GET /api/league/standings`, `GET /api/round`, `POST /api/round/advance`) already exist exactly as those plans built them
- Watching a player is unrelated to owning them — the `watchlist` table has no manager scoping (there's only ever one human watchlist) and no relationship to `squad_players`
- The app resets and reseeds on every launch (`planning/PLAN.md` section 7) — there is no persisted "last season," so `season_points` genuinely starts at `0.0` for every player each time and only grows as rounds complete within that run
- **The player pool is not exclusively owned** (`planning/PLAN.md` section 6) — every manager drafts and transfers independently from the same full pool; the same real player can appear on multiple managers' squads. `is_available` in this plan's endpoints is always scoped to the human manager's own squad, never to global ownership
- All endpoints in this plan operate on the fixed human manager id `"default"` — there is no `manager_id` parameter on the mutating endpoints (only bots and the seeded human exist; only the human acts through the API)
- Every mutating endpoint must return the same shape as `GET /api/squad` on success (so the frontend has one consistent squad representation to re-render), and a `400` with `{"detail": "<message>"}` on any `TransferError`/validation failure
- Squad quotas, budget, and formations are unchanged — see `planning/PLAN.md` sections 6-7

## File Structure

```
backend/
├── app/
│   └── main.py                       # MODIFY: add /api/players, /api/players/{id}/history,
│                                      #         /api/squad/sign, /api/squad/release,
│                                      #         /api/squad/formation, /api/squad/captain,
│                                      #         /api/squad/rotate, /api/watchlist/{id},
│                                      #         /api/squad/history; modify GET /api/squad
│                                      #         to include captain_player_id
├── tests/
│   └── test_main.py                   # MODIFY: append tests for every new endpoint
```

No new `app/league/` modules are needed — this plan only adds routes.

---

### Task 1: `GET /api/players` and per-player points history

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: `app.league.points.compute_season_points` (Round Lifecycle plan)
- Produces:
  - `GET /api/players` → `200 {"players": [{"id","name","position","club","price","skill_rating","season_points","is_available","is_watched": bool}, ...]}` — all 90 players, always, no pagination or filtering. `is_available` is `True` unless the player is currently in the `"default"` manager's own squad (ownership by a bot never makes a player unavailable to the human — see the Global Constraints note above). `season_points` is each player's real cumulative points this season (`0.0` for everyone if no round has completed yet — the app always starts a fresh season on launch, so there is no fictional "last season" data to show; `0.0` genuinely means "hasn't played yet"). `is_watched` is `True` if the player is in the `watchlist` table (Task 6 adds the toggle endpoints; this field just reflects current state, independent of squad ownership — a player can be watched whether or not you own them)
  - `GET /api/players/{player_id}/history` → `200 {"history": [{"round_index": int, "points": float}, ...]}`, ordered by `round_index` ascending, one entry per *completed* round the player scored in (a form/points chart data source for the frontend); `404` if `player_id` doesn't exist; `{"history": []}` if the player exists but has no completed-round events yet

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_main.py`:

```python
def test_players_endpoint_lists_all_ninety_with_availability_relative_to_my_squad(client: TestClient):
    response = client.get("/api/players")
    assert response.status_code == 200
    body = response.json()
    assert len(body["players"]) == 90

    my_squad_ids = {
        p["id"] for p in client.get("/api/squad", params={"manager_id": "default"}).json()["players"]
    }
    for player in body["players"]:
        assert player["is_available"] == (player["id"] not in my_squad_ids)

    sample = body["players"][0]
    assert set(sample) == {
        "id", "name", "position", "club", "price", "skill_rating",
        "season_points", "is_available", "is_watched",
    }


def test_players_endpoint_season_points_are_zero_before_any_round_completes(client: TestClient):
    response = client.get("/api/players")
    assert all(p["season_points"] == 0.0 for p in response.json()["players"])


def test_players_endpoint_is_watched_false_before_anything_is_watched(client: TestClient):
    response = client.get("/api/players")
    assert all(p["is_watched"] is False for p in response.json()["players"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k test_players_endpoint`
Expected: FAIL — `404 Not Found`

- [ ] **Step 3: Implement `GET /api/players` in `backend/app/main.py`**

Written specification (write this route's code yourself, following this exactly):

> Add a `GET /api/players` route inside `create_app()`. Open a connection via `get_connection()`. Look up the `"default"` manager's `squad_players.player_id` set (join through `squads` on `manager_id = 'default'`). Look up the set of `player_id`s currently in the `watchlist` table. Call `app.league.points.compute_season_points(conn)` once. Select every row from `players`. For each, build a dict with keys `id`, `name`, `position`, `club`, `price`, `skill_rating`, `season_points` (the value from `compute_season_points`'s dict for this player's id, or `0.0` if absent), `is_available` set to `True` if the player's id is **not** in the `"default"` squad set else `False`, and `is_watched` set to `True` if the player's id is in the watchlist set else `False`. Return `{"players": [...]}`. Close the connection in a `finally` block, matching the pattern already used by the other routes in this file.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k test_players_endpoint`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add GET /api/players transfer-market listing"
```

- [ ] **Step 6: Write the failing tests for a single player's points history**

Append to `backend/tests/test_main.py`:

```python
def test_player_history_empty_before_any_round_completes(client: TestClient):
    any_player = client.get("/api/players").json()["players"][0]
    response = client.get(f"/api/players/{any_player['id']}/history")
    assert response.status_code == 200
    assert response.json() == {"history": []}


def test_player_history_unknown_player_returns_404(client: TestClient):
    response = client.get("/api/players/not-a-real-id/history")
    assert response.status_code == 404


def test_player_history_orders_by_round_index_ascending(tmp_path, monkeypatch):
    import sqlite3
    import uuid

    from fastapi.testclient import TestClient as _TestClient

    db_file = tmp_path / "player_history_test.db"
    monkeypatch.setenv("FINALLY_DB_PATH", str(db_file))
    from app.main import create_app

    test_client = _TestClient(create_app())
    any_player = test_client.get("/api/players").json()["players"][0]

    conn = sqlite3.connect(db_file)
    for round_index, points in [(1, 6.0), (2, 2.0), (3, 9.0)]:
        round_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO rounds (id, round_index, phase, started_at) VALUES (?, ?, 'results', 'now')",
            (round_id, round_index),
        )
        conn.execute(
            "INSERT INTO round_events (id, round_id, player_id, event_type, points, minute, occurred_at) "
            "VALUES (?, ?, ?, 'goal', ?, 1, 'now')",
            (str(uuid.uuid4()), round_id, any_player["id"], points),
        )
    conn.commit()
    conn.close()

    response = test_client.get(f"/api/players/{any_player['id']}/history")
    assert response.status_code == 200
    history = response.json()["history"]
    assert [h["round_index"] for h in history] == [1, 2, 3]
    assert [h["points"] for h in history] == [6.0, 2.0, 9.0]
```

- [ ] **Step 7: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k player_history`
Expected: FAIL — `404 Not Found` for the first test (route doesn't exist, so it 404s for the wrong reason), and the "unknown player" test currently would also 404 by coincidence — that's fine, both still count as failing for now since the route doesn't exist at all yet; the important distinction (route missing vs. legitimately-unknown-player) only becomes meaningful once Step 8 is implemented.

- [ ] **Step 8: Implement `GET /api/players/{player_id}/history` in `backend/app/main.py`**

Written specification:

> Add a `GET /api/players/{player_id}/history` route. Open a connection. First check the player exists at all (`SELECT 1 FROM players WHERE id = ?`) — if not, raise `HTTPException(404)`. Otherwise, select `rounds.round_index` and `SUM(round_events.points)` from `round_events` joined to `rounds` on `round_id`, filtered to `player_id = ?` and `rounds.phase = 'results'`, grouped by `rounds.round_index`, ordered by `rounds.round_index` ascending. Return `{"history": [{"round_index": ..., "points": ...}, ...]}` (empty list if no completed rounds have events for this player).

- [ ] **Step 9: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k player_history`
Expected: PASS (3 tests)

- [ ] **Step 10: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add per-player points-history endpoint"
```

---

### Task 2: `POST /api/squad/sign` and `POST /api/squad/release`

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: `app.league.transfers.sign_player`/`release_player`/`TransferError`, `app.league.lineup.persist_starting_lineup` (all existing)
- Produces:
  - `POST /api/squad/sign` body `{"player_id": str}` → `200` with the `GET /api/squad`-shaped response on success; `400 {"detail": str(error)}` on `TransferError`
  - `POST /api/squad/release` body `{"player_id": str}` → same success/error shape

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`:

```python
def _free_agent(client: TestClient, position: str | None = None) -> dict:
    players = client.get("/api/players").json()["players"]
    candidates = [p for p in players if p["is_available"]]
    if position:
        candidates = [p for p in candidates if p["position"] == position]
    return candidates[0]


def _owned_player(client: TestClient, position: str | None = None) -> dict:
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    candidates = squad["players"]
    if position:
        candidates = [p for p in candidates if p["position"] == position]
    return candidates[0]


def test_release_then_sign_updates_my_squad(client: TestClient):
    owned = _owned_player(client)

    release_response = client.post("/api/squad/release", json={"player_id": owned["id"]})
    assert release_response.status_code == 200
    assert len(release_response.json()["players"]) == 14

    free_agent = _free_agent(client, position=owned["position"])
    sign_response = client.post("/api/squad/sign", json={"player_id": free_agent["id"]})
    assert sign_response.status_code == 200

    squad = sign_response.json()
    ids = {p["id"] for p in squad["players"]}
    assert len(squad["players"]) == 15
    assert free_agent["id"] in ids
    assert owned["id"] not in ids


def test_sign_player_already_in_my_squad_returns_400(client: TestClient):
    owned = _owned_player(client)
    response = client.post("/api/squad/sign", json={"player_id": owned["id"]})
    assert response.status_code == 400
    assert "detail" in response.json()


def test_sign_player_quota_full_returns_400(client: TestClient):
    # "default" already has its full GK quota (2) from the initial draft.
    free_gk = _free_agent(client, position="GK")
    response = client.post("/api/squad/sign", json={"player_id": free_gk["id"]})
    assert response.status_code == 400


def test_sign_player_insufficient_budget_returns_400(tmp_path, monkeypatch):
    import sqlite3

    from fastapi.testclient import TestClient as _TestClient

    db_file = tmp_path / "budget_test_fantasypl.db"
    monkeypatch.setenv("FINALLY_DB_PATH", str(db_file))
    from app.main import create_app

    test_client = _TestClient(create_app())
    test_client.get("/api/health")  # triggers lazy seeding

    conn = sqlite3.connect(db_file)
    conn.execute("UPDATE managers SET budget_remaining = 0 WHERE id = 'default'")
    conn.commit()
    conn.close()

    free_agent = _free_agent(test_client)
    response = test_client.post("/api/squad/sign", json={"player_id": free_agent["id"]})
    assert response.status_code == 400


def test_release_player_not_owned_returns_400(client: TestClient):
    free_agent = _free_agent(client)
    response = client.post("/api/squad/release", json={"player_id": free_agent["id"]})
    assert response.status_code == 400
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k "sign or release"`
Expected: FAIL — `404 Not Found` for both routes

- [ ] **Step 3: Implement the two routes in `backend/app/main.py`**

Written specification:

> Add `POST /api/squad/sign`, accepting a JSON body with a `player_id` field (use a small inline Pydantic model or read from `Request` — match whatever pattern is idiomatic for the rest of this FastAPI app). Call `transfers.sign_player(conn, "default", player_id)`. If it raises `TransferError`, return a `400` response with body `{"detail": str(exc)}` (use `fastapi.HTTPException(status_code=400, detail=str(exc))`). On success, call `lineup.persist_starting_lineup(conn, "default")` (the squad's makeup changed, so the formation-based starting split needs recomputing), then return the same response shape the existing `get_squad` handler builds for `manager_id="default"` (reuse that handler's logic directly — either by calling it or by factoring its body into a small helper function both routes and `GET /api/squad` all call, whichever keeps the file DRY).
>
> Add `POST /api/squad/release` the same way, calling `transfers.release_player(conn, "default", player_id)` instead, with the same success/error handling and the same `persist_starting_lineup` + squad-response pattern afterward.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k "sign or release"`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add sign/release transfer endpoints"
```

---

### Task 3: `POST /api/squad/formation`

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: `app.league.constants.FORMATIONS`, `app.league.lineup.persist_starting_lineup` (existing)
- Produces: `POST /api/squad/formation` body `{"formation": str}` → `200` with the `GET /api/squad`-shaped response on success; `400 {"detail": "..."}` if `formation` is not a key in `FORMATIONS`

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`:

```python
def test_set_formation_changes_starting_split(client: TestClient):
    response = client.post("/api/squad/formation", json={"formation": "5-4-1"})
    assert response.status_code == 200
    squad = response.json()
    assert squad["formation"] == "5-4-1"
    starting_def = sum(1 for p in squad["players"] if p["position"] == "DEF" and p["is_starting"])
    assert starting_def == 5


def test_set_unknown_formation_returns_400(client: TestClient):
    response = client.post("/api/squad/formation", json={"formation": "6-6-6"})
    assert response.status_code == 400
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k formation`
Expected: FAIL — `404 Not Found`

- [ ] **Step 3: Implement `POST /api/squad/formation` in `backend/app/main.py`**

Written specification:

> Add `POST /api/squad/formation`, body `{"formation": str}`. If the value is not a key in `app.league.constants.FORMATIONS`, raise `HTTPException(400, detail=f"Unknown formation: {formation}")`. Otherwise `UPDATE squads SET formation = ? WHERE manager_id = 'default'`, commit, then call `lineup.persist_starting_lineup(conn, "default")` to recompute which squad members are starting under the new formation, then return the same squad-shaped response as `GET /api/squad`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k formation`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add formation-change endpoint"
```

---

### Task 4: `POST /api/squad/captain` (and expose `captain_player_id` on `GET /api/squad`)

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: nothing new
- Produces:
  - `GET /api/squad` response gains a `"captain_player_id"` field (nullable string) — **this is a change to the existing endpoint from Backend Foundations**
  - `POST /api/squad/captain` body `{"player_id": str}` → `200` with the updated squad response if `player_id` is in the human squad **and** currently starting; `400 {"detail": "..."}` otherwise (not in squad, or benched)

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`:

```python
def test_squad_response_includes_captain_player_id_field(client: TestClient):
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    assert "captain_player_id" in squad


def test_set_captain_to_a_starter_succeeds(client: TestClient):
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starter = next(p for p in squad["players"] if p["is_starting"])

    response = client.post("/api/squad/captain", json={"player_id": starter["id"]})
    assert response.status_code == 200
    assert response.json()["captain_player_id"] == starter["id"]


def test_set_captain_to_a_benched_player_returns_400(client: TestClient):
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    benched = next(p for p in squad["players"] if not p["is_starting"])

    response = client.post("/api/squad/captain", json={"player_id": benched["id"]})
    assert response.status_code == 400


def test_set_captain_to_a_player_not_in_my_squad_returns_400(client: TestClient):
    free_agent = _free_agent(client)
    response = client.post("/api/squad/captain", json={"player_id": free_agent["id"]})
    assert response.status_code == 400
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k captain`
Expected: FAIL — `KeyError`/`AssertionError` on the missing field, `404` on the missing route

- [ ] **Step 3: Modify `GET /api/squad` and add `POST /api/squad/captain` in `backend/app/main.py`**

Written specification:

> First, modify the existing `get_squad` handler: it already selects from `squads` — add `captain_player_id` to that `SELECT` and include it verbatim (it may be `NULL`/`None`) as `"captain_player_id"` in the returned dict, alongside the existing `manager_id`/`formation`/`budget_remaining`/`players` keys.
>
> Then add `POST /api/squad/captain`, body `{"player_id": str}`. Look up the row in `squad_players` for the human's squad and this `player_id`. If no such row exists, or the row's `is_starting` is not `1`, raise `HTTPException(400, detail=...)` (e.g. "Player is not a starter in this squad"). Otherwise `UPDATE squads SET captain_player_id = ? WHERE manager_id = 'default'`, commit, and return the same squad-shaped response (now including the updated `captain_player_id`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k captain`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add captain-selection endpoint and expose captain_player_id on squad"
```

---

### Task 5: `POST /api/squad/rotate` — manual bench ↔ starter swap

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: nothing new
- Produces: `POST /api/squad/rotate` body `{"player_in": str, "player_out": str}` (player ids) → `200` with the `GET /api/squad`-shaped response on success; `400 {"detail": "..."}` if either id isn't in the human's own squad, `player_in` isn't currently benched, `player_out` isn't currently starting, or they aren't the same position

This is distinct from a transfer: no budget or ownership changes, just swapping which two same-position squad members are starting vs. benched — e.g. "move Timber into the starting XI" (in exchange for whichever teammate you name as `player_out`). The pair must be explicit — the endpoint does not guess who to bench.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`:

```python
def test_rotate_swaps_starting_status_within_same_position(client: TestClient):
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    position = next(p["position"] for p in squad["players"] if p["is_starting"])
    starter = next(
        p for p in squad["players"] if p["is_starting"] and p["position"] == position
    )
    benched = next(
        p for p in squad["players"] if not p["is_starting"] and p["position"] == position
    )

    response = client.post(
        "/api/squad/rotate", json={"player_in": benched["id"], "player_out": starter["id"]}
    )
    assert response.status_code == 200

    updated = {p["id"]: p["is_starting"] for p in response.json()["players"]}
    assert updated[benched["id"]] is True
    assert updated[starter["id"]] is False


def test_rotate_different_positions_returns_400(client: TestClient):
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starter = next(p for p in squad["players"] if p["is_starting"])
    benched_other_position = next(
        p for p in squad["players"] if not p["is_starting"] and p["position"] != starter["position"]
    )

    response = client.post(
        "/api/squad/rotate",
        json={"player_in": benched_other_position["id"], "player_out": starter["id"]},
    )
    assert response.status_code == 400


def test_rotate_player_in_already_starting_returns_400(client: TestClient):
    # Default formation is 4-4-2: DEF/MID/FWD each have 2+ starters, so this
    # always finds a same-position pair (unlike naively taking the first two
    # starters, which could both land on the single GK slot).
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starters_by_position: dict[str, list[dict]] = {}
    for p in squad["players"]:
        if p["is_starting"]:
            starters_by_position.setdefault(p["position"], []).append(p)
    a, b = next(group for group in starters_by_position.values() if len(group) >= 2)[:2]

    response = client.post("/api/squad/rotate", json={"player_in": a["id"], "player_out": b["id"]})
    assert response.status_code == 400


def test_rotate_player_not_in_my_squad_returns_400(client: TestClient):
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starter = next(p for p in squad["players"] if p["is_starting"])
    outside_player = _free_agent(client, position=starter["position"])

    response = client.post(
        "/api/squad/rotate", json={"player_in": outside_player["id"], "player_out": starter["id"]}
    )
    assert response.status_code == 400
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k rotate`
Expected: FAIL — `404 Not Found`

- [ ] **Step 3: Implement `POST /api/squad/rotate` in `backend/app/main.py`**

Written specification:

> Add `POST /api/squad/rotate`, body `{"player_in": str, "player_out": str}` (both player ids). Look up the human's squad id, then both `squad_players` rows for `(squad_id, player_in)` and `(squad_id, player_out)`. If either row is missing, raise `HTTPException(400, ...)`. If `player_in`'s `is_starting` is already `1`, or `player_out`'s `is_starting` is already `0`, raise `HTTPException(400, ...)` (nothing to rotate). Look up both players' `position` from the `players` table — if they differ, raise `HTTPException(400, ...)`. Otherwise `UPDATE squad_players SET is_starting = 1 WHERE id = <player_in's row id>` and `UPDATE squad_players SET is_starting = 0 WHERE id = <player_out's row id>`, commit, and return the same squad-shaped response as `GET /api/squad`.
>
> Note: this does **not** go through `persist_starting_lineup` — that function always recomputes the starting split purely by price, which would silently undo a manual rotation. This is a direct, explicit flag swap instead.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k rotate`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add manual starter/bench rotation endpoint"
```

---

### Task 6: Watchlist toggle endpoints

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: the `watchlist` table (Backend Foundations)
- Produces:
  - `POST /api/watchlist/{player_id}` → `200 {"player_id": str, "is_watched": true}` — adds the player to the watchlist; idempotent (watching an already-watched player just returns the same state, not an error); `404` if `player_id` doesn't exist
  - `DELETE /api/watchlist/{player_id}` → `200 {"player_id": str, "is_watched": false}` — removes the player from the watchlist; idempotent (removing a never-watched player is not an error); `404` if `player_id` doesn't exist

Watching a player is independent of squad ownership — you can star a player whether or not they're in your squad (the frontend's "All" vs. "Watchlist" market tabs are a client-side filter over `GET /api/players`' `is_available`/`is_watched` fields; no backend filtering endpoint is needed for that).

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`:

```python
def test_watchlist_add_then_remove(client: TestClient):
    any_player = client.get("/api/players").json()["players"][0]

    add_response = client.post(f"/api/watchlist/{any_player['id']}")
    assert add_response.status_code == 200
    assert add_response.json() == {"player_id": any_player["id"], "is_watched": True}

    watched_state = next(
        p for p in client.get("/api/players").json()["players"] if p["id"] == any_player["id"]
    )
    assert watched_state["is_watched"] is True

    remove_response = client.delete(f"/api/watchlist/{any_player['id']}")
    assert remove_response.status_code == 200
    assert remove_response.json() == {"player_id": any_player["id"], "is_watched": False}

    unwatched_state = next(
        p for p in client.get("/api/players").json()["players"] if p["id"] == any_player["id"]
    )
    assert unwatched_state["is_watched"] is False


def test_watchlist_add_is_idempotent(client: TestClient):
    any_player = client.get("/api/players").json()["players"][0]
    client.post(f"/api/watchlist/{any_player['id']}")

    response = client.post(f"/api/watchlist/{any_player['id']}")
    assert response.status_code == 200
    assert response.json()["is_watched"] is True


def test_watchlist_remove_is_idempotent(client: TestClient):
    any_player = client.get("/api/players").json()["players"][0]  # never watched

    response = client.delete(f"/api/watchlist/{any_player['id']}")
    assert response.status_code == 200
    assert response.json()["is_watched"] is False


def test_watchlist_toggle_unknown_player_returns_404(client: TestClient):
    response = client.post("/api/watchlist/not-a-real-id")
    assert response.status_code == 404

    response = client.delete("/api/watchlist/not-a-real-id")
    assert response.status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k watchlist`
Expected: FAIL — `404 Not Found` for both routes (indistinguishable at this point from the "unknown player" 404 the tests expect elsewhere — that's fine, the route doesn't exist yet at all)

- [ ] **Step 3: Implement `POST /api/watchlist/{player_id}` and `DELETE /api/watchlist/{player_id}` in `backend/app/main.py`**

Written specification:

> Add `POST /api/watchlist/{player_id}`. Check the player exists (`SELECT 1 FROM players WHERE id = ?`) — raise `HTTPException(404)` if not. Otherwise `INSERT OR IGNORE INTO watchlist (id, player_id, added_at) VALUES (?, ?, ?)` (a fresh UUID, the player id, current UTC ISO timestamp) — `OR IGNORE` combined with the table's `UNIQUE (player_id)` constraint makes this idempotent. Commit. Return `{"player_id": player_id, "is_watched": True}`.
>
> Add `DELETE /api/watchlist/{player_id}`. Check the player exists the same way — `404` if not. Otherwise `DELETE FROM watchlist WHERE player_id = ?` (idempotent regardless of whether a row existed). Commit. Return `{"player_id": player_id, "is_watched": False}`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k watchlist`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add watchlist toggle endpoints"
```

---

### Task 7: `GET /api/squad/history`

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: existing `standings`/`rounds` tables (populated by the Round Lifecycle plan's `advance_round`)
- Produces: `GET /api/squad/history` → `200 {"history": [{"round_index": int, "round_points": float, "total_points": float}, ...]}`, ordered by `round_index` ascending, scoped to `manager_id = "default"`; `{"history": []}` if no round has completed yet

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`:

```python
def test_squad_history_empty_before_any_round_completes(client: TestClient):
    response = client.get("/api/squad/history")
    assert response.status_code == 200
    assert response.json() == {"history": []}


def test_squad_history_returns_points_after_a_round(client: TestClient):
    client.post("/api/round/advance")  # planning -> live_round
    client.post("/api/round/advance")  # live_round -> results

    response = client.get("/api/squad/history")
    assert response.status_code == 200
    body = response.json()
    assert len(body["history"]) == 1
    entry = body["history"][0]
    assert entry["round_index"] == 1
    assert "round_points" in entry
    assert "total_points" in entry


def test_squad_history_orders_by_round_index_ascending(client: TestClient):
    for _ in range(6):  # planning->live->results->planning, twice over
        client.post("/api/round/advance")

    response = client.get("/api/squad/history")
    indices = [entry["round_index"] for entry in response.json()["history"]]
    assert indices == sorted(indices)
    assert len(indices) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/test_main.py -v -k squad_history`
Expected: FAIL — `404 Not Found`

- [ ] **Step 3: Implement `GET /api/squad/history` in `backend/app/main.py`**

Written specification:

> Add `GET /api/squad/history`. Join `standings` to `rounds` on `standings.round_id = rounds.id`, filter `standings.manager_id = 'default'`, order by `rounds.round_index` ascending. Return `{"history": [{"round_index": ..., "round_points": ..., "total_points": ...}, ...]}`. If the query returns no rows, return `{"history": []}` (not an error).

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/test_main.py -v -k squad_history`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/main.py backend/tests/test_main.py
git commit -m "feat: add squad points-history endpoint"
```

---

### Task 8: Full backend test suite and manual verification

**Files:** none new — this task only runs and checks

- [ ] **Step 1: Run the full backend test suite**

Run: `cd backend && uv run pytest -v`
Expected: PASS — every test from all three plans so far passes. Count them (`uv run pytest --collect-only -q | tail -1`) and confirm none are skipped or failing.

- [ ] **Step 2: Manually verify the transfer market end-to-end**

Run:
```bash
cd backend && rm -f /tmp/fantasypl_manual_check.db && FINALLY_DB_PATH=/tmp/fantasypl_manual_check.db uv run uvicorn app.main:app --port 8001 &
sleep 1
curl -s http://127.0.0.1:8001/api/players | python3 -c "import sys, json; print(len(json.load(sys.stdin)['players']))"
curl -s http://127.0.0.1:8001/api/squad?manager_id=default | python3 -m json.tool | head -20
STARTER_ID=$(curl -s "http://127.0.0.1:8001/api/squad?manager_id=default" | python3 -c "import sys, json; print(next(p['id'] for p in json.load(sys.stdin)['players'] if p['is_starting']))")
curl -s -X POST http://127.0.0.1:8001/api/squad/captain -H "Content-Type: application/json" -d "{\"player_id\": \"$STARTER_ID\"}"
curl -s http://127.0.0.1:8001/api/squad/history
WATCH_ID=$(curl -s http://127.0.0.1:8001/api/players | python3 -c "import sys, json; print(json.load(sys.stdin)['players'][0]['id'])")
curl -s -X POST http://127.0.0.1:8001/api/watchlist/$WATCH_ID
curl -s http://127.0.0.1:8001/api/players | python3 -c "import sys, json; p = next(p for p in json.load(sys.stdin)['players'] if p['id'] == '$WATCH_ID'); print(p['is_watched'])"
curl -s -X DELETE http://127.0.0.1:8001/api/watchlist/$WATCH_ID
kill %1
```
Expected: players count is `90`; squad JSON now includes `captain_player_id`; the captain-set call returns 200 with `captain_player_id` matching `$STARTER_ID`; history is `{"history": []}` (no rounds advanced in this run); after `POST /api/watchlist/$WATCH_ID`, that player's `is_watched` prints `True`; the final `DELETE` returns `{"player_id": "...", "is_watched": false}`.

- [ ] **Step 3: Commit any fixes found during manual verification**

If Step 2 surfaces a bug not caught by the automated tests, fix it, add a regression test reproducing it, and commit both together:

```bash
git add -A
git commit -m "fix: <describe the bug found during manual verification>"
```

(Skip this step entirely if manual verification found nothing — do not create an empty commit.)

---

## What This Plan Does Not Cover

Deliberately out of scope — each is its own plan per `planning/PLAN.md`:

- LLM chat integration, including LLM-driven transfers/captain/formation changes (LLM Chat Integration plan — will call the same `transfers.sign_player`/`release_player` and formation/captain logic built here, just triggered by structured LLM output instead of a direct HTTP call)
- Frontend, Design System, Docker, and E2E tests (later plans)

By the end of this plan, a human manager can fully manage their squad — browse the market, sign/release players, change formation, set captain, and track points history — entirely through the API, with the same underlying rules (budget, quotas, starting-lineup recomputation) that already govern the bots.

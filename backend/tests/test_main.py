import asyncio
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_fantasypl.db"
    monkeypatch.setenv("FINALLY_DB_PATH", str(db_file))
    monkeypatch.setenv("LLM_MOCK", "true")
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def client_with_squad(client: TestClient, tmp_path: Path):
    """Most squad-management/round-lifecycle/chat tests below assume the
    human manager ("My Team") already owns a full squad — true before defect
    #8, when it was auto-drafted just like the bots. My Team now starts empty
    by design, so this tops it up directly against the same sqlite file the
    app is using, mirroring what a user would otherwise do one sign at a time
    through the market."""
    import sqlite3

    from tests.helpers import sign_full_squad

    conn = sqlite3.connect(tmp_path / "test_fantasypl.db")
    conn.row_factory = sqlite3.Row
    sign_full_squad(conn, "default")
    conn.close()
    return client


@pytest.fixture
def live_server_url(tmp_path: Path, monkeypatch):
    """Runs the app on a real uvicorn server over a real TCP socket, for tests
    that exercise /api/stream/round.

    httpx's ASGITransport (which both TestClient and a plain httpx.AsyncClient
    against an ASGI app use) awaits the *entire* ASGI application call before
    returning any response at all — it does not stream incrementally. Since
    /api/stream/round's generator runs forever (by design, for a real SSE
    client that stays connected), that call never returns under ASGITransport,
    and any test driving it through TestClient hangs indefinitely. A real
    socket connection to a real ASGI server (uvicorn) does not have this
    limitation — HTTP over TCP genuinely delivers headers and body chunks
    incrementally, which is what these tests need.
    """
    db_file = tmp_path / "test_fantasypl_live.db"
    monkeypatch.setenv("FINALLY_DB_PATH", str(db_file))
    from app.main import create_app

    app = create_app()

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=lambda: asyncio.run(server.serve()), daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            httpx.get(f"{base_url}/api/health", timeout=0.5)
            break
        except httpx.TransportError:
            time.sleep(0.1)
    else:
        raise RuntimeError("live_server_url: server did not become ready in time")

    yield base_url

    server.should_exit = True
    thread.join(timeout=3)


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_squad_endpoint_returns_an_empty_squad_for_a_fresh_default_manager(client: TestClient):
    # Defect #8: My Team starts empty on every fresh season — only the 3 bots
    # are auto-drafted; the human builds their squad themselves via the market.
    response = client.get("/api/squad", params={"manager_id": "default"})
    assert response.status_code == 200
    body = response.json()
    assert body["manager_id"] == "default"
    assert body["formation"] == "4-4-2"
    assert body["players"] == []
    assert body["budget_remaining"] == 10000.0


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


def test_round_endpoint_starts_at_planning(client: TestClient):
    response = client.get("/api/round")
    assert response.status_code == 200
    assert response.json() == {
        "round_index": 1, "phase": "planning", "season_complete": False, "total_rounds": 5,
    }


def test_advance_round_progresses_through_full_cycle(client_with_squad: TestClient):
    client = client_with_squad
    r1 = client.post("/api/round/advance")
    assert r1.json() == {"round_index": 1, "phase": "live_round"}

    r2 = client.post("/api/round/advance")
    assert r2.json() == {"round_index": 1, "phase": "results"}

    r3 = client.post("/api/round/advance")
    assert r3.json() == {"round_index": 2, "phase": "planning"}


def test_advance_round_returns_400_once_season_is_complete(client_with_squad: TestClient):
    client = client_with_squad
    for round_number in range(5):
        client.post("/api/round/advance")  # planning -> live_round
        client.post("/api/round/advance")  # live_round -> results
        if round_number < 4:
            client.post("/api/round/advance")  # results -> next round's planning

    round_state = client.get("/api/round").json()
    assert round_state["season_complete"] is True

    response = client.post("/api/round/advance")
    assert response.status_code == 400


def test_advance_round_returns_400_when_my_squad_is_incomplete(client_with_squad: TestClient):
    client = client_with_squad
    owned = _owned_player(client)
    release_response = client.post("/api/squad/release", json={"player_id": owned["id"]})
    assert release_response.status_code == 200

    response = client.post("/api/round/advance")
    assert response.status_code == 400
    assert "squad" in response.json()["detail"].lower()

    # Nothing should have advanced — still planning, round 1.
    round_state = client.get("/api/round").json()
    assert round_state == {
        "round_index": 1, "phase": "planning", "season_complete": False, "total_rounds": 5,
    }


def test_advance_round_returns_400_when_no_captain_is_set(client_with_squad: TestClient):
    """#28: a full squad with no captain could still start a round, silently
    losing the captain-doubling bonus with no warning to the user."""
    client = client_with_squad
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    captain_id = squad["captain_player_id"]
    assert captain_id is not None  # sign_full_squad now always sets one

    # Releasing the captain clears captain_player_id (transfers.py); sign a
    # same-position replacement to keep the squad at 15 without picking a
    # new captain, reproducing "signed a full squad, never chose a captain".
    captain = next(p for p in squad["players"] if p["id"] == captain_id)
    release_response = client.post("/api/squad/release", json={"player_id": captain_id})
    assert release_response.status_code == 200
    free_agent = _free_agent(client, position=captain["position"])
    sign_response = client.post("/api/squad/sign", json={"player_id": free_agent["id"]})
    assert sign_response.status_code == 200
    assert sign_response.json()["captain_player_id"] is None

    response = client.post("/api/round/advance")
    assert response.status_code == 400
    assert "captain" in response.json()["detail"].lower()

    # Nothing should have advanced — still planning, round 1.
    round_state = client.get("/api/round").json()
    assert round_state == {
        "round_index": 1, "phase": "planning", "season_complete": False, "total_rounds": 5,
    }


def test_season_reset_starts_a_fresh_season(client_with_squad: TestClient):
    client = client_with_squad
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

    # Defect #8: a season reset rebuilds My Team empty again, exactly like a
    # fresh app launch — the squad signed during the prior season must not survive.
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    assert squad["players"] == []


def test_advancing_to_results_fast_forwards_the_event_bus(client_with_squad: TestClient):
    """#30: finalizing a round early (before the 30s playback window has
    delivered every event) must flush the event bus immediately, instead of
    leaving the live feed trickling in already-computed results afterward."""
    from app.live.event_bus import event_bus

    client = client_with_squad
    client.post("/api/round/advance")  # planning -> live_round; publishes events
    _, _, published_before = event_bus.get_latest()
    assert published_before is not None

    client.post("/api/round/advance")  # live_round -> results
    _, _, published_after = event_bus.get_latest()

    assert published_after < published_before


def test_standings_endpoint_includes_total_points_after_a_round(client_with_squad: TestClient):
    client = client_with_squad
    client.post("/api/round/advance")  # planning -> live_round
    client.post("/api/round/advance")  # live_round -> results

    response = client.get("/api/league/standings")
    body = response.json()
    assert len(body["standings"]) == 4
    for row in body["standings"]:
        assert "total_points" in row


def test_stream_round_delivers_published_events(live_server_url: str, monkeypatch, tmp_path: Path):
    import sqlite3

    from tests.helpers import sign_full_squad

    monkeypatch.setattr("app.main.PLAYBACK_SECONDS", 0.05)
    # Defect #8: My Team starts empty — advance_round now 400s on an
    # incomplete squad, so top it up first for this test to reach live_round.
    conn = sqlite3.connect(tmp_path / "test_fantasypl_live.db")
    conn.row_factory = sqlite3.Row
    sign_full_squad(conn, "default")
    conn.close()

    with httpx.Client(base_url=live_server_url, timeout=10.0) as client:
        client.post("/api/round/advance")  # publishes this round's events to the event bus

        with client.stream("GET", "/api/stream/round") as response:
            assert response.status_code == 200
            first_data_line = None
            for line in response.iter_lines():
                if line.startswith("data:"):
                    first_data_line = line
                    break
            assert first_data_line is not None


def test_stream_round_delivers_events_in_minute_order_not_publish_order(
    live_server_url: str, monkeypatch
):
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

    with httpx.Client(base_url=live_server_url, timeout=10.0) as client:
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

    with _TestClient(create_app()) as test_client:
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


def test_release_then_sign_updates_my_squad(client_with_squad: TestClient):
    client = client_with_squad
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


def test_sign_player_starts_immediately_when_no_starting_slot_is_taken(client_with_squad: TestClient):
    # Release both GKs so the position has zero starting players at all —
    # a genuinely open starting slot for the newly-signed replacement.
    client = client_with_squad
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    for gk in [p for p in squad["players"] if p["position"] == "GK"]:
        client.post("/api/squad/release", json={"player_id": gk["id"]})

    free_gk = _free_agent(client, position="GK")
    response = client.post("/api/squad/sign", json={"player_id": free_gk["id"]})
    assert response.status_code == 200
    signed = next(p for p in response.json()["players"] if p["id"] == free_gk["id"])
    assert signed["is_starting"] is True


def test_sign_player_does_not_displace_an_existing_starter_even_if_pricier(client_with_squad: TestClient):
    # KNOWN_ISSUES.md #15: signing a pricier/higher-rated player must not
    # auto-optimize an already-full position's starting XI — the new player
    # goes to the bench, and every existing starter of that position stays put.
    client = client_with_squad
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starting_defs = [p for p in squad["players"] if p["position"] == "DEF" and p["is_starting"]]
    assert len(starting_defs) == 4  # 4-4-2's full DEF starting quota
    starting_def_ids = {p["id"] for p in starting_defs}

    bench_def = next(p for p in squad["players"] if p["position"] == "DEF" and not p["is_starting"])
    release_response = client.post("/api/squad/release", json={"player_id": bench_def["id"]})
    budget = release_response.json()["budget_remaining"]

    # The priciest *affordable* free agent — proves price doesn't matter once
    # the position's starting slots are already full.
    players = client.get("/api/players").json()["players"]
    priciest_affordable_def = max(
        (p for p in players if p["is_available"] and p["position"] == "DEF" and p["price"] <= budget),
        key=lambda p: p["price"],
    )
    response = client.post("/api/squad/sign", json={"player_id": priciest_affordable_def["id"]})
    assert response.status_code == 200

    updated = response.json()
    new_player = next(p for p in updated["players"] if p["id"] == priciest_affordable_def["id"])
    assert new_player["is_starting"] is False
    for starter_id in starting_def_ids:
        starter = next(p for p in updated["players"] if p["id"] == starter_id)
        assert starter["is_starting"] is True


def test_sign_player_already_in_my_squad_returns_400(client_with_squad: TestClient):
    client = client_with_squad
    owned = _owned_player(client)
    response = client.post("/api/squad/sign", json={"player_id": owned["id"]})
    assert response.status_code == 400
    assert "detail" in response.json()


def test_sign_player_quota_full_returns_400(client_with_squad: TestClient):
    # "default" already has its full GK quota (2) once client_with_squad tops it up.
    client = client_with_squad
    free_gk = _free_agent(client, position="GK")
    response = client.post("/api/squad/sign", json={"player_id": free_gk["id"]})
    assert response.status_code == 400


def test_sign_player_insufficient_budget_returns_400(tmp_path, monkeypatch):
    import sqlite3

    from fastapi.testclient import TestClient as _TestClient

    db_file = tmp_path / "budget_test_fantasypl.db"
    monkeypatch.setenv("FINALLY_DB_PATH", str(db_file))
    from app.main import create_app

    with _TestClient(create_app()) as test_client:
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


def test_set_formation_changes_starting_split(client_with_squad: TestClient):
    client = client_with_squad
    response = client.post("/api/squad/formation", json={"formation": "5-4-1"})
    assert response.status_code == 200
    squad = response.json()
    assert squad["formation"] == "5-4-1"
    starting_def = sum(1 for p in squad["players"] if p["position"] == "DEF" and p["is_starting"])
    assert starting_def == 5


def test_set_unknown_formation_returns_400(client: TestClient):
    response = client.post("/api/squad/formation", json={"formation": "6-6-6"})
    assert response.status_code == 400


def test_squad_response_includes_captain_player_id_field(client: TestClient):
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    assert "captain_player_id" in squad


def test_set_captain_to_a_starter_succeeds(client_with_squad: TestClient):
    client = client_with_squad
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starter = next(p for p in squad["players"] if p["is_starting"])

    response = client.post("/api/squad/captain", json={"player_id": starter["id"]})
    assert response.status_code == 200
    assert response.json()["captain_player_id"] == starter["id"]


def test_set_captain_to_a_benched_player_returns_400(client_with_squad: TestClient):
    client = client_with_squad
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    benched = next(p for p in squad["players"] if not p["is_starting"])

    response = client.post("/api/squad/captain", json={"player_id": benched["id"]})
    assert response.status_code == 400


def test_set_captain_to_a_player_not_in_my_squad_returns_400(client: TestClient):
    free_agent = _free_agent(client)
    response = client.post("/api/squad/captain", json={"player_id": free_agent["id"]})
    assert response.status_code == 400


def test_rotate_swaps_starting_status_within_same_position(client_with_squad: TestClient):
    client = client_with_squad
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


def test_rotate_different_positions_returns_400(client_with_squad: TestClient):
    client = client_with_squad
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


def test_rotate_player_in_already_starting_returns_400(client_with_squad: TestClient):
    # Default formation is 4-4-2: DEF/MID/FWD each have 2+ starters, so this
    # always finds a same-position pair (unlike naively taking the first two
    # starters, which could both land on the single GK slot).
    client = client_with_squad
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starters_by_position: dict[str, list[dict]] = {}
    for p in squad["players"]:
        if p["is_starting"]:
            starters_by_position.setdefault(p["position"], []).append(p)
    a, b = next(group for group in starters_by_position.values() if len(group) >= 2)[:2]

    response = client.post("/api/squad/rotate", json={"player_in": a["id"], "player_out": b["id"]})
    assert response.status_code == 400


def test_rotate_player_not_in_my_squad_returns_400(client_with_squad: TestClient):
    client = client_with_squad
    squad = client.get("/api/squad", params={"manager_id": "default"}).json()
    starter = next(p for p in squad["players"] if p["is_starting"])
    outside_player = _free_agent(client, position=starter["position"])

    response = client.post(
        "/api/squad/rotate", json={"player_in": outside_player["id"], "player_out": starter["id"]}
    )
    assert response.status_code == 400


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


def test_squad_history_empty_before_any_round_completes(client: TestClient):
    response = client.get("/api/squad/history")
    assert response.status_code == 200
    assert response.json() == {"history": []}


def test_squad_history_returns_points_after_a_round(client_with_squad: TestClient):
    client = client_with_squad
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


def test_squad_history_orders_by_round_index_ascending(client_with_squad: TestClient):
    client = client_with_squad
    for _ in range(6):  # planning->live->results->planning, twice over
        client.post("/api/round/advance")

    response = client.get("/api/squad/history")
    indices = [entry["round_index"] for entry in response.json()["history"]]
    assert indices == sorted(indices)
    assert len(indices) == 2


def test_squad_history_accepts_a_manager_id_for_a_bot(client_with_squad: TestClient):
    # Points History (KNOWN_ISSUES.md #18) needs every manager's history, not
    # just the human's, to plot a line per manager.
    client = client_with_squad
    client.post("/api/round/advance")  # planning -> live_round
    client.post("/api/round/advance")  # live_round -> results

    standings = client.get("/api/league/standings").json()["standings"]
    bot = next(row for row in standings if row["is_bot"])

    response = client.get("/api/squad/history", params={"manager_id": bot["manager_id"]})
    assert response.status_code == 200
    body = response.json()
    assert len(body["history"]) == 1
    assert body["history"][0]["round_index"] == 1
    # Proves manager_id is actually respected, not silently ignored in favor
    # of the human's own history — the bot's recorded total must match its
    # own standings row exactly.
    assert body["history"][0]["total_points"] == bot["total_points"]


def test_chat_captain_trigger_sets_a_real_captain(client_with_squad: TestClient, monkeypatch):
    # Force the mock to name a real starter instead of the generic
    # "Mock Captain" placeholder, so this test can assert a real state change.
    client = client_with_squad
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


def test_chat_rotation_trigger_swaps_a_real_bench_starter_pair(client_with_squad: TestClient, monkeypatch):
    client = client_with_squad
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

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
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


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


def test_stream_round_delivers_published_events(live_server_url: str, monkeypatch):
    monkeypatch.setattr("app.main.PLAYBACK_SECONDS", 0.05)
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

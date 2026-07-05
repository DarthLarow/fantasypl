from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_fantasypl.db"
    monkeypatch.setenv("FINALLY_DB_PATH", str(db_file))
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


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

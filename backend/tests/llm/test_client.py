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

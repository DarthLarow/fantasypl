from app.llm.client import _parse_content, call_llm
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


def test_parse_content_strips_json_code_fence():
    # Confirmed empirically: with a large squad-context system prompt, the
    # real gateway's model wraps its JSON reply in a markdown code fence
    # despite being told to respond with raw JSON only.
    fenced = '```json\n{"message": "hi", "transfers": []}\n```'
    assert _parse_content(fenced) == '{"message": "hi", "transfers": []}'


def test_parse_content_strips_plain_code_fence():
    fenced = '```\n{"message": "hi"}\n```'
    assert _parse_content(fenced) == '{"message": "hi"}'


def test_parse_content_strips_think_block_and_code_fence_together():
    raw = '<think>reasoning...</think>```json\n{"message": "hi"}\n```'
    assert _parse_content(raw) == '{"message": "hi"}'


def test_parse_content_passes_through_plain_json_unchanged():
    assert _parse_content('{"message": "hi"}') == '{"message": "hi"}'

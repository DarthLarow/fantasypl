import os

from litellm import completion

from .schema import ChatResponse, Rotation, Transfer


def _mock_response(last_content: str) -> ChatResponse:
    lowered = last_content.lower()

    if "captain" in lowered:
        return ChatResponse(message="Mock: captain set.", captain_name="Mock Captain")
    if "sign" in lowered or "transfer" in lowered:
        return ChatResponse(
            message="Mock: transfer suggested.",
            transfers=[Transfer(player_out_name="Mock Out", player_in_name="Mock In")],
        )
    if "rotate" in lowered or "rotation" in lowered or "move" in lowered:
        return ChatResponse(
            message="Mock: rotation suggested.",
            rotations=[Rotation(player_in_name="Mock In", player_out_name="Mock Out")],
        )
    if "formation" in lowered:
        return ChatResponse(message="Mock: formation changed.", formation="3-4-3")

    return ChatResponse(message=f"Mock response to: {last_content}")


def _parse_content(raw: str) -> str:
    # The corporate gateway's reasoning-capable models emit a
    # <think>...</think> preamble before the actual JSON content — confirmed
    # empirically via scripts/smoke_test_llm.py, not documented anywhere.
    if "</think>" in raw:
        raw = raw.split("</think>", 1)[1]
    raw = raw.strip()

    # The model frequently wraps its JSON in a markdown code fence
    # (```json ... ``` or plain ``` ... ```) despite being asked for raw
    # JSON — confirmed empirically against real chat requests with a full
    # squad-context system prompt. Strip the fence before parsing.
    if raw.startswith("```"):
        raw = raw.removeprefix("```json").removeprefix("```")
        raw = raw.removesuffix("```")
        raw = raw.strip()

    return raw


def call_llm(messages: list[dict[str, str]]) -> ChatResponse:
    if os.environ.get("LLM_MOCK") == "true":
        return _mock_response(messages[-1]["content"])

    # This gateway always responds with SSE chunks (data: {...}\n\n) even for
    # a plain non-streaming request, and response_format enforcement doesn't
    # work over that path — confirmed via scripts/smoke_test_llm.py. Request
    # stream=True explicitly and accumulate delta.content manually instead.
    chunks = completion(
        model=os.environ["LLM_MODEL"],
        api_base=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
        messages=messages,
        stream=True,
    )

    content = ""
    for chunk in chunks:
        delta = chunk.choices[0].delta
        if getattr(delta, "content", None):
            content += delta.content

    return ChatResponse.model_validate_json(_parse_content(content))

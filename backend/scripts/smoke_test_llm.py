"""One-off manual probe: confirms LiteLLM can reach the corporate gateway
and get a structured response back, before any app code depends on it.
Run with: cd backend && uv run python scripts/smoke_test_llm.py
"""

import os

from dotenv import load_dotenv
from litellm import completion
from pydantic import BaseModel


class Ping(BaseModel):
    reply: str


def main() -> None:
    load_dotenv()

    model = os.environ["LLM_MODEL"]
    api_base = os.environ["LLM_BASE_URL"]
    api_key = os.environ["LLM_API_KEY"]

    print(f"Calling model={model} api_base={api_base} ...")

    # This gateway always responds with SSE chunks (data: {...}\n\n) even when
    # asked for a plain non-streaming completion, and the model emits a
    # <think>...</think> reasoning block before the actual JSON content —
    # confirmed empirically against this gateway/key, not documented anywhere.
    # stream=True + manual accumulation avoids litellm's non-streaming code
    # path, which tries to json.loads() the whole raw chunked body and fails.
    chunks = completion(
        model=model,
        api_base=api_base,
        api_key=api_key,
        messages=[
            {"role": "user", "content": 'Reply with JSON: {"reply": "pong"}'}
        ],
        stream=True,
    )

    content = ""
    for chunk in chunks:
        delta = chunk.choices[0].delta
        if getattr(delta, "content", None):
            content += delta.content

    print("Raw accumulated content:", repr(content))

    # Strip a leading reasoning block if the model emitted one.
    if "</think>" in content:
        content = content.split("</think>", 1)[1]
    content = content.strip()

    print("Cleaned content:", repr(content))
    parsed = Ping.model_validate_json(content)
    print("Parsed:", parsed)


if __name__ == "__main__":
    main()

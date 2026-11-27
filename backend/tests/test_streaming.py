import json

import httpx
import pytest

from app.core.errors import AppError
from app.providers.base import ProviderCompletionRequest
from app.providers.gemini import GeminiAdapter
from app.providers.openrouter import OpenRouterAdapter
from tests.conftest import make_mock_client


@pytest.mark.asyncio
async def test_openai_compatible_sse_streaming_parser(test_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        sse_payload = (
            'data: {"choices":[{"delta":{"content":"Hello "},"finish_reason":null}]}\n\n'
            'data: {"choices":[{"delta":{"content":"Atomic"},"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2,"total_tokens":7}}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(
            200,
            content=sse_payload.encode("utf-8"),
            headers={"Content-Type": "text/event-stream"},
        )

    adapter = OpenRouterAdapter(test_settings, client=make_mock_client(handler))
    chunks = []
    async for chunk in adapter.stream_completion(
        ProviderCompletionRequest(
            model_id="meta-llama/llama-3.3-70b-instruct:free",
            messages=[{"role": "user", "content": "Hi"}],
        )
    ):
        chunks.append(chunk)

    text = "".join(c.delta_text for c in chunks)
    assert text == "Hello Atomic"
    assert any(c.usage and c.usage.total_tokens == 7 for c in chunks)
    assert chunks[-1].done is True


@pytest.mark.asyncio
async def test_gemini_sse_streaming_parser(test_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        c1 = json.dumps({"candidates": [{"content": {"parts": [{"text": "Fast "}]}}]})
        c2 = json.dumps(
            {
                "candidates": [{"content": {"parts": [{"text": "Flash"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2, "totalTokenCount": 6},
            }
        )
        sse_payload = f"data: {c1}\n\ndata: {c2}\n\n"
        return httpx.Response(
            200,
            content=sse_payload.encode("utf-8"),
            headers={"Content-Type": "text/event-stream"},
        )

    adapter = GeminiAdapter(test_settings, client=make_mock_client(handler))
    chunks = []
    async for chunk in adapter.stream_completion(
        ProviderCompletionRequest(
            model_id="gemini-3.8-flash",
            messages=[{"role": "user", "content": "Hi"}],
        )
    ):
        chunks.append(chunk)

    assert "".join(c.delta_text for c in chunks) == "Fast Flash"
    assert any(c.usage and c.usage.total_tokens == 6 for c in chunks)


@pytest.mark.asyncio
async def test_provider_outage_503_normalizes_without_fallback(test_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, content=b'{"error": {"message": "Upstream unavailable"}}')

    adapter = OpenRouterAdapter(test_settings, client=make_mock_client(handler))
    with pytest.raises(AppError) as err:
        async for _ in adapter.stream_completion(
            ProviderCompletionRequest(
                model_id="meta-llama/llama-3.3-70b-instruct:free",
                messages=[{"role": "user", "content": "Hi"}],
            )
        ):
            pass
    assert err.value.code == "provider_unavailable"
    assert "temporarily unavailable" in err.value.message.lower()

import json
import httpx
import pytest

from app.core.errors import AppError
from app.providers.base import ProviderCompletionRequest
from app.providers.cerebras import CerebrasAdapter
from app.providers.gemini import GeminiAdapter
from app.providers.groq import GroqAdapter
from app.providers.nvidia import NVIDIAAdapter
from app.providers.openrouter import OpenRouterAdapter
from app.providers.replicate import ReplicateAdapter
from app.schemas.models import FreeEligibilityStatus
from tests.conftest import json_response, make_mock_client


@pytest.mark.asyncio
async def test_openrouter_discovery_and_completion(test_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {test_settings.openrouter_api_key}"
        if request.url.path.endswith("/models"):
            return json_response(
                200,
                {
                    "data": [
                        {
                            "id": "meta-llama/llama-3.3-70b-instruct:free",
                            "name": "Llama 3.3 70B Free",
                            "context_length": 131072,
                            "pricing": {"prompt": "0", "completion": "0"},
                            "supported_parameters": ["temperature", "tools"],
                            "architecture": {"input_modalities": ["text"]},
                        },
                        {
                            "id": "anthropic/claude-3.5-sonnet",
                            "name": "Claude 3.5 Sonnet",
                            "context_length": 200000,
                            "pricing": {"prompt": "0.000003", "completion": "0.000015"},
                            "supported_parameters": ["temperature", "tools"],
                        },
                    ]
                },
            )
        if request.url.path.endswith("/chat/completions"):
            return json_response(
                200,
                {
                    "choices": [{"message": {"content": "OpenRouter reply"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                },
            )
        return json_response(404, {"error": "not found"})

    adapter = OpenRouterAdapter(test_settings, client=make_mock_client(handler))
    val = await adapter.validate_credentials()
    assert val.valid is True
    models = await adapter.list_models()
    assert len(models) == 2
    assert models[0].eligibility_status == FreeEligibilityStatus.VERIFIED_FREE
    assert models[1].eligibility_status == FreeEligibilityStatus.PAID

    res = await adapter.create_completion(
        ProviderCompletionRequest(
            model_id="meta-llama/llama-3.3-70b-instruct:free",
            messages=[{"role": "user", "content": "Hi"}],
            stream=False,
        )
    )
    assert res.content == "OpenRouter reply"
    assert res.usage.total_tokens == 15


@pytest.mark.asyncio
async def test_gemini_discovery_and_completion(test_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == test_settings.gemini_api_key
        assert "key=" not in str(request.url)
        if request.url.path.endswith("/models"):
            return json_response(
                200,
                {
                    "models": [
                        {
                            "name": "models/gemini-3.8-flash",
                            "displayName": "Gemini 3.8 Flash",
                            "inputTokenLimit": 1048576,
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/gemini-4-argon",
                            "displayName": "Gemini 4 Argon",
                            "inputTokenLimit": 1048576,
                            "supportedGenerationMethods": ["generateContent"],
                        },
                    ]
                },
            )
        if ":generateContent" in request.url.path:
            body = json.loads(request.content.decode("utf-8"))
            assert body["systemInstruction"]["parts"][0]["text"] == "Be concise."
            return json_response(
                200,
                {
                    "candidates": [
                        {"content": {"parts": [{"text": "Gemini reply"}]}, "finishReason": "STOP"}
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 12,
                        "candidatesTokenCount": 4,
                        "totalTokenCount": 16,
                    },
                },
            )
        return json_response(404, {})

    adapter = GeminiAdapter(test_settings, client=make_mock_client(handler))
    models = await adapter.list_models()
    by_id = {m.model_id: m for m in models}
    assert by_id["gemini-3.8-flash"].eligibility_status == FreeEligibilityStatus.VERIFIED_FREE
    assert by_id["gemini-4-argon"].eligibility_status == FreeEligibilityStatus.PAID

    res = await adapter.create_completion(
        ProviderCompletionRequest(
            model_id="gemini-3.8-flash",
            messages=[{"role": "user", "content": "Hello"}],
            system_instruction="Be concise.",
            stream=False,
        )
    )
    assert res.content == "Gemini reply"
    assert res.usage.total_tokens == 16


@pytest.mark.asyncio
async def test_nvidia_groq_cerebras_adapters_and_error_redaction(test_settings):
    def nvidia_handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            200,
            {"data": [{"id": "meta/llama-3.3-70b-instruct", "owned_by": "meta"}]},
        )

    nvidia = NVIDIAAdapter(test_settings, client=make_mock_client(nvidia_handler))
    nv_models = await nvidia.list_models()
    assert len(nv_models) == 1
    assert nv_models[0].eligibility_status == FreeEligibilityStatus.UNKNOWN
    assert nv_models[0].free_tier_eligible is False

    def groq_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return json_response(
                200,
                {
                    "data": [
                        {
                            "id": "llama-3.3-70b-versatile",
                            "owned_by": "Meta",
                            "context_window": 131072,
                            "active": True,
                        }
                    ]
                },
            )
        return json_response(429, {"error": {"message": f"Rate limit hit with {test_settings.groq_api_key}"}})

    groq = GroqAdapter(test_settings, client=make_mock_client(groq_handler))
    groq_models = await groq.list_models()
    assert groq_models[0].eligibility_status == FreeEligibilityStatus.VERIFIED_FREE

    with pytest.raises(AppError) as exc_info:
        await groq.create_completion(
            ProviderCompletionRequest(
                model_id="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": "Hi"}],
                stream=False,
            )
        )
    assert exc_info.value.code == "provider_rate_limited"
    assert test_settings.groq_api_key not in exc_info.value.message

    def cerebras_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return json_response(200, {"data": [{"id": "qwen-3.8-27b", "owned_by": "cerebras"}]})
        return json_response(401, {"error": {"message": "Invalid API key"}})

    cerebras = CerebrasAdapter(test_settings, client=make_mock_client(cerebras_handler))
    c_models = await cerebras.list_models()
    assert c_models[0].eligibility_status == FreeEligibilityStatus.UNKNOWN
    val = await cerebras.validate_credentials()
    assert val.valid is True


@pytest.mark.asyncio
async def test_replicate_adapter_validation_strict_free_gate_and_image_generation(test_settings):
    settings = test_settings.model_copy(update={"replicate_api_key": "r8_testSecretReplicateToken1234"})

    def replicate_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer r8_testSecretReplicateToken1234"
        if request.url.path == "/v1/account":
            return json_response(200, {"type": "user", "username": "gowshik-test"})
        if request.url.path.endswith("/predictions"):
            body = json.loads(request.content.decode("utf-8"))
            assert body["input"]["aspect_ratio"] == "16:9"
            return json_response(
                201,
                {
                    "id": "pred-123",
                    "status": "succeeded",
                    "output": ["https://replicate.delivery/pbxt/test-image.webp"],
                },
            )
        return json_response(404, {})

    adapter = ReplicateAdapter(settings, client=make_mock_client(replicate_handler))
    val = await adapter.validate_credentials()
    assert val.valid is True
    assert val.status == "connected"

    models = await adapter.list_models()
    assert len(models) > 0
    assert all(m.eligibility_status == FreeEligibilityStatus.UNKNOWN for m in models)
    assert all(m.free_tier_eligible is False for m in models)

    img = await adapter.generate_image(
        prompt="Create an image of a futuristic lab in 16:9",
        aspect_ratio="16:9",
        dimensions="1344 × 768",
    )
    assert img.image_src == "https://replicate.delivery/pbxt/test-image.webp"
    assert img.aspect_ratio == "16:9"
    assert img.dimensions == "1344 × 768"

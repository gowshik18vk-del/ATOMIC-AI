from datetime import datetime, timezone

import pytest

from app.core.errors import AppError
from app.providers.registry import ModelRegistry
from app.providers.router import ProviderRouter
from app.schemas.chat import AttachmentItem, ChatCompletionRequest
from app.schemas.models import (
    AvailabilityStatus,
    FreeEligibilityStatus,
    ModelCapabilities,
    NormalizedModel,
)


def _seed_registry(test_settings) -> ModelRegistry:
    registry = ModelRegistry(test_settings)
    now = datetime.now(timezone.utc)

    groq_free = NormalizedModel(
        model_id="llama-3.3-70b-versatile",
        model_name="Llama 3.3 70B Versatile",
        provider_id="groq",
        provider_name="Groq",
        context_length=131072,
        input_price=0.0,
        output_price=0.0,
        capabilities=ModelCapabilities(text_generation=True, streaming=True, tool_calling=True),
        free_tier_eligible=True,
        eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
        availability_status=AvailabilityStatus.AVAILABLE,
        last_verified_at=now,
    )
    gemini_vision = NormalizedModel(
        model_id="gemini-3.8-flash",
        model_name="Gemini 3.8 Flash",
        provider_id="gemini",
        provider_name="Google Gemini",
        context_length=1048576,
        input_price=0.0,
        output_price=0.0,
        capabilities=ModelCapabilities(
            text_generation=True,
            image_input=True,
            tool_calling=True,
            structured_json=True,
            streaming=True,
            reasoning=True,
        ),
        free_tier_eligible=True,
        eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
        availability_status=AvailabilityStatus.AVAILABLE,
        last_verified_at=now,
    )
    openrouter_paid = NormalizedModel(
        model_id="openai/gpt-4o",
        model_name="GPT-4o",
        provider_id="openrouter",
        provider_name="OpenRouter",
        context_length=128000,
        input_price=0.005,
        output_price=0.015,
        capabilities=ModelCapabilities(text_generation=True, image_input=True),
        free_tier_eligible=False,
        eligibility_status=FreeEligibilityStatus.PAID,
        availability_status=AvailabilityStatus.AVAILABLE,
        last_verified_at=now,
    )

    registry._states["groq"].connection_status = "connected"
    registry._states["groq"].discovered_models = [groq_free]
    registry._states["groq"].verified_free_models = [groq_free]
    registry._states["groq"].avg_latency_ms = 250

    registry._states["gemini"].connection_status = "connected"
    registry._states["gemini"].discovered_models = [gemini_vision]
    registry._states["gemini"].verified_free_models = [gemini_vision]
    registry._states["gemini"].avg_latency_ms = 400

    registry._states["openrouter"].connection_status = "connected"
    registry._states["openrouter"].discovered_models = [openrouter_paid]
    registry._states["openrouter"].verified_free_models = []

    registry._last_refreshed_at = now
    registry._last_refresh_monotonic = 10**12
    return registry


@pytest.mark.asyncio
async def test_routing_uses_selected_provider_directly(test_settings, db_session):
    registry = _seed_registry(test_settings)
    router = ProviderRouter(registry, test_settings)

    target = await router.resolve_and_guard(
        ChatCompletionRequest(
            provider_id="groq",
            model_id="llama-3.3-70b-versatile",
            prompt="Hello",
        ),
        db_session,
    )
    assert target.adapter.provider_id == "groq"
    assert target.model.model_id == "llama-3.3-70b-versatile"
    assert target.auto_selected is False


@pytest.mark.asyncio
async def test_auto_selects_vision_free_model_and_never_paid(test_settings, db_session):
    registry = _seed_registry(test_settings)
    router = ProviderRouter(registry, test_settings)

    target = await router.resolve_and_guard(
        ChatCompletionRequest(
            provider_id="auto",
            model_id="auto",
            prompt="Describe this image",
            attachments=[
                AttachmentItem(
                    name="diagram.png",
                    mime_type="image/png",
                    data_url="data:image/png;base64,AAAA",
                )
            ],
        ),
        db_session,
    )
    assert target.auto_selected is True
    assert target.model.provider_id == "gemini"
    assert target.model.model_id == "gemini-3.8-flash"
    assert target.model.free_tier_eligible is True


@pytest.mark.asyncio
async def test_auto_fails_cleanly_when_no_free_models_exist(test_settings, db_session):
    registry = _seed_registry(test_settings)
    registry._states["groq"].verified_free_models = []
    registry._states["gemini"].verified_free_models = []
    router = ProviderRouter(registry, test_settings)

    with pytest.raises(AppError) as err:
        await router.resolve_and_guard(
            ChatCompletionRequest(provider_id="auto", model_id="auto", prompt="Hi"),
            db_session,
        )
    assert err.value.code == "no_free_models_available"

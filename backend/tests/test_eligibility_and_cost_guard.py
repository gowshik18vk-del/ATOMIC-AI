from datetime import datetime, timezone

import pytest

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import UsageLedger
from app.providers.eligibility import (
    clean_model_name,
    deduplicate_models,
    filter_verified_free_models,
    is_model_strictly_free,
)
from app.providers.openrouter import OpenRouterAdapter
from app.providers.registry import ModelRegistry
from app.providers.router import ProviderRouter
from app.schemas.chat import ChatCompletionRequest
from app.schemas.models import AvailabilityStatus, FreeEligibilityStatus, NormalizedModel


def _model(
    provider_id: str,
    model_id: str,
    status: FreeEligibilityStatus,
    free: bool,
    in_price: float | None = 0.0,
    out_price: float | None = 0.0,
) -> NormalizedModel:
    return NormalizedModel(
        model_id=model_id,
        model_name=model_id,
        provider_id=provider_id,
        provider_name=provider_id.title(),
        input_price=in_price,
        output_price=out_price,
        free_tier_eligible=free,
        eligibility_status=status,
        availability_status=AvailabilityStatus.AVAILABLE,
        last_verified_at=datetime.now(timezone.utc),
    )


def test_openrouter_rejects_free_name_with_nonzero_or_missing_pricing(test_settings):
    adapter = OpenRouterAdapter(test_settings)
    # Name claims :free, but request pricing is non-zero -> PAID
    status_paid, _ = adapter.check_free_eligibility(
        {"id": "vendor/model:free", "pricing": {"prompt": "0", "completion": "0", "request": "0.01"}}
    )
    assert status_paid == FreeEligibilityStatus.PAID

    # Missing pricing -> UNKNOWN
    status_unk, _ = adapter.check_free_eligibility({"id": "vendor/open-weights-free"})
    assert status_unk == FreeEligibilityStatus.UNKNOWN

    # Verified $0 pricing -> VERIFIED_FREE
    status_free, _ = adapter.check_free_eligibility(
        {"id": "vendor/model:free", "pricing": {"prompt": "0", "completion": "0"}}
    )
    assert status_free == FreeEligibilityStatus.VERIFIED_FREE


def test_strict_free_filter_excludes_paid_and_unknown():
    models = [
        _model("openrouter", "free-model", FreeEligibilityStatus.VERIFIED_FREE, True, 0.0, 0.0),
        _model("openrouter", "paid-model", FreeEligibilityStatus.PAID, False, 0.001, 0.002),
        _model("nvidia", "unknown-model", FreeEligibilityStatus.UNKNOWN, False, None, None),
        _model("openrouter", "mismatched-price", FreeEligibilityStatus.VERIFIED_FREE, True, 0.001, 0.0),
    ]
    filtered = filter_verified_free_models(models)
    assert [m.model_id for m in filtered] == ["free-model"]
    assert not is_model_strictly_free(models[3])


def test_clean_model_name_and_deduplication():
    assert clean_model_name("NVIDIA: Nemotron 3 Ultra (free)", "nvidia/nemotron-3-ultra-550b-a55b:free") == "Nemotron 3 Ultra"
    assert clean_model_name("nvidia/nemotron-3.5-bolt-e4b", "nvidia/nemotron-3.5-bolt-e4b") == "Nemotron 3.5 Bolt E4B"

    m_or = _model("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free", FreeEligibilityStatus.VERIFIED_FREE, True)
    m_or.model_name = "Nemotron 3 Ultra"
    m_nv = _model("nvidia", "nvidia/nemotron-3-ultra-550b-a55b", FreeEligibilityStatus.VERIFIED_FREE, True)
    m_nv.model_name = "Nemotron 3 Ultra 550B A55B"

    deduped = deduplicate_models([m_or, m_nv])
    assert len(deduped) == 1
    assert deduped[0].provider_id == "nvidia"


@pytest.mark.asyncio
async def test_registry_refresh_deduplicates_openrouter_and_nvidia_preferring_nvidia(test_settings):
    import httpx
    from tests.conftest import json_response, make_mock_client

    settings = Settings(
        **{
            **test_settings.model_dump(),
            "gemini_api_key": "",
            "groq_api_key": "",
            "cerebras_api_key": "",
            "nvidia_free_tier_verified": True,
            "verify_models_on_refresh": False,
        }
    )
    registry = ModelRegistry(settings)
    registry.set_injected_client(
        "openrouter",
        make_mock_client(
            lambda _r: json_response(
                200,
                {
                    "data": [
                        {
                            "id": "nvidia/nemotron-3-ultra-550b-a55b:free",
                            "name": "NVIDIA: Nemotron 3 Ultra (free)",
                            "pricing": {"prompt": "0", "completion": "0"},
                        }
                    ]
                },
            )
        ),
    )
    registry.set_injected_client(
        "nvidia",
        make_mock_client(
            lambda _r: json_response(
                200,
                {"data": [{"id": "nvidia/nemotron-3-ultra-550b-a55b", "owned_by": "nvidia"}]},
            )
        ),
    )

    await registry.refresh_all()
    chat_free_models = [
        m for m in registry.get_all_free_models() if m.capabilities.text_generation
    ]
    assert len(chat_free_models) == 1
    assert chat_free_models[0].provider_id == "nvidia"
    assert len(registry._states["nvidia"].verified_free_models) == 1
    assert len(registry._states["openrouter"].verified_free_models) == 0


@pytest.mark.asyncio
async def test_cost_guard_blocks_paid_model_and_enforces_quota(test_settings, db_session):
    registry = ModelRegistry(test_settings)
    paid = _model("openrouter", "openai/gpt-4o", FreeEligibilityStatus.PAID, False, 0.005, 0.015)
    unknown = _model("nvidia", "meta/llama-3.3-70b-instruct", FreeEligibilityStatus.UNKNOWN, False, None, None)
    registry._states["openrouter"].connection_status = "connected"
    registry._states["openrouter"].discovered_models = [paid]
    registry._states["openrouter"].verified_free_models = []
    registry._states["nvidia"].connection_status = "connected"
    registry._states["nvidia"].discovered_models = [unknown]
    registry._states["nvidia"].verified_free_models = []
    registry._last_refreshed_at = datetime.now(timezone.utc)
    registry._last_refresh_monotonic = 10**12

    router = ProviderRouter(registry, test_settings)

    with pytest.raises(AppError) as paid_err:
        await router.resolve_and_guard(
            ChatCompletionRequest(provider_id="openrouter", model_id="openai/gpt-4o", prompt="hi"),
            db_session,
        )
    assert paid_err.value.code == "paid_model_blocked"

    with pytest.raises(AppError) as unk_err:
        await router.resolve_and_guard(
            ChatCompletionRequest(
                provider_id="nvidia", model_id="meta/llama-3.3-70b-instruct", prompt="hi"
            ),
            db_session,
        )
    assert unk_err.value.code == "paid_model_blocked"

    # Exhaust daily quota
    tight_settings = Settings(
        **{**test_settings.model_dump(), "daily_request_limit": 1}
    )
    tight_router = ProviderRouter(registry, tight_settings)
    db_session.add(UsageLedger(provider_id="groq", model_id="llama-3.3-70b-versatile", total_tokens=10))
    db_session.commit()

    with pytest.raises(AppError) as quota_err:
        await tight_router.resolve_and_guard(
            ChatCompletionRequest(provider_id="auto", model_id="auto", prompt="hi"),
            db_session,
        )
    assert quota_err.value.code == "daily_quota_exceeded"

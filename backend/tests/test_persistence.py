import json
from datetime import datetime, timezone

import httpx

from app.schemas.models import (
    AvailabilityStatus,
    FreeEligibilityStatus,
    ModelCapabilities,
    NormalizedModel,
)
from tests.conftest import json_response, make_firebase_id_token, make_mock_client


def test_chat_persists_messages_and_preserves_history_across_model_switch(api_client):
    registry = api_client.app.state.registry
    now = datetime.now(timezone.utc)

    groq_model = NormalizedModel(
        model_id="llama-3.3-70b-versatile",
        model_name="Llama 3.3 70B",
        provider_id="groq",
        provider_name="Groq",
        input_price=0.0,
        output_price=0.0,
        capabilities=ModelCapabilities(text_generation=True, streaming=True),
        free_tier_eligible=True,
        eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
        availability_status=AvailabilityStatus.AVAILABLE,
        last_verified_at=now,
    )
    gemini_model = NormalizedModel(
        model_id="gemini-3.8-flash",
        model_name="Gemini 3.8 Flash",
        provider_id="gemini",
        provider_name="Google Gemini",
        input_price=0.0,
        output_price=0.0,
        capabilities=ModelCapabilities(text_generation=True, streaming=True),
        free_tier_eligible=True,
        eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
        availability_status=AvailabilityStatus.AVAILABLE,
        last_verified_at=now,
    )

    registry._states["groq"].connection_status = "connected"
    registry._states["groq"].discovered_models = [groq_model]
    registry._states["groq"].verified_free_models = [groq_model]
    registry._states["gemini"].connection_status = "connected"
    registry._states["gemini"].discovered_models = [gemini_model]
    registry._states["gemini"].verified_free_models = [gemini_model]
    registry._last_refreshed_at = now
    registry._last_refresh_monotonic = 10**12

    registry.set_injected_client(
        "groq",
        make_mock_client(
            lambda _req: json_response(
                200,
                {
                    "choices": [{"message": {"content": "Reply from Groq"}}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
                },
            )
        ),
    )
    registry.set_injected_client(
        "gemini",
        make_mock_client(
            lambda _req: json_response(
                200,
                {
                    "candidates": [{"content": {"parts": [{"text": "Reply from Gemini"}]}}],
                    "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 3, "totalTokenCount": 12},
                },
            )
        ),
    )

    # Sign in via Firebase to unlock all models across providers
    login_res = api_client.post(
        "/api/auth/firebase",
        json={
            "id_token": make_firebase_id_token(
                sub="uid-persist-1",
                email="persistence@example.com",
                name="Persistence Tester",
                provider="google.com",
            )
        },
    )
    assert login_res.status_code == 200
    auth_headers = {"Authorization": f"Bearer {login_res.json()['token']}"}

    # Turn 1 using Groq
    r1 = api_client.post(
        "/api/chat/completions",
        headers=auth_headers,
        json={
            "provider_id": "groq",
            "model_id": "llama-3.3-70b-versatile",
            "prompt": "First question",
            "stream": False,
        },
    )
    assert r1.status_code == 200
    conv_id = r1.json()["conversation_id"]
    assert r1.json()["content"] == "Reply from Groq"

    # Turn 2 switching to Gemini in the SAME conversation
    r2 = api_client.post(
        "/api/chat/completions",
        headers=auth_headers,
        json={
            "conversation_id": conv_id,
            "provider_id": "gemini",
            "model_id": "gemini-3.8-flash",
            "prompt": "Second question",
            "stream": False,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["content"] == "Reply from Gemini"

    # Verify history and per-message model attribution remain intact
    detail = api_client.get(f"/api/conversations/{conv_id}").json()
    assert len(detail["messages"]) == 4
    assert detail["messages"][1]["provider_id"] == "groq"
    assert detail["messages"][1]["model_id"] == "llama-3.3-70b-versatile"
    assert detail["messages"][3]["provider_id"] == "gemini"
    assert detail["messages"][3]["model_id"] == "gemini-3.8-flash"

    # Verify search finds conversation by message content
    hits = api_client.get("/api/conversations/search?q=Second").json()
    assert len(hits) == 1
    assert hits[0]["conversation"]["id"] == conv_id

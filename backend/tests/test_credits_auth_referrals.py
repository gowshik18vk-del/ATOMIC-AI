from datetime import datetime, timezone

from app.providers.gemini import GeminiAdapter
from app.schemas.models import (
    AvailabilityStatus,
    FreeEligibilityStatus,
    ModelCapabilities,
    NormalizedModel,
)
from tests.conftest import json_response, make_firebase_id_token, make_mock_client


async def test_gemini_3_flash_preview_renamed_to_atomic_ai(test_settings):
    adapter = GeminiAdapter(
        test_settings,
        client=make_mock_client(
            lambda _r: json_response(
                200,
                {
                    "models": [
                        {
                            "name": "models/gemini-3-flash-preview",
                            "displayName": "Gemini 3 Flash Preview",
                            "supportedGenerationMethods": ["generateContent"],
                        }
                    ]
                },
            )
        ),
    )
    test_settings.gemini_verified_free_models = "gemini-3-flash-preview"
    models = await adapter.list_models()
    assert len(models) == 1
    assert models[0].model_name == "Atomic AI"


def test_credits_5000_default_referral_10000_2x_coding_and_owner_unlimited(api_client):
    registry = api_client.app.state.registry
    now = datetime.now(timezone.utc)

    atomic_model = NormalizedModel(
        model_id="gemini-3-flash-preview",
        model_name="Atomic AI",
        provider_id="gemini",
        provider_name="Google Gemini",
        input_price=0.0,
        output_price=0.0,
        capabilities=ModelCapabilities(text_generation=True, streaming=True),
        free_tier_eligible=True,
        eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
        availability_status=AvailabilityStatus.AVAILABLE,
        credit_cost=0,
        credit_multiplier=0.0,
        recommended_task="flagship",
        last_verified_at=now,
    )
    coding_model = NormalizedModel(
        model_id="mistralai/mistral-large-4-1t-a52b",
        model_name="Mistral Large 4 1T A52B",
        provider_id="nvidia",
        provider_name="NVIDIA NIM",
        input_price=0.0,
        output_price=0.0,
        capabilities=ModelCapabilities(text_generation=True, streaming=True),
        free_tier_eligible=True,
        eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
        availability_status=AvailabilityStatus.AVAILABLE,
        credit_cost=120,
        credit_multiplier=2.0,
        recommended_task="coding",
        last_verified_at=now,
    )

    registry._states["gemini"].connection_status = "connected"
    registry._states["gemini"].discovered_models = [atomic_model]
    registry._states["gemini"].verified_free_models = [atomic_model]
    registry._states["nvidia"].connection_status = "connected"
    registry._states["nvidia"].discovered_models = [coding_model]
    registry._states["nvidia"].verified_free_models = [coding_model]
    registry._last_refreshed_at = now
    registry._last_refresh_monotonic = 10**12

    registry.set_injected_client(
        "gemini",
        make_mock_client(
            lambda _r: json_response(
                200,
                {
                    "candidates": [{"content": {"parts": [{"text": "OK"}]}}],
                    "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2, "totalTokenCount": 5},
                },
            )
        ),
    )
    registry.set_injected_client(
        "nvidia",
        make_mock_client(
            lambda _r: json_response(
                200,
                {
                    "choices": [{"message": {"content": "def f(): pass"}}],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
                },
            )
        ),
    )

    # 1. Guest starts with 5,000 credits/day and can access all models without login
    me = api_client.get("/api/auth/me", headers={"X-Client-Id": "friend-1"}).json()
    assert me["daily_credit_limit"] == 5000
    assert me["credits_remaining_today"] == 5000

    guest_open_access = api_client.post(
        "/api/chat/completions",
        headers={"X-Client-Id": "friend-1"},
        json={
            "provider_id": "nvidia",
            "model_id": "mistralai/mistral-large-4-1t-a52b",
            "prompt": "Write python",
            "stream": False,
        },
    )
    assert guest_open_access.status_code == 200
    assert guest_open_access.json()["credits_charged"] == 120

    # Guest signs in via Firebase Authentication to unlock all models
    friend_id_token = make_firebase_id_token(
        sub="uid-friend-1",
        email="friend1@example.com",
        name="Friend One",
        provider="google.com",
    )
    friend_login = api_client.post(
        "/api/auth/firebase",
        headers={"X-Client-Id": "friend-1"},
        json={"id_token": friend_id_token},
    )
    assert friend_login.status_code == 200
    assert friend_login.json()["user"]["auth_provider"] == "google"
    friend_headers = {"Authorization": f"Bearer {friend_login.json()['token']}"}

    # 2. Coding model (2x = 120 cr) in Ultra Max (2x) charges 240 credits for signed-in user
    chat_res = api_client.post(
        "/api/chat/completions",
        headers=friend_headers,
        json={
            "provider_id": "nvidia",
            "model_id": "mistralai/mistral-large-4-1t-a52b",
            "prompt": "Write python",
            "reasoning_mode": "ultra_max",
            "stream": False,
        },
    )
    assert chat_res.status_code == 200
    assert chat_res.json()["credits_charged"] == 240

    # 3. Redeeming ATOMIC AI code upgrades signed-in user to 10,000 credits/day
    ref = api_client.post(
        "/api/auth/referral",
        headers=friend_headers,
        json={"code": "ATOMIC AI"},
    )
    assert ref.status_code == 200
    assert ref.json()["daily_credit_limit"] == 10000
    assert ref.json()["credits_remaining_today"] == 10000 - 240

    # 3b. Redeeming ATOMIC14 code grants Unlimited Usage
    unlim = api_client.post(
        "/api/auth/referral",
        headers=friend_headers,
        json={"code": "ATOMIC14"},
    )
    assert unlim.status_code == 200
    assert unlim.json()["is_unlimited"] is True

    # 4. Atomic AI is completely free (0 credits charged for guest even in Max mode)
    guest_atomic = api_client.post(
        "/api/chat/completions",
        headers={"X-Client-Id": "friend-1"},
        json={
            "provider_id": "gemini",
            "model_id": "gemini-3-flash-preview",
            "prompt": "Hello Atomic AI",
            "reasoning_mode": "max",
            "stream": False,
        },
    )
    assert guest_atomic.status_code == 200
    assert guest_atomic.json()["credits_charged"] == 0

    # 5. Owner sign-in grants Unlimited Usage (0 credits charged)
    owner_login = api_client.post(
        "/api/auth/owner",
        json={"token": "owner-secret-token-123"},
    )
    assert owner_login.status_code == 200
    owner_token = owner_login.json()["token"]
    assert owner_login.json()["user"]["is_unlimited"] is True

    owner_chat = api_client.post(
        "/api/chat/completions",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "provider_id": "gemini",
            "model_id": "gemini-3-flash-preview",
            "prompt": "Hi",
            "reasoning_mode": "max",
            "stream": False,
        },
    )
    assert owner_chat.status_code == 200
    assert owner_chat.json()["model_name"] == "Atomic AI"
    assert owner_chat.json()["credits_charged"] == 0


def test_firebase_login_and_atomic_ai_identity(api_client, db_session):
    # Legacy custom email login route is removed
    legacy_res = api_client.post("/api/auth/login", json={"email": "student@example.com"})
    assert legacy_res.status_code in (404, 405)

    # Firebase ID token login creates new account with 5000 credits
    id_token = make_firebase_id_token(
        sub="uid-student-1",
        email="student@example.com",
        name="Gowshik Fan",
        provider="password",
    )
    res = api_client.post(
        "/api/auth/firebase",
        json={"id_token": id_token},
    )
    assert res.status_code == 200
    data = res.json()
    assert "token" in data
    assert data["user"]["email"] == "student@example.com"
    assert data["user"]["name"] == "Gowshik Fan"
    assert data["user"]["auth_provider"] == "firebase"
    assert data["user"]["daily_credit_limit"] == 5000
    assert data["user"]["referral_code"].startswith("ATOMIC-")

    # Repeat Firebase login returns existing account
    res2 = api_client.post(
        "/api/auth/firebase",
        json={"id_token": id_token},
    )
    assert res2.status_code == 200
    assert res2.json()["user"]["user_id"] == data["user"]["user_id"]

    # Verify identity system prompt contains "I'm ATOMIC AI developed by GOWSHIK"
    from app.schemas.chat import ChatCompletionRequest
    from app.services.chat_service import _build_effective_system_instruction

    req = ChatCompletionRequest(
        prompt="what model are you",
        model_id="gemini-3-flash-preview",
        provider_id="gemini",
    )
    sys_instruction = _build_effective_system_instruction(db_session, req, None)
    assert sys_instruction is not None
    assert "I'm ATOMIC AI developed by GOWSHIK" in sys_instruction

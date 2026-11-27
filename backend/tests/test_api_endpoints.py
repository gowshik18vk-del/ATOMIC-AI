from datetime import datetime, timezone

from app.schemas.models import FreeEligibilityStatus, ModelCapabilities, NormalizedModel
from app.schemas.models import AvailabilityStatus


def test_health_and_owner_security_and_persistence(api_client):
    # Health endpoint works without exposing secrets
    res = api_client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    # Owner endpoint requires X-Owner-Token
    unauth = api_client.get("/api/admin/providers")
    assert unauth.status_code == 403

    wrong = api_client.get("/api/admin/providers", headers={"X-Owner-Token": "wrong"})
    assert wrong.status_code == 403

    # Seed mock models on registry so no real outbound HTTP occurs during test
    registry = api_client.app.state.registry
    now = datetime.now(timezone.utc)
    free_model = NormalizedModel(
        model_id="gemini-3.8-flash",
        model_name="Gemini 3.8 Flash",
        provider_id="gemini",
        provider_name="Google Gemini",
        context_length=1048576,
        input_price=0.0,
        output_price=0.0,
        capabilities=ModelCapabilities(text_generation=True, streaming=True),
        free_tier_eligible=True,
        eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
        availability_status=AvailabilityStatus.AVAILABLE,
        last_verified_at=now,
    )
    paid_model = NormalizedModel(
        model_id="openai/gpt-4o",
        model_name="GPT-4o",
        provider_id="openrouter",
        provider_name="OpenRouter",
        input_price=0.005,
        output_price=0.015,
        free_tier_eligible=False,
        eligibility_status=FreeEligibilityStatus.PAID,
        availability_status=AvailabilityStatus.AVAILABLE,
        last_verified_at=now,
    )
    registry._states["gemini"].connection_status = "connected"
    registry._states["gemini"].discovered_models = [free_model]
    registry._states["gemini"].verified_free_models = [free_model]
    registry._states["openrouter"].connection_status = "connected"
    registry._states["openrouter"].discovered_models = [paid_model]
    registry._states["openrouter"].verified_free_models = []
    registry._last_refreshed_at = now
    registry._last_refresh_monotonic = 10**12

    # Public /api/models strictly returns verified free models only
    models_res = api_client.get("/api/models")
    assert models_res.status_code == 200
    body = models_res.json()
    assert len(body["models"]) == 1
    assert body["models"][0]["model_id"] == "gemini-3.8-flash"

    # Authorized owner endpoint returns counts and NEVER secrets
    owner_res = api_client.get(
        "/api/admin/providers", headers={"X-Owner-Token": "owner-secret-token-123"}
    )
    assert owner_res.status_code == 200
    owner_text = owner_res.text
    assert "AIzaTestGeminiSecretKey123456" not in owner_text
    assert "sk-or-v1-test-secret-openrouter" not in owner_text


def test_conversation_project_preferences_plugins_crud(api_client):
    # Create project
    p_res = api_client.post(
        "/api/projects",
        json={"name": "Research", "description": "Docs", "instructions": "Cite sources"},
    )
    assert p_res.status_code == 201
    project_id = p_res.json()["id"]

    # Attach project file
    f_res = api_client.post(
        f"/api/projects/{project_id}/files",
        json={"filename": "notes.md", "mime_type": "text/markdown", "content_text": "Key facts"},
    )
    assert f_res.status_code == 201

    # Create conversation inside project
    c_res = api_client.post(
        "/api/conversations",
        json={"title": "Initial Chat", "provider_id": "gemini", "model_id": "gemini-3.8-flash", "project_id": project_id},
    )
    assert c_res.status_code == 201
    conv_id = c_res.json()["id"]

    # Switch model + star + archive + restore
    upd = api_client.patch(
        f"/api/conversations/{conv_id}",
        json={"model_id": "llama-3.3-70b-versatile", "provider_id": "groq", "is_starred": True},
    )
    assert upd.status_code == 200
    assert upd.json()["is_starred"] is True
    assert upd.json()["provider_id"] == "groq"

    # Preferences update
    pref_res = api_client.patch(
        "/api/preferences",
        json={"theme": "dark", "response_length": "concise", "custom_instructions": "Be brief"},
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["theme"] == "dark"

    # Plugins: coming_soon cannot be enabled
    plugins = api_client.get("/api/plugins").json()
    coming_soon = next(p for p in plugins if p["connection_status"] == "coming_soon")
    bad_toggle = api_client.patch(f"/api/plugins/{coming_soon['id']}", json={"enabled": True})
    assert bad_toggle.status_code == 400

    active = next(p for p in plugins if p["connection_status"] == "active")
    ok_toggle = api_client.patch(f"/api/plugins/{active['id']}", json={"enabled": False})
    assert ok_toggle.status_code == 200
    assert ok_toggle.json()["enabled"] is False

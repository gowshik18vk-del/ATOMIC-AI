from datetime import datetime, timezone
import json
import time
from typing import AsyncIterator

import pytest

from app.providers.base import (
    NormalizedCompletionResult,
    NormalizedStreamChunk,
    ProviderAdapter,
    ProviderCompletionRequest,
)
from app.schemas.chat import UsageMetadata
from app.schemas.models import AvailabilityStatus, ModelCapabilities, NormalizedModel
from app.services.artifact_service import (
    detect_artifact_intent,
    detect_image_intent,
    detect_video_intent,
    parse_artifact_response,
)


class MockArtifactAdapter(ProviderAdapter):
    provider_id = "gemini"
    provider_name = "Google Gemini"

    def __init__(self, settings):
        super().__init__(settings)

    def is_configured(self) -> bool:
        return True

    async def validate_credentials(self):
        return None

    async def list_models(self):
        return []

    def check_free_eligibility(self, raw_model):
        return None

    async def list_raw_models(self):
        return []

    def normalize_model(self, raw):
        return None

    async def create_completion(self, req: ProviderCompletionRequest) -> NormalizedCompletionResult:
        if "Interactive Artifact Builder Mode" in (req.system_instruction or ""):
            payload = {
                "assistant_message": "Your interactive calculator is ready.",
                "title": "Modern Calculator",
                "description": "A sleek working calculator.",
                "project_type": "application",
                "entry_file": "index.html",
                "files": [
                    {
                        "path": "index.html",
                        "language": "html",
                        "content": "<!DOCTYPE html><html><head><title>Calculator</title></head><body><button>1</button></body></html>",
                    }
                ],
            }
            content = f"Your interactive calculator is ready.\n<atomic_artifact>\n{json.dumps(payload)}\n</atomic_artifact>"
        else:
            content = "HTML stands for HyperText Markup Language."
        return NormalizedCompletionResult(
            content=content,
            usage=UsageMetadata(prompt_tokens=10, completion_tokens=20, total_tokens=30),
        )

    async def stream_completion(self, req: ProviderCompletionRequest) -> AsyncIterator[NormalizedStreamChunk]:
        if "Interactive Artifact Builder Mode" in (req.system_instruction or ""):
            payload = {
                "assistant_message": "Your Snake game is ready. Play it below!",
                "title": "Neon Snake",
                "description": "Classic playable Snake game.",
                "project_type": "game",
                "entry_file": "index.html",
                "files": [
                    {
                        "path": "index.html",
                        "language": "html",
                        "content": "<!DOCTYPE html><html><head><title>Neon Snake</title></head><body><canvas id='game'></canvas><script>console.log('ready');</script></body></html>",
                    }
                ],
            }
            chunks = [
                "Your Snake game is ready.",
                "\n<atomic_artifact>\n",
                json.dumps(payload),
                "\n</atomic_artifact>",
            ]
            for c in chunks:
                yield NormalizedStreamChunk(delta_text=c)
            yield NormalizedStreamChunk(
                done=True,
                usage=UsageMetadata(prompt_tokens=15, completion_tokens=50, total_tokens=65),
            )
        else:
            yield NormalizedStreamChunk(delta_text="HTML is the standard markup language for web pages.")
            yield NormalizedStreamChunk(
                done=True,
                usage=UsageMetadata(prompt_tokens=5, completion_tokens=10, total_tokens=15),
            )


def _seed_mock_model(app) -> None:
    model = NormalizedModel(
        model_id="gemini-3-flash-preview",
        model_name="Atomic AI",
        provider_id="gemini",
        provider_name="Google Gemini",
        description="Flagship free model",
        context_length=128000,
        input_price=0.0,
        output_price=0.0,
        capabilities=ModelCapabilities(
            text_generation=True,
            image_input=False,
            tool_calling=False,
            structured_json=True,
            streaming=True,
            reasoning=False,
        ),
        streaming_supported=True,
        free_tier_eligible=True,
        eligibility_status="VERIFIED_FREE",
        eligibility_reason="Free tier",
        availability_status=AvailabilityStatus.AVAILABLE,
        supported_parameters=["temperature", "max_tokens"],
        credit_cost=0,
        last_verified_at=datetime.now(timezone.utc),
    )
    registry = app.state.registry
    registry.adapters["gemini"] = MockArtifactAdapter(app.state.settings)
    state = registry._states["gemini"]
    state.credential_configured = True
    state.connection_status = "connected"
    state.discovered_models = [model]
    state.verified_free_models = [model]
    registry._last_refreshed_at = datetime.now(timezone.utc)
    registry._last_refresh_monotonic = time.monotonic()


def test_intent_detection_distinguishes_chat_vs_artifacts():
    assert detect_artifact_intent("Explain artificial intelligence.") is None
    assert detect_artifact_intent("What is HTML?") is None
    assert detect_artifact_intent("Write a Python program to sort a list.") is None
    assert detect_artifact_intent("Show me the source code for a button.") is None

    website = detect_artifact_intent("Create a modern portfolio website.")
    assert website is not None and website.project_type == "website"

    calc = detect_artifact_intent("Build a calculator.")
    assert calc is not None and calc.project_type == "application"

    game = detect_artifact_intent("Create a snake game.")
    assert game is not None and game.project_type == "game"

    followup = detect_artifact_intent(
        "Change the background color to dark blue",
        has_existing_artifact=True,
        existing_project_type="website",
    )
    assert followup is not None and followup.is_modification is True


def test_parse_artifact_response_handles_structured_and_html_fallback():
    raw_html = "Sure! Here is your page:\n```html\n<!DOCTYPE html><html><head><title>My Landing</title></head><body><h1>Hi</h1></body></html>\n```"
    msg, artifact = parse_artifact_response(raw_html, default_project_type="website", fallback_title="Landing")
    assert "```" not in msg
    assert "<html" not in msg.lower()
    assert artifact is not None
    assert artifact["title"] == "My Landing"
    assert artifact["files"][0]["path"] == "index.html"
    assert "<h1>Hi</h1>" in artifact["files"][0]["content"]


def test_artifact_streaming_and_persistence(api_client):
    _seed_mock_model(api_client.app)

    # 1. Stream a game request
    res = api_client.post(
        "/api/chat/completions",
        json={
            "provider_id": "gemini",
            "model_id": "gemini-3-flash-preview",
            "prompt": "Create a snake game.",
            "stream": True,
        },
        headers={"X-Client-Id": "test-artifact-user"},
    )
    assert res.status_code == 200
    body = res.text
    assert "event: artifact_start" in body
    assert "event: artifact_stage" in body
    assert "event: artifact_ready" in body
    assert "Neon Snake" in body

    # Extract conversation_id from done event
    conv_id = None
    for line in body.splitlines():
        if line.startswith("data:") and '"message_id"' in line:
            conv_id = json.loads(line[5:].strip())["conversation_id"]
    assert conv_id is not None

    # 2. Verify conversation detail restores artifact on refresh
    conv_res = api_client.get(f"/api/conversations/{conv_id}")
    assert conv_res.status_code == 200
    conv_data = conv_res.json()
    assistant_msgs = [m for m in conv_data["messages"] if m["role"] == "assistant"]
    assert len(assistant_msgs) == 1
    assert "```" not in assistant_msgs[0]["content"]
    assert assistant_msgs[0]["artifact"] is not None
    assert assistant_msgs[0]["artifact"]["title"] == "Neon Snake"
    assert assistant_msgs[0]["artifact"]["project_type"] == "game"
    assert assistant_msgs[0]["artifact"]["revision"] == 1

    # 3. Normal chat question should NOT produce an artifact
    normal_res = api_client.post(
        "/api/chat/completions",
        json={
            "provider_id": "gemini",
            "model_id": "gemini-3-flash-preview",
            "prompt": "What is HTML?",
            "stream": True,
        },
        headers={"X-Client-Id": "test-artifact-user"},
    )
    assert normal_res.status_code == 200
    assert "event: artifact_start" not in normal_res.text
    assert "event: artifact_ready" not in normal_res.text


def test_video_and_image_intent_detection():
    # Video intent tests
    v1 = detect_video_intent("generate a video of an eagle flying across mountains")
    assert v1 is not None
    assert "eagle flying" in v1.prompt

    v2 = detect_video_intent("[video] futuristic cyberpunk city at sunset")
    assert v2 is not None
    assert v2.prompt == "futuristic cyberpunk city at sunset"

    v3 = detect_video_intent("create a short cinematic clip of ocean waves")
    assert v3 is not None

    # Informational non-video requests
    assert detect_video_intent("explain what is video encoding") is None
    assert detect_video_intent("how do video games work") is None

    # Image intent tests
    img1 = detect_image_intent("generate a picture of a golden retriever puppy")
    assert img1 is not None
    assert img1.aspect_ratio == "1:1"

    img2 = detect_image_intent("[image] high resolution landscape wallpaper 16:9")
    assert img2 is not None
    assert img2.aspect_ratio == "16:9"


@pytest.mark.asyncio
async def test_replicate_video_generation(monkeypatch):
    from app.core.config import Settings
    from app.providers.replicate import ReplicateAdapter

    settings = Settings(
        replicate_api_key="test-key",
        replicate_video_model="minimax/video-01",
    )
    adapter = ReplicateAdapter(settings)

    async def mock_run_prediction(model_slug, model_input):
        assert model_slug == "minimax/video-01"
        assert model_input["prompt"] == "cyberpunk neon street"
        return {
            "status": "succeeded",
            "output": ["https://replicate.delivery/pbxt/test-video.mp4"],
        }

    monkeypatch.setattr(adapter, "_run_prediction", mock_run_prediction)
    result = await adapter.generate_video("cyberpunk neon street")
    assert result.video_src == "https://replicate.delivery/pbxt/test-video.mp4"
    assert result.model_id == "minimax/video-01"
    assert result.prompt == "cyberpunk neon street"


def test_parse_artifact_handles_separate_html_css_js_and_unclosed_tags():
    # Separate fences
    multi_fence = (
        "Here is your website.\n"
        "```html\n<div id='app'><h1>Hello Site</h1></div>\n```\n"
        "```css\nbody { background: #111; color: #fff; }\n```\n"
        "```javascript\nconsole.log('ready');\n```"
    )
    msg, parsed = parse_artifact_response(multi_fence, default_project_type="website", fallback_title="Basic Website")
    assert parsed is not None
    assert len(parsed["files"]) == 3
    assert parsed["files"][0]["path"] == "index.html"
    assert parsed["files"][1]["path"] == "styles.css"
    assert parsed["files"][2]["path"] == "script.js"

    # Unclosed <atomic_artifact> or truncated HTML
    truncated = (
        "Building your game!\n"
        "<atomic_artifact>\n"
        '{"title":"Platformer","project_type":"game","entry_file":"index.html","files":[{"path":"index.html","language":"html","content":"<!DOCTYPE html><html><body><canvas id=\\"g\\"></canvas></body></html>"}]}'
    )
    msg2, parsed2 = parse_artifact_response(truncated, default_project_type="game", fallback_title="Game")
    assert parsed2 is not None
    assert parsed2["project_type"] == "game"
    assert parsed2["title"] == "Platformer"


def test_artifact_lifecycle_stages_persistence_and_failure_retry(api_client):
    import json
    from datetime import datetime, timezone
    import httpx
    from tests.conftest import make_mock_client
    from app.schemas.models import (
        AvailabilityStatus,
        FreeEligibilityStatus,
        ModelCapabilities,
        NormalizedModel,
    )

    registry = api_client.app.state.registry
    now = datetime.now(timezone.utc)
    mock_model = NormalizedModel(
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
        last_verified_at=now,
    )
    registry._states["gemini"].connection_status = "connected"
    registry._states["gemini"].discovered_models = [mock_model]
    registry._states["gemini"].verified_free_models = [mock_model]
    registry._last_refreshed_at = now
    registry._last_refresh_monotonic = 10**12

    # 1. Website generation emits planning/designing/generating/testing + artifact_ready + persists
    website_sse = (
        'data: {"candidates":[{"content":{"parts":[{"text":"Here is your website.\\n<atomic_artifact>{\\"assistant_message\\":\\"Website ready!\\",\\"title\\":\\"Basic Website\\",\\"project_type\\":\\"website\\",\\"entry_file\\":\\"index.html\\",\\"files\\":[{\\"path\\":\\"index.html\\",\\"language\\":\\"html\\",\\"content\\":\\"<!DOCTYPE html><html><head><title>Basic Website</title></head><body><h1>Welcome</h1></body></html>\\"}]}</atomic_artifact>"}]}}]}\n\n'
    )
    registry.set_injected_client(
        "gemini",
        make_mock_client(
            lambda _r: httpx.Response(
                200,
                content=website_sse.encode("utf-8"),
                headers={"content-type": "text/event-stream"},
            )
        ),
    )

    res = api_client.post(
        "/api/chat/completions",
        json={
            "provider_id": "gemini",
            "model_id": "gemini-3-flash-preview",
            "prompt": "Create a basic website",
            "stream": True,
        },
        headers={"X-Client-Id": "lifecycle-user"},
    )
    assert res.status_code == 200
    assert "event: artifact_start" in res.text
    assert '"status": "planning"' in res.text
    assert "event: artifact_stage" in res.text
    assert "event: artifact_ready" in res.text
    assert '"project_type": "website"' in res.text

    conv_id = None
    for line in res.text.splitlines():
        if line.startswith("data:") and '"conversation_id"' in line:
            conv_id = json.loads(line[5:].strip())["conversation_id"]
            break
    assert conv_id is not None

    # 2. Follow-up message in same conversation preserves original website artifact
    followup_sse = 'data: {"candidates":[{"content":{"parts":[{"text":"Sure, glad you like it!"}]}}]}\n\n'
    registry.set_injected_client(
        "gemini",
        make_mock_client(
            lambda _r: httpx.Response(
                200,
                content=followup_sse.encode("utf-8"),
                headers={"content-type": "text/event-stream"},
            )
        ),
    )
    follow_res = api_client.post(
        "/api/chat/completions",
        json={
            "conversation_id": conv_id,
            "provider_id": "gemini",
            "model_id": "gemini-3-flash-preview",
            "prompt": "Explain what colors you used",
            "stream": True,
        },
        headers={"X-Client-Id": "lifecycle-user"},
    )
    assert follow_res.status_code == 200

    # Refresh conversation -> original website artifact is still attached to its message
    conv_detail = api_client.get(f"/api/conversations/{conv_id}").json()
    artifacts_in_conv = [m["artifact"] for m in conv_detail["messages"] if m.get("artifact")]
    assert len(artifacts_in_conv) == 1
    assert artifacts_in_conv[0]["title"] == "Basic Website"
    assert artifacts_in_conv[0]["project_type"] == "website"

    # 3. Invalid/non-HTML response on build request emits retryable error event
    broken_sse = 'data: {"candidates":[{"content":{"parts":[{"text":"Sorry, I cannot build that right now."}]}}]}\n\n'
    registry.set_injected_client(
        "gemini",
        make_mock_client(
            lambda _r: httpx.Response(
                200,
                content=broken_sse.encode("utf-8"),
                headers={"content-type": "text/event-stream"},
            )
        ),
    )
    fail_res = api_client.post(
        "/api/chat/completions",
        json={
            "provider_id": "gemini",
            "model_id": "gemini-3-flash-preview",
            "prompt": "Create a 2D platformer game",
            "stream": True,
        },
        headers={"X-Client-Id": "lifecycle-user"},
    )
    assert fail_res.status_code == 200
    assert "event: error" in fail_res.text
    assert '"code": "artifact_generation_failed"' in fail_res.text
    assert '"retryable": true' in fail_res.text

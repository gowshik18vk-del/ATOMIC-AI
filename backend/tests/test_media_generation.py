import base64
import json

import httpx

from app.providers.media import AtomicMediaAdapter
from tests.conftest import make_mock_client


def test_atomic_media_models_have_free_pricing_and_credit_costs(test_settings):
    adapter = AtomicMediaAdapter(test_settings)
    import asyncio

    models = asyncio.run(adapter.list_models())
    by_id = {m.model_id: m for m in models}
    assert "atomic-image-flux" in by_id
    assert "atomic-image-sana" in by_id
    assert "atomic-video-ltx" in by_id

    img_m = by_id["atomic-image-sana"]
    assert img_m.free_tier_eligible is True
    assert img_m.input_price == 0.0
    assert img_m.output_price == 0.0
    assert img_m.credit_cost == 150
    assert img_m.capabilities.image_generation is True

    vid_m = by_id["atomic-video-ltx"]
    assert vid_m.free_tier_eligible is True
    assert vid_m.input_price == 0.0
    assert vid_m.output_price == 0.0
    assert vid_m.credit_cost == 300
    assert vid_m.capabilities.video_generation is True


def test_image_and_video_generation_deduct_credits_and_persist_attachments(api_client, db_session):
    from app.db.models import UserAccount

    fake_jpg = b"\xff\xd8\xff\xe0MOCKJPEG"
    fake_mp4 = b"\x00\x00\x00\x18ftypmp42MOCKMP4"

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "image.pollinations.ai" in url:
            return httpx.Response(200, content=fake_jpg, headers={"content-type": "image/jpeg"})
        if url.endswith("/gradio_api/call/text_to_video"):
            return httpx.Response(200, json={"event_id": "evt-123"})
        if url.endswith("/gradio_api/call/text_to_video/evt-123"):
            sse = (
                "event: complete\n"
                'data: [{"video": {"url": "https://lightricks-ltx-video-distilled.hf.space/gradio_api/file=/tmp/out.mp4"}}]\n\n'
            )
            return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})
        if "file=/tmp/out.mp4" in url:
            return httpx.Response(200, content=fake_mp4, headers={"content-type": "video/mp4"})
        return httpx.Response(404)

    registry = api_client.app.state.registry
    mock_adapter = AtomicMediaAdapter(api_client.app.state.settings, client=make_mock_client(mock_handler))
    registry.adapters["atomic-media"] = mock_adapter

    # Create signed-in standard user (5000 credits/day)
    headers = {"X-Client-Id": "media-test-user"}
    api_client.get("/api/auth/me", headers=headers)
    user = db_session.get(UserAccount, "media-test-user")
    user.auth_provider = "google"
    user.email = "mediauser@example.com"
    db_session.commit()

    # 1. Generate Image (150 credits)
    img_res = api_client.post(
        "/api/chat/completions",
        json={
            "provider_id": "atomic-media",
            "model_id": "atomic-image-sana",
            "prompt": "A glowing blue dragon",
            "stream": True,
        },
        headers=headers,
    )
    assert img_res.status_code == 200
    assert "credits_charged\": 150" in img_res.text

    # Extract conv_id
    conv_id = None
    for line in img_res.text.splitlines():
        if line.startswith("data:") and '"message_id"' in line:
            conv_id = json.loads(line[5:].strip())["conversation_id"]
    assert conv_id is not None

    conv_data = api_client.get(f"/api/conversations/{conv_id}", headers=headers).json()
    last_msg = conv_data["messages"][-1]
    assert last_msg["attachments"] is not None
    assert last_msg["attachments"][0]["mime_type"] == "image/jpeg"
    assert last_msg["attachments"][0]["data_url"].startswith("data:image/jpeg;base64,")
    assert base64.b64decode(last_msg["attachments"][0]["data_url"].split(",")[1]) == fake_jpg

    # 2. Generate Video (300 credits)
    vid_res = api_client.post(
        "/api/chat/completions",
        json={
            "provider_id": "atomic-media",
            "model_id": "atomic-video-ltx",
            "prompt": "Ocean waves crashing at sunset",
            "stream": True,
        },
        headers=headers,
    )
    assert vid_res.status_code == 200
    assert "credits_charged\": 300" in vid_res.text

    # Check total credits used = 450
    me = api_client.get("/api/auth/me", headers=headers).json()
    assert me["credits_used_today"] == 450
    assert me["credits_remaining_today"] == 5000 - 450


def test_image_and_video_intent_falls_back_to_atomic_media_without_replicate(api_client, db_session):
    from app.db.models import UserAccount

    fake_jpg = b"\xff\xd8\xff\xe0MOCKJPEG"
    fake_mp4 = b"\x00\x00\x00\x18ftypmp42MOCKMP4"

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "image.pollinations.ai" in url:
            return httpx.Response(200, content=fake_jpg, headers={"content-type": "image/jpeg"})
        if url.endswith("/gradio_api/call/text_to_video"):
            return httpx.Response(200, json={"event_id": "evt-fallback"})
        if url.endswith("/gradio_api/call/text_to_video/evt-fallback"):
            sse = (
                "event: complete\n"
                'data: [{"video": {"url": "https://lightricks-ltx-video-distilled.hf.space/gradio_api/file=/tmp/out.mp4"}}]\n\n'
            )
            return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})
        if "file=/tmp/out.mp4" in url:
            return httpx.Response(200, content=fake_mp4, headers={"content-type": "video/mp4"})
        return httpx.Response(404)

    registry = api_client.app.state.registry
    mock_adapter = AtomicMediaAdapter(api_client.app.state.settings, client=make_mock_client(mock_handler))
    registry.adapters["atomic-media"] = mock_adapter

    headers = {"X-Client-Id": "fallback-test-user"}
    api_client.get("/api/auth/me", headers=headers)
    user = db_session.get(UserAccount, "fallback-test-user")
    user.auth_provider = "google"
    user.email = "fallbackuser@example.com"
    db_session.commit()

    # User clicks [image] button or sends "[image] neon cyberpunk city"
    res = api_client.post(
        "/api/chat/completions",
        json={
            "prompt": "[image] neon cyberpunk city",
            "stream": True,
        },
        headers=headers,
    )
    assert res.status_code == 200
    assert "artifact_ready" in res.text
    assert "atomic-image-" in res.text

    # User sends "[video] drone flight over mountains"
    res_vid = api_client.post(
        "/api/chat/completions",
        json={
            "prompt": "[video] drone flight over mountains",
            "stream": True,
        },
        headers=headers,
    )
    assert res_vid.status_code == 200
    assert "artifact_ready" in res_vid.text
    assert "atomic-video-ltx" in res_vid.text

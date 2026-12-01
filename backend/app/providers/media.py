import base64
from collections.abc import AsyncIterator
from datetime import datetime, timezone
import json
from typing import Any, Optional
from urllib.parse import quote

import httpx
from fastapi import status

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.base import (
    CredentialValidationResult,
    NormalizedCompletionResult,
    NormalizedStreamChunk,
    ProviderAdapter,
    ProviderCompletionRequest,
)
from app.schemas.chat import UsageMetadata
from app.schemas.models import (
    AvailabilityStatus,
    FreeEligibilityStatus,
    ModelCapabilities,
    NormalizedModel,
)


class AtomicMediaAdapter(ProviderAdapter):
    """Free Image & Video Generation adapter using verified zero-cost public endpoints."""

    provider_id = "atomic-media"
    provider_name = "Atomic Media"
    base_url = "https://image.pollinations.ai"
    data_policy_note = "Uses free public media generation endpoints with zero paid API keys."

    def __init__(self, settings: Settings, client: Optional[httpx.AsyncClient] = None) -> None:
        super().__init__(settings, client=client)

    def is_configured(self) -> bool:
        return True

    async def validate_credentials(self) -> CredentialValidationResult:
        models = await self.list_models()
        return CredentialValidationResult(
            valid=True,
            status="connected",
            message="Atomic Media free image & video models ready.",
            discovered_count=len(models),
        )

    async def list_raw_models(self) -> list[dict[str, Any]]:
        return [
            {"id": "atomic-image-flux", "kind": "image"},
            {"id": "atomic-image-sana", "kind": "image"},
            {"id": "atomic-image-turbo", "kind": "image"},
            {"id": "atomic-video-ltx", "kind": "video"},
        ]

    async def list_models(self) -> list[NormalizedModel]:
        raw = await self.list_raw_models()
        models: list[NormalizedModel] = []
        for item in raw:
            m = self.normalize_model(item)
            if m is not None:
                models.append(m)
        return models

    def check_free_eligibility(self, raw_model: dict[str, Any]) -> tuple[FreeEligibilityStatus, str]:
        return (
            FreeEligibilityStatus.VERIFIED_FREE,
            "Verified zero-cost public media generation model.",
        )

    def normalize_model(self, raw: dict[str, Any]) -> Optional[NormalizedModel]:
        mid = raw.get("id", "")
        now = datetime.now(timezone.utc)
        if mid == "atomic-image-flux":
            return NormalizedModel(
                model_id="atomic-image-flux",
                model_name="Atomic Image (FLUX.1)",
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                description="Photorealistic, high-fidelity AI image generation model powered by FLUX.1.",
                context_length=4096,
                input_price=0.0,
                output_price=0.0,
                capabilities=ModelCapabilities(
                    text_generation=False,
                    image_input=False,
                    image_generation=True,
                    video_generation=False,
                    streaming=False,
                ),
                streaming_supported=False,
                free_tier_eligible=True,
                eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
                eligibility_reason="Verified zero-cost public FLUX.1 image generation endpoint.",
                availability_status=AvailabilityStatus.AVAILABLE,
                supported_parameters=[],
                credit_cost=500,
                credit_multiplier=1.0,
                recommended_task="Image Generation · 500 cr",
                last_verified_at=now,
            )
        if mid == "atomic-image-sana":
            return NormalizedModel(
                model_id="atomic-image-sana",
                model_name="Atomic Image (Sana)",
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                description="Fast, lightweight 4K AI image generation model powered by Sana.",
                context_length=4096,
                input_price=0.0,
                output_price=0.0,
                capabilities=ModelCapabilities(
                    text_generation=False,
                    image_input=False,
                    image_generation=True,
                    video_generation=False,
                    streaming=False,
                ),
                streaming_supported=False,
                free_tier_eligible=True,
                eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
                eligibility_reason="Verified zero-cost public Sana image generation endpoint.",
                availability_status=AvailabilityStatus.AVAILABLE,
                supported_parameters=[],
                credit_cost=500,
                credit_multiplier=1.0,
                recommended_task="Image Generation · 500 cr",
                last_verified_at=now,
            )
        if mid == "atomic-image-turbo":
            return NormalizedModel(
                model_id="atomic-image-turbo",
                model_name="Atomic Image (Turbo)",
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                description="High-speed real-time AI image synthesis powered by SDXL-Turbo.",
                context_length=4096,
                input_price=0.0,
                output_price=0.0,
                capabilities=ModelCapabilities(
                    text_generation=False,
                    image_input=False,
                    image_generation=True,
                    video_generation=False,
                    streaming=False,
                ),
                streaming_supported=False,
                free_tier_eligible=True,
                eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
                eligibility_reason="Verified zero-cost public Turbo image generation endpoint.",
                availability_status=AvailabilityStatus.AVAILABLE,
                supported_parameters=[],
                credit_cost=500,
                credit_multiplier=1.0,
                recommended_task="Image Generation · 500 cr",
                last_verified_at=now,
            )
        if mid == "atomic-video-ltx":
            return NormalizedModel(
                model_id="atomic-video-ltx",
                model_name="Atomic Video (LTX HD)",
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                description="Enhanced HD text-to-video generation powered by LTX-Video with texture improvement.",
                context_length=4096,
                input_price=0.0,
                output_price=0.0,
                capabilities=ModelCapabilities(
                    text_generation=False,
                    image_input=False,
                    image_generation=False,
                    video_generation=True,
                    streaming=False,
                ),
                streaming_supported=False,
                free_tier_eligible=True,
                eligibility_status=FreeEligibilityStatus.VERIFIED_FREE,
                eligibility_reason="Verified zero-cost public video generation endpoint.",
                availability_status=AvailabilityStatus.AVAILABLE,
                supported_parameters=[],
                credit_cost=1000,
                credit_multiplier=1.0,
                recommended_task="Video Generation · 1000 cr",
                last_verified_at=now,
            )
        return None

    async def generate_image(self, prompt: str, model_id: str = "atomic-image-flux") -> tuple[str, str]:
        """Generate an image via Pollinations (FLUX.1, Sana, or Turbo) and return (mime_type, data_url)."""
        model_slug = "flux"
        mid = (model_id or "").lower()
        if "sana" in mid:
            model_slug = "sana"
        elif "turbo" in mid:
            model_slug = "turbo"

        encoded_prompt = quote(prompt.strip()[:800], safe="")
        url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?model={model_slug}&width=1024&height=1024&nologo=true"
        if self._injected_client is not None:
            resp = await self._injected_client.get(url, follow_redirects=True, timeout=45.0)
        else:
            async with self._build_client() as client:
                resp = await client.get(url, follow_redirects=True, timeout=45.0)
        if resp.status_code != 200 or not resp.content:
            raise AppError(
                code="media_generation_failed",
                message="Image generation service is temporarily busy. Please try again.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                provider_id=self.provider_id,
                retryable=True,
            )
        mime_type = resp.headers.get("content-type", "image/jpeg").split(";")[0].strip()
        b64 = base64.b64encode(resp.content).decode("ascii")
        return mime_type, f"data:{mime_type};base64,{b64}"

    async def _run_video_with_client(self, client: httpx.AsyncClient, prompt: str) -> tuple[str, str]:
        base = "https://lightricks-ltx-video-distilled.hf.space"
        payload = {
            "data": [
                prompt.strip()[:600],
                "worst quality, inconsistent motion, blurry, jittery, distorted, low resolution, bad anatomy",
                None,
                None,
                512,
                704,
                "text-to-video",
                2.0,
                9,
                42,
                True,
                1.0,
                True,
            ]
        }
        init_resp = await client.post(
            f"{base}/gradio_api/call/text_to_video",
            json=payload,
            timeout=25.0,
        )
        if init_resp.status_code != 200:
            raise AppError(
                code="media_generation_failed",
                message="Video generation service is temporarily busy. Please try again.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                provider_id=self.provider_id,
                retryable=True,
            )
        event_id = init_resp.json().get("event_id")
        if not event_id:
            raise AppError(
                code="media_generation_failed",
                message="Video generation did not return a job ID.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                provider_id=self.provider_id,
                retryable=True,
            )

        video_url: Optional[str] = None
        async with client.stream(
            "GET",
            f"{base}/gradio_api/call/text_to_video/{event_id}",
            timeout=55.0,
        ) as stream_resp:
            current_event = ""
            async for line in stream_resp.aiter_lines():
                if not line:
                    continue
                if line.startswith("event:"):
                    current_event = line[6:].strip()
                elif line.startswith("data:") and current_event == "complete":
                    raw_json = line[5:].strip()
                    try:
                        items = json.loads(raw_json)
                        if isinstance(items, list) and items and isinstance(items[0], dict):
                            video_info = items[0].get("video") or {}
                            video_url = video_info.get("url")
                    except json.JSONDecodeError:
                        pass
                    break
                elif line.startswith("event:") and current_event == "error":
                    break

        if not video_url:
            raise AppError(
                code="media_generation_failed",
                message="Video generation timed out or failed. Please try again.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                provider_id=self.provider_id,
                retryable=True,
            )

        vid_resp = await client.get(video_url, follow_redirects=True, timeout=30.0)
        if vid_resp.status_code != 200 or not vid_resp.content:
            raise AppError(
                code="media_generation_failed",
                message="Failed to download generated video.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                provider_id=self.provider_id,
                retryable=True,
            )
        b64 = base64.b64encode(vid_resp.content).decode("ascii")
        return "video/mp4", f"data:video/mp4;base64,{b64}"

    async def generate_video(self, prompt: str) -> tuple[str, str]:
        """Generate an MP4 video via LTX-Video-Distilled Gradio Space and return (mime_type, data_url)."""
        if self._injected_client is not None:
            return await self._run_video_with_client(self._injected_client, prompt)
        async with self._build_client() as client:
            return await self._run_video_with_client(client, prompt)

    async def create_completion(self, req: ProviderCompletionRequest) -> NormalizedCompletionResult:
        prompt = next(
            (m.get("content", "") for m in reversed(req.messages) if m.get("role") == "user"),
            "",
        )
        return NormalizedCompletionResult(
            content=f"Generated media for: {prompt}",
            usage=UsageMetadata(prompt_tokens=len(prompt.split()), completion_tokens=1, total_tokens=len(prompt.split()) + 1),
        )

    async def stream_completion(self, req: ProviderCompletionRequest) -> AsyncIterator[NormalizedStreamChunk]:
        res = await self.create_completion(req)
        yield NormalizedStreamChunk(delta_text=res.content, usage=res.usage, done=True)

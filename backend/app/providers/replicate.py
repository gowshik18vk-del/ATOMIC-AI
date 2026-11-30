import asyncio
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.base import (
    CredentialValidationResult,
    NormalizedCompletionResult,
    NormalizedStreamChunk,
    ProviderAdapter,
    ProviderCompletionRequest,
)
from app.providers.eligibility import clean_model_name
from app.schemas.chat import UsageMetadata
from app.schemas.models import (
    AvailabilityStatus,
    FreeEligibilityStatus,
    ModelCapabilities,
    NormalizedModel,
)

CURATED_REPLICATE_TEXT_MODELS = (
    "meta/meta-llama-3-8b-instruct",
    "meta/meta-llama-3.1-405b-instruct",
    "openai/gpt-oss-120b",
    "deepseek-ai/deepseek-r1",
)


@dataclass
class ReplicateImageResult:
    image_src: str
    model_id: str
    aspect_ratio: str
    dimensions: str
    prompt: str


@dataclass
class ReplicateVideoResult:
    video_src: str
    model_id: str
    prompt: str


class ReplicateAdapter(ProviderAdapter):
    provider_id = "replicate"
    provider_name = "Replicate"
    base_url = "https://api.replicate.com/v1"
    data_policy_note = (
        "Replicate runs usage-based predictions for text, image, and media models via official "
        "/v1/models/*/predictions endpoints. Text models remain excluded from free chat unless "
        "REPLICATE_FREE_TIER_VERIFIED=true."
    )

    def _headers(self, wait_seconds: Optional[int] = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.get_api_key()}",
            "Content-Type": "application/json",
        }
        if wait_seconds is not None:
            headers["Prefer"] = f"wait={wait_seconds}"
        return headers

    def check_free_eligibility(self, raw_model: dict[str, Any]) -> tuple[FreeEligibilityStatus, str]:
        if not self.settings.replicate_free_tier_verified:
            return (
                FreeEligibilityStatus.UNKNOWN,
                "Replicate uses usage-based billing; models are excluded from free text chat by default.",
            )
        model_id = str(raw_model.get("id") or "").strip()
        allowlist = Settings.parse_csv_set(self.settings.replicate_verified_free_models)
        if allowlist and model_id not in allowlist:
            return (
                FreeEligibilityStatus.UNKNOWN,
                "Model is not in owner-verified Replicate allowlist.",
            )
        return (
            FreeEligibilityStatus.VERIFIED_FREE,
            "Verified under owner-configured Replicate entitlement.",
        )

    async def validate_credentials(self) -> CredentialValidationResult:
        if not self.is_configured():
            return CredentialValidationResult(
                valid=False,
                status="unconfigured",
                message="API key is not configured.",
            )
        url = f"{self.base_url}/account"
        client = self._injected_client
        owns_client = client is None
        if client is None:
            client = self._build_client()
        try:
            resp = await client.get(url, headers=self._headers())
            if resp.status_code >= 400:
                if resp.status_code == 401:
                    return CredentialValidationResult(
                        valid=False,
                        status="invalid_key",
                        message="Replicate API key is invalid or has expired (401 Unauthorized). Check replicate.com for an active token.",
                    )
                err = self.normalize_error(resp.status_code, resp.text)
                return CredentialValidationResult(valid=False, status="error", message=err.message)
            body = resp.json()
            username = body.get("username") or "Replicate user"
            return CredentialValidationResult(
                valid=True,
                status="connected",
                message=f"Replicate credentials verified ({username}).",
                discovered_count=len(CURATED_REPLICATE_TEXT_MODELS),
            )
        except AppError as exc:
            return CredentialValidationResult(valid=False, status="error", message=exc.message)
        except Exception as exc:
            err = self.normalize_error(exc=exc)
            return CredentialValidationResult(valid=False, status="error", message=err.message)
        finally:
            if owns_client:
                await client.aclose()

    async def list_models(self) -> list[NormalizedModel]:
        if not self.is_configured():
            return []
        now = datetime.now(timezone.utc)
        client = self._injected_client
        owns_client = client is None
        if client is None:
            client = self._build_client()
        normalized: list[NormalizedModel] = []
        try:
            acct = await client.get(f"{self.base_url}/account", headers=self._headers())
            if acct.status_code >= 400:
                raise self.normalize_error(acct.status_code, acct.text)

            for slug in CURATED_REPLICATE_TEXT_MODELS:
                raw_model = {"id": slug}
                eligibility, reason = self.check_free_eligibility(raw_model)
                is_free = eligibility == FreeEligibilityStatus.VERIFIED_FREE
                normalized.append(
                    NormalizedModel(
                        model_id=slug,
                        model_name=clean_model_name(slug, slug),
                        provider_id=self.provider_id,
                        provider_name=self.provider_name,
                        description="Hosted on Replicate",
                        context_length=128_000,
                        input_price=0.0 if is_free else None,
                        output_price=0.0 if is_free else None,
                        currency="USD",
                        capabilities=ModelCapabilities(
                            text_generation=True,
                            image_input=False,
                            tool_calling=False,
                            structured_json=False,
                            streaming=False,
                            reasoning=("deepseek-r1" in slug),
                        ),
                        streaming_supported=False,
                        free_tier_eligible=is_free,
                        eligibility_status=eligibility,
                        eligibility_reason=reason,
                        availability_status=AvailabilityStatus.AVAILABLE,
                        supported_parameters=["max_tokens", "temperature"],
                        last_verified_at=now,
                    )
                )
            return normalized
        except AppError:
            raise
        except Exception as exc:
            raise self.normalize_error(exc=exc) from exc
        finally:
            if owns_client:
                await client.aclose()

    def _build_text_prompt(self, req: ProviderCompletionRequest) -> str:
        lines: list[str] = []
        for msg in req.messages:
            role = msg.get("role", "user").upper()
            content = str(msg.get("content") or "").strip()
            if content:
                lines.append(f"{role}: {content}")
        lines.append("ASSISTANT:")
        return "\n\n".join(lines)

    async def _run_prediction(
        self,
        model_slug: str,
        model_input: dict[str, Any],
    ) -> dict[str, Any]:
        if not self.is_configured():
            raise self.normalize_error(status_code=401, raw_body="Replicate key not configured.")
        if "/" not in model_slug:
            raise AppError(
                code="invalid_request",
                message=f"Invalid Replicate model slug '{model_slug}'.",
                status_code=400,
                provider_id=self.provider_id,
            )
        owner, name = model_slug.split("/", 1)
        url = f"{self.base_url}/models/{owner}/{name}/predictions"

        client = self._injected_client
        owns_client = client is None
        if client is None:
            client = self._build_client()
        try:
            resp = await client.post(
                url,
                headers=self._headers(wait_seconds=60),
                json={"input": model_input},
            )
            if resp.status_code >= 400:
                if resp.status_code == 401:
                    raise AppError(
                        code="provider_auth_error",
                        message="Your Replicate API key is invalid or has expired (401 Unauthorized). Please provide an active API token from replicate.com/account/api-tokens.",
                        status_code=401,
                        provider_id=self.provider_id,
                        retryable=False,
                    )
                raise self.normalize_error(resp.status_code, resp.text)
            prediction = resp.json()

            poll_url = (prediction.get("urls") or {}).get("get")
            attempts = 0
            while prediction.get("status") in ("starting", "processing") and poll_url and attempts < 30:
                await asyncio.sleep(1.0)
                poll_resp = await client.get(poll_url, headers=self._headers())
                if poll_resp.status_code >= 400:
                    raise self.normalize_error(poll_resp.status_code, poll_resp.text)
                prediction = poll_resp.json()
                attempts += 1

            status_val = prediction.get("status")
            if status_val in ("failed", "canceled"):
                err_msg = str(prediction.get("error") or f"Prediction {status_val}.")
                raise AppError(
                    code="provider_error",
                    message=f"Replicate generation failed: {err_msg}",
                    status_code=502,
                    provider_id=self.provider_id,
                    retryable=True,
                )
            if status_val != "succeeded":
                raise AppError(
                    code="provider_timeout",
                    message="Replicate timed out while generating output.",
                    status_code=504,
                    provider_id=self.provider_id,
                    retryable=True,
                )
            return prediction
        except AppError:
            raise
        except Exception as exc:
            raise self.normalize_error(exc=exc) from exc
        finally:
            if owns_client:
                await client.aclose()

    async def create_completion(
        self, req: ProviderCompletionRequest
    ) -> NormalizedCompletionResult:
        model_input: dict[str, Any] = {
            "prompt": self._build_text_prompt(req),
        }
        if req.system_instruction:
            model_input["system_prompt"] = req.system_instruction
        if req.max_tokens is not None:
            model_input["max_tokens"] = req.max_tokens
        if req.temperature is not None:
            model_input["temperature"] = req.temperature

        prediction = await self._run_prediction(req.model_id, model_input)
        output = prediction.get("output")
        if isinstance(output, list):
            content = "".join(str(part) for part in output)
        else:
            content = str(output or "")
        return NormalizedCompletionResult(
            content=content,
            usage=UsageMetadata(),
            finish_reason="stop",
        )

    async def stream_completion(
        self, req: ProviderCompletionRequest
    ) -> AsyncIterator[NormalizedStreamChunk]:
        result = await self.create_completion(req)
        if result.content:
            yield NormalizedStreamChunk(delta_text=result.content, finish_reason="stop", done=False)
        yield NormalizedStreamChunk(done=True)

    async def generate_image(
        self,
        prompt: str,
        aspect_ratio: str = "1:1",
        dimensions: str = "1024 × 1024",
        model_id: Optional[str] = None,
    ) -> ReplicateImageResult:
        target_model = (model_id or self.settings.replicate_image_model or "black-forest-labs/flux-schnell").strip()
        prediction = await self._run_prediction(
            target_model,
            {
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "output_format": "webp",
            },
        )
        output = prediction.get("output")
        image_url = ""
        if isinstance(output, list) and output:
            image_url = str(output[0])
        elif isinstance(output, str):
            image_url = output

        if not image_url:
            raise AppError(
                code="image_generation_empty",
                message="Replicate returned no image output.",
                status_code=502,
                provider_id=self.provider_id,
                retryable=True,
            )

        image_src = image_url
        if image_url.startswith(("http://", "https://")) and self._injected_client is None:
            try:
                async with self._build_client() as dl_client:
                    img_resp = await dl_client.get(image_url)
                    if img_resp.status_code == 200 and len(img_resp.content) <= 1_500_000:
                        mime = img_resp.headers.get("content-type", "image/webp").split(";")[0].strip()
                        if mime.startswith("image/"):
                            b64 = base64.b64encode(img_resp.content).decode("ascii")
                            image_src = f"data:{mime};base64,{b64}"
            except Exception:
                # Fall back to delivery URL if inline caching fails
                pass

        return ReplicateImageResult(
            image_src=image_src,
            model_id=target_model,
            aspect_ratio=aspect_ratio,
            dimensions=dimensions,
            prompt=prompt,
        )

    async def generate_video(
        self,
        prompt: str,
        model_id: Optional[str] = None,
    ) -> ReplicateVideoResult:
        target_model = (
            model_id
            or getattr(self.settings, "replicate_video_model", None)
            or "minimax/video-01"
        ).strip()
        prediction = await self._run_prediction(
            target_model,
            {
                "prompt": prompt,
            },
        )
        output = prediction.get("output")
        video_url = ""
        if isinstance(output, list) and output:
            video_url = str(output[0])
        elif isinstance(output, str):
            video_url = output

        if not video_url:
            raise AppError(
                code="video_generation_empty",
                message="Replicate returned no video output.",
                status_code=502,
                provider_id=self.provider_id,
                retryable=True,
            )

        return ReplicateVideoResult(
            video_src=video_url,
            model_id=target_model,
            prompt=prompt,
        )

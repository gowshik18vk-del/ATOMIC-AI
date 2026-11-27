from datetime import datetime, timezone
from typing import Any

from app.providers.base import OpenAICompatibleAdapter, parse_float_price
from app.providers.eligibility import clean_model_name
from app.schemas.models import (
    AvailabilityStatus,
    FreeEligibilityStatus,
    ModelCapabilities,
    NormalizedModel,
)


class OpenRouterAdapter(OpenAICompatibleAdapter):
    provider_id = "openrouter"
    provider_name = "OpenRouter"
    base_url = "https://openrouter.ai/api/v1"
    data_policy_note = (
        "OpenRouter routes requests to upstream model providers; free endpoints may be subject "
        "to upstream provider prompt logging depending on model privacy settings."
    )

    def _headers(self) -> dict[str, str]:
        headers = super()._headers()
        headers["HTTP-Referer"] = "https://atomic-ai.local"
        headers["X-Title"] = "ATOMIC AI"
        return headers

    def check_free_eligibility(self, raw_model: dict[str, Any]) -> tuple[FreeEligibilityStatus, str]:
        pricing = raw_model.get("pricing")
        if not isinstance(pricing, dict):
            return FreeEligibilityStatus.UNKNOWN, "Pricing metadata missing from OpenRouter."

        prompt_price = parse_float_price(pricing.get("prompt"))
        completion_price = parse_float_price(pricing.get("completion"))
        if prompt_price is None or completion_price is None:
            return FreeEligibilityStatus.UNKNOWN, "Prompt or completion pricing unverified."

        # Check optional ancillary charges (request, image, web_search, internal_reasoning)
        for key in ("request", "image", "web_search", "internal_reasoning"):
            if key in pricing and pricing[key] not in (None, "", "0", 0, 0.0):
                val = parse_float_price(pricing[key])
                if val is None:
                    return FreeEligibilityStatus.UNKNOWN, f"Unverified {key} pricing."
                if val > 0.0:
                    return FreeEligibilityStatus.PAID, f"Non-zero {key} fee ({val})."

        if prompt_price == 0.0 and completion_price == 0.0:
            return FreeEligibilityStatus.VERIFIED_FREE, "Verified $0.00 prompt & completion pricing."

        return (
            FreeEligibilityStatus.PAID,
            f"Paid pricing (prompt={prompt_price}, completion={completion_price}).",
        )

    async def list_models(self) -> list[NormalizedModel]:
        raw_models = await self._fetch_raw_models()
        now = datetime.now(timezone.utc)
        normalized: list[NormalizedModel] = []

        for raw in raw_models:
            model_id = str(raw.get("id") or "").strip()
            if not model_id:
                continue
            lowered = model_id.lower()
            if lowered in ("openrouter/free", "openrouter/auto"):
                continue
            if any(skip in lowered for skip in ("lyria", "tts", "whisper", "embed")):
                continue

            pricing = raw.get("pricing") if isinstance(raw.get("pricing"), dict) else {}
            input_price = parse_float_price(pricing.get("prompt"))
            output_price = parse_float_price(pricing.get("completion"))
            eligibility, reason = self.check_free_eligibility(raw)

            supported_params = [
                str(p) for p in (raw.get("supported_parameters") or []) if isinstance(p, str)
            ]
            arch = raw.get("architecture") if isinstance(raw.get("architecture"), dict) else {}
            input_modalities = arch.get("input_modalities") or []
            modality_str = str(arch.get("modality") or "")

            supports_image = "image" in input_modalities or "image" in modality_str
            supports_tools = "tools" in supported_params or "tool_choice" in supported_params
            supports_json = (
                "response_format" in supported_params or "structured_outputs" in supported_params
            )
            supports_reasoning = (
                "reasoning" in supported_params or "include_reasoning" in supported_params
            )

            ctx = raw.get("context_length")
            context_length = int(ctx) if isinstance(ctx, (int, float)) and ctx > 0 else None

            normalized.append(
                NormalizedModel(
                    model_id=model_id,
                    model_name=clean_model_name(str(raw.get("name") or model_id), model_id),
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    description=str(raw.get("description") or ""),
                    context_length=context_length,
                    input_price=input_price,
                    output_price=output_price,
                    currency="USD",
                    capabilities=ModelCapabilities(
                        text_generation=True,
                        image_input=supports_image,
                        tool_calling=supports_tools,
                        structured_json=supports_json,
                        streaming=True,
                        reasoning=supports_reasoning,
                    ),
                    streaming_supported=True,
                    free_tier_eligible=(eligibility == FreeEligibilityStatus.VERIFIED_FREE),
                    eligibility_status=eligibility,
                    eligibility_reason=reason,
                    availability_status=AvailabilityStatus.AVAILABLE,
                    supported_parameters=supported_params,
                    last_verified_at=now,
                )
            )
        return normalized

from datetime import datetime, timezone
from typing import Any

from app.core.config import Settings
from app.providers.base import OpenAICompatibleAdapter, ProviderCompletionRequest
from app.schemas.models import (
    AvailabilityStatus,
    FreeEligibilityStatus,
    ModelCapabilities,
    NormalizedModel,
)


class GroqAdapter(OpenAICompatibleAdapter):
    provider_id = "groq"
    provider_name = "Groq"
    base_url = "https://api.groq.com/openai/v1"
    data_policy_note = (
        "Groq Free Developer Tier enforces organization-level RPM/RPD/TPM/TPD limits per model."
    )

    def _build_chat_payload(self, req: ProviderCompletionRequest, stream: bool) -> dict[str, Any]:
        payload = super()._build_chat_payload(req, stream)
        # Groq normalizes temperature=0 to 1e-8 and rejects unsupported OpenAI fields
        if payload.get("temperature") == 0:
            payload["temperature"] = 1e-8
        return payload

    def check_free_eligibility(self, raw_model: dict[str, Any]) -> tuple[FreeEligibilityStatus, str]:
        if raw_model.get("active") is False:
            return FreeEligibilityStatus.UNKNOWN, "Model is inactive on Groq."
        if not self.settings.groq_free_tier_enabled:
            return (
                FreeEligibilityStatus.PAID,
                "Groq account configured for paid On-Demand tier.",
            )
        model_id = str(raw_model.get("id") or "").strip()
        allowlist = Settings.parse_csv_set(self.settings.groq_verified_free_models)
        if allowlist and model_id not in allowlist:
            return (
                FreeEligibilityStatus.UNKNOWN,
                "Model is not in verified Groq Developer Free Tier allowlist.",
            )
        return (
            FreeEligibilityStatus.VERIFIED_FREE,
            "Verified on Groq Free Developer Tier ($0, rate-limited).",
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
            if "whisper" in lowered or "tts" in lowered or "guard" in lowered:
                continue

            eligibility, reason = self.check_free_eligibility(raw)
            is_free = eligibility == FreeEligibilityStatus.VERIFIED_FREE
            ctx = raw.get("context_window")
            context_length = int(ctx) if isinstance(ctx, int) and ctx > 0 else None

            normalized.append(
                NormalizedModel(
                    model_id=model_id,
                    model_name=model_id,
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    description=f"Hosted on Groq LPU ({raw.get('owned_by', 'groq')})",
                    context_length=context_length,
                    input_price=0.0 if is_free else None,
                    output_price=0.0 if is_free else None,
                    currency="USD",
                    capabilities=ModelCapabilities(
                        text_generation=True,
                        image_input=("vision" in lowered),
                        tool_calling=True,
                        structured_json=True,
                        streaming=True,
                        reasoning=("qwen" in lowered or "gpt-oss" in lowered or "r1" in lowered),
                    ),
                    streaming_supported=True,
                    free_tier_eligible=is_free,
                    eligibility_status=eligibility,
                    eligibility_reason=reason,
                    availability_status=(
                        AvailabilityStatus.AVAILABLE
                        if raw.get("active", True)
                        else AvailabilityStatus.UNAVAILABLE
                    ),
                    supported_parameters=["temperature", "max_tokens", "response_format", "tools"],
                    last_verified_at=now,
                )
            )
        return normalized

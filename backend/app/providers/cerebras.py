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


class CerebrasAdapter(OpenAICompatibleAdapter):
    provider_id = "cerebras"
    provider_name = "Cerebras"
    base_url = "https://api.cerebras.ai/v1"
    data_policy_note = (
        "Cerebras promotional trial credits expire and do not count as permanent free access; "
        "models require explicit verified permanent free-tier entitlement."
    )

    def _build_chat_payload(self, req: ProviderCompletionRequest, stream: bool) -> dict[str, Any]:
        payload = super()._build_chat_payload(req, stream)
        # Cerebras prefers max_completion_tokens on shared inference endpoints
        if "max_tokens" in payload:
            payload["max_completion_tokens"] = payload.pop("max_tokens")
        return payload

    def check_free_eligibility(self, raw_model: dict[str, Any]) -> tuple[FreeEligibilityStatus, str]:
        model_id = str(raw_model.get("id") or "").strip()
        if not self.settings.cerebras_free_tier_verified:
            return (
                FreeEligibilityStatus.UNKNOWN,
                "Cerebras trial credits are not permanent zero-cost access; excluded until verified.",
            )
        allowlist = Settings.parse_csv_set(self.settings.cerebras_verified_free_models)
        if allowlist and model_id not in allowlist:
            return (
                FreeEligibilityStatus.UNKNOWN,
                "Model is not in owner-verified Cerebras free-tier allowlist.",
            )
        return (
            FreeEligibilityStatus.VERIFIED_FREE,
            "Verified under owner's Cerebras zero-cost tier.",
        )

    async def list_models(self) -> list[NormalizedModel]:
        raw_models = await self._fetch_raw_models()
        now = datetime.now(timezone.utc)
        normalized: list[NormalizedModel] = []

        for raw in raw_models:
            model_id = str(raw.get("id") or "").strip()
            if not model_id:
                continue
            eligibility, reason = self.check_free_eligibility(raw)
            is_free = eligibility == FreeEligibilityStatus.VERIFIED_FREE

            normalized.append(
                NormalizedModel(
                    model_id=model_id,
                    model_name=model_id,
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    description=f"Cerebras Wafer-Scale Inference ({raw.get('owned_by', 'cerebras')})",
                    context_length=raw.get("context_length"),
                    input_price=0.0 if is_free else None,
                    output_price=0.0 if is_free else None,
                    currency="USD",
                    capabilities=ModelCapabilities(
                        text_generation=True,
                        image_input=False,
                        tool_calling=True,
                        structured_json=True,
                        streaming=True,
                        reasoning=("qwen" in model_id.lower() or "gpt-oss" in model_id.lower()),
                    ),
                    streaming_supported=True,
                    free_tier_eligible=is_free,
                    eligibility_status=eligibility,
                    eligibility_reason=reason,
                    availability_status=AvailabilityStatus.AVAILABLE,
                    supported_parameters=["temperature", "max_completion_tokens", "response_format", "tools"],
                    last_verified_at=now,
                )
            )
        return normalized

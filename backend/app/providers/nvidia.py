from datetime import datetime, timezone
from typing import Any

from app.core.config import Settings
from app.providers.base import OpenAICompatibleAdapter
from app.providers.eligibility import clean_model_name
from app.schemas.models import (
    AvailabilityStatus,
    FreeEligibilityStatus,
    ModelCapabilities,
    NormalizedModel,
)


class NVIDIAAdapter(OpenAICompatibleAdapter):
    provider_id = "nvidia"
    provider_name = "NVIDIA NIM"
    base_url = "https://integrate.api.nvidia.com/v1"
    data_policy_note = (
        "NVIDIA NIM developer prototyping endpoints are non-commercial and rate-limited. "
        "Models default to UNKNOWN unless verified zero-cost under the owner's entitlement."
    )

    def check_free_eligibility(self, raw_model: dict[str, Any]) -> tuple[FreeEligibilityStatus, str]:
        model_id = str(raw_model.get("id") or "").strip()
        if not self.settings.nvidia_free_tier_verified:
            return (
                FreeEligibilityStatus.UNKNOWN,
                "NVIDIA NIM prototyping/trial entitlement not verified as permanent $0 inference.",
            )
        allowlist = Settings.parse_csv_set(self.settings.nvidia_verified_free_models)
        if allowlist and model_id not in allowlist:
            return (
                FreeEligibilityStatus.UNKNOWN,
                "Model is not in owner-verified zero-cost NVIDIA NIM allowlist.",
            )
        return (
            FreeEligibilityStatus.VERIFIED_FREE,
            "Verified under owner's free NVIDIA Developer Program entitlement.",
        )

    async def list_models(self) -> list[NormalizedModel]:
        raw_models = await self._fetch_raw_models()
        now = datetime.now(timezone.utc)
        normalized: list[NormalizedModel] = []

        for raw in raw_models:
            model_id = str(raw.get("id") or "").strip()
            if not model_id:
                continue
            # Filter out non-chat models (embeddings, rerankers, detectors, safety guards, translators)
            lowered = model_id.lower()
            if any(
                skip in lowered
                for skip in (
                    "embed",
                    "rerank",
                    "bge-",
                    "nvclip",
                    "parakeet",
                    "riva",
                    "detector",
                    "pii",
                    "gliner",
                    "guard",
                    "safety",
                    "content-safety",
                    "cosmos",
                    "ising-calibration",
                )
            ):
                continue

            eligibility, reason = self.check_free_eligibility(raw)
            is_free = eligibility == FreeEligibilityStatus.VERIFIED_FREE

            normalized.append(
                NormalizedModel(
                    model_id=model_id,
                    model_name=clean_model_name(model_id, model_id),
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    description="",
                    context_length=None,
                    input_price=0.0 if is_free else None,
                    output_price=0.0 if is_free else None,
                    currency="USD",
                    capabilities=ModelCapabilities(
                        text_generation=True,
                        image_input=("vl" in lowered or "vision" in lowered),
                        tool_calling=("instruct" in lowered or "llama-3" in lowered),
                        structured_json=False,
                        streaming=True,
                        reasoning=("deepseek-r1" in lowered or "nemotron" in lowered),
                    ),
                    streaming_supported=True,
                    free_tier_eligible=is_free,
                    eligibility_status=eligibility,
                    eligibility_reason=reason,
                    availability_status=AvailabilityStatus.AVAILABLE,
                    supported_parameters=["temperature", "max_tokens"],
                    last_verified_at=now,
                )
            )
        return normalized

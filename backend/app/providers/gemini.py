import json
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any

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


class GeminiAdapter(ProviderAdapter):
    provider_id = "gemini"
    provider_name = "Google Gemini"
    base_url = "https://generativelanguage.googleapis.com/v1beta"
    data_policy_note = (
        "Gemini Developer API Free Tier requests may be used by Google to improve products "
        "outside EEA/UK/Switzerland; linking a Cloud Billing account moves the project to paid tier."
    )

    def _headers(self) -> dict[str, str]:
        return {
            "x-goog-api-key": self.get_api_key(),
            "Content-Type": "application/json",
        }

    def check_free_eligibility(self, raw_model: dict[str, Any]) -> tuple[FreeEligibilityStatus, str]:
        if self.settings.gemini_billing_enabled:
            return (
                FreeEligibilityStatus.PAID,
                "Cloud billing is enabled on Gemini project (paid tier active).",
            )

        methods = raw_model.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            return (
                FreeEligibilityStatus.UNKNOWN,
                "Model does not support text chat generateContent.",
            )

        raw_name = str(raw_model.get("name") or "")
        model_id = raw_name.removeprefix("models/")
        allowlist = Settings.parse_csv_set(self.settings.gemini_verified_free_models)

        if model_id in allowlist:
            return (
                FreeEligibilityStatus.VERIFIED_FREE,
                "Verified on Gemini Developer API Free Tier allowlist ($0, rate-limited).",
            )

        paid_markers = ("argon", "-pro", "image", "tts", "omni", "deep-research", "antigravity")
        if any(marker in model_id.lower() for marker in paid_markers):
            return (
                FreeEligibilityStatus.PAID,
                "Model tier is restricted to paid Gemini API billing.",
            )

        return (
            FreeEligibilityStatus.UNKNOWN,
            "Model is not in verified Gemini Developer API free-tier allowlist.",
        )

    async def _fetch_raw_models(self) -> list[dict[str, Any]]:
        if not self.is_configured():
            return []
        url = f"{self.base_url}/models"
        client = self._injected_client
        owns_client = client is None
        if client is None:
            client = self._build_client()
        try:
            resp = await client.get(url, headers=self._headers())
            if resp.status_code >= 400:
                raise self.normalize_error(resp.status_code, resp.text)
            body = resp.json()
            models = body.get("models")
            return models if isinstance(models, list) else []
        except AppError:
            raise
        except Exception as exc:
            raise self.normalize_error(exc=exc) from exc
        finally:
            if owns_client:
                await client.aclose()

    async def validate_credentials(self) -> CredentialValidationResult:
        if not self.is_configured():
            return CredentialValidationResult(
                valid=False, status="unconfigured", message="API key is not configured."
            )
        try:
            raw_models = await self._fetch_raw_models()
            return CredentialValidationResult(
                valid=True,
                status="connected",
                message="Gemini Developer API credentials verified.",
                discovered_count=len(raw_models),
            )
        except AppError as exc:
            return CredentialValidationResult(valid=False, status="error", message=exc.message)

    async def list_models(self) -> list[NormalizedModel]:
        raw_models = await self._fetch_raw_models()
        now = datetime.now(timezone.utc)
        normalized: list[NormalizedModel] = []

        for raw in raw_models:
            methods = raw.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            model_id = str(raw.get("name") or "").removeprefix("models/").strip()
            if not model_id:
                continue
            lowered = model_id.lower()
            if any(
                skip in lowered
                for skip in (
                    "transcribe",
                    "-tts",
                    "robotics",
                    "lyria",
                    "computer-use",
                    "antigravity",
                    "deep-research",
                    "-image",
                    "nano-banana",
                )
            ):
                continue

            eligibility, reason = self.check_free_eligibility(raw)
            input_limit = raw.get("inputTokenLimit")
            context_length = int(input_limit) if isinstance(input_limit, int) and input_limit > 0 else None
            is_free = eligibility == FreeEligibilityStatus.VERIFIED_FREE
            is_gemini_family = model_id.startswith("gemini-")
            display_name = (
                "Atomic AI"
                if model_id == "gemini-3-flash-preview"
                else clean_model_name(str(raw.get("displayName") or model_id), model_id)
            )

            normalized.append(
                NormalizedModel(
                    model_id=model_id,
                    model_name=display_name,
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    description=str(raw.get("description") or ""),
                    context_length=context_length,
                    input_price=0.0 if is_free else None,
                    output_price=0.0 if is_free else None,
                    currency="USD",
                    capabilities=ModelCapabilities(
                        text_generation=True,
                        image_input=is_gemini_family,
                        tool_calling=is_gemini_family,
                        structured_json=is_gemini_family,
                        streaming=True,
                        reasoning=("thinking" in model_id or "gemini-3" in model_id or "gemini-4" in model_id),
                    ),
                    streaming_supported=True,
                    free_tier_eligible=is_free,
                    eligibility_status=eligibility,
                    eligibility_reason=reason,
                    availability_status=AvailabilityStatus.AVAILABLE,
                    supported_parameters=["temperature", "maxOutputTokens", "systemInstruction"],
                    last_verified_at=now,
                )
            )
        return normalized

    def _build_gemini_payload(self, req: ProviderCompletionRequest) -> dict[str, Any]:
        contents: list[dict[str, Any]] = []
        for msg in req.messages:
            role = msg.get("role", "user")
            if role == "system":
                continue
            gemini_role = "model" if role == "assistant" else "user"
            parts: list[dict[str, Any]] = []
            text = msg.get("content") or ""
            attachments = msg.get("attachments") or []
            for att in attachments:
                if att.get("content_text"):
                    text = f"{text}\n\n[Attachment: {att.get('name', 'file')}]\n{att['content_text']}"
            if text:
                parts.append({"text": text})
            for att in attachments:
                data_url = att.get("data_url") or ""
                if data_url.startswith("data:") and ";base64," in data_url:
                    header, b64 = data_url.split(";base64,", 1)
                    mime = header.removeprefix("data:")
                    parts.append({"inlineData": {"mimeType": mime, "data": b64}})
            if parts:
                contents.append({"role": gemini_role, "parts": parts})

        payload: dict[str, Any] = {"contents": contents}
        if req.system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": req.system_instruction}]}

        gen_cfg: dict[str, Any] = {}
        if req.temperature is not None:
            gen_cfg["temperature"] = req.temperature
        if req.max_tokens is not None:
            gen_cfg["maxOutputTokens"] = req.max_tokens
        if req.response_format_json:
            gen_cfg["responseMimeType"] = "application/json"
        if gen_cfg:
            payload["generationConfig"] = gen_cfg
        return payload

    async def create_completion(
        self, req: ProviderCompletionRequest
    ) -> NormalizedCompletionResult:
        if not self.is_configured():
            raise self.normalize_error(status_code=401, raw_body="Gemini key not configured.")
        url = f"{self.base_url}/models/{req.model_id}:generateContent"
        payload = self._build_gemini_payload(req)
        client = self._injected_client
        owns_client = client is None
        if client is None:
            client = self._build_client()
        try:
            resp = await client.post(url, headers=self._headers(), json=payload)
            if resp.status_code >= 400:
                raise self.normalize_error(resp.status_code, resp.text)
            body = resp.json()
            text_chunks: list[str] = []
            finish_reason = None
            for cand in body.get("candidates") or []:
                finish_reason = cand.get("finishReason") or finish_reason
                for part in (cand.get("content") or {}).get("parts") or []:
                    if "text" in part:
                        text_chunks.append(part["text"])
            usage_raw = body.get("usageMetadata") or {}
            usage = UsageMetadata(
                prompt_tokens=int(usage_raw.get("promptTokenCount") or 0),
                completion_tokens=int(usage_raw.get("candidatesTokenCount") or 0),
                total_tokens=int(usage_raw.get("totalTokenCount") or 0),
            )
            return NormalizedCompletionResult(
                content="".join(text_chunks), usage=usage, finish_reason=finish_reason
            )
        except AppError:
            raise
        except Exception as exc:
            raise self.normalize_error(exc=exc) from exc
        finally:
            if owns_client:
                await client.aclose()

    async def stream_completion(
        self, req: ProviderCompletionRequest
    ) -> AsyncIterator[NormalizedStreamChunk]:
        if not self.is_configured():
            raise self.normalize_error(status_code=401, raw_body="Gemini key not configured.")
        url = f"{self.base_url}/models/{req.model_id}:streamGenerateContent?alt=sse"
        payload = self._build_gemini_payload(req)
        client = self._injected_client
        owns_client = client is None
        if client is None:
            client = self._build_client()
        try:
            async with client.stream("POST", url, headers=self._headers(), json=payload) as resp:
                if resp.status_code >= 400:
                    raw_err = (await resp.aread()).decode("utf-8", errors="replace")
                    raise self.normalize_error(resp.status_code, raw_err)

                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    stripped = line.strip()
                    if not stripped.startswith("data:"):
                        continue
                    data_str = stripped[5:].strip()
                    if data_str == "[DONE]":
                        yield NormalizedStreamChunk(done=True)
                        return
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    if "error" in chunk:
                        raise self.normalize_error(
                            status_code=502, raw_body=json.dumps({"error": chunk["error"]})
                        )

                    text_parts: list[str] = []
                    finish_reason = None
                    for cand in chunk.get("candidates") or []:
                        finish_reason = cand.get("finishReason") or finish_reason
                        for part in (cand.get("content") or {}).get("parts") or []:
                            if "text" in part:
                                text_parts.append(part["text"])
                    usage = None
                    if chunk.get("usageMetadata"):
                        u = chunk["usageMetadata"]
                        usage = UsageMetadata(
                            prompt_tokens=int(u.get("promptTokenCount") or 0),
                            completion_tokens=int(u.get("candidatesTokenCount") or 0),
                            total_tokens=int(u.get("totalTokenCount") or 0),
                        )
                    delta_text = "".join(text_parts)
                    if delta_text or finish_reason or usage:
                        yield NormalizedStreamChunk(
                            delta_text=delta_text,
                            finish_reason=finish_reason,
                            usage=usage,
                        )
                yield NormalizedStreamChunk(done=True)
        except AppError:
            raise
        except Exception as exc:
            raise self.normalize_error(exc=exc) from exc
        finally:
            if owns_client:
                await client.aclose()

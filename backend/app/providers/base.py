import asyncio
import json
import logging
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx
from fastapi import status

from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import redact_secrets
from app.schemas.chat import UsageMetadata
from app.schemas.models import AvailabilityStatus, FreeEligibilityStatus, NormalizedModel

logger = logging.getLogger(__name__)


@dataclass
class ProviderCompletionRequest:
    model_id: str
    messages: list[dict[str, Any]]
    system_instruction: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    response_format_json: bool = False
    stream: bool = True


@dataclass
class NormalizedStreamChunk:
    delta_text: str = ""
    finish_reason: Optional[str] = None
    usage: Optional[UsageMetadata] = None
    done: bool = False


@dataclass
class NormalizedCompletionResult:
    content: str
    usage: UsageMetadata = field(default_factory=UsageMetadata)
    finish_reason: Optional[str] = None


@dataclass
class CredentialValidationResult:
    valid: bool
    status: str  # connected | disconnected | unconfigured | error
    message: str = ""
    discovered_count: int = 0


class ProviderAdapter(ABC):
    """Provider-independent inference and discovery interface."""

    provider_id: str
    provider_name: str
    base_url: str
    data_policy_note: str = ""

    def __init__(self, settings: Settings, client: Optional[httpx.AsyncClient] = None) -> None:
        self.settings = settings
        self._injected_client = client

    def get_api_key(self) -> str:
        return self.settings.get_provider_key(self.provider_id)

    def is_configured(self) -> bool:
        return bool(self.get_api_key())

    def _build_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(
                connect=10.0,
                read=self.settings.request_timeout_seconds,
                write=15.0,
                pool=10.0,
            )
        )

    @abstractmethod
    async def list_models(self) -> list[NormalizedModel]:
        """Discover and normalize models from the provider."""

    @abstractmethod
    async def validate_credentials(self) -> CredentialValidationResult:
        """Validate configured server-side API credentials via an official endpoint."""

    async def get_model_metadata(self, model_id: str) -> Optional[NormalizedModel]:
        models = await self.list_models()
        for model in models:
            if model.model_id == model_id:
                return model
        return None

    @abstractmethod
    def check_free_eligibility(self, raw_model: dict[str, Any]) -> tuple[FreeEligibilityStatus, str]:
        """Evaluate strict zero-cost eligibility for a raw provider model."""

    @abstractmethod
    async def create_completion(
        self, req: ProviderCompletionRequest
    ) -> NormalizedCompletionResult:
        """Run a non-streaming completion request."""

    @abstractmethod
    async def stream_completion(
        self, req: ProviderCompletionRequest
    ) -> AsyncIterator[NormalizedStreamChunk]:
        """Yield normalized streaming chunks for a completion request."""

    async def probe_model_working(self, model_id: str) -> tuple[bool, Optional[AppError]]:
        """Send a minimal inference probe and return (ok, auth_or_fatal_error)."""
        try:
            res = await asyncio.wait_for(
                self.create_completion(
                    ProviderCompletionRequest(
                        model_id=model_id,
                        messages=[{"role": "user", "content": "Reply with one word: OK"}],
                        max_tokens=256,
                        stream=False,
                    )
                ),
                timeout=8.0,
            )
            ok = bool(
                res and (res.content.strip() or res.finish_reason in ("stop", "length", "tool_calls"))
            )
            return ok, None
        except AppError as exc:
            return False, exc
        except Exception:
            return False, None

    async def verify_model_working(self, model_id: str) -> bool:
        """Send a minimal inference probe to verify a model actually replies cleanly."""
        ok, _ = await self.probe_model_working(model_id)
        return ok

    def normalize_error(
        self,
        status_code: Optional[int] = None,
        raw_body: str = "",
        exc: Optional[Exception] = None,
    ) -> AppError:
        """Normalize HTTP / transport / provider errors into user-safe AppErrors."""
        if isinstance(exc, httpx.TimeoutException):
            return AppError(
                code="provider_timeout",
                message=f"{self.provider_name} timed out while generating a response.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                provider_id=self.provider_id,
                retryable=True,
            )
        if isinstance(exc, httpx.RequestError):
            return AppError(
                code="provider_network_error",
                message=f"Could not reach {self.provider_name}. Please try another model.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                provider_id=self.provider_id,
                retryable=True,
            )

        extracted_msg = _extract_provider_error_message(raw_body)
        lowered = extracted_msg.lower()

        if status_code == 400:
            if "context" in lowered or "token" in lowered or "length" in lowered:
                return AppError(
                    code="context_overflow",
                    message="The conversation exceeds this model's context length. Try shortening the prompt or switching to a larger-context free model.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    provider_id=self.provider_id,
                    retryable=False,
                )
            return AppError(
                code="invalid_request",
                message=f"{self.provider_name} rejected the request: {extracted_msg or 'Invalid parameters.'}",
                status_code=status.HTTP_400_BAD_REQUEST,
                provider_id=self.provider_id,
                retryable=False,
            )
        if status_code in (401, 403):
            return AppError(
                code="provider_auth_error",
                message=f"{self.provider_name} is currently unavailable due to an authorization issue.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                provider_id=self.provider_id,
                retryable=False,
            )
        if status_code == 402:
            return AppError(
                code="provider_credits_exhausted",
                message=f"{self.provider_name} rejected the request due to account credit limits. This model cannot be used at zero cost.",
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                provider_id=self.provider_id,
                retryable=False,
            )
        if status_code == 404:
            return AppError(
                code="model_not_found",
                message="This model is temporarily unavailable. Please select another free model.",
                status_code=status.HTTP_404_NOT_FOUND,
                provider_id=self.provider_id,
                retryable=False,
            )
        if status_code == 429:
            return AppError(
                code="provider_rate_limited",
                message=f"{self.provider_name} rate limit reached. Please wait briefly or switch to another free model.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                provider_id=self.provider_id,
                retryable=True,
            )
        if status_code in (500, 502, 503, 504):
            return AppError(
                code="provider_unavailable",
                message="This model is temporarily unavailable. Please select another free model.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                provider_id=self.provider_id,
                retryable=True,
            )

        return AppError(
            code="provider_error",
            message=f"{self.provider_name} returned an unexpected error.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            provider_id=self.provider_id,
            retryable=True,
        )


def _extract_provider_error_message(raw_body: str) -> str:
    if not raw_body:
        return ""
    try:
        parsed = json.loads(raw_body)
        if isinstance(parsed, dict):
            err = parsed.get("error")
            if isinstance(err, dict):
                return redact_secrets(str(err.get("message") or err.get("status") or ""))
            if isinstance(err, str):
                return redact_secrets(err)
            if "message" in parsed:
                return redact_secrets(str(parsed["message"]))
    except Exception:
        pass
    return redact_secrets(raw_body[:300])


class OpenAICompatibleAdapter(ProviderAdapter):
    """Shared OpenAI-compatible HTTP/SSE transport with provider-specific hooks."""

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.get_api_key()}",
            "Content-Type": "application/json",
        }

    def _build_messages_payload(self, req: ProviderCompletionRequest) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        if req.system_instruction:
            messages.append({"role": "system", "content": req.system_instruction})
        for msg in req.messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            attachments = msg.get("attachments") or []
            image_parts = [
                a for a in attachments if a.get("data_url") and str(a.get("mime_type", "")).startswith("image/")
            ]
            text_parts = [
                f"[Attachment: {a.get('name', 'file')}]\n{a.get('content_text')}"
                for a in attachments
                if a.get("content_text")
            ]
            combined_text = content
            if text_parts:
                combined_text = f"{content}\n\n" + "\n\n".join(text_parts)
            if image_parts and role == "user":
                parts: list[dict[str, Any]] = [{"type": "text", "text": combined_text}]
                for img in image_parts:
                    parts.append({"type": "image_url", "image_url": {"url": img["data_url"]}})
                messages.append({"role": role, "content": parts})
            else:
                messages.append({"role": role, "content": combined_text})
        return messages

    def _build_chat_payload(self, req: ProviderCompletionRequest, stream: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": req.model_id,
            "messages": self._build_messages_payload(req),
            "stream": stream,
        }
        if req.temperature is not None:
            payload["temperature"] = req.temperature
        if req.max_tokens is not None:
            payload["max_tokens"] = req.max_tokens
        if req.response_format_json:
            payload["response_format"] = {"type": "json_object"}
        return payload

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
            data = resp.json()
            items = data.get("data") if isinstance(data, dict) else data
            return items if isinstance(items, list) else []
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
                valid=False,
                status="unconfigured",
                message="API key is not configured.",
            )
        try:
            models = await self._fetch_raw_models()
            return CredentialValidationResult(
                valid=True,
                status="connected",
                message="Credentials verified.",
                discovered_count=len(models),
            )
        except AppError as exc:
            return CredentialValidationResult(
                valid=False,
                status="error",
                message=exc.message,
            )

    async def create_completion(
        self, req: ProviderCompletionRequest
    ) -> NormalizedCompletionResult:
        if not self.is_configured():
            raise self.normalize_error(status_code=401, raw_body="Provider key not configured.")
        url = f"{self.base_url}/chat/completions"
        payload = self._build_chat_payload(req, stream=False)
        client = self._injected_client
        owns_client = client is None
        if client is None:
            client = self._build_client()
        try:
            resp = await client.post(url, headers=self._headers(), json=payload)
            if resp.status_code >= 400:
                raise self.normalize_error(resp.status_code, resp.text)
            body = resp.json()
            choices = body.get("choices") or []
            content = ""
            finish_reason = None
            if choices:
                msg = choices[0].get("message") or {}
                content = (
                    msg.get("content")
                    or msg.get("reasoning")
                    or (
                        msg.get("reasoning_details", [{}])[0].get("text")
                        if msg.get("reasoning_details")
                        else ""
                    )
                    or ""
                )
                finish_reason = choices[0].get("finish_reason")
            usage_raw = body.get("usage") or {}
            usage = UsageMetadata(
                prompt_tokens=int(usage_raw.get("prompt_tokens") or 0),
                completion_tokens=int(usage_raw.get("completion_tokens") or 0),
                total_tokens=int(usage_raw.get("total_tokens") or 0),
            )
            return NormalizedCompletionResult(
                content=content,
                usage=usage,
                finish_reason=finish_reason,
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
            raise self.normalize_error(status_code=401, raw_body="Provider key not configured.")
        url = f"{self.base_url}/chat/completions"
        payload = self._build_chat_payload(req, stream=True)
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

                    if isinstance(chunk, dict) and chunk.get("error"):
                        raise self.normalize_error(
                            status_code=502,
                            raw_body=json.dumps({"error": chunk["error"]}),
                        )

                    delta_text = ""
                    finish_reason = None
                    choices = chunk.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta") or {}
                        delta_text = delta.get("content") or delta.get("reasoning") or ""
                        finish_reason = choices[0].get("finish_reason")

                    usage = None
                    if chunk.get("usage"):
                        u = chunk["usage"]
                        usage = UsageMetadata(
                            prompt_tokens=int(u.get("prompt_tokens") or 0),
                            completion_tokens=int(u.get("completion_tokens") or 0),
                            total_tokens=int(u.get("total_tokens") or 0),
                        )

                    if delta_text or finish_reason or usage:
                        yield NormalizedStreamChunk(
                            delta_text=delta_text,
                            finish_reason=finish_reason,
                            usage=usage,
                            done=False,
                        )
        except AppError:
            raise
        except Exception as exc:
            raise self.normalize_error(exc=exc) from exc
        finally:
            if owns_client:
                await client.aclose()


def parse_float_price(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
        if parsed < 0:
            return None
        return parsed
    except (TypeError, ValueError):
        return None


def availability_from_status(ok: bool) -> AvailabilityStatus:
    return AvailabilityStatus.AVAILABLE if ok else AvailabilityStatus.UNAVAILABLE

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.base import ProviderAdapter
from app.providers.cerebras import CerebrasAdapter
from app.providers.eligibility import (
    assign_model_credit_metadata,
    deduplicate_models,
    filter_verified_free_models,
)
from app.providers.gemini import GeminiAdapter
from app.providers.groq import GroqAdapter
from app.providers.media import AtomicMediaAdapter
from app.providers.nvidia import NVIDIAAdapter
from app.providers.openrouter import OpenRouterAdapter
from app.providers.replicate import ReplicateAdapter
from app.schemas.models import (
    AvailabilityStatus,
    ModelsCatalogueResponse,
    NormalizedModel,
    OwnerProviderStatus,
    PublicProviderSummary,
)

logger = logging.getLogger(__name__)


@dataclass
class ProviderHealthState:
    provider_id: str
    provider_name: str
    credential_configured: bool = False
    connection_status: str = "unconfigured"
    discovered_models: list[NormalizedModel] = field(default_factory=list)
    verified_free_models: list[NormalizedModel] = field(default_factory=list)
    last_health_check: Optional[datetime] = None
    last_catalogue_refresh: Optional[datetime] = None
    last_error: Optional[str] = None
    avg_latency_ms: Optional[int] = None
    data_policy_note: str = ""


class ModelRegistry:
    """Unified multi-provider model registry with strict free-only filtering and caching."""

    def __init__(
        self,
        settings: Settings,
        adapters: Optional[dict[str, ProviderAdapter]] = None,
    ) -> None:
        self.settings = settings
        if adapters is not None:
            self.adapters = adapters
        else:
            self.adapters = {
                "openrouter": OpenRouterAdapter(settings),
                "gemini": GeminiAdapter(settings),
                "nvidia": NVIDIAAdapter(settings),
                "groq": GroqAdapter(settings),
                "cerebras": CerebrasAdapter(settings),
                "replicate": ReplicateAdapter(settings),
                "atomic-media": AtomicMediaAdapter(settings),
            }
        self._states: dict[str, ProviderHealthState] = {
            pid: ProviderHealthState(
                provider_id=pid,
                provider_name=adapter.provider_name,
                credential_configured=adapter.is_configured(),
                connection_status="disconnected" if adapter.is_configured() else "unconfigured",
                data_policy_note=adapter.data_policy_note,
            )
            for pid, adapter in self.adapters.items()
        }
        self._last_refresh_monotonic: float = 0.0
        self._last_refreshed_at: Optional[datetime] = None
        self._lock = asyncio.Lock()

    def get_adapter(self, provider_id: str) -> Optional[ProviderAdapter]:
        return self.adapters.get(provider_id)

    def _is_cache_stale(self) -> bool:
        if self._last_refreshed_at is None:
            return True
        return (time.monotonic() - self._last_refresh_monotonic) >= self.settings.model_cache_ttl_seconds

    async def ensure_loaded(self, force_refresh: bool = False) -> None:
        if not force_refresh and not self._is_cache_stale():
            return
        async with self._lock:
            if not force_refresh and not self._is_cache_stale():
                return
            await self.refresh_all()

    async def refresh_all(self) -> None:
        async def _refresh_one(pid: str, adapter: ProviderAdapter) -> None:
            state = self._states[pid]
            state.credential_configured = adapter.is_configured()
            state.data_policy_note = adapter.data_policy_note
            now = datetime.now(timezone.utc)
            if not adapter.is_configured():
                state.connection_status = "unconfigured"
                state.discovered_models = []
                state.verified_free_models = []
                state.last_error = None
                return

            started = time.monotonic()
            try:
                models = [assign_model_credit_metadata(m) for m in await adapter.list_models()]
                elapsed_ms = int((time.monotonic() - started) * 1000)
                state.discovered_models = models
                candidates = filter_verified_free_models(models)

                if self.settings.verify_models_on_refresh and candidates and not os.environ.get("VERCEL"):
                    sem = asyncio.Semaphore(4)
                    auth_error: Optional[AppError] = None

                    async def _probe(m: NormalizedModel) -> Optional[NormalizedModel]:
                        nonlocal auth_error
                        if auth_error is not None:
                            m.availability_status = AvailabilityStatus.UNAVAILABLE
                            return None
                        async with sem:
                            if auth_error is not None:
                                m.availability_status = AvailabilityStatus.UNAVAILABLE
                                return None
                            ok, probe_err = await adapter.probe_model_working(m.model_id)
                            if ok:
                                m.availability_status = AvailabilityStatus.AVAILABLE
                                return m
                            if probe_err and probe_err.code == "provider_auth_error":
                                auth_error = probe_err
                                m.availability_status = AvailabilityStatus.UNAVAILABLE
                                return None
                            # Preserve core verified Gemini free models only when transiently rate-limited
                            if (
                                probe_err is not None
                                and probe_err.code == "provider_rate_limited"
                                and (
                                    m.model_name == "Atomic AI"
                                    or m.model_id in (
                                        "gemini-3-flash-preview",
                                        "gemini-3.5-flash",
                                        "gemini-3.5-flash-lite",
                                        "gemini-3.1-flash-lite",
                                        "gemini-3.6-flash",
                                        "gemma-4-26b-a4b-it",
                                    )
                                )
                            ):
                                m.availability_status = AvailabilityStatus.AVAILABLE
                                return m
                            m.availability_status = AvailabilityStatus.UNAVAILABLE
                            return None

                    probed = await asyncio.gather(*(_probe(m) for m in candidates))
                    if auth_error is not None:
                        state.verified_free_models = []
                        state.connection_status = "error"
                        state.last_health_check = now
                        state.last_catalogue_refresh = now
                        state.last_error = auth_error.message
                        return
                    state.verified_free_models = [m for m in probed if m is not None]
                elif os.environ.get("VERCEL") and candidates:
                    # On serverless cold starts, run a single lightweight auth check instead of probing every model
                    _ok, probe_err = await adapter.probe_model_working(candidates[0].model_id)
                    if probe_err and probe_err.code == "provider_auth_error":
                        state.verified_free_models = []
                        state.connection_status = "error"
                        state.last_health_check = now
                        state.last_catalogue_refresh = now
                        state.last_error = probe_err.message
                        return
                    state.verified_free_models = candidates
                else:
                    state.verified_free_models = candidates

                state.connection_status = "connected"
                state.last_health_check = now
                state.last_catalogue_refresh = now
                state.last_error = None
                state.avg_latency_ms = elapsed_ms
            except AppError as exc:
                state.connection_status = "error"
                state.last_health_check = now
                state.last_error = exc.message
                logger.warning("Provider refresh failed", extra={"provider_id": pid})
            except Exception as exc:
                state.connection_status = "error"
                state.last_health_check = now
                state.last_error = str(exc)
                logger.warning("Provider refresh failed", extra={"provider_id": pid})

        await asyncio.gather(
            *(_refresh_one(pid, adapter) for pid, adapter in self.adapters.items())
        )
        # Deduplicate across providers directly in state, preferring direct providers (e.g. NVIDIA) over OpenRouter
        all_candidates: list[NormalizedModel] = []
        for state in self._states.values():
            if state.connection_status == "connected":
                all_candidates.extend(state.verified_free_models)
        deduped = deduplicate_models(all_candidates)
        kept_keys = {(m.provider_id, m.model_id) for m in deduped}
        for state in self._states.values():
            state.verified_free_models = [
                m for m in state.verified_free_models if (m.provider_id, m.model_id) in kept_keys
            ]

        self._last_refresh_monotonic = time.monotonic()
        self._last_refreshed_at = datetime.now(timezone.utc)

    async def validate_provider(self, provider_id: str) -> OwnerProviderStatus:
        adapter = self.adapters.get(provider_id)
        if not adapter:
            raise AppError(
                code="unknown_provider",
                message=f"Unknown provider '{provider_id}'.",
                status_code=404,
            )
        state = self._states[provider_id]
        state.credential_configured = adapter.is_configured()
        now = datetime.now(timezone.utc)
        res = await adapter.validate_credentials()
        state.connection_status = res.status
        state.last_health_check = now
        state.last_error = None if res.valid else res.message
        if res.valid:
            try:
                models = await adapter.list_models()
                state.discovered_models = models
                state.verified_free_models = filter_verified_free_models(models)
                state.last_catalogue_refresh = now
            except AppError as exc:
                state.last_error = exc.message
        return self._to_owner_status(state)

    def get_all_free_models(self) -> list[NormalizedModel]:
        models: list[NormalizedModel] = []
        for state in self._states.values():
            if state.connection_status == "connected":
                models.extend(state.verified_free_models)
        return deduplicate_models(models)

    def find_model(self, provider_id: str, model_id: str) -> Optional[NormalizedModel]:
        state = self._states.get(provider_id)
        if not state:
            return None
        for model in state.discovered_models:
            if model.model_id == model_id:
                return model
        return None

    def mark_provider_rate_limited(self, provider_id: str, message: str) -> None:
        state = self._states.get(provider_id)
        if not state:
            return
        state.last_error = message
        for m in state.verified_free_models:
            m.availability_status = AvailabilityStatus.RATE_LIMITED

    def record_latency(self, provider_id: str, latency_ms: int) -> None:
        state = self._states.get(provider_id)
        if not state:
            return
        if state.avg_latency_ms is None:
            state.avg_latency_ms = latency_ms
        else:
            state.avg_latency_ms = int(state.avg_latency_ms * 0.7 + latency_ms * 0.3)

    def get_provider_latency(self, provider_id: str) -> int:
        state = self._states.get(provider_id)
        return state.avg_latency_ms if state and state.avg_latency_ms is not None else 1500

    async def get_public_catalogue(self, force_refresh: bool = False) -> ModelsCatalogueResponse:
        await self.ensure_loaded(force_refresh=force_refresh)
        free_models = self.get_all_free_models()
        providers = [
            PublicProviderSummary(
                provider_id=state.provider_id,
                provider_name=state.provider_name,
                available=(state.connection_status == "connected" and len(state.verified_free_models) > 0),
                free_models_count=len(state.verified_free_models),
            )
            for state in self._states.values()
        ]
        return ModelsCatalogueResponse(
            models=free_models,
            providers=providers,
            total_free_models=len(free_models),
            last_refreshed_at=self._last_refreshed_at,
            auto_available=len(free_models) > 0,
        )

    def _to_owner_status(self, state: ProviderHealthState) -> OwnerProviderStatus:
        return OwnerProviderStatus(
            provider_id=state.provider_id,
            provider_name=state.provider_name,
            credential_configured=state.credential_configured,
            connection_status=state.connection_status,
            discovered_models_count=len(state.discovered_models),
            verified_free_models_count=len(state.verified_free_models),
            last_health_check=state.last_health_check,
            last_catalogue_refresh=state.last_catalogue_refresh,
            last_error=state.last_error,
            data_policy_note=state.data_policy_note,
        )

    async def get_owner_statuses(self, force_refresh: bool = False) -> list[OwnerProviderStatus]:
        await self.ensure_loaded(force_refresh=force_refresh)
        return [self._to_owner_status(state) for state in self._states.values()]

    def set_injected_client(self, provider_id: str, client: httpx.AsyncClient) -> None:
        if provider_id in self.adapters:
            self.adapters[provider_id]._injected_client = client

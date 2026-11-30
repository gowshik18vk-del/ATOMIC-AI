from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import UsageLedger, UserAccount
from app.providers.base import ProviderAdapter
from app.providers.eligibility import compute_effective_credits, is_model_strictly_free
from app.providers.registry import ModelRegistry
from app.schemas.chat import ChatCompletionRequest
from app.schemas.models import AvailabilityStatus, NormalizedModel


@dataclass
class RoutedTarget:
    adapter: ProviderAdapter
    model: NormalizedModel
    auto_selected: bool = False
    auto_reason: Optional[str] = None


class QuotaGuard:
    """Checks configurable daily & monthly usage limits to avoid runaway API consumption."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def get_usage_snapshot(self, db: Session) -> dict[str, int]:
        now = datetime.now(timezone.utc)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        daily_reqs, daily_tokens = db.execute(
            select(
                func.count(UsageLedger.id),
                func.coalesce(func.sum(UsageLedger.total_tokens), 0),
            ).where(UsageLedger.created_at >= day_start)
        ).one()

        monthly_reqs, monthly_tokens = db.execute(
            select(
                func.count(UsageLedger.id),
                func.coalesce(func.sum(UsageLedger.total_tokens), 0),
            ).where(UsageLedger.created_at >= month_start)
        ).one()

        return {
            "daily_requests": int(daily_reqs or 0),
            "daily_request_limit": self.settings.daily_request_limit,
            "monthly_requests": int(monthly_reqs or 0),
            "monthly_request_limit": self.settings.monthly_request_limit,
            "daily_tokens": int(daily_tokens or 0),
            "daily_token_limit": self.settings.daily_token_limit,
            "monthly_tokens": int(monthly_tokens or 0),
            "monthly_token_limit": self.settings.monthly_token_limit,
        }

    def get_user_credits_used_today(self, db: Session, user_id: str) -> int:
        now = datetime.now(timezone.utc)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        used = db.scalar(
            select(func.coalesce(func.sum(UsageLedger.credits_charged), 0)).where(
                UsageLedger.client_id == user_id,
                UsageLedger.created_at >= day_start,
            )
        )
        return int(used or 0)

    def check_user_credits(self, db: Session, user: UserAccount, needed_credits: int) -> None:
        if user.is_unlimited or user.is_owner:
            return
        if needed_credits <= 0:
            return
        used = self.get_user_credits_used_today(db, user.id)
        if used + needed_credits > user.daily_credit_limit:
            remaining = max(0, user.daily_credit_limit - used)
            raise AppError(
                code="daily_credits_exhausted",
                message=(
                    f"Daily credit limit reached ({used}/{user.daily_credit_limit} credits used, "
                    f"{remaining} remaining, {needed_credits} needed). "
                    "Use ATOMIC AI for free (0 credits), redeem a friend referral code for 10,000/day, or try again tomorrow."
                ),
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                retryable=False,
            )

    def check_allowance(self, db: Session, user: Optional[UserAccount] = None) -> dict[str, int]:
        if user and (user.is_unlimited or user.is_owner):
            return self.get_usage_snapshot(db)
        snap = self.get_usage_snapshot(db)
        if snap["daily_requests"] >= snap["daily_request_limit"]:
            raise AppError(
                code="daily_quota_exceeded",
                message="Daily free-tier request allowance has been reached. Please try again tomorrow.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                retryable=False,
            )
        if snap["monthly_requests"] >= snap["monthly_request_limit"]:
            raise AppError(
                code="monthly_quota_exceeded",
                message="Monthly free-tier request allowance has been reached.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                retryable=False,
            )
        if snap["daily_tokens"] >= snap["daily_token_limit"]:
            raise AppError(
                code="daily_token_quota_exceeded",
                message="Daily token allowance has been reached. Please try again tomorrow.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                retryable=False,
            )
        if snap["monthly_tokens"] >= snap["monthly_token_limit"]:
            raise AppError(
                code="monthly_token_quota_exceeded",
                message="Monthly token allowance has been reached.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                retryable=False,
            )
        return snap


def is_atomic_ai_model(model: NormalizedModel) -> bool:
    """Return True if this model is the free flagship Atomic AI model accessible to guests."""
    return (
        model.model_name.strip().lower() == "atomic ai"
        or model.model_id.lower() == "gemini-3-flash-preview"
    )


class AutoModelSelector:
    """Intelligent Auto Model selector restricted strictly to verified zero-cost models."""

    def __init__(self, registry: ModelRegistry) -> None:
        self.registry = registry

    def select_best(
        self,
        req: ChatCompletionRequest,
        estimated_prompt_chars: int = 0,
        guest_only: bool = False,
    ) -> tuple[NormalizedModel, str]:
        candidates = [
            m
            for m in self.registry.get_all_free_models()
            if is_model_strictly_free(m)
            and m.availability_status == AvailabilityStatus.AVAILABLE
            and not m.capabilities.image_generation
            and not m.capabilities.video_generation
        ]
        if guest_only:
            atomic_candidates = [m for m in candidates if is_atomic_ai_model(m)]
            if not atomic_candidates:
                raise AppError(
                    code="sign_in_required",
                    message="Sign in with Google or Email to unlock AI models.",
                    status_code=status.HTTP_403_FORBIDDEN,
                    retryable=False,
                )
            candidates = atomic_candidates
        if not candidates:
            raise AppError(
                code="no_free_models_available",
                message=(
                    "No verified free models are currently available across configured providers. "
                    "Paid models are blocked by the zero-cost policy."
                ),
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                retryable=True,
            )

        has_images = any(
            att.data_url and att.mime_type.startswith("image/")
            for att in (req.attachments or [])
        ) or any(
            att.data_url and att.mime_type.startswith("image/")
            for msg in req.messages
            for att in (msg.attachments or [])
        )
        if has_images:
            vision_candidates = [m for m in candidates if m.capabilities.image_input]
            if not vision_candidates:
                raise AppError(
                    code="no_free_vision_model",
                    message="No verified free model with image input support is currently available.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    retryable=False,
                )
            candidates = vision_candidates

        if req.response_format_json:
            json_candidates = [m for m in candidates if m.capabilities.structured_json]
            if json_candidates:
                candidates = json_candidates

        estimated_tokens = max(1, estimated_prompt_chars // 4)
        context_fit = [
            m for m in candidates if m.context_length is None or m.context_length >= estimated_tokens + 1024
        ]
        if context_fit:
            candidates = context_fit

        task = (req.task_category or "").lower()

        def score(model: NormalizedModel) -> float:
            s = 0.0
            ctx = model.context_length or 32000
            s += min(ctx / 100_000.0, 4.0)

            latency = self.registry.get_provider_latency(model.provider_id)
            s += max(0.0, 3.0 - (latency / 1500.0))

            if req.reasoning_mode in ("max", "ultra_max"):
                if model.credit_multiplier >= 2.0 or model.capabilities.reasoning or model.model_name == "Atomic AI":
                    s += 3.5 if req.reasoning_mode == "ultra_max" else 2.0

            if task in ("coding", "programming", "research", "reasoning", "math"):
                if model.capabilities.reasoning:
                    s += 3.0
                if "70b" in model.model_id.lower() or "flash" in model.model_id.lower() or "120b" in model.model_id.lower():
                    s += 1.5
            elif task in ("writing", "productivity", "creativity"):
                if model.provider_id in ("gemini", "groq", "openrouter"):
                    s += 1.0

            if model.capabilities.streaming:
                s += 0.5
            if model.capabilities.tool_calling:
                s += 0.5
            return s

        best = max(candidates, key=score)
        reason = (
            f"Auto selected {best.model_name} via {best.provider_name} "
            f"(verified $0, context={best.context_length or 'standard'})"
        )
        return best, reason


class ProviderRouter:
    """Central cost guard + provider routing engine."""

    def __init__(self, registry: ModelRegistry, settings: Settings) -> None:
        self.registry = registry
        self.settings = settings
        self.quota_guard = QuotaGuard(settings)
        self.auto_selector = AutoModelSelector(registry)

    async def resolve_and_guard(
        self,
        req: ChatCompletionRequest,
        db: Session,
        estimated_prompt_chars: int = 0,
        user: Optional[UserAccount] = None,
    ) -> RoutedTarget:
        # 1. Check application-level daily/monthly free usage caps (owner unlimited bypasses global cap)
        self.quota_guard.check_allowance(db, user=user)

        # 2. Ensure live model catalogue is loaded
        await self.registry.ensure_loaded()

        is_guest = bool(user is not None and user.auth_provider == "guest")

        # 3. Handle Intelligent Auto Model
        if req.model_id == "auto" or req.provider_id == "auto":
            chosen, reason = self.auto_selector.select_best(
                req, estimated_prompt_chars, guest_only=is_guest
            )
            adapter = self.registry.get_adapter(chosen.provider_id)
            if not adapter:
                raise AppError(
                    code="provider_unavailable",
                    message="This model is temporarily unavailable. Please select another free model.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    retryable=True,
                )
            if user is not None:
                needed = compute_effective_credits(chosen, req.reasoning_mode)
                self.quota_guard.check_user_credits(db, user, needed)
            return RoutedTarget(adapter=adapter, model=chosen, auto_selected=True, auto_reason=reason)

        # 4. Identify specific provider and model
        adapter = self.registry.get_adapter(req.provider_id)
        if not adapter:
            raise AppError(
                code="unknown_provider",
                message=f"Provider '{req.provider_id}' is not supported.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if not adapter.is_configured():
            raise AppError(
                code="provider_unconfigured",
                message="This model is temporarily unavailable. Please select another free model.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                provider_id=req.provider_id,
            )

        model = self.registry.find_model(req.provider_id, req.model_id)
        if model is None:
            raise AppError(
                code="model_not_available",
                message="This model is temporarily unavailable. Please select another free model.",
                status_code=status.HTTP_404_NOT_FOUND,
                provider_id=req.provider_id,
            )

        # 5. Strict zero-cost enforcement: reject paid or unverified models immediately
        if not is_model_strictly_free(model):
            raise AppError(
                code="paid_model_blocked",
                message=(
                    f"Model '{model.model_name}' is not verified for zero-cost inference "
                    f"({model.eligibility_status.value}). Paid or unverified models are blocked."
                ),
                status_code=status.HTTP_403_FORBIDDEN,
                provider_id=req.provider_id,
            )

        if model.availability_status == AvailabilityStatus.UNAVAILABLE:
            raise AppError(
                code="model_unavailable",
                message="This model is temporarily unavailable. Please select another free model.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                provider_id=req.provider_id,
                retryable=True,
            )

        if is_guest and not is_atomic_ai_model(model):
            raise AppError(
                code="sign_in_required",
                message="Guests can use Atomic AI for free. Sign in with Google or Email to unlock all models.",
                status_code=status.HTTP_403_FORBIDDEN,
                provider_id=req.provider_id,
                retryable=False,
            )

        if user is not None:
            needed = compute_effective_credits(model, req.reasoning_mode)
            self.quota_guard.check_user_credits(db, user, needed)

        return RoutedTarget(adapter=adapter, model=model, auto_selected=False)

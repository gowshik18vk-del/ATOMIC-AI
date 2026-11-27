from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.api.deps import get_registry
from app.core.config import Settings, get_settings
from app.providers.registry import ModelRegistry
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    settings: Settings = Depends(get_settings),
    registry: ModelRegistry = Depends(get_registry),
) -> HealthResponse:
    configured = sum(1 for a in registry.adapters.values() if a.is_configured())
    free_count = len(registry.get_all_free_models())
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        timestamp=datetime.now(timezone.utc),
        providers_configured=configured,
        free_models_available=free_count,
    )

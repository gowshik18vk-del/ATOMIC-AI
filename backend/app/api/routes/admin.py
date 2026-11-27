from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_registry, get_router, require_owner_admin
from app.db.session import get_db
from app.providers.registry import ModelRegistry
from app.providers.router import ProviderRouter
from app.schemas.models import OwnerProviderStatus, OwnerProvidersResponse

router = APIRouter(
    prefix="/admin",
    tags=["owner-admin"],
    dependencies=[Depends(require_owner_admin)],
)


@router.get("/providers", response_model=OwnerProvidersResponse)
async def get_owner_providers(
    refresh: bool = False,
    db: Session = Depends(get_db),
    registry: ModelRegistry = Depends(get_registry),
    provider_router: ProviderRouter = Depends(get_router),
) -> OwnerProvidersResponse:
    """Owner-only provider status overview (never returns raw secret keys)."""
    statuses = await registry.get_owner_statuses(force_refresh=refresh)
    quotas = provider_router.quota_guard.get_usage_snapshot(db)
    return OwnerProvidersResponse(providers=statuses, quotas=quotas)


@router.post("/providers/{provider_id}/validate", response_model=OwnerProviderStatus)
async def validate_provider_credentials(
    provider_id: str,
    registry: ModelRegistry = Depends(get_registry),
) -> OwnerProviderStatus:
    """Owner-only endpoint to verify a provider's server-side credentials."""
    return await registry.validate_provider(provider_id)

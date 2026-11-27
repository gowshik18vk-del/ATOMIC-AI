from fastapi import APIRouter, Depends

from app.api.deps import enforce_rate_limit, get_registry
from app.providers.registry import ModelRegistry
from app.schemas.models import ModelsCatalogueResponse

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=ModelsCatalogueResponse)
async def list_free_models(
    registry: ModelRegistry = Depends(get_registry),
) -> ModelsCatalogueResponse:
    """Return ONLY verified zero-cost models across configured providers."""
    return await registry.get_public_catalogue(force_refresh=False)


@router.post("/refresh", response_model=ModelsCatalogueResponse, dependencies=[Depends(enforce_rate_limit)])
async def refresh_models(
    registry: ModelRegistry = Depends(get_registry),
) -> ModelsCatalogueResponse:
    """Force refresh the multi-provider model catalogue and re-evaluate free eligibility."""
    return await registry.get_public_catalogue(force_refresh=True)

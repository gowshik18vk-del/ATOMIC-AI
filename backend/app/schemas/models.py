from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class FreeEligibilityStatus(str, Enum):
    VERIFIED_FREE = "VERIFIED_FREE"
    PAID = "PAID"
    UNKNOWN = "UNKNOWN"


class AvailabilityStatus(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    RATE_LIMITED = "rate_limited"
    DEGRADED = "degraded"


class ModelCapabilities(BaseModel):
    text_generation: bool = True
    image_input: bool = False
    image_generation: bool = False
    video_generation: bool = False
    tool_calling: bool = False
    structured_json: bool = False
    streaming: bool = True
    reasoning: bool = False


class NormalizedModel(BaseModel):
    model_id: str
    model_name: str
    provider_id: str
    provider_name: str
    description: str = ""
    context_length: Optional[int] = None
    input_price: Optional[float] = None
    output_price: Optional[float] = None
    currency: str = "USD"
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    streaming_supported: bool = True
    free_tier_eligible: bool = False
    eligibility_status: FreeEligibilityStatus = FreeEligibilityStatus.UNKNOWN
    eligibility_reason: str = ""
    availability_status: AvailabilityStatus = AvailabilityStatus.AVAILABLE
    supported_parameters: list[str] = Field(default_factory=list)
    credit_cost: int = 60
    credit_multiplier: float = 1.0
    recommended_task: Optional[str] = None
    last_verified_at: datetime


class PublicProviderSummary(BaseModel):
    provider_id: str
    provider_name: str
    available: bool
    free_models_count: int


class ModelsCatalogueResponse(BaseModel):
    models: list[NormalizedModel]
    providers: list[PublicProviderSummary]
    total_free_models: int
    last_refreshed_at: Optional[datetime] = None
    auto_available: bool = False


class OwnerProviderStatus(BaseModel):
    provider_id: str
    provider_name: str
    credential_configured: bool
    connection_status: str  # connected | disconnected | unconfigured | error
    discovered_models_count: int
    verified_free_models_count: int
    last_health_check: Optional[datetime] = None
    last_catalogue_refresh: Optional[datetime] = None
    last_error: Optional[str] = None
    data_policy_note: str = ""


class OwnerProvidersResponse(BaseModel):
    providers: list[OwnerProviderStatus]
    quotas: dict[str, int]

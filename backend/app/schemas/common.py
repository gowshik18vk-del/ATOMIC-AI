from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app: str
    timestamp: datetime
    providers_configured: int
    free_models_available: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    retryable: bool = False
    provider_id: Optional[str] = None
    details: dict[str, Any] = {}


class ErrorResponse(BaseModel):
    error: ErrorDetail

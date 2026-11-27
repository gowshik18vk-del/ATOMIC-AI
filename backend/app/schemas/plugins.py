from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class PluginOut(BaseModel):
    id: str
    name: str
    description: str
    icon: str
    category: str
    connection_status: str  # active | disconnected | coming_soon
    enabled: bool
    permissions: list[str]
    config: dict[str, Any]
    updated_at: datetime

    model_config = {"from_attributes": True}


class PluginUpdate(BaseModel):
    enabled: Optional[bool] = None
    config: Optional[dict[str, Any]] = None

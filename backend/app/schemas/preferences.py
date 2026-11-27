from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class UserPreferencesOut(BaseModel):
    id: str
    theme: str
    default_model: str
    default_provider: str
    sidebar_state: str
    language: str
    custom_instructions: str
    response_length: str
    response_tone: str
    recently_used_models: list[str]
    composer_preferences: dict[str, Any]
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserPreferencesUpdate(BaseModel):
    theme: Optional[Literal["light", "dark", "system"]] = None
    default_model: Optional[str] = Field(default=None, max_length=200)
    default_provider: Optional[str] = Field(default=None, max_length=64)
    sidebar_state: Optional[Literal["expanded", "collapsed"]] = None
    language: Optional[str] = Field(default=None, max_length=32)
    custom_instructions: Optional[str] = Field(default=None, max_length=16000)
    response_length: Optional[Literal["concise", "balanced", "detailed"]] = None
    response_tone: Optional[Literal["professional", "neutral", "friendly", "technical"]] = None
    recently_used_models: Optional[list[str]] = None
    composer_preferences: Optional[dict[str, Any]] = None

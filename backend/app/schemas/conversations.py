from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.schemas.artifacts import ArtifactOut


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    model_id: Optional[str] = None
    provider_id: Optional[str] = None
    attachments: Optional[list[dict[str, Any]]] = None
    token_usage: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None
    artifact: Optional[ArtifactOut] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationCreate(BaseModel):
    title: str = Field(default="New Chat", min_length=1, max_length=255)
    model_id: str = Field(default="auto", max_length=200)
    provider_id: str = Field(default="auto", max_length=64)
    project_id: Optional[str] = None


class ConversationUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    model_id: Optional[str] = Field(default=None, max_length=200)
    provider_id: Optional[str] = Field(default=None, max_length=64)
    project_id: Optional[str] = None
    is_archived: Optional[bool] = None
    is_starred: Optional[bool] = None


class ConversationOut(BaseModel):
    id: str
    title: str
    model_id: str
    provider_id: str
    project_id: Optional[str] = None
    is_archived: bool
    is_starred: bool
    created_at: datetime
    updated_at: datetime
    message_count: int = 0
    last_message_preview: Optional[str] = None

    model_config = {"from_attributes": True}


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut] = Field(default_factory=list)


class MessageUpdate(BaseModel):
    content: str = Field(..., min_length=1, max_length=200_000)


class ConversationSearchHit(BaseModel):
    conversation: ConversationOut
    matched_snippet: Optional[str] = None

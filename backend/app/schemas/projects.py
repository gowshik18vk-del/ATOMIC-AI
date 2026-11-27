from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ProjectFileCreate(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(default="text/plain", max_length=120)
    content_text: str = Field(..., max_length=500_000)


class ProjectFileOut(BaseModel):
    id: str
    project_id: str
    filename: str
    mime_type: str
    size_bytes: int
    content_text: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    instructions: str = Field(default="", max_length=16000)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=2000)
    instructions: Optional[str] = Field(default=None, max_length=16000)


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str
    instructions: str
    created_at: datetime
    updated_at: datetime
    conversation_count: int = 0
    file_count: int = 0
    files: list[ProjectFileOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}

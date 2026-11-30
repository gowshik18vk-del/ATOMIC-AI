from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class ArtifactFile(BaseModel):
    path: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    language: str = Field(default="html", max_length=32)


class ArtifactOut(BaseModel):
    id: str
    conversation_id: str
    message_id: str
    title: str
    description: str = ""
    project_type: Literal["website", "game", "application", "image", "video"] = "website"
    runtime_type: str = "html"
    entry_file: str = "index.html"
    files: list[ArtifactFile] = Field(default_factory=list)
    revision: int = 1
    parent_artifact_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

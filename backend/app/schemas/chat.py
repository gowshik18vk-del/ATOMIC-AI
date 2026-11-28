from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.artifacts import ArtifactOut


class AttachmentItem(BaseModel):
    name: str = Field(..., max_length=255)
    mime_type: str = Field(default="text/plain", max_length=120)
    content_text: Optional[str] = Field(default=None, max_length=100_000)
    data_url: Optional[str] = Field(default=None, max_length=4_000_000)


class ChatMessageInput(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(..., max_length=200_000)
    attachments: Optional[list[AttachmentItem]] = None


class ChatCompletionRequest(BaseModel):
    conversation_id: Optional[str] = None
    project_id: Optional[str] = None
    provider_id: str = Field(default="auto", max_length=64)
    model_id: str = Field(default="auto", max_length=200)
    messages: list[ChatMessageInput] = Field(default_factory=list)
    prompt: Optional[str] = Field(default=None, max_length=200_000)
    attachments: Optional[list[AttachmentItem]] = None
    system_instruction: Optional[str] = Field(default=None, max_length=32_000)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, ge=1, le=128_000)
    response_format_json: bool = False
    reasoning_mode: Literal["standard", "max", "ultra_max"] = "standard"
    stream: bool = True
    task_category: Optional[str] = Field(default=None, max_length=64)
    action: Literal["send", "regenerate", "continue", "edit"] = "send"
    target_message_id: Optional[str] = None


class UsageMetadata(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatCompletionResponse(BaseModel):
    conversation_id: str
    message_id: str
    provider_id: str
    provider_name: str
    model_id: str
    model_name: str
    content: str
    usage: UsageMetadata = Field(default_factory=UsageMetadata)
    latency_ms: Optional[int] = None
    credits_charged: int = 0
    auto_selected: bool = False
    auto_reason: Optional[str] = None
    artifact: Optional[ArtifactOut] = None
    metadata: dict[str, Any] = Field(default_factory=dict)

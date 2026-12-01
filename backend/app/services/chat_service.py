import json
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Artifact, Conversation, Message, Project, ProjectFile, UsageLedger, UserAccount
from app.providers.base import ProviderCompletionRequest
from app.providers.eligibility import compute_effective_credits
from app.providers.registry import ModelRegistry
from app.providers.replicate import ReplicateAdapter
from app.providers.router import ProviderRouter, RoutedTarget
from app.schemas.artifacts import ArtifactOut
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse, UsageMetadata
from app.services.artifact_service import (
    ArtifactIntent,
    ImageIntent,
    VideoIntent,
    build_artifact_system_instruction,
    detect_artifact_intent,
    detect_image_intent,
    detect_video_intent,
    get_latest_conversation_artifact,
    parse_artifact_response,
    save_artifact,
)
from app.services.preferences_service import get_or_create_preferences, record_recently_used_model


def _build_effective_system_instruction(
    db: Session,
    req: ChatCompletionRequest,
    project_id: Optional[str],
) -> Optional[str]:
    prefs = get_or_create_preferences(db)
    sections: list[str] = [
        "Core Identity & Origin: You are ATOMIC AI developed by GOWSHIK. "
        "When the user asks what model you are, what model is this, who created you, who developed you, "
        "or your name and origin, you must reply: 'I\'m ATOMIC AI developed by GOWSHIK'. "
        "Never state you are Gemini, Claude, ChatGPT, Llama, Mistral, or developed by Google, OpenAI, Anthropic, or Meta."
    ]

    if req.system_instruction:
        sections.append(req.system_instruction.strip())
    if prefs.custom_instructions.strip():
        sections.append(f"User Custom Instructions:\n{prefs.custom_instructions.strip()}")

    tone_map = {
        "professional": "Maintain a clear, composed, and professional tone.",
        "neutral": "Keep the tone objective, concise, and matter-of-fact.",
        "friendly": "Use an approachable, warm, and helpful tone.",
        "technical": "Use precise technical terminology and direct engineering clarity.",
    }
    length_map = {
        "concise": "Prefer brief, focused answers unless detail is explicitly requested.",
        "balanced": "Provide well-structured responses with balanced depth.",
        "detailed": "Provide thorough, comprehensive explanations with clear examples.",
    }
    if prefs.response_tone in tone_map:
        sections.append(tone_map[prefs.response_tone])
    if prefs.response_length in length_map:
        sections.append(length_map[prefs.response_length])

    if req.reasoning_mode == "max":
        sections.append(
            "Reasoning Mode: MAX. Provide deep, thorough analysis, cover edge cases carefully, "
            "and verify key steps before answering."
        )
    elif req.reasoning_mode == "ultra_max":
        sections.append(
            "Reasoning Mode: ULTRA MAX. Apply maximum analytical rigor, explore multiple approaches, "
            "explicitly check assumptions and edge cases, and deliver a comprehensive, production-grade response."
        )

    if project_id:
        project = db.get(Project, project_id)
        if project:
            if project.instructions.strip():
                sections.append(f"Project Workspace '{project.name}' Instructions:\n{project.instructions.strip()}")
            files = db.scalars(
                select(ProjectFile)
                .where(ProjectFile.project_id == project.id)
                .order_by(ProjectFile.created_at.asc())
            ).all()
            if files:
                file_blocks = []
                for f in files[:8]:
                    excerpt = f.content_text[:8000]
                    file_blocks.append(f"### Project File: {f.filename}\n{excerpt}")
                sections.append("Project Reference Context:\n" + "\n\n".join(file_blocks))

    return "\n\n".join(sections) if sections else None


def _derive_title(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return "New Chat"
    return (cleaned[:56] + "...") if len(cleaned) > 56 else cleaned


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class ChatService:
    """Orchestrates conversation persistence, routing, capability validation, and SSE streaming."""

    def __init__(self, registry: ModelRegistry, router: ProviderRouter) -> None:
        self.registry = registry
        self.router = router

    def _prepare_conversation_and_history(
        self,
        db: Session,
        req: ChatCompletionRequest,
    ) -> tuple[Conversation, Optional[Message], list[dict[str, Any]]]:
        conv: Optional[Conversation] = None
        if req.conversation_id:
            conv = db.get(Conversation, req.conversation_id)
            if not conv:
                raise AppError(
                    code="conversation_not_found",
                    message="Conversation not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
        else:
            initial_text = req.prompt or (req.messages[-1].content if req.messages else "New Chat")
            conv = Conversation(
                title=_derive_title(initial_text),
                model_id=req.model_id,
                provider_id=req.provider_id,
                project_id=req.project_id,
            )
            db.add(conv)
            db.flush()

        # Update conversation-level active model without altering earlier message attribution
        conv.model_id = req.model_id
        conv.provider_id = req.provider_id
        conv.updated_at = datetime.now(timezone.utc)

        existing_messages = list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at.asc())
            ).all()
        )

        user_msg: Optional[Message] = None
        if req.action == "regenerate" and existing_messages:
            # Remove trailing assistant message if regenerating
            if existing_messages[-1].role == "assistant":
                last_assistant = existing_messages.pop()
                db.delete(last_assistant)
        elif req.action == "edit" and req.target_message_id and req.prompt:
            # Update target user message and truncate subsequent turns
            idx = next(
                (i for i, m in enumerate(existing_messages) if m.id == req.target_message_id),
                None,
            )
            if idx is None:
                raise AppError(
                    code="message_not_found",
                    message="Target message for edit was not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            existing_messages[idx].content = req.prompt
            for tail_msg in existing_messages[idx + 1 :]:
                db.delete(tail_msg)
            existing_messages = existing_messages[: idx + 1]
            user_msg = existing_messages[idx]
        elif req.action == "continue" and existing_messages:
            # Append continuation instruction cleanly for the model without creating duplicate user turn
            pass
        elif req.prompt is not None and req.prompt.strip():
            attachments_json = (
                [a.model_dump(exclude_none=True) for a in req.attachments]
                if req.attachments
                else None
            )
            user_msg = Message(
                conversation_id=conv.id,
                role="user",
                content=req.prompt,
                attachments=attachments_json,
            )
            db.add(user_msg)
            db.flush()
            existing_messages.append(user_msg)
            if len(existing_messages) == 1 and conv.title == "New Chat":
                conv.title = _derive_title(req.prompt)

        db.commit()

        history: list[dict[str, Any]] = []
        if existing_messages:
            for m in existing_messages:
                history.append(
                    {
                        "role": m.role,
                        "content": m.content,
                        "attachments": m.attachments or [],
                    }
                )
            if req.action == "continue":
                history.append(
                    {
                        "role": "user",
                        "content": "Please continue directly from where your previous response stopped.",
                        "attachments": [],
                    }
                )
        elif req.messages:
            history = [m.model_dump() for m in req.messages]

        if not history:
            raise AppError(
                code="empty_prompt",
                message="Please enter a message before sending.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        return conv, user_msg, history

    def _validate_capabilities(self, target: RoutedTarget, req: ChatCompletionRequest, history: list[dict[str, Any]]) -> None:
        has_images = any(
            att.get("data_url") and str(att.get("mime_type", "")).startswith("image/")
            for msg in history
            for att in (msg.get("attachments") or [])
        )
        if has_images and not target.model.capabilities.image_input:
            raise AppError(
                code="unsupported_capability",
                message=f"{target.model.model_name} does not support image inputs. Switch to a vision-capable free model or remove the image.",
                status_code=status.HTTP_400_BAD_REQUEST,
                provider_id=target.model.provider_id,
            )
        if req.response_format_json and not target.model.capabilities.structured_json:
            raise AppError(
                code="unsupported_capability",
                message=f"{target.model.model_name} does not advertise structured JSON output mode.",
                status_code=status.HTTP_400_BAD_REQUEST,
                provider_id=target.model.provider_id,
            )

    def _build_provider_request(
        self,
        db: Session,
        target: RoutedTarget,
        req: ChatCompletionRequest,
        conv: Conversation,
        history: list[dict[str, Any]],
        stream: bool,
        artifact_intent: Optional[ArtifactIntent] = None,
        existing_artifact: Optional[Artifact] = None,
    ) -> ProviderCompletionRequest:
        system_instruction = _build_effective_system_instruction(db, req, conv.project_id)
        if artifact_intent:
            artifact_instr = build_artifact_system_instruction(
                artifact_intent,
                existing_artifact if artifact_intent.is_modification else None,
            )
            system_instruction = (
                f"{system_instruction}\n\n{artifact_instr}" if system_instruction else artifact_instr
            )

        supported = set(target.model.supported_parameters or [])
        temperature = req.temperature
        max_tokens = req.max_tokens
        if artifact_intent and max_tokens is None:
            max_tokens = 8192
        if req.reasoning_mode == "max":
            temperature = 0.5 if temperature is None else min(temperature, 0.5)
            max_tokens = max_tokens or 4096
        elif req.reasoning_mode == "ultra_max":
            temperature = 0.3 if temperature is None else min(temperature, 0.3)
            max_tokens = max_tokens or 8192
        if supported and "temperature" not in supported and target.model.provider_id == "openrouter":
            temperature = None
        if max_tokens is not None and target.model.context_length and max_tokens > target.model.context_length:
            max_tokens = min(max_tokens, max(256, target.model.context_length // 2))

        return ProviderCompletionRequest(
            model_id=target.model.model_id,
            messages=history,
            system_instruction=system_instruction,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format_json=req.response_format_json,
            stream=stream,
        )

    def _persist_assistant_message_and_usage(
        self,
        db: Session,
        conv: Conversation,
        target: RoutedTarget,
        content: str,
        usage: UsageMetadata,
        latency_ms: int,
        client_id: str,
        credits_charged: int = 0,
        error_message: Optional[str] = None,
        attachments: Optional[list[dict[str, Any]]] = None,
    ) -> Message:
        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=content,
            model_id=target.model.model_id,
            provider_id=target.model.provider_id,
            attachments=attachments,
            token_usage=usage.model_dump(),
            error_message=error_message,
        )
        conv.updated_at = datetime.now(timezone.utc)
        db.add(assistant_msg)

        ledger = UsageLedger(
            client_id=client_id,
            provider_id=target.model.provider_id,
            model_id=target.model.model_id,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens or (usage.prompt_tokens + usage.completion_tokens),
            credits_charged=credits_charged,
            latency_ms=latency_ms,
        )
        db.add(ledger)
        db.commit()
        db.refresh(assistant_msg)
        record_recently_used_model(db, target.model.provider_id, target.model.model_id)
        self.registry.record_latency(target.model.provider_id, latency_ms)
        return assistant_msg

    async def _run_image_generation_turn(
        self,
        db: Session,
        conv: Conversation,
        image_intent: ImageIntent,
        client_id: str,
        user: Optional[UserAccount],
        requested_model: Optional[str] = None,
    ) -> tuple[Message, ArtifactOut, str, str, int, int]:
        self.router.quota_guard.check_allowance(db, user=user)
        is_unlim = bool(user and (user.is_unlimited or user.is_owner))
        credits_charged = 0 if is_unlim else 500
        if user is not None:
            self.router.quota_guard.check_user_credits(db, user, credits_charged)

        started = time.monotonic()
        img_src: Optional[str] = None
        aspect_ratio = image_intent.aspect_ratio or "1:1"
        dimensions = image_intent.dimensions or "1024 × 1024"
        fallback_model = requested_model if requested_model and "atomic-image" in requested_model else "atomic-image-flux"
        model_id = fallback_model
        provider_id = "atomic-media"
        provider_name = "Atomic Media"

        replicate = self.registry.get_adapter("replicate")
        if isinstance(replicate, ReplicateAdapter) and replicate.is_configured():
            try:
                img_res = await replicate.generate_image(
                    prompt=image_intent.prompt,
                    aspect_ratio=image_intent.aspect_ratio,
                    dimensions=image_intent.dimensions,
                )
                img_src = img_res.image_src
                model_id = img_res.model_id
                provider_id = replicate.provider_id
                provider_name = replicate.provider_name
                aspect_ratio = img_res.aspect_ratio
                dimensions = img_res.dimensions
            except Exception:
                img_src = None

        if not img_src:
            media_adapter = self.registry.get_adapter("atomic-media")
            if not media_adapter:
                raise AppError(
                    code="image_provider_unconfigured",
                    message="No image generation provider available.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    retryable=True,
                )
            target_model = requested_model if requested_model and "atomic-image" in requested_model else "atomic-image-flux"
            mime_type, data_url = await media_adapter.generate_image(image_intent.prompt, model_id=target_model)
            img_src = data_url
            model_id = target_model
            provider_id = "atomic-media"
            provider_name = "Atomic Media"

        latency_ms = int((time.monotonic() - started) * 1000)

        content_text = f"Generated {dimensions} ({aspect_ratio}) image."

        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=content_text,
            model_id=model_id,
            provider_id=provider_id,
            token_usage=UsageMetadata().model_dump(),
        )
        conv.updated_at = datetime.now(timezone.utc)
        db.add(assistant_msg)
        db.add(
            UsageLedger(
                client_id=client_id,
                provider_id=provider_id,
                model_id=model_id,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                credits_charged=credits_charged,
                latency_ms=latency_ms,
            )
        )
        db.commit()
        db.refresh(assistant_msg)

        title_clean = _derive_title(image_intent.prompt)
        artifact_data = {
            "title": title_clean,
            "description": f"{dimensions} · {model_id}",
            "project_type": "image",
            "runtime_type": "image",
            "entry_file": "image.json",
            "files": [
                {
                    "path": "image.json",
                    "language": "json",
                    "content": json.dumps(
                        {
                            "src": img_src,
                            "aspect_ratio": aspect_ratio,
                            "dimensions": dimensions,
                            "model": model_id,
                            "prompt": image_intent.prompt,
                        },
                        ensure_ascii=False,
                    ),
                }
            ],
        }
        saved_artifact = save_artifact(
            db,
            conversation_id=conv.id,
            message_id=assistant_msg.id,
            artifact_data=artifact_data,
        )
        artifact_out = ArtifactOut.model_validate(saved_artifact)
        return assistant_msg, artifact_out, provider_name, model_id, credits_charged, latency_ms

    async def _run_video_generation_turn(
        self,
        db: Session,
        conv: Conversation,
        video_intent: VideoIntent,
        client_id: str,
        user: Optional[UserAccount],
    ) -> tuple[Message, ArtifactOut, str, str, int, int]:
        self.router.quota_guard.check_allowance(db, user=user)
        is_unlim = bool(user and (user.is_unlimited or user.is_owner))
        credits_charged = 0 if is_unlim else 1000
        if user is not None:
            self.router.quota_guard.check_user_credits(db, user, credits_charged)

        started = time.monotonic()
        vid_src: Optional[str] = None
        model_id = "atomic-video-ltx"
        provider_id = "atomic-media"
        provider_name = "Atomic Media"

        replicate = self.registry.get_adapter("replicate")
        if isinstance(replicate, ReplicateAdapter) and replicate.is_configured():
            try:
                vid_res = await replicate.generate_video(prompt=video_intent.prompt)
                vid_src = vid_res.video_src
                model_id = vid_res.model_id
                provider_id = replicate.provider_id
                provider_name = replicate.provider_name
            except Exception:
                vid_src = None

        if not vid_src:
            media_adapter = self.registry.get_adapter("atomic-media")
            if not media_adapter:
                raise AppError(
                    code="video_provider_unconfigured",
                    message="No video generation provider available.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    retryable=True,
                )
            mime_type, data_url = await media_adapter.generate_video(video_intent.prompt)
            vid_src = data_url
            model_id = "atomic-video-ltx"
            provider_id = "atomic-media"
            provider_name = "Atomic Media"

        latency_ms = int((time.monotonic() - started) * 1000)

        content_text = f"Generated video with {model_id}."

        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=content_text,
            model_id=model_id,
            provider_id=provider_id,
            token_usage=UsageMetadata().model_dump(),
        )
        conv.updated_at = datetime.now(timezone.utc)
        db.add(assistant_msg)
        db.add(
            UsageLedger(
                client_id=client_id,
                provider_id=provider_id,
                model_id=model_id,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                credits_charged=credits_charged,
                latency_ms=latency_ms,
            )
        )
        db.commit()
        db.refresh(assistant_msg)

        title_clean = _derive_title(video_intent.prompt)
        artifact_data = {
            "title": title_clean,
            "description": f"Video · {model_id}",
            "project_type": "video",
            "runtime_type": "video",
            "entry_file": "video.json",
            "files": [
                {
                    "path": "video.json",
                    "language": "json",
                    "content": json.dumps(
                        {
                            "src": vid_src,
                            "model": model_id,
                            "prompt": video_intent.prompt,
                        },
                        ensure_ascii=False,
                    ),
                }
            ],
        }
        saved_artifact = save_artifact(
            db,
            conversation_id=conv.id,
            message_id=assistant_msg.id,
            artifact_data=artifact_data,
        )
        artifact_out = ArtifactOut.model_validate(saved_artifact)
        return assistant_msg, artifact_out, provider_name, model_id, credits_charged, latency_ms

    async def complete_once(
        self,
        db: Session,
        req: ChatCompletionRequest,
        client_id: str = "anonymous",
        user: Optional[UserAccount] = None,
    ) -> ChatCompletionResponse:
        conv, _user_msg, history = self._prepare_conversation_and_history(db, req)
        latest_user_text = next(
            (m["content"] for m in reversed(history) if m.get("role") == "user"), ""
        )
        video_intent = detect_video_intent(latest_user_text)
        if video_intent:
            assistant_msg, artifact_out, provider_name, model_id, credits_charged, latency_ms = (
                await self._run_video_generation_turn(db, conv, video_intent, client_id, user)
            )
            return ChatCompletionResponse(
                conversation_id=conv.id,
                message_id=assistant_msg.id,
                provider_id=assistant_msg.provider_id,
                provider_name=provider_name,
                model_id=model_id,
                model_name=model_id.split("/")[-1],
                content=assistant_msg.content,
                usage=UsageMetadata(),
                latency_ms=latency_ms,
                credits_charged=credits_charged,
                auto_selected=False,
                artifact=artifact_out,
            )

        image_intent = detect_image_intent(latest_user_text)
        if image_intent:
            assistant_msg, artifact_out, provider_name, model_id, credits_charged, latency_ms = (
                await self._run_image_generation_turn(db, conv, image_intent, client_id, user, requested_model=req.model_id)
            )
            return ChatCompletionResponse(
                conversation_id=conv.id,
                message_id=assistant_msg.id,
                provider_id=assistant_msg.provider_id,
                provider_name=provider_name,
                model_id=model_id,
                model_name=model_id.split("/")[-1],
                content=assistant_msg.content,
                usage=UsageMetadata(),
                latency_ms=latency_ms,
                credits_charged=credits_charged,
                auto_selected=False,
                artifact=artifact_out,
            )

        existing_artifact = get_latest_conversation_artifact(db, conv.id)
        artifact_intent = detect_artifact_intent(
            latest_user_text,
            has_existing_artifact=bool(existing_artifact),
            existing_project_type=existing_artifact.project_type if existing_artifact else "website",
        )

        prompt_chars = sum(len(m.get("content", "")) for m in history)
        target = await self.router.resolve_and_guard(
            req, db, estimated_prompt_chars=prompt_chars, user=user
        )
        self._validate_capabilities(target, req, history)
        provider_req = self._build_provider_request(
            db,
            target,
            req,
            conv,
            history,
            stream=False,
            artifact_intent=artifact_intent,
            existing_artifact=existing_artifact,
        )

        started = time.monotonic()
        is_media = target.model.capabilities.image_generation or target.model.capabilities.video_generation
        attachments_out: Optional[list[dict[str, Any]]] = None

        if is_media:
            if target.model.capabilities.image_generation:
                mime_type, data_url = await target.adapter.generate_image(latest_user_text)
                final_content = f"Generated image for: **{latest_user_text}**"
                attachments_out = [{"name": "generated-image.jpg", "mime_type": mime_type, "data_url": data_url}]
            else:
                mime_type, data_url = await target.adapter.generate_video(latest_user_text)
                final_content = f"Generated video for: **{latest_user_text}**"
                attachments_out = [{"name": "generated-video.mp4", "mime_type": mime_type, "data_url": data_url}]
            result_usage = UsageMetadata(prompt_tokens=len(latest_user_text.split()), completion_tokens=1, total_tokens=len(latest_user_text.split()) + 1)
            artifact_data = None
        else:
            result = await target.adapter.create_completion(provider_req)
            final_content = result.content
            result_usage = result.usage
            artifact_data = None
            if artifact_intent:
                final_content, artifact_data = parse_artifact_response(
                    result.content,
                    default_project_type=artifact_intent.project_type,
                    fallback_title=conv.title,
                )

        latency_ms = int((time.monotonic() - started) * 1000)

        is_unlim = bool(user and (user.is_unlimited or user.is_owner))
        credits_charged = 0 if is_unlim else compute_effective_credits(target.model, req.reasoning_mode)

        assistant_msg = self._persist_assistant_message_and_usage(
            db,
            conv,
            target,
            final_content,
            result_usage,
            latency_ms,
            client_id,
            credits_charged=credits_charged,
            attachments=attachments_out,
        )
        artifact_out: Optional[ArtifactOut] = None
        if artifact_data:
            saved_artifact = save_artifact(
                db,
                conversation_id=conv.id,
                message_id=assistant_msg.id,
                artifact_data=artifact_data,
                parent_artifact=existing_artifact if (artifact_intent and artifact_intent.is_modification) else None,
            )
            artifact_out = ArtifactOut.model_validate(saved_artifact)

        return ChatCompletionResponse(
            conversation_id=conv.id,
            message_id=assistant_msg.id,
            provider_id=target.model.provider_id,
            provider_name=target.model.provider_name,
            model_id=target.model.model_id,
            model_name=target.model.model_name,
            content=final_content,
            usage=result_usage,
            latency_ms=latency_ms,
            credits_charged=credits_charged,
            auto_selected=target.auto_selected,
            auto_reason=target.auto_reason,
            artifact=artifact_out,
        )

    async def stream_events(
        self,
        db: Session,
        req: ChatCompletionRequest,
        client_id: str = "anonymous",
        user: Optional[UserAccount] = None,
    ) -> AsyncIterator[str]:
        try:
            conv, user_msg, history = self._prepare_conversation_and_history(db, req)
            latest_user_text = next(
                (m["content"] for m in reversed(history) if m.get("role") == "user"), ""
            )
            is_explicit_atomic_media = req.provider_id == "atomic-media"
            video_intent = None if is_explicit_atomic_media else detect_video_intent(latest_user_text)
            if video_intent:
                replicate = self.registry.get_adapter("replicate")
                use_replicate = isinstance(replicate, ReplicateAdapter) and replicate.is_configured()
                model_slug = (
                    getattr(replicate.settings, "replicate_video_model", None) or "minimax/video-01"
                ).strip() if use_replicate else "atomic-video-ltx"
                meta_prov_id = "replicate" if use_replicate else "atomic-media"
                meta_prov_name = replicate.provider_name if use_replicate else "Atomic Media"

                yield _sse_event(
                    "meta",
                    {
                        "conversation_id": conv.id,
                        "conversation_title": conv.title,
                        "user_message_id": user_msg.id if user_msg else None,
                        "provider_id": meta_prov_id,
                        "provider_name": meta_prov_name,
                        "model_id": model_slug,
                        "model_name": model_slug.split("/")[-1],
                        "auto_selected": False,
                    },
                )
                yield _sse_event(
                    "artifact_start",
                    {
                        "project_type": "video",
                        "stage": "Generating your video...",
                    },
                )
                assistant_msg, artifact_out, provider_name, model_id, credits_charged, latency_ms = (
                    await self._run_video_generation_turn(db, conv, video_intent, client_id, user)
                )
                artifact_dict = artifact_out.model_dump(mode="json")
                yield _sse_event("delta", {"text": assistant_msg.content})
                yield _sse_event("artifact_ready", artifact_dict)
                yield _sse_event(
                    "done",
                    {
                        "conversation_id": conv.id,
                        "message_id": assistant_msg.id,
                        "provider_id": assistant_msg.provider_id,
                        "provider_name": provider_name,
                        "model_id": model_id,
                        "model_name": model_id.split("/")[-1],
                        "usage": UsageMetadata().model_dump(),
                        "credits_charged": credits_charged,
                        "latency_ms": latency_ms,
                        "artifact": artifact_dict,
                    },
                )
                return

            image_intent = None if (is_explicit_atomic_media or video_intent) else detect_image_intent(latest_user_text)
            if image_intent:
                replicate = self.registry.get_adapter("replicate")
                use_replicate = isinstance(replicate, ReplicateAdapter) and replicate.is_configured()
                chosen_image_model = req.model_id if req.model_id and "atomic-image" in req.model_id else "atomic-image-flux"
                model_slug = (
                    replicate.settings.replicate_image_model or "black-forest-labs/flux-schnell"
                ).strip() if use_replicate else chosen_image_model
                meta_prov_id = "replicate" if use_replicate else "atomic-media"
                meta_prov_name = replicate.provider_name if use_replicate else "Atomic Media"

                yield _sse_event(
                    "meta",
                    {
                        "conversation_id": conv.id,
                        "conversation_title": conv.title,
                        "user_message_id": user_msg.id if user_msg else None,
                        "provider_id": meta_prov_id,
                        "provider_name": meta_prov_name,
                        "model_id": model_slug,
                        "model_name": model_slug.split("/")[-1],
                        "auto_selected": False,
                    },
                )
                yield _sse_event(
                    "artifact_start",
                    {
                        "project_type": "image",
                        "stage": f"Generating {image_intent.dimensions} image...",
                        "aspect_ratio": image_intent.aspect_ratio,
                        "dimensions": image_intent.dimensions,
                    },
                )
                assistant_msg, artifact_out, provider_name, model_id, credits_charged, latency_ms = (
                    await self._run_image_generation_turn(db, conv, image_intent, client_id, user, requested_model=req.model_id)
                )
                artifact_dict = artifact_out.model_dump(mode="json")
                yield _sse_event("delta", {"text": assistant_msg.content})
                yield _sse_event("artifact_ready", artifact_dict)
                yield _sse_event(
                    "done",
                    {
                        "conversation_id": conv.id,
                        "message_id": assistant_msg.id,
                        "provider_id": assistant_msg.provider_id,
                        "provider_name": provider_name,
                        "model_id": model_id,
                        "model_name": model_id.split("/")[-1],
                        "usage": UsageMetadata().model_dump(),
                        "credits_charged": credits_charged,
                        "latency_ms": latency_ms,
                        "artifact": artifact_dict,
                    },
                )
                return

            existing_artifact = get_latest_conversation_artifact(db, conv.id)
            artifact_intent = (
                None
                if req.provider_id == "atomic-media"
                else detect_artifact_intent(
                    latest_user_text,
                    has_existing_artifact=bool(existing_artifact),
                    existing_project_type=existing_artifact.project_type if existing_artifact else "website",
                )
            )
            prompt_chars = sum(len(m.get("content", "")) for m in history)
            target = await self.router.resolve_and_guard(
                req, db, estimated_prompt_chars=prompt_chars, user=user
            )
            self._validate_capabilities(target, req, history)
            provider_req = self._build_provider_request(
                db,
                target,
                req,
                conv,
                history,
                stream=True,
                artifact_intent=artifact_intent,
                existing_artifact=existing_artifact,
            )
        except AppError as exc:
            yield _sse_event("error", exc.to_dict()["error"])
            return

        is_unlim = bool(user and (user.is_unlimited or user.is_owner))
        credits_charged = 0 if is_unlim else compute_effective_credits(target.model, req.reasoning_mode)

        yield _sse_event(
            "meta",
            {
                "conversation_id": conv.id,
                "conversation_title": conv.title,
                "user_message_id": user_msg.id if user_msg else None,
                "provider_id": target.model.provider_id,
                "provider_name": target.model.provider_name,
                "model_id": target.model.model_id,
                "model_name": target.model.model_name,
                "auto_selected": target.auto_selected,
                "auto_reason": target.auto_reason,
            },
        )

        if artifact_intent:
            type_noun = (
                "game"
                if artifact_intent.project_type == "game"
                else "application"
                if artifact_intent.project_type == "application"
                else "website"
            )
            start_stage = (
                "Understanding game requirements..."
                if artifact_intent.project_type == "game"
                else f"Planning {type_noun} structure..."
            )
            yield _sse_event(
                "artifact_start",
                {
                    "project_type": artifact_intent.project_type,
                    "status": "planning",
                    "stage": start_stage,
                },
            )

        started = time.monotonic()
        accumulated: list[str] = []
        final_usage = UsageMetadata()
        stage_designing_sent = False
        stage_generating_sent = False
        stage_packaging_sent = False

        is_media = target.model.capabilities.image_generation or target.model.capabilities.video_generation
        if is_media:
            try:
                clean_prompt = latest_user_text.strip()
                for prefix in ("[image]", "[video]", "/image", "/video"):
                    if clean_prompt.lower().startswith(prefix):
                        clean_prompt = clean_prompt[len(prefix):].strip()
                        break
                title_clean = _derive_title(clean_prompt or latest_user_text)
                if target.model.capabilities.image_generation:
                    yield _sse_event(
                        "artifact_start",
                        {
                            "project_type": "image",
                            "stage": f"Generating 1024 × 1024 image with {target.model.model_name}...",
                            "aspect_ratio": "1:1",
                            "dimensions": "1024 × 1024",
                        },
                    )
                    mime_type, data_url = await target.adapter.generate_image(clean_prompt, model_id=target.model.model_id)
                    final_content = f"Generated image with **{target.model.model_name}** for: **{clean_prompt}**"
                    artifact_data = {
                        "title": title_clean,
                        "description": f"1024 × 1024 · {target.model.model_id}",
                        "project_type": "image",
                        "runtime_type": "image",
                        "entry_file": "image.json",
                        "files": [
                            {
                                "path": "image.json",
                                "language": "json",
                                "content": json.dumps(
                                    {
                                        "src": data_url,
                                        "aspect_ratio": "1:1",
                                        "dimensions": "1024 × 1024",
                                        "model": target.model.model_id,
                                        "prompt": clean_prompt,
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        ],
                    }
                else:
                    yield _sse_event(
                        "artifact_start",
                        {
                            "project_type": "video",
                            "stage": f"Generating video with {target.model.model_name}...",
                        },
                    )
                    mime_type, data_url = await target.adapter.generate_video(clean_prompt)
                    final_content = f"Generated video with **{target.model.model_name}** for: **{clean_prompt}**"
                    artifact_data = {
                        "title": title_clean,
                        "description": f"Video · {target.model.model_id}",
                        "project_type": "video",
                        "runtime_type": "video",
                        "entry_file": "video.json",
                        "files": [
                            {
                                "path": "video.json",
                                "language": "json",
                                "content": json.dumps(
                                    {
                                        "src": data_url,
                                        "model": target.model.model_id,
                                        "prompt": clean_prompt,
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        ],
                    }

                latency_ms = int((time.monotonic() - started) * 1000)
                media_usage = UsageMetadata(
                    prompt_tokens=len(clean_prompt.split()),
                    completion_tokens=1,
                    total_tokens=len(clean_prompt.split()) + 1,
                )
                assistant_msg = self._persist_assistant_message_and_usage(
                    db,
                    conv,
                    target,
                    final_content,
                    media_usage,
                    latency_ms,
                    client_id,
                    credits_charged=credits_charged,
                    attachments=None,
                )
                saved_artifact = save_artifact(
                    db,
                    conversation_id=conv.id,
                    message_id=assistant_msg.id,
                    artifact_data=artifact_data,
                )
                artifact_out = ArtifactOut.model_validate(saved_artifact)
                artifact_dict = artifact_out.model_dump(mode="json")
                yield _sse_event("artifact_ready", artifact_dict)
                yield _sse_event(
                    "done",
                    {
                        "conversation_id": conv.id,
                        "message_id": assistant_msg.id,
                        "provider_id": target.model.provider_id,
                        "provider_name": target.model.provider_name,
                        "model_id": target.model.model_id,
                        "model_name": target.model.model_name,
                        "usage": media_usage.model_dump(),
                        "credits_charged": credits_charged,
                        "latency_ms": latency_ms,
                        "artifact": artifact_dict,
                    },
                )
            except AppError as exc:
                yield _sse_event("error", exc.to_dict()["error"])
            except Exception:
                yield _sse_event(
                    "error",
                    {
                        "code": "media_generation_failed",
                        "message": "Media generation failed unexpectedly. Please try again.",
                        "provider_id": target.model.provider_id,
                        "retryable": True,
                    },
                )
            return

        try:
            async for chunk in target.adapter.stream_completion(provider_req):
                if chunk.delta_text:
                    accumulated.append(chunk.delta_text)
                    if artifact_intent:
                        joined_so_far = "".join(accumulated)
                        lower_so_far = joined_so_far.lower()
                        is_game = artifact_intent.project_type == "game"
                        if not stage_designing_sent and len(joined_so_far) > 20:
                            stage_designing_sent = True
                            yield _sse_event(
                                "artifact_stage",
                                {
                                    "status": "designing",
                                    "stage": "Designing the game..." if is_game else "Designing the interface...",
                                },
                            )
                        if not stage_generating_sent and (
                            "<atomic_artifact>" in lower_so_far
                            or "<!doctype" in lower_so_far
                            or "```html" in lower_so_far
                            or "<style" in lower_so_far
                            or "<canvas" in lower_so_far
                        ):
                            stage_generating_sent = True
                            yield _sse_event(
                                "artifact_stage",
                                {
                                    "status": "generating",
                                    "stage": (
                                        "Implementing gameplay & assets..."
                                        if is_game
                                        else "Writing HTML, CSS & JavaScript..."
                                    ),
                                },
                            )
                        if not stage_packaging_sent and (
                            "</atomic_artifact>" in lower_so_far
                            or "</html>" in lower_so_far
                        ):
                            stage_packaging_sent = True
                            yield _sse_event(
                                "artifact_stage",
                                {
                                    "status": "testing",
                                    "stage": "Testing the game..." if is_game else "Testing the result...",
                                },
                            )
                    else:
                        yield _sse_event("delta", {"text": chunk.delta_text})
                if chunk.usage:
                    final_usage = chunk.usage
                if chunk.done:
                    break

            latency_ms = int((time.monotonic() - started) * 1000)
            full_text = "".join(accumulated)
            artifact_out_dict: Optional[dict[str, Any]] = None

            if artifact_intent:
                clean_content, artifact_data = parse_artifact_response(
                    full_text,
                    default_project_type=artifact_intent.project_type,
                    fallback_title=conv.title,
                )
                if artifact_data:
                    assistant_msg = self._persist_assistant_message_and_usage(
                        db,
                        conv,
                        target,
                        clean_content,
                        final_usage,
                        latency_ms,
                        client_id,
                        credits_charged=credits_charged,
                    )
                    saved_artifact = save_artifact(
                        db,
                        conversation_id=conv.id,
                        message_id=assistant_msg.id,
                        artifact_data=artifact_data,
                        parent_artifact=existing_artifact if artifact_intent.is_modification else None,
                    )
                    artifact_out_dict = ArtifactOut.model_validate(saved_artifact).model_dump(mode="json")
                    yield _sse_event("delta", {"text": clean_content})
                    yield _sse_event("artifact_ready", artifact_out_dict)
                else:
                    err_msg = (
                        f"The model did not produce a valid {artifact_intent.project_type} preview. "
                        "Click Retry to regenerate."
                    )
                    self._persist_assistant_message_and_usage(
                        db,
                        conv,
                        target,
                        clean_content or err_msg,
                        final_usage,
                        latency_ms,
                        client_id,
                        credits_charged=0,
                        error_message=err_msg,
                    )
                    yield _sse_event(
                        "error",
                        {
                            "code": "artifact_generation_failed",
                            "message": err_msg,
                            "provider_id": target.model.provider_id,
                            "retryable": True,
                        },
                    )
                    return
            else:
                assistant_msg = self._persist_assistant_message_and_usage(
                    db,
                    conv,
                    target,
                    full_text,
                    final_usage,
                    latency_ms,
                    client_id,
                    credits_charged=credits_charged,
                )

            yield _sse_event(
                "done",
                {
                    "conversation_id": conv.id,
                    "message_id": assistant_msg.id,
                    "provider_id": target.model.provider_id,
                    "provider_name": target.model.provider_name,
                    "model_id": target.model.model_id,
                    "model_name": target.model.model_name,
                    "usage": final_usage.model_dump(),
                    "credits_charged": credits_charged,
                    "latency_ms": latency_ms,
                    "artifact": artifact_out_dict,
                },
            )
        except AppError as exc:
            if exc.code == "provider_rate_limited":
                self.registry.mark_provider_rate_limited(target.model.provider_id, exc.message)
            partial_text = "".join(accumulated)
            if partial_text:
                latency_ms = int((time.monotonic() - started) * 1000)
                self._persist_assistant_message_and_usage(
                    db,
                    conv,
                    target,
                    partial_text,
                    final_usage,
                    latency_ms,
                    client_id,
                    credits_charged=0,
                    error_message=exc.message,
                )
            yield _sse_event("error", exc.to_dict()["error"])
        except Exception:
            partial_text = "".join(accumulated)
            if partial_text:
                latency_ms = int((time.monotonic() - started) * 1000)
                self._persist_assistant_message_and_usage(
                    db,
                    conv,
                    target,
                    partial_text,
                    final_usage,
                    latency_ms,
                    client_id,
                    credits_charged=0,
                    error_message="Stream interrupted unexpectedly.",
                )
            yield _sse_event(
                "error",
                {
                    "code": "stream_interrupted",
                    "message": "The response stream was interrupted. You can retry or continue.",
                    "provider_id": target.model.provider_id,
                    "retryable": True,
                },
            )

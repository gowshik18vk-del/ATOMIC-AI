from datetime import datetime, timezone
from typing import Optional

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Conversation, Message, Project
from app.schemas.conversations import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    ConversationSearchHit,
    ConversationUpdate,
    MessageOut,
)


def _to_conversation_out(db: Session, conv: Conversation) -> ConversationOut:
    count = db.scalar(
        select(func.count(Message.id)).where(Message.conversation_id == conv.id)
    ) or 0
    last_msg = db.scalar(
        select(Message.content)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.desc())
        .limit(1)
    )
    preview = (last_msg[:120] + "...") if last_msg and len(last_msg) > 120 else last_msg
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        model_id=conv.model_id,
        provider_id=conv.provider_id,
        project_id=conv.project_id,
        is_archived=conv.is_archived,
        is_starred=conv.is_starred,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=int(count),
        last_message_preview=preview,
    )


def list_conversations(
    db: Session,
    archived: Optional[bool] = None,
    starred: Optional[bool] = None,
    project_id: Optional[str] = None,
    limit: int = 100,
) -> list[ConversationOut]:
    stmt = select(Conversation).order_by(Conversation.updated_at.desc()).limit(limit)
    if archived is not None:
        stmt = stmt.where(Conversation.is_archived == archived)
    if starred is not None:
        stmt = stmt.where(Conversation.is_starred == starred)
    if project_id is not None:
        stmt = stmt.where(Conversation.project_id == project_id)
    rows = db.scalars(stmt).all()
    return [_to_conversation_out(db, row) for row in rows]


def search_conversations(db: Session, query: str) -> list[ConversationSearchHit]:
    q = query.strip()
    if not q:
        return []
    pattern = f"%{q}%"
    matching_msg_conv_ids = select(Message.conversation_id).where(Message.content.ilike(pattern))
    convs = db.scalars(
        select(Conversation)
        .where(or_(Conversation.title.ilike(pattern), Conversation.id.in_(matching_msg_conv_ids)))
        .order_by(Conversation.updated_at.desc())
        .limit(50)
    ).all()

    hits: list[ConversationSearchHit] = []
    for conv in convs:
        snippet = db.scalar(
            select(Message.content)
            .where(Message.conversation_id == conv.id, Message.content.ilike(pattern))
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        if snippet and len(snippet) > 160:
            idx = snippet.lower().find(q.lower())
            start = max(0, idx - 50)
            snippet = ("..." if start > 0 else "") + snippet[start : start + 160] + "..."
        hits.append(
            ConversationSearchHit(
                conversation=_to_conversation_out(db, conv),
                matched_snippet=snippet,
            )
        )
    return hits


def create_conversation(db: Session, payload: ConversationCreate) -> ConversationOut:
    if payload.project_id:
        project = db.get(Project, payload.project_id)
        if not project:
            raise AppError(
                code="project_not_found",
                message="Target project does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
    conv = Conversation(
        title=payload.title.strip() or "New Chat",
        model_id=payload.model_id,
        provider_id=payload.provider_id,
        project_id=payload.project_id,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _to_conversation_out(db, conv)


def get_conversation_entity(db: Session, conversation_id: str) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise AppError(
            code="conversation_not_found",
            message="Conversation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return conv


def get_conversation_detail(db: Session, conversation_id: str) -> ConversationDetailOut:
    conv = get_conversation_entity(db, conversation_id)
    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
    ).all()
    base = _to_conversation_out(db, conv)
    return ConversationDetailOut(
        **base.model_dump(),
        messages=[MessageOut.model_validate(m) for m in messages],
    )


def update_conversation(
    db: Session, conversation_id: str, payload: ConversationUpdate
) -> ConversationOut:
    conv = get_conversation_entity(db, conversation_id)
    if payload.title is not None:
        conv.title = payload.title.strip() or conv.title
    if payload.model_id is not None:
        conv.model_id = payload.model_id
    if payload.provider_id is not None:
        conv.provider_id = payload.provider_id
    if payload.project_id is not None:
        if payload.project_id == "":
            conv.project_id = None
        else:
            project = db.get(Project, payload.project_id)
            if not project:
                raise AppError(
                    code="project_not_found",
                    message="Project not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            conv.project_id = payload.project_id
    if payload.is_archived is not None:
        conv.is_archived = payload.is_archived
    if payload.is_starred is not None:
        conv.is_starred = payload.is_starred
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conv)
    return _to_conversation_out(db, conv)


def delete_conversation(db: Session, conversation_id: str) -> None:
    conv = get_conversation_entity(db, conversation_id)
    db.delete(conv)
    db.commit()


def clear_conversation_messages(db: Session, conversation_id: str) -> ConversationDetailOut:
    conv = get_conversation_entity(db, conversation_id)
    msgs = db.scalars(select(Message).where(Message.conversation_id == conv.id)).all()
    for msg in msgs:
        db.delete(msg)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    return get_conversation_detail(db, conversation_id)


def list_messages(db: Session, conversation_id: str) -> list[MessageOut]:
    get_conversation_entity(db, conversation_id)
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    ).all()
    return [MessageOut.model_validate(m) for m in rows]


def update_message(db: Session, conversation_id: str, message_id: str, content: str) -> MessageOut:
    get_conversation_entity(db, conversation_id)
    msg = db.get(Message, message_id)
    if not msg or msg.conversation_id != conversation_id:
        raise AppError(
            code="message_not_found",
            message="Message not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    msg.content = content
    db.commit()
    db.refresh(msg)
    return MessageOut.model_validate(msg)


def export_conversation(db: Session, conversation_id: str) -> dict:
    detail = get_conversation_detail(db, conversation_id)
    return detail.model_dump(mode="json")

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.conversations import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    ConversationSearchHit,
    ConversationUpdate,
    MessageOut,
    MessageUpdate,
)
from app.services import conversation_service

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    archived: Optional[bool] = Query(default=None),
    starred: Optional[bool] = Query(default=None),
    project_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ConversationOut]:
    return conversation_service.list_conversations(
        db, archived=archived, starred=starred, project_id=project_id
    )


@router.get("/search", response_model=list[ConversationSearchHit])
def search_conversations(
    q: str = Query(default="", max_length=200),
    db: Session = Depends(get_db),
) -> list[ConversationSearchHit]:
    return conversation_service.search_conversations(db, q)


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
) -> ConversationOut:
    return conversation_service.create_conversation(db, payload)


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    return conversation_service.get_conversation_detail(db, conversation_id)


@router.patch("/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    db: Session = Depends(get_db),
) -> ConversationOut:
    return conversation_service.update_conversation(db, conversation_id, payload)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> Response:
    conversation_service.delete_conversation(db, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{conversation_id}/clear", response_model=ConversationDetailOut)
def clear_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    return conversation_service.clear_conversation_messages(db, conversation_id)


@router.get("/{conversation_id}/export")
def export_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> dict:
    return conversation_service.export_conversation(db, conversation_id)


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
def get_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> list[MessageOut]:
    return conversation_service.list_messages(db, conversation_id)


@router.patch("/{conversation_id}/messages/{message_id}", response_model=MessageOut)
def edit_message(
    conversation_id: str,
    message_id: str,
    payload: MessageUpdate,
    db: Session = Depends(get_db),
) -> MessageOut:
    return conversation_service.update_message(db, conversation_id, message_id, payload.content)

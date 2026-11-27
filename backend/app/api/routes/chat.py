from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import enforce_rate_limit, get_chat_service, get_current_user
from app.db.models import UserAccount
from app.db.session import get_db
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post(
    "/completions",
    response_model=ChatCompletionResponse,
    dependencies=[Depends(enforce_rate_limit)],
)
async def chat_completions(
    payload: ChatCompletionRequest,
    db: Session = Depends(get_db),
    chat_service: ChatService = Depends(get_chat_service),
    user: UserAccount = Depends(get_current_user),
):
    if payload.stream:
        return StreamingResponse(
            chat_service.stream_events(db=db, req=payload, client_id=user.id, user=user),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    return await chat_service.complete_once(db=db, req=payload, client_id=user.id, user=user)

from typing import Optional

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import rate_limiter, verify_owner_admin
from app.db.models import UserAccount
from app.db.session import get_db
from app.providers.registry import ModelRegistry
from app.providers.router import ProviderRouter
from app.services.auth_service import resolve_user_from_request
from app.services.chat_service import ChatService


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_registry(request: Request) -> ModelRegistry:
    return request.app.state.registry


def get_router(request: Request) -> ProviderRouter:
    return request.app.state.provider_router


def get_chat_service(request: Request) -> ChatService:
    return request.app.state.chat_service


def get_client_id(
    request: Request,
    x_client_id: Optional[str] = Header(default=None, alias="X-Client-Id"),
) -> str:
    if x_client_id and x_client_id.strip():
        return x_client_id.strip()[:120]
    if request.client and request.client.host:
        return request.client.host
    return "anonymous"


def enforce_rate_limit(
    client_id: str = Depends(get_client_id),
    settings: Settings = Depends(get_app_settings),
) -> None:
    rate_limiter.check(client_id, settings.rate_limit_rpm)


def require_owner_admin(
    x_owner_token: Optional[str] = Header(default=None, alias="X-Owner-Token"),
    settings: Settings = Depends(get_app_settings),
) -> None:
    verify_owner_admin(x_owner_token, settings)


def get_current_user(
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    client_id: str = Depends(get_client_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> UserAccount:
    return resolve_user_from_request(db, settings, authorization, client_id)

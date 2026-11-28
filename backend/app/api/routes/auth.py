from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_client_id, get_current_user
from app.core.config import Settings
from app.db.models import UserAccount
from app.db.session import get_db
from app.schemas.auth import (
    AuthSessionResponse,
    AuthStatusOut,
    FirebaseLoginRequest,
    OwnerLoginRequest,
    ReferralApplyRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=AuthStatusOut)
def get_me(
    user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthStatusOut:
    return auth_service.to_auth_status(db, user, settings)


@router.post("/firebase", response_model=AuthSessionResponse)
async def firebase_login(
    payload: FirebaseLoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    client_id: str = Depends(get_client_id),
) -> AuthSessionResponse:
    token, user = await auth_service.login_with_firebase(
        db, settings, payload.id_token, client_id
    )
    return AuthSessionResponse(
        token=token,
        user=auth_service.to_auth_status(db, user, settings),
    )


@router.post("/owner", response_model=AuthSessionResponse)
def owner_login(
    payload: OwnerLoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthSessionResponse:
    token, user = auth_service.login_as_owner(
        db, settings, payload.token, email=payload.email, name=payload.name
    )
    return AuthSessionResponse(
        token=token,
        user=auth_service.to_auth_status(db, user, settings),
    )


@router.post("/referral", response_model=AuthStatusOut)
def redeem_referral(
    payload: ReferralApplyRequest,
    user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthStatusOut:
    updated = auth_service.apply_referral_code(db, settings, user, payload.code)
    return auth_service.to_auth_status(db, updated, settings)

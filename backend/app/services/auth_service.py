import hmac
import secrets
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import create_session_token, verify_session_token
from app.db.models import UsageLedger, UserAccount
from app.schemas.auth import AuthStatusOut


def _generate_referral_code() -> str:
    return f"ATOMIC-{secrets.token_hex(3).upper()}"


def ensure_owner_referral_account(db: Session, settings: Settings) -> UserAccount:
    owner_id = "owner-primary"
    acct = db.get(UserAccount, owner_id)
    if not acct:
        email = (settings.owner_email or "").strip().lower() or None
        if email:
            existing_by_email = db.scalar(select(UserAccount).where(UserAccount.email == email))
            if existing_by_email:
                existing_by_email.is_owner = True
                existing_by_email.is_unlimited = True
                db.commit()
                db.refresh(existing_by_email)
                return existing_by_email

        acct = UserAccount(
            id=owner_id,
            email=email,
            name="Workspace Owner",
            auth_provider="owner",
            is_owner=True,
            is_unlimited=True,
            daily_credit_limit=settings.referral_daily_credits,
            referral_code=settings.owner_referral_code.strip().upper() or "ATOMIC-10K",
        )
        db.add(acct)
        db.commit()
        db.refresh(acct)
    return acct


def get_or_create_guest_account(db: Session, client_id: str, settings: Settings) -> UserAccount:
    safe_id = (client_id or "anonymous").strip()[:120] or "anonymous"
    acct = db.get(UserAccount, safe_id)
    if not acct:
        code = _generate_referral_code()
        while db.scalar(select(UserAccount).where(UserAccount.referral_code == code)):
            code = _generate_referral_code()
        acct = UserAccount(
            id=safe_id,
            name="Guest User",
            auth_provider="guest",
            is_owner=False,
            is_unlimited=False,
            daily_credit_limit=settings.default_daily_credits,
            referral_code=code,
        )
        db.add(acct)
        db.commit()
        db.refresh(acct)
    return acct


def resolve_user_from_request(
    db: Session,
    settings: Settings,
    auth_header: Optional[str],
    client_id: str,
) -> UserAccount:
    ensure_owner_referral_account(db, settings)
    if auth_header and auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        user_id = verify_session_token(token, settings.auth_secret)
        if user_id:
            acct = db.get(UserAccount, user_id)
            if acct:
                return acct
    return get_or_create_guest_account(db, client_id, settings)


def get_credits_used_today(db: Session, user_id: str) -> int:
    now = datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    used = db.scalar(
        select(func.coalesce(func.sum(UsageLedger.credits_charged), 0)).where(
            UsageLedger.client_id == user_id,
            UsageLedger.created_at >= day_start,
        )
    )
    return int(used or 0)


def to_auth_status(db: Session, user: UserAccount, settings: Settings) -> AuthStatusOut:
    used = get_credits_used_today(db, user.id)
    is_unlim = bool(user.is_unlimited or user.is_owner)
    remaining = None if is_unlim else max(0, user.daily_credit_limit - used)
    client_id = (settings.google_client_id or "").strip()
    return AuthStatusOut(
        user_id=user.id,
        name=user.name,
        email=user.email,
        avatar_url=user.avatar_url,
        auth_provider=user.auth_provider,
        is_owner=user.is_owner,
        is_unlimited=is_unlim,
        daily_credit_limit=user.daily_credit_limit,
        credits_used_today=used,
        credits_remaining_today=remaining,
        referral_code=user.referral_code,
        referred_by_code=user.referred_by_code,
        google_login_enabled=bool(client_id),
        google_client_id=client_id or None,
    )


async def login_with_google(
    db: Session,
    settings: Settings,
    credential: str,
    guest_client_id: str,
) -> tuple[str, UserAccount]:
    if not (settings.google_client_id or "").strip():
        raise AppError(
            code="google_login_not_configured",
            message="Google login is not configured on the server yet (missing GOOGLE_CLIENT_ID).",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": credential},
            )
    except Exception as exc:
        raise AppError(
            code="google_auth_network_error",
            message="Could not reach Google authentication service.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc

    if resp.status_code != 200:
        raise AppError(
            code="invalid_google_token",
            message="Google sign-in token verification failed.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    info = resp.json()
    aud = str(info.get("aud") or "")
    if aud != settings.google_client_id.strip():
        raise AppError(
            code="google_audience_mismatch",
            message="Google token audience does not match this application.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    email = str(info.get("email") or "").strip().lower()
    sub = str(info.get("sub") or "").strip()
    if not email or not sub or str(info.get("email_verified")).lower() != "true":
        raise AppError(
            code="unverified_google_email",
            message="A verified Google email address is required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    name = str(info.get("name") or email.split("@")[0]).strip()
    avatar = str(info.get("picture") or "").strip() or None
    owner_email = (settings.owner_email or "").strip().lower()
    is_owner = bool(owner_email and hmac.compare_digest(email, owner_email))

    user_id = "owner-primary" if is_owner else f"google:{sub}"
    acct = db.get(UserAccount, user_id) or db.scalar(select(UserAccount).where(UserAccount.email == email))

    guest = db.get(UserAccount, guest_client_id)
    inherited_ref = guest.referred_by_code if guest and guest.referred_by_code else None
    inherited_limit = (
        max(settings.default_daily_credits, guest.daily_credit_limit)
        if guest
        else settings.default_daily_credits
    )

    if not acct:
        code = settings.owner_referral_code if is_owner else _generate_referral_code()
        acct = UserAccount(
            id=user_id,
            email=email,
            name=name,
            avatar_url=avatar,
            auth_provider="google",
            is_owner=is_owner,
            is_unlimited=is_owner,
            daily_credit_limit=inherited_limit,
            referral_code=code,
            referred_by_code=inherited_ref,
        )
        db.add(acct)
    else:
        acct.email = email
        acct.name = name
        acct.avatar_url = avatar
        acct.auth_provider = "google"
        if is_owner:
            acct.is_owner = True
            acct.is_unlimited = True
        elif inherited_limit > acct.daily_credit_limit:
            acct.daily_credit_limit = inherited_limit
            acct.referred_by_code = acct.referred_by_code or inherited_ref
        acct.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(acct)
    session_token = create_session_token(acct.id, settings.auth_secret)
    return session_token, acct


def login_as_owner(
    db: Session,
    settings: Settings,
    token: str,
    email: Optional[str] = None,
    name: Optional[str] = None,
) -> tuple[str, UserAccount]:
    configured = (settings.owner_admin_token or "").strip()
    if not configured or not hmac.compare_digest(token.strip(), configured):
        raise AppError(
            code="invalid_owner_token",
            message="Invalid owner credential.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    acct = ensure_owner_referral_account(db, settings)
    if email:
        acct.email = email.strip().lower()
    if name:
        acct.name = name.strip()
    acct.is_owner = True
    acct.is_unlimited = True
    acct.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(acct)
    return create_session_token(acct.id, settings.auth_secret), acct


def apply_referral_code(
    db: Session,
    settings: Settings,
    user: UserAccount,
    raw_code: str,
) -> UserAccount:
    ensure_owner_referral_account(db, settings)
    code = raw_code.strip().upper()
    if not code:
        raise AppError(
            code="invalid_referral",
            message="Please enter a referral code.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if code == user.referral_code.upper():
        raise AppError(
            code="self_referral",
            message="You cannot apply your own referral code.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    referrer = db.scalar(select(UserAccount).where(UserAccount.referral_code == code))
    if not referrer:
        raise AppError(
            code="referral_not_found",
            message="Referral code not found. Check the code and try again.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if user.referred_by_code and user.daily_credit_limit >= settings.referral_daily_credits:
        return user

    user.referred_by_code = code
    user.daily_credit_limit = max(user.daily_credit_limit, settings.referral_daily_credits)
    user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    return user


def login_or_register_direct(
    db: Session,
    settings: Settings,
    email: str,
    name: Optional[str] = None,
    guest_client_id: str = "anonymous",
) -> tuple[str, UserAccount]:
    ensure_owner_referral_account(db, settings)
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise AppError(
            code="invalid_email",
            message="Please provide a valid email address.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    is_owner_match = bool(
        settings.owner_email and settings.owner_email.strip().lower() == clean_email
    )

    existing = db.scalar(select(UserAccount).where(UserAccount.email == clean_email))
    if existing:
        if is_owner_match and not existing.is_owner:
            existing.is_owner = True
            existing.is_unlimited = True
            db.commit()
            db.refresh(existing)
        token = create_session_token(existing.id, settings.auth_secret)
        return token, existing

    display_name = (name or "").strip()
    if not display_name:
        display_name = clean_email.split("@")[0].replace(".", " ").title()

    code = _generate_referral_code()
    while db.scalar(select(UserAccount).where(UserAccount.referral_code == code)):
        code = _generate_referral_code()

    guest_acct = db.get(UserAccount, guest_client_id) if guest_client_id else None
    daily_limit = (
        guest_acct.daily_credit_limit
        if guest_acct and guest_acct.daily_credit_limit > settings.default_daily_credits
        else settings.default_daily_credits
    )
    referred_by = guest_acct.referred_by_code if guest_acct else None

    user_id = f"usr_{secrets.token_hex(8)}"
    new_user = UserAccount(
        id=user_id,
        email=clean_email,
        name=display_name,
        auth_provider="email",
        is_owner=is_owner_match,
        is_unlimited=is_owner_match,
        daily_credit_limit=daily_limit,
        referral_code=code,
        referred_by_code=referred_by,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    token = create_session_token(new_user.id, settings.auth_secret)
    return token, new_user

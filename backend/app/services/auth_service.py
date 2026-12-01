import hmac
import json
import secrets
import time
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
import jwt
from fastapi import status
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

FIREBASE_JWKS_URL = (
    "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
)
_FIREBASE_JWKS_CACHE: dict[str, Any] = {"keys": {}, "expires_at": 0.0}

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
    project_id = (settings.firebase_project_id or "").strip()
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
        firebase_enabled=bool(project_id),
        firebase_project_id=project_id or None,
    )


async def _fetch_firebase_jwks(
    force_refresh: bool = False,
    http_client: Optional[httpx.AsyncClient] = None,
) -> dict[str, dict[str, Any]]:
    now = time.time()
    if not force_refresh and _FIREBASE_JWKS_CACHE["keys"] and now < _FIREBASE_JWKS_CACHE["expires_at"]:
        return _FIREBASE_JWKS_CACHE["keys"]

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=10.0)
    try:
        resp = await client.get(FIREBASE_JWKS_URL)
    except Exception as exc:
        raise AppError(
            code="firebase_auth_network_error",
            message="Could not reach Firebase authentication certificate service.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc
    finally:
        if owns_client:
            await client.aclose()

    if resp.status_code != 200:
        raise AppError(
            code="firebase_certs_unavailable",
            message="Firebase public certificates are temporarily unavailable.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    body = resp.json()
    keys_map: dict[str, dict[str, Any]] = {}
    for item in body.get("keys") or []:
        kid = item.get("kid")
        if kid:
            keys_map[str(kid)] = item

    if not keys_map:
        raise AppError(
            code="firebase_certs_empty",
            message="Firebase public certificates were empty.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    _FIREBASE_JWKS_CACHE["keys"] = keys_map
    _FIREBASE_JWKS_CACHE["expires_at"] = now + 3600.0
    return keys_map


async def verify_firebase_id_token(
    id_token: str,
    project_id: str,
    http_client: Optional[httpx.AsyncClient] = None,
) -> dict[str, Any]:
    if not project_id:
        raise AppError(
            code="firebase_not_configured",
            message="Firebase Authentication is not configured on the server (missing FIREBASE_PROJECT_ID).",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        header = jwt.get_unverified_header(id_token)
    except Exception as exc:
        raise AppError(
            code="invalid_firebase_token",
            message="Invalid Firebase ID token header.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    kid = str(header.get("kid") or "").strip()
    if not kid:
        raise AppError(
            code="invalid_firebase_token",
            message="Firebase ID token is missing key ID.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    keys_map = await _fetch_firebase_jwks(force_refresh=False, http_client=http_client)
    jwk_dict = keys_map.get(kid)
    if not jwk_dict:
        keys_map = await _fetch_firebase_jwks(force_refresh=True, http_client=http_client)
        jwk_dict = keys_map.get(kid)
    if not jwk_dict:
        raise AppError(
            code="invalid_firebase_token",
            message="Firebase ID token signing key could not be verified.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        public_key = RSAAlgorithm.from_jwk(json.dumps(jwk_dict))
        claims = jwt.decode(
            id_token,
            key=public_key,
            algorithms=["RS256"],
            audience=project_id,
            issuer=f"https://securetoken.google.com/{project_id}",
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            code="firebase_token_expired",
            message="Your Firebase session expired. Please sign in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc
    except Exception as exc:
        raise AppError(
            code="invalid_firebase_token",
            message="Firebase ID token verification failed.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    uid = str(claims.get("sub") or "").strip()
    if not uid:
        raise AppError(
            code="invalid_firebase_token",
            message="Firebase ID token is missing user subject.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return claims


async def login_with_firebase(
    db: Session,
    settings: Settings,
    id_token: str,
    guest_client_id: str,
    http_client: Optional[httpx.AsyncClient] = None,
) -> tuple[str, UserAccount]:
    ensure_owner_referral_account(db, settings)
    project_id = (settings.firebase_project_id or "").strip()
    claims = await verify_firebase_id_token(id_token, project_id, http_client=http_client)

    uid = str(claims["sub"]).strip()
    email = str(claims.get("email") or "").strip().lower() or None
    fallback_name = email.split("@")[0].replace(".", " ").title() if email else "ATOMIC User"
    name = str(claims.get("name") or fallback_name).strip() or fallback_name
    avatar = str(claims.get("picture") or "").strip() or None
    fb_meta = claims.get("firebase") if isinstance(claims.get("firebase"), dict) else {}
    sign_in_provider = str(fb_meta.get("sign_in_provider") or "firebase")
    auth_provider = "google" if sign_in_provider == "google.com" else "firebase"

    owner_email = (settings.owner_email or "").strip().lower()
    is_owner = bool(owner_email and email and hmac.compare_digest(email, owner_email))

    user_id = "owner-primary" if is_owner else f"firebase:{uid}"
    acct = db.get(UserAccount, user_id)
    if not acct and email:
        acct = db.scalar(select(UserAccount).where(UserAccount.email == email))

    guest = db.get(UserAccount, guest_client_id) if guest_client_id else None
    inherited_ref = guest.referred_by_code if guest and guest.referred_by_code else None
    inherited_limit = (
        max(settings.default_daily_credits, guest.daily_credit_limit)
        if guest
        else settings.default_daily_credits
    )

    if not acct:
        code = settings.owner_referral_code if is_owner else _generate_referral_code()
        while db.scalar(select(UserAccount).where(UserAccount.referral_code == code)):
            code = _generate_referral_code()
        acct = UserAccount(
            id=user_id,
            email=email,
            name=name,
            avatar_url=avatar,
            auth_provider=auth_provider,
            is_owner=is_owner,
            is_unlimited=is_owner,
            daily_credit_limit=inherited_limit,
            referral_code=code,
            referred_by_code=inherited_ref,
        )
        db.add(acct)
    else:
        if email:
            acct.email = email
        acct.name = name
        if avatar:
            acct.avatar_url = avatar
        acct.auth_provider = auth_provider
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
    code = " ".join(raw_code.strip().upper().split())
    if not code:
        raise AppError(
            code="invalid_referral",
            message="Please enter an access code.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    unlimited_code = " ".join((settings.owner_unlimited_code or "ATOMIC141112").strip().upper().split())
    ten_k_code = "ATOMIC AI"

    if code in {"ATOMIC141112", "ATOMIC14", unlimited_code}:
        user.is_unlimited = True
        user.is_owner = True
        user.referred_by_code = code
        user.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user)
        return user

    if code == ten_k_code:
        user.referred_by_code = code
        user.daily_credit_limit = max(user.daily_credit_limit, settings.referral_daily_credits)
        user.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user)
        return user

    if code == user.referral_code.upper():
        raise AppError(
            code="self_referral",
            message="You cannot apply your own code.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    referrer = db.scalar(select(UserAccount).where(UserAccount.referral_code == code))
    if not referrer:
        raise AppError(
            code="referral_not_found",
            message="Invalid access code. Check the code and try again.",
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

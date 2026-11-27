from typing import Optional

from pydantic import BaseModel, Field


class AuthStatusOut(BaseModel):
    user_id: str
    name: str
    email: Optional[str] = None
    avatar_url: Optional[str] = None
    auth_provider: str
    is_owner: bool
    is_unlimited: bool
    daily_credit_limit: int
    credits_used_today: int
    credits_remaining_today: Optional[int] = None
    referral_code: str
    referred_by_code: Optional[str] = None
    google_login_enabled: bool = False
    google_client_id: Optional[str] = None


class AuthSessionResponse(BaseModel):
    token: str
    user: AuthStatusOut


class DirectLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    name: Optional[str] = Field(default=None, max_length=160)
    password: Optional[str] = Field(default=None, max_length=120)


class GoogleLoginRequest(BaseModel):
    credential: str = Field(..., min_length=10, max_length=8192)


class OwnerLoginRequest(BaseModel):
    token: str = Field(..., min_length=4, max_length=512)
    email: Optional[str] = Field(default=None, max_length=255)
    name: Optional[str] = Field(default=None, max_length=160)


class ReferralApplyRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=32)

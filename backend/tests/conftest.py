import json
import time
from collections.abc import Generator

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import rate_limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.services import auth_service

_TEST_RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_TEST_PUBLIC_JWK = json.loads(RSAAlgorithm.to_jwk(_TEST_RSA_KEY.public_key()))
_TEST_PUBLIC_JWK["kid"] = "test-firebase-kid"
_TEST_PUBLIC_JWK["use"] = "sig"
_TEST_PUBLIC_JWK["alg"] = "RS256"


def make_firebase_id_token(
    sub: str = "firebase-uid-123",
    email: str = "user@example.com",
    name: str = "Firebase User",
    provider: str = "google.com",
    project_id: str = "atomic-ai-fafdc",
) -> str:
    """Seed the in-memory JWKS cache with our test RSA key and mint a valid Firebase ID token."""
    auth_service._FIREBASE_JWKS_CACHE["keys"] = {"test-firebase-kid": _TEST_PUBLIC_JWK}
    auth_service._FIREBASE_JWKS_CACHE["expires_at"] = time.time() + 3600.0
    now = int(time.time())
    payload = {
        "iss": f"https://securetoken.google.com/{project_id}",
        "aud": project_id,
        "auth_time": now,
        "user_id": sub,
        "sub": sub,
        "iat": now,
        "exp": now + 3600,
        "email": email,
        "email_verified": True,
        "name": name,
        "firebase": {"sign_in_provider": provider},
    }
    return jwt.encode(
        payload,
        _TEST_RSA_KEY,
        algorithm="RS256",
        headers={"kid": "test-firebase-kid"},
    )


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        database_url="sqlite:///:memory:",
        owner_admin_token="owner-secret-token-123",
        openrouter_api_key="sk-or-v1-test-secret-openrouter",
        gemini_api_key="AIzaTestGeminiSecretKey123456",
        nvidia_api_key="nvapi-test-secret-nvidia",
        groq_api_key="gsk_test_secret_groq",
        cerebras_api_key="csk-test-secret-cerebras",
        gemini_billing_enabled=False,
        nvidia_free_tier_verified=False,
        cerebras_free_tier_verified=False,
        gemini_verified_free_models="gemini-3.8-flash,gemini-3-flash-preview,gemini-3.1-flash-lite-preview,gemma-4-31b-it,gemma-4-26b-a4b-it",
        verify_models_on_refresh=False,
        daily_request_limit=50,
        monthly_request_limit=500,
    )


@pytest.fixture()
def db_session(tmp_path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_atomic.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def api_client(test_settings: Settings, db_session: Session) -> Generator[TestClient, None, None]:
    rate_limiter.reset()
    app = create_app(test_settings)

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client


def make_mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def sse_bytes(events: list[str]) -> bytes:
    return "".join(f"data: {e}\n\n" for e in events).encode("utf-8")


def json_response(status_code: int, payload: dict) -> httpx.Response:
    return httpx.Response(
        status_code=status_code,
        content=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

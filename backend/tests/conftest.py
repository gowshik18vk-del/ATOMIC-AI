import json
from collections.abc import Generator

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import rate_limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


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

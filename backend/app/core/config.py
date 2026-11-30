from functools import lru_cache
import os
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application and multi-provider gateway settings loaded from environment."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "ATOMIC AI"
    app_env: str = "development"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://localhost:8001"
    database_url: str = "sqlite:///./atomic_ai.db"

    # Security & Rate Limiting
    owner_admin_token: str = ""
    owner_email: str = ""
    auth_secret: str = "atomic-ai-dev-session-secret-change-in-prod"
    firebase_project_id: str = "atomic-apex"
    rate_limit_rpm: int = Field(default=60, ge=1)
    max_request_bytes: int = Field(default=2 * 1024 * 1024, ge=1024)

    # Credit & Referral System
    default_daily_credits: int = Field(default=5000, ge=100)
    referral_daily_credits: int = Field(default=10000, ge=100)
    owner_referral_code: str = "ATOMIC-10K"

    # Zero-cost gateway usage caps
    daily_request_limit: int = Field(default=500, ge=1)
    monthly_request_limit: int = Field(default=10000, ge=1)
    daily_token_limit: int = Field(default=1_000_000, ge=1)
    monthly_token_limit: int = Field(default=20_000_000, ge=1)

    # Owner-managed provider API keys (strictly server-side)
    openrouter_api_key: str = ""
    gemini_api_key: str = ""
    nvidia_api_key: str = ""
    groq_api_key: str = ""
    cerebras_api_key: str = ""
    replicate_api_key: str = ""

    # Free-tier entitlement & policy flags
    gemini_billing_enabled: bool = False
    gemini_verified_free_models: str = (
        "gemini-3.8-flash,gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash,"
        "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3-flash-preview,"
        "gemini-3.1-flash-lite-preview,gemini-flash-latest,gemini-flash-lite-latest,"
        "gemma-4-31b-it,gemma-4-26b-a4b-it"
    )

    groq_free_tier_enabled: bool = True
    groq_verified_free_models: str = (
        "llama-3.3-70b-versatile,llama-3.1-8b-instant,"
        "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3-32b"
    )

    nvidia_free_tier_verified: bool = False
    nvidia_verified_free_models: str = ""

    cerebras_free_tier_verified: bool = False
    cerebras_verified_free_models: str = ""

    replicate_free_tier_verified: bool = False
    replicate_verified_free_models: str = ""
    replicate_image_model: str = "black-forest-labs/flux-schnell"
    replicate_video_model: str = "minimax/video-01"

    # Gateway timing, verification & cache
    verify_models_on_refresh: bool = True
    model_cache_ttl_seconds: int = Field(default=300, ge=10)
    request_timeout_seconds: float = Field(default=60.0, ge=5.0)

    @model_validator(mode="after")
    def _configure_database_url(self) -> "Settings":
        # Vercel's filesystem is read-only outside /tmp
        if os.environ.get("VERCEL") and self.database_url == "sqlite:///./atomic_ai.db":
            self.database_url = "sqlite:////tmp/atomic_ai.db"
        # Normalize standard PostgreSQL URLs to use installed psycopg (v3) driver
        if self.database_url.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgres://"):]
        elif self.database_url.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgresql://"):]
        return self

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        if os.environ.get("VERCEL"):
            for env_key in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
                host = (os.environ.get(env_key) or "").strip()
                if host:
                    origin = host if host.startswith(("http://", "https://")) else f"https://{host}"
                    if origin not in origins:
                        origins.append(origin)
        return origins

    @staticmethod
    def parse_csv_set(raw: str) -> set[str]:
        return {item.strip() for item in raw.split(",") if item.strip()}

    def get_provider_key(self, provider_id: str) -> str:
        mapping = {
            "openrouter": self.openrouter_api_key,
            "gemini": self.gemini_api_key,
            "nvidia": self.nvidia_api_key,
            "groq": self.groq_api_key,
            "cerebras": self.cerebras_api_key,
            "replicate": self.replicate_api_key,
        }
        return (mapping.get(provider_id) or "").strip()

    def configured_secrets(self) -> list[str]:
        secrets = [
            self.openrouter_api_key,
            self.gemini_api_key,
            self.nvidia_api_key,
            self.groq_api_key,
            self.cerebras_api_key,
            self.replicate_api_key,
            self.owner_admin_token,
            self.auth_secret,
        ]
        return [s.strip() for s in secrets if s and len(s.strip()) >= 6]


@lru_cache
def get_settings() -> Settings:
    return Settings()

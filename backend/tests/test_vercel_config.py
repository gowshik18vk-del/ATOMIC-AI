import json
from pathlib import Path

from app.core.config import Settings
from app.main import app


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_vercel_json_services_and_routing():
    cfg = json.loads((REPO_ROOT / "vercel.json").read_text(encoding="utf-8"))
    services = cfg["services"]
    assert set(services.keys()) == {"frontend", "backend"}
    assert services["frontend"]["root"] == "frontend/"
    assert services["frontend"]["framework"] == "vite"
    assert services["frontend"]["outputDirectory"] == "dist"
    assert services["backend"]["root"] == "backend/"
    assert services["backend"]["framework"] == "fastapi"
    assert services["backend"]["entrypoint"] == "app.main:app"

    rewrites = cfg["rewrites"]
    assert rewrites[0] == {"source": "/api/(.*)", "destination": {"service": "backend"}}
    assert rewrites[1] == {"source": "/(.*)", "destination": {"service": "frontend"}}


def test_settings_database_url_and_vercel_cors(monkeypatch):
    s1 = Settings(database_url="postgres://user:pass@ep-demo.neon.tech/neondb?sslmode=require")
    assert s1.database_url.startswith("postgresql+psycopg://")

    s2 = Settings(database_url="postgresql://user:pass@localhost/db")
    assert s2.database_url.startswith("postgresql+psycopg://")

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_URL", "atomic-ai-preview.vercel.app")
    s3 = Settings(database_url="sqlite:///./atomic_ai.db")
    assert s3.database_url == "sqlite:////tmp/atomic_ai.db"
    assert "https://atomic-ai-preview.vercel.app" in s3.cors_origin_list


def test_fastapi_app_exposes_api_routes():
    paths = set(app.openapi()["paths"].keys())
    assert "/api/health" in paths
    assert "/api/auth/me" in paths
    assert "/api/models" in paths
    assert "/api/chat/completions" in paths

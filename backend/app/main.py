from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import admin, artifacts, auth, chat, conversations, health, models, plugins, preferences, projects
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.providers.registry import ModelRegistry
from app.providers.router import ProviderRouter
from app.services.auth_service import ensure_owner_referral_account
from app.services.chat_service import ChatService
from app.services.plugin_service import seed_default_plugins
from app.services.preferences_service import get_or_create_preferences


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or get_settings()
    configure_logging(debug=settings.debug)

    if os.environ.get("VERCEL"):
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            get_or_create_preferences(db)
            seed_default_plugins(db)
            ensure_owner_referral_account(db, settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            get_or_create_preferences(db)
            seed_default_plugins(db)
            ensure_owner_referral_account(db, settings)
        yield

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )

    registry = ModelRegistry(settings)
    provider_router = ProviderRouter(registry, settings)
    chat_service = ChatService(registry, provider_router)

    app.state.settings = settings
    app.state.registry = registry
    app.state.provider_router = provider_router
    app.state.chat_service = chat_service

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        """Add security headers and block secret enumeration."""
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        return response

    @app.middleware("http")
    async def limit_request_size(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit():
            if int(content_length) > settings.max_request_bytes:
                return JSONResponse(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    content={
                        "error": {
                            "code": "payload_too_large",
                            "message": "Request payload exceeds maximum allowed size.",
                            "retryable": False,
                        }
                    },
                )
        return await call_next(request)

    @app.middleware("http")
    async def block_env_probing(request: Request, call_next):
        """Block common env/secret probing paths."""
        path = request.url.path.lower()
        blocked = (".env", "/.git", "/config", "/debug", "/phpinfo", "/wp-admin", "/actuator")
        if any(path.endswith(p) or p + "/" in path for p in blocked):
            if not path.startswith("/api/"):
                return JSONResponse(
                    status_code=status.HTTP_404_NOT_FOUND,
                    content={"error": {"code": "not_found", "message": "Not found.", "retryable": False}},
                )
        return await call_next(request)

    register_exception_handlers(app)

    api_prefix = "/api"
    app.include_router(health.router, prefix=api_prefix)
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(models.router, prefix=api_prefix)
    app.include_router(chat.router, prefix=api_prefix)
    app.include_router(conversations.router, prefix=api_prefix)
    app.include_router(artifacts.router, prefix=api_prefix)
    app.include_router(projects.router, prefix=api_prefix)
    app.include_router(preferences.router, prefix=api_prefix)
    app.include_router(plugins.router, prefix=api_prefix)
    app.include_router(admin.router, prefix=api_prefix)

    # Serve built Vite frontend locally or when Vercel routes root traffic to FastAPI
    repo_dist_dir = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    bundled_static_dir = Path(__file__).resolve().parent / "static"
    dist_dir = repo_dist_dir if repo_dist_dir.is_dir() else bundled_static_dir
    if dist_dir.is_dir():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        index_html = dist_dir / "index.html"

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path == "api":
                return JSONResponse(
                    status_code=status.HTTP_404_NOT_FOUND,
                    content={
                        "error": {
                            "code": "not_found",
                            "message": "API endpoint not found.",
                            "retryable": False,
                        }
                    },
                )
            candidate = dist_dir / full_path
            if full_path and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(
                str(index_html),
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )

    return app


app = create_app()

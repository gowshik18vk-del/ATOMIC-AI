from datetime import datetime, timezone

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import PluginConfig
from app.schemas.plugins import PluginOut, PluginUpdate

DEFAULT_PLUGINS = [
    {
        "id": "markdown-export",
        "name": "Markdown & JSON Exporter",
        "description": "Export conversations and structured outputs into clean Markdown or JSON documents.",
        "icon": "file-text",
        "category": "Productivity",
        "connection_status": "active",
        "enabled": True,
        "permissions": ["read:conversations"],
        "config": {"include_model_metadata": True},
    },
    {
        "id": "structured-json-mode",
        "name": "Structured JSON Mode",
        "description": "Enforce valid JSON responses on models that natively support structured output.",
        "icon": "braces",
        "category": "Programming",
        "connection_status": "active",
        "enabled": True,
        "permissions": ["modify:request_parameters"],
        "config": {"strict_validation": True},
    },
    {
        "id": "web-search",
        "name": "Live Web Search",
        "description": "Ground answers with real-time web search citations and source verification.",
        "icon": "globe",
        "category": "Research",
        "connection_status": "coming_soon",
        "enabled": False,
        "permissions": ["network:web_search"],
        "config": {},
    },
    {
        "id": "code-sandbox",
        "name": "Code Execution Sandbox",
        "description": "Run isolated Python and JavaScript snippets directly within technical chats.",
        "icon": "terminal",
        "category": "Programming",
        "connection_status": "coming_soon",
        "enabled": False,
        "permissions": ["sandbox:execute"],
        "config": {},
    },
    {
        "id": "workspace-drive",
        "name": "Cloud Drive Connector",
        "description": "Attach documents and research notes directly from external cloud storage.",
        "icon": "hard-drive",
        "category": "Productivity",
        "connection_status": "coming_soon",
        "enabled": False,
        "permissions": ["read:external_files"],
        "config": {},
    },
]


def seed_default_plugins(db: Session) -> None:
    existing_ids = set(db.scalars(select(PluginConfig.id)).all())
    added = False
    for item in DEFAULT_PLUGINS:
        if item["id"] not in existing_ids:
            db.add(PluginConfig(**item))
            added = True
    if added:
        db.commit()


def list_plugins(db: Session) -> list[PluginOut]:
    seed_default_plugins(db)
    rows = db.scalars(select(PluginConfig).order_by(PluginConfig.connection_status.asc(), PluginConfig.name.asc())).all()
    return [PluginOut.model_validate(r) for r in rows]


def update_plugin(db: Session, plugin_id: str, payload: PluginUpdate) -> PluginOut:
    seed_default_plugins(db)
    plugin = db.get(PluginConfig, plugin_id)
    if not plugin:
        raise AppError(
            code="plugin_not_found",
            message="Plugin not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if payload.enabled is not None:
        if plugin.connection_status == "coming_soon" and payload.enabled:
            raise AppError(
                code="plugin_unavailable",
                message=f"'{plugin.name}' is coming soon and cannot be enabled yet.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        plugin.enabled = payload.enabled
    if payload.config is not None:
        plugin.config = payload.config
    plugin.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(plugin)
    return PluginOut.model_validate(plugin)

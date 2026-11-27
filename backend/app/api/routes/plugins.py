from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.plugins import PluginOut, PluginUpdate
from app.services import plugin_service

router = APIRouter(prefix="/plugins", tags=["plugins"])


@router.get("", response_model=list[PluginOut])
def list_plugins(db: Session = Depends(get_db)) -> list[PluginOut]:
    return plugin_service.list_plugins(db)


@router.patch("/{plugin_id}", response_model=PluginOut)
def update_plugin(
    plugin_id: str, payload: PluginUpdate, db: Session = Depends(get_db)
) -> PluginOut:
    return plugin_service.update_plugin(db, plugin_id, payload)

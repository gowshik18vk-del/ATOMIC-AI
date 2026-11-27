from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.preferences import UserPreferencesOut, UserPreferencesUpdate
from app.services import preferences_service

router = APIRouter(prefix="/preferences", tags=["preferences"])


@router.get("", response_model=UserPreferencesOut)
def get_preferences(db: Session = Depends(get_db)) -> UserPreferencesOut:
    return preferences_service.get_preferences(db)


@router.patch("", response_model=UserPreferencesOut)
def update_preferences(
    payload: UserPreferencesUpdate, db: Session = Depends(get_db)
) -> UserPreferencesOut:
    return preferences_service.update_preferences(db, payload)

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.models import UserPreferences
from app.schemas.preferences import UserPreferencesOut, UserPreferencesUpdate


def get_or_create_preferences(db: Session) -> UserPreferences:
    prefs = db.get(UserPreferences, "default")
    if not prefs:
        prefs = UserPreferences(
            id="default",
            theme="system",
            default_model="auto",
            default_provider="auto",
            sidebar_state="expanded",
            language="en",
            custom_instructions="",
            response_length="balanced",
            response_tone="professional",
            recently_used_models=[],
            composer_preferences={"send_on_enter": True, "show_token_info": True},
        )
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


def get_preferences(db: Session) -> UserPreferencesOut:
    return UserPreferencesOut.model_validate(get_or_create_preferences(db))


def update_preferences(db: Session, payload: UserPreferencesUpdate) -> UserPreferencesOut:
    prefs = get_or_create_preferences(db)
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(prefs, field, value)
    prefs.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(prefs)
    return UserPreferencesOut.model_validate(prefs)


def record_recently_used_model(db: Session, provider_id: str, model_id: str) -> None:
    if provider_id == "auto" or model_id == "auto":
        return
    prefs = get_or_create_preferences(db)
    key = f"{provider_id}::{model_id}"
    recent = [r for r in (prefs.recently_used_models or []) if r != key]
    recent.insert(0, key)
    prefs.recently_used_models = recent[:8]
    prefs.updated_at = datetime.now(timezone.utc)
    db.commit()

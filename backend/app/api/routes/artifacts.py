from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.artifacts import ArtifactOut
from app.services import artifact_service

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


@router.get("/{artifact_id}", response_model=ArtifactOut)
def get_artifact(
    artifact_id: str,
    db: Session = Depends(get_db),
) -> ArtifactOut:
    return artifact_service.get_artifact_out(db, artifact_id)


@router.get("/conversation/{conversation_id}", response_model=list[ArtifactOut])
def list_conversation_artifacts(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> list[ArtifactOut]:
    return artifact_service.list_conversation_artifacts(db, conversation_id)

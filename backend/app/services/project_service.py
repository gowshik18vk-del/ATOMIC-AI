from datetime import datetime, timezone

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Conversation, Project, ProjectFile
from app.schemas.projects import ProjectCreate, ProjectFileCreate, ProjectFileOut, ProjectOut, ProjectUpdate


def _to_project_out(db: Session, project: Project) -> ProjectOut:
    conv_count = db.scalar(
        select(func.count(Conversation.id)).where(Conversation.project_id == project.id)
    ) or 0
    files = db.scalars(
        select(ProjectFile)
        .where(ProjectFile.project_id == project.id)
        .order_by(ProjectFile.created_at.desc())
    ).all()
    return ProjectOut(
        id=project.id,
        name=project.name,
        description=project.description,
        instructions=project.instructions,
        created_at=project.created_at,
        updated_at=project.updated_at,
        conversation_count=int(conv_count),
        file_count=len(files),
        files=[ProjectFileOut.model_validate(f) for f in files],
    )


def list_projects(db: Session) -> list[ProjectOut]:
    rows = db.scalars(select(Project).order_by(Project.updated_at.desc())).all()
    return [_to_project_out(db, r) for r in rows]


def create_project(db: Session, payload: ProjectCreate) -> ProjectOut:
    project = Project(
        name=payload.name.strip(),
        description=payload.description.strip(),
        instructions=payload.instructions.strip(),
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return _to_project_out(db, project)


def get_project(db: Session, project_id: str) -> ProjectOut:
    project = db.get(Project, project_id)
    if not project:
        raise AppError(
            code="project_not_found",
            message="Project not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return _to_project_out(db, project)


def update_project(db: Session, project_id: str, payload: ProjectUpdate) -> ProjectOut:
    project = db.get(Project, project_id)
    if not project:
        raise AppError(
            code="project_not_found",
            message="Project not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if payload.name is not None:
        project.name = payload.name.strip() or project.name
    if payload.description is not None:
        project.description = payload.description.strip()
    if payload.instructions is not None:
        project.instructions = payload.instructions
    project.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(project)
    return _to_project_out(db, project)


def delete_project(db: Session, project_id: str) -> None:
    project = db.get(Project, project_id)
    if not project:
        raise AppError(
            code="project_not_found",
            message="Project not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    db.delete(project)
    db.commit()


def add_project_file(db: Session, project_id: str, payload: ProjectFileCreate) -> ProjectFileOut:
    project = db.get(Project, project_id)
    if not project:
        raise AppError(
            code="project_not_found",
            message="Project not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    pf = ProjectFile(
        project_id=project_id,
        filename=payload.filename.strip(),
        mime_type=payload.mime_type,
        size_bytes=len(payload.content_text.encode("utf-8")),
        content_text=payload.content_text,
    )
    project.updated_at = datetime.now(timezone.utc)
    db.add(pf)
    db.commit()
    db.refresh(pf)
    return ProjectFileOut.model_validate(pf)


def delete_project_file(db: Session, project_id: str, file_id: str) -> None:
    pf = db.get(ProjectFile, file_id)
    if not pf or pf.project_id != project_id:
        raise AppError(
            code="project_file_not_found",
            message="Project file not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    db.delete(pf)
    db.commit()

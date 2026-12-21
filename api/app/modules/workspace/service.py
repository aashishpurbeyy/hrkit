from sqlalchemy import select
from sqlalchemy.orm import Session

from api.app.modules.workspace.models import WorkspaceSettings
from api.app.modules.workspace.schemas import WorkspaceRead, WorkspaceUpdate

DEFAULTS = WorkspaceRead(
    company_name="Your Company",
    brand_color="#0F766E",
    login_headline=None,
    login_message=None,
    logo=None,
    icon=None,
)


def _row(db: Session) -> WorkspaceSettings | None:
    return db.scalars(select(WorkspaceSettings).order_by(WorkspaceSettings.id).limit(1)).first()


def get_settings(db: Session) -> WorkspaceRead:
    row = _row(db)
    return WorkspaceRead.model_validate(row) if row else DEFAULTS


def update_settings(db: Session, data: WorkspaceUpdate) -> WorkspaceRead:
    row = _row(db)
    if row is None:
        row = WorkspaceSettings(**data.model_dump())
        db.add(row)
    else:
        for field, value in data.model_dump().items():
            setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return WorkspaceRead.model_validate(row)

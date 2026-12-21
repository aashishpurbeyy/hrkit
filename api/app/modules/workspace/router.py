from typing import Annotated

from fastapi import APIRouter, Depends

from api.app.core.dependencies import CurrentUser, DbSession, require_roles
from api.app.core.security import Role
from api.app.modules.workspace import service
from api.app.modules.workspace.schemas import WorkspaceRead, WorkspaceUpdate

router = APIRouter(prefix="/workspace", tags=["workspace"])

AdminUser = Annotated[CurrentUser, Depends(require_roles(Role.ADMIN))]


@router.get("", response_model=WorkspaceRead)
def get_workspace(db: DbSession) -> WorkspaceRead:
    """The company's name, colour, logos and sign-in text. Public: the sign-in page shows them before anyone signs in."""
    return service.get_settings(db)


@router.put("", response_model=WorkspaceRead)
def update_workspace(data: WorkspaceUpdate, _: AdminUser, db: DbSession) -> WorkspaceRead:
    """Replace the workspace branding. Send null for a logo or icon to remove it. Admins only."""
    return service.update_settings(db, data)

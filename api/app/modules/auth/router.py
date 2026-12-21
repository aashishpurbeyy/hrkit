from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from api.app.core.dependencies import CurrentUser, CurrentUserDep, DbSession, PaginationDep, require_roles
from api.app.core.schemas import Page, to_page
from api.app.core.security import Role
from api.app.modules.auth import service
from api.app.modules.auth.schemas import Token, UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/auth", tags=["Authentication"])
users_router = APIRouter(prefix="/users", tags=["Users"])

AdminUser = Annotated[CurrentUser, Depends(require_roles(Role.ADMIN))]


@router.post("/login", response_model=Token)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession) -> Token:
    """Sign in with email (sent as `username`) and password to get a bearer token."""
    user = service.authenticate(db, form.username, form.password)
    return service.issue_token(user)


@router.get("/me", response_model=UserRead)
def read_me(current: CurrentUserDep, db: DbSession) -> UserRead:
    return UserRead.model_validate(service.get_user(db, current.id))


def _with_employee(db: DbSession, users: list) -> list[UserRead]:
    ids = service.employee_ids_by_email(db, [u.email for u in users])
    return [UserRead.model_validate(u).model_copy(update={"employee_id": ids.get(u.email.lower())}) for u in users]


@users_router.get("", response_model=Page[UserRead])
def list_users(
    _: AdminUser,
    db: DbSession,
    page: PaginationDep,
    role: Role | None = None,
    is_active: bool | None = None,
) -> Page[UserRead]:
    items, total = service.list_users(db, page.skip, page.limit, role, is_active)
    result = to_page(UserRead, items, total, page)
    result.items = _with_employee(db, items)
    return result


@users_router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, _: AdminUser, db: DbSession) -> UserRead:
    return _with_employee(db, [service.create_user(db, data)])[0]


@users_router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: int, _: AdminUser, db: DbSession) -> UserRead:
    return _with_employee(db, [service.get_user(db, user_id)])[0]


@users_router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: int, data: UserUpdate, admin: AdminUser, db: DbSession) -> UserRead:
    """Update a user. Set `is_active` to false to deactivate an account."""
    return _with_employee(db, [service.update_user(db, user_id, data, admin.id)])[0]

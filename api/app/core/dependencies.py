"""Shared FastAPI dependencies: database session, current user and role checks."""

from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, Query
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.app.core.config import settings
from api.app.core.database import get_db
from api.app.core.exceptions import AuthenticationError, PermissionDeniedError
from api.app.core.schemas import Pagination
from api.app.core.security import Role, decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_prefix}/auth/login")

DbSession = Annotated[Session, Depends(get_db)]


class CurrentUser(BaseModel):
    """The authenticated staff member, taken from the access token."""

    id: int
    role: Role


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)]) -> CurrentUser:
    try:
        payload = decode_access_token(token)
        return CurrentUser(id=int(payload["sub"]), role=Role(payload["role"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AuthenticationError("Invalid or expired access token") from exc


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[CurrentUser], CurrentUser]:
    """Allow only the given roles. Admins are always allowed.

    Usage: `user: Annotated[CurrentUser, Depends(require_roles(Role.HR_MANAGER))]`
    """

    def checker(user: CurrentUserDep) -> CurrentUser:
        if user.role != Role.ADMIN and user.role not in roles:
            raise PermissionDeniedError(
                "You do not have permission to perform this action",
                {"required_roles": [r.value for r in roles]},
            )
        return user

    return checker


def pagination_params(
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Pagination:
    return Pagination(skip=skip, limit=limit)


PaginationDep = Annotated[Pagination, Depends(pagination_params)]

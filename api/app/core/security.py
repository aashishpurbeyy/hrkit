"""Password hashing, JWT access tokens and staff roles."""

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import jwt
from pwdlib import PasswordHash

from api.app.core.config import settings

_password_hash = PasswordHash.recommended()  # Argon2


class Role(StrEnum):
    """Roles for authorised HR staff."""

    ADMIN = "admin"
    HR_MANAGER = "hr_manager"
    PAYROLL_OFFICER = "payroll_officer"
    RECRUITER = "recruiter"
    EMPLOYEE = "employee"


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return _password_hash.verify(plain_password, hashed_password)


def create_access_token(
    subject: str | int,
    role: Role,
    expires_delta: timedelta | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role.value,
        "iat": now,
        "exp": expire,
        **(extra_claims or {}),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a token. Raises `jwt.PyJWTError` if it is invalid or expired."""
    return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.app.core.config import settings
from api.app.core.database import apply_updates, paginate
from api.app.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from api.app.core.security import Role, create_access_token, hash_password, verify_password
from api.app.modules.auth.models import User
from api.app.modules.auth.schemas import Token, UserCreate, UserUpdate


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found", {"user_id": user_id})
    return user


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip().lower()))


def list_users(
    db: Session, skip: int, limit: int, role: Role | None = None, is_active: bool | None = None
) -> tuple[list[User], int]:
    stmt = select(User).order_by(User.id)
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    return paginate(db, stmt, skip, limit)


def employee_ids_by_email(db: Session, emails: list[str]) -> dict[str, int]:
    """Employee record ids keyed by lower-cased email: accounts and records are matched by email."""
    from api.app.modules.employees.models import Employee  # avoids a circular import

    if not emails:
        return {}
    rows = db.execute(
        select(func.lower(Employee.email), Employee.id).where(func.lower(Employee.email).in_([e.lower() for e in emails]))
    ).all()
    return {email: employee_id for email, employee_id in rows}


def create_user(db: Session, data: UserCreate) -> User:
    if get_user_by_email(db, data.email):
        raise ConflictError("A user with this email already exists", {"email": data.email})
    user = User(
        email=data.email.lower(),
        full_name=data.full_name,
        role=data.role,
        hashed_password=hash_password(data.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, user_id: int, data: UserUpdate, acting_user_id: int) -> User:
    user = get_user(db, user_id)
    if user.id == acting_user_id and (
        data.is_active is False or (data.role is not None and data.role != user.role)
    ):
        raise ConflictError("You cannot deactivate your own account or change your own role")
    apply_updates(user, data, exclude={"password"})
    if data.password:
        user.hashed_password = hash_password(data.password)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if user is None or not verify_password(password, user.hashed_password):
        raise AuthenticationError("Incorrect email or password")
    if not user.is_active:
        raise AuthenticationError("This account has been deactivated")
    user.last_login_at = datetime.now(UTC)
    db.commit()
    return user


def issue_token(user: User) -> Token:
    return Token(
        access_token=create_access_token(user.id, user.role, extra_claims={"name": user.full_name}),
        expires_in=settings.access_token_expire_minutes * 60,
        role=user.role,
    )

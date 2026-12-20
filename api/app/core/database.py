"""SQLAlchemy engine, session factory, declarative base and the DB session dependency."""

from collections.abc import Generator
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel
from sqlalchemy import DateTime, Integer, Select, create_engine, event, func, inspect, select
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from api.app.core.config import settings
from api.app.core.exceptions import ValidationError

_connect_args: dict[str, Any] = {}
if settings.is_sqlite:
    _connect_args = {"check_same_thread": False}
elif settings.is_postgres:
    # Datetimes are stored as naive UTC (see core/schemas.py). Postgres reads a naive value written to a
    # timestamptz column in the session's time zone, so pin every connection to UTC.
    _connect_args = {"options": "-c timezone=utc"}

engine = create_engine(
    settings.database_url,
    echo=settings.database_echo,
    pool_pre_ping=True,
    connect_args=_connect_args,
)

if settings.is_sqlite:
    # SQLite ignores foreign keys unless enabled on every connection.
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def str_enum(enum_cls: type[Enum], length: int = 30) -> SAEnum:
    """Store an enum as its string value in a VARCHAR column (portable across SQLite, PostgreSQL and SQL Server)."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        validate_strings=True,
        values_callable=lambda members: [m.value for m in members],
    )


class TimestampMixin:
    """Adds an integer primary key and created/updated timestamps to a model."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


def get_db() -> Generator[Session]:
    """FastAPI dependency: yields a session, rolls back on error and always closes it."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def paginate(db: Session, stmt: Select, skip: int, limit: int) -> tuple[list[Any], int]:
    """Run `stmt` for one page and return `(items, total)`. `stmt` must have an ORDER BY."""
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    items = list(db.scalars(stmt.offset(skip).limit(limit)).all())
    return items, total


def apply_updates(obj: Base, data: BaseModel, exclude: set[str] | None = None) -> None:
    """Copy the fields the client actually sent onto an ORM object (for PATCH requests).

    Sending `null` for a column that can't be empty is rejected rather than failing in the database.
    """
    columns = inspect(obj).mapper.columns
    for field, value in data.model_dump(exclude_unset=True, exclude=exclude).items():
        if value is None and field in columns and not columns[field].nullable:
            raise ValidationError(f"'{field}' cannot be null", {"field": field})
        setattr(obj, field, value)


def init_db() -> None:
    """Create all tables for models registered on `Base`.

    Model modules must be imported before this runs so their tables are registered.
    """
    Base.metadata.create_all(bind=engine)

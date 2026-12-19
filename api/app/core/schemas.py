"""Shared Pydantic schemas: ORM base model and paginated responses."""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict


class ORMModel(BaseModel):
    """Base for response schemas built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class Pagination(BaseModel):
    skip: int
    limit: int


class Page[T](BaseModel):
    items: list[T]
    total: int
    skip: int
    limit: int


def to_page[T: BaseModel](schema: type[T], items: Iterable[Any], total: int, page: Pagination) -> Page[T]:
    return Page[schema](  # type: ignore[valid-type]
        items=[schema.model_validate(item) for item in items],
        total=total,
        skip=page.skip,
        limit=page.limit,
    )


def _as_aware_utc(value: datetime) -> datetime:
    """Databases like SQLite drop the timezone, so mark naive values as UTC on the way out."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _as_naive_utc(value: datetime) -> datetime:
    """Store datetimes as naive UTC so comparisons behave the same on every database."""
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


UtcDatetimeOut = Annotated[datetime, AfterValidator(_as_aware_utc)]
UtcDatetimeIn = Annotated[datetime, AfterValidator(_as_naive_utc)]

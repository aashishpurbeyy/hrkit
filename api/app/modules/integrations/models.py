from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.app.core.database import Base, TimestampMixin, str_enum

if TYPE_CHECKING:
    from api.app.modules.employees.models import Employee
    from api.app.modules.recruitment.models import JobApplication


class CheckType(StrEnum):
    DBS = "dbs"
    RIGHT_TO_WORK = "right_to_work"
    BANK_ACCOUNT = "bank_account"


class CheckStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    PENDING = "pending"
    REVIEW_REQUIRED = "review_required"
    ERROR = "error"


class ExternalCheck(TimestampMixin, Base):
    """Audit record of one request to an external service and its result."""

    __tablename__ = "external_checks"

    reference: Mapped[str] = mapped_column(String(40), unique=True)
    check_type: Mapped[CheckType] = mapped_column(str_enum(CheckType), index=True)
    provider: Mapped[str] = mapped_column(String(100))
    status: Mapped[CheckStatus] = mapped_column(str_enum(CheckStatus), default=CheckStatus.PENDING)
    summary: Mapped[str | None] = mapped_column(String(255))
    provider_reference: Mapped[str | None] = mapped_column(String(100))

    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("job_applications.id"), index=True)
    requested_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    request_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    response_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    employee: Mapped["Employee | None"] = relationship(back_populates="external_checks")
    application: Mapped["JobApplication | None"] = relationship(back_populates="external_checks")

from datetime import date
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.app.core.database import Base, TimestampMixin, str_enum

if TYPE_CHECKING:
    from api.app.modules.departments.models import Department
    from api.app.modules.integrations.models import ExternalCheck
    from api.app.modules.payroll.models import PayrollDetail, PayrollRecord


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    TEMPORARY = "temporary"
    INTERN = "intern"


class EmployeeStatus(StrEnum):
    ACTIVE = "active"
    ON_LEAVE = "on_leave"
    SUSPENDED = "suspended"
    TERMINATED = "terminated"


class DbsStatus(StrEnum):
    NOT_CHECKED = "not_checked"
    PENDING = "pending"
    CLEAR = "clear"
    RECORD_FOUND = "record_found"


class RightToWorkStatus(StrEnum):
    NOT_CHECKED = "not_checked"
    UNLIMITED = "unlimited"
    TIME_LIMITED = "time_limited"
    NO_RIGHT_TO_WORK = "no_right_to_work"
    EXPIRED = "expired"


class Employee(TimestampMixin, Base):
    __tablename__ = "employees"

    employee_number: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    phone: Mapped[str | None] = mapped_column(String(30))
    date_of_birth: Mapped[date] = mapped_column(Date)
    national_insurance_number: Mapped[str | None] = mapped_column(String(13), unique=True)
    address: Mapped[str | None] = mapped_column(String(255))

    job_title: Mapped[str] = mapped_column(String(100))
    employment_type: Mapped[EmploymentType] = mapped_column(
        str_enum(EmploymentType), default=EmploymentType.FULL_TIME
    )
    status: Mapped[EmployeeStatus] = mapped_column(
        str_enum(EmployeeStatus), default=EmployeeStatus.ACTIVE, index=True
    )
    hire_date: Mapped[date] = mapped_column(Date)
    termination_date: Mapped[date | None] = mapped_column(Date)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)

    # Updated by the simulated DBS and Home Office checks (see the integrations module).
    dbs_status: Mapped[DbsStatus] = mapped_column(str_enum(DbsStatus), default=DbsStatus.NOT_CHECKED)
    right_to_work_status: Mapped[RightToWorkStatus] = mapped_column(
        str_enum(RightToWorkStatus), default=RightToWorkStatus.NOT_CHECKED
    )
    right_to_work_expiry: Mapped[date | None] = mapped_column(Date)

    department: Mapped["Department | None"] = relationship(back_populates="employees")
    payroll_detail: Mapped["PayrollDetail | None"] = relationship(
        back_populates="employee", cascade="all, delete-orphan", uselist=False
    )
    payroll_records: Mapped[list["PayrollRecord"]] = relationship(
        back_populates="employee", cascade="all, delete-orphan"
    )
    external_checks: Mapped[list["ExternalCheck"]] = relationship(
        back_populates="employee", cascade="all, delete-orphan"
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

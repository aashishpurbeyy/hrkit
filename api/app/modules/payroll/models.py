from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.app.core.database import Base, TimestampMixin, str_enum

if TYPE_CHECKING:
    from api.app.modules.departments.models import Department
    from api.app.modules.employees.models import Employee

Money = Numeric(12, 2)


class PayrollStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    PAID = "paid"
    FAILED = "failed"


class PayrollDetail(TimestampMixin, Base):
    """An employee's salary, tax and bank details."""

    __tablename__ = "payroll_details"

    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), unique=True)
    annual_salary: Mapped[Decimal] = mapped_column(Money)
    tax_code: Mapped[str] = mapped_column(String(10), default="1257L")
    pension_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("5.00"))

    bank_account_name: Mapped[str] = mapped_column(String(150))
    bank_sort_code: Mapped[str] = mapped_column(String(8))
    bank_account_number: Mapped[str] = mapped_column(String(8))
    bank_name: Mapped[str | None] = mapped_column(String(100))
    bank_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    bank_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    employee: Mapped["Employee"] = relationship(back_populates="payroll_detail")


class PayrollRecord(TimestampMixin, Base):
    """One employee's pay for one pay period (a payslip)."""

    __tablename__ = "payroll_records"
    __table_args__ = (UniqueConstraint("employee_id", "period_start", name="uq_payroll_employee_period"),)

    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    period_start: Mapped[date] = mapped_column(Date, index=True)
    period_end: Mapped[date] = mapped_column(Date)
    pay_date: Mapped[date] = mapped_column(Date)

    annual_salary: Mapped[Decimal] = mapped_column(Money)
    tax_code: Mapped[str] = mapped_column(String(10))
    gross_pay: Mapped[Decimal] = mapped_column(Money)
    income_tax: Mapped[Decimal] = mapped_column(Money)
    national_insurance: Mapped[Decimal] = mapped_column(Money)
    pension_contribution: Mapped[Decimal] = mapped_column(Money)
    net_pay: Mapped[Decimal] = mapped_column(Money)

    status: Mapped[PayrollStatus] = mapped_column(str_enum(PayrollStatus), default=PayrollStatus.DRAFT, index=True)
    payment_reference: Mapped[str | None] = mapped_column(String(64))
    failure_reason: Mapped[str | None] = mapped_column(String(255))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    employee: Mapped["Employee"] = relationship(back_populates="payroll_records")

    @property
    def department(self) -> "Department | None":
        """The employee's current department (for grouping payslips in lists and exports)."""
        return self.employee.department if self.employee else None

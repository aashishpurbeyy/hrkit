from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field, computed_field, model_validator

from api.app.core.schemas import ORMModel, UtcDatetimeOut
from api.app.modules.departments.schemas import DepartmentRef
from api.app.modules.employees.schemas import EmployeeRef
from api.app.modules.integrations.schemas import AccountNumber, SortCode
from api.app.modules.payroll.models import PayrollStatus

TaxCode = Annotated[
    str,
    BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
    Field(pattern=r"^(\d{1,4}[LMNT]|BR|0T)$", description="UK tax code, e.g. 1257L, BR or 0T"),
]


class PayrollDetailUpsert(BaseModel):
    annual_salary: Decimal = Field(gt=0, le=10_000_000, max_digits=12, decimal_places=2)
    tax_code: TaxCode = "1257L"
    pension_rate: Decimal = Field(default=Decimal("5"), ge=0, le=100, decimal_places=2)
    bank_account_name: str = Field(min_length=2, max_length=150)
    bank_sort_code: SortCode
    bank_account_number: AccountNumber


class PayrollDetailRead(ORMModel):
    employee_id: int
    annual_salary: Decimal
    tax_code: str
    pension_rate: Decimal
    bank_account_name: str
    bank_sort_code: str
    bank_account_number: str = Field(exclude=True)
    bank_name: str | None
    bank_verified: bool
    bank_verified_at: UtcDatetimeOut | None
    updated_at: UtcDatetimeOut

    @computed_field
    @property
    def bank_account_number_masked(self) -> str:
        return "****" + self.bank_account_number[-4:]


class PayBreakdownRead(ORMModel):
    gross_pay: Decimal
    pension_contribution: Decimal
    income_tax: Decimal
    national_insurance: Decimal
    net_pay: Decimal


class SalaryInfo(BaseModel):
    employee: EmployeeRef
    job_title: str
    department: str | None
    annual_salary: Decimal
    tax_code: str
    pension_rate: Decimal
    monthly: PayBreakdownRead
    annual_net_pay: Decimal


class PayrollRunCreate(BaseModel):
    period_start: date
    period_end: date
    pay_date: date | None = Field(default=None, description="Defaults to the last day of the period")

    @model_validator(mode="after")
    def _check_dates(self) -> "PayrollRunCreate":
        if self.period_end < self.period_start:
            raise ValueError("period_end must be on or after period_start")
        if (self.period_end - self.period_start).days > 31:
            raise ValueError("a pay period can be at most one month")
        return self


class PayrollRunSkipped(BaseModel):
    employee_id: int
    employee_name: str
    reason: str


class PayrollRunResult(BaseModel):
    period_start: date
    period_end: date
    pay_date: date
    records_created: int
    total_gross_pay: Decimal
    total_net_pay: Decimal
    skipped: list[PayrollRunSkipped]


class PayrollRecordRead(ORMModel):
    id: int
    employee: EmployeeRef
    department: DepartmentRef | None = Field(default=None, description="The employee's current department")
    period_start: date
    period_end: date
    pay_date: date
    annual_salary: Decimal
    tax_code: str
    gross_pay: Decimal
    income_tax: Decimal
    national_insurance: Decimal
    pension_contribution: Decimal
    net_pay: Decimal
    status: PayrollStatus
    payment_reference: str | None
    failure_reason: str | None
    paid_at: UtcDatetimeOut | None
    created_at: UtcDatetimeOut


class PayrollTotals(BaseModel):
    records: int
    gross_pay: Decimal
    income_tax: Decimal
    national_insurance: Decimal
    pension_contribution: Decimal
    net_pay: Decimal


class DepartmentPayrollSummary(PayrollTotals):
    department_id: int | None
    department_name: str


class PayrollSummary(BaseModel):
    period_start: date
    period_end: date
    totals: PayrollTotals
    by_status: dict[PayrollStatus, int]
    by_department: list[DepartmentPayrollSummary]

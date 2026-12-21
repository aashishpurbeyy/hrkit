from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status

from api.app.core.dependencies import CurrentUser, CurrentUserDep, DbSession, PaginationDep, require_roles
from api.app.core.schemas import Page, to_page
from api.app.core.security import Role
from api.app.modules.integrations.providers.registry import get_bank_provider
from api.app.modules.integrations.providers.base import BankProvider
from api.app.modules.auth import service as auth_service
from api.app.modules.employees import service as employees_service
from api.app.modules.payroll import service
from api.app.modules.payroll.models import PayrollStatus
from api.app.modules.payroll.schemas import (
    PayrollDetailRead,
    PayrollDetailUpsert,
    PayrollRecordRead,
    PayrollRunCreate,
    PayrollRunResult,
    PayrollSummary,
    SalaryInfo,
)

router = APIRouter(prefix="/payroll", tags=["Payroll"])

CanRead = Annotated[CurrentUser, Depends(require_roles(Role.PAYROLL_OFFICER, Role.HR_MANAGER))]
CanProcess = Annotated[CurrentUser, Depends(require_roles(Role.PAYROLL_OFFICER))]
Bank = Annotated[BankProvider, Depends(get_bank_provider)]


@router.put("/employees/{employee_id}/details", response_model=PayrollDetailRead)
def upsert_payroll_details(
    employee_id: int, data: PayrollDetailUpsert, user: CanProcess, db: DbSession, bank: Bank
) -> PayrollDetailRead:
    """Store an employee's salary, tax code, pension and bank details.

    New or changed bank details are verified with the (simulated) bank first.
    """
    return PayrollDetailRead.model_validate(service.upsert_payroll_detail(db, employee_id, data, bank, user.id))


def _my_employee_id(db: DbSession, current: CurrentUser) -> int:
    """The signed-in user's employee record, matched by email (404 if they don't have one)."""
    return employees_service.get_by_email(db, auth_service.get_user(db, current.id).email).id


@router.get("/me/details", response_model=PayrollDetailRead)
def get_my_payroll_details(current: CurrentUserDep, db: DbSession) -> PayrollDetailRead:
    """The signed-in user's own salary, tax code, pension and (masked) bank details."""
    return PayrollDetailRead.model_validate(service.get_payroll_detail(db, _my_employee_id(db, current)))


@router.get("/me/records", response_model=Page[PayrollRecordRead])
def list_my_records(current: CurrentUserDep, db: DbSession, page: PaginationDep) -> Page[PayrollRecordRead]:
    """The signed-in user's own payslips, newest first."""
    items, total = service.list_records(db, page.skip, page.limit, _my_employee_id(db, current))
    return to_page(PayrollRecordRead, items, total, page)


@router.get("/employees/{employee_id}/details", response_model=PayrollDetailRead)
def get_payroll_details(employee_id: int, _: CanRead, db: DbSession) -> PayrollDetailRead:
    return PayrollDetailRead.model_validate(service.get_payroll_detail(db, employee_id))


@router.get("/employees/{employee_id}/salary", response_model=SalaryInfo)
def get_salary(employee_id: int, _: CanRead, db: DbSession) -> SalaryInfo:
    """Annual salary and an estimated monthly breakdown of deductions and take-home pay."""
    return service.get_salary_info(db, employee_id)


@router.post("/runs", response_model=PayrollRunResult, status_code=status.HTTP_201_CREATED)
def run_payroll(data: PayrollRunCreate, _: CanProcess, db: DbSession) -> PayrollRunResult:
    """Create draft payroll records for all active and on-leave employees for one pay period."""
    return service.run_payroll(db, data)


@router.get("/records", response_model=Page[PayrollRecordRead])
def list_records(
    _: CanRead,
    db: DbSession,
    page: PaginationDep,
    employee_id: int | None = None,
    period_start: date | None = None,
    status: PayrollStatus | None = None,
    department_id: int | None = None,
) -> Page[PayrollRecordRead]:
    items, total = service.list_records(db, page.skip, page.limit, employee_id, period_start, status, department_id)
    return to_page(PayrollRecordRead, items, total, page)


@router.get("/records/{record_id}", response_model=PayrollRecordRead)
def get_record(record_id: int, _: CanRead, db: DbSession) -> PayrollRecordRead:
    return PayrollRecordRead.model_validate(service.get_record(db, record_id))


@router.post("/records/{record_id}/approve", response_model=PayrollRecordRead)
def approve_record(record_id: int, _: CanProcess, db: DbSession) -> PayrollRecordRead:
    return PayrollRecordRead.model_validate(service.approve_record(db, record_id))


@router.post("/records/{record_id}/pay", response_model=PayrollRecordRead)
def pay_record(record_id: int, _: CanProcess, db: DbSession, bank: Bank) -> PayrollRecordRead:
    """Pay an approved record through the (simulated) bank. Check `status` for `paid` or `failed`."""
    return PayrollRecordRead.model_validate(service.pay_record(db, record_id, bank))


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_record(record_id: int, _: CanProcess, db: DbSession) -> None:
    service.delete_record(db, record_id)


@router.get("/summary", response_model=PayrollSummary)
def payroll_summary(period_start: date, period_end: date, _: CanRead, db: DbSession) -> PayrollSummary:
    """Payroll totals for a date range, broken down by status and department."""
    return service.payroll_summary(db, period_start, period_end)

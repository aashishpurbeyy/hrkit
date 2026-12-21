from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from api.app.core.database import paginate
from api.app.core.exceptions import ConflictError, ExternalServiceError, NotFoundError, ValidationError
from api.app.modules.departments.models import Department
from api.app.modules.employees.models import Employee, EmployeeStatus
from api.app.modules.employees.schemas import EmployeeRef
from api.app.modules.employees.service import get_employee
from api.app.modules.integrations.providers.base import BankProvider, ProviderUnavailableError
from api.app.modules.integrations.service import verify_bank_account
from api.app.modules.payroll.calculator import money, monthly_pay
from api.app.modules.payroll.models import PayrollDetail, PayrollRecord, PayrollStatus
from api.app.modules.payroll.schemas import (
    DepartmentPayrollSummary,
    PayBreakdownRead,
    PayrollDetailUpsert,
    PayrollRunCreate,
    PayrollRunResult,
    PayrollRunSkipped,
    PayrollSummary,
    PayrollTotals,
    SalaryInfo,
)

PAYABLE_STATUSES = (EmployeeStatus.ACTIVE, EmployeeStatus.ON_LEAVE)
_BANK_FIELDS = ("bank_account_name", "bank_sort_code", "bank_account_number")


def get_payroll_detail(db: Session, employee_id: int) -> PayrollDetail:
    get_employee(db, employee_id)
    detail = db.scalar(select(PayrollDetail).where(PayrollDetail.employee_id == employee_id))
    if detail is None:
        raise NotFoundError("No payroll details recorded for this employee", {"employee_id": employee_id})
    return detail


def upsert_payroll_detail(
    db: Session,
    employee_id: int,
    data: PayrollDetailUpsert,
    bank: BankProvider,
    requested_by_id: int | None,
) -> PayrollDetail:
    """Create or replace an employee's payroll details. New bank details are verified with the bank."""
    employee = get_employee(db, employee_id)
    if employee.status == EmployeeStatus.TERMINATED:
        raise ConflictError("Cannot set payroll details for a terminated employee")

    detail = employee.payroll_detail
    # Verify new or changed bank details, and retry details left unverified (e.g. after a bank outage).
    bank_needs_check = (
        detail is None
        or not detail.bank_verified
        or any(getattr(detail, f) != getattr(data, f) for f in _BANK_FIELDS)
    )

    result = None
    if bank_needs_check:
        _check, result = verify_bank_account(
            db, bank, data.bank_sort_code, data.bank_account_number, data.bank_account_name,
            employee_id=employee.id, requested_by_id=requested_by_id,
        )
        if result is not None and not result.valid:
            raise ValidationError(
                f"Bank details were rejected: {result.reason}",
                {"bank_check_reference": _check.reference, "name_match": result.name_match},
            )

    if detail is None:
        detail = PayrollDetail()
        employee.payroll_detail = detail
    for field, value in data.model_dump().items():
        setattr(detail, field, value)

    if bank_needs_check:
        # If the bank was unavailable the details are kept but marked unverified, and can't be paid.
        detail.bank_verified = result is not None
        detail.bank_name = result.bank_name if result else None
        detail.bank_verified_at = datetime.now(UTC) if result else None

    db.commit()
    db.refresh(detail)
    return detail


def get_salary_info(db: Session, employee_id: int) -> SalaryInfo:
    detail = get_payroll_detail(db, employee_id)
    employee = detail.employee
    breakdown = monthly_pay(detail.annual_salary, detail.tax_code, detail.pension_rate)
    return SalaryInfo(
        employee=EmployeeRef.model_validate(employee),
        job_title=employee.job_title,
        department=employee.department.name if employee.department else None,
        annual_salary=detail.annual_salary,
        tax_code=detail.tax_code,
        pension_rate=detail.pension_rate,
        monthly=PayBreakdownRead.model_validate(breakdown),
        annual_net_pay=breakdown.net_pay * 12,
    )


def run_payroll(db: Session, data: PayrollRunCreate) -> PayrollRunResult:
    """Create draft payroll records for every payable employee for one pay period."""
    pay_date = data.pay_date or data.period_end
    employees = db.scalars(
        select(Employee)
        .options(selectinload(Employee.payroll_detail))
        .where(Employee.status.in_(PAYABLE_STATUSES))
        .order_by(Employee.id)
    ).all()
    # Anyone with a record for any part of this period, so overlapping runs can't pay the same days twice.
    already_paid = set(
        db.scalars(
            select(PayrollRecord.employee_id).where(
                PayrollRecord.period_start <= data.period_end,
                PayrollRecord.period_end >= data.period_start,
            )
        )
    )

    created: list[PayrollRecord] = []
    skipped: list[PayrollRunSkipped] = []
    for employee in employees:
        reason = None
        if employee.id in already_paid:
            reason = "Already has a payroll record covering this period"
        elif employee.payroll_detail is None:
            reason = "No payroll details recorded"
        elif employee.hire_date > data.period_end:
            reason = "Starts after this pay period"
        if reason:
            skipped.append(PayrollRunSkipped(employee_id=employee.id, employee_name=employee.full_name, reason=reason))
            continue

        detail = employee.payroll_detail
        pay = monthly_pay(detail.annual_salary, detail.tax_code, detail.pension_rate)
        record = PayrollRecord(
            employee_id=employee.id,
            period_start=data.period_start,
            period_end=data.period_end,
            pay_date=pay_date,
            annual_salary=detail.annual_salary,
            tax_code=detail.tax_code,
            gross_pay=pay.gross_pay,
            income_tax=pay.income_tax,
            national_insurance=pay.national_insurance,
            pension_contribution=pay.pension_contribution,
            net_pay=pay.net_pay,
            status=PayrollStatus.DRAFT,
        )
        db.add(record)
        created.append(record)

    db.commit()
    return PayrollRunResult(
        period_start=data.period_start,
        period_end=data.period_end,
        pay_date=pay_date,
        records_created=len(created),
        total_gross_pay=sum((r.gross_pay for r in created), Decimal("0")),
        total_net_pay=sum((r.net_pay for r in created), Decimal("0")),
        skipped=skipped,
    )


def get_record(db: Session, record_id: int) -> PayrollRecord:
    record = db.get(PayrollRecord, record_id)
    if record is None:
        raise NotFoundError("Payroll record not found", {"record_id": record_id})
    return record


def list_records(
    db: Session,
    skip: int,
    limit: int,
    employee_id: int | None = None,
    period_start: date | None = None,
    status: PayrollStatus | None = None,
    department_id: int | None = None,
) -> tuple[list[PayrollRecord], int]:
    stmt = (
        select(PayrollRecord)
        .options(selectinload(PayrollRecord.employee).selectinload(Employee.department))
        .order_by(PayrollRecord.period_start.desc(), PayrollRecord.id)
    )
    if department_id is not None:
        stmt = stmt.join(Employee, Employee.id == PayrollRecord.employee_id).where(
            Employee.department_id == department_id
        )
    if employee_id is not None:
        stmt = stmt.where(PayrollRecord.employee_id == employee_id)
    if period_start is not None:
        stmt = stmt.where(PayrollRecord.period_start == period_start)
    if status is not None:
        stmt = stmt.where(PayrollRecord.status == status)
    return paginate(db, stmt, skip, limit)


def approve_record(db: Session, record_id: int) -> PayrollRecord:
    record = get_record(db, record_id)
    if record.status != PayrollStatus.DRAFT:
        raise ConflictError(f"Only draft records can be approved; this one is {record.status}")
    record.status = PayrollStatus.APPROVED
    db.commit()
    db.refresh(record)
    return record


def pay_record(db: Session, record_id: int, bank: BankProvider) -> PayrollRecord:
    """Send the net pay to the employee's bank. A declined payment marks the record as failed."""
    record = get_record(db, record_id)
    if record.status not in (PayrollStatus.APPROVED, PayrollStatus.FAILED):
        raise ConflictError(f"Only approved or failed records can be paid; this one is {record.status}")
    detail = record.employee.payroll_detail
    if detail is None or not detail.bank_verified:
        raise ConflictError("The employee's bank details must be verified before payment")

    try:
        result = bank.make_payment(
            detail.bank_sort_code, detail.bank_account_number, detail.bank_account_name,
            record.net_pay, reference=f"SALARY {record.period_start:%b %Y}".upper(),
        )
    except ProviderUnavailableError as exc:
        raise ExternalServiceError(
            "The bank gateway is currently unavailable. The record is unchanged; please retry later.",
            {"record_id": record.id},
        ) from exc

    if result.success:
        record.status = PayrollStatus.PAID
        record.payment_reference = result.reference
        record.paid_at = result.processed_at
        record.failure_reason = None
    else:
        record.status = PayrollStatus.FAILED
        record.failure_reason = result.reason
    db.commit()
    db.refresh(record)
    return record


def delete_record(db: Session, record_id: int) -> None:
    record = get_record(db, record_id)
    if record.status != PayrollStatus.DRAFT:
        raise ConflictError("Only draft payroll records can be deleted")
    db.delete(record)
    db.commit()


def _totals(row) -> dict:
    return {
        "records": row.records or 0,
        "gross_pay": money(Decimal(str(row.gross_pay or 0))),
        "income_tax": money(Decimal(str(row.income_tax or 0))),
        "national_insurance": money(Decimal(str(row.national_insurance or 0))),
        "pension_contribution": money(Decimal(str(row.pension_contribution or 0))),
        "net_pay": money(Decimal(str(row.net_pay or 0))),
    }


def payroll_summary(db: Session, period_start: date, period_end: date) -> PayrollSummary:
    """Totals for all payroll records whose pay period falls within the given dates."""
    if period_end < period_start:
        raise ValidationError("period_end must be on or after period_start")
    in_range = (PayrollRecord.period_start >= period_start, PayrollRecord.period_end <= period_end)
    aggregates = (
        func.count(PayrollRecord.id).label("records"),
        func.sum(PayrollRecord.gross_pay).label("gross_pay"),
        func.sum(PayrollRecord.income_tax).label("income_tax"),
        func.sum(PayrollRecord.national_insurance).label("national_insurance"),
        func.sum(PayrollRecord.pension_contribution).label("pension_contribution"),
        func.sum(PayrollRecord.net_pay).label("net_pay"),
    )

    totals = db.execute(select(*aggregates).where(*in_range)).one()
    by_status = db.execute(
        select(PayrollRecord.status, func.count(PayrollRecord.id)).where(*in_range).group_by(PayrollRecord.status)
    ).all()
    by_department = db.execute(
        select(Department.id, Department.name, *aggregates)
        .select_from(PayrollRecord)
        .join(Employee, Employee.id == PayrollRecord.employee_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .where(*in_range)
        .group_by(Department.id, Department.name)
        .order_by(Department.name)
    ).all()

    return PayrollSummary(
        period_start=period_start,
        period_end=period_end,
        totals=PayrollTotals(**_totals(totals)),
        by_status={status: count for status, count in by_status},
        by_department=[
            DepartmentPayrollSummary(
                department_id=row.id, department_name=row.name or "Unassigned", **_totals(row)
            )
            for row in by_department
        ],
    )

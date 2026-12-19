"""Runs checks against external providers and keeps an audit record of every request."""

import dataclasses
import secrets
from datetime import UTC, date, datetime

from pydantic_core import to_jsonable_python
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.app.core.database import paginate
from api.app.core.exceptions import ExternalServiceError, NotFoundError, ValidationError
from api.app.modules.employees.models import DbsStatus, Employee, RightToWorkStatus
from api.app.modules.employees.service import get_employee
from api.app.modules.integrations.models import CheckStatus, CheckType, ExternalCheck
from api.app.modules.integrations.providers.base import (
    BankProvider,
    BankValidationResult,
    DbsOutcome,
    DbsProvider,
    ProviderUnavailableError,
    RightToWorkOutcome,
    RightToWorkProvider,
)
from api.app.modules.integrations.schemas import DbsCheckRequest, RightToWorkCheckRequest
from api.app.modules.recruitment.models import JobApplication

_DBS_STATUS = {
    DbsOutcome.CLEAR: CheckStatus.PASSED,
    DbsOutcome.RECORD_FOUND: CheckStatus.REVIEW_REQUIRED,
    DbsOutcome.PENDING: CheckStatus.PENDING,
}
_RTW_STATUS = {
    RightToWorkOutcome.UNLIMITED: CheckStatus.PASSED,
    RightToWorkOutcome.TIME_LIMITED: CheckStatus.PASSED,
    RightToWorkOutcome.NO_RIGHT_TO_WORK: CheckStatus.FAILED,
    RightToWorkOutcome.EXPIRED: CheckStatus.FAILED,
    RightToWorkOutcome.NOT_FOUND: CheckStatus.FAILED,
    RightToWorkOutcome.DETAILS_MISMATCH: CheckStatus.FAILED,
}
_EMPLOYEE_RTW_STATUS = {
    RightToWorkOutcome.UNLIMITED: RightToWorkStatus.UNLIMITED,
    RightToWorkOutcome.TIME_LIMITED: RightToWorkStatus.TIME_LIMITED,
    RightToWorkOutcome.NO_RIGHT_TO_WORK: RightToWorkStatus.NO_RIGHT_TO_WORK,
    RightToWorkOutcome.EXPIRED: RightToWorkStatus.EXPIRED,
}


def _reference(prefix: str) -> str:
    return f"{prefix}-{date.today():%Y%m%d}-{secrets.token_hex(3).upper()}"


def _payload(result: object) -> dict:
    return to_jsonable_python(dataclasses.asdict(result))  # type: ignore[call-overload]


def _mask(account_number: str) -> str:
    return "****" + account_number[-4:]


def _resolve_subject(
    db: Session, employee_id: int | None, application_id: int | None, date_of_birth: date | None
) -> tuple[str, str, date, Employee | None]:
    if employee_id is not None:
        employee = get_employee(db, employee_id)
        return employee.first_name, employee.last_name, date_of_birth or employee.date_of_birth, employee
    application = db.get(JobApplication, application_id)
    if application is None:
        raise NotFoundError("Job application not found", {"application_id": application_id})
    if date_of_birth is None:
        raise ValidationError("date_of_birth is required for checks on job applicants")
    return application.first_name, application.last_name, date_of_birth, None


def _fail_unavailable(db: Session, check: ExternalCheck, service_name: str, exc: Exception) -> ExternalServiceError:
    check.status = CheckStatus.ERROR
    check.summary = f"{service_name} unavailable: {exc}"
    check.completed_at = datetime.now(UTC)
    db.commit()
    return ExternalServiceError(
        f"The {service_name} is currently unavailable. Please try again later.",
        {"check_reference": check.reference},
    )


def run_dbs_check(
    db: Session, provider: DbsProvider, data: DbsCheckRequest, requested_by_id: int | None
) -> ExternalCheck:
    first, last, dob, employee = _resolve_subject(db, data.employee_id, data.application_id, data.date_of_birth)
    check = ExternalCheck(
        reference=_reference("DBS"),
        check_type=CheckType.DBS,
        provider=provider.name,
        employee_id=data.employee_id,
        application_id=data.application_id,
        requested_by_id=requested_by_id,
        request_payload={"first_name": first, "last_name": last, "date_of_birth": dob.isoformat(), "level": data.level},
    )
    db.add(check)
    try:
        result = provider.request_check(first, last, dob, data.level)
    except ProviderUnavailableError as exc:
        raise _fail_unavailable(db, check, "DBS service", exc) from exc

    check.status = _DBS_STATUS[result.outcome]
    check.summary = {
        DbsOutcome.CLEAR: "No records found",
        DbsOutcome.RECORD_FOUND: f"{len(result.disclosures)} disclosure(s) found; manual review required",
        DbsOutcome.PENDING: "Check is still being processed by the DBS",
    }[result.outcome]
    check.provider_reference = result.provider_reference
    check.response_payload = _payload(result)
    check.completed_at = datetime.now(UTC)
    if employee is not None:
        employee.dbs_status = DbsStatus(result.outcome.value)
    db.commit()
    db.refresh(check)
    return check


def run_right_to_work_check(
    db: Session, provider: RightToWorkProvider, data: RightToWorkCheckRequest, requested_by_id: int | None
) -> ExternalCheck:
    first, last, dob, employee = _resolve_subject(db, data.employee_id, data.application_id, data.date_of_birth)
    check = ExternalCheck(
        reference=_reference("RTW"),
        check_type=CheckType.RIGHT_TO_WORK,
        provider=provider.name,
        employee_id=data.employee_id,
        application_id=data.application_id,
        requested_by_id=requested_by_id,
        request_payload={"name": f"{first} {last}", "share_code": data.share_code, "date_of_birth": dob.isoformat()},
    )
    db.add(check)
    try:
        result = provider.check(data.share_code, dob)
    except ProviderUnavailableError as exc:
        raise _fail_unavailable(db, check, "Home Office right to work service", exc) from exc

    check.status = _RTW_STATUS[result.outcome]
    check.summary = result.outcome.value.replace("_", " ").capitalize() + (
        f" until {result.expiry_date.isoformat()}" if result.outcome == RightToWorkOutcome.TIME_LIMITED else ""
    )
    check.provider_reference = result.provider_reference
    check.response_payload = _payload(result)
    check.completed_at = datetime.now(UTC)
    if employee is not None and result.outcome in _EMPLOYEE_RTW_STATUS:
        employee.right_to_work_status = _EMPLOYEE_RTW_STATUS[result.outcome]
        employee.right_to_work_expiry = result.expiry_date
    db.commit()
    db.refresh(check)
    return check


def verify_bank_account(
    db: Session,
    provider: BankProvider,
    sort_code: str,
    account_number: str,
    account_name: str,
    employee_id: int | None = None,
    requested_by_id: int | None = None,
) -> tuple[ExternalCheck, BankValidationResult | None]:
    """Validate bank details and record the check. The result is None if the bank was unavailable."""
    check = ExternalCheck(
        reference=_reference("BNK"),
        check_type=CheckType.BANK_ACCOUNT,
        provider=provider.name,
        employee_id=employee_id,
        requested_by_id=requested_by_id,
        request_payload={"account_name": account_name, "sort_code": sort_code, "account_number": _mask(account_number)},
    )
    db.add(check)
    try:
        result = provider.validate_account(sort_code, account_number, account_name)
    except ProviderUnavailableError as exc:
        check.status = CheckStatus.ERROR
        check.summary = f"Bank gateway unavailable: {exc}"
        check.completed_at = datetime.now(UTC)
        db.commit()
        return check, None

    check.status = CheckStatus.PASSED if result.valid else CheckStatus.FAILED
    check.summary = f"Account verified with {result.bank_name}" if result.valid else result.reason
    check.provider_reference = result.provider_reference
    check.response_payload = _payload(result)
    check.completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(check)
    return check, result


def get_check(db: Session, check_id: int) -> ExternalCheck:
    check = db.get(ExternalCheck, check_id)
    if check is None:
        raise NotFoundError("Check not found", {"check_id": check_id})
    return check


def list_checks(
    db: Session,
    skip: int,
    limit: int,
    employee_id: int | None = None,
    application_id: int | None = None,
    check_type: CheckType | None = None,
    status: CheckStatus | None = None,
) -> tuple[list[ExternalCheck], int]:
    stmt = select(ExternalCheck).order_by(ExternalCheck.id.desc())
    if employee_id is not None:
        stmt = stmt.where(ExternalCheck.employee_id == employee_id)
    if application_id is not None:
        stmt = stmt.where(ExternalCheck.application_id == application_id)
    if check_type is not None:
        stmt = stmt.where(ExternalCheck.check_type == check_type)
    if status is not None:
        stmt = stmt.where(ExternalCheck.status == status)
    return paginate(db, stmt, skip, limit)

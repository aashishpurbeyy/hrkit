from typing import Annotated

from fastapi import APIRouter, Depends, status

from api.app.core.config import settings
from api.app.core.dependencies import CurrentUser, DbSession, PaginationDep, require_roles
from api.app.core.exceptions import ExternalServiceError
from api.app.core.schemas import Page, to_page
from api.app.core.security import Role
from api.app.modules.integrations import service
from api.app.modules.integrations.models import CheckStatus, CheckType
from api.app.modules.integrations.providers import data
from api.app.modules.integrations.providers.registry import (
    get_bank_provider,
    get_dbs_provider,
    get_right_to_work_provider,
)
from api.app.modules.integrations.providers.base import BankProvider, DbsProvider, RightToWorkProvider
from api.app.modules.integrations.schemas import (
    BankValidationRead,
    BankValidationRequest,
    DbsCheckRequest,
    ExternalCheckRead,
    ProviderInfo,
    RightToWorkCheckRequest,
)

router = APIRouter(prefix="/integrations", tags=["External services"])

CanScreen = Annotated[CurrentUser, Depends(require_roles(Role.HR_MANAGER, Role.RECRUITER))]
CanCheckBank = Annotated[CurrentUser, Depends(require_roles(Role.HR_MANAGER, Role.PAYROLL_OFFICER))]
CanViewChecks = Annotated[
    CurrentUser, Depends(require_roles(Role.HR_MANAGER, Role.RECRUITER, Role.PAYROLL_OFFICER))
]


@router.get("/providers", response_model=list[ProviderInfo])
def list_providers(_: CanViewChecks) -> list[ProviderInfo]:
    """The external services in use, with test values that trigger each simulated outcome."""
    mode = "simulated" if settings.external_services_mock else "live"
    return [
        ProviderInfo(
            check_type=CheckType.BANK_ACCOUNT,
            name=get_bank_provider().name,
            mode=mode,
            test_values={
                "valid_sort_codes": data.SORT_CODES,
                "account_numbers": "8 digits passing a Luhn check digit, e.g. 12345674",
                "outage_sort_code": data.BANK_OUTAGE_SORT_CODE,
            },
        ),
        ProviderInfo(
            check_type=CheckType.DBS,
            name=get_dbs_provider().name,
            mode=mode,
            test_values={
                "people_with_records": [
                    {"first_name": f.title(), "last_name": l.title(), "date_of_birth": d.isoformat()}
                    for f, l, d in data.DBS_RECORDS
                ],
                "outage_last_name": data.DBS_OUTAGE_SURNAME.title(),
            },
        ),
        ProviderInfo(
            check_type=CheckType.RIGHT_TO_WORK,
            name=get_right_to_work_provider().name,
            mode=mode,
            test_values={
                "share_codes": {
                    code: {"date_of_birth": r["date_of_birth"].isoformat(), "outcome": r["outcome"]}
                    for code, r in data.SHARE_CODES.items()
                },
                "first_letter_rule": "U unlimited, T time-limited, N no right to work, X expired, other not found",
                "outage_share_code": data.RTW_OUTAGE_SHARE_CODE,
            },
        ),
    ]


@router.post("/dbs-checks", response_model=ExternalCheckRead, status_code=status.HTTP_201_CREATED)
def request_dbs_check(
    body: DbsCheckRequest,
    user: CanScreen,
    db: DbSession,
    provider: Annotated[DbsProvider, Depends(get_dbs_provider)],
) -> ExternalCheckRead:
    """Run a DBS (criminal record) check for an employee or job applicant."""
    return ExternalCheckRead.model_validate(service.run_dbs_check(db, provider, body, user.id))


@router.post("/right-to-work-checks", response_model=ExternalCheckRead, status_code=status.HTTP_201_CREATED)
def request_right_to_work_check(
    body: RightToWorkCheckRequest,
    user: CanScreen,
    db: DbSession,
    provider: Annotated[RightToWorkProvider, Depends(get_right_to_work_provider)],
) -> ExternalCheckRead:
    """Check someone's right to work in the UK using their Home Office share code."""
    return ExternalCheckRead.model_validate(service.run_right_to_work_check(db, provider, body, user.id))


@router.post("/bank-account-validations", response_model=BankValidationRead)
def validate_bank_account(
    body: BankValidationRequest,
    user: CanCheckBank,
    db: DbSession,
    provider: Annotated[BankProvider, Depends(get_bank_provider)],
) -> BankValidationRead:
    """Check that a sort code and account number are valid and match the account holder's name."""
    check, result = service.verify_bank_account(
        db, provider, body.sort_code, body.account_number, body.account_name, requested_by_id=user.id
    )
    if result is None:
        raise ExternalServiceError(
            "The bank gateway is currently unavailable. Please try again later.",
            {"check_reference": check.reference},
        )
    return BankValidationRead(
        check_id=check.id,
        valid=result.valid,
        bank_name=result.bank_name,
        branch=result.branch,
        name_match=result.name_match,
        reason=result.reason,
        provider_reference=result.provider_reference,
    )


@router.get("/checks", response_model=Page[ExternalCheckRead])
def list_checks(
    _: CanViewChecks,
    db: DbSession,
    page: PaginationDep,
    employee_id: int | None = None,
    application_id: int | None = None,
    check_type: CheckType | None = None,
    status: CheckStatus | None = None,
) -> Page[ExternalCheckRead]:
    items, total = service.list_checks(
        db, page.skip, page.limit, employee_id, application_id, check_type, status
    )
    return to_page(ExternalCheckRead, items, total, page)


@router.get("/checks/{check_id}", response_model=ExternalCheckRead)
def get_check(check_id: int, _: CanViewChecks, db: DbSession) -> ExternalCheckRead:
    return ExternalCheckRead.model_validate(service.get_check(db, check_id))

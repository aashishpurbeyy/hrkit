import re
from datetime import date
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, Field, model_validator

from api.app.core.schemas import ORMModel, UtcDatetimeOut
from api.app.modules.integrations.models import CheckStatus, CheckType
from api.app.modules.integrations.providers.base import DbsLevel, NameMatch


def _normalise_sort_code(value: object) -> object:
    if not isinstance(value, str):
        return value
    digits = re.sub(r"[\s-]", "", value)
    if not re.fullmatch(r"[0-9]{6}", digits):
        raise ValueError("sort code must be 6 digits, e.g. 20-14-71")
    return f"{digits[0:2]}-{digits[2:4]}-{digits[4:6]}"


SortCode = Annotated[str, BeforeValidator(_normalise_sort_code)]
AccountNumber = Annotated[str, Field(pattern=r"^[0-9]{8}$", description="8-digit account number")]
ShareCode = Annotated[
    str,
    BeforeValidator(lambda v: v.replace(" ", "").upper() if isinstance(v, str) else v),
    Field(pattern=r"^[A-Z0-9]{9}$", description="9-character Home Office share code"),
]


class CheckSubject(BaseModel):
    """Who the check is for: exactly one of an employee or a job applicant."""

    employee_id: int | None = None
    application_id: int | None = None
    date_of_birth: date | None = Field(
        default=None, description="Required for job applicants; employees use their stored date of birth"
    )

    @model_validator(mode="after")
    def _exactly_one_subject(self) -> "CheckSubject":
        if (self.employee_id is None) == (self.application_id is None):
            raise ValueError("provide exactly one of employee_id or application_id")
        return self


class DbsCheckRequest(CheckSubject):
    level: DbsLevel = DbsLevel.STANDARD


class RightToWorkCheckRequest(CheckSubject):
    share_code: ShareCode


class BankValidationRequest(BaseModel):
    account_name: str = Field(min_length=2, max_length=150)
    sort_code: SortCode
    account_number: AccountNumber


class BankValidationRead(BaseModel):
    check_id: int
    valid: bool
    bank_name: str | None
    branch: str | None
    name_match: NameMatch | None
    reason: str | None
    provider_reference: str


class ExternalCheckRead(ORMModel):
    id: int
    reference: str
    check_type: CheckType
    provider: str
    status: CheckStatus
    summary: str | None
    provider_reference: str | None
    employee_id: int | None
    application_id: int | None
    requested_by_id: int | None
    request_payload: dict[str, Any]
    response_payload: dict[str, Any] | None
    completed_at: UtcDatetimeOut | None
    created_at: UtcDatetimeOut


class ProviderInfo(BaseModel):
    check_type: CheckType
    name: str
    mode: str
    test_values: dict[str, Any]

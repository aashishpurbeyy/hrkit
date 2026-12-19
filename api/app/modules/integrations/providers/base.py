"""Interfaces and result types for external HR services.

The API only talks to these interfaces, so the simulated providers in this package could be
swapped for real HTTP clients without changing the services that use them.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Protocol


class ProviderUnavailableError(Exception):
    """The external service could not be reached or did not respond in time."""


class NameMatch(StrEnum):
    """Confirmation of Payee result: does the account holder's name match?"""

    MATCH = "match"
    CLOSE_MATCH = "close_match"
    NO_MATCH = "no_match"


class DbsLevel(StrEnum):
    BASIC = "basic"
    STANDARD = "standard"
    ENHANCED = "enhanced"


class DbsOutcome(StrEnum):
    CLEAR = "clear"
    RECORD_FOUND = "record_found"
    PENDING = "pending"


class RightToWorkOutcome(StrEnum):
    UNLIMITED = "unlimited"
    TIME_LIMITED = "time_limited"
    NO_RIGHT_TO_WORK = "no_right_to_work"
    EXPIRED = "expired"
    NOT_FOUND = "not_found"
    DETAILS_MISMATCH = "details_mismatch"


@dataclass(frozen=True)
class BankValidationResult:
    valid: bool
    bank_name: str | None
    branch: str | None
    name_match: NameMatch | None
    reason: str | None
    provider_reference: str


@dataclass(frozen=True)
class PaymentResult:
    success: bool
    reference: str | None
    reason: str | None
    processed_at: datetime


@dataclass(frozen=True)
class DbsResult:
    outcome: DbsOutcome
    level: DbsLevel
    certificate_number: str | None
    issue_date: date | None
    disclosures: list[str] = field(default_factory=list)
    provider_reference: str = ""


@dataclass(frozen=True)
class RightToWorkResult:
    outcome: RightToWorkOutcome
    expiry_date: date | None
    restrictions: str | None
    provider_reference: str


class BankProvider(Protocol):
    name: str

    def validate_account(self, sort_code: str, account_number: str, account_name: str) -> BankValidationResult: ...

    def make_payment(
        self, sort_code: str, account_number: str, account_name: str, amount: Decimal, reference: str
    ) -> PaymentResult: ...


class DbsProvider(Protocol):
    name: str

    def request_check(
        self, first_name: str, last_name: str, date_of_birth: date, level: DbsLevel
    ) -> DbsResult: ...


class RightToWorkProvider(Protocol):
    name: str

    def check(self, share_code: str, date_of_birth: date) -> RightToWorkResult: ...

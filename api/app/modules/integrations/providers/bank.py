"""Simulated bank gateway: account validation (with Confirmation of Payee) and salary payments."""

import secrets
from datetime import UTC, datetime
from decimal import Decimal

from api.app.modules.integrations.providers import data
from api.app.modules.integrations.providers.base import (
    BankValidationResult,
    NameMatch,
    PaymentResult,
    ProviderUnavailableError,
)


def _words(name: str) -> list[str]:
    return [w for w in "".join(c if c.isalpha() or c.isspace() else " " for c in name.lower()).split() if w]


def compare_names(registered: str, supplied: str) -> NameMatch:
    a, b = _words(registered), _words(supplied)
    if a == b:
        return NameMatch.MATCH
    if a and b and a[-1] == b[-1]:
        return NameMatch.CLOSE_MATCH
    return NameMatch.NO_MATCH


class MockBankProvider:
    name = "Simulated Bank Gateway"

    def _check_available(self, sort_code: str) -> None:
        if sort_code == data.BANK_OUTAGE_SORT_CODE:
            raise ProviderUnavailableError("Bank gateway timed out")

    def validate_account(self, sort_code: str, account_number: str, account_name: str) -> BankValidationResult:
        self._check_available(sort_code)
        reference = f"BV-{secrets.token_hex(5).upper()}"
        branch = data.SORT_CODES.get(sort_code)
        if branch is None:
            return BankValidationResult(False, None, None, None, "Sort code not recognised", reference)
        bank_name, branch_name = branch
        if len(account_number) != 8 or not data.luhn_valid(account_number):
            return BankValidationResult(
                False, bank_name, branch_name, None, "Account number failed the modulus check", reference
            )
        registered = data.REGISTERED_ACCOUNTS.get((sort_code, account_number))
        name_match = compare_names(registered, account_name) if registered else NameMatch.MATCH
        if name_match == NameMatch.NO_MATCH:
            return BankValidationResult(
                False, bank_name, branch_name, name_match,
                "Account name does not match the bank's records", reference,
            )
        return BankValidationResult(True, bank_name, branch_name, name_match, None, reference)

    def make_payment(
        self, sort_code: str, account_number: str, account_name: str, amount: Decimal, reference: str
    ) -> PaymentResult:
        self._check_available(sort_code)
        now = datetime.now(UTC)
        if amount <= 0:
            return PaymentResult(False, None, "Payment amount must be positive", now)
        if sort_code not in data.SORT_CODES or not data.luhn_valid(account_number):
            return PaymentResult(False, None, "Beneficiary account is invalid", now)
        if (sort_code, account_number) in data.CLOSED_ACCOUNTS:
            return PaymentResult(False, None, "Beneficiary account is closed", now)
        return PaymentResult(True, f"FP-{secrets.token_hex(6).upper()}", None, now)

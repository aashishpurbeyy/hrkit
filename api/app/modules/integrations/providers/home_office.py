"""Simulated Home Office right-to-work checks using share codes."""

import hashlib
import secrets
from datetime import date, timedelta

from api.app.modules.integrations.providers import data
from api.app.modules.integrations.providers.base import (
    ProviderUnavailableError,
    RightToWorkOutcome,
    RightToWorkResult,
)


class MockRightToWorkProvider:
    name = "Simulated Home Office Right to Work Service"

    def check(self, share_code: str, date_of_birth: date) -> RightToWorkResult:
        code = share_code.replace(" ", "").upper()
        if code == data.RTW_OUTAGE_SHARE_CODE:
            raise ProviderUnavailableError("Home Office service is not responding")
        reference = f"RTW-{secrets.token_hex(5).upper()}"

        record = data.SHARE_CODES.get(code)
        if record is not None:
            if record["date_of_birth"] != date_of_birth:
                return RightToWorkResult(RightToWorkOutcome.DETAILS_MISMATCH, None, None, reference)
            outcome = RightToWorkOutcome(record["outcome"])
            expiry = record["expiry_date"]
            if expiry and expiry < date.today():
                outcome = RightToWorkOutcome.EXPIRED
            return RightToWorkResult(outcome, expiry, record["restrictions"], reference)

        # Codes outside the dataset follow their first letter (see data.py).
        days = 90 + int(hashlib.sha256(code.encode()).hexdigest(), 16) % 900
        match code[:1]:
            case "U":
                return RightToWorkResult(RightToWorkOutcome.UNLIMITED, None, None, reference)
            case "T":
                return RightToWorkResult(
                    RightToWorkOutcome.TIME_LIMITED, date.today() + timedelta(days=days),
                    "Time-limited permission: follow-up check required before expiry", reference,
                )
            case "N":
                return RightToWorkResult(RightToWorkOutcome.NO_RIGHT_TO_WORK, None, None, reference)
            case "X":
                return RightToWorkResult(
                    RightToWorkOutcome.EXPIRED, date.today() - timedelta(days=days), None, reference
                )
            case _:
                return RightToWorkResult(RightToWorkOutcome.NOT_FOUND, None, None, reference)

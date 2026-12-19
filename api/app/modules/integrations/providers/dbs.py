"""Simulated Disclosure and Barring Service (DBS) checks."""

import hashlib
import secrets
from datetime import date

from api.app.modules.integrations.providers import data
from api.app.modules.integrations.providers.base import (
    DbsLevel,
    DbsOutcome,
    DbsResult,
    ProviderUnavailableError,
)


class MockDbsProvider:
    name = "Simulated DBS Service"

    def request_check(self, first_name: str, last_name: str, date_of_birth: date, level: DbsLevel) -> DbsResult:
        first, last = first_name.strip().lower(), last_name.strip().lower()
        if last == data.DBS_OUTAGE_SURNAME:
            raise ProviderUnavailableError("DBS service is not responding")

        reference = f"DBS-{secrets.token_hex(5).upper()}"
        # Results are deterministic per person, so repeating a check gives the same answer.
        digest = hashlib.sha256(f"{first}|{last}|{date_of_birth.isoformat()}".encode()).hexdigest()
        certificate_number = f"{int(digest[:15], 16) % 10**12:012d}"

        disclosures = data.DBS_RECORDS.get((first, last, date_of_birth), [])
        if disclosures:
            return DbsResult(DbsOutcome.RECORD_FOUND, level, certificate_number, date.today(), disclosures, reference)
        if int(digest, 16) % 10 == 0:  # about 1 in 10 checks are still being processed
            return DbsResult(DbsOutcome.PENDING, level, None, None, [], reference)
        return DbsResult(DbsOutcome.CLEAR, level, certificate_number, date.today(), [], reference)

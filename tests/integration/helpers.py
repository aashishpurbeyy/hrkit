"""Plain helpers shared by the integration tests (fixtures live in conftest.py)."""

from typing import Any

from api.app.core.config import settings
from api.app.core.security import create_access_token
from api.app.modules.auth.models import User
from api.app.modules.integrations.providers.bank import MockBankProvider
from api.app.modules.integrations.providers.base import ProviderUnavailableError

API = settings.api_prefix
PASSWORD = "correct-horse-battery"

Headers = dict[str, str]


def headers_for(user: User) -> Headers:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


def employee_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "first_name": "Priya",
        "last_name": "Shah",
        "email": "priya.shah@example.com",
        "date_of_birth": "1990-05-17",
        "job_title": "Accountant",
        "hire_date": "2024-01-15",
    }
    payload.update(overrides)
    return payload


VALID_ACCOUNT = "12345674"  # passes the simulated bank's Luhn check; not a registered account


class SwitchableBank(MockBankProvider):
    """The simulated bank, with an outage you can switch on mid-test.

    Install with `app.dependency_overrides[get_bank_provider] = lambda: bank`.
    """

    def __init__(self) -> None:
        self.down = False

    def _check_available(self, sort_code: str) -> None:
        if self.down:
            raise ProviderUnavailableError("Bank gateway timed out")
        super()._check_available(sort_code)


def error_code(response) -> str:
    """The `error.code` from the API's own error format (not FastAPI's 422 `detail`)."""
    return response.json()["error"]["code"]

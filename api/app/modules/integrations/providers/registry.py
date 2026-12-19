"""Chooses the external service providers, injected into routes as FastAPI dependencies.

Tests can replace them with `app.dependency_overrides[get_bank_provider] = ...`.
"""

from api.app.core.config import settings
from api.app.core.exceptions import ExternalServiceError
from api.app.modules.integrations.providers.bank import MockBankProvider
from api.app.modules.integrations.providers.base import BankProvider, DbsProvider, RightToWorkProvider
from api.app.modules.integrations.providers.dbs import MockDbsProvider
from api.app.modules.integrations.providers.home_office import MockRightToWorkProvider

_bank = MockBankProvider()
_dbs = MockDbsProvider()
_right_to_work = MockRightToWorkProvider()


def _require_mock_mode() -> None:
    if not settings.external_services_mock:
        raise ExternalServiceError("No live external service is configured; enable EXTERNAL_SERVICES_MOCK")


def get_bank_provider() -> BankProvider:
    _require_mock_mode()
    return _bank


def get_dbs_provider() -> DbsProvider:
    _require_mock_mode()
    return _dbs


def get_right_to_work_provider() -> RightToWorkProvider:
    _require_mock_mode()
    return _right_to_work

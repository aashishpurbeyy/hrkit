"""Fixtures for integration tests: a real database, an HTTP client and signed-in users.

By default each test run uses a fresh SQLite file in a temporary folder. Set TEST_DATABASE_URL
(see tests/conftest.py) to run the same tests against PostgreSQL instead. Every test starts with
empty tables.
"""

import functools
from collections.abc import Callable, Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

import api.app.modules.models  # noqa: F401  (registers every table)
from api.app.core import database
from api.app.core.config import settings
from api.app.core.database import Base
from api.app.core.security import Role
from api.app.main import app
from api.app.modules.auth import service as auth_service
from api.app.modules.auth.models import User
from api.app.modules.auth.schemas import UserCreate
from api.app.modules.departments import service as department_service
from api.app.modules.departments.models import Department
from api.app.modules.departments.schemas import DepartmentCreate
from api.app.modules.employees import service as employee_service
from api.app.modules.employees.models import Employee
from api.app.modules.employees.schemas import EmployeeCreate
from api.app.modules.integrations.providers.bank import MockBankProvider
from api.app.modules.payroll import service as payroll_service
from api.app.modules.payroll.models import PayrollDetail
from api.app.modules.payroll.schemas import PayrollDetailUpsert
from api.app.modules.recruitment import service as recruitment_service
from api.app.modules.recruitment.models import ApplicationStatus, JobApplication, JobPosting
from api.app.modules.recruitment.schemas import ApplicationCreate, JobPostingCreate
from tests.integration.helpers import PASSWORD, VALID_ACCOUNT, Headers, employee_payload, headers_for


@pytest.fixture(scope="session")
def engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    if not settings.is_sqlite:
        yield database.engine  # TEST_DATABASE_URL, e.g. PostgreSQL
        return
    # A file rather than in-memory SQLite, so each session gets its own connection as in production.
    path = tmp_path_factory.mktemp("db") / "hrkit_test.db"
    test_engine = create_engine(f"sqlite:///{path.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(test_engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    yield test_engine
    test_engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def _schema(engine: Engine) -> None:
    # Built once per run; recreating it for every test is about 20x slower than deleting rows.
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture(scope="session")
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture(autouse=True)
def _empty_tables(engine: Engine, _schema: None) -> None:
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):  # children before parents
            connection.execute(table.delete())


@pytest.fixture(scope="session", autouse=True)
def _fast_password_hashing() -> Iterator[None]:
    """Argon2 takes ~60 ms by design. Hash each test password once; verifying stays real."""
    cached_hash = functools.cache(auth_service.hash_password)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(auth_service, "hash_password", cached_hash)
        yield


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """A session for arranging data and checking the database directly."""
    with session_factory() as session:
        yield session


@pytest.fixture
def client(session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Point the app's real get_db at the test database, so its rollback/close handling is tested too.
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()  # in case a test swapped a provider


# --- users and sign-in ---------------------------------------------------------------------------


@pytest.fixture
def make_user(db: Session) -> Callable[..., User]:
    counter = iter(range(1, 10_000))

    def _make(role: Role = Role.EMPLOYEE, email: str | None = None, password: str = PASSWORD, **fields: Any) -> User:
        email = email or f"{role.value}{next(counter)}@example.com"
        user = auth_service.create_user(db, UserCreate(email=email, full_name="Test User", role=role, password=password))
        if fields:
            for name, value in fields.items():
                setattr(user, name, value)
            db.commit()
        return user

    return _make


@pytest.fixture
def auth_headers(make_user: Callable[..., User]) -> Callable[[Role], Headers]:
    """`auth_headers(Role.HR_MANAGER)` creates a user with that role and returns their bearer header."""
    return lambda role: headers_for(make_user(role))


@pytest.fixture
def admin(auth_headers) -> Headers:
    return auth_headers(Role.ADMIN)


@pytest.fixture
def hr(auth_headers) -> Headers:
    return auth_headers(Role.HR_MANAGER)


# --- domain data ---------------------------------------------------------------------------------


@pytest.fixture
def make_department(db: Session) -> Callable[..., Department]:
    def _make(name: str = "Finance", code: str = "FIN", **fields: Any) -> Department:
        return department_service.create_department(db, DepartmentCreate(name=name, code=code, **fields))

    return _make


@pytest.fixture
def make_employee(db: Session) -> Callable[..., Employee]:
    counter = iter(range(1, 10_000))

    def _make(**overrides: Any) -> Employee:
        n = next(counter)
        payload = employee_payload(**({"email": f"employee{n}@example.com", "last_name": f"Shah{n:04d}"} | overrides))
        payload["date_of_birth"] = date.fromisoformat(payload["date_of_birth"])
        return employee_service.create_employee(db, EmployeeCreate(**payload))

    return _make


@pytest.fixture
def make_payroll_detail(db: Session) -> Callable[..., PayrollDetail]:
    """Payroll details for an employee, verified with the simulated bank (valid account by default)."""

    def _make(employee: Employee, **overrides: Any) -> PayrollDetail:
        data = {
            "annual_salary": "36000",
            "bank_account_name": employee.full_name,
            "bank_sort_code": "40-47-85",
            "bank_account_number": VALID_ACCOUNT,
        } | overrides
        return payroll_service.upsert_payroll_detail(
            db, employee.id, PayrollDetailUpsert(**data), MockBankProvider(), requested_by_id=None
        )

    return _make


@pytest.fixture
def make_job(db: Session) -> Callable[..., JobPosting]:
    def _make(**overrides: Any) -> JobPosting:
        data = {"title": "Payroll Assistant", "description": "Helps run the monthly payroll."} | overrides
        return recruitment_service.create_job(db, JobPostingCreate(**data))

    return _make


@pytest.fixture
def make_application(db: Session) -> Callable[..., JobApplication]:
    """An application for `job`, put straight into `status` (skipping the pipeline) for arranging tests."""
    counter = iter(range(1, 10_000))

    def _make(job: JobPosting, status: ApplicationStatus = ApplicationStatus.APPLIED, **overrides: Any) -> JobApplication:
        n = next(counter)
        data = {"first_name": "Sam", "last_name": f"Carter{n}", "email": f"candidate{n}@example.com"} | overrides
        application = recruitment_service.create_application(db, job.id, ApplicationCreate(**data))
        if status != ApplicationStatus.APPLIED:
            application.status = status
            db.commit()
        return application

    return _make

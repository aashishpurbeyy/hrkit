import re
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, EmailStr, Field, computed_field, model_validator

from api.app.core.schemas import ORMModel, UtcDatetimeOut
from api.app.modules.departments.schemas import DepartmentRef
from api.app.modules.employees.models import (
    DbsStatus,
    EmployeeStatus,
    EmploymentType,
    RightToWorkStatus,
)

_NI_PATTERN = re.compile(r"^[A-CEGHJ-PR-TW-Z]{2}\d{6}[A-D]$")


def _normalise_ni(value: object) -> object:
    return value.replace(" ", "").upper() if isinstance(value, str) else value


def _check_ni(value: str) -> str:
    if not _NI_PATTERN.match(value):
        raise ValueError("must be a valid UK National Insurance number, e.g. AB123456C")
    return value


def _check_date_of_birth(value: date) -> date:
    today = date.today()
    age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
    if not 16 <= age <= 100:
        raise ValueError("employee must be between 16 and 100 years old")
    return value


NINumber = Annotated[str, BeforeValidator(_normalise_ni), AfterValidator(_check_ni)]
DateOfBirth = Annotated[date, AfterValidator(_check_date_of_birth)]
Phone = Annotated[str, Field(max_length=30, pattern=r"^\+?[0-9 ()-]{7,30}$")]
Name = Annotated[str, Field(min_length=1, max_length=100)]


class EmployeeCreate(BaseModel):
    first_name: Name
    last_name: Name
    email: EmailStr
    phone: Phone | None = None
    date_of_birth: DateOfBirth
    national_insurance_number: NINumber | None = None
    address: str | None = Field(default=None, max_length=255)
    job_title: str = Field(min_length=2, max_length=100)
    employment_type: EmploymentType = EmploymentType.FULL_TIME
    status: EmployeeStatus = EmployeeStatus.ACTIVE
    hire_date: date = Field(default_factory=date.today)
    department_id: int | None = None


class EmployeeUpdate(BaseModel):
    first_name: Name | None = None
    last_name: Name | None = None
    email: EmailStr | None = None
    phone: Phone | None = None
    date_of_birth: DateOfBirth | None = None
    national_insurance_number: NINumber | None = None
    address: str | None = Field(default=None, max_length=255)
    job_title: str | None = Field(default=None, min_length=2, max_length=100)
    employment_type: EmploymentType | None = None
    status: EmployeeStatus | None = None
    hire_date: date | None = None
    termination_date: date | None = None
    department_id: int | None = None

    @model_validator(mode="after")
    def _termination_date_needs_status(self) -> "EmployeeUpdate":
        if self.termination_date and self.status not in (None, EmployeeStatus.TERMINATED):
            raise ValueError("termination_date can only be set when status is 'terminated'")
        return self


class EmployeeRef(ORMModel):
    """Short form used inside other resources."""

    id: int
    employee_number: str
    full_name: str


class DirectoryEntry(ORMModel):
    """What every signed-in user may see about a colleague: no personal or HR-only details.

    Whether someone is on leave is shared so colleagues know they're away; other statuses
    (such as suspended) stay private.
    """

    id: int
    full_name: str
    email: str
    job_title: str
    hire_date: date
    department_id: int | None
    department: DepartmentRef | None
    status: EmployeeStatus = Field(exclude=True)

    @computed_field
    @property
    def on_leave(self) -> bool:
        return self.status == EmployeeStatus.ON_LEAVE


class EmployeeRead(ORMModel):
    id: int
    employee_number: str
    first_name: str
    last_name: str
    full_name: str
    email: str
    phone: str | None
    date_of_birth: date
    national_insurance_number: str | None
    address: str | None
    job_title: str
    employment_type: EmploymentType
    status: EmployeeStatus
    hire_date: date
    termination_date: date | None
    department_id: int | None
    department: DepartmentRef | None
    dbs_status: DbsStatus
    right_to_work_status: RightToWorkStatus
    right_to_work_expiry: date | None
    created_at: UtcDatetimeOut
    updated_at: UtcDatetimeOut

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import AnyHttpUrl, BaseModel, EmailStr, Field, model_validator

from api.app.core.schemas import ORMModel, UtcDatetimeIn, UtcDatetimeOut
from api.app.modules.departments.schemas import DepartmentRef
from api.app.modules.employees.models import EmploymentType
from api.app.modules.employees.schemas import DateOfBirth, EmployeeRead, Name, NINumber, Phone
from api.app.modules.recruitment.models import (
    ApplicationStatus,
    InterviewStatus,
    InterviewType,
    JobStatus,
)

Salary = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


def _check_salary_range(salary_min: Decimal | None, salary_max: Decimal | None) -> None:
    if salary_min is not None and salary_max is not None and salary_max < salary_min:
        raise ValueError("salary_max must be greater than or equal to salary_min")


# Job postings

class JobPostingCreate(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    department_id: int | None = None
    description: str = Field(min_length=10, max_length=10_000)
    employment_type: EmploymentType = EmploymentType.FULL_TIME
    location: str | None = Field(default=None, max_length=100)
    salary_min: Salary | None = None
    salary_max: Salary | None = None
    vacancies: int = Field(default=1, ge=1, le=100)
    status: JobStatus = JobStatus.OPEN
    opening_date: date = Field(default_factory=date.today)
    closing_date: date | None = None

    @model_validator(mode="after")
    def _check(self) -> "JobPostingCreate":
        _check_salary_range(self.salary_min, self.salary_max)
        if self.closing_date and self.closing_date < self.opening_date:
            raise ValueError("closing_date must be on or after opening_date")
        if self.status not in (JobStatus.DRAFT, JobStatus.OPEN):
            raise ValueError("new job postings must be 'draft' or 'open'")
        return self


class JobPostingUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=150)
    department_id: int | None = None
    description: str | None = Field(default=None, min_length=10, max_length=10_000)
    employment_type: EmploymentType | None = None
    location: str | None = Field(default=None, max_length=100)
    salary_min: Salary | None = None
    salary_max: Salary | None = None
    vacancies: int | None = Field(default=None, ge=1, le=100)
    status: JobStatus | None = None
    opening_date: date | None = None
    closing_date: date | None = None


class JobRef(ORMModel):
    id: int
    reference: str
    title: str


class JobPostingRead(ORMModel):
    id: int
    reference: str
    title: str
    department_id: int | None
    department: DepartmentRef | None
    description: str
    employment_type: EmploymentType
    location: str | None
    salary_min: Decimal | None
    salary_max: Decimal | None
    vacancies: int
    status: JobStatus
    opening_date: date
    closing_date: date | None
    application_count: int = 0
    created_at: UtcDatetimeOut
    updated_at: UtcDatetimeOut


# Applications

class ApplicationCreate(BaseModel):
    first_name: Name
    last_name: Name
    email: EmailStr
    phone: Phone | None = None
    cv_url: AnyHttpUrl | None = None
    cover_letter: str | None = Field(default=None, max_length=10_000)
    source: str | None = Field(default=None, max_length=50, description="e.g. website, referral, agency")


class ApplicationUpdate(BaseModel):
    first_name: Name | None = None
    last_name: Name | None = None
    email: EmailStr | None = None
    phone: Phone | None = None
    cv_url: AnyHttpUrl | None = None
    cover_letter: str | None = Field(default=None, max_length=10_000)
    source: str | None = Field(default=None, max_length=50)
    notes: str | None = Field(default=None, max_length=10_000)


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus
    reason: str | None = Field(default=None, max_length=255, description="Recorded when rejecting")
    notes: str | None = Field(default=None, max_length=10_000)


class ApplicationRead(ORMModel):
    id: int
    job: JobRef
    first_name: str
    last_name: str
    full_name: str
    email: str
    phone: str | None
    cv_url: str | None
    cover_letter: str | None
    source: str | None
    status: ApplicationStatus
    applied_at: UtcDatetimeOut
    notes: str | None
    rejection_reason: str | None
    employee_id: int | None
    created_at: UtcDatetimeOut
    updated_at: UtcDatetimeOut


class HireRequest(BaseModel):
    """Details needed to turn an applicant with an offer into an employee."""

    date_of_birth: DateOfBirth
    hire_date: date = Field(default_factory=date.today)
    job_title: str | None = Field(default=None, min_length=2, max_length=100, description="Defaults to the job title")
    department_id: int | None = Field(default=None, description="Defaults to the job's department")
    national_insurance_number: NINumber | None = None
    address: str | None = Field(default=None, max_length=255)


class HireResult(BaseModel):
    application: ApplicationRead
    employee: EmployeeRead


# Interviews

class InterviewerOption(ORMModel):
    """A colleague who can be booked to interview: just enough to pick them from a list."""

    id: int
    full_name: str


class InterviewCreate(BaseModel):
    scheduled_at: UtcDatetimeIn = Field(description="Start time; include a timezone, otherwise UTC is assumed")
    duration_minutes: int = Field(default=60, ge=15, le=480)
    interview_type: InterviewType = InterviewType.VIDEO
    interviewer_id: int | None = None
    location: str | None = Field(default=None, max_length=255, description="Room or video link")
    round: int = Field(default=1, ge=1, le=10)


class InterviewUpdate(BaseModel):
    scheduled_at: UtcDatetimeIn | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    interview_type: InterviewType | None = None
    interviewer_id: int | None = None
    location: str | None = Field(default=None, max_length=255)
    round: int | None = Field(default=None, ge=1, le=10)
    status: InterviewStatus | None = None
    feedback: str | None = Field(default=None, max_length=10_000)
    score: int | None = Field(default=None, ge=1, le=5, description="1 (poor) to 5 (excellent)")


class InterviewRead(ORMModel):
    id: int
    application_id: int
    job: JobRef
    candidate_name: str
    interviewer_id: int | None
    interviewer_name: str | None
    interview_type: InterviewType
    round: int
    scheduled_at: UtcDatetimeOut
    ends_at: UtcDatetimeOut
    duration_minutes: int
    location: str | None
    status: InterviewStatus
    feedback: str | None
    score: int | None
    created_at: UtcDatetimeOut


# Reporting

class JobPipeline(BaseModel):
    job: JobRef
    status: JobStatus
    applications: int
    by_status: dict[ApplicationStatus, int]


class RecruitmentSummary(BaseModel):
    open_jobs: int
    total_applications: int
    applications_by_status: dict[ApplicationStatus, int]
    interviews_next_7_days: int
    pipelines: list[JobPipeline]

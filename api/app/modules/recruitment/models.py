from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.app.core.database import Base, TimestampMixin, str_enum, utcnow
from api.app.modules.employees.models import EmploymentType

if TYPE_CHECKING:
    from api.app.modules.auth.models import User
    from api.app.modules.departments.models import Department
    from api.app.modules.integrations.models import ExternalCheck


class JobStatus(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    CLOSED = "closed"
    FILLED = "filled"


class ApplicationStatus(StrEnum):
    APPLIED = "applied"
    SCREENING = "screening"
    INTERVIEW = "interview"
    OFFERED = "offered"
    HIRED = "hired"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class InterviewType(StrEnum):
    PHONE = "phone"
    VIDEO = "video"
    IN_PERSON = "in_person"
    TECHNICAL = "technical"
    PANEL = "panel"


class InterviewStatus(StrEnum):
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class JobPosting(TimestampMixin, Base):
    __tablename__ = "job_postings"

    reference: Mapped[str] = mapped_column(String(20), unique=True)
    title: Mapped[str] = mapped_column(String(150))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    description: Mapped[str] = mapped_column(Text)
    employment_type: Mapped[EmploymentType] = mapped_column(
        str_enum(EmploymentType), default=EmploymentType.FULL_TIME
    )
    location: Mapped[str | None] = mapped_column(String(100))
    salary_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    salary_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    vacancies: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[JobStatus] = mapped_column(str_enum(JobStatus), default=JobStatus.OPEN, index=True)
    opening_date: Mapped[date] = mapped_column(Date)
    closing_date: Mapped[date | None] = mapped_column(Date)

    department: Mapped["Department | None"] = relationship(back_populates="job_postings")
    applications: Mapped[list["JobApplication"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class JobApplication(TimestampMixin, Base):
    __tablename__ = "job_applications"
    __table_args__ = (UniqueConstraint("job_id", "email", name="uq_application_job_email"),)

    job_id: Mapped[int] = mapped_column(ForeignKey("job_postings.id"), index=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), index=True)
    phone: Mapped[str | None] = mapped_column(String(30))
    cv_url: Mapped[str | None] = mapped_column(String(500))
    cover_letter: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[ApplicationStatus] = mapped_column(
        str_enum(ApplicationStatus), default=ApplicationStatus.APPLIED, index=True
    )
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    notes: Mapped[str | None] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(String(255))
    # Set when the candidate is hired and becomes an employee.
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"))

    job: Mapped[JobPosting] = relationship(back_populates="applications")
    interviews: Mapped[list["Interview"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", order_by="Interview.scheduled_at"
    )
    external_checks: Mapped[list["ExternalCheck"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Interview(TimestampMixin, Base):
    __tablename__ = "interviews"
    __table_args__ = (Index("ix_interviews_interviewer_time", "interviewer_id", "scheduled_at"),)

    application_id: Mapped[int] = mapped_column(ForeignKey("job_applications.id"), index=True)
    interviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    interview_type: Mapped[InterviewType] = mapped_column(str_enum(InterviewType), default=InterviewType.VIDEO)
    round: Mapped[int] = mapped_column(Integer, default=1)
    # Stored as naive UTC so overlap checks work the same on every database.
    scheduled_at: Mapped[datetime] = mapped_column(DateTime)
    ends_at: Mapped[datetime] = mapped_column(DateTime)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    location: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[InterviewStatus] = mapped_column(
        str_enum(InterviewStatus), default=InterviewStatus.SCHEDULED, index=True
    )
    feedback: Mapped[str | None] = mapped_column(Text)
    score: Mapped[int | None] = mapped_column(Integer)

    application: Mapped[JobApplication] = relationship(back_populates="interviews")
    interviewer: Mapped["User | None"] = relationship()

    @property
    def job(self) -> "JobPosting":
        """The job the candidate applied for."""
        return self.application.job

    @property
    def candidate_name(self) -> str:
        return self.application.full_name

    @property
    def interviewer_name(self) -> str | None:
        return self.interviewer.full_name if self.interviewer else None

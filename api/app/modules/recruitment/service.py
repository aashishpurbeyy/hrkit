import secrets
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from api.app.core.database import apply_updates, paginate
from api.app.core.exceptions import ConflictError, NotFoundError, ValidationError
from api.app.modules.auth.models import User
from api.app.modules.departments.models import Department
from api.app.modules.employees.models import Employee
from api.app.modules.employees.schemas import EmployeeCreate
from api.app.modules.employees.service import create_employee
from api.app.modules.recruitment.models import (
    ApplicationStatus,
    Interview,
    InterviewStatus,
    JobApplication,
    JobPosting,
    JobStatus,
)
from api.app.modules.recruitment.schemas import (
    ApplicationCreate,
    ApplicationStatusUpdate,
    ApplicationUpdate,
    HireRequest,
    InterviewCreate,
    InterviewUpdate,
    JobPipeline,
    JobPostingCreate,
    JobPostingRead,
    JobPostingUpdate,
    JobRef,
    RecruitmentSummary,
)

# Which status an application can move to from each status.
ALLOWED_TRANSITIONS: dict[ApplicationStatus, set[ApplicationStatus]] = {
    ApplicationStatus.APPLIED: {ApplicationStatus.SCREENING, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN},
    ApplicationStatus.SCREENING: {ApplicationStatus.INTERVIEW, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN},
    ApplicationStatus.INTERVIEW: {ApplicationStatus.OFFERED, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN},
    ApplicationStatus.OFFERED: {ApplicationStatus.HIRED, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN},
    ApplicationStatus.HIRED: set(),
    ApplicationStatus.REJECTED: set(),
    ApplicationStatus.WITHDRAWN: set(),
}
CLOSED_STATUSES = {ApplicationStatus.HIRED, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN}
INTERVIEWABLE_STATUSES = {ApplicationStatus.SCREENING, ApplicationStatus.INTERVIEW}


def _naive_utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _check_department_exists(db: Session, department_id: int | None) -> None:
    if department_id is not None and db.get(Department, department_id) is None:
        raise NotFoundError("Department not found", {"department_id": department_id})


# Job postings

def get_job(db: Session, job_id: int) -> JobPosting:
    job = db.get(JobPosting, job_id)
    if job is None:
        raise NotFoundError("Job posting not found", {"job_id": job_id})
    return job


def application_counts(db: Session, job_ids: list[int]) -> dict[int, int]:
    if not job_ids:
        return {}
    rows = db.execute(
        select(JobApplication.job_id, func.count(JobApplication.id))
        .where(JobApplication.job_id.in_(job_ids))
        .group_by(JobApplication.job_id)
    )
    return dict(rows.all())


def to_job_reads(db: Session, jobs: list[JobPosting]) -> list[JobPostingRead]:
    counts = application_counts(db, [j.id for j in jobs])
    return [
        JobPostingRead.model_validate(j).model_copy(update={"application_count": counts.get(j.id, 0)}) for j in jobs
    ]


def list_jobs(
    db: Session,
    skip: int,
    limit: int,
    status: JobStatus | None = None,
    department_id: int | None = None,
    search: str | None = None,
) -> tuple[list[JobPosting], int]:
    stmt = select(JobPosting).options(selectinload(JobPosting.department)).order_by(JobPosting.id.desc())
    if status is not None:
        stmt = stmt.where(JobPosting.status == status)
    if department_id is not None:
        stmt = stmt.where(JobPosting.department_id == department_id)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(or_(JobPosting.title.ilike(term), JobPosting.reference.ilike(term)))
    return paginate(db, stmt, skip, limit)


def create_job(db: Session, data: JobPostingCreate) -> JobPosting:
    _check_department_exists(db, data.department_id)
    job = JobPosting(**data.model_dump(), reference=f"JOB-{secrets.token_hex(3).upper()}")
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def update_job(db: Session, job_id: int, data: JobPostingUpdate) -> JobPosting:
    job = get_job(db, job_id)
    if "department_id" in data.model_fields_set:
        _check_department_exists(db, data.department_id)
    apply_updates(job, data)
    if job.salary_min is not None and job.salary_max is not None and job.salary_max < job.salary_min:
        raise ValidationError("salary_max must be greater than or equal to salary_min")
    if job.closing_date and job.closing_date < job.opening_date:
        raise ValidationError("closing_date must be on or after opening_date")
    db.commit()
    db.refresh(job)
    return job


def delete_job(db: Session, job_id: int) -> None:
    job = get_job(db, job_id)
    if db.scalar(select(JobApplication.id).where(JobApplication.job_id == job_id).limit(1)) is not None:
        raise ConflictError("This job has applications; close it instead of deleting it")
    db.delete(job)
    db.commit()


# Applications

def get_application(db: Session, application_id: int) -> JobApplication:
    application = db.get(JobApplication, application_id)
    if application is None:
        raise NotFoundError("Job application not found", {"application_id": application_id})
    return application


def _url_to_str(values: dict) -> dict:
    if values.get("cv_url") is not None:
        values["cv_url"] = str(values["cv_url"])
    return values


def _ensure_not_duplicate(db: Session, job_id: int, email: str, exclude_id: int | None = None) -> None:
    stmt = select(JobApplication.id).where(JobApplication.job_id == job_id, JobApplication.email == email)
    if exclude_id is not None:
        stmt = stmt.where(JobApplication.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise ConflictError("This candidate has already applied for this job", {"email": email})


def list_applications(
    db: Session,
    skip: int,
    limit: int,
    job_id: int | None = None,
    status: ApplicationStatus | None = None,
    search: str | None = None,
) -> tuple[list[JobApplication], int]:
    stmt = select(JobApplication).options(selectinload(JobApplication.job)).order_by(JobApplication.applied_at.desc(), JobApplication.id.desc())
    if job_id is not None:
        stmt = stmt.where(JobApplication.job_id == job_id)
    if status is not None:
        stmt = stmt.where(JobApplication.status == status)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                JobApplication.first_name.ilike(term),
                JobApplication.last_name.ilike(term),
                JobApplication.email.ilike(term),
            )
        )
    return paginate(db, stmt, skip, limit)


def create_application(db: Session, job_id: int, data: ApplicationCreate) -> JobApplication:
    job = get_job(db, job_id)
    if job.status != JobStatus.OPEN:
        raise ConflictError(f"This job is not accepting applications (status: {job.status})")
    if job.closing_date and job.closing_date < date.today():
        raise ConflictError("The closing date for this job has passed")
    email = data.email.lower()
    _ensure_not_duplicate(db, job.id, email)
    values = _url_to_str(data.model_dump(exclude={"email"}))
    application = JobApplication(**values, email=email, job_id=job.id)
    db.add(application)
    db.commit()
    db.refresh(application)
    return application


def update_application(db: Session, application_id: int, data: ApplicationUpdate) -> JobApplication:
    application = get_application(db, application_id)
    if data.email is not None:
        data.email = data.email.lower()
        _ensure_not_duplicate(db, application.job_id, data.email, exclude_id=application.id)
    apply_updates(application, data)
    if application.cv_url is not None:
        application.cv_url = str(application.cv_url)
    db.commit()
    db.refresh(application)
    return application


def _cancel_upcoming_interviews(application: JobApplication) -> None:
    for interview in application.interviews:
        if interview.status == InterviewStatus.SCHEDULED:
            interview.status = InterviewStatus.CANCELLED


def change_status(db: Session, application_id: int, data: ApplicationStatusUpdate) -> JobApplication:
    application = get_application(db, application_id)
    current, target = application.status, data.status
    if target == ApplicationStatus.HIRED:
        raise ValidationError("Use the hire endpoint to hire a candidate, so an employee record is created")
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ConflictError(
            f"Cannot move an application from '{current}' to '{target}'",
            {"allowed": sorted(s.value for s in ALLOWED_TRANSITIONS[current])},
        )
    application.status = target
    if target == ApplicationStatus.REJECTED:
        application.rejection_reason = data.reason
    if data.notes is not None:
        application.notes = data.notes
    if target in CLOSED_STATUSES:
        _cancel_upcoming_interviews(application)
    db.commit()
    db.refresh(application)
    return application


def hire_applicant(db: Session, application_id: int, data: HireRequest) -> tuple[JobApplication, Employee]:
    """Turn an applicant with an offer into an employee, and mark the job filled when all vacancies are."""
    application = get_application(db, application_id)
    if application.status != ApplicationStatus.OFFERED:
        raise ConflictError("Only applicants with an offer can be hired")
    job = application.job
    employee = create_employee(
        db,
        EmployeeCreate(
            first_name=application.first_name,
            last_name=application.last_name,
            email=application.email,
            phone=application.phone,
            date_of_birth=data.date_of_birth,
            national_insurance_number=data.national_insurance_number,
            address=data.address,
            job_title=data.job_title or job.title,
            employment_type=job.employment_type,
            hire_date=data.hire_date,
            department_id=data.department_id if data.department_id is not None else job.department_id,
        ),
    )
    application.status = ApplicationStatus.HIRED
    application.employee_id = employee.id
    _cancel_upcoming_interviews(application)
    db.flush()  # so the count below includes this hire

    hired = db.scalar(
        select(func.count(JobApplication.id)).where(
            JobApplication.job_id == job.id, JobApplication.status == ApplicationStatus.HIRED
        )
    ) or 0
    if hired >= job.vacancies:
        job.status = JobStatus.FILLED
    db.commit()
    db.refresh(application)
    return application, employee


def delete_application(db: Session, application_id: int) -> None:
    application = get_application(db, application_id)
    if application.status == ApplicationStatus.HIRED:
        raise ConflictError("Hired applications are kept as a record of the hire")
    db.delete(application)
    db.commit()


# Interviews

def get_interview(db: Session, interview_id: int) -> Interview:
    interview = db.get(Interview, interview_id)
    if interview is None:
        raise NotFoundError("Interview not found", {"interview_id": interview_id})
    return interview


def list_interviewers(db: Session) -> list[User]:
    """Active users who can be booked as interviewers, by name."""
    return list(db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)))


def _check_interviewer(db: Session, interviewer_id: int | None) -> None:
    if interviewer_id is None:
        return
    user = db.get(User, interviewer_id)
    if user is None or not user.is_active:
        raise NotFoundError("Interviewer not found or inactive", {"interviewer_id": interviewer_id})


def _check_slot_free(
    db: Session, interviewer_id: int | None, start: datetime, end: datetime, exclude_id: int | None = None
) -> None:
    if interviewer_id is None:
        return
    stmt = select(Interview).where(
        Interview.interviewer_id == interviewer_id,
        Interview.status == InterviewStatus.SCHEDULED,
        Interview.scheduled_at < end,
        Interview.ends_at > start,
    )
    if exclude_id is not None:
        stmt = stmt.where(Interview.id != exclude_id)
    clash = db.scalar(stmt.limit(1))
    if clash is not None:
        raise ConflictError(
            "The interviewer already has an interview at this time",
            {"conflicting_interview_id": clash.id},
        )


def list_interviews(
    db: Session,
    skip: int,
    limit: int,
    application_id: int | None = None,
    interviewer_id: int | None = None,
    status: InterviewStatus | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> tuple[list[Interview], int]:
    stmt = (
        select(Interview)
        .options(
            selectinload(Interview.application).selectinload(JobApplication.job),
            selectinload(Interview.interviewer),
        )
        .order_by(Interview.scheduled_at, Interview.id)
    )
    if application_id is not None:
        stmt = stmt.where(Interview.application_id == application_id)
    if interviewer_id is not None:
        stmt = stmt.where(Interview.interviewer_id == interviewer_id)
    if status is not None:
        stmt = stmt.where(Interview.status == status)
    if date_from is not None:
        stmt = stmt.where(Interview.scheduled_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Interview.scheduled_at < date_to)
    return paginate(db, stmt, skip, limit)


def schedule_interview(db: Session, application_id: int, data: InterviewCreate) -> Interview:
    application = get_application(db, application_id)
    if application.status not in INTERVIEWABLE_STATUSES:
        raise ConflictError(f"Interviews can't be scheduled for an application in '{application.status}' status")
    if data.scheduled_at <= _naive_utc_now():
        raise ValidationError("Interviews must be scheduled in the future")
    ends_at = data.scheduled_at + timedelta(minutes=data.duration_minutes)
    _check_interviewer(db, data.interviewer_id)
    _check_slot_free(db, data.interviewer_id, data.scheduled_at, ends_at)

    interview = Interview(**data.model_dump(), ends_at=ends_at)
    application.interviews.append(interview)
    if application.status == ApplicationStatus.SCREENING:
        application.status = ApplicationStatus.INTERVIEW
    db.commit()
    db.refresh(interview)
    return interview


def update_interview(db: Session, interview_id: int, data: InterviewUpdate) -> Interview:
    """Reschedule an interview, or record its outcome with status, feedback and score."""
    interview = get_interview(db, interview_id)
    fields = data.model_fields_set
    rescheduling = bool(fields & {"scheduled_at", "duration_minutes", "interviewer_id"})
    # Setting a cancelled (or otherwise finished) interview back to scheduled books its slot again.
    reopening = data.status == InterviewStatus.SCHEDULED and interview.status != InterviewStatus.SCHEDULED

    if rescheduling and interview.status != InterviewStatus.SCHEDULED:
        raise ConflictError("Only scheduled interviews can be rescheduled")
    if "interviewer_id" in fields:
        _check_interviewer(db, data.interviewer_id)

    apply_updates(interview, data)
    interview.ends_at = interview.scheduled_at + timedelta(minutes=interview.duration_minutes)

    if rescheduling or reopening:
        if ("scheduled_at" in fields or reopening) and interview.scheduled_at <= _naive_utc_now():
            raise ValidationError("Interviews must be scheduled in the future")
        _check_slot_free(db, interview.interviewer_id, interview.scheduled_at, interview.ends_at, exclude_id=interview.id)
    if interview.score is not None and interview.status != InterviewStatus.COMPLETED:
        raise ValidationError("A score can only be given for a completed interview")

    db.commit()
    db.refresh(interview)
    return interview


def delete_interview(db: Session, interview_id: int) -> None:
    db.delete(get_interview(db, interview_id))
    db.commit()


# Reporting

def recruitment_summary(db: Session) -> RecruitmentSummary:
    open_jobs = db.scalar(select(func.count(JobPosting.id)).where(JobPosting.status == JobStatus.OPEN)) or 0
    rows = db.execute(
        select(JobApplication.job_id, JobApplication.status, func.count(JobApplication.id)).group_by(
            JobApplication.job_id, JobApplication.status
        )
    ).all()

    overall: dict[ApplicationStatus, int] = defaultdict(int)
    per_job: dict[int, dict[ApplicationStatus, int]] = defaultdict(dict)
    for job_id, status, count in rows:
        overall[status] += count
        per_job[job_id][status] = count

    now = _naive_utc_now()
    upcoming = db.scalar(
        select(func.count(Interview.id)).where(
            Interview.status == InterviewStatus.SCHEDULED,
            Interview.scheduled_at >= now,
            Interview.scheduled_at < now + timedelta(days=7),
        )
    ) or 0

    jobs = db.scalars(
        select(JobPosting).where(JobPosting.status.in_([JobStatus.OPEN, JobStatus.CLOSED])).order_by(JobPosting.id)
    ).all()
    return RecruitmentSummary(
        open_jobs=open_jobs,
        total_applications=sum(overall.values()),
        applications_by_status=dict(overall),
        interviews_next_7_days=upcoming,
        pipelines=[
            JobPipeline(
                job=JobRef.model_validate(job),
                status=job.status,
                applications=sum(per_job[job.id].values()),
                by_status=per_job[job.id],
            )
            for job in jobs
        ],
    )

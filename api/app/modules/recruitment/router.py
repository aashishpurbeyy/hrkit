from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.app.core.dependencies import CurrentUser, DbSession, PaginationDep, require_roles
from api.app.core.schemas import Page, UtcDatetimeIn, to_page
from api.app.core.security import Role
from api.app.modules.employees.schemas import EmployeeRead
from api.app.modules.recruitment import service
from api.app.modules.recruitment.models import ApplicationStatus, InterviewStatus, JobStatus
from api.app.modules.recruitment.schemas import (
    InterviewerOption,
    ApplicationCreate,
    ApplicationRead,
    ApplicationStatusUpdate,
    ApplicationUpdate,
    HireRequest,
    HireResult,
    InterviewCreate,
    InterviewRead,
    InterviewUpdate,
    JobPostingCreate,
    JobPostingRead,
    JobPostingUpdate,
    RecruitmentSummary,
)

router = APIRouter(prefix="/recruitment", tags=["Recruitment"])

Recruiter = Annotated[CurrentUser, Depends(require_roles(Role.RECRUITER, Role.HR_MANAGER))]
HrManager = Annotated[CurrentUser, Depends(require_roles(Role.HR_MANAGER))]


@router.get("/summary", response_model=RecruitmentSummary)
def recruitment_summary(_: Recruiter, db: DbSession) -> RecruitmentSummary:
    """Open jobs, applications by status and upcoming interviews."""
    return service.recruitment_summary(db)


# Job postings

@router.get("/jobs", response_model=Page[JobPostingRead])
def list_jobs(
    _: Recruiter,
    db: DbSession,
    page: PaginationDep,
    status: JobStatus | None = None,
    department_id: int | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[JobPostingRead]:
    items, total = service.list_jobs(db, page.skip, page.limit, status, department_id, search)
    return Page[JobPostingRead](items=service.to_job_reads(db, items), total=total, skip=page.skip, limit=page.limit)


@router.post("/jobs", response_model=JobPostingRead, status_code=status.HTTP_201_CREATED)
def create_job(data: JobPostingCreate, _: Recruiter, db: DbSession) -> JobPostingRead:
    return service.to_job_reads(db, [service.create_job(db, data)])[0]


@router.get("/jobs/{job_id}", response_model=JobPostingRead)
def get_job(job_id: int, _: Recruiter, db: DbSession) -> JobPostingRead:
    return service.to_job_reads(db, [service.get_job(db, job_id)])[0]


@router.patch("/jobs/{job_id}", response_model=JobPostingRead)
def update_job(job_id: int, data: JobPostingUpdate, _: Recruiter, db: DbSession) -> JobPostingRead:
    return service.to_job_reads(db, [service.update_job(db, job_id, data)])[0]


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(job_id: int, _: Recruiter, db: DbSession) -> None:
    """Delete a job with no applications. Jobs with applications should be closed instead."""
    service.delete_job(db, job_id)


# Applications

@router.post("/jobs/{job_id}/applications", response_model=ApplicationRead, status_code=status.HTTP_201_CREATED)
def create_application(job_id: int, data: ApplicationCreate, _: Recruiter, db: DbSession) -> ApplicationRead:
    """Record a candidate's application for an open job."""
    return ApplicationRead.model_validate(service.create_application(db, job_id, data))


@router.get("/applications", response_model=Page[ApplicationRead])
def list_applications(
    _: Recruiter,
    db: DbSession,
    page: PaginationDep,
    job_id: int | None = None,
    status: ApplicationStatus | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[ApplicationRead]:
    items, total = service.list_applications(db, page.skip, page.limit, job_id, status, search)
    return to_page(ApplicationRead, items, total, page)


@router.get("/applications/{application_id}", response_model=ApplicationRead)
def get_application(application_id: int, _: Recruiter, db: DbSession) -> ApplicationRead:
    return ApplicationRead.model_validate(service.get_application(db, application_id))


@router.patch("/applications/{application_id}", response_model=ApplicationRead)
def update_application(
    application_id: int, data: ApplicationUpdate, _: Recruiter, db: DbSession
) -> ApplicationRead:
    return ApplicationRead.model_validate(service.update_application(db, application_id, data))


@router.patch("/applications/{application_id}/status", response_model=ApplicationRead)
def change_application_status(
    application_id: int, data: ApplicationStatusUpdate, _: Recruiter, db: DbSession
) -> ApplicationRead:
    """Move an application through the pipeline: applied → screening → interview → offered.

    Applications can be rejected or withdrawn at any open stage. Use the hire endpoint to hire.
    """
    return ApplicationRead.model_validate(service.change_status(db, application_id, data))


@router.post("/applications/{application_id}/hire", response_model=HireResult, status_code=status.HTTP_201_CREATED)
def hire_applicant(application_id: int, data: HireRequest, _: HrManager, db: DbSession) -> HireResult:
    """Hire a candidate with an offer and create their employee record."""
    application, employee = service.hire_applicant(db, application_id, data)
    return HireResult(
        application=ApplicationRead.model_validate(application),
        employee=EmployeeRead.model_validate(employee),
    )


@router.delete("/applications/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(application_id: int, _: Recruiter, db: DbSession) -> None:
    service.delete_application(db, application_id)


# Interviews

@router.post(
    "/applications/{application_id}/interviews", response_model=InterviewRead, status_code=status.HTTP_201_CREATED
)
def schedule_interview(application_id: int, data: InterviewCreate, _: Recruiter, db: DbSession) -> InterviewRead:
    """Schedule an interview. The interviewer can't be double-booked."""
    return InterviewRead.model_validate(service.schedule_interview(db, application_id, data))


@router.get("/interviewers", response_model=list[InterviewerOption])
def list_interviewers(_: Recruiter, db: DbSession) -> list[InterviewerOption]:
    """Active colleagues who can be booked to interview (names only)."""
    return [InterviewerOption.model_validate(u) for u in service.list_interviewers(db)]


@router.get("/interviews", response_model=Page[InterviewRead])
def list_interviews(
    _: Recruiter,
    db: DbSession,
    page: PaginationDep,
    application_id: int | None = None,
    interviewer_id: int | None = None,
    status: InterviewStatus | None = None,
    date_from: UtcDatetimeIn | None = None,
    date_to: UtcDatetimeIn | None = None,
) -> Page[InterviewRead]:
    items, total = service.list_interviews(
        db, page.skip, page.limit, application_id, interviewer_id, status, date_from, date_to
    )
    return to_page(InterviewRead, items, total, page)


@router.get("/interviews/{interview_id}", response_model=InterviewRead)
def get_interview(interview_id: int, _: Recruiter, db: DbSession) -> InterviewRead:
    return InterviewRead.model_validate(service.get_interview(db, interview_id))


@router.patch("/interviews/{interview_id}", response_model=InterviewRead)
def update_interview(interview_id: int, data: InterviewUpdate, _: Recruiter, db: DbSession) -> InterviewRead:
    """Reschedule an interview, or record the outcome (status, feedback and a 1-5 score)."""
    return InterviewRead.model_validate(service.update_interview(db, interview_id, data))


@router.delete("/interviews/{interview_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_interview(interview_id: int, _: Recruiter, db: DbSession) -> None:
    service.delete_interview(db, interview_id)

"""Recruitment (/recruitment): job postings, applications, hiring, interviews and the summary."""

import re
from datetime import UTC, date, datetime, timedelta

import pytest

from api.app.core.security import Role
from api.app.modules.employees.models import Employee
from api.app.modules.recruitment.models import ApplicationStatus, Interview, JobApplication, JobStatus
from tests.integration.helpers import API, error_code

R = f"{API}/recruitment"


@pytest.fixture
def recruiter(auth_headers):
    return auth_headers(Role.RECRUITER)


@pytest.fixture
def interviewer(make_user):
    return make_user(Role.HR_MANAGER, full_name="Dana Interviewer")


def at(days: int, hour: int = 10, minute: int = 0) -> str:
    """A UTC time `days` from now (always in the future for days >= 1)."""
    moment = (datetime.now(UTC) + timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    return moment.isoformat().replace("+00:00", "Z")


def parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def job_body(**overrides):
    return {"title": "Payroll Assistant", "description": "Helps run the monthly payroll."} | overrides


def applicant(**overrides):
    return {"first_name": "Alex", "last_name": "Reed", "email": "alex.reed@example.com"} | overrides


def set_status(client, headers, application_id, status, **extra):
    return client.patch(f"{R}/applications/{application_id}/status", json={"status": status} | extra, headers=headers)


def schedule(client, headers, application_id, **body):
    return client.post(f"{R}/applications/{application_id}/interviews", json={"scheduled_at": at(3)} | body, headers=headers)


class TestPermissions:
    @pytest.mark.parametrize(("role", "allowed"), [(Role.RECRUITER, True), (Role.HR_MANAGER, True), (Role.PAYROLL_OFFICER, False), (Role.EMPLOYEE, False)])
    def test_who_can_recruit(self, client, auth_headers, role, allowed):
        headers = auth_headers(role)
        expected = (200, 201) if allowed else (403, 403)

        assert client.get(f"{R}/jobs", headers=headers).status_code == expected[0]
        assert client.post(f"{R}/jobs", json=job_body(), headers=headers).status_code == expected[1]
        assert client.get(f"{R}/summary", headers=headers).status_code == expected[0]

    def test_only_hr_can_hire(self, client, recruiter, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.OFFERED)
        response = client.post(f"{R}/applications/{application.id}/hire", json={"date_of_birth": "1993-03-03"}, headers=recruiter)
        assert response.status_code == 403


class TestJobs:
    def test_create(self, client, recruiter, make_department):
        department = make_department(name="Finance", code="FIN")

        response = client.post(
            f"{R}/jobs",
            json=job_body(department_id=department.id, salary_min="28000", salary_max="32000", vacancies=2),
            headers=recruiter,
        )

        assert response.status_code == 201
        body = response.json()
        assert re.fullmatch(r"JOB-[0-9A-F]{6}", body["reference"])
        assert body["status"] == "open"
        assert body["opening_date"] == date.today().isoformat()
        assert body["department"] == {"id": department.id, "name": "Finance", "code": "FIN"}
        assert body["application_count"] == 0

    @pytest.mark.parametrize(
        "overrides",
        [
            {"status": "closed"},  # new jobs must be draft or open
            {"status": "filled"},
            {"salary_min": "30000", "salary_max": "20000"},
            {"opening_date": "2030-01-10", "closing_date": "2030-01-09"},
            {"vacancies": 0},
            {"description": "too short"},
        ],
    )
    def test_invalid_job(self, client, recruiter, overrides):
        assert client.post(f"{R}/jobs", json=job_body(**overrides), headers=recruiter).status_code == 422

    def test_unknown_department(self, client, recruiter):
        assert client.post(f"{R}/jobs", json=job_body(department_id=9999), headers=recruiter).status_code == 404

    def test_list_newest_first_with_filters(self, client, recruiter, make_department, make_job):
        finance = make_department()
        payroll = make_job(title="Payroll Assistant", department_id=finance.id)
        draft = make_job(title="Data Analyst", status=JobStatus.DRAFT)

        def ids(**params):
            return [j["id"] for j in client.get(f"{R}/jobs", params=params, headers=recruiter).json()["items"]]

        assert ids() == [draft.id, payroll.id]
        assert ids(status="draft") == [draft.id]
        assert ids(department_id=finance.id) == [payroll.id]
        assert ids(search="analyst") == [draft.id]
        assert ids(search=payroll.reference) == [payroll.id]

    def test_application_count(self, client, recruiter, make_job, make_application):
        job = make_job()
        make_application(job)
        make_application(job)
        assert client.get(f"{R}/jobs/{job.id}", headers=recruiter).json()["application_count"] == 2

    def test_update(self, client, recruiter, make_job):
        job = make_job()
        response = client.patch(f"{R}/jobs/{job.id}", json={"status": "closed", "location": "Leeds"}, headers=recruiter)
        assert response.json()["status"] == "closed"
        assert response.json()["location"] == "Leeds"

    def test_update_checks_the_combined_salary_range_and_saves_nothing_if_wrong(self, client, recruiter, make_job):
        job = make_job(salary_min="30000", salary_max="35000")

        response = client.patch(f"{R}/jobs/{job.id}", json={"title": "Renamed", "salary_max": "25000"}, headers=recruiter)

        assert response.status_code == 422
        assert error_code(response) == "validation_error"
        saved = client.get(f"{R}/jobs/{job.id}", headers=recruiter).json()
        assert saved["title"] == "Payroll Assistant"
        assert saved["salary_max"] == "35000.00"

    def test_update_closing_before_opening(self, client, recruiter, make_job):
        job = make_job(opening_date=date(2030, 1, 10))
        response = client.patch(f"{R}/jobs/{job.id}", json={"closing_date": "2030-01-01"}, headers=recruiter)
        assert response.status_code == 422

    def test_delete(self, client, recruiter, make_job, make_application):
        empty = make_job()
        applied_for = make_job()
        make_application(applied_for)

        assert client.delete(f"{R}/jobs/{empty.id}", headers=recruiter).status_code == 204
        assert client.get(f"{R}/jobs/{empty.id}", headers=recruiter).status_code == 404
        assert client.delete(f"{R}/jobs/{applied_for.id}", headers=recruiter).status_code == 409

    def test_department_with_jobs_cannot_be_deleted(self, client, hr, make_department, make_job):
        department = make_department()
        make_job(department_id=department.id)

        response = client.delete(f"{API}/departments/{department.id}", headers=hr)

        assert response.status_code == 409
        assert "job postings" in response.json()["error"]["message"]


class TestApplications:
    def test_apply(self, client, recruiter, make_job):
        job = make_job()

        response = client.post(
            f"{R}/jobs/{job.id}/applications",
            json=applicant(email="Alex.Reed@Example.com", cv_url="https://example.com/cv.pdf", source="referral"),
            headers=recruiter,
        )

        assert response.status_code == 201
        body = response.json()
        assert body["email"] == "alex.reed@example.com"
        assert body["cv_url"] == "https://example.com/cv.pdf"
        assert body["status"] == "applied"
        assert body["full_name"] == "Alex Reed"
        assert body["job"] == {"id": job.id, "reference": job.reference, "title": job.title}
        assert body["employee_id"] is None

    @pytest.mark.parametrize("status", [JobStatus.DRAFT, JobStatus.CLOSED, JobStatus.FILLED])
    def test_job_not_open(self, client, recruiter, db, make_job, status):
        job = make_job()
        job.status = status
        db.commit()

        response = client.post(f"{R}/jobs/{job.id}/applications", json=applicant(), headers=recruiter)

        assert response.status_code == 409

    def test_closing_date_passed(self, client, recruiter, make_job):
        today = date.today()
        job = make_job(opening_date=today - timedelta(days=30), closing_date=today - timedelta(days=1))
        response = client.post(f"{R}/jobs/{job.id}/applications", json=applicant(), headers=recruiter)
        assert response.status_code == 409
        assert "closing date" in response.json()["error"]["message"]

    def test_closing_today_is_still_open(self, client, recruiter, make_job):
        job = make_job(closing_date=date.today())
        assert client.post(f"{R}/jobs/{job.id}/applications", json=applicant(), headers=recruiter).status_code == 201

    def test_one_application_per_candidate_per_job(self, client, recruiter, make_job):
        job, other_job = make_job(), make_job()
        client.post(f"{R}/jobs/{job.id}/applications", json=applicant(), headers=recruiter)

        again = client.post(f"{R}/jobs/{job.id}/applications", json=applicant(email="ALEX.REED@example.com"), headers=recruiter)
        elsewhere = client.post(f"{R}/jobs/{other_job.id}/applications", json=applicant(), headers=recruiter)

        assert again.status_code == 409
        assert elsewhere.status_code == 201

    def test_missing_job(self, client, recruiter):
        assert client.post(f"{R}/jobs/9999/applications", json=applicant(), headers=recruiter).status_code == 404

    @pytest.mark.parametrize("overrides", [{"cv_url": "not a url"}, {"email": "nope"}, {"first_name": ""}])
    def test_invalid_application(self, client, recruiter, make_job, overrides):
        job = make_job()
        assert client.post(f"{R}/jobs/{job.id}/applications", json=applicant(**overrides), headers=recruiter).status_code == 422

    def test_update(self, client, recruiter, make_job, make_application):
        job = make_job()
        taken = make_application(job, email="taken@example.com")
        application = make_application(job)
        url = f"{R}/applications/{application.id}"

        assert client.patch(url, json={"notes": "Strong CV"}, headers=recruiter).json()["notes"] == "Strong CV"
        assert client.patch(url, json={"email": taken.email.upper()}, headers=recruiter).status_code == 409

    def test_list_with_filters(self, client, recruiter, make_job, make_application):
        job, other_job = make_job(), make_job()
        make_application(job, first_name="Zara")
        make_application(job, status=ApplicationStatus.SCREENING)
        make_application(other_job)

        def total(**params):
            return client.get(f"{R}/applications", params=params, headers=recruiter).json()["total"]

        assert total() == 3
        assert total(job_id=job.id) == 2
        assert total(status="screening") == 1
        assert total(search="zara") == 1

    def test_delete(self, client, recruiter, make_job, make_application):
        application = make_application(make_job())
        assert client.delete(f"{R}/applications/{application.id}", headers=recruiter).status_code == 204
        assert client.get(f"{R}/applications/{application.id}", headers=recruiter).status_code == 404

    def test_hired_application_is_kept(self, client, recruiter, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.HIRED)
        assert client.delete(f"{R}/applications/{application.id}", headers=recruiter).status_code == 409

    def test_deleting_an_application_removes_its_checks(self, client, hr, make_job, make_application):
        application = make_application(make_job())
        client.post(
            f"{API}/integrations/dbs-checks",
            json={"application_id": application.id, "date_of_birth": "1990-05-17"},
            headers=hr,
        )

        client.delete(f"{R}/applications/{application.id}", headers=hr)

        assert client.get(f"{API}/integrations/checks", headers=hr).json()["total"] == 0


class TestApplicationPipeline:
    def test_moves_through_each_stage(self, client, recruiter, make_job, make_application):
        application = make_application(make_job())

        for status in ("screening", "interview", "offered"):
            response = set_status(client, recruiter, application.id, status)
            assert response.status_code == 200
            assert response.json()["status"] == status

    def test_cannot_skip_stages(self, client, recruiter, make_job, make_application):
        application = make_application(make_job())

        response = set_status(client, recruiter, application.id, "offered")

        assert response.status_code == 409
        assert response.json()["error"]["details"] == {"allowed": ["rejected", "screening", "withdrawn"]}

    def test_hiring_needs_the_hire_endpoint(self, client, recruiter, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.OFFERED)
        response = set_status(client, recruiter, application.id, "hired")
        assert response.status_code == 422
        assert "hire endpoint" in response.json()["error"]["message"]

    @pytest.mark.parametrize("final", [ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN, ApplicationStatus.HIRED])
    def test_closed_applications_cannot_reopen(self, client, recruiter, make_job, make_application, final):
        application = make_application(make_job(), status=final)
        assert set_status(client, recruiter, application.id, "screening").status_code == 409

    def test_rejecting_records_the_reason_and_cancels_interviews(self, client, recruiter, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        interview = schedule(client, recruiter, application.id).json()

        response = set_status(client, recruiter, application.id, "rejected", reason="Not enough experience", notes="Kind reply sent")

        body = response.json()
        assert body["rejection_reason"] == "Not enough experience"
        assert body["notes"] == "Kind reply sent"
        assert client.get(f"{R}/interviews/{interview['id']}", headers=recruiter).json()["status"] == "cancelled"


class TestHiring:
    def test_creates_the_employee_and_fills_the_job(self, client, hr, make_department, make_job, make_application):
        department = make_department(name="Finance", code="FIN")
        job = make_job(title="Payroll Assistant", department_id=department.id, employment_type="part_time")
        application = make_application(
            job, status=ApplicationStatus.OFFERED, first_name="Alex", last_name="Reed", email="alex.reed@example.com"
        )

        response = client.post(
            f"{R}/applications/{application.id}/hire",
            json={"date_of_birth": "1993-03-03", "hire_date": "2025-03-01", "national_insurance_number": "AB123456C"},
            headers=hr,
        )

        assert response.status_code == 201
        body = response.json()
        employee = body["employee"]
        assert (employee["full_name"], employee["email"]) == ("Alex Reed", "alex.reed@example.com")
        assert employee["job_title"] == "Payroll Assistant"
        assert employee["employment_type"] == "part_time"
        assert employee["department_id"] == department.id
        assert employee["hire_date"] == "2025-03-01"
        assert body["application"]["status"] == "hired"
        assert body["application"]["employee_id"] == employee["id"]
        assert client.get(f"{R}/jobs/{job.id}", headers=hr).json()["status"] == "filled"

    def test_job_stays_open_until_every_vacancy_is_filled(self, client, hr, make_job, make_application):
        job = make_job(vacancies=2)
        first, second = (make_application(job, status=ApplicationStatus.OFFERED) for _ in range(2))
        hire = {"date_of_birth": "1993-03-03"}

        client.post(f"{R}/applications/{first.id}/hire", json=hire, headers=hr)
        assert client.get(f"{R}/jobs/{job.id}", headers=hr).json()["status"] == "open"

        client.post(f"{R}/applications/{second.id}/hire", json=hire, headers=hr)
        assert client.get(f"{R}/jobs/{job.id}", headers=hr).json()["status"] == "filled"

    def test_job_title_and_department_can_be_overridden(self, client, hr, make_department, make_job, make_application):
        sales = make_department(name="Sales", code="SAL")
        application = make_application(make_job(), status=ApplicationStatus.OFFERED)

        employee = client.post(
            f"{R}/applications/{application.id}/hire",
            json={"date_of_birth": "1993-03-03", "job_title": "Sales Assistant", "department_id": sales.id},
            headers=hr,
        ).json()["employee"]

        assert (employee["job_title"], employee["department_id"]) == ("Sales Assistant", sales.id)

    @pytest.mark.parametrize("status", [ApplicationStatus.INTERVIEW, ApplicationStatus.HIRED, ApplicationStatus.REJECTED])
    def test_only_offered_applicants_can_be_hired(self, client, hr, make_job, make_application, status):
        application = make_application(make_job(), status=status)
        response = client.post(f"{R}/applications/{application.id}/hire", json={"date_of_birth": "1993-03-03"}, headers=hr)
        assert response.status_code == 409

    def test_email_already_used_by_an_employee(self, client, hr, db, make_employee, make_job, make_application):
        make_employee(email="alex.reed@example.com")
        application = make_application(make_job(), status=ApplicationStatus.OFFERED, email="alex.reed@example.com")

        response = client.post(f"{R}/applications/{application.id}/hire", json={"date_of_birth": "1993-03-03"}, headers=hr)

        assert response.status_code == 409
        db.expire_all()
        assert db.get(JobApplication, application.id).status == ApplicationStatus.OFFERED
        assert db.query(Employee).count() == 1

    def test_too_young(self, client, hr, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.OFFERED)
        too_young = (date.today() - timedelta(days=15 * 365)).isoformat()
        response = client.post(f"{R}/applications/{application.id}/hire", json={"date_of_birth": too_young}, headers=hr)
        assert response.status_code == 422

    def test_hiring_cancels_remaining_interviews(self, client, hr, db, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.INTERVIEW)
        interview = schedule(client, hr, application.id).json()
        application.status = ApplicationStatus.OFFERED
        db.commit()

        client.post(f"{R}/applications/{application.id}/hire", json={"date_of_birth": "1993-03-03"}, headers=hr)

        assert client.get(f"{R}/interviews/{interview['id']}", headers=hr).json()["status"] == "cancelled"

    def test_deleting_the_employee_keeps_the_application(self, client, hr, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.OFFERED)
        employee = client.post(
            f"{R}/applications/{application.id}/hire", json={"date_of_birth": "1993-03-03"}, headers=hr
        ).json()["employee"]

        assert client.delete(f"{API}/employees/{employee['id']}", headers=hr).status_code == 204

        kept = client.get(f"{R}/applications/{application.id}", headers=hr).json()
        assert kept["status"] == "hired"
        assert kept["employee_id"] is None


class TestInterviews:
    def test_schedule(self, client, recruiter, interviewer, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING, first_name="Alex", last_name="Reed")

        response = schedule(
            client, recruiter, application.id,
            scheduled_at=at(3, 10), duration_minutes=45, interviewer_id=interviewer.id, interview_type="in_person",
        )

        assert response.status_code == 201
        body = response.json()
        assert body["candidate_name"] == "Alex Reed"
        assert body["interviewer_name"] == "Dana Interviewer"
        assert body["status"] == "scheduled"
        assert parse(body["ends_at"]) - parse(body["scheduled_at"]) == timedelta(minutes=45)
        # Scheduling the first interview moves the application on from screening.
        assert client.get(f"{R}/applications/{application.id}", headers=recruiter).json()["status"] == "interview"

    def test_times_are_stored_in_utc(self, client, recruiter, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        start = datetime.now(UTC) + timedelta(days=3)
        local = start.replace(hour=10, minute=0, second=0, microsecond=0, tzinfo=None).isoformat() + "+01:00"

        body = schedule(client, recruiter, application.id, scheduled_at=local).json()

        assert parse(body["scheduled_at"]) == parse(local)  # same instant
        assert parse(body["scheduled_at"]).utcoffset() == timedelta(0)  # returned in UTC
        assert parse(body["scheduled_at"]).hour == 9

    @pytest.mark.parametrize("status", [ApplicationStatus.APPLIED, ApplicationStatus.OFFERED, ApplicationStatus.REJECTED])
    def test_only_screening_or_interview_stage(self, client, recruiter, make_job, make_application, status):
        application = make_application(make_job(), status=status)
        assert schedule(client, recruiter, application.id).status_code == 409

    def test_must_be_in_the_future(self, client, recruiter, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        response = schedule(client, recruiter, application.id, scheduled_at=at(-1))
        assert response.status_code == 422

    def test_interviewer_cannot_be_double_booked(self, client, recruiter, interviewer, make_job, make_application):
        job = make_job()
        first = make_application(job, status=ApplicationStatus.SCREENING)
        second = make_application(job, status=ApplicationStatus.SCREENING)
        booked = schedule(client, recruiter, first.id, scheduled_at=at(3, 10), interviewer_id=interviewer.id).json()

        clash = schedule(client, recruiter, second.id, scheduled_at=at(3, 10, 30), interviewer_id=interviewer.id)

        assert clash.status_code == 409
        assert clash.json()["error"]["details"] == {"conflicting_interview_id": booked["id"]}

    def test_back_to_back_and_unassigned_slots_are_fine(self, client, recruiter, interviewer, make_user, make_job, make_application):
        job = make_job()
        apps = [make_application(job, status=ApplicationStatus.SCREENING) for _ in range(4)]
        schedule(client, recruiter, apps[0].id, scheduled_at=at(3, 10), interviewer_id=interviewer.id)

        back_to_back = schedule(client, recruiter, apps[1].id, scheduled_at=at(3, 11), interviewer_id=interviewer.id)
        other_interviewer = schedule(client, recruiter, apps[2].id, scheduled_at=at(3, 10), interviewer_id=make_user(Role.RECRUITER).id)
        no_interviewer = schedule(client, recruiter, apps[3].id, scheduled_at=at(3, 10))

        assert [r.status_code for r in (back_to_back, other_interviewer, no_interviewer)] == [201, 201, 201]

    def test_cancelled_interview_frees_the_slot(self, client, recruiter, interviewer, make_job, make_application):
        job = make_job()
        first = make_application(job, status=ApplicationStatus.SCREENING)
        second = make_application(job, status=ApplicationStatus.SCREENING)
        booked = schedule(client, recruiter, first.id, scheduled_at=at(3, 10), interviewer_id=interviewer.id).json()
        client.patch(f"{R}/interviews/{booked['id']}", json={"status": "cancelled"}, headers=recruiter)

        response = schedule(client, recruiter, second.id, scheduled_at=at(3, 10), interviewer_id=interviewer.id)

        assert response.status_code == 201

    def test_reopening_a_cancelled_interview_checks_for_clashes(self, client, recruiter, interviewer, make_job, make_application):
        job = make_job()
        first = make_application(job, status=ApplicationStatus.SCREENING)
        second = make_application(job, status=ApplicationStatus.SCREENING)
        cancelled = schedule(client, recruiter, first.id, scheduled_at=at(3, 10), interviewer_id=interviewer.id).json()
        url = f"{R}/interviews/{cancelled['id']}"
        client.patch(url, json={"status": "cancelled"}, headers=recruiter)
        taken = schedule(client, recruiter, second.id, scheduled_at=at(3, 10), interviewer_id=interviewer.id).json()

        response = client.patch(url, json={"status": "scheduled"}, headers=recruiter)

        assert response.status_code == 409
        assert response.json()["error"]["details"] == {"conflicting_interview_id": taken["id"]}
        assert client.get(url, headers=recruiter).json()["status"] == "cancelled"

    def test_reopening_into_a_free_slot(self, client, recruiter, interviewer, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        interview = schedule(client, recruiter, application.id, scheduled_at=at(3), interviewer_id=interviewer.id).json()
        url = f"{R}/interviews/{interview['id']}"
        client.patch(url, json={"status": "cancelled"}, headers=recruiter)

        response = client.patch(url, json={"status": "scheduled"}, headers=recruiter)

        assert response.status_code == 200
        assert response.json()["status"] == "scheduled"

    def test_reopening_an_interview_whose_time_has_passed(self, client, recruiter, db, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        interview = schedule(client, recruiter, application.id).json()
        url = f"{R}/interviews/{interview['id']}"
        client.patch(url, json={"status": "no_show"}, headers=recruiter)
        past = db.get(Interview, interview["id"])
        past.scheduled_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
        db.commit()

        response = client.patch(url, json={"status": "scheduled"}, headers=recruiter)

        assert response.status_code == 422
        assert "future" in response.json()["error"]["message"]

    def test_updating_a_scheduled_interview_without_moving_it_skips_the_clash_check(
        self, client, recruiter, interviewer, make_job, make_application
    ):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        interview = schedule(client, recruiter, application.id, interviewer_id=interviewer.id).json()

        response = client.patch(
            f"{R}/interviews/{interview['id']}", json={"status": "scheduled", "location": "Room 2"}, headers=recruiter
        )

        assert response.status_code == 200  # doesn't clash with itself

    @pytest.mark.parametrize("interviewer_state", ["missing", "inactive"])
    def test_interviewer_must_be_an_active_user(self, client, recruiter, make_user, make_job, make_application, interviewer_state):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        interviewer_id = 9999 if interviewer_state == "missing" else make_user(Role.HR_MANAGER, is_active=False).id
        assert schedule(client, recruiter, application.id, interviewer_id=interviewer_id).status_code == 404

    def test_recording_the_outcome(self, client, recruiter, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        interview = schedule(client, recruiter, application.id).json()
        url = f"{R}/interviews/{interview['id']}"

        assert client.patch(url, json={"score": 4}, headers=recruiter).status_code == 422  # not completed yet

        done = client.patch(url, json={"status": "completed", "score": 4, "feedback": "Great answers"}, headers=recruiter)
        assert done.status_code == 200
        assert (done.json()["score"], done.json()["feedback"]) == (4, "Great answers")

        assert client.patch(url, json={"scheduled_at": at(5)}, headers=recruiter).status_code == 409  # can't reschedule now

    @pytest.mark.parametrize("score", [0, 6])
    def test_score_range(self, client, recruiter, make_job, make_application, score):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        interview = schedule(client, recruiter, application.id).json()
        response = client.patch(f"{R}/interviews/{interview['id']}", json={"status": "completed", "score": score}, headers=recruiter)
        assert response.status_code == 422

    def test_reschedule(self, client, recruiter, interviewer, make_job, make_application):
        job = make_job()
        first = make_application(job, status=ApplicationStatus.SCREENING)
        second = make_application(job, status=ApplicationStatus.SCREENING)
        schedule(client, recruiter, first.id, scheduled_at=at(3, 10), interviewer_id=interviewer.id)
        movable = schedule(client, recruiter, second.id, scheduled_at=at(4, 10), interviewer_id=interviewer.id).json()
        url = f"{R}/interviews/{movable['id']}"

        assert client.patch(url, json={"scheduled_at": at(3, 10, 30)}, headers=recruiter).status_code == 409
        assert client.patch(url, json={"scheduled_at": at(-1)}, headers=recruiter).status_code == 422
        moved = client.patch(url, json={"scheduled_at": at(5, 14), "duration_minutes": 30}, headers=recruiter)
        assert moved.status_code == 200
        assert parse(moved.json()["ends_at"]) == parse(at(5, 14, 30))

    def test_list_in_time_order_with_filters(self, client, recruiter, interviewer, make_job, make_application):
        job = make_job()
        apps = [make_application(job, status=ApplicationStatus.SCREENING) for _ in range(3)]
        late = schedule(client, recruiter, apps[0].id, scheduled_at=at(6)).json()
        early = schedule(client, recruiter, apps[1].id, scheduled_at=at(2), interviewer_id=interviewer.id).json()
        middle = schedule(client, recruiter, apps[2].id, scheduled_at=at(4)).json()

        def ids(**params):
            return [i["id"] for i in client.get(f"{R}/interviews", params=params, headers=recruiter).json()["items"]]

        assert ids() == [early["id"], middle["id"], late["id"]]
        assert ids(interviewer_id=interviewer.id) == [early["id"]]
        assert ids(application_id=apps[2].id) == [middle["id"]]
        assert ids(date_from=at(3, 0), date_to=at(5, 0)) == [middle["id"]]

    def test_delete(self, client, recruiter, make_job, make_application):
        application = make_application(make_job(), status=ApplicationStatus.SCREENING)
        interview = schedule(client, recruiter, application.id).json()

        assert client.delete(f"{R}/interviews/{interview['id']}", headers=recruiter).status_code == 204
        assert client.get(f"{R}/interviews/{interview['id']}", headers=recruiter).status_code == 404


class TestSummary:
    def test_summary(self, client, recruiter, db, make_job, make_application):
        open_job = make_job(title="Open role")
        closed_job = make_job(title="Closed role")
        draft_job = make_job(title="Draft role", status=JobStatus.DRAFT)
        make_application(open_job)
        screening = make_application(open_job, status=ApplicationStatus.SCREENING)
        later = make_application(open_job, status=ApplicationStatus.SCREENING)
        make_application(closed_job, status=ApplicationStatus.REJECTED)
        schedule(client, recruiter, screening.id, scheduled_at=at(2))
        schedule(client, recruiter, later.id, scheduled_at=at(10))  # beyond the next 7 days
        closed_job.status = JobStatus.CLOSED
        db.commit()

        body = client.get(f"{R}/summary", headers=recruiter).json()

        assert body["open_jobs"] == 1
        assert body["total_applications"] == 4
        assert body["applications_by_status"] == {"applied": 1, "interview": 2, "rejected": 1}
        assert body["interviews_next_7_days"] == 1
        pipelines = {p["job"]["id"]: p for p in body["pipelines"]}
        assert set(pipelines) == {open_job.id, closed_job.id}  # draft and filled jobs are left out
        assert draft_job.id not in pipelines
        assert pipelines[open_job.id]["applications"] == 3
        assert pipelines[closed_job.id]["by_status"] == {"rejected": 1}


class TestRecruitmentPageSupport:
    def test_interviews_name_the_job(self, client, recruiter, make_job, make_application):
        job = make_job(title="Frontend Engineer")
        application = make_application(job, status=ApplicationStatus.SCREENING)
        schedule(client, recruiter, application.id, scheduled_at=at(2))

        body = client.get(f"{R}/interviews", headers=recruiter).json()
        assert body["items"][0]["job"] == {"id": job.id, "reference": job.reference, "title": "Frontend Engineer"}

    def test_interviewers_lists_active_users_by_name_only(self, client, recruiter, interviewer):
        body = client.get(f"{R}/interviewers", headers=recruiter).json()
        assert {"id": interviewer.id, "full_name": "Dana Interviewer"} in body
        assert all(set(person) == {"id", "full_name"} for person in body)

    @pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
    def test_interviewers_needs_a_recruiting_role(self, client, auth_headers, role):
        assert client.get(f"{R}/interviewers", headers=auth_headers(role)).status_code == 403

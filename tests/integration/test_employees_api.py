"""Employee records (/employees)."""

import re
from datetime import date, timedelta

import pytest

from api.app.core.security import Role
from api.app.modules.employees.models import Employee, EmployeeStatus
from tests.integration.helpers import API, employee_payload, error_code, headers_for


def years_ago(years: int, days: int = 0) -> str:
    today = date.today()
    return (today.replace(year=today.year - years) + timedelta(days=days)).isoformat()


class TestPermissions:
    @pytest.mark.parametrize(("role", "allowed"), [(Role.PAYROLL_OFFICER, True), (Role.RECRUITER, False), (Role.EMPLOYEE, False)])
    def test_who_can_read(self, client, auth_headers, make_employee, role, allowed):
        employee = make_employee()
        headers = auth_headers(role)
        expected = 200 if allowed else 403

        assert client.get(f"{API}/employees", headers=headers).status_code == expected
        assert client.get(f"{API}/employees/{employee.id}", headers=headers).status_code == expected

    @pytest.mark.parametrize("role", [Role.PAYROLL_OFFICER, Role.RECRUITER, Role.EMPLOYEE])
    def test_only_hr_and_admin_can_write(self, client, auth_headers, make_employee, role):
        employee = make_employee()
        headers = auth_headers(role)

        assert client.post(f"{API}/employees", json=employee_payload(), headers=headers).status_code == 403
        assert client.patch(f"{API}/employees/{employee.id}", json={"job_title": "Boss"}, headers=headers).status_code == 403
        assert client.delete(f"{API}/employees/{employee.id}", headers=headers).status_code == 403

    def test_admin_can_write(self, client, admin):
        assert client.post(f"{API}/employees", json=employee_payload(), headers=admin).status_code == 201

    def test_needs_sign_in(self, client):
        assert client.get(f"{API}/employees").status_code == 401


class TestCreateEmployee:
    def test_creates_with_generated_number_and_defaults(self, client, hr):
        response = client.post(
            f"{API}/employees",
            json=employee_payload(email="Priya.Shah@Example.com", national_insurance_number="ab 12 34 56 c"),
            headers=hr,
        )

        assert response.status_code == 201
        body = response.json()
        assert re.fullmatch(r"EMP-[0-9A-F]{8}", body["employee_number"])
        assert body["email"] == "priya.shah@example.com"
        assert body["national_insurance_number"] == "AB123456C"
        assert body["full_name"] == "Priya Shah"
        assert body["status"] == "active"
        assert body["employment_type"] == "full_time"
        assert body["dbs_status"] == "not_checked"
        assert body["right_to_work_status"] == "not_checked"
        assert body["termination_date"] is None
        assert body["department"] is None

    def test_hire_date_defaults_to_today(self, client, hr):
        payload = employee_payload()
        del payload["hire_date"]
        assert client.post(f"{API}/employees", json=payload, headers=hr).json()["hire_date"] == date.today().isoformat()

    def test_with_a_department(self, client, hr, make_department):
        department = make_department(name="Finance", code="FIN")

        body = client.post(f"{API}/employees", json=employee_payload(department_id=department.id), headers=hr).json()

        assert body["department"] == {"id": department.id, "name": "Finance", "code": "FIN"}

    def test_unknown_department(self, client, hr):
        response = client.post(f"{API}/employees", json=employee_payload(department_id=9999), headers=hr)
        assert response.status_code == 404
        assert response.json()["error"]["details"] == {"department_id": 9999}

    def test_created_as_terminated_gets_todays_termination_date(self, client, hr):
        body = client.post(f"{API}/employees", json=employee_payload(status="terminated"), headers=hr).json()
        assert body["termination_date"] == date.today().isoformat()

    def test_duplicate_email_in_any_case_conflicts(self, client, hr, make_employee):
        make_employee(email="taken@example.com")
        response = client.post(f"{API}/employees", json=employee_payload(email="TAKEN@example.com"), headers=hr)
        assert response.status_code == 409

    def test_duplicate_ni_number_conflicts(self, client, hr, make_employee):
        make_employee(national_insurance_number="AB123456C")
        response = client.post(f"{API}/employees", json=employee_payload(national_insurance_number="ab123456c"), headers=hr)
        assert response.status_code == 409
        assert "National Insurance" in response.json()["error"]["message"]

    @pytest.mark.parametrize(
        "overrides",
        [
            {"national_insurance_number": "QQ123456C"},  # QQ prefix isn't issued
            {"national_insurance_number": "AB123456E"},  # suffix must be A-D
            {"date_of_birth": years_ago(16, days=1)},  # one day short of 16
            {"date_of_birth": years_ago(101)},
            {"email": "nope"},
            {"phone": "call me"},
            {"job_title": "X"},
            {"first_name": ""},
            {"status": "retired"},
        ],
    )
    def test_invalid_input(self, client, hr, overrides):
        assert client.post(f"{API}/employees", json=employee_payload(**overrides), headers=hr).status_code == 422

    def test_exactly_sixteen_is_allowed(self, client, hr):
        response = client.post(f"{API}/employees", json=employee_payload(date_of_birth=years_ago(16)), headers=hr)
        assert response.status_code == 201


class TestListEmployees:
    def test_filters(self, client, hr, make_department, make_employee):
        finance = make_department(name="Finance", code="FIN")
        make_employee(department_id=finance.id, job_title="Accountant")
        make_employee(department_id=finance.id, status=EmployeeStatus.ON_LEAVE, employment_type="part_time")
        make_employee(first_name="Zara", job_title="Engineer")

        def total(**params):
            return client.get(f"{API}/employees", params=params, headers=hr).json()["total"]

        assert total() == 3
        assert total(department_id=finance.id) == 2
        assert total(status="on_leave") == 1
        assert total(employment_type="part_time") == 1
        assert total(search="zara") == 1
        assert total(search="ENGINEER") == 1
        assert total(department_id=finance.id, status="active") == 1

    def test_search_by_employee_number(self, client, hr, make_employee):
        employee = make_employee()
        make_employee()

        body = client.get(f"{API}/employees", params={"search": employee.employee_number}, headers=hr).json()

        assert [e["id"] for e in body["items"]] == [employee.id]

    def test_paging(self, client, hr, make_employee):
        ids = [make_employee().id for _ in range(5)]

        body = client.get(f"{API}/employees", params={"skip": 2, "limit": 2}, headers=hr).json()

        assert body["total"] == 5
        assert [e["id"] for e in body["items"]] == ids[2:4]

    def test_get_missing_employee(self, client, hr):
        assert client.get(f"{API}/employees/9999", headers=hr).status_code == 404


class TestUpdateEmployee:
    def test_partial_update(self, client, hr, make_employee):
        employee = make_employee(job_title="Accountant")

        response = client.patch(f"{API}/employees/{employee.id}", json={"job_title": "Senior Accountant"}, headers=hr)

        assert response.status_code == 200
        assert response.json()["job_title"] == "Senior Accountant"
        assert response.json()["email"] == employee.email

    def test_terminating_sets_todays_date(self, client, hr, make_employee):
        employee = make_employee()
        body = client.patch(f"{API}/employees/{employee.id}", json={"status": "terminated"}, headers=hr).json()
        assert body["termination_date"] == date.today().isoformat()

    def test_terminating_with_a_chosen_date(self, client, hr, make_employee):
        employee = make_employee(hire_date="2024-01-15")
        body = client.patch(
            f"{API}/employees/{employee.id}", json={"status": "terminated", "termination_date": "2025-03-31"}, headers=hr
        ).json()
        assert body["termination_date"] == "2025-03-31"

    def test_reinstating_clears_the_termination_date(self, client, hr, make_employee):
        employee = make_employee(status=EmployeeStatus.TERMINATED)
        body = client.patch(f"{API}/employees/{employee.id}", json={"status": "active"}, headers=hr).json()
        assert body["termination_date"] is None

    def test_termination_date_with_another_status_is_rejected(self, client, hr, make_employee):
        employee = make_employee()
        response = client.patch(
            f"{API}/employees/{employee.id}", json={"status": "active", "termination_date": "2025-03-31"}, headers=hr
        )
        assert response.status_code == 422

    def test_termination_date_for_an_active_employee_is_rejected_and_nothing_saved(self, client, hr, db, make_employee):
        employee = make_employee(job_title="Accountant")

        response = client.patch(
            f"{API}/employees/{employee.id}",
            json={"job_title": "Changed", "termination_date": "2025-03-31"},
            headers=hr,
        )

        assert response.status_code == 422
        assert error_code(response) == "validation_error"
        db.expire_all()
        saved = db.get(Employee, employee.id)
        assert saved.job_title == "Accountant"  # the whole update was rolled back
        assert saved.termination_date is None

    def test_termination_before_hire_is_rejected(self, client, hr, make_employee):
        employee = make_employee(hire_date="2024-01-15")
        response = client.patch(
            f"{API}/employees/{employee.id}", json={"status": "terminated", "termination_date": "2024-01-01"}, headers=hr
        )
        assert response.status_code == 422

    def test_email_taken_by_someone_else_conflicts(self, client, hr, make_employee):
        make_employee(email="taken@example.com")
        employee = make_employee()
        response = client.patch(f"{API}/employees/{employee.id}", json={"email": "Taken@example.com"}, headers=hr)
        assert response.status_code == 409

    def test_keeping_own_email_and_ni_number(self, client, hr, make_employee):
        employee = make_employee(email="me@example.com", national_insurance_number="AB123456C")
        response = client.patch(
            f"{API}/employees/{employee.id}",
            json={"email": "ME@example.com", "national_insurance_number": "AB123456C"},
            headers=hr,
        )
        assert response.status_code == 200

    def test_moving_and_removing_department(self, client, hr, make_department, make_employee):
        department = make_department()
        employee = make_employee()
        url = f"{API}/employees/{employee.id}"

        assert client.patch(url, json={"department_id": department.id}, headers=hr).json()["department_id"] == department.id
        assert client.patch(url, json={"department_id": None}, headers=hr).json()["department"] is None
        assert client.patch(url, json={"department_id": 9999}, headers=hr).status_code == 404

    def test_null_for_a_required_field_is_rejected(self, client, hr, make_employee):
        employee = make_employee()
        response = client.patch(f"{API}/employees/{employee.id}", json={"first_name": None}, headers=hr)
        assert response.status_code == 422

    def test_update_missing_employee(self, client, hr):
        assert client.patch(f"{API}/employees/9999", json={"job_title": "Boss"}, headers=hr).status_code == 404


class TestDeleteEmployee:
    def test_deletes_permanently(self, client, hr, make_employee):
        employee = make_employee()

        assert client.delete(f"{API}/employees/{employee.id}", headers=hr).status_code == 204
        assert client.get(f"{API}/employees/{employee.id}", headers=hr).status_code == 404

    def test_delete_missing_employee(self, client, hr):
        assert client.delete(f"{API}/employees/9999", headers=hr).status_code == 404


class TestDirectory:
    URL = f"{API}/employees/directory"

    @pytest.mark.parametrize("role", list(Role))
    def test_every_role_can_read(self, client, auth_headers, make_employee, role):
        make_employee()
        assert client.get(self.URL, headers=auth_headers(role)).status_code == 200

    def test_needs_sign_in(self, client):
        assert client.get(self.URL).status_code == 401

    def test_shows_only_public_fields(self, client, auth_headers, make_employee):
        make_employee()
        item = client.get(self.URL, headers=auth_headers(Role.EMPLOYEE)).json()["items"][0]
        assert set(item) == {"id", "full_name", "email", "job_title", "hire_date", "department_id", "department", "on_leave"}

    @pytest.mark.parametrize(
        ("status", "on_leave"),
        [(EmployeeStatus.ACTIVE, False), (EmployeeStatus.ON_LEAVE, True), (EmployeeStatus.SUSPENDED, False)],
    )
    def test_shares_only_whether_someone_is_on_leave(self, client, auth_headers, make_employee, status, on_leave):
        employee = make_employee(status=status.value)
        headers = auth_headers(Role.EMPLOYEE)
        item = client.get(self.URL, headers=headers).json()["items"][0]
        one = client.get(f"{self.URL}/{employee.id}", headers=headers).json()
        assert item["on_leave"] is on_leave and one["on_leave"] is on_leave
        assert "status" not in item and "status" not in one

    def test_leaves_out_leavers(self, client, auth_headers, make_employee):
        current = make_employee()
        make_employee(status=EmployeeStatus.TERMINATED.value)
        body = client.get(self.URL, headers=auth_headers(Role.EMPLOYEE)).json()
        assert body["total"] == 1
        assert [item["id"] for item in body["items"]] == [current.id]

    def test_search_ignores_employee_number(self, client, auth_headers, make_employee):
        employee = make_employee(job_title="Data Analyst")
        headers = auth_headers(Role.RECRUITER)
        assert client.get(self.URL, params={"search": "analyst"}, headers=headers).json()["total"] == 1
        assert client.get(self.URL, params={"search": employee.employee_number}, headers=headers).json()["total"] == 0

    @pytest.mark.parametrize("role", list(Role))
    def test_every_role_can_open_one(self, client, auth_headers, make_employee, role):
        employee = make_employee()
        response = client.get(f"{self.URL}/{employee.id}", headers=auth_headers(role))
        assert response.status_code == 200
        assert response.json()["full_name"] == employee.full_name
        assert "status" not in response.json()

    def test_one_leaver_or_missing_is_not_found(self, client, auth_headers, make_employee):
        leaver = make_employee(status=EmployeeStatus.TERMINATED.value)
        headers = auth_headers(Role.EMPLOYEE)
        assert client.get(f"{self.URL}/{leaver.id}", headers=headers).status_code == 404
        assert client.get(f"{self.URL}/999999", headers=headers).status_code == 404


class TestMyRecord:
    URL = f"{API}/employees/me"

    @pytest.mark.parametrize("role", list(Role))
    def test_any_role_gets_their_own_record(self, client, make_user, make_employee, role):
        user = make_user(role)
        mine = make_employee(email=user.email.upper())
        make_employee()  # someone else

        response = client.get(self.URL, headers=headers_for(user))

        assert response.status_code == 200
        assert response.json()["id"] == mine.id
        assert "date_of_birth" in response.json()

    def test_no_matching_record_is_not_found(self, client, auth_headers, make_employee):
        make_employee(email="someone.else@example.com")
        assert client.get(self.URL, headers=auth_headers(Role.EMPLOYEE)).status_code == 404

    def test_needs_sign_in(self, client):
        assert client.get(self.URL).status_code == 401

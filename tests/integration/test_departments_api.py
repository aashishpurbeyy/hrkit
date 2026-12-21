"""Departments (/departments) and assigning employees to them."""

from decimal import Decimal

import pytest

from api.app.core.security import Role
from api.app.modules.employees.models import EmployeeStatus
from tests.integration.helpers import API, error_code


class TestPermissions:
    def test_any_signed_in_user_can_read(self, client, auth_headers, make_department):
        department = make_department()
        headers = auth_headers(Role.EMPLOYEE)

        assert client.get(f"{API}/departments", headers=headers).status_code == 200
        assert client.get(f"{API}/departments/{department.id}", headers=headers).status_code == 200

    def test_needs_sign_in(self, client):
        assert client.get(f"{API}/departments").status_code == 401

    @pytest.mark.parametrize("role", [Role.PAYROLL_OFFICER, Role.RECRUITER, Role.EMPLOYEE])
    def test_only_hr_and_admin_can_change(self, client, auth_headers, make_department, make_employee, role):
        department = make_department()
        employee = make_employee()
        headers = auth_headers(role)
        url = f"{API}/departments/{department.id}"

        assert client.post(f"{API}/departments", json={"name": "Legal", "code": "LEG"}, headers=headers).status_code == 403
        assert client.patch(url, json={"location": "Leeds"}, headers=headers).status_code == 403
        assert client.delete(url, headers=headers).status_code == 403
        assert client.put(f"{url}/employees/{employee.id}", headers=headers).status_code == 403

    @pytest.mark.parametrize(("role", "allowed"), [(Role.PAYROLL_OFFICER, True), (Role.RECRUITER, False), (Role.EMPLOYEE, False)])
    def test_who_can_see_a_departments_staff(self, client, auth_headers, make_department, role, allowed):
        department = make_department()
        response = client.get(f"{API}/departments/{department.id}/employees", headers=auth_headers(role))
        assert response.status_code == (200 if allowed else 403)

    def test_admin_can_change(self, client, admin):
        assert client.post(f"{API}/departments", json={"name": "Legal", "code": "LEG"}, headers=admin).status_code == 201


class TestCreateDepartment:
    def test_creates_with_upper_case_code(self, client, hr):
        response = client.post(
            f"{API}/departments",
            json={"name": "Finance", "code": "fin01", "location": "Leeds", "budget": "250000.50"},
            headers=hr,
        )

        assert response.status_code == 201
        body = response.json()
        assert body["code"] == "FIN01"
        assert Decimal(body["budget"]) == Decimal("250000.50")
        assert body["headcount"] == 0

    @pytest.mark.parametrize(
        "duplicate",
        [{"name": "FINANCE", "code": "OTHER"}, {"name": "Other", "code": "fin"}],
        ids=["name-any-case", "code-any-case"],
    )
    def test_name_and_code_must_be_unique(self, client, hr, make_department, duplicate):
        make_department(name="Finance", code="FIN")

        response = client.post(f"{API}/departments", json=duplicate, headers=hr)

        assert response.status_code == 409
        assert error_code(response) == "conflict"

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": "F", "code": "FIN"},  # name too short
            {"name": "Finance", "code": "F"},  # code too short
            {"name": "Finance", "code": "FIN-1"},  # code not alphanumeric
            {"name": "Finance", "code": "FIN", "budget": "-1"},
            {"name": "Finance", "code": "FIN", "budget": "1.001"},
        ],
    )
    def test_invalid_input(self, client, hr, payload):
        assert client.post(f"{API}/departments", json=payload, headers=hr).status_code == 422


class TestListDepartments:
    def test_sorted_by_name_and_paged(self, client, hr, make_department):
        for name, code in [("Sales", "SAL"), ("Finance", "FIN"), ("Marketing", "MKT")]:
            make_department(name=name, code=code)

        body = client.get(f"{API}/departments", params={"limit": 2}, headers=hr).json()

        assert body["total"] == 3
        assert [d["name"] for d in body["items"]] == ["Finance", "Marketing"]

    @pytest.mark.parametrize(("search", "expected"), [("fin", ["Finance"]), ("MKT", ["Marketing"]), ("zzz", [])])
    def test_search_by_name_or_code(self, client, hr, make_department, search, expected):
        make_department(name="Finance", code="FIN")
        make_department(name="Marketing", code="MKT")

        body = client.get(f"{API}/departments", params={"search": search}, headers=hr).json()

        assert [d["name"] for d in body["items"]] == expected

    def test_headcount_excludes_terminated_staff(self, client, hr, make_department, make_employee):
        department = make_department()
        make_employee(department_id=department.id)
        make_employee(department_id=department.id, status=EmployeeStatus.ON_LEAVE)
        make_employee(department_id=department.id, status=EmployeeStatus.TERMINATED)

        assert client.get(f"{API}/departments/{department.id}", headers=hr).json()["headcount"] == 2
        assert client.get(f"{API}/departments", headers=hr).json()["items"][0]["headcount"] == 2

    def test_get_missing_department(self, client, hr):
        response = client.get(f"{API}/departments/9999", headers=hr)
        assert response.status_code == 404
        assert error_code(response) == "not_found"


class TestUpdateDepartment:
    def test_partial_update(self, client, hr, make_department):
        department = make_department(location="Leeds")

        response = client.patch(f"{API}/departments/{department.id}", json={"budget": "1000"}, headers=hr)

        assert response.status_code == 200
        assert response.json()["location"] == "Leeds"  # untouched
        assert Decimal(response.json()["budget"]) == Decimal("1000")

    def test_keeping_its_own_name_is_not_a_conflict(self, client, hr, make_department):
        department = make_department(name="Finance", code="FIN")
        response = client.patch(
            f"{API}/departments/{department.id}", json={"name": "Finance", "code": "FIN"}, headers=hr
        )
        assert response.status_code == 200

    def test_taking_another_departments_name_conflicts(self, client, hr, make_department):
        make_department(name="Finance", code="FIN")
        sales = make_department(name="Sales", code="SAL")

        response = client.patch(f"{API}/departments/{sales.id}", json={"name": "finance"}, headers=hr)

        assert response.status_code == 409

    def test_null_name_is_rejected(self, client, hr, make_department):
        department = make_department()
        response = client.patch(f"{API}/departments/{department.id}", json={"name": None}, headers=hr)
        assert response.status_code == 422

    def test_clearing_an_optional_field(self, client, hr, make_department):
        department = make_department(location="Leeds")
        response = client.patch(f"{API}/departments/{department.id}", json={"location": None}, headers=hr)
        assert response.json()["location"] is None


class TestDeleteDepartment:
    def test_deletes_an_empty_department(self, client, hr, make_department):
        department = make_department()

        assert client.delete(f"{API}/departments/{department.id}", headers=hr).status_code == 204
        assert client.get(f"{API}/departments/{department.id}", headers=hr).status_code == 404

    @pytest.mark.parametrize("status", [EmployeeStatus.ACTIVE, EmployeeStatus.TERMINATED])
    def test_keeps_a_department_that_has_employees(self, client, hr, make_department, make_employee, status):
        department = make_department()
        make_employee(department_id=department.id, status=status)

        response = client.delete(f"{API}/departments/{department.id}", headers=hr)

        assert response.status_code == 409
        assert client.get(f"{API}/departments/{department.id}", headers=hr).status_code == 200

    def test_delete_missing_department(self, client, hr):
        assert client.delete(f"{API}/departments/9999", headers=hr).status_code == 404


class TestDepartmentStaff:
    def test_assign_moves_an_employee_between_departments(self, client, hr, make_department, make_employee):
        finance = make_department(name="Finance", code="FIN")
        sales = make_department(name="Sales", code="SAL")
        employee = make_employee(department_id=finance.id)

        response = client.put(f"{API}/departments/{sales.id}/employees/{employee.id}", headers=hr)

        assert response.status_code == 200
        assert response.json()["department"] == {"id": sales.id, "name": "Sales", "code": "SAL"}
        assert client.get(f"{API}/departments/{finance.id}", headers=hr).json()["headcount"] == 0

    def test_cannot_assign_a_terminated_employee(self, client, hr, make_department, make_employee):
        department = make_department()
        employee = make_employee(status=EmployeeStatus.TERMINATED)

        response = client.put(f"{API}/departments/{department.id}/employees/{employee.id}", headers=hr)

        assert response.status_code == 409

    @pytest.mark.parametrize("missing", ["department", "employee"])
    def test_assign_with_missing_ids(self, client, hr, make_department, make_employee, missing):
        department_id = 9999 if missing == "department" else make_department().id
        employee_id = 9999 if missing == "employee" else make_employee().id
        response = client.put(f"{API}/departments/{department_id}/employees/{employee_id}", headers=hr)
        assert response.status_code == 404

    def test_unassign(self, client, hr, make_department, make_employee):
        department = make_department()
        employee = make_employee(department_id=department.id)

        response = client.delete(f"{API}/departments/{department.id}/employees/{employee.id}", headers=hr)

        assert response.status_code == 204
        assert client.get(f"{API}/employees/{employee.id}", headers=hr).json()["department_id"] is None

    def test_unassign_from_the_wrong_department(self, client, hr, make_department, make_employee):
        finance = make_department(name="Finance", code="FIN")
        sales = make_department(name="Sales", code="SAL")
        employee = make_employee(department_id=finance.id)

        response = client.delete(f"{API}/departments/{sales.id}/employees/{employee.id}", headers=hr)

        assert response.status_code == 404
        assert client.get(f"{API}/employees/{employee.id}", headers=hr).json()["department_id"] == finance.id

    def test_lists_staff_by_surname_hiding_terminated(self, client, hr, make_department, make_employee):
        department = make_department()
        make_employee(department_id=department.id, last_name="Young")
        make_employee(department_id=department.id, last_name="Adams")
        make_employee(department_id=department.id, last_name="Gone", status=EmployeeStatus.TERMINATED)
        make_employee()  # in no department

        url = f"{API}/departments/{department.id}/employees"
        current = client.get(url, headers=hr).json()
        everyone = client.get(url, params={"include_terminated": True}, headers=hr).json()

        assert [e["last_name"] for e in current["items"]] == ["Adams", "Young"]
        assert everyone["total"] == 3

    def test_staff_of_a_missing_department(self, client, hr):
        assert client.get(f"{API}/departments/9999/employees", headers=hr).status_code == 404

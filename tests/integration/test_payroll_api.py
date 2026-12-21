"""Payroll (/payroll): salary and bank details, pay runs, approving and paying, and summaries."""

from decimal import Decimal

import pytest

from api.app.core.security import Role
from api.app.main import app
from api.app.modules.employees.models import EmployeeStatus
from api.app.modules.integrations.providers.data import CLOSED_ACCOUNTS, make_account_number
from api.app.modules.integrations.providers.registry import get_bank_provider
from api.app.modules.payroll.models import PayrollDetail, PayrollRecord
from tests.integration.helpers import API, VALID_ACCOUNT, SwitchableBank, error_code, headers_for

JANUARY = {"period_start": "2025-01-01", "period_end": "2025-01-31"}
FEBRUARY = {"period_start": "2025-02-01", "period_end": "2025-02-28"}
CLOSED_SORT_CODE, CLOSED_ACCOUNT = next(iter(CLOSED_ACCOUNTS))


@pytest.fixture
def officer(auth_headers):
    return auth_headers(Role.PAYROLL_OFFICER)


def details(**overrides):
    return {
        "annual_salary": "36000",
        "tax_code": "1257L",
        "pension_rate": "5",
        "bank_account_name": "Priya Shah",
        "bank_sort_code": "40-47-85",
        "bank_account_number": VALID_ACCOUNT,
    } | overrides


def run(client, headers, period=JANUARY, **extra):
    return client.post(f"{API}/payroll/runs", json=period | extra, headers=headers)


def records(client, headers, **params):
    return client.get(f"{API}/payroll/records", params=params, headers=headers).json()


def bank_checks(client, headers, employee_id):
    return client.get(
        f"{API}/integrations/checks", params={"employee_id": employee_id, "check_type": "bank_account"}, headers=headers
    ).json()["items"]


@pytest.fixture
def approved_record(client, officer, make_employee, make_payroll_detail):
    """An approved January record for an employee with verified bank details."""
    employee = make_employee()
    make_payroll_detail(employee)
    run(client, officer)
    record = records(client, officer)["items"][0]
    assert client.post(f"{API}/payroll/records/{record['id']}/approve", headers=officer).status_code == 200
    return record


class TestPermissions:
    def test_hr_can_read_but_not_process(self, client, hr, make_employee, make_payroll_detail):
        employee = make_employee()
        make_payroll_detail(employee)
        url = f"{API}/payroll/employees/{employee.id}"

        assert client.get(f"{url}/details", headers=hr).status_code == 200
        assert client.get(f"{url}/salary", headers=hr).status_code == 200
        assert client.get(f"{API}/payroll/records", headers=hr).status_code == 200
        assert client.get(f"{API}/payroll/summary", params=JANUARY, headers=hr).status_code == 200
        assert client.put(f"{url}/details", json=details(), headers=hr).status_code == 403
        assert run(client, hr).status_code == 403

    @pytest.mark.parametrize("role", [Role.RECRUITER, Role.EMPLOYEE])
    def test_others_cannot_see_pay(self, client, auth_headers, make_employee, make_payroll_detail, role):
        employee = make_employee()
        make_payroll_detail(employee)
        headers = auth_headers(role)

        assert client.get(f"{API}/payroll/employees/{employee.id}/salary", headers=headers).status_code == 403
        assert client.get(f"{API}/payroll/records", headers=headers).status_code == 403

    def test_record_actions_need_a_payroll_officer(self, client, hr, approved_record):
        record_url = f"{API}/payroll/records/{approved_record['id']}"
        assert client.post(f"{record_url}/pay", headers=hr).status_code == 403
        assert client.post(f"{record_url}/approve", headers=hr).status_code == 403
        assert client.delete(record_url, headers=hr).status_code == 403


class TestPayrollDetails:
    def test_saves_verified_details_without_exposing_the_account_number(self, client, officer, make_employee):
        employee = make_employee()

        response = client.put(
            f"{API}/payroll/employees/{employee.id}/details",
            json=details(bank_sort_code="404785", tax_code=" 1257l "),
            headers=officer,
        )

        assert response.status_code == 200
        body = response.json()
        assert body["bank_sort_code"] == "40-47-85"
        assert body["tax_code"] == "1257L"
        assert body["bank_verified"] is True
        assert body["bank_name"] == "Thames Mutual"
        assert body["bank_verified_at"] is not None
        assert body["bank_account_number_masked"] == "****5674"
        assert VALID_ACCOUNT not in response.text

    def test_bank_check_is_recorded_with_a_masked_account_number(self, client, officer, make_employee):
        employee = make_employee()
        client.put(f"{API}/payroll/employees/{employee.id}/details", json=details(), headers=officer)

        [check] = bank_checks(client, officer, employee.id)

        assert check["status"] == "passed"
        assert check["request_payload"]["account_number"] == "****5674"
        assert VALID_ACCOUNT not in str(check)

    def test_bank_is_only_rechecked_when_bank_details_change(self, client, officer, make_employee):
        employee = make_employee()
        url = f"{API}/payroll/employees/{employee.id}/details"

        client.put(url, json=details(), headers=officer)
        client.put(url, json=details(annual_salary="40000"), headers=officer)
        assert len(bank_checks(client, officer, employee.id)) == 1

        client.put(url, json=details(bank_sort_code="20-31-58"), headers=officer)
        assert len(bank_checks(client, officer, employee.id)) == 2

    @pytest.mark.parametrize(
        ("bank", "reason"),
        [
            ({"bank_sort_code": "11-11-11"}, "Sort code not recognised"),
            ({"bank_account_number": "12345670"}, "modulus check"),
            # A registered account whose holder is someone else.
            ({"bank_sort_code": "20-14-71", "bank_account_name": "John Smith"}, "does not match"),
        ],
    )
    def test_rejected_bank_details_are_not_saved(self, client, officer, make_employee, bank, reason):
        employee = make_employee()
        url = f"{API}/payroll/employees/{employee.id}/details"

        response = client.put(url, json=details(**bank), headers=officer)

        assert response.status_code == 422
        assert reason in response.json()["error"]["message"]
        assert response.json()["error"]["details"]["bank_check_reference"].startswith("BNK-")
        assert client.get(url, headers=officer).status_code == 404
        assert bank_checks(client, officer, employee.id)[0]["status"] == "failed"

    def test_close_name_match_is_accepted(self, client, officer, make_employee):
        employee = make_employee()
        registered = make_account_number("1234567")  # registered to "Priya Shah" at 20-14-71

        response = client.put(
            f"{API}/payroll/employees/{employee.id}/details",
            json=details(bank_sort_code="20-14-71", bank_account_number=registered, bank_account_name="P Shah"),
            headers=officer,
        )

        assert response.status_code == 200
        assert response.json()["bank_verified"] is True

    def test_bank_outage_saves_details_as_unverified(self, client, officer, make_employee):
        employee = make_employee()

        response = client.put(
            f"{API}/payroll/employees/{employee.id}/details", json=details(bank_sort_code="99-99-99"), headers=officer
        )

        assert response.status_code == 200
        assert response.json()["bank_verified"] is False
        assert response.json()["bank_name"] is None
        assert bank_checks(client, officer, employee.id)[0]["status"] == "error"

    def test_resubmitting_unverified_details_retries_the_bank_check(self, client, officer, make_employee):
        employee = make_employee()
        bank = SwitchableBank()
        app.dependency_overrides[get_bank_provider] = lambda: bank
        url = f"{API}/payroll/employees/{employee.id}/details"

        bank.down = True
        assert client.put(url, json=details(), headers=officer).json()["bank_verified"] is False
        assert client.put(url, json=details(), headers=officer).json()["bank_verified"] is False  # still down
        bank.down = False
        retried = client.put(url, json=details(), headers=officer).json()

        assert retried["bank_verified"] is True
        assert retried["bank_name"] == "Thames Mutual"
        assert [c["status"] for c in bank_checks(client, officer, employee.id)] == ["passed", "error", "error"]

    def test_unverified_employee_can_be_paid_once_the_bank_is_back(self, client, officer, make_employee):
        employee = make_employee()
        bank = SwitchableBank()
        app.dependency_overrides[get_bank_provider] = lambda: bank
        url = f"{API}/payroll/employees/{employee.id}/details"
        bank.down = True
        client.put(url, json=details(), headers=officer)
        run(client, officer)
        record_id = records(client, officer)["items"][0]["id"]
        client.post(f"{API}/payroll/records/{record_id}/approve", headers=officer)
        bank.down = False

        assert client.post(f"{API}/payroll/records/{record_id}/pay", headers=officer).status_code == 409
        client.put(url, json=details(), headers=officer)
        assert client.post(f"{API}/payroll/records/{record_id}/pay", headers=officer).json()["status"] == "paid"

    def test_terminated_employee(self, client, officer, make_employee):
        employee = make_employee(status=EmployeeStatus.TERMINATED)
        response = client.put(f"{API}/payroll/employees/{employee.id}/details", json=details(), headers=officer)
        assert response.status_code == 409

    def test_missing_employee_or_details(self, client, officer, make_employee):
        assert client.put(f"{API}/payroll/employees/9999/details", json=details(), headers=officer).status_code == 404
        employee = make_employee()
        response = client.get(f"{API}/payroll/employees/{employee.id}/details", headers=officer)
        assert response.status_code == 404
        assert response.json()["error"]["message"] == "No payroll details recorded for this employee"

    @pytest.mark.parametrize(
        "overrides",
        [
            {"annual_salary": "0"},
            {"annual_salary": "10000000.01"},
            {"tax_code": "K100"},
            {"pension_rate": "101"},
            {"bank_sort_code": "40-47"},
            {"bank_account_number": "1234567"},
        ],
    )
    def test_invalid_input(self, client, officer, make_employee, overrides):
        employee = make_employee()
        response = client.put(f"{API}/payroll/employees/{employee.id}/details", json=details(**overrides), headers=officer)
        assert response.status_code == 422


class TestSalary:
    def test_monthly_breakdown(self, client, officer, make_department, make_employee, make_payroll_detail):
        department = make_department(name="Finance", code="FIN")
        employee = make_employee(department_id=department.id, job_title="Accountant")
        make_payroll_detail(employee, annual_salary="36000", pension_rate="5")

        body = client.get(f"{API}/payroll/employees/{employee.id}/salary", headers=officer).json()

        assert body["department"] == "Finance"
        assert body["job_title"] == "Accountant"
        assert {k: Decimal(v) for k, v in body["monthly"].items()} == {
            "gross_pay": Decimal("3000.00"),
            "pension_contribution": Decimal("150.00"),
            "income_tax": Decimal("360.50"),
            "national_insurance": Decimal("156.20"),
            "net_pay": Decimal("2333.30"),
        }
        assert Decimal(body["annual_net_pay"]) == Decimal("27999.60")


class TestPayrollRun:
    def test_creates_draft_records_for_payable_staff(self, client, officer, make_employee, make_payroll_detail):
        active = make_employee()
        on_leave = make_employee(status=EmployeeStatus.ON_LEAVE)
        for employee in (active, on_leave):
            make_payroll_detail(employee)

        response = run(client, officer)

        assert response.status_code == 201
        body = response.json()
        assert body["records_created"] == 2
        assert body["pay_date"] == "2025-01-31"  # defaults to the period end
        assert Decimal(body["total_gross_pay"]) == Decimal("6000.00")
        assert Decimal(body["total_net_pay"]) == Decimal("4666.60")
        assert body["skipped"] == []
        items = records(client, officer)["items"]
        assert {r["employee"]["id"] for r in items} == {active.id, on_leave.id}
        assert {r["status"] for r in items} == {"draft"}

    def test_reports_who_was_skipped_and_why(self, client, officer, make_employee, make_payroll_detail):
        no_details = make_employee()
        starts_later = make_employee(hire_date="2025-02-10")
        make_payroll_detail(starts_later)

        skipped = {s["employee_id"]: s["reason"] for s in run(client, officer).json()["skipped"]}

        assert skipped == {
            no_details.id: "No payroll details recorded",
            starts_later.id: "Starts after this pay period",
        }

    @pytest.mark.parametrize("status", [EmployeeStatus.SUSPENDED, EmployeeStatus.TERMINATED])
    def test_unpaid_statuses_are_left_out(self, client, officer, db, make_employee, make_payroll_detail, status):
        employee = make_employee()
        make_payroll_detail(employee)
        employee.status = status
        db.commit()

        body = run(client, officer).json()

        assert body["records_created"] == 0
        assert body["skipped"] == []

    def test_running_the_same_period_twice_pays_nobody_twice(self, client, officer, make_employee, make_payroll_detail):
        make_payroll_detail(make_employee())
        run(client, officer)

        second = run(client, officer).json()

        assert second["records_created"] == 0
        assert second["skipped"][0]["reason"] == "Already has a payroll record covering this period"
        assert records(client, officer)["total"] == 1

    @pytest.mark.parametrize(
        "overlapping",
        [
            {"period_start": "2025-01-15", "period_end": "2025-02-14"},  # starts inside
            {"period_start": "2024-12-20", "period_end": "2025-01-05"},  # ends inside
            {"period_start": "2025-01-10", "period_end": "2025-01-20"},  # entirely inside
            {"period_start": "2025-01-31", "period_end": "2025-02-27"},  # shares the last day
        ],
    )
    def test_overlapping_period_does_not_pay_twice(self, client, officer, make_employee, make_payroll_detail, overlapping):
        make_payroll_detail(make_employee())
        run(client, officer, JANUARY)

        body = run(client, officer, overlapping).json()

        assert body["records_created"] == 0
        assert body["skipped"][0]["reason"] == "Already has a payroll record covering this period"

    def test_next_period_is_paid_and_overlap_only_blocks_the_overlapping_employee(
        self, client, officer, make_employee, make_payroll_detail
    ):
        paid_in_january = make_employee()
        make_payroll_detail(paid_in_january)
        run(client, officer, JANUARY)
        new_starter = make_employee()
        make_payroll_detail(new_starter)

        overlapping = run(client, officer, {"period_start": "2025-01-15", "period_end": "2025-02-14"}).json()
        assert overlapping["records_created"] == 1
        assert [s["employee_id"] for s in overlapping["skipped"]] == [paid_in_january.id]

        assert run(client, officer, {"period_start": "2025-02-15", "period_end": "2025-03-14"}).json()["records_created"] == 2

    def test_custom_pay_date(self, client, officer, make_employee, make_payroll_detail):
        make_payroll_detail(make_employee())
        assert run(client, officer, pay_date="2025-01-28").json()["pay_date"] == "2025-01-28"

    @pytest.mark.parametrize(
        "period",
        [
            {"period_start": "2025-01-31", "period_end": "2025-01-01"},  # ends before it starts
            {"period_start": "2025-01-01", "period_end": "2025-02-02"},  # longer than a month
        ],
    )
    def test_invalid_period(self, client, officer, period):
        assert run(client, officer, period).status_code == 422

    def test_record_keeps_the_salary_at_the_time(self, client, officer, make_employee, make_payroll_detail):
        employee = make_employee()
        make_payroll_detail(employee, annual_salary="36000")
        run(client, officer)

        make_payroll_detail(employee, annual_salary="48000")

        record = records(client, officer)["items"][0]
        assert Decimal(record["annual_salary"]) == Decimal("36000")
        assert Decimal(record["gross_pay"]) == Decimal("3000.00")


class TestRecordLifecycle:
    def test_approve_then_pay(self, client, officer, approved_record):
        url = f"{API}/payroll/records/{approved_record['id']}"

        response = client.post(f"{url}/pay", headers=officer)

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "paid"
        assert body["payment_reference"].startswith("FP-")
        assert body["paid_at"] is not None
        assert body["failure_reason"] is None

    def test_cannot_pay_twice(self, client, officer, approved_record):
        url = f"{API}/payroll/records/{approved_record['id']}/pay"
        client.post(url, headers=officer)
        assert client.post(url, headers=officer).status_code == 409

    def test_cannot_approve_twice(self, client, officer, approved_record):
        response = client.post(f"{API}/payroll/records/{approved_record['id']}/approve", headers=officer)
        assert response.status_code == 409

    def test_cannot_pay_a_draft(self, client, officer, make_employee, make_payroll_detail):
        make_payroll_detail(make_employee())
        run(client, officer)
        record = records(client, officer)["items"][0]

        assert client.post(f"{API}/payroll/records/{record['id']}/pay", headers=officer).status_code == 409

    def test_unverified_bank_details_block_payment(self, client, officer, make_employee, make_payroll_detail):
        make_payroll_detail(make_employee(), bank_sort_code="99-99-99")  # saved unverified during an outage
        run(client, officer)
        record = records(client, officer)["items"][0]
        client.post(f"{API}/payroll/records/{record['id']}/approve", headers=officer)

        response = client.post(f"{API}/payroll/records/{record['id']}/pay", headers=officer)

        assert response.status_code == 409
        assert "verified" in response.json()["error"]["message"]

    def test_declined_payment_can_be_retried_after_fixing_bank_details(
        self, client, officer, make_employee, make_payroll_detail
    ):
        employee = make_employee()
        make_payroll_detail(employee, bank_sort_code=CLOSED_SORT_CODE, bank_account_number=CLOSED_ACCOUNT)
        run(client, officer)
        record_id = records(client, officer)["items"][0]["id"]
        client.post(f"{API}/payroll/records/{record_id}/approve", headers=officer)
        pay_url = f"{API}/payroll/records/{record_id}/pay"

        failed = client.post(pay_url, headers=officer).json()
        assert failed["status"] == "failed"
        assert failed["failure_reason"] == "Beneficiary account is closed"

        client.put(
            f"{API}/payroll/employees/{employee.id}/details",
            json=details(bank_account_name=employee.full_name),
            headers=officer,
        )
        paid = client.post(pay_url, headers=officer).json()
        assert paid["status"] == "paid"
        assert paid["failure_reason"] is None

    def test_bank_outage_during_payment_leaves_the_record_unchanged(self, client, officer, approved_record):
        bank = SwitchableBank()
        app.dependency_overrides[get_bank_provider] = lambda: bank
        url = f"{API}/payroll/records/{approved_record['id']}"

        bank.down = True
        response = client.post(f"{url}/pay", headers=officer)
        assert response.status_code == 502
        assert error_code(response) == "external_service_error"
        assert client.get(url, headers=officer).json()["status"] == "approved"

        bank.down = False
        assert client.post(f"{url}/pay", headers=officer).json()["status"] == "paid"

    def test_only_drafts_can_be_deleted(self, client, officer, approved_record, make_employee, make_payroll_detail):
        assert client.delete(f"{API}/payroll/records/{approved_record['id']}", headers=officer).status_code == 409

        make_payroll_detail(make_employee())
        draft = run(client, officer, FEBRUARY) and records(client, officer, status="draft")["items"][0]
        assert client.delete(f"{API}/payroll/records/{draft['id']}", headers=officer).status_code == 204
        assert client.get(f"{API}/payroll/records/{draft['id']}", headers=officer).status_code == 404

    def test_missing_record(self, client, officer):
        assert client.get(f"{API}/payroll/records/9999", headers=officer).status_code == 404
        assert client.post(f"{API}/payroll/records/9999/approve", headers=officer).status_code == 404


class TestListRecords:
    def test_filters_and_newest_period_first(self, client, officer, make_employee, make_payroll_detail):
        first, second = make_employee(), make_employee()
        for employee in (first, second):
            make_payroll_detail(employee)
        run(client, officer, JANUARY)
        run(client, officer, FEBRUARY)

        everything = records(client, officer)
        assert everything["total"] == 4
        assert [r["period_start"] for r in everything["items"]] == ["2025-02-01"] * 2 + ["2025-01-01"] * 2
        assert records(client, officer, employee_id=first.id)["total"] == 2
        assert records(client, officer, period_start="2025-01-01")["total"] == 2
        assert records(client, officer, status="paid")["total"] == 0


class TestSummary:
    def test_totals_by_status_and_department(
        self, client, officer, make_department, make_employee, make_payroll_detail
    ):
        finance = make_department(name="Finance", code="FIN")
        for employee in (make_employee(department_id=finance.id), make_employee(department_id=finance.id), make_employee()):
            make_payroll_detail(employee)
        run(client, officer, JANUARY)
        run(client, officer, FEBRUARY)  # outside the summary's range
        january = records(client, officer, period_start="2025-01-01")["items"]
        client.post(f"{API}/payroll/records/{january[0]['id']}/approve", headers=officer)

        response = client.get(f"{API}/payroll/summary", params=JANUARY, headers=officer)

        assert response.status_code == 200
        body = response.json()
        assert body["totals"]["records"] == 3
        assert Decimal(body["totals"]["gross_pay"]) == Decimal("9000.00")
        assert Decimal(body["totals"]["net_pay"]) == Decimal("6999.90")
        assert body["by_status"] == {"draft": 2, "approved": 1}
        departments = {d["department_name"]: d for d in body["by_department"]}
        assert departments["Finance"]["records"] == 2
        assert Decimal(departments["Finance"]["income_tax"]) == Decimal("721.00")
        assert departments["Unassigned"]["records"] == 1
        assert departments["Unassigned"]["department_id"] is None

    def test_empty_range(self, client, officer):
        body = client.get(f"{API}/payroll/summary", params=JANUARY, headers=officer).json()
        assert body["totals"]["records"] == 0
        assert Decimal(body["totals"]["gross_pay"]) == 0
        assert body["by_department"] == []

    def test_end_before_start(self, client, officer):
        response = client.get(
            f"{API}/payroll/summary", params={"period_start": "2025-02-01", "period_end": "2025-01-01"}, headers=officer
        )
        assert response.status_code == 422
        assert error_code(response) == "validation_error"


class TestEmployeeDeletion:
    def test_deleting_an_employee_removes_their_payroll(self, client, hr, officer, db, make_employee, make_payroll_detail):
        employee = make_employee()
        make_payroll_detail(employee)
        run(client, officer)

        assert client.delete(f"{API}/employees/{employee.id}", headers=hr).status_code == 204

        db.expire_all()
        assert db.query(PayrollDetail).count() == 0
        assert db.query(PayrollRecord).count() == 0


class TestMyPayroll:
    """Anyone can read their own pay (matched by sign-in email), whatever their role."""

    def test_employee_reads_own_details_and_payslips(self, client, make_user, make_employee, make_payroll_detail, officer):
        user = make_user(Role.EMPLOYEE)
        me = make_employee(email=user.email)
        make_payroll_detail(me, annual_salary="42000")
        someone_else = make_employee(email="someone.else@example.com")
        make_payroll_detail(someone_else)
        run(client, officer)
        headers = headers_for(user)

        detail = client.get(f"{API}/payroll/me/details", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["employee_id"] == me.id
        assert Decimal(detail.json()["annual_salary"]) == Decimal("42000")
        assert "bank_account_number" not in detail.json()

        payslips = client.get(f"{API}/payroll/me/records", headers=headers).json()
        assert payslips["total"] == 1
        assert payslips["items"][0]["employee"]["id"] == me.id

    def test_no_record_or_no_details_is_not_found(self, client, make_user, make_employee):
        stranger = make_user(Role.EMPLOYEE)
        assert client.get(f"{API}/payroll/me/details", headers=headers_for(stranger)).status_code == 404

        user = make_user(Role.RECRUITER)
        make_employee(email=user.email)
        assert client.get(f"{API}/payroll/me/details", headers=headers_for(user)).status_code == 404
        assert client.get(f"{API}/payroll/me/records", headers=headers_for(user)).json()["total"] == 0

    def test_needs_sign_in(self, client):
        assert client.get(f"{API}/payroll/me/details").status_code == 401


class TestRecordsByDepartment:
    def test_records_carry_and_filter_by_department(self, client, officer, make_employee, make_payroll_detail, make_department):
        engineering = make_department(name="Engineering", code="ENG")
        sales = make_department(name="Sales", code="SAL")
        engineer = make_employee(department_id=engineering.id)
        seller = make_employee(department_id=sales.id)
        for person in (engineer, seller):
            make_payroll_detail(person)
        run(client, officer)

        all_records = records(client, officer)
        by_employee = {r["employee"]["id"]: r for r in all_records["items"]}
        assert by_employee[engineer.id]["department"]["name"] == "Engineering"
        assert by_employee[seller.id]["department"]["code"] == "SAL"

        only_sales = records(client, officer, department_id=sales.id)
        assert [r["employee"]["id"] for r in only_sales["items"]] == [seller.id]

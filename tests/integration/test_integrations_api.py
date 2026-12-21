"""External checks (/integrations): DBS, right to work, bank validation and the audit trail.

These run against the simulated providers. Their test values are documented in
api/app/modules/integrations/providers/data.py.
"""

import re
from datetime import date

import pytest

from api.app.core.config import settings
from api.app.core.security import Role
from api.app.modules.integrations.providers.data import make_account_number
from tests.integration.helpers import API, VALID_ACCOUNT, error_code, headers_for

REGISTERED_ACCOUNT = make_account_number("1234567")  # held by "Priya Shah" at 20-14-71

# People whose simulated DBS result is known (the outcome is fixed per name and date of birth).
CLEAR = {"first_name": "Priya", "last_name": "Shah", "date_of_birth": "1990-05-17"}
PENDING = {"first_name": "Sam", "last_name": "Carter", "date_of_birth": "1991-01-01"}
HAS_RECORD = {"first_name": "Morgan", "last_name": "Blake", "date_of_birth": "1988-04-12"}


def dbs_check(client, headers, **body):
    return client.post(f"{API}/integrations/dbs-checks", json=body, headers=headers)


def rtw_check(client, headers, **body):
    return client.post(f"{API}/integrations/right-to-work-checks", json=body, headers=headers)


def validate_bank(client, headers, **overrides):
    body = {"account_name": "Priya Shah", "sort_code": "40-47-85", "account_number": VALID_ACCOUNT} | overrides
    return client.post(f"{API}/integrations/bank-account-validations", json=body, headers=headers)


def employee(client, headers, employee_id):
    return client.get(f"{API}/employees/{employee_id}", headers=headers).json()


class TestPermissions:
    @pytest.mark.parametrize(("role", "allowed"), [(Role.HR_MANAGER, True), (Role.RECRUITER, True), (Role.PAYROLL_OFFICER, False)])
    def test_who_can_run_screening_checks(self, client, auth_headers, make_employee, role, allowed):
        person = make_employee(**CLEAR)
        headers = auth_headers(role)
        expected = 201 if allowed else 403

        assert dbs_check(client, headers, employee_id=person.id).status_code == expected
        assert rtw_check(client, headers, employee_id=person.id, share_code="U12345678").status_code == expected

    @pytest.mark.parametrize(("role", "allowed"), [(Role.HR_MANAGER, True), (Role.PAYROLL_OFFICER, True), (Role.RECRUITER, False)])
    def test_who_can_validate_bank_accounts(self, client, auth_headers, role, allowed):
        assert validate_bank(client, auth_headers(role)).status_code == (200 if allowed else 403)

    def test_employees_cannot_see_checks_or_providers(self, client, auth_headers):
        headers = auth_headers(Role.EMPLOYEE)
        assert client.get(f"{API}/integrations/checks", headers=headers).status_code == 403
        assert client.get(f"{API}/integrations/providers", headers=headers).status_code == 403


class TestProviders:
    def test_lists_the_simulated_services_and_their_test_values(self, client, auth_headers):
        body = client.get(f"{API}/integrations/providers", headers=auth_headers(Role.PAYROLL_OFFICER)).json()

        assert {p["check_type"] for p in body} == {"bank_account", "dbs", "right_to_work"}
        assert {p["mode"] for p in body} == {"simulated"}
        bank = next(p for p in body if p["check_type"] == "bank_account")
        assert bank["test_values"]["outage_sort_code"] == "99-99-99"

    def test_checks_fail_cleanly_when_simulation_is_switched_off(self, client, hr, make_employee, monkeypatch):
        person = make_employee(**CLEAR)
        monkeypatch.setattr(settings, "external_services_mock", False)

        response = dbs_check(client, hr, employee_id=person.id)

        assert response.status_code == 502
        assert "EXTERNAL_SERVICES_MOCK" in response.json()["error"]["message"]


class TestDbsChecks:
    def test_clear_result_updates_the_employee(self, client, hr, make_user, make_employee):
        user = make_user(Role.RECRUITER)
        person = make_employee(**CLEAR)

        response = dbs_check(client, headers_for(user), employee_id=person.id, level="enhanced")

        assert response.status_code == 201
        check = response.json()
        assert re.fullmatch(rf"DBS-{date.today():%Y%m%d}-[0-9A-F]{{6}}", check["reference"])
        assert check["check_type"] == "dbs"
        assert check["status"] == "passed"
        assert check["summary"] == "No records found"
        assert check["employee_id"] == person.id
        assert check["requested_by_id"] == user.id
        assert check["request_payload"]["level"] == "enhanced"
        assert check["response_payload"]["level"] == "enhanced"
        assert check["response_payload"]["certificate_number"]
        assert check["completed_at"] is not None
        assert employee(client, hr, person.id)["dbs_status"] == "clear"

    def test_record_found_needs_review(self, client, hr, make_employee):
        person = make_employee(**HAS_RECORD)

        check = dbs_check(client, hr, employee_id=person.id).json()

        assert check["status"] == "review_required"
        assert check["summary"] == "1 disclosure(s) found; manual review required"
        assert check["response_payload"]["disclosures"] == ["Caution: theft (2016), spent"]
        assert employee(client, hr, person.id)["dbs_status"] == "record_found"

    def test_pending_result(self, client, hr, make_employee):
        person = make_employee(**PENDING)

        check = dbs_check(client, hr, employee_id=person.id).json()

        assert check["status"] == "pending"
        assert check["response_payload"]["certificate_number"] is None
        assert employee(client, hr, person.id)["dbs_status"] == "pending"

    def test_service_outage_is_recorded_and_leaves_the_employee_unchanged(self, client, hr, make_employee):
        person = make_employee(last_name="Unavailable")

        response = dbs_check(client, hr, employee_id=person.id)

        assert response.status_code == 502
        assert error_code(response) == "external_service_error"
        reference = response.json()["error"]["details"]["check_reference"]
        [check] = client.get(f"{API}/integrations/checks", params={"employee_id": person.id}, headers=hr).json()["items"]
        assert check["reference"] == reference
        assert check["status"] == "error"
        assert employee(client, hr, person.id)["dbs_status"] == "not_checked"

    def test_job_applicant_needs_a_date_of_birth(self, client, hr, make_job, make_application):
        application = make_application(make_job(), first_name="Priya", last_name="Shah")

        missing = dbs_check(client, hr, application_id=application.id)
        assert missing.status_code == 422
        assert error_code(missing) == "validation_error"

        check = dbs_check(client, hr, application_id=application.id, date_of_birth="1990-05-17").json()
        assert check["application_id"] == application.id
        assert check["employee_id"] is None
        assert check["status"] == "passed"

    @pytest.mark.parametrize("body", [{}, {"employee_id": 1, "application_id": 1}], ids=["neither", "both"])
    def test_exactly_one_subject(self, client, hr, body):
        assert dbs_check(client, hr, **body).status_code == 422

    @pytest.mark.parametrize("subject", ["employee_id", "application_id"])
    def test_missing_subject(self, client, hr, subject):
        response = dbs_check(client, hr, **{subject: 9999, "date_of_birth": "1990-01-01"})
        assert response.status_code == 404


class TestRightToWorkChecks:
    def test_unlimited_right_to_work(self, client, hr, make_employee):
        person = make_employee(date_of_birth="1986-09-02")

        response = rtw_check(client, hr, employee_id=person.id, share_code="a3f8 r2l6n")  # tidied to A3F8R2L6N

        assert response.status_code == 201
        check = response.json()
        assert check["status"] == "passed"
        assert check["summary"] == "Unlimited"
        assert check["request_payload"]["share_code"] == "A3F8R2L6N"
        record = employee(client, hr, person.id)
        assert record["right_to_work_status"] == "unlimited"
        assert record["right_to_work_expiry"] is None

    def test_time_limited_records_the_expiry(self, client, hr, make_employee):
        person = make_employee()

        check = rtw_check(client, hr, employee_id=person.id, share_code="T12345678").json()

        record = employee(client, hr, person.id)
        assert check["status"] == "passed"
        assert record["right_to_work_status"] == "time_limited"
        assert date.fromisoformat(record["right_to_work_expiry"]) > date.today()
        assert check["summary"] == f"Time limited until {record['right_to_work_expiry']}"

    @pytest.mark.parametrize(
        ("share_code", "date_of_birth", "employee_status"),
        [
            ("H5D9T1C7B", "1998-01-27", "expired"),  # permission ended in 2024
            ("N12345678", "1990-05-17", "no_right_to_work"),
        ],
    )
    def test_failed_checks_update_the_employee(self, client, hr, make_employee, share_code, date_of_birth, employee_status):
        person = make_employee(date_of_birth=date_of_birth)

        check = rtw_check(client, hr, employee_id=person.id, share_code=share_code).json()

        assert check["status"] == "failed"
        assert employee(client, hr, person.id)["right_to_work_status"] == employee_status

    @pytest.mark.parametrize(
        ("share_code", "summary"),
        [("A3F8R2L6N", "Details mismatch"), ("Q12345678", "Not found")],  # wrong date of birth; unknown code
    )
    def test_inconclusive_checks_leave_the_employee_unchanged(self, client, hr, make_employee, share_code, summary):
        person = make_employee(date_of_birth="1990-05-17")

        check = rtw_check(client, hr, employee_id=person.id, share_code=share_code).json()

        assert check["status"] == "failed"
        assert check["summary"] == summary
        assert employee(client, hr, person.id)["right_to_work_status"] == "not_checked"

    def test_service_outage(self, client, hr, make_employee):
        person = make_employee()

        response = rtw_check(client, hr, employee_id=person.id, share_code="ZZZZZZZZZ")

        assert response.status_code == 502
        assert employee(client, hr, person.id)["right_to_work_status"] == "not_checked"

    @pytest.mark.parametrize("share_code", ["A3F8R2L6", "A3F8R2L6N1", "A3F8-R2L6"])
    def test_invalid_share_code(self, client, hr, make_employee, share_code):
        person = make_employee()
        assert rtw_check(client, hr, employee_id=person.id, share_code=share_code).status_code == 422


class TestBankValidation:
    def test_valid_account(self, client, hr):
        response = validate_bank(client, hr)

        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is True
        assert (body["bank_name"], body["branch"]) == ("Thames Mutual", "Oxford High Street")
        assert body["name_match"] == "match"
        assert body["reason"] is None
        check = client.get(f"{API}/integrations/checks/{body['check_id']}", headers=hr).json()
        assert check["status"] == "passed"
        assert check["request_payload"]["account_number"] == "****5674"

    @pytest.mark.parametrize(
        ("name", "valid", "name_match"),
        [("Priya Shah", True, "match"), ("Ms P. Shah", True, "close_match"), ("John Smith", False, "no_match")],
    )
    def test_confirmation_of_payee(self, client, hr, name, valid, name_match):
        body = validate_bank(
            client, hr, sort_code="20-14-71", account_number=REGISTERED_ACCOUNT, account_name=name
        ).json()
        assert body["valid"] is valid
        assert body["name_match"] == name_match

    @pytest.mark.parametrize(
        ("overrides", "reason"),
        [
            ({"sort_code": "11-11-11"}, "Sort code not recognised"),
            ({"account_number": "12345670"}, "Account number failed the modulus check"),
        ],
    )
    def test_invalid_account(self, client, hr, overrides, reason):
        body = validate_bank(client, hr, **overrides).json()
        assert body["valid"] is False
        assert body["reason"] == reason

    def test_bank_outage(self, client, hr):
        response = validate_bank(client, hr, sort_code="99-99-99")

        assert response.status_code == 502
        reference = response.json()["error"]["details"]["check_reference"]
        [check] = client.get(f"{API}/integrations/checks", params={"status": "error"}, headers=hr).json()["items"]
        assert check["reference"] == reference


class TestCheckHistory:
    def test_newest_first_with_filters(self, client, hr, make_employee):
        person = make_employee(**CLEAR)
        dbs = dbs_check(client, hr, employee_id=person.id).json()
        rtw = rtw_check(client, hr, employee_id=person.id, share_code="N12345678").json()
        bank = validate_bank(client, hr).json()

        def ids(**params):
            return [c["id"] for c in client.get(f"{API}/integrations/checks", params=params, headers=hr).json()["items"]]

        assert ids() == [bank["check_id"], rtw["id"], dbs["id"]]
        assert ids(employee_id=person.id) == [rtw["id"], dbs["id"]]
        assert ids(check_type="dbs") == [dbs["id"]]
        assert ids(status="failed") == [rtw["id"]]

    def test_missing_check(self, client, hr):
        assert client.get(f"{API}/integrations/checks/9999", headers=hr).status_code == 404

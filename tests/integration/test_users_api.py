"""Managing staff accounts (/users), which only admins may do."""

import pytest

from api.app.core.security import Role
from tests.integration.helpers import API, PASSWORD, error_code, headers_for

NON_ADMIN_ROLES = [Role.HR_MANAGER, Role.PAYROLL_OFFICER, Role.RECRUITER, Role.EMPLOYEE]


def new_user(**overrides):
    return {"email": "new.person@example.com", "full_name": "New Person", "role": "recruiter", "password": PASSWORD} | overrides


def login(client, email, password=PASSWORD):
    return client.post(f"{API}/auth/login", data={"username": email, "password": password})


class TestPermissions:
    @pytest.mark.parametrize("role", NON_ADMIN_ROLES)
    def test_only_admins_can_manage_users(self, client, auth_headers, make_user, role):
        headers = auth_headers(role)
        other = make_user()

        assert client.get(f"{API}/users", headers=headers).status_code == 403
        assert client.post(f"{API}/users", json=new_user(), headers=headers).status_code == 403
        assert client.get(f"{API}/users/{other.id}", headers=headers).status_code == 403
        assert client.patch(f"{API}/users/{other.id}", json={"full_name": "X Y"}, headers=headers).status_code == 403

    def test_forbidden_response_names_the_required_role(self, client, auth_headers):
        response = client.get(f"{API}/users", headers=auth_headers(Role.HR_MANAGER))
        assert error_code(response) == "permission_denied"
        assert response.json()["error"]["details"] == {"required_roles": ["admin"]}

    def test_needs_sign_in(self, client):
        assert client.get(f"{API}/users").status_code == 401


class TestCreateUser:
    def test_creates_a_user_who_can_sign_in(self, client, admin):
        response = client.post(f"{API}/users", json=new_user(email="New.Person@Example.COM"), headers=admin)

        assert response.status_code == 201
        body = response.json()
        assert body["email"] == "new.person@example.com"  # stored in lower case
        assert body["role"] == "recruiter"
        assert body["is_active"] is True
        assert body["last_login_at"] is None
        assert "password" not in body and "hashed_password" not in body
        assert login(client, "new.person@example.com").status_code == 200

    def test_role_defaults_to_employee(self, client, admin):
        payload = new_user()
        del payload["role"]
        assert client.post(f"{API}/users", json=payload, headers=admin).json()["role"] == "employee"

    def test_duplicate_email_in_any_case_conflicts(self, client, admin, make_user):
        make_user(email="taken@example.com")

        response = client.post(f"{API}/users", json=new_user(email="TAKEN@example.com"), headers=admin)

        assert response.status_code == 409
        assert error_code(response) == "conflict"

    @pytest.mark.parametrize(
        "overrides",
        [{"password": "short"}, {"email": "not-an-email"}, {"full_name": ""}, {"role": "superuser"}],
    )
    def test_invalid_input(self, client, admin, overrides):
        assert client.post(f"{API}/users", json=new_user(**overrides), headers=admin).status_code == 422


class TestListAndGetUsers:
    def test_lists_users_in_id_order_with_paging(self, client, admin, make_user):
        for _ in range(4):
            make_user()

        response = client.get(f"{API}/users", params={"skip": 1, "limit": 2}, headers=admin)

        body = response.json()
        assert body["total"] == 5  # four plus the admin
        assert (body["skip"], body["limit"]) == (1, 2)
        ids = [u["id"] for u in body["items"]]
        assert len(ids) == 2 and ids == sorted(ids)

    def test_filters_by_role_and_active(self, client, admin, make_user):
        make_user(Role.RECRUITER)
        make_user(Role.RECRUITER, is_active=False)
        make_user(Role.PAYROLL_OFFICER)

        recruiters = client.get(f"{API}/users", params={"role": "recruiter"}, headers=admin).json()
        active_recruiters = client.get(
            f"{API}/users", params={"role": "recruiter", "is_active": True}, headers=admin
        ).json()

        assert recruiters["total"] == 2
        assert active_recruiters["total"] == 1

    @pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"skip": -1}])
    def test_paging_limits(self, client, admin, params):
        assert client.get(f"{API}/users", params=params, headers=admin).status_code == 422

    def test_get_one(self, client, admin, make_user):
        user = make_user(email="one@example.com")
        assert client.get(f"{API}/users/{user.id}", headers=admin).json()["email"] == "one@example.com"

    def test_get_missing_user(self, client, admin):
        response = client.get(f"{API}/users/9999", headers=admin)
        assert response.status_code == 404
        assert response.json()["error"] == {"code": "not_found", "message": "User not found", "details": {"user_id": 9999}}


class TestUpdateUser:
    def test_updates_name_and_role(self, client, admin, make_user):
        user = make_user(Role.EMPLOYEE)

        response = client.patch(
            f"{API}/users/{user.id}", json={"full_name": "Renamed", "role": "hr_manager"}, headers=admin
        )

        assert response.status_code == 200
        assert response.json()["full_name"] == "Renamed"
        assert response.json()["role"] == "hr_manager"

    def test_changing_password(self, client, admin, make_user):
        user = make_user(email="pw@example.com")

        client.patch(f"{API}/users/{user.id}", json={"password": "a-brand-new-password"}, headers=admin)

        assert login(client, "pw@example.com").status_code == 401
        assert login(client, "pw@example.com", "a-brand-new-password").status_code == 200

    def test_deactivating_blocks_sign_in(self, client, admin, make_user):
        user = make_user(email="leaver@example.com")

        response = client.patch(f"{API}/users/{user.id}", json={"is_active": False}, headers=admin)

        assert response.json()["is_active"] is False
        assert login(client, "leaver@example.com").status_code == 401

    @pytest.mark.parametrize("change", [{"is_active": False}, {"role": "employee"}])
    def test_admin_cannot_lock_themselves_out(self, client, make_user, change):
        me = make_user(Role.ADMIN)

        response = client.patch(f"{API}/users/{me.id}", json=change, headers=headers_for(me))

        assert response.status_code == 409

    def test_admin_can_rename_themselves(self, client, make_user):
        me = make_user(Role.ADMIN)
        response = client.patch(
            f"{API}/users/{me.id}", json={"full_name": "Still Admin", "role": "admin"}, headers=headers_for(me)
        )
        assert response.status_code == 200

    def test_null_for_a_required_field_is_rejected(self, client, admin, make_user):
        user = make_user()

        response = client.patch(f"{API}/users/{user.id}", json={"full_name": None}, headers=admin)

        assert response.status_code == 422
        assert error_code(response) == "validation_error"

    def test_update_missing_user(self, client, admin):
        assert client.patch(f"{API}/users/9999", json={"full_name": "X Y"}, headers=admin).status_code == 404


class TestEmployeeLink:
    def test_users_name_their_employee_record_by_email(self, client, admin, make_user, make_employee):
        employee = make_employee(email="Linked.Person@example.com")
        linked = make_user(email="linked.person@example.com")
        unlinked = make_user(email="no.record@example.com")

        items = client.get(f"{API}/users", params={"limit": 100}, headers=admin).json()["items"]
        by_id = {u["id"]: u for u in items}
        assert by_id[linked.id]["employee_id"] == employee.id
        assert by_id[unlinked.id]["employee_id"] is None
        assert client.get(f"{API}/users/{linked.id}", headers=admin).json()["employee_id"] == employee.id

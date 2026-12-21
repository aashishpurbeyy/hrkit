"""Signing in (/auth/login) and reading the current user (/auth/me)."""

from datetime import timedelta

import pytest

from api.app.core.config import settings
from api.app.core.security import Role, create_access_token
from api.app.modules.auth.models import User
from tests.integration.helpers import API, PASSWORD, error_code, headers_for


def login(client, email: str, password: str = PASSWORD):
    return client.post(f"{API}/auth/login", data={"username": email, "password": password})


class TestLogin:
    def test_returns_a_working_bearer_token(self, client, make_user):
        make_user(Role.HR_MANAGER, email="hr@example.com")

        response = login(client, "hr@example.com")

        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["role"] == "hr_manager"
        assert body["expires_in"] == settings.access_token_expire_minutes * 60
        me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
        assert me.json()["email"] == "hr@example.com"

    def test_records_last_login(self, client, db, make_user):
        user = make_user(email="someone@example.com")
        assert user.last_login_at is None

        login(client, "someone@example.com")

        db.expire_all()
        assert db.get(User, user.id).last_login_at is not None

    @pytest.mark.parametrize("typed", ["SOMEONE@Example.com", "  someone@example.com  "])
    def test_email_is_case_and_space_insensitive(self, client, make_user, typed):
        make_user(email="someone@example.com")
        assert login(client, typed).status_code == 200

    def test_wrong_password(self, client, make_user):
        make_user(email="someone@example.com")

        response = login(client, "someone@example.com", "not-the-password")

        assert response.status_code == 401
        assert error_code(response) == "not_authenticated"
        assert response.headers["WWW-Authenticate"] == "Bearer"

    def test_unknown_email_gives_the_same_answer_as_a_wrong_password(self, client, make_user):
        make_user(email="someone@example.com")
        wrong_password = login(client, "someone@example.com", "not-the-password")
        unknown_email = login(client, "nobody@example.com")
        assert unknown_email.status_code == wrong_password.status_code == 401
        assert unknown_email.json() == wrong_password.json()  # doesn't reveal which accounts exist

    def test_deactivated_account_cannot_sign_in(self, client, make_user):
        make_user(email="gone@example.com", is_active=False)

        response = login(client, "gone@example.com")

        assert response.status_code == 401
        assert "deactivated" in response.json()["error"]["message"]

    def test_missing_fields(self, client):
        assert client.post(f"{API}/auth/login", data={"username": "a@example.com"}).status_code == 422


class TestMe:
    def test_returns_the_signed_in_user(self, client, make_user):
        user = make_user(Role.RECRUITER, email="rec@example.com")

        response = client.get(f"{API}/auth/me", headers=headers_for(user))

        assert response.status_code == 200
        body = response.json()
        assert body["id"] == user.id
        assert body["role"] == "recruiter"
        assert "password" not in str(body).lower()

    def test_needs_a_token(self, client):
        assert client.get(f"{API}/auth/me").status_code == 401

    @pytest.mark.parametrize("token", ["garbage", "a.b.c"])
    def test_rejects_an_invalid_token(self, client, token):
        response = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
        assert error_code(response) == "not_authenticated"

    def test_rejects_an_expired_token(self, client, make_user):
        user = make_user()
        token = create_access_token(user.id, user.role, expires_delta=timedelta(seconds=-1))

        response = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 401

    def test_token_for_a_deleted_user(self, client, db, make_user):
        user = make_user()
        headers = headers_for(user)
        db.delete(user)
        db.commit()

        response = client.get(f"{API}/auth/me", headers=headers)

        assert response.status_code == 401
        assert error_code(response) == "not_authenticated"


class TestExistingTokensFollowAccountChanges:
    """Tokens identify the user; their access is checked against the database on every request."""

    def test_deactivated_user_loses_access_immediately(self, client, db, make_user):
        user = make_user(Role.HR_MANAGER)
        headers = headers_for(user)
        assert client.get(f"{API}/employees", headers=headers).status_code == 200

        user.is_active = False
        db.commit()

        response = client.get(f"{API}/employees", headers=headers)
        assert response.status_code == 401
        assert error_code(response) == "not_authenticated"
        assert client.get(f"{API}/auth/me", headers=headers).status_code == 401

    def test_deactivation_through_the_api_takes_effect_at_once(self, client, admin, make_user):
        user = make_user(Role.HR_MANAGER)
        headers = headers_for(user)

        client.patch(f"{API}/users/{user.id}", json={"is_active": False}, headers=admin)

        assert client.get(f"{API}/employees", headers=headers).status_code == 401

    def test_reactivated_user_regains_access(self, client, db, make_user):
        user = make_user(Role.HR_MANAGER, is_active=False)
        headers = headers_for(user)
        assert client.get(f"{API}/employees", headers=headers).status_code == 401

        user.is_active = True
        db.commit()

        assert client.get(f"{API}/employees", headers=headers).status_code == 200

    def test_demoted_user_loses_permissions_immediately(self, client, admin, make_user):
        user = make_user(Role.HR_MANAGER)
        headers = headers_for(user)  # token still says hr_manager

        client.patch(f"{API}/users/{user.id}", json={"role": "employee"}, headers=admin)

        assert client.get(f"{API}/employees", headers=headers).status_code == 403
        assert client.get(f"{API}/auth/me", headers=headers).json()["role"] == "employee"

    def test_promoted_user_gains_permissions_immediately(self, client, admin, make_user):
        user = make_user(Role.EMPLOYEE)
        headers = headers_for(user)

        client.patch(f"{API}/users/{user.id}", json={"role": "hr_manager"}, headers=admin)

        assert client.get(f"{API}/employees", headers=headers).status_code == 200

    def test_role_claim_in_the_token_is_not_trusted(self, client, make_user):
        user = make_user(Role.EMPLOYEE)
        # A validly signed token that claims more than the account has (e.g. issued before a demotion).
        token = create_access_token(user.id, Role.ADMIN)

        response = client.get(f"{API}/users", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 403

import base64

import pytest

from api.app.core.security import Role
from tests.integration.helpers import API

W = f"{API}/workspace"
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()


def body(**overrides):
    return {"company_name": "Northwind Labs", "brand_color": "#1d4ed8", "logo": None, "icon": None} | overrides


class TestWorkspace:
    def test_defaults_are_public_before_anything_is_saved(self, client):
        response = client.get(W)
        assert response.status_code == 200
        assert response.json()["company_name"] == "Your Company"
        assert response.json()["brand_color"] == "#0F766E"

    def test_admin_saves_and_everyone_reads(self, client, admin):
        saved = client.put(W, json=body(login_headline="  Welcome aboard  ", login_message="", icon=PNG), headers=admin)
        assert saved.status_code == 200
        data = client.get(W).json()
        assert data["company_name"] == "Northwind Labs"
        assert data["brand_color"] == "#1D4ED8"
        assert data["login_headline"] == "Welcome aboard"
        assert data["login_message"] is None
        assert data["icon"] == PNG

        # Saving again updates the same settings, and null removes an image.
        client.put(W, json=body(company_name="Northwind", icon=None), headers=admin)
        data = client.get(W).json()
        assert (data["company_name"], data["icon"]) == ("Northwind", None)

    @pytest.mark.parametrize("role", [Role.HR_MANAGER, Role.EMPLOYEE])
    def test_only_admins_can_change_it(self, client, auth_headers, role):
        assert client.put(W, json=body(), headers=auth_headers(role)).status_code == 403

    def test_signing_in_is_required_to_change_it(self, client):
        assert client.put(W, json=body()).status_code == 401

    @pytest.mark.parametrize(
        "overrides",
        [
            {"company_name": "   "},
            {"brand_color": "blue"},
            {"brand_color": "#FFD700"},  # too light for white text
            {"logo": "https://example.com/logo.png"},
            {"logo": "data:text/html;base64,PHNjcmlwdD4="},
            {"icon": "data:image/png;base64," + "A" * 360_000},  # over 256 KB
        ],
    )
    def test_rejects_invalid_settings(self, client, admin, overrides):
        assert client.put(W, json=body(**overrides), headers=admin).status_code == 422

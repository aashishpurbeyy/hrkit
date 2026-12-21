"""The root and health endpoints, which need no sign-in."""

from api.app.core.config import settings


def test_root_describes_the_api(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"name": settings.app_name, "version": settings.app_version, "docs": "/docs"}


def test_health_checks_the_database(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}

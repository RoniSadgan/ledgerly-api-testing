import pytest

pytestmark = [pytest.mark.api, pytest.mark.smoke]


def test_health_returns_ok(client):
    """GET /health returns 200 and status ok when the API and database are up."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

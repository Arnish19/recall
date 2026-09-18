
from apps.api.main import app


def test_app_imports_successfully():
    """Verify the FastAPI app can be imported and basic routing works."""
    assert app is not None
    assert app.title == "MeetingMind API"


def test_healthz_endpoint_returns_ok():
    """Verify the /healthz endpoint returns a successful response."""
    from fastapi.testclient import TestClient

    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    data = response.json()
    assert data == {"status": "ok"}
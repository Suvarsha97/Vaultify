from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "vaultify-api"


def test_ready_reports_database_status():
    response = client.get("/health/ready")
    body = response.json()
    # 200 when PostgreSQL is running, 503 when it is not; both must be well-formed.
    assert response.status_code in (200, 503)
    assert body["database"] in ("up", "down")
    if response.status_code == 200:
        assert body["status"] == "ready"
    else:
        assert body["status"] == "not_ready"

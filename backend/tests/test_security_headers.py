"""Security headers on API responses (the web app's headers are set in frontend/nginx.conf)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_api_responses_carry_the_security_headers():
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Content-Security-Policy"].startswith("default-src 'none'")
    assert response.headers["Cache-Control"] == "no-store"  # banking data is never cached


def test_errors_carry_them_too():
    response = client.get("/agent/dashboard")  # not signed in
    assert response.status_code == 401
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_the_api_docs_still_load():
    response = client.get("/docs")
    assert response.status_code == 200
    assert "Content-Security-Policy" not in response.headers
    assert response.headers["X-Frame-Options"] == "DENY"


def test_hsts_is_only_sent_over_https():
    assert "Strict-Transport-Security" not in client.get("/health").headers
    secure = TestClient(app, base_url="https://testserver")
    assert "max-age=31536000" in secure.get("/health").headers["Strict-Transport-Security"]

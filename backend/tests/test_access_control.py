"""Customer and staff sign-in are separate, and every portal checks the role on the server."""

import pytest

from tests.conftest import TEST_PASSWORD, login

STAFF_ONLY = ["/agent/dashboard", "/agent/tickets", "/agent/staff", "/agent/kb-suggestions"]
ADMIN_ONLY = ["/admin/staff", "/admin/audit", "/admin/analytics", "/agent/security-events"]
CUSTOMER_ONLY = ["/tickets/mine"]


@pytest.fixture
def customer_headers(client, customer):
    return login(client, "/auth/login", customer.email)


@pytest.fixture
def agent_headers(client, agent):
    return login(client, "/auth/agent/login", agent.email)


@pytest.fixture
def admin_headers(client, admin):
    return login(client, "/auth/agent/login", admin.email)


def test_customers_cannot_use_the_staff_sign_in(client, customer):
    response = client.post(
        "/auth/agent/login", json={"email": customer.email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 401


def test_staff_cannot_use_the_customer_sign_in(client, agent, admin):
    for person in (agent, admin):
        response = client.post(
            "/auth/login", json={"email": person.email, "password": TEST_PASSWORD}
        )
        assert response.status_code == 401


def test_the_server_reports_the_role_used_for_the_landing_page(
    client, customer_headers, agent_headers, admin_headers
):
    assert client.get("/auth/me", headers=customer_headers).json()["kind"] == "customer"
    agent_me = client.get("/auth/me", headers=agent_headers).json()
    admin_me = client.get("/auth/me", headers=admin_headers).json()
    assert (agent_me["kind"], agent_me["role"]) == ("agent", "agent")
    assert (admin_me["kind"], admin_me["role"]) == ("agent", "admin")


@pytest.mark.parametrize("path", STAFF_ONLY + ADMIN_ONLY)
def test_customers_cannot_open_staff_or_admin_portals(client, customer_headers, path):
    assert client.get(path, headers=customer_headers).status_code == 403


@pytest.mark.parametrize("path", ADMIN_ONLY)
def test_agents_cannot_open_admin_functions(client, agent_headers, path):
    assert client.get(path, headers=agent_headers).status_code == 403


@pytest.mark.parametrize("path", ADMIN_ONLY + STAFF_ONLY)
def test_admins_can_open_both_portals(client, admin_headers, path):
    assert client.get(path, headers=admin_headers).status_code == 200


@pytest.mark.parametrize("path", CUSTOMER_ONLY)
def test_staff_cannot_use_customer_endpoints(client, agent_headers, admin_headers, path):
    assert client.get(path, headers=agent_headers).status_code == 403
    assert client.get(path, headers=admin_headers).status_code == 403


def test_a_forged_role_in_the_token_is_not_trusted(client, agent):
    """The role comes from the staff record on every request, not from the token's text."""
    import jwt

    from app.core.config import get_settings
    from app.core.security import JWT_ALGORITHM

    forged = jwt.encode(
        {"sub": f"agent:{agent.agent_code}", "role": "admin", "name": "Test Agent"},
        get_settings().jwt_secret,
        algorithm=JWT_ALGORITHM,
    )
    response = client.get("/admin/staff", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 403

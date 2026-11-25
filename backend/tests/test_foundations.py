"""Phase 0 foundations: the permission map, the general audit log and notifications."""

import pytest

from app.api.deps import CurrentUser
from app.core import permissions
from app.db.enums import ActorType, AuditAction, EntityType
from app.db.models import AuditEvent, Notification
from app.services import audit, customer_notifications
from tests.conftest import login

# ---------- Permission map ----------


def _user(kind, role):
    return CurrentUser(kind, "X-1", role, "Someone", "someone@gmail.com")


CUSTOMER = _user("customer", "customer")
AGENT = _user("agent", "agent")
LEAD = _user("agent", "lead")
ADMIN = _user("agent", "admin")


@pytest.mark.parametrize(
    ("permission", "allowed"),
    [
        ("profile.view_own", {"customer"}),
        ("cards.manage", {"admin"}),
        ("customers.view", {"admin"}),
        ("payments.record_outcome", {"admin"}),
        ("incidents.manage", {"lead", "admin"}),
        ("tickets.assign_any", {"lead", "admin"}),
        ("cards.view_on_ticket", {"agent", "lead", "admin"}),
    ],
)
def test_each_role_gets_exactly_its_permissions(permission, allowed):
    for user in (CUSTOMER, AGENT, LEAD, ADMIN):
        assert permissions.can(user, permission) == (permissions.role_of(user) in allowed)


def test_agents_can_never_manage_cards_or_customers():
    for permission in ("cards.manage", "customers.view", "payments.record_outcome"):
        assert not permissions.can(AGENT, permission)
        assert not permissions.can(LEAD, permission)


def test_an_unknown_permission_fails_loudly():
    with pytest.raises(KeyError):
        permissions.require("cards.mange")  # a typo must never silently allow or deny


# ---------- General audit log ----------


def test_audit_entries_can_describe_non_ticket_things(db_session, admin):
    user = CurrentUser("agent", admin.agent_code, "admin", admin.display_name, admin.email)
    event = audit.record(
        db_session,
        user,
        AuditAction.CLOSED,
        EntityType.CARD,
        42,
        details={"reason": "test"},
    )
    db_session.flush()
    assert event.ticket_id is None and event.entity_id == "42"
    assert event.actor_type == ActorType.ADMIN and event.actor_code == admin.agent_code


def test_ticket_entries_keep_their_ticket(db_session, customer):
    from app.ai.fake_provider import FakeProvider
    from app.schemas.ticket import TicketCreate
    from app.services.ticket_pipeline import create_ticket

    ticket = create_ticket(
        db_session,
        customer,
        TicketCreate(product="cards", subject="Card blocked", description="My card is blocked."),
        FakeProvider(),
    )
    rows = db_session.query(AuditEvent).filter_by(ticket_id=ticket.ticket_id).all()
    assert rows and all(r.entity_type == EntityType.TICKET for r in rows)


def test_admin_audit_log_filters_by_entity_type(client, admin, db_session):
    user = CurrentUser("agent", admin.agent_code, "admin", admin.display_name, admin.email)
    audit.record(db_session, user, AuditAction.CLOSED, EntityType.INCIDENT, "INC-TEST-1")
    db_session.flush()
    headers = login(client, "/auth/agent/login", admin.email)
    rows = client.get("/admin/audit?entity_type=incident", headers=headers).json()["items"]
    assert rows and all(r["entity_type"] == "incident" for r in rows)
    assert "INC-TEST-1" in [r["entity_id"] for r in rows]


# ---------- Notifications ----------


def test_the_same_alert_is_stored_only_once(db_session, customer):
    args = (customer.customer_id, "shortfall", "warning", "Possible shortfall", "Low funds.")
    assert customer_notifications.notify(db_session, *args, dedupe_key="shortfall:p1:2026-12")
    assert not customer_notifications.notify(db_session, *args, dedupe_key="shortfall:p1:2026-12")
    count = db_session.query(Notification).filter_by(customer_id=customer.customer_id).count()
    assert count == 1


def test_customers_see_and_mark_only_their_own_notifications(client, db_session, customer):
    from app.core.security import hash_password
    from app.db.models import Customer
    from tests.conftest import TEST_PASSWORD

    other = Customer(
        full_name="Other Person",
        email="other.person.notes@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        email_verified=True,
    )
    db_session.add(other)
    db_session.flush()
    customer_notifications.notify(
        db_session, customer.customer_id, "info", "info", "Mine", "For me.", "k1"
    )
    customer_notifications.notify(
        db_session, other.customer_id, "info", "info", "Theirs", "Not for me.", "k1"
    )
    db_session.flush()
    theirs = db_session.query(Notification).filter_by(customer_id=other.customer_id).one()

    headers = login(client, "/auth/login", customer.email)
    mine = client.get("/me/notifications", headers=headers).json()
    assert [n["title"] for n in mine["items"]] == ["Mine"] and mine["unread"] == 1
    blocked = client.post(f"/me/notifications/{theirs.notification_id}/read", headers=headers)
    assert blocked.status_code == 404
    own = mine["items"][0]["notification_id"]
    assert client.post(f"/me/notifications/{own}/read", headers=headers).json()["read_at"]


def test_staff_cannot_use_customer_notification_routes(client, agent, admin):
    for person in (agent, admin):
        headers = login(client, "/auth/agent/login", person.email)
        assert client.get("/me/notifications", headers=headers).status_code == 403

"""Forgot password: secure, time-limited, single-use reset links. Emails go to a test outbox."""

import re
from datetime import datetime, timedelta, timezone

from app.db.models import PasswordResetToken
from tests.conftest import TEST_PASSWORD, login, read_outbox

NEW_PASSWORD = "Green#Valley58"


def _request(client, email):
    return client.post("/auth/forgot-password", json={"email": email})


def _token(outbox) -> str:
    text = read_outbox(outbox, "password_reset")[-1]["text"]
    return re.search(r"reset-password\?token=([\w-]+)", text)[1]


def test_reset_link_is_emailed_and_only_its_hash_is_stored(
    client, customer, email_outbox, db_session
):
    response = _request(client, customer.email)
    assert response.status_code == 202
    mails = read_outbox(email_outbox, "password_reset")
    assert mails[0]["to"] == customer.email and "30 minutes" in mails[0]["text"]
    token = _token(email_outbox)
    stored = db_session.query(PasswordResetToken).filter_by(customer_id=customer.customer_id).one()
    assert token not in stored.token_hash  # the token itself is never saved


def test_unknown_email_gets_the_same_answer_and_no_email(client, customer, email_outbox):
    known = _request(client, customer.email)
    unknown = _request(client, "nobody.at.all@gmail.com")
    assert unknown.status_code == known.status_code == 202
    assert unknown.json() == known.json()  # nothing reveals which emails are registered
    assert len(read_outbox(email_outbox, "password_reset")) == 1  # only the real account


def test_full_reset_then_link_cannot_be_reused(client, customer, email_outbox):
    _request(client, customer.email)
    token = _token(email_outbox)
    assert client.post("/auth/reset-password/check", json={"token": token}).status_code == 200

    done = client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert done.status_code == 200
    assert read_outbox(email_outbox, "password_changed")[0]["to"] == customer.email

    login(client, "/auth/login", customer.email, NEW_PASSWORD)  # the new password works
    old = client.post("/auth/login", json={"email": customer.email, "password": TEST_PASSWORD})
    assert old.status_code == 401  # the old one does not

    again = client.post("/auth/reset-password", json={"token": token, "password": "Other#Pass77"})
    assert again.status_code == 400 and "invalid or has expired" in again.text


def test_expired_link_is_refused(client, customer, email_outbox, db_session):
    _request(client, customer.email)
    token = _token(email_outbox)
    record = db_session.query(PasswordResetToken).filter_by(customer_id=customer.customer_id).one()
    record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.flush()
    response = client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert response.status_code == 400
    check = client.post("/auth/reset-password/check", json={"token": token})
    assert check.status_code == 400


def test_made_up_token_is_refused(client):
    response = client.post(
        "/auth/reset-password", json={"token": "x" * 43, "password": NEW_PASSWORD}
    )
    assert response.status_code == 400


def test_weak_password_is_refused_and_the_link_still_works(client, customer, email_outbox):
    _request(client, customer.email)
    token = _token(email_outbox)
    weak = client.post("/auth/reset-password", json={"token": token, "password": "Password@1"})
    assert weak.status_code == 400 and "too common" in weak.text
    strong = client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert strong.status_code == 200


def test_a_new_request_cancels_the_old_link(client, customer, email_outbox, db_session):
    _request(client, customer.email)
    first = _token(email_outbox)
    # Pretend the first email was sent over a minute ago, so a new one is allowed.
    record = db_session.query(PasswordResetToken).filter_by(customer_id=customer.customer_id).one()
    record.created_at = datetime.now(timezone.utc) - timedelta(minutes=2)
    db_session.flush()
    _request(client, customer.email)
    second = _token(email_outbox)
    assert first != second
    old = client.post("/auth/reset-password", json={"token": first, "password": NEW_PASSWORD})
    assert old.status_code == 400
    new = client.post("/auth/reset-password", json={"token": second, "password": NEW_PASSWORD})
    assert new.status_code == 200


def test_requests_within_a_minute_send_one_email(client, customer, email_outbox):
    _request(client, customer.email)
    _request(client, customer.email)
    assert len(read_outbox(email_outbox, "password_reset")) == 1


def test_non_gmail_address_is_a_validation_error(client):
    response = _request(client, "someone@yahoo.com")
    assert response.status_code == 422 and "address ending in" in response.text

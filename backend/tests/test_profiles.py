"""Customer profiles: created once, valid, private, persistent, and never real credentials."""

import re
from datetime import date
from decimal import Decimal

import pytest

from app.core.security import hash_password
from app.db.enums import IncomeBand
from app.db.models import BankAccount, Card, Customer, CustomerProfile
from app.services.profiles import ensure_profile
from app.services.profiles.backfill import main as backfill
from app.services.profiles.catalog import BY_CODE
from app.services.profiles.persona import CREDIT_FOR_BAND, DEBIT_FOR_BAND, Persona, rule_persona
from tests.conftest import TEST_PASSWORD, login, read_outbox


def _new_customer(db, email="profile.person@gmail.com", verified=True) -> Customer:
    customer = Customer(
        full_name="Profile Person",
        email=email,
        password_hash=hash_password(TEST_PASSWORD),
        email_verified=verified,
    )
    db.add(customer)
    db.flush()
    return customer


# ---------- Created once, at verification ----------


def test_verifying_the_email_creates_the_profile(client, db_session, email_outbox):
    client.post(
        "/auth/signup",
        json={
            "full_name": "Meera Iyer",
            "email": "meera.profile@gmail.com",
            "password": "Green#Valley58",
        },
    )
    code = re.search(r"\b(\d{6})\b", read_outbox(email_outbox, "verification")[-1]["text"])[1]
    response = client.post(
        "/auth/verify-email", json={"email": "meera.profile@gmail.com", "code": code}
    )
    assert response.status_code == 200
    customer = db_session.query(Customer).filter_by(email="meera.profile@gmail.com").one()
    assert db_session.get(CustomerProfile, customer.customer_id) is not None


def test_an_unverified_account_has_no_profile(client, db_session):
    client.post(
        "/auth/signup",
        json={"full_name": "Not Yet", "email": "not.yet.p@gmail.com", "password": "Green#Valley58"},
    )
    customer = db_session.query(Customer).filter_by(email="not.yet.p@gmail.com").one()
    assert db_session.get(CustomerProfile, customer.customer_id) is None


def test_the_profile_is_created_only_once(db_session):
    customer = _new_customer(db_session)
    first = ensure_profile(db_session, customer)
    second = ensure_profile(db_session, customer)
    assert first is second
    assert db_session.query(BankAccount).filter_by(customer_id=customer.customer_id).count() == 1
    cards = db_session.query(Card).filter_by(customer_id=customer.customer_id).count()
    assert 1 <= cards <= 3


# ---------- Valid demo data, never real credentials ----------


def test_generated_values_follow_the_rules(db_session):
    customer = _new_customer(db_session)
    profile = ensure_profile(db_session, customer)
    account = db_session.query(BankAccount).filter_by(customer_id=customer.customer_id).one()
    cards = db_session.query(Card).filter_by(customer_id=customer.customer_id).all()

    assert re.fullmatch(r"[6-9]\d{9}", profile.phone)
    assert re.fullmatch(r"VLTC-\d{6}", profile.customer_number)
    assert re.fullmatch(r"\d{6}", profile.pincode)
    assert 21 <= (date.today() - profile.date_of_birth).days // 365 <= 71
    assert re.fullmatch(r"VLTF0[A-Z0-9]{6}", account.ifsc)
    assert Decimal(0) <= account.available_balance <= account.balance
    assert re.fullmatch(r"\d{4}", account.number_last4)

    debit = [c for c in cards if BY_CODE[c.product_code]["kind"] == "debit"]
    assert len(debit) == 1 and debit[0].account_id == account.account_id
    assert debit[0].product_code in DEBIT_FOR_BAND[profile.income_band]
    for card in cards:
        assert re.fullmatch(r"\d{4}", card.last4)
        assert (card.expiry_year, card.expiry_month) > (date.today().year, date.today().month)
        assert card.cardholder_name == "PROFILE PERSON"  # from registration, not invented
        product = BY_CODE[card.product_code]
        if product["kind"] == "credit":
            assert card.product_code in CREDIT_FOR_BAND[profile.income_band]
            assert product["min_limit"] <= card.credit_limit <= product["max_limit"]
            assert 0 <= card.available_credit <= card.credit_limit
            assert 1 <= card.billing_cycle_day <= 28 and 1 <= card.payment_due_day <= 28


def test_no_full_card_number_cvv_or_pin_exists_anywhere():
    for column in [*Card.__table__.columns, *BankAccount.__table__.columns]:
        assert not re.search(r"cvv|pin$|card_number|full_number", column.name), column.name


@pytest.mark.parametrize("seed", range(40))
def test_every_rule_persona_is_valid(seed):
    persona = rule_persona(seed)
    assert Persona.model_validate(persona.model_dump()) == persona  # passes its own checks


def test_invalid_personas_are_refused():
    good = rule_persona(1).model_dump()
    bad_cases = [
        {"city": "Atlantis"},
        {"phone": "12345"},
        {"income_band": IncomeBand.LOW, "debit_card": "DEBIT_PLATINUM"},
        {"credit_cards": ["CREDIT_PREMIUM", "CREDIT_PREMIUM"]},
    ]
    for change in bad_cases:
        with pytest.raises(ValueError):
            Persona.model_validate({**good, **change})


# ---------- Persistence, privacy and editing ----------


def test_the_same_profile_after_signing_in_again(client, customer):
    first = client.get("/me/profile", headers=login(client, "/auth/login", customer.email)).json()
    again = client.get("/me/profile", headers=login(client, "/auth/login", customer.email)).json()
    assert first == again
    assert first["full_name"] == customer.full_name and first["email"] == customer.email
    assert first["simulated"] is True


def test_the_api_only_shows_masked_numbers(client, customer, db_session):
    data = client.get("/me/profile", headers=login(client, "/auth/login", customer.email)).json()
    account = db_session.query(BankAccount).filter_by(customer_id=customer.customer_id).one()
    assert data["accounts"][0]["masked_number"] == f"XXXX XXXX {account.number_last4}"
    assert all(c["masked_number"].startswith("•••• •••• ••••") for c in data["cards"])
    assert not any(key in str(data).lower() for key in ("cvv", "'pin'"))


def test_customers_only_ever_see_their_own_profile(client, customer, db_session):
    other = _new_customer(db_session, "other.profile@gmail.com")
    ensure_profile(db_session, other)
    mine = client.get("/me/profile", headers=login(client, "/auth/login", customer.email)).json()
    assert mine["email"] == customer.email
    theirs = db_session.get(CustomerProfile, other.customer_id)
    assert mine["customer_number"] != theirs.customer_number


def test_staff_cannot_open_customer_profiles(client, agent, admin):
    for person in (agent, admin):
        headers = login(client, "/auth/agent/login", person.email)
        assert client.get("/me/profile", headers=headers).status_code == 403


def test_customers_can_update_phone_and_address_and_it_persists(client, customer):
    headers = login(client, "/auth/login", customer.email)
    response = client.patch(
        "/me/profile",
        json={"phone": "+91 98765 43210", "address_line": "12, New Street", "pincode": "560034"},
        headers=headers,
    )
    assert response.status_code == 200
    again = client.get("/me/profile", headers=login(client, "/auth/login", customer.email)).json()
    assert again["phone"] == "9876543210" and again["address_line"] == "12, New Street"


def test_name_email_and_bad_values_cannot_be_changed(client, customer):
    headers = login(client, "/auth/login", customer.email)
    assert client.patch("/me/profile", json={"full_name": "X"}, headers=headers).status_code == 422
    assert (
        client.patch("/me/profile", json={"email": "x@gmail.com"}, headers=headers).status_code
        == 422
    )
    assert client.patch("/me/profile", json={"phone": "12345"}, headers=headers).status_code == 422
    assert client.patch("/me/profile", json={"pincode": "0123"}, headers=headers).status_code == 422


# ---------- Existing customers ----------


def test_backfill_creates_missing_profiles_and_is_safe_to_repeat(db_session, monkeypatch):
    from app.services.profiles import backfill as module

    customer = _new_customer(db_session, "old.customer@gmail.com")
    _new_customer(db_session, "never.verified@gmail.com", verified=False)
    db_session.flush()

    class SameSession:  # run the command inside the test's transaction
        def __enter__(self):
            return db_session

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(module, "SessionLocal", lambda: SameSession())
    backfill()
    assert db_session.get(CustomerProfile, customer.customer_id) is not None
    unverified = db_session.query(Customer).filter_by(email="never.verified@gmail.com").one()
    assert db_session.get(CustomerProfile, unverified.customer_id) is None
    before = db_session.query(CustomerProfile).count()
    backfill()
    assert db_session.query(CustomerProfile).count() == before

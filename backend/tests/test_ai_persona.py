"""The AI persona: used when valid, checked by the rules, and never trusted blindly."""

import json

import pytest

from app.ai import prompts
from app.ai.fake_provider import FakeProvider
from app.ai.provider import ProviderResponse
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.enums import ErrorCategory, ProfileSource, RunStatus, RunType
from app.db.models import AiRun, Card, Customer, CustomerProfile
from app.services.profiles import ensure_profile
from app.services.profiles.ai_persona import persona_options
from app.services.profiles.persona import CREDIT_FOR_BAND, Persona, rule_persona
from tests.conftest import TEST_PASSWORD


@pytest.fixture
def new_customer(db_session) -> Customer:
    customer = Customer(
        full_name="Kiran Bose",
        email="kiran.bose.ai@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        email_verified=True,
    )
    db_session.add(customer)
    db_session.flush()
    return customer


class ScriptedProvider:
    """Answers with whatever JSON a test gives it, and remembers what it was asked."""

    model_id = "test-model"

    def __init__(self, answer: str):
        self.answer = answer
        self.asked: list[dict] = []

    def suggest_persona(self, options):
        self.asked.append(options)
        return ProviderResponse(self.answer, 200, 60)


def _run(db, profile) -> AiRun:
    return db.get(AiRun, profile.ai_run_id)


def test_a_valid_ai_persona_is_used_and_recorded(db_session, new_customer):
    profile = ensure_profile(db_session, new_customer, provider=FakeProvider())
    assert profile.generated_by == ProfileSource.AI
    run = _run(db_session, profile)
    assert run.run_type == RunType.PROFILE and run.status == RunStatus.SUCCESS
    assert run.prompt_version == prompts.PROFILE_VERSION and run.tokens_in
    assert [e.span_name for e in run.trace_events] == ["persona_generation", "persona_validation"]


def test_the_ai_chooses_the_persona_but_the_rules_set_every_number(db_session, new_customer):
    persona = rule_persona(7).model_dump(mode="json")
    persona.update(city="Kochi", phone="9123456781")
    profile = ensure_profile(
        db_session, new_customer, provider=ScriptedProvider(json.dumps(persona))
    )
    assert profile.city == "Kochi" and profile.phone == "9123456781"  # from the AI
    assert profile.pincode.startswith("682")  # pincode, IFSC, balances: from the rules
    cards = db_session.query(Card).filter_by(customer_id=new_customer.customer_id).all()
    assert {c.product_code for c in cards} == {persona["debit_card"], *persona["credit_cards"]}


@pytest.mark.parametrize(
    "broken",
    [
        "not json at all",
        '{"city": "Atlantis"}',
        "BREAKS_RULES",  # a premium card for the low income band
        "BAD_PHONE",
        "BAD_STREET",
    ],
)
def test_an_invalid_ai_answer_falls_back_to_the_rules(db_session, new_customer, broken):
    good = rule_persona(3).model_dump(mode="json")
    answers = {
        "BREAKS_RULES": {
            **good,
            "income_band": "low",
            "occupation": "Student",
            "debit_card": "DEBIT_CLASSIC",
            "credit_cards": ["CREDIT_PREMIUM"],
        },
        "BAD_PHONE": {**good, "phone": "9999999999"},
        "BAD_STREET": {**good, "street": "<script>alert(1)</script>"},
    }
    answer = json.dumps(answers[broken]) if broken in answers else broken
    profile = ensure_profile(db_session, new_customer, provider=ScriptedProvider(answer))
    assert profile.generated_by == ProfileSource.RULES
    run = _run(db_session, profile)
    assert run.status == RunStatus.FAILED and run.error_type == ErrorCategory.INVALID_OUTPUT


@pytest.mark.parametrize("mode", ["timeout", "quota"])
def test_when_the_ai_is_unavailable_the_rules_still_create_the_profile(
    db_session, new_customer, mode
):
    profile = ensure_profile(db_session, new_customer, provider=FakeProvider(mode=mode))
    assert profile.generated_by == ProfileSource.RULES
    assert _run(db_session, profile).error_type == ErrorCategory(mode)


def test_no_personal_data_is_sent_to_the_ai(db_session, new_customer):
    provider = ScriptedProvider(rule_persona(1).model_dump_json())
    ensure_profile(db_session, new_customer, provider=provider)
    sent = json.dumps(prompts.persona_messages(provider.asked[0]))
    for secret in (new_customer.full_name, "Kiran", "Bose", new_customer.email, "kiran.bose"):
        assert secret not in sent


def test_the_ai_is_asked_only_once_per_customer(db_session, new_customer):
    provider = ScriptedProvider(rule_persona(2).model_dump_json())
    ensure_profile(db_session, new_customer, provider=provider)
    ensure_profile(db_session, new_customer, provider=provider)
    assert len(provider.asked) == 1
    assert (
        db_session.query(CustomerProfile).filter_by(customer_id=new_customer.customer_id).count()
        == 1
    )


def test_the_stand_in_ai_is_never_used_for_real_profiles(db_session, new_customer, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_provider", "fake")
    profile = ensure_profile(db_session, new_customer)
    assert profile.generated_by == ProfileSource.RULES and profile.ai_run_id is None


def test_the_options_only_offer_allowed_choices():
    options = persona_options(42)
    assert options["credit_cards_by_income_band"]["low"] == sorted(CREDIT_FOR_BAND["low"])
    assert options["inspiration"]["city"] in options["cities"]
    assert "name" not in json.dumps(options).lower()


def test_phone_patterns_are_refused():
    good = rule_persona(5).model_dump()
    for phone in ("9999999999", "9876543210", "6123456789"):
        with pytest.raises(ValueError):
            Persona.model_validate({**good, "phone": phone})

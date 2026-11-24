"""The Help Centre: every category loads, cites real policy pages, and is served by the API.
No database needed."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.help_center import load_categories

client = TestClient(app)
EXPECTED = ["cards", "payments", "accounts", "loans", "mortgages", "investments", "security"]


def test_all_categories_load_in_order_with_real_sources():
    categories = load_categories()  # raises if any FAQ cites an unknown policy page
    assert [c.id for c in categories] == EXPECTED
    for category in categories:
        assert len(category.services) >= 4 and len(category.faqs) >= 5, category.id
        for faq in category.faqs:
            assert faq.sources and all(s.title for s in faq.sources)


def test_cards_and_payments_cover_the_requested_topics():
    text = {
        c.id: " ".join(f.question + " " + f.answer for f in c.faqs).lower()
        for c in load_categories()
    }
    for topic in ["activate", "pin", "lost or stolen", "limit", "credit", "debit", "lock"]:
        assert topic in text["cards"], topic
    for topic in ["upi", "failed", "pending", "refund", "status", "limits"]:
        assert topic in text["payments"], topic
    for topic in ["savings", "current", "statement"]:
        assert topic in text["accounts"], topic
    for topic in ["eligible", "interest rate", "emi"]:
        assert topic in text["loans"], topic
    for topic in ["rates", "pay off", "struggling"]:
        assert topic in text["mortgages"], topic


def test_raise_a_ticket_products_are_valid_ticket_products():
    products = {c.id: c.product.value for c in load_categories()}
    assert products["cards"] == "cards" and products["payments"] == "payments"
    assert products["security"] == "other"


def test_api_lists_and_serves_categories():
    listed = client.get("/help/categories")
    assert listed.status_code == 200
    assert [c["id"] for c in listed.json()] == EXPECTED
    cards = client.get("/help/categories/cards").json()
    assert cards["title"] == "Cards" and cards["faqs"][0]["sources"][0]["title"]
    assert "KB-POL" not in cards["intro"]


def test_unknown_category_is_404():
    assert client.get("/help/categories/crypto").status_code == 404


def test_phishing_reports_go_to_the_monitored_support_inbox():
    from pathlib import Path

    from app.core.config import ROOT_DIR

    for folder in ("policy_kb", "help_center"):
        for path in Path(ROOT_DIR, "data", folder).glob("*.*"):
            assert "report.phishing@vaultify.example" not in path.read_text(encoding="utf-8")
    security = client.get("/help/categories/security").json()
    text = " ".join(f["answer"] for f in security["faqs"])
    assert "vaultify.support.agent@gmail.com" in text

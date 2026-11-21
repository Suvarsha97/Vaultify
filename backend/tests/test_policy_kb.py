"""Checks that the policy knowledge base is complete and consistent."""

from app.ai.policy_kb import build_chunks, load_policy_pages, pages_for_intent
from app.services.triage import INTENT_RULES


def test_pages_load_with_unique_ids():
    pages = load_policy_pages()
    ids = [page.id for page in pages]
    assert len(pages) >= 18
    assert len(ids) == len(set(ids))


def test_every_intent_has_at_least_one_policy_page():
    missing = [intent for intent in INTENT_RULES if not pages_for_intent(intent)]
    assert missing == [], f"No policy page covers: {missing}"


def test_every_page_has_at_least_three_policy_facts():
    for page in load_policy_pages():
        assert len(page.policy_facts) >= 3, page.id


def test_page_ids_used_in_seed_data_exist():
    from app.db.seed import INTENTS

    known = {page.id for page in load_policy_pages()}
    cited = {row[3] for row in INTENTS.values() if row[3]}
    assert cited <= known, f"Seed cites unknown pages: {cited - known}"


def test_chunks_are_built_for_every_section():
    chunks = build_chunks()
    atm = [chunk for chunk in chunks if chunk.page_id == "KB-POL-ATM-01"]
    assert {chunk.section for chunk in atm} == {
        "Summary",
        "Policy",
        "Customer steps",
        "Agent actions",
    }
    assert atm[0].chunk_id.startswith("KB-POL-ATM-01#")

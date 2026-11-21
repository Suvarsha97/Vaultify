"""Checks on the gold evaluation set. Blank labels are allowed while labelling is in progress."""

import pandas as pd
import pytest

from app.data.gold_set import (
    ALLOWED,
    COLUMNS,
    GOLD_PATH,
    HARD_CASES,
    build_gold_frame,
    fill_priorities,
    load_gold,
    validate,
)


def test_thirty_hard_cases_with_valid_labels():
    assert len(HARD_CASES) == 30
    for text, intent, sentiment, chat_kind, has_pii, _notes in HARD_CASES:
        assert text
        assert intent in ALLOWED["expected_intent"], intent
        assert sentiment in ALLOWED["expected_sentiment"], sentiment
        assert chat_kind in ALLOWED["expected_chat_kind"], chat_kind
        assert has_pii in ALLOWED["has_pii"]


def _fake_test_split(rows_per_domain=60):
    domains = ["banking", "mortgage_loans", "wealth_management"]
    return pd.DataFrame(
        [
            {"id": f"{d}-{i}", "domain": d, "question": f"{d} question {i}", "answer": "a"}
            for d in domains
            for i in range(rows_per_domain)
        ]
    )


def test_build_gives_130_rows_with_ids_and_hard_cases_last():
    frame = build_gold_frame(_fake_test_split())
    assert len(frame) == 130
    assert list(frame.columns) == COLUMNS
    assert frame["gold_id"].iloc[0] == "G001" and frame["gold_id"].iloc[-1] == "G130"
    assert (frame["source"] == "bitext_test").sum() == 100
    assert (frame["source"] == "hand_written").sum() == 30
    assert validate(frame) == []


def test_priority_comes_from_the_rules():
    frame = fill_priorities(build_gold_frame(_fake_test_split()))
    hard = frame[frame["source"] == "hand_written"].set_index("source_id")
    assert hard.loc["HARD-11", "expected_priority"] == "P1"  # ATM cash not dispensed
    assert hard.loc["HARD-07", "expected_priority"] == "P3"  # "hi" -> other -> P3
    assert (frame[frame["source"] == "bitext_test"]["expected_priority"] == "").all()


def test_invalid_label_is_reported():
    frame = build_gold_frame(_fake_test_split())
    frame.loc[0, "expected_sentiment"] = "furious"
    assert any("furious" in problem for problem in validate(frame))


@pytest.mark.skipif(not GOLD_PATH.exists(), reason="gold set not created yet")
def test_committed_gold_set_is_valid():
    frame = load_gold()
    assert len(frame) == 100 + len(HARD_CASES)
    assert validate(frame) == []
    assert (frame["expected_priority"] == "P1").sum() >= 15  # enough P1 rows for P1 recall

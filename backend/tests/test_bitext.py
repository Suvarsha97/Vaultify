"""Tests for the Bitext cleaning steps. No download needed: they use tiny made-up rows."""

import pandas as pd

from app.data.bitext import (
    detect_domain,
    fill_placeholders,
    flatten_row,
    normalize_question,
    prepare,
)

CHAT_ROW = {
    "prompt_id": "abc123",
    "messages": [
        {"role": "system", "content": "You are an assistant for a retail bank."},
        {"role": "user", "content": "how do i block my card??"},
        {"role": "assistant", "content": "Call us on {{Customer Support Phone Number}}."},
    ],
}


def test_flatten_chat_format():
    row = flatten_row(CHAT_ROW)
    assert row == {
        "id": "abc123",
        "domain": "banking",
        "question": "how do i block my card??",
        "answer": "Call us on {{Customer Support Phone Number}}.",
    }


def test_flatten_classic_format():
    row = flatten_row({"instruction": "close account", "response": "Sure.", "category": "ACCOUNT"})
    assert row["question"] == "close account"
    assert row["domain"] == "account"


def test_detect_domain():
    assert detect_domain("You help with mortgage loans") == "mortgage_loans"
    assert detect_domain("Wealth management assistant") == "wealth_management"
    assert detect_domain("A bank support assistant") == "banking"
    assert detect_domain("") == "unknown"


def test_placeholders_get_vaultify_values_or_plain_words():
    text = "Call {{Customer Support Phone Number}} about your {{Account Type}}."
    assert fill_placeholders(text) == "Call 1800-000-1000 about your account type."


def test_normalize_question_ignores_case_and_punctuation():
    assert normalize_question("How do I block my CARD??") == normalize_question(
        "how do i block my card"
    )


def _frame(questions, answer="Answer."):
    return pd.DataFrame(
        {
            "id": [str(i) for i in range(len(questions))],
            "domain": "banking",
            "question": questions,
            "answer": answer,
        }
    )


def test_prepare_removes_duplicates_and_test_leakage_and_samples():
    train = _frame(["block card", "Block card!", "lost card", "open account", "close account"])
    test = _frame(["block card?", "check balance", "  "])

    clean_train, clean_test, report = prepare(train, test, train_rows=3, seed=1)

    assert report.duplicates_removed == 1  # "Block card!" duplicates "block card"
    assert report.leaked_test_removed == 1  # "block card?" is already in train
    assert len(clean_train) == 3  # sampled down to train_rows
    assert list(clean_test["question"]) == ["check balance"]  # empty question dropped
    assert list(clean_train.columns) == ["id", "domain", "question", "answer"]

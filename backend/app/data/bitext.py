"""Clean the Bitext banking dataset into question/answer pairs for Vaultify.

Bitext supplies realistic customer wording and well-written how-to steps.
It does NOT supply Vaultify facts: those come only from the policy pages.

This module holds the pure cleaning steps, so they can be tested without downloading.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

TRAIN_ROWS = 15_000  # rows kept for the bitext_qa FAISS index (v5)
RANDOM_SEED = 42  # same sample on every laptop

# Bitext answers contain {{placeholders}}. Known ones get Vaultify demo values;
# any others are replaced by their own words, e.g. {{Account Type}} -> "account type".
PLACEHOLDER_VALUES = {
    "bank name": "Vaultify",
    "company name": "Vaultify",
    "customer support phone number": "1800-000-1000",
    "customer service phone number": "1800-000-1000",
    "customer support hours": "24x7",
    "customer service hours": "24x7",
    "customer support working hours": "24x7",  # new
    "customer support email address": "support@vaultify.example",  # new
    "customer support team": "the Vaultify support team",  # new
    "account settings": "Profile in the Vaultify app",  # new
    "customer support email": "support@vaultify.example",
    "website url": "vaultify.example",
    "company website url": "vaultify.example",
    "bank website": "vaultify.example",
    "mobile app": "the Vaultify app",
    "app name": "the Vaultify app",
    "live chat support": "chat with Penny",
    "fraud helpline": "1800-000-1234",
}

_PLACEHOLDER = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
_NOT_WORD = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")


@dataclass
class PrepReport:
    raw_train: int = 0
    raw_test: int = 0
    duplicates_removed: int = 0
    leaked_test_removed: int = 0
    final_train: int = 0
    final_test: int = 0
    domains: dict[str, int] = field(default_factory=dict)
    placeholders: Counter = field(default_factory=Counter)  # name -> times seen


# ---------------------------------------------------------------------------
# Row-level helpers
# ---------------------------------------------------------------------------
def detect_domain(system_text: str) -> str:
    """Bitext's system message says which business line the row belongs to."""
    text = (system_text or "").lower()
    if "mortgage" in text:
        return "mortgage_loans"
    if "wealth" in text or "invest" in text:
        return "wealth_management"
    if "bank" in text:
        return "banking"
    return "unknown"


def flatten_row(row: dict) -> dict:
    """Turn one raw Bitext row into {id, domain, question, answer}.

    Supports the chat format (a 'messages' list of system/user/assistant turns) and the
    classic format ('instruction' / 'response' columns).
    """
    if "messages" in row and row["messages"] is not None:
        turns = {message["role"]: message["content"] for message in row["messages"]}
        return {
            "id": str(row.get("prompt_id", "")),
            "domain": detect_domain(turns.get("system", "")),
            "question": turns.get("user", ""),
            "answer": turns.get("assistant", ""),
        }
    return {
        "id": str(row.get("id", row.get("prompt_id", ""))),
        "domain": str(row.get("category", "unknown")).lower(),
        "question": row.get("instruction", ""),
        "answer": row.get("response", ""),
    }


def normalize_question(text: str) -> str:
    """Lowercase, drop punctuation and extra spaces: used to spot duplicates."""
    text = _NOT_WORD.sub(" ", (text or "").lower())
    return _SPACES.sub(" ", text).strip()


def fill_placeholders(text: str, seen: Counter | None = None) -> str:
    """Replace {{placeholders}} with Vaultify values (or their own words)."""

    def replace(match: re.Match) -> str:
        name = match.group(1).strip()
        key = name.lower()
        if seen is not None:
            seen[key] += 1
        return PLACEHOLDER_VALUES.get(key, key)

    return _PLACEHOLDER.sub(replace, text or "")


# ---------------------------------------------------------------------------
# Whole-dataset preparation
# ---------------------------------------------------------------------------
def _clean(frame: pd.DataFrame, report: PrepReport) -> pd.DataFrame:
    frame = frame.copy()
    frame["question"] = frame["question"].astype(str).str.strip()
    frame["answer"] = frame["answer"].astype(str).str.strip()
    frame = frame[(frame["question"] != "") & (frame["answer"] != "")]
    frame["answer"] = [fill_placeholders(a, report.placeholders) for a in frame["answer"]]
    frame["question"] = [fill_placeholders(q) for q in frame["question"]]
    frame["question_key"] = frame["question"].map(normalize_question)

    before = len(frame)
    frame = frame.drop_duplicates(subset="question_key", keep="first")
    report.duplicates_removed += before - len(frame)
    return frame


def prepare(
    raw_train: pd.DataFrame,
    raw_test: pd.DataFrame,
    train_rows: int = TRAIN_ROWS,
    seed: int = RANDOM_SEED,
) -> tuple[pd.DataFrame, pd.DataFrame, PrepReport]:
    """Clean both splits, sample the training rows, and remove test/train overlap."""
    report = PrepReport(raw_train=len(raw_train), raw_test=len(raw_test))

    train = _clean(raw_train, report)
    test = _clean(raw_test, report)

    # A test question that also appears in training would make evaluation too easy.
    leaked = test["question_key"].isin(set(train["question_key"]))
    report.leaked_test_removed = int(leaked.sum())
    test = test[~leaked]

    if len(train) > train_rows:
        train = train.sample(n=train_rows, random_state=seed)

    columns = ["id", "domain", "question", "answer"]
    train = train[columns].reset_index(drop=True)
    test = test[columns].reset_index(drop=True)

    report.final_train = len(train)
    report.final_test = len(test)
    report.domains = {str(k): int(v) for k, v in train["domain"].value_counts().items()}
    return train, test, report

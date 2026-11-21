"""Grounding check: every fact in a draft must come from the retrieved policy passages.

Two rules that work the same for the fake provider and for gpt-4o:
  1. The draft cites at least one policy page, and only pages that were retrieved.
  2. Every number in the draft (days, amounts, phone numbers) appears in those passages.
"""

import re
from dataclasses import dataclass, field

from app.ai.policy_kb import PAGE_ID_PATTERN

_NUMBER = re.compile(r"\d[\d,.]*\d|\d")


@dataclass(frozen=True)
class GroundingResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def check_grounding(draft: str, passages: dict[str, str]) -> GroundingResult:
    """passages maps policy page ID -> the passage text given to the model."""
    reasons = []
    cited = set(PAGE_ID_PATTERN.findall(draft))
    if not cited:
        reasons.append("Draft does not cite any policy page")
    unknown = cited - set(passages)
    if unknown:
        reasons.append(f"Draft cites pages that were not retrieved: {sorted(unknown)}")

    draft_without_ids = PAGE_ID_PATTERN.sub(" ", draft)
    source_numbers = _numbers(" ".join(passages.values()))
    unsupported = sorted(_numbers(draft_without_ids) - source_numbers)
    if unsupported:
        reasons.append(f"Numbers not found in the policy passages: {unsupported}")

    return GroundingResult(passed=not reasons, reasons=reasons)

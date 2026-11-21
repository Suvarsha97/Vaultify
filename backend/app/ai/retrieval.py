"""Find the policy passages relevant to a ticket.

Now: KeywordRetriever, a stand-in that needs no AI service.
Later: a FAISS retriever over Azure embeddings with the same search_policy() method.

The stand-in's scores are simulated: a page written for the ticket's intent gets a
boost, so known topics land in the high/medium bands and unknown topics stay low.
FAISS scores replace them, and the thresholds are re-calibrated on the gold set.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from app.ai.policy_kb import PolicyChunk, build_chunks, load_policy_pages

_WORD = re.compile(r"[a-z0-9]+")
_STOP = set(
    "a an and are as at be but by can do for from has have how i if in is it its me my "
    "no not of on or our please so that the this to was we what when where which will "
    "with you your".split()
)


@dataclass(frozen=True)
class RetrievedPassage:
    kb_index: str  # policy_kb or bitext_qa
    doc_id: str  # e.g. KB-POL-ATM-01
    title: str
    section: str
    text: str
    score: float  # 0 to 1


def _tokens(text: str) -> Counter:
    return Counter(t for t in _WORD.findall(text.lower()) if t not in _STOP)


def _cosine(a: Counter, b: Counter) -> float:
    shared = set(a) & set(b)
    if not shared:
        return 0.0
    dot = sum(a[t] * b[t] for t in shared)
    norm = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return dot / norm


class KeywordRetriever:
    """Stand-in policy search: word overlap, boosted for pages that cover the intent."""

    INTENT_BOOST_BASE = 0.70  # simulated: matched pages start here ...
    INTENT_BOOST_SCALE = 0.60  # ... and rise with word overlap, capped below 1

    def __init__(self) -> None:
        self.chunks: list[PolicyChunk] = build_chunks()
        self.vectors = [_tokens(chunk.text) for chunk in self.chunks]
        self.pages_by_intent: dict[str, set[str]] = {}
        for page in load_policy_pages():
            for intent in page.intents:
                self.pages_by_intent.setdefault(intent, set()).add(page.id)

    def search_policy(self, query: str, intent: str | None, k: int = 3) -> list[RetrievedPassage]:
        query_vector = _tokens(query)
        intent_pages = self.pages_by_intent.get(intent or "", set())
        scored = []
        for chunk, vector in zip(self.chunks, self.vectors, strict=True):
            if chunk.section not in ("Policy", "Summary"):
                continue  # facts live in Policy; Summary helps matching
            overlap = _cosine(query_vector, vector)
            if chunk.page_id in intent_pages:
                score = min(0.97, self.INTENT_BOOST_BASE + self.INTENT_BOOST_SCALE * overlap)
            else:
                score = overlap
            scored.append((score, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        results, seen_pages = [], set()
        for score, chunk in scored:
            if chunk.page_id in seen_pages:
                continue  # one passage per page
            seen_pages.add(chunk.page_id)
            policy_text = self._policy_section(chunk.page_id)
            results.append(
                RetrievedPassage(
                    "policy_kb", chunk.page_id, chunk.title, "Policy", policy_text, round(score, 3)
                )
            )
            if len(results) == k:
                break
        return results

    def search_examples(self, query: str, k: int = 2) -> list[RetrievedPassage]:
        """Bitext examples need embeddings; the stand-in returns none."""
        return []

    def _policy_section(self, page_id: str) -> str:
        for chunk in self.chunks:
            if chunk.page_id == page_id and chunk.section == "Policy":
                return chunk.text
        return ""


@lru_cache
def get_retriever() -> KeywordRetriever:
    return KeywordRetriever()

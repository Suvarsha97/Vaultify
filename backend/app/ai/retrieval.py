"""Find the policy passages relevant to a ticket or a chat question.

Two retrievers with the same search_policy() method:
  - EmbeddingRetriever: Azure embeddings over the policy index (meaning-based search).
  - KeywordRetriever:   word overlap, needs no AI service (tests, AI_PROVIDER=fake, and the
                        automatic fallback if the embedding call fails).

Scores are always 0 to 1, so the confidence thresholds work with either retriever. For
embeddings, the raw similarity is mapped onto that scale with the floor and ceiling in
settings (calibrated on the gold set in Phase Z4), and kept in `similarity` for reports.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from app.ai.embeddings import AzureEmbedder, EmbeddingError
from app.ai.policy_kb import PolicyChunk, build_chunks, load_policy_pages
from app.ai.vector_index import PolicyIndex, fingerprint, indexed_chunks
from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("vaultify.ai")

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
    score: float  # 0 to 1 (used by the confidence rules)
    similarity: float | None = None  # raw embedding similarity, for calibration


def _tokens(text: str) -> Counter:
    return Counter(t for t in _WORD.findall(text.lower()) if t not in _STOP)


def _cosine(a: Counter, b: Counter) -> float:
    shared = set(a) & set(b)
    if not shared:
        return 0.0
    dot = sum(a[t] * b[t] for t in shared)
    norm = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return dot / norm


def _pages_by_intent() -> dict[str, set[str]]:
    pages: dict[str, set[str]] = {}
    for page in load_policy_pages():
        for intent in page.intents:
            pages.setdefault(intent, set()).add(page.id)
    return pages


def _policy_sections(chunks: list[PolicyChunk]) -> dict[str, PolicyChunk]:
    return {chunk.page_id: chunk for chunk in chunks if chunk.section == "Policy"}


class KeywordRetriever:
    """Stand-in policy search: word overlap, boosted for pages that cover the intent."""

    name = "keyword"
    INTENT_BOOST_BASE = 0.70  # simulated: matched pages start here ...
    INTENT_BOOST_SCALE = 0.60  # ... and rise with word overlap, capped below 1

    def __init__(self) -> None:
        self.chunks: list[PolicyChunk] = build_chunks()
        self.vectors = [_tokens(chunk.text) for chunk in self.chunks]
        self.pages_by_intent = _pages_by_intent()
        self.policy = _policy_sections(self.chunks)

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
        return _best_per_page(scored, self.policy, k)

    def search_examples(self, query: str, k: int = 2) -> list[RetrievedPassage]:
        """Bitext examples are not used for drafting facts; none are returned."""
        return []


class EmbeddingRetriever:
    """Meaning-based policy search with Azure embeddings and the prebuilt policy index."""

    name = "embedding"

    def __init__(self, index: PolicyIndex, embedder: AzureEmbedder | None = None) -> None:
        self.index = index
        self.embedder = embedder or AzureEmbedder()
        chunks = {chunk.chunk_id: chunk for chunk in indexed_chunks()}
        self.chunks = [chunks[chunk_id] for chunk_id in index.chunk_ids]
        self.pages_by_intent = _pages_by_intent()
        self.policy = _policy_sections(build_chunks())
        self._fallback: KeywordRetriever | None = None

    def _score(self, similarity: float, on_intent_page: bool) -> float:
        settings = get_settings()
        span = max(settings.embedding_score_ceiling - settings.embedding_score_floor, 1e-6)
        score = min(1.0, max(0.0, (similarity - settings.embedding_score_floor) / span))
        if on_intent_page:
            score += settings.embedding_intent_bonus
        return min(0.99, score)

    def search_policy(self, query: str, intent: str | None, k: int = 3) -> list[RetrievedPassage]:
        try:
            query_vector = self.embedder.embed([query])[0]
        except EmbeddingError as error:
            # Never block a ticket on search: fall back to keywords for this query.
            logger.warning(
                "embedding search failed, using keywords",
                extra={"event": "retrieval", "status": str(error)},
            )
            self._fallback = self._fallback or KeywordRetriever()
            return self._fallback.search_policy(query, intent, k)

        similarities = self.index.similarities(query_vector)
        intent_pages = self.pages_by_intent.get(intent or "", set())
        scored = [
            (self._score(float(sim), chunk.page_id in intent_pages), chunk, float(sim))
            for chunk, sim in zip(self.chunks, similarities, strict=True)
        ]
        return _best_per_page(scored, self.policy, k)

    def search_examples(self, query: str, k: int = 2) -> list[RetrievedPassage]:
        return []


def _best_per_page(scored, policy: dict[str, PolicyChunk], k: int) -> list[RetrievedPassage]:
    """Keep each page's best chunk, return the top k pages with their Policy section."""
    scored = sorted(scored, key=lambda item: item[0], reverse=True)
    results, seen = [], set()
    for item in scored:
        score, chunk = item[0], item[1]
        similarity = item[2] if len(item) > 2 else None
        if chunk.page_id in seen:
            continue  # one passage per page
        seen.add(chunk.page_id)
        policy_chunk = policy.get(chunk.page_id)
        results.append(
            RetrievedPassage(
                "policy_kb",
                chunk.page_id,
                chunk.title,
                "Policy",
                policy_chunk.text if policy_chunk else "",
                round(score, 3),
                round(similarity, 3) if similarity is not None else None,
            )
        )
        if len(results) == k:
            break
    return results


@lru_cache
def get_retriever() -> KeywordRetriever | EmbeddingRetriever:
    """Embeddings when Azure is in use and a current index exists; keywords otherwise."""
    settings = get_settings()
    wanted = settings.retriever
    if wanted == "keyword" or (wanted == "auto" and settings.ai_provider != "azure"):
        return KeywordRetriever()

    index = PolicyIndex.load()
    current = fingerprint(indexed_chunks())
    problem = None
    if index is None:
        problem = "no index (run python -m app.ai.build_index)"
    elif index.kb_fingerprint != current:
        problem = "policy pages changed since the index was built (rebuild it)"
    elif index.model_id != settings.azure_openai_embedding_deployment:
        problem = "index was built with a different embedding model (rebuild it)"
    if problem:
        logger.warning(
            "policy index not used, keyword search instead",
            extra={"event": "retrieval", "status": problem},
        )
        return KeywordRetriever()
    return EmbeddingRetriever(index)

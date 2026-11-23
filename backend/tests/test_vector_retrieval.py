"""Embedding search, tested with a small stand-in embedder: no network, no cost."""

import hashlib
import re

import numpy as np
import pytest

from app.ai import retrieval, vector_index
from app.ai.embeddings import EmbeddingError, normalise
from app.ai.retrieval import EmbeddingRetriever, KeywordRetriever, get_retriever
from app.ai.vector_index import PolicyIndex, fingerprint, indexed_chunks
from app.core.config import get_settings


class StandInEmbedder:
    """Bag-of-words vectors: similar wording gives similar vectors (enough for tests)."""

    model_id = "test-embedder"

    def __init__(self, fail: bool = False):
        self.fail = fail

    def embed(self, texts):
        if self.fail:
            raise EmbeddingError("APIConnectionError")
        rows = np.zeros((len(texts), 512), dtype=np.float32)
        for row, text in zip(rows, texts, strict=True):
            for word in re.findall(r"[a-z]+", text.lower()):
                row[int(hashlib.md5(word.encode()).hexdigest(), 16) % 512] += 1
        return normalise(rows)


@pytest.fixture
def built_index(tmp_path):
    chunks = indexed_chunks()
    embedder = StandInEmbedder()
    index = PolicyIndex(
        [c.chunk_id for c in chunks],
        embedder.embed([c.text for c in chunks]),
        embedder.model_id,
        fingerprint(chunks),
    )
    index.save(tmp_path)
    return tmp_path, embedder


def test_index_round_trip(built_index):
    folder, _ = built_index
    loaded = PolicyIndex.load(folder)
    assert loaded.model_id == "test-embedder"
    assert loaded.vectors.shape[0] == len(loaded.chunk_ids) > 0


def test_search_finds_the_right_page_with_scores_between_0_and_1(built_index):
    folder, embedder = built_index
    retriever = EmbeddingRetriever(PolicyIndex.load(folder), embedder)
    results = retriever.search_policy("ATM cash not dispensed but account debited", None, k=3)
    assert results[0].doc_id == "KB-POL-ATM-01"
    assert all(0 <= r.score <= 1 and r.similarity is not None for r in results)
    assert len({r.doc_id for r in results}) == 3  # one passage per page
    assert results[0].text.startswith("ATM Cash Not Dispensed - Policy")


def test_intent_bonus_lifts_pages_written_for_the_intent(built_index):
    folder, embedder = built_index
    retriever = EmbeddingRetriever(PolicyIndex.load(folder), embedder)
    without = retriever.search_policy("money problem", None, k=18)
    with_intent = retriever.search_policy("money problem", "loan_payment_difficulty", k=18)
    score = {r.doc_id: r.score for r in without}
    boosted = {r.doc_id: r.score for r in with_intent}
    assert boosted["KB-POL-LOAN-02"] > score["KB-POL-LOAN-02"]


def test_failed_embedding_call_falls_back_to_keywords(built_index):
    folder, _ = built_index
    retriever = EmbeddingRetriever(PolicyIndex.load(folder), StandInEmbedder(fail=True))
    results = retriever.search_policy("no cash from the ATM", "atm_cash_not_dispensed")
    assert results[0].doc_id == "KB-POL-ATM-01"
    assert results[0].similarity is None  # keyword result


@pytest.mark.parametrize(
    ("provider", "index_state", "expected"),
    [
        ("fake", "current", KeywordRetriever),  # stand-in AI: always keywords
        ("azure", "missing", KeywordRetriever),  # no index yet
        ("azure", "stale", KeywordRetriever),  # policy pages changed
        ("azure", "current", EmbeddingRetriever),
    ],
)
def test_retriever_choice(monkeypatch, built_index, tmp_path, provider, index_state, expected):
    folder, embedder = built_index
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_provider", provider)
    monkeypatch.setattr(settings, "retriever", "auto")
    monkeypatch.setattr(settings, "azure_openai_embedding_deployment", "test-embedder")
    monkeypatch.setattr(retrieval, "AzureEmbedder", lambda: embedder)
    if index_state == "missing":
        folder = tmp_path / "empty"
    elif index_state == "stale":
        index = PolicyIndex.load(folder)
        index.kb_fingerprint = "old"
        index.save(folder)
    monkeypatch.setattr(vector_index, "INDEX_DIR", folder)
    get_retriever.cache_clear()
    try:
        assert isinstance(get_retriever(), expected)
    finally:
        get_retriever.cache_clear()


def test_embedder_batches_and_retries_temporary_errors(monkeypatch):
    from types import SimpleNamespace

    import httpx
    import openai

    from app.ai import embeddings

    monkeypatch.setattr(embeddings.time, "sleep", lambda seconds: None)
    request = httpx.Request("POST", "https://example.openai.azure.com/")
    calls = []

    def create(model, input):
        calls.append(len(input))
        if len(calls) == 1:  # the first call fails with a temporary "not found"
            raise openai.NotFoundError(
                "Resource not found", response=httpx.Response(404, request=request), body=None
            )
        return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, 0.0]) for _ in input])

    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    vectors = embeddings.AzureEmbedder(client).embed(["t"] * 10, retries=2, batch_size=4)
    assert vectors.shape == (10, 2)
    assert calls == [4, 4, 4, 2]  # retried the first batch, then 4 + 4 + 2

    calls.clear()  # the next call fails again, and this time there are no retries
    with pytest.raises(EmbeddingError) as raised:
        embeddings.AzureEmbedder(client).embed(["t"], retries=0)
    assert "NotFoundError" in str(raised.value)

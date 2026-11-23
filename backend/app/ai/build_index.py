"""Build the policy search index from data/policy_kb with Azure embeddings.

Run from the backend folder (needs the Azure settings in .env):
    python -m app.ai.build_index

Run it again whenever a policy page changes. Afterwards it prints how well some sample
questions find their policy page, with the raw similarity numbers used for calibration.
"""

import sys
import time

from app.ai.embeddings import AzureEmbedder, EmbeddingError
from app.ai.retrieval import EmbeddingRetriever
from app.ai.vector_index import INDEX_DIR, PolicyIndex, fingerprint, indexed_chunks

# (question, the page(s) that should come first). The last one is deliberately unrelated.
SAMPLES = [
    ("The ATM made a noise but gave no notes and my account was debited", ("KB-POL-ATM-01",)),
    ("My purse was snatched with both my cards inside", ("KB-POL-CARD-01", "KB-POL-CARD-02")),
    ("Someone spent money on my card in Dubai, I never shopped there", ("KB-POL-FRAUD-01",)),
    ("I typed one digit wrong and the money went to someone else", ("KB-POL-TRF-01",)),
    ("How do I download my account statement?", ("KB-POL-ACC-01",)),
    ("I lost my job and cannot pay this month's EMI", ("KB-POL-LOAN-02",)),
    ("What is the customer care phone number?", ("KB-POL-CONTACT-01",)),
    ("What's the weather in Delhi today?", None),
]


def main() -> int:
    chunks = indexed_chunks()
    embedder = AzureEmbedder()
    print(f"Embedding {len(chunks)} policy chunks with '{embedder.model_id}' ...")
    started = time.perf_counter()
    try:
        vectors = embedder.embed([chunk.text for chunk in chunks], retries=5, pause=1.0)
    except EmbeddingError as error:
        print(f"Failed after several tries.\n  {error}")
        print("Run python -m app.ai.check_azure, and check the deployment in Azure AI Foundry.")
        return 1
    index = PolicyIndex(
        [chunk.chunk_id for chunk in chunks], vectors, embedder.model_id, fingerprint(chunks)
    )
    index.save()
    took = (time.perf_counter() - started) * 1000
    print(f"Saved {INDEX_DIR / 'policy_kb.npz'} ({vectors.shape[1]} dimensions, {took:.0f} ms)")

    print("\nSample questions (raw similarity -> match score used by the app)")
    retriever = EmbeddingRetriever(index, embedder)
    hits = 0
    for question, expected in SAMPLES:
        top = retriever.search_policy(question, intent=None, k=1)[0]
        ok = expected is None or top.doc_id in expected
        hits += ok and expected is not None
        mark = "  " if expected is None else ("OK" if ok else "--")
        print(f"  [{mark}] {top.similarity:.3f} -> {top.score:.2f}  {top.doc_id:18} {question}")
    print(f"\nFound the right page for {hits} of {len(SAMPLES) - 1} questions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

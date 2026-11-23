"""The policy search index: one embedding per policy chunk, saved in data/indexes/.

Built once with:  python -m app.ai.build_index
The file records which embedding model and which policy text it was built from, so a
stale index (policy pages edited, or a different model) is detected and not used.

Search is exact cosine similarity over every chunk. With a few dozen chunks this is
instant; FAISS's flat index does the same calculation, so it is used when installed and
plain NumPy otherwise. The results are identical either way.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.ai.policy_kb import PolicyChunk, build_chunks
from app.core.config import ROOT_DIR

INDEX_DIR = ROOT_DIR / "data" / "indexes"
INDEX_FILE = INDEX_DIR / "policy_kb.npz"
META_FILE = INDEX_DIR / "policy_kb.json"
SEARCHED_SECTIONS = ("Summary", "Policy")  # facts live in Policy; Summary helps matching


def indexed_chunks() -> list[PolicyChunk]:
    return [chunk for chunk in build_chunks() if chunk.section in SEARCHED_SECTIONS]


def fingerprint(chunks: list[PolicyChunk]) -> str:
    """Changes whenever any policy text changes, so the index is rebuilt."""
    digest = hashlib.sha256()
    for chunk in chunks:
        digest.update(f"{chunk.chunk_id}\n{chunk.text}\n".encode())
    return digest.hexdigest()[:16]


@dataclass
class PolicyIndex:
    chunk_ids: list[str]
    vectors: np.ndarray  # one normalised row per chunk
    model_id: str
    kb_fingerprint: str

    def save(self, folder: Path | None = None) -> None:
        folder = folder or INDEX_DIR
        folder.mkdir(parents=True, exist_ok=True)
        np.savez(folder / INDEX_FILE.name, vectors=self.vectors)
        meta = {
            "chunk_ids": self.chunk_ids,
            "model_id": self.model_id,
            "kb_fingerprint": self.kb_fingerprint,
            "dimensions": int(self.vectors.shape[1]),
        }
        (folder / META_FILE.name).write_text(json.dumps(meta, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path | None = None) -> "PolicyIndex | None":
        folder = folder or INDEX_DIR
        meta_path, index_path = folder / META_FILE.name, folder / INDEX_FILE.name
        if not meta_path.exists() or not index_path.exists():
            return None
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        vectors = np.load(index_path)["vectors"]
        return cls(meta["chunk_ids"], vectors, meta["model_id"], meta["kb_fingerprint"])

    def similarities(self, query_vector: np.ndarray) -> np.ndarray:
        """Cosine similarity of the query to every chunk (vectors are normalised)."""
        try:
            import faiss  # optional: same exact result as the NumPy line below

            index = faiss.IndexFlatIP(self.vectors.shape[1])
            index.add(self.vectors)
            scores, order = index.search(query_vector.reshape(1, -1), len(self.chunk_ids))
            result = np.empty(len(self.chunk_ids), dtype=np.float32)
            result[order[0]] = scores[0]
            return result
        except ImportError:
            return self.vectors @ query_vector

"""Turning text into vectors with Azure OpenAI embeddings (text-embedding-3-small).

Texts with similar meaning get vectors pointing in similar directions, so "the ATM gave
no notes" lands close to the ATM policy even though it shares almost no words with it.

Azure's Global Standard deployments sometimes answer "deployment does not exist" for a
moment, depending on which Azure server takes the request. So a failed call is tried
again on a FRESH connection, which reaches a different server.
"""

import time

import numpy as np
import openai
from openai import AzureOpenAI

from app.core.config import get_settings

# Errors worth trying again: Azure sometimes answers "not found" or "busy" for a moment.
_TEMPORARY = (
    openai.NotFoundError,
    openai.RateLimitError,
    openai.APIConnectionError,
    openai.InternalServerError,
)


class EmbeddingError(Exception):
    """The embedding call failed (the caller falls back to keyword search)."""


def _describe(error: openai.OpenAIError) -> str:
    """The error type plus Azure's own explanation (it never contains the API key)."""
    message = getattr(error, "message", "") or str(error)
    return f"{type(error).__name__}: {message[:300]}"


def _new_client() -> AzureOpenAI:
    settings = get_settings()
    return AzureOpenAI(
        azure_endpoint=settings.azure_openai_endpoint,
        api_key=settings.azure_openai_api_key,
        api_version=settings.azure_openai_api_version,
        timeout=15,
        max_retries=0,  # retries are handled below, each on a fresh connection
    )


class AzureEmbedder:
    def __init__(self, client: AzureOpenAI | None = None):
        self.model_id = get_settings().azure_openai_embedding_deployment
        self._own_client = client is None  # a client passed in (tests) is never replaced
        self._client = client or _new_client()

    def embed(
        self, texts: list[str], retries: int = 2, batch_size: int = 8, pause: float = 0.3
    ) -> np.ndarray:
        """One row per text, each scaled to length 1 (so a dot product = cosine similarity).

        retries: how many more times to try a batch after a temporary error, each time on a
        fresh connection. Searches use the default (a short delay at most); building the
        index uses more, with longer pauses.
        """
        rows = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            for attempt in range(retries + 1):
                try:
                    response = self._client.embeddings.create(model=self.model_id, input=batch)
                    break
                except _TEMPORARY as error:
                    if attempt == retries:
                        raise EmbeddingError(_describe(error)) from error
                    if self._own_client:
                        self._client.close()
                        self._client = _new_client()  # a new connection, a new Azure server
                    time.sleep(pause * (attempt + 1))
                except openai.OpenAIError as error:
                    raise EmbeddingError(_describe(error)) from error
            rows.extend(item.embedding for item in response.data)
        return normalise(np.array(rows, dtype=np.float32))


def normalise(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.clip(norms, 1e-12, None)

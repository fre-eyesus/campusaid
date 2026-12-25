"""Embedding providers (ARCHITECTURE.md D7)."""

import hashlib
import math
import re
from typing import Protocol

import openai

from app.core.config import Settings


class EmbeddingError(Exception):
    """Embedding failed. `retryable` is False when trying again can't help (e.g. a bad key)."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class EmbeddingProvider(Protocol):
    # Stored with every chunk: vectors are only comparable within one model.
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAIEmbeddingProvider:
    """Any OpenAI-compatible embeddings API."""

    def __init__(self, client: openai.OpenAI, model: str, dim: int, batch_size: int) -> None:
        self.client = client
        self.model = model
        self.dim = dim
        self.batch_size = batch_size

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            vectors.extend(self._embed_batch(texts[start : start + self.batch_size]))
        return vectors

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        try:
            response = self.client.embeddings.create(
                model=self.model, input=texts, encoding_format="float"
            )
        except (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError) as e:
            raise EmbeddingError(
                f"The embedding service is unavailable ({type(e).__name__}).", retryable=True
            ) from e
        except openai.OpenAIError as e:
            raise EmbeddingError(
                f"The embedding service rejected the request ({type(e).__name__}).",
                retryable=False,
            ) from e
        vectors = [item.embedding for item in sorted(response.data, key=lambda d: d.index)]
        if len(vectors) != len(texts) or any(len(v) != self.dim for v in vectors):
            raise EmbeddingError(
                f"The embedding service returned unexpected vectors (expected {self.dim} "
                "dimensions). Check EMBEDDING_MODEL.",
                retryable=False,
            )
        return vectors


class FakeEmbeddingProvider:
    """Deterministic and offline, for tests and demos: hashed word counts, so texts sharing
    words are similar. It has no understanding of meaning."""

    model = "fake-hashed-words"

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for word in re.findall(r"[a-z0-9]+", text.lower()) or ["empty"]:
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector]


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.effective_embedding_provider == "fake":
        return FakeEmbeddingProvider(settings.embedding_dim)
    api_key = settings.embedding_api_key or settings.openai_api_key
    if not api_key:
        raise EmbeddingError(
            "No embedding API key is configured. Set OPENAI_API_KEY or EMBEDDING_API_KEY.",
            retryable=False,
        )
    client = openai.OpenAI(
        api_key=api_key,
        base_url=settings.embedding_base_url or settings.llm_base_url,
        timeout=settings.embedding_timeout_seconds,
        max_retries=2,
    )
    return OpenAIEmbeddingProvider(
        client, settings.embedding_model, settings.embedding_dim, settings.embedding_batch_size
    )

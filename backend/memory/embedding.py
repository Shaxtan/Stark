"""Embedding client (MVP §6).

Calls an OpenAI-compatible ``/embeddings`` endpoint over HTTP, so it works
against OpenAI, Azure OpenAI, or a local server (Ollama, LM Studio, HuggingFace
text-embeddings-inference). The model id and dimension are configuration
(Settings.embedding_model / embedding_dim) and MUST match the pgvector column.

``SemanticMemory`` depends on the ``EmbeddingClient`` protocol, so an alternate
implementation can be injected (e.g. in tests) without changing call sites.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

import httpx

from shared.config import get_settings


@runtime_checkable
class EmbeddingClient(Protocol):
    """Minimal embedding interface used by the memory layer."""

    @property
    def dimension(self) -> int:
        """The embedding vector dimension (must equal the pgvector column dim)."""
        ...

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text, in input order."""
        ...

    async def embed_one(self, text: str) -> list[float]:
        """Return the embedding vector for a single text."""
        ...


class EmbeddingError(RuntimeError):
    """Raised when the embedding endpoint fails or returns malformed data."""


class OpenAICompatibleEmbeddingClient:
    """Embedding client for any OpenAI-compatible ``/embeddings`` endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        dimension: int,
        timeout: float = 30.0,
        send_dimensions: bool = False,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._dimension = dimension
        self._timeout = timeout
        # Send the OpenAI-compatible ``dimensions`` request param. Required for
        # providers whose native vector width differs from the pgvector column —
        # e.g. Gemini ``gemini-embedding-001`` (native 3072) truncated to the
        # configured dim. Off by default so endpoints that reject the param are
        # unaffected. OpenAI ``text-embedding-3-*`` also honor it.
        self._send_dimensions = send_dimensions

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not isinstance(t, str) or t == "" for t in texts):
            raise ValueError("embed() requires a list of non-empty strings")

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload: dict = {"model": self._model, "input": texts}
        if self._send_dimensions:
            payload["dimensions"] = self._dimension

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/embeddings", json=payload, headers=headers
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise EmbeddingError(f"Embedding request failed: {exc}") from exc

        items = data.get("data")
        if not isinstance(items, list) or len(items) != len(texts):
            raise EmbeddingError("Embedding response missing or misaligned 'data' array")

        # Preserve input order regardless of how the server returns indices.
        ordered = sorted(items, key=lambda item: item.get("index", 0))
        vectors = [item["embedding"] for item in ordered]

        for vector in vectors:
            if len(vector) != self._dimension:
                raise EmbeddingError(
                    f"Embedding dimension mismatch: got {len(vector)}, "
                    f"expected {self._dimension}. Set EMBEDDING_DIM to match the model."
                )
        return vectors

    async def embed_one(self, text: str) -> list[float]:
        vectors = await self.embed([text])
        return vectors[0]


def get_embedding_client() -> EmbeddingClient:
    """Construct the configured embedding client from settings."""
    settings = get_settings()
    return OpenAICompatibleEmbeddingClient(
        base_url=settings.embedding_base_url,
        api_key=settings.embedding_api_key,
        model=settings.embedding_model,
        dimension=settings.embedding_dim,
        timeout=settings.embedding_timeout_seconds,
        send_dimensions=settings.embedding_send_dimensions,
    )

"""Semantic memory — distilled, embedded facts in pgvector (MVP §8.4, §6).

Facts are retrieved by cosine similarity and are always written with provenance
(``source_episode``) so a fact can be traced back to the episode it was distilled
from. The embedding client is injected, keeping this module independent of any
specific embedding provider and unit-testable.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Fact
from memory.embedding import EmbeddingClient


@dataclass(frozen=True)
class FactHit:
    """A retrieved fact with its cosine distance and similarity score."""

    fact: Fact
    distance: float
    score: float  # 1 - distance (higher is more similar)


class SemanticMemory:
    """Vector-backed store of distilled facts."""

    def __init__(self, session: AsyncSession, embedder: EmbeddingClient) -> None:
        self._session = session
        self._embedder = embedder

    async def add_fact(
        self,
        *,
        content: str,
        source_episode: uuid.UUID,
        subject: str | None = None,
        confidence: float = 0.8,
    ) -> Fact:
        """Embed and persist a distilled fact.

        ``source_episode`` is required: facts must carry provenance (H-14).
        """
        if not content:
            raise ValueError("fact content must be non-empty")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must be between 0.0 and 1.0")

        embedding = await self._embedder.embed_one(content)
        fact = Fact(
            subject=subject,
            content=content,
            source_episode=source_episode,
            confidence=confidence,
            embedding=embedding,
        )
        self._session.add(fact)
        await self._session.flush()
        return fact

    async def retrieve(
        self, query: str, *, k: int = 8, min_confidence: float = 0.0
    ) -> list[FactHit]:
        """Return the top-``k`` facts most similar to ``query`` by cosine distance."""
        if not query:
            raise ValueError("query must be non-empty")

        query_vec = await self._embedder.embed_one(query)
        distance = Fact.embedding.cosine_distance(query_vec).label("distance")
        stmt = (
            select(Fact, distance)
            .where(Fact.confidence >= min_confidence)
            .order_by(distance)
            .limit(k)
        )
        result = await self._session.execute(stmt)
        return [
            FactHit(fact=fact, distance=float(dist), score=1.0 - float(dist))
            for fact, dist in result.all()
        ]

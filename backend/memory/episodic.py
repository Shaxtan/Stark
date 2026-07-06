"""Episodic memory — the verbatim timeline in ``episodes`` (MVP §8.3).

Every observation, action, outcome, and reflection is recorded here. The
``importance`` field (1–9) drives which episodes the reflection job consolidates
into semantic facts. Operates on a caller-provided ``AsyncSession``.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Episode
from shared.schemas import EpisodeKind

_VALID_KINDS = {kind.value for kind in EpisodeKind}


class EpisodicMemory:
    """Read/write access to the episodic timeline."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        *,
        kind: EpisodeKind | str,
        content: str,
        agent_id: uuid.UUID | None = None,
        importance: int = 5,
        metadata: dict[str, Any] | None = None,
    ) -> Episode:
        """Append an episode. ``kind`` must be a valid EpisodeKind value."""
        kind_value = kind.value if isinstance(kind, EpisodeKind) else kind
        if kind_value not in _VALID_KINDS:
            raise ValueError(
                f"Invalid episode kind {kind_value!r}; expected one of {sorted(_VALID_KINDS)}"
            )
        if not 1 <= importance <= 9:
            raise ValueError("importance must be between 1 and 9")

        episode = Episode(
            agent_id=agent_id,
            kind=kind_value,
            content=content,
            importance=importance,
            meta=metadata or {},
        )
        self._session.add(episode)
        await self._session.flush()
        return episode

    async def recent(
        self, *, agent_id: uuid.UUID | None = None, limit: int = 100
    ) -> list[Episode]:
        """Return the most recent episodes, optionally filtered by agent."""
        stmt = select(Episode).order_by(Episode.created_at.desc()).limit(limit)
        if agent_id is not None:
            stmt = stmt.where(Episode.agent_id == agent_id)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def high_importance_of_kind(
        self,
        *,
        kind: str,
        min_importance: int = 7,
        after: datetime | None = None,
        limit: int = 200,
    ) -> list[Episode]:
        """High-importance episodes of one ``kind`` created strictly after ``after``.

        The consolidation pipeline uses this to pull recent high-quality
        ``reflection`` episodes (incremental via the ``after`` watermark, H-16).
        """
        stmt = (
            select(Episode)
            .where(Episode.kind == kind, Episode.importance >= min_importance)
            .order_by(Episode.created_at.asc())
            .limit(limit)
        )
        if after is not None:
            stmt = stmt.where(Episode.created_at > after)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def high_importance_since(
        self,
        *,
        min_importance: int = 6,
        after: datetime | None = None,
        limit: int = 200,
    ) -> list[Episode]:
        """Return high-importance episodes for the reflection job (MVP §8.2).

        ``after`` is a watermark: only episodes created strictly after it are
        returned, so consolidation is incremental rather than a full scan (H-16).
        """
        stmt = (
            select(Episode)
            .where(Episode.importance >= min_importance)
            .where(Episode.kind != EpisodeKind.REFLECTION.value)
            .order_by(Episode.created_at.asc())
            .limit(limit)
        )
        if after is not None:
            stmt = stmt.where(Episode.created_at > after)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

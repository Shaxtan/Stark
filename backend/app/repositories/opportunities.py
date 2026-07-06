"""Opportunity data access — pure SQL/ORM over the ``opportunities`` table.

No HTTP or business logic (services/tools compose these). Functions flush but do
not commit; the caller owns the transaction (the API service commits per request;
the agent runtime commits at the end of a run).
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Opportunity

# Columns a partial update / create may set (keeps callers from touching id/timestamps).
_WRITABLE = (
    "title", "company", "location", "source", "url", "description",
    "status", "relevance_score", "notes", "details",
)


async def create_opportunity(session: AsyncSession, **fields: Any) -> Opportunity:
    """Insert one opportunity from the writable fields provided."""
    opp = Opportunity(**{k: v for k, v in fields.items() if k in _WRITABLE and v is not None})
    session.add(opp)
    await session.flush()
    return opp


async def get_opportunity(session: AsyncSession, opp_id: uuid.UUID) -> Opportunity | None:
    return await session.get(Opportunity, opp_id)


async def get_by_url(session: AsyncSession, url: str) -> Opportunity | None:
    return (
        await session.execute(select(Opportunity).where(Opportunity.url == url).limit(1))
    ).scalars().first()


async def list_opportunities(
    session: AsyncSession,
    *,
    status: str | None = None,
    min_score: float | None = None,
    limit: int = 50,
) -> list[Opportunity]:
    stmt = select(Opportunity)
    if status is not None:
        stmt = stmt.where(Opportunity.status == status)
    if min_score is not None:
        stmt = stmt.where(Opportunity.relevance_score >= min_score)
    stmt = stmt.order_by(
        Opportunity.relevance_score.desc().nullslast(), Opportunity.created_at.desc()
    ).limit(limit)
    return list((await session.execute(stmt)).scalars())


async def search_opportunities(
    session: AsyncSession, query: str, *, limit: int = 25
) -> list[Opportunity]:
    """Case-insensitive match over title / company / description."""
    like = f"%{query}%"
    stmt = (
        select(Opportunity)
        .where(
            or_(
                Opportunity.title.ilike(like),
                Opportunity.company.ilike(like),
                Opportunity.description.ilike(like),
            )
        )
        .order_by(Opportunity.relevance_score.desc().nullslast(), Opportunity.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars())


async def update_opportunity(
    session: AsyncSession, opp: Opportunity, **fields: Any
) -> Opportunity:
    """Apply the provided writable fields (skipping ``None``) and flush."""
    for key, value in fields.items():
        if key in _WRITABLE and value is not None:
            setattr(opp, key, value)
    await session.flush()
    return opp

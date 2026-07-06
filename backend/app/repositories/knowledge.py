"""Knowledge-base + memory-store read repository.

Pure data access (no business logic), mirroring the other repositories. The
News agent writes documents and the memory tiers write episodes/facts/playbooks
via their tools; this is the read side the Knowledge Explorer serves. Querying
these tables in the app layer follows the existing dashboard-repo precedent
(``recent_episodes_by_kind`` / ``top_fact_subjects`` / ``count_facts``) — the
Explorer is a richer, paginated view over the same rows.
"""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Episode, Fact, KBDocument, Playbook


async def list_documents(
    session: AsyncSession,
    *,
    doc_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[KBDocument]:
    """Most-recent documents first, optionally filtered by ``doc_type``."""
    stmt = select(KBDocument)
    if doc_type is not None:
        stmt = stmt.where(KBDocument.doc_type == doc_type)
    stmt = stmt.order_by(KBDocument.created_at.desc()).limit(limit).offset(offset)
    return list((await session.execute(stmt)).scalars().all())


# ── Episodic memory (episodes) ──────────────────────────────────────────────
async def list_episodes(
    session: AsyncSession,
    *,
    kind: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Episode]:
    """Most-recent episodes first, optionally filtered by ``kind``."""
    stmt = select(Episode)
    if kind is not None:
        stmt = stmt.where(Episode.kind == kind)
    stmt = stmt.order_by(Episode.created_at.desc()).limit(limit).offset(offset)
    return list((await session.execute(stmt)).scalars().all())


async def count_episodes(session: AsyncSession, *, kind: str | None = None) -> int:
    stmt = select(func.count()).select_from(Episode)
    if kind is not None:
        stmt = stmt.where(Episode.kind == kind)
    return int((await session.execute(stmt)).scalar_one())


# ── Semantic memory (facts) ─────────────────────────────────────────────────
async def list_facts(
    session: AsyncSession,
    *,
    subject: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Fact]:
    """Most-recent facts first, optionally filtered by ``subject``."""
    stmt = select(Fact)
    if subject is not None:
        stmt = stmt.where(Fact.subject == subject)
    stmt = stmt.order_by(Fact.created_at.desc()).limit(limit).offset(offset)
    return list((await session.execute(stmt)).scalars().all())


async def search_facts_keyword(
    session: AsyncSession, query: str, *, limit: int = 25
) -> list[Fact]:
    """Case-insensitive match over fact content/subject (embedding-free fallback)."""
    like = f"%{query}%"
    stmt = (
        select(Fact)
        .where(or_(Fact.content.ilike(like), Fact.subject.ilike(like)))
        .order_by(Fact.confidence.desc().nullslast(), Fact.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


# ── Procedural memory (playbooks) ───────────────────────────────────────────
async def list_playbooks(session: AsyncSession) -> list[Playbook]:
    stmt = select(Playbook).order_by(Playbook.created_at.desc())
    return list((await session.execute(stmt)).scalars().all())

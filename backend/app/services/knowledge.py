"""Knowledge service — read-side business logic over the knowledge base.

Maps stored ``kb_documents`` onto presentation DTOs. News articles are surfaced
here so the dashboard can render them as cards (title / publisher / published /
summary / link) without the frontend reaching into raw KB metadata.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import agents as agents_repo
from app.repositories import knowledge as repo
from app.schemas import (
    EpisodeOut,
    FactOut,
    FactSearchResponse,
    KnowledgeSearchResponse,
    NewsArticleOut,
    PlaybookOut,
)
from db.models import Episode, Fact, KBDocument, Playbook
from knowledge_base.retrieve import search as kb_retrieve
from shared.config import get_settings

_NEWS_DOC_TYPE = "news"


class KnowledgeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search(self, query: str, *, limit: int = 8) -> KnowledgeSearchResponse:
        """Semantic (or keyword-fallback) retrieval over the knowledge base."""
        result = await kb_retrieve(self.session, query, limit=limit)
        return KnowledgeSearchResponse(**result)

    async def list_news(self, *, limit: int = 50, offset: int = 0) -> list[NewsArticleOut]:
        """Recent ingested news articles, newest first."""
        docs = await repo.list_documents(
            self.session, doc_type=_NEWS_DOC_TYPE, limit=limit, offset=offset
        )
        return [self._to_news(d) for d in docs]

    @staticmethod
    def _to_news(doc: KBDocument) -> NewsArticleOut:
        meta = doc.meta or {}
        return NewsArticleOut(
            id=doc.id,
            title=doc.title,
            url=doc.source,
            publisher=meta.get("publisher"),
            published=meta.get("published"),
            summary=meta.get("summary"),
            created_at=doc.created_at,
        )

    # ── Knowledge Explorer: episodic / semantic / procedural ─────────────────
    async def list_episodes(
        self, *, kind: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[EpisodeOut]:
        rows = await repo.list_episodes(self.session, kind=kind, limit=limit, offset=offset)
        names = await agents_repo.names_for(
            self.session, [e.agent_id for e in rows if e.agent_id]
        )
        return [self._to_episode(e, names) for e in rows]

    async def list_facts(
        self,
        *,
        q: str | None = None,
        subject: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> FactSearchResponse:
        """Browse facts, or search them semantically (embedding) with keyword fallback."""
        if q:
            hits, mode = await self._search_facts(q, limit=limit)
            return FactSearchResponse(results=hits, count=len(hits), mode=mode)
        rows = await repo.list_facts(self.session, subject=subject, limit=limit, offset=offset)
        results = [self._to_fact(f) for f in rows]
        return FactSearchResponse(results=results, count=len(results), mode="browse")

    async def _search_facts(self, q: str, *, limit: int) -> tuple[list[FactOut], str]:
        settings = get_settings()
        if settings.embedding_api_key:
            try:
                from memory import SemanticMemory, get_embedding_client

                hits = await SemanticMemory(self.session, get_embedding_client()).retrieve(
                    q, k=limit
                )
                return ([self._to_fact(h.fact, score=h.score) for h in hits], "semantic")
            except Exception:
                pass  # fall through to keyword on any embedding failure
        rows = await repo.search_facts_keyword(self.session, q, limit=limit)
        return ([self._to_fact(f) for f in rows], "keyword")

    async def list_playbooks(self) -> list[PlaybookOut]:
        rows = await repo.list_playbooks(self.session)
        return [self._to_playbook(p) for p in rows]

    @staticmethod
    def _to_episode(e: Episode, names: dict) -> EpisodeOut:
        return EpisodeOut(
            id=e.id,
            agent_id=e.agent_id,
            agent_name=names.get(e.agent_id) if e.agent_id else None,
            kind=e.kind,
            content=e.content,
            importance=e.importance,
            meta=e.meta or {},
            created_at=e.created_at,
        )

    @staticmethod
    def _to_fact(f: Fact, *, score: float | None = None) -> FactOut:
        return FactOut(
            id=f.id,
            subject=f.subject,
            content=f.content,
            confidence=f.confidence,
            source_episode=f.source_episode,
            has_embedding=f.embedding is not None,
            score=round(score, 4) if score is not None else None,
            created_at=f.created_at,
        )

    @staticmethod
    def _to_playbook(p: Playbook) -> PlaybookOut:
        return PlaybookOut(
            id=p.id,
            name=p.name,
            agent_scope=p.agent_scope,
            version=p.version,
            steps=p.steps or {},
            created_at=p.created_at,
        )

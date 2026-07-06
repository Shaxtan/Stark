"""Knowledge router — KB search, document detail, ingest (RAG)."""
from __future__ import annotations

from fastapi import APIRouter, status

from app.deps import CurrentUser, DbSession
from app.schemas import (
    EpisodeOut,
    FactSearchResponse,
    KnowledgeSearchResponse,
    NewsArticleOut,
    PlaybookOut,
)
from app.services.knowledge import KnowledgeService

router = APIRouter()


@router.get("/search", response_model=KnowledgeSearchResponse)
async def search_knowledge(
    q: str,
    _user: CurrentUser,
    db: DbSession,
    limit: int = 8,
) -> KnowledgeSearchResponse:
    """Similarity search over the knowledge base — semantic when an embedding
    provider is configured, keyword otherwise (``mode`` reports which ran)."""
    return await KnowledgeService(db).search(q, limit=limit)


@router.get("/news", response_model=list[NewsArticleOut])
async def list_news(
    _user: CurrentUser,
    db: DbSession,
    limit: int = 50,
    offset: int = 0,
) -> list[NewsArticleOut]:
    """Recent ingested news articles (kb_documents ``doc_type='news'``), newest first.

    Static path declared before ``/{doc_id}`` so it is not captured by it.
    """
    return await KnowledgeService(db).list_news(limit=limit, offset=offset)


@router.get("/episodes", response_model=list[EpisodeOut])
async def list_episodes(
    _user: CurrentUser,
    db: DbSession,
    kind: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[EpisodeOut]:
    """Episodic memory — the verbatim timeline (observation/action/outcome/reflection),
    optionally filtered by ``kind``. Static path declared before ``/{doc_id}``."""
    return await KnowledgeService(db).list_episodes(kind=kind, limit=limit, offset=offset)


@router.get("/facts", response_model=FactSearchResponse)
async def list_facts(
    _user: CurrentUser,
    db: DbSession,
    q: str | None = None,
    subject: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> FactSearchResponse:
    """Semantic memory — distilled facts. Browse (optionally by ``subject``) or
    search with ``q`` (semantic when an embedding provider is set, else keyword)."""
    return await KnowledgeService(db).list_facts(q=q, subject=subject, limit=limit, offset=offset)


@router.get("/playbooks", response_model=list[PlaybookOut])
async def list_playbooks(_user: CurrentUser, db: DbSession) -> list[PlaybookOut]:
    """Procedural memory — reusable, versioned playbooks the CEO has learned."""
    return await KnowledgeService(db).list_playbooks()


@router.get("/{doc_id}")
async def get_document(doc_id: str) -> dict:
    """Return a document with its chunks."""
    raise NotImplementedError


@router.post("/ingest", status_code=status.HTTP_201_CREATED)
async def ingest_document() -> dict:
    """Operator-added document → load → chunk → embed → store."""
    raise NotImplementedError

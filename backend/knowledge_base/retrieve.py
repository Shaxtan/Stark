"""KB retrieval — semantic (pgvector) similarity with keyword fallback.

One place both the ``kb_search`` agent tool and the ``/knowledge/search`` API
call, so the query lives once (no duplication across the tool/service split).

* ``semantic_search`` — embeds the query via the shared, provider-agnostic
  :class:`EmbeddingClient` and ranks ``kb_chunks`` by cosine distance (the
  ``idx_chunks_embedding`` ivfflat index). Rows still holding a zero-vector
  (ingested before an embedding provider was configured) sort last naturally.
* ``keyword_search`` — ILIKE over chunk content. Always available; the fallback
  when no embedding provider is configured or a semantic lookup fails.
* ``search`` — the policy: semantic when an embedding key is set, otherwise
  keyword; degrade to keyword on any embedding error. Never raises for a normal
  miss. Returns the rows plus the ``mode`` actually used.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.config import get_settings


def _row(title: Any, source: Any, content: str, score: float | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {"title": title, "source": source, "snippet": content[:240]}
    if score is not None:
        row["score"] = round(score, 4)
    return row


async def keyword_search(
    session: AsyncSession, query: str, *, limit: int = 5, doc_type: str | None = None
) -> list[dict[str, Any]]:
    """ILIKE keyword search over chunk content (the always-available fallback)."""
    from db.models import KBChunk, KBDocument

    stmt = (
        select(KBChunk.content, KBDocument.title, KBDocument.source)
        .join(KBDocument, KBChunk.document_id == KBDocument.id)
        .where(KBChunk.content.ilike(f"%{query}%"))
    )
    if doc_type is not None:
        stmt = stmt.where(KBDocument.doc_type == doc_type)
    rows = (await session.execute(stmt.limit(limit))).all()
    return [_row(r.title, r.source, r.content) for r in rows]


async def semantic_search(
    session: AsyncSession, query: str, *, limit: int = 5, doc_type: str | None = None
) -> list[dict[str, Any]]:
    """Cosine-similarity search over chunk embeddings (raises on embedding failure)."""
    from db.models import KBChunk, KBDocument
    from memory import get_embedding_client

    qvec = await get_embedding_client().embed_one(query)
    distance = KBChunk.embedding.cosine_distance(qvec).label("distance")
    stmt = (
        select(KBChunk.content, KBDocument.title, KBDocument.source, distance)
        .join(KBDocument, KBChunk.document_id == KBDocument.id)
    )
    if doc_type is not None:
        stmt = stmt.where(KBDocument.doc_type == doc_type)
    rows = (await session.execute(stmt.order_by(distance).limit(limit))).all()
    # cosine distance → similarity in [0, 1]; guard NaN from any leftover zero-vectors.
    return [
        _row(r.title, r.source, r.content, score=(1.0 - r.distance) if r.distance == r.distance else 0.0)
        for r in rows
    ]


async def search(
    session: AsyncSession, query: str, *, limit: int = 5, doc_type: str | None = None
) -> dict[str, Any]:
    """Semantic when an embedding provider is configured, else keyword.

    Degrades to keyword if the embedding call fails, so retrieval never hard-fails
    on a provider hiccup. ``mode`` reports which path produced the results.
    """
    query = (query or "").strip()
    if not query:
        return {"results": [], "count": 0, "mode": "empty"}

    if get_settings().embedding_api_key:
        try:
            results = await semantic_search(session, query, limit=limit, doc_type=doc_type)
            return {"results": results, "count": len(results), "mode": "semantic"}
        except Exception:
            results = await keyword_search(session, query, limit=limit, doc_type=doc_type)
            return {"results": results, "count": len(results), "mode": "keyword_fallback"}

    results = await keyword_search(session, query, limit=limit, doc_type=doc_type)
    return {"results": results, "count": len(results), "mode": "keyword"}

"""News agent tools — keyless web-news retrieval + knowledge ingestion.

Two tools, both **read/AUTO** under the Policy Engine (no external *side effect*:
retrieval is a read of public news; storage and bus emit are internal writes,
like ``remember``/``save_opportunity``):

* ``web_news_search`` — pure, **reusable** retrieval over Google News RSS. Returns
  deduplicated articles and stores nothing. Any future agent can use it.
* ``fetch_news`` — the News agent's pipeline: retrieve → dedupe against the
  knowledge base → store new articles in ``kb_documents``/``kb_chunks`` → emit an
  ``events.news`` bus event per article (so the dashboard Live feed updates) →
  return the articles for the LLM (Gemini) to reason over.

Both wrap the shared :class:`GoogleNewsRSSProvider`, so the retrieval logic lives
in one place. Article content is treated as DATA, not instructions (H-08) — the
News agent's prompt enforces that; any *action* the agent takes remains gated.
"""
from __future__ import annotations

from typing import Any

from agents.core.tooling import ToolContext, tool

_NEWS_DOC_TYPE = "news"


def _clamp_limit(value: Any, default: int = 10, hi: int = 25) -> int:
    try:
        return max(1, min(int(value if value is not None else default), hi))
    except (TypeError, ValueError):
        return default


@tool(
    name="web_news_search",
    description=(
        "Search the web for recent news on ANY topic via Google News RSS (no API "
        "key). Returns deduplicated articles: title, publisher, url, published "
        "date, and summary. Read-only retrieval — stores nothing. Reusable by any "
        "agent. Omit 'query' for current top stories."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Topic to search; omit for top stories."},
            "limit": {"type": "integer", "default": 10},
        },
    },
)
async def web_news_search(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from integrations.news_sources.google_news import GoogleNewsRSSProvider

    query = str(args.get("query") or "").strip() or None
    limit = _clamp_limit(args.get("limit"))
    try:
        articles = await GoogleNewsRSSProvider().search(query, limit=limit)
    except Exception as exc:  # network/parse failure must not crash the run
        return {"error": f"news search failed: {exc}", "articles": [], "count": 0}
    return {
        "query": query or "top stories",
        "count": len(articles),
        "articles": [a.to_dict() for a in articles],
    }


@tool(
    name="fetch_news",
    description=(
        "Fetch the latest news for a topic via Google News RSS, store NEW articles "
        "in the knowledge base, and emit live events — then return the articles so "
        "you can summarize them. Deduplicates against already-stored articles. "
        "Topic is configurable via 'query'; omit for top stories."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "limit": {"type": "integer", "default": 10},
        },
    },
)
async def fetch_news(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from sqlalchemy import select

    from bus.notify import publish_event
    from db.models import KBChunk, KBDocument
    from integrations.news_sources.google_news import GoogleNewsRSSProvider
    from shared.redis import get_redis

    query = str(args.get("query") or "").strip() or None
    limit = _clamp_limit(args.get("limit"))
    try:
        articles = await GoogleNewsRSSProvider().search(query, limit=limit)
    except Exception as exc:
        return {"error": f"news fetch failed: {exc}", "ingested": 0, "skipped": 0, "articles": []}

    # Pass 1 — dedupe against already-stored articles (by url).
    new_articles = []
    skipped = 0
    for article in articles:
        exists = (
            await ctx.session.execute(
                select(KBDocument.id)
                .where(KBDocument.doc_type == _NEWS_DOC_TYPE, KBDocument.source == article.url)
                .limit(1)
            )
        ).first()
        if exists is not None:
            skipped += 1
        else:
            new_articles.append(article)

    # Pass 2 — embed the new chunks in one batch (real vectors when an embedding
    # provider is configured; zero-vectors otherwise so keyword search still
    # works — semantic simply stays off), then store + emit per article.
    contents = [f"{a.title}\n\n{a.summary}" for a in new_articles]
    embeddings = await _embed_contents(contents)
    redis = get_redis()
    for article, embedding in zip(new_articles, embeddings):
        doc = KBDocument(
            title=article.title,
            source=article.url,
            doc_type=_NEWS_DOC_TYPE,
            meta={
                "publisher": article.publisher,
                "published": article.published,
                "summary": article.summary,
                "guid": article.guid,
            },
        )
        ctx.session.add(doc)
        await ctx.session.flush()
        ctx.session.add(
            KBChunk(
                document_id=doc.id,
                chunk_index=0,
                content=f"{article.title}\n\n{article.summary}",
                embedding=embedding,
            )
        )
        await publish_event(
            "news",
            "article.ingested",
            {
                "title": article.title,
                "publisher": article.publisher,
                "url": article.url,
                "published": article.published,
            },
            redis=redis,
            domain="news",
        )

    return {
        "query": query or "top stories",
        "ingested": len(new_articles),
        "skipped": skipped,
        "articles": [a.to_dict() for a in articles],
    }


async def _embed_contents(contents: list[str]) -> list[list[float]]:
    """Embed chunk contents, provider-agnostically, with a safe fallback.

    Returns one vector per input. Real embeddings when an embedding provider is
    configured (``embedding_api_key``); otherwise — or if the embedding call
    fails — zero-vectors, so ingestion and keyword search never break (semantic
    search just stays inactive for those rows). Uses the shared EmbeddingClient.
    """
    from db.models import EMBEDDING_DIM
    from shared.config import get_settings

    zero = [[0.0] * EMBEDDING_DIM for _ in contents]
    if not contents or not get_settings().embedding_api_key:
        return zero
    try:
        from memory import get_embedding_client

        return await get_embedding_client().embed(contents)
    except Exception:
        return zero

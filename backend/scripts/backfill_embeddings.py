"""Backfill real embeddings onto kb_chunks that were stored zero-vector.

Articles ingested before an embedding provider was configured hold a zero-vector
(keyword-searchable, but invisible to semantic ranking). Once a provider is set
(``EMBEDDING_API_KEY``), run this once to re-embed them so semantic search covers
the existing corpus too:

    docker exec stark-api-1 python -m scripts.backfill_embeddings [--doc-type news]

Idempotent and provider-agnostic (uses the shared EmbeddingClient). No-ops with a
clear message when no embedding provider is configured.
"""
from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import select

from db.models import KBChunk, KBDocument
from db.session import session_scope
from shared.config import get_settings

_BATCH = 32


async def backfill(doc_type: str | None) -> int:
    if not get_settings().embedding_api_key:
        print("No embedding provider configured (EMBEDDING_API_KEY empty) — nothing to do.")
        return 0

    from memory import get_embedding_client

    client = get_embedding_client()
    updated = 0
    async with session_scope() as session:
        stmt = select(KBChunk).join(KBDocument, KBChunk.document_id == KBDocument.id)
        if doc_type is not None:
            stmt = stmt.where(KBDocument.doc_type == doc_type)
        chunks = list((await session.execute(stmt)).scalars().all())

        for i in range(0, len(chunks), _BATCH):
            batch = chunks[i : i + _BATCH]
            vectors = await client.embed([c.content for c in batch])
            for chunk, vector in zip(batch, vectors):
                chunk.embedding = vector
                updated += 1
            print(f"  embedded {min(i + _BATCH, len(chunks))}/{len(chunks)}")

    print(f"Backfilled {updated} chunk embedding(s).")
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill kb_chunk embeddings.")
    parser.add_argument(
        "--doc-type", default=None, help="Restrict to a doc_type (e.g. 'news'); default all."
    )
    args = parser.parse_args()
    asyncio.run(backfill(args.doc_type))


if __name__ == "__main__":
    main()

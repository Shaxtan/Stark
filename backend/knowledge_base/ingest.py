"""KB ingestion: load → chunk → embed → store (MVP §11).

Dedup before embed (H-15); treat fetched content as data, not instructions (H-08).
NOTE: structure only.
"""
from __future__ import annotations

from typing import Any


async def ingest_document(title: str, source: str, doc_type: str,
                          content: str | None = None, url: str | None = None) -> Any:
    """Load, chunk, embed, and store a document into kb_documents/kb_chunks."""
    raise NotImplementedError

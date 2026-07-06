"""News agent state (Pydantic) carried through the LangGraph loop.

NOTE: structure only.
"""
from __future__ import annotations

from pydantic import BaseModel


class NewsState(BaseModel):
    """Per-run News agent state."""
    # task_id: str
    # raw_items: list
    # deduped: list
    # summaries: list
    # digest: dict | None
    ...

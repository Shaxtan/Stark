"""LangGraph helpers — state construction, checkpoints, common nodes.

NOTE: structure only.
"""
from __future__ import annotations

from typing import Any


def build_checkpointer() -> Any:
    """Return a LangGraph checkpointer (e.g. Redis/Postgres-backed)."""
    raise NotImplementedError

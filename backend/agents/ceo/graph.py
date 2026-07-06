"""CEO supervisor LangGraph (MVP §10.1).

Nodes: Intake → Plan → Persist → Dispatch → Monitor → Arbitrate → Replan →
Reflect(trigger) → Report. The CEO holds NO action authority — side-effects go
through the Policy Engine like any agent.

NOTE: structure only — graph wiring/nodes to be implemented.
"""
from __future__ import annotations

from typing import Any


def build_ceo_graph() -> Any:
    """Construct the CEO supervisor graph."""
    raise NotImplementedError

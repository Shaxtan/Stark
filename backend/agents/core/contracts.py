"""Shared Pydantic contracts for agent state and inter-node messages.

NOTE: structure only.
"""
from __future__ import annotations

from pydantic import BaseModel


class AgentContext(BaseModel):
    """Common context passed into an agent run (task, memory handles, trace)."""
    # task_id: str
    # goal_id: str
    # trace_id: str
    ...


class ActionProposal(BaseModel):
    """An action an agent proposes to the Policy Engine (MVP §9)."""
    # action_type: str
    # action_payload: dict
    # rationale: str
    ...

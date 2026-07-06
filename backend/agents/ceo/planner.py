"""Goal decomposition (MVP §10.3).

Input: goal + retrieved facts + applicable playbook.
Output (schema-validated): ordered tasks with {title, assigned_agent, payload,
priority, depends_on, expected_window_s}. Malformed plans are rejected + retried
(golden-trace tested, H-32). Detect dependency cycles before dispatch (H-18).

NOTE: structure only.
"""
from __future__ import annotations

from typing import Any


async def decompose(goal: Any) -> list[Any]:
    """Decompose a goal into a validated, dependency-ordered task list."""
    raise NotImplementedError

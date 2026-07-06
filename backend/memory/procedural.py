"""Procedural memory — reusable playbooks (MVP §8).

Playbooks are named, versioned procedures (e.g. the ``morning_brief`` routine).
Updating an existing playbook replaces its steps and increments its version.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Playbook


class ProceduralMemory:
    """Read/write access to versioned playbooks."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, name: str) -> Playbook | None:
        """Fetch a playbook by name, or ``None`` if it does not exist."""
        result = await self._session.execute(select(Playbook).where(Playbook.name == name))
        return result.scalar_one_or_none()

    async def list(self, *, agent_scope: str | None = None) -> list[Playbook]:
        """List playbooks, optionally filtered to a specific agent scope."""
        stmt = select(Playbook).order_by(Playbook.name)
        if agent_scope is not None:
            stmt = stmt.where(Playbook.agent_scope == agent_scope)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def upsert(
        self, *, name: str, steps: dict[str, Any], agent_scope: str | None = None
    ) -> Playbook:
        """Create a playbook, or update its steps and bump its version if it exists."""
        existing = await self.get(name)
        if existing is None:
            playbook = Playbook(name=name, steps=steps, agent_scope=agent_scope, version=1)
            self._session.add(playbook)
            await self._session.flush()
            return playbook

        existing.steps = steps
        existing.agent_scope = agent_scope
        existing.version += 1
        await self._session.flush()
        return existing

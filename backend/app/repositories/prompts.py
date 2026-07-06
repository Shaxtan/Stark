"""Prompt management data access — versioned prompt templates."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Prompt


async def list_prompts(session: AsyncSession, agent_id: uuid.UUID) -> list[Prompt]:
    stmt = (
        select(Prompt)
        .where(Prompt.agent_id == agent_id)
        .order_by(Prompt.name, Prompt.version.desc())
    )
    return list((await session.execute(stmt)).scalars())


async def get_prompt(session: AsyncSession, prompt_id: uuid.UUID) -> Prompt | None:
    return await session.get(Prompt, prompt_id)


async def next_version(session: AsyncSession, agent_id: uuid.UUID | None, name: str) -> int:
    stmt = select(func.coalesce(func.max(Prompt.version), 0)).where(
        Prompt.agent_id == agent_id, Prompt.name == name
    )
    return int((await session.execute(stmt)).scalar_one()) + 1


async def create_prompt(session: AsyncSession, **fields: Any) -> Prompt:
    prompt = Prompt(**fields)
    session.add(prompt)
    await session.flush()
    return prompt


async def deactivate_siblings(
    session: AsyncSession, agent_id: uuid.UUID | None, name: str
) -> None:
    """Clear the active flag on all versions of (agent_id, name)."""
    await session.execute(
        update(Prompt)
        .where(Prompt.agent_id == agent_id, Prompt.name == name, Prompt.is_active.is_(True))
        .values(is_active=False)
    )


async def get_active_prompt(
    session: AsyncSession, agent_id: uuid.UUID, name: str
) -> Prompt | None:
    stmt = select(Prompt).where(
        Prompt.agent_id == agent_id, Prompt.name == name, Prompt.is_active.is_(True)
    )
    return (await session.execute(stmt)).scalar_one_or_none()

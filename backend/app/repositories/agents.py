"""Agent registry data access — pure queries over agents / agent_tools / health.

No business logic: every function takes an ``AsyncSession`` and returns ORM rows
or scalars. The service layer composes these into API responses.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Agent, AgentHealth, AgentRun, AgentTool, Tool


async def list_agents(session: AsyncSession) -> list[Agent]:
    stmt = select(Agent).order_by(Agent.created_at)
    return list((await session.execute(stmt)).scalars())


async def get_agent(session: AsyncSession, agent_id: uuid.UUID) -> Agent | None:
    return await session.get(Agent, agent_id)


async def get_agent_by_name(session: AsyncSession, name: str) -> Agent | None:
    stmt = select(Agent).where(Agent.name == name)
    return (await session.execute(stmt)).scalar_one_or_none()


async def names_for(session: AsyncSession, agent_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Map agent ids → names in one query (for building run graphs)."""
    if not agent_ids:
        return {}
    rows = (
        await session.execute(select(Agent.id, Agent.name).where(Agent.id.in_(agent_ids)))
    ).all()
    return {r.id: r.name for r in rows}


async def create_agent(session: AsyncSession, **fields: Any) -> Agent:
    agent = Agent(**fields)
    session.add(agent)
    await session.flush()
    return agent


async def update_agent(session: AsyncSession, agent_id: uuid.UUID, **fields: Any) -> Agent | None:
    agent = await session.get(Agent, agent_id)
    if agent is None:
        return None
    for key, value in fields.items():
        setattr(agent, key, value)
    await session.flush()
    return agent


async def delete_agent(session: AsyncSession, agent_id: uuid.UUID) -> bool:
    agent = await session.get(Agent, agent_id)
    if agent is None:
        return False
    await session.delete(agent)
    return True


async def get_agent_tools(session: AsyncSession, agent_id: uuid.UUID) -> list[Tool]:
    stmt = (
        select(Tool)
        .join(AgentTool, AgentTool.tool_id == Tool.id)
        .where(AgentTool.agent_id == agent_id)
        .order_by(Tool.name)
    )
    return list((await session.execute(stmt)).scalars())


async def set_agent_tools(
    session: AsyncSession, agent_id: uuid.UUID, tool_ids: list[uuid.UUID]
) -> None:
    """Replace an agent's tool assignments with ``tool_ids``."""
    await session.execute(delete(AgentTool).where(AgentTool.agent_id == agent_id))
    for tid in tool_ids:
        session.add(AgentTool(agent_id=agent_id, tool_id=tid))
    await session.flush()


async def tool_counts(session: AsyncSession) -> dict[uuid.UUID, int]:
    """Number of assigned tools per agent (single grouped query)."""
    stmt = select(AgentTool.agent_id, func.count()).group_by(AgentTool.agent_id)
    return {row[0]: int(row[1]) for row in (await session.execute(stmt)).all()}


async def recent_health(
    session: AsyncSession, agent_id: uuid.UUID, limit: int = 20
) -> list[AgentHealth]:
    """Most recent heartbeats for an agent (newest first)."""
    stmt = (
        select(AgentHealth)
        .where(AgentHealth.agent_id == agent_id)
        .order_by(AgentHealth.heartbeat_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars())


async def latest_run_per_agent(
    session: AsyncSession, agent_ids: list[uuid.UUID]
) -> dict[uuid.UUID, AgentRun]:
    """Most recent run for each agent id (DISTINCT ON, one query)."""
    if not agent_ids:
        return {}
    stmt = (
        select(AgentRun)
        .where(AgentRun.agent_id.in_(agent_ids))
        .distinct(AgentRun.agent_id)
        .order_by(AgentRun.agent_id, AgentRun.started_at.desc())
    )
    return {r.agent_id: r for r in (await session.execute(stmt)).scalars()}

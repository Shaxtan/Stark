"""AgentService — registry CRUD, configuration, and spec resolution.

Composes the agent repositories into API responses and resolves a stored agent
into a runnable :class:`AgentSpec` (active prompt + assigned tools + model). This
is the single place agent configuration is turned into something the execution
engine can run, so every agent is configured the same way.
"""
from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from agents.core import coordinator
from agents.core.runtime import AgentSpec
from app.repositories import agents as repo
from app.schemas import AgentCreate, AgentDetail, AgentOut, AgentUpdate, ModelOut, RunSummary, ToolOut
from llm import MODEL_CATALOG
from db.models import Agent, AgentRun


class AgentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── reads ────────────────────────────────────────────────────────────────
    async def list_agents(self) -> list[AgentOut]:
        agents = await repo.list_agents(self.session)
        counts = await repo.tool_counts(self.session)
        latest = await repo.latest_run_per_agent(self.session, [a.id for a in agents])
        return [
            self._to_out(a, counts.get(a.id, 0), latest.get(a.id))
            for a in agents
        ]

    async def get_detail(self, agent_id: uuid.UUID) -> AgentDetail:
        agent = await self._require(agent_id)
        tools = await repo.get_agent_tools(self.session, agent_id)
        latest = await repo.latest_run_per_agent(self.session, [agent_id])
        base = self._to_out(agent, len(tools), latest.get(agent_id))
        return AgentDetail(**base.model_dump(), tools=[ToolOut.model_validate(t) for t in tools])

    # ── writes ─────────────────────────────────────────────────────────────--
    async def create(self, data: AgentCreate) -> AgentDetail:
        if await repo.get_agent_by_name(self.session, data.name):
            raise HTTPException(status.HTTP_409_CONFLICT, f"agent '{data.name}' already exists")
        self._validate_model(data.model)
        agent = await repo.create_agent(
            self.session,
            name=data.name, type=data.type, description=data.description,
            model=data.model, config=data.config, enabled=data.enabled,
        )
        if data.tool_ids:
            await repo.set_agent_tools(self.session, agent.id, data.tool_ids)
        await self.session.commit()
        return await self.get_detail(agent.id)

    async def update(self, agent_id: uuid.UUID, data: AgentUpdate) -> AgentDetail:
        await self._require(agent_id)
        self._validate_model(data.model)
        fields = data.model_dump(exclude_unset=True, exclude={"tool_ids"})
        if fields:
            await repo.update_agent(self.session, agent_id, **fields)
        if data.tool_ids is not None:
            await repo.set_agent_tools(self.session, agent_id, data.tool_ids)
        await self.session.commit()
        return await self.get_detail(agent_id)

    async def delete(self, agent_id: uuid.UUID) -> None:
        if not await repo.delete_agent(self.session, agent_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "agent not found")
        await self.session.commit()

    # ── spec resolution (used by the execution engine) ───────────────────────
    async def resolve_spec(self, agent: Agent) -> AgentSpec:
        # Canonical resolver lives in the runtime layer (shared with delegation).
        return await coordinator.resolve_spec(self.session, agent)

    # ── helpers ──────────────────────────────────────────────────────────────
    async def _require(self, agent_id: uuid.UUID) -> Agent:
        agent = await repo.get_agent(self.session, agent_id)
        if agent is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "agent not found")
        return agent

    @staticmethod
    def _validate_model(model: str | None) -> None:
        if model and model not in {m.id for m in MODEL_CATALOG}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown model '{model}'")

    @staticmethod
    def _to_out(agent: Agent, tool_count: int, last_run: AgentRun | None) -> AgentOut:
        return AgentOut(
            id=agent.id,
            name=agent.name,
            type=agent.type,
            status=agent.status.value,
            description=agent.description,
            model=agent.model,
            enabled=agent.enabled,
            config=agent.config or {},
            tool_count=tool_count,
            last_run=(
                RunSummary(
                    id=last_run.id, status=last_run.status.value, trigger=last_run.trigger,
                    started_at=last_run.started_at, ended_at=last_run.ended_at,
                )
                if last_run else None
            ),
            created_at=agent.created_at,
        )

    @staticmethod
    def list_models() -> list[ModelOut]:
        return [ModelOut(**m.__dict__) for m in MODEL_CATALOG]

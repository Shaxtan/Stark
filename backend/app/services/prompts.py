"""PromptService — versioned prompt management.

Creating a prompt always makes a new version of (agent, name); activating one
deactivates its siblings so exactly one version is active (enforced by the
``uq_prompts_active`` partial unique index).
"""
from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import agents as agents_repo
from app.repositories import prompts as repo
from app.schemas import PromptCreate, PromptOut


class PromptService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_agent(self, agent_id: uuid.UUID) -> list[PromptOut]:
        await self._require_agent(agent_id)
        rows = await repo.list_prompts(self.session, agent_id)
        return [PromptOut.model_validate(p) for p in rows]

    async def create(self, agent_id: uuid.UUID, data: PromptCreate) -> PromptOut:
        await self._require_agent(agent_id)
        version = await repo.next_version(self.session, agent_id, data.name)
        if data.activate:
            await repo.deactivate_siblings(self.session, agent_id, data.name)
        prompt = await repo.create_prompt(
            self.session,
            agent_id=agent_id, name=data.name, content=data.content,
            version=version, is_active=data.activate, description=data.description,
        )
        await self.session.commit()
        return PromptOut.model_validate(prompt)

    async def activate(self, prompt_id: uuid.UUID) -> PromptOut:
        prompt = await repo.get_prompt(self.session, prompt_id)
        if prompt is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "prompt not found")
        await repo.deactivate_siblings(self.session, prompt.agent_id, prompt.name)
        prompt.is_active = True
        await self.session.flush()
        await self.session.commit()
        return PromptOut.model_validate(prompt)

    async def _require_agent(self, agent_id: uuid.UUID) -> None:
        if await agents_repo.get_agent(self.session, agent_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "agent not found")

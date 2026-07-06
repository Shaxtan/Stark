"""ToolService — exposes the tool registry and syncs it into the ``tools`` table."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from agents.core.tooling import registry
from app.repositories import tools as repo
from app.schemas import ToolOut


class ToolService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_tools(self) -> list[ToolOut]:
        rows = await repo.list_tools(self.session)
        return [ToolOut.model_validate(t) for t in rows]

    async def sync_registry(self) -> int:
        """Upsert every in-process tool spec into the DB registry. Returns count."""
        specs = registry.all()
        for spec in specs:
            await repo.upsert_tool(
                self.session,
                name=spec.name,
                handler=spec.handler,
                description=spec.description,
                input_schema=spec.input_schema,
                side_effecting=spec.side_effecting,
            )
        await self.session.commit()
        return len(specs)

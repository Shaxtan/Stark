"""Tool registry data access — the ``tools`` table mirrors the in-process registry."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Tool


async def list_tools(session: AsyncSession) -> list[Tool]:
    stmt = select(Tool).order_by(Tool.name)
    return list((await session.execute(stmt)).scalars())


async def get_tool(session: AsyncSession, tool_id: uuid.UUID) -> Tool | None:
    return await session.get(Tool, tool_id)


async def get_tool_by_name(session: AsyncSession, name: str) -> Tool | None:
    stmt = select(Tool).where(Tool.name == name)
    return (await session.execute(stmt)).scalar_one_or_none()


async def tools_by_names(session: AsyncSession, names: list[str]) -> list[Tool]:
    if not names:
        return []
    stmt = select(Tool).where(Tool.name.in_(names))
    return list((await session.execute(stmt)).scalars())


async def upsert_tool(session: AsyncSession, *, name: str, **fields: Any) -> None:
    """Idempotently register a tool by name (keeps metadata in sync with code)."""
    stmt = (
        pg_insert(Tool)
        .values(name=name, **fields)
        .on_conflict_do_update(
            index_elements=["name"],
            set_={
                "handler": fields.get("handler"),
                "description": fields.get("description"),
                "input_schema": fields.get("input_schema"),
                "side_effecting": fields.get("side_effecting"),
            },
        )
    )
    await session.execute(stmt)

"""Approval reads (Repository layer)."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Approval
from shared.schemas import ApprovalStatus


async def get_approval(session: AsyncSession, approval_id: uuid.UUID) -> Approval | None:
    return await session.get(Approval, approval_id)


async def list_approvals(
    session: AsyncSession,
    *,
    status: ApprovalStatus | None = ApprovalStatus.PENDING,
    limit: int = 100,
) -> list[Approval]:
    stmt = select(Approval).order_by(Approval.created_at.desc()).limit(limit)
    if status is not None:
        stmt = stmt.where(Approval.status == status)
    return list((await session.execute(stmt)).scalars().all())

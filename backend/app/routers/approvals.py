"""Approvals router (HITL gate, H-11): list pending, decide.

On approve: verify the frozen ``payload_hash`` and execute ONLY that payload
exactly once (H-02, H-03); every decision writes a hash-chained audit entry
(H-04). Admin-gated (H-01); TOTP MFA enforcement is platform-deferred.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.deps import DbSession, require_role
from app.schemas import ApprovalDecisionRequest, ApprovalDecisionResponse, ApprovalOut
from app.services.approvals import ApprovalService
from db.models import User
from shared.schemas import ApprovalStatus

router = APIRouter()

#: Approvals authorize side-effecting actions — restrict to admins.
AdminUser = Annotated[User, Depends(require_role("admin"))]


@router.get("", response_model=list[ApprovalOut])
async def list_approvals(
    db: DbSession,
    _user: AdminUser,
    status: ApprovalStatus | None = ApprovalStatus.PENDING,
) -> list[ApprovalOut]:
    """List approvals (default: pending) with rationale, payload, risk, and status."""
    return await ApprovalService(db).list(status_filter=status)


@router.post("/{approval_id}/decide", response_model=ApprovalDecisionResponse)
async def decide_approval(
    approval_id: uuid.UUID,
    body: ApprovalDecisionRequest,
    db: DbSession,
    user: AdminUser,
) -> ApprovalDecisionResponse:
    """Approve (and execute the frozen action) or reject. Requires an admin user."""
    result = await ApprovalService(db).decide(
        approval_id, approve=(body.decision == "approve"), user=user, totp=body.totp
    )
    await db.commit()
    return result

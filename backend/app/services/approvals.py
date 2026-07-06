"""ApprovalService — list approvals and decide them (HITL tool gate, H-11).

On **approve**: verify the frozen payload still hashes (H-03), then execute it
**exactly once** through the in-process tool registry (H-02), surfacing the
execution in the originating run's log, and append a hash-chained audit entry
(H-04). On **reject**: record the decision + audit. Decisions are idempotent —
an already-decided approval is returned unchanged, never re-executed.

Execution lives here (not in the policy engine) so ``policy`` stays a leaf
domain; this layer is allowed to reach the agent tool registry.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from agents.core.tooling import ToolContext, registry
from app.authz import enforce_mfa
from app.repositories import approvals as repo
from app.schemas import ApprovalDecisionResponse, ApprovalOut
from db.models import AgentLog, Approval, User
from policy.engine import PolicyEngine
from shared.killswitch import is_paused
from shared.schemas import ApprovalStatus


class ApprovalService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.policy = PolicyEngine()

    async def list(
        self, *, status_filter: ApprovalStatus | None = ApprovalStatus.PENDING, limit: int = 100
    ) -> list[ApprovalOut]:
        rows = await repo.list_approvals(self.session, status=status_filter, limit=limit)
        return [ApprovalOut.model_validate(a) for a in rows]

    async def decide(
        self, approval_id: uuid.UUID, *, approve: bool, user: User, totp: str | None = None
    ) -> ApprovalDecisionResponse:
        # A decision is a privileged, MFA-gated action (H-21) — enforce the
        # second factor before we look at or mutate anything.
        enforce_mfa(user, totp)
        user_id = user.id

        approval = await repo.get_approval(self.session, approval_id)
        if approval is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "approval not found")

        # Idempotent: a decided approval is never re-decided or re-executed (H-02).
        if approval.status is not ApprovalStatus.PENDING:
            return ApprovalDecisionResponse(
                approval=ApprovalOut.model_validate(approval),
                executed=False, result=None,
                detail=f"already {approval.status.value}",
            )

        # Kill switch (H-21): while paused, refuse to fire the external action —
        # the approval stays pending until the system is resumed. (Rejecting is
        # always allowed; it takes no external action.)
        if approve and await is_paused():
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "system is paused (kill switch engaged) — external actions are blocked",
            )

        if not approve:
            approval.status = ApprovalStatus.REJECTED
            approval.decided_by = user_id
            approval.decided_at = datetime.now(timezone.utc)
            await self.policy.audit(
                self.session, actor=f"user:{user_id}", action="approval.rejected",
                target=approval.action_type, approval_id=approval.id,
            )
            return ApprovalDecisionResponse(
                approval=ApprovalOut.model_validate(approval),
                executed=False, result=None, detail="rejected",
            )

        # Approve → the frozen payload must be intact before we act (H-03).
        if not self.policy.verify(approval.action_payload, approval.payload_hash):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "payload hash mismatch — refusing to execute"
            )

        result, is_error = await self._execute_frozen(approval)
        approval.status = ApprovalStatus.APPROVED
        approval.decided_by = user_id
        approval.decided_at = datetime.now(timezone.utc)
        await self.policy.audit(
            self.session, actor=f"user:{user_id}", action="approval.approved_executed",
            target=approval.action_type,
            payload={"result": result, "is_error": is_error}, approval_id=approval.id,
        )
        return ApprovalDecisionResponse(
            approval=ApprovalOut.model_validate(approval),
            executed=True, result=result,
            detail="approved and executed" if not is_error else "approved; execution failed",
        )

    async def _execute_frozen(self, approval: Approval) -> tuple[dict, bool]:
        """Run the frozen tool call through the registry, logged to its run."""
        payload = approval.action_payload
        tool_name = str(payload.get("tool", ""))
        args = dict(payload.get("args") or {})
        run_id_raw = payload.get("run_id")

        tool = registry.get(tool_name)
        if tool is None:
            return {"error": f"tool not found in registry: {tool_name}"}, True

        run_id = uuid.UUID(run_id_raw) if run_id_raw else None

        async def emit(level: str, message: str, data: dict) -> None:
            # Surface the out-of-band execution in the originating run's console.
            if run_id is not None:
                self.session.add(
                    AgentLog(
                        run_id=run_id, agent_id=approval.agent_id,
                        level=level, node="approval", message=message, data=data,
                    )
                )

        ctx = ToolContext(
            session=self.session,
            run_id=run_id or uuid.uuid4(),  # tools don't read run_id; logging is guarded above
            agent_id=approval.agent_id,
            emit=emit,
        )
        await emit(
            "info", f"approved: executing {tool_name}",
            {"args": args, "approval_id": str(approval.id)},
        )
        try:
            out = await tool.fn(args, ctx)
        except Exception as exc:
            await emit("error", f"approved tool {tool_name} failed", {"error": str(exc)})
            return {"error": f"{type(exc).__name__}: {exc}"}, True
        await emit("info", f"approved tool {tool_name} ok", {"keys": list(out)})
        return out, False

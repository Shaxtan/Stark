"""Policy engine — classify a proposed action; gate side-effects (MVP §9, H-11).

The single governance chokepoint for tool execution:

  - Every **side-effecting** tool call is classified before it runs (H-11).
  - ``auto``     → allowed inline; recorded in the hash-chained audit log (H-04).
  - ``approve``  → the action is **frozen** into an ``approvals`` row with a
                   ``payload_hash`` (H-03), an ``approvals.pending`` event is
                   published, and the tool does **not** run inline. A human
                   later approves and the frozen payload is executed exactly once.
  - ``deny``     → blocked; recorded in the audit log.

Non-side-effecting (read/analyze) tools are allowed without an audit row.

This module owns *governance* only — classification, freezing/hashing, the
approvals lifecycle, and the audit chain. It never imports the tool registry or
runs tools; execution of an approved payload is performed by the app layer
(``ApprovalService``), which injects the registry. That keeps ``policy`` a leaf
domain depending only on ``db`` and ``shared``.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Approval, AuditLog
from policy.rules import classify
from shared.schemas import ApprovalStatus, RiskLevel


def _canonical(payload: dict[str, Any]) -> str:
    """Stable, order-independent JSON encoding for hashing (H-03/H-04)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def _sha256(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
    return h.hexdigest()


@dataclass(frozen=True)
class GateDecision:
    """The ruling for one proposed tool call."""

    ruling: RiskLevel
    allowed: bool  # True only when the tool may run inline now
    reason: str
    approval_id: uuid.UUID | None = None


class PolicyEngine:
    """Classifies tool invocations and gates side-effects (H-11, H-03, H-04)."""

    # ── classification ────────────────────────────────────────────────────────
    def classify(self, tool_name: str, side_effecting: bool) -> RiskLevel:
        return classify(tool_name, side_effecting)

    # ── frozen payloads (H-03) ────────────────────────────────────────────────
    def freeze(self, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """Return a canonical JSON-safe copy of ``payload`` and its hash."""
        canonical = _canonical(payload)
        return json.loads(canonical), _sha256(canonical)

    def verify(self, action_payload: dict[str, Any], payload_hash: str | None) -> bool:
        """True iff ``action_payload`` still hashes to its recorded ``payload_hash``."""
        return payload_hash is not None and _sha256(_canonical(action_payload)) == payload_hash

    # ── audit chain (H-04) ────────────────────────────────────────────────────
    async def audit(
        self,
        session: AsyncSession,
        *,
        actor: str,
        action: str,
        target: str | None = None,
        payload: dict[str, Any] | None = None,
        approval_id: uuid.UUID | None = None,
    ) -> AuditLog:
        """Append a tamper-evident audit entry chained to the previous one."""
        prev = (
            await session.execute(
                select(AuditLog.entry_hash).order_by(AuditLog.created_at.desc()).limit(1)
            )
        ).scalar_one_or_none()
        body = _canonical(
            {"actor": actor, "action": action, "target": target, "payload": payload or {}}
        )
        entry = AuditLog(
            actor=actor,
            action=action,
            target=target,
            payload=payload or {},
            approval_id=approval_id,
            prev_hash=prev,
            entry_hash=_sha256(prev or "", body),
        )
        session.add(entry)
        return entry

    # ── the gate (H-11) ───────────────────────────────────────────────────────
    async def gate(
        self,
        session: AsyncSession,
        *,
        agent_id: uuid.UUID | None,
        run_id: uuid.UUID,
        agent_name: str,
        tool_name: str,
        side_effecting: bool,
        args: dict[str, Any],
        rationale: str | None = None,
    ) -> GateDecision:
        """Classify and gate a proposed tool call. Side-effecting only."""
        if not side_effecting:
            return GateDecision(RiskLevel.AUTO, allowed=True, reason="non-side-effecting")

        ruling = self.classify(tool_name, side_effecting)
        actor = f"agent:{agent_name}"
        payload = {"args": args, "run_id": str(run_id)}

        if ruling is RiskLevel.AUTO:
            await self.audit(
                session, actor=actor, action=f"tool.auto:{tool_name}",
                target=tool_name, payload=payload,
            )
            return GateDecision(ruling, allowed=True, reason="auto-allowed")

        if ruling is RiskLevel.DENY:
            await self.audit(
                session, actor=actor, action=f"tool.denied:{tool_name}",
                target=tool_name, payload=payload,
            )
            return GateDecision(ruling, allowed=False, reason="denied by policy")

        # APPROVE — cannot create an approval without an owning agent.
        if agent_id is None:
            await self.audit(
                session, actor=actor, action=f"tool.denied:{tool_name}",
                target=tool_name, payload={**payload, "reason": "no agent context"},
            )
            return GateDecision(
                RiskLevel.DENY, allowed=False, reason="cannot gate without agent context"
            )

        frozen, payload_hash = self.freeze(
            {"tool": tool_name, "args": args, "run_id": str(run_id), "agent_name": agent_name}
        )
        approval = Approval(
            agent_id=agent_id,
            action_type=f"tool:{tool_name}",
            action_payload=frozen,
            payload_hash=payload_hash,
            risk=ruling,
            status=ApprovalStatus.PENDING,
            rationale=rationale or f"agent '{agent_name}' requested tool '{tool_name}'",
        )
        session.add(approval)
        await session.flush()  # populate approval.id
        await self.audit(
            session, actor=actor, action=f"tool.approval_requested:{tool_name}",
            target=tool_name, payload=payload, approval_id=approval.id,
        )
        await _publish_pending(agent_name, approval)
        return GateDecision(ruling, allowed=False, reason="approval required", approval_id=approval.id)


async def _publish_pending(agent_name: str, approval: Approval) -> None:
    """Best-effort ``approvals.pending`` bus event (never breaks the run)."""
    from bus.notify import publish_event

    await publish_event(
        f"agent:{agent_name}",
        "approvals.pending",
        {
            "approval_id": str(approval.id),
            "risk": approval.risk.value,
            "action": approval.action_type,
        },
    )

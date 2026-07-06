"""SystemService — global kill switch (H-21).

Engaging the switch flips one shared Redis flag (``shared.killswitch``) that every
execution path already consults on its hot path — the Execution Engine, the
trigger service, scheduled jobs, and approval execution all refuse to act while
paused. Each transition is MFA-gated (reusing ``authz.enforce_mfa``) and written
to the hash-chained ``audit_log`` (reusing ``PolicyEngine.audit``), which is the
durable source of truth the API re-primes the flag from on startup. No new
governance, storage, or engine — just a governed on/off flag over existing parts.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz import enforce_mfa
from app.schemas import SystemStatus
from bus.notify import publish_event
from db.models import AuditLog, User
from policy.engine import PolicyEngine
from shared.killswitch import is_paused, set_paused

_KILL = "system.kill"
_RESUME = "system.resume"


class SystemService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.policy = PolicyEngine()

    async def status(self) -> SystemStatus:
        paused = await is_paused()
        return SystemStatus(paused=paused, detail="paused (kill switch engaged)" if paused else "running")

    async def kill(self, *, user: User, totp: str | None, reason: str | None) -> SystemStatus:
        """Engage the kill switch — halt all execution and external actions."""
        enforce_mfa(user, totp)
        await set_paused(True)
        await self.policy.audit(
            self.session, actor=f"user:{user.id}", action=_KILL,
            target="system", payload={"reason": reason},
        )
        await self.session.commit()
        await publish_event(
            "system", "system.paused", {"by": str(user.id), "reason": reason}, domain="system"
        )
        return SystemStatus(paused=True, detail=reason or "kill switch engaged")

    async def resume(self, *, user: User, totp: str | None) -> SystemStatus:
        """Release the kill switch — resume normal operation."""
        enforce_mfa(user, totp)
        await set_paused(False)
        await self.policy.audit(
            self.session, actor=f"user:{user.id}", action=_RESUME, target="system",
        )
        await self.session.commit()
        await publish_event("system", "system.resumed", {"by": str(user.id)}, domain="system")
        return SystemStatus(paused=False, detail="running")


async def restore_pause_state() -> None:
    """Re-prime the Redis flag from the durable audit log on API startup.

    Defense-in-depth: if Redis was flushed/restarted while paused, the last
    kill/resume audit entry is authoritative, so a kill survives a Redis bounce."""
    from db.session import session_scope

    try:
        async with session_scope() as s:
            last = (
                await s.execute(
                    select(AuditLog.action)
                    .where(AuditLog.action.in_([_KILL, _RESUME]))
                    .order_by(AuditLog.created_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        await set_paused(last == _KILL)
    except Exception:
        # Never block startup on state restore; default is running (fail open).
        pass

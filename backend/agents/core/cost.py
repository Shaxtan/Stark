"""Pre-flight cost reservation against the daily spend cap (H-22).

Before a run executes, the engine reserves an *upper-bound* estimate of its LLM
cost as a ``cost_ledger`` row with ``reserved=True``. Reservations and actual
spend both count toward the rolling daily cap, so a run that would breach the cap
is refused before it can spend. After the run, the reservation is reconciled to
the **actual** cost (``reserved=False``) — or released (cost 0) if the run spent
nothing — so the cap reflects real usage.

Reservations are excluded from "actual spend" reporting (the dashboard already
sums only ``reserved=False`` rows) but included in the cap check here.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import CostLedger
from llm import estimate_cost


class CostCapExceeded(RuntimeError):
    """Raised when reserving a run's estimated cost would breach the daily cap."""


def _day_start_utc() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


class CostGuard:
    """Reserves and reconciles run cost against the daily cap."""

    def __init__(self, daily_cap_usd: float | Decimal) -> None:
        self.cap = Decimal(str(daily_cap_usd))

    def estimate(self, model: str | None, max_tokens: int, max_iterations: int) -> Decimal:
        """Upper-bound cost estimate for a run. Zero when no LLM model is used.

        Heuristic: an agentic loop may emit up to ``max_tokens`` per turn across
        ``max_iterations`` turns, with input of comparable size as history
        accumulates. Reconciliation corrects this to actual cost post-run, so the
        estimate only needs to be a safe ceiling — not exact.
        """
        if not model:
            return Decimal("0")
        est_out = max_tokens * max(1, max_iterations)
        est_in = est_out  # rough upper bound; reconciled to actual after the run
        return estimate_cost(model, est_in, est_out)

    async def committed_today(self, session: AsyncSession) -> Decimal:
        """Total committed today = actual spend + outstanding reservations (UTC day)."""
        total = (
            await session.execute(
                select(func.coalesce(func.sum(CostLedger.cost_usd), 0)).where(
                    CostLedger.created_at >= _day_start_utc()
                )
            )
        ).scalar_one()
        return Decimal(str(total))

    async def reserve(
        self,
        session: AsyncSession,
        *,
        agent_id: uuid.UUID | None,
        run_id: uuid.UUID,
        model: str | None,
        amount: Decimal,
    ) -> bool:
        """Reserve ``amount`` if it fits under the cap. Returns False if it does not.

        Only call with ``amount > 0`` (a zero-cost run needs no reservation).
        """
        if amount <= 0:
            return False
        committed = await self.committed_today(session)
        if committed + amount > self.cap:
            return False
        session.add(
            CostLedger(
                agent_id=agent_id, run_id=run_id, model=model,
                tokens_in=0, tokens_out=0, cost_usd=amount, reserved=True,
            )
        )
        await session.flush()
        return True

    async def reconcile(
        self,
        session: AsyncSession,
        *,
        agent_id: uuid.UUID | None,
        run_id: uuid.UUID,
        model: str | None,
        tokens_in: int,
        tokens_out: int,
        cost: Decimal,
    ) -> None:
        """Convert this run's reservation to actual cost (releasing the surplus).

        If no reservation exists (a zero-estimate / deterministic run), record the
        actual cost as a fresh committed row — preserving prior behavior.
        """
        reservation = (
            await session.execute(
                select(CostLedger)
                .where(CostLedger.run_id == run_id, CostLedger.reserved.is_(True))
                .limit(1)
            )
        ).scalar_one_or_none()
        if reservation is not None:
            reservation.reserved = False
            reservation.model = model
            reservation.tokens_in = tokens_in
            reservation.tokens_out = tokens_out
            reservation.cost_usd = cost
            return
        if cost > 0 or tokens_in or tokens_out:
            session.add(
                CostLedger(
                    agent_id=agent_id, run_id=run_id, model=model,
                    tokens_in=tokens_in, tokens_out=tokens_out, cost_usd=cost, reserved=False,
                )
            )

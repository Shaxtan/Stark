"""Pre-flight cost reservation regression tests (H-22).

Unit tests of CostGuard's estimate and reserve/reconcile branching against a
small in-memory session stand-in. SQL filtering is exercised separately by the
live integration check; here we assert the guard's decisions.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from agents.core.cost import CostGuard
from db.models import CostLedger
from llm import estimate_cost


class _Result:
    def __init__(self, total: Decimal, reserved_row: CostLedger | None):
        self._total = total
        self._reserved = reserved_row

    def scalar_one(self):
        return self._total

    def scalar_one_or_none(self):
        return self._reserved


class FakeSession:
    def __init__(self) -> None:
        self.rows: list[CostLedger] = []

    def add(self, obj: CostLedger) -> None:
        self.rows.append(obj)

    async def flush(self) -> None:
        for r in self.rows:
            if getattr(r, "id", None) is None:
                r.id = uuid.uuid4()

    async def execute(self, _stmt):
        total = sum((r.cost_usd for r in self.rows), Decimal("0"))
        reserved = next((r for r in self.rows if r.reserved), None)
        return _Result(total, reserved)


def test_estimate_zero_without_model():
    guard = CostGuard(10.0)
    assert guard.estimate(None, 1024, 6) == Decimal("0")


def test_estimate_matches_catalog():
    guard = CostGuard(10.0)
    est = guard.estimate("claude-opus-4-8", 1000, 3)
    # est_out = 1000*3 = 3000, est_in = 3000
    assert est == estimate_cost("claude-opus-4-8", 3000, 3000)
    assert est > 0


async def test_reserve_under_cap_inserts_reservation():
    guard = CostGuard(10.0)
    sess = FakeSession()
    ok = await guard.reserve(
        sess, agent_id=uuid.uuid4(), run_id=uuid.uuid4(),
        model="claude-opus-4-8", amount=Decimal("1.00"),
    )
    assert ok is True
    assert len(sess.rows) == 1 and sess.rows[0].reserved is True
    assert sess.rows[0].cost_usd == Decimal("1.00")


async def test_reserve_over_cap_denied():
    guard = CostGuard(Decimal("2.00"))
    sess = FakeSession()
    # already committed 1.50 today
    sess.rows.append(CostLedger(cost_usd=Decimal("1.50"), reserved=False, tokens_in=0, tokens_out=0))
    ok = await guard.reserve(
        sess, agent_id=uuid.uuid4(), run_id=uuid.uuid4(),
        model="claude-opus-4-8", amount=Decimal("1.00"),  # 1.50 + 1.00 > 2.00
    )
    assert ok is False
    assert len(sess.rows) == 1  # no reservation added


async def test_reconcile_converts_reservation_to_actual():
    guard = CostGuard(10.0)
    sess = FakeSession()
    run_id = uuid.uuid4()
    sess.rows.append(
        CostLedger(run_id=run_id, cost_usd=Decimal("3.00"), reserved=True, tokens_in=0, tokens_out=0)
    )
    await guard.reconcile(
        sess, agent_id=uuid.uuid4(), run_id=run_id, model="claude-opus-4-8",
        tokens_in=100, tokens_out=50, cost=Decimal("0.0012"),
    )
    row = sess.rows[0]
    assert row.reserved is False
    assert row.cost_usd == Decimal("0.0012")  # surplus released
    assert row.tokens_in == 100 and row.tokens_out == 50


async def test_reconcile_records_actual_when_unreserved():
    guard = CostGuard(10.0)
    sess = FakeSession()
    run_id = uuid.uuid4()
    await guard.reconcile(
        sess, agent_id=uuid.uuid4(), run_id=run_id, model="claude-opus-4-8",
        tokens_in=10, tokens_out=5, cost=Decimal("0.0002"),
    )
    assert len(sess.rows) == 1 and sess.rows[0].reserved is False

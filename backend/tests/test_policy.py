"""Policy engine regression tests (H-11, H-03, H-04).

Pure-logic tests — no DB or app import required. A tiny in-memory session
stands in for the audit-chain / approval persistence so the governance rules,
payload freezing/verification, and hash chaining can be asserted directly.
"""
from __future__ import annotations

import uuid

import pytest

from db.models import Approval, AuditLog
from policy.engine import PolicyEngine
from shared.schemas import ApprovalStatus, RiskLevel


class _Result:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class FakeSession:
    """Minimal AsyncSession stand-in: records added rows; serves the
    'latest audit entry_hash' query from insertion order."""

    def __init__(self) -> None:
        self.added: list = []

    def add(self, obj) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        for obj in self.added:
            if isinstance(obj, Approval) and getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()

    async def execute(self, _stmt):
        hashes = [o.entry_hash for o in self.added if isinstance(o, AuditLog)]
        return _Result(hashes[-1] if hashes else None)

    def approvals(self) -> list[Approval]:
        return [o for o in self.added if isinstance(o, Approval)]


@pytest.fixture(autouse=True)
def _silence_bus(monkeypatch):
    """The gate publishes a best-effort bus event; no-op it in tests."""
    import bus.notify

    async def _noop(*_a, **_k):
        return None

    monkeypatch.setattr(bus.notify, "publish_event", _noop)


def test_classify_rulings():
    eng = PolicyEngine()
    assert eng.classify("kb_search", side_effecting=False) is RiskLevel.AUTO
    assert eng.classify("http_get", side_effecting=True) is RiskLevel.APPROVE
    # unlisted side-effecting tool defaults to APPROVE (conservative)
    assert eng.classify("send_sms", side_effecting=True) is RiskLevel.APPROVE


def test_freeze_and_verify_detects_tampering():
    eng = PolicyEngine()
    frozen, payload_hash = eng.freeze({"tool": "http_get", "args": {"url": "http://x"}})
    assert eng.verify(frozen, payload_hash) is True
    tampered = {**frozen, "args": {"url": "http://evil"}}
    assert eng.verify(tampered, payload_hash) is False
    assert eng.verify(frozen, None) is False


async def test_audit_chain_links_entries():
    eng = PolicyEngine()
    sess = FakeSession()
    a1 = await eng.audit(sess, actor="agent:X", action="tool.auto:kb", payload={"k": 1})
    a2 = await eng.audit(sess, actor="agent:X", action="tool.auto:kb2", payload={"k": 2})
    assert a1.prev_hash is None
    assert a2.prev_hash == a1.entry_hash
    assert a1.entry_hash != a2.entry_hash


async def test_gate_allows_read_without_approval():
    eng = PolicyEngine()
    sess = FakeSession()
    decision = await eng.gate(
        sess, agent_id=uuid.uuid4(), run_id=uuid.uuid4(), agent_name="X",
        tool_name="kb_search", side_effecting=False, args={"query": "hi"},
    )
    assert decision.allowed is True
    assert decision.ruling is RiskLevel.AUTO
    assert sess.approvals() == []


async def test_gate_freezes_side_effecting_into_pending_approval():
    eng = PolicyEngine()
    sess = FakeSession()
    decision = await eng.gate(
        sess, agent_id=uuid.uuid4(), run_id=uuid.uuid4(), agent_name="Fetcher",
        tool_name="http_get", side_effecting=True, args={"url": "http://x"},
    )
    assert decision.allowed is False
    assert decision.ruling is RiskLevel.APPROVE
    assert decision.approval_id is not None

    approval = sess.approvals()[0]
    assert approval.status is ApprovalStatus.PENDING
    assert approval.action_type == "tool:http_get"
    assert eng.verify(approval.action_payload, approval.payload_hash) is True


async def test_gate_without_agent_context_denies():
    eng = PolicyEngine()
    sess = FakeSession()
    decision = await eng.gate(
        sess, agent_id=None, run_id=uuid.uuid4(), agent_name="X",
        tool_name="http_get", side_effecting=True, args={},
    )
    assert decision.allowed is False
    assert decision.ruling is RiskLevel.DENY
    assert sess.approvals() == []

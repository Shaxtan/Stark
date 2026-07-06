"""Gmail integration tests (Phase 7) — registration, gating, graceful degrade.

Infra-free: no network, no DB. Verifies the tools are registered with the correct
policy classification (writes gated, reads AUTO) and that they degrade honestly
(structured "not connected") when no credentials are configured — never a mock.
"""
from __future__ import annotations

import asyncio

from agents.core.tooling import ToolContext, registry

_WRITE = ["gmail_send", "gmail_reply", "gmail_create_draft", "gmail_add_label"]
_READ = ["gmail_read_inbox", "gmail_search", "gmail_get_message"]


def test_gmail_tools_registered_with_correct_gating():
    for name in _WRITE:
        spec = registry.get(name)
        assert spec is not None, f"{name} not registered"
        assert spec.side_effecting is True, f"{name} must be side-effecting (approval-gated)"
    for name in _READ:
        spec = registry.get(name)
        assert spec is not None, f"{name} not registered"
        assert spec.side_effecting is False, f"{name} should be AUTO (read)"


def test_gmail_client_unavailable_without_creds():
    from integrations.gmail import GmailClient

    from shared.config import Settings

    client = GmailClient(Settings(gmail_client_id="", gmail_client_secret="", gmail_refresh_token=""))
    assert client.available is False


def test_gmail_send_degrades_honestly_when_not_connected():
    async def noop(*a, **k):
        return None

    ctx = ToolContext(session=None, run_id=None, agent_id=None, emit=noop)  # type: ignore[arg-type]
    spec = registry.get("gmail_send")
    assert spec is not None
    out = asyncio.run(spec.fn({"to": "x@example.com", "subject": "hi", "body": "b"}, ctx))
    # Honest structured failure — NOT a fake success.
    assert out.get("connected") is False
    assert "not connected" in out.get("error", "").lower()
    assert out.get("sent") is not True


def test_default_risk_rule_gates_side_effecting():
    from policy.rules import classify
    from shared.schemas import RiskLevel

    assert classify("gmail_send", side_effecting=True) is RiskLevel.APPROVE
    assert classify("gmail_read_inbox", side_effecting=False) is RiskLevel.AUTO

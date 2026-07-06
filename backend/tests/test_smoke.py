"""Smoke tests — verify the app and router wiring import cleanly.

Phase-1 test suite will add: golden-trace tests for the CEO planner and the
approval flow (H-32), idempotency/exactly-once tests (H-02), prompt-injection
probe (H-08), and a restore-drill check (H-30).
"""
from __future__ import annotations


def test_app_imports():
    """The FastAPI app constructs and registers all routers."""
    from app.main import app
    assert app.title == "STARK Control Plane"


def test_expected_routes_registered():
    """Core API routes are wired (contracts present even if unimplemented)."""
    from app.main import app
    paths = {route.path for route in app.routes}
    assert any(p.startswith("/api/v1/goals") for p in paths)
    assert any(p.startswith("/api/v1/approvals") for p in paths)
    assert any(p.startswith("/api/v1/system") for p in paths)

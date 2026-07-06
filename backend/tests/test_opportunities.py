"""Opportunity tracking (Phase 4 M4) tests.

* **Registration / wiring (infra-free):** the 5 opportunity tools register, are
  AUTO (not gated), and the Career agent is configured with them. Status
  validation is pure.
* **Repository + service CRUD (integration):** real Postgres, auto-skipped when
  the stack is down (mirrors test_memory / test_career).
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from app.repositories import opportunities as repo
from app.services.opportunities import OpportunityService, validate_status
from app.schemas import OpportunityCreate, OpportunityStatusUpdate, OpportunityUpdate
from agents.core.tooling import registry
from db.session import session_scope
from shared.schemas import OpportunityStatus

_OPP_TOOLS = [
    "save_opportunity", "list_opportunities", "search_opportunities",
    "get_opportunity", "update_opportunity_status",
]


# ── Registration / wiring (no infra) ─────────────────────────────────────────
def test_opportunity_tools_registered_and_auto():
    for name in _OPP_TOOLS:
        spec = registry.get(name)
        assert spec is not None, f"{name} not registered"
        # Internal reads/writes are AUTO (not external-facing → not policy-gated).
        assert spec.side_effecting is False, f"{name} should be AUTO"


def test_career_agent_has_opportunity_tools():
    from scripts.seed_agents import AGENTS

    career = next(a for a in AGENTS if a["name"] == "career")
    assert set(_OPP_TOOLS) <= set(career["tools"])


def test_status_validation_is_centralised():
    assert validate_status("Applied") == "applied"  # normalised
    with pytest.raises(Exception):
        validate_status("bogus")
    assert {"discovered", "applied", "offer"} <= {s.value for s in OpportunityStatus}


# ── Repository + Service CRUD (real DB; auto-skips) ──────────────────────────
async def _db_ready() -> bool:
    try:
        async with session_scope() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.fixture
async def require_db():
    if not await _db_ready():
        pytest.skip("PostgreSQL not reachable; bring the stack up and run migrations")


async def test_repository_crud_and_dedup(require_db):
    marker = uuid.uuid4().hex[:8]
    url = f"https://example.com/{marker}"
    async with session_scope() as session:
        opp = await repo.create_opportunity(
            session, title=f"Engineer {marker}", company="Acme", url=url,
            status="discovered", relevance_score=0.7,
        )
        assert opp.id is not None
        # dedup lookup
        assert (await repo.get_by_url(session, url)).id == opp.id
        # list filter by status
        listed = await repo.list_opportunities(session, status="discovered", limit=100)
        assert any(o.id == opp.id for o in listed)
        # search by company
        found = await repo.search_opportunities(session, "Acme", limit=100)
        assert any(o.id == opp.id for o in found)
        # update status
        await repo.update_opportunity(session, opp, status="applied")
        assert (await repo.get_opportunity(session, opp.id)).status == "applied"
        await session.rollback()  # don't pollute the dev DB


async def test_service_create_is_idempotent_on_url_and_validates(require_db):
    marker = uuid.uuid4().hex[:8]
    url = f"https://example.com/svc-{marker}"
    async with session_scope() as session:
        svc = OpportunityService(session)
        a = await svc.create(OpportunityCreate(title=f"Role {marker}", url=url))
        b = await svc.create(OpportunityCreate(title="Different title same url", url=url))
        assert a.id == b.id  # idempotent on url
        # status update goes through validation
        updated = await svc.update_status(a.id, OpportunityStatusUpdate(status="interviewing"))
        assert updated.status == "interviewing"
        with pytest.raises(Exception):
            await svc.update(a.id, OpportunityUpdate(status="nonsense"))
        # cleanup
        await session.execute(text("DELETE FROM opportunities WHERE id = :i"), {"i": str(a.id)})
        await session.commit()

"""Career agent M0 tests.

Two layers:

* **Registration (infra-free):** the four Career lookup tools self-register into
  the shared platform registry, are all read-only, and the seeded ``career`` agent
  is configured to use exactly them. No DB/LLM needed.
* **Tool behaviour (integration):** each lookup reads the operator's existing
  stores (kb/facts/goals/episodes) and degrades gracefully when empty. Uses the
  real Postgres, auto-skipping when the stack isn't up (mirrors test_memory.py).
"""
from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy import text

from agents.core.tooling import ToolContext, registry
from db.models import EMBEDDING_DIM, Fact, Goal, KBChunk, KBDocument
from db.session import session_scope
from shared.schemas import GoalStatus

# M0 lookups + M2 (resume_sections) + M3 (skill_match).
_CAREER_TOOLS = [
    "resume_lookup", "resume_sections", "skills_lookup", "skill_match",
    "profile_lookup", "memory_lookup",
]


# ── Registration (no infra) ──────────────────────────────────────────────────
def test_career_tools_registered_and_read_only():
    for name in _CAREER_TOOLS:
        spec = registry.get(name)
        assert spec is not None, f"{name} not registered in the shared tool registry"
        assert spec.side_effecting is False, f"{name} must be read-only (policy AUTO)"


def test_resume_section_parsing_is_deterministic():
    """M2: section splitter is pure and groups headings without an LLM."""
    from agents.career.tools import _split_sections

    text = (
        "AMIT KAMBOJ — Senior Engineer\n"
        "Summary: Eight years of backend work.\n"
        "Experience: Senior Engineer at Acme.\n"
        "Skills: Python, FastAPI, PostgreSQL.\n"
        "Education: B.Tech Computer Science."
    )
    sections = _split_sections(text)
    assert "header" in sections and "KAMBOJ" in sections["header"]
    assert "summary" in sections and "Eight years" in sections["summary"]
    assert {"experience", "skills", "education"} <= set(sections)


def test_skill_gap_computation_is_deterministic():
    """M3: gap = pure set-difference of required vs (skills ∪ résumé), no LLM."""
    from agents.career.tools import _compute_gap

    gap = _compute_gap(
        required=["Python", "Kubernetes", "AWS"],
        skill_texts=["Python — expert", "FastAPI and async services"],
    )
    assert gap["have"] == ["Python"]             # only curated skills count
    assert gap["missing"] == ["Kubernetes", "AWS"]
    assert gap["required_count"] == 3
    assert gap["coverage_pct"] == pytest.approx(33.3, abs=0.1)
    # empty required → no division by zero
    assert _compute_gap([], [])["coverage_pct"] == 0.0
    # word-boundary: "Java" must not match "JavaScript"
    jb = _compute_gap(required=["Java"], skill_texts=["JavaScript, TypeScript"])
    assert jb["missing"] == ["Java"] and jb["have"] == []


def test_seeded_career_agent_has_the_lookup_tools():
    from scripts.seed_agents import AGENTS

    career = next(a for a in AGENTS if a["name"] == "career")
    # The M0–M3 lookup/analysis tools must all be present (M4 adds more on top).
    assert set(_CAREER_TOOLS) <= set(career["tools"])
    assert career["model"] == "claude-sonnet-4-6"  # provider-agnostic catalog model


# ── Integration (real DB; auto-skips without the stack) ──────────────────────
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


def _ctx(session: Any, agent_id: uuid.UUID | None) -> ToolContext:
    async def _emit(level: str, message: str, data: dict[str, Any]) -> None:
        return None

    return ToolContext(session=session, run_id=uuid.uuid4(), agent_id=agent_id, emit=_emit)


def _fn(name: str) -> Callable[[dict[str, Any], ToolContext], Awaitable[dict[str, Any]]]:
    spec = registry.get(name)
    assert spec is not None
    return spec.fn


async def test_lookups_degrade_gracefully_when_empty(require_db):
    """With no career data present, every lookup returns a clean empty result, not an error."""
    async with session_scope() as session:
        ctx = _ctx(session, agent_id=None)
        resume = await _fn("resume_lookup")({}, ctx)
        assert resume["found"] in (True, False)  # depends on whether sample data is seeded
        skills = await _fn("skills_lookup")({}, ctx)
        assert "skills" in skills and isinstance(skills["skills"], list)
        profile = await _fn("profile_lookup")({}, ctx)
        assert "profile" in profile and "goals" in profile
        memory = await _fn("memory_lookup")({"query": "career"}, ctx)
        assert "episodes" in memory and "semantic_available" in memory


async def test_lookups_read_seeded_data(require_db):
    """Seed résumé/skills/profile/goal into the existing stores, then read them back."""
    marker = uuid.uuid4().hex[:8]
    async with session_scope() as session:
        user = (await session.execute(text("SELECT id FROM users LIMIT 1"))).first()
        # Résumé (kb_documents + kb_chunks)
        doc = KBDocument(title=f"resume-{marker}", source="test", doc_type="resume", meta={})
        session.add(doc)
        await session.flush()
        session.add(
            KBChunk(document_id=doc.id, chunk_index=0,
                    content=f"Senior engineer résumé {marker}", embedding=[0.0] * EMBEDDING_DIM)
        )
        # Skill + profile facts
        session.add(Fact(subject="skill", content=f"Python {marker}", confidence=0.9,
                         embedding=[0.0] * EMBEDDING_DIM))
        session.add(Fact(subject="profile", content=f"profile fact {marker}", confidence=0.8,
                         embedding=[0.0] * EMBEDDING_DIM))
        # Goal (needs a user)
        if user is not None:
            session.add(Goal(user_id=user[0], title=f"goal-{marker}", description="d",
                             status=GoalStatus.OPEN.value, source="test", priority=3))
        await session.flush()

        ctx = _ctx(session, agent_id=None)
        resume = await _fn("resume_lookup")({}, ctx)
        assert resume["found"] is True and marker in resume["content"]

        skills = await _fn("skills_lookup")({}, ctx)
        assert any(marker in s["skill"] for s in skills["skills"])

        profile = await _fn("profile_lookup")({}, ctx)
        assert any(marker in p for p in profile["profile"])
        if user is not None:
            assert any(marker in g["title"] for g in profile["goals"])

        # roll back the test rows — don't pollute the dev DB
        await session.rollback()

"""Integration tests for the database + shared memory layer.

These exercise the real Postgres/pgvector and Redis services. They are skipped
automatically when those services are unreachable (e.g. CI without infra), so
the suite stays green locally without a stack running.

Run with the stack up and migrations applied:

    cd infrastructure && docker compose up -d postgres redis
    cd ../backend && alembic upgrade head
    pytest tests/test_memory.py -v
"""
from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import text

from db.session import session_scope
from memory import EpisodicMemory, ProceduralMemory, SemanticMemory, WorkingMemory
from shared.config import get_settings
from shared.redis import get_redis
from shared.schemas import EpisodeKind


# ── Deterministic fake embedder (test boundary only — not production code) ──
class FakeEmbedder:
    """Deterministic embedder: identical text → identical vector (distance 0)."""

    def __init__(self, dim: int) -> None:
        self._dim = dim

    @property
    def dimension(self) -> int:
        return self._dim

    def _vec(self, t: str) -> list[float]:
        out: list[float] = []
        counter = 0
        while len(out) < self._dim:
            digest = hashlib.sha256(f"{t}:{counter}".encode()).digest()
            for i in range(0, len(digest), 4):
                out.append(int.from_bytes(digest[i : i + 4], "big") / 2**32 - 0.5)
                if len(out) >= self._dim:
                    break
            counter += 1
        norm = sum(x * x for x in out) ** 0.5 or 1.0
        return [x / norm for x in out]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    async def embed_one(self, text: str) -> list[float]:
        return self._vec(text)


# ── Availability guards ─────────────────────────────────────────────────────
async def _db_ready() -> bool:
    try:
        async with session_scope() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _redis_ready() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:
        return False


@pytest.fixture
async def require_db():
    if not await _db_ready():
        pytest.skip("PostgreSQL not reachable; bring the stack up and run migrations")


@pytest.fixture
async def require_redis():
    if not await _redis_ready():
        pytest.skip("Redis not reachable; bring the stack up")


async def _seed_agent(session) -> uuid.UUID:
    """Insert a throwaway agent and return its id (episodes/facts reference it)."""
    row = await session.execute(
        text(
            "INSERT INTO agents (name, type) VALUES (:n, 'test') RETURNING id"
        ),
        {"n": f"test-{uuid.uuid4()}"},
    )
    return row.scalar_one()


# ── Episodic ────────────────────────────────────────────────────────────────
async def test_episodic_record_and_recent(require_db):
    async with session_scope() as session:
        agent_id = await _seed_agent(session)
        episodic = EpisodicMemory(session)

        ep = await episodic.record(
            kind=EpisodeKind.OBSERVATION,
            content="markets opened higher",
            agent_id=agent_id,
            importance=7,
        )
        assert ep.id is not None

        recent = await episodic.recent(agent_id=agent_id, limit=10)
        assert any(e.id == ep.id for e in recent)


async def test_episodic_rejects_bad_kind(require_db):
    async with session_scope() as session:
        episodic = EpisodicMemory(session)
        with pytest.raises(ValueError):
            await episodic.record(kind="nonsense", content="x")


async def test_episodic_high_importance_watermark(require_db):
    async with session_scope() as session:
        agent_id = await _seed_agent(session)
        episodic = EpisodicMemory(session)
        await episodic.record(kind="observation", content="low", agent_id=agent_id, importance=2)
        high = await episodic.record(
            kind="observation", content="high", agent_id=agent_id, importance=8
        )
        results = await episodic.high_importance_since(min_importance=6)
        assert any(e.id == high.id for e in results)
        assert all(e.importance >= 6 for e in results)


# ── Semantic (pgvector) ─────────────────────────────────────────────────────
async def test_semantic_add_and_retrieve(require_db):
    dim = get_settings().embedding_dim
    embedder = FakeEmbedder(dim)
    async with session_scope() as session:
        agent_id = await _seed_agent(session)
        episodic = EpisodicMemory(session)
        semantic = SemanticMemory(session, embedder)

        source = await episodic.record(
            kind="reflection", content="distilled", agent_id=agent_id, importance=9
        )
        unique = f"the capital of testland is {uuid.uuid4()}"
        await semantic.add_fact(content=unique, source_episode=source.id, subject="geo")
        await semantic.add_fact(content="an unrelated fact about weather", source_episode=source.id)

        hits = await semantic.retrieve(unique, k=3)
        assert hits, "expected at least one hit"
        assert hits[0].fact.content == unique  # exact match ranks first
        assert hits[0].score == pytest.approx(1.0, abs=1e-4)


async def test_semantic_requires_provenance(require_db):
    embedder = FakeEmbedder(get_settings().embedding_dim)
    async with session_scope() as session:
        semantic = SemanticMemory(session, embedder)
        with pytest.raises(TypeError):
            # source_episode is a required keyword argument (provenance, H-14)
            await semantic.add_fact(content="no provenance")  # type: ignore[call-arg]


# ── Procedural ──────────────────────────────────────────────────────────────
async def test_procedural_upsert_versions(require_db):
    name = f"playbook-{uuid.uuid4()}"
    async with session_scope() as session:
        proc = ProceduralMemory(session)
        v1 = await proc.upsert(name=name, steps={"steps": ["a"]})
        assert v1.version == 1
        v2 = await proc.upsert(name=name, steps={"steps": ["a", "b"]})
        assert v2.version == 2
        assert v2.steps == {"steps": ["a", "b"]}


# ── Working memory (Redis) ──────────────────────────────────────────────────
async def test_working_memory_roundtrip_and_clear(require_redis):
    wm = WorkingMemory(get_redis(), default_ttl_seconds=60)
    task_id = f"task-{uuid.uuid4()}"

    await wm.set(task_id, "note", "hello")
    await wm.set_json(task_id, "data", {"a": 1})

    assert await wm.get(task_id, "note") == "hello"
    assert await wm.get_json(task_id, "data") == {"a": 1}
    assert set(await wm.keys(task_id)) == {"note", "data"}

    removed = await wm.clear(task_id)
    assert removed == 2
    assert await wm.get(task_id, "note") is None

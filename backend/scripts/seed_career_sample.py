"""Seed sample career data so the Career agent (M0) has something to reason over.

Run after migrations + ``seed_agents``:  python -m scripts.seed_career_sample

This is **idempotent dev/sample data** — it only inserts into the platform's
existing stores (no new tables, no duplication of mechanism):

* a résumé as a ``kb_documents`` (doc_type='resume') + one ``kb_chunks`` row,
* skills as ``facts`` (subject='skill'),
* profile background as ``facts`` (subject='profile'),
* a couple of career ``goals`` for the first user.

Facts/chunks are written with a **zero embedding vector** so this seeder needs no
embedding endpoint; the Career lookups read by ``subject``/``doc_type`` (not by
similarity), so they work regardless. Real ingestion + embeddings belong to a
later milestone — this is purely to make the M0 end-to-end run demonstrable.
"""
from __future__ import annotations

import asyncio

from sqlalchemy import select

from db.models import EMBEDDING_DIM, Fact, Goal, KBChunk, KBDocument, User
from db.session import session_scope
from shared.schemas import GoalStatus

_ZERO_VEC = [0.0] * EMBEDDING_DIM

_RESUME_TITLE = "Operator Résumé (sample)"
_RESUME_TEXT = (
    "AMIT KAMBOJ — Senior Software Engineer\n"
    "Summary: 8 years building backend platforms and data systems in Python. "
    "Led a team of 4; shipped a high-throughput event pipeline.\n"
    "Experience: Senior Backend Engineer (2021–present) — FastAPI, PostgreSQL, "
    "Redis, async services, observability. Backend Engineer (2017–2021) — "
    "Django REST APIs, ETL, CI/CD.\n"
    "Skills: Python, FastAPI, PostgreSQL, Redis, Docker, system design, mentoring.\n"
    "Education: B.Tech, Computer Science.\n"
    "Notably absent: Kubernetes in production, cloud architecture certifications, "
    "people-management at scale, and ML/LLM systems experience."
)

_SKILLS = [
    ("Python — expert, primary language for 8 years", 0.95),
    ("FastAPI and async web services", 0.9),
    ("PostgreSQL and data modeling", 0.85),
    ("Redis (cache, queues, streams)", 0.8),
    ("Docker and containerized deployment", 0.75),
    ("System design for backend platforms", 0.8),
    ("Team mentoring and code review", 0.7),
]

_PROFILE = [
    "8 years of professional backend software engineering experience.",
    "Currently a Senior Backend Engineer; has led a small team (4 engineers).",
    "Strongest in Python service platforms; comfortable with data and infra.",
    "Limited production Kubernetes and cloud-architecture experience.",
    "No formal people-management title yet; wants to grow toward staff/lead.",
]

_GOALS = [
    ("Move into a Staff Engineer or Engineering Lead role within 12 months",
     "Grow from senior IC toward a staff/lead track at a product company."),
    ("Strengthen cloud and platform credentials",
     "Close the gap on Kubernetes and cloud architecture for senior platform roles."),
]


async def seed() -> None:
    async with session_scope() as session:
        user = (await session.execute(select(User).limit(1))).scalars().first()
        if user is None:
            print(
                "No user found — create one first "
                "(python -m scripts.create_user admin@stark.ai <pw> --role admin)."
            )
            return

        # 1. Résumé → kb_documents + kb_chunks (skip if a résumé already exists).
        existing_resume = (
            await session.execute(
                select(KBDocument).where(KBDocument.doc_type == "resume").limit(1)
            )
        ).scalars().first()
        if existing_resume is None:
            doc = KBDocument(
                title=_RESUME_TITLE, source="seed", doc_type="resume",
                meta={"seeded": True},
            )
            session.add(doc)
            await session.flush()
            session.add(
                KBChunk(
                    document_id=doc.id, chunk_index=0,
                    content=_RESUME_TEXT, embedding=_ZERO_VEC,
                )
            )

        # 2. Skills + profile → facts (skip rows that already exist by subject+content).
        async def _ensure_fact(subject: str, content: str, confidence: float) -> None:
            present = (
                await session.execute(
                    select(Fact.id).where(Fact.subject == subject, Fact.content == content).limit(1)
                )
            ).first()
            if present is None:
                session.add(
                    Fact(subject=subject, content=content, confidence=confidence, embedding=_ZERO_VEC)
                )

        for content, confidence in _SKILLS:
            await _ensure_fact("skill", content, confidence)
        for content in _PROFILE:
            await _ensure_fact("profile", content, 0.8)

        # 3. Career goals (skip by title for this user).
        for title, description in _GOALS:
            present = (
                await session.execute(
                    select(Goal.id).where(Goal.user_id == user.id, Goal.title == title).limit(1)
                )
            ).first()
            if present is None:
                session.add(
                    Goal(
                        user_id=user.id, title=title, description=description,
                        status=GoalStatus.OPEN.value, source="seed", priority=3,
                    )
                )

        await session.flush()
        print(
            f"Seeded sample career data for user {user.email}: "
            f"résumé, {len(_SKILLS)} skills, {len(_PROFILE)} profile facts, {len(_GOALS)} goals."
        )


if __name__ == "__main__":
    asyncio.run(seed())

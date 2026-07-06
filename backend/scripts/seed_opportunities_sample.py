"""Seed sample opportunities so M4 (Opportunity Tracking) is demonstrable.

Run after migrations:  python -m scripts.seed_opportunities_sample

Idempotent: each sample is keyed by its url (the partial-unique column), so
re-running inserts nothing new. Inserts only into the real ``opportunities``
table via the repository — no new mechanism, no duplication.
"""
from __future__ import annotations

import asyncio

from app.repositories import opportunities as repo
from db.session import session_scope

_SAMPLES = [
    {
        "title": "Staff Software Engineer", "company": "Vertex Labs",
        "location": "Remote (US)", "source": "seed",
        "url": "https://example.com/jobs/vertex-staff-swe",
        "description": "Lead backend platform work in Python; mentor engineers; own system design.",
        "status": "interested", "relevance_score": 0.82,
        "notes": "Strong Python/platform match; light on the K8s requirement.",
    },
    {
        "title": "Senior Backend Engineer", "company": "Northwind",
        "location": "Hybrid (NYC)", "source": "seed",
        "url": "https://example.com/jobs/northwind-senior-backend",
        "description": "FastAPI + PostgreSQL services at scale.",
        "status": "applied", "relevance_score": 0.9,
        "notes": "Excellent fit on the core stack.",
    },
    {
        "title": "Engineering Manager", "company": "Acme Cloud",
        "location": "Remote", "source": "seed",
        "url": "https://example.com/jobs/acme-eng-manager",
        "description": "Manage a backend team; roadmap ownership.",
        "status": "discovered", "relevance_score": 0.45,
        "notes": "Stretch — limited formal management experience.",
    },
]


async def seed() -> None:
    created = 0
    async with session_scope() as session:
        for sample in _SAMPLES:
            if await repo.get_by_url(session, sample["url"]) is None:
                await repo.create_opportunity(session, **sample)
                created += 1
        await session.flush()
    print(f"Sample opportunities: {created} created, {len(_SAMPLES) - created} already present.")


if __name__ == "__main__":
    asyncio.run(seed())

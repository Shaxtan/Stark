"""Reflection → knowledge consolidation (MVP §8.2, Phase 6 Objective 1).

Background learning pipeline: high-quality ``reflection`` episodes are distilled
into long-term semantic ``facts`` (with provenance) so the CEO's future reasoning
improves. Flow:

    Execution → reflect tool → reflection Episode
        → run_reflection (this module, on an arq cron)
        → dedupe vs existing facts → SemanticMemory.add_fact
        → events.knowledge (fact.consolidated) → knowledge graph → recall_facts

Design choices that keep it robust and non-duplicating:
* **Incremental** via a Redis watermark (max processed episode ``created_at``) so
  each pass only scans new episodes (H-16). If the watermark is lost, dedupe
  still prevents duplicate facts.
* **High-confidence only** — a reflection is consolidated only if it carries a
  substantive ``notes`` takeaway; ``confidence`` is derived from succeeded/complete.
* **Dedupe** — the candidate fact is embedded and compared to existing facts by
  cosine similarity; near-duplicates (≥ threshold) are skipped.
* **No LLM dependency** — the reflection's ``notes`` is already the distilled
  takeaway, so extraction is deterministic (LLM multi-fact extraction is a future
  enhancement and would add 429 exposure to a background job).

Callable directly with ``ctx=None`` for the cron/manual trigger (mirrors
``reap_orphaned_runs``).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

_WATERMARK_KEY = "stark:reflection:watermark"
_SUBJECT = "reflection"


def _reflection_meta(episode: Any) -> dict[str, Any]:
    meta = episode.meta if isinstance(episode.meta, dict) else {}
    refl = meta.get("reflection")
    return refl if isinstance(refl, dict) else {}


def _fact_from_reflection(episode: Any) -> str | None:
    """Distil a fact string from a reflection episode, or None if not worthwhile."""
    refl = _reflection_meta(episode)
    notes = str(refl.get("notes") or "").strip()
    if not notes:
        return None
    worked = ", ".join(refl.get("worked") or [])
    detail = f" (worked well: {worked})" if worked else ""
    return f"{notes}{detail}"[:1000]


def _confidence(episode: Any) -> float:
    refl = _reflection_meta(episode)
    if refl.get("succeeded") and refl.get("complete"):
        return 0.9
    return 0.6


async def run_reflection(
    ctx: dict[str, Any] | None = None,
    *,
    min_importance: int = 7,
    dedup_threshold: float = 0.9,
    limit: int = 100,
) -> dict[str, Any]:
    """Consolidate recent high-importance reflection episodes into facts.

    Returns a summary ``{consolidated, scanned, skipped_duplicate}``.
    """
    from bus.notify import publish_event
    from db.session import session_scope
    from memory import EpisodicMemory, SemanticMemory, get_embedding_client
    from shared.config import get_settings
    from shared.killswitch import is_paused
    from shared.redis import get_redis

    # Kill switch (H-21): pause scheduled knowledge consolidation too.
    if await is_paused():
        return {"consolidated": 0, "reason": "system paused"}

    if not get_settings().embedding_api_key:
        # Semantic facts require embeddings; without a provider this is a no-op.
        return {"consolidated": 0, "reason": "no embedding provider configured"}

    redis = get_redis()
    watermark = await _read_watermark(redis)

    consolidated = 0
    skipped_dupe = 0
    scanned = 0
    newest: datetime | None = watermark

    async with session_scope() as session:
        episodes = await EpisodicMemory(session).high_importance_of_kind(
            kind=_SUBJECT, min_importance=min_importance, after=watermark, limit=limit
        )
        scanned = len(episodes)
        if not episodes:
            return {"consolidated": 0, "scanned": 0}

        sem = SemanticMemory(session, get_embedding_client())
        for ep in episodes:
            newest = ep.created_at if newest is None else max(newest, ep.created_at)
            fact_text = _fact_from_reflection(ep)
            if not fact_text:
                continue
            # Dedupe against existing facts by meaning.
            try:
                hits = await sem.retrieve(fact_text, k=1)
            except Exception:
                hits = []
            if hits and hits[0].score >= dedup_threshold:
                skipped_dupe += 1
                continue
            fact = await sem.add_fact(
                content=fact_text, source_episode=ep.id,
                subject=_SUBJECT, confidence=_confidence(ep),
            )
            consolidated += 1
            await publish_event(
                "reflection", "fact.consolidated",
                {
                    "fact_id": str(fact.id),
                    "content": fact_text[:200],
                    "source_episode": str(ep.id),
                    "confidence": _confidence(ep),
                },
                redis=redis, domain="knowledge",
            )

    if newest is not None:
        await _write_watermark(redis, newest)
    return {"consolidated": consolidated, "scanned": scanned, "skipped_duplicate": skipped_dupe}


async def _read_watermark(redis: Any) -> datetime | None:
    try:
        raw = await redis.get(_WATERMARK_KEY)
        return datetime.fromisoformat(raw) if raw else None
    except Exception:
        return None


async def _write_watermark(redis: Any, ts: datetime) -> None:
    try:
        await redis.set(_WATERMARK_KEY, ts.isoformat())
    except Exception:
        pass

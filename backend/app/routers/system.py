"""System router — kill switch (H-21), health, config.

Kill switch sets DB + Redis flags (defense-in-depth) and is audited + MFA-gated.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.deps import CurrentUser, DbSession, require_role
from app.schemas import IntegrationStatus, KillSwitchRequest, SystemStatus
from app.services.system import SystemService
from db.models import User
from db.session import AsyncSessionLocal
from shared.config import get_settings
from shared.redis import get_redis

router = APIRouter()

#: The kill switch authorizes halting the whole system — admins only (MFA-gated).
AdminUser = Annotated[User, Depends(require_role("admin"))]


async def _check_database() -> tuple[bool, str]:
    """Return (ok, detail) for PostgreSQL connectivity."""
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True, "ok"
    except Exception as exc:  # noqa: BLE001 — health must never raise
        return False, f"error: {exc.__class__.__name__}"


async def _check_redis() -> tuple[bool, str]:
    """Return (ok, detail) for Redis connectivity."""
    try:
        pong = await get_redis().ping()
        if pong:
            return True, "ok"
        return False, "error: no PONG"
    except Exception as exc:  # noqa: BLE001 — health must never raise
        return False, f"error: {exc.__class__.__name__}"


@router.get("/status", response_model=SystemStatus)
async def system_status(_user: CurrentUser, db: DbSession) -> SystemStatus:
    """Current kill-switch state (paused or running)."""
    return await SystemService(db).status()


@router.post("/kill", response_model=SystemStatus)
async def kill_switch(body: KillSwitchRequest, user: AdminUser, db: DbSession) -> SystemStatus:
    """Global pause — halt all agent execution, scheduled jobs, and external
    actions (Redis flag + audited). MFA-gated for admins with MFA enabled."""
    return await SystemService(db).kill(user=user, totp=body.totp, reason=body.reason)


@router.post("/resume", response_model=SystemStatus)
async def resume(body: KillSwitchRequest, user: AdminUser, db: DbSession) -> SystemStatus:
    """Resume from paused state. MFA-gated, audited."""
    return await SystemService(db).resume(user=user, totp=body.totp)


@router.get("/health")
async def health() -> JSONResponse:
    """Liveness/readiness probe — checks PostgreSQL and Redis connectivity.

    Returns HTTP 200 with ``status: healthy`` when both dependencies are
    reachable, otherwise HTTP 503 with ``status: unhealthy`` and per-dependency
    detail. Never raises, so the Docker healthcheck gets a clean response.
    """
    db_ok, db_detail = await _check_database()
    redis_ok, redis_detail = await _check_redis()
    healthy = db_ok and redis_ok

    body = {
        "status": "healthy" if healthy else "unhealthy",
        "database": db_detail,
        "redis": redis_detail,
    }
    code = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=body)


@router.get("/integrations", response_model=list[IntegrationStatus])
async def integrations(_user: CurrentUser) -> list[IntegrationStatus]:
    """Real connection status of the services wired into the control plane —
    derived from live infra checks (Postgres/Redis) and configured credentials
    (LLM / embeddings / Gmail / Langfuse). No external calls beyond the health pings."""
    s = get_settings()
    db_ok, _ = await _check_database()
    redis_ok, _ = await _check_redis()

    def yn(v: object) -> bool:
        return bool(v)

    return [
        IntegrationStatus(
            name="PostgreSQL", category="Datastore", connected=db_ok,
            detail="Primary datastore (pgvector).",
        ),
        IntegrationStatus(
            name="Redis", category="Bus/cache", connected=redis_ok,
            detail="Event bus, queue, and working memory.",
        ),
        IntegrationStatus(
            name=f"LLM · {s.llm_provider}", category="LLM", connected=yn(s.llm_api_key),
            detail=(f"Model: {s.llm_model_default or 'provider default'}."
                    if s.llm_api_key else "No API key configured (deterministic fallback)."),
        ),
        IntegrationStatus(
            name="Embeddings", category="Embeddings", connected=yn(s.embedding_api_key),
            detail=(f"Semantic search on · {s.embedding_model}."
                    if s.embedding_api_key else "Off — retrieval falls back to keyword."),
        ),
        IntegrationStatus(
            name="Gmail", category="Email", connected=yn(s.gmail_refresh_token and s.gmail_client_id),
            detail=(f"Sending as {s.gmail_sender}." if s.gmail_sender
                    else "Not connected — email actions gate but report 'not connected'."),
        ),
        IntegrationStatus(
            name="Langfuse", category="Observability", connected=yn(s.langfuse_public_key),
            detail="LLM tracing." if s.langfuse_public_key else "Tracing keys not set.",
        ),
        IntegrationStatus(
            name="Google News RSS", category="News", connected=True,
            detail="Keyless news source for the News agent.",
        ),
    ]


@router.get("/config")
async def get_config() -> dict:
    """Return runtime config (budgets, rate limits, schedules)."""
    raise NotImplementedError


@router.put("/config")
async def update_config() -> dict:
    """Update runtime config. Audited."""
    raise NotImplementedError

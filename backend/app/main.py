"""FastAPI application entrypoint (control plane).

Wires routers, middleware, lifespan (scheduler + CEO graph bootstrap for MVP),
auth, CORS, and observability. Endpoint bodies live in app/routers/* as stubs.

NOTE: structure/wiring only — no business logic.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import (
    agents,
    approvals,
    auth,
    dashboard,
    events,
    goals,
    knowledge,
    metrics,
    opportunities,
    system,
    tasks,
)

from shared.config import get_settings

API_PREFIX = "/api/v1"

_WEAK_SECRETS = {"", "change-me", "change-me-long-random"}


def _validate_security_config() -> None:
    """Fail fast in non-dev environments if the JWT secret is a known weak default."""
    settings = get_settings()
    if settings.environment != "development" and settings.jwt_secret in _WEAK_SECRETS:
        raise RuntimeError(
            "JWT_SECRET must be set to a strong, random value outside development."
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown.

    Startup: sync the in-process tool registry into the ``tools`` table so the
    Agent Platform's tool catalog is always current, and reap runs orphaned by a
    prior crash (covers inline mode, where there is no worker to do it).
    Shutdown: dispose the DB engine pool.
    """
    await _sync_tool_registry()
    await _reap_orphaned_runs()
    await _restore_pause_state()
    yield
    from db.session import dispose_engine

    await dispose_engine()


async def _restore_pause_state() -> None:
    """Re-prime the kill-switch flag from the durable audit log (H-21)."""
    try:
        from app.services.system import restore_pause_state

        await restore_pause_state()
    except Exception:  # never block startup on state restore
        pass


async def _reap_orphaned_runs() -> None:
    """Best-effort: fail runs stranded in RUNNING by a prior crash."""
    try:
        from agents.core.jobs import reap_orphaned_runs

        await reap_orphaned_runs()
    except Exception:  # never block startup on the reaper
        pass


async def _sync_tool_registry() -> None:
    """Best-effort: mirror code-registered tools into the DB on boot."""
    try:
        from app.services.tools import ToolService
        from db.session import session_scope

        async with session_scope() as session:
            await ToolService(session).sync_registry()
    except Exception:  # never block startup on registry sync
        pass


def create_app() -> FastAPI:
    _validate_security_config()
    app = FastAPI(
        title="STARK Control Plane",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Browser calls reach the API same-origin via the dashboard's Next proxy,
    # but allow direct dev origins (Swagger, local dashboard) with credentials
    # so the session cookie round-trips.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost",
            "http://localhost:3000",
            "http://localhost:8000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router, prefix=f"{API_PREFIX}/auth", tags=["auth"])
    app.include_router(dashboard.router, prefix=f"{API_PREFIX}/dashboard", tags=["dashboard"])
    app.include_router(goals.router, prefix=f"{API_PREFIX}/goals", tags=["goals"])
    app.include_router(tasks.router, prefix=f"{API_PREFIX}/tasks", tags=["tasks"])
    app.include_router(agents.router, prefix=f"{API_PREFIX}/agents", tags=["agents"])
    app.include_router(approvals.router, prefix=f"{API_PREFIX}/approvals", tags=["approvals"])
    app.include_router(knowledge.router, prefix=f"{API_PREFIX}/knowledge", tags=["knowledge"])
    app.include_router(
        opportunities.router, prefix=f"{API_PREFIX}/opportunities", tags=["opportunities"]
    )
    app.include_router(events.router, prefix=f"{API_PREFIX}/events", tags=["events"])
    app.include_router(system.router, prefix=f"{API_PREFIX}/system", tags=["system"])
    app.include_router(metrics.router, prefix=f"{API_PREFIX}/metrics", tags=["metrics"])

    return app


app = create_app()

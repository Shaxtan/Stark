"""Agents router — the Agent Platform control surface.

Registry CRUD, configuration, prompts, model catalog, execution (trigger +
history), and a live SSE log stream. Literal sub-paths (``/models``, ``/runs/*``,
``/prompts/*``) are declared before the dynamic ``/{agent_id}`` routes so they are
not shadowed.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import AsyncIterator

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from app.deps import CurrentUser, DbSession
from app.repositories import agents as agents_repo
from app.repositories import executions as executions_repo
from app.schemas import (
    AgentCreate,
    AgentDetail,
    AgentOut,
    AgentUpdate,
    LogOut,
    ModelOut,
    PromptCreate,
    PromptOut,
    RunCreated,
    RunDetail,
    RunGraph,
    RunOut,
    RunTriggerRequest,
    ToolOut,
)
from app.services.agents import AgentService
from app.services.executions import ExecutionService
from app.services.prompts import PromptService
from app.services.tools import ToolService
from db.session import session_scope
from shared.schemas import RunStatus

router = APIRouter()

_STREAM_POLL_SECONDS = 0.5
_STREAM_MAX_SECONDS = 600


# ── Registry collection ──────────────────────────────────────────────────────
@router.get("", response_model=list[AgentOut])
async def list_agents(_user: CurrentUser, db: DbSession) -> list[AgentOut]:
    """List registered agents with status, model, tool count, and last run."""
    return await AgentService(db).list_agents()


@router.post("", response_model=AgentDetail, status_code=status.HTTP_201_CREATED)
async def create_agent(body: AgentCreate, _user: CurrentUser, db: DbSession) -> AgentDetail:
    return await AgentService(db).create(body)


# ── Catalogs (literal paths — declared before /{agent_id}) ───────────────────
@router.get("/models", response_model=list[ModelOut])
async def list_models(_user: CurrentUser) -> list[ModelOut]:
    """Selectable models (Model Selection)."""
    return AgentService.list_models()


@router.get("/tools", response_model=list[ToolOut])
async def list_tools(_user: CurrentUser, db: DbSession) -> list[ToolOut]:
    """The tool registry available to agents."""
    return await ToolService(db).list_tools()


# ── Runs (literal /runs/* — declared before /{agent_id}) ─────────────────────
@router.get("/runs/{run_id}", response_model=RunDetail)
async def get_run(run_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> RunDetail:
    return await ExecutionService(db).get_run(run_id)


@router.get("/runs/{run_id}/logs", response_model=list[LogOut])
async def get_run_logs(run_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> list[LogOut]:
    return await ExecutionService(db).list_logs(run_id)


@router.get("/runs/{run_id}/graph", response_model=RunGraph)
async def get_run_graph(run_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> RunGraph:
    """CEO execution graph: root run + delegated sub-runs, plan, and reflection."""
    return await ExecutionService(db).get_run_graph(run_id)


@router.get("/runs/{run_id}/logs/stream")
async def stream_run_logs(run_id: uuid.UUID, _user: CurrentUser) -> StreamingResponse:
    """Server-Sent Events stream of a run's logs as they are written (Agent Logs / Live Status)."""
    return StreamingResponse(_log_event_stream(run_id), media_type="text/event-stream")


# ── Prompt activation (literal /prompts/* — before /{agent_id}) ──────────────
@router.post("/prompts/{prompt_id}/activate", response_model=PromptOut)
async def activate_prompt(prompt_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> PromptOut:
    return await PromptService(db).activate(prompt_id)


# ── Single agent ─────────────────────────────────────────────────────────────
@router.get("/{agent_id}", response_model=AgentDetail)
async def get_agent(agent_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> AgentDetail:
    return await AgentService(db).get_detail(agent_id)


@router.patch("/{agent_id}", response_model=AgentDetail)
async def update_agent(
    agent_id: uuid.UUID, body: AgentUpdate, _user: CurrentUser, db: DbSession
) -> AgentDetail:
    return await AgentService(db).update(agent_id, body)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> None:
    await AgentService(db).delete(agent_id)


@router.get("/{agent_id}/health")
async def agent_health(agent_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> dict:
    """Recent heartbeats for an agent (Live Agent Status)."""
    rows = await agents_repo.recent_health(db, agent_id)
    return {
        "agent_id": str(agent_id),
        "heartbeats": [
            {
                "status": h.status.value,
                "heartbeat_at": h.heartbeat_at.isoformat(),
                "detail": h.detail,
            }
            for h in rows
        ],
    }


@router.get("/{agent_id}/runs", response_model=list[RunOut])
async def agent_runs(
    agent_id: uuid.UUID, _user: CurrentUser, db: DbSession, limit: int = 50
) -> list[RunOut]:
    """Execution history for an agent."""
    return await ExecutionService(db).list_runs(agent_id=agent_id, limit=limit)


@router.post("/{agent_id}/run", response_model=RunCreated, status_code=status.HTTP_202_ACCEPTED)
async def run_agent(
    agent_id: uuid.UUID, body: RunTriggerRequest, user: CurrentUser, db: DbSession
) -> RunCreated:
    """Trigger a real execution of an agent; returns the created run id."""
    return await ExecutionService(db).trigger(agent_id, body, user_id=user.id)


@router.get("/{agent_id}/prompts", response_model=list[PromptOut])
async def list_prompts(agent_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> list[PromptOut]:
    return await PromptService(db).list_for_agent(agent_id)


@router.post("/{agent_id}/prompts", response_model=PromptOut, status_code=status.HTTP_201_CREATED)
async def create_prompt(
    agent_id: uuid.UUID, body: PromptCreate, _user: CurrentUser, db: DbSession
) -> PromptOut:
    return await PromptService(db).create(agent_id, body)


# ── SSE generator (DB-tailed, real data) ─────────────────────────────────────
async def _log_event_stream(run_id: uuid.UUID) -> AsyncIterator[str]:
    """Yield SSE frames for each new log line until the run ends (or timeout)."""
    last = None
    waited = 0.0
    while waited < _STREAM_MAX_SECONDS:
        async with session_scope() as session:
            run = await executions_repo.get_run(session, run_id)
            if run is None:
                yield _sse("error", {"detail": "run not found"})
                return
            logs = await executions_repo.list_logs(session, run_id, after=last, limit=200)
            run_status = run.status

        for log in logs:
            last = log.created_at
            yield _sse(
                "log",
                {
                    "id": str(log.id),
                    "level": log.level,
                    "node": log.node,
                    "message": log.message,
                    "data": log.data,
                    "created_at": log.created_at.isoformat(),
                },
            )

        if run_status != RunStatus.RUNNING and not logs:
            yield _sse("end", {"status": run_status.value})
            return

        await asyncio.sleep(_STREAM_POLL_SECONDS)
        waited += _STREAM_POLL_SECONDS


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"

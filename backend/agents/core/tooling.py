"""Tool Registry — the reusable catalog of code-backed tools (Phase 3, MVP §4.1).

A *tool* is an async callable plus a discoverable contract (name, JSON-schema of
its args, whether it is side-effecting). Tools are registered once in-process and
mirrored into the ``tools`` table so the platform/UI can list and assign them.
Every agent draws its capabilities from this single registry — no agent ships
its own bespoke tool wiring.

Side-effecting tools must route through the Policy Engine before acting; that gate
is enforced by the execution engine, not here (this module stays pure metadata +
callables). Pre-flight budget reservation (H-22) likewise lives in the engine.
"""
from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class ToolContext:
    """Everything a tool needs to do real work, injected by the engine."""

    session: AsyncSession
    run_id: uuid.UUID
    agent_id: uuid.UUID | None
    emit: Callable[[str, str, dict[str, Any]], Awaitable[None]]  # (level, message, data)


# A tool callable takes validated args + context and returns a JSON-able dict.
ToolFn = Callable[[dict[str, Any], ToolContext], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class ToolSpec:
    """Discoverable contract + implementation for one tool."""

    name: str
    handler: str  # stable registry key (what ``tools.handler`` stores)
    description: str
    input_schema: dict[str, Any]
    side_effecting: bool
    fn: ToolFn = field(repr=False)


class ToolRegistry:
    """In-process registry of tools, keyed by name."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> ToolSpec:
        if spec.name in self._tools:
            raise ValueError(f"tool already registered: {spec.name}")
        self._tools[spec.name] = spec
        return spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def all(self) -> list[ToolSpec]:
        return sorted(self._tools.values(), key=lambda t: t.name)

    def names(self) -> list[str]:
        return sorted(self._tools)


# The single process-wide registry.
registry = ToolRegistry()


def tool(
    *,
    name: str,
    description: str,
    input_schema: dict[str, Any] | None = None,
    side_effecting: bool = False,
) -> Callable[[ToolFn], ToolFn]:
    """Decorator that registers an async function as a tool."""

    def decorator(fn: ToolFn) -> ToolFn:
        registry.register(
            ToolSpec(
                name=name,
                handler=fn.__name__,
                description=description,
                input_schema=input_schema or {"type": "object", "properties": {}},
                side_effecting=side_effecting,
                fn=fn,
            )
        )
        return fn

    return decorator


# ── Built-in tools (real implementations, no mocks) ──────────────────────────
@tool(
    name="current_time",
    description="Return the current UTC time in ISO-8601 format.",
    input_schema={"type": "object", "properties": {}},
)
async def current_time(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    return {"utc": datetime.now(timezone.utc).isoformat()}


@tool(
    name="echo",
    description="Echo the provided text back. Useful for smoke-testing a run.",
    input_schema={
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
)
async def echo(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    return {"text": str(args.get("text", ""))}


@tool(
    name="word_count",
    description="Count words and characters in the given text.",
    input_schema={
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
)
async def word_count(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    text = str(args.get("text", ""))
    return {"words": len(text.split()), "chars": len(text)}


@tool(
    name="http_get",
    description="Fetch a URL over HTTP(S) and return status and a body preview.",
    input_schema={
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "max_bytes": {"type": "integer", "default": 2000},
        },
        "required": ["url"],
    },
    side_effecting=True,  # outbound network call
)
async def http_get(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    import httpx

    url = str(args["url"])
    max_bytes = int(args.get("max_bytes", 2000))
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        resp = await client.get(url)
    body = resp.text[:max_bytes]
    return {"status": resp.status_code, "url": str(resp.url), "body_preview": body}


# ── Coordination tool (multi-agent delegation) ───────────────────────────────
@tool(
    name="delegate_to_agent",
    description=(
        "Delegate a sub-task to another agent by name. Runs that agent as a real "
        "sub-run (gated, costed, logged) and returns its summary. Use to hand work "
        "to a specialist agent."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "agent": {"type": "string", "description": "Target agent name"},
            "task": {"type": "string", "description": "What the target agent should do"},
        },
        "required": ["agent", "task"],
    },
)
async def delegate_to_agent(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from agents.core.coordinator import Coordinator

    agent_name = str(args.get("agent", "")).strip()
    task = str(args.get("task", "")).strip()
    if not agent_name or not task:
        return {"error": "both 'agent' and 'task' are required"}
    return await Coordinator().delegate(
        parent_run_id=ctx.run_id, target_name=agent_name, task=task
    )


# ── Memory tools (wire the layered memory system into the agent loop) ────────
@tool(
    name="recall_episodes",
    description=(
        "Recall this agent's most recent episodic memories (observations, actions, "
        "outcomes). Use to remember what happened in prior runs before acting."
    ),
    input_schema={
        "type": "object",
        "properties": {"limit": {"type": "integer", "default": 10}},
    },
)
async def recall_episodes(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from memory import EpisodicMemory

    limit = max(1, min(int(args.get("limit", 10)), 100))
    episodes = await EpisodicMemory(ctx.session).recent(agent_id=ctx.agent_id, limit=limit)
    return {
        "episodes": [
            {
                "kind": e.kind,
                "content": e.content,
                "importance": e.importance,
                "created_at": e.created_at.isoformat(),
            }
            for e in episodes
        ],
        "count": len(episodes),
    }


@tool(
    name="remember",
    description=(
        "Record an episodic memory for this agent so it can be recalled in future "
        "runs. kind is one of observation|action|outcome|reflection; importance 1-9."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "content": {"type": "string"},
            "kind": {"type": "string", "default": "observation"},
            "importance": {"type": "integer", "default": 5},
        },
        "required": ["content"],
    },
)
async def remember(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from memory import EpisodicMemory
    from shared.schemas import EpisodeKind

    content = str(args.get("content", "")).strip()
    if not content:
        return {"error": "content is required"}
    kind = str(args.get("kind", "observation"))
    if kind not in {k.value for k in EpisodeKind}:
        kind = EpisodeKind.OBSERVATION.value
    importance = max(1, min(int(args.get("importance", 5)), 9))
    episode = await EpisodicMemory(ctx.session).record(
        kind=kind, content=content, agent_id=ctx.agent_id, importance=importance
    )
    return {"stored": True, "episode_id": str(episode.id), "kind": episode.kind}


@tool(
    name="recall_facts",
    description=(
        "Search distilled long-term facts (semantic memory) by meaning. Returns the "
        "most relevant facts to a query. Requires an embedding endpoint to be configured."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "k": {"type": "integer", "default": 5},
        },
        "required": ["query"],
    },
)
async def recall_facts(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from shared.config import get_settings

    if not get_settings().embedding_api_key:
        return {"available": False, "reason": "semantic memory not configured (no embedding key)", "facts": []}

    query = str(args.get("query", "")).strip()
    if not query:
        return {"error": "query is required"}
    k = max(1, min(int(args.get("k", 5)), 25))
    try:
        from memory import SemanticMemory, get_embedding_client

        hits = await SemanticMemory(ctx.session, get_embedding_client()).retrieve(query, k=k)
    except Exception as exc:  # embedder/network failure must not crash the run
        return {"available": False, "reason": f"semantic search failed: {exc}", "facts": []}
    return {
        "available": True,
        "facts": [
            {"content": h.fact.content, "subject": h.fact.subject, "score": round(h.score, 3)}
            for h in hits
        ],
        "count": len(hits),
    }


@tool(
    name="kb_search",
    description=(
        "Search the knowledge base (real DB read). Uses semantic vector similarity "
        "when an embedding provider is configured, otherwise keyword matching."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "limit": {"type": "integer", "default": 5},
        },
        "required": ["query"],
    },
)
async def kb_search(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from knowledge_base.retrieve import search

    query = str(args.get("query", "")).strip()
    limit = int(args.get("limit", 5))
    return await search(ctx.session, query, limit=limit)


# ── Domain tool packs ────────────────────────────────────────────────────────
# Concrete agents register their own tools into this shared registry on import,
# keeping domain tools out of the platform core. These are imported here — after
# the registry and the ``@tool`` decorator are defined — so that every process
# that loads the tool registry (API, worker, seeding, tests) also loads the
# domain tools, and tool names resolve at execution time. Domain packs import
# only ``tool``/``ToolContext`` from this module (no reverse coupling).
#
# Each pack is imported defensively: a broken/optional domain pack must never
# take down the shared registry (and with it every other agent) — it just means
# that agent's tools are unavailable. This mirrors the provider registry's
# resilient discovery. (A future improvement is pkgutil auto-discovery to drop
# the explicit per-pack import.)
_DOMAIN_TOOL_PACKS = (
    "agents.career.tools",
    "agents.news.tools",
    "agents.ceo.tools",
    "agents.goals.tools",
    "integrations.gmail.tools",
)
for _pack in _DOMAIN_TOOL_PACKS:
    try:
        __import__(_pack)
    except Exception:  # noqa: BLE001 — isolate a domain pack failure from the core
        pass

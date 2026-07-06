"""Dashboard router — aggregate read endpoints for the overview screen.

Every endpoint delegates to the single ``DashboardService`` aggregation layer.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.deps import CurrentUser, DbSession
from datetime import datetime

from app.schemas import (
    DashboardActions,
    DashboardActivity,
    DashboardBrief,
    DashboardConversations,
    DashboardEvents,
    DashboardHero,
    DashboardIntelligence,
    DashboardKnowledgeGraph,
    DashboardSummary,
    DashboardTimeline,
    UnifiedTimeline,
)
from app.services.dashboard import DashboardService

router = APIRouter()


@router.get("/summary", response_model=DashboardSummary)
async def summary(_user: CurrentUser, db: DbSession) -> DashboardSummary:
    """Top-of-dashboard KPIs (active agents, tasks, knowledge, cost, memory, API calls)."""
    return await DashboardService(db).get_summary()


@router.get("/hero", response_model=DashboardHero)
async def hero(_user: CurrentUser, db: DbSession) -> DashboardHero:
    """Hero card — overall system status, headline counts, and uptime."""
    return await DashboardService(db).get_hero()


@router.get("/brief", response_model=DashboardBrief)
async def brief(_user: CurrentUser, db: DbSession) -> DashboardBrief:
    """Executive morning brief + today's plan — the daily planner, aggregated
    from live data (goals, opportunities, approvals, news, reflections, schedules)."""
    return await DashboardService(db).get_brief()


@router.get("/activity", response_model=DashboardActivity)
async def activity(_user: CurrentUser, db: DbSession) -> DashboardActivity:
    """Agent Activity chart — hourly agent-run throughput over the last 24 hours."""
    return await DashboardService(db).get_activity()


@router.get("/events", response_model=DashboardEvents)
async def events(_user: CurrentUser, db: DbSession) -> DashboardEvents:
    """Live Activity feed — most recent bus messages."""
    return await DashboardService(db).get_events()


@router.get("/intelligence", response_model=DashboardIntelligence)
async def intelligence(_user: CurrentUser, db: DbSession) -> DashboardIntelligence:
    """CEO intelligence panels — reflection timeline, knowledge consolidation,
    scheduler history, and the CEO decision log."""
    return await DashboardService(db).get_intelligence()


@router.get("/actions", response_model=DashboardActions)
async def actions(_user: CurrentUser, db: DbSession) -> DashboardActions:
    """External-action observability — pending approvals + the action timeline
    (sent emails / external actions from the bus)."""
    return await DashboardService(db).get_actions()


@router.get("/knowledge-graph", response_model=DashboardKnowledgeGraph)
async def knowledge_graph(_user: CurrentUser, db: DbSession) -> DashboardKnowledgeGraph:
    """Knowledge Graph — semantic memory fabric (top subject clusters + edges)."""
    return await DashboardService(db).get_knowledge_graph()


@router.get("/timeline", response_model=DashboardTimeline)
async def timeline(_user: CurrentUser, db: DbSession) -> DashboardTimeline:
    """System Timeline — today's loop (goals, runs, approval gates)."""
    return await DashboardService(db).get_timeline()


@router.get("/conversations", response_model=DashboardConversations)
async def conversations(_user: CurrentUser, db: DbSession) -> DashboardConversations:
    """Recent Conversations — correlated cross-agent message threads."""
    return await DashboardService(db).get_conversations()


@router.get("/unified-timeline", response_model=UnifiedTimeline)
async def unified_timeline(
    _user: CurrentUser,
    db: DbSession,
    limit: int = 60,
    before: datetime | None = None,
    category: str | None = None,
) -> UnifiedTimeline:
    """Unified Timeline — one chronological stream of everything the system did
    (CEO decisions, delegations, news, actions, reflections, approvals, …),
    sourced entirely from the persisted event bus. ``before`` paginates."""
    return await DashboardService(db).get_unified_timeline(
        limit=limit, before=before, category=category
    )

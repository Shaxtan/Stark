"""Metrics router — cost and throughput for the dashboard (real aggregates)."""
from __future__ import annotations

from fastapi import APIRouter

from app.deps import CurrentUser, DbSession
from app.schemas import CostMetrics, IntelligenceMetrics, ThroughputMetrics
from app.services.metrics import MetricsService

router = APIRouter()


@router.get("/cost", response_model=CostMetrics)
async def cost_metrics(db: DbSession, _user: CurrentUser) -> CostMetrics:
    """Daily realized spend vs. the daily cap, per-agent breakdown, 7-day series."""
    return await MetricsService(db).cost()


@router.get("/throughput", response_model=ThroughputMetrics)
async def throughput_metrics(db: DbSession, _user: CurrentUser) -> ThroughputMetrics:
    """Runs, success rate, latency p50/p95, queue depth, and 24h runs-per-hour series."""
    return await MetricsService(db).throughput()


@router.get("/intelligence", response_model=IntelligenceMetrics)
async def intelligence_metrics(db: DbSession, _user: CurrentUser) -> IntelligenceMetrics:
    """Live intelligence metrics — memory growth, orchestration, execution stats,
    token/cost usage, and per-agent performance."""
    return await MetricsService(db).intelligence()

"""MetricsService — cost-vs-budget and throughput aggregation for the dashboard.

Aggregates real data: the cost ledger (realized, non-reserved spend), agent runs
(throughput, success rate, latency), and the arq queue depth. Reuses the
dashboard repository for shared queries; metrics-specific queries live in
``app.repositories.metrics``.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import dashboard as dash
from app.repositories import metrics as repo
from app.schemas import (
    AgentCost,
    AgentPerformance,
    CostMetrics,
    IntelligenceMetrics,
    IntelStat,
    MetricSeriesPoint,
    ThroughputMetrics,
)
from shared.config import get_settings


def _day_start(dt: datetime) -> datetime:
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


class MetricsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def cost(self) -> CostMetrics:
        now = datetime.now(timezone.utc)
        day_start = _day_start(now)
        day_end = day_start + timedelta(days=1)
        week_start = day_start - timedelta(days=6)
        cap = float(get_settings().daily_cost_cap_usd)

        today = await dash.sum_cost_between(self.session, day_start, day_end)
        by_agent = await repo.cost_by_agent(self.session, day_start, day_end)
        per_day = await repo.cost_per_day(self.session, week_start, day_end)

        # Zero-fill a 7-day series keyed by weekday label.
        by_date = {row[0].date(): row[1] for row in per_day}
        series = [
            MetricSeriesPoint(
                t=(week_start + timedelta(days=i)).strftime("%a"),
                value=round(by_date.get((week_start + timedelta(days=i)).date(), 0.0), 4),
            )
            for i in range(7)
        ]
        pct = round(min(100.0, today / cap * 100.0), 1) if cap > 0 else 0.0
        return CostMetrics(
            today_usd=round(today, 4),
            cap_usd=cap,
            percent_of_cap=pct,
            by_agent=[AgentCost(agent=name, cost_usd=round(c, 4)) for name, c in by_agent],
            series=series,
        )

    async def throughput(self) -> ThroughputMetrics:
        now = datetime.now(timezone.utc)
        start = now - timedelta(hours=24)
        window_start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)

        counts = await repo.run_status_counts(self.session, start, now)
        total = sum(counts.values())
        success = counts.get("success", 0)
        error = counts.get("error", 0)
        running = counts.get("running", 0)
        completed = success + error
        success_rate = round(success / completed, 4) if completed else 0.0

        p50, p95 = await repo.run_latency_seconds(self.session, start, now)
        per_hour = await dash.runs_per_hour(self.session, window_start, now + timedelta(hours=1))
        by_hour = {row[0].replace(tzinfo=timezone.utc): row[1] for row in per_hour}
        series = [
            MetricSeriesPoint(
                t=(window_start + timedelta(hours=i)).strftime("%H:00"),
                value=float(by_hour.get(window_start + timedelta(hours=i), 0)),
            )
            for i in range(24)
        ]
        return ThroughputMetrics(
            total_runs=total,
            success=success,
            error=error,
            running=running,
            success_rate=success_rate,
            latency_p50_ms=round(p50 * 1000, 1) if p50 is not None else None,
            latency_p95_ms=round(p95 * 1000, 1) if p95 is not None else None,
            queue_depth=await self._queue_depth(),
            series=series,
        )

    async def intelligence(self) -> IntelligenceMetrics:
        """Live intelligence metrics — memory growth, orchestration, execution,
        and per-agent performance, all from existing tables."""
        now = datetime.now(timezone.utc)
        day_start = _day_start(now)
        c = await repo.intelligence_counts(self.session, since=day_start)
        today_cost = await dash.sum_cost_between(self.session, day_start, day_start + timedelta(days=1))

        completed = c["runs_success"] + c["runs_error"]
        success_rate = round(c["runs_success"] / completed * 100, 1) if completed else 0.0

        stats = [
            # Memory & knowledge growth
            IntelStat(key="memories", label="Memories created", value=c["memories_total"], group="memory"),
            IntelStat(key="memories_today", label="Memories today", value=c["memories_today"], group="memory"),
            IntelStat(key="reflections", label="Reflections generated", value=c["reflections"], group="memory"),
            IntelStat(key="facts", label="Knowledge facts", value=c["facts_total"], group="memory"),
            IntelStat(key="consolidated", label="Facts consolidated", value=c["facts_consolidated"], group="memory"),
            # Orchestration
            IntelStat(key="ceo_decisions", label="CEO decisions", value=c["ceo_decisions"], group="orchestration"),
            IntelStat(key="delegated", label="Delegated tasks", value=c["delegated"], group="orchestration"),
            IntelStat(key="scheduled", label="Scheduler jobs", value=c["scheduled"], group="orchestration"),
            IntelStat(key="news", label="News ingested", value=c["news_ingested"], group="orchestration"),
            # Execution
            IntelStat(key="runs", label="Total runs", value=c["runs_total"], group="execution"),
            IntelStat(key="success", label="Successful runs", value=c["runs_success"], group="execution"),
            IntelStat(key="failed", label="Failed runs", value=c["runs_error"], group="execution"),
            IntelStat(key="success_rate", label="Success rate", value=success_rate, unit="percent", group="execution"),
            IntelStat(key="tokens", label="Tokens used", value=c["tokens"], group="execution"),
            IntelStat(key="cost_today", label="Cost today", value=round(today_cost, 4), unit="usd", group="execution"),
            # Actions & governance
            IntelStat(key="external_actions", label="External actions", value=c["external_actions"], group="actions"),
            IntelStat(key="approvals", label="Approvals", value=c["approvals_total"], group="actions"),
            IntelStat(key="approvals_pending", label="Pending approvals", value=c["approvals_pending"], group="actions"),
        ]

        perf_rows = await repo.agent_performance(self.session)
        agent_performance = [
            AgentPerformance(
                agent=name,
                runs=runs,
                success=success,
                error=error,
                success_rate=round(success / (success + error) * 100, 1) if (success + error) else 0.0,
                cost_usd=round(cost, 4),
            )
            for name, runs, success, error, cost in perf_rows
        ]

        return IntelligenceMetrics(
            stats=stats, agent_performance=agent_performance, generated_at=now
        )

    @staticmethod
    async def _queue_depth() -> int:
        """Current arq queue length (best-effort; 0 if Redis is unavailable)."""
        try:
            from shared.redis import get_redis

            return int(await get_redis().zcard("arq:queue"))
        except Exception:
            return 0

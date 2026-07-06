"""DashboardService — the single aggregation layer for all dashboard widgets.

Every dashboard endpoint (summary, hero, and future agents/timeline/cost/…)
goes through this class so that:
  * SQL lives only in ``repositories.dashboard`` (no duplicate queries), and
  * business logic (deltas, time windows, status derivation) is shared here
    rather than copied per widget.

Values are real reads from PostgreSQL (zero when a table is empty).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import dashboard as repo
from app.runtime import STARTED_AT
from app.schemas import (
    ActivityPoint,
    ConversationThread,
    DashboardActivity,
    ActionItem,
    ApprovalOut,
    BriefPriority,
    ConsolidationItem,
    DashboardActions,
    DashboardBrief,
    DashboardConversations,
    DashboardEvents,
    DashboardHero,
    DashboardIntelligence,
    DashboardKnowledgeGraph,
    DashboardSummary,
    DashboardTimeline,
    DecisionItem,
    ScheduleInfo,
    FeedEvent,
    GraphCategory,
    GraphEdge,
    GraphNode,
    MetricStat,
    ReflectionItem,
    SchedulerItem,
    TimelineEvent,
    UnifiedEvent,
    UnifiedTimeline,
)
from db.models import AgentRun, Approval, Goal, Message
from shared.schemas import MessageType

_ACTIVITY_HOURS = 24
_EVENTS_LIMIT = 8
_GRAPH_NODES = 8  # spokes around the central memory hub
_GRAPH_CATEGORIES = 4  # headline cluster tags
_TIMELINE_LIMIT = 12  # entries in today's loop
_CONVERSATIONS_LIMIT = 6  # recent threads

# Run status → timeline accent (matches the UI's accent set).
_RUN_ACCENT: dict[str, str] = {
    "success": "cyan",
    "running": "blue",
    "error": "violet",
    "timeout": "violet",
}

# Map a bus message type onto a feed status token (matches the UI's StatusKey set).
_STATUS_BY_TYPE: dict[MessageType, str] = {
    MessageType.APPROVAL_REQUEST: "error",
    MessageType.COMMAND: "busy",
    MessageType.QUERY: "busy",
    MessageType.EVENT: "operational",
    MessageType.RESPONSE: "operational",
    MessageType.HEARTBEAT: "operational",
}


@dataclass(frozen=True)
class _Windows:
    """Time anchors used across widgets, computed once per request."""

    now: datetime
    today_start: datetime
    yesterday_start: datetime
    day_ago: datetime
    two_days_ago: datetime


class DashboardService:
    """Aggregation layer over the dashboard repository."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── shared helpers ──────────────────────────────────────────────────────
    @staticmethod
    def _pct(current: float, previous: float) -> float:
        """Percent change of ``current`` vs ``previous``; 0 when previous is 0."""
        if previous <= 0:
            return 0.0
        return round((current - previous) / previous * 100, 1)

    @staticmethod
    def _windows() -> _Windows:
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return _Windows(
            now=now,
            today_start=today_start,
            yesterday_start=today_start - timedelta(days=1),
            day_ago=now - timedelta(days=1),
            two_days_ago=now - timedelta(days=2),
        )

    # ── widgets ─────────────────────────────────────────────────────────────
    async def get_summary(self) -> DashboardSummary:
        s, w = self.session, self._windows()

        active_agents = await repo.count_active_agents(s)
        running_tasks = await repo.count_running_tasks(s)

        docs_now = await repo.count_documents(s)
        docs_prev = await repo.count_documents(s, before=w.day_ago)
        memory_now = await repo.count_memory_items(s)
        memory_prev = await repo.count_memory_items(s, before=w.day_ago)

        cost_today = await repo.sum_cost_between(s, w.today_start, w.now)
        cost_yesterday = await repo.sum_cost_between(s, w.yesterday_start, w.today_start)
        runs_24h = await repo.count_runs_between(s, w.day_ago, w.now)
        runs_prev_24h = await repo.count_runs_between(s, w.two_days_ago, w.day_ago)

        metrics = [
            MetricStat(key="agents", label="Active Agents", value=active_agents, unit="count", delta=0.0),
            MetricStat(key="tasks", label="Running Tasks", value=running_tasks, unit="count", delta=0.0),
            MetricStat(
                key="knowledge", label="Knowledge Items", value=docs_now, unit="count",
                delta=self._pct(docs_now, docs_prev),
            ),
            MetricStat(
                key="cost", label="Cost (today)", value=cost_today, unit="usd",
                delta=self._pct(cost_today, cost_yesterday),
            ),
            MetricStat(
                key="memory", label="Memory Items", value=memory_now, unit="count",
                delta=self._pct(memory_now, memory_prev),
            ),
            MetricStat(
                key="api", label="API Calls", value=runs_24h, unit="count",
                delta=self._pct(runs_24h, runs_prev_24h),
            ),
        ]
        return DashboardSummary(metrics=metrics, generated_at=w.now)

    async def get_activity(self) -> DashboardActivity:
        """Agent runs per hour over the last 24h, zero-filled into a continuous series."""
        now = datetime.now(timezone.utc)
        top_hour = now.replace(minute=0, second=0, microsecond=0)
        start = top_hour - timedelta(hours=_ACTIVITY_HOURS - 1)

        rows = await repo.runs_per_hour(self.session, start, now)
        counts = {self._hour_key(bucket): n for bucket, n in rows}

        series: list[ActivityPoint] = []
        for i in range(_ACTIVITY_HOURS - 1, -1, -1):
            h = top_hour - timedelta(hours=i)
            series.append(
                ActivityPoint(t=h.strftime("%H:00"), value=counts.get(self._hour_key(h), 0))
            )

        values = [p.value for p in series]
        return DashboardActivity(
            series=series,
            peak=max(values, default=0),
            total=sum(values),
            generated_at=now,
        )

    async def get_events(self) -> DashboardEvents:
        """Recent bus messages mapped to feed rows (newest first)."""
        rows = await repo.recent_messages(self.session, _EVENTS_LIMIT)
        return DashboardEvents(
            events=[self._to_feed_event(m) for m in rows],
            generated_at=datetime.now(timezone.utc),
        )

    async def get_intelligence(self) -> DashboardIntelligence:
        """Learning/autonomy panels: reflection timeline, knowledge consolidation,
        scheduler history, and the CEO decision log — all from existing tables."""
        reflections = await repo.recent_episodes_by_kind(self.session, "reflection", 10)
        knowledge = await repo.recent_messages_by_topic(self.session, ["events.knowledge"], 10)
        scheduled = await repo.recent_runs_by_trigger(self.session, "scheduled", 15)
        ceo_events = await repo.recent_messages_by_topic(self.session, ["events.ceo"], 15)

        return DashboardIntelligence(
            reflections=[
                ReflectionItem(
                    id=e.id, content=e.content, importance=e.importance, created_at=e.created_at
                )
                for e in reflections
            ],
            consolidations=[
                ConsolidationItem(
                    content=str((m.payload or {}).get("content", "")),
                    source_episode=(m.payload or {}).get("source_episode"),
                    confidence=(m.payload or {}).get("confidence"),
                    created_at=m.created_at,
                )
                for m in knowledge
            ],
            scheduler=[
                SchedulerItem(
                    run_id=r.id, agent=name,
                    schedule=(r.input_data or {}).get("schedule") or (r.input_data or {}).get("query"),
                    status=r.status.value, started_at=r.started_at, ended_at=r.ended_at,
                    cost_usd=float(r.cost_usd or 0),
                )
                for r, name in scheduled
            ],
            decisions=[self._to_decision(m) for m in ceo_events],
            generated_at=datetime.now(timezone.utc),
        )

    async def get_actions(self) -> DashboardActions:
        """External-action observability: pending approvals + the action timeline."""
        from app.repositories import approvals as approvals_repo
        from shared.schemas import ApprovalStatus

        pending = await approvals_repo.list_approvals(
            self.session, status=ApprovalStatus.PENDING, limit=50
        )
        action_events = await repo.recent_messages_by_topic(self.session, ["events.action"], 30)
        actions = [self._to_action(m) for m in action_events]
        return DashboardActions(
            pending_approvals=[ApprovalOut.model_validate(a) for a in pending],
            actions=actions,
            sent_count=sum(1 for a in actions if a.sent),
            generated_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _to_action(m: Message) -> ActionItem:
        p = m.payload or {}
        return ActionItem(
            channel=m.sender or "action",
            event=str(p.get("event", m.topic)),
            summary=str(p.get("summary", "")),
            to=p.get("to"),
            subject=p.get("subject"),
            sent=bool(p.get("sent")),
            created_at=m.created_at,
        )

    @staticmethod
    def _to_decision(m: Message) -> DecisionItem:
        p = m.payload or {}
        event = str(p.get("event", m.topic))
        if event == "plan.created":
            agents = ", ".join(p.get("agents", []))
            detail = f"Planned {len(p.get('subtasks', []))} subtasks → {agents}"
        elif event == "reflection":
            detail = f"Reflected: succeeded={p.get('succeeded')}, complete={p.get('complete')}"
        else:
            detail = event.replace(".", " ")
        return DecisionItem(
            run_id=p.get("run_id"), event=event, detail=detail, created_at=m.created_at
        )

    @classmethod
    def _to_feed_event(cls, m: Message) -> FeedEvent:
        payload = m.payload or {}
        title = payload.get("title")
        publisher = payload.get("publisher")
        url = payload.get("url")
        text = (
            payload.get("summary")
            or payload.get("message")
            or payload.get("text")
            or title
            or f"{m.type.value} · {m.topic}"
        )
        return FeedEvent(
            id=m.id,
            agent=m.sender,
            topic=m.topic,
            message=str(text),
            time=cls._hhmm(m.created_at),
            status=_STATUS_BY_TYPE.get(m.type, "operational"),
            created_at=m.created_at,
            title=str(title) if title else None,
            publisher=str(publisher) if publisher else None,
            url=str(url) if url else None,
        )

    @staticmethod
    def _hour_key(dt: datetime) -> str:
        """Normalize a timestamp to a UTC hour key so DB and generated buckets align."""
        return dt.astimezone(timezone.utc).strftime("%Y%m%d%H")

    async def get_hero(self) -> DashboardHero:
        s, w = self.session, self._windows()

        active_agents = await repo.count_active_agents(s)
        total_agents = await repo.count_agents(s)
        running_tasks = await repo.count_running_tasks(s)
        cost_today = await repo.sum_cost_between(s, w.today_start, w.now)
        degraded = await repo.count_degraded_agents(s)

        from shared.killswitch import is_paused

        paused = await is_paused()
        degraded_state = degraded > 0
        if paused:
            status, label = "paused", "Paused — kill switch engaged"
        elif degraded_state:
            status, label = "degraded", "Degraded — attention needed"
        else:
            status, label = "operational", "All systems operational"
        return DashboardHero(
            status=status,
            status_label=label,
            active_agents=active_agents,
            total_agents=total_agents,
            running_tasks=running_tasks,
            cost_today=cost_today,
            uptime_seconds=(w.now - STARTED_AT).total_seconds(),
            paused=paused,
            generated_at=w.now,
        )

    async def get_knowledge_graph(self) -> DashboardKnowledgeGraph:
        """Semantic memory fabric: top fact-subject clusters + co-occurrence edges."""
        s = self.session
        subjects = await repo.top_fact_subjects(s, _GRAPH_NODES)
        total = await repo.count_facts(s)

        nodes = [GraphNode(id=subj, label=subj, weight=n) for subj, n in subjects]
        categories = [
            GraphCategory(label=subj, count=n)
            for subj, n in subjects[:_GRAPH_CATEGORIES]
        ]

        edges: list[GraphEdge] = []
        if len(subjects) >= 2:
            pairs = await repo.subject_cooccurrence(s, [subj for subj, _ in subjects])
            edges = [
                GraphEdge(source=src, target=tgt, weight=n) for src, tgt, n in pairs
            ]

        return DashboardKnowledgeGraph(
            nodes=nodes,
            edges=edges,
            categories=categories,
            total_facts=total,
            generated_at=datetime.now(timezone.utc),
        )

    async def get_timeline(self) -> DashboardTimeline:
        """Today's loop: goals, agent runs, and approval gates, newest first."""
        s, w = self.session, self._windows()
        start, end = w.today_start, w.now

        goals = await repo.goals_created_between(s, start, end, _TIMELINE_LIMIT)
        runs = await repo.runs_with_agent_between(s, start, end, _TIMELINE_LIMIT)
        approvals = await repo.approvals_created_between(s, start, end, _TIMELINE_LIMIT)

        events = (
            [self._goal_event(g) for g in goals]
            + [self._run_event(r, name) for r, name in runs]
            + [self._approval_event(a) for a in approvals]
        )
        # Sort by true timestamp (desc), then trim to the display budget.
        events.sort(key=lambda pair: pair[0], reverse=True)
        trimmed = [evt for _, evt in events[:_TIMELINE_LIMIT]]
        return DashboardTimeline(events=trimmed, generated_at=w.now)

    @staticmethod
    def _hhmm(dt: datetime) -> str:
        return dt.astimezone(timezone.utc).strftime("%H:%M")

    @classmethod
    def _goal_event(cls, g: Goal) -> tuple[datetime, TimelineEvent]:
        return g.created_at, TimelineEvent(
            id=f"goal-{g.id}",
            title="Goal created",
            detail=g.title,
            time=cls._hhmm(g.created_at),
            accent="violet",
        )

    @classmethod
    def _run_event(cls, r: AgentRun, agent_name: str) -> tuple[datetime, TimelineEvent]:
        return r.started_at, TimelineEvent(
            id=f"run-{r.id}",
            title=f"{agent_name} ran",
            detail=f"Run {r.status.value}",
            time=cls._hhmm(r.started_at),
            accent=_RUN_ACCENT.get(r.status.value, "cyan"),
        )

    @classmethod
    def _approval_event(cls, a: Approval) -> tuple[datetime, TimelineEvent]:
        return a.created_at, TimelineEvent(
            id=f"approval-{a.id}",
            title="Approval gate",
            detail=f"{a.action_type} · {a.status.value}",
            time=cls._hhmm(a.created_at),
            accent="emerald",
        )

    async def get_conversations(self) -> DashboardConversations:
        """Recent correlated message threads (cross-agent collaboration units)."""
        s = self.session
        stats = await repo.recent_thread_stats(s, _CONVERSATIONS_LIMIT)
        cids = [cid for cid, _, _, _ in stats]
        latest = {m.correlation_id: m for m in await repo.latest_messages_for(s, cids)}

        conversations: list[ConversationThread] = []
        for cid, last_at, count, senders in stats:
            msg = latest.get(cid)
            conversations.append(
                ConversationThread(
                    id=str(cid),
                    title=self._thread_title(msg),
                    snippet=self._thread_snippet(msg),
                    participants=sorted(senders),
                    message_count=count,
                    time=self._hhmm(last_at),
                )
            )
        return DashboardConversations(
            conversations=conversations,
            generated_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _thread_title(msg: Message | None) -> str:
        if msg is None:
            return "Thread"
        payload = msg.payload or {}
        return str(
            payload.get("title")
            or payload.get("goal")
            or payload.get("subject")
            or msg.topic
        )

    @staticmethod
    def _thread_snippet(msg: Message | None) -> str:
        if msg is None:
            return ""
        payload = msg.payload or {}
        return str(
            payload.get("summary")
            or payload.get("message")
            or payload.get("text")
            or f"{msg.type.value} · {msg.topic}"
        )

    # ── Unified timeline (Part 6) — everything from the event bus ─────────────
    _TIMELINE_CATEGORIES = [
        "ceo", "delegation", "news", "action", "email", "reflection",
        "knowledge", "memory", "approval", "goal", "system",
    ]
    _TIMELINE_PREFIXES = ["events.", "approvals.", "run."]

    async def get_unified_timeline(
        self, *, limit: int = 60, before: datetime | None = None, category: str | None = None
    ) -> UnifiedTimeline:
        """A single chronological stream of everything the system did, sourced
        entirely from the persisted bus messages (no duplicate storage)."""
        # Over-fetch when filtering so a category still fills the page.
        fetch = limit * 3 if category else limit
        rows = await repo.messages_for_timeline(
            self.session, limit=fetch, before=before, topic_prefixes=self._TIMELINE_PREFIXES
        )
        events = [self._to_unified(m) for m in rows]
        if category:
            events = [e for e in events if e.category == category]
        return UnifiedTimeline(
            events=events[:limit],
            categories=self._TIMELINE_CATEGORIES,
            generated_at=datetime.now(timezone.utc),
        )

    @classmethod
    def _to_unified(cls, m: Message) -> UnifiedEvent:
        payload = m.payload or {}
        event = str(payload.get("event", "")) or m.topic.rsplit(".", 1)[-1]
        category, accent = cls._classify(m.topic, event, payload)
        title = str(
            payload.get("title")
            or payload.get("goal")
            or payload.get("subject")
            or event.replace(".", " ").replace("_", " ").title()
        )
        detail = str(
            payload.get("summary")
            or payload.get("message")
            or payload.get("rationale")
            or payload.get("notes")
            or f"{m.sender} · {m.topic}"
        )
        return UnifiedEvent(
            id=str(m.id),
            category=category,
            topic=m.topic,
            title=title[:160],
            detail=detail[:280],
            sender=m.sender,
            accent=accent,
            created_at=m.created_at,
        )

    @staticmethod
    def _classify(topic: str, event: str, payload: dict) -> tuple[str, str]:
        if topic.startswith("approvals."):
            return "approval", "rose"
        if topic.startswith("run."):
            return "delegation", "blue"
        if topic == "events.news":
            return "news", "cyan"
        if topic == "events.knowledge":
            return "knowledge", "emerald"
        if topic == "events.memory":
            return "memory", "violet"
        if topic == "events.goal":
            return "goal", "violet"
        if topic == "events.action":
            return ("email" if payload.get("to") or payload.get("subject") else "action"), "amber"
        if topic == "events.ceo":
            return ("reflection" if event == "reflection" else "ceo"), (
                "blue" if event == "reflection" else "violet"
            )
        return "system", "slate"

    # ── Executive brief / daily planner (Parts 1 & 3) ────────────────────────
    async def get_brief(self) -> DashboardBrief:
        """The morning brief + today's plan, aggregated from live data only.

        Composes existing repositories/services (goals, opportunities, approvals,
        news, reflections) plus the shared schedule registry — no new storage and
        no LLM call, so it is always available (never blocked by a rate limit)."""
        from agents.core.schedules import describe_active_schedules
        from app.repositories import approvals as approvals_repo
        from app.repositories import opportunities as opp_repo
        from app.services.goals import GoalService
        from app.services.knowledge import KnowledgeService
        from shared.config import get_settings
        from shared.schemas import ApprovalStatus, GoalStatus, OpportunityStatus

        s, w = self.session, self._windows()
        settings = get_settings()
        _ACTIVE_GOAL = {
            GoalStatus.OPEN.value, GoalStatus.PLANNING.value, GoalStatus.IN_PROGRESS.value,
        }

        goals = await GoalService(s).list_goals(limit=100)
        active = [g for g in goals if g.status in _ACTIVE_GOAL]
        avg_progress = round(sum(g.progress for g in active) / len(active)) if active else 0

        opps = await opp_repo.list_opportunities(s, limit=100)
        open_opps = [
            o for o in opps
            if o.status not in {OpportunityStatus.CLOSED.value, OpportunityStatus.REJECTED.value}
        ]

        pending = await approvals_repo.list_approvals(
            s, status=ApprovalStatus.PENDING, limit=50
        )
        active_agents = await repo.count_active_agents(s)
        running_tasks = await repo.count_running_tasks(s)
        cost_today = await repo.sum_cost_between(s, w.today_start, w.now)
        news = await KnowledgeService(s).list_news(limit=5)
        reflections = await repo.recent_episodes_by_kind(s, "reflection", 5)

        # Recommendations from the CEO's most recent reflections — only the
        # meaningful ``notes`` it chose to record, not the boilerplate summary line.
        recommendations: list[str] = []
        for e in reflections:
            notes = ((e.meta or {}).get("reflection") or {}).get("notes")
            if notes and str(notes).strip():
                recommendations.append(str(notes).strip()[:240])
        recommendations = recommendations[:4]

        # Morning-brief bullets.
        points = [
            f"{active_agents} agent{'s' if active_agents != 1 else ''} active · "
            f"{running_tasks} task{'s' if running_tasks != 1 else ''} running.",
            f"${cost_today:.2f} spent today of the ${settings.daily_cost_cap_usd:.0f} daily cap.",
        ]
        if active:
            points.append(f"{len(active)} active goal(s), {avg_progress}% average progress.")
        if open_opps:
            points.append(
                f"{len(open_opps)} open career "
                f"opportunit{'y' if len(open_opps) == 1 else 'ies'} in the pipeline."
            )
        if news:
            points.append(f"{len(news)} recent article(s) — latest: “{news[0].title}”.")
        if pending:
            points.append(
                f"{len(pending)} action{'s' if len(pending) != 1 else ''} awaiting your approval."
            )

        # Today's priorities: approvals (most urgent) → active goals → top opportunities.
        priorities: list[BriefPriority] = []
        for a in pending[:3]:
            priorities.append(BriefPriority(
                kind="approval", title=f"Approve: {a.action_type}",
                detail=a.rationale or "Awaiting your decision", accent="rose",
                id=str(a.id), href="/approvals",
            ))
        for g in sorted(active, key=lambda x: x.priority)[:4]:
            due = f" · due {g.deadline}" if g.deadline else ""
            priorities.append(BriefPriority(
                kind="goal", title=g.title, detail=f"{g.progress}% complete{due}",
                accent="violet", id=str(g.id), href="/goals",
            ))
        for o in sorted(open_opps, key=lambda x: (x.relevance_score or 0), reverse=True)[:2]:
            priorities.append(BriefPriority(
                kind="opportunity", title=o.title,
                detail=f"{o.company or 'Unknown'} · {o.status}", accent="cyan",
                id=str(o.id), href="/career",
            ))

        hour = w.now.hour
        greeting = (
            "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        )
        if pending:
            headline = (
                f"{len(pending)} approval(s) need you · {len(active)} goal(s) in motion."
            )
        elif active:
            headline = (
                f"{len(active)} active goal(s) at {avg_progress}% · "
                f"{running_tasks} task(s) running."
            )
        else:
            headline = "All clear — no pending approvals. Set a goal to get started."

        schedules = [ScheduleInfo(**d) for d in describe_active_schedules(settings)]

        return DashboardBrief(
            greeting=greeting,
            headline=headline,
            summary_points=points,
            priorities=priorities[:8],
            recommendations=recommendations,
            active_schedules=schedules,
            goals_active=len(active),
            goals_avg_progress=avg_progress,
            approvals_pending=len(pending),
            opportunities_open=len(open_opps),
            generated_at=w.now,
        )

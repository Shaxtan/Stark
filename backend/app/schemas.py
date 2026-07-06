"""Pydantic request/response schemas for the control-plane API."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class LoginRequest(BaseModel):
    email: str
    password: str
    totp: str | None = None  # reserved for MFA (H-01); ignored until enabled


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    name: str | None = None
    role: str
    totp_enabled: bool = False  # whether the user has MFA active


class LoginResponse(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"


# ── MFA / TOTP (H-21) ───────────────────────────────────────────────────────
class MfaSetupResponse(BaseModel):
    """Enrolment payload — show the secret/QR once, then confirm with a code."""

    secret: str
    otpauth_uri: str


class MfaCodeRequest(BaseModel):
    code: str


class MfaStatusResponse(BaseModel):
    enabled: bool
    detail: str = ""


# ── Dashboard ───────────────────────────────────────────────────────────────
class MetricStat(BaseModel):
    """One summary KPI. ``value`` is raw; the client formats per ``unit``."""

    key: str
    label: str
    value: float
    unit: str  # "count" | "usd" | "percent"
    delta: float  # percent change vs. the prior window (0 when not applicable)


class DashboardSummary(BaseModel):
    metrics: list[MetricStat]
    generated_at: datetime


class ActivityPoint(BaseModel):
    """One hourly bucket of the agent-activity series."""

    t: str  # hour label, e.g. "14:00"
    value: int


class DashboardActivity(BaseModel):
    """Agent throughput over the last 24 hours (hourly buckets)."""

    series: list[ActivityPoint]
    peak: int
    total: int
    generated_at: datetime


class FeedEvent(BaseModel):
    """One row in the live activity feed (derived from a bus message).

    ``title``/``publisher``/``url`` are optional presentation fields surfaced
    from richer event payloads (e.g. ``events.news`` article metadata); they do
    not change the underlying bus-event schema. ``created_at`` lets the client
    render a live relative timestamp.
    """

    id: uuid.UUID
    agent: str
    topic: str
    message: str
    time: str  # "HH:MM" UTC
    status: str  # operational | busy | paused | error
    created_at: datetime | None = None
    title: str | None = None
    publisher: str | None = None
    url: str | None = None


class DashboardEvents(BaseModel):
    events: list[FeedEvent]
    generated_at: datetime


class ReflectionItem(BaseModel):
    id: uuid.UUID
    content: str
    importance: int
    created_at: datetime


class ConsolidationItem(BaseModel):
    content: str
    source_episode: str | None = None
    confidence: float | None = None
    created_at: datetime


class SchedulerItem(BaseModel):
    run_id: uuid.UUID
    agent: str
    schedule: str | None = None
    status: str
    started_at: datetime
    ended_at: datetime | None = None
    cost_usd: float = 0.0


class DecisionItem(BaseModel):
    run_id: str | None = None
    event: str
    detail: str
    created_at: datetime


class DashboardIntelligence(BaseModel):
    """Learning/autonomy panels for the CEO dashboard (Phase 6, Objective 6).

    Reflection timeline, knowledge-consolidation events, scheduler history, and
    the CEO decision log — all derived from existing tables (episodes, messages,
    agent_runs); no new storage.
    """

    reflections: list[ReflectionItem]
    consolidations: list[ConsolidationItem]
    scheduler: list[SchedulerItem]
    decisions: list[DecisionItem]
    generated_at: datetime


class ActionItem(BaseModel):
    """One external action (from an ``events.action`` bus event)."""

    channel: str  # e.g. "gmail"
    event: str  # email.sent | email.action
    summary: str
    to: str | None = None
    subject: str | None = None
    sent: bool = False
    created_at: datetime


class DashboardActions(BaseModel):
    """External-action observability (Phase 7): pending approvals + action timeline.

    Pending approvals reuse the approvals store; the timeline/sent-emails come from
    ``events.action`` — no new storage.
    """

    pending_approvals: list[ApprovalOut]
    actions: list[ActionItem]
    sent_count: int
    generated_at: datetime


class NewsArticleOut(BaseModel):
    """A stored news article (kb_documents ``doc_type='news'``) for the UI feed.

    Presentation projection over the knowledge base — no new storage. ``url`` is
    the document ``source``; ``publisher``/``published``/``summary`` come from the
    document metadata written by the News agent's ``fetch_news`` tool.
    """

    id: uuid.UUID
    title: str
    url: str | None = None
    publisher: str | None = None
    published: str | None = None
    summary: str | None = None
    created_at: datetime


class KnowledgeSearchHit(BaseModel):
    """One retrieval hit over the knowledge base."""

    title: str | None = None
    source: str | None = None
    snippet: str
    score: float | None = None  # semantic similarity in [0, 1]; null for keyword


class KnowledgeSearchResponse(BaseModel):
    """Retrieval results plus the mode that produced them.

    ``mode`` ∈ {semantic, keyword, keyword_fallback, empty} so callers can show
    whether semantic search was active or the keyword fallback was used.
    """

    results: list[KnowledgeSearchHit]
    count: int
    mode: str


class DashboardHero(BaseModel):
    """Overall system status for the hero card."""

    status: str  # "operational" | "degraded" | "paused"
    status_label: str
    active_agents: int
    total_agents: int
    running_tasks: int
    cost_today: float
    uptime_seconds: float
    paused: bool = False  # kill switch engaged (H-21)
    generated_at: datetime


# ── System control / kill switch (H-21) ─────────────────────────────────────
class KillSwitchRequest(BaseModel):
    totp: str | None = None  # required when the deciding admin has MFA enabled
    reason: str | None = None


class SystemStatus(BaseModel):
    paused: bool
    detail: str = ""


# ── Knowledge graph (semantic memory fabric) ─────────────────────────────────
class GraphNode(BaseModel):
    """One node in the semantic-memory graph (a fact subject cluster)."""

    id: str  # the subject string (stable key)
    label: str
    weight: int  # number of facts under this subject


class GraphEdge(BaseModel):
    """A co-occurrence link between two subjects (facts sharing a source episode)."""

    source: str
    target: str
    weight: int  # number of shared source episodes


class GraphCategory(BaseModel):
    """A headline cluster shown as a legend tag (top subjects by fact count)."""

    label: str
    count: int


class DashboardKnowledgeGraph(BaseModel):
    """Semantic memory fabric: top subject nodes + their co-occurrence edges."""

    nodes: list[GraphNode]
    edges: list[GraphEdge]
    categories: list[GraphCategory]
    total_facts: int  # full fabric size (badge)
    generated_at: datetime


# ── System timeline (today's loop) ───────────────────────────────────────────
class TimelineEvent(BaseModel):
    """One chronological entry in today's system loop."""

    id: str
    title: str
    detail: str
    time: str  # "HH:MM" UTC
    accent: str  # blue | cyan | emerald | violet


class DashboardTimeline(BaseModel):
    events: list[TimelineEvent]
    generated_at: datetime


# ── Recent conversations (agent threads) ─────────────────────────────────────
class ConversationThread(BaseModel):
    """A correlated message thread (one unit of cross-agent collaboration)."""

    id: str  # correlation_id
    title: str
    snippet: str
    participants: list[str]
    message_count: int
    time: str  # "HH:MM" UTC of the latest message


class DashboardConversations(BaseModel):
    conversations: list[ConversationThread]
    generated_at: datetime


# ── Agent platform (Phase 3) ─────────────────────────────────────────────────
class ToolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    input_schema: dict
    side_effecting: bool
    enabled: bool


class ModelOut(BaseModel):
    """A selectable model from the catalog (Model Selection)."""

    id: str
    provider: str
    tier: str
    context_window: int
    input_per_mtok: float
    output_per_mtok: float
    description: str


class RunSummary(BaseModel):
    """Compact run info embedded in an agent list row."""

    id: uuid.UUID
    status: str
    trigger: str
    started_at: datetime
    ended_at: datetime | None = None


class AgentOut(BaseModel):
    """Registry list row."""

    id: uuid.UUID
    name: str
    type: str
    status: str
    description: str | None = None
    model: str | None = None
    enabled: bool
    config: dict
    tool_count: int
    last_run: RunSummary | None = None
    created_at: datetime


class AgentDetail(AgentOut):
    """Full agent view: adds assigned tools."""

    tools: list[ToolOut]


class AgentCreate(BaseModel):
    name: str
    type: str = "tool"
    description: str | None = None
    model: str | None = None
    config: dict = {}
    enabled: bool = True
    tool_ids: list[uuid.UUID] = []


class AgentUpdate(BaseModel):
    description: str | None = None
    model: str | None = None
    type: str | None = None
    config: dict | None = None
    enabled: bool | None = None
    tool_ids: list[uuid.UUID] | None = None


class PromptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_id: uuid.UUID | None = None
    name: str
    content: str
    version: int
    is_active: bool
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class PromptCreate(BaseModel):
    name: str = "system"
    content: str
    description: str | None = None
    activate: bool = True


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_id: uuid.UUID
    status: str
    trigger: str
    started_at: datetime
    ended_at: datetime | None = None
    tokens_in: int
    tokens_out: int
    cost_usd: float
    error: str | None = None


class RunDetail(RunOut):
    trace_id: str | None = None
    input: dict
    output: dict


class RunGraphNode(BaseModel):
    """One node in the CEO execution graph (the root run or a delegated sub-run)."""

    run_id: uuid.UUID
    agent: str
    status: str
    trigger: str
    summary: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    started_at: datetime
    ended_at: datetime | None = None


class RunGraph(BaseModel):
    """A CEO orchestration run reconstructed for the dashboard.

    ``root`` is the orchestrator run; ``children`` are its delegated agent runs
    (via ``parent_run_id``). ``plan``/``reflection`` are extracted from the run's
    recorded tool outputs; ``tools_used`` and ``memory_updates`` summarize the
    orchestration for the timeline. No new storage — all derived from persisted
    run data.
    """

    root: RunGraphNode
    children: list[RunGraphNode]
    plan: dict | None = None
    reflection: dict | None = None
    tools_used: list[str] = []
    memory_updates: list[str] = []
    total_cost_usd: float = 0.0


class LogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    level: str
    node: str | None = None
    message: str
    data: dict
    created_at: datetime


class RunTriggerRequest(BaseModel):
    input: dict = {}
    trigger: str = "manual"


class RunCreated(BaseModel):
    run_id: uuid.UUID
    status: str = "running"


# ── Approvals (HITL tool gating, H-11) ─────────────────────────────────────
class ApprovalOut(BaseModel):
    """A pending/decided approval for a gated, side-effecting action."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_id: uuid.UUID
    action_type: str
    action_payload: dict
    risk: str
    status: str
    rationale: str | None = None
    decided_by: uuid.UUID | None = None
    decided_at: datetime | None = None
    created_at: datetime


# ── Metrics (observability) ────────────────────────────────────────────────
class MetricSeriesPoint(BaseModel):
    t: str
    value: float


class AgentCost(BaseModel):
    agent: str
    cost_usd: float


class CostMetrics(BaseModel):
    today_usd: float
    cap_usd: float
    percent_of_cap: float
    by_agent: list[AgentCost]
    series: list[MetricSeriesPoint]


class ThroughputMetrics(BaseModel):
    total_runs: int
    success: int
    error: int
    running: int
    success_rate: float
    latency_p50_ms: float | None = None
    latency_p95_ms: float | None = None
    queue_depth: int
    series: list[MetricSeriesPoint]


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    totp: str | None = None  # required when MFA is enforced for approvals (H-21)


class ApprovalDecisionResponse(BaseModel):
    approval: ApprovalOut
    executed: bool  # True when an approved action was run
    result: dict | None = None
    detail: str


# ── Opportunities (Career domain, Phase 4 M4) ──────────────────────────────
class OpportunityBase(BaseModel):
    title: str
    company: str | None = None
    location: str | None = None
    source: str | None = None
    url: str | None = None
    description: str | None = None
    relevance_score: float | None = None
    notes: str | None = None
    details: dict = {}


class OpportunityCreate(OpportunityBase):
    status: str = "discovered"


class OpportunityUpdate(BaseModel):
    """Partial update — only provided fields are applied."""

    title: str | None = None
    company: str | None = None
    location: str | None = None
    source: str | None = None
    url: str | None = None
    description: str | None = None
    status: str | None = None
    relevance_score: float | None = None
    notes: str | None = None
    details: dict | None = None


class OpportunityStatusUpdate(BaseModel):
    status: str


class OpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    company: str | None = None
    location: str | None = None
    source: str | None = None
    url: str | None = None
    description: str | None = None
    status: str
    relevance_score: float | None = None
    notes: str | None = None
    details: dict
    created_at: datetime
    updated_at: datetime


# ── Goals & Tasks (the work graph, Phase 8 Part 2) ─────────────────────────
class MilestoneIn(BaseModel):
    """A milestone on the way to a goal (id assigned server-side if omitted)."""

    id: str | None = None
    title: str
    done: bool = False
    due: str | None = None  # ISO date


class Milestone(BaseModel):
    id: str
    title: str
    done: bool = False
    due: str | None = None


class GoalLinks(BaseModel):
    """Cross-links from a goal to the rest of the system (ids only, no dup storage)."""

    memories: list[str] = []
    opportunities: list[str] = []
    plans: list[str] = []  # CEO plan run_ids
    runs: list[str] = []  # agent run ids that advanced this goal
    actions: list[str] = []  # external-action message ids


class GoalCreate(BaseModel):
    title: str
    description: str | None = None
    priority: int = 5
    status: str = "open"
    deadline: str | None = None
    success_criteria: list[str] = []
    milestones: list[MilestoneIn] = []


class GoalUpdate(BaseModel):
    """Partial update — only provided fields are applied."""

    title: str | None = None
    description: str | None = None
    priority: int | None = None
    status: str | None = None
    deadline: str | None = None
    success_criteria: list[str] | None = None
    milestones: list[MilestoneIn] | None = None
    progress: int | None = None  # explicit override (0-100)
    links: GoalLinks | None = None


class GoalOut(BaseModel):
    """A goal as a first-class object — flat fields the UI renders directly."""

    id: uuid.UUID
    title: str
    description: str | None = None
    status: str
    source: str
    priority: int
    deadline: str | None = None
    success_criteria: list[str] = []
    milestones: list[Milestone] = []
    progress: int = 0  # effective 0-100 (from milestones, explicit, or status)
    links: GoalLinks = GoalLinks()
    task_count: int = 0
    created_at: datetime
    updated_at: datetime


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    goal_id: uuid.UUID | None = None
    assigned_agent: uuid.UUID | None = None
    assigned_agent_name: str | None = None
    parent_task_id: uuid.UUID | None = None
    title: str
    status: str
    priority: int
    depends_on: list[uuid.UUID] = []
    scheduled_for: datetime | None = None
    created_at: datetime
    updated_at: datetime


class GoalDetail(GoalOut):
    """A goal plus its decomposed tasks (the work graph under it)."""

    tasks: list[TaskOut] = []


# ── Executive brief / daily planner (Phase 8, Parts 1 & 3) ─────────────────
class BriefPriority(BaseModel):
    """One item on Today's Priorities (a goal, milestone, approval, or opportunity)."""

    kind: str  # approval | goal | milestone | opportunity
    title: str
    detail: str
    accent: str  # blue | cyan | emerald | violet | amber | rose
    id: str | None = None
    href: str | None = None


class ScheduleInfo(BaseModel):
    name: str
    category: str  # system | news | memory | ceo
    cadence: str
    enabled: bool


class DashboardBrief(BaseModel):
    """The morning brief + today's plan — aggregated from live system data only."""

    greeting: str
    headline: str
    summary_points: list[str]
    priorities: list[BriefPriority]
    recommendations: list[str]
    active_schedules: list[ScheduleInfo]
    goals_active: int
    goals_avg_progress: int
    approvals_pending: int
    opportunities_open: int
    generated_at: datetime


# ── Knowledge Explorer (Phase 8, Part 5) ────────────────────────────────────
class EpisodeOut(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID | None = None
    agent_name: str | None = None
    kind: str
    content: str
    importance: int
    meta: dict = {}
    created_at: datetime


class FactOut(BaseModel):
    id: uuid.UUID
    subject: str | None = None
    content: str
    confidence: float | None = None
    source_episode: uuid.UUID | None = None
    has_embedding: bool = False
    score: float | None = None  # similarity, set on semantic search
    created_at: datetime


class FactSearchResponse(BaseModel):
    results: list[FactOut]
    count: int
    mode: str  # semantic | keyword | browse


class PlaybookOut(BaseModel):
    id: uuid.UUID
    name: str
    agent_scope: str | None = None
    version: int
    steps: dict
    created_at: datetime


# ── Unified Timeline (Phase 8, Part 6) ──────────────────────────────────────
class UnifiedEvent(BaseModel):
    id: str
    category: str  # ceo | delegation | news | action | reflection | knowledge | approval | schedule | email | system
    topic: str
    title: str
    detail: str
    sender: str
    accent: str
    created_at: datetime


class UnifiedTimeline(BaseModel):
    events: list[UnifiedEvent]
    categories: list[str]
    generated_at: datetime


# ── Intelligence metrics (Phase 8, Part 8) ──────────────────────────────────
class IntelStat(BaseModel):
    key: str
    label: str
    value: float
    unit: str = "count"  # count | percent | usd
    group: str = "general"


class AgentPerformance(BaseModel):
    agent: str
    runs: int
    success: int
    error: int
    success_rate: float
    cost_usd: float


class IntelligenceMetrics(BaseModel):
    stats: list[IntelStat]
    agent_performance: list[AgentPerformance]
    generated_at: datetime


# ── Integrations status (Phase 8, Part 7) ───────────────────────────────────
class IntegrationStatus(BaseModel):
    name: str
    category: str  # Datastore | Bus/cache | LLM | Embeddings | Email | Observability | News
    connected: bool
    detail: str

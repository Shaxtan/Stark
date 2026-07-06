// Typed API client for the FastAPI control plane (MVP §12).
// All calls go through the Next rewrite proxy (/api/v1 → api:8000) and include
// credentials so the HttpOnly session cookie round-trips.

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/v1";

export class ApiError extends Error {
  status: number;
  data: unknown;
  constructor(message: string, status: number, data: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  const raw = await res.text();
  let data: unknown = null;
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = raw; // non-JSON body (e.g. a proxy 502 HTML page)
    }
  }

  if (!res.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : typeof data === "string" && data
          ? data
          : res.statusText;
    throw new ApiError(detail, res.status, data);
  }
  return data as T;
}

export interface User {
  id: string;
  email: string;
  name: string | null;
  role: string;
  totp_enabled: boolean;
}

export interface SystemStatus {
  paused: boolean;
  detail: string;
}

export interface MfaSetup {
  secret: string;
  otpauth_uri: string;
}

export interface MfaStatus {
  enabled: boolean;
  detail: string;
}

export interface LoginResponse {
  user: User;
  access_token: string;
  token_type: string;
}

export interface MetricStat {
  key: string;
  label: string;
  value: number;
  unit: "count" | "usd" | "percent" | string;
  delta: number;
}

export interface DashboardSummary {
  metrics: MetricStat[];
  generated_at: string;
}

// A `type` alias (not an interface) so it carries an implicit index signature
// and is assignable to the chart's `Record<string, string | number>` data shape.
export type ActivityPoint = {
  t: string;
  value: number;
};

export interface DashboardActivity {
  series: ActivityPoint[];
  peak: number;
  total: number;
  generated_at: string;
}

export interface FeedEvent {
  id: string;
  agent: string;
  topic: string;
  message: string;
  time: string;
  status: string;
  created_at?: string | null;
  title?: string | null;
  publisher?: string | null;
  url?: string | null;
}

export interface DashboardEvents {
  events: FeedEvent[];
  generated_at: string;
}

export interface ReflectionItem {
  id: string;
  content: string;
  importance: number;
  created_at: string;
}

export interface ConsolidationItem {
  content: string;
  source_episode: string | null;
  confidence: number | null;
  created_at: string;
}

export interface SchedulerItem {
  run_id: string;
  agent: string;
  schedule: string | null;
  status: string;
  started_at: string;
  ended_at: string | null;
  cost_usd: number;
}

export interface DecisionItem {
  run_id: string | null;
  event: string;
  detail: string;
  created_at: string;
}

export interface DashboardIntelligence {
  reflections: ReflectionItem[];
  consolidations: ConsolidationItem[];
  scheduler: SchedulerItem[];
  decisions: DecisionItem[];
  generated_at: string;
}

export interface Approval {
  id: string;
  agent_id: string;
  action_type: string;
  action_payload: Record<string, unknown>;
  risk: string; // auto | approve | deny
  status: string; // pending | approved | rejected
  rationale: string | null;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
}

export interface ApprovalDecisionResponse {
  approval: Approval;
  executed: boolean;
  result: Record<string, unknown> | null;
  detail: string;
}

export interface ActionItem {
  channel: string;
  event: string;
  summary: string;
  to: string | null;
  subject: string | null;
  sent: boolean;
  created_at: string;
}

export interface DashboardActions {
  pending_approvals: Approval[];
  actions: ActionItem[];
  sent_count: number;
  generated_at: string;
}

export interface BriefPriority {
  kind: string; // approval | goal | milestone | opportunity
  title: string;
  detail: string;
  accent: string;
  id: string | null;
  href: string | null;
}

export interface ScheduleInfo {
  name: string;
  category: string; // system | news | memory | ceo
  cadence: string;
  enabled: boolean;
}

export interface DashboardBrief {
  greeting: string;
  headline: string;
  summary_points: string[];
  priorities: BriefPriority[];
  recommendations: string[];
  active_schedules: ScheduleInfo[];
  goals_active: number;
  goals_avg_progress: number;
  approvals_pending: number;
  opportunities_open: number;
  generated_at: string;
}

export interface HeroData {
  status: "operational" | "degraded" | string;
  status_label: string;
  active_agents: number;
  total_agents: number;
  running_tasks: number;
  cost_today: number;
  uptime_seconds: number;
  paused: boolean;
  generated_at: string;
}

export interface GraphNode {
  id: string;
  label: string;
  weight: number;
}

export interface GraphEdge {
  source: string;
  target: string;
  weight: number;
}

export interface GraphCategory {
  label: string;
  count: number;
}

export interface KnowledgeGraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  categories: GraphCategory[];
  total_facts: number;
  generated_at: string;
}

export interface TimelineEvent {
  id: string;
  title: string;
  detail: string;
  time: string;
  accent: "blue" | "cyan" | "emerald" | "violet" | string;
}

export interface DashboardTimeline {
  events: TimelineEvent[];
  generated_at: string;
}

export interface ConversationThread {
  id: string;
  title: string;
  snippet: string;
  participants: string[];
  message_count: number;
  time: string;
}

export interface DashboardConversations {
  conversations: ConversationThread[];
  generated_at: string;
}

// ── Agent platform (Phase 3) ────────────────────────────────────────────────
export interface ToolInfo {
  id: string;
  name: string;
  description: string | null;
  input_schema: Record<string, unknown>;
  side_effecting: boolean;
  enabled: boolean;
}

export interface ModelInfo {
  id: string;
  provider: string;
  tier: string;
  context_window: number;
  input_per_mtok: number;
  output_per_mtok: number;
  description: string;
}

export interface RunSummary {
  id: string;
  status: string;
  trigger: string;
  started_at: string;
  ended_at: string | null;
}

export interface AgentSummary {
  id: string;
  name: string;
  type: string;
  status: string; // idle | running | degraded | offline
  description: string | null;
  model: string | null;
  enabled: boolean;
  config: Record<string, unknown>;
  tool_count: number;
  last_run: RunSummary | null;
  created_at: string;
}

export interface AgentDetail extends AgentSummary {
  tools: ToolInfo[];
}

export interface AgentCreate {
  name: string;
  type?: string;
  description?: string | null;
  model?: string | null;
  config?: Record<string, unknown>;
  enabled?: boolean;
  tool_ids?: string[];
}

export interface AgentUpdate {
  description?: string | null;
  model?: string | null;
  type?: string;
  config?: Record<string, unknown>;
  enabled?: boolean;
  tool_ids?: string[];
}

export interface Prompt {
  id: string;
  agent_id: string | null;
  name: string;
  content: string;
  version: number;
  is_active: boolean;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface AgentRun {
  id: string;
  agent_id: string;
  status: string; // running | success | error | timeout
  trigger: string;
  started_at: string;
  ended_at: string | null;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  error: string | null;
}

export interface AgentRunDetail extends AgentRun {
  trace_id: string | null;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
}

export interface RunGraphNode {
  run_id: string;
  agent: string;
  status: string;
  trigger: string;
  summary: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  started_at: string;
  ended_at: string | null;
}

export interface PlanSubtask {
  index: number;
  title: string;
  agent: string;
  depends_on: number[];
  rationale: string | null;
}

export interface ExecutionPlan {
  goal: string;
  subtasks: PlanSubtask[];
  execution_order: number[];
  agents: string[];
  estimated_cost_usd: number;
}

export interface Reflection {
  succeeded: boolean;
  complete: boolean;
  worked: string[];
  failed: string[];
  notes: string | null;
}

export interface RunGraph {
  root: RunGraphNode;
  children: RunGraphNode[];
  plan: ExecutionPlan | null;
  reflection: Reflection | null;
  tools_used: string[];
  memory_updates: string[];
  total_cost_usd: number;
}

export interface AgentLog {
  id: string;
  run_id: string;
  level: string;
  node: string | null;
  message: string;
  data: Record<string, unknown>;
  created_at: string;
}

export interface RunCreated {
  run_id: string;
  status: string;
}

// ── Career / Opportunities (Phase 4 M4/M5) ─────────────────────────────────
export interface Opportunity {
  id: string;
  title: string;
  company: string | null;
  location: string | null;
  source: string | null;
  url: string | null;
  description: string | null;
  status: string; // discovered | interested | applied | interviewing | offer | rejected | closed
  relevance_score: number | null;
  notes: string | null;
  details: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface OpportunityInput {
  title: string;
  company?: string | null;
  location?: string | null;
  source?: string | null;
  url?: string | null;
  description?: string | null;
  status?: string;
  relevance_score?: number | null;
  notes?: string | null;
}

export const OPPORTUNITY_STATUSES = [
  "discovered",
  "interested",
  "applied",
  "interviewing",
  "offer",
  "rejected",
  "closed",
] as const;

// ── Goals & Tasks (work graph, Phase 8) ─────────────────────────────────────
export interface Milestone {
  id: string;
  title: string;
  done: boolean;
  due: string | null;
}

export interface GoalLinks {
  memories: string[];
  opportunities: string[];
  plans: string[];
  runs: string[];
  actions: string[];
}

export interface Goal {
  id: string;
  title: string;
  description: string | null;
  status: string;
  source: string;
  priority: number;
  deadline: string | null;
  success_criteria: string[];
  milestones: Milestone[];
  progress: number;
  links: GoalLinks;
  task_count: number;
  created_at: string;
  updated_at: string;
}

export interface Task {
  id: string;
  goal_id: string | null;
  assigned_agent: string | null;
  assigned_agent_name: string | null;
  parent_task_id: string | null;
  title: string;
  status: string;
  priority: number;
  depends_on: string[];
  scheduled_for: string | null;
  created_at: string;
  updated_at: string;
}

export interface GoalDetail extends Goal {
  tasks: Task[];
}

export interface MilestoneInput {
  id?: string;
  title: string;
  done?: boolean;
  due?: string | null;
}

export interface GoalInput {
  title: string;
  description?: string | null;
  priority?: number;
  status?: string;
  deadline?: string | null;
  success_criteria?: string[];
  milestones?: MilestoneInput[];
}

export interface GoalUpdateInput extends Partial<GoalInput> {
  progress?: number;
  links?: GoalLinks;
}

export const GOAL_STATUSES = [
  "open",
  "planning",
  "in_progress",
  "done",
  "failed",
  "cancelled",
] as const;

export interface NewsArticle {
  id: string;
  title: string;
  url: string | null;
  publisher: string | null;
  published: string | null;
  summary: string | null;
  created_at: string;
}

export interface KnowledgeSearchHit {
  title: string | null;
  source: string | null;
  snippet: string;
  score: number | null;
}

export interface KnowledgeSearchResponse {
  results: KnowledgeSearchHit[];
  count: number;
  mode: string; // semantic | keyword | keyword_fallback | empty
}

// ── Knowledge Explorer (Phase 8, Part 5) ────────────────────────────────────
export interface EpisodeItem {
  id: string;
  agent_id: string | null;
  agent_name: string | null;
  kind: string;
  content: string;
  importance: number;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface FactItem {
  id: string;
  subject: string | null;
  content: string;
  confidence: number | null;
  source_episode: string | null;
  has_embedding: boolean;
  score: number | null;
  created_at: string;
}

export interface FactSearchResponse {
  results: FactItem[];
  count: number;
  mode: string; // semantic | keyword | browse
}

export interface PlaybookItem {
  id: string;
  name: string;
  agent_scope: string | null;
  version: number;
  steps: Record<string, unknown>;
  created_at: string;
}

// ── Unified Timeline (Phase 8, Part 6) ──────────────────────────────────────
export interface UnifiedEvent {
  id: string;
  category: string;
  topic: string;
  title: string;
  detail: string;
  sender: string;
  accent: string;
  created_at: string;
}

export interface UnifiedTimeline {
  events: UnifiedEvent[];
  categories: string[];
  generated_at: string;
}

// ── Intelligence metrics (Phase 8, Part 8) ──────────────────────────────────
export interface IntelStat {
  key: string;
  label: string;
  value: number;
  unit: string; // count | percent | usd
  group: string;
}

export interface AgentPerformance {
  agent: string;
  runs: number;
  success: number;
  error: number;
  success_rate: number;
  cost_usd: number;
}

export interface IntegrationStatus {
  name: string;
  category: string;
  connected: boolean;
  detail: string;
}

export interface IntelligenceMetrics {
  stats: IntelStat[];
  agent_performance: AgentPerformance[];
  generated_at: string;
}

export const api = {
  // Auth (H-01)
  login: (email: string, password: string, totp?: string) =>
    request<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password, totp: totp || null }),
    }),
  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),
  me: () => request<User>("/auth/me"),
  // MFA / TOTP (H-21)
  mfaSetup: () => request<MfaSetup>("/auth/mfa/setup", { method: "POST" }),
  mfaActivate: (code: string) =>
    request<MfaStatus>("/auth/mfa/activate", { method: "POST", body: JSON.stringify({ code }) }),
  mfaDisable: (code: string) =>
    request<MfaStatus>("/auth/mfa/disable", { method: "POST", body: JSON.stringify({ code }) }),

  // Dashboard (Phase 2.1 / 2.2)
  dashboardSummary: () => request<DashboardSummary>("/dashboard/summary"),
  dashboardHero: () => request<HeroData>("/dashboard/hero"),
  dashboardBrief: () => request<DashboardBrief>("/dashboard/brief"),
  dashboardActivity: () => request<DashboardActivity>("/dashboard/activity"),
  dashboardEvents: () => request<DashboardEvents>("/dashboard/events"),
  dashboardIntelligence: () =>
    request<DashboardIntelligence>("/dashboard/intelligence"),
  dashboardKnowledgeGraph: () =>
    request<KnowledgeGraphData>("/dashboard/knowledge-graph"),
  dashboardTimeline: () => request<DashboardTimeline>("/dashboard/timeline"),
  dashboardConversations: () =>
    request<DashboardConversations>("/dashboard/conversations"),

  // Knowledge base
  listNews: (limit = 50) =>
    request<NewsArticle[]>(`/knowledge/news?limit=${limit}`),

  // Knowledge Explorer (Phase 8) — memory tiers
  listEpisodes: (params: { kind?: string; limit?: number; offset?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.kind) qs.set("kind", params.kind);
    if (params.limit != null) qs.set("limit", String(params.limit));
    if (params.offset != null) qs.set("offset", String(params.offset));
    const suffix = qs.toString();
    return request<EpisodeItem[]>(`/knowledge/episodes${suffix ? `?${suffix}` : ""}`);
  },
  listFacts: (params: { q?: string; subject?: string; limit?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    if (params.subject) qs.set("subject", params.subject);
    if (params.limit != null) qs.set("limit", String(params.limit));
    const suffix = qs.toString();
    return request<FactSearchResponse>(`/knowledge/facts${suffix ? `?${suffix}` : ""}`);
  },
  listPlaybooks: () => request<PlaybookItem[]>("/knowledge/playbooks"),

  // Unified Timeline (Phase 8)
  unifiedTimeline: (params: { limit?: number; before?: string; category?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.limit != null) qs.set("limit", String(params.limit));
    if (params.before) qs.set("before", params.before);
    if (params.category) qs.set("category", params.category);
    const suffix = qs.toString();
    return request<UnifiedTimeline>(`/dashboard/unified-timeline${suffix ? `?${suffix}` : ""}`);
  },

  // Work graph — Goals & Tasks (Phase 8)
  listGoals: (params: { status?: string; limit?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.limit != null) qs.set("limit", String(params.limit));
    const suffix = qs.toString();
    return request<Goal[]>(`/goals${suffix ? `?${suffix}` : ""}`);
  },
  getGoal: (id: string) => request<GoalDetail>(`/goals/${id}`),
  createGoal: (body: GoalInput) =>
    request<Goal>("/goals", { method: "POST", body: JSON.stringify(body) }),
  updateGoal: (id: string, body: GoalUpdateInput) =>
    request<Goal>(`/goals/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  listTasks: (params: { status?: string; goal_id?: string; limit?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.goal_id) qs.set("goal_id", params.goal_id);
    if (params.limit != null) qs.set("limit", String(params.limit));
    const suffix = qs.toString();
    return request<Task[]>(`/tasks${suffix ? `?${suffix}` : ""}`);
  },
  getTask: (id: string) => request<Task>(`/tasks/${id}`),

  // Agent platform (Phase 3)
  listAgents: () => request<AgentSummary[]>("/agents"),
  getAgent: (id: string) => request<AgentDetail>(`/agents/${id}`),
  createAgent: (body: AgentCreate) =>
    request<AgentDetail>("/agents", { method: "POST", body: JSON.stringify(body) }),
  updateAgent: (id: string, body: AgentUpdate) =>
    request<AgentDetail>(`/agents/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteAgent: (id: string) =>
    request<void>(`/agents/${id}`, { method: "DELETE" }),
  listModels: () => request<ModelInfo[]>("/agents/models"),
  listTools: () => request<ToolInfo[]>("/agents/tools"),
  listAgentRuns: (id: string, limit = 50) =>
    request<AgentRun[]>(`/agents/${id}/runs?limit=${limit}`),
  runAgent: (id: string, input: Record<string, unknown> = {}, trigger = "manual") =>
    request<RunCreated>(`/agents/${id}/run`, {
      method: "POST",
      body: JSON.stringify({ input, trigger }),
    }),
  getRun: (runId: string) => request<AgentRunDetail>(`/agents/runs/${runId}`),
  getRunLogs: (runId: string) => request<AgentLog[]>(`/agents/runs/${runId}/logs`),
  runGraph: (runId: string) => request<RunGraph>(`/agents/runs/${runId}/graph`),
  listPrompts: (agentId: string) => request<Prompt[]>(`/agents/${agentId}/prompts`),
  createPrompt: (agentId: string, body: { name?: string; content: string; description?: string; activate?: boolean }) =>
    request<Prompt>(`/agents/${agentId}/prompts`, { method: "POST", body: JSON.stringify(body) }),
  activatePrompt: (promptId: string) =>
    request<Prompt>(`/agents/prompts/${promptId}/activate`, { method: "POST" }),
  agentHealth: (id: string) =>
    request<{ agent_id: string; heartbeats: { status: string; heartbeat_at: string; detail: Record<string, unknown> }[] }>(
      `/agents/${id}/health`,
    ),

  // Approvals (HITL)
  listApprovals: () => request<Approval[]>("/approvals?status=pending"),
  decideApproval: (id: string, decision: "approve" | "reject", totp?: string) =>
    request<ApprovalDecisionResponse>(`/approvals/${id}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision, totp: totp || null }),
    }),
  dashboardActions: () => request<DashboardActions>("/dashboard/actions"),

  // Knowledge (RAG)
  searchKnowledge: (q: string, limit = 8) =>
    request<KnowledgeSearchResponse>(
      `/knowledge/search?q=${encodeURIComponent(q)}&limit=${limit}`,
    ),

  // Opportunities (Career domain)
  listOpportunities: (params: { status?: string; min_score?: number; q?: string; limit?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.min_score != null) qs.set("min_score", String(params.min_score));
    if (params.q) qs.set("q", params.q);
    if (params.limit != null) qs.set("limit", String(params.limit));
    const suffix = qs.toString();
    return request<Opportunity[]>(`/opportunities${suffix ? `?${suffix}` : ""}`);
  },
  getOpportunity: (id: string) => request<Opportunity>(`/opportunities/${id}`),
  createOpportunity: (body: OpportunityInput) =>
    request<Opportunity>("/opportunities", { method: "POST", body: JSON.stringify(body) }),
  updateOpportunity: (id: string, body: Partial<OpportunityInput>) =>
    request<Opportunity>(`/opportunities/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  updateOpportunityStatus: (id: string, status: string) =>
    request<Opportunity>(`/opportunities/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  // System + metrics
  health: () => request("/system/health"),
  integrations: () => request<IntegrationStatus[]>("/system/integrations"),
  // Kill switch (H-21)
  systemStatus: () => request<SystemStatus>("/system/status"),
  killSystem: (totp?: string, reason?: string) =>
    request<SystemStatus>("/system/kill", {
      method: "POST",
      body: JSON.stringify({ totp: totp || null, reason: reason || null }),
    }),
  resumeSystem: (totp?: string) =>
    request<SystemStatus>("/system/resume", {
      method: "POST",
      body: JSON.stringify({ totp: totp || null }),
    }),
  kill: () => request("/system/kill", { method: "POST" }),
  resume: () => request("/system/resume", { method: "POST" }),
  costMetrics: () => request<CostMetrics>("/metrics/cost"),
  throughputMetrics: () => request<ThroughputMetrics>("/metrics/throughput"),
  intelligenceMetrics: () => request<IntelligenceMetrics>("/metrics/intelligence"),
};

export interface MetricSeriesPoint {
  t: string;
  value: number;
  // Index signature so the series is assignable to the chart's Datum type.
  [key: string]: string | number;
}

export interface AgentCost {
  agent: string;
  cost_usd: number;
}

export interface CostMetrics {
  today_usd: number;
  cap_usd: number;
  percent_of_cap: number;
  by_agent: AgentCost[];
  series: MetricSeriesPoint[];
}

export interface ThroughputMetrics {
  total_runs: number;
  success: number;
  error: number;
  running: number;
  success_rate: number;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
  queue_depth: number;
  series: MetricSeriesPoint[];
}

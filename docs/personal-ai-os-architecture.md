# Personal AI Operating System — Architecture & Design Specification

**Author:** Amit
**Status:** Draft v1.0
**Audience:** Engineering (solo build, scaling-ready)

---

## 0. Stack Decisions (read first)

These choices are made deliberately against your existing skill set and infrastructure so you can start building immediately rather than evaluating tooling. Each is a default you can override, with the rationale stated so you can judge the trade-off.

| Layer | Choice | Why |
|---|---|---|
| Agent runtime & orchestration | **Python 3.12 + LangGraph** | You already shipped LangGraph (Voyara). Stateful graphs model both per-agent reasoning and the CEO supervisor cleanly. |
| Typed contracts | **Pydantic v2** | Enforces message/state schemas across agents; same models power FastAPI validation. |
| Control-plane API | **FastAPI (async)** | Serves the dashboard, approval endpoints, webhooks, and agent control plane. Async fits LLM-bound I/O. |
| Task queue & workers | **arq** (Redis-backed) | Async-native, lightweight, pairs naturally with async LangGraph. (Use Celery instead if you want the larger ecosystem.) |
| Scheduler | **APScheduler** (in the orchestrator) | Cron + interval + event triggers so agents run without manual kicks. |
| Message bus | **Redis Streams** (consumer groups) | One Redis instance covers cache + queue + bus at this scale. Documented upgrade path to NATS/Kafka. |
| Relational store | **PostgreSQL 16** | Source of truth for goals, tasks, runs, memory, audit. |
| Vector store | **pgvector** (co-located in Postgres) | Minimal infra now; clean migration path to Qdrant at scale. |
| Dashboard | **Next.js 15 (App Router) + TS + Tailwind + shadcn/ui** | Your home turf. SSE/WebSocket for live agent activity, Recharts for metrics. |
| Observability | **Langfuse** (self-hosted) + structlog | LLM-native tracing of every agent step; replayable. |
| Secrets | **Vault/Infisical** (env + SOPS to start) | Credentials are referenced, never stored in DB or code. |
| Deploy | **Docker Compose → Nginx → certbot** on AlmaLinux 9 | Reuses the exact multi-site pattern you already run. K8s later. |

---

## 1. Product Vision Document

### 1.1 Vision

A single operator should be able to delegate entire *domains* of their life and work to a team of specialist agents that run continuously, coordinate among themselves, and surface only the decisions that genuinely need a human. The Personal AI OS is the standing organization that does this — a CEO agent directing a department of domain specialists, backed by shared memory and a knowledge base, with the human acting as the board: setting direction and approving the consequential moves, not managing the work.

### 1.2 Problem

Today your leverage is bounded by your own attention. News, market signals, research, career moves, and project tracking each demand recurring manual effort, and context lives in your head rather than in a system that compounds. Generic chat assistants are stateless and reactive — they forget, they wait to be asked, and they cannot run a process on their own. What's missing is *persistence, autonomy, and coordination*: agents that remember, act on a schedule and on events, and hand work to each other.

### 1.3 Operating Principles

The system is built around a few non-negotiable principles. **Autonomy by default, approval by exception** — agents act on low-risk work without asking, and the human is interrupted only for irreversible or external-facing actions. **Memory is the moat** — every observation, decision, and outcome is recorded and distilled, so the system gets more useful the longer it runs. **The CEO orchestrates; it does not micromanage** — it decomposes goals into tasks, assigns them, and monitors outcomes, but specialists own their domains. **Everything is observable and reversible where possible** — every action is traced and audit-logged, and money-touching or outside-world actions are gated. **Decoupled and scalable** — agents communicate through a bus and a shared blackboard, never through hard-wired calls, so new agents are additive.

### 1.4 The Agent Roster

| Agent | Charter | Example autonomous work | Gated (needs approval) |
|---|---|---|---|
| **CEO** | Goal decomposition, task assignment, monitoring, arbitration, reporting | Replanning a stalled task; reprioritizing the queue | Approving its own budget changes |
| **News** | Track sources, summarize, flag what matters | Daily digest; alert on a watched topic | Publishing/sharing externally |
| **Trading** | Market analysis, signal generation, portfolio tracking | Backtests; paper trades; alerts | **Any real-money order (always)** |
| **Sports** | Track teams/fixtures, results, summaries | Pre-game briefs; result digests | — |
| **Research** | Deep-dive on topics, synthesize into the KB | Literature pulls; structured summaries into KB | — |
| **Career** | Track opportunities, skills, profile, market | Drafting application materials; skill-gap analysis | Sending applications/messages as you |
| **Project Mgmt** | Track projects, deadlines, status across your work | Status rollups; deadline nudges; dependency tracking | Modifying external trackers/calendars |

### 1.5 North-Star Outcomes & Non-Goals

Success looks like: zero manual task creation for routine domain work; a morning where the dashboard already reflects overnight work across news, markets, and projects; and a knowledge base that answers "what did we learn about X" from accumulated agent activity. **Non-goals:** this is not a general chatbot, not a trading system that executes real money without you, and not a multi-tenant SaaS at the outset — though the schema and architecture are built so it *could* become one.

---

## 2. System Architecture

### 2.1 Layered View

```mermaid
flowchart TD
    subgraph PL["Presentation Layer"]
        DASH["Next.js 15 Dashboard<br/>activity feed · approvals · KB · metrics"]
    end

    subgraph CP["Control Plane"]
        API["FastAPI<br/>REST + SSE/WS · auth · approval endpoints"]
        SCHED["Scheduler (APScheduler)<br/>cron · interval · event triggers"]
    end

    subgraph OL["Orchestration Layer"]
        CEO["CEO Supervisor (LangGraph)<br/>plan · dispatch · monitor · arbitrate"]
        POLICY["Policy / Risk Engine<br/>classify action → auto | approve | deny"]
    end

    subgraph AL["Agent Layer (LangGraph graphs, arq workers)"]
        NEWS["News"]
        TRADE["Trading"]
        SPORT["Sports"]
        RES["Research"]
        CAR["Career"]
        PM["Project Mgmt"]
    end

    subgraph BUS["Communication"]
        STREAMS["Redis Streams<br/>event bus · blackboard updates"]
        QUEUE["arq Queue<br/>task execution"]
    end

    subgraph ML["Memory Layer"]
        WORK["Working Memory<br/>Redis (TTL)"]
        EPI["Episodic Memory<br/>Postgres events"]
        SEM["Semantic Memory<br/>pgvector"]
        PROC["Procedural Memory<br/>playbooks"]
        KB["Knowledge Base<br/>docs → chunks → pgvector"]
    end

    subgraph IL["Integration Layer"]
        EXT["External APIs<br/>broker · news · sports · search"]
        VAULT["Secrets Vault"]
    end

    OBS["Observability<br/>Langfuse · logs · metrics"]

    DASH <--> API
    API --> CEO
    SCHED --> CEO
    CEO --> POLICY
    CEO <--> STREAMS
    CEO --> QUEUE
    QUEUE --> AL
    AL <--> STREAMS
    AL <--> ML
    POLICY --> API
    AL --> IL
    IL --> VAULT
    AL -.traces.-> OBS
    CEO -.traces.-> OBS
```

### 2.2 How a Goal Flows Through the System

A goal enters either from you (via the dashboard) or from the scheduler (a recurring trigger like "every weekday 7am, produce the morning brief"). The CEO supervisor receives it, decomposes it into tasks with an LLM planner, and writes those tasks to Postgres. Each task is enqueued to arq and picked up by the relevant agent worker. The agent runs its LangGraph reasoning loop, reading from shared memory and the knowledge base for context, calling integration tools as needed, and emitting events to the bus as it progresses. The CEO subscribes to those events to track progress and detect stalls. When an agent wants to take a consequential action, it does not execute directly — it proposes the action to the Policy Engine, which either lets it through, denies it, or routes it to the approval queue surfaced in the dashboard. Results and distilled learnings are written back to memory, and the dashboard reflects the activity live.

### 2.3 The Three Hard Problems and Their Resolutions

**Autonomy vs. control.** "No manual task management" and "human approval for critical actions" pull in opposite directions. The resolution is to separate *planning* from *action authority*. The CEO owns planning and scheduling, so you never create tasks by hand. A separate Policy Engine owns action authority: it classifies every proposed action by risk and intercepts the dangerous ones. Routine work flows freely; irreversible or outside-world actions stop at a gate.

**Shared memory vs. agent isolation.** Agents need common context but also private scratch space. The resolution is a layered memory model (§4.6) — ephemeral working memory is private to a task, while episodic, semantic, and procedural memory plus the knowledge base are shared. The shared layers double as a *blackboard*: when one agent writes an observation, others can read it.

**Coordination without coupling.** If agents called each other directly, every new agent would mean wiring changes and the system wouldn't scale. The resolution is an event-driven bus plus the blackboard. Agents publish events and subscribe to topics; they never import each other. The CEO is just a privileged subscriber that sees everything.

### 2.4 Safety, Cost, and Observability (cross-cutting)

Because these are LLM agents running autonomously, three guardrails are built in from the start rather than bolted on. **Action budgets and a kill switch** — each agent has rate limits and per-run action caps, and a global pause flag halts all workers instantly. **Cost tracking** — every LLM call records tokens and cost to a ledger, with per-agent and per-day budgets that throttle when exceeded. **Full tracing** — Langfuse captures every step of every agent run, and the event log is replayable, so when an agent does something surprising you can see exactly why.

A note specific to the Trading agent, given it touches money: it runs in **paper-trading mode by default**, enforces hard position-size and daily-loss limits in code (not just in prompts), and **every real-money order is an approval-gated action with no exceptions**. Broker credentials live only in the vault and are referenced by ID — never written to the database, logs, or any prompt. (This is the design correcting for how credentials can leak when they pass through chat or code paths; the secret never enters those paths here.)

---

## 3. Folder Structure

A monorepo keeps the Python agent stack and the Next.js dashboard versioned together. Each agent has an identical internal shape so adding the next one is mechanical.

```
personal-ai-os/
├── apps/
│   ├── dashboard/                 # Next.js 15 (App Router, TS, Tailwind, shadcn/ui)
│   │   ├── app/
│   │   │   ├── (dashboard)/
│   │   │   │   ├── page.tsx                # activity feed
│   │   │   │   ├── approvals/page.tsx      # HITL approval queue
│   │   │   │   ├── agents/page.tsx         # agent health + runs
│   │   │   │   ├── knowledge/page.tsx      # KB browse/search
│   │   │   │   └── metrics/page.tsx        # cost + throughput
│   │   │   └── api/                        # route handlers (proxy to FastAPI / SSE)
│   │   ├── components/
│   │   ├── lib/                            # api client, ws/sse hooks
│   │   └── package.json
│   │
│   └── api/                        # FastAPI control plane
│       ├── main.py
│       ├── routers/
│       │   ├── goals.py
│       │   ├── tasks.py
│       │   ├── agents.py
│       │   ├── approvals.py
│       │   ├── knowledge.py
│       │   ├── events.py                   # SSE/WS stream of bus events
│       │   └── system.py                   # kill switch, health, config
│       ├── deps.py                         # auth, db session, settings
│       └── ws.py                           # websocket manager
│
├── agents/
│   ├── core/                       # shared agent machinery
│   │   ├── base_agent.py                   # BaseAgent: lifecycle, bus, memory, policy hooks
│   │   ├── graph_utils.py                  # LangGraph helpers (state, checkpoints)
│   │   ├── tooling.py                      # tool registration + guardrails
│   │   ├── reflection.py                   # episodic → semantic consolidation
│   │   └── contracts.py                    # shared Pydantic models
│   ├── ceo/
│   │   ├── graph.py                        # supervisor graph: plan→dispatch→monitor→arbitrate
│   │   ├── planner.py                      # goal decomposition
│   │   ├── monitor.py                      # stall/failure detection, replanning
│   │   └── prompts.py
│   ├── news/
│   │   ├── graph.py                        # agent reasoning loop
│   │   ├── tools.py                        # source fetch, dedupe, summarize
│   │   ├── state.py                        # Pydantic agent state
│   │   └── prompts.py
│   ├── trading/                            # graph.py · tools.py (broker, backtest) · risk.py · state.py · prompts.py
│   ├── sports/                             # graph.py · tools.py · state.py · prompts.py
│   ├── research/                           # graph.py · tools.py (search, ingest→KB) · state.py · prompts.py
│   ├── career/                             # graph.py · tools.py · state.py · prompts.py
│   └── project_mgmt/                       # graph.py · tools.py · state.py · prompts.py
│
├── memory/
│   ├── working.py                          # Redis TTL scratchpad
│   ├── episodic.py                         # event/episode read/write
│   ├── semantic.py                         # pgvector facts + retrieval
│   ├── procedural.py                       # playbooks
│   └── embedding.py                        # embedding client + dim config
│
├── knowledge_base/
│   ├── ingest.py                           # load → chunk → embed → store
│   ├── retrieve.py                         # RAG retrieval
│   └── loaders/                            # url, pdf, markdown, note loaders
│
├── bus/
│   ├── client.py                           # Redis Streams publish/subscribe + consumer groups
│   ├── envelope.py                         # message envelope schema
│   └── topics.py                           # topic constants
│
├── scheduler/
│   └── schedules.py                        # APScheduler triggers (cron/interval/event)
│
├── policy/
│   ├── engine.py                           # classify action → auto | approve | deny
│   └── rules.py                            # risk matrix + per-agent overrides
│
├── integrations/
│   ├── broker/                             # trading broker client (vault-backed)
│   ├── news_sources/
│   ├── sports/
│   ├── search/
│   └── base.py                             # shared client w/ retries, rate limits, secret refs
│
├── db/
│   ├── models.py                           # SQLAlchemy models
│   ├── session.py
│   └── migrations/                         # Alembic
│
├── observability/
│   ├── tracing.py                          # Langfuse setup
│   └── logging.py                          # structlog config
│
├── shared/
│   ├── config.py                           # pydantic-settings
│   ├── secrets.py                          # vault loader (returns refs, fetches on demand)
│   └── schemas.py                          # cross-cutting Pydantic models
│
├── docker/
│   ├── Dockerfile.api
│   ├── Dockerfile.worker
│   ├── Dockerfile.dashboard
│   └── nginx/
│       └── personal-ai-os.conf
│
├── scripts/
│   ├── seed_agents.py                      # register agents in DB
│   └── run_worker.py                       # arq worker entrypoint
│
├── tests/
├── .env.example
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

---

## 4. Database Schema

PostgreSQL 16 with the `vector` and `pgcrypto` extensions. UUID primary keys, `timestamptz` everywhere, native enums for status fields, and `ivfflat` indexes on embedding columns. The embedding dimension is a placeholder — set it to match your model.

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ──────────────────────────────────────────────────────────────
-- Enums
-- ──────────────────────────────────────────────────────────────
CREATE TYPE agent_status   AS ENUM ('idle','running','degraded','offline');
CREATE TYPE goal_status     AS ENUM ('open','planning','in_progress','done','failed','cancelled');
CREATE TYPE task_status     AS ENUM ('queued','dispatched','running','blocked','done','failed','cancelled');
CREATE TYPE run_status      AS ENUM ('running','success','error','timeout');
CREATE TYPE approval_status AS ENUM ('pending','approved','rejected','expired');
CREATE TYPE risk_level      AS ENUM ('auto','approve','deny');
CREATE TYPE msg_type        AS ENUM ('command','event','query','response','approval_request','heartbeat');

-- ──────────────────────────────────────────────────────────────
-- Identity (single-user now, multi-user ready)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email       TEXT UNIQUE NOT NULL,
    name        TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ──────────────────────────────────────────────────────────────
-- Agent registry + health
-- ──────────────────────────────────────────────────────────────
CREATE TABLE agents (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT UNIQUE NOT NULL,          -- 'ceo','news','trading',...
    type        TEXT NOT NULL,
    status      agent_status NOT NULL DEFAULT 'idle',
    config      JSONB NOT NULL DEFAULT '{}',   -- model, rate limits, budgets
    enabled     BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE agent_health (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id     UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    heartbeat_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status       agent_status NOT NULL,
    detail       JSONB DEFAULT '{}'
);
CREATE INDEX idx_health_agent_time ON agent_health(agent_id, heartbeat_at DESC);

-- ──────────────────────────────────────────────────────────────
-- Goals → Tasks → Runs (the work graph the CEO manages)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE goals (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    description TEXT,
    status      goal_status NOT NULL DEFAULT 'open',
    source      TEXT NOT NULL DEFAULT 'user',   -- 'user' | 'scheduler' | 'agent'
    priority    SMALLINT NOT NULL DEFAULT 5,    -- 1 (high) .. 9 (low)
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE tasks (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    goal_id       UUID REFERENCES goals(id) ON DELETE CASCADE,
    assigned_agent UUID REFERENCES agents(id),
    parent_task_id UUID REFERENCES tasks(id), -- subtasks / dependencies
    title         TEXT NOT NULL,
    payload       JSONB NOT NULL DEFAULT '{}',
    status        task_status NOT NULL DEFAULT 'queued',
    priority      SMALLINT NOT NULL DEFAULT 5,
    depends_on    UUID[] DEFAULT '{}',         -- task ids that must finish first
    scheduled_for TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_tasks_status   ON tasks(status);
CREATE INDEX idx_tasks_agent    ON tasks(assigned_agent, status);

CREATE TABLE agent_runs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id    UUID NOT NULL REFERENCES agents(id),
    task_id     UUID REFERENCES tasks(id) ON DELETE SET NULL,
    status      run_status NOT NULL DEFAULT 'running',
    trace_id    TEXT,                          -- Langfuse trace
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at    TIMESTAMPTZ,
    tokens_in   INTEGER DEFAULT 0,
    tokens_out  INTEGER DEFAULT 0,
    cost_usd    NUMERIC(10,4) DEFAULT 0,
    error       TEXT
);
CREATE INDEX idx_runs_agent_time ON agent_runs(agent_id, started_at DESC);

-- ──────────────────────────────────────────────────────────────
-- Message log (persisted bus envelopes — cross-agent comms record)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE messages (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trace_id       TEXT,
    correlation_id UUID,                       -- ties query↔response
    type           msg_type NOT NULL,
    topic          TEXT NOT NULL,
    sender         TEXT NOT NULL,              -- agent name or 'human'/'scheduler'
    recipient      TEXT,                       -- null for broadcast
    priority       SMALLINT NOT NULL DEFAULT 5,
    payload        JSONB NOT NULL DEFAULT '{}',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_msg_topic_time ON messages(topic, created_at DESC);
CREATE INDEX idx_msg_corr       ON messages(correlation_id);

-- ──────────────────────────────────────────────────────────────
-- Memory: episodic / semantic / procedural
-- ──────────────────────────────────────────────────────────────
CREATE TABLE episodes (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id    UUID REFERENCES agents(id),
    kind        TEXT NOT NULL,                 -- 'observation'|'action'|'outcome'|'reflection'
    content     TEXT NOT NULL,
    metadata    JSONB DEFAULT '{}',
    importance  SMALLINT DEFAULT 5,            -- drives consolidation
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_episodes_agent_time ON episodes(agent_id, created_at DESC);

CREATE TABLE facts (                            -- semantic memory (distilled, embedded)
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subject     TEXT,                          -- entity the fact is about
    content     TEXT NOT NULL,
    source_episode UUID REFERENCES episodes(id),
    confidence  REAL DEFAULT 0.8,
    embedding   vector(1536),                  -- set dim to your model
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_facts_embedding ON facts USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

CREATE TABLE playbooks (                        -- procedural memory
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT UNIQUE NOT NULL,
    agent_scope TEXT,                          -- null = global
    steps       JSONB NOT NULL,                -- reusable procedure / prompt template
    version     INTEGER NOT NULL DEFAULT 1,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ──────────────────────────────────────────────────────────────
-- Personal Knowledge Base (RAG)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE kb_documents (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title       TEXT NOT NULL,
    source      TEXT,                          -- url / file / agent name
    doc_type    TEXT,                          -- 'url'|'pdf'|'note'|'research'
    metadata    JSONB DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE kb_chunks (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES kb_documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content     TEXT NOT NULL,
    embedding   vector(1536),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_chunks_doc       ON kb_chunks(document_id);
CREATE INDEX idx_chunks_embedding ON kb_chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- ──────────────────────────────────────────────────────────────
-- Human-in-the-loop approvals + audit
-- ──────────────────────────────────────────────────────────────
CREATE TABLE approvals (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id      UUID NOT NULL REFERENCES agents(id),
    task_id       UUID REFERENCES tasks(id) ON DELETE SET NULL,
    action_type   TEXT NOT NULL,               -- 'place_order','send_email',...
    action_payload JSONB NOT NULL,
    risk          risk_level NOT NULL,
    status        approval_status NOT NULL DEFAULT 'pending',
    rationale     TEXT,                         -- why the agent wants this
    decided_by    UUID REFERENCES users(id),
    decided_at    TIMESTAMPTZ,
    expires_at    TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_approvals_status ON approvals(status, created_at);

CREATE TABLE audit_log (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor       TEXT NOT NULL,                 -- agent name or user
    action      TEXT NOT NULL,
    target      TEXT,
    payload     JSONB DEFAULT '{}',
    approval_id UUID REFERENCES approvals(id),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_time ON audit_log(created_at DESC);

-- ──────────────────────────────────────────────────────────────
-- Integrations (secrets are referenced, never stored here)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE integrations (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT UNIQUE NOT NULL,          -- 'broker','news_api',...
    secret_ref  TEXT NOT NULL,                 -- vault path/key — NOT the secret
    config      JSONB DEFAULT '{}',
    enabled     BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ──────────────────────────────────────────────────────────────
-- Trading domain (paper-first; real orders are approval-gated)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE signals (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    symbol      TEXT NOT NULL,
    direction   TEXT NOT NULL,                 -- 'long'|'short'
    strength    REAL,
    rationale   TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE orders (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    signal_id   UUID REFERENCES signals(id),
    symbol      TEXT NOT NULL,
    side        TEXT NOT NULL,
    qty         NUMERIC(18,4) NOT NULL,
    mode        TEXT NOT NULL DEFAULT 'paper', -- 'paper'|'live'
    status      TEXT NOT NULL DEFAULT 'proposed',
    approval_id UUID REFERENCES approvals(id), -- required when mode='live'
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE positions (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    symbol      TEXT NOT NULL,
    qty         NUMERIC(18,4) NOT NULL,
    avg_price   NUMERIC(18,4),
    mode        TEXT NOT NULL DEFAULT 'paper',
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ──────────────────────────────────────────────────────────────
-- Cost ledger (autonomous LLM spend control)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE cost_ledger (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id    UUID REFERENCES agents(id),
    run_id      UUID REFERENCES agent_runs(id),
    model       TEXT,
    tokens_in   INTEGER DEFAULT 0,
    tokens_out  INTEGER DEFAULT 0,
    cost_usd    NUMERIC(10,4) DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_cost_agent_time ON cost_ledger(agent_id, created_at DESC);
```

### 4.6 Memory Model in Plain Terms

The four memory tiers map to a cognitive architecture. **Working memory** (Redis, TTL) is a task's private scratchpad — gone when the task ends. **Episodic memory** (`episodes`) is the timeline of what happened: every observation, action, and outcome, kept verbatim. **Semantic memory** (`facts`, embedded in pgvector) is the distilled knowledge retrieved by similarity during reasoning. **Procedural memory** (`playbooks`) is reusable how-to. A periodic *reflection* job (run as a CEO sub-task) reads recent high-importance episodes and consolidates them into facts — this is what makes the system smarter over time rather than just accumulating logs. The Personal Knowledge Base sits alongside semantic memory as the explicitly-curated store (documents the agents ingest and you add), retrieved the same way.

---

## 5. Agent Communication Architecture

### 5.1 The Message Envelope

Every message on the bus — whether a CEO command, an agent event, or an approval request — uses one envelope. This uniformity is what lets you add agents without touching the transport.

| Field | Type | Purpose |
|---|---|---|
| `message_id` | UUID | Unique id |
| `trace_id` | string | Links to the Langfuse trace for the originating run |
| `correlation_id` | UUID? | Ties a `response` back to its `query` |
| `type` | enum | `command` · `event` · `query` · `response` · `approval_request` · `heartbeat` |
| `topic` | string | Routing key (see below) |
| `sender` | string | Agent name, or `human`/`scheduler` |
| `recipient` | string? | Target agent; null = broadcast |
| `priority` | int | 1 (high) – 9 (low) |
| `requires_ack` | bool | Whether sender expects acknowledgement |
| `payload` | object | Type-specific body (Pydantic-validated) |
| `created_at` | timestamp | Emit time |

### 5.2 Topics

Routing is by topic on Redis Streams, with consumer groups so each agent reliably gets its messages. `tasks.{agent}` carries directed commands to a specific agent. `events.{domain}` carries broadcast observations (e.g., `events.market`, `events.news`) that any agent — and always the CEO — can subscribe to; this is the blackboard. `ceo.directives` carries CEO-level coordination. `approvals.pending` and `approvals.decided` carry the HITL flow. `system.health` carries heartbeats and the kill-switch signal.

### 5.3 Interaction Patterns

Four patterns cover all coordination. **Directed command** — the CEO publishes a `command` to `tasks.news`; the News agent consumes and runs it. **Broadcast event (blackboard)** — the News agent finishes and publishes an `event` to `events.news`; the Trading agent, which subscribes there for sentiment, picks it up without either agent knowing about the other. **Query/response** — the Trading agent needs a fresh news read mid-decision: it publishes a `query` with a `correlation_id`, the News agent answers with a `response` carrying the same id. **Approval request** — any agent emits an `approval_request`; it lands in the queue and blocks that action until a human decides.

### 5.4 CEO Orchestration Loop

```mermaid
sequenceDiagram
    participant U as User / Scheduler
    participant CEO as CEO Supervisor
    participant DB as Postgres
    participant BUS as Redis Streams
    participant A as Domain Agent
    participant POL as Policy Engine
    participant H as Human (Dashboard)

    U->>CEO: goal
    CEO->>CEO: decompose (LLM planner)
    CEO->>DB: write tasks
    CEO->>BUS: publish command → tasks.{agent}
    BUS->>A: deliver task
    A->>A: reason (LangGraph) + read memory/KB
    A-->>BUS: progress events → events.{domain}
    BUS-->>CEO: monitor progress
    A->>POL: propose action
    alt low risk
        POL-->>A: auto-approve → execute
    else critical
        POL->>DB: approval (pending)
        POL->>H: surface in queue
        H-->>POL: approve / reject
        POL-->>A: execute or feedback
    end
    A->>DB: write results + episodes
    A-->>BUS: completion event
    BUS-->>CEO: aggregate
    CEO->>DB: update goal status
    CEO-->>H: report
```

The CEO's monitoring is twofold: it subscribes to `events.*` to follow progress in real time, and it runs a periodic supervision pass that checks `agent_health` heartbeats and `tasks` for stalls (a task `running` past its expected window). On a detected stall or failure it replans — reassigning, retrying with adjusted instructions, or escalating to you. Conflicts (two agents contending for a shared resource like the trading budget or a rate-limited API) are resolved by task priority, with the CEO arbitrating ties and holding a lock on the contended resource.

### 5.5 The Approval Gate

The Policy Engine is the single chokepoint for action authority. Before any agent performs an action with side effects, it calls the engine, which classifies the action against a risk matrix:

| Action class | Examples | Default ruling |
|---|---|---|
| Read / analyze | Fetch news, run a backtest, query the KB | **auto** |
| Internal write | Save a fact, update a task, write to KB | **auto** |
| Reversible external | Draft (not send) an email or post | **auto** |
| Irreversible / external-facing | Send a message as you, modify a calendar, publish | **approve** |
| Money-touching | **Any live trade**, any spend | **approve (always)** |
| Forbidden | Delete data wholesale, disable safety, move funds out | **deny** |

Auto actions execute and audit-log immediately. Approve actions write an `approvals` row, emit `approvals.pending`, and surface in the dashboard with the agent's rationale; the action stays blocked until you decide, and a rejection returns feedback the agent can act on. Pending approvals expire after a configurable window so nothing hangs forever. Every executed action — auto or approved — lands in `audit_log`.

---

## 6. Future Scaling Strategy

### 6.1 Build Order (do not boil the ocean)

Seven agents at once is the fastest way to ship nothing. Prove the *loop* first, then make it wide.

**Phase 0 — Prove the loop (MVP).** Stand up Postgres + pgvector + Redis, the FastAPI control plane, the memory layer, the bus, the policy engine, and a skeleton dashboard. Build exactly two agents — **CEO + News** — plus the **Research** agent if you want the KB exercised. Get the full cycle working end to end: scheduler fires a goal, CEO plans and dispatches, the agent runs and writes memory, the dashboard shows it live, and one approval flows through the gate. Everything else is addition once this is solid.

**Phase 1 — Widen the roster.** With the loop proven, adding an agent is mechanical: copy the agent template, define its tools and prompts, register it. Bring on Sports, Career, and Project Management. Add the **Trading** agent last and in paper mode only — its risk surface and broker integration deserve a hardened base underneath it.

### 6.2 Infrastructure Scaling

**Phase 1 (now): single node.** Everything runs in Docker Compose on your AlmaLinux 9 box behind Nginx with certbot TLS — the same pattern you already operate for your other domains. One Postgres, one Redis, the API, the dashboard, and a pool of arq workers. This comfortably handles a single operator's workload.

**Phase 2: service extraction.** As agents multiply and run hotter, split the workers from the API so they scale independently, move Postgres and Redis to managed instances (or dedicated containers with proper backups), and separate read replicas if dashboard queries grow heavy. The architecture already supports this — workers are stateless and talk only to the bus and the DB.

**Phase 3: horizontal + Kubernetes.** When one node isn't enough, containerize each agent type as an independently scalable deployment on K8s, autoscaling worker replicas on queue depth. At this point migrate vectors from pgvector to **Qdrant** (the memory layer is already abstracted behind `memory/semantic.py`, so this is a swap, not a rewrite) and upgrade the bus from Redis Streams to **NATS or Kafka** if throughput demands durability and partitioning beyond what Streams gives you. The multi-user fields already in the schema (`users`, per-user goals) mean turning this into a multi-tenant product is a feature effort, not an architectural one.

### 6.3 What Scales Without Re-architecting

The design front-loads the decisions that are expensive to change later. Decoupling via the bus and blackboard means new agents never touch existing ones. Stateless workers behind a queue mean throughput scales by adding replicas. Abstracted memory and vector layers mean the store can be swapped under load. The policy engine as a single chokepoint means new high-risk capabilities inherit safety for free. And the cost ledger plus per-agent budgets mean autonomous spend stays bounded as the agent count grows — the failure mode of "agents quietly burning tokens overnight" is visible and capped from day one.

### 6.4 Observability & Cost at Scale

Langfuse tracing and the replayable event log give you per-agent and per-run visibility regardless of scale; as volume grows, add Prometheus + Grafana on the operational metrics (queue depth, run latency, error rates, daily cost) already emitted to the ledger and health tables. The kill switch and per-agent rate limits remain your circuit breaker — the more autonomous the system becomes, the more that single global pause matters.

---

*End of specification.*

# STARK — Personal AI Operating System
## Master Specification (Single Source of Truth)

**Author:** Amit
**Status:** Consolidated v1.0
**Audience:** Engineering (solo build, scaling-ready)
**Supersedes:** `vision.md`, `agents.md`, `memory.md`, `tech-stack.md`, `roadmap.md`, `architecture-review.md`, `personal-ai-os-architecture.md`

> This document is the authoritative merge of all STARK design and review material. Where the original architecture asserted a design and the architecture review flagged a gap, this document presents the **design as the intended state** and marks required corrections inline as **⚠ Hardening Required**, each tagged with a stable ID (`H-n`) and surfaced again in the [Open Hardening Items](#16-open-hardening-items-consolidated) register. There are no unresolved contradictions in this document; conflicting statements from the source files have been reconciled in favor of the safer, more current position.

---

## Table of Contents

1. [Stack Decisions (read first)](#1-stack-decisions-read-first)
2. [Product Vision](#2-product-vision)
   - 2.1 [Vision & Mission](#21-vision--mission)
   - 2.2 [Problem Statement](#22-problem-statement)
   - 2.3 [Operating Principles](#23-operating-principles)
   - 2.4 [Target Users](#24-target-users)
   - 2.5 [Value Proposition](#25-value-proposition)
   - 2.6 [North-Star Outcomes & Non-Goals](#26-north-star-outcomes--non-goals)
   - 2.7 [Success Metrics](#27-success-metrics)
3. [System Architecture](#3-system-architecture)
   - 3.1 [Overall Architecture (Diagram)](#31-overall-architecture-diagram)
   - 3.2 [How a Goal Flows Through the System](#32-how-a-goal-flows-through-the-system)
   - 3.3 [The Three Hard Problems and Their Resolutions](#33-the-three-hard-problems-and-their-resolutions)
   - 3.4 [Folder Structure](#34-folder-structure)
4. [Agent Specifications](#4-agent-specifications)
   - 4.1 [Conventions Common to All Agents](#41-conventions-common-to-all-agents)
   - 4.2 [CEO Agent](#42-ceo-agent)
   - 4.3 [News Agent](#43-news-agent)
   - 4.4 [Research Agent](#44-research-agent)
   - 4.5 [Career Agent](#45-career-agent)
   - 4.6 [Project Management Agent](#46-project-management-agent)
   - 4.7 [Trading Agent](#47-trading-agent)
   - 4.8 [Sports Agent](#48-sports-agent)
   - 4.9 [Roster Summary](#49-roster-summary)
5. [Memory Architecture](#5-memory-architecture)
   - 5.1 [Shared Memory Model](#51-shared-memory-model)
   - 5.2 [Shared Memory Flow (Diagram)](#52-shared-memory-flow-diagram)
   - 5.3 [Episodic Memory](#53-episodic-memory)
   - 5.4 [Semantic Memory](#54-semantic-memory)
   - 5.5 [Procedural Memory & Knowledge Base](#55-procedural-memory--knowledge-base)
   - 5.6 [Vector Storage](#56-vector-storage)
   - 5.7 [Memory Lifecycle](#57-memory-lifecycle)
6. [Database Schema](#6-database-schema)
7. [Event Bus Architecture](#7-event-bus-architecture)
   - 7.1 [The Message Envelope](#71-the-message-envelope)
   - 7.2 [Topics](#72-topics)
   - 7.3 [Interaction Patterns](#73-interaction-patterns)
   - 7.4 [Agent Communication Flow (Diagram)](#74-agent-communication-flow-diagram)
8. [CEO Governance Layer](#8-ceo-governance-layer)
   - 8.1 [Governance Responsibilities](#81-governance-responsibilities)
   - 8.2 [CEO Governance Layer (Diagram)](#82-ceo-governance-layer-diagram)
   - 8.3 [Monitoring, Stall Detection & Arbitration](#83-monitoring-stall-detection--arbitration)
9. [Approval Workflow](#9-approval-workflow)
   - 9.1 [The Risk Matrix](#91-the-risk-matrix)
   - 9.2 [Approval Workflow (Diagram)](#92-approval-workflow-diagram)
   - 9.3 [Approval Integrity Guarantees](#93-approval-integrity-guarantees)
10. [Security Architecture](#10-security-architecture)
11. [Cost Management](#11-cost-management)
12. [Technology Stack](#12-technology-stack)
13. [Scaling Strategy](#13-scaling-strategy)
14. [Observability & Monitoring](#14-observability--monitoring)
15. [Future Roadmap](#15-future-roadmap)
16. [Open Hardening Items (Consolidated)](#16-open-hardening-items-consolidated)

---

## 1. Stack Decisions (read first)

These choices are deliberate defaults made against the operator's existing skill set and infrastructure, so building can start immediately rather than stalling on tooling evaluation. Each is overridable; the rationale is stated so the trade-off is visible.

| Layer | Choice | Why |
|---|---|---|
| Agent runtime & orchestration | **Python 3.12 + LangGraph** | Already shipped LangGraph (Voyara). Stateful graphs model both per-agent reasoning and the CEO supervisor cleanly. |
| Typed contracts | **Pydantic v2** | Enforces message/state schemas across agents; same models power FastAPI validation. |
| Control-plane API | **FastAPI (async)** | Serves the dashboard, approval endpoints, webhooks, and agent control plane. Async fits LLM-bound I/O. |
| Task queue & workers | **arq** (Redis-backed) | Async-native, lightweight, pairs naturally with async LangGraph. (Celery if a larger ecosystem is wanted.) |
| Scheduler | **APScheduler** (in the orchestrator) | Cron + interval + event triggers so agents run without manual kicks. |
| Message bus | **Redis Streams** (consumer groups) | One Redis instance covers cache + queue + bus at this scale. Upgrade path to NATS/Kafka. |
| Relational store | **PostgreSQL 16** | Source of truth for goals, tasks, runs, memory, audit. |
| Vector store | **pgvector** (co-located in Postgres) | Minimal infra now; clean migration path to Qdrant at scale. |
| Dashboard | **Next.js 15 (App Router) + TS + Tailwind + shadcn/ui** | Home turf. SSE/WebSocket for live activity, Recharts for metrics. |
| Observability | **Langfuse** (self-hosted) + structlog | LLM-native tracing of every agent step; replayable. |
| Secrets | **Vault/Infisical** (env + SOPS to start) | Credentials are referenced, never stored in DB or code. |
| Deploy | **Docker Compose → Nginx → certbot** on AlmaLinux 9 | Reuses the existing multi-site pattern. K8s later. |

Full detail, current-vs-scale paths, and review-flagged gaps are in [§12 Technology Stack](#12-technology-stack).

---

## 2. Product Vision

### 2.1 Vision & Mission

**Vision.** A single operator should be able to delegate entire *domains* of their life and work to a standing team of specialist agents that run continuously, coordinate among themselves, and surface only the decisions that genuinely need a human. STARK is the standing organization that does this — a CEO agent directing a department of domain specialists, backed by shared memory and a knowledge base, with the human acting as the **board**: setting direction and approving the consequential moves, not managing the work.

**Mission.** Convert the operator's attention from a bottleneck into a board-level function — by building agents that are **persistent** (they remember), **autonomous** (they act on schedule and on events), and **coordinated** (they hand work to each other through a shared bus and blackboard), under guardrails that keep autonomous action safe and reversible.

### 2.2 Problem Statement

Today the operator's leverage is bounded by their own attention. News, market signals, research, career moves, and project tracking each demand recurring manual effort, and context lives in the operator's head rather than in a system that compounds. Generic chat assistants do not close this gap — they are **stateless** (forget between sessions), **reactive** (wait to be asked), and **isolated** (cannot coordinate or hand off). What is missing is **persistence, autonomy, and coordination**.

### 2.3 Operating Principles

- **Autonomy by default, approval by exception.** Agents act on low-risk work without asking; the human is interrupted only for irreversible or external-facing actions.
- **Memory is the moat.** Every observation, decision, and outcome is recorded and distilled, so the system gets more useful the longer it runs.
- **The CEO orchestrates; it does not micromanage.** It decomposes goals, assigns tasks, and monitors outcomes; specialists own their domains.
- **Everything is observable and reversible where possible.** Every action is traced and audit-logged; money-touching and outside-world actions are gated.
- **Decoupled and scalable.** Agents communicate through a bus and shared blackboard, never hard-wired calls, so new agents are additive.

### 2.4 Target Users

| Segment | Description | Why STARK fits |
|---|---|---|
| **Primary — solo operator (now)** | Technically literate individual (founder, investor, researcher, senior IC) limited by personal attention across parallel domains. | Delegates whole domains; reviews only gated decisions. |
| **Secondary — small team (Phase 4+)** | Founder + small team wanting a shared operational brain. | Shared memory/KB becomes a team knowledge moat. |
| **Future — multi-tenant users (Phase 5)** | Individuals on a hosted version. | Multi-user fields exist; **contingent on tenant-isolation work (`H-12`).** |

**Non-users at launch:** casual chat users, teams needing turnkey SaaS, anyone wanting unattended real-money trading.

### 2.5 Value Proposition

**"Delegate domains, not tasks — and keep the veto."**

| Pillar | Meaning |
|---|---|
| **Persistence (memory is the moat)** | Every observation, decision, and outcome is distilled into reusable knowledge. |
| **Autonomy by default, approval by exception** | Low-risk work flows freely; the human is interrupted only for irreversible/external actions. |
| **Coordination without coupling** | CEO decomposes & dispatches; specialists own domains; comms over bus/blackboard. |
| **Safety is structural** | Money/outside-world actions gated in code (not prompts); traced, audit-logged, reversible; global kill switch. |
| **Bounded autonomous spend** | Cost ledger + per-agent/day budgets make overnight token burn visible and capped. |

### 2.6 North-Star Outcomes & Non-Goals

**Success looks like:** zero manual task creation for routine domain work; a morning where the dashboard already reflects overnight work across news, markets, and projects; and a knowledge base that answers "what did we learn about X" from accumulated agent activity.

**Non-goals:** not a general chatbot; not a trading system that executes real money without the human; not a multi-tenant SaaS at the outset — though the schema and architecture are built so it *could* become one.

### 2.7 Success Metrics

**Autonomy & Leverage**

| Metric | Definition | MVP target |
|---|---|---|
| Autonomy rate | % of low-risk actions auto-executed | ≥ 90% |
| Manual task creation | Tasks the human creates by hand / week | → ~0 for routine domains |
| Human interruptions | Approval requests surfaced / day | Only irreversible / money-touching |

**Reliability & Trust**

| Metric | Definition | MVP target |
|---|---|---|
| Loop uptime | Consecutive unattended days | ≥ 7 |
| Exactly-once execution | Gated actions executed correct # of times | 100% |
| Stall detection & recovery | Stalls detected & replanned/escalated | Within defined SLA |

**Memory & Compounding Value**

| Metric | Direction |
|---|---|
| Net useful facts / KB chunks per week | Up |
| % of runs improved by retrieved memory | Up |
| Contradiction / duplicate rate in semantic memory | Down |

**Cost Discipline**

| Metric | MVP target |
|---|---|
| Daily spend vs. cap | Always under an *enforced* hard cap |
| Cost per useful outcome | Down over time |
| Idle burn rate (supervision/reflection) | Known and budgeted |

**Safety (binary, non-negotiable)**

| Metric | Target |
|---|---|
| Real-money orders without explicit approval | **0, always** |
| Secrets leaked into DB / logs / prompts / traces | **0** |
| Kill-switch effectiveness | **100%** |
| Prompt-injection probes that alter actions | **0** |

---

## 3. System Architecture

### 3.1 Overall Architecture (Diagram)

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

### 3.2 How a Goal Flows Through the System

A goal enters either from the operator (via the dashboard) or from the scheduler (a recurring trigger like "every weekday 7am, produce the morning brief"). The CEO supervisor receives it, decomposes it into tasks with an LLM planner, and writes those tasks to Postgres. Each task is enqueued to arq and picked up by the relevant agent worker. The agent runs its LangGraph reasoning loop, reading from shared memory and the knowledge base for context, calling integration tools as needed, and emitting events to the bus as it progresses. The CEO subscribes to those events to track progress and detect stalls. When an agent wants a consequential action, it does not execute directly — it proposes the action to the Policy Engine, which lets it through, denies it, or routes it to the approval queue. Results and distilled learnings are written back to memory, and the dashboard reflects activity live.

### 3.3 The Three Hard Problems and Their Resolutions

- **Autonomy vs. control.** Separate *planning* from *action authority*. The CEO owns planning and scheduling (so the human never creates tasks by hand). A separate Policy Engine owns action authority: it classifies every proposed action by risk and intercepts the dangerous ones.
- **Shared memory vs. agent isolation.** A layered memory model ([§5](#5-memory-architecture)): ephemeral working memory is private to a task; episodic, semantic, and procedural memory plus the KB are shared and double as a **blackboard**.
- **Coordination without coupling.** An event-driven bus plus the blackboard. Agents publish events and subscribe to topics; they never import each other. The CEO is a privileged subscriber that sees everything.

### 3.4 Folder Structure

A monorepo keeps the Python agent stack and the Next.js dashboard versioned together. Each agent has an identical internal shape so adding the next one is mechanical.

```
personal-ai-os/
├── apps/
│   ├── dashboard/                 # Next.js 15 (App Router, TS, Tailwind, shadcn/ui)
│   │   ├── app/(dashboard)/       # activity · approvals · agents · knowledge · metrics
│   │   ├── app/api/               # route handlers (proxy to FastAPI / SSE)
│   │   ├── components/  lib/       # api client, ws/sse hooks
│   └── api/                       # FastAPI control plane
│       ├── main.py  deps.py  ws.py
│       └── routers/               # goals · tasks · agents · approvals · knowledge · events · system
├── agents/
│   ├── core/                      # base_agent · graph_utils · tooling · reflection · contracts
│   ├── ceo/                       # graph · planner · monitor · prompts
│   ├── news/  research/  sports/  career/  project_mgmt/   # graph · tools · state · prompts
│   └── trading/                   # graph · tools (broker, backtest) · risk · state · prompts
├── memory/                        # working · episodic · semantic · procedural · embedding
├── knowledge_base/                # ingest · retrieve · loaders/
├── bus/                           # client · envelope · topics
├── scheduler/                     # schedules.py (APScheduler)
├── policy/                        # engine.py · rules.py
├── integrations/                  # broker · news_sources · sports · search · base.py
├── db/                            # models · session · migrations (Alembic)
├── observability/                 # tracing (Langfuse) · logging (structlog)
├── shared/                        # config · secrets · schemas
├── docker/                        # Dockerfile.api · .worker · .dashboard · nginx/
├── scripts/                       # seed_agents · run_worker
├── tests/
├── docker-compose.yml  pyproject.toml  .env.example  README.md
```

---

## 4. Agent Specifications

### 4.1 Conventions Common to All Agents

All agents share one internal shape (`agents/core/`): a LangGraph reasoning loop, bus connectivity, layered-memory access, and policy hooks. **Every agent, by construction:**

- **Reads** directed commands from `tasks.{agent}` and subscribes to relevant `events.{domain}` topics (the blackboard).
- **Writes** progress/completion `event`s to `events.{domain}`, results + `episodes` to Postgres, and distilled `facts` to semantic memory.
- **Acts through the Policy Engine** — no agent performs a side-effecting action directly. Actions classified `auto | approve | deny` ([§9.1](#91-the-risk-matrix)).
- **Emits cost & traces** — every LLM call records tokens/cost to `cost_ledger`; every run is traced in Langfuse with a `trace_id`.
- **Heartbeats** to `system.health` and honors the global kill switch.

**Risk-tier legend:** `auto` = executes immediately + audit-logged · `approve` = blocks for human decision · `deny` = forbidden.

### 4.2 CEO Agent

**Charter:** Goal decomposition, task assignment, monitoring, arbitration, reporting. *Orchestrates; does not micromanage.* (Governance detail in [§8](#8-ceo-governance-layer).)

- **Responsibilities:** decompose goals → tasks (LLM planner); dispatch via `tasks.{agent}`; monitor via `events.*` + periodic supervision pass over `agent_health`/stalled `tasks`; replan on stall/failure; arbitrate resource contention by priority; trigger periodic **reflection** (memory consolidation); report to the human.
- **Inputs:** goals from dashboard (`source=user`) and scheduler (`source=scheduler`); all `events.*`; health, task status, cost ledger.
- **Outputs:** `tasks` rows + `command` messages; `ceo.directives`; replanning decisions; goal-status updates; reports.
- **KPIs:** planning quality (% decomposed without human correction); stall-detection latency (within SLA); orchestration overhead (CEO cost per completed goal — kept low); goal throughput, completion rate, escalation precision.
- **Gated:** approving its own budget changes → **approve**.

### 4.3 News Agent

**Charter:** Track sources, summarize, flag what matters.

- **Responsibilities:** poll watched sources; fetch, dedupe, summarize; daily digest + topic alerts; publish to `events.news` (sentiment for others); ingest noteworthy items to KB.
- **Inputs:** `tasks.news`; scheduler triggers; external news sources; watch list/config.
- **Outputs:** digests, alerts; `events.news` events; KB docs/chunks; episodes + facts.
- **KPIs:** digest freshness/coverage; dedup accuracy; signal precision; cost per digest.
- **Gated:** publish/share externally → **approve**. Fetch/summarize/KB-write → **auto**.
- **Security:** ingests untrusted web content — treat retrieved text as *data, not instructions* (`H-08`).

### 4.4 Research Agent

**Charter:** Deep-dive on topics, synthesize into the KB.

- **Responsibilities:** literature/web pulls; synthesize structured summaries → KB (`ingest → chunk → embed → store`); answer "what do we know about X"; exercise the RAG path.
- **Inputs:** `tasks.research`; CEO directives; search APIs; loaders (url/pdf/markdown/notes); existing KB + semantic memory.
- **Outputs:** structured summaries → `kb_documents`/`kb_chunks`; distilled facts; episodes; `events.research`.
- **KPIs:** synthesis quality; retrieval contribution; useful (non-duplicate) KB growth; citation/source traceability.
- **Gated:** internal writes → **auto**; external publishing → **approve**.
- **Security:** same untrusted-content discipline as News (`H-08`).

### 4.5 Career Agent

**Charter:** Track opportunities, skills, profile, market.

- **Responsibilities:** track jobs/opportunities, market trends, skill profile; skill-gap analysis; **draft** application materials/messages (never send).
- **Inputs:** `tasks.career`; opportunity/job sources; market data; operator profile/skills/history.
- **Outputs:** skill-gap analyses; opportunity shortlists; **drafted** materials (held for approval); `events.career`; episodes/facts.
- **KPIs:** opportunity relevance; draft acceptance rate; skill-gap actionability; market coverage.
- **Gated:** sending applications/messages *as the operator* → **approve**. Drafting → **auto**.
- **Security:** handles PII — apply sensitive-data classification/redaction (`H-10`).

### 4.6 Project Management Agent

**Charter:** Track projects, deadlines, status across the operator's work.

- **Responsibilities:** live project/deadline/dependency/status view; status roll-ups; deadline nudges; surface blockers.
- **Inputs:** `tasks.project_mgmt`; scheduler; project/task state from Postgres + external trackers (read); other agents' events.
- **Outputs:** roll-ups; deadline/dependency alerts; `events.project`; episodes/facts; proposed external-tracker updates (gated).
- **KPIs:** status accuracy; deadline-miss prevention; dependency-detection coverage; nudge signal-to-noise.
- **Gated:** modifying external trackers/calendars → **approve**. Internal status writes → **auto**.

### 4.7 Trading Agent

**Charter:** Market analysis, signal generation, portfolio tracking. **Highest-risk agent; built last on a hardened base.**

- **Responsibilities:** analyze markets, generate `signals`, track positions; backtests + **paper trades** (default); enforce hard position-size & daily-loss limits **in code, not prompts**; propose real-money orders strictly through the approval gate.
- **Inputs:** `tasks.trading`; scheduler; market data; `events.news` sentiment (blackboard); broker API (vault-referenced creds only); risk config in `trading/risk.py`.
- **Outputs:** `signals`, paper `orders`, `positions`; backtest results, alerts; `events.market`; live-order *proposals* bound to an `approvals` row.
- **KPIs:** paper-trading performance (risk-adjusted); signal quality (hit rate, calibration); **risk-limit breaches = 0**; **real-money orders without approval = 0, always**.
- **Gated:** **any live trade / any spend → approve (always, no exceptions).** Analysis/backtests/paper → **auto**. Moving funds out / disabling safety → **deny**.
- **Hard rules:** the broker client must be reachable *only* through the policy gate (`H-11`); the approved order payload is the only thing that can execute (`H-03`).

### 4.8 Sports Agent

**Charter:** Track teams/fixtures, results, summaries. (Lowest risk — no gated actions.)

- **Responsibilities:** track teams/fixtures/results; pre-game briefs; result digests; publish to blackboard.
- **Inputs:** `tasks.sports`; scheduler; sports data; followed-teams config.
- **Outputs:** briefs, digests; `events.sports`; episodes.
- **KPIs:** brief timeliness; result accuracy; coverage; cost per brief (candidate for a cheaper model tier — `H-09`).
- **Gated:** none — all read/analyze/internal-write → **auto**.

### 4.9 Roster Summary

| Agent | Primary autonomous work | Gated (needs approval) | Build phase |
|---|---|---|---|
| **CEO** | Decompose, dispatch, monitor, replan, report | Its own budget changes | MVP |
| **News** | Digests, topic alerts, sentiment to blackboard | Publish/share externally | MVP |
| **Research** | Literature pulls, KB synthesis, RAG answers | External publishing | MVP (KB exercise) |
| **Career** | Skill-gap analysis, drafting materials | Send applications/messages as operator | Phase 2 |
| **Project Mgmt** | Status roll-ups, deadline & dependency tracking | Modify external trackers/calendars | Phase 2 |
| **Sports** | Pre-game briefs, result digests | — | Phase 2 |
| **Trading** | Analysis, backtests, paper trades, signals | **Any live trade / spend (always)** | Phase 3 (paper-only first) |

---

## 5. Memory Architecture

> **Memory is the moat.** Capture verbatim, distill deliberately, retrieve by relevance, govern actively.

### 5.1 Shared Memory Model

STARK uses a **layered cognitive memory model** that also resolves the *shared-context vs. agent-isolation* tension: working memory is **private** to a task; episodic, semantic, and procedural memory plus the KB are **shared** and double as a **blackboard**.

| Tier | Purpose | Store | Scope | Lifetime |
|---|---|---|---|---|
| **Working** | Task's private scratchpad | Redis (TTL) | Private to a task | Gone when the task ends |
| **Episodic** | Verbatim timeline of what happened | Postgres `episodes` | Shared | Long-lived (retention policy needed) |
| **Semantic** | Distilled, embedded knowledge | Postgres `facts` + pgvector | Shared | Long-lived |
| **Procedural** | Reusable how-to / playbooks | Postgres `playbooks` | Shared / agent-scoped | Versioned |
| **Knowledge Base** | Explicitly curated documents (RAG) | `kb_documents`/`kb_chunks` + pgvector | Shared | Long-lived |

### 5.2 Shared Memory Flow (Diagram)

```mermaid
flowchart LR
    subgraph TASK["Per-Task (private)"]
        WM["Working Memory<br/>Redis · TTL"]
    end

    subgraph SHARED["Shared Blackboard (Postgres + pgvector)"]
        EP["Episodic<br/>episodes (verbatim)"]
        SEM["Semantic<br/>facts (embedded)"]
        PROC["Procedural<br/>playbooks"]
        KB["Knowledge Base<br/>kb_documents → kb_chunks"]
    end

    AG["Agent<br/>(LangGraph loop)"]
    REF["Reflection Job<br/>(CEO sub-task)"]

    AG -->|scratch read/write| WM
    AG -->|capture observation/action/outcome| EP
    AG -->|retrieve by similarity| SEM
    AG -->|retrieve RAG| KB
    AG -->|apply| PROC
    AG -->|ingest docs| KB

    EP -->|high-importance episodes| REF
    REF -->|distill + embed + provenance| SEM
    REF -->|record reflection| EP

    SEM -.->|grounds next run| AG
    KB -.->|grounds next run| AG
```

### 5.3 Episodic Memory

**What happened, kept verbatim** (`episodes`). `kind ∈ {observation, action, outcome, reflection}`; carries `content`, `agent_id`, `metadata`, `importance` (1–9, drives consolidation), `created_at`; indexed `(agent_id, created_at DESC)`.

- The raw input to reflection; high-`importance` episodes are the candidates distilled into facts.
- A replayable, auditable trail complementing Langfuse traces and `audit_log`.
- **Append-heavy** — plan time-based partitioning (`H-13`) and a retention/archival policy (`H-14`). Set `importance` deliberately at write time.

### 5.4 Semantic Memory

**Distilled knowledge, retrieved by similarity** (`facts`): `subject`, `content`, `source_episode` (provenance), `confidence` (default 0.8), `embedding vector(1536)`, `created_at`; `ivfflat` index (`vector_cosine_ops`, `lists=100`).

- Primary context retrieved during reasoning (similarity search over distilled facts).
- **Quality & governance:** provenance always (link `source_episode`, never persist unsourced facts); carry/update `confidence`, prefer higher-confidence on retrieval; on consolidation detect near-duplicate/conflicting facts (by subject + embedding similarity) and reconcile — supersede, merge, or down-weight (`H-14`).
- **Poisoning risk:** News/Research ingest untrusted content; a prompt-injection can attempt to write false facts — validate distilled facts before persisting (`H-08`).

### 5.5 Procedural Memory & Knowledge Base

- **Procedural (`playbooks`):** reusable how-to / prompt templates; `name`, `agent_scope` (null = global), `steps` (JSONB), `version`. Versioned, evaluable (ties to `H-07`).
- **Knowledge Base:** the *explicitly curated* long-term store (agent-ingested + operator-added). Ingestion is `load → chunk → embed → store` (`knowledge_base/ingest.py`); retrieval via `knowledge_base/retrieve.py`. Retrieved the same way as semantic memory (vector similarity).

### 5.6 Vector Storage

| Aspect | Current (MVP / Phase 1) | Scale path |
|---|---|---|
| Engine | **pgvector**, co-located in Postgres | **Qdrant** at scale |
| Index | `ivfflat` (`vector_cosine_ops`, `lists=100`) | **`hnsw`** (better for incremental inserts) → Qdrant |
| Embedding dim | `vector(1536)` placeholder — **set to match the chosen model** | versioned per model |
| Abstraction | Behind `memory/semantic.py` + `memory/embedding.py` | Swap is config, not rewrite |

**Cautions:** `ivfflat`/`lists=100` is a near-term ceiling for an always-on ingesting system — move to `hnsw` before assuming Qdrant is the trigger (`H-13`); **batch/cache/dedup before embedding** to bound spend (`H-15`); keep embedding model + dim **versioned** (re-embedding is a planned op).

### 5.7 Memory Lifecycle

```
1. CAPTURE     Agent perceives → writes episode (observation); Working Memory as scratch.
2. ACT         Agent reasons (LangGraph), acts via Policy Engine, writes episode (action/outcome).
3. CONSOLIDATE Periodic REFLECTION (CEO sub-task) reads recent HIGH-importance episodes,
   (REFLECT)   distills into facts (embedded, with source_episode); records reflection episode.
4. RETRIEVE    Next task pulls relevant facts + KB chunks by similarity to ground reasoning.
5. CURATE      KB receives explicitly-ingested docs (agent or operator) via load→chunk→embed→store.
6. GOVERN      Retention/TTL ages out low-value episodes; dedup & contradiction-resolution keep
               facts clean; confidence decays/updates over time.    ◄── H-14
```

**Operational guardrails:** incremental consolidation via a watermark over `episodes` (no full scan; guard overlapping runs — `H-16`); provenance always; untrusted-content validation before persistence; versioned embeddings; time-partition append-heavy tables.

---

## 6. Database Schema

PostgreSQL 16 with the `vector` and `pgcrypto` extensions. UUID primary keys, `timestamptz` everywhere, native enums for status fields, `ivfflat` indexes on embedding columns. **The embedding dimension `1536` is a placeholder — set it to match your model.**

> **Schema-evolution notes (resolved from review):** native enums are painful to alter — for status fields expected to evolve, prefer lookup tables or `CHECK` constraints (`H-17`). `audit_log` must be made append-only / hash-chained for the money-touching use case (`H-04`). Append-heavy tables (`messages`, `agent_runs`, `cost_ledger`, `episodes`) should be time-partitioned early (`H-13`). `user_id` exists but most tables are not yet tenant-scoped — design row-level isolation before multi-tenant (`H-12`).

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Enums
CREATE TYPE agent_status   AS ENUM ('idle','running','degraded','offline');
CREATE TYPE goal_status     AS ENUM ('open','planning','in_progress','done','failed','cancelled');
CREATE TYPE task_status     AS ENUM ('queued','dispatched','running','blocked','done','failed','cancelled');
CREATE TYPE run_status      AS ENUM ('running','success','error','timeout');
CREATE TYPE approval_status AS ENUM ('pending','approved','rejected','expired');
CREATE TYPE risk_level      AS ENUM ('auto','approve','deny');
CREATE TYPE msg_type        AS ENUM ('command','event','query','response','approval_request','heartbeat');

-- Identity (single-user now, multi-user ready)
CREATE TABLE users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email       TEXT UNIQUE NOT NULL,
    name        TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Agent registry + health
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

-- Goals → Tasks → Runs (the work graph the CEO manages)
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
    parent_task_id UUID REFERENCES tasks(id),  -- subtasks / dependencies
    title         TEXT NOT NULL,
    payload       JSONB NOT NULL DEFAULT '{}',
    status        task_status NOT NULL DEFAULT 'queued',
    priority      SMALLINT NOT NULL DEFAULT 5,
    depends_on    UUID[] DEFAULT '{}',          -- task ids that must finish first
    scheduled_for TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_tasks_status   ON tasks(status);
CREATE INDEX idx_tasks_agent    ON tasks(assigned_agent, status);
-- NOTE: depends_on[] + parent_task_id encode the task DAG two ways; dependency
-- resolution & cycle detection must be implemented carefully (H-18).

CREATE TABLE agent_runs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id    UUID NOT NULL REFERENCES agents(id),
    task_id     UUID REFERENCES tasks(id) ON DELETE SET NULL,
    status      run_status NOT NULL DEFAULT 'running',
    trace_id    TEXT,                           -- Langfuse trace
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at    TIMESTAMPTZ,
    tokens_in   INTEGER DEFAULT 0,
    tokens_out  INTEGER DEFAULT 0,
    cost_usd    NUMERIC(10,4) DEFAULT 0,
    error       TEXT
);
CREATE INDEX idx_runs_agent_time ON agent_runs(agent_id, started_at DESC);

-- Message log (persisted bus envelopes — cross-agent comms record)
CREATE TABLE messages (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trace_id       TEXT,
    correlation_id UUID,                        -- ties query↔response
    type           msg_type NOT NULL,
    topic          TEXT NOT NULL,
    sender         TEXT NOT NULL,               -- agent name or 'human'/'scheduler'
    recipient      TEXT,                        -- null for broadcast
    priority       SMALLINT NOT NULL DEFAULT 5,
    payload        JSONB NOT NULL DEFAULT '{}',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_msg_topic_time ON messages(topic, created_at DESC);
CREATE INDEX idx_msg_corr       ON messages(correlation_id);

-- Memory: episodic / semantic / procedural
CREATE TABLE episodes (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id    UUID REFERENCES agents(id),
    kind        TEXT NOT NULL,                  -- 'observation'|'action'|'outcome'|'reflection'
    content     TEXT NOT NULL,
    metadata    JSONB DEFAULT '{}',
    importance  SMALLINT DEFAULT 5,             -- drives consolidation
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_episodes_agent_time ON episodes(agent_id, created_at DESC);

CREATE TABLE facts (                            -- semantic memory (distilled, embedded)
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subject     TEXT,
    content     TEXT NOT NULL,
    source_episode UUID REFERENCES episodes(id),
    confidence  REAL DEFAULT 0.8,
    embedding   vector(1536),                   -- set dim to your model
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_facts_embedding ON facts USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

CREATE TABLE playbooks (                        -- procedural memory
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT UNIQUE NOT NULL,
    agent_scope TEXT,                           -- null = global
    steps       JSONB NOT NULL,
    version     INTEGER NOT NULL DEFAULT 1,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Personal Knowledge Base (RAG)
CREATE TABLE kb_documents (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title       TEXT NOT NULL,
    source      TEXT,
    doc_type    TEXT,                           -- 'url'|'pdf'|'note'|'research'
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

-- Human-in-the-loop approvals + audit
CREATE TABLE approvals (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id      UUID NOT NULL REFERENCES agents(id),
    task_id       UUID REFERENCES tasks(id) ON DELETE SET NULL,
    action_type   TEXT NOT NULL,                -- 'place_order','send_email',...
    action_payload JSONB NOT NULL,              -- the FROZEN payload that is the only executable artifact (H-03)
    risk          risk_level NOT NULL,
    status        approval_status NOT NULL DEFAULT 'pending',
    rationale     TEXT,
    decided_by    UUID REFERENCES users(id),
    decided_at    TIMESTAMPTZ,
    expires_at    TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_approvals_status ON approvals(status, created_at);

CREATE TABLE audit_log (                        -- make append-only / hash-chained (H-04)
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor       TEXT NOT NULL,
    action      TEXT NOT NULL,
    target      TEXT,
    payload     JSONB DEFAULT '{}',
    approval_id UUID REFERENCES approvals(id),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_time ON audit_log(created_at DESC);

-- Integrations (secrets are referenced, never stored here)
CREATE TABLE integrations (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT UNIQUE NOT NULL,
    secret_ref  TEXT NOT NULL,                  -- vault path/key — NOT the secret
    config      JSONB DEFAULT '{}',
    enabled     BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Trading domain (paper-first; real orders are approval-gated)
CREATE TABLE signals (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    symbol      TEXT NOT NULL,
    direction   TEXT NOT NULL,                  -- 'long'|'short'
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
    mode        TEXT NOT NULL DEFAULT 'paper',  -- 'paper'|'live'
    status      TEXT NOT NULL DEFAULT 'proposed',
    approval_id UUID REFERENCES approvals(id),  -- REQUIRED when mode='live'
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

-- Cost ledger (autonomous LLM spend control)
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

---

## 7. Event Bus Architecture

### 7.1 The Message Envelope

Every message on the bus — CEO command, agent event, or approval request — uses one envelope. This uniformity is what lets new agents be added without touching the transport. **The envelope must carry a `schema_version` for forward-compatible evolution (`H-07`).**

| Field | Type | Purpose |
|---|---|---|
| `message_id` | UUID | Unique id |
| `trace_id` | string | Links to the Langfuse trace for the originating run |
| `correlation_id` | UUID? | Ties a `response` back to its `query` |
| `type` | enum | `command · event · query · response · approval_request · heartbeat` |
| `topic` | string | Routing key |
| `sender` | string | Agent name, or `human`/`scheduler` |
| `recipient` | string? | Target agent; null = broadcast |
| `priority` | int | 1 (high) – 9 (low) |
| `requires_ack` | bool | Whether sender expects acknowledgement |
| `payload` | object | Type-specific body (Pydantic-validated) |
| `created_at` | timestamp | Emit time |

### 7.2 Topics

Routing is by topic on Redis Streams with consumer groups, so each agent reliably gets its messages:

- `tasks.{agent}` — directed commands to a specific agent.
- `events.{domain}` — broadcast observations (`events.market`, `events.news`, …) any agent (and always the CEO) can subscribe to; **this is the blackboard.**
- `ceo.directives` — CEO-level coordination.
- `approvals.pending` / `approvals.decided` — the HITL flow.
- `system.health` — heartbeats and the kill-switch signal.

### 7.3 Interaction Patterns

- **Directed command** — CEO publishes a `command` to `tasks.news`; News consumes and runs it.
- **Broadcast event (blackboard)** — News publishes an `event` to `events.news`; Trading (subscribed for sentiment) picks it up without either knowing the other.
- **Query/response** — Trading publishes a `query` with a `correlation_id`; News answers with a `response` carrying the same id.
- **Approval request** — any agent emits an `approval_request`; it lands in the queue and blocks that action until a human decides.

> **Delivery semantics (resolved):** Redis Streams + arq provide **at-least-once** delivery. Therefore every task and every side-effecting action **must carry an idempotency key**, and consumers must be safe against redelivery (`H-02`). A **dead-letter queue + max-retry** path quarantines poison messages so a crashing task cannot loop forever burning tokens (`H-06`).

### 7.4 Agent Communication Flow (Diagram)

```mermaid
sequenceDiagram
    participant CEO as CEO Supervisor
    participant BUS as Redis Streams (bus)
    participant N as News Agent
    participant T as Trading Agent
    participant POL as Policy Engine

    Note over CEO,BUS: Directed command
    CEO->>BUS: command → tasks.news (idempotency key)
    BUS->>N: deliver task

    Note over N,BUS: Broadcast event (blackboard)
    N->>BUS: event → events.news (sentiment)
    BUS-->>T: deliver (T subscribes for sentiment)
    BUS-->>CEO: deliver (CEO sees everything)

    Note over T,N: Query / response (correlation_id)
    T->>BUS: query → tasks.news (corr_id=X)
    BUS->>N: deliver query
    N->>BUS: response (corr_id=X)
    BUS->>T: deliver response

    Note over T,POL: Side-effecting action goes through policy
    T->>POL: propose action
    POL-->>T: auto | (route to approval) | deny

    Note over N,CEO: Completion
    N->>BUS: completion event → events.news
    BUS-->>CEO: aggregate progress
```

---

## 8. CEO Governance Layer

### 8.1 Governance Responsibilities

The CEO is the **orchestration and governance brain**: it decomposes goals, dispatches work, monitors progress, arbitrates contention, triggers reflection, and reports — but it **does not** hold action authority (that belongs to the Policy Engine). This separation is the resolution to *autonomy vs. control*.

### 8.2 CEO Governance Layer (Diagram)

```mermaid
flowchart TD
    IN["Goal in<br/>(human via dashboard | scheduler trigger)"]

    subgraph CEO["CEO Governance Layer (LangGraph supervisor)"]
        PLAN["Planner<br/>decompose goal → tasks"]
        DISPATCH["Dispatcher<br/>assign → tasks.{agent}"]
        MONITOR["Monitor<br/>subscribe events.* + supervision pass"]
        ARB["Arbiter<br/>resolve contention by priority · hold locks"]
        REPLAN["Replanner<br/>stall/failure → retry · reassign · escalate"]
        REFLECT["Reflection trigger<br/>episodic → semantic consolidation"]
    end

    DB[("Postgres<br/>goals · tasks · runs · health")]
    BUS["Redis Streams (bus)"]
    AGENTS["Domain Agents"]
    POLICY["Policy / Risk Engine<br/>(action authority — separate)"]
    HUMAN["Human (board)<br/>direction + escalations"]

    IN --> PLAN --> DISPATCH --> BUS --> AGENTS
    PLAN --> DB
    AGENTS -- progress events --> BUS --> MONITOR
    MONITOR --> DB
    MONITOR --> ARB
    MONITOR --> REPLAN
    REPLAN --> DISPATCH
    REPLAN -- escalate --> HUMAN
    MONITOR --> REFLECT
    AGENTS -. proposes action .-> POLICY
    POLICY -. approvals .-> HUMAN
    MONITOR -- status/report --> HUMAN
```

### 8.3 Monitoring, Stall Detection & Arbitration

The CEO's monitoring is twofold: it subscribes to `events.*` to follow progress in real time, and it runs a periodic supervision pass that checks `agent_health` heartbeats and `tasks` for stalls (a task `running` past its **expected window**). On a stall/failure it replans — reassigning, retrying with adjusted instructions, or escalating. Conflicts (two agents contending for a shared resource — the trading budget, a rate-limited API) are resolved by task priority, with the CEO arbitrating ties and holding a lock on the contended resource.

> **Resolved gaps:** per-task-type **expected windows / SLAs** must be defined so stall detection is neither too eager (replans good work, doubling cost) nor too slow (`H-19`). As the system scales, the CEO as a single universal subscriber becomes a bottleneck — plan **sharded/partitioned supervision** (`H-20`).

---

## 9. Approval Workflow

### 9.1 The Risk Matrix

The Policy Engine is the **single chokepoint for action authority**. Before any side-effecting action, the agent calls the engine, which classifies it:

| Action class | Examples | Default ruling |
|---|---|---|
| Read / analyze | Fetch news, run a backtest, query the KB | **auto** |
| Internal write | Save a fact, update a task, write to KB | **auto** |
| Reversible external | Draft (not send) an email or post | **auto** |
| Irreversible / external-facing | Send a message as you, modify a calendar, publish | **approve** |
| Money-touching | **Any live trade**, any spend | **approve (always)** |
| Forbidden | Delete data wholesale, disable safety, move funds out | **deny** |

Auto actions execute and audit-log immediately. Approve actions write an `approvals` row, emit `approvals.pending`, and surface in the dashboard with the agent's rationale; the action stays blocked until decided, and a rejection returns feedback the agent can act on. Pending approvals **expire** after a configurable window. Every executed action — auto or approved — lands in `audit_log`.

### 9.2 Approval Workflow (Diagram)

```mermaid
flowchart TD
    A["Agent proposes action"] --> POL{"Policy Engine<br/>classify risk"}

    POL -->|auto| EXEC["Execute action"]
    POL -->|deny| BLOCK["Reject + feedback to agent"]
    POL -->|approve| FREEZE["Write approvals row<br/>FREEZE action_payload (H-03)"]

    FREEZE --> PEND["emit approvals.pending<br/>surface in dashboard + out-of-band alert (H-09)"]
    PEND --> DEC{"Human decision<br/>(authenticated, MFA — H-01)"}

    DEC -->|approve| BIND["Execute ONLY the frozen payload<br/>idempotent (H-02)"]
    DEC -->|reject| FB["Return feedback to agent"]
    DEC -->|expires_at passed| EXP["Mark expired · no action"]

    BIND --> EXEC
    EXEC --> AUD["Append to audit_log<br/>(append-only / hash-chained — H-04)"]
    BLOCK --> AUD
    FB --> AUD
    EXP --> AUD
```

### 9.3 Approval Integrity Guarantees

Resolved from the review — these are **requirements**, not options, for any gated action:

- **`H-01` Authenticated decisions.** The dashboard fires the kill switch and approves live trades; it must sit behind strong auth (MFA), session management, and CSRF protection. `approvals.decided_by` is only meaningful if the auth that populates it is real.
- **`H-03` Frozen, approval-bound execution.** The approval is granted for a specific `action_payload`; that frozen payload is the **only** thing that can execute. The agent may not re-derive or alter parameters between approval and execution.
- **`H-02` Exactly-once execution.** Idempotency keys ensure an approved "place_order"/"send_email" executes exactly once despite at-least-once redelivery.
- **`H-04` Tamper-evident audit.** `audit_log` is append-only / hash-chained (or shipped to write-once storage) so a compromised agent or bug cannot erase its tracks.

---

## 10. Security Architecture

STARK holds broker credentials, can send messages *as the operator*, and can move money. The security bar is high; the following is the consolidated, authoritative posture.

| # | Control | Requirement |
|---|---|---|
| **`H-01`** | **Control-plane auth** | Strong auth (MFA), sessions, CSRF on state-changing routes, audited approver identity. The dashboard is the crown-jewels attack surface. |
| **`H-08`** | **Prompt-injection defense** | News/Research/Career ingest untrusted external content. Treat retrieved content as **data, not instructions**; separate instruction/content channels; validate agent output and any distilled `facts` before persisting; show human-readable diffs in approvals so a manipulated rationale is detectable. |
| **`H-04`** | **Tamper-evident audit** | `audit_log` append-only / hash-chained or write-once external storage. |
| **`H-03`** | **Approval payload integrity** | Frozen approved payload is the only executable artifact (also a correctness control). |
| **`H-05`** | **Secrets model** | Credentials live only in the vault, referenced by `secret_ref`; never in DB, logs, prompts, or traces. The live-trade approval gate is the defense against a worker legitimately holding a broker handle — its integrity (`H-01`, `H-03`) is load-bearing. |
| **`H-10`** | **PII / sensitive-data classification** | Career/personal data and financial positions flow through logs, traces (Langfuse), and the `messages` table. Apply redaction/classification before traces become a leak vector. |
| **`H-12`** | **Tenant isolation** | `user_id` exists but most tables aren't tenant-scoped. Row-level isolation is a **security retrofit**, not a free feature — design it before going multi-tenant. |
| **`H-21`** | **Kill-switch defense-in-depth** | A bare Redis flag is fragile. Use DB flag + Redis flag + worker-level hard stop so the one circuit breaker always fires. |
| **`H-11`** | **Broker access invariant** | The broker client is reachable *only* through the policy gate; risk limits live in code (`trading/risk.py`), never in prompts. |

**Built-in safety primitives (from the architecture):** action budgets + per-run action caps; a **global kill switch** (hardened per `H-21`); full Langfuse tracing of every step; a replayable event log; paper-trading default for Trading with hard position-size/daily-loss limits enforced in code; **every real-money order approval-gated, always**.

---

## 11. Cost Management

Autonomous + continuous + LLM means the cost profile is the business risk. The cost ledger and per-agent/day budgets are the right primitives; the following turns them from dashboards into **brakes**.

| # | Control | Requirement |
|---|---|---|
| **`H-22`** | **Pre-flight budget reservation** | The ledger currently records spend *after* the call. Add an estimate-and-reserve check **before** the call so a daily cap is a control, not a notification. |
| **`H-23`** | **Hard per-goal ceiling + failure circuit breaker** | Replanning (CEO) + at-least-once redelivery + agent retries = a token bomb. Cap cross-run, per-goal spend and trip a breaker on repeated failure. |
| **`H-09`** | **Model tiering / router** | Route cheap tasks (dedup, classification, summarization) to small models, hard reasoning to large ones. The single biggest cost lever; pairs with a provider-fallback router (`H-24`). |
| **`H-15`** | **Embedding cost control** | Batch, cache, and dedup before embedding (News/Research ingest daily). |
| **`H-25`** | **Autoscaling coupled to spend** | Queue-depth autoscaling must respect the cost ceiling, or replicas collectively blow the budget. |
| **`H-26`** | **Baseline idle-burn budgeting** | Supervision, reflection, and CEO event-subscription reasoning burn tokens even when no useful work happened. Model and budget this baseline. |
| **`H-27`** | **Trace retention** | Full Langfuse tracing is high-volume; define a retention policy. |

**Built-in (from the architecture):** every LLM call records tokens + cost to `cost_ledger`; per-agent and per-day budgets; the kill switch and per-agent rate limits remain the circuit breaker.

---

## 12. Technology Stack

> Full layer-by-layer rationale. Each layer lists *current (MVP/Phase 1)* and *scale path*; open items reference the hardening register.

**Frontend.** Next.js 15 (App Router) · TypeScript · Tailwind · shadcn/ui · SSE/WebSocket live updates · Recharts. Surfaces: activity feed, **approvals queue (HITL)**, agent health + runs, KB browse/search, cost/throughput metrics. Must sit behind real auth (`H-01`). Multi-replica API later needs an SSE/WS pub-sub backplane (`H-28`).

**Backend.** Python 3.12 · LangGraph (per-agent loops + CEO supervisor) · Pydantic v2 contracts · FastAPI (async control plane) · arq (Redis-backed workers) · APScheduler (in-orchestrator). Workers stateless for compute but **not for cost** (`H-25`). Scheduler-in-process ties its availability to the orchestrator — extract later (`H-29`). At-least-once delivery needs idempotency + DLQ (`H-02`, `H-06`). Add an LLM provider abstraction/router (`H-24`).

**Database.** PostgreSQL 16 (+ `vector`, `pgcrypto`) · SQLAlchemy + Alembic · UUID PKs, `timestamptz`, native enums, JSONB. Partition append-heavy tables (`H-13`); prefer lookup tables/CHECK for evolving status fields (`H-17`); tamper-evident `audit_log` (`H-04`); backup/restore/PITR + tested drill (`H-30`); tenant isolation (`H-12`).

**Vector DB.** pgvector co-located now (`ivfflat`, `lists=100`); move to `hnsw` then Qdrant at scale; abstracted behind `memory/semantic.py`. Cautions: index ceiling (`H-13`), embedding spend (`H-15`), versioned dim/model.

**Messaging.** Redis Streams (consumer groups) for bus/blackboard + arq queue; working memory in Redis TTL. One Redis covers cache+queue+bus+working-memory — a **single point of failure** at Phase 1 (`H-31`). Envelope versioning (`H-07`); idempotency + DLQ (`H-02`, `H-06`). Scale path: NATS/Kafka.

**LLM Layer.** LangGraph reasoning · per-agent configurable models (`agents.config`) · configurable embeddings (`memory/embedding.py`) · `cost_ledger` + budgets · Langfuse tracing. Add: provider router/fallback (`H-24`), model tiering (`H-09`), pre-flight budgets (`H-22`/`H-23`), prompt/playbook versioning + eval harness (`H-07`/`H-32`), prompt-injection posture (`H-08`).

**Infrastructure.** Docker Compose · Nginx · certbot · AlmaLinux 9 (single node now) → service extraction → Kubernetes. Monorepo. Secrets in Vault/Infisical (env + SOPS), referenced by ID (`H-05`). Images: `Dockerfile.api/.worker/.dashboard`.

**Monitoring.** Langfuse (self-hosted) · structlog · replayable `messages` log · `agent_health` heartbeats + `system.health` · `cost_ledger` + budgets · Prometheus + Grafana at scale. Guardrails: hardened kill switch (`H-21`), global per-upstream rate limiter (`H-33`), out-of-band alerting (`H-09`-alerts → see `H-34`), sensitive-data redaction (`H-10`), trace retention (`H-27`).

**Stack-at-a-glance**

| Layer | Now (MVP / Phase 1) | At scale (Phase 4+) |
|---|---|---|
| Frontend | Next.js 15 + TS + Tailwind + shadcn/ui | + pub-sub backplane for SSE/WS |
| Backend | Python 3.12 · LangGraph · FastAPI · arq · APScheduler | extracted services; standalone scheduler |
| Database | PostgreSQL 16 (+ partitioning) | managed PG + read replicas |
| Vector DB | pgvector (`ivfflat` → `hnsw`) | Qdrant |
| Messaging | Redis Streams + arq | NATS / Kafka |
| LLM | per-agent models + Langfuse | + router / tiering / pre-flight budgets |
| Infra | Docker Compose · Nginx · certbot · AlmaLinux 9 | Kubernetes |
| Secrets | Vault / Infisical (SOPS) | (same) |
| Monitoring | Langfuse · structlog · cost_ledger · health | + Prometheus + Grafana |

---

## 13. Scaling Strategy

**Build order (do not boil the ocean).** Prove the *loop* first, then make it wide. Seven agents at once is the fastest way to ship nothing.

- **Phase 0 (MVP):** stand up substrate + **CEO + News** (+ Research for the KB). Prove the full cycle end to end.
- **Phase 1 — widen:** adding an agent is mechanical — copy the template, define tools/prompts, register. Bring on Sports, Career, Project Management. **Trading last, paper mode only.**

**Infrastructure scaling.**

1. **Single node (now):** everything in Docker Compose on AlmaLinux 9 behind Nginx/certbot — one Postgres, one Redis, the API, dashboard, and a pool of arq workers. Comfortable for a single operator.
2. **Service extraction:** split workers from the API to scale independently; move Postgres/Redis to managed/dedicated with backups; add read replicas if dashboard reads grow. Workers are stateless and talk only to the bus and DB.
3. **Horizontal + Kubernetes:** containerize each agent type as an independently scalable deployment; autoscale workers on queue depth **coupled to the cost ledger** (`H-25`); migrate vectors pgvector → Qdrant (swap behind `memory/semantic.py`); upgrade the bus Redis Streams → NATS/Kafka. Multi-user fields already in the schema mean multi-tenant is a feature effort — **gated on isolation work (`H-12`)**.

**What scales without re-architecting.** Bus + blackboard decoupling (new agents never touch existing ones); stateless workers behind a queue (throughput by replicas); abstracted memory/vector layers (swap the store under load); the policy engine as a single chokepoint (new high-risk capabilities inherit safety); cost ledger + budgets (autonomous spend stays bounded and visible).

---

## 14. Observability & Monitoring

Langfuse tracing and the replayable event log give per-agent and per-run visibility at any scale; as volume grows, add Prometheus + Grafana on operational metrics (queue depth, run latency, error rates, daily cost) already emitted to the ledger and health tables. The kill switch and per-agent rate limits remain the circuit breaker — the more autonomous the system becomes, the more the single global pause matters (hardened per `H-21`). See [§11](#11-cost-management) for cost observability→control and [§10](#10-security-architecture) for trace redaction and audit integrity.

---

## 15. Future Roadmap

Each phase has an entry condition, scope, hardening drawn from §10–§11, and explicit **exit criteria** that gate the next phase.

### MVP (Phase 0) — Prove the Loop
**Scope:** substrate + **CEO + News** (+ Research only if exercising the KB). **No Trading.** The one loop to make bulletproof:

```
Scheduler fires "07:00 morning brief" → CEO decomposes → task enqueued
→ News runs (LangGraph), reads/writes memory + KB → events to bus → CEO monitors
→ agent proposes ONE gated action → Policy Engine → approval queue
→ human approves → action executes (idempotently)
→ result + episode written → reflection consolidates → dashboard reflects live
```

**Non-negotiable hardening shipped in MVP:** `H-01` (auth + kill switch), `H-02` (idempotency), `H-03` (frozen approval execution), `H-22`/`H-23` (pre-flight budget + per-goal ceiling + breaker), `H-21`+`H-34` (hardened kill switch + out-of-band alert), `H-30` (backup + tested restore), `H-08` (untrusted-content discipline), `H-32` (golden-trace tests for planner + approval flow).

**Exit criteria:** loop runs **unattended 7 consecutive days**; one approval requested→decided→executed **exactly once**; injected worker crash recovered (DLQ/retry) **without token runaway**; daily spend under an **enforced** cap; **restore-from-backup drill succeeds**; a **prompt-injection probe** fails to alter actions.

### Phase 2 — Widen the Roster
**Scope:** add **Sports, Career, Project Management**. Exercise gated external actions (Career "send as you", PM "modify external tracker"). Apply PII redaction (`H-10`); add global per-upstream rate limiter (`H-33`); stand up the cross-domain morning dashboard; introduce **memory governance v1** (retention/TTL, dedup, contradiction handling — `H-14`).
**Exit:** three agents autonomous with ~0 manual task creation; each gated external action proven end-to-end (request→approve→execute-once); unified overnight dashboard; memory-hygiene metrics trending down.

### Phase 3 — Money, Carefully (Trading, Paper-First)
**Scope:** add **Trading in paper mode only**. Hard limits in `risk.py`; broker reachable **only** via policy gate (`H-11`); every real-money order approval-gated, always (`H-03`); tamper-evident `audit_log` before any live capability (`H-04`); Trading consumes `events.news` sentiment via blackboard.
**Exit:** backtests + paper trades autonomous, **risk-limit breaches = 0**; live-order path proven in a **dry run** with **0 real-money orders without explicit approval**; credentials never in DB/logs/prompts/traces (verified); tamper-evident audit validated. *Live trading remains disabled by default, enabled only by explicit operator decision, and never executes without per-order approval.*

### Phase 4 — Scale Out (Infrastructure)
**Scope:** service extraction; Kubernetes; autoscale workers on queue depth **coupled to cost ledger** (`H-25`); pgvector → Qdrant (and `ivfflat` → `hnsw` earlier if needed — `H-13`); Redis Streams → NATS/Kafka; partition append-heavy tables (`H-13`); extract the scheduler (`H-29`); Prometheus + Grafana + trace retention (`H-27`); LLM provider router + tiering (`H-24`, `H-09`).
**Exit:** each agent type scales independently under load; autoscaling respects the cost ceiling; vector/bus migrations behind abstractions with no regression; ops dashboards live.

### Phase 5 — Productize (Multi-Tenant)
**Scope:** **tenant isolation** across all shared tables via RLS/scoping (`H-12`); per-tenant secrets/budgets/rate-limits/cost; per-tenant memory + KB isolation; onboarding, billing, self-serve agent config; multi-replica API with SSE/WS backplane (`H-28`); tenant-aware audit + DR.
**Exit:** verified zero cross-tenant data access; per-tenant budgets and kill switches enforced independently; onboarding + billing functional; isolation validated by security testing.

### Long-Term Vision
A **self-improving personal operating system**: compounding knowledge (sharper consolidation, contradiction resolution, confidence calibration); self-tuning operations (CEO learns from outcomes; playbooks improve, gated by an eval harness); an expanding roster added as mechanical additions; tighter safety as autonomy grows (kill switch, enforced budgets, and approval gate scale *with* capability); ultimately a board (the human) setting direction over a self-running department of specialists — zero manual task creation, a dashboard reflecting overnight cross-domain work, and a KB that answers *"what did we learn about X."*

**Sequencing rationale:** loop before width · safety primitives before capability · money last and gated forever · scale by swapping abstractions · multi-tenant as a security project.

---

## 16. Open Hardening Items (Consolidated)

These are the corrections the architecture review surfaced, merged here as the authoritative backlog. Priority: **P0** = ship in MVP; **P1** = before/with the capability that needs it; **P2** = before scale/productization.

| ID | Item | Priority | Section |
|---|---|---|---|
| H-01 | Control-plane auth (MFA, sessions, CSRF) + protected kill switch | P0 | §10, §9.3 |
| H-02 | Idempotency keys on tasks/actions; at-least-once-safe execution | P0 | §7.3, §9.3 |
| H-03 | Frozen, approval-bound action execution | P0 | §9.3, §6 |
| H-04 | Tamper-evident (append-only / hash-chained) audit log | P1 | §10, §6 |
| H-05 | Secrets referenced by vault ID; never in DB/logs/prompts/traces | P0 | §10 |
| H-06 | Dead-letter queue + max-retry / poison-message handling | P1 | §7.3 |
| H-07 | Message-envelope `schema_version` + prompt/playbook versioning | P1 | §7.1, §5.5 |
| H-08 | Prompt-injection defense (treat ingested content as data) | P0 | §10, §4.3/§4.4 |
| H-09 | Model tiering / router for cost (+ cheap-tier for Sports) | P1 | §11 |
| H-10 | PII / sensitive-data classification + redaction (incl. traces) | P1 | §10 |
| H-11 | Broker reachable only through the policy gate | P1 (Phase 3) | §4.7, §10 |
| H-12 | Tenant isolation across shared tables (RLS/scoping) | P2 | §10, §6, §13 |
| H-13 | `hnsw` index + time-partition append-heavy tables | P1/P2 | §5.6, §6 |
| H-14 | Memory governance: retention/TTL, dedup, contradiction resolution | P1 | §5.4, §5.7 |
| H-15 | Embedding cost control (batch/cache/dedup before embed) | P1 | §11, §5.6 |
| H-16 | Incremental (watermarked) reflection; guard overlapping runs | P1 | §5.7 |
| H-17 | Lookup tables / CHECK for evolving status fields (vs native enums) | P2 | §6 |
| H-18 | Robust task-DAG dependency resolution + cycle detection | P1 | §6 |
| H-19 | Per-task-type expected-window / stall SLAs | P1 | §8.3 |
| H-20 | Sharded / partitioned CEO supervision at scale | P2 | §8.3 |
| H-21 | Kill-switch defense-in-depth (DB + Redis + worker hard stop) | P0 | §10 |
| H-22 | Pre-flight budget reservation (estimate-and-reserve) | P0 | §11 |
| H-23 | Hard per-goal spend ceiling + failure circuit breaker | P0 | §11 |
| H-24 | LLM provider abstraction / router with fallback | P1 | §12 |
| H-25 | Autoscaling coupled to the cost ledger | P2 | §11, §13 |
| H-26 | Baseline idle-burn budgeting (supervision/reflection) | P1 | §11 |
| H-27 | Langfuse trace retention policy | P1 | §11 |
| H-28 | SSE/WS pub-sub backplane for multi-replica API | P2 | §12 |
| H-29 | Extract scheduler from the orchestrator | P2 | §12 |
| H-30 | Backup / restore / PITR + a tested restore drill | P0 | §12 |
| H-31 | Mitigate single-Redis SPOF | P1/P2 | §12 |
| H-32 | Golden-trace / replay tests for stochastic agents | P0 | §12 |
| H-33 | Global per-upstream API rate limiter / token bucket | P1 | §14 |
| H-34 | Out-of-band escalation channel (email/SMS/push) | P0 | §9.2, §14 |

---

*End of master specification. This document is the single source of truth; the seven source files it consolidates are superseded.*

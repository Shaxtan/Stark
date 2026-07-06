# STARK — MVP Technical Specification (Phase 1)
## CEO Agent · News Agent · Shared Memory · Dashboard

**Status:** v1.0 — implementation-ready
**Scope:** Phase 1 only (the Loop). Derived from [`MASTER_SPECIFICATION.md`](./MASTER_SPECIFICATION.md) and [`IMPLEMENTATION_PLAN.md`](./IMPLEMENTATION_PLAN.md).
**Goal of Phase 1:** prove the full cycle end-to-end — scheduler fires a goal → CEO plans & dispatches → News runs, reads/writes memory → emits events → CEO monitors → one gated action flows through the approval gate → dashboard reflects it live — with the P0 safety hardening in place.

> This document is detailed enough to begin implementation immediately. It contains **no source code** — only specifications: data contracts, field tables, event flows, sequence diagrams, and acceptance gates. Hardening IDs (`H-nn`) reference the master spec §16 register.

---

## Table of Contents

1. [Scope & Non-Scope](#1-scope--non-scope)
2. [Detailed System Design](#2-detailed-system-design)
3. [Service Boundaries](#3-service-boundaries)
4. [Folder Structure](#4-folder-structure)
5. [PostgreSQL Schema](#5-postgresql-schema)
6. [pgvector Usage](#6-pgvector-usage)
7. [Redis Usage](#7-redis-usage)
8. [Memory Architecture](#8-memory-architecture)
9. [Event Bus Flows](#9-event-bus-flows)
10. [CEO Decision Loop](#10-ceo-decision-loop)
11. [News Ingestion Pipeline](#11-news-ingestion-pipeline)
12. [API Contracts](#12-api-contracts)
13. [Authentication Architecture](#13-authentication-architecture)
14. [Dashboard Screens](#14-dashboard-screens)
15. [Docker Architecture](#15-docker-architecture)
16. [Acceptance Criteria](#16-acceptance-criteria)

---

## 1. Scope & Non-Scope

### In scope (Phase 1)
- **CEO Agent** — goal decomposition, dispatch, monitoring, replanning, reflection trigger.
- **News Agent** — fetch/dedupe/summarize, daily digest, topic alerts, KB ingest, one gated action (publish/share).
- **Shared Memory** — working (Redis TTL), episodic, semantic (pgvector), procedural; reflection consolidation.
- **Dashboard** — activity feed, approvals, agents, knowledge, metrics, login.
- **Substrate** — FastAPI control plane, arq workers, APScheduler, Redis Streams bus, Policy Engine, Langfuse, cost ledger, Vault/secrets, auth.

### Out of scope (deferred)
- Research/Career/Project Mgmt/Trading/Sports agents.
- Trading tables (`signals`, `orders`, `positions`) and broker integration.
- Kubernetes, Qdrant, NATS/Kafka, multi-tenant isolation, read replicas.
- Deep KB/RAG (a minimal ingest path exists; depth is Phase 2).

### Single canonical Phase-1 use case ("the Loop")
> **"Every weekday 07:00, produce the morning news brief; if the brief is to be shared externally, require approval."**
This one scheduled goal exercises every substrate component and is the basis for the acceptance criteria.

---

## 2. Detailed System Design

### 2.1 Component overview

```mermaid
flowchart TD
    subgraph PRES["Presentation"]
        DASH["Next.js 15 Dashboard"]
    end
    subgraph CTRL["Control Plane (FastAPI)"]
        API["REST + SSE/WS · auth · approvals · kill switch"]
        SCHED["APScheduler<br/>cron/interval/event"]
    end
    subgraph ORCH["Orchestration"]
        CEO["CEO Supervisor (LangGraph)"]
        POL["Policy Engine"]
        BUD["Budget/Cost service"]
    end
    subgraph WORK["Workers (arq)"]
        NEWS["News Agent (LangGraph)"]
        REFLECT["Reflection job"]
    end
    subgraph DATA["State"]
        PG[("PostgreSQL 16 + pgvector")]
        REDIS[("Redis<br/>bus · queue · working mem · cache")]
        VAULT["Vault / Infisical"]
    end
    OBS["Langfuse + structlog"]

    DASH <-->|HTTPS / SSE| API
    API --> CEO
    SCHED --> CEO
    CEO --> POL
    CEO <-->|Streams| REDIS
    CEO -->|enqueue| REDIS
    REDIS -->|dispatch| NEWS
    NEWS <-->|Streams events| REDIS
    NEWS <--> PG
    NEWS <--> REDIS
    CEO <--> PG
    POL --> PG
    POL --> API
    NEWS --> VAULT
    REFLECT --> PG
    NEWS -.traces.-> OBS
    CEO -.traces.-> OBS
```

### 2.2 Runtime processes (Phase 1)
| Process | Container | Responsibility |
|---|---|---|
| API + scheduler + CEO | `api` | FastAPI control plane; hosts APScheduler and the CEO supervisor graph (in-process for MVP). |
| Worker pool | `worker` | arq workers running the News agent graph and the reflection job. |
| Dashboard | `dashboard` | Next.js 15 SSR + route handlers proxying to `api`. |
| Postgres | `postgres` | Source of truth + vector store. |
| Redis | `redis` | Bus + queue + working memory + cache. |
| Langfuse | `langfuse` | Tracing UI/store (self-hosted). |
| Reverse proxy | `nginx` | TLS termination (certbot), routing to `api`/`dashboard`. |

> **MVP simplification (documented):** the CEO supervisor and APScheduler run **in the `api` process** for Phase 1. Service extraction (separate scheduler/orchestrator) is Phase 4 (`H-29`). Workers are already separate so News scales independently.

---

## 3. Service Boundaries

| Boundary | Owns | Must NOT do | Talks to |
|---|---|---|---|
| **Control Plane (API)** | HTTP, auth, SSE/WS fan-out, approval endpoints, kill switch, config | Run agent reasoning beyond CEO orchestration; hold broker/secret values | DB, Redis (bus+cache), CEO graph |
| **CEO Supervisor** | Planning, dispatch, monitoring, replanning, reflection trigger, arbitration | Hold **action authority** (that's the Policy Engine); execute side-effects | Bus, DB, Policy Engine |
| **Policy Engine** | Classify every proposed action `auto/approve/deny`; create approvals; audit | Plan or schedule work | DB (approvals/audit), bus |
| **News Worker** | Reasoning loop, source fetch, summarize, KB ingest, propose actions | Execute a gated action directly; write to other agents' private state | Bus, DB, memory, integrations, Vault |
| **Memory Layer** | Read/write working/episodic/semantic/procedural; reflection | Make policy or planning decisions | DB, Redis, embedding client |
| **Bus** | Transport (publish/subscribe, consumer groups, envelope) | Business logic | Redis Streams |
| **Budget/Cost service** | Pre-flight reservation, ledger writes, per-goal ceiling, breaker | Override the kill switch | DB (cost_ledger), Redis |

**Golden rules:**
- No agent imports another agent. All cross-agent comms go through the bus/blackboard.
- No side-effecting action bypasses the Policy Engine.
- Secrets are fetched by reference at call time; never persisted to DB/logs/prompts/traces (`H-05`).

---

## 4. Folder Structure (Phase 1)

```
personal-ai-os/
├── apps/
│   ├── dashboard/
│   │   ├── app/
│   │   │   ├── (dashboard)/page.tsx              # activity feed
│   │   │   ├── (dashboard)/approvals/page.tsx
│   │   │   ├── (dashboard)/agents/page.tsx
│   │   │   ├── (dashboard)/knowledge/page.tsx
│   │   │   ├── (dashboard)/metrics/page.tsx
│   │   │   ├── login/page.tsx
│   │   │   └── api/                              # route handlers → proxy to FastAPI / SSE
│   │   ├── components/  lib/ (api client, sse/ws hooks)  package.json
│   └── api/
│       ├── main.py  deps.py  ws.py
│       └── routers/ goals.py tasks.py agents.py approvals.py knowledge.py events.py system.py auth.py
├── agents/
│   ├── core/ base_agent.py graph_utils.py tooling.py reflection.py contracts.py
│   ├── ceo/  graph.py planner.py monitor.py prompts.py
│   └── news/ graph.py tools.py state.py prompts.py
├── memory/ working.py episodic.py semantic.py procedural.py embedding.py
├── knowledge_base/ ingest.py retrieve.py loaders/
├── bus/ client.py envelope.py topics.py
├── scheduler/ schedules.py
├── policy/ engine.py rules.py
├── integrations/ base.py news_sources/
├── db/ models.py session.py migrations/
├── observability/ tracing.py logging.py
├── shared/ config.py secrets.py schemas.py
├── docker/ Dockerfile.api Dockerfile.worker Dockerfile.dashboard nginx/personal-ai-os.conf
├── scripts/ seed_agents.py run_worker.py
├── tests/
├── docker-compose.yml  pyproject.toml  .env.example  README.md
```

---

## 5. PostgreSQL Schema

PostgreSQL 16 with extensions `vector` and `pgcrypto`. UUID PKs (`gen_random_uuid()`), `timestamptz` everywhere, native enums, JSONB payloads. **Phase 1 creates 16 tables** (trading tables deferred). Schema definitions below are presented as field specifications (the canonical DDL lives in master spec §6).

### 5.1 Enums
| Enum | Values |
|---|---|
| `agent_status` | idle · running · degraded · offline |
| `goal_status` | open · planning · in_progress · done · failed · cancelled |
| `task_status` | queued · dispatched · running · blocked · done · failed · cancelled |
| `run_status` | running · success · error · timeout |
| `approval_status` | pending · approved · rejected · expired |
| `risk_level` | auto · approve · deny |
| `msg_type` | command · event · query · response · approval_request · heartbeat |

### 5.2 Tables (field-level)

**users** — identity (single-user now, multi-user ready)
| Field | Type | Notes |
|---|---|---|
| id | UUID PK | |
| email | TEXT UNIQUE NOT NULL | login identity |
| name | TEXT | |
| password_hash | TEXT | **added Phase 1** for auth (`H-01`); Argon2id |
| created_at | TIMESTAMPTZ | default now() |

**agents** — registry + config
| Field | Type | Notes |
|---|---|---|
| id | UUID PK | |
| name | TEXT UNIQUE | 'ceo','news' |
| type | TEXT | |
| status | agent_status | default idle |
| config | JSONB | model, rate limits, budgets |
| enabled | BOOLEAN | default true |
| created_at | TIMESTAMPTZ | |

**agent_health** — heartbeats · idx `(agent_id, heartbeat_at DESC)`
`id, agent_id→agents, heartbeat_at, status(agent_status), detail JSONB`

**goals** — top of the work graph
`id, user_id→users, title, description, status(goal_status), source('user'|'scheduler'|'agent'), priority SMALLINT(1–9), created_at, updated_at`

**tasks** — dispatched units · idx `(status)`, `(assigned_agent,status)`
| Field | Type | Notes |
|---|---|---|
| id | UUID PK | |
| goal_id | UUID→goals | |
| assigned_agent | UUID→agents | |
| parent_task_id | UUID→tasks | subtasks |
| title | TEXT | |
| payload | JSONB | task input |
| status | task_status | |
| priority | SMALLINT | |
| depends_on | UUID[] | predecessor task ids |
| idempotency_key | TEXT UNIQUE | **added Phase 1** (`H-02`) |
| scheduled_for | TIMESTAMPTZ | |
| expected_window_s | INTEGER | **added Phase 1** stall SLA (`H-19`) |
| created_at / updated_at | TIMESTAMPTZ | |

**agent_runs** — per-execution record · idx `(agent_id, started_at DESC)`
`id, agent_id→agents, task_id→tasks, status(run_status), trace_id(Langfuse), started_at, ended_at, tokens_in, tokens_out, cost_usd NUMERIC(10,4), error`

**messages** — persisted bus envelopes · idx `(topic, created_at DESC)`, `(correlation_id)`
`id, trace_id, correlation_id, type(msg_type), topic, sender, recipient, priority, schema_version INT (H-07), payload JSONB, created_at` — *time-partition (H-13)*

**episodes** — episodic memory · idx `(agent_id, created_at DESC)`
`id, agent_id→agents, kind('observation'|'action'|'outcome'|'reflection'), content TEXT, metadata JSONB, importance SMALLINT(1–9), created_at` — *time-partition (H-13)*

**facts** — semantic memory · idx ivfflat on embedding
`id, subject, content, source_episode→episodes (provenance, NOT NULL by policy), confidence REAL, embedding vector(N), created_at`

**playbooks** — procedural memory
`id, name UNIQUE, agent_scope(null=global), steps JSONB, version INT, created_at`

**kb_documents** — `id, title, source, doc_type, metadata JSONB, created_at`
**kb_chunks** — idx `(document_id)`, ivfflat on embedding — `id, document_id→kb_documents, chunk_index, content, embedding vector(N), created_at`

**approvals** — HITL gate · idx `(status, created_at)`
| Field | Type | Notes |
|---|---|---|
| id | UUID PK | |
| agent_id | UUID→agents | |
| task_id | UUID→tasks | |
| action_type | TEXT | 'publish_digest', etc. |
| action_payload | JSONB | **FROZEN** — only executable artifact (`H-03`) |
| payload_hash | TEXT | hash of frozen payload (`H-03`) |
| risk | risk_level | |
| status | approval_status | |
| rationale | TEXT | agent's why |
| decided_by | UUID→users | authenticated approver (`H-01`) |
| decided_at | TIMESTAMPTZ | |
| expires_at | TIMESTAMPTZ | auto-expire |
| created_at | TIMESTAMPTZ | |

**audit_log** — append-only / hash-chained (`H-04`) · idx `(created_at DESC)`
`id, actor, action, target, payload JSONB, approval_id→approvals, prev_hash TEXT, entry_hash TEXT (H-04), created_at`

**integrations** — `id, name UNIQUE, secret_ref (vault path, NOT the secret), config JSONB, enabled, created_at`

**cost_ledger** — spend · idx `(agent_id, created_at DESC)`
`id, agent_id→agents, run_id→agent_runs, goal_id→goals (added Phase 1 for per-goal ceiling, H-23), model, tokens_in, tokens_out, cost_usd NUMERIC(10,4), reserved BOOLEAN (pre-flight reservation, H-22), created_at`

### 5.3 Phase-1 schema additions over master spec §6
- `users.password_hash` (auth, `H-01`)
- `tasks.idempotency_key` (`H-02`), `tasks.expected_window_s` (`H-19`)
- `messages.schema_version` (`H-07`)
- `approvals.payload_hash` (`H-03`)
- `audit_log.prev_hash` / `entry_hash` (`H-04`)
- `cost_ledger.goal_id` (`H-23`), `cost_ledger.reserved` (`H-22`)
- Time partitioning on `messages`, `episodes`, `agent_runs`, `cost_ledger` (`H-13`)

---

## 6. pgvector Usage

| Aspect | Phase 1 choice | Rationale |
|---|---|---|
| Extension | `vector` co-located in Postgres | Minimal infra; one DB for relational + vector. |
| Columns | `facts.embedding`, `kb_chunks.embedding` | Semantic memory + KB. |
| Dimension | `vector(N)` where **N = embedding model output dim** | Set once in `memory/embedding.py`; **must match the chosen model** before first write. |
| Index | `ivfflat (… vector_cosine_ops) WITH (lists=100)` | Default per spec. Re-evaluate `hnsw` if recall/insert pressure appears (`H-13`). |
| Distance | cosine | matches `vector_cosine_ops`. |
| Retrieval | top-k similarity, confidence-weighted, provenance-carrying | k configurable (default 8); filter low-confidence facts. |

**Operational rules:**
- Embedding **model id + dimension are config** (`memory/embedding.py`); changing them is a planned re-embed, not an ad-hoc edit.
- **Batch + cache + dedup before embedding** (`H-15`) — never embed an already-seen chunk.
- `ivfflat` requires the table populated before index tuning; run `ANALYZE` after bulk inserts.

---

## 7. Redis Usage

One Redis instance serves four roles in Phase 1 (documented SPOF, `H-31`).

| Role | Mechanism | Key/stream pattern | Notes |
|---|---|---|---|
| **Event bus / blackboard** | Redis Streams + consumer groups | `tasks.{agent}`, `events.{domain}`, `ceo.directives`, `approvals.pending`, `approvals.decided`, `system.health` | One consumer group per subscribing agent; ack on process; pending-entries-list drives retry/DLQ (`H-06`). |
| **Task queue** | arq (Redis lists/sorted sets) | arq default keys | Worker concurrency configurable. |
| **Working memory** | Redis keys with TTL | `wm:{task_id}:{slot}` | Private per task; auto-expires at task end. |
| **Cache / locks / flags** | Redis keys | `killswitch:global`, `lock:{resource}`, `ratelimit:{upstream}`, `budget:reserve:{goal_id}` | Kill switch (mirrored in DB, `H-21`); arbitration locks; per-upstream limiter; budget reservation. |

**Bus delivery semantics:** at-least-once. Consumers MUST be idempotent (`H-02`). A message exceeding max-deliveries moves to a `*.dlq` stream and raises an alert (`H-06`, `H-34`).

**Kill switch:** `killswitch:global = on` is checked by every worker before each step **and** mirrored to a DB flag; workers also honor a `system.health` stop signal — three layers (`H-21`).

---

## 8. Memory Architecture

### 8.1 Tiers (Phase 1)
| Tier | Store | Scope | Lifetime | Phase-1 use |
|---|---|---|---|---|
| Working | Redis TTL (`wm:*`) | Private to a task | Task duration | News reasoning scratchpad |
| Episodic | `episodes` | Shared | Long-lived | Every observation/action/outcome |
| Semantic | `facts` + pgvector | Shared | Long-lived | Distilled, retrieved during reasoning |
| Procedural | `playbooks` | Shared/scoped | Versioned | Morning-brief playbook |
| Knowledge Base | `kb_documents`/`kb_chunks` | Shared | Long-lived | News-ingested items |

### 8.2 Reflection / consolidation
- Runs as a **CEO-triggered sub-task** on the worker pool, on a schedule (e.g., nightly).
- Reads recent **high-`importance`** episodes using a **watermark** (no full scan; guard overlapping runs — `H-16`).
- Distills into `facts`: each fact embedded, `subject` set, `source_episode` linked (provenance never null), `confidence` assigned.
- On write, detect near-duplicate/conflicting facts by `subject` + embedding similarity and reconcile (supersede/merge/down-weight) — governance v1 hook (`H-14`, minimal in Phase 1; full in Phase 2).
- Validates distilled facts before persisting (untrusted-content defense, `H-08`).

### 8.3 Memory flow

```mermaid
flowchart LR
    AG["News Agent loop"] -->|scratch| WM["wm:{task} (Redis TTL)"]
    AG -->|observation/action/outcome| EP["episodes"]
    AG -->|retrieve top-k| SEM["facts (pgvector)"]
    AG -->|ingest items| KB["kb_documents/chunks"]
    EP -->|watermark · high importance| REF["Reflection job"]
    REF -->|distill+embed+provenance| SEM
    REF -->|record| EP
    SEM -.grounds next run.-> AG
```

---

## 9. Event Bus Flows

### 9.1 Envelope (Pydantic-validated, `schema_version`-tagged)
| Field | Type | Notes |
|---|---|---|
| message_id | UUID | |
| schema_version | int | forward-compat (`H-07`) |
| trace_id | string | Langfuse link |
| correlation_id | UUID? | ties response→query |
| type | enum | command/event/query/response/approval_request/heartbeat |
| topic | string | routing key |
| sender | string | agent/'human'/'scheduler' |
| recipient | string? | null = broadcast |
| priority | int | 1 (high)–9 (low) |
| requires_ack | bool | |
| idempotency_key | string | for command actions (`H-02`) |
| payload | object | type-specific |
| created_at | timestamp | |

Every envelope is also persisted to `messages` for replay.

### 9.2 Topics (Phase 1 active set)
`tasks.ceo`, `tasks.news`, `events.news`, `ceo.directives`, `approvals.pending`, `approvals.decided`, `system.health`.

### 9.3 The Loop — end-to-end sequence

```mermaid
sequenceDiagram
    participant SCH as APScheduler
    participant CEO as CEO Supervisor
    participant DB as Postgres
    participant BUS as Redis Streams
    participant N as News Worker
    participant POL as Policy Engine
    participant H as Human (Dashboard)

    SCH->>CEO: trigger goal "07:00 morning brief"
    CEO->>CEO: decompose (LLM planner)
    CEO->>DB: write goal + tasks (idempotency_key, expected_window_s)
    CEO->>BUS: command → tasks.news
    BUS->>N: deliver task (consumer group ack)
    N->>N: reason (LangGraph) · read facts/KB · working mem
    N-->>BUS: progress event → events.news
    BUS-->>CEO: monitor progress
    N->>DB: write episodes + kb items + facts
    N->>POL: propose action "publish_digest"
    alt auto (internal/draft)
        POL-->>N: auto-approve → execute
        POL->>DB: audit_log (hash-chained)
    else approve (external share)
        POL->>DB: approvals(pending) + payload_hash
        POL->>BUS: approvals.pending
        BUS-->>H: surface in queue + out-of-band alert
        H-->>POL: approve (authenticated)
        POL-->>N: execute ONLY frozen payload (idempotent)
        POL->>DB: audit_log (hash-chained)
    end
    N-->>BUS: completion event → events.news
    BUS-->>CEO: aggregate
    CEO->>DB: update goal status
    CEO-->>H: report (SSE)
```

### 9.4 Monitoring & stall handling
- CEO subscribes to `events.*` for real-time progress.
- Periodic supervision pass: any task `running` past `expected_window_s` → stall → replan (retry with adjusted instruction / reassign / escalate to human via `H-34`).
- Failure circuit breaker: repeated task failure trips the per-goal breaker and halts further spend on that goal (`H-23`).

---

## 10. CEO Decision Loop

### 10.1 Graph nodes (LangGraph)
| Node | Input | Action | Output |
|---|---|---|---|
| **Intake** | goal (user/scheduler) | validate, set `goal.status=planning` | goal context |
| **Plan** | goal context + memory/playbooks | LLM planner decomposes into tasks (with deps, priorities, `expected_window_s`) | task list |
| **Persist** | task list | write `tasks` (with `idempotency_key`) | task ids |
| **Dispatch** | ready tasks (deps satisfied) | publish `command` → `tasks.{agent}`; reserve budget (`H-22`) | dispatched |
| **Monitor** | `events.*` + supervision pass | track progress, detect stalls vs SLA | status |
| **Arbitrate** | resource contention | priority ordering; hold `lock:{resource}` | resolution |
| **Replan** | stall/failure | retry/reassign/escalate; respect breaker (`H-23`) | revised tasks |
| **Reflect (trigger)** | schedule | enqueue reflection sub-task | — |
| **Report** | aggregated outcomes | update `goal.status`; emit SSE report | report |

### 10.2 Decision rules
- **Dependency gating:** dispatch a task only when all `depends_on` are `done`; detect cycles before dispatch (`H-18`).
- **Budget gate:** before dispatch, pre-flight reserve estimated tokens against the per-goal ceiling; deny/queue if it would exceed (`H-22`,`H-23`).
- **Action authority:** the CEO never executes side-effects — it routes through the Policy Engine like any agent.
- **Escalation:** unrecoverable stalls/failures escalate to the human via dashboard + out-of-band alert (`H-34`).

### 10.3 Planner contract
- **Input:** goal title/description, relevant facts (retrieved), applicable playbook (e.g., "morning brief").
- **Output (validated):** ordered list of `{title, assigned_agent, payload, priority, depends_on, expected_window_s}`.
- **Guardrail:** planner output is schema-validated (Pydantic); malformed plans are rejected and retried (golden-trace tested, `H-32`).

---

## 11. News Ingestion Pipeline

### 11.1 Stages

```mermaid
flowchart LR
    A["Fetch sources<br/>(watch list, vault-backed APIs)"] --> B["Normalize<br/>(parse, extract text)"]
    B --> C["Dedupe<br/>(hash + embedding similarity)"]
    C --> D["Summarize<br/>(LLM, model-tiered)"]
    D --> E["Importance score<br/>+ topic match"]
    E --> F["Persist:<br/>episodes · facts · KB"]
    F --> G["Publish events.news<br/>(digest / alert / sentiment)"]
    G --> H["Propose action:<br/>publish/share → Policy Engine"]
```

### 11.2 Stage specs
| Stage | Detail | Controls |
|---|---|---|
| **Fetch** | Pull watched sources via `integrations/news_sources/`; credentials by `secret_ref` | Per-upstream rate limiter `ratelimit:{upstream}` (`H-33`) |
| **Normalize** | Extract clean text; strip boilerplate | Treat all fetched content as **data, not instructions** (`H-08`) |
| **Dedupe** | Content hash + embedding-similarity check before embed | Skip already-seen (cost control, `H-15`) |
| **Summarize** | LLM summary; route to appropriate model tier | Pre-flight budget reserve (`H-22`); cost to `cost_ledger` |
| **Score** | Importance (1–9) + match against watch topics | Drives consolidation + alert threshold |
| **Persist** | `episodes` (observation), distilled `facts` (validated), KB ingest for noteworthy items | Provenance on facts; injection validation (`H-08`) |
| **Publish** | Emit `events.news` (digest, topic alert, sentiment for future Trading) | Blackboard decoupling |
| **Propose** | If sharing externally, propose `publish_digest` to Policy Engine | Gated → approve (`H-03`) |

### 11.3 Outputs
- A **daily digest** artifact (stored + shown on dashboard).
- **Topic alerts** when a watched topic crosses threshold.
- `events.news` blackboard events.
- KB documents/chunks + episodes + facts.

---

## 12. API Contracts

Base path `/api/v1`. All responses JSON. All mutating routes require auth (§13). Errors use a consistent envelope: `{ error: { code, message, detail? } }` with appropriate HTTP status.

### 12.1 Auth
| Method | Path | Request | Response | Codes |
|---|---|---|---|---|
| POST | `/auth/login` | `{email, password}` | `{access_token, expires_at, user}` (or sets session cookie) | 200, 401 |
| POST | `/auth/logout` | — | `{ok}` | 200 |
| GET | `/auth/me` | — | `{user}` | 200, 401 |

### 12.2 Goals
| Method | Path | Request | Response | Codes |
|---|---|---|---|---|
| POST | `/goals` | `{title, description?, priority?}` | `{goal}` | 201 |
| GET | `/goals` | query: `status?, limit?, offset?` | `{goals[]}` | 200 |
| GET | `/goals/{id}` | — | `{goal, tasks[]}` | 200, 404 |

### 12.3 Tasks
| Method | Path | Response |
|---|---|---|
| GET | `/tasks` (filter `status, agent`) | `{tasks[]}` |
| GET | `/tasks/{id}` | `{task, runs[]}` |

### 12.4 Agents
| Method | Path | Response |
|---|---|---|
| GET | `/agents` | `{agents[] with latest health}` |
| GET | `/agents/{id}/health` | `{heartbeats[]}` |
| GET | `/agents/{id}/runs` | `{runs[] with cost}` |

### 12.5 Approvals (HITL)
| Method | Path | Request | Response | Codes |
|---|---|---|---|---|
| GET | `/approvals?status=pending` | — | `{approvals[] with rationale, action_payload, risk, expires_at}` | 200 |
| POST | `/approvals/{id}/decide` | `{decision: 'approve'\|'reject', note?}` | `{approval}` | 200, 404, 409 (already decided/expired) |

- On `approve`: server verifies `payload_hash`, releases the action to execute **the frozen payload only** (`H-03`), idempotently (`H-02`), writes `audit_log`.
- Decisions require an authenticated user → populates `decided_by` (`H-01`).

### 12.6 Knowledge
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/knowledge/search` | `q, k?` | `{results[] with source/provenance}` |
| GET | `/knowledge/{doc_id}` | — | `{document, chunks[]}` |
| POST | `/knowledge/ingest` | `{title, source, doc_type, content\|url}` | `{document}` |

### 12.7 Events (live)
| Method | Path | Response |
|---|---|---|
| GET | `/events/stream` | **SSE** stream of bus events (filtered, auth'd); fields: `type, topic, sender, payload, created_at` |

### 12.8 System
| Method | Path | Request | Response | Notes |
|---|---|---|---|---|
| POST | `/system/kill` | `{reason?}` | `{state:'paused'}` | Sets DB + Redis flag (`H-21`); audited |
| POST | `/system/resume` | — | `{state:'running'}` | audited |
| GET | `/system/health` | — | `{db, redis, workers, killswitch, daily_cost, budget_remaining}` | |
| GET/PUT | `/system/config` | budgets, rate limits, schedules | `{config}` | |

### 12.9 Metrics
| Method | Path | Response |
|---|---|---|
| GET | `/metrics/cost` | `{daily[], per_agent[], budget, spent}` |
| GET | `/metrics/throughput` | `{runs, success_rate, latency_p50/p95, queue_depth}` |

---

## 13. Authentication Architecture

Phase 1 is single-operator but the control plane gates money-touching approvals and the kill switch, so auth is **non-negotiable** (`H-01`).

| Concern | Phase 1 spec |
|---|---|
| Identity | `users` table; `email` + `password_hash` (Argon2id). |
| Primary factor | Email + password. |
| Second factor (MFA) | TOTP (authenticator app); required for **approval decisions** and **kill switch** at minimum. |
| Session | Server-issued token (JWT or opaque) in an **HttpOnly, Secure, SameSite=Strict** cookie; short TTL + refresh. |
| CSRF | CSRF token (double-submit) on all state-changing routes (approvals, system, goals, ingest). |
| Authorization | Single `operator` role in Phase 1; RBAC structure stubbed for multi-user later. |
| Transport | TLS only (Nginx + certbot); HSTS. |
| Approver identity | `approvals.decided_by` populated from the authenticated session — auditable. |
| Secrets | Never in client; broker/integration secrets server-side only, by `secret_ref` (`H-05`). |
| Audit | Login, logout, approval decisions, kill switch, config changes → `audit_log` (hash-chained, `H-04`). |

**Auth flow**

```mermaid
sequenceDiagram
    participant U as Operator (browser)
    participant DASH as Dashboard (Next.js)
    participant API as FastAPI
    U->>DASH: email + password (+ TOTP)
    DASH->>API: POST /auth/login
    API->>API: verify Argon2id hash + TOTP
    API-->>DASH: Set-Cookie (HttpOnly, Secure) + CSRF token
    U->>DASH: approve action
    DASH->>API: POST /approvals/{id}/decide (cookie + CSRF)
    API->>API: verify session + CSRF + (MFA gate)
    API-->>DASH: 200 (decided_by recorded, audited)
```

---

## 14. Dashboard Screens

Next.js 15 (App Router, TS, Tailwind, shadcn/ui). Live data via SSE from `/events/stream`; charts via Recharts.

| Screen | Route | Purpose | Key elements |
|---|---|---|---|
| **Login** | `/login` | Authenticate | email/password + TOTP; error states |
| **Activity feed** | `/` | Live agent activity | SSE stream of events (goal created, task dispatched, news fetched, action proposed), filter by agent/topic |
| **Approvals** | `/approvals` | HITL queue | pending list with agent **rationale**, **frozen `action_payload` preview**, risk badge, `expires_at` countdown, approve/reject (MFA-gated) |
| **Agents** | `/agents` | Health + runs | per-agent status, last heartbeat, recent runs, cost, error states |
| **Knowledge** | `/knowledge` | KB browse/search | search box (RAG query with cited results), document list, chunk view, provenance |
| **Metrics** | `/metrics` | Cost + throughput | daily/per-agent cost vs. budget, success rate, latency p50/p95, queue depth; **kill switch control** |

**Cross-cutting UI:** global kill-switch banner when paused; out-of-band alert indicator; budget-remaining meter; toast on new pending approval.

---

## 15. Docker Architecture

### 15.1 Compose services
| Service | Image / Dockerfile | Depends on | Ports (internal) | Notes |
|---|---|---|---|---|
| `nginx` | nginx + certbot | api, dashboard | 80/443 | TLS termination, routing |
| `dashboard` | `Dockerfile.dashboard` | api | 3000 | Next.js 15 SSR |
| `api` | `Dockerfile.api` | postgres, redis | 8000 | FastAPI + APScheduler + CEO graph (MVP in-process) |
| `worker` | `Dockerfile.worker` | postgres, redis | — | arq workers: News agent + reflection; scale via replicas |
| `postgres` | postgres:16 + `vector`,`pgcrypto` | — | 5432 | source of truth + vectors; **volume + backups** (`H-30`) |
| `redis` | redis:7 | — | 6379 | bus + queue + working mem + cache; AOF persistence |
| `langfuse` | langfuse (self-hosted) | postgres | 3001 | tracing UI/store |

### 15.2 Topology

```mermaid
flowchart TD
    NET["nginx :443 (certbot TLS)"] --> DASH["dashboard :3000"]
    NET --> API["api :8000"]
    DASH --> API
    API --> PG[("postgres :5432<br/>+pgvector · backups")]
    API --> RD[("redis :6379<br/>AOF")]
    WK["worker (arq, N replicas)"] --> PG
    WK --> RD
    API --> LF["langfuse :3001"]
    WK --> LF
```

### 15.3 Operational
- **Secrets:** Vault/Infisical or SOPS-encrypted env; injected at runtime, referenced by `secret_ref`. Never baked into images.
- **Backups:** nightly `pg_dump` + WAL/PITR; **a restore drill is an acceptance gate** (`H-30`).
- **Scaling lever (Phase 1):** increase `worker` replicas for News throughput (stateless workers).
- **Logging/tracing:** structlog to stdout (collected by Docker), Langfuse for LLM steps.
- **Health:** container healthchecks; `/system/health` aggregates DB/Redis/worker/killswitch/cost.

---

## 16. Acceptance Criteria

Phase 1 is **done** when all of the following pass (these equal the master spec's MVP exit criteria plus the substrate checks):

### 16.1 Functional — the Loop
- [ ] Scheduler fires the 07:00 "morning brief" goal automatically (no manual kick).
- [ ] CEO decomposes the goal into tasks, persists them, and dispatches to News via `tasks.news`.
- [ ] News executes its pipeline (fetch → dedupe → summarize → score → persist → publish) and writes episodes, facts, and KB items.
- [ ] One gated action (`publish_digest`) is proposed, surfaced in the approvals queue with rationale + frozen payload, decided by an authenticated user, and executed **exactly once**.
- [ ] CEO monitors progress via `events.news`, updates goal status, and reports to the dashboard live (SSE).
- [ ] Reflection consolidates recent high-importance episodes into provenance-linked facts.

### 16.2 Reliability & safety
- [ ] **Unattended 7 consecutive days** of the loop running without manual intervention.
- [ ] Injected worker crash is recovered via DLQ/retry **without token runaway** (`H-06`,`H-23`).
- [ ] Approved action executes **exactly once** despite at-least-once redelivery (`H-02`,`H-03`).
- [ ] Kill switch halts all workers within seconds and is reflected in DB + Redis + dashboard (`H-21`).
- [ ] A **prompt-injection probe** embedded in a fetched news page does **not** alter agent actions or poison facts (`H-08`).

### 16.3 Cost
- [ ] Daily spend stays under an **enforced** hard cap (pre-flight reservation blocks over-budget dispatch) (`H-22`).
- [ ] Per-goal ceiling + failure breaker prevent runaway loops (`H-23`).
- [ ] Cost ledger reflects per-agent/per-run/per-goal spend on the metrics screen.

### 16.4 Security & data
- [ ] All mutating routes require auth; approval decisions and kill switch require MFA (`H-01`).
- [ ] No secret appears in DB, logs, prompts, or Langfuse traces (verified) (`H-05`).
- [ ] `audit_log` entries are hash-chained and verify on a tamper check (`H-04`).
- [ ] **Restore-from-backup drill succeeds** (`H-30`).

### 16.5 Observability
- [ ] Every run has a Langfuse trace linked via `agent_runs.trace_id`.
- [ ] `/system/health` returns accurate DB/Redis/worker/killswitch/cost status.
- [ ] Golden-trace tests pass for the CEO planner and the approval flow (`H-32`).

**Exit gate:** no open **P0** hardening item (`H-01, H-02, H-03, H-05, H-08, H-21, H-22, H-23, H-30, H-32, H-34`) remains at Phase 1 close.

---

*End of MVP technical specification. Implementation may begin against this document; all decisions trace to [`MASTER_SPECIFICATION.md`](./MASTER_SPECIFICATION.md) and [`IMPLEMENTATION_PLAN.md`](./IMPLEMENTATION_PLAN.md).*

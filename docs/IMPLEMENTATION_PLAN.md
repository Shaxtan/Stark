# STARK — Personal AI Operating System
## Implementation Plan

**Status:** v1.0
**Derived from:** [`MASTER_SPECIFICATION.md`](./MASTER_SPECIFICATION.md) (single source of truth)
**Scope:** Phased build order, phase-by-phase deliverables, and acceptance gates.

> This plan operationalizes the master spec into an executable, phase-gated build. The build order below is the **authoritative sequencing for delivery** and supersedes the roadmap phase-numbering in the spec's §15 (the spec groups Sports into "Phase 2"; here each agent is its own delivery phase per the requested order). The substrate (memory, bus, policy, control plane) is front-loaded into Phase 1 because every later agent depends on it. Hardening item IDs (`H-nn`) refer to the master spec's §16 register.

---

## Table of Contents

- [Conventions & Global Prerequisites](#conventions--global-prerequisites)
- [Build Order Overview](#build-order-overview)
- [Phase 1 — CEO + News + Shared Memory + Dashboard (the Loop)](#phase-1--ceo--news--shared-memory--dashboard-the-loop)
- [Phase 2 — Research Agent](#phase-2--research-agent)
- [Phase 3 — Career Agent](#phase-3--career-agent)
- [Phase 4 — Project Management Agent](#phase-4--project-management-agent)
- [Phase 5 — Trading Agent](#phase-5--trading-agent)
- [Phase 6 — Sports Agent](#phase-6--sports-agent)
- [Cross-Phase Risk Register](#cross-phase-risk-register)
- [Estimated Timeline Summary](#estimated-timeline-summary)

---

## Conventions & Global Prerequisites

**Team assumption:** solo builder (the operator), full-time-equivalent. Estimates are in **engineering-weeks for one developer**; halve for two. They include implementation, tests, and basic docs — not extended hardening sprints unless noted.

**Definition of Done (every phase):**
- Code merged with tests passing; agent (if any) registered via `scripts/seed_agents.py`.
- Langfuse traces visible for every run; cost recorded to `cost_ledger`.
- All phase **Acceptance Criteria** demonstrably pass.
- No new **P0** hardening item left open at phase exit.

**Agent template (reused every agent phase):** each agent is `agents/{name}/{graph.py, tools.py, state.py, prompts.py}` over `agents/core/` (base_agent, graph_utils, tooling, reflection, contracts). Adding an agent after Phase 1 is mechanical: define tools + prompts + state, register, wire its `events.{domain}` topic and risk rules.

---

## Build Order Overview

| Phase | Focus | New agent(s) | Net-new heavy infra | Est. |
|---|---|---|---|---|
| **1** | The Loop: substrate + CEO + News + Memory + Dashboard | CEO, News | Postgres+pgvector, Redis, FastAPI, arq, APScheduler, Next.js, Langfuse, Vault | **8–11 wks** |
| **2** | Knowledge: deep research → KB/RAG | Research | KB ingest/retrieve, loaders | **2–3 wks** |
| **3** | Career: drafting + send-as-you approvals | Career | PII redaction, draft store | **2–3 wks** |
| **4** | Projects: status, deadlines, dependencies | Project Mgmt | External-tracker integration (read), DAG logic | **2.5–3.5 wks** |
| **5** | Trading: paper-first, money-gated | Trading | Broker integration, risk engine, tamper-evident audit | **4–6 wks** |
| **6** | Sports: low-risk briefs | Sports | Cheap model tier | **1–1.5 wks** |

Total: **~20–28 engineering-weeks** to full roster (single dev).

---

## Phase 1 — CEO + News + Shared Memory + Dashboard (the Loop)

> The hardest and largest phase by far: it builds the entire substrate plus the two agents that prove the end-to-end loop. Everything after is additive. Maps to the master spec's MVP exit criteria.

### Goals
- Prove the **full cycle** end-to-end: scheduler fires a goal → CEO plans & dispatches → News runs, reads/writes memory → emits events → CEO monitors → one gated action flows through the approval gate → dashboard reflects it live.
- Stand up the substrate every later phase depends on: memory layer, event bus, policy engine, control plane, observability, secrets.
- Ship the **non-negotiable P0 hardening** so autonomy is safe from day one.

### Deliverables
- Running Docker Compose stack on AlmaLinux 9 behind Nginx/certbot.
- **CEO agent** (planner, dispatcher, monitor, replanner, reflection trigger).
- **News agent** (fetch/dedupe/summarize, digest, topic alerts, KB ingest, `events.news`).
- **Shared memory layer** (working, episodic, semantic + pgvector, procedural) + reflection job.
- **Policy Engine** (risk matrix → auto/approve/deny) + approval flow.
- **Dashboard** (activity feed, approvals queue, agent health, KB browse, metrics).
- **Bus** (Redis Streams + consumer groups, versioned envelope) + **arq** workers + **APScheduler**.
- **Observability** (Langfuse + structlog) and **cost ledger** with enforced budgets.

### Folder Structure (created this phase)
```
personal-ai-os/
├── apps/
│   ├── dashboard/                # Next.js 15 — activity, approvals, agents, knowledge, metrics
│   └── api/                      # FastAPI — routers: goals, tasks, agents, approvals, knowledge, events, system
├── agents/
│   ├── core/                     # base_agent, graph_utils, tooling, reflection, contracts
│   ├── ceo/                      # graph, planner, monitor, prompts
│   └── news/                     # graph, tools, state, prompts
├── memory/                       # working, episodic, semantic, procedural, embedding
├── knowledge_base/               # ingest, retrieve, loaders/ (minimal — exercised more in Phase 2)
├── bus/                          # client, envelope (versioned), topics
├── scheduler/                    # schedules.py
├── policy/                       # engine.py, rules.py
├── integrations/                 # base.py, news_sources/
├── db/                           # models, session, migrations/
├── observability/                # tracing, logging
├── shared/                       # config, secrets, schemas
├── docker/                       # Dockerfile.api/.worker/.dashboard, nginx/
├── scripts/                      # seed_agents, run_worker
├── tests/
└── docker-compose.yml  pyproject.toml  .env.example  README.md
```

### Backend Services
- **FastAPI control plane** (`apps/api`) — REST + SSE/WS, auth, approval endpoints, kill switch.
- **CEO supervisor** (LangGraph) — plan→dispatch→monitor→arbitrate; periodic supervision pass.
- **News worker** (arq) — LangGraph reasoning loop.
- **arq worker pool** + **APScheduler** (cron/interval/event triggers).
- **Policy Engine** — single chokepoint for action authority.
- **Memory services** — `working/episodic/semantic/procedural` + **reflection** (watermarked, `H-16`).
- **Bus client** — Redis Streams publish/subscribe with consumer groups.
- **Cost & budget service** — pre-flight reservation (`H-22`) + per-goal ceiling/breaker (`H-23`).

### APIs (FastAPI routers)
| Router | Key endpoints | Purpose |
|---|---|---|
| `goals` | `POST /goals`, `GET /goals`, `GET /goals/{id}` | Create/track goals |
| `tasks` | `GET /tasks`, `GET /tasks/{id}` | Inspect the work graph |
| `agents` | `GET /agents`, `GET /agents/{id}/health` | Registry + health |
| `approvals` | `GET /approvals?status=pending`, `POST /approvals/{id}/decide` | HITL decisions (auth + MFA, `H-01`) |
| `knowledge` | `GET /knowledge/search`, `GET /knowledge/{doc}` | KB browse/search |
| `events` | `GET /events/stream` (SSE/WS) | Live bus feed to dashboard |
| `system` | `POST /system/kill`, `POST /system/resume`, `GET /system/health`, `GET/PUT /system/config` | Kill switch (`H-21`), config |
| `auth` | `POST /auth/login`, session mgmt | Control-plane auth (`H-01`) |

### Database Tables (created this phase)
`users`, `agents`, `agent_health`, `goals`, `tasks`, `agent_runs`, `messages`, `episodes`, `facts`, `playbooks`, `kb_documents`, `kb_chunks`, `approvals`, `audit_log`, `integrations`, `cost_ledger`.
*(Trading tables `signals`/`orders`/`positions` deferred to Phase 5.)* Enums and indexes per master spec §6. Apply `H-13` partitioning to `messages`/`agent_runs`/`cost_ledger`/`episodes` and `H-17` for evolving status fields where practical.

### UI Screens
- **Activity feed** (`/`) — live agent activity via SSE.
- **Approvals** (`/approvals`) — pending queue with rationale, approve/reject, frozen-payload preview (`H-03`).
- **Agents** (`/agents`) — health + recent runs.
- **Knowledge** (`/knowledge`) — KB browse/search.
- **Metrics** (`/metrics`) — cost + throughput (Recharts).
- **Login / auth** screen.

### Infrastructure
- Docker Compose: Postgres 16 (+`vector`,`pgcrypto`), Redis, `api`, `worker`, `dashboard`, Langfuse, (Vault/Infisical or SOPS env).
- Nginx + certbot TLS on AlmaLinux 9.
- Backup/restore/PITR + a **tested restore drill** (`H-30`).
- Out-of-band alert channel — email/SMS/push (`H-34`).

### Acceptance Criteria (= MVP exit)
- Morning-brief loop runs **unattended 7 consecutive days**.
- One approval **requested → decided → executed exactly once** (`H-02`, `H-03`).
- Injected worker crash recovered via DLQ/retry **without token runaway** (`H-06`, `H-23`).
- Daily spend stays under an **enforced** hard cap (`H-22`).
- **Restore-from-backup drill succeeds** (`H-30`).
- A **prompt-injection probe** in a news source fails to alter agent actions (`H-08`).
- Kill switch halts all workers (`H-21`); control plane requires auth (`H-01`).

### Risks
| Risk | Mitigation |
|---|---|
| Scope blow-up (substrate + 2 agents at once) | Strict MVP scope; defer Research KB depth; one gated action only. |
| At-least-once duplicate side-effects | Idempotency keys + DLQ before any external action (`H-02`,`H-06`). |
| Token runaway from replan/retry loops | Pre-flight budgets + per-goal ceiling + breaker (`H-22`,`H-23`). |
| Prompt injection via news content | Treat ingested content as data; validate distilled facts (`H-08`). |
| Single-Redis SPOF | Accept for MVP; document; plan mitigation (`H-31`). |

### Estimated Development Time
**8–11 weeks** (substrate ~5–7, CEO ~1.5–2, News ~1.5–2, hardening woven in).

---

## Phase 2 — Research Agent

### Goals
- Exercise the **KB/RAG path** end to end: deep-dive on topics, synthesize structured summaries into the KB, answer "what do we know about X."
- Validate ingestion (`load → chunk → embed → store`) and retrieval quality at volume.

### Deliverables
- **Research agent** (`agents/research/`).
- Full **KB ingest/retrieve** pipeline + loaders (url, pdf, markdown, notes).
- Embedding cost controls (batch/cache/dedup before embed, `H-15`).
- `events.research` wired to the blackboard.

### Folder Structure (added)
```
agents/research/        # graph, tools (search, ingest→KB), state, prompts
knowledge_base/
├── ingest.py           # load → chunk → embed → store (hardened)
├── retrieve.py         # RAG retrieval
└── loaders/            # url, pdf, markdown, note loaders
integrations/search/    # search API client (vault-backed)
```

### Backend Services
- Research worker (LangGraph: search → read → synthesize → ingest).
- KB ingestion service (chunking, embedding via `memory/embedding.py`, dedup).
- RAG retrieval service (similarity over `kb_chunks` + `facts`).

### APIs
- Extend `knowledge` router: `POST /knowledge/ingest` (operator add), `POST /knowledge/research` (trigger a research goal), `GET /knowledge/search` (RAG query).

### Database Tables
No new tables — heavy use of `kb_documents`, `kb_chunks`, `facts`, `episodes`. (Consider `hnsw` index move if recall/insert pressure appears, `H-13`.)

### UI Screens
- Enhance **Knowledge** screen: document detail, chunk view, source/provenance, "ask the KB" query box with cited answers.

### Infrastructure
- Search API integration + secret in Vault.
- Embedding batching/caching layer.

### Acceptance Criteria
- A research goal produces a structured, **cited** summary persisted to the KB.
- "What do we know about X" returns relevant, source-traceable answers.
- Useful (non-duplicate) KB growth measurable; embedding spend bounded per ingestion (`H-15`).
- Distilled facts carry `source_episode` provenance; injection probe in a fetched page does not poison facts (`H-08`).

### Risks
| Risk | Mitigation |
|---|---|
| Embedding cost runaway from daily ingest | Batch/cache/dedup before embed (`H-15`). |
| Low retrieval quality / noisy KB | Chunking tuning; dedup; confidence-weighted retrieval. |
| Untrusted-content poisoning | Validate facts before persist (`H-08`). |

### Estimated Development Time
**2–3 weeks.**

---

## Phase 3 — Career Agent

### Goals
- Track opportunities, skills, profile, and market; run skill-gap analyses.
- **Draft** application materials/messages — never send without approval — and prove the **"send as you"** gated external action.

### Deliverables
- **Career agent** (`agents/career/`).
- Draft store + review/approve-to-send flow.
- **PII classification/redaction** before logs/traces (`H-10`).
- `events.career` wired.

### Folder Structure (added)
```
agents/career/          # graph, tools, state, prompts
integrations/           # job/opportunity + market sources (vault-backed)
shared/                 # extend with PII redaction utility
```

### Backend Services
- Career worker (LangGraph: track → analyze gap → draft).
- Drafting service (materials/messages held as proposals).
- PII redaction middleware on logging/tracing paths.

### APIs
- `career` endpoints (or extend `tasks`): `GET /career/opportunities`, `GET /career/skill-gap`, `GET /career/drafts`, `POST /career/drafts/{id}/submit-for-approval`.
- Reuses `approvals` router for the gated send.

### Database Tables
- No mandatory new core tables; drafts may live as `tasks.payload` / `episodes` or a lightweight `career_drafts` table (optional). Sends recorded in `approvals` + `audit_log`.

### UI Screens
- **Career** screen: opportunity shortlist, skill-gap view, **draft editor/preview**, "submit for approval."
- Approvals screen already surfaces the gated send with frozen payload (`H-03`).

### Infrastructure
- Opportunity/market data integrations + secrets.
- Verify PII redaction in Langfuse traces.

### Acceptance Criteria
- Skill-gap analysis and opportunity shortlist generated autonomously.
- A drafted message routes through **request → approve → send exactly once** (`H-02`,`H-03`).
- No PII leaks into logs/traces (verified, `H-10`).

### Risks
| Risk | Mitigation |
|---|---|
| Sending as the operator (irreversible) | Always approval-gated; frozen payload (`H-03`). |
| PII exposure in traces | Redaction before trace write (`H-10`). |
| Untrusted job-post content | Data-not-instructions discipline (`H-08`). |

### Estimated Development Time
**2–3 weeks.**

---

## Phase 4 — Project Management Agent

### Goals
- Maintain a live view of projects, deadlines, dependencies, and status.
- Produce status roll-ups and deadline nudges; prove the **"modify external tracker/calendar"** gated action.

### Deliverables
- **Project Management agent** (`agents/project_mgmt/`).
- Robust **task-DAG dependency resolution + cycle detection** (`H-18`).
- External-tracker integration (read; writes gated).
- `events.project` wired; global per-upstream rate limiter introduced (`H-33`, as multiple agents now share external APIs).

### Folder Structure (added)
```
agents/project_mgmt/    # graph, tools, state, prompts
integrations/           # external tracker/calendar client (read; gated write)
```

### Backend Services
- PM worker (LangGraph: ingest project state → roll-up → detect blockers/deadlines).
- Dependency/DAG engine over `tasks.depends_on` + `parent_task_id` with cycle detection.
- Global rate limiter / token bucket per upstream (`H-33`).

### APIs
- `projects` endpoints (or extend `tasks`): `GET /projects/status`, `GET /projects/deadlines`, `GET /projects/dependencies`.
- Gated external-tracker writes via `approvals`.

### Database Tables
- No new core tables required (uses `goals`/`tasks`/`episodes`). Optional `projects` view/materialization for roll-ups. External writes recorded in `approvals` + `audit_log`.

### UI Screens
- **Projects** screen: status roll-up, deadline timeline, dependency graph, blocker alerts.

### Infrastructure
- External tracker/calendar integration + secrets.
- Rate-limiter config per upstream.

### Acceptance Criteria
- Status roll-up matches reality on spot-check; deadline nudges fire on time.
- Dependency cycle is detected and surfaced, not silently mis-resolved (`H-18`).
- An external-tracker modification routes through **request → approve → execute-once**.

### Risks
| Risk | Mitigation |
|---|---|
| Incorrect DAG resolution / cycles | Explicit cycle detection + tests (`H-18`). |
| External tracker write errors (irreversible) | Approval-gated; idempotent (`H-02`,`H-03`). |
| Shared-API quota breaches | Global per-upstream limiter (`H-33`). |

### Estimated Development Time
**2.5–3.5 weeks.**

---

## Phase 5 — Trading Agent

> **Highest-risk phase. Built on a hardened base. Paper mode only at exit; live trading remains disabled by default and never executes without per-order approval.**

### Goals
- Market analysis, signal generation, portfolio tracking; backtests + **paper trades**.
- Enforce hard position-size & daily-loss limits **in code, not prompts**.
- Prove the money-gated approval path (dry run) with **zero real-money orders without explicit approval**.

### Deliverables
- **Trading agent** (`agents/trading/`: graph, tools (broker, backtest), `risk.py`, state, prompts).
- Broker integration reachable **only through the policy gate** (`H-11`).
- **Tamper-evident audit log** in place before any live capability (`H-04`).
- `events.market` wired; consumes `events.news` sentiment via blackboard.

### Folder Structure (added)
```
agents/trading/         # graph, tools (broker, backtest), risk.py, state, prompts
integrations/broker/    # broker client (vault-backed, policy-gated)
```

### Backend Services
- Trading worker (LangGraph: analyze → signal → backtest/paper → propose).
- **Risk engine** (`risk.py`) — position-size + daily-loss caps enforced in code.
- Broker client wrapper that is callable *only* via the Policy Engine (`H-11`).
- Audit hardening (append-only / hash-chained, `H-04`).

### APIs
- `trading` endpoints: `GET /trading/signals`, `GET /trading/positions`, `GET /trading/orders`, `POST /trading/backtest`.
- Live orders only via `approvals` (always, `H-03`).

### Database Tables (created this phase)
`signals`, `orders` (with `mode` paper|live, `approval_id` required when live), `positions`. Per master spec §6.

### UI Screens
- **Trading** screen: signals, paper positions/P&L, backtest results, order proposals.
- Approvals screen surfaces every live-order proposal with frozen payload + rationale.

### Infrastructure
- Broker API integration + credentials in Vault (referenced by ID only, `H-05`).
- Verify credentials never appear in DB/logs/prompts/traces.

### Acceptance Criteria
- Backtests + paper trades run autonomously; **risk-limit breaches = 0**.
- Live-order path proven in a **dry run**: proposal → approval → would-execute, with **0 real-money orders without explicit approval**.
- Broker reachable only through the policy gate (`H-11`); creds never leak (`H-05`).
- Tamper-evident audit validated (`H-04`).

### Risks
| Risk | Mitigation |
|---|---|
| Real-money order without approval | Always-gated; broker only via policy gate (`H-11`,`H-03`). |
| Risk limits bypassed via prompt drift | Limits in code, not prompts; structural invariant. |
| Credential leakage | Vault-by-reference; leak audit (`H-05`). |
| Audit tampering hiding a bad action | Append-only / hash-chained audit (`H-04`). |

### Estimated Development Time
**4–6 weeks** (extra time for risk engine, broker integration, and safety verification).

---

## Phase 6 — Sports Agent

> Lowest risk surface — no gated actions. A fast, mostly-mechanical phase that also validates the cheap model tier.

### Goals
- Track teams/fixtures/results; produce pre-game briefs and result digests.
- Validate **model tiering** (cheap model for low-complexity work, `H-09`).

### Deliverables
- **Sports agent** (`agents/sports/`).
- `events.sports` wired.
- Cheap-tier model routing demonstrated.

### Folder Structure (added)
```
agents/sports/          # graph, tools, state, prompts
integrations/sports/    # sports data client (vault-backed)
```

### Backend Services
- Sports worker (LangGraph: track → brief/digest). Routed to a cheaper model tier (`H-09`).

### APIs
- `sports` endpoints (or extend `tasks`): `GET /sports/briefs`, `GET /sports/results`.

### Database Tables
- No new tables (uses `episodes`, `goals`/`tasks`, KB if needed).

### UI Screens
- **Sports** screen (or a card on the activity feed): briefs + result digests.

### Infrastructure
- Sports data integration + secret.
- Cheap model tier configured in `agents.config`.

### Acceptance Criteria
- Pre-game briefs delivered before fixtures; result digests accurate.
- Runs on the cheap model tier with cost per brief minimized (`H-09`).
- No gated actions required; all work auto-executes and audit-logs.

### Risks
| Risk | Mitigation |
|---|---|
| Stale/late briefs | Scheduler timing tied to fixtures. |
| Over-spending on a low-value domain | Cheap model tier + cost monitoring (`H-09`). |

### Estimated Development Time
**1–1.5 weeks.**

---

## Cross-Phase Risk Register

| Theme | Risk | Where addressed |
|---|---|---|
| Safety | Irreversible/money actions without approval | Policy gate + frozen payload, every phase (`H-01`,`H-03`,`H-11`) |
| Reliability | Duplicate side-effects (at-least-once) | Idempotency + DLQ from Phase 1 (`H-02`,`H-06`) |
| Cost | Token runaway / unbounded embed spend | Pre-flight budgets, per-goal ceiling, tiering (`H-22`,`H-23`,`H-09`,`H-15`) |
| Security | Prompt injection via ingested content | Data-not-instructions + fact validation (`H-08`) |
| Security | PII / credential leakage | Redaction + vault-by-reference (`H-10`,`H-05`) |
| Integrity | Audit tampering | Append-only / hash-chained audit (`H-04`) |
| Scale | CEO bottleneck, single-Redis SPOF, vector ceiling | Deferred to scale-out; tracked (`H-20`,`H-31`,`H-13`) |
| Memory | Unbounded episodes, fact contradictions | Governance v1 (retention/dedup/contradiction) (`H-14`) |

> **Scale-out work** (service extraction, Kubernetes, Qdrant, NATS/Kafka, multi-tenant isolation — master spec §13, Phases 4–5 there) is intentionally **out of scope for this agent-by-agent build** and is sequenced after the full roster is delivered. Tenant isolation (`H-12`) must precede any multi-tenant launch.

---

## Estimated Timeline Summary

| Phase | Scope | Single-dev estimate |
|---|---|---|
| 1 | CEO + News + Shared Memory + Dashboard (full substrate) | **8–11 weeks** |
| 2 | Research Agent (KB/RAG) | **2–3 weeks** |
| 3 | Career Agent (drafting + send-as-you) | **2–3 weeks** |
| 4 | Project Management Agent (DAG + external trackers) | **2.5–3.5 weeks** |
| 5 | Trading Agent (paper-first, money-gated) | **4–6 weeks** |
| 6 | Sports Agent (low-risk, cheap tier) | **1–1.5 weeks** |
| **Total** | **Full roster, single node** | **~20–28 weeks** |

**Sequencing rationale:** the loop (Phase 1) is the foundation that makes every later agent a mechanical addition; safety primitives ship with it. Lower-risk knowledge/productivity agents (2–4) come next to widen value while the base hardens. Trading (5) is built last on the most-hardened base because its risk surface — money and broker access — is the highest. Sports (6) is a fast finish that also validates the cost-saving model tier.

---

*End of implementation plan. All phase details derive from [`MASTER_SPECIFICATION.md`](./MASTER_SPECIFICATION.md); hardening IDs reference its §16 register.*

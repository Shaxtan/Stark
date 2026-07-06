# Technology Stack — Personal AI Operating System (STARK)

**Status:** v1.0
**Related:** [`personal-ai-os-architecture.md`](./personal-ai-os-architecture.md) · [`memory.md`](./memory.md) · [`architecture-review.md`](./architecture-review.md)

> These choices are deliberate defaults made against the operator's existing skill set and infrastructure, so building can start immediately rather than stalling on tooling evaluation. Each is overridable; the rationale is stated so the trade-off is visible. Documented upgrade paths keep early infra cheap without painting into a corner.

---

## 1. Frontend

| Concern | Choice | Why |
|---|---|---|
| Framework | **Next.js 15 (App Router)** | Operator's home turf; SSR + route handlers proxy cleanly to the control plane. |
| Language | **TypeScript** | Type safety across the dashboard. |
| Styling | **Tailwind CSS** | Fast, consistent UI. |
| Components | **shadcn/ui** | Accessible component primitives. |
| Live updates | **SSE / WebSocket** | Live agent-activity feed, approvals, and metrics. |
| Charts | **Recharts** | Cost and throughput metrics. |

**Surfaces (`apps/dashboard`):** activity feed, **approvals queue (HITL)**, agent health + runs, KB browse/search, and cost/throughput metrics. Route handlers under `app/api/` proxy to FastAPI and relay the SSE stream.

**Scale note (review §2.7):** SSE/WS fan-out from a single API process is fine for one operator; a multi-replica API will need sticky sessions or a pub-sub backplane.
**Security note (review §1.1, §3.1):** the dashboard can approve live trades and fire the kill switch — it is the highest-value attack surface and **must sit behind real auth (MFA), session management, and CSRF protection** on all state-changing routes.

---

## 2. Backend

| Concern | Choice | Why |
|---|---|---|
| Language | **Python 3.12** | Matches the agent/LLM ecosystem and the operator's prior shipping. |
| Agent runtime & orchestration | **LangGraph** | Stateful graphs model both per-agent reasoning and the CEO supervisor cleanly (already shipped in Voyara). |
| Typed contracts | **Pydantic v2** | Enforces message/state schemas across agents; same models power API validation. |
| Control-plane API | **FastAPI (async)** | Serves the dashboard, approval endpoints, webhooks, and agent control plane; async fits LLM-bound I/O. |
| Task queue & workers | **arq** (Redis-backed) | Async-native, lightweight, pairs naturally with async LangGraph. (Celery is the alternative if a larger ecosystem is wanted.) |
| Scheduler | **APScheduler** (in the orchestrator) | Cron + interval + event triggers so agents run without manual kicks. |
| Policy / Risk Engine | Custom (`policy/engine.py`, `rules.py`) | Single chokepoint that classifies every action `auto \| approve \| deny`. |

**Control plane (`apps/api`):** routers for goals, tasks, agents, approvals, knowledge, events (SSE/WS), and system (kill switch, health, config).
**Agents (`agents/`):** shared core (`base_agent`, `graph_utils`, `tooling`, `reflection`, `contracts`) + per-agent `graph.py / tools.py / state.py / prompts.py`.

**Notes from review:**
- **Workers are stateless for compute but not for cost** — horizontal scaling scales token spend linearly; couple autoscaling to the cost ledger (§2.3).
- **APScheduler-in-process** ties scheduler availability to the orchestrator; extracting it later is a refactor (§5.7).
- **At-least-once delivery** (arq + Streams) requires idempotency keys and a DLQ/max-retry path — both currently missing (§1.2, §1.6).
- An **LLM provider abstraction / model router** is recommended but not yet specified (§1.4) — see §6.

---

## 3. Database

| Concern | Choice | Why |
|---|---|---|
| Engine | **PostgreSQL 16** | Single source of truth for goals, tasks, runs, memory, approvals, audit, trading state, and cost ledger. |
| Extensions | **`vector`**, **`pgcrypto`** | Vector search + UUID/crypto helpers. |
| ORM / migrations | **SQLAlchemy** + **Alembic** | Models in `db/models.py`; versioned migrations. |
| Conventions | UUID PKs, `timestamptz`, native enums, JSONB payloads | Consistent, future-proof schema. |

**Core tables:** `users`, `agents`/`agent_health`, `goals`/`tasks`/`agent_runs`, `messages` (persisted bus envelopes), `episodes`/`facts`/`playbooks`, `kb_documents`/`kb_chunks`, `approvals`/`audit_log`, `integrations`, `signals`/`orders`/`positions`, `cost_ledger`.

**Notes from review:**
- Postgres carries four very different workloads (bus-log, memory, work-graph, vectors) — **time-partition append-heavy tables** (`messages`, `agent_runs`, `cost_ledger`, `episodes`) early (§2.4).
- **Native enums** are painful to alter — consider lookup tables / `CHECK` constraints for evolving status fields (§5.4).
- **`audit_log` is not tamper-evident** — for a money-touching system, make it append-only/hash-chained or ship to write-once storage (§3.3).
- **Backup/restore/PITR + a tested restore drill** are required and not yet specified (§1.5).
- **Multi-tenant isolation:** `user_id` exists but most tables aren't tenant-scoped — design row-level isolation now, not under a deadline (§3.7).

---

## 4. Vector Database

| Concern | Current (MVP / Phase 1) | Scale path (Phase 3+) |
|---|---|---|
| Engine | **pgvector** (co-located in Postgres) | **Qdrant** (dedicated) |
| Index | `ivfflat` (`vector_cosine_ops`, `lists = 100`) | **`hnsw`** first, then Qdrant |
| Embedding dim | `vector(1536)` placeholder — **set to the chosen model** | versioned per model |
| Backs | `facts` (semantic memory) + `kb_chunks` (KB/RAG) | same, abstracted behind `memory/semantic.py` |

**Why co-located now:** one Redis + one Postgres covers the whole stack at single-operator scale — minimal infra. The memory layer is abstracted, so swapping to Qdrant is a config change, not a rewrite.
**Cautions (review):** `ivfflat`/`lists=100` is a near-term ceiling — move to `hnsw` before assuming Qdrant is the trigger (§2.1); **batch/cache/dedup before embedding** to bound spend (§4.5); keep embedding model + dim **versioned** (re-embedding is a planned op). See [`memory.md`](./memory.md) §5.

---

## 5. Messaging Layer

| Concern | Current | Scale path |
|---|---|---|
| Event bus / blackboard | **Redis Streams** (consumer groups) | **NATS or Kafka** (durability, partitioning) |
| Task execution | **arq queue** (Redis-backed) | independent worker deployments on K8s |
| Working memory | **Redis** (TTL scratchpad) | (unchanged / managed) |

**Envelope (`bus/envelope.py`):** one uniform message envelope — `message_id`, `trace_id`, `correlation_id`, `type` (`command·event·query·response·approval_request·heartbeat`), `topic`, `sender`, `recipient`, `priority`, `requires_ack`, `payload`, `created_at`. Uniformity is what lets new agents be added without touching transport.
**Topics:** `tasks.{agent}` (directed commands), `events.{domain}` (blackboard broadcasts), `ceo.directives`, `approvals.pending` / `approvals.decided`, `system.health` (heartbeats + kill switch).
**Patterns:** directed command · broadcast event (blackboard) · query/response (via `correlation_id`) · approval request.

**Notes from review:**
- One Redis instance covers cache + queue + bus + working memory — convenient but a **single point of failure** at Phase 1; call it out (§2.5).
- **Envelope needs versioning** for forward-compatible schema evolution (§1.7).
- **At-least-once** semantics demand idempotency + DLQ (§1.2, §1.6).

---

## 6. LLM Layer

| Concern | Choice / Status | Notes |
|---|---|---|
| Reasoning framework | **LangGraph** stateful graphs | Per-agent loops + CEO supervisor. |
| Models | Configurable per agent (`agents.config` JSONB) | Default to the latest, most capable models for hard reasoning. |
| Embeddings | Configurable model + dimension (`memory/embedding.py`) | Dim must match the vector column. |
| Cost control | **`cost_ledger`** + per-agent / per-day budgets | Every call records tokens + cost. |
| Tracing | **Langfuse** (LLM-native, replayable) | Every step of every run. |

**Recommended additions (review):**
- **Provider abstraction / model router** with fallback for outages, rate limits, and price changes (§1.4).
- **Model tiering** — route cheap tasks (dedup, classification, summarization) to small models, hard reasoning to large ones; the single biggest cost lever and currently absent (§4.4).
- **Pre-flight budget reservation + hard per-goal ceiling + failure circuit breaker** — the ledger is currently *reactive*; make budgets an enforced control, not a notification (§4.1, §4.3).
- **Prompt/playbook versioning + an evaluation/regression harness** — prompts are the business logic; regressions are otherwise invisible (§1.8).
- **Prompt-injection posture** — treat all ingested external content as *data, not instructions*; validate distilled facts before persisting (§3.2).

---

## 7. Infrastructure

| Concern | Current (Phase 1) | Scale path |
|---|---|---|
| Packaging | **Docker Compose** | Per-agent images → **Kubernetes** deployments |
| Reverse proxy / TLS | **Nginx** + **certbot** | Ingress controller on K8s |
| Host OS | **AlmaLinux 9** (single node) | Multi-node cluster |
| Images | `Dockerfile.api`, `Dockerfile.worker`, `Dockerfile.dashboard` | independently scalable |
| Repo | **Monorepo** (Python stack + Next.js dashboard) | unchanged |
| Secrets | **Vault / Infisical** (env + SOPS to start) | Credentials referenced by ID — never in DB, logs, or prompts |
| Build deps | **pyproject.toml** (Python), **package.json** (dashboard) | — |

**Scaling phases (from the architecture):**
1. **Single node (now):** one Postgres, one Redis, the API, dashboard, and a pool of arq workers in Compose behind Nginx/certbot — comfortable for a single operator.
2. **Service extraction:** split workers from API to scale independently; move Postgres/Redis to managed/dedicated with backups; add read replicas if dashboard reads grow.
3. **Horizontal + Kubernetes:** containerize each agent type as an independently scalable deployment; autoscale workers on queue depth (**coupled to the cost ledger**, review §2.3); migrate vectors to Qdrant and the bus to NATS/Kafka.

**Security guardrail:** broker and external credentials live only in the vault and are referenced by `secret_ref` in `integrations` — never written to the DB, logs, or any prompt. The live-trade approval gate is load-bearing for money-safety, so its integrity (auth, frozen approval payloads) must be hardened (review §3.1, §3.4, §3.5).

---

## 8. Monitoring

| Concern | Choice | Scope |
|---|---|---|
| LLM tracing | **Langfuse** (self-hosted) | Every step of every agent run; replayable. |
| Structured logging | **structlog** (`observability/logging.py`) | App + agent logs. |
| Replayable event log | `messages` table + bus | Reconstruct *why* an agent acted. |
| Health | `agent_health` heartbeats + `system.health` topic | Liveness, kill-switch signal. |
| Cost | `cost_ledger` + per-agent/per-day budgets | Spend visibility and capping. |
| Ops metrics (at scale) | **Prometheus + Grafana** | Queue depth, run latency, error rates, daily cost. |

**Cross-cutting guardrails (built in from day one):**
- **Kill switch** — global pause halts all workers instantly. Harden with **defense-in-depth** (DB flag + Redis flag + worker-level hard stop), since a bare Redis flag is fragile (review §3.8).
- **Action budgets & rate limits** — per-agent rate limits and per-run action caps; add a **global token-bucket per upstream API** to prevent collective quota breaches (review §1.11).
- **Out-of-band alerting** — dashboard-only notification assumes someone is watching; add email/SMS/push for expired approvals, kill-switch trips, and stalls (review §1.9).
- **Sensitive-data handling** — Langfuse captures prompt/response content; apply **redaction/classification** so traces don't become a PII/financial leak vector (review §3.6).
- **Trace retention** — full tracing is high-volume; define a retention policy (review §4.6).

---

## 9. Stack-at-a-Glance

| Layer | Now (MVP / Phase 1) | At scale (Phase 3+) |
|---|---|---|
| Frontend | Next.js 15 + TS + Tailwind + shadcn/ui | (same) + pub-sub backplane for SSE/WS |
| Backend | Python 3.12 · LangGraph · FastAPI · arq · APScheduler | extracted services; standalone scheduler |
| Database | PostgreSQL 16 (+ partitioning) | managed PG + read replicas |
| Vector DB | pgvector (`ivfflat` → `hnsw`) | Qdrant |
| Messaging | Redis Streams + arq | NATS / Kafka |
| LLM | LangGraph + per-agent models + Langfuse | + model router / tiering / pre-flight budgets |
| Infra | Docker Compose · Nginx · certbot · AlmaLinux 9 | Kubernetes |
| Secrets | Vault / Infisical (SOPS) | (same) |
| Monitoring | Langfuse · structlog · cost_ledger · health | + Prometheus + Grafana |

*The stack is chosen to ship today on a single node and to scale by swapping abstracted layers — not by rewriting. The open items above (auth, idempotency, enforced budgets, DR, tamper-evident audit) are the work that turns a sound design into a safe production system; they are tracked in [`architecture-review.md`](./architecture-review.md) and sequenced in [`roadmap.md`](./roadmap.md).*

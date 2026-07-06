# STARK — Personal AI OS: Architecture Review

**Reviewer:** Principal AI Architect
**Subject:** Personal AI Operating System (Draft v1.0)
**Date:** 2026-06-25
**Source reviewed:** `docs/personal-ai-os-architecture.md` (the other six docs are empty stubs at time of review)

**Verdict:** Architecturally sound and unusually well-reasoned for a solo build. The decoupling, memory model, and safety-gating are the right shape. The risks are concentrated not in the design but in the *operational reality* of running autonomous LLM agents continuously — concurrency correctness, cost runaway, and the gap between "documented" and "enforced." Recommend a deliberately narrow MVP before widening the roster.

---

## 0. Summary of Strengths (context for the critique)

Before the gaps, what's right, because it shapes what's worth fixing:

- **Separation of planning authority from action authority** (CEO plans; Policy Engine gates) is the single best decision in the document. It resolves the autonomy-vs-control tension cleanly.
- **Event bus + blackboard decoupling** means agents are genuinely additive. This is the correct call and is rare to see stated so explicitly.
- **Layered memory with a reflection/consolidation job** is a real cognitive architecture, not a vector-store-with-extra-steps.
- **Cost ledger and kill switch designed in from day one**, not bolted on. Most teams learn this lesson only after a $4,000 overnight bill.
- **Documented upgrade paths** (pgvector→Qdrant, Redis Streams→NATS/Kafka, Compose→K8s) keep early infra cheap without painting into a corner.

The remainder of this report assumes this foundation and pressure-tests it.

---

## 1. Missing Components

These are gaps where the spec is silent and the silence will cause real problems.

| # | Missing component | Why it matters | Severity |
|---|---|---|---|
| 1.1 | **Authentication & authorization on the control plane** | `deps.py` mentions "auth" once; there is no auth model, session strategy, or RBAC. A dashboard that can approve live trades and fire the kill switch is the highest-value attack surface in the system and is currently undefined. | **Critical** |
| 1.2 | **Idempotency & exactly-once semantics** | Redis Streams + arq give *at-least-once* delivery. Nothing in the schema or envelope prevents a redelivered "place_order" or "send_email" from executing twice. There is no idempotency key on tasks, actions, or approvals. | **Critical** |
| 1.3 | **Approval ↔ action binding integrity** | An approval is granted for an `action_payload`, but nothing guarantees the agent executes *that exact payload*. Between approval and execution, the agent could (via a bug or prompt drift) act on different parameters. The approved payload must be the *only* thing that can execute — a signed/frozen action token, not a re-derivation. | **Critical** |
| 1.4 | **LLM provider abstraction** | Models are referenced but there is no model-router/provider layer. Vendor outages, rate limits, and price changes need a fallback path. This also matters for cost (§4). | High |
| 1.5 | **Backup, restore & disaster recovery** | Postgres is the source of truth for goals, memory, audit, and trading state. No backup cadence, retention, PITR, or restore drill is specified. "Managed instances later" is not a DR plan for the MVP node. | High |
| 1.6 | **Dead-letter queue & poison-message handling** | A task that crashes its worker repeatedly will either block a stream or loop forever burning tokens. No DLQ, no max-retry, no quarantine path is defined. | High |
| 1.7 | **Schema/versioning for the message envelope and tool contracts** | "Add agents without touching transport" only holds if the envelope is versioned. A v2 payload field will break in-flight consumers without a version discriminator and migration story. | Medium |
| 1.8 | **Prompt & playbook version control + evaluation harness** | Prompts *are* the business logic of each agent. There is no prompt registry, no eval/regression set, and no way to know a prompt change degraded behavior until production misbehaves. | High |
| 1.9 | **Notification / escalation channel** | "Escalating to you" and "surface in dashboard" assume the human is looking at the dashboard. For a system running overnight, there is no out-of-band alert (email/SMS/push) for expired approvals, kill-switch trips, or stalls. | Medium |
| 1.10 | **Memory governance** | No retention/TTL/forgetting policy for episodic memory, no contradiction-resolution when two facts conflict, and no de-duplication. Unbounded `episodes` growth and a slowly-poisoning `facts` table are both latent. | Medium |
| 1.11 | **Rate-limit & quota coordination across agents** | Multiple agents share external APIs (news, search, broker). The spec mentions per-agent limits but no *global* token-bucket per upstream, so agents can collectively exceed a provider quota. | Medium |
| 1.12 | **Testing strategy for non-determinism** | A `tests/` folder exists but there is no approach for testing stochastic agents (golden traces, replay-based assertions, simulated approval flows). | Medium |

---

## 2. Scalability Risks

The spec's *explicit* scaling story (single node → service extraction → K8s) is reasonable. These are the risks *within* and *between* those phases.

- **2.1 pgvector with `ivfflat` and `lists=100` is a near-term ceiling, not a far one.** `ivfflat` requires rebuilds as data grows and degrades in recall; for an always-on system ingesting research and news daily, the `facts` and `kb_chunks` tables will outgrow this configuration well before "Phase 3." Consider `hnsw` indexes (better for incremental inserts) before assuming a Qdrant migration is the trigger.
- **2.2 The CEO is a single logical orchestrator and a coordination bottleneck.** It subscribes to `events.*` (everything), runs the supervision pass, *and* arbitrates resource locks. As agent count and event volume grow, the CEO's context window and processing become the throughput limiter. The blackboard scales; the privileged universal subscriber does not. Needs a story for sharded/partitioned supervision.
- **2.3 "Stateless workers" is true for compute but not for cost.** Scaling workers horizontally scales *token spend linearly*. Queue-depth autoscaling (§6.3) will happily spin up replicas that collectively blow the budget. Autoscaling must be coupled to the cost ledger, not just queue depth.
- **2.4 Postgres as bus-log + memory + work-graph + vector store is convenient but couples four very different write/read patterns** onto one instance. The `messages` table (high-volume append) and `agent_runs`/`cost_ledger` (high-volume append) will contend with transactional goal/task updates and vector scans. Plan partitioning (by time) for append-heavy tables early — retrofitting partitioning under load is painful.
- **2.5 Redis as cache + queue + bus + working-memory is a single point of failure for the entire system.** At "Phase 1" a Redis loss halts everything and loses in-flight working memory. Acceptable for MVP; must be called out, not discovered.
- **2.6 Reflection/consolidation job has no concurrency or scale bound.** As episodic volume grows, a periodic full-scan consolidation becomes an expensive, long-running, token-heavy job that can collide with itself. Needs incremental watermarking.
- **2.7 SSE/WebSocket fan-out from a single FastAPI process** caps live-dashboard scale and complicates the eventual multi-replica API (sticky sessions / a pub-sub backplane needed). Minor at single-user scale; structural at multi-tenant.

---

## 3. Security Risks

This system holds broker credentials, can send messages *as the user*, and can move money. The security bar is high and the spec is thin here.

- **3.1 Control-plane authentication is undefined (see 1.1).** The dashboard fires the kill switch, approves live trades, and edits config. This is the crown jewels. Required: strong auth (MFA), session management, CSRF protection on state-changing routes, and audit of *who approved what*. `approvals.decided_by` exists, but the auth that populates it does not.
- **3.2 Prompt injection is an unaddressed primary threat.** The News, Research, and Career agents ingest untrusted external content (web pages, articles, job posts) directly into LLM context. A malicious page can instruct an agent to exfiltrate memory, draft a fraudulent email, or propose a trade. The Policy Engine gates *action types* but a prompt-injected agent can still: (a) poison semantic memory with false "facts," (b) craft an approval rationale designed to manipulate the human approver, (c) abuse any auto-approved action. **Mitigations needed:** content/instruction separation, treating retrieved content as data not instructions, output validation, and human-readable diffs in approvals so a manipulated rationale is detectable.
- **3.3 The audit log is not tamper-evident.** `audit_log` is a regular table any DB-write path can modify or delete. For a money-touching system, the audit trail should be append-only/hash-chained (or shipped to write-once external storage). Otherwise a compromised agent or bug can erase its own tracks.
- **3.4 Approval payload tampering (see 1.3)** is both a correctness and a security issue — the gap between "what was approved" and "what executes."
- **3.5 Secrets model is good but incomplete.** "Referenced by ID, fetched on demand, never in prompts/logs" is exactly right. But: who can read the vault from the worker process? A prompt-injected or compromised worker that legitimately holds a broker handle can still *use* it. The defense is the live-trade approval gate — which means that gate's integrity (3.1, 3.4) is load-bearing for the entire money-safety story.
- **3.6 No PII / sensitive-data classification.** Career and personal data, plus financial positions, flow through logs, traces (Langfuse), and the bus-message table. Langfuse will capture prompt/response content including potentially sensitive data. Needs a redaction/classification policy before traces become a leak vector.
- **3.7 Multi-tenant fields without multi-tenant isolation.** The schema carries `user_id` but most tables (`agents`, `facts`, `episodes`, `kb_chunks`, `messages`, `orders`, `positions`) have no tenant scoping. Shipping "multi-tenant" later (§6.2 calls it "a feature effort") will be a security retrofit, not a feature — row-level isolation must be designed in, not added under a deadline.
- **3.8 Kill switch as a Redis flag is fragile.** If Redis is degraded or the flag-check is best-effort in the worker loop, the one circuit breaker the safety story depends on may not fire. The kill switch deserves defense-in-depth (DB flag + Redis flag + worker-level hard stop).

---

## 4. Cost Risks

Autonomous + continuous + LLM = the cost profile is the business risk.

- **4.1 The cost ledger is reactive, not preventive.** It records spend after the call. The spec says budgets "throttle when exceeded," but throttling *after* exceeding a daily cap means the cap is a notification, not a control. A *pre-flight* budget check (estimate-and-reserve before the call) is needed to make budgets hard.
- **4.2 Reflection, monitoring, and the CEO supervision loop are recurring fixed costs that scale with activity, not value.** Every supervision pass, every consolidation, every CEO event-subscription reasoning step burns tokens whether or not useful work happened. Idle-but-running is not free here. Model these as a baseline burn rate and budget them explicitly.
- **4.3 Loops are the catastrophic failure mode.** Replanning a stalled task (CEO) + at-least-once redelivery (§1.2) + an agent that retries = a token bomb. Per-run action caps exist but a *cross-run, per-goal* spend cap and a circuit breaker on repeated failure are not specified. The "agents quietly burning tokens overnight" risk the spec claims to have solved is only half-solved without these.
- **4.4 No model-tiering strategy.** Every agent appears to use a configured model with no routing of cheap tasks (dedup, classification, summarization) to small models and hard reasoning to large ones. For a continuously-running system this is the single biggest cost lever and it's absent.
- **4.5 Embedding costs are unbounded by the ingestion rate.** News + Research ingesting daily means continuous embedding spend. No batching/caching/dedup-before-embed policy is specified.
- **4.6 Langfuse self-hosted is free of API cost but not of storage cost** — full tracing of every step of every run is high-volume. Retention policy needed.
- **4.7 Observability of cost ≠ control of cost.** Per-agent/per-day budgets are the right primitives, but without (a) pre-flight reservation, (b) a hard per-goal ceiling, and (c) autoscaling coupled to spend (2.3), the controls are dashboards, not brakes.

---

## 5. Technical Debt Risks

- **5.1 "Enforced in code, not prompts" is asserted but the seam isn't shown.** The strongest safety claims (position limits, daily-loss limits, live-order gating) live in `trading/risk.py` and `policy/engine.py`. If any risk logic leaks into prompts over time — the path of least resistance under deadline — the guarantees silently weaken. This needs a structural invariant (e.g., the broker client *cannot* be called except through the policy gate) rather than a discipline.
- **5.2 Seven near-identical agent folders = copy-paste debt.** "Adding an agent is mechanical (copy the template)" is a velocity win that becomes a maintenance liability: a bug or improvement in the shared pattern must be applied seven times unless the commonality is genuinely centralized in `agents/core/`. Favor a single configurable agent runtime over seven copies.
- **5.3 Empty documentation set.** Six of seven docs are empty stubs. The architecture lives in one ~650-line file with no separated, maintainable vision/roadmap/agent specs. As the system grows, a single monolith doc rots. This is debt being created right now.
- **5.4 No migration discipline stated beyond "Alembic exists."** Native Postgres enums (`agent_status`, `task_status`, etc.) are notoriously painful to alter. Adding an enum value or reordering will fight you. Consider lookup tables or `CHECK` constraints for status fields that will evolve.
- **5.5 `depends_on UUID[]` + `parent_task_id` encode a task DAG in two overlapping ways.** Dependency resolution, cycle detection, and "what unblocks what" logic are unspecified and easy to get subtly wrong. This is a correctness-debt hotspot.
- **5.6 The CEO LLM planner is a single point of behavioral fragility.** Goal decomposition quality gates the entire system. With no eval harness (1.8), planner regressions are invisible until tasks come out malformed. Debt compounds because every downstream agent trusts the plan.
- **5.7 Tight coupling to specific managed choices** (Langfuse, arq, APScheduler-in-process). APScheduler living *inside* the orchestrator means the scheduler's availability is tied to the orchestrator's; extracting it later (Phase 2) is a refactor that touches triggering for every recurring goal.
- **5.8 No defined SLA between "task running" and "stall."** The monitor detects a task "running past its expected window," but expected windows are undefined per task type. Until they exist, stall detection is either too eager (replans good work, doubling cost) or too slow (hangs).

---

## 6. Recommended MVP

The spec's own "Phase 0 — prove the loop" instinct is correct. I'd make it **narrower and more safety-forward** than the document proposes, and explicitly defer Trading.

### 6.1 Scope: prove *one* vertical loop, end to end

**Build two agents only: CEO + News.** Add Research *only if* you specifically want to exercise the KB/RAG path in the MVP; otherwise defer it. **Do not build Trading in the MVP** — even in paper mode it pulls in the broker integration, the highest-stakes approval path, and the most error-prone risk code. Prove the machinery on a zero-financial-risk domain first.

### 6.2 The one loop to make bulletproof

```
Scheduler fires "07:00 morning news brief"
  → CEO decomposes → writes task → enqueues
  → News agent runs (LangGraph), reads/writes memory + KB
  → emits events to bus → CEO monitors
  → agent proposes ONE gated action (e.g., "publish/share digest")
  → Policy Engine routes to approval queue
  → human approves in dashboard → action executes (idempotently)
  → result + episode written → reflection consolidates → dashboard reflects live
```

If this single cycle is correct, observable, idempotent, cost-bounded, and recoverable, everything else is genuinely additive. If it isn't, no number of agents helps.

### 6.3 Non-negotiable cross-cutting pieces in the MVP

These are *not* deferrable, because deferring them means retrofitting safety and correctness into a running autonomous system:

1. **Auth on the control plane** (1.1) — even single-user, real auth + the kill switch protected.
2. **Idempotency keys on tasks and actions** (1.2) + at-least-once-safe execution.
3. **Frozen, approval-bound action execution** (1.3) — the approved payload is the only thing that can run.
4. **Pre-flight budget reservation + hard per-goal spend ceiling + failure circuit breaker** (4.1, 4.3).
5. **Kill switch with defense-in-depth** and an out-of-band alert channel (1.9, 3.8).
6. **Backup + a tested restore** of Postgres (1.5).
7. **Treat all ingested external content as data, not instructions** (3.2) — the one prompt-injection mitigation you cannot skip when News ingests the open web.
8. **A handful of golden-trace tests** for the CEO planner and the approval flow (1.8, 1.12).

### 6.4 Explicitly deferred to post-MVP (and safe to defer)

Multi-tenancy isolation, Qdrant/NATS/Kafka swaps, K8s, read replicas, the remaining five agents, advanced memory governance, Prometheus/Grafana, model-router fallbacks. All have clean seams in the current design and genuinely *are* additive — provided 6.3 is done first.

### 6.5 MVP exit criteria (definition of done)

- The morning-brief loop runs unattended for **7 consecutive days** without manual intervention.
- One approval is requested, surfaced, decided, and executed **exactly once**.
- A deliberately injected worker crash is recovered (DLQ/retry) without token runaway.
- Daily spend stays under a hard cap that is *enforced*, not just reported.
- A restore-from-backup drill succeeds.
- A prompt-injection probe in a news source fails to alter agent actions.

Meet these six and you have proven the operating system, not just demonstrated agents.

---

## 7. Prioritized Recommendations (one-page takeaway)

| Priority | Action | Addresses |
|---|---|---|
| **P0** | Define and implement control-plane auth + harden the kill switch | 1.1, 3.1, 3.8 |
| **P0** | Idempotency + frozen approval-bound execution | 1.2, 1.3, 3.4 |
| **P0** | Pre-flight budget reservation + per-goal ceiling + failure breaker | 4.1, 4.3 |
| **P0** | Treat ingested content as untrusted data (prompt-injection posture) | 3.2 |
| **P1** | Backup/restore drill; DLQ + max-retry; out-of-band alerting | 1.5, 1.6, 1.9 |
| **P1** | Tamper-evident audit log; prompt/playbook versioning + eval harness | 3.3, 1.8 |
| **P1** | Model-tiering / router; couple autoscaling to cost ledger | 4.4, 2.3 |
| **P2** | Centralize agent runtime (avoid 7 copies); partition append-heavy tables | 5.2, 2.4 |
| **P2** | Memory governance (retention, dedup, contradiction resolution) | 1.10 |
| **P2** | Design tenant isolation now even if single-user | 3.7 |

**Bottom line:** This is a strong, coherent architecture with the hard conceptual problems already solved correctly. Its exposure is operational, not conceptual — the difference between a design that *describes* safety and a system that *enforces* it under at-least-once delivery, untrusted input, and continuous autonomous spend. Close the P0 gaps inside a deliberately narrow CEO+News MVP, prove the loop for a week, and the seven-agent vision becomes the mechanical addition the spec rightly claims it can be.

---

*End of review.*

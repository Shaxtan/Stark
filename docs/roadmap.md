# Roadmap — Personal AI Operating System (STARK)

**Status:** v1.0
**Related:** [`personal-ai-os-architecture.md`](./personal-ai-os-architecture.md) · [`architecture-review.md`](./architecture-review.md) · [`agents.md`](./agents.md)

> **Guiding principle:** *Prove the loop first, then make it wide.* Seven agents at once is the fastest way to ship nothing. Each phase has an entry condition, a scope, hardening work drawn from the architecture review, and explicit **exit criteria** that must pass before the next phase begins.

---

## Phase Overview

| Phase | Theme | Agents added | Headline outcome |
|---|---|---|---|
| **MVP (Phase 0)** | Prove the loop | CEO + News (+ Research) | One vertical loop runs unattended for 7 days, safely. |
| **Phase 2** | Widen the roster | Sports, Career, Project Mgmt | Cross-domain morning dashboard; gated external actions. |
| **Phase 3** | Money, carefully | Trading (paper-first) | Hardened risk + approval path; paper trading proven. |
| **Phase 4** | Scale out | — | Service extraction, K8s, Qdrant/NATS, multi-tenant-ready. |
| **Phase 5** | Productize | — | Multi-tenant hosted product with isolation + onboarding. |
| **Long-term** | Self-improving OS | — | A learning organization that compounds and largely runs itself. |

---

## MVP (Phase 0) — Prove the Loop

**Entry:** greenfield.
**Scope (deliberately narrow):** stand up the substrate and **two agents — CEO + News** — plus **Research** only if the KB/RAG path needs exercising. **No Trading.**

**Substrate:** Postgres + pgvector, Redis, FastAPI control plane, the layered memory layer, the bus, the Policy Engine, and a skeleton dashboard.

**The one loop to make bulletproof:**
```
Scheduler fires "07:00 morning news brief"
  → CEO decomposes → writes task → enqueues
  → News agent runs (LangGraph), reads/writes memory + KB
  → emits events to bus → CEO monitors
  → agent proposes ONE gated action (e.g., publish/share digest)
  → Policy Engine routes to approval queue
  → human approves in dashboard → action executes (idempotently)
  → result + episode written → reflection consolidates → dashboard reflects live
```

**Non-negotiable hardening shipped *in* the MVP (from architecture review):**
1. **Control-plane auth + protected kill switch** (review §1.1, §3.1, §3.8).
2. **Idempotency keys on tasks/actions** + at-least-once-safe execution (§1.2).
3. **Frozen, approval-bound action execution** — the approved payload is the only thing that can run (§1.3).
4. **Pre-flight budget reservation + hard per-goal ceiling + failure circuit breaker** (§4.1, §4.3).
5. **Kill switch defense-in-depth + out-of-band alerting** (§1.9, §3.8).
6. **Postgres backup + a tested restore drill** (§1.5).
7. **Treat ingested web content as data, not instructions** (§3.2).
8. **A handful of golden-trace tests** for the CEO planner and approval flow (§1.8, §1.12).

**Exit criteria (all must pass):**
- Morning-brief loop runs **unattended for 7 consecutive days**.
- One approval is requested, surfaced, decided, and executed **exactly once**.
- An injected worker crash is recovered (DLQ/retry) **without token runaway**.
- Daily spend stays under an **enforced** hard cap.
- A **restore-from-backup drill succeeds**.
- A **prompt-injection probe** in a news source fails to alter agent actions.

---

## Phase 2 — Widen the Roster

**Entry:** all MVP exit criteria green.
**Scope:** with the loop proven, adding an agent is mechanical (copy the template, define tools/prompts, register). Bring on **Sports**, **Career**, and **Project Management**.

**Work:**
- Implement the three agents and their integrations; wire their `events.{domain}` blackboard topics.
- Exercise **gated external actions** beyond publish: Career "send application/message as you" and PM "modify external tracker/calendar" both route through the approval gate (review the approval-binding integrity again per §1.3).
- Apply **PII classification/redaction** before Career data hits logs/traces (§3.6).
- Add a **global per-upstream rate limiter** as multiple agents now share external APIs (§1.11).
- Stand up the **cross-domain morning dashboard** (the north-star "wake up to overnight work" experience).
- Introduce **memory governance v1**: episodic retention/TTL, fact de-duplication, contradiction handling (§1.10).

**Exit criteria:**
- Three agents run autonomously with zero manual task creation for their routine work.
- Each gated external action type is demonstrated end-to-end (request → approve → execute-once).
- Dashboard shows a unified overnight cross-domain view each morning.
- Memory hygiene metrics (duplicate/contradiction rate) are measured and trending down.

---

## Phase 3 — Money, Carefully (Trading, Paper-First)

**Entry:** Phase 2 green; approval path and audit trail hardened.
**Scope:** add the **Trading agent last and in paper mode only** — its risk surface and broker integration deserve a hardened base.

**Work:**
- Implement Trading: `graph`, `tools` (broker, backtest), **`risk.py`**, state, prompts.
- **Hard limits enforced in code, not prompts** — position-size and daily-loss caps in `risk.py`.
- **Structural invariant:** the broker client is reachable *only* through the Policy gate (review §5.1).
- **Every real-money order is approval-gated, always, no exceptions**; the approved order payload is the only executable artifact (§1.3).
- Make the **`audit_log` tamper-evident** (append-only / hash-chained) before any live capability (§3.3).
- Trading consumes `events.news` sentiment via the blackboard (no agent coupling).

**Exit criteria:**
- Backtests + paper trades run autonomously; **risk-limit breaches = 0**.
- Live-order path proven in a **dry run**: proposal → approval → would-execute, with **0 real-money orders without explicit approval**.
- Broker credentials never appear in DB, logs, prompts, or traces (verified).
- Tamper-evident audit log in place and validated.

> Live real-money trading remains **disabled by default** and is enabled only by explicit operator decision after this phase — and never executes without per-order approval.

---

## Phase 4 — Scale Out (Infrastructure)

**Entry:** the full roster runs reliably on a single node; load or reliability needs growth.
**Scope:** the architecture already supports this — workers are stateless and talk only to the bus and DB.

**Work (from architecture §6.2–6.3 and review):**
- **Service extraction:** split workers from the API to scale independently; move Postgres/Redis to managed/dedicated instances with proper backups; add **read replicas** for heavy dashboard queries.
- **Horizontal + Kubernetes:** containerize each agent type as an independently scalable deployment; **autoscale workers on queue depth coupled to the cost ledger** (review §2.3).
- **Vector migration:** pgvector → **Qdrant** (swap behind `memory/semantic.py`); move `ivfflat` → `hnsw` earlier if recall/insert pressure appears (§2.1).
- **Bus upgrade:** Redis Streams → **NATS or Kafka** if throughput demands durability/partitioning.
- **Partition append-heavy tables** (`messages`, `agent_runs`, `cost_ledger`, `episodes`) (§2.4).
- **Extract the scheduler** from the orchestrator so its availability is independent (§5.7).
- Add **Prometheus + Grafana** on operational metrics; define **trace retention** (§4.6).
- Add an **LLM provider abstraction / model router + tiering** for resilience and cost (§1.4, §4.4).

**Exit criteria:**
- Each agent type scales independently under load without cross-agent interference.
- Autoscaling respects the cost ceiling (no spend blow-ups from queue-driven scale).
- Vector and bus migrations completed behind their abstractions with no behavioral regression.
- Operational dashboards (queue depth, latency, error rate, daily cost) live in Grafana.

---

## Phase 5 — Productize (Multi-Tenant)

**Entry:** Phase 4 stable; decision to offer STARK as a hosted product.
**Scope:** turn the single-operator OS into a multi-tenant product. The schema already carries `users` and per-user goals — but most tables are **not yet tenant-scoped**, so this is a **security retrofit, not a free feature** (review §3.7).

**Work:**
- **Tenant isolation** across all shared tables (`agents`, `facts`, `episodes`, `kb_chunks`, `messages`, `orders`, `positions`, …) via row-level security / scoping — **designed in, not bolted on under a deadline**.
- Per-tenant **secrets, budgets, rate limits, and cost accounting**.
- Per-tenant **memory and KB isolation** (no cross-tenant retrieval leakage).
- Onboarding, billing, and self-serve agent configuration.
- Multi-replica API with an **SSE/WS pub-sub backplane** (review §2.7).
- Tenant-aware **audit and DR**.

**Exit criteria:**
- Verified zero cross-tenant data access (memory, KB, approvals, trading state).
- Per-tenant budgets and kill switches enforced independently.
- Onboarding + billing functional; isolation validated by security testing.

---

## Long-Term Vision

Beyond productization, STARK trends toward a **self-improving personal operating system**:

- **Compounding knowledge** — the memory moat deepens: better consolidation, contradiction resolution, and confidence calibration make retrieval sharper over time (see [`memory.md`](./memory.md)).
- **Self-tuning operations** — the CEO learns from outcomes to plan better (procedural memory / playbooks that improve), with prompt/playbook evaluation gating regressions (review §1.8).
- **Expanding roster** — new domains added as mechanical additions, never re-wiring, thanks to the bus + blackboard decoupling.
- **Tighter safety as autonomy grows** — the more autonomous the system, the more the single global kill switch, enforced budgets, and the approval gate matter; these scale *with* capability, not after it.
- **The standing organization** — ultimately, a board (the human) setting direction over a self-running department of specialists: zero manual task creation, a dashboard that reflects overnight work across every domain, and a knowledge base that answers *"what did we learn about X."*

---

## Sequencing Rationale (why this order)

1. **Loop before width** — a proven, safe, observable, idempotent, cost-bounded loop makes every later agent a mechanical addition. Without it, more agents multiply risk.
2. **Safety primitives before capability** — auth, idempotency, enforced budgets, frozen approvals, DR, and tamper-evident audit are sequenced *ahead of* the capabilities that depend on them (especially money).
3. **Money last and gated forever** — Trading inherits a hardened base; real-money action is never un-gated.
4. **Scale by swapping abstractions** — infra growth (Phase 4) is layer swaps behind existing seams, not rewrites.
5. **Multi-tenant as a security project** — isolation is treated as first-class engineering, not a configuration flag.

*This roadmap operationalizes the architecture's build order and folds in the prioritized findings from the architecture review so that hardening ships alongside capability — not after an incident.*

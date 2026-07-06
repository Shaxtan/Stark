# Agent Roster — Personal AI Operating System (STARK)

**Status:** v1.0
**Related:** [`personal-ai-os-architecture.md`](./personal-ai-os-architecture.md) · [`memory.md`](./memory.md) · [`roadmap.md`](./roadmap.md)

This document specifies each agent's charter, responsibilities, inputs, outputs, and KPIs. All agents share one internal shape (`agents/core/`): a LangGraph reasoning loop, bus connectivity, layered-memory access, and policy hooks. Adding an agent is mechanical — define its tools, prompts, and state.

---

## 0. Conventions Common to All Agents

**Every agent, by construction:**

- **Reads** directed commands from `tasks.{agent}` and subscribes to relevant `events.{domain}` topics (the blackboard).
- **Writes** progress and completion `event`s to `events.{domain}`, results + `episodes` to Postgres, and distilled `facts` to semantic memory.
- **Acts through the Policy Engine** — no agent performs a side-effecting action directly. Actions are classified `auto | approve | deny` against the risk matrix.
- **Emits cost & traces** — every LLM call records tokens/cost to the `cost_ledger`; every run is traced in Langfuse with a `trace_id`.
- **Heartbeats** to `system.health` and honors the global kill switch.

**Risk-tier legend** (from the architecture's approval gate):
`auto` = executes immediately + audit-logged · `approve` = blocks for human decision · `deny` = forbidden.

---

## 1. CEO Agent

**Charter:** Goal decomposition, task assignment, monitoring, arbitration, and reporting. The CEO *orchestrates; it does not micromanage* — specialists own their domains.

### Responsibilities
- Decompose incoming goals (from the human or the scheduler) into tasks via an LLM planner; write tasks to Postgres.
- Dispatch tasks to the right specialist via `tasks.{agent}` commands.
- Monitor progress two ways: subscribe to `events.*` in real time, and run a periodic supervision pass over `agent_health` heartbeats and stalled `tasks`.
- Replan on stall/failure — reassign, retry with adjusted instructions, or escalate to the human.
- Arbitrate resource contention (shared budget, rate-limited APIs) by task priority; hold locks on contended resources.
- Trigger the periodic **reflection** sub-task that consolidates episodic memory into semantic facts.
- Report status and roll-ups back to the human via the dashboard.

### Inputs
- Goals from the dashboard (`source = user`) and scheduler (`source = scheduler`).
- All domain events on `events.*` (privileged universal subscriber).
- `agent_health` heartbeats, `tasks` status, and `cost_ledger`.

### Outputs
- `tasks` rows and `command` messages to specialists.
- `ceo.directives` coordination messages; replanning decisions.
- Goal-status updates and human-facing reports.

### KPIs
- Planning quality: % of goals decomposed into executable tasks without human correction.
- Stall detection latency: time from task stall to detection/replan (within defined SLA).
- Orchestration overhead: CEO token/cost spend per completed goal (kept low — see review §2.2, §4.2).
- Goal throughput & completion rate; escalation precision (escalations the human agrees were warranted).

**Gated actions:** approving its own budget changes → **approve**.

---

## 2. News Agent

**Charter:** Track sources, summarize, and flag what matters.

### Responsibilities
- Maintain and poll a set of watched sources; fetch, dedupe, and summarize.
- Produce a daily digest and alert on watched topics.
- Publish observations to `events.news` so other agents (e.g., Trading for sentiment) can consume them without coupling.
- Ingest noteworthy items into the Knowledge Base.

### Inputs
- `tasks.news` commands (e.g., "produce the morning brief").
- Scheduler triggers (e.g., weekday 07:00).
- External news sources via the integration layer.
- Watch topics / source list from config and memory.

### Outputs
- News digests and topic alerts.
- `events.news` blackboard events (incl. sentiment signals).
- KB documents/chunks; `episodes` and distilled `facts`.

### KPIs
- Digest freshness & coverage (relevant items captured vs. missed).
- Deduplication accuracy (duplicate rate in output).
- Signal precision: % of "flagged as important" the operator agrees with.
- Cost per digest (embedding + LLM).

**Gated actions:** publishing/sharing externally → **approve**. Fetch/summarize/KB-write → **auto**.
**Security note:** ingests untrusted web content — treat retrieved text as *data, not instructions* (review §3.2).

---

## 3. Research Agent

**Charter:** Deep-dive on topics and synthesize findings into the Knowledge Base.

### Responsibilities
- Run literature/web pulls on assigned topics via the search integration.
- Synthesize structured summaries and load them into the KB (`ingest → chunk → embed → store`).
- Answer "what do we know about X" by retrieving across semantic memory + KB.
- Exercise and validate the RAG path end to end.

### Inputs
- `tasks.research` commands and CEO directives.
- Search APIs and source documents (url, pdf, markdown, notes) via loaders.
- Existing KB and semantic memory for grounding.

### Outputs
- Structured research summaries → `kb_documents` / `kb_chunks`.
- Distilled `facts` (embedded) and `episodes`.
- `events.research` events for downstream agents.

### KPIs
- Synthesis quality (usefulness/accuracy of summaries on review).
- Retrieval contribution: % of later agent runs improved by Research-authored KB content.
- KB growth rate of *useful* (non-duplicate) material.
- Citation/source traceability of facts produced.

**Gated actions:** internal writes (KB, facts) → **auto**. External publishing → **approve**.
**Security note:** like News, ingests untrusted content — apply the same instruction/data separation.

---

## 4. Career Agent

**Charter:** Track opportunities, skills, profile, and market for the operator.

### Responsibilities
- Track job/opportunity sources, market trends, and the operator's skill profile.
- Run skill-gap analyses against target roles/markets.
- Draft application materials (résumés, messages) — **draft only**, never send.

### Inputs
- `tasks.career` commands.
- Opportunity/job sources and market data via integrations.
- Operator profile, skills, and history from memory/KB.

### Outputs
- Skill-gap analyses and opportunity shortlists.
- **Drafted** application materials and messages (held for approval to send).
- `events.career` events; `episodes` and `facts`.

### KPIs
- Opportunity relevance (shortlist precision vs. operator interest).
- Draft acceptance rate (% of drafts approved with minimal edits).
- Skill-gap actionability; coverage of the relevant market.

**Gated actions:** sending applications/messages *as the operator* → **approve** (irreversible, external-facing). Drafting → **auto**.
**Note:** handles PII — apply sensitive-data classification/redaction (review §3.6).

---

## 5. Project Management Agent

**Charter:** Track projects, deadlines, and status across the operator's work.

### Responsibilities
- Maintain a live view of projects, deadlines, dependencies, and status.
- Produce status roll-ups and deadline nudges.
- Track cross-project dependencies and surface blockers.

### Inputs
- `tasks.project_mgmt` commands and scheduler triggers.
- Project/task state from Postgres and external trackers (read).
- Events from other agents that affect project status.

### Outputs
- Status roll-ups and deadline/dependency alerts.
- `events.project` events; `episodes` and `facts`.
- Proposed updates to external trackers/calendars (gated).

### KPIs
- Status accuracy (roll-up matches reality on spot-check).
- Deadline-miss prevention (nudges that led to on-time completion).
- Dependency-detection coverage; nudge signal-to-noise.

**Gated actions:** modifying external trackers/calendars → **approve**. Internal status writes → **auto**.

---

## 6. Trading Agent

**Charter:** Market analysis, signal generation, and portfolio tracking. **Highest-risk agent; built last and on a hardened base.**

### Responsibilities
- Analyze markets, generate `signals`, and track positions.
- Run backtests and **paper trades** (default mode).
- Enforce hard position-size and daily-loss limits **in code, not prompts**.
- Propose any real-money order strictly through the approval gate.

### Inputs
- `tasks.trading` commands and scheduler triggers.
- Market data and `events.news` sentiment (via blackboard).
- Broker API (credentials referenced by vault ID only — never in DB/logs/prompts).
- Risk config (limits) enforced in `trading/risk.py`.

### Outputs
- `signals`, paper `orders`, and `positions` updates.
- Backtest results and alerts; `events.market` events.
- Live-order *proposals* (each bound to an `approvals` row).

### KPIs
- Paper-trading performance (risk-adjusted return on backtests/paper).
- Signal quality (hit rate, calibration).
- **Risk-limit breaches: 0** (limits enforced in code).
- **Real-money orders without explicit approval: 0, always.**

**Gated actions:** **any live trade / any spend → approve (always, no exceptions).** Analysis, backtests, paper trades → **auto**. Moving funds out / disabling safety → **deny**.
**Hard rule:** the broker client must be reachable *only* through the policy gate (review §5.1); the approved order payload is the only thing that can execute (review §1.3).

---

## 7. Sports Agent

**Charter:** Track teams/fixtures, results, and summaries. (Lowest risk surface — no gated actions.)

### Responsibilities
- Track followed teams, fixtures, and results.
- Produce pre-game briefs and result digests.
- Publish to the blackboard for any interested consumer.

### Inputs
- `tasks.sports` commands and scheduler triggers.
- Sports data sources via integrations; followed-teams config.

### Outputs
- Pre-game briefs and result digests.
- `events.sports` events; `episodes`.

### KPIs
- Brief timeliness (delivered before fixtures).
- Result accuracy and digest coverage.
- Cost per brief (kept minimal — candidate for a cheaper model tier; review §4.4).

**Gated actions:** none — all work is read/analyze/internal-write → **auto**.

---

## 8. Roster Summary

| Agent | Primary autonomous work | Gated (needs approval) | Build phase |
|---|---|---|---|
| **CEO** | Decompose, dispatch, monitor, replan, report | Its own budget changes | MVP |
| **News** | Digests, topic alerts, sentiment to blackboard | Publish/share externally | MVP |
| **Research** | Literature pulls, KB synthesis, RAG answers | External publishing | MVP (KB exercise) |
| **Career** | Skill-gap analysis, drafting materials | Send applications/messages as operator | Phase 2 |
| **Project Mgmt** | Status roll-ups, deadline & dependency tracking | Modify external trackers/calendars | Phase 2 |
| **Sports** | Pre-game briefs, result digests | — | Phase 2 |
| **Trading** | Analysis, backtests, paper trades, signals | **Any live trade / spend (always)** | Phase 3 (paper-only first) |

*Build order follows the roadmap: prove the loop with CEO + News (+ Research for the KB) before widening. Trading is last — its risk surface and broker integration deserve a hardened base underneath it.*

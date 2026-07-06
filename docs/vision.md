# Product Vision — Personal AI Operating System (STARK)

**Status:** v1.0
**Owner:** Amit
**Related:** [`personal-ai-os-architecture.md`](./personal-ai-os-architecture.md) · [`architecture-review.md`](./architecture-review.md) · [`roadmap.md`](./roadmap.md)

---

## 1. Product Vision

A single operator should be able to delegate entire *domains* of their life and work to a standing team of specialist AI agents that run continuously, coordinate among themselves, and surface only the decisions that genuinely need a human.

STARK is not a chatbot and not a workflow tool. It is a **standing organization** — a CEO agent directing a department of domain specialists, backed by shared memory and a knowledge base, with the human acting as the *board*: setting direction and approving the consequential moves, not managing the work.

The long-term vision: the operator wakes up to a dashboard that already reflects overnight work across news, markets, research, career, and projects — a system whose usefulness compounds the longer it runs, because every observation, decision, and outcome is remembered and distilled.

---

## 2. Mission

**Convert the operator's attention from a bottleneck into a board-level function.**

We do this by building agents that are *persistent* (they remember), *autonomous* (they act on schedule and on events without being asked), and *coordinated* (they hand work to one another through a shared bus and blackboard rather than waiting on the human to relay context). Safety and reversibility are built in from the first commit, not bolted on — every action is traced, money-touching and outside-world actions are gated behind human approval, and a global kill switch can halt the entire system instantly.

---

## 3. Problem Statement

Today the operator's leverage is bounded by their own attention. News, market signals, research, career moves, and project tracking each demand recurring manual effort, and context lives in the operator's head rather than in a system that compounds.

Generic chat assistants do not close this gap. They are:

- **Stateless** — they forget everything between sessions; nothing accumulates.
- **Reactive** — they wait to be asked and cannot run a process on their own.
- **Isolated** — they cannot coordinate, hand off work, or maintain a shared view of the world.

What is missing is **persistence, autonomy, and coordination**: agents that remember, act on a schedule and on events, and hand work to each other — under guardrails that keep autonomous action safe and reversible.

---

## 4. Target Users

STARK is built first for a **single power operator** and architected so it *could* become multi-tenant later (the schema already carries `users` and per-user goals).

| Segment | Description | Why STARK fits |
|---|---|---|
| **Primary — the solo operator (now)** | A technically literate individual (founder, investor, researcher, senior IC) whose output is limited by personal attention across many parallel domains. | Delegates whole domains to agents; reviews only gated decisions. |
| **Secondary — the small team (Phase 4+)** | A founder + small team who want a shared operational brain across research, projects, and markets. | Shared memory/KB becomes a team knowledge moat; approvals route to the right human. |
| **Future — multi-tenant product users** | Individuals subscribing to a hosted version of the OS. | Multi-user fields and decoupled architecture make this a feature effort, not a rewrite — *contingent on the tenant-isolation work flagged in the architecture review (§3.7).* |

**Explicit non-users at launch:** casual chat-assistant users, teams needing turnkey SaaS, and anyone wanting fully unattended real-money trading. STARK is for operators who want delegation *with* oversight.

---

## 5. Value Proposition

**"Delegate domains, not tasks — and keep the veto."**

| Pillar | What it means | Contrast with generic assistants |
|---|---|---|
| **Persistence (memory is the moat)** | Every observation, decision, and outcome is recorded and distilled into reusable knowledge. The system gets more useful over time. | Chat assistants forget between turns. |
| **Autonomy by default, approval by exception** | Agents act on low-risk work without asking; the human is interrupted only for irreversible or external-facing actions. | Assistants do nothing until prompted. |
| **Coordination without coupling** | A CEO agent decomposes goals and dispatches them; specialists own their domains and communicate over a bus/blackboard. | Assistants can't hand off or maintain shared context. |
| **Safety is structural** | Money-touching and outside-world actions are gated in code (not prompts); everything is traced, audit-logged, and reversible where possible; a global kill switch exists. | Autonomous tools often ship safety as an afterthought. |
| **Bounded autonomous spend** | A cost ledger plus per-agent and per-day budgets make "agents quietly burning tokens overnight" visible and capped. | Open-ended agent loops have no spend ceiling. |

---

## 6. Success Metrics

Metrics are grouped by the outcome they prove. Targets are directional for the single-operator MVP and tighten as the roster widens.

### 6.1 North-Star Outcomes (qualitative, from the spec)

- **Zero manual task creation** for routine domain work.
- **The morning-brief outcome:** the operator wakes to a dashboard already reflecting overnight cross-domain work.
- **The knowledge-recall outcome:** the KB can answer *"what did we learn about X"* from accumulated agent activity.

### 6.2 Autonomy & Leverage

| Metric | Definition | MVP target |
|---|---|---|
| Autonomy rate | % of completed actions executed without human touch | ≥ 90% of low-risk actions auto-executed |
| Manual task creation | Count of tasks the human creates by hand per week | Trending to ~0 for routine domains |
| Human interruptions | Approval requests surfaced per day | Only irreversible / money-touching actions |

### 6.3 Reliability & Trust

| Metric | Definition | MVP target |
|---|---|---|
| Loop uptime | Consecutive days the core loop runs unattended | ≥ 7 days (MVP exit criterion) |
| Exactly-once execution | Gated actions executed the correct number of times | 100% (no duplicate side-effects) |
| Stall detection & recovery | Stalled tasks detected and replanned/escalated | Detected within defined SLA window |
| False-approval rate | Approvals the human would later reverse | Near zero |

### 6.4 Memory & Compounding Value

| Metric | Definition | Direction |
|---|---|---|
| Knowledge growth | Net useful `facts` / KB chunks added per week | Up |
| Retrieval usefulness | % of agent runs where retrieved memory improved the result | Up |
| Memory hygiene | Contradiction / duplicate rate in semantic memory | Down (see review §1.10) |

### 6.5 Cost Discipline

| Metric | Definition | MVP target |
|---|---|---|
| Daily spend vs. cap | Actual LLM/embedding spend against enforced ceiling | Always under an *enforced* hard cap |
| Cost per useful outcome | Spend per delivered brief/report/decision | Down over time |
| Idle burn rate | Baseline token spend from supervision/reflection when no new work occurred | Known and budgeted |

### 6.6 Safety (non-negotiable, binary)

| Metric | Target |
|---|---|
| Real-money orders executed without explicit human approval | **0, always** |
| Secrets leaked into DB / logs / prompts / traces | **0** |
| Kill-switch effectiveness (halts all workers when fired) | **100%** |
| Prompt-injection probes that alter agent actions | **0** |

---

*Success is not "the agents are impressive." Success is: routine domain work happens without the operator touching it, the system remembers and gets smarter, spend stays capped, and nothing irreversible or money-touching ever happens without a human veto.*

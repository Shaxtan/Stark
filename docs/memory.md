# Memory Architecture — Personal AI Operating System (STARK)

**Status:** v1.0
**Related:** [`personal-ai-os-architecture.md`](./personal-ai-os-architecture.md) · [`agents.md`](./agents.md) · [`architecture-review.md`](./architecture-review.md)

> **Memory is the moat.** Every observation, decision, and outcome is recorded and distilled, so STARK gets more useful the longer it runs. This document specifies the layered memory model, the storage substrate, and the lifecycle that turns raw events into reusable knowledge.

---

## 1. Shared Memory Architecture

STARK uses a **layered cognitive memory model** that simultaneously resolves the *shared-context vs. agent-isolation* tension: ephemeral working memory is **private** to a task, while episodic, semantic, and procedural memory plus the Knowledge Base are **shared**. The shared layers double as a **blackboard** — when one agent writes an observation, others can read it.

| Tier | Purpose | Store | Scope | Lifetime |
|---|---|---|---|---|
| **Working memory** | A task's private scratchpad | Redis (TTL) | Private to a task | Gone when the task ends |
| **Episodic memory** | Verbatim timeline of what happened | Postgres `episodes` | Shared | Long-lived (retention policy needed) |
| **Semantic memory** | Distilled, embedded knowledge | Postgres `facts` + pgvector | Shared | Long-lived |
| **Procedural memory** | Reusable how-to / playbooks | Postgres `playbooks` | Shared (or agent-scoped) | Versioned |
| **Knowledge Base** | Explicitly curated documents (RAG) | `kb_documents` / `kb_chunks` + pgvector | Shared | Long-lived |

**Blackboard interaction model:** agents publish observations as `events.{domain}` on the bus *and* persist them to shared memory. A consuming agent (and always the CEO) reads shared memory + the bus for context — agents never import or call one another. This is what keeps coordination decoupled and additive.

```
            ┌─────────────────────────────────────────────────────┐
            │                 SHARED (blackboard)                  │
            │   Episodic  →  Semantic (vector)  →  Procedural      │
            │                     ▲                                │
            │                     │  Knowledge Base (RAG)          │
            └─────────────────────┼───────────────────────────────┘
                                  │  reflection / consolidation
   ┌──────────────┐   read/write  │
   │ Working mem  │◄──────────────┘
   │ (Redis, TTL) │   private per task
   └──────────────┘
```

---

## 2. Long-Term Memory

Long-term memory is everything that survives a task: **episodic**, **semantic**, **procedural**, and the **Knowledge Base**. It is the substrate that lets the system compound rather than merely log.

- **Source of truth:** PostgreSQL 16 (with `vector` + `pgcrypto` extensions). UUID keys, `timestamptz` everywhere.
- **Curated vs. emergent:** the Knowledge Base is the *explicitly curated* long-term store (documents the agents ingest and the operator adds). Semantic memory is the *emergent* distilled store, produced by reflection over episodes. Both are retrieved the same way (vector similarity).
- **Governance (flagged in review §1.10):** long-term memory needs an explicit policy for retention/TTL of episodes, de-duplication of facts, and contradiction resolution when two facts conflict. Without it, `episodes` grows unbounded and `facts` slowly poisons. Treated as a first-class lifecycle concern in §6.

---

## 3. Episodic Memory

**What happened, kept verbatim.** The `episodes` table is the chronological record of every meaningful step.

**Schema (from the architecture spec):**
- `kind` — `observation | action | outcome | reflection`
- `content` — the verbatim text of the episode
- `agent_id`, `metadata`, `importance` (1–9, drives consolidation), `created_at`
- Indexed by `(agent_id, created_at DESC)` for timeline reads.

**Role:**
- The raw input to reflection. High-`importance` episodes are the candidates that get distilled into semantic facts.
- A replayable, auditable trail of agent behavior (complements the Langfuse trace and the `audit_log`).

**Operational notes:**
- `importance` should be set deliberately at write time — it is the lever that controls what becomes durable knowledge and what ages out.
- This is an **append-heavy** table; plan time-based partitioning early (review §2.4) and a retention/archival policy (review §1.10).

---

## 4. Semantic Memory

**Distilled knowledge, retrieved by similarity.** The `facts` table holds compact, embedded statements produced from episodes (and optionally from the KB).

**Schema (from the architecture spec):**
- `subject` — the entity the fact is about
- `content` — the distilled statement
- `source_episode` — provenance link back to the originating episode
- `confidence` (default 0.8), `embedding vector(1536)`, `created_at`
- `ivfflat` index on `embedding` (`vector_cosine_ops`, `lists = 100`).

**Role:**
- The primary context an agent retrieves during reasoning: a similarity search returns the most relevant distilled facts for the current task.
- Grows the system's "understanding" over time without re-reading the full episodic log.

**Quality & governance:**
- **Provenance:** every fact links to a `source_episode` — traceability is built in.
- **Confidence:** carry and update confidence; prefer higher-confidence facts on retrieval.
- **Contradiction & duplication:** the spec does not yet define resolution; this is a known gap (review §1.10). Recommended: on consolidation, detect near-duplicate/conflicting facts by subject + embedding similarity and reconcile (supersede, merge, or down-weight) rather than blindly append.
- **Poisoning risk:** because News/Research ingest untrusted content, a prompt-injection can attempt to write false facts (review §3.2). Validate distilled facts before persisting.

---

## 5. Vector Storage

Vector storage backs both **semantic memory** (`facts.embedding`) and the **Knowledge Base** (`kb_chunks.embedding`).

| Aspect | Current (MVP / Phase 1) | Scale path |
|---|---|---|
| Engine | **pgvector**, co-located in Postgres | **Qdrant** at scale |
| Index | `ivfflat` (`vector_cosine_ops`, `lists = 100`) | `hnsw` (better for incremental inserts) → Qdrant |
| Embedding dim | `vector(1536)` placeholder — **set to match the chosen model** | versioned per model |
| Abstraction | Behind `memory/semantic.py` + `memory/embedding.py` | Swap is a config change, not a rewrite |

**Why co-located now:** one Postgres instance covers relational + vector at single-operator scale — minimal infra to start, clean migration path later.

**Scale cautions (from review):**
- `ivfflat` with `lists = 100` is a near-term ceiling for an always-on system ingesting daily. Move to `hnsw` *before* assuming a Qdrant migration is the trigger (review §2.1).
- Embedding spend is unbounded by ingestion rate — **batch, cache, and dedup before embedding** (review §4.5).
- Keep the embedding model/dim **versioned**; changing models means re-embedding, so the dimension and model id belong in config (`memory/embedding.py`).

**Retrieval (RAG):** `knowledge_base/retrieve.py` and `memory/semantic.py` perform similarity search; results are assembled into agent context. KB ingestion is `load → chunk → embed → store` (`knowledge_base/ingest.py`).

---

## 6. Memory Lifecycle

The lifecycle is what turns raw activity into compounding knowledge. It runs continuously as agents work, with a periodic consolidation pass owned by the CEO.

### 6.1 The flow

```
1. CAPTURE     Agent perceives → writes an `episode` (kind=observation),
               using private Working Memory (Redis TTL) as scratch.

2. ACT         Agent reasons (LangGraph), acts via the Policy Engine,
               writes `episode` (kind=action) and (kind=outcome).

3. CONSOLIDATE Periodic REFLECTION job (a CEO sub-task) reads recent
   (REFLECT)   HIGH-importance episodes and distills them into `facts`
               (semantic memory), each linked to its source_episode.
               kind=reflection episodes record the distillation itself.

4. RETRIEVE    On the next task, agents pull relevant `facts` + KB chunks
               by vector similarity to ground their reasoning.

5. CURATE      Knowledge Base receives explicitly-ingested documents
               (agent-ingested or operator-added) via load→chunk→embed→store.

6. GOVERN      Retention/TTL ages out low-value episodes; dedup &
               contradiction-resolution keep `facts` clean; confidence
               decays/updates over time.   ◄── governance gap, review §1.10
```

### 6.2 Stage detail

| Stage | Trigger | Reads | Writes | Notes |
|---|---|---|---|---|
| **Capture** | Agent perception / task step | external sources, working memory | `episodes (observation)` | Working memory is private, TTL'd |
| **Act** | Reasoning loop decision | working + shared memory | `episodes (action/outcome)`, results | Side-effects go through Policy Engine |
| **Consolidate / Reflect** | Periodic CEO sub-task | recent high-`importance` `episodes` | `facts` (embedded), `episodes (reflection)` | The mechanism that makes the system *smarter*, not just larger |
| **Retrieve** | Start of a task / mid-reasoning | `facts`, `kb_chunks` (vector) | — | Similarity search; prefer high-confidence |
| **Curate (KB)** | Agent ingest / operator add | source docs | `kb_documents`, `kb_chunks` | RAG corpus |
| **Govern** | Scheduled maintenance | `episodes`, `facts` | retention/dedup/merge updates | **To be designed** — see review §1.10 |

### 6.3 Lifecycle health metrics

- **Consolidation yield:** useful `facts` produced per reflection run (and per token spent — reflection is recurring cost, review §4.2).
- **Retrieval contribution:** % of runs where retrieved memory measurably improved the outcome.
- **Hygiene:** duplicate-fact rate and contradiction rate (target: down).
- **Growth bound:** episodic table size vs. retention target; embedding spend vs. ingestion rate.

### 6.4 Operational guardrails (consolidated from the architecture review)

- **Incremental consolidation:** reflection must use a watermark over `episodes` (not a full scan) and guard against overlapping runs (review §2.6).
- **Provenance always:** every fact keeps `source_episode`; never persist an unsourced fact.
- **Untrusted-content discipline:** facts distilled from News/Research content are validated before persistence (prompt-injection / memory-poisoning defense, review §3.2).
- **Versioned embeddings:** model + dimension are config; re-embedding is a planned operation.
- **Retention & partitioning:** time-partition append-heavy `episodes`/`messages`; define TTL/archival before volume forces it.

---

*Memory is the difference between a fleet of stateless assistants and a standing organization that learns. Capture verbatim, distill deliberately, retrieve by relevance, and govern actively — that loop is the moat.*

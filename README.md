# STARK — Strategic Task Automation & Reasoning Kernel

A Personal AI Operating System: a standing organization of specialist AI agents directed by a CEO supervisor, backed by shared memory and a knowledge base, with a human-in-the-loop approval gate.

> **Single source of truth:** [`docs/MASTER_SPECIFICATION.md`](./docs/MASTER_SPECIFICATION.md)
> **Build plan:** [`docs/IMPLEMENTATION_PLAN.md`](./docs/IMPLEMENTATION_PLAN.md)
> **Phase 1 spec (current target):** [`docs/MVP_TECHNICAL_SPEC.md`](./docs/MVP_TECHNICAL_SPEC.md)

## Core components

- **CEO Agent** — goal decomposition, dispatch, monitoring, arbitration
- **Shared Memory** — working, episodic, semantic (pgvector), procedural
- **Agent Orchestration** — event bus + blackboard, policy/approval gate
- **Domain Agents** — News, Research, Career, Project Management, Trading, Sports

## Repository layout

```
stark/
├── frontend/         # Next.js 15 + TypeScript + Tailwind + shadcn/ui dashboard
├── backend/          # FastAPI control plane + agents + memory + bus + policy (Python 3.12)
├── infrastructure/   # Docker Compose, Nginx, Postgres init, env templates
└── docs/             # Specifications (master spec, implementation plan, MVP spec)
```

## Tech stack (Phase 1)

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind CSS, shadcn/ui |
| Backend | FastAPI (async), Python 3.12, LangGraph, Pydantic v2, arq, APScheduler |
| Database | PostgreSQL 16 + pgvector |
| Queue / Bus | Redis (Streams + arq + working memory + cache) |
| Observability | Langfuse (self-hosted) + structlog |
| Infrastructure | Docker Compose, Nginx, certbot |

## Quick start (development)

```bash
# 1. Copy env templates and fill in values
cp infrastructure/.env.example infrastructure/.env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local

# 2. Bring up the full stack
cd infrastructure && docker compose up --build

# Dashboard → http://localhost:3000
# API docs  → http://localhost:8000/docs
# Langfuse  → http://localhost:3001
```

## Status

**Phase 1 skeleton.** Folder structure, Docker setup, environment configuration, database migration structure, and API module structure are scaffolded. Business logic is **not** implemented yet — every backend module is a typed stub raising `NotImplementedError`. See [`docs/MVP_TECHNICAL_SPEC.md`](./docs/MVP_TECHNICAL_SPEC.md) for what each module must do.

# STARK Dashboard

Next.js 15 (App Router) + TypeScript + Tailwind + shadcn/ui. The operator's
control surface: activity feed, approvals queue, agent health, knowledge base,
and metrics (MVP §14).

## Screens

| Route | Screen | Purpose |
|---|---|---|
| `/login` | Login | Email/password + TOTP MFA (H-01) |
| `/` | Activity feed | Live agent activity via SSE |
| `/approvals` | Approvals | HITL queue — rationale, frozen payload, approve/reject |
| `/agents` | Agents | Health + recent runs |
| `/knowledge` | Knowledge | KB browse/search (RAG, cited) |
| `/metrics` | Metrics | Cost + throughput; kill-switch control |

## Develop

```bash
npm install
cp .env.example .env.local
npm run dev          # http://localhost:3000
```

API calls to `/api/v1/*` are proxied to the FastAPI control plane via
`next.config.mjs` rewrites.

## Status

Skeleton only — screens render placeholders; the API client and SSE hook are
typed stubs. No business logic. Add shadcn/ui components with
`npx shadcn@latest add <component>`.

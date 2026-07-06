# Database migrations (Alembic)

Schema is owned here — not by `infrastructure/postgres/init` (which only installs
extensions).

## Layout

```
db/migrations/
├── env.py            # async migration environment (targets db.base.Base.metadata)
├── script.py.mako    # migration template
└── versions/         # generated revision files
```

## Workflow

```bash
# Autogenerate a revision from model changes
alembic revision --autogenerate -m "init phase 1 schema"

# Apply
alembic upgrade head

# Roll back one
alembic downgrade -1
```

## Phase 1 migration plan

The first revision must create the 16 Phase-1 tables (MVP §5), the 7 native
enums, all indexes (including `ivfflat` on `facts.embedding` and
`kb_chunks.embedding`), and apply the schema additions in MVP §5.3
(idempotency keys, payload hashes, hash-chained audit columns, cost-ledger
reservation/goal columns). Configure time-based partitioning (`H-13`) for
`messages`, `episodes`, `agent_runs`, `cost_ledger`.

Set `EMBEDDING_DIM` to match the chosen embedding model **before** creating the
vector columns.

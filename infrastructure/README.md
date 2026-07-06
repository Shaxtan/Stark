# Infrastructure

Docker Compose stack, reverse proxy, and database bootstrap for STARK (Phase 1).

## Contents

| Path | Purpose |
|---|---|
| `docker-compose.yml` | Full stack: nginx · dashboard · api · worker · postgres · redis · langfuse |
| `.env.example` | Compose-level environment template → copy to `.env` |
| `nginx/personal-ai-os.conf` | Reverse proxy + TLS + SSE passthrough |
| `nginx/certs/` | TLS certificates (certbot) — not committed |
| `postgres/init/01-extensions.sql` | Creates `vector` + `pgcrypto` on first boot |

## Usage

```bash
cp .env.example .env          # fill in secrets
docker compose up --build     # bring up the substrate (api · postgres · redis · langfuse · nginx · dashboard)
docker compose down           # stop (add -v to wipe volumes)

# worker is gated behind the "agents" profile — it is a scaffold today
# (scripts/run_worker.py raises NotImplementedError). Enable once the agent
# layer (News agent + reflection) is implemented:
docker compose --profile agents up --build
docker compose --profile agents up --scale worker=3   # scale stateless workers
```

## Notes

- **Schema** is owned by Alembic (`backend/db/migrations`), not by `postgres/init`. The init script only installs extensions.
- **Backups** (`H-30`): configure nightly `pg_dump` + WAL/PITR before any production use. A restore drill is a Phase 1 acceptance gate.
- **Secrets**: never bake real values into images. Use `.env` (SOPS-encrypted) or Vault/Infisical referenced by ID.
- **TLS**: uncomment the 443 server block and certbot cert paths in `nginx/personal-ai-os.conf` for production.

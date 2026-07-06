-- ─────────────────────────────────────────────────────────────
-- STARK — Postgres initialization
-- Runs once on first container start (docker-entrypoint-initdb.d).
-- Creates required extensions. Schema itself is managed by Alembic
-- migrations in backend/db/migrations — NOT here.
-- ─────────────────────────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

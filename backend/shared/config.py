"""Application configuration (pydantic-settings).

Loads from environment / .env. This is the single typed entry point for all
runtime configuration. See backend/.env.example for the full variable list.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Deployment
    environment: str = "development"
    log_level: str = "INFO"

    # Datastores
    database_url: str = "postgresql+asyncpg://stark:change-me@postgres:5432/stark"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20
    redis_url: str = "redis://redis:6379/0"
    # arq worker Redis resilience. The arq defaults (conn_timeout=1s, no
    # retry-on-timeout) are too tight for container networking on some hosts
    # (e.g. Docker Desktop on Windows/macOS): an occasional >1s connect latency
    # raises TimeoutError which, un-retried, crashes the worker loop. Widen the
    # connect timeout and retry transient timeouts so the worker rides it out.
    redis_conn_timeout: int = 15
    redis_conn_retries: int = 10

    # Auth (H-01)
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    session_ttl_seconds: int = 3600
    mfa_required_for_approvals: bool = True

    # LLM layer — the active provider is chosen here (config only). Anthropic
    # remains available as a premium provider; development defaults to a free
    # provider (Gemini). ``llm_api_key`` / ``llm_base_url`` / ``llm_model_default``
    # are generic — a new provider needs no new config field.
    llm_provider: str = "gemini"  # gemini | anthropic | groq | (future: openrouter, huggingface, ollama)
    llm_model_default: str = ""  # empty → the active provider's built-in default
    llm_base_url: str = ""  # optional endpoint override (OpenAI-compatible providers)
    llm_api_key: str = ""  # the active provider's API key
    llm_model_cheap: str = "claude-haiku-4-5-20251001"
    # LLM resilience: retry transient failures (429 rate-limit / 5xx / network)
    # with exponential backoff before giving up. Honours a Retry-After header.
    # On free tiers (Gemini) a short backoff usually clears a per-minute 429.
    llm_max_retries: int = 4
    llm_retry_base_delay: float = 2.0  # seconds; doubles each attempt
    llm_retry_max_delay: float = 30.0  # per-attempt cap

    # Embeddings (OpenAI-compatible endpoint — OpenAI, Ollama, LM Studio, TEI, ...)
    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536  # MUST match the pgvector column dimension
    embedding_timeout_seconds: float = 30.0
    # Send the OpenAI-compatible ``dimensions`` request param so a provider whose
    # native width differs from ``embedding_dim`` returns the right size (e.g.
    # Gemini gemini-embedding-001 → 1536). Harmless for OpenAI text-embedding-3-*.
    embedding_send_dimensions: bool = False

    # Execution model
    execution_mode: str = "inline"  # inline | queue (queue routes runs to the arq worker)
    reap_runs_after_minutes: int = 30  # fail RUNNING runs older than this (orphan reaper)

    # Scheduled news ingestion (arq cron on the worker). Runs the News agent
    # through the normal Execution Engine, so each scheduled fetch is a recorded
    # agent_run with policy/cost/events applied. Cadence is minute-of-hour based:
    # the job fires at minute marks range(0, 60, interval).
    news_schedule_enabled: bool = True
    news_fetch_interval_minutes: int = 60  # clamped to [5, 60]
    news_topic: str = ""  # empty → top stories
    news_fetch_limit: int = 10

    # Reflection → knowledge consolidation (arq cron). Distils high-quality
    # reflection episodes into semantic facts. Cadence is minute-of-hour based.
    reflection_enabled: bool = True
    reflection_interval_minutes: int = 15  # clamped to [5, 60]
    reflection_min_importance: int = 7  # only consolidate reflections at/above this

    # Autonomous CEO scheduling (arq cron). Recurring goals become real CEO runs
    # through the Execution Engine. The concrete schedule set lives as a constant
    # in scripts/run_worker.py (CEO_SCHEDULES); this flag turns them on/off.
    ceo_schedule_enabled: bool = True

    # Working memory (Redis TTL scratchpad)
    working_memory_ttl_seconds: int = 3600

    # Cost controls (H-22, H-23)
    daily_cost_cap_usd: float = 10.00
    per_goal_cost_ceiling_usd: float = 2.00

    # Observability
    langfuse_host: str = "http://langfuse:3001"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    # Secrets backend (H-05)
    secrets_backend: str = "env"
    vault_addr: str = ""
    vault_token: str = ""

    # Gmail integration (official Gmail API over OAuth2 — Phase 7). Credentials
    # come from a Google Cloud OAuth client + a one-time consent (scripts/
    # gmail_oauth.py mints the refresh token). When unset, Gmail tools return a
    # structured "not connected" result (never a mock) and gate exactly the same.
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_refresh_token: str = ""
    gmail_sender: str = ""  # the "From" address (defaults to the authorized account)
    gmail_timeout_seconds: float = 30.0

    # Scheduler
    morning_brief_cron: str = "0 7 * * 1-5"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()

"""Worker wiring smoke tests (execution queue, Feature 6).

Infra-free: asserts the arq WorkerSettings are wired (job function registered,
reaper cron present, Redis settings derived from config) so a wiring regression
fails fast without needing Redis/Postgres. The queue end-to-end and reaper
behavior are verified against the live stack.
"""
from __future__ import annotations

from arq.connections import RedisSettings

from agents.core.jobs import reap_orphaned_runs, run_agent_job
from scripts.run_worker import WorkerSettings


def test_worker_registers_run_job():
    assert run_agent_job in WorkerSettings.functions


def test_worker_has_reaper_cron():
    assert len(WorkerSettings.cron_jobs) >= 1


def test_worker_redis_settings_from_config():
    assert isinstance(WorkerSettings.redis_settings, RedisSettings)


def test_reaper_is_callable_directly():
    # The reaper doubles as a direct call (API startup) — ctx defaults to None.
    import inspect

    sig = inspect.signature(reap_orphaned_runs)
    assert sig.parameters["ctx"].default is None

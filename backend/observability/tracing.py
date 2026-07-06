"""Langfuse tracing for agent runs (MVP §15).

Every agent run gets a Langfuse trace whose id is stored on ``agent_runs.trace_id``.
Tracing is **active only when Langfuse keys are configured**; otherwise a no-op
tracer is returned so the execution engine has one uniform code path whether or
not observability is wired. (PII/secret redaction — H-10/H-05 — belongs here
before content reaches a live trace.)
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from shared.config import get_settings


@lru_cache
def get_langfuse() -> Any | None:
    """Return a cached Langfuse client, or ``None`` when keys are not configured."""
    settings = get_settings()
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    try:
        from langfuse import Langfuse
    except Exception:  # pragma: no cover - import guard
        return None
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        host=settings.langfuse_host,
    )


class _NoopTrace:
    """Stand-in trace used when Langfuse is not configured. Safe to call."""

    id: str | None = None

    def span(self, **_kwargs: Any) -> "_NoopTrace":
        return self

    def update(self, **_kwargs: Any) -> None:
        return None

    def end(self, **_kwargs: Any) -> None:
        return None


class RunTracer:
    """Thin wrapper over a Langfuse trace for one agent run.

    Always usable: when Langfuse is off, every method is a no-op and ``trace_id``
    is ``None``.
    """

    def __init__(self, *, name: str, user_id: str | None, metadata: dict[str, Any]) -> None:
        self._client = get_langfuse()
        if self._client is None:
            self._trace: Any = _NoopTrace()
        else:
            self._trace = self._client.trace(name=name, user_id=user_id, metadata=metadata)

    @property
    def trace_id(self) -> str | None:
        return getattr(self._trace, "id", None)

    def span(self, name: str, *, input: Any = None) -> Any:
        """Open a child span (no-op when tracing is off)."""
        try:
            return self._trace.span(name=name, input=input)
        except Exception:  # pragma: no cover - never let tracing break a run
            return _NoopTrace()

    @staticmethod
    def end_span(span: Any, *, output: Any = None) -> None:
        try:
            if span is not None:
                span.end(output=output)
        except Exception:  # pragma: no cover
            pass

    def finish(self, *, output: Any = None, error: str | None = None) -> None:
        try:
            self._trace.update(output=output, metadata={"error": error} if error else None)
        except Exception:  # pragma: no cover
            pass
        if self._client is not None:
            try:
                self._client.flush()
            except Exception:  # pragma: no cover
                pass

"""structlog configuration (MVP §15). Structured JSON logs to stdout.

NOTE: structure only.
"""
from __future__ import annotations


def configure_logging(level: str = "INFO") -> None:
    """Configure structlog processors and stdlib logging bridge."""
    raise NotImplementedError

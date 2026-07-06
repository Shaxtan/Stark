"""Shared integration client — retries, rate limits, secret references (H-05, H-33).

Credentials resolved by secret_ref at call time via shared.secrets — never stored.
A global per-upstream token bucket (ratelimit:{upstream}) prevents collective
quota breaches (H-33).

NOTE: structure only.
"""
from __future__ import annotations

from typing import Any


class BaseIntegration:
    name: str = "base"

    def __init__(self, secret_ref: str) -> None:
        self._secret_ref = secret_ref  # NOT the secret value (H-05)

    async def request(self, method: str, url: str, **kwargs: Any) -> Any:
        """Make a rate-limited, retried request with on-demand secret resolution."""
        raise NotImplementedError

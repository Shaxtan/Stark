"""News source clients (Phase 1). Vault-backed via integrations.base.

NOTE: structure only.
"""
from __future__ import annotations

from typing import Any

from integrations.base import BaseIntegration


class NewsSourceClient(BaseIntegration):
    name = "news_source"

    async def fetch_latest(self, source_id: str) -> list[Any]:
        """Fetch latest items from a configured source."""
        raise NotImplementedError

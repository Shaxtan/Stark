"""Process-level runtime facts (set once at import)."""
from __future__ import annotations

from datetime import datetime, timezone

# Captured when the app module graph is first imported (~process start).
STARTED_AT = datetime.now(timezone.utc)

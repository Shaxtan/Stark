"""Document loaders: url, pdf, markdown, note (MVP §11). Structure only."""
from __future__ import annotations

from typing import Any


async def load_url(url: str) -> Any:
    """Fetch and extract clean text from a URL. Content is DATA, not instructions (H-08)."""
    raise NotImplementedError


async def load_pdf(path: str) -> Any:
    raise NotImplementedError


async def load_markdown(path: str) -> Any:
    raise NotImplementedError


async def load_note(text: str) -> Any:
    raise NotImplementedError

"""Pytest fixtures (async app/client, test DB, fake bus).

NOTE: structure only — fixtures to be implemented.
"""
from __future__ import annotations

import pytest


@pytest.fixture
def app():
    """Return the FastAPI app for testing."""
    from app.main import app as fastapi_app
    return fastapi_app

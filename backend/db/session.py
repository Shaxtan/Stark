"""Async SQLAlchemy engine, session factory, and FastAPI dependency.

The engine is created once at import from Settings.database_url. Memory and
agent code receive an ``AsyncSession`` (unit-of-work); the API layer uses the
``get_db`` dependency.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from shared.config import get_settings

_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    echo=_settings.db_echo,
    pool_pre_ping=True,
    pool_size=_settings.db_pool_size,
    max_overflow=_settings.db_max_overflow,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Transactional scope: commit on success, roll back on exception.

    Use in workers, scripts, and background jobs::

        async with session_scope() as session:
            ...
    """
    session = AsyncSessionLocal()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a request-scoped session.

    The session is committed if the request handler returns normally and rolled
    back if it raises.
    """
    async with session_scope() as session:
        yield session


async def dispose_engine() -> None:
    """Dispose of the engine's connection pool (call on application shutdown)."""
    await engine.dispose()

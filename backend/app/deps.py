"""Shared FastAPI dependencies: DB session, current user, RBAC, bus.

Auth resolves a session from either an ``Authorization: Bearer <jwt>`` header
(used by Swagger / service calls) or the HttpOnly ``stark_session`` cookie
(used by the dashboard).
"""
from __future__ import annotations

import uuid
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.security import SESSION_COOKIE, decode_access_token
from db.models import User
from db.session import get_db

_UNAUTH = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def _extract_token(request: Request) -> str | None:
    """Pull the JWT from the Authorization header, falling back to the cookie."""
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(SESSION_COOKIE)


async def get_current_user(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """Resolve the authenticated user from the session token (H-01)."""
    token = _extract_token(request)
    if not token:
        raise _UNAUTH
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if user is None:
        raise _UNAUTH
    return user


def require_role(*roles: str):
    """Dependency factory: require the current user to hold one of ``roles``."""

    async def _checker(
        user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if roles and user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role",
            )
        return user

    return _checker


async def get_bus() -> Any:
    """Return the Redis Streams bus client (see bus/client.py). Phase-3 wiring."""
    raise NotImplementedError


# Convenience aliases
DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Bus = Annotated[Any, Depends(get_bus)]

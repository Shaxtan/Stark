"""Opportunities router — the Career-domain opportunity tracker API.

Repository → Service → Router, auth-gated like every other resource. Reads are
open to any authenticated user; writes go through the service (validation +
dedupe + commit).
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.deps import CurrentUser, DbSession
from app.schemas import (
    OpportunityCreate,
    OpportunityOut,
    OpportunityStatusUpdate,
    OpportunityUpdate,
)
from app.services.opportunities import OpportunityService

router = APIRouter()


@router.get("", response_model=list[OpportunityOut])
async def list_opportunities(
    _user: CurrentUser,
    db: DbSession,
    status: str | None = None,
    min_score: float | None = None,
    q: str | None = None,
    limit: int = 50,
) -> list[OpportunityOut]:
    """List opportunities (filter by status / min relevance) or full-text search via ``q``."""
    svc = OpportunityService(db)
    if q:
        return await svc.search(q, limit=limit)
    return await svc.list_opportunities(status=status, min_score=min_score, limit=limit)


@router.post("", response_model=OpportunityOut, status_code=status.HTTP_201_CREATED)
async def create_opportunity(
    body: OpportunityCreate, _user: CurrentUser, db: DbSession
) -> OpportunityOut:
    return await OpportunityService(db).create(body)


@router.get("/{opportunity_id}", response_model=OpportunityOut)
async def get_opportunity(
    opportunity_id: uuid.UUID, _user: CurrentUser, db: DbSession
) -> OpportunityOut:
    return await OpportunityService(db).get(opportunity_id)


@router.patch("/{opportunity_id}", response_model=OpportunityOut)
async def update_opportunity(
    opportunity_id: uuid.UUID, body: OpportunityUpdate, _user: CurrentUser, db: DbSession
) -> OpportunityOut:
    return await OpportunityService(db).update(opportunity_id, body)


@router.patch("/{opportunity_id}/status", response_model=OpportunityOut)
async def update_opportunity_status(
    opportunity_id: uuid.UUID, body: OpportunityStatusUpdate, _user: CurrentUser, db: DbSession
) -> OpportunityOut:
    return await OpportunityService(db).update_status(opportunity_id, body)

"""OpportunityService — business logic for the opportunities API.

Composes the opportunity repository, validates the evolving status funnel and the
relevance score, dedupes on canonical URL, maps ORM rows to schemas, and owns the
request-scoped transaction (commits on writes). The Career agent's tools reuse the
same repository directly, so query logic lives in exactly one place.
"""
from __future__ import annotations

import uuid

from fastapi import HTTPException, status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import opportunities as repo
from app.schemas import (
    OpportunityCreate,
    OpportunityOut,
    OpportunityStatusUpdate,
    OpportunityUpdate,
)
from db.models import Opportunity
from shared.schemas import OpportunityStatus

_VALID_STATUSES = {s.value for s in OpportunityStatus}


def validate_status(value: str) -> str:
    """Return a normalised, valid status or raise 422. Shared validation point."""
    normalised = (value or "").strip().lower()
    if normalised not in _VALID_STATUSES:
        raise HTTPException(
            http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"invalid status {value!r}; expected one of {sorted(_VALID_STATUSES)}",
        )
    return normalised


def validate_score(value: float | None) -> float | None:
    if value is None:
        return None
    if not 0.0 <= value <= 1.0:
        raise HTTPException(
            http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            "relevance_score must be between 0.0 and 1.0",
        )
    return value


class OpportunityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_opportunities(
        self, *, status: str | None = None, min_score: float | None = None, limit: int = 50
    ) -> list[OpportunityOut]:
        if status is not None:
            status = validate_status(status)
        rows = await repo.list_opportunities(
            self.session, status=status, min_score=min_score, limit=limit
        )
        return [OpportunityOut.model_validate(o) for o in rows]

    async def search(self, query: str, *, limit: int = 25) -> list[OpportunityOut]:
        rows = await repo.search_opportunities(self.session, query, limit=limit)
        return [OpportunityOut.model_validate(o) for o in rows]

    async def get(self, opp_id: uuid.UUID) -> OpportunityOut:
        return OpportunityOut.model_validate(await self._require(opp_id))

    async def create(self, data: OpportunityCreate) -> OpportunityOut:
        status = validate_status(data.status)
        validate_score(data.relevance_score)
        # Idempotent on canonical URL: re-saving a known posting returns it.
        if data.url:
            existing = await repo.get_by_url(self.session, data.url)
            if existing is not None:
                return OpportunityOut.model_validate(existing)
        payload = data.model_dump()
        payload["status"] = status  # normalised
        opp = await repo.create_opportunity(self.session, **payload)
        return await self._commit_and_serialize(opp)

    async def update(self, opp_id: uuid.UUID, data: OpportunityUpdate) -> OpportunityOut:
        opp = await self._require(opp_id)
        fields = data.model_dump(exclude_unset=True)
        if "status" in fields and fields["status"] is not None:
            fields["status"] = validate_status(fields["status"])
        if "relevance_score" in fields:
            validate_score(fields["relevance_score"])
        await repo.update_opportunity(self.session, opp, **fields)
        return await self._commit_and_serialize(opp)

    async def update_status(
        self, opp_id: uuid.UUID, data: OpportunityStatusUpdate
    ) -> OpportunityOut:
        opp = await self._require(opp_id)
        await repo.update_opportunity(self.session, opp, status=validate_status(data.status))
        return await self._commit_and_serialize(opp)

    async def _commit_and_serialize(self, opp: Opportunity) -> OpportunityOut:
        """Commit, then refresh within the async context before serialising.

        ``updated_at`` (``onupdate=func.now()``) is server-generated and gets
        expired after an UPDATE flush; refreshing reloads it here so Pydantic's
        ``model_validate`` never triggers a lazy load in the sync layer (which
        would raise MissingGreenlet under async SQLAlchemy).
        """
        await self.session.commit()
        await self.session.refresh(opp)
        return OpportunityOut.model_validate(opp)

    async def _require(self, opp_id: uuid.UUID) -> Opportunity:
        opp = await repo.get_opportunity(self.session, opp_id)
        if opp is None:
            raise HTTPException(http_status.HTTP_404_NOT_FOUND, "opportunity not found")
        return opp

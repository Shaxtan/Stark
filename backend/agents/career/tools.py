"""Career agent tools — read-only lookups over the operator's existing memory.

These four tools are the entire M0 capability surface. They are **read-only**
(``side_effecting=False``), so the Policy Engine auto-allows them and they incur
no gated-action overhead. Crucially, **they reuse the platform's existing stores
and never create or duplicate data**:

* ``resume_lookup``   → the operator's résumé from the Knowledge Base
                        (``kb_documents`` / ``kb_chunks`` where ``doc_type='resume'``).
* ``skills_lookup``   → skills from semantic memory (``facts`` where ``subject='skill'``).
* ``profile_lookup``  → profile facts (``facts`` where ``subject='profile'``)
                        plus active career ``goals``.
* ``memory_lookup``   → episodic recall (this agent's ``episodes``) plus, when an
                        embedding endpoint is configured, semantic ``facts`` —
                        delegating to the existing ``EpisodicMemory`` /
                        ``SemanticMemory`` modules (no new retrieval logic).

All four register into the single shared registry via the platform's ``@tool``
decorator, so the Career agent draws them through the normal tool registry like
any other agent. They never raise — a failure becomes a structured error dict so
one bad lookup degrades a step, not the run (matching the platform convention).
"""
from __future__ import annotations

import uuid
from typing import Any

from agents.core.tooling import ToolContext, tool

# Subject tags used to store career knowledge inside the shared ``facts`` table.
_SKILL_SUBJECT = "skill"
_PROFILE_SUBJECT = "profile"
_RESUME_DOC_TYPE = "resume"

# Common résumé section headings (lower-cased), used by deterministic parsing.
_KNOWN_SECTIONS = frozenset(
    {
        "summary", "objective", "profile", "about", "experience", "work experience",
        "employment", "professional experience", "skills", "technical skills",
        "core competencies", "education", "projects", "certifications",
        "certification", "awards", "publications", "achievements", "interests",
        "languages", "contact", "references", "volunteer",
    }
)


async def _load_resume(ctx: ToolContext) -> tuple[Any, str]:
    """Fetch the most recent résumé document + its joined chunk text.

    Shared by ``resume_lookup`` and ``resume_sections`` so the storage detail
    (résumé lives in ``kb_documents``/``kb_chunks`` with ``doc_type='resume'``)
    is expressed once. Returns ``(doc_or_None, text)``.
    """
    from sqlalchemy import select

    from db.models import KBChunk, KBDocument

    doc = (
        await ctx.session.execute(
            select(KBDocument)
            .where(KBDocument.doc_type == _RESUME_DOC_TYPE)
            .order_by(KBDocument.created_at.desc())
            .limit(1)
        )
    ).scalars().first()
    if doc is None:
        return None, ""
    chunks = (
        await ctx.session.execute(
            select(KBChunk)
            .where(KBChunk.document_id == doc.id)
            .order_by(KBChunk.chunk_index)
        )
    ).scalars().all()
    return doc, "\n".join(c.content for c in chunks)


async def _load_skill_facts(ctx: ToolContext, *, limit: int = 500) -> list[Any]:
    """Fetch the operator's skill facts (``facts`` where ``subject='skill'``).

    Shared by ``skills_lookup`` and ``skill_match`` so the storage detail lives in
    one place (no duplicate query logic).
    """
    from sqlalchemy import select

    from db.models import Fact

    return list(
        (
            await ctx.session.execute(
                select(Fact)
                .where(Fact.subject == _SKILL_SUBJECT)
                .order_by(Fact.confidence.desc())
                .limit(limit)
            )
        ).scalars().all()
    )


def _split_sections(text: str) -> dict[str, str]:
    """Split résumé text into ``{section_name: body}`` using heading heuristics.

    Deterministic (no LLM): a line is treated as a heading when it is a short
    ``Title:`` style label (≤3 capitalised words before a colon) or a standalone
    known section keyword. Lines before the first heading collect under
    ``"header"`` (name/title block).
    """
    import re

    heading_inline = re.compile(r"^([A-Z][A-Za-z]+(?:\s[A-Za-z&]+){0,2})\s*:\s*(.*)$")
    sections: dict[str, list[str]] = {}
    current = "header"
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = heading_inline.match(line)
        bare = line.rstrip(":").strip().lower()
        if m:
            current = m.group(1).strip().lower()
            sections.setdefault(current, [])
            if m.group(2).strip():
                sections[current].append(m.group(2).strip())
            continue
        if bare in _KNOWN_SECTIONS and len(line) <= 40:
            current = bare
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {name: "\n".join(lines).strip() for name, lines in sections.items() if lines}


@tool(
    name="resume_lookup",
    description=(
        "Retrieve the operator's résumé text from the knowledge base. Use this "
        "first when asked to review the résumé or to ground any career advice in "
        "the operator's actual experience. Returns the résumé content, or "
        "found=false when no résumé has been stored yet."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "max_chars": {
                "type": "integer",
                "default": 8000,
                "description": "Truncate the returned résumé text to this many characters.",
            }
        },
    },
)
async def resume_lookup(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    max_chars = max(500, min(int(args.get("max_chars", 8000) or 8000), 20000))
    doc, content = await _load_resume(ctx)
    if doc is None:
        return {
            "found": False,
            "message": "No résumé found in the knowledge base (doc_type='resume').",
        }
    return {
        "found": True,
        "title": doc.title,
        "source": doc.source,
        "content": content[:max_chars],
    }


@tool(
    name="resume_sections",
    description=(
        "Parse the operator's résumé into labelled sections (e.g. summary, "
        "experience, skills, education) for a structured, section-by-section "
        "review. Pass an optional 'section' name to return just that section. "
        "Use this for résumé intelligence: assess each section's strengths, gaps, "
        "impact/quantification, and ATS keyword coverage."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "section": {
                "type": "string",
                "description": "Optional: return only this section (case-insensitive).",
            }
        },
    },
)
async def resume_sections(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    doc, content = await _load_resume(ctx)
    if doc is None:
        return {
            "found": False,
            "message": "No résumé found in the knowledge base (doc_type='resume').",
        }
    sections = _split_sections(content)
    wanted = str(args.get("section") or "").strip().lower()
    if wanted:
        body = sections.get(wanted)
        if body is None:
            return {
                "found": True,
                "section": wanted,
                "present": False,
                "available_sections": sorted(sections),
            }
        return {"found": True, "section": wanted, "present": True, "content": body}
    return {
        "found": True,
        "section_names": sorted(sections),
        "section_count": len(sections),
        "sections": sections,
    }


@tool(
    name="skills_lookup",
    description=(
        "List the operator's known skills from semantic memory. Use to assess "
        "strengths and to reason about missing skills for a target role. Returns "
        "skills with their confidence (0-1)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "limit": {"type": "integer", "default": 100},
        },
    },
)
async def skills_lookup(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    limit = max(1, min(int(args.get("limit", 100) or 100), 500))
    rows = await _load_skill_facts(ctx, limit=limit)
    return {
        "skills": [
            {"skill": f.content, "confidence": round(float(f.confidence), 2)} for f in rows
        ],
        "count": len(rows),
    }


def _compute_gap(required: list[str], skill_texts: list[str]) -> dict[str, Any]:
    """Pure, deterministic skill set-difference (no LLM).

    A required skill counts as 'have' when it appears (case-insensitive) in any of
    the operator's *curated* skills; otherwise it is 'missing'. We match only
    against curated skills, never free-text résumé prose: a résumé can mention a
    skill in a negative context (e.g. "Notably absent: Kubernetes"), which naive
    text matching would wrongly count as present. Skills demonstrated in the
    résumé but not curated are left to the agent's qualitative review
    (``resume_sections``) rather than asserted here.
    """
    import re

    haystack = " \n ".join(skill_texts).lower()
    have: list[str] = []
    missing: list[str] = []
    for item in required:
        name = item.strip()
        if not name:
            continue
        # Word-boundary match so "Java" does not match "JavaScript".
        present = re.search(rf"\b{re.escape(name.lower())}\b", haystack) is not None
        (have if present else missing).append(name)
    total = len(have) + len(missing)
    coverage = round(100.0 * len(have) / total, 1) if total else 0.0
    return {
        "have": have,
        "missing": missing,
        "coverage_pct": coverage,
        "required_count": total,
    }


@tool(
    name="skill_match",
    description=(
        "Skill-gap helper: given the required skills for a target role, compute "
        "which the operator already has versus is missing, matching against their "
        "curated skills. Deterministic — YOU supply 'required_skills' (infer them "
        "for the target role), then use have/missing/coverage to ground an honest "
        "skill-gap analysis and prioritised learning recommendations. Note: a skill "
        "the operator demonstrates in their résumé but has not curated will show as "
        "missing here — cross-check with resume_sections before concluding."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "required_skills": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Skills the target role requires.",
            },
            "target_role": {"type": "string", "description": "Optional role label for context."},
        },
        "required": ["required_skills"],
    },
)
async def skill_match(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    required = [str(x) for x in (args.get("required_skills") or []) if str(x).strip()]
    if not required:
        return {"error": "required_skills is required (a non-empty list of skills for the role)"}
    facts = await _load_skill_facts(ctx)
    gap = _compute_gap(required, [f.content for f in facts])
    gap["target_role"] = str(args.get("target_role") or "").strip() or None
    gap["matched_against"] = "curated_skills"
    return gap


@tool(
    name="profile_lookup",
    description=(
        "Retrieve the operator's career profile (background facts) and their "
        "active career goals. Use to understand who the operator is and what they "
        "are aiming for before recommending roles or next steps."
    ),
    input_schema={"type": "object", "properties": {}},
)
async def profile_lookup(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from sqlalchemy import select

    from db.models import Fact, Goal
    from shared.schemas import GoalStatus

    profile_rows = (
        await ctx.session.execute(
            select(Fact).where(Fact.subject == _PROFILE_SUBJECT).order_by(Fact.created_at.desc())
        )
    ).scalars().all()
    active = (GoalStatus.OPEN.value, GoalStatus.PLANNING.value, GoalStatus.IN_PROGRESS.value)
    goal_rows = (
        await ctx.session.execute(
            select(Goal)
            .where(Goal.status.in_(active))
            .order_by(Goal.priority.asc(), Goal.created_at.desc())
        )
    ).scalars().all()
    return {
        "profile": [f.content for f in profile_rows],
        "goals": [
            {
                "title": g.title,
                "description": g.description,
                "status": g.status.value,
                "priority": g.priority,
            }
            for g in goal_rows
        ],
        "count_profile": len(profile_rows),
        "count_goals": len(goal_rows),
    }


@tool(
    name="memory_lookup",
    description=(
        "Recall relevant memory for a query: this agent's recent episodes, plus "
        "semantically-related long-term facts when an embedding endpoint is "
        "configured. Use to remember prior career conversations and distilled "
        "knowledge before answering."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "limit": {"type": "integer", "default": 10},
        },
    },
)
async def memory_lookup(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from memory import EpisodicMemory
    from shared.config import get_settings

    query = str(args.get("query") or args.get("question") or "").strip()
    limit = max(1, min(int(args.get("limit", 10) or 10), 50))

    episodes = await EpisodicMemory(ctx.session).recent(agent_id=ctx.agent_id, limit=limit)
    out: dict[str, Any] = {
        "episodes": [
            {
                "kind": e.kind,
                "content": e.content,
                "importance": e.importance,
                "created_at": e.created_at.isoformat(),
            }
            for e in episodes
        ],
        "facts": [],
        "semantic_available": False,
    }

    # Semantic recall reuses the existing SemanticMemory module and degrades
    # gracefully when no embedding endpoint is configured (mirrors recall_facts).
    if query and get_settings().embedding_api_key:
        try:
            from memory import SemanticMemory, get_embedding_client

            hits = await SemanticMemory(ctx.session, get_embedding_client()).retrieve(
                query, k=min(limit, 10)
            )
            out["facts"] = [
                {"content": h.fact.content, "subject": h.fact.subject, "score": round(h.score, 3)}
                for h in hits
            ]
            out["semantic_available"] = True
        except Exception as exc:  # embedder/network failure must not crash the run
            out["semantic_reason"] = f"semantic search failed: {exc}"
    elif not get_settings().embedding_api_key:
        out["semantic_reason"] = "semantic memory not configured (no embedding key)"

    return out


# ── Opportunity tracking (Phase 4 M4) ────────────────────────────────────────
# These tools reuse the opportunity repository (the same data-access the HTTP API
# uses, via Repository → Service → Router) rather than re-implementing queries —
# the repo is lazy-imported inside each tool so registration stays import-cycle
# safe and matches the platform's lazy-import tool style. All are internal
# reads/writes (not external-facing), so they are AUTO under the Policy Engine
# like `remember`; sending applications externally remains a later, gated milestone.

def _clamp_score(value: Any) -> float | None:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(score, 1.0))


def _coerce_status(value: Any) -> str:
    from shared.schemas import OpportunityStatus

    candidate = str(value or "").strip().lower()
    valid = {s.value for s in OpportunityStatus}
    return candidate if candidate in valid else OpportunityStatus.DISCOVERED.value


def _opp_brief(o: Any) -> dict[str, Any]:
    return {
        "id": str(o.id),
        "title": o.title,
        "company": o.company,
        "status": o.status,
        "relevance_score": o.relevance_score,
        "url": o.url,
    }


def _opp_full(o: Any) -> dict[str, Any]:
    return {
        **_opp_brief(o),
        "location": o.location,
        "source": o.source,
        "description": o.description,
        "notes": o.notes,
        "details": o.details,
        "created_at": o.created_at.isoformat(),
        "updated_at": o.updated_at.isoformat(),
    }


@tool(
    name="save_opportunity",
    description=(
        "Save (track) a job/career opportunity for the operator. Provide at least "
        "a title; company, location, source, url, description, status, "
        "relevance_score (0-1, scored against the operator's profile), and notes "
        "are optional. Idempotent on url — re-saving a known posting returns the "
        "existing record. Use after discussing or discovering a role."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "company": {"type": "string"},
            "location": {"type": "string"},
            "source": {"type": "string"},
            "url": {"type": "string"},
            "description": {"type": "string"},
            "status": {"type": "string", "description": "Funnel stage; defaults to 'discovered'."},
            "relevance_score": {"type": "number", "description": "0.0-1.0 fit vs the operator."},
            "notes": {"type": "string"},
        },
        "required": ["title"],
    },
)
async def save_opportunity(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import opportunities as opps_repo

    title = str(args.get("title") or "").strip()
    if not title:
        return {"error": "title is required"}
    url = str(args.get("url") or "").strip() or None
    if url:
        existing = await opps_repo.get_by_url(ctx.session, url)
        if existing is not None:
            return {"saved": False, "already_tracked": True, **_opp_brief(existing)}
    opp = await opps_repo.create_opportunity(
        ctx.session,
        title=title,
        company=str(args.get("company") or "").strip() or None,
        location=str(args.get("location") or "").strip() or None,
        source=str(args.get("source") or "").strip() or None,
        url=url,
        description=str(args.get("description") or "").strip() or None,
        status=_coerce_status(args.get("status")),
        relevance_score=_clamp_score(args.get("relevance_score")),
        notes=str(args.get("notes") or "").strip() or None,
    )
    return {"saved": True, **_opp_brief(opp)}


@tool(
    name="list_opportunities",
    description=(
        "List tracked opportunities, optionally filtered by status or minimum "
        "relevance, ranked by relevance then recency. Use to review the pipeline "
        "or surface the best-fit roles."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "status": {"type": "string"},
            "min_relevance": {"type": "number"},
            "limit": {"type": "integer", "default": 20},
        },
    },
)
async def list_opportunities(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import opportunities as opps_repo

    limit = max(1, min(int(args.get("limit", 20) or 20), 100))
    status = str(args.get("status") or "").strip().lower() or None
    raw_min = args.get("min_relevance")
    min_rel = _clamp_score(raw_min) if raw_min is not None else None
    rows = await opps_repo.list_opportunities(
        ctx.session, status=status, min_score=min_rel, limit=limit
    )
    return {"opportunities": [_opp_brief(o) for o in rows], "count": len(rows)}


@tool(
    name="search_opportunities",
    description=(
        "Search tracked opportunities by free text over title, company, and "
        "description. Use to find a specific role or all roles at a company."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "limit": {"type": "integer", "default": 20},
        },
        "required": ["query"],
    },
)
async def search_opportunities(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import opportunities as opps_repo

    query = str(args.get("query") or "").strip()
    if not query:
        return {"opportunities": [], "count": 0}
    limit = max(1, min(int(args.get("limit", 20) or 20), 100))
    rows = await opps_repo.search_opportunities(ctx.session, query, limit=limit)
    return {"opportunities": [_opp_brief(o) for o in rows], "count": len(rows)}


@tool(
    name="get_opportunity",
    description="Retrieve one tracked opportunity in full detail by its id.",
    input_schema={
        "type": "object",
        "properties": {"opportunity_id": {"type": "string"}},
        "required": ["opportunity_id"],
    },
)
async def get_opportunity(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import opportunities as opps_repo

    try:
        oid = uuid.UUID(str(args.get("opportunity_id")))
    except (TypeError, ValueError):
        return {"error": "a valid opportunity_id (uuid) is required"}
    opp = await opps_repo.get_opportunity(ctx.session, oid)
    if opp is None:
        return {"found": False}
    return {"found": True, **_opp_full(opp)}


@tool(
    name="update_opportunity_status",
    description=(
        "Advance a tracked opportunity to a new funnel stage: discovered, "
        "interested, applied, interviewing, offer, rejected, or closed. Use as the "
        "operator progresses through a role."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "opportunity_id": {"type": "string"},
            "status": {"type": "string"},
        },
        "required": ["opportunity_id", "status"],
    },
)
async def update_opportunity_status(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import opportunities as opps_repo
    from shared.schemas import OpportunityStatus

    try:
        oid = uuid.UUID(str(args.get("opportunity_id")))
    except (TypeError, ValueError):
        return {"error": "a valid opportunity_id (uuid) is required"}
    requested = str(args.get("status") or "").strip().lower()
    if requested not in {s.value for s in OpportunityStatus}:
        return {"error": f"invalid status; expected one of {[s.value for s in OpportunityStatus]}"}
    opp = await opps_repo.get_opportunity(ctx.session, oid)
    if opp is None:
        return {"found": False}
    await opps_repo.update_opportunity(ctx.session, opp, status=requested)
    return {"updated": True, **_opp_brief(opp)}


# ── Application actions & history (Phase 7) — reuse opportunities.details ─────
# No new storage: application drafts, sent-status, and company interactions live
# in the opportunity's ``details`` JSONB (the M4 forward-growth seam). The Career
# agent composes the email text itself; sending goes through gmail_send (which
# the Policy Engine gates). These tools only read/write the tracker (AUTO).
def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


async def _load_opp(ctx: ToolContext, opportunity_id: Any):  # type: ignore[no-untyped-def]
    from app.repositories import opportunities as opps_repo

    try:
        oid = uuid.UUID(str(opportunity_id))
    except (TypeError, ValueError):
        return None, None
    return await opps_repo.get_opportunity(ctx.session, oid), opps_repo


@tool(
    name="save_application_email",
    description=(
        "Save a job-application or follow-up email you composed to an opportunity's "
        "history (does NOT send — use gmail_send for that, which needs approval). "
        "kind is 'application' or 'followup'. Reuses the opportunity tracker."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "opportunity_id": {"type": "string"},
            "to": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
            "kind": {"type": "string", "default": "application"},
        },
        "required": ["opportunity_id", "subject", "body"],
    },
)
async def save_application_email(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    opp, repo = await _load_opp(ctx, args.get("opportunity_id"))
    if opp is None:
        return {"found": False}
    details = dict(opp.details or {})
    apps = list(details.get("applications") or [])
    entry = {
        "kind": str(args.get("kind") or "application"),
        "to": str(args.get("to") or "").strip() or None,
        "subject": str(args.get("subject") or "").strip(),
        "body": str(args.get("body") or ""),
        "status": "drafted",
        "at": _now_iso(),
    }
    apps.append(entry)
    details["applications"] = apps
    await repo.update_opportunity(ctx.session, opp, details=details)
    return {"saved": True, "application_index": len(apps) - 1, "count": len(apps)}


@tool(
    name="mark_application_sent",
    description=(
        "Mark the most recent drafted application email for an opportunity as sent "
        "(after gmail_send was approved) and advance the opportunity to 'applied'. "
        "Optionally record the sent message id."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "opportunity_id": {"type": "string"},
            "message_id": {"type": "string"},
        },
        "required": ["opportunity_id"],
    },
)
async def mark_application_sent(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    opp, repo = await _load_opp(ctx, args.get("opportunity_id"))
    if opp is None:
        return {"found": False}
    details = dict(opp.details or {})
    apps = list(details.get("applications") or [])
    idx = next((i for i in range(len(apps) - 1, -1, -1) if apps[i].get("status") == "drafted"), None)
    if idx is None:
        return {"updated": False, "reason": "no drafted application to mark sent"}
    apps[idx] = {**apps[idx], "status": "sent", "sent_at": _now_iso(),
                 "message_id": str(args.get("message_id") or "") or None}
    details["applications"] = apps
    new_status = opp.status if opp.status in ("interviewing", "offer") else "applied"
    await repo.update_opportunity(ctx.session, opp, details=details, status=new_status)
    return {"updated": True, "status": new_status, "application_index": idx}


@tool(
    name="record_company_interaction",
    description=(
        "Remember a company interaction (call, email, interview, recruiter note) for "
        "an opportunity, so future runs recall the relationship. Reuses the tracker."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "opportunity_id": {"type": "string"},
            "note": {"type": "string"},
            "channel": {"type": "string", "default": "note"},
        },
        "required": ["opportunity_id", "note"],
    },
)
async def record_company_interaction(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    opp, repo = await _load_opp(ctx, args.get("opportunity_id"))
    if opp is None:
        return {"found": False}
    note = str(args.get("note") or "").strip()
    if not note:
        return {"error": "note is required"}
    details = dict(opp.details or {})
    interactions = list(details.get("interactions") or [])
    interactions.append({"channel": str(args.get("channel") or "note"), "note": note, "at": _now_iso()})
    details["interactions"] = interactions
    await repo.update_opportunity(ctx.session, opp, details=details)
    return {"recorded": True, "count": len(interactions)}


@tool(
    name="list_application_history",
    description=(
        "List the application emails and company interactions recorded for an "
        "opportunity (or a summary across all opportunities when no id is given)."
    ),
    input_schema={
        "type": "object",
        "properties": {"opportunity_id": {"type": "string"}},
    },
)
async def list_application_history(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import opportunities as opps_repo

    if args.get("opportunity_id"):
        opp, _ = await _load_opp(ctx, args.get("opportunity_id"))
        if opp is None:
            return {"found": False}
        details = opp.details or {}
        return {
            "opportunity": _opp_brief(opp),
            "applications": details.get("applications") or [],
            "interactions": details.get("interactions") or [],
        }
    # Summary across the pipeline.
    opps = await opps_repo.list_opportunities(ctx.session, limit=100)
    summary = [
        {**_opp_brief(o),
         "applications": len((o.details or {}).get("applications") or []),
         "interactions": len((o.details or {}).get("interactions") or [])}
        for o in opps
        if (o.details or {}).get("applications") or (o.details or {}).get("interactions")
    ]
    return {"opportunities": summary, "count": len(summary)}

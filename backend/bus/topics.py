"""Bus topic and stream-key constants (MVP §9.2).

A topic *is* the Redis Stream key. Phase-1 active set plus helpers for
per-agent / per-domain routing, the CEO monitoring fan-in stream, dead-letter
streams, and consumer-group naming.
"""
from __future__ import annotations

# Directed commands → a specific agent
TASKS_CEO = "tasks.ceo"
TASKS_NEWS = "tasks.news"

# Blackboard broadcasts
EVENTS_NEWS = "events.news"

# CEO monitoring fan-in — every `event` envelope is mirrored here so the CEO can
# observe all domain events from a single stream (MVP §10 monitoring).
EVENTS_ALL = "events.all"

# CEO coordination
CEO_DIRECTIVES = "ceo.directives"

# HITL approval flow
APPROVALS_PENDING = "approvals.pending"
APPROVALS_DECIDED = "approvals.decided"

# Heartbeats + kill switch
SYSTEM_HEALTH = "system.health"

# Prefix for dead-letter streams.
DLQ_PREFIX = "dlq"


def tasks_topic(agent_name: str) -> str:
    """Directed-command topic for an agent (e.g. 'tasks.news')."""
    return f"tasks.{agent_name}"


def events_topic(domain: str) -> str:
    """Blackboard topic for a domain (e.g. 'events.market')."""
    return f"events.{domain}"


def dlq_key(topic: str) -> str:
    """Dead-letter stream key for a topic (e.g. 'dlq.tasks.news')."""
    return f"{DLQ_PREFIX}.{topic}"


def is_dlq(stream: str) -> bool:
    """True if a stream key is a dead-letter stream."""
    return stream.startswith(f"{DLQ_PREFIX}.")


def consumer_group(name: str) -> str:
    """Canonical consumer-group name for a subscriber (e.g. 'cg.ceo')."""
    return f"cg.{name}"

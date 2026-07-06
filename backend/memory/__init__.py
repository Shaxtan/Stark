"""Layered memory system (MVP §8).

Tiers:
    WorkingMemory    — Redis TTL scratchpad, private to a task
    EpisodicMemory   — verbatim timeline (`episodes`)
    SemanticMemory   — distilled, embedded facts (`facts`, pgvector)
    ProceduralMemory — versioned playbooks (`playbooks`)

Embeddings are provided by an injectable EmbeddingClient.
"""
from __future__ import annotations

from memory.embedding import (
    EmbeddingClient,
    EmbeddingError,
    OpenAICompatibleEmbeddingClient,
    get_embedding_client,
)
from memory.episodic import EpisodicMemory
from memory.procedural import ProceduralMemory
from memory.semantic import FactHit, SemanticMemory
from memory.working import WorkingMemory

__all__ = [
    "WorkingMemory",
    "EpisodicMemory",
    "SemanticMemory",
    "ProceduralMemory",
    "FactHit",
    "EmbeddingClient",
    "EmbeddingError",
    "OpenAICompatibleEmbeddingClient",
    "get_embedding_client",
]

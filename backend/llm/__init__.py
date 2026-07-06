"""STARK LLM layer.

The clean abstraction boundary between the platform and any LLM provider. Import
the manager and the provider-neutral types from here; never import a concrete
provider module directly.

    from llm import get_llm_manager, Message, ToolDefinition

Anthropic Claude is the only provider wired today, behind ``LLMProvider`` and
reached through ``LLMManager``. Additional providers plug in at
``llm.manager.LLMManager`` without touching any caller.
"""
from __future__ import annotations

from llm.base import (
    AgentTurnResult,
    ChatResult,
    EmbeddingResult,
    LLMProvider,
    Message,
    ProviderError,
    ProviderNotSupported,
    ProviderUnavailable,
    StreamChunk,
    ToolCall,
    ToolDefinition,
    ToolExecutor,
    ToolInvocation,
    ToolResult,
    Usage,
)
from llm.catalog import MODEL_CATALOG, ModelInfo, estimate_cost, get_model
from llm.manager import LLMManager, get_llm_manager

__all__ = [
    "get_llm_manager",
    "LLMManager",
    "LLMProvider",
    "Message",
    "ToolCall",
    "ToolDefinition",
    "ToolResult",
    "ToolExecutor",
    "ToolInvocation",
    "AgentTurnResult",
    "ChatResult",
    "StreamChunk",
    "EmbeddingResult",
    "Usage",
    "ProviderError",
    "ProviderUnavailable",
    "ProviderNotSupported",
    "MODEL_CATALOG",
    "ModelInfo",
    "get_model",
    "estimate_cost",
]

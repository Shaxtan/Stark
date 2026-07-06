"""Provider-agnostic LLM contracts (Phase 3 architecture).

This module is the **only** vocabulary the rest of STARK speaks when it needs an
LLM: messages, tool definitions, results, and the abstract ``LLMProvider``
interface. Nothing here is Anthropic-specific.

Concrete providers (currently only :class:`~llm.anthropic_provider.AnthropicProvider`)
live behind this interface and are reached **exclusively** through the
:class:`~llm.manager.LLMManager`. Agents, the execution engine, planners, the
memory system, and tool executors never import a provider — they import the
manager. Adding a second provider later changes only this package; no caller is
touched.

The interface deliberately covers every capability the platform will need:
``chat`` (with tool calling and structured output), ``stream`` (token streaming),
and ``embed`` (future — providers that lack embeddings raise
:class:`ProviderNotSupported`). Configuration is passed at construction time.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class Message:
    """One turn in a conversation. ``content`` is plain text."""

    role: Role
    content: str


@dataclass(frozen=True)
class ToolDefinition:
    """A tool Claude may call: name, description, and JSON-schema of its args."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """A tool invocation requested by the model."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Usage:
    """Token accounting for one completion."""

    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class ChatResult:
    """The result of a single (possibly tool-using) completion."""

    text: str
    model: str
    usage: Usage
    stop_reason: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    structured: dict[str, Any] | None = None  # set when a response_schema was requested
    raw: Any = None  # provider-native response, for advanced callers/observability

    @property
    def tokens_in(self) -> int:
        return self.usage.input_tokens

    @property
    def tokens_out(self) -> int:
        return self.usage.output_tokens


@dataclass(frozen=True)
class StreamChunk:
    """One event from a streaming completion."""

    type: Literal["text", "stop"]
    text: str = ""


@dataclass(frozen=True)
class ToolResult:
    """The outcome of executing one tool the model requested."""

    output: dict[str, Any]
    is_error: bool = False


#: Executes a tool by name with validated args and returns its result. Supplied
#: by the caller (e.g. the agent runtime); the provider invokes it inside the
#: tool-calling loop.
ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[ToolResult]]


@dataclass(frozen=True)
class ToolInvocation:
    """A record of one tool the model called during an agentic turn."""

    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    is_error: bool = False


@dataclass
class AgentTurnResult:
    """The result of an agentic (tool-calling) turn: final text + full trace."""

    text: str
    model: str
    usage: Usage
    stop_reason: str | None = None
    invocations: list[ToolInvocation] = field(default_factory=list)
    iterations: int = 0

    @property
    def tokens_in(self) -> int:
        return self.usage.input_tokens

    @property
    def tokens_out(self) -> int:
        return self.usage.output_tokens


@dataclass(frozen=True)
class EmbeddingResult:
    """Embedding vectors for a batch of inputs (future capability)."""

    vectors: list[list[float]]
    model: str
    usage: Usage = Usage()


class ProviderError(RuntimeError):
    """Base class for all provider-layer failures."""


class ProviderUnavailable(ProviderError):
    """The provider is not configured (missing API key or SDK binding)."""


class ProviderNotSupported(ProviderError):
    """The requested capability is not offered by this provider."""


class LLMProvider(ABC):
    """The contract every LLM provider implements. Reached only via LLMManager."""

    #: Stable provider identifier (e.g. ``"anthropic"``).
    name: str = "base"

    @property
    @abstractmethod
    def available(self) -> bool:
        """True when the provider is configured and ready to make calls."""

    @abstractmethod
    async def chat(
        self,
        *,
        model: str,
        messages: Sequence[Message],
        system: str | None = None,
        max_tokens: int = 1024,
        tools: Sequence[ToolDefinition] | None = None,
        response_schema: dict[str, Any] | None = None,
        temperature: float | None = None,
        thinking: dict[str, Any] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> ChatResult:
        """Run one completion. ``response_schema`` requests structured output;
        ``tools`` enables tool calling. Raises :class:`ProviderUnavailable` when
        not configured."""

    @abstractmethod
    def stream(
        self,
        *,
        model: str,
        messages: Sequence[Message],
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float | None = None,
        extra: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Stream a completion as text chunks, terminated by a ``stop`` chunk."""

    async def run_tools(
        self,
        *,
        model: str,
        prompt: str,
        tools: Sequence[ToolDefinition],
        executor: ToolExecutor,
        system: str | None = None,
        max_tokens: int = 1024,
        max_iterations: int = 6,
        temperature: float | None = None,
    ) -> AgentTurnResult:
        """Drive a bounded tool-calling loop: the model decides which tools to
        call, ``executor`` runs them, results are fed back, and this repeats
        until the model stops calling tools or ``max_iterations`` is reached.
        Providers without tool calling raise ProviderNotSupported."""
        raise ProviderNotSupported(f"{self.name} provider does not support tool calling")

    async def embed(self, *, model: str, inputs: Sequence[str]) -> EmbeddingResult:
        """Embed inputs. Providers without embeddings raise ProviderNotSupported."""
        raise ProviderNotSupported(f"{self.name} provider does not support embeddings")

"""LLM Manager — the single entry point every feature uses to reach an LLM.

Every agent, workflow, execution engine, planner, memory system, and tool
executor talks **only** to the manager. The manager owns provider selection and
the model catalog; callers never import a provider directly. Today it wires a
single :class:`~llm.anthropic_provider.AnthropicProvider`; adding a provider
later is a change here and nowhere else.
"""
from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from decimal import Decimal
from functools import lru_cache
from typing import Any

from llm.base import (
    AgentTurnResult,
    ChatResult,
    EmbeddingResult,
    LLMProvider,
    Message,
    StreamChunk,
    ToolDefinition,
    ToolExecutor,
)
from llm.catalog import MODEL_CATALOG, ModelInfo, estimate_cost, get_model
from llm.providers import create_provider, get_entry
from shared.config import Settings, get_settings


class LLMManager:
    """Provider-agnostic facade over the configured LLM provider.

    The active provider is chosen by ``settings.llm_provider`` and built from the
    registry — adding a provider is a new module in ``llm/providers/``; this class
    never changes. Callers ask for a model and the manager adapts it to whatever
    provider is active, so the rest of STARK stays provider-agnostic.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._active = self._settings.llm_provider
        # Build only the configured provider (lazy single-active).
        self._provider = create_provider(self._active, self._settings)
        entry = get_entry(self._active)
        entry_default = entry.default_model if entry else ""
        # Use a configured default only if it isn't a known *other*-provider model
        # (guards against a stale cross-provider LLM_MODEL_DEFAULT when switching).
        configured = self._settings.llm_model_default
        info = get_model(configured) if configured else None
        if configured and (info is None or info.provider == self._active):
            self._default_model = configured
        else:
            self._default_model = entry_default

    @property
    def provider(self) -> LLMProvider:
        return self._provider

    @property
    def available(self) -> bool:
        """True when the active provider is configured and ready."""
        return self._provider.available

    @property
    def default_model(self) -> str:
        return self._default_model

    def _resolve_model(self, model_id: str | None) -> str:
        """Map a requested model to one the active provider serves.

        Agents may store a model id from any provider; when a different provider
        is active, fall back to its default model. The caller stays unaware of
        which provider is live.
        """
        target = model_id or self._default_model
        info = get_model(target)
        if info is not None and info.provider != self._active:
            return self._default_model
        return target

    # ── completions ──────────────────────────────────────────────────────────
    async def chat(
        self,
        *,
        model: str | None = None,
        messages: Sequence[Message] | None = None,
        prompt: str | None = None,
        system: str | None = None,
        max_tokens: int = 1024,
        tools: Sequence[ToolDefinition] | None = None,
        response_schema: dict[str, Any] | None = None,
        temperature: float | None = None,
        thinking: dict[str, Any] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> ChatResult:
        """Run one completion. Pass ``messages`` for a conversation, or ``prompt``
        for a single user turn (appended after any ``messages``)."""
        msgs: list[Message] = list(messages) if messages else []
        if prompt is not None:
            msgs.append(Message(role="user", content=prompt))
        return await self.provider.chat(
            model=self._resolve_model(model),
            messages=msgs,
            system=system,
            max_tokens=max_tokens,
            tools=tools,
            response_schema=response_schema,
            temperature=temperature,
            thinking=thinking,
            extra=extra,
        )

    async def complete(
        self,
        *,
        model_id: str,
        system: str,
        prompt: str,
        max_tokens: int = 1024,
        **kwargs: Any,
    ) -> ChatResult:
        """Single-turn convenience used by the agent runtime."""
        return await self.chat(
            model=model_id, system=system, prompt=prompt, max_tokens=max_tokens, **kwargs
        )

    def stream(
        self,
        *,
        model: str | None = None,
        messages: Sequence[Message] | None = None,
        prompt: str | None = None,
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float | None = None,
        extra: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Stream a completion as text chunks."""
        msgs: list[Message] = list(messages) if messages else []
        if prompt is not None:
            msgs.append(Message(role="user", content=prompt))
        return self.provider.stream(
            model=self._resolve_model(model),
            messages=msgs,
            system=system,
            max_tokens=max_tokens,
            temperature=temperature,
            extra=extra,
        )

    async def run_tools(
        self,
        *,
        prompt: str,
        tools: Sequence[ToolDefinition],
        executor: ToolExecutor,
        model: str | None = None,
        system: str | None = None,
        max_tokens: int = 1024,
        max_iterations: int = 6,
        temperature: float | None = None,
    ) -> AgentTurnResult:
        """Run a bounded tool-calling loop: the model decides which tools to
        call, ``executor`` runs them, results feed back, until it stops or
        ``max_iterations`` is reached."""
        return await self.provider.run_tools(
            model=self._resolve_model(model),
            prompt=prompt,
            tools=tools,
            executor=executor,
            system=system,
            max_tokens=max_tokens,
            max_iterations=max_iterations,
            temperature=temperature,
        )

    async def embed(
        self, *, inputs: Sequence[str], model: str | None = None
    ) -> EmbeddingResult:
        """Embed inputs (future capability; raises if the provider lacks it)."""
        return await self.provider.embed(
            model=model or self._settings.embedding_model, inputs=inputs
        )

    # ── catalog / cost (provider-neutral metadata) ───────────────────────────
    def models(self) -> list[ModelInfo]:
        return MODEL_CATALOG

    def get_model(self, model_id: str | None) -> ModelInfo | None:
        return get_model(model_id)

    def estimate_cost(self, model_id: str | None, tokens_in: int, tokens_out: int) -> Decimal:
        return estimate_cost(model_id, tokens_in, tokens_out)


@lru_cache
def get_llm_manager() -> LLMManager:
    """Return the process-wide LLMManager (built from settings on first use)."""
    return LLMManager()

"""Anthropic provider — the one place that talks to the Anthropic API.

Uses the official ``anthropic`` SDK (AsyncAnthropic). The SDK is imported
**lazily** so the module loads cleanly even when the package isn't installed or
no API key is set; in that state :pyattr:`available` is ``False`` and the runtime
falls back to deterministic execution rather than faking an LLM response.

No Anthropic-specific type leaks past this module — callers receive the
provider-neutral types from :mod:`llm.base`.

Note on sampling: current frontier Claude models (Opus 4.8/4.7) reject
``temperature``/``top_p`` with a 400. ``temperature`` is therefore sent only when
a caller explicitly supplies it; the default flow omits it.
"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator, Sequence
from typing import Any

from llm.base import (
    AgentTurnResult,
    ChatResult,
    EmbeddingResult,
    LLMProvider,
    Message,
    ProviderNotSupported,
    ProviderUnavailable,
    StreamChunk,
    ToolCall,
    ToolDefinition,
    ToolExecutor,
    ToolInvocation,
    Usage,
)

# Synthetic tool name used to coerce structured output without depending on the
# newer ``output_config`` beta surface — works across SDK/model versions.
_STRUCTURED_TOOL = "respond_with_structured_output"


def _api_role(role: str) -> str:
    """Anthropic message roles are ``user``/``assistant`` only (system is separate)."""
    return "assistant" if role == "assistant" else "user"


class AnthropicProvider(LLMProvider):
    """Anthropic Claude provider built on the official SDK."""

    name = "anthropic"

    def __init__(self, *, api_key: str, default_model: str | None = None) -> None:
        self._api_key = api_key or ""
        self._default_model = default_model
        self._client: Any = None  # built lazily on first call

    @property
    def available(self) -> bool:
        """True when an API key is set and the SDK imports cleanly."""
        if not self._api_key:
            return False
        try:
            import anthropic  # noqa: F401
        except Exception:
            return False
        return True

    def _get_client(self) -> Any:
        if self._client is None:
            from anthropic import AsyncAnthropic

            self._client = AsyncAnthropic(api_key=self._api_key)
        return self._client

    def _require_available(self) -> None:
        if not self.available:
            raise ProviderUnavailable(
                "anthropic provider is not configured (LLM_API_KEY missing or SDK absent)"
            )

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
        self._require_available()
        client = self._get_client()

        params: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": _api_role(m.role), "content": m.content} for m in messages],
        }
        if system:
            params["system"] = system
        if temperature is not None:
            params["temperature"] = temperature
        if thinking is not None:
            params["thinking"] = thinking

        api_tools: list[dict[str, Any]] = []
        if tools:
            api_tools.extend(
                {"name": t.name, "description": t.description, "input_schema": t.input_schema}
                for t in tools
            )
        forced_structured = False
        if response_schema is not None:
            api_tools.append(
                {
                    "name": _STRUCTURED_TOOL,
                    "description": "Return the final answer as structured data matching this schema.",
                    "input_schema": response_schema,
                }
            )
            params["tool_choice"] = {"type": "tool", "name": _STRUCTURED_TOOL}
            forced_structured = True
        if api_tools:
            params["tools"] = api_tools
        if extra:
            params.update(extra)

        resp = await client.messages.create(**params)
        return self._to_chat_result(resp, model, forced_structured)

    async def stream(
        self,
        *,
        model: str,
        messages: Sequence[Message],
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float | None = None,
        extra: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        self._require_available()
        client = self._get_client()

        params: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": _api_role(m.role), "content": m.content} for m in messages],
        }
        if system:
            params["system"] = system
        if temperature is not None:
            params["temperature"] = temperature
        if extra:
            params.update(extra)

        async with client.messages.stream(**params) as stream:
            async for text in stream.text_stream:
                yield StreamChunk(type="text", text=text)
        yield StreamChunk(type="stop")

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
        self._require_available()
        client = self._get_client()

        base: dict[str, Any] = {"model": model, "max_tokens": max_tokens}
        if system:
            base["system"] = system
        if temperature is not None:
            base["temperature"] = temperature
        if tools:
            base["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.input_schema}
                for t in tools
            ]

        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        invocations: list[ToolInvocation] = []
        total_in = total_out = 0
        text = ""
        stop_reason: str | None = None
        iterations = 0

        for iterations in range(1, max_iterations + 1):
            resp = await client.messages.create(messages=messages, **base)
            usage = getattr(resp, "usage", None)
            total_in += int(getattr(usage, "input_tokens", 0) or 0)
            total_out += int(getattr(usage, "output_tokens", 0) or 0)
            stop_reason = getattr(resp, "stop_reason", None)
            text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")

            tool_uses = [b for b in resp.content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses:
                break  # model produced a final answer — done

            # Echo the assistant turn (native blocks) before returning results.
            messages.append({"role": "assistant", "content": resp.content})

            tool_result_blocks: list[dict[str, Any]] = []
            for tu in tool_uses:
                args = dict(tu.input or {})
                res = await executor(tu.name, args)
                invocations.append(
                    ToolInvocation(
                        name=tu.name, arguments=args, result=res.output, is_error=res.is_error
                    )
                )
                tool_result_blocks.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tu.id,
                        "content": json.dumps(res.output, default=str),
                        "is_error": res.is_error,
                    }
                )
            messages.append({"role": "user", "content": tool_result_blocks})

        return AgentTurnResult(
            text=text,
            model=model,
            usage=Usage(input_tokens=total_in, output_tokens=total_out),
            stop_reason=stop_reason,
            invocations=invocations,
            iterations=iterations,
        )

    async def embed(self, *, model: str, inputs: Sequence[str]) -> EmbeddingResult:
        raise ProviderNotSupported(
            "Anthropic has no embeddings endpoint; embeddings are served by a separate provider"
        )

    @staticmethod
    def _to_chat_result(resp: Any, model: str, forced_structured: bool) -> ChatResult:
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        structured: dict[str, Any] | None = None

        for block in getattr(resp, "content", []) or []:
            btype = getattr(block, "type", None)
            if btype == "text":
                text_parts.append(block.text)
            elif btype == "tool_use":
                args = dict(block.input or {})
                if forced_structured and block.name == _STRUCTURED_TOOL:
                    structured = args
                else:
                    tool_calls.append(ToolCall(id=block.id, name=block.name, arguments=args))

        usage_obj = getattr(resp, "usage", None)
        usage = Usage(
            input_tokens=int(getattr(usage_obj, "input_tokens", 0) or 0),
            output_tokens=int(getattr(usage_obj, "output_tokens", 0) or 0),
        )
        return ChatResult(
            text="".join(text_parts),
            model=getattr(resp, "model", model),
            usage=usage,
            stop_reason=getattr(resp, "stop_reason", None),
            tool_calls=tool_calls,
            structured=structured,
            raw=resp,
        )

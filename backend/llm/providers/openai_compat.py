"""OpenAI-compatible chat provider base.

Most free/self-hosted LLM gateways speak the OpenAI ``/chat/completions`` wire
format — Google Gemini (its OpenAI-compat endpoint), Groq, OpenRouter,
Hugging Face TGI, and Ollama all do. This base implements chat, streaming, and
the tool-calling loop against that format over plain ``httpx`` (no SDK
dependency), so a new provider in that family is **one subclass** that sets a
``default_base_url`` (and, in its registration, a default model).

Nothing here is Gemini-specific. Concrete providers live in their own modules
and self-register; this class is never registered directly.
"""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx

from llm.base import (
    AgentTurnResult,
    ChatResult,
    LLMProvider,
    Message,
    ProviderUnavailable,
    StreamChunk,
    ToolCall,
    ToolDefinition,
    ToolExecutor,
    ToolInvocation,
    Usage,
)

_STRUCTURED_TOOL = "respond_with_structured_output"

#: HTTP statuses worth retrying (rate limit + transient upstream errors).
_RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


def _oai_role(role: str) -> str:
    if role == "assistant":
        return "assistant"
    if role == "system":
        return "system"
    return "user"


def _parse_args(raw: Any) -> dict[str, Any]:
    """Tool-call arguments may arrive as a JSON string or already as an object."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}
    return {}


class OpenAICompatibleChatProvider(LLMProvider):
    """LLMProvider over any OpenAI-compatible ``/chat/completions`` endpoint."""

    name = "openai_compat"
    #: Subclasses set the API root (without a trailing ``/chat/completions``).
    default_base_url: str = ""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str | None = None,
        default_model: str | None = None,
        timeout: float = 60.0,
        max_retries: int = 4,
        retry_base_delay: float = 2.0,
        retry_max_delay: float = 30.0,
    ) -> None:
        self._api_key = api_key or ""
        self._base_url = (base_url or self.default_base_url).rstrip("/")
        self._default_model = default_model
        self._timeout = timeout
        self._max_retries = max(0, max_retries)
        self._retry_base_delay = max(0.0, retry_base_delay)
        self._retry_max_delay = max(0.0, retry_max_delay)

    @property
    def available(self) -> bool:
        return bool(self._api_key and self._base_url)

    def _require_available(self) -> None:
        if not self.available:
            raise ProviderUnavailable(
                f"{self.name} provider is not configured (missing API key or base URL)"
            )

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _build_messages(
        self, messages: Sequence[Message], system: str | None
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if system:
            out.append({"role": "system", "content": system})
        out.extend({"role": _oai_role(m.role), "content": m.content} for m in messages)
        return out

    @staticmethod
    def _tool_specs(tools: Sequence[ToolDefinition]) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema,
                },
            }
            for t in tools
        ]

    # ── chat ──────────────────────────────────────────────────────────────────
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
        body: dict[str, Any] = {
            "model": model,
            "messages": self._build_messages(messages, system),
            "max_tokens": max_tokens,
        }
        if temperature is not None:
            body["temperature"] = temperature

        spec_tools: list[dict[str, Any]] = list(self._tool_specs(tools)) if tools else []
        forced_structured = False
        if response_schema is not None:
            spec_tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": _STRUCTURED_TOOL,
                        "description": "Return the final answer as structured data.",
                        "parameters": response_schema,
                    },
                }
            )
            body["tool_choice"] = {"type": "function", "function": {"name": _STRUCTURED_TOOL}}
            forced_structured = True
        if spec_tools:
            body["tools"] = spec_tools
        if extra:
            body.update(extra)

        data = await self._post(body)
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        usage = data.get("usage") or {}

        tool_calls: list[ToolCall] = []
        structured: dict[str, Any] | None = None
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            args = _parse_args(fn.get("arguments"))
            if forced_structured and fn.get("name") == _STRUCTURED_TOOL:
                structured = args
            else:
                tool_calls.append(ToolCall(id=tc.get("id", ""), name=fn.get("name", ""), arguments=args))

        return ChatResult(
            text=msg.get("content") or "",
            model=data.get("model", model),
            usage=Usage(
                input_tokens=int(usage.get("prompt_tokens", 0) or 0),
                output_tokens=int(usage.get("completion_tokens", 0) or 0),
            ),
            stop_reason=choice.get("finish_reason"),
            tool_calls=tool_calls,
            structured=structured,
            raw=data,
        )

    # ── streaming ─────────────────────────────────────────────────────────────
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
        body: dict[str, Any] = {
            "model": model,
            "messages": self._build_messages(messages, system),
            "max_tokens": max_tokens,
            "stream": True,
        }
        if temperature is not None:
            body["temperature"] = temperature
        if extra:
            body.update(extra)

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream(
                "POST", f"{self._base_url}/chat/completions", headers=self._headers(), json=body
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        delta = json.loads(payload)["choices"][0]["delta"]
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue
                    text = delta.get("content")
                    if text:
                        yield StreamChunk(type="text", text=text)
        yield StreamChunk(type="stop")

    # ── tool-calling loop ─────────────────────────────────────────────────────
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
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        spec_tools = self._tool_specs(tools) if tools else []

        invocations: list[ToolInvocation] = []
        total_in = total_out = 0
        text = ""
        stop_reason: str | None = None
        iterations = 0

        for iterations in range(1, max_iterations + 1):
            body: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
            }
            if spec_tools:
                body["tools"] = spec_tools
            if temperature is not None:
                body["temperature"] = temperature

            try:
                data = await self._post(body)
            except (httpx.HTTPStatusError, httpx.RequestError) as exc:
                # Retries are already exhausted inside _post. If the model has
                # already done real work this turn (planned, delegated), PRESERVE
                # it: stop the loop and return the partial result instead of
                # losing everything to a deterministic re-run. Only re-raise when
                # nothing was accomplished (so the runtime can fall back cleanly).
                if invocations:
                    stop_reason = (
                        "rate_limited"
                        if isinstance(exc, httpx.HTTPStatusError)
                        and exc.response.status_code == 429
                        else "provider_error"
                    )
                    break
                raise
            choice = (data.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            usage = data.get("usage") or {}
            total_in += int(usage.get("prompt_tokens", 0) or 0)
            total_out += int(usage.get("completion_tokens", 0) or 0)
            stop_reason = choice.get("finish_reason")
            text = msg.get("content") or ""

            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                break

            # Echo the assistant turn (with its tool_calls); force role so the
            # next request is valid even if the provider omitted it.
            messages.append({**msg, "role": "assistant"})
            for tc in tool_calls:
                fn = tc.get("function") or {}
                name = fn.get("name", "")
                args = _parse_args(fn.get("arguments"))
                res = await executor(name, args)
                invocations.append(
                    ToolInvocation(name=name, arguments=args, result=res.output, is_error=res.is_error)
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id", ""),
                        "content": json.dumps(res.output, default=str),
                    }
                )

        return AgentTurnResult(
            text=text,
            model=model,
            usage=Usage(input_tokens=total_in, output_tokens=total_out),
            stop_reason=stop_reason,
            invocations=invocations,
            iterations=iterations,
        )

    async def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        """POST /chat/completions with exponential-backoff retry on transient
        failures (429 / 5xx / network). Honours ``Retry-After``. Raises the last
        error once retries are exhausted."""
        url = f"{self._base_url}/chat/completions"
        delay = self._retry_base_delay
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    resp = await client.post(url, headers=self._headers(), json=body)
                    resp.raise_for_status()
                    return resp.json()
                except httpx.HTTPStatusError as exc:
                    status = exc.response.status_code
                    if status not in _RETRYABLE_STATUS or attempt >= self._max_retries:
                        raise
                    wait = self._retry_after(exc.response) or min(delay, self._retry_max_delay)
                    await asyncio.sleep(wait)
                    delay = min(delay * 2, self._retry_max_delay)
                except httpx.RequestError:  # connect/read/timeout — transient network
                    if attempt >= self._max_retries:
                        raise
                    await asyncio.sleep(min(delay, self._retry_max_delay))
                    delay = min(delay * 2, self._retry_max_delay)
        raise RuntimeError("unreachable: retry loop exited without return/raise")

    @staticmethod
    def _retry_after(response: httpx.Response) -> float | None:
        """Parse a ``Retry-After`` header (seconds form) if present."""
        raw = response.headers.get("retry-after")
        if not raw:
            return None
        try:
            return max(0.0, float(raw))
        except ValueError:
            return None

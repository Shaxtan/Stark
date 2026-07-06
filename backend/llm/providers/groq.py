"""Groq provider (fast free-tier development inference).

Groq exposes an **official OpenAI-compatible** API at ``/openai/v1``, so this
module inherits the full capability surface — chat, streaming, the tool-calling
loop, structured output (via a forced function call), and usage reporting —
from :class:`OpenAICompatibleChatProvider` unchanged. Like Gemini, the only
provider-specific facts are the endpoint and the default model; everything else
is the shared OpenAI-compat machinery.

Set ``LLM_PROVIDER=groq`` and put a Groq API key in ``LLM_API_KEY`` (the generic
LLM config — no Groq-specific settings field exists or is needed). When the key
is absent the inherited ``available`` gate is ``False`` and any call raises
:class:`ProviderUnavailable` (graceful degradation, identical to every other
OpenAI-compat provider).

Capability notes:
- chat / streaming / tool calling — native (OpenAI wire format).
- structured output — Groq supports ``tool_choice`` forcing, so the base's
  forced ``respond_with_structured_output`` strategy works natively; no
  degradation path is exercised.
- usage reporting — Groq returns standard ``usage.prompt_tokens`` /
  ``usage.completion_tokens``, parsed by the base.
- embeddings — Groq offers no embeddings endpoint, so ``embed`` keeps the base
  ``ProviderNotSupported`` behaviour (the platform uses a dedicated embeddings
  endpoint, not the chat provider).
"""
from __future__ import annotations

from llm.base import LLMProvider
from llm.providers import register_provider
from llm.providers.openai_compat import OpenAICompatibleChatProvider
from shared.config import Settings

_DEFAULT_MODEL = "llama-3.3-70b-versatile"
_BASE_URL = "https://api.groq.com/openai/v1"


class GroqProvider(OpenAICompatibleChatProvider):
    name = "groq"
    default_base_url = _BASE_URL


def _build(settings: Settings) -> LLMProvider:
    return GroqProvider(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url or _BASE_URL,
        default_model=settings.llm_model_default or _DEFAULT_MODEL,
        max_retries=settings.llm_max_retries,
        retry_base_delay=settings.llm_retry_base_delay,
        retry_max_delay=settings.llm_retry_max_delay,
    )


register_provider("groq", factory=_build, default_model=_DEFAULT_MODEL)

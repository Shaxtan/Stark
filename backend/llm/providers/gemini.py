"""Google Gemini provider (free-tier development default).

Uses Gemini's OpenAI-compatible endpoint, so it inherits chat, streaming, and
the tool-calling loop from :class:`OpenAICompatibleChatProvider` unchanged —
this module is just the endpoint + registration. A Gemini API key (free tier)
goes in ``LLM_API_KEY`` with ``LLM_PROVIDER=gemini``.
"""
from __future__ import annotations

from llm.base import LLMProvider
from llm.providers import register_provider
from llm.providers.openai_compat import OpenAICompatibleChatProvider
from shared.config import Settings

_DEFAULT_MODEL = "gemini-2.0-flash"
_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


class GeminiProvider(OpenAICompatibleChatProvider):
    name = "gemini"
    default_base_url = _BASE_URL


def _build(settings: Settings) -> LLMProvider:
    return GeminiProvider(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url or _BASE_URL,
        default_model=settings.llm_model_default or _DEFAULT_MODEL,
        max_retries=settings.llm_max_retries,
        retry_base_delay=settings.llm_retry_base_delay,
        retry_max_delay=settings.llm_retry_max_delay,
    )


register_provider("gemini", factory=_build, default_model=_DEFAULT_MODEL)
